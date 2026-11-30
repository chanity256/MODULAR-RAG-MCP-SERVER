"""``scripts/sidecar_manager.py`` 托管编排单测（SR1，自 test_start_dashboard.py 迁移）。

覆盖探活 / 复用 / 拉起 / 脚本退出四条真实编排逻辑（``test_start_api_sidecar.py``
把 ``ensure_sidecar`` 整体替换为 fake，不覆盖这些路径）；零网络零子进程。
"""

from __future__ import annotations

import importlib.util
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "sidecar_manager.py"
_spec = importlib.util.spec_from_file_location("sidecar_manager_script", _SCRIPT)
sidecar_manager = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sidecar_manager)


def _agentic_settings(enabled: bool, base_url: str = "http://127.0.0.1:8584"):
    return SimpleNamespace(
        agentic_search=SimpleNamespace(enabled=enabled, base_url=base_url)
    )


def test_sidecar_healthy_http_error_means_alive(monkeypatch):
    """任何 HTTP 响应（含 401 鉴权拒绝）都算 sidecar 存活。"""

    def raise_http_error(*a, **k):
        raise urllib.error.HTTPError(url="", code=401, msg="unauthorized", hdrs=None, fp=None)

    monkeypatch.setattr("urllib.request.urlopen", raise_http_error)
    assert sidecar_manager.sidecar_healthy("http://127.0.0.1:8584") is True


def test_sidecar_healthy_connection_error_means_down(monkeypatch):
    def raise_url_error(*a, **k):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", raise_url_error)
    assert sidecar_manager.sidecar_healthy("http://127.0.0.1:8584") is False


def test_ensure_sidecar_skips_when_disabled(monkeypatch):
    """agentic 关闭：不探活、不拉起。"""

    def fail(*a, **k):
        raise AssertionError("should not probe or spawn")

    import subprocess as sp

    monkeypatch.setattr(sp, "Popen", fail)
    assert sidecar_manager.ensure_sidecar(_agentic_settings(False), probe=fail) is None


def test_ensure_sidecar_reuses_healthy_instance(monkeypatch):
    """外部已启动且健康：只复用，不接管（返回 None）。"""

    def fail(*a, **k):
        raise AssertionError("should not spawn")

    import subprocess as sp

    monkeypatch.setattr(sp, "Popen", fail)
    assert sidecar_manager.ensure_sidecar(_agentic_settings(True), probe=lambda url: True) is None


def test_ensure_sidecar_spawns_and_waits_healthy(monkeypatch):
    """未运行：拉起脚本并轮询到健康，返回进程句柄供退出时回收。"""
    calls = {"healthy": 0}

    def fake_healthy(url):
        calls["healthy"] += 1
        return calls["healthy"] >= 2  # 第一次未就绪，第二次就绪

    spawned = {}

    class FakeProc:
        pid = 4242

        def poll(self):
            return None

    def fake_popen(cmd, **kwargs):
        spawned["cmd"] = cmd
        return FakeProc()

    import subprocess as sp

    monkeypatch.setattr(sp, "Popen", fake_popen)

    root = Path(__file__).resolve().parents[2]
    proc = sidecar_manager.ensure_sidecar(
        _agentic_settings(True), root=root, probe=fake_healthy, startup_timeout_s=5.0
    )
    assert proc is not None and proc.pid == 4242
    assert spawned["cmd"] == ["bash", str(root / "scripts" / "sirchmunk" / "start_sidecar.sh")]


def test_ensure_sidecar_script_exit_is_not_fatal(monkeypatch):
    """启动脚本秒退（如缺 venv/env）：警告并返回 None，主服务照常启动。"""

    class DeadProc:
        pid = 1

        def poll(self):
            return 1  # 已退出

        @property
        def returncode(self):
            return 1

    import subprocess as sp

    monkeypatch.setattr(sp, "Popen", lambda cmd, **k: DeadProc())
    root = Path(__file__).resolve().parents[2]
    assert (
        sidecar_manager.ensure_sidecar(
            _agentic_settings(True), root=root, probe=lambda url: False
        )
        is None
    )


# ---------------------------------------------------------------------------
# MULTI_SIDECAR_MANAGEMENT_SPEC MS1：注册表与通用编排（以下均为新增用例）
# ---------------------------------------------------------------------------


def _pageindex_settings(enabled: bool, base_url: str = "http://127.0.0.1:8585"):
    return SimpleNamespace(tree_search=SimpleNamespace(enabled=enabled, base_url=base_url))


def _ocr_settings(enabled: bool, base_url: str = "http://127.0.0.1:8586"):
    # ingestion.ocr 是嵌套配置路径（Settings.ingestion.ocr），顺带覆盖逐级解析
    return SimpleNamespace(
        ingestion=SimpleNamespace(ocr=SimpleNamespace(enabled=enabled, base_url=base_url))
    )


def _base_url_of(spec, settings):
    cfg = settings
    for attr in spec.settings_path:
        cfg = getattr(cfg, attr)
    return cfg.base_url


_SPEC_CASES = [
    (sidecar_manager.PAGEINDEX, _pageindex_settings),
    (sidecar_manager.OCR, _ocr_settings),
]


class _FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_registry_definitions():
    """注册表：名称唯一、D3 顺序、脚本相对路径真实存在、探活路径与 §1.2 一致。"""
    names = [spec.name for spec in sidecar_manager.REGISTRY]
    assert names == ["sirchmunk", "pageindex", "ocr"]
    assert len(set(names)) == len(names)
    root = Path(__file__).resolve().parents[2]
    for spec in sidecar_manager.REGISTRY:
        assert not spec.script.is_absolute()
        assert (root / spec.script).is_file()
        assert spec.status_path.startswith("/api/v1/")
    assert sidecar_manager.SIRCHMUNK.status_path == "/api/v1/search/status"
    assert sidecar_manager.PAGEINDEX.status_path == "/api/v1/status"
    assert sidecar_manager.OCR.status_path == "/api/v1/status"
    assert sidecar_manager.SIDECAR_SCRIPT == root / sidecar_manager.SIRCHMUNK.script


def test_sidecar_healthy_uses_status_path(monkeypatch):
    """探活 URL 按 status_path 拼接；不传时保持 Sirchmunk 路径。"""
    seen = {}

    def fake_urlopen(url, timeout=None):
        seen["url"] = url
        return _FakeResponse()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    assert sidecar_manager.sidecar_healthy(
        "http://127.0.0.1:8586/", status_path="/api/v1/status"
    ) is True
    assert seen["url"] == "http://127.0.0.1:8586/api/v1/status"
    assert sidecar_manager.sidecar_healthy("http://127.0.0.1:8584") is True
    assert seen["url"] == "http://127.0.0.1:8584/api/v1/search/status"


def test_sidecar_healthy_http_error_500_means_alive(monkeypatch):
    """Sirchmunk 无 token 时上游把 401 包成 500：HTTPError(500) 同样视为存活。"""

    def raise_http_error(*a, **k):
        raise urllib.error.HTTPError(url="", code=500, msg="wrapped auth", hdrs=None, fp=None)

    monkeypatch.setattr("urllib.request.urlopen", raise_http_error)
    assert sidecar_manager.sidecar_healthy("http://127.0.0.1:8584") is True


@pytest.mark.parametrize("spec,make_settings", _SPEC_CASES, ids=["pageindex", "ocr"])
class TestEnsureManagedRegistry:
    """ensure_managed 对 PageIndex / OCR 的通用编排（MS 规格 §4.1）。"""

    def test_skips_when_disabled(self, monkeypatch, capsys, spec, make_settings):
        def fail(*a, **k):
            raise AssertionError("should not probe or spawn")

        import subprocess as sp

        monkeypatch.setattr(sp, "Popen", fail)
        assert sidecar_manager.ensure_managed(spec, make_settings(False), probe=fail) is None
        out = capsys.readouterr().out
        assert f"{'.'.join(spec.settings_path)}.enabled=false" in out

    def test_reuses_healthy_instance(self, monkeypatch, capsys, spec, make_settings):
        def fail(*a, **k):
            raise AssertionError("should not spawn")

        import subprocess as sp

        monkeypatch.setattr(sp, "Popen", fail)
        settings = make_settings(True)
        assert sidecar_manager.ensure_managed(spec, settings, probe=lambda url: True) is None
        assert _base_url_of(spec, settings) in capsys.readouterr().out

    def test_spawns_and_waits_healthy(self, monkeypatch, spec, make_settings):
        calls = {"healthy": 0}

        def fake_probe(url):
            calls["healthy"] += 1
            return calls["healthy"] >= 2  # 第一次未就绪，第二次就绪

        spawned = {}

        class FakeProc:
            pid = 4242

            def poll(self):
                return None

        def fake_popen(cmd, **kwargs):
            spawned["cmd"] = cmd
            spawned["cwd"] = kwargs.get("cwd")
            return FakeProc()

        import subprocess as sp

        monkeypatch.setattr(sp, "Popen", fake_popen)
        root = Path(__file__).resolve().parents[2]
        proc = sidecar_manager.ensure_managed(
            spec, make_settings(True), root=root, probe=fake_probe, startup_timeout_s=5.0
        )
        assert proc is not None and proc.pid == 4242
        assert spawned["cmd"] == ["bash", str(root / spec.script)]
        assert spawned["cwd"] == str(root)

    def test_script_exit_reports_hint(self, monkeypatch, capsys, spec, make_settings):
        class DeadProc:
            pid = 1

            def poll(self):
                return 1  # 已退出

            @property
            def returncode(self):
                return 2

        import subprocess as sp

        monkeypatch.setattr(sp, "Popen", lambda cmd, **k: DeadProc())
        assert (
            sidecar_manager.ensure_managed(spec, make_settings(True), probe=lambda url: False)
            is None
        )
        assert spec.hint in capsys.readouterr().out

    def test_default_probe_binds_spec_status_path(self, monkeypatch, spec, make_settings):
        """默认探活（probe=None）透传 spec.status_path，不回退 Sirchmunk 路径（MS3.1 P1）。"""
        seen = {}

        def fake_urlopen(url, timeout=None):
            seen["url"] = url
            return _FakeResponse()

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        settings = make_settings(True)
        assert sidecar_manager.ensure_managed(spec, settings) is None  # 探活成功 → 复用
        assert seen["url"] == f"{_base_url_of(spec, settings)}{spec.status_path}"

    def test_spawns_in_new_process_group(self, monkeypatch, spec, make_settings):
        """拉起以独立进程组（start_new_session=True），供整组回收（MS3.1 P2）。"""
        import os
        import subprocess as sp

        captured = {}

        class FakeProc:
            pid = 1

            def poll(self):
                return None

            def terminate(self):
                pass

            def wait(self, timeout=None):
                return 0

            def kill(self):
                pass

        def fake_popen(cmd, **kwargs):
            captured["kwargs"] = kwargs
            return FakeProc()

        monkeypatch.setattr(sp, "Popen", fake_popen)

        def gone(pid):
            raise ProcessLookupError(pid)  # fake pid 不查真实进程组

        monkeypatch.setattr(os, "getpgid", gone)
        sidecar_manager.ensure_managed(
            spec, make_settings(True), probe=lambda url: False, startup_timeout_s=0.0
        )
        assert captured["kwargs"].get("start_new_session") is True

    def test_missing_script_is_not_fatal(self, monkeypatch, tmp_path, spec, make_settings):
        def fail(*a, **k):
            raise AssertionError("should not spawn")

        import subprocess as sp

        monkeypatch.setattr(sp, "Popen", fail)
        assert (
            sidecar_manager.ensure_managed(
                spec, make_settings(True), root=tmp_path, probe=lambda url: False
            )
            is None
        )


def test_ensure_managed_timeout_stops_proc(monkeypatch, capsys):
    """超时分支改调 stop_sidecar（TERM → wait 10s 超时 → KILL），不再裸调 terminate。"""
    import os
    import subprocess as sp

    def _gone(pid):
        raise ProcessLookupError(pid)  # fake pid 不查真实进程组，走单进程回退

    monkeypatch.setattr(os, "getpgid", _gone)

    class TimeoutProc:
        pid = 7

        def __init__(self):
            self.events = []
            self._waits = 0

        def poll(self):
            return None

        def terminate(self):
            self.events.append("terminate")

        def kill(self):
            self.events.append("kill")

        def wait(self, timeout=None):
            self._waits += 1
            self.events.append(f"wait:{timeout}")
            if self._waits == 1:
                raise sp.TimeoutExpired(cmd="sidecar", timeout=timeout)

    holder = {}

    def fake_popen(cmd, **kwargs):
        holder["proc"] = proc = TimeoutProc()
        return proc

    monkeypatch.setattr(sp, "Popen", fake_popen)
    assert (
        sidecar_manager.ensure_managed(
            sidecar_manager.OCR,
            _ocr_settings(True),
            probe=lambda url: False,
            startup_timeout_s=0.0,
        )
        is None
    )
    assert holder["proc"].events == ["terminate", "wait:10", "kill", "wait:5"]
    assert "端口" in capsys.readouterr().out  # 超时提示附带 base_url / .env-* 端口核对


def test_ensure_managed_interrupt_recovers_proc_and_reraises(monkeypatch):
    """轮询中被中断（KeyboardInterrupt / SystemExit）：先回收当前子进程再原样重抛。"""
    import subprocess as sp

    for exc_type in (KeyboardInterrupt, SystemExit):
        calls = {"n": 0}

        def flaky_probe(url, exc_type=exc_type):
            calls["n"] += 1
            if calls["n"] >= 2:
                raise exc_type()
            return False

        class FakeProc:
            pid = 9

            def poll(self):
                return None

        holder = {}

        def fake_popen(cmd, **kwargs):
            holder.setdefault("proc", FakeProc())
            return holder["proc"]

        monkeypatch.setattr(sp, "Popen", fake_popen)
        stopped = []
        monkeypatch.setattr(sidecar_manager, "stop_sidecar", lambda p: stopped.append(p))
        with pytest.raises(exc_type):
            sidecar_manager.ensure_managed(
                sidecar_manager.OCR,
                _ocr_settings(True),
                probe=flaky_probe,
                startup_timeout_s=5.0,
            )
        assert stopped == [holder["proc"]]


def test_stop_managed_reverses_order(monkeypatch):
    calls = []
    procs = [object(), object(), object()]
    monkeypatch.setattr(sidecar_manager, "stop_sidecar", lambda p: calls.append(p))
    sidecar_manager.stop_managed(procs)
    assert calls == list(reversed(procs))


def test_stop_managed_continues_after_failure(monkeypatch, capsys):
    """单个回收抛异常：打印警告并继续回收其余项。"""
    calls = []
    p1, p2, p3 = object(), object(), object()

    def fake_stop(p):
        if p is p2:
            raise RuntimeError("boom")
        calls.append(p)

    monkeypatch.setattr(sidecar_manager, "stop_sidecar", fake_stop)
    sidecar_manager.stop_managed([p1, p2, p3])
    assert calls == [p3, p1]
    assert "boom" in capsys.readouterr().out


@pytest.mark.parametrize("exc_type", [KeyboardInterrupt, SystemExit])
def test_stop_managed_survives_baseexception_and_reraises(monkeypatch, exc_type):
    """回收中途 KeyboardInterrupt / SystemExit：继续回收剩余句柄，全部处理完后原样重抛（MS3.1 P1）。"""
    p1, p2, p3 = object(), object(), object()
    stopped = []

    def fake_stop(p):
        stopped.append(p)
        if p is p2:
            raise exc_type()

    monkeypatch.setattr(sidecar_manager, "stop_sidecar", fake_stop)
    with pytest.raises(exc_type):
        sidecar_manager.stop_managed([p1, p2, p3])
    assert stopped == [p3, p2, p1]  # 中断发生在 p2，p1 仍被回收


def test_stop_sidecar_signals_process_group_for_leader(monkeypatch):
    """组长句柄：os.killpg 整组 TERM → wait 超时 → 整组 KILL（MS3.1 P2）。"""
    import os
    import signal
    import subprocess as sp

    signals = []
    monkeypatch.setattr(os, "getpgid", lambda pid: pid)  # 组长：pgid == pid
    monkeypatch.setattr(os, "killpg", lambda pgid, sig: signals.append(("killpg", pgid, sig)))

    class GroupProc:
        pid = 4321

        def __init__(self):
            self.waits = 0

        def poll(self):
            return None

        def wait(self, timeout=None):
            self.waits += 1
            if self.waits == 1:
                raise sp.TimeoutExpired(cmd="sidecar", timeout=timeout)

    sidecar_manager.stop_sidecar(GroupProc())
    assert signals == [
        ("killpg", 4321, signal.SIGTERM),
        ("killpg", 4321, signal.SIGKILL),
    ]


def test_stop_sidecar_falls_back_for_non_leader(monkeypatch):
    """非组长进程：回退单进程 terminate()，不误杀他人进程组（MS3.1 P2）。"""
    import os

    events = []
    monkeypatch.setattr(os, "getpgid", lambda pid: pid + 100)  # pgid != pid
    monkeypatch.setattr(os, "killpg", lambda *a: events.append("killpg"))

    class FakeProc:
        pid = 10

        def poll(self):
            return None

        def terminate(self):
            events.append("terminate")

        def wait(self, timeout=None):
            return 0

    sidecar_manager.stop_sidecar(FakeProc())
    assert events == ["terminate"]


def test_stop_sidecar_falls_back_when_pid_lookup_fails(monkeypatch):
    """fake 句柄 / 进程已消失（ProcessLookupError）：回退单进程 terminate()（MS3.1 P2）。"""
    import os

    def gone(pid):
        raise ProcessLookupError(pid)

    monkeypatch.setattr(os, "getpgid", gone)
    events = []

    class FakeProc:
        pid = 99

        def poll(self):
            return None

        def terminate(self):
            events.append("terminate")

        def wait(self, timeout=None):
            return 0

    sidecar_manager.stop_sidecar(FakeProc())
    assert events == ["terminate"]


def test_import_redline_no_sidecar_modules():
    """红线：干净子进程导入 sidecar_manager 后 sys.modules 不含 sidecar 专有模块（MS3.1 P2 可失败化）。

    旧写法在本测试模块内重复加载本模块，顶层 import 已把 sidecar 相关状态带入
    当前解释器，差集恒空、测试永不失败；改为独立子进程导入后断言。
    """
    import json
    import subprocess
    import sys

    code = (
        "import sys, json;"
        f"sys.path.insert(0, r'{_SCRIPT.parent}');"
        "import sidecar_manager;"
        "forbidden = {'sirchmunk', 'pageindex', 'litellm', 'paddleocr', 'paddle', 'pypdfium2'};"
        "hits = [m for m in sys.modules if m in forbidden or m.split('.')[0] in forbidden];"
        "print(json.dumps(sorted(hits)))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert json.loads(out.stdout) == []
