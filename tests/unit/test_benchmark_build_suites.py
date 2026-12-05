"""``scripts/benchmark_build_suites.py`` 单元测试（LB1，LONGDOC_HYBRID_BENCHMARK_SPEC §4）。

纯离线：合成的官方题库 / PI0 fixture / Markdown 样本，零网络、零真实模型、
零外部 PDF。覆盖：统一 schema 校验（A/B/C 三套 allowed types、gold_spans
两种形态与非法值）、A-Lite D3-a 年份过滤与 evidence 去重、Suite B 经
``HeadingIndex`` 的标题 → 行区间转换与 fixture ``target_lines`` 漂移检测。
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = REPO_ROOT / "scripts" / "benchmark_build_suites.py"
_spec = importlib.util.spec_from_file_location("benchmark_build_suites", _SCRIPT)
benchmark_build_suites = importlib.util.module_from_spec(_spec)
sys.modules["benchmark_build_suites"] = benchmark_build_suites
_spec.loader.exec_module(benchmark_build_suites)

SAMPLE_MD = "\n".join(
    [
        "# Alpha",
        "intro text",
        "## Sub One",
        "body a",
        "body b",
        "## Sub Two",
        "body c",
        "# Beta",
        "body d",
    ]
) + "\n"


def _valid_alite_row() -> dict:
    return {
        "id": "A-fh-01",
        "suite": "A-Lite",
        "type": "SET",
        "question": "Which results were affected?",
        "files": ["AAPL_2024_10K.pdf"],
        "gold_spans": [{"file": "AAPL_2024_10K.pdf", "page": 25}],
        "key_points": ["Greater China net sales"],
        "reference_answer": "Currency weakness hurt China sales.",
    }


class TestValidateQuestion:
    def test_valid_rows_for_all_suites(self):
        alite = _valid_alite_row()
        assert benchmark_build_suites.validate_question(alite) == []

        b_row = {
            "id": "PI0-Q13",
            "suite": "B",
            "type": "locate",
            "question": "哪一小节介绍模块化 RAG？",
            "files": ["data/documents/x.md"],
            "gold_spans": [{"file": "data/documents/x.md", "line_start": 3, "line_end": 5}],
            "key_points": ["3 模块化RAG项目"],
            "reference_answer": "位于小节「3 模块化RAG项目」。",
        }
        assert benchmark_build_suites.validate_question(b_row) == []

        c_row = {
            "id": "C-01",
            "suite": "C",
            "type": "exact-term",
            "question": "哪个文档提到 PathGuard？",
            "files": ["data/documents/short.md"],
            "gold_spans": [{"file": "data/documents/short.md", "line_start": 10, "line_end": 10}],
            "key_points": ["PathGuard"],
            "reference_answer": "short.md 第 10 行提到 PathGuard。",
        }
        assert benchmark_build_suites.validate_question(c_row) == []

    def test_missing_required_key(self):
        row = _valid_alite_row()
        del row["key_points"]
        errors = benchmark_build_suites.validate_question(row)
        assert any("key_points" in e for e in errors)

    @pytest.mark.parametrize(
        "mutate,frag",
        [
            (lambda r: r.update(type="locate"), "not allowed"),
            (lambda r: r.update(suite="D"), "unknown suite"),
            (lambda r: r.update(files=[]), "non-empty list"),
            (lambda r: r.update(gold_spans=[]), "non-empty list"),
            (lambda r: r.update(gold_spans=[{"file": "a.pdf", "page": 0}]), "invalid PDF page"),
            (
                lambda r: r.update(gold_spans=[{"file": "a.md", "line_start": 9, "line_end": 3}]),
                "invalid MD line range",
            ),
            (lambda r: r.update(gold_spans=[{"file": "a.md"}]), "needs (file, page)"),
            (lambda r: r.update(reference_answer=""), "reference_answer"),
        ],
    )
    def test_rejections(self, mutate, frag):
        row = _valid_alite_row()
        mutate(row)
        errors = benchmark_build_suites.validate_question(row)
        assert errors, f"expected rejection containing {frag!r}"
        assert any(frag in e for e in errors)


class TestValidateSuite:
    def test_duplicate_id_rejected(self):
        rows = [_valid_alite_row(), _valid_alite_row()]
        errors = benchmark_build_suites.validate_suite(rows)
        assert any("duplicate id" in e for e in errors)

    def test_clean_suite_passes(self):
        assert benchmark_build_suites.validate_suite([_valid_alite_row()]) == []


class TestBuildSuiteAlite:
    def _write_official(self, tmp_path: Path) -> Path:
        questions = [
            {
                "id": "fh-01",
                "type": "SET",
                "files": ["AAPL_2024_10K.pdf"],
                "question": "Q1",
                "answer": "A1",
                "key_points": ["kp1", "kp2"],
                "evidence": [
                    {"file": "AAPL_2024_10K.pdf", "page": 25, "quote": "q"},
                    {"file": "AAPL_2024_10K.pdf", "page": 30, "quote": "q"},
                    {"file": "AAPL_2024_10K.pdf", "page": 25, "quote": "dup"},
                ],
            },
            {
                "id": "fh-99",
                "type": "XCO",
                "files": ["AAPL_2024_10K.pdf", "JPM_2025_10K.pdf"],
                "question": "mixed year",
                "answer": "x",
                "key_points": ["k"],
                "evidence": [{"file": "AAPL_2024_10K.pdf", "page": 1, "quote": "q"}],
            },
            {
                "id": "fh-98",
                "type": "SET",
                "files": ["JPM_2025_10K.pdf"],
                "question": "wrong year",
                "answer": "x",
                "key_points": ["k"],
                "evidence": [{"file": "JPM_2025_10K.pdf", "page": 2, "quote": "q"}],
            },
        ]
        path = tmp_path / "questions.json"
        path.write_text(json.dumps(questions), encoding="utf-8")
        return path

    def test_filters_by_year_and_dedupes_spans(self, tmp_path):
        rows = benchmark_build_suites.build_suite_alite(
            self._write_official(tmp_path), year="2024"
        )
        assert len(rows) == 1
        row = rows[0]
        assert row["id"] == "A-fh-01"
        assert row["suite"] == "A-Lite"
        assert row["type"] == "SET"
        assert row["files"] == ["AAPL_2024_10K.pdf"]
        # 去重后按 (file, page) 排序
        assert row["gold_spans"] == [
            {"file": "AAPL_2024_10K.pdf", "page": 25},
            {"file": "AAPL_2024_10K.pdf", "page": 30},
        ]
        assert row["key_points"] == ["kp1", "kp2"]
        assert row["reference_answer"] == "A1"
        assert benchmark_build_suites.validate_suite(rows) == []

    def test_year_param_selects_other_cross_section(self, tmp_path):
        rows = benchmark_build_suites.build_suite_alite(
            self._write_official(tmp_path), year="2025"
        )
        assert [r["id"] for r in rows] == ["A-fh-98"]


class TestBuildSuiteB:
    def _write_fixture(self, tmp_path: Path, md_name: str, lines: list[tuple]) -> Path:
        fixture = tmp_path / "poc_questions.jsonl"
        entries = []
        for qid, title, target_lines in lines:
            entries.append(
                {
                    "id": qid,
                    "source": "md",
                    "path": f"data/documents/{md_name}",
                    "question": f"{qid} 在哪？",
                    "type": "locate",
                    "target_sections": [{"title": title, "target_lines": list(target_lines)}],
                    "note": "",
                }
            )
        # 干扰项：另一个（被 D6-b 剔除的）文件的题必须被跳过
        entries.append(
            {
                "id": "PI0-Q01",
                "source": "md",
                "path": "data/documents/大模型应用_算法学习路线+八股+面试实战4.md",
                "question": "excluded",
                "type": "synthesize",
                "target_sections": [{"title": "Alpha", "target_lines": [1, 2]}],
                "note": "",
            }
        )
        fixture.write_text(
            "\n".join(json.dumps(e, ensure_ascii=False) for e in entries), encoding="utf-8"
        )
        return fixture

    def test_converts_titles_to_line_ranges(self, tmp_path):
        md_path = tmp_path / "test_doc.md"
        md_path.write_text(SAMPLE_MD, encoding="utf-8")
        fixture = self._write_fixture(
            tmp_path,
            "test_doc.md",
            [
                ("PI0-Q13", "Alpha > Sub One", (3, 5)),
                ("PI0-Q14", "Alpha > Sub Two", (6, 7)),
                ("PI0-Q15", "Beta", (8, 10)),
            ],
        )
        rows = benchmark_build_suites.build_suite_b(fixture, md_path=md_path)
        assert [r["id"] for r in rows] == ["PI0-Q13", "PI0-Q14", "PI0-Q15"]
        assert rows[0]["gold_spans"] == [
            {"file": str(md_path), "line_start": 3, "line_end": 5}
        ]
        assert rows[1]["gold_spans"][0]["line_start"] == 6
        # 末个标题延伸到文件尾（SAMPLE_MD 以换行结尾，split 后含末尾空行，共 10 行）
        assert rows[2]["gold_spans"][0] == {
            "file": str(md_path),
            "line_start": 8,
            "line_end": 10,
        }
        # 被剔除文件（D6-b）的干扰项不进 Suite B
        assert all(r["id"] != "PI0-Q01" for r in rows)
        assert benchmark_build_suites.validate_suite(rows) == []

    def test_line_range_drift_raises(self, tmp_path):
        md_path = tmp_path / "test_doc.md"
        md_path.write_text(SAMPLE_MD, encoding="utf-8")
        fixture = self._write_fixture(
            tmp_path, "test_doc.md", [("PI0-Q13", "Alpha > Sub One", (3, 99))]
        )
        with pytest.raises(ValueError, match="drift"):
            benchmark_build_suites.build_suite_b(fixture, md_path=md_path)

    def test_unlocatable_title_raises(self, tmp_path):
        md_path = tmp_path / "test_doc.md"
        md_path.write_text(SAMPLE_MD, encoding="utf-8")
        fixture = self._write_fixture(
            tmp_path, "test_doc.md", [("PI0-Q13", "No Such Heading", (1, 2))]
        )
        with pytest.raises(ValueError, match="not locatable"):
            benchmark_build_suites.build_suite_b(fixture, md_path=md_path)


class TestWriteJsonl:
    def test_writes_valid_suite_and_rejects_invalid(self, tmp_path):
        out = tmp_path / "suite.jsonl"
        benchmark_build_suites.write_jsonl([_valid_alite_row()], out)
        lines = out.read_text(encoding="utf-8").splitlines()
        assert len(lines) == 1
        assert json.loads(lines[0])["id"] == "A-fh-01"

        bad = _valid_alite_row()
        bad["type"] = "locate"  # A-Lite 不允许 locate
        with pytest.raises(ValueError, match="schema validation failed"):
            benchmark_build_suites.write_jsonl([bad], tmp_path / "bad.jsonl")
