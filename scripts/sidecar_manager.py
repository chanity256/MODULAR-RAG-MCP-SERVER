"""Sidecar 托管编排（WEBUI_SIDECAR_SPEC WS0；MULTI_SIDECAR_MANAGEMENT_SPEC MS1 扩展为注册表）。

探活 → 拉起 → 等健康 → 随主进程退出回收。Web UI 唯一托管入口
（``start_api.py --manage-sidecar``）经注册表（:data:`REGISTRY`）托管全部已启用的
sidecar（Sirchmunk / PageIndex / OCR）。只做 subprocess 拉起 + urllib 探活，
主 venv 永不 import sirchmunk / pageindex / paddleocr（各 sidecar 进程隔离红线不变）。

注意：本模块刻意不使用 ``from __future__ import annotations``——单元测试经
importlib 按路径加载本模块（未注册 sys.modules），字符串化注解会让
``@dataclass`` 的类型解析在 ``sys.modules`` 查找时崩溃；本模块无前向引用，直接用运行期类型。
"""

import os
import signal
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
SIDECAR_STARTUP_TIMEOUT_S = 60.0


@dataclass(frozen=True)
class SidecarSpec:
    """单个 sidecar 的注册表条目（名称、配置路径、探活路径、启动脚本与超时）。"""

    name: str                       # "sirchmunk" | "pageindex" | "ocr"（--sidecars 取值）
    settings_path: tuple[str, ...]  # Settings 上配置对象的逐级属性路径
    status_path: str                # 探活路径（任何 HTTP 响应即存活）
    script: Path                    # 相对仓库根的启动脚本（按 root 解析）
    hint: str                       # 启动失败提示（venv / env 排查方向）
    startup_timeout_s: float = SIDECAR_STARTUP_TIMEOUT_S


SIRCHMUNK = SidecarSpec(
    name="sirchmunk",
    settings_path=("agentic_search",),
    status_path="/api/v1/search/status",
    script=Path("scripts") / "sirchmunk" / "start_sidecar.sh",
    hint="检查 .env-sirchmunk 与 .venv-sirchmunk",
)
PAGEINDEX = SidecarSpec(
    name="pageindex",
    settings_path=("tree_search",),
    status_path="/api/v1/status",
    script=Path("scripts") / "pageindex" / "start_sidecar.sh",
    hint="检查 .env-pageindex 与 .venv-pageindex（PAGEINDEX_API_TOKEN）",
)
OCR = SidecarSpec(
    name="ocr",
    settings_path=("ingestion", "ocr"),
    status_path="/api/v1/status",
    script=Path("scripts") / "ocr" / "start_sidecar.sh",
    hint="检查 .venv-ocr 与 .env-ocr（OCR_API_TOKEN）",
)

# 顺序即拉起顺序（sirchmunk → pageindex → ocr）；回收按其逆序（MS 规格 D3）。
REGISTRY: tuple[SidecarSpec, ...] = (SIRCHMUNK, PAGEINDEX, OCR)

# 兼容 WS0 的模块级绝对路径常量（指向 Sirchmunk 启动脚本）。
SIDECAR_SCRIPT = _ROOT / SIRCHMUNK.script

__all__ = [
    "OCR",
    "PAGEINDEX",
    "REGISTRY",
    "SIDECAR_SCRIPT",
    "SIDECAR_STARTUP_TIMEOUT_S",
    "SIRCHMUNK",
    "SidecarSpec",
    "ensure_managed",
    "ensure_sidecar",
    "sidecar_healthy",
    "stop_managed",
    "stop_sidecar",
]


def sidecar_healthy(
    base_url: str,
    timeout: float = 2.0,
    *,
    status_path: str = "/api/v1/search/status",
) -> bool:
    """探活 sidecar：任何 HTTP 响应（含 401 鉴权拒绝）都算进程存活。"""
    try:
        with urllib.request.urlopen(f"{base_url.rstrip('/')}{status_path}", timeout=timeout):
            return True
    except urllib.error.HTTPError:
        return True  # 有响应即存活（无 token 时 401/500 也算）
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def ensure_managed(
    spec: SidecarSpec,
    settings: object,
    *,
    root: Path = _ROOT,
    probe: Callable[[str], bool] | None = None,
    startup_timeout_s: float | None = None,
) -> subprocess.Popen | None:
    """按注册表条目确保单个 sidecar 就绪（:func:`ensure_sidecar` 的通用版）。

    Args:
        spec: 注册表条目（:data:`REGISTRY` 之一）。
        settings: 已加载的 ``Settings``。
        root: 仓库根（启动脚本的工作目录，相对脚本路径按其解析）。
        probe: 探活函数，默认 :func:`sidecar_healthy`；调用方可注入替代实现。
        startup_timeout_s: 健康等待上限，默认 ``spec.startup_timeout_s``。

    Returns:
        本调用拉起的 sidecar 进程（调用方负责在退出时回收）；
        未启用 / 复用外部实例 / 启动失败时返回 ``None``。
    """
    _probe: Callable[[str], bool] = (
        # 默认探活透传 spec.status_path（MS3.1 P1）：PageIndex / OCR 探 /api/v1/status，
        # 不直接赋 sidecar_healthy 以免回退到 Sirchmunk 的 /api/v1/search/status。
        (lambda url: sidecar_healthy(url, status_path=spec.status_path))
        if probe is None
        else probe
    )
    _timeout_s = spec.startup_timeout_s if startup_timeout_s is None else startup_timeout_s
    config_path = ".".join(spec.settings_path)
    prefix = f"[sidecar:{spec.name}]"
    cfg: object = settings
    for attr in spec.settings_path:
        cfg = getattr(cfg, attr)
    if not getattr(cfg, "enabled", False):
        print(f"{prefix} {config_path}.enabled=false，跳过")
        return None
    base_url = getattr(cfg, "base_url")
    if _probe(base_url):
        print(f"{prefix} sidecar 已在运行（{base_url}），直接复用")
        return None
    script = spec.script if spec.script.is_absolute() else root / spec.script
    if not script.exists():
        print(f"{prefix} 警告：找不到 {script}，{spec.hint}；仅启动主服务")
        return None

    print(f"{prefix} 启动 {spec.name} sidecar（{base_url}）……")
    # 独立进程组（MS3.1 P2）：start_sidecar.sh 在 exec 之前可能还有 preflight /
    # 版本探测等子进程，整组回收才能避免这些 exec 前孤儿残留。
    proc = subprocess.Popen(["bash", str(script)], cwd=str(root), start_new_session=True)
    deadline = time.monotonic() + _timeout_s
    try:
        while time.monotonic() < deadline:
            if _probe(base_url):
                print(f"{prefix} sidecar 就绪（pid={proc.pid}）")
                return proc
            if proc.poll() is not None:
                print(f"{prefix} 警告：sidecar 启动脚本退出（exit={proc.returncode}），"
                      f"{spec.hint}；{spec.name} 功能不可用，仅启动主服务")
                return None
            time.sleep(1)
    except BaseException:
        stop_sidecar(proc)  # 轮询中被中断（Ctrl-C / SIGTERM）：先回收再原样重抛（MS D7）
        raise
    stop_sidecar(proc)  # 超时：TERM → 等 10s → KILL（不再裸调 terminate）
    print(f"{prefix} 警告：sidecar 启动超时，已终止；请核对 settings.yaml 的 {config_path}.base_url "
          "与 .env-* 端口是否一致；仅启动主服务")
    return None


def ensure_sidecar(
    settings: object,
    *,
    root: Path = _ROOT,
    probe: Callable[[str], bool] | None = None,
    startup_timeout_s: float | None = None,
) -> subprocess.Popen | None:
    """按配置确保 Sirchmunk sidecar 就绪（WS0 兼容入口，:func:`ensure_managed` 薄包装）。

    Args:
        settings: 已加载的 ``Settings``。
        root: 仓库根（start_sidecar.sh 的工作目录）。
        probe: 探活函数，默认 :func:`sidecar_healthy`；调用方可注入替代实现。
        startup_timeout_s: 健康等待上限，默认 :data:`SIDECAR_STARTUP_TIMEOUT_S`。

    Returns:
        本调用拉起的 sidecar 进程（调用方负责在退出时终止）；
        复用外部实例 / agentic 关闭 / 启动失败时返回 ``None``。
    """
    return ensure_managed(
        SIRCHMUNK, settings, root=root, probe=probe, startup_timeout_s=startup_timeout_s
    )


def _signal_proc(proc: subprocess.Popen, sig: signal.Signals) -> None:
    """向 sidecar 进程发信号：进程组长优先整组发送，fake 句柄 / 非组长回退单进程。

    MS3.1 P2：拉起时 ``start_new_session=True`` 使服务进程为组长，``os.killpg``
    能连同 ``exec`` 之前的子进程（preflight / 版本探测等）一起回收；
    单测 fake 句柄或非组长进程回退 ``terminate()`` / ``kill()``。
    """
    _getpgid = getattr(os, "getpgid", None)
    _killpg = getattr(os, "killpg", None)
    if _getpgid is not None and _killpg is not None:
        try:
            pgid = _getpgid(proc.pid)
        except (OSError, ProcessLookupError):
            pgid = None
        if pgid is not None and pgid == proc.pid:  # 仅对自建进程组（组长）整组发
            try:
                _killpg(pgid, sig)
                return
            except (OSError, ProcessLookupError):
                pass  # 组已不存在：按单进程回退兜底
    if sig == signal.SIGKILL:
        proc.kill()
    else:
        proc.terminate()


def stop_sidecar(proc: subprocess.Popen | None) -> None:
    """回收本入口拉起的 sidecar（先 TERM，10s 不退再 KILL）；``None`` 为无操作。"""
    if proc is None or proc.poll() is not None:
        return
    print("[sidecar] 停止 sidecar……")
    _signal_proc(proc, signal.SIGTERM)
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        _signal_proc(proc, signal.SIGKILL)
        proc.wait(timeout=5)


def stop_managed(procs: Sequence[subprocess.Popen | None]) -> None:
    """逆序回收托管列表（MS 规格 D8）；单个失败打印警告并继续回收其余项。

    MS3.1 P1：循环中途收到 ``BaseException``（回收期的二次 ``SIGTERM`` /
    ``Ctrl-C``）不中断剩余回收，全部处理完后原样重抛。
    """
    interrupted: BaseException | None = None
    for proc in reversed(list(procs)):
        try:
            stop_sidecar(proc)
        except BaseException as exc:
            if isinstance(exc, Exception):
                print(f"[sidecar] 警告：回收 sidecar 进程失败（{exc!r}）")
            elif interrupted is None:
                interrupted = exc
    if interrupted is not None:
        raise interrupted
