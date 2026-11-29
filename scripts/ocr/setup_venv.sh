#!/usr/bin/env bash
# OCR sidecar 独立 venv 搭建 — OCR0（PDF_SCAN_OCR_FALLBACK_SPEC，D1 独立 venv + D4 立项门）。
# 主 venv 永不 import paddleocr / paddle / pypdfium2（红线 no-paddleocr-import）；
# sidecar venv 独立于主项目 venv，不受主 venv 依赖约束。
# 版本锁定：以本机 macOS arm64 实测可用为准（OCR0 探测后回填 PINNED_*），见规格 §5.1。
# 用法: bash scripts/ocr/setup_venv.sh [venv_dir]
set -euo pipefail

VENV_DIR="${1:-${OCR_VENV:-.venv-ocr}}"

# OCR0 实测锁定的精确版本（macOS arm64 / python3.12 实证可安装，2026-11-27，见规格 §5.1）；
# paddlepaddle / paddleocr 不锁补丁位会引入不兼容断代，统一精确锁定。
PINNED_PADDLE="${OCR_PADDLE_VERSION:-3.3.1}"
PINNED_PADDLEOCR="${OCR_PADDLEOCR_VERSION:-3.7.0}"
PINNED_PYPDFIUM2="${OCR_PYPDFIUM2_VERSION:-5.15.2}"
PINNED_FASTAPI="${OCR_FASTAPI_VERSION:-0.165.0}"
PINNED_UVICORN="${OCR_UVICORN_VERSION:-0.54.0}"
PINNED_MULTIPART="${OCR_MULTIPART_VERSION:-0.0.34}"
PINNED_PYPDF="${OCR_PYPDF_VERSION:-7.2.0}"

echo "== create venv at $VENV_DIR (python3.12 -> python3.11 -> python3) =="
PY=python3.12; command -v "$PY" >/dev/null 2>&1 || { PY=python3.11; }
command -v "$PY" >/dev/null 2>&1 || PY=python3
"$PY" -m venv "$VENV_DIR"

echo "== install pinned deps into sidecar venv =="
"$VENV_DIR/bin/pip" install --upgrade pip
"$VENV_DIR/bin/pip" install \
  "paddlepaddle==$PINNED_PADDLE" \
  "paddleocr==$PINNED_PADDLEOCR" \
  "pypdfium2==$PINNED_PYPDFIUM2" \
  "fastapi==$PINNED_FASTAPI" \
  "uvicorn[standard]==$PINNED_UVICORN" \
  "python-multipart==$PINNED_MULTIPART" \
  "pypdf==$PINNED_PYPDF"

echo "== verify install =="
"$VENV_DIR/bin/python" - <<'PYEOF'
from importlib.metadata import version
for pkg in ("paddlepaddle", "paddleocr", "pypdfium2", "fastapi", "uvicorn",
            "python-multipart", "pypdf"):
    print(pkg, version(pkg))
PYEOF

echo
echo "Next steps:"
echo "  1. .venv-ocr/bin/python scripts/ocr/poc_benchmark.py --printed <样本> --handwritten <样本>  # OCR0 实测"
echo "  2. OCR1 合入后: cp scripts/ocr/env.example .env-ocr && bash scripts/ocr/start_sidecar.sh"
