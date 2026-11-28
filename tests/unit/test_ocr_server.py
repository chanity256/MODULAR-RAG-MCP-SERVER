"""OCR sidecar server 单测（OCR1，PDF_SCAN_OCR_FALLBACK_SPEC §4）。

TestClient + fake adapter 覆盖全部 HTTP 鉴权、校验与错误语义：导入 server.py
前后 ``sys.modules`` 差集不含 ``paddleocr`` / ``paddle`` / ``pypdfium2``（主 venv
可能已加载 pypdfium2，只断言「绝对不存在」会依赖执行顺序，故用差集）、预热前
``ready: false`` + ``/ocr/pages`` 503、并发请求串行执行、401 / 413 / 422 / 400 /
500 信封、契约 fixture 消费。
"""

from __future__ import annotations

import importlib.util
import json
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_REPO_ROOT = Path(__file__).resolve().parents[2]
SERVER_PATH = _REPO_ROOT / "scripts" / "ocr" / "server.py"
CONTRACT_FIXTURE = _REPO_ROOT / "tests" / "fixtures" / "ocr" / "contract_ocr_pages_response.json"

TOKEN = "test-token"


def _load_server():
    spec = importlib.util.spec_from_file_location("ocr_server_under_test", SERVER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


server = _load_server()


class FakeAdapter:
    """可注入延迟 / 异常 / 页结果的最小 fake adapter（§3.2.1 签名契约）。"""

    def __init__(self, pages=None, error=None, warm_block=None, infer_delay=0.05):
        self.pages = pages if pages is not None else [
            {"slice_index": 0, "text": "识别文本", "confidence": 0.95,
             "line_count": 1, "elapsed_ms": 5.0},
        ]
        self.error = error
        self.warm_block = warm_block
        self.infer_delay = infer_delay
        self.warm_langs: list[str] = []
        self.calls: list[dict] = []
        self._lock = threading.Lock()
        self._concurrent = 0
        self.max_concurrent = 0

    def info(self):
        return {"engine": "paddleocr",
                "versions": {"paddleocr": "3.7.0", "paddlepaddle": "3.3.1",
                             "pypdfium2": "5.15.2"}}

    def warmup(self, *, lang: str) -> None:
        self.warm_langs.append(lang)
        if self.warm_block is not None:
            if not self.warm_block.wait(timeout=10):
                raise RuntimeError("warm_block timed out in fake adapter")

    def ocr_pdf_bytes(self, pdf_bytes: bytes, *, dpi: int, lang: str) -> list[dict]:
        with self._lock:
            self._concurrent += 1
            self.max_concurrent = max(self.max_concurrent, self._concurrent)
        try:
            time.sleep(self.infer_delay)
            if self.error is not None:
                raise self.error
            self.calls.append({"dpi": dpi, "lang": lang, "bytes": len(pdf_bytes)})
            return [dict(p) for p in self.pages]
        finally:
            with self._lock:
                self._concurrent -= 1


def _client(adapter, **kwargs):
    app = server.create_app(adapter, TOKEN, **kwargs)
    return TestClient(app)


def _post_pages(client, *, files=None, data=None, token=TOKEN):
    files = files if files is not None else {"file": ("slice.pdf", b"%PDF-1.4 fake")}
    data = data if data is not None else {"dpi": "200", "lang": "ch"}
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.post("/api/v1/ocr/pages", files=files, data=data, headers=headers)


def _wait_ready(client, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = client.get("/api/v1/status",
                          headers={"Authorization": f"Bearer {TOKEN}"}).json()
        if body.get("ready"):
            return body
        time.sleep(0.02)
    pytest.fail("sidecar did not become ready in time")


def test_import_server_does_not_pull_paddle_modules():
    """导入 server.py 前后 sys.modules 差集不含 paddleocr / paddle / pypdfium2。"""
    before = set(sys.modules)
    _load_server()
    delta = {name.split(".")[0] for name in set(sys.modules) - before}
    assert delta & {"paddleocr", "paddle", "pypdfium2"} == set()


def test_status_contract_after_warmup():
    adapter = FakeAdapter()
    with _client(adapter) as client:
        body = _wait_ready(client)
        assert body == {
            "status": "ok",
            "ready": True,
            "engine": "paddleocr",
            "versions": {"paddleocr": "3.7.0", "paddlepaddle": "3.3.1",
                         "pypdfium2": "5.15.2"},
            "default_lang": "ch",
            "default_dpi": 200,
        }
        assert adapter.warm_langs == ["ch"]


def test_warming_up_blocks_ocr_pages():
    warm_block = threading.Event()
    adapter = FakeAdapter(warm_block=warm_block)
    with _client(adapter) as client:
        body = client.get("/api/v1/status",
                          headers={"Authorization": f"Bearer {TOKEN}"}).json()
        assert body["status"] == "ok" and body["ready"] is False
        resp = _post_pages(client)
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "warming_up"
        warm_block.set()
        _wait_ready(client)
        resp = _post_pages(client)
        assert resp.status_code == 200


def test_warmup_failure_keeps_not_ready():
    class _BoomAdapter(FakeAdapter):
        def warmup(self, *, lang: str) -> None:
            raise RuntimeError("model download failed")

    adapter = _BoomAdapter()
    with _client(adapter) as client:
        time.sleep(0.2)  # 给预热线程失败留时间
        body = client.get("/api/v1/status",
                          headers={"Authorization": f"Bearer {TOKEN}"}).json()
        assert body["ready"] is False
        assert "model download failed" in body["warmup_error"]
        assert _post_pages(client).status_code == 503


@pytest.mark.parametrize("token", [None, "wrong-token"])
def test_auth_rejected(token):
    adapter = FakeAdapter()
    with _client(adapter) as client:
        resp = client.get("/api/v1/status",
                          headers=({"Authorization": f"Bearer {token}"} if token else {}))
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "unauthorized"
        assert _post_pages(client, token=token).status_code == 401


@pytest.mark.parametrize("dpi", ["71", "601", "abc"])
def test_invalid_dpi_rejected(dpi):
    adapter = FakeAdapter()
    with _client(adapter) as client:
        _wait_ready(client)
        resp = _post_pages(client, data={"dpi": dpi, "lang": "ch"})
        assert resp.status_code == 422
        assert resp.json()["error"]["code"] == "invalid_params"


@pytest.mark.parametrize("lang", ["", "   "])
def test_invalid_lang_rejected(lang):
    adapter = FakeAdapter()
    with _client(adapter) as client:
        _wait_ready(client)
        resp = _post_pages(client, data={"dpi": "200", "lang": lang})
        assert resp.status_code == 422


def test_upload_too_large_rejected():
    adapter = FakeAdapter()
    with _client(adapter, max_upload_mb=0) as client:
        _wait_ready(client)
        resp = _post_pages(client)
        assert resp.status_code == 413
        assert resp.json()["error"]["code"] == "payload_too_large"


def test_corrupt_pdf_maps_to_400():
    adapter = FakeAdapter(error=ValueError("cannot open pdf: bad xref"))
    with _client(adapter) as client:
        _wait_ready(client)
        resp = _post_pages(client)
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "invalid_pdf"


def test_inference_failure_maps_to_500_without_stack():
    adapter = FakeAdapter(error=RuntimeError("segfault in paddle kernel"))
    with _client(adapter) as client:
        _wait_ready(client)
        resp = _post_pages(client)
        assert resp.status_code == 500
        body = resp.json()
        assert body["error"]["code"] == "inference_failed"
        assert "segfault in paddle kernel" in body["error"]["message"]
        assert "Traceback" not in resp.text


def test_missing_file_field_rejected():
    adapter = FakeAdapter()
    with _client(adapter) as client:
        _wait_ready(client)
        resp = client.post("/api/v1/ocr/pages", data={"dpi": "200", "lang": "ch"},
                           headers={"Authorization": f"Bearer {TOKEN}"})
        assert resp.status_code == 422


def test_successful_pages_pass_adapter_fields_through():
    adapter = FakeAdapter()
    with _client(adapter) as client:
        _wait_ready(client)
        resp = _post_pages(client)
        assert resp.status_code == 200
        body = resp.json()
        assert body["engine"] == "paddleocr"
        assert isinstance(body["elapsed_ms"], float)
        assert body["pages"] == [{
            "slice_index": 0, "text": "识别文本", "confidence": 0.95,
            "line_count": 1, "elapsed_ms": 5.0,
        }]
        assert adapter.calls == [{"dpi": 200, "lang": "ch", "bytes": 13}]


def test_adapter_defaults_are_normalized():
    """adapter 缺省字段由 server 补齐，slice_index 缺省按序号。"""
    adapter = FakeAdapter(pages=[{"text": "第一页"}, {"text": ""}])
    with _client(adapter) as client:
        _wait_ready(client)
        resp = _post_pages(client)
        assert resp.status_code == 200
        assert resp.json()["pages"] == [
            {"slice_index": 0, "text": "第一页", "confidence": None,
             "line_count": 0, "elapsed_ms": 0.0},
            {"slice_index": 1, "text": "", "confidence": None,
             "line_count": 0, "elapsed_ms": 0.0},
        ]


def test_non_contiguous_slice_index_rejected():
    adapter = FakeAdapter(pages=[
        {"slice_index": 0, "text": "a", "confidence": None, "line_count": 1},
        {"slice_index": 2, "text": "b", "confidence": None, "line_count": 1},
    ])
    with _client(adapter) as client:
        _wait_ready(client)
        resp = _post_pages(client)
        assert resp.status_code == 500
        assert resp.json()["error"]["code"] == "inference_failed"


def test_concurrent_requests_serialize():
    adapter = FakeAdapter(infer_delay=0.1)
    with _client(adapter) as client:
        failures: list[Exception] = []

        def hit():
            try:
                resp = _post_pages(client)
                assert resp.status_code == 200
            except Exception as exc:  # pragma: no cover - 断言失败收集
                failures.append(exc)

        threads = [threading.Thread(target=hit) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert failures == []
    assert adapter.max_concurrent == 1


def test_contract_fixture_is_served_verbatim():
    fixture = json.loads(CONTRACT_FIXTURE.read_text(encoding="utf-8"))
    adapter = FakeAdapter(pages=fixture["pages"])
    with _client(adapter) as client:
        _wait_ready(client)
        resp = _post_pages(client)
        assert resp.status_code == 200
        body = resp.json()
        assert body["engine"] == fixture["engine"]
        assert body["pages"] == fixture["pages"]
        assert body["elapsed_ms"] >= 0.0


def test_empty_token_fails_fast():
    with pytest.raises(ValueError, match="bearer token"):
        server.create_app(FakeAdapter(), "")


def test_create_app_rejects_negative_upload_limit():
    with pytest.raises(ValueError, match="max_upload_mb"):
        server.create_app(FakeAdapter(), TOKEN, max_upload_mb=-1)
