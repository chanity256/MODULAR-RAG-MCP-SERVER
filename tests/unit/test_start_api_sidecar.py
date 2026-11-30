"""``scripts/start_api.py --manage-sidecar`` 托管编排单测（WEBUI_SIDECAR_SPEC WS0）。

不真正启动 uvicorn / sidecar：``uvicorn.run`` 与 ``sidecar_manager`` 的编排函数
全部注入 fake，零网络。
"""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import replace
from pathlib import Path

import pytest
import uvicorn

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "start_api.py"
_spec = importlib.util.spec_from_file_location("start_api_script_ws0", _SCRIPT)
start_api = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(start_api)


class FakeProc:
    pid = 4321

    def poll(self):
        return None


@pytest.fixture
def run_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kwargs: calls.append(kwargs))
    monkeypatch.delenv("RAG_API_TOKEN", raising=False)
    return calls


@pytest.fixture
def inject_settings(monkeypatch):
    """注入指定 ``agentic_search.enabled`` 的 Settings（默认配置 agentic 为 true，须显式覆盖）。"""
    from core.settings import load_settings

    def _inject(enabled: bool):
        settings = load_settings(start_api.DEFAULT_CONFIG_PATH)
        settings = replace(
            settings, agentic_search=replace(settings.agentic_search, enabled=enabled)
        )
        monkeypatch.setattr("core.settings.load_settings", lambda config_path: settings)
        return settings

    return _inject


def test_manage_sidecar_flag_defaults_off():
    assert start_api.build_parser().parse_args([]).manage_sidecar is False
    assert start_api.build_parser().parse_args(["--manage-sidecar"]).manage_sidecar is True


def test_manage_sidecar_default_off_never_touches_sidecar(run_calls, monkeypatch):
    """不传 ``--manage-sidecar``：完全不进入托管路径（现状不变）。"""
    import sidecar_manager

    def fail(*a, **k):
        raise AssertionError("should not manage sidecar")

    monkeypatch.setattr(sidecar_manager, "ensure_sidecar", fail)
    monkeypatch.setattr(sidecar_manager, "stop_sidecar", fail)
    assert start_api.main(["--force"]) == 0
    assert len(run_calls) == 1


def test_manage_sidecar_skips_when_agentic_disabled(run_calls, monkeypatch, capsys, inject_settings):
    """agentic 关闭：只打提示不报错，uvicorn 照常启动。"""
    import sidecar_manager

    inject_settings(enabled=False)

    def fail(*a, **k):
        raise AssertionError("should not manage sidecar")

    monkeypatch.setattr(sidecar_manager, "ensure_sidecar", fail)
    assert start_api.main(["--force", "--manage-sidecar"]) == 0
    assert len(run_calls) == 1
    assert "agentic_search.enabled=false" in capsys.readouterr().err


def test_manage_sidecar_ensures_before_uvicorn_and_stops_after(monkeypatch, inject_settings):
    """编排顺序：探活/拉起 → uvicorn → 退出回收（先于 uvicorn 启动、后于其退出）。"""
    import sidecar_manager

    inject_settings(enabled=True)
    order: list[str] = []
    proc = FakeProc()
    monkeypatch.setattr(sidecar_manager, "ensure_sidecar", lambda s: (order.append("ensure"), proc)[1])
    monkeypatch.setattr(sidecar_manager, "stop_sidecar", lambda p: order.append(f"stop:{p is proc}"))
    monkeypatch.setattr(uvicorn, "run", lambda app, **k: order.append("uvicorn"))
    monkeypatch.delenv("RAG_API_TOKEN", raising=False)

    assert start_api.main(["--force", "--manage-sidecar"]) == 0
    assert order == ["ensure", "uvicorn", "stop:True"]


def test_manage_sidecar_failure_is_not_fatal(run_calls, monkeypatch, inject_settings):
    """拉起失败/超时（返回 None）不致命：API 照常启动，回收收到 None 为无操作。"""
    import sidecar_manager

    inject_settings(enabled=True)
    stops: list[object] = []
    monkeypatch.setattr(sidecar_manager, "ensure_sidecar", lambda s: None)
    monkeypatch.setattr(sidecar_manager, "stop_sidecar", lambda p: stops.append(p))

    assert start_api.main(["--force", "--manage-sidecar"]) == 0
    assert len(run_calls) == 1
    assert stops == [None]


# ---------------------------------------------------------------------------
# MULTI_SIDECAR_MANAGEMENT_SPEC MS2：多 sidecar 托管 + --sidecars + 中断安全
# （以下均为新增用例；既有 5 例零断言改动）
# ---------------------------------------------------------------------------


class NamedProc:
    """带名字的 fake 进程句柄（断言回收顺序用）。"""

    def __init__(self, name: str):
        self.name = name
        self.pid = 1

    def poll(self):
        return None


def _inject_enabled(monkeypatch, *, agentic: bool = False, pageindex: bool = False, ocr: bool = False):
    """注入三个 sidecar 各自 enabled 的 Settings（ingestion.ocr 为嵌套路径）。"""
    from core.settings import load_settings

    settings = load_settings(start_api.DEFAULT_CONFIG_PATH)
    settings = replace(
        settings,
        agentic_search=replace(settings.agentic_search, enabled=agentic),
        tree_search=replace(settings.tree_search, enabled=pageindex),
        ingestion=replace(
            settings.ingestion, ocr=replace(settings.ingestion.ocr, enabled=ocr)
        ),
    )
    monkeypatch.setattr("core.settings.load_settings", lambda config_path: settings)
    return settings


def test_sidecars_parsing_rules():
    """``--sidecars`` 解析（MS 规格 D9 / §3.4 表格逐行）。"""
    parser = start_api.build_parser()
    assert parser.parse_args([]).sidecars is None
    assert parser.parse_args(["--sidecars", "ocr"]).sidecars == frozenset({"ocr"})
    assert parser.parse_args(["--sidecars", "ocr, pageindex"]).sidecars == frozenset(
        {"pageindex", "ocr"}
    )
    assert parser.parse_args(["--sidecars", "ocr,ocr"]).sidecars == frozenset({"ocr"})
    for bad in ["", ",", "ocr,", ",ocr", "foo", "OCR"]:
        with pytest.raises(SystemExit) as exc:
            parser.parse_args(["--sidecars", bad])
        assert exc.value.code == 2


def test_all_enabled_ensure_order_and_reverse_stop(monkeypatch):
    """三者都启用：拉起顺序 sirchmunk → pageindex → ocr（uvicorn 前），回收逆序（uvicorn 后）。"""
    import sidecar_manager

    _inject_enabled(monkeypatch, agentic=True, pageindex=True, ocr=True)
    order: list[str] = []
    procs = {name: NamedProc(name) for name in ("sirchmunk", "pageindex", "ocr")}
    monkeypatch.setattr(
        sidecar_manager,
        "ensure_sidecar",
        lambda s: (order.append("ensure:sirchmunk"), procs["sirchmunk"])[1],
    )

    def fake_ensure_managed(spec, settings):
        order.append(f"ensure:{spec.name}")
        return procs[spec.name]

    monkeypatch.setattr(sidecar_manager, "ensure_managed", fake_ensure_managed)
    monkeypatch.setattr(sidecar_manager, "stop_sidecar", lambda p: order.append(f"stop:{p.name}"))
    monkeypatch.setattr(uvicorn, "run", lambda app, **k: order.append("uvicorn"))
    monkeypatch.delenv("RAG_API_TOKEN", raising=False)

    assert start_api.main(["--force", "--manage-sidecar"]) == 0
    assert order == [
        "ensure:sirchmunk",
        "ensure:pageindex",
        "ensure:ocr",
        "uvicorn",
        "stop:ocr",
        "stop:pageindex",
        "stop:sirchmunk",
    ]


def test_ocr_only_enabled_manages_ocr_while_agentic_disabled(monkeypatch, run_calls, capsys):
    """agentic 关闭而 OCR 启用：Sirchmunk 打印跳过提示，OCR 仍被托管（MS 核心缺陷修复）。"""
    import sidecar_manager

    _inject_enabled(monkeypatch, agentic=False, ocr=True)

    def fail(*a, **k):
        raise AssertionError("sirchmunk should not be ensured")

    monkeypatch.setattr(sidecar_manager, "ensure_sidecar", fail)
    proc = NamedProc("ocr")
    monkeypatch.setattr(sidecar_manager, "ensure_managed", lambda spec, s: proc)
    stops: list[object] = []
    monkeypatch.setattr(sidecar_manager, "stop_sidecar", lambda p: stops.append(p))

    assert start_api.main(["--force", "--manage-sidecar"]) == 0
    assert len(run_calls) == 1
    assert "agentic_search.enabled=false" in capsys.readouterr().err
    assert stops == [proc]


def test_sidecars_subset_only_manages_selected(monkeypatch, run_calls, capsys):
    """``--sidecars ocr``：只托管 OCR；Sirchmunk 即使已启用也不探活、不打印。"""
    import sidecar_manager

    _inject_enabled(monkeypatch, agentic=True, ocr=True)

    def fail(*a, **k):
        raise AssertionError("sirchmunk should not be ensured")

    monkeypatch.setattr(sidecar_manager, "ensure_sidecar", fail)
    ensured: list[str] = []
    proc = NamedProc("ocr")

    def fake_ensure_managed(spec, settings):
        ensured.append(spec.name)
        return proc

    monkeypatch.setattr(sidecar_manager, "ensure_managed", fake_ensure_managed)
    stops: list[object] = []
    monkeypatch.setattr(sidecar_manager, "stop_sidecar", lambda p: stops.append(p))

    assert start_api.main(["--force", "--manage-sidecar", "--sidecars", "ocr"]) == 0
    assert len(run_calls) == 1
    assert ensured == ["ocr"]
    assert stops == [proc]
    assert "sirchmunk" not in capsys.readouterr().err  # 未选中：静默忽略


def test_middle_sidecar_failure_is_not_fatal(monkeypatch, run_calls):
    """中间一个失败（PageIndex 返回 None）：其余照常拉起与回收，API 照常启动。"""
    import sidecar_manager

    _inject_enabled(monkeypatch, agentic=True, pageindex=True, ocr=True)
    proc_s, proc_o = NamedProc("sirchmunk"), NamedProc("ocr")
    monkeypatch.setattr(sidecar_manager, "ensure_sidecar", lambda s: proc_s)

    def fake_ensure_managed(spec, settings):
        # 仅 PageIndex 启动失败（返回 None）；OCR 照常拉起并进回收列表（§4.2）
        return None if spec.name == "pageindex" else proc_o

    monkeypatch.setattr(sidecar_manager, "ensure_managed", fake_ensure_managed)
    stops: list[object] = []
    monkeypatch.setattr(sidecar_manager, "stop_sidecar", lambda p: stops.append(p))

    assert start_api.main(["--force", "--manage-sidecar"]) == 0
    assert len(run_calls) == 1
    assert stops == [proc_o, proc_s]  # 失败的 pageindex 不进回收列表


def test_reused_instances_are_not_recycled(monkeypatch, run_calls):
    """复用的 PageIndex / OCR 不触发 stop_sidecar；被复用的 Sirchmunk 只收到 stop_sidecar(None)。"""
    import sidecar_manager

    _inject_enabled(monkeypatch, agentic=True, pageindex=True, ocr=True)
    monkeypatch.setattr(sidecar_manager, "ensure_sidecar", lambda s: None)
    monkeypatch.setattr(sidecar_manager, "ensure_managed", lambda spec, s: None)
    stops: list[object] = []
    monkeypatch.setattr(sidecar_manager, "stop_sidecar", lambda p: stops.append(p))

    assert start_api.main(["--force", "--manage-sidecar"]) == 0
    assert len(run_calls) == 1
    assert stops == [None]


@pytest.mark.parametrize("exc_type", [KeyboardInterrupt, SystemExit])
def test_interrupt_during_startup_recovers_and_propagates(monkeypatch, run_calls, exc_type):
    """启动中途中断：uvicorn 未启动、已拉起的 Sirchmunk 被回收、异常向外传播（MS D7）。"""
    import sidecar_manager

    _inject_enabled(monkeypatch, agentic=True, pageindex=True)
    proc_s = NamedProc("sirchmunk")
    monkeypatch.setattr(sidecar_manager, "ensure_sidecar", lambda s: proc_s)

    def boom(spec, settings):
        raise exc_type()

    monkeypatch.setattr(sidecar_manager, "ensure_managed", boom)
    stops: list[object] = []
    monkeypatch.setattr(sidecar_manager, "stop_sidecar", lambda p: stops.append(p))

    with pytest.raises(exc_type):
        start_api.main(["--force", "--manage-sidecar"])
    assert stops == [proc_s]
    assert run_calls == []


def test_sigterm_handler_restored_after_main(monkeypatch, run_calls):
    """运行期（拉起 / uvicorn / 回收）自定义 SIGTERM 处理器已生效且回收期屏蔽重入，退出后恢复（MS3.1 P2/P1）。"""
    import signal

    import sidecar_manager

    _inject_enabled(monkeypatch, agentic=True)
    seen = {}
    proc = NamedProc("sirchmunk")

    def fake_ensure(settings):
        seen["during_ensure"] = signal.getsignal(signal.SIGTERM)
        return proc

    def fake_stop(p):
        seen["during_stop"] = signal.getsignal(signal.SIGTERM)

    monkeypatch.setattr(sidecar_manager, "ensure_sidecar", fake_ensure)
    monkeypatch.setattr(sidecar_manager, "stop_sidecar", fake_stop)
    monkeypatch.setattr(
        uvicorn, "run", lambda app, **k: seen.setdefault("during_run", signal.getsignal(signal.SIGTERM))
    )
    before = signal.getsignal(signal.SIGTERM)

    assert start_api.main(["--force", "--manage-sidecar"]) == 0
    assert seen["during_ensure"] is not before  # 拉起循环期自定义处理器已生效
    assert seen["during_run"] is not before  # uvicorn 运行期仍生效
    assert seen["during_stop"] == signal.SIG_IGN  # 回收期已屏蔽重入 SIGTERM（MS3.1 P1）
    assert signal.getsignal(signal.SIGTERM) == before  # 退出后恢复


def test_sigterm_handler_never_touched_without_flag(monkeypatch, run_calls):
    """不传 --manage-sidecar 时从未调用 signal.signal(SIGTERM, ...)（MS3.1 P2 有效性断言）。"""
    import signal

    calls = []
    real_signal = signal.signal

    def spy(signum, handler):
        calls.append(signum)
        return real_signal(signum, handler)

    monkeypatch.setattr(signal, "signal", spy)
    before = signal.getsignal(signal.SIGTERM)

    assert start_api.main(["--force"]) == 0
    assert signal.SIGTERM not in calls
    assert signal.getsignal(signal.SIGTERM) == before


@pytest.mark.parametrize("exc_type", [KeyboardInterrupt, SystemExit])
def test_recycle_masks_sigterm_and_recovers_all_then_reraises(monkeypatch, run_calls, exc_type):
    """回收期二次中断（MS3.1 P1）：SIGTERM 已屏蔽为 SIG_IGN、剩余句柄仍被回收、处理器恢复、异常重抛。"""
    import signal

    import sidecar_manager

    _inject_enabled(monkeypatch, agentic=True, pageindex=True, ocr=True)
    procs = {name: NamedProc(name) for name in ("sirchmunk", "pageindex", "ocr")}
    monkeypatch.setattr(sidecar_manager, "ensure_sidecar", lambda s: procs["sirchmunk"])
    monkeypatch.setattr(sidecar_manager, "ensure_managed", lambda spec, s: procs[spec.name])
    seen = []

    def fake_stop(p):
        seen.append((p, signal.getsignal(signal.SIGTERM)))
        if p is procs["pageindex"]:
            raise exc_type()

    monkeypatch.setattr(sidecar_manager, "stop_sidecar", fake_stop)
    before = signal.getsignal(signal.SIGTERM)

    with pytest.raises(exc_type):
        start_api.main(["--force", "--manage-sidecar"])

    assert [p for p, _ in seen] == [procs["ocr"], procs["pageindex"], procs["sirchmunk"]]
    assert {mode for _, mode in seen} == {signal.SIG_IGN}  # 回收全程屏蔽重入
    assert signal.getsignal(signal.SIGTERM) == before  # 处理器已恢复


def test_sidecars_without_manage_flag_is_ignored(monkeypatch, run_calls, capsys):
    """合法 --sidecars 但未传 --manage-sidecar：提示已忽略，正常启动，不进托管路径。"""
    import sidecar_manager

    def fail(*a, **k):
        raise AssertionError("should not manage sidecar")

    monkeypatch.setattr(sidecar_manager, "ensure_sidecar", fail)
    monkeypatch.setattr(sidecar_manager, "ensure_managed", fail)
    monkeypatch.setattr(sidecar_manager, "stop_managed", fail)

    assert start_api.main(["--force", "--sidecars", "ocr"]) == 0
    assert len(run_calls) == 1
    assert "--sidecars" in capsys.readouterr().err
