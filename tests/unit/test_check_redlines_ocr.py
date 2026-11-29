"""``no-paddleocr-import`` 存量豁免单测（OCR1，PDF_SCAN_OCR_FALLBACK_SPEC §10 v0.3）。

pageindex sidecar 专属文件（md_render.py / poc_compare.py）自 PI1 交付即
import pypdfium2，仅运行于 .venv-pageindex；``no-paddleocr-import`` 规则落地时
按文件路径精确豁免（``PADDLEOCR_LEGACY_EXEMPTIONS``，与 OCR 系列白名单
``PADDLEOCR_IMPORT_EXEMPTIONS`` 分离）。本文件是新建测试文件，不落在
test_guard 对既有 tests/ 文件的修改禁令范围内。
"""

from __future__ import annotations

import importlib.util
import sys
import textwrap
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = REPO_ROOT / "scripts" / "check_redlines.py"
_spec = importlib.util.spec_from_file_location("check_redlines_script_ocr", _SCRIPT)
redlines = importlib.util.module_from_spec(_spec)
sys.modules["check_redlines_script_ocr"] = redlines
_spec.loader.exec_module(redlines)


def _write(root: Path, rel: str, body: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(body), encoding="utf-8")


def test_legacy_entries_exist_and_are_cited():
    assert set(redlines.PADDLEOCR_LEGACY_EXEMPTIONS) == {
        "scripts/pageindex/md_render.py",
        "scripts/pageindex/poc_compare.py",
    }
    for path, ref in redlines.PADDLEOCR_LEGACY_EXEMPTIONS.items():
        assert path.startswith("scripts/pageindex/") and path.endswith(".py")
        assert "PAGEINDEX_TREE_RETRIEVAL" in ref


def test_legacy_pageindex_files_pass(tmp_path):
    _write(tmp_path, "scripts/pageindex/md_render.py", "import pypdfium2\n")
    _write(tmp_path, "scripts/pageindex/poc_compare.py", "import pypdfium2\n")
    assert redlines.check_paddleocr_imports(tmp_path) == []


def test_pageindex_directory_is_not_relaxed(tmp_path):
    """存量豁免按文件精确匹配：pageindex 目录下其他 .py 仍被拦截。"""
    _write(tmp_path, "scripts/pageindex/other.py", "import pypdfium2\n")
    got = redlines.check_paddleocr_imports(tmp_path)
    assert [(v.rule, v.path, v.line) for v in got] == [
        ("no-paddleocr-import", "scripts/pageindex/other.py", 1),
    ]


def test_real_repository_has_no_paddleocr_violations():
    assert redlines.check_paddleocr_imports(REPO_ROOT) == []
