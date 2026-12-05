"""``scripts/benchmark_longdoc_vs_hybrid.py`` 单元测试（LB2，LONGDOC_HYBRID_BENCHMARK_SPEC §4）。

纯离线：合成 loader 重放 / 注入 records 的 PageSpanMapper、fake 检索器与生成器的
编排主流程，零网络、零真实模型、零外部 PDF。覆盖：①层指标（min(K, |gold|)
归一、Full-Evidence Recall 上限过滤、MRR、precision）、span 语义（PDF 页区间
相交 / MD 行区间重叠）、PageSpanMapper（PDF 分页边界、MD 行映射、hash 复算
漂移标记、空 chunk 合法缺位不构成漂移）、编排（LongDoc 先行供预算、Hybrid
首轮缓存后两轮复用、LongDoc 每轮真实调用、records/summary/快照落盘）、CLI
门控（未设 RAG_BENCHMARK_LIVE 且无 --dry-run 拒绝运行）。
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = REPO_ROOT / "scripts" / "benchmark_longdoc_vs_hybrid.py"
_spec = importlib.util.spec_from_file_location("benchmark_runner", _SCRIPT)
bench = importlib.util.module_from_spec(_spec)
sys.modules["benchmark_runner"] = bench
_spec.loader.exec_module(bench)

from core.types import RetrievalResult  # noqa: E402


def _md(result: str, route: str, **meta) -> dict:
    base = {"retrieval_route": route, "source_path": f"data/documents/{result}"}
    base.update(meta)
    return base


def _res(rid: str, route: str = "hybrid", text: str = "chunk", **meta) -> RetrievalResult:
    return RetrievalResult(chunk_id=rid, score=1.0, text=text, metadata=_md("f.pdf", route, **meta))


# ---------------------------------------------------------------------------
# span 语义与指标
# ---------------------------------------------------------------------------


class TestSpansHit:
    def test_pdf_page_intersect_and_file_mismatch(self):
        gold = {"file": "a.pdf", "page": 25}
        assert bench.spans_hit(gold, {"file": "a.pdf", "page_start": 24, "page_end": 26})
        assert bench.spans_hit(gold, {"file": "a.pdf", "page_start": 25, "page_end": 25})
        assert not bench.spans_hit(gold, {"file": "a.pdf", "page_start": 26, "page_end": 30})
        assert not bench.spans_hit(gold, {"file": "b.pdf", "page_start": 24, "page_end": 26})

    def test_md_line_overlap(self):
        gold = {"file": "a.md", "line_start": 10, "line_end": 20}
        assert bench.spans_hit(gold, {"file": "a.md", "line_start": 15, "line_end": 30})
        assert bench.spans_hit(gold, {"file": "a.md", "line_start": 5, "line_end": 10})
        assert not bench.spans_hit(gold, {"file": "a.md", "line_start": 21, "line_end": 30})
        assert not bench.spans_hit(gold, None)

    def test_missing_evidence_coordinates(self):
        gold = {"file": "a.md", "line_start": 1, "line_end": 2}
        assert not bench.spans_hit(gold, {"file": "a.md"})


class TestEvaluateRetrieval:
    def test_recall_normalized_by_min_k_gold(self):
        # |gold|=5, k=3：命中 2 → recall_norm = 2/3；recall_raw = 2/5
        gold = [{"file": "f.pdf", "page": p} for p in (10, 20, 30, 40, 50)]
        results = [
            _res("c1", page_start=10, page_end=10),
            _res("c2", page_start=99, page_end=99),
            _res("c3", page_start=20, page_end=20),
        ]

        class _StubMapper:
            def locate(self, result):
                return {
                    "file": "f.pdf",
                    "page_start": result.metadata["page_start"],
                    "page_end": result.metadata["page_end"],
                }

        m = bench.evaluate_retrieval(results, gold, k=3, mapper=_StubMapper())
        assert m["k"] == 3
        assert m["n_hit"] == 2
        assert m["recall_norm"] == pytest.approx(2 / 3)
        assert m["recall_raw"] == pytest.approx(2 / 5)
        assert m["precision"] == pytest.approx(2 / 3)
        assert m["limited"] is True
        assert m["full_cover"] is None

    def test_full_cover_and_mrr(self):
        gold = [{"file": "f.pdf", "page": 10}, {"file": "f.pdf", "page": 20}]
        results = [
            _res("c1", page_start=99, page_end=99),
            _res("c2", page_start=20, page_end=20),
            _res("c3", page_start=10, page_end=10),
        ]
        # Hybrid 证据须经 mapper 回溯：桩 mapper 按 chunk_id 给出 span
        class _StubMapper:
            def locate(self, result):
                return {
                    "file": "f.pdf",
                    "page_start": result.metadata["page_start"],
                    "page_end": result.metadata["page_end"],
                }

        m = bench.evaluate_retrieval(results, gold, k=3, mapper=_StubMapper())
        assert m["full_cover"] is True
        assert m["limited"] is False
        assert m["mrr"] == pytest.approx(1 / 2)  # 首个命中在第 2 位

    def test_mrr_zero_when_no_hit(self):
        gold = [{"file": "f.pdf", "page": 10}]
        m = bench.evaluate_retrieval([_res("c1", page_start=99, page_end=99)], gold, k=1)
        assert m["mrr"] == 0.0
        assert m["full_cover"] is False

    def test_longdoc_native_span_used(self):
        gold = [{"file": "a.md", "line_start": 1, "line_end": 5}]
        results = [
            _res("pageindex:d:n1", route="longdoc", line_start=3, line_end=9,
                 source_path="data/documents/a.md")
        ]
        m = bench.evaluate_retrieval(results, gold, k=8, mapper=None)
        assert m["recall_norm"] == 1.0
        assert m["unmappable_ratio"] == 0.0

    def test_unmappable_ratio_counts_hybrid_only(self):
        gold = [{"file": "f.pdf", "page": 10}]
        results = [
            _res("unknown-id", page_start=99, page_end=99),  # mapper 找不到 → None
            _res("pageindex:d:n1", route="longdoc", page=10, page_end=10),
        ]

        class _NullMapper:
            def locate(self, result):
                return None

        mapper = _NullMapper()
        m = bench.evaluate_retrieval(results, gold, k=2, mapper=mapper)
        assert m["unmappable_ratio"] == pytest.approx(0.5)


# ---------------------------------------------------------------------------
# PageSpanMapper（注入重放，零外部 PDF）
# ---------------------------------------------------------------------------


class _FakeChunker:
    """确定性重放 chunker：按固定 5 字符切块（chunk_id 由 _map_file hash 复算）。"""

    def split_document(self, doc):
        from core.types import Chunk

        text = doc.text
        return [Chunk(id=f"fake-{i}", text=text[i : i + 5]) for i in range(0, len(text), 5)]


def _gen_id(doc_hash: str, idx: int, text: str) -> str:
    from ingestion.chunking.document_chunker import DocumentChunker

    return DocumentChunker._generate_chunk_id(doc_hash, idx, text)


RAW_TEXT = "\n".join(f"line {i:02d} content" for i in range(1, 21))  # 20 行
DOC_HASH = "d" * 64


def _make_mapper(records: dict, raw_text: str = RAW_TEXT, pages=None, chunker=None):
    return bench.PageSpanMapper(
        settings=None, records=records,
        load_raw=lambda src: (DOC_HASH, raw_text, pages),
        chunker=chunker or _FakeChunker(),
    )


class TestPageSpanMapper:
    def _records(self, raw_text: str) -> list[dict]:
        chunks = _FakeChunker().split_document(SimpleNamespace(id=DOC_HASH, text=raw_text))
        return [
            {"id": _gen_id(DOC_HASH, i, c.text), "text": c.text,
             "metadata": {"source_path": "data/documents/a.md", "collection": "lb_x",
                          "chunk_index": i}}
            for i, c in enumerate(chunks)
        ]

    def test_md_line_mapping(self):
        records = {"lb_x": self._records(RAW_TEXT)}
        mapper = _make_mapper(records)
        maps = mapper.build("lb_x")
        fmap = next(iter(maps.values()))
        assert not fmap.drift and not fmap.unmappable
        rid0 = records["lb_x"][0]["id"]
        span = fmap.chunk_spans[rid0]
        assert span["file"] == "a.md"
        assert span["line_start"] == 1
        # 第 0 块 5 字符 = "line "（首行内），line_end 应为 1
        assert span["line_end"] == 1

    def test_pdf_page_mapping(self):
        pages = ["aaa", "bbb", "ccc"]  # joined = "aaa\n\nbbb\n\nccc"
        joined = "\n\n".join(pages)
        chunks = _FakeChunker().split_document(SimpleNamespace(id=DOC_HASH, text=joined))
        records = {"lb_x": [
            {"id": _gen_id(DOC_HASH, i, c.text), "text": c.text,
             "metadata": {"source_path": "data/documents/a.pdf", "collection": "lb_x",
                          "chunk_index": i}}
            for i, c in enumerate(chunks)
        ]}
        mapper = _make_mapper(records, raw_text=joined, pages=pages)
        maps = mapper.build("lb_x")
        fmap = next(iter(maps.values()))
        # 第 1 块（offset 5-9）落在第 2 页（starts=[0,5,10]）
        assert fmap.chunk_spans[records["lb_x"][1]["id"]]["page_start"] == 2
        # 第 2 块（offset 10+）在第 3 页
        assert fmap.chunk_spans[records["lb_x"][2]["id"]]["page_start"] == 3

    def test_hash_mismatch_marks_drift_and_unmappable(self):
        records = {"lb_x": self._records(RAW_TEXT)}
        records["lb_x"][0]["id"] = "corrupted_id"
        mapper = _make_mapper(records)
        maps = mapper.build("lb_x")
        fmap = next(iter(maps.values()))
        assert fmap.drift is True
        assert "corrupted_id" in fmap.unmappable
        result = RetrievalResult(chunk_id="corrupted_id", score=1.0, text="x",
                                 metadata={"retrieval_route": "hybrid",
                                           "source_path": "data/documents/a.md",
                                           "collection": "lb_x"})
        assert mapper.locate(result) is None

    def test_dropped_empty_chunk_is_not_drift(self):
        """LB1 空 chunk 防御：stored 少于重放（缺 index=1）不构成漂移。"""
        records = {"lb_x": self._records(RAW_TEXT)}
        records["lb_x"] = [r for r in records["lb_x"] if r["metadata"]["chunk_index"] != 1]
        mapper = _make_mapper(records)
        maps = mapper.build("lb_x")
        fmap = next(iter(maps.values()))
        assert fmap.drift is False
        assert not fmap.unmappable
        assert len(fmap.chunk_spans) == len(records["lb_x"])

    def test_unmappable_rate(self):
        records = {"lb_x": self._records(RAW_TEXT)}
        mapper = _make_mapper(records)
        assert mapper.unmappable_rate("lb_x") == 0.0


# ---------------------------------------------------------------------------
# 编排主流程（fake 组件注入）
# ---------------------------------------------------------------------------


def _suite_file(tmp_path: Path, questions: list[dict]) -> Path:
    p = tmp_path / "suite.jsonl"
    p.write_text("\n".join(json.dumps(q, ensure_ascii=False) for q in questions), encoding="utf-8")
    return p


class _ScriptedChunker:
    """按预置 (text, index) 序列重放（绕过 splitter，供 mapper 对位）。"""

    def __init__(self, entries):
        self._entries = entries

    def split_document(self, doc):
        from core.types import Chunk

        return [Chunk(id=f"fake-{i}", text=t) for t, i in self._entries]


class _ScriptedRetriever:
    """可编程 fake 检索器：记录调用，按 question 文本返回预置结果。"""

    def __init__(self, results_by_q):
        self.calls: list[tuple[str, str | None]] = []
        self._by_q = results_by_q

    def retrieve(self, query, *, collection=None, top_k=None, trace=None):
        from core.chat.retriever import ChatRetrievalResult

        self.calls.append((query, collection))
        if trace is not None:
            trace.record_stage("retrieval", method="fake", details={})
        return ChatRetrievalResult(results=self._by_q[query])


class _FakeGen:
    def __init__(self, max_chunks: int):
        self.max_chunks = max_chunks
        self.select_calls = 0

    def select(self, results):
        self.select_calls += 1
        return list(results[: self.max_chunks])

    def stream(self, question, results, *, trace=None, **kwargs):
        yield "fake answer"


class TestRunBenchmark:
    def _questions(self) -> list[dict]:
        return [
            {"id": "Q1", "type": "locate", "question": "q1",
             "gold_spans": [{"file": "a.md", "line_start": 1, "line_end": 3}]},
            {"id": "Q2", "type": "locate", "question": "q2",
             "gold_spans": [{"file": "a.md", "line_start": 40, "line_end": 50}]},
        ]

    def _run(self, tmp_path, groups, rounds=3):
        suite = _suite_file(tmp_path, self._questions())
        # 真实回溯路径：chunk 文本在 raw 第 2 行（"evidence text"），id 与生产同构
        raw = "header line\n" + "evidence text\n" + "tail line\n"
        chunks = _FakeChunker().split_document(SimpleNamespace(id=DOC_HASH, text=raw))
        # 取覆盖 "evidence text" 的块（第 2 块，offset 5-9 = "dence" 区域；实际
        # 5 字符切块会切断词，改为整块恰好等于该行）
        chunk_text = "evidence text"
        chunk_id = _gen_id(DOC_HASH, 1, chunk_text)
        records = {"lb_x": [
            {"id": chunk_id, "text": chunk_text,
             "metadata": {"source_path": "data/documents/a.md", "collection": "lb_x",
                          "chunk_index": 1}},
        ]}
        mapper = bench.PageSpanMapper(
            settings=None, records=records,
            load_raw=lambda src: (DOC_HASH, raw, None),
            chunker=_ScriptedChunker([("header line", 0), (chunk_text, 1), ("tail line", 2)]),
        )
        # Q1 命中（行 2 与 gold 1-3 重叠），Q2 同 chunk 但 gold 行 40-50 不命中
        line_meta = {"source_path": "data/documents/a.md", "collection": "lb_x"}
        hit = _res(chunk_id, route="hybrid", text=chunk_text, **line_meta)
        results_by_q = {"q1": [hit], "q2": [hit]}
        retrievers = {g: _ScriptedRetriever(results_by_q) for g in groups}
        gens = {g: _FakeGen(max_chunks=8) for g in groups}

        def factory(group, budget):
            return {"retriever": retrievers[group], "generator": gens[group], "gen_chunks": 8}

        settings = SimpleNamespace(chat=SimpleNamespace(max_context_chunks=8))
        out_dir = tmp_path / "run"
        summary = bench.run_benchmark(
            suites={"S": suite}, collections={"S": "lb_x"}, groups=groups,
            rounds=rounds, settings=settings, out_dir=out_dir, top_k=8,
            dry_run=True, records=records,
            retriever_factory=factory, mapper=mapper,
        )
        return summary, retrievers, gens, out_dir

    def test_hybrid_cache_reuse_and_longdoc_real_calls(self, tmp_path):
        groups = [bench.GROUP_LONGDOC_PROD, bench.GROUP_HYBRID_PROD]
        summary, retrievers, _, out_dir = self._run(tmp_path, groups, rounds=3)
        # Hybrid：2 题 × 1 轮真实调用（后两轮缓存复用）
        assert len(retrievers[bench.GROUP_HYBRID_PROD].calls) == 2
        # LongDoc：每轮真实调用 2 题 × 3 轮
        assert len(retrievers[bench.GROUP_LONGDOC_PROD].calls) == 6
        # records.jsonl：2 题 × 2 组 × 3 轮 = 12 条，cached 标记正确
        lines = (out_dir / "records.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(lines) == 12
        recs = [json.loads(l) for l in lines]
        hybrid_recs = [r for r in recs if r["group"] == bench.GROUP_HYBRID_PROD]
        assert [r["cached"] for r in hybrid_recs] == [False, True, True, False, True, True]
        longdoc_recs = [r for r in recs if r["group"] == bench.GROUP_LONGDOC_PROD]
        assert all(not r["cached"] for r in longdoc_recs)
        assert (out_dir / "summary.json").is_file()
        # summary 聚合：Q1 recall 1.0，Q2 recall 0.0 → 均值 0.5
        cell = summary["summary"]["S"][f"{bench.GROUP_HYBRID_PROD}/locate"]
        assert cell["n"] == 6
        assert cell["recall_norm_mean"] == pytest.approx(0.5)

    def test_budget_group_runs_after_longdoc(self, tmp_path):
        groups = [bench.GROUP_HYBRID_BUDGET, bench.GROUP_LONGDOC_PROD]
        summary, retrievers, _, _ = self._run(tmp_path, groups, rounds=1)
        # 两组都跑完，无异常即通过顺序约束的冒烟验证
        assert set(summary["summary"]["S"].keys()) == {
            f"{bench.GROUP_HYBRID_BUDGET}/locate", f"{bench.GROUP_LONGDOC_PROD}/locate",
        }

    def test_stage_ms_captured(self, tmp_path):
        summary, _, _, out_dir = self._run(tmp_path, [bench.GROUP_HYBRID_PROD], rounds=1)
        recs = [json.loads(l) for l in (out_dir / "records.jsonl").read_text(encoding="utf-8").splitlines()]
        assert any("retrieval" in r["stage_ms"] for r in recs)

    def test_retrieval_error_recorded_not_fatal(self, tmp_path):
        """LB4 韧性：单题检索异常记录 error 行并继续，不聚合进指标。"""
        suite = _suite_file(tmp_path, self._questions())

        class _FlakyRetriever:
            def __init__(self):
                self.calls = 0

            def retrieve(self, query, *, collection=None, top_k=None, trace=None):
                self.calls += 1
                if "q1" in query:
                    raise TimeoutError("sidecar timeout after 240.0s")
                from core.chat.retriever import ChatRetrievalResult

                return ChatRetrievalResult(results=[])

        retrievers = {g: _FlakyRetriever() for g in (bench.GROUP_LONGDOC_PROD, bench.GROUP_HYBRID_PROD)}
        gens = {g: _FakeGen(max_chunks=8) for g in (bench.GROUP_LONGDOC_PROD, bench.GROUP_HYBRID_PROD)}

        def factory(group, budget):
            return {"retriever": retrievers[group], "generator": gens[group], "gen_chunks": 8}

        settings = SimpleNamespace(chat=SimpleNamespace(max_context_chunks=8))
        out_dir = tmp_path / "run"
        summary = bench.run_benchmark(
            suites={"S": suite}, collections={"S": "lb_x"},
            groups=[bench.GROUP_LONGDOC_PROD, bench.GROUP_HYBRID_PROD], rounds=1,
            settings=settings, out_dir=out_dir, top_k=8, dry_run=True,
            records={"lb_x": []}, retriever_factory=factory,
        )
        recs = [json.loads(l) for l in (out_dir / "records.jsonl").read_text(encoding="utf-8").splitlines()]
        errors = [r for r in recs if r.get("error")]
        # q1 × 2 组（LongDoc 每轮真实调用；Hybrid 首轮）= 2 条 error 行
        assert len(errors) == 2
        assert all("TimeoutError" in r["error"] for r in errors)
        # q2 正常完成
        ok = [r for r in recs if not r.get("error")]
        assert {r["question_id"] for r in ok} == {"Q2"}
        cell = summary["summary"]["S"][f"{bench.GROUP_LONGDOC_PROD}/locate"]
        assert cell["n"] == 1  # 仅 q2 计入聚合
        assert cell["n_errors"] == 1

    def test_resume_retries_error_rows(self, tmp_path):
        """LB4 续跑语义：error 行不算完成——下次续跑重试该单元格。"""
        suite = _suite_file(tmp_path, self._questions())
        attempts = {"n": 0}

        class _FlakyThenOk:
            def retrieve(self, query, *, collection=None, top_k=None, trace=None):
                from core.chat.retriever import ChatRetrievalResult

                attempts["n"] += 1
                if "q1" in query and attempts["n"] <= 1:
                    raise TimeoutError("sidecar timeout")
                return ChatRetrievalResult(results=[])

        retrievers = {g: _FlakyThenOk() for g in (bench.GROUP_LONGDOC_PROD, bench.GROUP_HYBRID_PROD)}
        gens = {g: _FakeGen(max_chunks=8) for g in (bench.GROUP_LONGDOC_PROD, bench.GROUP_HYBRID_PROD)}

        def factory(group, budget):
            return {"retriever": retrievers[group], "generator": gens[group], "gen_chunks": 8}

        settings = SimpleNamespace(chat=SimpleNamespace(max_context_chunks=8))
        out_dir = tmp_path / "run"
        common = dict(
            suites={"S": suite}, collections={"S": "lb_x"},
            groups=[bench.GROUP_LONGDOC_PROD, bench.GROUP_HYBRID_PROD], rounds=1,
            settings=settings, out_dir=out_dir, top_k=8, dry_run=True,
            records={"lb_x": []}, retriever_factory=factory,
        )
        summary1 = bench.run_benchmark(**common)
        assert summary1["summary"]["S"][f"{bench.GROUP_LONGDOC_PROD}/locate"]["n_errors"] == 1
        # 续跑：error 单元格被重试且成功；q2 不再调用
        summary2 = bench.run_benchmark(**common)
        cell2 = summary2["summary"]["S"][f"{bench.GROUP_LONGDOC_PROD}/locate"]
        assert cell2["n_errors"] == 0  # 重试成功后旧 error 行不进聚合
        assert cell2["n"] == 2  # q1 + q2 都计入
        lines = (out_dir / "records.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(lines) == 5  # 4 首轮 + 1 条历史 error 行（保留作审计）
        assert sum(1 for l in lines if json.loads(l).get("error")) == 1

    def test_circuit_breaker_stops_run(self, tmp_path):
        """断网熔断：连续 5 个单元格失败即停止执行，剩余单元格不被写成 error。"""
        suite = _suite_file(tmp_path, self._questions())

        class _AlwaysFail:
            def retrieve(self, query, *, collection=None, top_k=None, trace=None):
                raise ConnectionError("network unreachable")

        retrievers = {g: _AlwaysFail() for g in (bench.GROUP_LONGDOC_PROD, bench.GROUP_HYBRID_PROD)}
        gens = {g: _FakeGen(max_chunks=8) for g in (bench.GROUP_LONGDOC_PROD, bench.GROUP_HYBRID_PROD)}

        def factory(group, budget):
            return {"retriever": retrievers[group], "generator": gens[group], "gen_chunks": 8}

        settings = SimpleNamespace(chat=SimpleNamespace(max_context_chunks=8))
        out_dir = tmp_path / "run"
        summary = bench.run_benchmark(
            suites={"S": suite}, collections={"S": "lb_x"},
            groups=[bench.GROUP_LONGDOC_PROD, bench.GROUP_HYBRID_PROD], rounds=3,
            settings=settings, out_dir=out_dir, top_k=8, dry_run=True,
            records={"lb_x": []}, retriever_factory=factory,
        )
        assert summary["circuit_open"] is True
        lines = [json.loads(l) for l in (out_dir / "records.jsonl").read_text(encoding="utf-8").splitlines()]
        # 熔断在连续 5 个失败后触发，之后不再产生新 error 行
        assert len(lines) == bench.ERROR_CIRCUIT_BREAK
        assert all(r.get("error") for r in lines)
        assert (out_dir / "summary.json").is_file()  # 收盘时汇总仍落盘

    def test_resume_skips_existing_records(self, tmp_path):
        """LB4 续跑：已有 (suite, 题, 组, 轮) 不重复执行，汇总包含历史行。"""
        suite = _suite_file(tmp_path, self._questions())
        raw = "header line\nevidence text\ntail line\n"
        chunk_id = _gen_id(DOC_HASH, 1, "evidence text")
        records = {"lb_x": [
            {"id": chunk_id, "text": "evidence text",
             "metadata": {"source_path": "data/documents/a.md", "collection": "lb_x",
                          "chunk_index": 1}},
        ]}
        mapper = bench.PageSpanMapper(
            settings=None, records=records,
            load_raw=lambda src: (DOC_HASH, raw, None),
            chunker=_ScriptedChunker([("header line", 0), ("evidence text", 1), ("tail line", 2)]),
        )
        results_by_q = {"q1": [_res(chunk_id, route="hybrid", text="evidence text",
                                    source_path="data/documents/a.md", collection="lb_x")],
                        "q2": [_res(chunk_id, route="hybrid", text="evidence text",
                                    source_path="data/documents/a.md", collection="lb_x")]}
        retriever = _ScriptedRetriever(results_by_q)
        gens = {g: _FakeGen(max_chunks=8) for g in (bench.GROUP_HYBRID_PROD,)}

        def factory(group, budget):
            return {"retriever": retriever, "generator": gens[group], "gen_chunks": 8}

        settings = SimpleNamespace(chat=SimpleNamespace(max_context_chunks=8))
        out_dir = tmp_path / "run"
        common = dict(
            suites={"S": suite}, collections={"S": "lb_x"},
            groups=[bench.GROUP_HYBRID_PROD], rounds=1,
            settings=settings, out_dir=out_dir, top_k=8, dry_run=True,
            records=records, retriever_factory=factory, mapper=mapper,
        )
        bench.run_benchmark(**common)
        calls_after_first_run = len(retriever.calls)
        assert calls_after_first_run == 2
        # 续跑：不再发任何检索调用
        summary = bench.run_benchmark(**common)
        assert len(retriever.calls) == calls_after_first_run
        lines = (out_dir / "records.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(lines) == 2  # 无重复行
        assert summary["summary"]["S"][f"{bench.GROUP_HYBRID_PROD}/locate"]["n"] == 2


# ---------------------------------------------------------------------------
# CLI 门控
# ---------------------------------------------------------------------------


class TestCliGating:
    def test_refuses_without_gate_or_dry_run(self, monkeypatch, tmp_path):
        monkeypatch.delenv("RAG_BENCHMARK_LIVE", raising=False)
        suite = _suite_file(tmp_path, [])
        code = bench.main([
            "--suite", f"S={suite}", "--collection", "S=lb_x", "--dry-run",
        ])
        assert code == 0  # --dry-run 放行

        code = bench.main(["--suite", f"S={suite}", "--collection", "S=lb_x"])
        assert code == 2  # 无门控无 dry-run → 拒绝

    def test_unknown_group_rejected(self, monkeypatch, tmp_path):
        monkeypatch.setenv("RAG_BENCHMARK_LIVE", "1")
        suite = _suite_file(tmp_path, [])
        code = bench.main([
            "--suite", f"S={suite}", "--collection", "S=lb_x",
            "--groups", "NotAGroup", "--dry-run",
        ])
        assert code == 2
