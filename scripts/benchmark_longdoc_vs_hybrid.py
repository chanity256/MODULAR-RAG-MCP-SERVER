"""LongDoc vs Hybrid 生产对比评测运行器（LONGDOC_HYBRID_BENCHMARK_SPEC §3，LB2）。

只读旁路：Chat 同源的两个检索适配器（``HybridChatRetriever(QueryService)`` /
``TreeChatRetriever(PageIndexHttpBackend)``）+ 同一 ``AnswerGenerator``；
不改 ``src/`` 检索算法、不改 ``config/settings.yaml`` 默认值、不碰
``EvalRunner`` / ``evaluate.py`` / ``EvaluationService``（D8）。

门控：默认不触网；只有 ``RAG_BENCHMARK_LIVE=1`` 才允许真实运行，
否则必须 ``--dry-run``（fake 后端，零网络零真实模型）。

对照组（§3.3）：``Hybrid-Prod`` / ``Hybrid-NoRerank``（必跑）/ 
``Hybrid-BudgetMatched``（按 LongDoc 平均上下文字符数放大
``max_context_chunks`` / ``top_k_final`` / ``top_m``，全部进程内覆盖）/ 
``LongDoc-Prod``（sidecar 严格串行）。

指标（§3.4 ①②④层；③层盲审在 LB3）：``Span Recall@K``（min(K, |gold|)
归一）、``Evidence Precision@K``、``Full-Evidence Recall``（仅 |gold| ≤ K）、
``MRR``、``Unmappable Rate``、上下文效率、分阶段延迟（trace.stages）与 token。

产物：``cache/benchmarks/<run_id>/``（records.jsonl 逐题明细 + summary.json
聚合 + config_snapshot + meta.json 版本记录）。

页/行回溯（§3.5 ``PageSpanMapper``）：按 ``chunk_id`` 离线重放
Loader + DocumentChunker（确定性、零 LLM），hash 复算自校验，PDF 按
pypdf 分页边界换算页号、MD 映射行号；重放/定位失败计入 Unmappable Rate。
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import statistics
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from core.project_root import resolve_project_root
from core.settings import load_settings  # noqa: E402
from core.trace.trace_context import TraceContext  # noqa: E402
from core.types import RetrievalResult  # noqa: E402

__all__ = [
    "GROUP_HYBRID_PROD",
    "GROUP_HYBRID_NORERANK",
    "GROUP_HYBRID_BUDGET",
    "GROUP_LONGDOC_PROD",
    "GATED_GROUPS",
    "HYBRID_GROUPS",
    "PageSpanMapper",
    "evaluate_retrieval",
    "spans_hit",
    "evidence_span",
    "run_benchmark",
    "main",
]

GROUP_HYBRID_PROD = "Hybrid-Prod"
GROUP_HYBRID_NORERANK = "Hybrid-NoRerank"
GROUP_HYBRID_BUDGET = "Hybrid-BudgetMatched"
GROUP_LONGDOC_PROD = "LongDoc-Prod"
HYBRID_GROUPS = (GROUP_HYBRID_PROD, GROUP_HYBRID_NORERANK, GROUP_HYBRID_BUDGET)
GATED_GROUPS = (GROUP_HYBRID_PROD, GROUP_HYBRID_NORERANK, GROUP_HYBRID_BUDGET, GROUP_LONGDOC_PROD)
DEFAULT_COLLECTION = "knowledge_hub"
# 断网/服务不可用熔断阈值：连续单元格失败达到该数即停止本轮（剩余留给续跑重试）
ERROR_CIRCUIT_BREAK = 5


# ---------------------------------------------------------------------------
# Span 语义与指标（纯函数，§3.4 ①）
# ---------------------------------------------------------------------------


def _span_file(span: dict[str, Any]) -> str:
    """Span 文件键统一取 basename（语料按套件拍平/官方文件名唯一）。"""
    return Path(str(span.get("file", ""))).name


def spans_hit(gold: dict[str, Any], ev: dict[str, Any] | None) -> bool:
    """单个 gold span 是否被证据 span 覆盖。

    PDF：同文件且页区间相交（gold ``page`` 落在 ``[page_start, page_end]``）；
    MD：同文件且行区间重叠（区间重叠即命中，§3.4）。任一缺失 → False。
    """
    if not ev:
        return False
    if _span_file(gold) != _span_file(ev):
        return False
    if "page" in gold:
        gs, ge = gold["page"], gold.get("page_end", gold["page"])
        es, ee = ev.get("page_start"), ev.get("page_end")
        if es is None or ee is None:
            return False
        return bool(gs <= ee and ge >= es)
    if "line_start" in gold:
        gs, ge = gold["line_start"], gold.get("line_end", gold["line_start"])
        es, ee = ev.get("line_start"), ev.get("line_end")
        if es is None or ee is None:
            return False
        return bool(gs <= ee and ge >= es)
    return False


def evidence_span(result: RetrievalResult, mapper: "PageSpanMapper | None" = None) -> dict[str, Any] | None:
    """从检索结果取证据 span；Hybrid chunk 经 mapper 回溯，失败返回 None。

    LongDoc 证据原生带 ``page``/``page_end``（PDF）或 ``line_start/line_end``（MD）；
    Hybrid 证据只有 ``chunk_id``，经 :class:`PageSpanMapper` 离线回溯（§3.5）。
    """
    md = result.metadata
    source = md.get("source_path")
    if not source:
        return None
    if md.get("retrieval_route") == "longdoc":
        if md.get("page") is not None:
            return {
                "file": Path(str(source)).name,
                "page_start": md["page"],
                "page_end": md.get("page_end", md["page"]),
            }
        if md.get("line_start") is not None:
            return {
                "file": Path(str(source)).name,
                "line_start": md["line_start"],
                "line_end": md.get("line_end", md["line_start"]),
            }
        return None
    if mapper is not None:
        return mapper.locate(result)
    return None


def evaluate_retrieval(
    results: Sequence[RetrievalResult],
    gold_spans: Sequence[dict[str, Any]],
    *,
    k: int,
    mapper: "PageSpanMapper | None" = None,
) -> dict[str, Any]:
    """单题检索层指标（§3.4 ①）。

    Returns:
        ``recall_norm``（hits / min(K, |gold|)）、``recall_raw``（hits / |gold|）、
        ``precision``（命中 / 返回条数）、``full_cover``（全部 gold 命中；仅
        |gold| ≤ K 时计算，否则 None）、``limited``（上限受限题标记）、
        ``mrr``（首个命中证据的倒数排名，未命中 0.0）、``unmappable``
        （Hybrid 证据无法回溯的比例）。
    """
    k_eff = max(1, min(k, len(results)))
    spans = [evidence_span(r, mapper) for r in results[:k_eff]]
    hit_flags: list[bool] = []
    for gold in gold_spans:
        hit_flags.append(any(spans_hit(gold, ev) for ev in spans))
    n_hit = sum(hit_flags)
    denom = min(k, len(gold_spans))
    full_cover: bool | None = None
    limited = len(gold_spans) > k
    if not limited:
        full_cover = n_hit == len(gold_spans)
    mrr = 0.0
    for rank, ev in enumerate(spans, start=1):
        if any(spans_hit(g, ev) for g in gold_spans):
            mrr = 1.0 / rank
            break
    mapped = [ev for ev in spans if ev is not None]
    hybrid_like = [r for r in results[:k_eff] if r.metadata.get("retrieval_route") != "longdoc"]
    return {
        "recall_norm": round(n_hit / denom, 6) if denom else 0.0,
        "recall_raw": round(n_hit / len(gold_spans), 6) if gold_spans else 0.0,
        "precision": round(
            sum(1 for ev in spans if ev is not None and any(spans_hit(g, ev) for g in gold_spans)) / k_eff, 6
        ) if k_eff else 0.0,
        "full_cover": full_cover,
        "limited": limited,
        "mrr": round(mrr, 6),
        "k": k_eff,
        "n_gold": len(gold_spans),
        "n_hit": n_hit,
        "unmappable_ratio": round((k_eff - len(mapped)) / k_eff, 6) if hybrid_like else 0.0,
    }


# ---------------------------------------------------------------------------
# PageSpanMapper（§3.5）
# ---------------------------------------------------------------------------


@dataclass
class _FileMap:
    chunk_spans: dict[str, dict[str, Any]] = field(default_factory=dict)
    unmappable: set[str] = field(default_factory=set)
    drift: bool = False


class PageSpanMapper:
    """Hybrid chunk → 原文页/行 span 的离线回溯（§3.5）。

    对每个物理文件离线重放 Loader + ``DocumentChunker``（确定性、零 LLM，
    不经 Refiner / Enricher / Captioner），重放 chunk_id 与入库 chunk_id
    逐条 hash 复算；不一致即配置漂移，该文件整体标记不可回溯。
    ``load_raw`` / ``records`` 可注入（离线单测零外部 PDF）。
    """

    def __init__(
        self,
        settings: Any,
        *,
        records: dict[str, list[dict[str, Any]]] | None = None,
        load_raw: Callable[[str], tuple[str, str, list[str] | None]] | None = None,
        chunker: Any | None = None,
    ) -> None:
        """Args:
            settings: 全局配置（splitter 驱动重放）。
            records: ``collection -> [{id, text, metadata}]``（缺省从 Chroma 读）。
            load_raw: ``source_path -> (doc_hash, raw_text, pages|None)``；
                缺省按扩展名走 PdfLoader（pypdf 分页）/ MarkdownLoader 真重放。
            chunker: 注入的切分器（缺省 ``DocumentChunker(settings)``，离线单测注入 fake）。
        """
        self._settings = settings
        self._records = records
        self._load_raw = load_raw
        self._chunker = chunker
        self._maps: dict[str, dict[str, _FileMap]] = {}

    # -- 公开接口 ----------------------------------------------------------

    def build(self, collection: str) -> dict[str, _FileMap]:
        """回溯一个 collection 的全部文件，返回 ``source_path -> _FileMap``。"""
        if collection in self._maps:
            return self._maps[collection]
        if self._chunker is not None:
            chunker = self._chunker
        else:
            from ingestion.chunking import DocumentChunker

            chunker = DocumentChunker(self._settings)
        by_file: dict[str, list[dict[str, Any]]] = {}
        for rec in self._records_for(collection):
            src = rec["metadata"].get("source_path")
            if src:
                by_file.setdefault(src, []).append(rec)
        maps: dict[str, _FileMap] = {}
        for src, recs in sorted(by_file.items()):
            maps[src] = self._map_file(src, recs, chunker)
        self._maps[collection] = maps
        return maps

    def unmappable_rate(self, collection: str) -> float:
        """全 collection 粒度的不可回溯比例（§3.4 ①，>5% 时该组指标不可靠）。"""
        maps = self.build(collection)
        total = sum(len(m.chunk_spans) + len(m.unmappable) for m in maps.values())
        bad = sum(len(m.unmappable) for m in maps.values())
        return round(bad / total, 6) if total else 0.0

    def locate(self, result: RetrievalResult) -> dict[str, Any] | None:
        """单条 Hybrid 证据的 span；未回溯/漂移返回 None（计入 Unmappable）。"""
        src = result.metadata.get("source_path")
        if not src:
            return None
        fmap = self._maps_for_result(result, src)
        span = fmap.chunk_spans.get(result.chunk_id) if fmap else None
        return dict(span) if span else None

    # -- 内部 --------------------------------------------------------------

    def _records_for(self, collection: str) -> list[dict[str, Any]]:
        if self._records is not None:
            return self._records.get(collection, [])
        from core.project_root import resolve_project_root

        import chromadb

        persist = resolve_project_root() / "data" / "db" / "chroma"
        name = getattr(self._settings.vector_store, "collection", None) or DEFAULT_COLLECTION
        client = chromadb.PersistentClient(path=str(persist))
        try:
            data = client.get_collection(name).get(include=["metadatas", "documents"])
        except chromadb.errors.NotFoundError:
            # 干净环境 / CI 无本地库：视作无存储 chunk（Hybrid 证据全部 unmappable）
            return []
        out = []
        for cid, text, meta in zip(data["ids"], data["documents"] or [], data["metadatas"]):
            if meta.get("collection") == collection:
                out.append({"id": cid, "text": text or "", "metadata": meta})
        return out

    def _maps_for_result(self, result: RetrievalResult, src: str) -> _FileMap | None:
        collection = result.metadata.get("collection") or self._default_collection_of(src)
        maps = self.build(collection) if collection else None
        return maps.get(src) if maps else None

    def _default_collection_of(self, src: str) -> str | None:
        for coll, maps in self._maps.items():
            if src in maps:
                return coll
        return None

    def _map_file(self, src: str, recs: list[dict[str, Any]], chunker: Any) -> _FileMap:
        fmap = _FileMap()
        try:
            doc_hash, raw_text, pages = self._replay(src)
        except Exception as exc:  # noqa: BLE001 - 重放失败即不可回溯（§3.5）
            fmap.unmappable = {r["id"] for r in recs}
            fmap.drift = True
            return fmap
        if self._load_raw is None and pages is not None:
            if "\n\n".join(pages) != raw_text:
                fmap.drift = True
        from core.types import Document
        from ingestion.chunking.document_chunker import DocumentChunker

        doc = Document(id=doc_hash, text=raw_text, metadata={"source_path": src})
        try:
            replayed = chunker.split_document(doc)
        except Exception:  # noqa: BLE001
            fmap.unmappable = {r["id"] for r in recs}
            fmap.drift = True
            return fmap
        page_starts = self._page_starts(pages) if pages else None
        # 逐条 stored chunk 按 metadata.chunk_index 对位重放 chunk，hash 复算
        # 自校验（§3.5）。重放条数多于 stored 是合法情形（LB1 空 chunk 防御
        # 丢弃了全噪声 chunk），不构成漂移；drift 只由 replay 失败 / 拼接
        # 不一致 / hash 复算不一致触发。
        cursor = 0
        ordered = sorted(recs, key=lambda r: r["metadata"].get("chunk_index", 0))
        for rec in ordered:
            rid = rec["id"]
            idx = rec["metadata"].get("chunk_index")
            if not isinstance(idx, int) or idx < 0 or idx >= len(replayed):
                fmap.unmappable.add(rid)
                continue
            rc = replayed[idx]
            if DocumentChunker._generate_chunk_id(doc_hash, idx, rc.text) != rid:
                fmap.drift = True
                fmap.unmappable.add(rid)
                continue
            pos = raw_text.find(rc.text, cursor)
            if pos < 0 or not rc.text.strip():
                fmap.unmappable.add(rid)
                continue
            cursor = pos + 1
            end = max(pos, pos + len(rc.text) - 1)
            if page_starts is not None:
                fmap.chunk_spans[rid] = {
                    "file": Path(src).name,
                    "page_start": self._page_of(page_starts, pos),
                    "page_end": self._page_of(page_starts, end),
                }
            else:
                fmap.chunk_spans[rid] = {
                    "file": Path(src).name,
                    "line_start": raw_text.count("\n", 0, pos) + 1,
                    "line_end": raw_text.count("\n", 0, end) + 1,
                }
        fmap.unmappable -= set(fmap.chunk_spans)
        return fmap

    def _replay(self, src: str) -> tuple[str, str, list[str] | None]:
        if self._load_raw is not None:
            return self._load_raw(src)
        suffix = Path(src).suffix.lower()
        if suffix == ".pdf":
            from libs.loader.pdf_loader import PdfLoader

            loader = PdfLoader(images_root=str(REPO_ROOT / "cache" / "benchmarks" / "lb1" / "replay_images"))
            doc = loader.load(src)
            from pypdf import PdfReader

            pages = [p.extract_text() or "" for p in PdfReader(src).pages]
            return doc.id, doc.text, pages
        from libs.loader.markdown_loader import MarkdownLoader

        doc = MarkdownLoader().load(src)
        return doc.id, doc.text, None

    @staticmethod
    def _page_starts(pages: list[str]) -> list[int]:
        """每个页面（1-based）在 ``"\\n\\n"`` 拼接文本中的起始偏移。"""
        starts = []
        pos = 0
        for page in pages:
            starts.append(pos)
            pos += len(page) + 2
        return starts

    @staticmethod
    def _page_of(page_starts: list[int], offset: int) -> int:
        page = 1
        for i, start in enumerate(page_starts):
            if offset >= start:
                page = i + 1
        return page


# ---------------------------------------------------------------------------
# 组件装配（§3.3）与编排
# ---------------------------------------------------------------------------


def _budget_settings(settings: Any, max_chunks: int) -> Any:
    """进程内覆盖（不落盘，§2.2）：放大 top_k_final / top_m / max_context_chunks。"""
    retrieval = dataclasses.replace(settings.retrieval, top_k_final=max_chunks)
    rerank = dataclasses.replace(settings.rerank, top_m=max(1, max_chunks))
    chat = dataclasses.replace(settings.chat, max_context_chunks=max_chunks)
    return dataclasses.replace(settings, retrieval=retrieval, rerank=rerank, chat=chat)


class _DryRunLLM:
    """零网络 fake LLM：固定短回答（--dry-run 用）。"""

    def chat_stream(self, messages, *, trace=None, **kwargs):
        yield "dry-run answer [1]"


def build_components(settings: Any, group: str, *, budget_chunks: int | None = None) -> dict[str, Any]:
    """装配一个对照组的检索适配器与生成器（Chat 同源，§3.3）。

    Args:
        settings: 全局配置（D2 口径）。
        group: 四个对照组之一。
        budget_chunks: BudgetMatched 组的 ``max_context_chunks``（进程内覆盖）。
    """
    from core.chat.answer_generator import AnswerGenerator
    from observability.dashboard.services.chat_retrievers import (
        HybridChatRetriever,
        TreeChatRetriever,
    )
    from observability.dashboard.services.query_service import QueryService

    if group == GROUP_LONGDOC_PROD:
        from libs.tree_search.http_backend import PageIndexHttpBackend

        backend = PageIndexHttpBackend(settings.tree_search)
        retriever = TreeChatRetriever(backend, settings=settings)
        gen_chunks = settings.chat.max_context_chunks
    else:
        if group == GROUP_HYBRID_NORERANK:
            service = QueryService(settings, rerank_enabled=False)
        elif group == GROUP_HYBRID_BUDGET:
            service = QueryService(_budget_settings(settings, budget_chunks or settings.chat.max_context_chunks))
        else:
            service = QueryService(settings)
        retriever = HybridChatRetriever(service)
        gen_chunks = budget_chunks or settings.chat.max_context_chunks
    from libs.llm.llm_factory import LLMFactory

    generator = AnswerGenerator(LLMFactory.create(settings), max_context_chunks=gen_chunks)
    return {"retriever": retriever, "generator": generator, "gen_chunks": gen_chunks}


def _avg_chunk_chars(mapper: PageSpanMapper, collection: str, records: list[dict[str, Any]]) -> float:
    """Hybrid 平均 chunk 字符数（BudgetMatched 预算用，§3.3）。"""
    lengths = [len(r.get("text") or "") for r in records]
    return statistics.mean(lengths) if lengths else 1000.0


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, round(pct / 100 * (len(ordered) - 1))))
    return ordered[idx]


def run_benchmark(
    *,
    suites: dict[str, Path],
    collections: dict[str, str],
    groups: Sequence[str],
    rounds: int,
    settings: Any,
    out_dir: Path,
    top_k: int,
    dry_run: bool,
    records: dict[str, list[dict[str, Any]]] | None = None,
    retriever_factory: Callable[[str, int | None], dict[str, Any]] | None = None,
    mapper: "PageSpanMapper | None" = None,
) -> dict[str, Any]:
    """执行对比评测（§3.1 编排）。

    Args:
        suites: ``suite 名 -> 题集 JSONL 路径``。
        collections: ``suite 名 -> collection``。
        groups: 对照组列表（LongDoc 组必须最先跑以得预算 C̄）。
        rounds: 每题每组轮次（D5 终裁 ×3）。
        settings: 全局配置。
        out_dir: 产物目录（``cache/benchmarks/<run_id>/``）。
        top_k: 检索层指标 K（取生成侧送入上限）。
        dry_run: True 时注入 fake 组件（零网络）。
        records: 注入的 Chroma 记录（测试用；缺省 mapper 自取）。
        retriever_factory: 注入的组件工厂（测试用；缺省 :func:`build_components`）。
        mapper: 注入的回溯器（测试用；缺省按 settings/records 构造）。

    Returns:
        summary dict（按 suite × group × type 聚合）。
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    if mapper is None:
        mapper = PageSpanMapper(settings, records=records) if records is not None else PageSpanMapper(settings)
    ordered_groups = [g for g in (GROUP_LONGDOC_PROD,) if g in groups] + [g for g in groups if g != GROUP_LONGDOC_PROD]
    records_path = out_dir / "records.jsonl"
    all_records: list[dict[str, Any]] = []
    summary: dict[str, Any] = {}
    # 断点续跑：已有 records.jsonl 时载入已完成 (suite, 题, 组, 轮)，跳过重复执行。
    # error 行不算完成——续跑时重试（原 error 行保留在文件里作审计，聚合时排除）。
    done_keys: set[tuple[str, str, str, int]] = set()
    if records_path.exists():
        for line in records_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                all_records.append(row)
                if not row.get("error"):
                    done_keys.add((row["suite"], row["question_id"], row["group"], row["round"]))

    for suite, suite_path in suites.items():
        questions = [json.loads(l) for l in suite_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        collection = collections[suite]
        coll_records = (records or {}).get(collection, [])
        if not records:
            coll_records = mapper._records_for(collection)
        budget: int | None = None
        if GROUP_HYBRID_BUDGET in groups:
            longdoc_rec = [r for r in all_records if r["group"] == GROUP_LONGDOC_PROD and r["suite"] == suite and not r.get("error")]
            if longdoc_rec:
                c_bar = statistics.mean(r["context_chars"] for r in longdoc_rec)
                budget = max(1, -(-int(c_bar) // int(_avg_chunk_chars(mapper, collection, coll_records))))
        components: dict[str, dict[str, Any]] = {}
        for group in ordered_groups:
            if retriever_factory is not None:
                components[group] = retriever_factory(group, budget)
            elif dry_run:
                components[group] = _dry_run_components(group, budget, settings)
            else:
                components[group] = build_components(settings, group, budget_chunks=budget)
        cache: dict[tuple[str, str], list[RetrievalResult]] = {}
        consecutive_errors = 0
        circuit_open = False
        for q in questions:
            gold = q["gold_spans"]
            for group in ordered_groups:
                comp = components[group]
                for round_no in range(1, rounds + 1):
                    key = (q["id"], group)
                    if (suite, q["id"], group, round_no) in done_keys:
                        continue  # 断点续跑：跳过已落盘的 (suite, 题, 组, 轮)
                    if circuit_open:
                        break  # 熔断：跳过剩余单元格，未执行题留给下次续跑重试
                    trace = TraceContext(trace_type="query", metadata={"suite": suite, "group": group})
                    t0 = time.perf_counter()
                    try:
                        if group in HYBRID_GROUPS and key in cache:
                            results = cache[key]  # D5：Hybrid 检索确定，首轮缓存复用
                            cached = True
                        else:
                            results = comp["retriever"].retrieve(
                                q["question"], collection=collection, top_k=top_k, trace=trace
                            ).results
                            if group in HYBRID_GROUPS:
                                cache[key] = results
                            cached = False
                    except Exception as exc:  # 单题失败不打死全局：记录 error 行继续（LB4 实测韧性）
                        rec = {
                            "suite": suite,
                            "type": q["type"],
                            "question_id": q["id"],
                            "group": group,
                            "round": round_no,
                            "cached": False,
                            "n_results": 0,
                            "context_chars": 0,
                            "gen_chunks": comp.get("gen_chunks"),
                            "retrieval_ms": round((time.perf_counter() - t0) * 1000, 3),
                            "generation_ms": 0.0,
                            "llm_call_count": None,
                            "total_llm_tokens": None,
                            "metrics": None,
                            "stage_ms": {s["stage"]: s["elapsed_ms"] for s in trace.stages},
                            "answer_chars": 0,
                            "answer": "",
                            "evidence": [],
                            "error": f"{type(exc).__name__}: {exc}"[:300],
                        }
                        all_records.append(rec)
                        with records_path.open("a", encoding="utf-8") as fh:
                            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        # 断网/服务不可用熔断：连续失败达到阈值即停止执行，
                        # 剩余单元格留给下次续跑（error 单元格会重试，见 done_keys）。
                        consecutive_errors += 1
                        if consecutive_errors >= ERROR_CIRCUIT_BREAK:
                            circuit_open = True
                        continue
                    retrieval_ms = round((time.perf_counter() - t0) * 1000, 3)
                    t1 = time.perf_counter()
                    selected = comp["generator"].select(results)
                    # 生成侧瞬时网络错误重试（SSL EOF / 连接中断，LB1/PI 先例），重试耗尽按 error 行处置
                    try:
                        answer = ""
                        for _attempt in range(3):
                            try:
                                answer = "".join(comp["generator"].stream(q["question"], results, trace=trace))
                                break
                            except Exception:
                                if _attempt == 2:
                                    raise
                                time.sleep(5.0 * (_attempt + 1))
                        gen_ms = round((time.perf_counter() - t1) * 1000, 3)
                    except Exception as exc:
                        rec = {
                            "suite": suite,
                            "type": q["type"],
                            "question_id": q["id"],
                            "group": group,
                            "round": round_no,
                            "cached": cached,
                            "n_results": len(results),
                            "context_chars": sum(len(r.text) for r in selected),
                            "gen_chunks": comp.get("gen_chunks"),
                            "retrieval_ms": retrieval_ms,
                            "generation_ms": round((time.perf_counter() - t1) * 1000, 3),
                            "llm_call_count": None,
                            "total_llm_tokens": None,
                            "metrics": None,
                            "stage_ms": {s["stage"]: s["elapsed_ms"] for s in trace.stages},
                            "answer_chars": 0,
                            "answer": "",
                            "evidence": [],
                            "error": f"{type(exc).__name__}: {exc}"[:300],
                        }
                        all_records.append(rec)
                        with records_path.open("a", encoding="utf-8") as fh:
                            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        consecutive_errors += 1
                        if consecutive_errors >= ERROR_CIRCUIT_BREAK:
                            circuit_open = True
                        continue
                    consecutive_errors = 0
                    metrics = evaluate_retrieval(results, gold, k=top_k, mapper=mapper)
                    ld_meta = results[0].metadata if results and results[0].metadata.get("retrieval_route") == "longdoc" else {}
                    rec = {
                        "suite": suite,
                        "type": q["type"],
                        "question_id": q["id"],
                        "group": group,
                        "round": round_no,
                        "cached": cached,
                        "n_results": len(results),
                        "context_chars": sum(len(r.text) for r in selected),
                        "gen_chunks": comp.get("gen_chunks"),
                        "retrieval_ms": retrieval_ms,
                        "generation_ms": gen_ms,
                        "llm_call_count": ld_meta.get("llm_call_count"),
                        "total_llm_tokens": ld_meta.get("total_llm_tokens"),
                        "metrics": metrics,
                        "stage_ms": {s["stage"]: s["elapsed_ms"] for s in trace.stages},
                        "answer_chars": len(answer),
                        # LB3 盲审输入：回答原文 + 送入生成的证据（§3.6）
                        "answer": answer,
                        "evidence": [
                            {
                                "chunk_id": r.chunk_id,
                                "text": r.text,
                                "source_path": r.metadata.get("source_path"),
                                "score": r.score,
                            }
                            for r in selected
                        ],
                    }
                    all_records.append(rec)
                    with records_path.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        summary[suite] = _aggregate(all_records, suite)
    out = {"summary": summary, "groups": list(groups), "rounds": rounds, "top_k": top_k,
           "circuit_open": circuit_open}
    (out_dir / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def _dry_run_components(group: str, budget: int | None, settings: Any) -> dict[str, Any]:
    """--dry-run 的 fake 组件（零网络零真实模型）。"""
    from core.chat.answer_generator import AnswerGenerator
    from core.types import RetrievalResult

    route = "longdoc" if group == GROUP_LONGDOC_PROD else "hybrid"

    class _FakeRetriever:
        def retrieve(self, query, *, collection=None, top_k=None, trace=None):
            from core.chat.retriever import ChatRetrievalResult

            result = RetrievalResult(
                chunk_id=f"fake:{abs(hash((query, group))) % 10**8}",
                score=1.0,
                text=f"dry-run evidence for {query[:20]}",
                metadata={
                    "retrieval_route": route,
                    "source_path": f"data/documents/{collection}/fake.md",
                    "line_start": 1,
                    "line_end": 5,
                },
            )
            return ChatRetrievalResult(results=[result])

    gen_chunks = budget or settings.chat.max_context_chunks
    return {
        "retriever": _FakeRetriever(),
        "generator": AnswerGenerator(_DryRunLLM(), max_context_chunks=gen_chunks),
        "gen_chunks": gen_chunks,
    }


def _aggregate(records: list[dict[str, Any]], suite: str) -> dict[str, Any]:
    """按 group × type 聚合（均值/方差 + 延迟分位，§3.4 ④）。

    error 行（单题检索/生成失败，如 sidecar 超时）不计入聚合，
    以 ``n_errors`` 单独报告。
    """
    out: dict[str, Any] = {}
    subset = [r for r in records if r["suite"] == suite and not r.get("error")]
    # error 行计数排除已被成功行取代的（续跑重试成功的单元格；原 error 行保留在文件作审计）
    ok_keys = {
        (r["suite"], r["question_id"], r["group"], r["round"])
        for r in records if not r.get("error")
    }
    errors: dict[tuple[str, str], int] = {}
    for r in records:
        if r["suite"] == suite and r.get("error") and (r["suite"], r["question_id"], r["group"], r["round"]) not in ok_keys:
            errors[(r["group"], r["type"])] = errors.get((r["group"], r["type"]), 0) + 1
    by_cell: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in subset:
        by_cell.setdefault((r["group"], r["type"]), []).append(r)
    for (group, qtype), rows in sorted(by_cell.items()):
        def col(key: str) -> list[float]:
            return [float(r["metrics"][key]) for r in rows if r["metrics"].get(key) is not None]

        lat = [r["retrieval_ms"] + r["generation_ms"] for r in rows]
        out[f"{group}/{qtype}"] = {
            "n": len(rows),
            "n_errors": errors.get((group, qtype), 0),
            "recall_norm_mean": round(statistics.mean(col("recall_norm")), 6),
            "recall_norm_stdev": round(statistics.stdev(col("recall_norm")), 6) if len(rows) > 1 else 0.0,
            "precision_mean": round(statistics.mean(col("precision")), 6),
            "mrr_mean": round(statistics.mean(col("mrr")), 6),
            "full_cover_rate": round(statistics.mean([1.0 if r["metrics"]["full_cover"] else 0.0 for r in rows if r["metrics"]["full_cover"] is not None]), 6) if any(r["metrics"]["full_cover"] is not None for r in rows) else None,
            "limited_questions": sum(1 for r in rows if r["metrics"]["limited"]),
            "unmappable_ratio_mean": round(statistics.mean(col("unmappable_ratio")), 6),
            "latency_ms_p50": round(_percentile(lat, 50), 1),
            "latency_ms_p95": round(_percentile(lat, 95), 1),
            "context_chars_mean": round(statistics.mean([r["context_chars"] for r in rows]), 1),
        }
    return out


# ---------------------------------------------------------------------------
# 快照与 CLI
# ---------------------------------------------------------------------------


def write_run_meta(
    out_dir: Path,
    settings: Any,
    *,
    config_path: Path | None,
    sidecar_base_url: str,
    api_token: str | None,
) -> dict[str, Any]:
    """配置快照 + SHA256 + git commit + pageindex 版本 + 模型名（§3.7）。"""
    meta: dict[str, Any] = {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "git_commit": subprocess_git_head(),
        "generator_llm": settings.llm.model,
        "embedding_model": settings.embedding.model,
        "rerank_model": getattr(settings.rerank, "model", None),
    }
    if config_path and Path(config_path).is_file():
        raw = Path(config_path).read_bytes()
        meta["config_path"] = str(config_path)
        meta["config_sha256"] = hashlib.sha256(raw).hexdigest()
        (out_dir / "config_snapshot.yaml").write_bytes(raw)
    try:
        req = urllib.request.Request(
            f"{sidecar_base_url.rstrip('/')}/api/v1/status",
            headers={"Authorization": f"Bearer {api_token}"} if api_token else {},
        )
        status = json.loads(urllib.request.urlopen(req, timeout=5).read())
        meta["pageindex_version"] = status.get("data", {}).get("pageindex_version")
        meta["sidecar_llm_model"] = status.get("data", {}).get("model")
    except Exception as exc:  # noqa: BLE001 - dry-run 无 sidecar，记录即可
        meta["pageindex_version"] = f"unavailable: {type(exc).__name__}"
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return meta


def subprocess_git_head() -> str | None:
    import subprocess

    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, timeout=10
        ).stdout.strip() or None
    except Exception:  # noqa: BLE001
        return None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", action="append", required=True,
                        help="套件：名=JSONL 路径（可多次）")
    parser.add_argument("--collection", action="append", required=True,
                        help="collection：套件名=collection（可多次）")
    parser.add_argument("--groups", default=f"{GROUP_LONGDOC_PROD},{GROUP_HYBRID_PROD},{GROUP_HYBRID_NORERANK},{GROUP_HYBRID_BUDGET}")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--config", type=Path, default=None, help="配置文件（缺省按项目根）")
    parser.add_argument("--out-dir", type=Path, default=None, help="产物目录（缺省 cache/benchmarks/<run_id>/）")
    parser.add_argument("--dry-run", action="store_true", help="fake 后端零网络运行（无需门控）")
    parser.add_argument("--top-k", type=int, default=None, help="指标 K（缺省 chat.max_context_chunks）")
    args = parser.parse_args(argv)

    if not args.dry_run and os.environ.get("RAG_BENCHMARK_LIVE") != "1":
        print("[benchmark] 真实运行花 token：设 RAG_BENCHMARK_LIVE=1，或加 --dry-run", file=sys.stderr)
        return 2

    suites = {name: Path(p) for name, p in _parse_pairs(args.suite)}
    collections = dict(_parse_pairs(args.collection))
    missing = set(suites) ^ set(collections)
    if missing:
        print(f"[benchmark] suite/collection 名不配对: {sorted(missing)}", file=sys.stderr)
        return 2
    groups = [g.strip() for g in args.groups.split(",") if g.strip()]
    unknown = [g for g in groups if g not in GATED_GROUPS]
    if unknown:
        print(f"[benchmark] 未知对照组: {unknown}", file=sys.stderr)
        return 2

    settings = load_settings(args.config)
    run_id = time.strftime("%Y%m%d-%H%M%S")
    out_dir = args.out_dir or (REPO_ROOT / "cache" / "benchmarks" / run_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    resolved_config = args.config or (resolve_project_root() / "config" / "settings.yaml")
    write_run_meta(out_dir, settings,
                   config_path=resolved_config,
                   sidecar_base_url=settings.tree_search.base_url,
                   api_token=os.environ.get("PAGEINDEX_API_TOKEN") or None)
    top_k = args.top_k or settings.chat.max_context_chunks
    summary = run_benchmark(
        suites=suites,
        collections=collections,
        groups=groups,
        rounds=args.rounds,
        settings=settings,
        out_dir=out_dir,
        top_k=top_k,
        dry_run=args.dry_run,
    )
    print(json.dumps({"out_dir": str(out_dir), "groups": summary["groups"]}, ensure_ascii=False))
    return 0


def _parse_pairs(pairs: list[str]) -> Iterable[tuple[str, str]]:
    for pair in pairs:
        name, _, value = pair.partition("=")
        if not name or not value:
            raise SystemExit(f"[benchmark] 期望 名=值 形式，得到: {pair!r}")
        yield name, value


if __name__ == "__main__":
    sys.exit(main())
