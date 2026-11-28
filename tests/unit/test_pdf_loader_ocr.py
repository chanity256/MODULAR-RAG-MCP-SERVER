"""OCR3: PdfLoader 逐页 OCR 兜底（D3 判定 / D7 交互 / D2 失败语义 / D8 metadata）。

PDF_SCAN_OCR_FALLBACK_SPEC §3.2.3 / §4：零网络、零 sidecar；扫描页 fixture
用 pypdf 即时生成（8bpc /DeviceGray FlateDecode 图像 XObject +
``q … cm /Im0 Do Q`` 内容流，零 Pillow）；MarkItDown 路径经 ``sys.modules``
注入 fake（对齐 ``test_loader_pdf_contract.py`` 先例）。
"""

from __future__ import annotations

import logging
import re
import sys
import types
import zlib
from pathlib import Path
from typing import Any, Sequence

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
)

from core.settings import IngestionOcrConfig
from libs.ocr.base_ocr import (
    BaseOcrBackend,
    OcrBatchResult,
    OcrPageResult,
    OcrTimeoutError,
    OcrUnavailableError,
)
from libs.ocr.fake_backend import FakeOcrBackend
from libs.loader.pdf_loader import PdfLoader, PdfLoaderError

_TEXT_PAGE = "Some long text well over twenty characters."


# ---------------------------------------------------------------------------
# PDF fixture 生成（pypdf 即时生成，不入库二进制）
# ---------------------------------------------------------------------------


def _add_text_page(writer: PdfWriter, text: str, width: int = 300, height: int = 200):
    page = writer.add_blank_page(width=width, height=height)
    content = DecodedStreamObject()
    escaped = text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
    payload = f"BT /F1 12 Tf 72 100 Td ({escaped}) Tj ET".encode("latin-1")
    content.set_data(payload)
    page[NameObject("/Contents")] = writer._add_object(content)
    # pypdf extract_text 需要 /Resources /Font（未注册字体的 Tj 输出为空）。
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    fonts = DictionaryObject({NameObject("/F1"): writer._add_object(font)})
    page[NameObject("/Resources")] = writer._add_object(DictionaryObject({
        NameObject("/Font"): fonts,
    }))
    return page


def _add_scanned_page(writer: PdfWriter, width: int = 200, height: int = 200):
    """无文本层的扫描页：整页图片 XObject + ``cm /Im0 Do`` 内容流。"""
    page = writer.add_blank_page(width=width, height=height)
    img = DecodedStreamObject()
    img.set_data(zlib.compress(b"\x88" * (width * height)))
    img.update({
        NameObject("/Type"): NameObject("/XObject"),
        NameObject("/Subtype"): NameObject("/Image"),
        NameObject("/Width"): NumberObject(width),
        NameObject("/Height"): NumberObject(height),
        NameObject("/ColorSpace"): NameObject("/DeviceGray"),
        NameObject("/BitsPerComponent"): NumberObject(8),
        NameObject("/Filter"): NameObject("/FlateDecode"),
    })
    xobjects = DictionaryObject({NameObject("/Im0"): writer._add_object(img)})
    page[NameObject("/Resources")] = writer._add_object(DictionaryObject({
        NameObject("/XObject"): xobjects,
    }))
    content = DecodedStreamObject()
    content.set_data(f"q {width} 0 0 {height} 0 0 cm /Im0 Do Q".encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(content)
    return page


def _write_pdf(path: Path, builders) -> Path:
    writer = PdfWriter()
    for build in builders:
        build(writer)
    with path.open("wb") as fh:
        writer.write(fh)
    return path


# 扫描页带图片 XObject，_extract_images 会按页追加 [IMAGE: ...] 占位符段；
# 文本断言统一过滤占位符段，只比对每页正文。
_PLACEHOLDER_PART = re.compile(r"^\[IMAGE: [0-9a-f]+_\d+_\d+\]$")


def _text_parts(text: str) -> list[str]:
    return [part for part in text.split("\n\n") if not _PLACEHOLDER_PART.match(part)]


# ---------------------------------------------------------------------------
# 可观测的 OCR 后端
# ---------------------------------------------------------------------------


class RecordingBackend(BaseOcrBackend):
    """记录调用参数并按脚本返回结果/异常的后端（loader 语义测试用）。"""

    def __init__(
        self,
        texts: dict[int, str] | None = None,
        *,
        confidence: float | None = 0.9,
        result: OcrBatchResult | None = None,
        raise_error: Exception | None = None,
        engine: str = "paddleocr",
    ) -> None:
        self.calls: list[dict[str, Any]] = []
        self._texts = dict(texts or {})
        self._confidence = confidence
        self._result = result
        self._raise_error = raise_error
        self._engine = engine

    def ocr_pdf_pages(
        self,
        pdf_path: Path,
        page_indices: Sequence[int],
        *,
        dpi: int,
        lang: str,
        stop_on_error: bool = False,
    ) -> OcrBatchResult:
        self.calls.append({
            "page_indices": list(page_indices),
            "dpi": dpi,
            "lang": lang,
            "stop_on_error": stop_on_error,
        })
        if self._raise_error is not None:
            raise self._raise_error
        if self._result is not None:
            return self._result
        pages = [
            OcrPageResult(page_index=i, text=self._texts.get(i, ""), confidence=self._confidence)
            for i in page_indices
        ]
        return OcrBatchResult(pages=pages, engine=self._engine)


def _loader(backend: BaseOcrBackend, **config_overrides) -> PdfLoader:
    config = IngestionOcrConfig(enabled=True, **config_overrides)
    return PdfLoader(images_root="data/images", engine="pypdf", ocr_backend=backend, ocr_config=config)


# ---------------------------------------------------------------------------
# D3：判定矩阵（直接测纯函数）
# ---------------------------------------------------------------------------


def _page_of(pdf: Path, index: int):
    return PdfReader(str(pdf)).pages[index]


def test_should_ocr_page_matrix(tmp_path: Path):
    scanned = _write_pdf(tmp_path / "matrix.pdf", [
        _add_scanned_page,
        lambda w: _add_text_page(w, _TEXT_PAGE),
        lambda w: _add_text_page(w, _TEXT_PAGE),
    ])
    reader = PdfReader(str(scanned))
    blank_page = reader.pages[0]
    text_page = reader.pages[1]

    # 正常文本页（>= 20 非空白字符）永不触发。
    assert PdfLoader._should_ocr_page(_TEXT_PAGE, text_page, min_page_chars=20, skip_blank_pages=True) is False
    # 近空页（0 < 字符数 < 阈值）触发，不检查视觉信号。
    assert PdfLoader._should_ocr_page("12", text_page, min_page_chars=20, skip_blank_pages=True) is True
    # min_page_chars=0：只有完全无文本的页往下判定。
    assert PdfLoader._should_ocr_page("x", text_page, min_page_chars=0, skip_blank_pages=True) is False
    # 完全无文本 + skip_blank_pages=False → 一律触发。
    assert PdfLoader._should_ocr_page("", blank_page, min_page_chars=20, skip_blank_pages=False) is True
    # 完全无文本 + skip_blank_pages=True → 看视觉信号：扫描页（XObject）触发。
    assert PdfLoader._should_ocr_page("", blank_page, min_page_chars=20, skip_blank_pages=True) is True


def test_should_ocr_page_blank_separator_skipped(tmp_path: Path):
    blank = _write_pdf(tmp_path / "blank.pdf", [lambda w: w.add_blank_page(width=100, height=100)])
    page = _page_of(blank, 0)
    assert PdfLoader._should_ocr_page("", page, min_page_chars=20, skip_blank_pages=True) is False


def test_should_ocr_page_text_operator_counts_as_visual(tmp_path: Path):
    # 无可抽取文本（模拟字体缺 ToUnicode：抽取被 mock 为空）但内容流含 Tj。
    with_text_op = _write_pdf(tmp_path / "tj.pdf", [lambda w: _add_text_page(w, "glyphs")])
    page = _page_of(with_text_op, 0)
    assert PdfLoader._should_ocr_page("", page, min_page_chars=20, skip_blank_pages=True) is True


def test_page_has_visual_content_malformed_object_is_conservative():
    class _Boom:
        def get(self, _key):
            raise ValueError("malformed")

    assert PdfLoader._page_has_visual_content(_Boom()) is True


# ---------------------------------------------------------------------------
# 触发与回填
# ---------------------------------------------------------------------------


def test_no_backend_zero_change_on_scanned_pdf(tmp_path: Path):
    scanned = _write_pdf(tmp_path / "scan.pdf", [_add_scanned_page, _add_scanned_page])
    loader = PdfLoader(images_root=str(tmp_path / "img"), engine="pypdf")
    doc = loader.load(str(scanned))
    # 两页均无文本：图片占位符段之外仅剩坍缩后的空段（_append_segment 语义）。
    assert _text_parts(doc.text) == [""]
    assert "ocr_applied" not in doc.metadata
    assert loader.last_ocr_stats is None


def test_normal_text_pages_never_call_ocr(tmp_path: Path):
    pdf = _write_pdf(tmp_path / "text.pdf", [
        lambda w: _add_text_page(w, _TEXT_PAGE),
        lambda w: _add_text_page(w, _TEXT_PAGE),
    ])
    backend = RecordingBackend()
    loader = _loader(backend)
    doc = loader.load(str(pdf))
    assert backend.calls == []
    assert doc.text.count(_TEXT_PAGE) == 2
    assert "ocr_applied" not in doc.metadata
    stats = loader.last_ocr_stats
    assert stats["triggered_pages"] == []
    assert stats["fallback_used"] is False


def test_scanned_page_triggers_and_backfills(tmp_path: Path):
    pdf = _write_pdf(tmp_path / "mix.pdf", [
        lambda w: _add_text_page(w, _TEXT_PAGE),
        _add_scanned_page,
    ])
    backend = RecordingBackend({1: "扫描页 OCR 正文"})
    loader = _loader(backend)
    doc = loader.load(str(pdf))
    # 仅扫描页触发，dpi/lang 来自配置。
    assert len(backend.calls) == 1
    assert backend.calls[0]["page_indices"] == [1]
    assert backend.calls[0]["dpi"] == 200
    assert backend.calls[0]["lang"] == "ch"
    assert backend.calls[0]["stop_on_error"] is False
    # 回填按页精确对齐（占位符段已过滤）。
    assert _text_parts(doc.text) == [_TEXT_PAGE, "扫描页 OCR 正文"]
    # D8 metadata（1-based）。
    assert doc.metadata["ocr_applied"] is True
    assert doc.metadata["ocr_pages"] == [2]
    assert doc.metadata["ocr_engine"] == "paddleocr"
    assert doc.metadata["ocr_avg_confidence"] == pytest.approx(0.9)
    # stats。
    stats = loader.last_ocr_stats
    assert stats["triggered_pages"] == [1]
    assert stats["succeeded_pages"] == [1]
    assert stats["failed_pages"] == []
    assert stats["fallback_used"] is False
    assert stats["error"] is None
    assert stats["elapsed_ms"] >= 0


def test_near_empty_page_triggers_and_replaces(tmp_path: Path):
    pdf = _write_pdf(tmp_path / "near.pdf", [
        lambda w: _add_text_page(w, "12"),
        lambda w: _add_text_page(w, _TEXT_PAGE),
    ])
    backend = RecordingBackend({0: "页眉 OCR 结果远超二十个字符的文本"})
    doc = _loader(backend).load(str(pdf))
    assert backend.calls[0]["page_indices"] == [0]
    assert doc.text.startswith("页眉 OCR 结果")
    assert doc.metadata["ocr_pages"] == [1]


def test_blank_separator_skip_flag(tmp_path: Path):
    pdf = _write_pdf(tmp_path / "sep.pdf", [
        lambda w: w.add_blank_page(width=100, height=100),
        _add_scanned_page,
    ])
    skipped = RecordingBackend({1: "扫描页正文内容足够长"})
    doc = _loader(skipped).load(str(pdf))
    assert skipped.calls[0]["page_indices"] == [1]  # 空白分隔页被跳过
    assert doc.metadata["ocr_pages"] == [2]

    forced = RecordingBackend({0: "空白页 OCR 仍有输出"})
    _loader(forced, skip_blank_pages=False).load(str(pdf))
    assert forced.calls[0]["page_indices"] == [0, 1]


def test_mixed_pdf_only_scanned_pages_trigger_in_order(tmp_path: Path):
    pdf = _write_pdf(tmp_path / "mixed.pdf", [
        lambda w: _add_text_page(w, _TEXT_PAGE),
        _add_scanned_page,
        lambda w: w.add_blank_page(width=100, height=100),
        _add_scanned_page,
    ])
    backend = RecordingBackend({1: "第二页扫描正文", 3: "第四页扫描正文"})
    doc = _loader(backend).load(str(pdf))
    assert backend.calls[0]["page_indices"] == [1, 3]
    parts = _text_parts(doc.text)
    assert parts[0] == _TEXT_PAGE
    assert parts[1] == "第二页扫描正文"
    assert parts[2] == ""  # 空白分隔页保留原空文本
    assert parts[3] == "第四页扫描正文"
    assert doc.metadata["ocr_pages"] == [2, 4]


def test_ocr_all_empty_text_no_keys(tmp_path: Path):
    pdf = _write_pdf(tmp_path / "empty.pdf", [_add_scanned_page, _add_scanned_page])
    backend = RecordingBackend({0: "", 1: ""})
    loader = _loader(backend)
    doc = loader.load(str(pdf))
    assert backend.calls[0]["page_indices"] == [0, 1]
    assert "ocr_applied" not in doc.metadata
    assert "ocr_pages" not in doc.metadata
    assert _text_parts(doc.text) == [""]
    stats = loader.last_ocr_stats
    assert stats["succeeded_pages"] == [0, 1]
    assert stats["fallback_used"] is False


def test_confidence_all_none_omits_avg_key(tmp_path: Path):
    pdf = _write_pdf(tmp_path / "conf.pdf", [_add_scanned_page])
    backend = RecordingBackend({0: "识别文本"}, confidence=None)
    doc = _loader(backend).load(str(pdf))
    assert doc.metadata["ocr_applied"] is True
    assert "ocr_avg_confidence" not in doc.metadata


def test_fake_backend_end_to_end(tmp_path: Path):
    pdf = _write_pdf(tmp_path / "fake.pdf", [_add_scanned_page])
    config = IngestionOcrConfig(enabled=True, dpi=150, lang="en")
    loader = PdfLoader(
        images_root=str(tmp_path / "img"),
        engine="pypdf",
        ocr_backend=FakeOcrBackend(config, texts={0: "假后端识别文本"}),
        ocr_config=config,
    )
    doc = loader.load(str(pdf))
    assert _text_parts(doc.text) == ["假后端识别文本"]
    assert doc.metadata["ocr_engine"] == "fake"


def test_ctor_requires_config_with_backend():
    with pytest.raises(PdfLoaderError, match="ocr_config"):
        PdfLoader(ocr_backend=FakeOcrBackend())


# ---------------------------------------------------------------------------
# D7：MarkItDown 路径
# ---------------------------------------------------------------------------


def _inject_fake_markitdown(monkeypatch, text: str) -> None:
    fake = types.ModuleType("markitdown")

    class _FakeMarkItDown:
        def convert(self, path):
            return types.SimpleNamespace(text_content=text)

    fake.MarkItDown = _FakeMarkItDown
    monkeypatch.setitem(sys.modules, "markitdown", fake)


def test_markitdown_zero_hit_keeps_text(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    pdf = _write_pdf(tmp_path / "md0.pdf", [
        lambda w: _add_text_page(w, _TEXT_PAGE),
        lambda w: _add_text_page(w, _TEXT_PAGE),
    ])
    _inject_fake_markitdown(monkeypatch, "# MarkItDown 全文\n\n正文足够长不影响判定")
    backend = RecordingBackend()
    loader = PdfLoader(
        images_root=str(tmp_path / "img"),
        engine="auto",
        ocr_backend=backend,
        ocr_config=IngestionOcrConfig(enabled=True),
    )
    doc = loader.load(str(pdf))
    assert backend.calls == []  # 零页命中：MarkItDown 原文零退化
    assert doc.text == "# MarkItDown 全文\n\n正文足够长不影响判定"
    assert loader.last_engine == "markitdown"
    assert "ocr_applied" not in doc.metadata
    assert loader.last_ocr_stats["triggered_pages"] == []


def test_markitdown_hit_switches_to_pypdf_pages(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    pdf = _write_pdf(tmp_path / "md1.pdf", [
        lambda w: _add_text_page(w, _TEXT_PAGE),
        _add_scanned_page,
    ])
    _inject_fake_markitdown(monkeypatch, "# MarkItDown 整块输出（丢失第二页扫描内容）")
    backend = RecordingBackend({1: "扫描页补全正文"})
    loader = PdfLoader(
        images_root=str(tmp_path / "img"),
        engine="auto",
        ocr_backend=backend,
        ocr_config=IngestionOcrConfig(enabled=True),
    )
    doc = loader.load(str(pdf))
    assert backend.calls[0]["page_indices"] == [1]
    # 命中后整篇切逐页拼接（正常页取 pypdf 文本、扫描页取 OCR 文本）。
    assert _text_parts(doc.text) == [_TEXT_PAGE, "扫描页补全正文"]
    assert loader.last_engine == "pypdf"
    assert doc.metadata["ocr_pages"] == [2]


# ---------------------------------------------------------------------------
# D2：失败语义
# ---------------------------------------------------------------------------


def test_fallback_keeps_original_text_and_stats(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    pdf = _write_pdf(tmp_path / "fb.pdf", [_add_scanned_page, _add_scanned_page])
    failed = OcrBatchResult(
        failed_pages=[0, 1],
        errors=[OcrUnavailableError("sidecar unreachable")],
    )
    backend = RecordingBackend(result=failed)
    loader = _loader(backend)
    with caplog.at_level(logging.WARNING, logger="modular-rag.loader.pdf"):
        doc = loader.load(str(pdf))
    assert _text_parts(doc.text) == [""]  # 失败页保留原文本（占位符段已过滤）
    assert "ocr_applied" not in doc.metadata
    stats = loader.last_ocr_stats
    assert stats["failed_pages"] == [0, 1]
    assert stats["fallback_used"] is True
    assert stats["error"] == "OcrUnavailableError"
    assert any("fallback" in r.message for r in caplog.records)


def test_fail_mode_raises_first_error_and_stops(tmp_path: Path):
    pdf = _write_pdf(tmp_path / "fail.pdf", [_add_scanned_page, _add_scanned_page, _add_scanned_page])
    backend = RecordingBackend(texts={}, result=OcrBatchResult(
        pages=[OcrPageResult(page_index=0, text="第一页成功文本", confidence=0.9)],
        failed_pages=[1, 2],
        errors=[OcrTimeoutError("timeout"), OcrTimeoutError("second")],
    ))
    config = IngestionOcrConfig(enabled=True, on_error="fail", max_pages_per_request=2)
    loader = PdfLoader(
        images_root=str(tmp_path / "img"),
        engine="pypdf",
        ocr_backend=backend,
        ocr_config=config,
    )
    with pytest.raises(OcrTimeoutError, match="timeout"):
        loader.load(str(pdf))
    # stop_on_error 传递给后端；统计已记录（供 trace / 版本推导）。
    assert backend.calls[0]["stop_on_error"] is True
    stats = loader.last_ocr_stats
    assert stats["error"] == "OcrTimeoutError"
    assert stats["fallback_used"] is True


def test_partial_batch_failure_fallback_backfills_succeeded(tmp_path: Path):
    pdf = _write_pdf(tmp_path / "partial.pdf", [_add_scanned_page] * 6)
    result = OcrBatchResult(
        pages=[
            OcrPageResult(page_index=0, text="批一页零", confidence=0.9),
            OcrPageResult(page_index=1, text="批一页一", confidence=0.8),
            OcrPageResult(page_index=4, text="批三页四", confidence=0.7),
            OcrPageResult(page_index=5, text="批三页五", confidence=None),
        ],
        failed_pages=[2, 3],
        errors=[OcrTimeoutError("batch 2 timeout")],
    )
    backend = RecordingBackend(result=result)
    loader = _loader(backend, max_pages_per_request=2)
    doc = loader.load(str(pdf))
    parts = _text_parts(doc.text)
    assert parts[0] == "批一页零"
    assert parts[1] == "批一页一"
    assert parts[2] == ""  # 失败页保留原文本
    assert parts[3] == ""
    assert parts[4] == "批三页四"
    assert parts[5] == "批三页五"
    assert doc.metadata["ocr_pages"] == [1, 2, 5, 6]
    assert doc.metadata["ocr_avg_confidence"] == pytest.approx(0.8)  # (0.9+0.8+0.7)/3
    stats = loader.last_ocr_stats
    assert stats["failed_pages"] == [2, 3]
    assert stats["fallback_used"] is True
    assert stats["succeeded_pages"] == [0, 1, 4, 5]


# ---------------------------------------------------------------------------
# 管线衔接辅助（D9：trace 脱敏与 parser_version 推导）
# ---------------------------------------------------------------------------


def test_ocr_trace_details_is_sanitized():
    from ingestion.pipeline import IngestionPipeline

    class _StubLoader:
        last_ocr_stats = {
            "triggered_pages": [0, 1],
            "succeeded_pages": [0],
            "failed_pages": [1],
            "fallback_used": True,
            "error": "OcrTimeoutError",
            "elapsed_ms": 12.5,
        }

    details = IngestionPipeline._ocr_trace_details(_StubLoader())
    assert details == {
        "triggered": 2,
        "succeeded": 1,
        "failed": 1,
        "fallback_used": True,
        "error": "OcrTimeoutError",
        "elapsed_ms": 12.5,
    }
    assert IngestionPipeline._ocr_trace_details(types.SimpleNamespace()) is None


def test_parser_loader_name_suffixes():
    from ingestion.pipeline import IngestionPipeline

    class _PdfLoaderStub:
        pass

    _PdfLoaderStub.__name__ = "PdfLoader"
    loader = _PdfLoaderStub()
    assert IngestionPipeline._parser_loader_name(loader) == "PdfLoader"
    loader.last_ocr_stats = {"triggered_pages": [1], "failed_pages": []}
    assert IngestionPipeline._parser_loader_name(loader) == "PdfLoader+ocr"
    loader.last_ocr_stats = {"triggered_pages": [1], "failed_pages": [1]}
    assert IngestionPipeline._parser_loader_name(loader) == "PdfLoader+ocr_fallback"
    loader.last_ocr_stats = {"triggered_pages": [], "failed_pages": []}
    assert IngestionPipeline._parser_loader_name(loader) == "PdfLoader"
    assert IngestionPipeline._parser_loader_name(None) is None
