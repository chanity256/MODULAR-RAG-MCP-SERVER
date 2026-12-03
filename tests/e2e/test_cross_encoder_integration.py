"""Cross-Encoder 真实模型冒烟（CER4 + RMU3，门控）。

⚠️ 首次运行会从 Hugging Face 下载模型（默认 ``BAAI/bge-reranker-v2-m3``
约 2.3 GB，之后离线缓存）并执行真实推理（本机实测 CPU 单次秒级 / MPS 亚秒
到秒级）；默认跳过，``RAG_RERANKER_INTEGRATION=1`` 启用::

    RAG_RERANKER_INTEGRATION=1 pytest tests/e2e/test_cross_encoder_integration.py -v -s

前置：``pip install -e ".[rerank]"`` 已安装（sentence-transformers + torch）。
断言只做确定性检查（多语默认模型的英文 + 中文排序 sanity、经默认工厂路径的
``max_length`` 生效断言、端到端 ``fallback=false``）；模型加载与精排延迟经
print 观测，记录回规格 §5 进度备注。依赖未安装时 skip（不 fail）。
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(
        os.environ.get("RAG_RERANKER_INTEGRATION") != "1",
        reason="需真实 sentence-transformers 模型（下载/推理开销）：设置 RAG_RERANKER_INTEGRATION=1 启用",
    ),
]

# 英文 sanity 样例；中文样例见 test_chinese_relevance_sanity（RMU3）。
_QUERY = "What is the capital of France?"
_RELATED = "Paris is the capital of France and its largest city."
_RELATED_ALT = "The French government is seated in Paris."
_UNRELATED = "Quantum computers use qubits to perform parallel computations."

# 中文 sanity 样例（RMU3：默认多语模型 v2-m3 的中文排序能力）。
_ZH_QUERY = "检索增强生成是如何减少大模型幻觉的？"
_ZH_RELATED = "检索增强生成先从知识库召回相关文档片段，再把片段拼进提示词，让模型基于真实资料作答，从而显著降低幻觉。"
_ZH_UNRELATED = "今天的晚餐做了番茄炒蛋和清炒时蔬，饭后出门散步了半小时。"


def _require_sentence_transformers() -> None:
    """可选依赖未安装时 skip（与未装依赖回退语义一致，不 fail）。"""
    try:
        import sentence_transformers  # noqa: F401
    except ImportError:
        pytest.skip("sentence-transformers 未安装（pip install -e \".[rerank]\"）")


def _real_settings():
    """按真实配置装配（真配置 tmp 化：rerank 节即交付形态，不改值）。"""
    from core.settings import load_settings

    return load_settings(str(PROJECT_ROOT / "config" / "settings.yaml"))


def test_real_model_load_and_cache():
    """真模型加载成功且进程内缓存（二次 ensure_loaded 不重复构建）。"""
    _require_sentence_transformers()
    from libs.reranker.cross_encoder_scorer import CrossEncoderScorer

    settings = _real_settings()
    assert settings.rerank.backend == "cross_encoder"
    scorer = CrossEncoderScorer(settings.rerank.model)

    started = time.perf_counter()
    model = scorer.ensure_loaded()
    load_s = time.perf_counter() - started
    assert model is not None and hasattr(model, "predict")
    print(f"\n[model load] {settings.rerank.model} first load: {load_s:.2f}s")

    # 缓存命中：二次调用返回同一对象（无重复加载）。
    assert scorer.ensure_loaded() is model
    print(f"[model load] second ensure_loaded: cached (same object)")


def test_english_relevance_sanity():
    """英文相关性排序 sanity：相关文本得分 > 无关文本。"""
    _require_sentence_transformers()
    from libs.reranker.cross_encoder_scorer import CrossEncoderScorer

    settings = _real_settings()
    scorer = CrossEncoderScorer(settings.rerank.model)
    scores = scorer(_QUERY, [_RELATED, _RELATED_ALT, _UNRELATED])
    print(f"\n[sanity] scores: {[round(s, 4) for s in scores]}")
    assert scores[0] > scores[2], f"related {_RELATED!r} must outrank unrelated: {scores}"
    assert scores[1] > scores[2], f"related {_RELATED_ALT!r} must outrank unrelated: {scores}"


def test_chinese_relevance_sanity():
    """中文相关性排序 sanity（RMU3）：中文 query 下相关中文段落得分 > 无关中文段落。"""
    _require_sentence_transformers()
    from libs.reranker.cross_encoder_scorer import CrossEncoderScorer

    settings = _real_settings()
    scorer = CrossEncoderScorer(settings.rerank.model)
    scores = scorer(_ZH_QUERY, [_ZH_RELATED, _ZH_UNRELATED])
    print(f"\n[sanity-zh] scores: {[round(s, 4) for s in scores]}")
    assert scores[0] > scores[1], f"related zh passage must outrank unrelated: {scores}"


def test_max_length_effective_via_default_factory():
    """max_length 生效校验（RMU3）：经默认工厂路径加载后 model.max_length == 配置值。

    覆盖「从真实 config/settings.yaml 读取 → _make_default_scorer_factory →
    CrossEncoderScorer → CrossEncoder(max_length=...)」整段链路（RMU2 勘误的回归防线）。
    """
    _require_sentence_transformers()
    from libs.reranker.cross_encoder_reranker import _make_default_scorer_factory

    settings = _real_settings()
    expected = settings.rerank.extra.get("max_length")
    assert expected is not None, "D1 终裁要求默认配置显式设置 max_length"
    scorer = _make_default_scorer_factory(settings.rerank)()
    model = scorer.ensure_loaded()
    print(f"\n[max_length] configured={expected} effective={model.max_length}")
    assert model.max_length == expected, (
        f"model.max_length={model.max_length} != configured rerank max_length={expected}"
    )


def test_end_to_end_rerank_no_fallback():
    """Core Reranker 端到端：真模型精排 fallback=false，trace 记 cross_encoder。"""
    _require_sentence_transformers()
    from core.query_engine.reranker import Reranker as CoreReranker
    from core.trace.trace_context import TraceContext
    from core.types import RetrievalResult

    settings = _real_settings()
    reranker = CoreReranker(settings)  # 生产路径：工厂默认惰性装配，构造零 IO
    assert reranker.backend_name == "cross_encoder"
    top_m = settings.rerank.top_m  # D1 终裁后默认 10

    # top_m 满额候选：最相关文本插在输入分数序的第 8 位（top_m=10 截断窗内），
    # 无关高分文本插在第 3 位，验证精排真实改序。
    fillers = [f"Filler passage #{i} about unrelated topics." for i in range(top_m)]
    results = [
        RetrievalResult(chunk_id=f"c{i}", score=1.0 - i * 0.01, text=text, metadata={})
        for i, text in enumerate(fillers)
    ]
    results[7] = RetrievalResult(chunk_id="c7", score=0.93, text=_RELATED, metadata={})
    results[2] = RetrievalResult(chunk_id="c2", score=0.98, text=_UNRELATED, metadata={})

    trace = TraceContext()
    started = time.perf_counter()
    ranked = reranker.rerank(_QUERY, results, trace=trace)
    elapsed_ms = (time.perf_counter() - started) * 1000

    assert reranker.last_fallback is False, f"unexpected fallback: {reranker.last_error}"
    assert reranker.last_error is None
    assert len(ranked) == top_m, f"expected top_m={top_m} truncation, got {len(ranked)}"
    assert ranked[0].chunk_id == "c7", f"related text must rank first, got {[r.chunk_id for r in ranked[:3]]}"
    print(f"\n[e2e] rerank top_m={top_m} latency: {elapsed_ms:.1f}ms")

    rerank_stage = next(s for s in trace.stages if s["stage"] == "rerank")
    details = rerank_stage["details"]
    assert details["backend"] == "cross_encoder"
    assert details["fallback"] is False
    assert "error" not in details
