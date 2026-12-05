"""LB3 盲审 Judge 与统计模块离线单测（LONGDOC_HYBRID_BENCHMARK_SPEC §3.6 / §4）。

覆盖：去标识与归一化（断言送 Judge 文本不含组名 / 配置名 / 位置回显）、
盲审映射还原、逐条 key_points 判定与 Citation 单独一轮、`paired_p`
（固定种子确定性 + 全同 / 全胜 / 空集边界）、编排主流程（fake Judge）。
零网络、零真实模型。
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "benchmark_blind_judge.py"
_spec = importlib.util.spec_from_file_location("benchmark_blind_judge", _SCRIPT)
bj = importlib.util.module_from_spec(_spec)
sys.modules["benchmark_blind_judge"] = bj
_spec.loader.exec_module(bj)


# ---------------------------------------------------------------------------
# 去标识与归一化
# ---------------------------------------------------------------------------


class TestNormalizeAnswer:
    def test_citation_renumbering_by_first_appearance(self):
        norm, cmap = bj.normalize_answer("营收为 [3] 百亿，见 [1] 与 [3]。")
        assert norm == "营收为 [C1] 百亿，见 [C2] 与 [C1]。"
        assert cmap == {"3": "[C1]", "1": "[C2]"}

    def test_position_echoes_stripped(self):
        text = "该结论见 p.12 与 p.12–14；另见 L10 以及 L10–20 · L10-15；第 3 页；第 12–14 行；· 第四章。"
        norm, _ = bj.normalize_answer(text)
        for token in ("p.12", "L10", "第 3 页", "第 12–14 行", "第四章"):
            assert token not in norm

    def test_plain_text_untouched(self):
        norm, cmap = bj.normalize_answer("公司营业收入增长 10%。")
        assert norm == "公司营业收入增长 10%。"
        assert cmap == {}

    def test_judge_input_contains_no_group_names(self):
        """§4：断言送 Judge 的文本不含组名 / 配置名。"""
        groups = ["Hybrid-Prod", "LongDoc-Prod"]
        answer = "LongDoc-Prod 组的回答引用 [1]，位置 p.3。"
        norm, _ = bj.normalize_answer(answer)
        with pytest.raises(ValueError, match="blind violation"):
            bj.assert_blind(norm, forbidden=groups)


class TestBlindAssign:
    def test_deterministic_and_bijective(self):
        groups = ["Hybrid-Prod", "Hybrid-NoRerank", "LongDoc-Prod"]
        a = bj.blind_assign(groups, "Q1", seed=42)
        b = bj.blind_assign(groups, "Q1", seed=42)
        assert a == b
        assert sorted(g for _, g in a) == sorted(groups)
        assert sorted(lab for lab, _ in a) == ["Response-A", "Response-B", "Response-C"]

    def test_varies_by_question(self):
        groups = ["Hybrid-Prod", "LongDoc-Prod"]
        orders = {tuple(g for _, g in bj.blind_assign(groups, q, seed=7)) for q in ("Q1", "Q2", "Q3", "Q4", "Q5")}
        assert len(orders) > 1  # 不同题的组序确实被打乱


# ---------------------------------------------------------------------------
# Judge 解析与逐条判定
# ---------------------------------------------------------------------------


class TestJudgeParsing:
    def test_parse_json_with_fences_and_noise(self):
        text = '好的，结果如下：\n```json\n{"verdicts": [{"index": 0, "verdict": "supported"}]}\n```\n以上。'
        assert bj.parse_judge_json(text)["verdicts"][0]["verdict"] == "supported"

    def test_parse_rejects_no_json(self):
        with pytest.raises(ValueError, match="no JSON"):
            bj.parse_judge_json("无法判定")


class TestAnswerMetrics:
    def test_full_coverage_is_strict_pass(self):
        verdicts = [{"index": 0, "verdict": "supported"}, {"index": 1, "verdict": "supported"}]
        m = bj.answer_metrics(verdicts, None)
        assert m["key_point_recall"] == 1.0
        assert m["strict_accuracy"] == 1.0
        assert m["contradiction"] == 0.0
        assert m["citation_faithfulness"] is None  # 无引用标记 → 不评

    def test_partial_and_contradiction(self):
        verdicts = [{"index": 0, "verdict": "supported"}, {"index": 1, "verdict": "contradicted"}]
        m = bj.answer_metrics(verdicts, [{"marker": "C1", "supported": False}])
        assert m["key_point_recall"] == pytest.approx(0.5)
        assert m["strict_accuracy"] == 0.0  # 有矛盾即 0（官方口径）
        assert m["contradiction"] == 1.0
        assert m["citation_faithfulness"] == 0.0


class TestJudgeCalls:
    def test_judge_answer_and_citations(self):
        prompts: list[str] = []

        def judge(prompt: str) -> str:
            prompts.append(prompt)
            if "关键点清单" in prompt:
                n = 2
                return json.dumps({"verdicts": [{"index": i, "verdict": "supported"} for i in range(n)]})
            return json.dumps({"citations": [{"marker": "C1", "supported": True}]})

        verdicts = bj.judge_answer(
            judge, question="Q?", reference_answer="ref", key_points=["kp1", "kp2"],
            answer_norm="回答 [C1]。", label="Response-A",
        )
        assert len(verdicts) == 2
        citations = bj.judge_citations(
            judge, question="Q?", answer_norm="回答 [C1]。", evidences_norm=["证据一"]
        )
        assert citations == [{"marker": "C1", "supported": True}]
        # 逐条判定 prompt 不含组名
        assert "Hybrid-Prod" not in prompts[0]

    def test_judge_citations_none_when_no_markers(self):
        assert bj.judge_citations(lambda p: "", question="Q?", answer_norm="无引用。", evidences_norm=["e"]) is None

    def test_judge_answer_verdict_count_mismatch(self):
        with pytest.raises(ValueError, match="verdicts"):
            bj.judge_answer(
                lambda p: json.dumps({"verdicts": []}), question="Q?", reference_answer="r",
                key_points=["kp1"], answer_norm="a", label="Response-A",
            )


# ---------------------------------------------------------------------------
# paired_p（§3.4 ③）
# ---------------------------------------------------------------------------


class TestPairedP:
    def test_identical_samples_return_one(self):
        assert bj.paired_p([0.8, 0.6, 0.4], [0.8, 0.6, 0.4], permutations=100) == 1.0

    def test_empty_return_one(self):
        assert bj.paired_p([], [], permutations=100) == 1.0

    def test_all_win_small_p_deterministic(self):
        # n=5 双侧符号翻转的理论最小 p = 2/2^5 = 0.0625，达不到 0.01；n=10 时 2/2^10 ≈ 0.002
        a = [1.0] * 10
        b = [0.0] * 10
        p1 = bj.paired_p(a, b, permutations=5000, seed=20261205)
        p2 = bj.paired_p(a, b, permutations=5000, seed=20261205)
        assert p1 == p2  # 固定种子确定性
        assert p1 < 0.01

    def test_all_win_five_pairs_two_sided_floor(self):
        # n=5：双侧下全正/全负都计入极端 → p 收敛在 2/32 附近（0.05 量级）
        p = bj.paired_p([1.0] * 5, [0.0] * 5, permutations=5000, seed=20261205)
        assert p == pytest.approx(2 / 32, abs=0.03)

    def test_length_mismatch_raises(self):
        with pytest.raises(ValueError, match="equal length"):
            bj.paired_p([1.0], [])

    def test_single_pair_is_never_significant(self):
        # n=1：翻转后 |mean| 恒等于观测值 → p ≈ 1
        assert bj.paired_p([1.0], [0.0], permutations=100, seed=1) == 1.0


# ---------------------------------------------------------------------------
# 编排主流程（fake Judge，零网络）
# ---------------------------------------------------------------------------


def _write_suite(tmp_path: Path, questions: list[dict]) -> Path:
    p = tmp_path / "suite.jsonl"
    p.write_text("\n".join(json.dumps(q, ensure_ascii=False) for q in questions), encoding="utf-8")
    return p


def _make_run_dir(tmp_path: Path, *, n_questions: int = 2, rounds: int = 2) -> Path:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    rows = []
    for i in range(n_questions):
        qid = f"Q{i + 1:02d}"
        for group in ("LongDoc-Prod", "Hybrid-Prod"):
            for rnd in range(1, rounds + 1):
                rows.append({
                    "suite": "S", "type": "locate", "question_id": qid, "group": group,
                    "round": rnd, "cached": group != "LongDoc-Prod" and rnd > 1,
                    "answer": f"答案 [2] 与 [1]，位置 p.{rnd}。",
                    "evidence": [{"chunk_id": "c1", "text": f"证据原文 {qid}", "source_path": "a.md", "score": 1.0}],
                })
    with (run_dir / "records.jsonl").open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return run_dir


def _fake_judge_strict(longdoc_wins: bool) -> object:
    """LongDoc 全 supported；Hybrid 按 longdoc_wins 决定覆盖一条或全漏。"""

    def judge(prompt: str) -> str:
        if "关键点清单" in prompt:
            n = len(prompt.split("\n"))  # 不精确，改为解析编号行
            import re as _re

            n = len(_re.findall(r"^\d+\.\s", prompt, flags=_re.MULTILINE))
            if not longdoc_wins and "Response-B" in prompt:
                verdicts = [{"index": i, "verdict": "not_addressed"} for i in range(n)]
            else:
                verdicts = [{"index": i, "verdict": "supported"} for i in range(n)]
            return json.dumps({"verdicts": verdicts}, ensure_ascii=False)
        return json.dumps({"citations": [{"marker": "C1", "supported": True}, {"marker": "C2", "supported": False}]})

    return judge


class TestRunJudging:
    def test_end_to_end_with_fake_judge(self, tmp_path):
        suite = _write_suite(tmp_path, [
            {"id": "Q01", "type": "locate", "question": "q1?", "key_points": ["kp1", "kp2"],
             "reference_answer": "ref1", "gold_spans": []},
            {"id": "Q02", "type": "locate", "question": "q2?", "key_points": ["kp1"],
             "reference_answer": "ref2", "gold_spans": []},
        ])
        run_dir = _make_run_dir(tmp_path)
        groups = ["LongDoc-Prod", "Hybrid-Prod"]
        summary = bj.run_judging(
            run_dir, {"S": suite}, judge=bj._dry_run_judge(), groups=groups,
            seed=42, audit_rate=0.5, permutations=100,
        )
        # 明细与映射落盘
        judge_rows = [json.loads(l) for l in (run_dir / "judge_records.jsonl").read_text(encoding="utf-8").splitlines()]
        assert len(judge_rows) == 8  # 2 题 × 2 组 × 2 轮
        assert {r["group"] for r in judge_rows} == set(groups)  # 还原了真实组名
        assert {r["blind_label"] for r in judge_rows} == {"Response-A", "Response-B"}
        mapping = json.loads((run_dir / "blind_mapping.json").read_text(encoding="utf-8"))
        assert set(mapping) == {"Q01", "Q02"}
        # dry-run Judge 全 supported + 引用重编号 [C1]/[C2]（0.5 的部分支撑场景由 TestAnswerMetrics 覆盖）
        row = judge_rows[0]
        assert row["key_point_recall"] == 1.0
        assert row["citation_faithfulness"] == 1.0
        assert row["citation_map"] == {"2": "[C1]", "1": "[C2]"}
        # 汇总：配对 n=2 < 10 → 只报描述统计（p = None）
        assert set(summary["paired"]) == {"S|Hybrid-Prod"}
        assert summary["paired"]["S|Hybrid-Prod"]["n"] == 2
        assert summary["paired"]["S|Hybrid-Prod"]["paired_p_strict"] is None
        assert (run_dir / "judge_summary.json").is_file()
        # 审计样本：0.5 采样率 × 8 条，按 label 分层
        audit = [json.loads(l) for l in (run_dir / "audit_sample.jsonl").read_text(encoding="utf-8").splitlines()]
        assert len(audit) >= 4
        assert all("group" not in a for a in audit)  # 审计样本保持盲态

    def test_missing_question_raises(self, tmp_path):
        suite = _write_suite(tmp_path, [{"id": "OTHER", "type": "locate", "question": "q?",
                                         "key_points": ["k"], "reference_answer": "r", "gold_spans": []}])
        run_dir = _make_run_dir(tmp_path)
        with pytest.raises(ValueError, match="not found"):
            bj.run_judging(run_dir, {"S": suite}, judge=bj._dry_run_judge(),
                           groups=["LongDoc-Prod", "Hybrid-Prod"], permutations=10)

    def test_paired_p_reported_when_n_ge_10(self, tmp_path):
        qs = [{"id": f"Q{i:02d}", "type": "locate", "question": f"q{i}?", "key_points": ["kp"],
               "reference_answer": "r", "gold_spans": []} for i in range(1, 11)]
        suite = _write_suite(tmp_path, qs)
        run_dir = _make_run_dir(tmp_path, n_questions=10, rounds=1)
        summary = bj.run_judging(
            run_dir, {"S": suite}, judge=_fake_judge_strict(longdoc_wins=True),
            groups=["LongDoc-Prod", "Hybrid-Prod"], seed=42, audit_rate=0.15, permutations=200,
        )
        paired = summary["paired"]["S|Hybrid-Prod"]
        assert paired["n"] == 10
        assert paired["paired_p_strict"] is not None


class TestAuditAgreement:
    def test_gate_pass_and_mismatch_listing(self, tmp_path):
        run_dir = _make_run_dir(tmp_path)
        suite = _write_suite(tmp_path, [
            {"id": "Q01", "type": "locate", "question": "q1?", "key_points": ["kp1", "kp2"],
             "reference_answer": "ref1", "gold_spans": []},
            {"id": "Q02", "type": "locate", "question": "q2?", "key_points": ["kp1"],
             "reference_answer": "ref2", "gold_spans": []},
        ])
        bj.run_judging(run_dir, {"S": suite}, judge=bj._dry_run_judge(),
                       groups=["LongDoc-Prod", "Hybrid-Prod"], seed=42, audit_rate=0.5, permutations=10)
        judge_rows = [json.loads(l) for l in (run_dir / "judge_records.jsonl").read_text(encoding="utf-8").splitlines()]
        # 人工完全同意 → gate pass
        human_path = tmp_path / "human.jsonl"
        with human_path.open("w", encoding="utf-8") as fh:
            for r in judge_rows:
                fh.write(json.dumps({"suite": r["suite"], "question_id": r["question_id"],
                                     "blind_label": r["blind_label"], "round": r["round"],
                                     "verdicts": r["verdicts"]}, ensure_ascii=False) + "\n")
        result = bj.audit_agreement(run_dir / "judge_records.jsonl", human_path)
        assert result["pass"] is True and result["agreement"] == 1.0

        # 人工改判 1 条（12 条中 11 条一致 ≈ 0.917）→ 仍达标但一致率下降
        first = json.loads(human_path.read_text(encoding="utf-8").splitlines()[0])
        first["verdicts"][0]["verdict"] = "contradicted"
        changed = tmp_path / "human_changed.jsonl"
        lines = human_path.read_text(encoding="utf-8").splitlines()
        lines[0] = json.dumps(first, ensure_ascii=False)
        changed.write_text("\n".join(lines) + "\n", encoding="utf-8")
        result2 = bj.audit_agreement(run_dir / "judge_records.jsonl", changed)
        assert result2["agreement"] == pytest.approx(11 / 12)
        assert result2["mismatches"] == [{"key": [first["suite"], first["question_id"], first["blind_label"],
                                                 first["round"]], "index": 0,
                                          "judge": "supported", "human": "contradicted"}]

        # 改判 2 条（10/12 ≈ 0.833）→ 跌破 0.85 门槛
        second = json.loads(lines[1])
        second["verdicts"][0]["verdict"] = "not_addressed"
        lines[1] = json.dumps(second, ensure_ascii=False)
        changed.write_text("\n".join(lines) + "\n", encoding="utf-8")
        result3 = bj.audit_agreement(run_dir / "judge_records.jsonl", changed)
        assert result3["pass"] is False

    def test_unknown_record_raises(self, tmp_path):
        run_dir = _make_run_dir(tmp_path)
        suite = _write_suite(tmp_path, [
            {"id": "Q01", "type": "locate", "question": "q1?", "key_points": ["kp1", "kp2"],
             "reference_answer": "ref1", "gold_spans": []},
            {"id": "Q02", "type": "locate", "question": "q2?", "key_points": ["kp1"],
             "reference_answer": "ref2", "gold_spans": []},
        ])
        bj.run_judging(run_dir, {"S": suite}, judge=bj._dry_run_judge(),
                       groups=["LongDoc-Prod", "Hybrid-Prod"], seed=42, audit_rate=0.5, permutations=10)
        human_path = tmp_path / "human.jsonl"
        human_path.write_text(json.dumps({"suite": "S", "question_id": "Q99", "blind_label": "Response-A",
                                          "round": 1, "verdicts": []}) + "\n", encoding="utf-8")
        with pytest.raises(ValueError, match="no matching"):
            bj.audit_agreement(run_dir / "judge_records.jsonl", human_path)


# ---------------------------------------------------------------------------
# CLI 门控
# ---------------------------------------------------------------------------


class TestCliGating:
    def test_refuses_without_gate_or_dry_run(self, tmp_path, monkeypatch):
        monkeypatch.delenv("RAG_BENCHMARK_LIVE", raising=False)
        run_dir = _make_run_dir(tmp_path)
        suite = _write_suite(tmp_path, [
            {"id": "Q01", "type": "locate", "question": "q1?", "key_points": ["kp1", "kp2"],
             "reference_answer": "ref1", "gold_spans": []},
            {"id": "Q02", "type": "locate", "question": "q2?", "key_points": ["kp1"],
             "reference_answer": "ref2", "gold_spans": []},
        ])
        code = bj.main(["--run-dir", str(run_dir), "--suite", f"S={suite}", "--dry-run"])
        assert code == 0
        code = bj.main(["--run-dir", str(run_dir), "--suite", f"S={suite}"])
        assert code == 2

    def test_missing_records_returns_two(self, tmp_path, monkeypatch):
        monkeypatch.setenv("RAG_BENCHMARK_LIVE", "1")
        code = bj.main(["--run-dir", str(tmp_path / "empty"), "--suite", "S=/dev/null"])
        assert code == 2
