"""LB1 测试集构建脚本（LONGDOC_HYBRID_BENCHMARK_SPEC §3.2）。

三套题集统一 schema（JSONL）：``id`` / ``suite`` / ``type`` / ``question`` /
``files`` / ``gold_spans`` / ``key_points`` / ``reference_answer``。

- **A-Lite**：官方 `financial-qa/questions/questions.json` 按 D3-a（文件名年份
  2024 的 8 家公司横截面）过滤，evidence 的 `{file, page}` 去重排序为
  ``gold_spans``。官方仓库缓存在 gitignored `cache/benchmarks/`（无 LICENSE，
  不进 git）。
- **B**：`tests/fixtures/pageindex/poc_questions.jsonl` 的 PI0-Q13–Q20
  （D6-b 剔除 1.7 MB 文件后的 8 道 MD 题），``target_sections`` 标题经
  `scripts/pageindex/heading_index.py` 的 ``HeadingIndex`` 重算行区间写入
  ``gold_spans``，并与 fixture 既有 ``target_lines`` 逐条核对（不一致即报错）。
- **C**：另行人工出题（本脚本只做 schema 校验）。

纯标准库 + 项目内模块；离线、零网络、不触任何检索链路。
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]

SCHEMA_REQUIRED_KEYS = (
    "id",
    "suite",
    "type",
    "question",
    "files",
    "gold_spans",
    "key_points",
    "reference_answer",
)

SUITE_ALLOWED_TYPES: dict[str, set[str]] = {
    "A-Lite": {"SET", "WHY", "XCO"},
    "B": {"locate", "synthesize"},
    "C": {"exact-term", "single-fact", "multi-short-doc"},
}


def _load_heading_index():
    """按路径加载 ``scripts/pageindex/heading_index.py``（scripts 非 package）。"""
    path = REPO_ROOT / "scripts" / "pageindex" / "heading_index.py"
    spec = importlib.util.spec_from_file_location("lb_heading_index", path)
    if spec is None or spec.loader is None:  # pragma: no cover - 防御
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_question(q: dict[str, Any]) -> list[str]:
    """校验统一 schema，返回错误列表（空列表 = 合法）。"""
    errors: list[str] = []
    for key in SCHEMA_REQUIRED_KEYS:
        if key not in q:
            errors.append(f"missing key: {key}")
    if errors:
        return errors
    suite = q["suite"]
    if suite not in SUITE_ALLOWED_TYPES:
        errors.append(f"unknown suite: {suite}")
        return errors
    if q["type"] not in SUITE_ALLOWED_TYPES[suite]:
        errors.append(f"type {q['type']!r} not allowed in suite {suite}")
    if not isinstance(q["files"], list) or not q["files"]:
        errors.append("files must be a non-empty list")
    if not isinstance(q["key_points"], list) or not q["key_points"]:
        errors.append("key_points must be a non-empty list")
    if not isinstance(q["reference_answer"], str) or not q["reference_answer"].strip():
        errors.append("reference_answer must be a non-empty string")
    if not q["question"].strip():
        errors.append("question must be non-empty")
    spans = q["gold_spans"]
    if not isinstance(spans, list) or not spans:
        errors.append("gold_spans must be a non-empty list")
        return errors
    for span in spans:
        if not isinstance(span, dict):
            errors.append(f"gold_span not an object: {span!r}")
            continue
        if "file" in span and "page" in span:
            if not isinstance(span["page"], int) or span["page"] < 1:
                errors.append(f"invalid PDF page: {span!r}")
        elif "file" in span and "line_start" in span and "line_end" in span:
            ls, le = span["line_start"], span["line_end"]
            if not (isinstance(ls, int) and isinstance(le, int) and 1 <= ls <= le):
                errors.append(f"invalid MD line range: {span!r}")
        else:
            errors.append(
                f"gold_span needs (file, page) or (file, line_start, line_end): {span!r}"
            )
    return errors


def validate_suite(rows: list[dict[str, Any]]) -> list[str]:
    """校验整套题集：逐条 schema + id 唯一。"""
    errors: list[str] = []
    seen: set[str] = set()
    for i, q in enumerate(rows):
        for err in validate_question(q):
            errors.append(f"row {i} ({q.get('id', '?')}): {err}")
        if q.get("id") in seen:
            errors.append(f"duplicate id: {q.get('id')}")
        seen.add(q.get("id"))
    return errors


def build_suite_alite(questions_path: Path, year: str = "2024") -> list[dict[str, Any]]:
    """官方题库 → A-Lite（D3-a：``files`` 全部为指定年份的题 + 其覆盖文件）。

    语料按题目 ``files`` 字段建（spec §1.5.1：XCO 的 ``files`` 含无证据候选，
    不按 files 建库会让题目变简单）。
    """
    questions = json.loads(Path(questions_path).read_text(encoding="utf-8"))
    tag = f"_{year}_"
    rows: list[dict[str, Any]] = []
    for q in questions:
        if not all(tag in f for f in q["files"]):
            continue
        spans: list[dict[str, int]] = []
        seen: set[tuple[str, int]] = set()
        for ev in q["evidence"]:
            key = (ev["file"], ev["page"])
            if key not in seen:
                seen.add(key)
                spans.append({"file": ev["file"], "page": ev["page"]})
        spans.sort(key=lambda s: (s["file"], s["page"]))
        rows.append(
            {
                "id": f"A-{q['id']}",
                "suite": "A-Lite",
                "type": q["type"],
                "question": q["question"],
                "files": sorted(q["files"]),
                "gold_spans": spans,
                "key_points": list(q["key_points"]),
                "reference_answer": q["answer"],
            }
        )
    return rows


def build_suite_b(fixture_path: Path, md_path: Path | None = None) -> list[dict[str, Any]]:
    """PI0 fixture → Suite B（D6-b 保留集）。

    保留 ``source == "md"`` 且目标文件为 D6-b 未剔除的
    ``应用开发项目与开源架构解析.md`` 的题；每条 ``target_section`` 的标题
    （``父路径 > 标题``）经 ``HeadingIndex.locate`` 重算行区间，与 fixture 的
    ``target_lines`` 逐条核对，不一致即抛错（标题索引漂移须人工裁决）。
    """
    if md_path is None:
        md_path = (
            REPO_ROOT
            / "data"
            / "documents"
            / "大模型应用学习路线拆解"
            / "章节拆分"
            / "应用开发项目与开源架构解析.md"
        )
    keep_suffix = md_path.name
    mod = _load_heading_index()
    idx = mod.HeadingIndex(Path(md_path).read_text(encoding="utf-8"))

    rows: list[dict[str, Any]] = []
    for line in Path(fixture_path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        q = json.loads(line)
        if q.get("source") != "md" or not q["path"].endswith(keep_suffix):
            continue
        spans: list[dict[str, int]] = []
        for section in q["target_sections"]:
            parts = [p.strip() for p in section["title"].split(">")]
            title = parts[-1]
            parents = [p for p in parts[:-1] if p]
            located = idx.locate(title, parents or None)
            if located is None:
                raise ValueError(
                    f"{q['id']}: heading not locatable: {section['title']!r}"
                )
            start, end = located
            fixture_start, fixture_end = section["target_lines"]
            if (start, end) != (fixture_start, fixture_end):
                raise ValueError(
                    f"{q['id']}: line range drift for {section['title']!r}: "
                    f"heading_index=({start},{end}) fixture={fixture_start,fixture_end}"
                )
            spans.append(
                {"file": str(md_path), "line_start": start, "line_end": end}
            )
        # 草稿口径（LB1 逐条经用户确认后定稿）：locate/synthesize 的答案都是
        # 「定位到哪些小节」，key_points 即小节标题、reference_answer 为定位
        # 描述；确认时可人工改写。
        sections_ref = "；".join(
            f"「{s['title']}」（第 {s['target_lines'][0]}–{s['target_lines'][1]} 行）"
            for s in q["target_sections"]
        )
        rows.append(
            {
                "id": q["id"],
                "suite": "B",
                "type": q["type"],
                "question": q["question"],
                "files": [q["path"]],
                "gold_spans": spans,
                "key_points": [
                    s["title"] for s in q["target_sections"]
                ],
                "reference_answer": f"内容位于小节：{sections_ref}。",
            }
        )
    return rows


def write_jsonl(rows: list[dict[str, Any]], out_path: Path) -> None:
    errors = validate_suite(rows)
    if errors:
        raise ValueError("schema validation failed:\n" + "\n".join(errors))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} questions -> {out_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--build-alite",
        type=Path,
        help="官方 questions.json 路径（构建 A-Lite）",
    )
    parser.add_argument("--year", default="2024", help="D3-a 横截面年份（默认 2024）")
    parser.add_argument(
        "--build-b",
        type=Path,
        help="PI0 fixture 路径（构建 Suite B，默认 tests/fixtures/pageindex/poc_questions.jsonl）",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=REPO_ROOT / "cache" / "benchmarks" / "lb1",
        help="输出目录（默认 cache/benchmarks/lb1/）",
    )
    args = parser.parse_args()
    if not args.build_alite and not args.build_b:
        parser.error("至少指定 --build-alite 或 --build-b 之一")

    if args.build_alite:
        write_jsonl(
            build_suite_alite(args.build_alite, year=args.year),
            args.out_dir / "suite_alite.jsonl",
        )
    if args.build_b:
        fixture = args.build_b
        write_jsonl(
            build_suite_b(fixture),
            args.out_dir / "suite_b.jsonl",
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
