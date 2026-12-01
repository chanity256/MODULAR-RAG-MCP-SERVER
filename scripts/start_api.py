"""Web API 启动脚本（WEBUI_CHAT_SPEC WC2.1；WS0 增加 ``--manage-sidecar``，MS 系列扩展为多 sidecar）。

用法::

    python scripts/start_api.py
    python scripts/start_api.py --host 127.0.0.1 --port 8600
    python scripts/start_api.py --serve-ui --manage-sidecar
    python scripts/start_api.py --serve-ui --manage-sidecar --sidecars ocr,pageindex
    RAG_API_TOKEN=... python scripts/start_api.py --host 0.0.0.0

默认监听 ``api.host:api.port``（127.0.0.1:8600）。未配置 ``RAG_API_TOKEN`` 时
只允许 loopback 绑定，否则启动即失败（见 ``api.security.validate_api_binding``）。
``api.enabled`` 为 false 时拒绝启动，除非显式传 ``--force``。

``--manage-sidecar``（WS0，默认不传不托管；MS 系列扩展）：遍历 sidecar 注册表
（Sirchmunk / PageIndex / OCR），对配置已启用的逐个探活、未运行则拉起对应
``start_sidecar.sh`` 并等健康，API 退出（含启动中途被中断）时按逆序回收由本脚本
拉起的实例（已在外部运行的只复用、不接管）。``--sidecars <name,...>`` 可只托管
列出的子集（默认 = 全部已启用）。
"""

from __future__ import annotations

import argparse
import signal
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
DEFAULT_CONFIG_PATH = _ROOT / "config" / "settings.yaml"

# sidecar 编排在同目录的共享模块（WS0；MS1 起为注册表 + 通用编排）；importlib
# 按路径加载本文件的测试不会带 scripts/ 到 sys.path，这里自行补上。
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import sidecar_manager

__all__ = ["DEFAULT_CONFIG_PATH", "build_parser", "main", "resolve_api_settings"]


def _parse_sidecars(value: str) -> frozenset[str]:
    """``--sidecars`` 解析（MS 规格 D9）：逗号分隔的注册表名，严格校验、去空白、去重。"""
    names = {part.strip() for part in value.split(",")}
    known = {spec.name for spec in sidecar_manager.REGISTRY}
    if "" in names or not names <= known:
        raise argparse.ArgumentTypeError(
            f"无效的 --sidecars 取值 {value!r}：必须是逗号分隔的注册表名"
            f"（{' / '.join(spec.name for spec in sidecar_manager.REGISTRY)}），"
            "不允许空段或未知名（大小写敏感）"
        )
    return frozenset(names)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Start the Modular RAG FastAPI server.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH), help="配置文件路径")
    parser.add_argument("--host", default=None, help="覆盖 api.host")
    parser.add_argument("--port", type=int, default=None, help="覆盖 api.port")
    parser.add_argument("--force", action="store_true", help="api.enabled=false 时仍然启动")
    parser.add_argument("--serve-ui", action="store_true", help="覆盖 api.serve_ui=true（托管 api.static_dir）")
    parser.add_argument(
        "--manage-sidecar",
        action="store_true",
        help="托管全部已启用的 sidecar（sirchmunk / pageindex / ocr），退出时逆序回收",
    )
    parser.add_argument(
        "--sidecars",
        type=_parse_sidecars,
        default=None,
        metavar="NAME[,NAME...]",
        help="只托管列出的 sidecar 子集（默认 = 全部已启用；仅在 --manage-sidecar 时生效）",
    )
    return parser


def resolve_api_settings(settings: object, args: argparse.Namespace) -> object:
    """命令行参数覆盖配置，返回新的 ``Settings``（不修改入参）。"""
    api = settings.api  # type: ignore[attr-defined]
    overrides: dict[str, object] = {}
    if args.host is not None:
        overrides["host"] = args.host
    if args.port is not None:
        overrides["port"] = int(args.port)
    if getattr(args, "serve_ui", False):
        overrides["serve_ui"] = True
    return replace(settings, api=replace(api, **overrides)) if overrides else settings  # type: ignore[type-var]


def _sidecar_config(settings: object, spec: sidecar_manager.SidecarSpec) -> object:
    """沿注册表条目的 settings_path 逐级取配置对象（读 enabled 判断是否托管）。"""
    cfg: object = settings
    for attr in spec.settings_path:
        cfg = getattr(cfg, attr)
    return cfg


def _manage_sidecars(
    settings: object,
    selected: frozenset[str] | None,
    managed: list[subprocess.Popen | None],
) -> None:
    """MS 系列：遍历注册表拉起已启用的 sidecar，逐个追加进 ``managed``（D8 口径）。

    ``managed`` 由调用方持有并就地追加（MS D7）：拉起中途抛出异常时，
    已拉起的实例仍在列表中，``finally`` 据此完成回收。口径：

    - 未被 ``selected`` 选中的 sidecar 直接忽略、不打印；
    - 选中但配置未启用的打印跳过提示到 stderr，不报错；
    - Sirchmunk 经 ``ensure_sidecar`` 调用（WS0 兼容：返回值无论是否为 ``None``
      都进回收列表）；PageIndex / OCR 只有非 ``None`` 句柄才进回收列表。
    """
    for spec in sidecar_manager.REGISTRY:
        if selected is not None and spec.name not in selected:
            continue  # 未选中：静默忽略（MS 规格 §3.1）
        config_path = ".".join(spec.settings_path)
        if not getattr(_sidecar_config(settings, spec), "enabled", False):
            print(f"[api] --manage-sidecar：{config_path}.enabled=false，跳过 {spec.name}", file=sys.stderr)
            continue
        if spec is sidecar_manager.SIRCHMUNK:
            managed.append(sidecar_manager.ensure_sidecar(settings))
        else:
            proc = sidecar_manager.ensure_managed(spec, settings)
            if proc is not None:
                managed.append(proc)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.sidecars is not None and not args.manage_sidecar:
        print("[api] --sidecars 仅在 --manage-sidecar 时生效，已忽略", file=sys.stderr)
    sys.path.insert(0, str(_SRC))

    import uvicorn

    from api.app import create_app
    from core.settings import ConfigError, load_settings
    from observability.logger import setup_app_logging

    try:
        settings = resolve_api_settings(load_settings(args.config), args)
        from libs.agentic_search.local_roots import ensure_local_roots

        ensure_local_roots(settings.agentic_search)  # AR1：预建 data/ 下白名单根（如 data/uploads）
        ensure_local_roots(settings.tree_search)  # PI5：tree_search 白名单根同口径预建（disabled 时空操作）
        api = settings.api  # type: ignore[attr-defined]
        if not api.enabled and not args.force:
            print("api.enabled is false; set api.enabled: true or pass --force", file=sys.stderr)
            return 2
        app = create_app(settings)  # type: ignore[arg-type]
    except ConfigError as exc:
        print(f"[api] configuration error: {exc}", file=sys.stderr)
        return 2

    setup_app_logging(settings, "api")

    managed: list[subprocess.Popen | None] = []
    prev_sigterm = None
    if args.manage_sidecar:
        # SIGTERM（kill）默认直接终止、不走 finally，会留下孤儿 sidecar；转成
        # SystemExit 让下方 try/finally 统一回收（uvicorn 启动后由其自身的
        # 信号处理优雅关闭、正常返回，finally 照样执行）。
        # MS D7：在进入拉起循环之前注册，启动中途被中断也走 finally 回收。
        def _raise_exit(signum: int, frame: object) -> None:
            # MS3.1 P1：触发时同步屏蔽 SIGTERM，回收期间二次 kill 不再中断 stop_managed
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            raise SystemExit(0)

        prev_sigterm = signal.signal(signal.SIGTERM, _raise_exit)

    try:
        if args.manage_sidecar:
            # 拉起循环与 uvicorn.run 同在一个 try（MS D7）：任何一侧抛出
            # （含第 2/3 个 sidecar 启动中途的 Ctrl-C / SIGTERM），finally 都
            # 会逆序回收已拉起的实例；正在轮询的子进程由 ensure_managed 自行回收。
            _manage_sidecars(settings, args.sidecars, managed)
        # log_config=None：uvicorn 默认 dictConfig 会给 "uvicorn" logger 设 propagate=False，
        # 日志到不了 root 的文件 handler；不配置时由 root（stderr + 按日文件）统一输出。
        uvicorn.run(app, host=api.host, port=api.port, log_level="info", log_config=None)
        return 0
    finally:
        if args.manage_sidecar:
            # MS3.1 P1：先屏蔽回收期重入 SIGTERM；内层 finally 保证无论
            # stop_managed 是否抛出（含 BaseException）都恢复原处理器。
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            try:
                sidecar_manager.stop_managed(managed)
            finally:
                signal.signal(signal.SIGTERM, prev_sigterm)


if __name__ == "__main__":
    raise SystemExit(main())
