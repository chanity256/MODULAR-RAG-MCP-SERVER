"""OCR sidecar HTTP 服务（OCR1，PDF_SCAN_OCR_FALLBACK_SPEC §3.2.1 / §3.4 契约）。

只做 HTTP 编排、鉴权与推理串行化：Bearer 鉴权（``hmac.compare_digest``）、
loopback 绑定、上传大小 / 参数防护、统一错误信封 ``{"error": {"code", "message"}}``。
不 import paddleocr / paddle / pypdfium2 —— adapter 经 ``create_app(adapter, token)``
注入（主 venv 单测注入 fake adapter 跑 TestClient）；``main()`` 内才延迟导入
``paddle_adapter``（sidecar venv 专属，红线精确白名单文件）。

端点（§3.4）：
- ``GET  /api/v1/status``    → ``{"status": "ok", "ready": bool, "engine", "versions", "default_lang", "default_dpi"}``
- ``POST /api/v1/ocr/pages`` → ``{"engine", "pages": [{slice_index, text, confidence, line_count, elapsed_ms}], "elapsed_ms"}``

推理串行化：进程内 ``threading.Lock`` 包住每次 ``adapter.ocr_pdf_bytes``（PaddleOCR
实例非线程安全，FastAPI 同步端点运行在线程池），``start_sidecar.sh`` 固定单 worker。
启动预热：lifespan 起后台线程调用 ``adapter.warmup(lang=默认 lang)``，预热完成前
``/status`` 返回 ``ready: false``、``/ocr/pages`` 返回 ``503 warming_up``；预热失败
保持 ``ready: false``、日志打印原因、进程不退出。
"""

from __future__ import annotations

import hmac
import os
import sys
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

API_VERSION = "1.0"
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}

#: 错误信封 code 按 HTTP 状态的缺省映射（detail 显式给出 dict 时以 detail 为准）。
_CODE_BY_STATUS = {
    400: "invalid_pdf",
    401: "unauthorized",
    413: "payload_too_large",
    422: "invalid_params",
    500: "inference_failed",
    503: "warming_up",
}

#: §3.2.1：dpi 合法范围。
DPI_MIN, DPI_MAX = 72, 600


def ensure_loopback(host: str, *, allow_non_loopback: bool = False) -> str:
    """校验监听地址；默认仅放行 loopback，``allow_non_loopback`` 为显式覆盖出口。"""
    host = (host or "").strip("[]")  # IPv6 字面量去方括号
    if host in LOOPBACK_HOSTS:
        return host
    if allow_non_loopback:
        print(f"[server] WARNING: non-loopback host {host!r} explicitly overridden",
              file=sys.stderr)
        return host
    raise ValueError(f"sidecar must bind loopback, got {host!r}")


def _authorized(request: Request, token: str) -> None:
    auth = request.headers.get("authorization") or ""
    supplied = auth[7:] if auth.startswith("Bearer ") else ""
    if not supplied or not hmac.compare_digest(supplied, token):
        raise HTTPException(
            status_code=401,
            detail={"code": "unauthorized", "message": "invalid bearer token"},
        )


def _normalize_pages(result) -> list[dict]:
    """把 adapter 返回规整为 §3.4 契约页列表：slice_index 连续升序、字段齐全。"""
    if not isinstance(result, list):
        raise ValueError("adapter must return a list of page dicts")
    pages: list[dict] = []
    for index, item in enumerate(result):
        if not isinstance(item, dict) or "text" not in item:
            raise ValueError(f"page entry #{index} must be a dict with 'text'")
        pages.append({
            "slice_index": int(item.get("slice_index", index)),
            "text": str(item.get("text", "")),
            "confidence": item.get("confidence"),
            "line_count": int(item.get("line_count", 0)),
            "elapsed_ms": float(item.get("elapsed_ms", 0.0)),
        })
    pages.sort(key=lambda p: p["slice_index"])
    if [p["slice_index"] for p in pages] != list(range(len(pages))):
        raise ValueError("slice_index must be contiguous ascending 0..N-1")
    return pages


def create_app(adapter, token: str, *, default_lang: str = "ch",
               default_dpi: int = 200, max_upload_mb: int = 50) -> FastAPI:
    """构建 FastAPI 应用；``adapter`` 注入（生产 PaddleOcrAdapter / 测试 fake）。"""
    if not token:
        raise ValueError("bearer token must be non-empty")
    if not isinstance(max_upload_mb, int) or max_upload_mb < 0:
        raise ValueError("max_upload_mb must be a non-negative int")
    max_upload_bytes = max_upload_mb * 1024 * 1024
    state = {"ready": False, "warm_error": None}
    infer_lock = threading.Lock()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        def _warm() -> None:
            try:
                adapter.warmup(lang=default_lang)
                state["ready"] = True
            except Exception as exc:  # 预热失败：保持 not ready，进程不退出便于排查
                state["warm_error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
                print(f"[server] warmup failed: {state['warm_error']}", file=sys.stderr)

        threading.Thread(target=_warm, daemon=True, name="ocr-warmup").start()
        yield

    app = FastAPI(title="ocr-sidecar", version=API_VERSION, lifespan=lifespan)

    @app.exception_handler(HTTPException)
    async def _http_exc(_request: Request, exc: HTTPException):
        if isinstance(exc.detail, dict):
            code = str(exc.detail.get("code", _CODE_BY_STATUS.get(exc.status_code, "error")))
            message = str(exc.detail.get("message", ""))
        else:
            code = _CODE_BY_STATUS.get(exc.status_code, "error")
            message = str(exc.detail)
        return JSONResponse(status_code=exc.status_code,
                            content={"error": {"code": code, "message": message}})

    @app.exception_handler(RequestValidationError)
    async def _validation(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "invalid_params",
                               "message": str(exc.errors()[:3])}},
        )

    @app.get("/api/v1/status")
    def status(request: Request):
        _authorized(request, token)
        info = adapter.info()
        body = {
            "status": "ok",
            "ready": state["ready"],
            "engine": info.get("engine", "paddleocr"),
            "versions": info.get("versions", {}),
            "default_lang": default_lang,
            "default_dpi": default_dpi,
        }
        if state["warm_error"]:
            body["warmup_error"] = state["warm_error"]
        return body

    @app.post("/api/v1/ocr/pages")
    async def ocr_pages(request: Request):
        _authorized(request, token)
        if not state["ready"]:
            raise HTTPException(
                status_code=503,
                detail={"code": "warming_up", "message": "sidecar is warming up"},
            )
        # 手工解析 multipart（不经 Form/File 类型化参数）：FastAPI 会把空串表单
        # 值当缺失字段静默落到默认值，无法区分「lang=''"与「未传 lang」，绕过
        # §3.4 非空校验；手工解析后空串保持空串，按契约 422。
        form = await request.form()
        upload = form.get("file")
        if upload is None or isinstance(upload, str):
            raise HTTPException(
                status_code=422,
                detail={"code": "invalid_params", "message": "file field is required"},
            )
        raw_dpi = form.get("dpi")
        raw_lang = form.get("lang")
        dpi = default_dpi
        if raw_dpi not in (None, ""):
            if isinstance(raw_dpi, str):
                try:
                    dpi = int(raw_dpi)
                except ValueError:
                    raise HTTPException(
                        status_code=422,
                        detail={"code": "invalid_params",
                                "message": "dpi must be an integer"},
                    ) from None
            else:
                dpi = raw_dpi
        if isinstance(dpi, bool) or not isinstance(dpi, int) or not (DPI_MIN <= dpi <= DPI_MAX):
            raise HTTPException(
                status_code=422,
                detail={"code": "invalid_params",
                        "message": f"dpi must be within [{DPI_MIN}, {DPI_MAX}]"},
            )
        lang = default_lang if raw_lang is None else raw_lang
        if not isinstance(lang, str) or not lang.strip():
            raise HTTPException(
                status_code=422,
                detail={"code": "invalid_params", "message": "lang must be non-empty"},
            )
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > max_upload_bytes:
            raise HTTPException(
                status_code=413,
                detail={"code": "payload_too_large",
                        "message": f"upload exceeds {max_upload_mb} MB limit"},
            )
        content = await upload.read()
        if len(content) > max_upload_bytes:
            raise HTTPException(
                status_code=413,
                detail={"code": "payload_too_large",
                        "message": f"upload exceeds {max_upload_mb} MB limit"},
            )
        t0 = time.perf_counter()
        try:
            with infer_lock:
                result = adapter.ocr_pdf_bytes(content, dpi=dpi, lang=lang)
        except ValueError as exc:  # adapter 契约：ValueError = 子 PDF 无法解析
            raise HTTPException(
                status_code=400,
                detail={"code": "invalid_pdf", "message": str(exc)[:200]},
            ) from exc
        except HTTPException:
            raise
        except Exception as exc:  # 推理失败：统一信封不泄漏堆栈
            print(f"[server] /ocr/pages failed: {type(exc).__name__}: "
                  f"{str(exc)[:200]}", file=sys.stderr)
            raise HTTPException(
                status_code=500,
                detail={"code": "inference_failed",
                        "message": f"{type(exc).__name__}: {str(exc)[:200]}"},
            ) from exc
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        try:
            pages = _normalize_pages(result)
        except ValueError as exc:
            raise HTTPException(
                status_code=500,
                detail={"code": "inference_failed",
                        "message": f"adapter response invalid: {exc}"},
            ) from exc
        return {
            "engine": adapter.info().get("engine", "paddleocr"),
            "pages": pages,
            "elapsed_ms": elapsed_ms,
        }

    return app


def main() -> None:  # pragma: no cover - sidecar venv 入口
    token = os.environ.get("OCR_API_TOKEN", "")
    if not token:
        print("OCR_API_TOKEN must be set (see scripts/ocr/env.example)", file=sys.stderr)
        raise SystemExit(2)
    host = os.environ.get("OCR_HOST", "127.0.0.1")
    port = int(os.environ.get("OCR_PORT", "8586"))
    default_lang = os.environ.get("OCR_LANG", "ch")
    default_dpi = int(os.environ.get("OCR_DPI", "200"))
    max_upload_mb = int(os.environ.get("OCR_MAX_UPLOAD_MB", "50"))
    # 显式设置 OCR_HOST 即视为用户显式覆盖（§3.2.1：非 loopback 拒绝启动除非显式覆盖）。
    host = ensure_loopback(host, allow_non_loopback="OCR_HOST" in os.environ)
    from paddle_adapter import create_adapter  # 延迟导入：仅 sidecar venv 运行（红线白名单）

    app = create_app(create_adapter(), token, default_lang=default_lang,
                     default_dpi=default_dpi, max_upload_mb=max_upload_mb)
    import uvicorn

    uvicorn.run(app, host=host, port=port, workers=1, log_level="info")


if __name__ == "__main__":  # pragma: no cover
    main()
