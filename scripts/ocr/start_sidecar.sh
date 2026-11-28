#!/usr/bin/env bash
# 启动 OCR sidecar（独立 venv）— OCR1（PDF_SCAN_OCR_FALLBACK_SPEC §3.2.1 / §3.4）。
# 绑定 loopback + Bearer 鉴权；主 venv 永不 import paddleocr / paddle / pypdfium2（红线）。
# 用法: bash scripts/ocr/start_sidecar.sh [venv_dir] [env_file]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
VENV_DIR="${1:-${OCR_VENV:-$REPO_ROOT/.venv-ocr}}"
ENV_FILE="${2:-${OCR_ENV_FILE:-$REPO_ROOT/.env-ocr}}"

# 相对参数按调用方 CWD 绝对化（与 pageindex 先例同口径：存在性检查与 cd 后的
# source / exec 必须指向同一路径）。
[ "$VENV_DIR" = "${VENV_DIR#/}" ] && VENV_DIR="$PWD/$VENV_DIR"
[ "$ENV_FILE" = "${ENV_FILE#/}" ] && ENV_FILE="$PWD/$ENV_FILE"

[ -x "$VENV_DIR/bin/python" ] || { echo "ocr venv missing at $VENV_DIR (run scripts/ocr/setup_venv.sh first)"; exit 1; }
[ -f "$ENV_FILE" ] || { echo "env file $ENV_FILE missing (cp scripts/ocr/env.example $ENV_FILE)"; exit 1; }

cd "$REPO_ROOT"

# 导出 env 文件（set -a 使 export 自动应用于后续命令）。
set -a; source "$ENV_FILE"; set +a

# Bearer Token 必须非空（§3.2.1：未配置时启动 fail-fast）。
if [ -z "${OCR_API_TOKEN:-}" ]; then
  echo "OCR_API_TOKEN must be set (see scripts/ocr/env.example)" >&2
  exit 2
fi

HOST="${OCR_HOST:-127.0.0.1}"
PORT="${OCR_PORT:-8586}"

echo "== start ocr sidecar: host=$HOST port=$PORT (env: $ENV_FILE) =="
# 启动日志落实际安装的上游版本（对齐 KE0：实际版本随 venv 漂移，须打印实际值供审计）。
"$VENV_DIR/bin/python" - <<'PYEOF'
from importlib.metadata import version
for pkg in ("paddleocr", "paddlepaddle", "pypdfium2"):
    try:
        print(f"== {pkg} version: {version(pkg)} ==")
    except Exception:
        print(f"== {pkg} version: unknown ==")
PYEOF

exec "$VENV_DIR/bin/python" "$SCRIPT_DIR/server.py"
