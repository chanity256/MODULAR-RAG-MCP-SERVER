"""空文本 chunk 防御单测（ingestion-empty-content-guard 家族，LB1 实证驱动）。

复现路径：PDF 页脚裸页码（如 ``"56"``）独占一个 chunk 时，ChunkRefiner 的
页噪声规则把整行剔除、chunk 文本变空串；空 chunk 传到 embed 会被
``openai_embedding._prepare_texts`` 以 ``texts[i] must be non-empty string``
拒绝，整个文件摄取失败。

防御：pipeline 在 transform 之后、encode 之前统一丢弃空白 chunk，
trace 记录 ``empty_dropped`` 计数，正常 chunk 不受影响。

纯离线：fake embedding / fake vector store / 真 ChunkRefiner（规则模式），
零网络、零真实模型。
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from core.settings import load_settings
from ingestion.embedding import BatchProcessor, DenseEncoder, SparseEncoder
from ingestion.pipeline import IngestionPipeline
from ingestion.storage import BM25Indexer, ImageStorage, VectorUpserter
from libs.embedding.base_embedding import BaseEmbedding
from libs.loader.base_loader import BaseLoader
from libs.loader.file_integrity import SQLiteIntegrityChecker
from libs.vector_store.base_vector_store import BaseVectorStore, QueryResult, VectorRecord

_YAML = yaml.safe_dump(
    {
        "llm": {"provider": "openai", "model": "fake"},
        "embedding": {"provider": "fake", "model": "fake-embed"},
        "vision_llm": {"provider": "azure", "model": "fake-vision"},
        "vector_store": {"backend": "chroma"},
        "retrieval": {"sparse_backend": "bm25", "fusion_algorithm": "rrf"},
        "rerank": {"backend": "none"},
        "evaluation": {"backends": ["custom"]},
        "splitter": {"provider": "recursive", "chunk_size": 90, "chunk_overlap": 10},
        "ingestion": {
            "chunk_refiner": {"use_llm": False},
            "metadata_enricher": {"use_llm": False},
            "image_captioner": {"enabled": False},
            "batch_size": 2,
        },
    }
)

_P1 = "This is the first substantive paragraph about retrieval quality and ranking."
_P2 = "Second paragraph discusses dense and sparse hybrid retrieval fusion details."
_P3 = "Third paragraph wraps up with evaluation metrics and benchmark methodology."
# 裸页码行：ChunkRefiner._is_page_noise 整行命中，规则清洗后 chunk 文本变空。
_PAGE_NO = "56"
_DOC_TEXT = "\n\n".join([_P1, _P2, _PAGE_NO, _P3])


class FakeEmbedding(BaseEmbedding):
    def __init__(self) -> None:
        self.seen_texts: list[list[str]] = []

    @property
    def dimension(self) -> int:
        return 8

    def embed(self, texts, *, trace=None, **kwargs):
        texts = list(texts)
        self.seen_texts.append(texts)
        return [
            [round(int(hashlib.sha256(t.encode()).hexdigest()[i * 2 : i * 2 + 2], 16) % 97 / 97.0, 6)
             for i in range(8)]
            for t in texts
        ]


class FakeVectorStore(BaseVectorStore):
    def __init__(self) -> None:
        self.records: dict[str, VectorRecord] = {}

    def upsert(self, records, *, trace=None, **kwargs) -> int:
        records = list(records)
        for record in records:
            self.records[record.id] = record
        return len(records)

    def query(self, vector, top_k=10, *, filters=None, trace=None, **kwargs):
        results = sorted(self.records.values(), key=lambda r: r.id)[:top_k]
        return [QueryResult(id=r.id, score=1.0, text=r.text, metadata=r.metadata) for r in results]

    def get_by_ids(self, ids, *, trace=None, **kwargs):
        return [
            {"id": r.id, "text": r.text, "metadata": dict(r.metadata)}
            for r in (self.records.get(i) for i in dict.fromkeys(ids))
            if r is not None
        ]

    def delete_by_metadata(self, filters, *, trace=None, **kwargs):
        if not isinstance(filters, dict) or not filters:
            raise ValueError("filters must be a non-empty dict (refuse to wipe all)")
        dropped = [rid for rid, rec in self.records.items()
                   if all(rec.metadata.get(k) == v for k, v in filters.items())]
        for rid in dropped:
            del self.records[rid]
        return len(dropped)

    def get_by_metadata(self, filters=None, *, trace=None, **kwargs):
        records = [
            {"id": r.id, "text": r.text, "metadata": dict(r.metadata)}
            for r in self.records.values()
            if not filters or all(r.metadata.get(k) == v for k, v in filters.items())
        ]
        return sorted(records, key=lambda r: r["id"])

    def get_collection_stats(self, *, trace=None, **kwargs):
        return {"name": "fake", "chunk_count": len(self.records),
                "document_count": 0, "collections": []}


class PageNumberLoader(BaseLoader):
    """可控 loader：正文段 + 独占 chunk 的裸页码行。"""

    def load(self, path: str):
        data = Path(path).read_bytes()
        doc_hash = hashlib.sha256(data).hexdigest()
        from core.types import Document

        return Document(
            id=doc_hash,
            text=_DOC_TEXT,
            metadata={"source_path": path, "doc_type": "fake", "sha256": doc_hash},
        )


def _build_pipeline(tmp_path: Path, loader: BaseLoader):
    settings_path = tmp_path / "settings.yaml"
    settings_path.write_text(_YAML, encoding="utf-8")
    settings = load_settings(settings_path)
    embedding = FakeEmbedding()
    store = FakeVectorStore()
    bm25 = BM25Indexer(settings, index_path=tmp_path / "db" / "bm25" / "index.json")
    integrity = SQLiteIntegrityChecker(db_path=tmp_path / "db" / "ingestion_history.db")
    image_storage = ImageStorage(
        images_root=str(tmp_path / "images"),
        db_path=str(tmp_path / "db" / "image_index.db"),
    )
    pipeline = IngestionPipeline(
        settings,
        integrity_checker=integrity,
        loader=loader,
        dense_encoder=DenseEncoder(settings, embedding),
        sparse_encoder=SparseEncoder(settings),
        batch_processor=BatchProcessor(settings),
        bm25_indexer=bm25,
        vector_upserter=VectorUpserter(settings, store=store),
        image_storage=image_storage,
    )
    return pipeline, store, embedding, integrity


def test_page_number_chunk_dropped_and_ingest_succeeds(tmp_path):
    """裸页码 chunk 被 Refiner 清空后应被丢弃，摄取整体成功且向量库无空文本。"""
    source = tmp_path / "sample.pdf"
    source.write_bytes(b"page-number-noise-doc-v1")
    loader = PageNumberLoader()
    pipeline, store, embedding, integrity = _build_pipeline(tmp_path, loader)

    result = pipeline.run(str(source), collection="docs")

    assert result.status == "success"
    # 4 个 split chunk（3 段 + 1 裸页码）→ 页码 chunk 被清空丢弃，余 3。
    assert result.chunks == 3
    assert len(store.records) == 3
    texts = [r.text for r in store.records.values()]
    assert all(t.strip() for t in texts), "向量库不得存入空白 chunk"
    assert not any(t.strip() == "56" for t in texts)
    # embed 收到的批次里没有任何空串 / 空白串。
    assert all(t.strip() for batch in embedding.seen_texts for t in batch)
    assert integrity.should_skip(result.doc_hash) is True


def test_normal_chunks_unaffected_by_guard(tmp_path):
    """无噪声文档：guard 零干预，chunk 数与内容与无 guard 时一致。"""
    source = tmp_path / "clean.pdf"
    source.write_bytes(b"clean-doc-bytes-v1")
    loader = PageNumberLoader()
    # 直接改 loader 的文本为无页码版本
    original_load = loader.load

    def clean_load(path: str):
        from core.types import Document

        data = Path(path).read_bytes()
        doc_hash = hashlib.sha256(data).hexdigest()
        return Document(
            id=doc_hash,
            text="\n\n".join([_P1, _P2, _P3]),
            metadata={"source_path": path, "doc_type": "fake", "sha256": doc_hash},
        )

    loader.load = clean_load  # type: ignore[method-assign]
    pipeline, store, embedding, _ = _build_pipeline(tmp_path, loader)

    result = pipeline.run(str(source), collection="docs")

    assert result.status == "success"
    assert result.chunks == 3
    assert len(store.records) == 3
    texts = {r.text.strip() for r in store.records.values()}
    assert {_P1, _P2, _P3} <= texts
