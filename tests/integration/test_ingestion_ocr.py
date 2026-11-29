"""OCR4：扫描件 PDF OCR 兜底端到端离线集成（PDF_SCAN_OCR_FALLBACK_SPEC §4）。

完整 ``IngestionPipeline``（全真实组件：tmp Chroma / BM25 JSON / SQLite 历史表）
+ 工厂注册的 ``FakeOcrBackend``（零网络、零 sidecar、零真实模型）：

- 扫描件 PDF 摄取后 chunk 非空、写入真实 Chroma 无空 list 报错、
  BM25 查询命中 OCR 补全正文、trace ``load`` 阶段记脱敏 ``ocr`` 统计；
- ``on_error=fail`` 写入历史表 ``failed_stage="load"``（支撑 ``--retry-failed``）；
- ``on_error=fallback`` 降级后历史表 ``parser_version`` 为 ``PdfLoader+ocr_fallback``，
  成功补全为 ``PdfLoader+ocr``；
- ``ocr.enabled=false``（默认）时扫描件行为与基线一致（零 OCR 键、零 trace 打点）。

扫描页 fixture 复用 ``tests/unit/test_pdf_loader_ocr.py`` 的 pypdf 即时生成
helpers（零 Pillow、不入库二进制）。
"""

from __future__ import annotations

import json
from pathlib import Path
from textwrap import dedent

import pytest

from core.settings import load_settings
from core.trace.trace_context import TraceContext
from ingestion import IngestionPipeline, IngestionPipelineError
from ingestion.embedding import BatchProcessor, DenseEncoder, SparseEncoder
from ingestion.storage import BM25Indexer, ImageStorage, VectorUpserter
from libs.loader.file_integrity import SQLiteIntegrityChecker
from libs.ocr.base_ocr import OcrUnavailableError
from libs.ocr.fake_backend import FakeOcrBackend
from libs.ocr.ocr_factory import OcrFactory
from libs.vector_store.chroma_store import ChromaStore
from tests.unit.test_ingestion_pipeline import FakeEmbedding
from tests.unit.test_pdf_loader_ocr import (
    _TEXT_PAGE,
    _add_scanned_page,
    _add_text_page,
    _write_pdf,
)

# BM25 查询用的独特 ASCII 词（出现在 fake OCR 文本中；BM25 分词后可命中）。
_OCR_TOKEN = "zetaocr"


# ---------------------------------------------------------------------------
# 组装工具
# ---------------------------------------------------------------------------


def _yaml(tmp_path: Path, *, ocr_block: str = "") -> str:
    base = dedent(
        f"""\
        llm:
          provider: azure
          model: gpt-4o
        embedding:
          provider: openai
          model: text-embedding-3-small
        vision_llm:
          provider: azure
          model: gpt-4o
        vector_store:
          backend: chroma
          persist_path: {tmp_path / "db" / "chroma"}
        retrieval:
          sparse_backend: bm25
          fusion_algorithm: rrf
        rerank:
          backend: none
        evaluation:
          backends: [custom]
        splitter:
          provider: recursive
          chunk_size: 90
          chunk_overlap: 10
        ingestion:
          chunk_refiner:
            use_llm: false
          metadata_enricher:
            use_llm: false
          image_captioner:
            enabled: false
          batch_size: 2
        """
    )
    # ocr_block 自带 ``  ocr:`` 起始缩进，直接拼在 ingestion 子节之后
    # （不能放进 dedent 的 f-string 内插值：多行块 continuation 行不会被加前缀，
    #  dedend 公共缩进计算会被打乱导致 YAML 解析失败）。
    return base + ocr_block


def _ocr_block(**overrides: str) -> str:
    """生成 ``ingestion.ocr`` YAML 块（2 空格缩进对齐 ingestion 子节）。"""
    fields = {
        "enabled": "true",
        "backend": "fake",
        "api_token": "test-token-ocr",
        **overrides,
    }
    lines = ["  ocr:"]
    lines += [f"    {key}: {value}" for key, value in fields.items()]
    return "\n".join(lines)


def _build_ocr_pipeline(tmp_path: Path, *, ocr_block: str = ""):
    """全真实组件 pipeline：真实 PdfLoader 路由 + tmp Chroma / BM25 / SQLite。"""
    settings_path = tmp_path / "settings.yaml"
    settings_path.write_text(_yaml(tmp_path, ocr_block=ocr_block), encoding="utf-8")
    settings = load_settings(settings_path)

    store = ChromaStore(settings.vector_store, collection="ocr_it")
    bm25 = BM25Indexer(settings, index_path=tmp_path / "db" / "bm25" / "index.json")
    integrity = SQLiteIntegrityChecker(db_path=tmp_path / "db" / "ingestion_history.db")
    image_storage = ImageStorage(
        images_root=str(tmp_path / "images"),
        db_path=str(tmp_path / "db" / "image_index.db"),
    )
    pipeline = IngestionPipeline(
        settings,
        integrity_checker=integrity,
        dense_encoder=DenseEncoder(settings, FakeEmbedding()),
        sparse_encoder=SparseEncoder(settings),
        batch_processor=BatchProcessor(settings),
        bm25_indexer=bm25,
        vector_upserter=VectorUpserter(settings, store=store),
        image_storage=image_storage,
    )
    return pipeline, store, bm25, integrity, settings


def _install_fake_backend(monkeypatch: pytest.MonkeyPatch, **fake_kwargs) -> None:
    """把工厂 ``fake`` 路由替换为带配置文本/异常的构造（测试结束自动还原）。"""

    def ctor(config, **_kwargs):
        return FakeOcrBackend(config, **fake_kwargs)

    monkeypatch.setitem(OcrFactory._registry, "fake", ctor)


def _load_stage_details(trace: TraceContext) -> dict:
    data = trace.to_dict()
    loads = [
        s for s in data["stages"]
        if s.get("stage") == "load" and s.get("method") == "pipeline"
    ]
    assert loads, "trace missing pipeline load stage"
    return loads[0]["details"]


# ---------------------------------------------------------------------------
# happy path：回填 + Chroma / BM25 / 历史表 / trace 脱敏
# ---------------------------------------------------------------------------


def test_scanned_pdf_ocr_end_to_end_backfill_and_query_hit(tmp_path, monkeypatch):
    _install_fake_backend(
        monkeypatch,
        texts={0: f"Recovered page body with {_OCR_TOKEN} keyword for retrieval."},
        confidence=0.9,
    )
    pdf = _write_pdf(tmp_path / "scan.pdf", [
        _add_scanned_page,
        lambda w: _add_text_page(w, _TEXT_PAGE),
    ])
    pipeline, store, bm25, integrity, _settings = _build_ocr_pipeline(
        tmp_path, ocr_block=_ocr_block()
    )

    trace = TraceContext(trace_type="ingestion")
    result = pipeline.run(str(pdf), collection="docs", trace=trace)

    assert result.status == "success"
    assert result.chunks > 0

    # Chroma（真实嵌入式实例）：upsert 无空 list 报错，chunk 非空且继承 D8 metadata。
    records = store.get_by_metadata({"collection": "docs"})
    assert records
    assert any(_OCR_TOKEN in r["text"] for r in records)
    assert all(r["text"].strip() for r in records)
    meta = records[0]["metadata"]
    assert meta["ocr_applied"] is True
    assert meta["ocr_pages"] == [1]
    assert meta["ocr_engine"] == "fake"
    assert meta["ocr_avg_confidence"] == pytest.approx(0.9)

    # BM25：重载索引后按关键词查询命中 OCR 补全正文（chunk_id 与 Chroma 一致）。
    reloaded = BM25Indexer(index_path=tmp_path / "db" / "bm25" / "index.json").load()
    hits = reloaded.query([_OCR_TOKEN], top_k=5)
    assert hits
    chroma_ids = {r["id"] for r in records}
    assert all(h["chunk_id"] in chroma_ids for h in hits)

    # 历史表：成功补全记 PdfLoader+ocr（D9②，无失败页）。
    record = integrity.get_record(str(pdf), "docs")
    assert record is not None
    assert record["status"] == "success"
    assert record["parser_version"] == "PdfLoader+ocr"
    assert record["failed_stage"] is None

    # trace：load 阶段 ocr 统计脱敏（无 token / URL / 正文）。
    ocr_details = _load_stage_details(trace)["ocr"]
    assert ocr_details["triggered"] == 1
    assert ocr_details["succeeded"] == 1
    assert ocr_details["failed"] == 0
    assert ocr_details["fallback_used"] is False
    blob = json.dumps(trace.to_dict(), ensure_ascii=False)
    assert "test-token-ocr" not in blob
    assert "127.0.0.1" not in blob
    assert _OCR_TOKEN not in blob


# ---------------------------------------------------------------------------
# on_error=fail：抛 load 失败并落历史表 failed_stage（支撑 --retry-failed）
# ---------------------------------------------------------------------------


def test_on_error_fail_records_failed_stage(tmp_path, monkeypatch):
    _install_fake_backend(monkeypatch, error=OcrUnavailableError("sidecar unreachable"))
    pdf = _write_pdf(tmp_path / "fail.pdf", [_add_scanned_page, _add_scanned_page])
    pipeline, _store, _bm25, integrity, _settings = _build_ocr_pipeline(
        tmp_path, ocr_block=_ocr_block(on_error="fail")
    )

    with pytest.raises(IngestionPipelineError) as exc_info:
        pipeline.run(str(pdf), collection="docs", trace=TraceContext(trace_type="ingestion"))
    assert exc_info.value.stage == "load"

    record = integrity.get_record(str(pdf), "docs")
    assert record is not None
    assert record["status"] == "failed"
    assert record["failed_stage"] == "load"
    # 历史表 error_msg 记管线包装后的消息（含底层 OCR 异常原因）。
    assert "sidecar unreachable" in record["error_msg"]


# ---------------------------------------------------------------------------
# on_error=fallback（默认）：降级不阻塞摄取，历史表留 ocr_fallback 标记
# ---------------------------------------------------------------------------


def test_on_error_fallback_marks_parser_version_and_skips_ocr_keys(tmp_path, monkeypatch):
    _install_fake_backend(monkeypatch, error=OcrUnavailableError("sidecar unreachable"))
    pdf = _write_pdf(tmp_path / "fallback.pdf", [_add_scanned_page, _add_scanned_page])
    pipeline, store, _bm25, integrity, _settings = _build_ocr_pipeline(
        tmp_path, ocr_block=_ocr_block()  # 默认 on_error: fallback
    )

    result = pipeline.run(str(pdf), collection="docs", trace=TraceContext(trace_type="ingestion"))

    assert result.status == "success"
    # 降级：失败页保留原文本，不写任何 OCR 键（不向 Chroma 写空 list）。
    records = store.get_by_metadata({"collection": "docs"})
    assert records
    assert all("ocr_applied" not in r["metadata"] for r in records)

    # 历史表：降级标记可查询（D9②），供启动 sidecar 后 --force 补跑。
    record = integrity.get_record(str(pdf), "docs")
    assert record is not None
    assert record["status"] == "success"
    assert record["parser_version"] == "PdfLoader+ocr_fallback"


def test_on_error_fallback_trace_records_fallback_used(tmp_path, monkeypatch):
    _install_fake_backend(monkeypatch, error=OcrUnavailableError("sidecar unreachable"))
    pdf = _write_pdf(tmp_path / "fallback2.pdf", [_add_scanned_page])
    pipeline, _store, _bm25, _integrity, _settings = _build_ocr_pipeline(
        tmp_path, ocr_block=_ocr_block()
    )

    trace = TraceContext(trace_type="ingestion")
    pipeline.run(str(pdf), collection="docs", trace=trace)

    ocr_details = _load_stage_details(trace)["ocr"]
    assert ocr_details["fallback_used"] is True
    assert ocr_details["failed"] == 1
    assert ocr_details["error"] == "OcrUnavailableError"
    blob = json.dumps(trace.to_dict(), ensure_ascii=False)
    assert "sidecar unreachable" not in blob  # 异常消息不进 trace（仅类名）
    assert "test-token-ocr" not in blob


# ---------------------------------------------------------------------------
# enabled=false（默认）：扫描件行为与基线一致
# ---------------------------------------------------------------------------


def test_ocr_disabled_matches_baseline_behavior(tmp_path):
    pdf = _write_pdf(tmp_path / "disabled.pdf", [_add_scanned_page, _add_scanned_page])
    pipeline, store, _bm25, integrity, _settings = _build_ocr_pipeline(tmp_path)

    trace = TraceContext(trace_type="ingestion")
    result = pipeline.run(str(pdf), collection="docs", trace=trace)

    assert result.status == "success"
    records = store.get_by_metadata({"collection": "docs"})
    assert records
    assert all("ocr_applied" not in r["metadata"] for r in records)

    # 基线 parser_version（PdfLoader），trace load 阶段无 ocr 子字典。
    record = integrity.get_record(str(pdf), "docs")
    assert record is not None
    assert record["parser_version"] == "PdfLoader"
    assert "ocr" not in _load_stage_details(trace)
