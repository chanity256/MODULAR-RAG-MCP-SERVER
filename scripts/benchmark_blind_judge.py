#!/usr/bin/env python3
"""LB3 盲审 Judge 与统计模块（LONGDOC_HYBRID_BENCHMARK_SPEC §3.6 / D4 / D8）。

对 LB2 运行目录（``records.jsonl``，含 ``answer`` / ``evidence``）做去标识盲审：

- 去标识与归一化：回答中的 ``[n]`` 引用按首现顺序重编号为中性 ``[Ck]``；
  删除位置回显（``p.N``、``L起–止``、``· 章节`` 等模式）；组名与配置名
  不进入任何 Judge 输入（测试断言）。
- 盲审：每题按固定种子随机打乱组序，映射表单独落盘 ``blind_mapping.json``，
  评完在明细里还原。
- 逐条判定（单轮调用）：``Key-Point Recall`` / ``Strict Accuracy``（官方同口径：
  全部覆盖且无矛盾）/ ``Contradiction Rate``。
- ``Citation Faithfulness``：单独一轮，只看回答句子与其引用的证据原文
  （证据同样去位置头）。
- ``paired_p``：双侧配对符号翻转置换检验（10,000 次、固定种子）；配对 n < 10
  只报描述统计（p 置 None）。
- 人工抽检（D4）：按组分层导出 ≥ 15% 盲审样本；可选输入人工复核结果计算
  逐条一致率（门槛 ≥ 0.85，未达门槛先修 rubric 再重判）。

红线：主 venv 不 ``import pageindex``；Judge 模型（D4 终裁 ``glm-5.3-flash``）
与生成器 / sidecar 模型（``deepseek-v4.1-flash``）不同家族。真实运行花 token，
须 ``RAG_BENCHMARK_LIVE=1`` 门控或 ``--dry-run``。
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import os
import random
import re
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent

GROUP_LONGDOC_PROD = "LongDoc-Prod"
HYBRID_GROUPS_DEFAULT = ("Hybrid-Prod", "Hybrid-NoRerank", "Hybrid-BudgetMatched")
DEFAULT_JUDGE_MODEL = "glm-5.3-flash"  # D4 终裁：GLM 家族，与生成器不同族
DEFAULT_SEED = 20261205
DEFAULT_PERMUTATIONS = 10000
DEFAULT_AUDIT_RATE = 0.15  # D4：人工抽检 ≥ 15%
AUDIT_AGREEMENT_GATE = 0.85  # D4：逐条 key_points 一致率门槛

# ---------------------------------------------------------------------------
# 去标识与归一化（§3.6）
# ---------------------------------------------------------------------------

# 生产位置头格式：``[id] source[, p.N][ · <section>][ · L<start>–<end>]``
# （src/core/chat/answer_generator.py build_context）；回答与证据中的位置回显按下列模式剥除。
_POSITION_PATTERNS = tuple(
    re.compile(p)
    for p in (
        r",?\s*\bp\.?\s*\d+(?:\s*[-–—~]\s*\d+)?",  # p.12 / p.12–14
        r",?\s*·\s*L\d+(?:\s*[-–—~]\s*L?\d+)?",  # · L10–20
        r"\bL\d+(?:\s*[-–—~]\s*L?\d+)?",  # L10 / L10–20
        r"·\s*第[\d一二三四五六七八九十百]+\s*[章节部分篇]",  # · 第四章
        r"第\s*\d+(?:\s*[-–—~]\s*\d+)?\s*页",  # 第 12 页
        r"第\s*\d+(?:\s*[-–—~]\s*\d+)?\s*行",  # 第 12 行 / 第 12–14 行
    )
)

_CITATION_RE = re.compile(r"\[(\d{1,2})\]")
_NEUTRAL_CITATION_RE = re.compile(r"\[C(\d{1,2})\]")


def strip_position_echo(text: str) -> str:
    """剥除位置回显模式（p.N / L起–止 / · 章节等，§3.6）。"""
    out = text
    for pat in _POSITION_PATTERNS:
        out = pat.sub("", out)
    return re.sub(r"[ \t]{2,}", " ", out).strip()


def normalize_answer(text: str) -> tuple[str, dict[str, str]]:
    """回答去标识：``[n]`` 按首现顺序重编号为中性 ``[Ck]`` + 剥位置回显。

    Returns:
        ``(normalized_text, citation_map)``；``citation_map`` 为原编号 → 中性标记。
    """
    mapping: dict[str, str] = {}

    def _renum(match: re.Match[str]) -> str:
        orig = match.group(1)
        if orig not in mapping:
            mapping[orig] = f"[C{len(mapping) + 1}]"
        return mapping[orig]

    renumbered = _CITATION_RE.sub(_renum, text)
    return strip_position_echo(renumbered), dict(mapping)


def normalize_evidence(text: str) -> str:
    """证据去位置头（§3.6：证据同样剥位置回显，编号由 Judge 侧统一给出）。"""
    return strip_position_echo(text)


def assert_blind(*texts: str, forbidden: Sequence[str] = ()) -> None:
    """断言送 Judge 的文本不含组名 / 配置名（§4 离线单测口径）。"""
    for text in texts:
        for token in forbidden:
            if token and token in text:
                raise ValueError(f"blind violation: judge input contains {token!r}")


# ---------------------------------------------------------------------------
# 盲审映射（§3.6：组序按题随机打乱，映射单独落盘，评完还原）
# ---------------------------------------------------------------------------


def blind_assign(groups: Sequence[str], question_id: str, *, seed: int) -> list[tuple[str, str]]:
    """每题固定种子打乱组序并分配中性标签 ``Response-A/B/...``。"""
    labels = [f"Response-{chr(ord('A') + i)}" for i in range(len(groups))]
    shuffled = list(groups)
    random.Random(f"{seed}:{question_id}").shuffle(shuffled)
    return list(zip(labels, shuffled))


# ---------------------------------------------------------------------------
# Judge 调用（D4：逐条 key_points 判定；Citation 单独一轮）
# ---------------------------------------------------------------------------

_KEY_POINTS_PROMPT = """你是严格的评测判官。只依据「参考答案」与「关键点清单」判断回答是否覆盖每一条关键点，忽略任何页码、行号、章节等位置信息（那不是评分依据）。

问题：{question}
参考答案：{reference}
关键点清单：
{points}

盲审回答（{label}）：
{answer}

对每条关键点输出判定，verdict 只能取：
- "supported"：回答明确覆盖了该关键点
- "contradicted"：回答与该关键点矛盾（串年份 / 串公司 / 捏造 / 与参考答案冲突）
- "not_addressed"：回答未提及

只输出 JSON：{{"verdicts": [{{"index": 0, "verdict": "..."}}, ...]}}，index 对应关键点序号，逐条不遗漏。"""

_CITATION_PROMPT = """你是严格的评测判官。判断回答中每个中性引用标记 [Ck] 对应的论断能否被其引用的证据原文支撑（只看证据文本本身，忽略任何位置信息）。

问题：{question}

证据清单：
{evidence}

回答（含引用标记）：
{answer}

对每个出现过的引用标记输出判定，只输出 JSON：
{{"citations": [{{"marker": "C1", "supported": true}}, ...]}}"""

VALID_VERDICTS = ("supported", "contradicted", "not_addressed")


def parse_judge_json(text: str) -> dict[str, Any]:
    """解析 Judge 输出 JSON（容忍 ```json 围栏与前后杂文本）。"""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```[a-zA-Z]*\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    start, end = stripped.find("{"), stripped.rfind("}")
    if start == -1 or end <= start:
        raise ValueError(f"judge output has no JSON object: {text[:120]!r}")
    return json.loads(stripped[start : end + 1])


def judge_answer(
    judge: Callable[[str], str],
    *,
    question: str,
    reference_answer: str,
    key_points: Sequence[str],
    answer_norm: str,
    label: str,
) -> list[dict[str, Any]]:
    """单轮调用逐条判定 key_points（§3.6）。"""
    points = "\n".join(f"{i}. {kp}" for i, kp in enumerate(key_points))
    prompt = _KEY_POINTS_PROMPT.format(
        question=question, reference=reference_answer, points=points, label=label, answer=answer_norm
    )
    data = parse_judge_json(judge(prompt))
    verdicts = data.get("verdicts")
    if not isinstance(verdicts, list) or len(verdicts) != len(key_points):
        raise ValueError(f"judge returned {len(verdicts or [])} verdicts for {len(key_points)} key points")
    for v in verdicts:
        if v.get("verdict") not in VALID_VERDICTS:
            raise ValueError(f"invalid verdict: {v!r}")
    return verdicts


def judge_citations(
    judge: Callable[[str], str],
    *,
    question: str,
    answer_norm: str,
    evidences_norm: Sequence[str],
) -> list[dict[str, Any]] | None:
    """单独一轮评 Citation Faithfulness；回答无引用标记时返回 None。"""
    markers = sorted(set(_NEUTRAL_CITATION_RE.findall(answer_norm)), key=int)
    if not markers:
        return None
    evidence_block = "\n".join(
        f"[C{i + 1}] {text}" for i, text in enumerate(evidences_norm)
    )
    prompt = _CITATION_PROMPT.format(question=question, evidence=evidence_block, answer=answer_norm)
    data = parse_judge_json(judge(prompt))
    citations = data.get("citations")
    if not isinstance(citations, list) or not citations:
        raise ValueError("judge returned no citation verdicts")
    return citations


def answer_metrics(
    verdicts: Sequence[dict[str, Any]], citations: Sequence[dict[str, Any]] | None
) -> dict[str, Any]:
    """单条回答的 ③ 层指标（§3.4）。"""
    n = len(verdicts)
    supported = sum(1 for v in verdicts if v["verdict"] == "supported")
    contradicted = sum(1 for v in verdicts if v["verdict"] == "contradicted")
    faithfulness: float | None = None
    if citations is not None:
        faithfulness = round(sum(1 for c in citations if c.get("supported")) / len(citations), 6)
    return {
        "key_point_recall": round(supported / n, 6) if n else 0.0,
        "strict_accuracy": 1.0 if supported == n and contradicted == 0 and n > 0 else 0.0,
        "contradiction": 1.0 if contradicted else 0.0,
        "citation_faithfulness": faithfulness,
        "n_key_points": n,
        "n_citations": len(citations) if citations is not None else 0,
    }


# ---------------------------------------------------------------------------
# paired_p（§3.4 ③：双侧配对符号翻转置换检验，10,000 次、固定种子）
# ---------------------------------------------------------------------------


def paired_p(
    scores_a: Sequence[float],
    scores_b: Sequence[float],
    *,
    permutations: int = DEFAULT_PERMUTATIONS,
    seed: int = DEFAULT_SEED,
) -> float:
    """配对符号翻转置换检验 p 值（双侧）。

    边界：空配对或全同（非零差为空）→ 1.0；固定种子下确定性。
    零差配对不参与翻转（符号翻转对 0 无效）。
    """
    if len(scores_a) != len(scores_b):
        raise ValueError("paired samples must have equal length")
    diffs = [a - b for a, b in zip(scores_a, scores_b) if a != b]
    if not diffs:
        return 1.0
    n = len(diffs)
    observed = abs(statistics.mean(diffs))
    rng = random.Random(seed)
    ge = 0
    for _ in range(permutations):
        total = sum(d if rng.random() < 0.5 else -d for d in diffs)
        if abs(total / n) >= observed:
            ge += 1
    return round((ge + 1) / (permutations + 1), 6)


# ---------------------------------------------------------------------------
# 编排（读 LB2 运行目录 → 盲审 → 还原 → 汇总）
# ---------------------------------------------------------------------------


def _question_index(suites: dict[str, Path]) -> dict[tuple[str, str], dict[str, Any]]:
    """``(suite, question_id) -> 题目``（key_points / reference_answer 来源）。"""
    index: dict[tuple[str, str], dict[str, Any]] = {}
    for suite, path in suites.items():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                q = json.loads(line)
                index[(suite, q["id"])] = q
    return index


def run_judging(
    run_dir: Path,
    suites: dict[str, Path],
    *,
    judge: Callable[[str], str],
    groups: Sequence[str],
    seed: int = DEFAULT_SEED,
    audit_rate: float = DEFAULT_AUDIT_RATE,
    permutations: int = DEFAULT_PERMUTATIONS,
) -> dict[str, Any]:
    """对运行目录做盲审（§3.6 编排）。

    Returns:
        judge_summary dict（按 suite × group × type 聚合 + 配对检验 + 审计门）。
    """
    records_path = run_dir / "records.jsonl"
    rows = [json.loads(l) for l in records_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = [r for r in rows if not r.get("error")]  # 检索失败的行无回答可判
    questions = _question_index(suites)
    forbidden = list(groups)

    mapping_path = run_dir / "blind_mapping.json"
    judge_records: list[dict[str, Any]] = []
    audit_pool: list[dict[str, Any]] = []
    for row in rows:
        q = questions.get((row["suite"], row["question_id"]))
        if q is None:
            raise ValueError(f"question {row['question_id']} not found in suites for suite {row['suite']}")
        answer_norm, citation_map = normalize_answer(row.get("answer") or "")
        evidences_norm = [normalize_evidence(e.get("text") or "") for e in row.get("evidence") or []]
        assert_blind(answer_norm, *evidences_norm, forbidden=forbidden)
        label = next(
            (lab for lab, grp in blind_assign(groups, row["question_id"], seed=seed) if grp == row["group"]),
            None,
        )
        if label is None:
            raise ValueError(f"group {row['group']} not in blind mapping for {row['question_id']}")
        verdicts = judge_answer(
            judge,
            question=q["question"],
            reference_answer=q.get("reference_answer") or "",
            key_points=q.get("key_points") or [],
            answer_norm=answer_norm,
            label=label,
        )
        citations = judge_citations(
            judge, question=q["question"], answer_norm=answer_norm, evidences_norm=evidences_norm
        )
        metrics = answer_metrics(verdicts, citations)
        record = {
            "suite": row["suite"],
            "type": row["type"],
            "question_id": row["question_id"],
            "group": row["group"],  # 评完还原（映射单独落盘）
            "blind_label": label,
            "round": row["round"],
            "citation_map": citation_map,
            "verdicts": verdicts,
            **metrics,
        }
        judge_records.append(record)
        audit_pool.append(
            {
                "suite": row["suite"],
                "question_id": row["question_id"],
                "blind_label": label,
                "round": row["round"],
                "question": q["question"],
                "reference_answer": q.get("reference_answer") or "",
                "key_points": q.get("key_points") or [],
                "answer_normalized": answer_norm,
                "judge_verdicts": verdicts,
            }
        )

    mapping = {
        row["question_id"]: {lab: grp for lab, grp in blind_assign(groups, row["question_id"], seed=seed)}
        for row in rows
    }
    mapping_path.write_text(json.dumps(mapping, ensure_ascii=False, indent=1), encoding="utf-8")
    judge_path = run_dir / "judge_records.jsonl"
    with judge_path.open("w", encoding="utf-8") as fh:
        for r in judge_records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    # 人工抽检样本导出（D4：≥ 15%，按组分层，固定种子）
    rng = random.Random(f"{seed}:audit")
    by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in audit_pool:
        by_group[item["blind_label"]].append(item)
    audit_sample: list[dict[str, Any]] = []
    for label in sorted(by_group):
        items = by_group[label]
        k = min(len(items), math.ceil(audit_rate * len(items)))
        audit_sample.extend(rng.sample(items, k))
    audit_path = run_dir / "audit_sample.jsonl"
    with audit_path.open("w", encoding="utf-8") as fh:
        for item in audit_sample:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")

    summary = _judge_aggregate(judge_records, groups, permutations=permutations, seed=seed)
    summary["audit"] = {
        "sample_size": len(audit_sample),
        "population_size": len(audit_pool),
        "rate": round(len(audit_sample) / len(audit_pool), 4) if audit_pool else 0.0,
        "agreement": None,  # 人工复核后经 --audit-results 回填
        "gate": AUDIT_AGREEMENT_GATE,
    }
    out_path = run_dir / "judge_summary.json"
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def _judge_aggregate(
    judge_records: list[dict[str, Any]],
    groups: Sequence[str],
    *,
    permutations: int,
    seed: int,
) -> dict[str, Any]:
    """按 suite × group × type 聚合均值，并做各 Hybrid 组 vs LongDoc 的配对检验。"""
    cells: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in judge_records:
        cells[(r["suite"], r["group"], r["type"])].append(r)
    summary: dict[str, Any] = {"cells": {}, "paired": {}}
    metric_keys = ("key_point_recall", "strict_accuracy", "contradiction", "citation_faithfulness")
    for (suite, group, qtype), rows in sorted(cells.items()):
        col: dict[str, list[float]] = {k: [] for k in metric_keys}
        for r in rows:
            for k in metric_keys:
                if r[k] is not None:
                    col[k].append(r[k])
        summary["cells"][f"{suite}|{group}|{qtype}"] = {
            "n": len(rows),
            **{f"{k}_mean": round(statistics.mean(v), 6) if v else None for k, v in col.items()},
        }

    # paired_p：题级均值（先对轮次求均值）配对；n < 10 只报描述统计（p = None）
    per_q: dict[tuple[str, str, str], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for r in judge_records:
        for k in ("key_point_recall", "strict_accuracy"):
            if r[k] is not None:
                per_q[(r["suite"], r["group"], r["question_id"])][k].append(r[k])
    by_suite: dict[str, dict[str, dict[str, dict[str, float]]]] = defaultdict(
        lambda: defaultdict(dict)
    )
    for (suite, group, qid), cols in per_q.items():
        by_suite[suite][group][qid] = {
            k: statistics.mean(v) for k, v in cols.items() if v
        }
    for suite, suite_groups in sorted(by_suite.items()):
        if GROUP_LONGDOC_PROD not in suite_groups:
            continue
        for group in suite_groups:
            if group == GROUP_LONGDOC_PROD:
                continue
            shared = sorted(set(suite_groups[GROUP_LONGDOC_PROD]) & set(suite_groups[group]))
            n = len(shared)
            entry: dict[str, Any] = {"n": n, "longdoc_mean": None, "group_mean": None,
                                     "paired_p_strict": None, "paired_p_kpr": None}
            if n:
                longdoc_strict = [suite_groups[GROUP_LONGDOC_PROD][q].get("strict_accuracy", 0.0) for q in shared]
                group_strict = [suite_groups[group][q].get("strict_accuracy", 0.0) for q in shared]
                longdoc_kpr = [suite_groups[GROUP_LONGDOC_PROD][q].get("key_point_recall", 0.0) for q in shared]
                group_kpr = [suite_groups[group][q].get("key_point_recall", 0.0) for q in shared]
                entry["longdoc_mean"] = round(statistics.mean(longdoc_kpr), 6)
                entry["group_mean"] = round(statistics.mean(group_kpr), 6)
                if n >= 10:  # §3.4：分桶 n < 10 只报描述统计
                    entry["paired_p_strict"] = paired_p(longdoc_strict, group_strict,
                                                        permutations=permutations, seed=seed)
                    entry["paired_p_kpr"] = paired_p(longdoc_kpr, group_kpr,
                                                     permutations=permutations, seed=seed)
            summary["paired"][f"{suite}|{group}"] = entry
    return summary


# ---------------------------------------------------------------------------
# 人工抽检一致率（D4：逐条 key_points 一致率 ≥ 0.85 才采信）
# ---------------------------------------------------------------------------


def audit_agreement(judge_records_path: Path, human_path: Path) -> dict[str, Any]:
    """对比人工复核结果与 Judge 判定的逐条一致率。

    人工文件 JSONL，每条：``{suite, question_id, blind_label, round,
    verdicts: [{index, verdict}]}``（口径与 judge_records 相同）。
    """
    judge_idx = {
        (r["suite"], r["question_id"], r["blind_label"], r["round"]): r["verdicts"]
        for r in (json.loads(l) for l in judge_records_path.read_text(encoding="utf-8").splitlines() if l.strip())
    }
    total = agree = 0
    mismatches: list[dict[str, Any]] = []
    for line in human_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        h = json.loads(line)
        key = (h["suite"], h["question_id"], h["blind_label"], h["round"])
        jv = judge_idx.get(key)
        if jv is None:
            raise ValueError(f"human record has no matching judge record: {key}")
        for hv in h["verdicts"]:
            j = next((v for v in jv if v["index"] == hv["index"]), None)
            if j is None:
                raise ValueError(f"judge verdict missing for {key} index {hv['index']}")
            total += 1
            if j["verdict"] == hv["verdict"]:
                agree += 1
            else:
                mismatches.append({"key": list(key), "index": hv["index"],
                                   "judge": j["verdict"], "human": hv["verdict"]})
    rate = round(agree / total, 6) if total else None
    return {
        "total": total,
        "agreement": rate,
        "gate": AUDIT_AGREEMENT_GATE,
        "pass": rate is not None and rate >= AUDIT_AGREEMENT_GATE,
        "mismatches": mismatches,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _dry_run_judge() -> Callable[[str], str]:
    """零网络 fake Judge：按 prompt 里的关键点/引用数量返回全 supported。"""

    def judge(prompt: str) -> str:
        if "关键点清单" in prompt:
            n = len(re.findall(r"^\d+\.\s", prompt, flags=re.MULTILINE))
            verdicts = [{"index": i, "verdict": "supported"} for i in range(n)]
            return json.dumps({"verdicts": verdicts}, ensure_ascii=False)
        markers = sorted(set(re.findall(r"\[(C\d+)\]", prompt)))
        return json.dumps({"citations": [{"marker": m, "supported": True} for m in markers]})

    return judge


def _live_judge(settings: Any, model: str) -> Callable[[str], str]:
    """真实 Judge（D4：GLM 家族，与生成器不同族；进程内覆盖 llm.model）。"""
    from libs.llm.llm_factory import LLMFactory

    judge_settings = copy.deepcopy(settings)
    judge_settings.llm.model = model
    llm = LLMFactory.create(judge_settings)

    def judge(prompt: str) -> str:
        return "".join(llm.chat_stream([{"role": "user", "content": prompt}]))

    return judge


def _parse_pairs(pairs: list[str]) -> list[tuple[str, str]]:
    out = []
    for pair in pairs:
        name, _, value = pair.partition("=")
        if not name or not value:
            raise SystemExit(f"[judge] 期望 名=值 形式，得到: {pair!r}")
        out.append((name, value))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LB3 盲审 Judge 与统计（LONGDOC_HYBRID_BENCHMARK_SPEC §3.6）")
    parser.add_argument("--run-dir", type=Path, required=True, help="LB2 运行目录（含 records.jsonl）")
    parser.add_argument("--suite", action="append", default=[], help="套件名=题集路径（可多次）")
    parser.add_argument("--groups", default=",".join((GROUP_LONGDOC_PROD,) + HYBRID_GROUPS_DEFAULT),
                        help="对照组列表（须与 LB2 运行一致）")
    parser.add_argument("--judge-model", default=DEFAULT_JUDGE_MODEL, help="Judge 模型（D4 终裁 glm-5.3-flash）")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--permutations", type=int, default=DEFAULT_PERMUTATIONS)
    parser.add_argument("--audit-rate", type=float, default=DEFAULT_AUDIT_RATE)
    parser.add_argument("--audit-results", type=Path, default=None, help="人工复核结果 JSONL（计算一致率门）")
    parser.add_argument("--dry-run", action="store_true", help="fake Judge 零网络运行（无需门控）")
    args = parser.parse_args(argv)

    if not args.dry_run and os.environ.get("RAG_BENCHMARK_LIVE") != "1":
        print("[judge] 真实运行花 token：设 RAG_BENCHMARK_LIVE=1，或加 --dry-run", file=sys.stderr)
        return 2
    groups = [g.strip() for g in args.groups.split(",") if g.strip()]
    suites = {name: Path(p) for name, p in _parse_pairs(args.suite)}
    run_dir = args.run_dir
    if not (run_dir / "records.jsonl").is_file():
        print(f"[judge] 运行目录缺少 records.jsonl: {run_dir}", file=sys.stderr)
        return 2

    if args.dry_run:
        judge = _dry_run_judge()
    else:
        from core.settings import load_settings

        judge = _live_judge(load_settings(None), args.judge_model)

    t0 = time.perf_counter()
    summary = run_judging(
        run_dir, suites, judge=judge, groups=groups,
        seed=args.seed, audit_rate=args.audit_rate, permutations=args.permutations,
    )
    result = {"out_dir": str(run_dir), "elapsed_s": round(time.perf_counter() - t0, 1),
              "cells": len(summary["cells"]), "paired": summary["paired"]}
    if args.audit_results is not None:
        result["audit_gate"] = audit_agreement(run_dir / "judge_records.jsonl", args.audit_results)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
