"""OCR2: PaddleOcrHttpBackend 分批切片 / 错误映射 / 体积保护（离线，MockTransport）。

PDF_SCAN_OCR_FALLBACK_SPEC §3.2.2 / §4：零网络、零 .venv-ocr，sidecar
以 ``httpx.MockTransport`` handler 注入；子 PDF 页数用 pypdf 实读核对。
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from pypdf import PdfReader, PdfWriter

from libs.ocr.base_ocr import (
    OcrResponseError,
    OcrTimeoutError,
    OcrUnavailableError,
)
from libs.ocr.fake_backend import FakeOcrBackend
from libs.ocr.http_backend import PaddleOcrHttpBackend
from libs.ocr.ocr_factory import OcrFactory

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "ocr" / "contract_ocr_pages_response.json"


def _config(**overrides):
    defaults = dict(
        enabled=True,
        backend="paddleocr_http",
        base_url="http://127.0.0.1:8586",
        api_token="secret-token",
        timeout_s=5.0,
        max_pages_per_request=10,
        dpi=200,
        lang="ch",
    )
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _make_pdf(tmp_path: Path, n_pages: int) -> Path:
    path = tmp_path / f"doc_{n_pages}.pdf"
    writer = PdfWriter()
    for _ in range(n_pages):
        writer.add_blank_page(width=200, height=200)
    with path.open("wb") as fh:
        writer.write(fh)
    return path


def _parse_multipart(request: httpx.Request) -> tuple[dict[str, str], bytes]:
    """轻量解析 httpx multipart 请求体，返回 (表单字段, file 字节)。"""
    content_type = request.headers["content-type"]
    boundary = content_type.split("boundary=")[1].strip().encode()
    body = request.read()
    fields: dict[str, str] = {}
    file_bytes = b""
    for part in body.split(b"--" + boundary):
        if b"\r\n\r\n" not in part:
            continue
        head, _, content = part.partition(b"\r\n\r\n")
        if content.endswith(b"\r\n"):
            content = content[:-2]
        head_text = head.decode("latin-1")
        if 'name="file"' in head_text:
            file_bytes = content
        else:
            for name in ("dpi", "lang"):
                if f'name="{name}"' in head_text:
                    fields[name] = content.decode("utf-8")
    return fields, file_bytes


class FakeSidecar:
    """记录请求并按脚本响应的 MockTransport handler。"""

    def __init__(self, responder=None):
        self.requests: list[httpx.Request] = []
        self._responder = responder

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self._responder is None:
            return httpx.Response(200, json={"engine": "paddleocr", "pages": []})
        return self._responder(len(self.requests), request)

    def file_page_counts(self) -> list[int]:
        counts = []
        for request in self.requests:
            _, file_bytes = _parse_multipart(request)
            counts.append(len(PdfReader(io.BytesIO(file_bytes)).pages))
        return counts


def _backend(handler, config=None, max_upload_bytes=50 * 1024 * 1024):
    return PaddleOcrHttpBackend(
        config or _config(),
        transport=httpx.MockTransport(handler),
        max_upload_bytes=max_upload_bytes,
    )


def test_batches_split_by_max_pages(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 5)
    sidecar = FakeSidecar(lambda seq, req: httpx.Response(
        200,
        json={
            "engine": "paddleocr",
            "pages": [
                {"slice_index": i, "text": f"batch{seq}-p{i}", "confidence": 0.9, "line_count": 1, "elapsed_ms": 1.0}
                for i in range(len(PdfReader(io.BytesIO(_parse_multipart(req)[1])).pages))
            ],
        },
    ))
    backend = _backend(sidecar, _config(max_pages_per_request=2))
    result = backend.ocr_pdf_pages(pdf, [0, 1, 2, 3, 4], dpi=200, lang="ch")
    # 5 页 / 每批 2 → 3 批，子 PDF 页数精确等于批大小。
    assert sidecar.file_page_counts() == [2, 2, 1]
    assert [p.page_index for p in result.pages] == [0, 1, 2, 3, 4]
    assert result.failed_pages == []
    assert result.errors == []
    assert result.engine == "paddleocr"


def test_bearer_header_and_form_fields(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 1)
    seen: dict[str, str] = {}

    def responder(seq: int, request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("authorization", "")
        fields, _ = _parse_multipart(request)
        seen["dpi"] = fields.get("dpi", "")
        seen["lang"] = fields.get("lang", "")
        return httpx.Response(200, json={"engine": "paddleocr", "pages": [
            {"slice_index": 0, "text": "hi", "confidence": 0.9, "line_count": 1, "elapsed_ms": 1.0}
        ]})

    sidecar = FakeSidecar(responder)
    result = _backend(sidecar, _config(dpi=150, lang="en")).ocr_pdf_pages(
        pdf, [0], dpi=150, lang="en"
    )
    assert result.pages[0].text == "hi"
    assert seen["auth"] == "Bearer secret-token"
    assert seen["dpi"] == "150"
    assert seen["lang"] == "en"


def test_slice_index_maps_back_to_original_indices(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 14)  # 请求非连续页索引，页必须真实存在
    sidecar = FakeSidecar(lambda seq, req: httpx.Response(
        200,
        json={
            "engine": "paddleocr",
            "pages": [
                {"slice_index": 0, "text": "zero", "confidence": 0.5, "line_count": 1, "elapsed_ms": 1.0},
                {"slice_index": 1, "text": "", "confidence": None, "line_count": 0, "elapsed_ms": 1.0},
                {"slice_index": 2, "text": "two", "confidence": 0.75, "line_count": 2, "elapsed_ms": 2.0},
                {"slice_index": 3, "text": "three", "confidence": 0.8, "line_count": 1, "elapsed_ms": 3.0},
            ],
        },
    ))
    result = _backend(sidecar).ocr_pdf_pages(pdf, [10, 11, 12, 13], dpi=200, lang="ch")
    assert [p.page_index for p in result.pages] == [10, 11, 12, 13]
    assert result.pages[1].text == "" and result.pages[1].confidence is None
    assert result.pages[2].confidence == pytest.approx(0.75)


def _respond_status(status: int):
    def responder(seq: int, request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, text="body")

    return responder


def test_unavailable_status_stops_remaining_batches(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 6)
    sidecar = FakeSidecar(_respond_status(401))
    result = _backend(sidecar, _config(max_pages_per_request=2)).ocr_pdf_pages(
        pdf, [0, 1, 2, 3, 4, 5], dpi=200, lang="ch"
    )
    assert len(sidecar.requests) == 1  # 首批 401 后剩余批次不再发送
    assert len(result.errors) == 1
    assert isinstance(result.errors[0], OcrUnavailableError)
    assert result.pages == []
    assert result.failed_pages == [0, 1, 2, 3, 4, 5]


@pytest.mark.parametrize("status", [401, 502, 503, 504])
def test_unavailable_status_codes(tmp_path: Path, status: int):
    pdf = _make_pdf(tmp_path, 2)
    sidecar = FakeSidecar(_respond_status(status))
    result = _backend(sidecar).ocr_pdf_pages(pdf, [0, 1], dpi=200, lang="ch")
    assert isinstance(result.errors[0], OcrUnavailableError)
    assert result.failed_pages == [0, 1]


def test_connect_error_is_unavailable(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 2)

    def responder(seq: int, request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    sidecar = FakeSidecar(responder)
    result = _backend(sidecar).ocr_pdf_pages(pdf, [0, 1], dpi=200, lang="ch")
    assert isinstance(result.errors[0], OcrUnavailableError)
    assert "connection refused" in str(result.errors[0])


def test_batch_level_errors_do_not_stop_following_batches(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 6)

    def responder(seq: int, request: httpx.Request) -> httpx.Response:
        if seq == 1:
            return httpx.Response(500, text="boom")
        if seq == 2:
            pages = [
                {"slice_index": 0, "text": "ok-2", "confidence": 0.9, "line_count": 1, "elapsed_ms": 1.0},
                {"slice_index": 1, "text": "ok-3", "confidence": 0.9, "line_count": 1, "elapsed_ms": 1.0},
            ]
            return httpx.Response(200, json={"engine": "paddleocr", "pages": pages})
        return httpx.Response(200, content=b"not-json")

    sidecar = FakeSidecar(responder)
    result = _backend(sidecar, _config(max_pages_per_request=2)).ocr_pdf_pages(
        pdf, [0, 1, 2, 3, 4, 5], dpi=200, lang="ch"
    )
    assert len(sidecar.requests) == 3  # 批级失败不影响后续批次
    assert [p.page_index for p in result.pages] == [2, 3]
    assert result.failed_pages == [0, 1, 4, 5]
    assert len(result.errors) == 2
    assert all(isinstance(e, OcrResponseError) for e in result.errors)


def test_timeout_is_batch_level(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 4)

    def responder(seq: int, request: httpx.Request) -> httpx.Response:
        if seq == 1:
            raise httpx.ConnectTimeout("timed out")
        return httpx.Response(200, json={"engine": "paddleocr", "pages": [
            {"slice_index": 0, "text": "t", "confidence": 0.9, "line_count": 1, "elapsed_ms": 1.0},
            {"slice_index": 1, "text": "t", "confidence": 0.9, "line_count": 1, "elapsed_ms": 1.0},
        ]})

    sidecar = FakeSidecar(responder)
    result = _backend(sidecar, _config(max_pages_per_request=2)).ocr_pdf_pages(
        pdf, [0, 1, 2, 3], dpi=200, lang="ch"
    )
    assert isinstance(result.errors[0], OcrTimeoutError)
    assert len(sidecar.requests) == 2
    assert result.failed_pages == [0, 1]
    assert [p.page_index for p in result.pages] == [2, 3]


def test_page_count_mismatch_is_response_error(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 2)
    sidecar = FakeSidecar(lambda seq, req: httpx.Response(
        200,
        json={"engine": "paddleocr", "pages": [
            {"slice_index": 0, "text": "t", "confidence": 0.9, "line_count": 1, "elapsed_ms": 1.0}
        ]},
    ))
    result = _backend(sidecar).ocr_pdf_pages(pdf, [0, 1], dpi=200, lang="ch")
    assert isinstance(result.errors[0], OcrResponseError)
    assert "expected 2" in str(result.errors[0])


def test_slice_index_mismatch_is_response_error(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 2)
    sidecar = FakeSidecar(lambda seq, req: httpx.Response(
        200,
        json={"engine": "paddleocr", "pages": [
            {"slice_index": 1, "text": "t", "confidence": 0.9, "line_count": 1, "elapsed_ms": 1.0},
            {"slice_index": 0, "text": "t", "confidence": 0.9, "line_count": 1, "elapsed_ms": 1.0},
        ]},
    ))
    result = _backend(sidecar).ocr_pdf_pages(pdf, [0, 1], dpi=200, lang="ch")
    assert isinstance(result.errors[0], OcrResponseError)


def test_stop_on_error_stops_at_first_batch_failure(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 6)
    sidecar = FakeSidecar(_respond_status(500))
    result = _backend(sidecar, _config(max_pages_per_request=2)).ocr_pdf_pages(
        pdf, [0, 1, 2, 3, 4, 5], dpi=200, lang="ch", stop_on_error=True
    )
    assert len(sidecar.requests) == 1
    assert result.failed_pages == [0, 1, 2, 3, 4, 5]
    assert isinstance(result.errors[0], OcrResponseError)


def test_oversized_batch_reslices_per_page(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 4)
    # 取「单页子 PDF 与双页子 PDF」之间的阈值，迫使整批超限、单页放行。
    single = PaddleOcrHttpBackend(_config())._slice_pages(pdf, [[0]])[0]
    pair = PaddleOcrHttpBackend(_config())._slice_pages(pdf, [[0, 1]])[0]
    limit = (len(single) + len(pair)) // 2
    sidecar = FakeSidecar(lambda seq, req: httpx.Response(
        200,
        json={
            "engine": "paddleocr",
            "pages": [
                {"slice_index": 0, "text": f"r{seq}", "confidence": 0.9, "line_count": 1, "elapsed_ms": 1.0}
            ],
        },
    ))
    result = _backend(sidecar, _config(max_pages_per_request=4), max_upload_bytes=limit).ocr_pdf_pages(
        pdf, [0, 1, 2, 3], dpi=200, lang="ch"
    )
    assert sidecar.file_page_counts() == [1, 1, 1, 1]
    assert [p.page_index for p in result.pages] == [0, 1, 2, 3]
    assert result.failed_pages == []


def test_single_page_over_limit_fails_without_request(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 2)
    sidecar = FakeSidecar(lambda seq, req: httpx.Response(200, json={"engine": "paddleocr", "pages": []}))
    result = _backend(sidecar, max_upload_bytes=1).ocr_pdf_pages(pdf, [0, 1], dpi=200, lang="ch")
    assert sidecar.requests == []
    assert result.pages == []
    assert result.failed_pages == [0, 1]
    assert len(result.errors) == 2
    assert all("upload limit" in str(e) for e in result.errors)


def test_error_messages_never_contain_token(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 4)

    def responder(seq: int, request: httpx.Request) -> httpx.Response:
        if seq == 1:
            return httpx.Response(401, text="unauthorized")
        raise httpx.ConnectTimeout("timed out")

    sidecar = FakeSidecar(responder)
    result = _backend(sidecar, _config(max_pages_per_request=2)).ocr_pdf_pages(
        pdf, [0, 1, 2, 3], dpi=200, lang="ch"
    )
    assert result.errors
    for err in result.errors:
        assert "secret-token" not in str(err)


def test_contract_fixture_consumed(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 10)  # 请求页 [7, 8, 9] 须真实存在
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    sidecar = FakeSidecar(lambda seq, req: httpx.Response(200, json=payload))
    result = _backend(sidecar).ocr_pdf_pages(pdf, [7, 8, 9], dpi=200, lang="ch")
    assert [p.page_index for p in result.pages] == [7, 8, 9]
    assert result.pages[2].text == ""
    assert result.pages[2].confidence is None
    assert result.pages[0].confidence == pytest.approx(0.9412)
    assert result.engine == "paddleocr"


def test_empty_page_indices_sends_nothing(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 1)
    sidecar = FakeSidecar(lambda seq, req: httpx.Response(200, json={"engine": "paddleocr", "pages": []}))
    result = _backend(sidecar).ocr_pdf_pages(pdf, [], dpi=200, lang="ch")
    assert sidecar.requests == []
    assert result.pages == []
    assert result.failed_pages == []
    assert result.errors == []


def test_corrupt_source_pdf_is_response_error(tmp_path: Path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    sidecar = FakeSidecar(lambda seq, req: httpx.Response(200, json={"engine": "paddleocr", "pages": []}))
    result = _backend(sidecar).ocr_pdf_pages(bad, [0], dpi=200, lang="ch")
    assert isinstance(result.errors[0], OcrResponseError)
    assert sidecar.requests == []


def test_factory_disabled_returns_none_zero_io(tmp_path: Path):
    settings = SimpleNamespace(
        ingestion=SimpleNamespace(ocr=_config(enabled=False))
    )
    assert OcrFactory.create(settings) is None


def test_factory_routes_registered_backends(tmp_path: Path):
    settings = SimpleNamespace(ingestion=SimpleNamespace(ocr=_config()))
    backend = OcrFactory.create(settings)
    assert isinstance(backend, PaddleOcrHttpBackend)
    assert OcrFactory.is_registered("paddleocr_http")
    assert OcrFactory.is_registered("fake")

    fake_settings = SimpleNamespace(
        ingestion=SimpleNamespace(ocr=_config(backend="fake"))
    )
    assert isinstance(OcrFactory.create(fake_settings), FakeOcrBackend)


def test_factory_unknown_backend_raises(tmp_path: Path):
    from libs.ocr.ocr_factory import OcrBackendRouteError

    settings = SimpleNamespace(
        ingestion=SimpleNamespace(ocr=_config(backend="nope"))
    )
    with pytest.raises(OcrBackendRouteError, match="nope"):
        OcrFactory.create(settings)


def test_fake_backend_texts_and_error_injection(tmp_path: Path):
    pdf = _make_pdf(tmp_path, 3)
    fake = FakeOcrBackend(texts={1: "ocr text"}, confidence=0.87)
    result = fake.ocr_pdf_pages(pdf, [0, 1, 2], dpi=200, lang="ch")
    assert [p.text for p in result.pages] == ["", "ocr text", ""]
    assert all(p.confidence == 0.87 for p in result.pages)

    failing = FakeOcrBackend(error=OcrTimeoutError("boom"), error_pages=[1])
    result = failing.ocr_pdf_pages(pdf, [0, 1, 2], dpi=200, lang="ch")
    assert [p.page_index for p in result.pages] == [0, 2]
    assert result.failed_pages == [1]
    assert isinstance(result.errors[0], OcrTimeoutError)

    global_fail = FakeOcrBackend(error=OcrUnavailableError("down"))
    result = global_fail.ocr_pdf_pages(pdf, [0, 1], dpi=200, lang="ch")
    assert result.pages == []
    assert result.failed_pages == [0, 1]
