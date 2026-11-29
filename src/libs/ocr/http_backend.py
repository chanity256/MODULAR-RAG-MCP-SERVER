"""PaddleOCR HTTP 后端 — PDF_SCAN_OCR_FALLBACK_SPEC §3.2.2（阶段 OCR2）。

通过 HTTP 调用独立 sidecar（``scripts/ocr/server.py``，.venv-ocr 进程）
的同步后端（工厂键 ``paddleocr_http``，唯一生产后端）。主 venv 只用
``pypdf`` 切子 PDF + ``httpx`` 发 multipart 请求，永不 import
``paddleocr`` / ``paddle`` / ``pypdfium2``（红线 ``no-paddleocr-import``）。

流程：按 ``max_pages_per_request`` 分批 → 每批用 ``pypdf`` 仅拷贝目标页
到内存子 PDF → ``POST {base_url}/api/v1/ocr/pages``（multipart：
``file`` / ``dpi`` / ``lang``）→ 按 ``slice_index`` 映射回原 0-based
``page_index``。

错误两级语义（D2）：连接失败 / ``401`` / ``502`` / ``503`` / ``504`` →
``OcrUnavailableError``（立即停止剩余批次）；超时 / ``500`` / 其余 4xx /
响应结构不符 → 批级失败，只影响本批。子 PDF 超过客户端体积上限（R7，
默认 50 MB，与 sidecar ``OCR_MAX_UPLOAD_MB`` 一致）时按单页重切，单页
仍超限计批级失败、不发请求。错误消息绝不包含 ``api_token``。
"""

from __future__ import annotations

import io
import json
import time
from pathlib import Path
from typing import Any, Sequence

from observability.logger import get_logger

from libs.ocr.base_ocr import (
    BaseOcrBackend,
    OcrBatchResult,
    OcrError,
    OcrPageResult,
    OcrResponseError,
    OcrTimeoutError,
    OcrUnavailableError,
)
from libs.ocr.ocr_factory import OcrFactory

__all__ = ["PaddleOcrHttpBackend", "DEFAULT_MAX_UPLOAD_BYTES"]

logger = get_logger("modular-rag.ocr.http")

# 子 PDF 体积保护上限（R7）：与 sidecar ``OCR_MAX_UPLOAD_MB`` 默认值一致。
# 扫描件把所有图片挂在共享 /Resources 时，PdfWriter 可能把整本图片带进
# 每个子 PDF，超限批次按单页重切，单页仍超限计批级失败、不发请求。
DEFAULT_MAX_UPLOAD_BYTES = 50 * 1024 * 1024

# 全局不可用状态码（D2）：401 鉴权失败、502/503/504 网关类（含预热 503）。
_UNAVAILABLE_STATUS_CODES = frozenset({401, 502, 503, 504})


@OcrFactory.register("paddleocr_http")
class PaddleOcrHttpBackend(BaseOcrBackend):
    """通过 HTTP 调用 PaddleOCR sidecar 的同步分批后端。"""

    def __init__(
        self,
        config: Any,
        *,
        transport: Any | None = None,
        max_upload_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
    ) -> None:
        """Args:
            config: ``IngestionOcrConfig``（base_url / api_token /
                timeout_s / max_pages_per_request 驱动请求；构造零 IO）。
            transport: 可注入 httpx transport（单测 ``MockTransport`` 用）。
            max_upload_bytes: 客户端子 PDF 体积上限（默认 50 MB）。
        """
        self._config = config
        self._max_pages_per_request = config.max_pages_per_request
        self._max_upload_bytes = max_upload_bytes

        def _transport_factory() -> Any:
            import httpx

            return httpx.HTTPTransport() if transport is None else transport

        self._transport_factory = _transport_factory

    @property
    def backend_name(self) -> str:
        return "paddleocr_http"

    def ocr_pdf_pages(
        self,
        pdf_path: Path,
        page_indices: Sequence[int],
        *,
        dpi: int,
        lang: str,
        stop_on_error: bool = False,
    ) -> OcrBatchResult:
        """分批识别；批级失败汇总进结果，全局不可用停止剩余批次。"""
        started = time.perf_counter()
        result = OcrBatchResult()
        indices = [int(i) for i in page_indices]
        batches = [
            indices[i : i + self._max_pages_per_request]
            for i in range(0, len(indices), self._max_pages_per_request)
        ]
        stopped = False
        for batch_no, batch in enumerate(batches, start=1):
            if stopped:
                result.failed_pages.extend(batch)
                continue
            batch_started = time.perf_counter()
            try:
                pages, errors, failed, engine = self._run_batch(pdf_path, batch, dpi=dpi, lang=lang)
            except OcrUnavailableError as exc:
                pages, errors, failed, engine = [], [exc], list(batch), None
            except OcrError as exc:  # 整批切片失败等批级异常：不向外抛。
                pages, errors, failed, engine = [], [exc], list(batch), None
            result.pages.extend(pages)
            result.errors.extend(errors)
            result.failed_pages.extend(failed)
            if engine is not None and pages:
                result.engine = engine
            elapsed_ms = (time.perf_counter() - batch_started) * 1000
            logger.info(
                "ocr batch %d/%d: pages=%d ok=%d failed=%d elapsed=%.1fms",
                batch_no,
                len(batches),
                len(batch),
                len(pages),
                len(failed),
                elapsed_ms,
            )
            if errors and (isinstance(errors[0], OcrUnavailableError) or stop_on_error):
                # 全局不可用，或调用方要求首个失败即停：剩余批次不再发送
                # （由循环顶部的 stopped 分支计入 failed_pages，避免重复）。
                stopped = True
        result.elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
        return result

    def _run_batch(
        self,
        pdf_path: Path,
        batch: list[int],
        *,
        dpi: int,
        lang: str,
    ) -> tuple[list[OcrPageResult], list[OcrError], list[int], str | None]:
        """识别一批，返回 ``(成功页, 批级异常, 失败页, engine)``。

        正常路径整批一个子 PDF 单请求；子 PDF 超限（R7）时按单页重切，
        逐页发请求（单页失败只丢该页）；单页仍超限计批级失败、不发请求。
        切片 / 请求异常均转为批级失败返回，不向外抛（全局不可用除外）。
        """
        try:
            slice_bytes = self._slice_pages(pdf_path, [batch])[0]
        except OcrResponseError as exc:
            return [], [exc], list(batch), None
        if len(slice_bytes) <= self._max_upload_bytes:
            body = self._post(slice_bytes, dpi=dpi, lang=lang)
            pages, engine = self._parse_response(body, batch)
            return pages, [], [], engine

        pages: list[OcrPageResult] = []
        errors: list[OcrError] = []
        failed: list[int] = []
        for page in batch:
            try:
                single = self._slice_pages(pdf_path, [[page]])[0]
            except OcrResponseError as exc:
                errors.append(exc)
                failed.append(page)
                continue
            if len(single) > self._max_upload_bytes:
                errors.append(
                    OcrResponseError(
                        f"single-page slice exceeds upload limit "
                        f"({self._max_upload_bytes} bytes) for page {page}"
                    )
                )
                failed.append(page)
                continue
            try:
                body = self._post(single, dpi=dpi, lang=lang)
            except OcrUnavailableError:
                raise  # 全局不可用：交由上层停止剩余批次。
            except OcrError as exc:
                errors.append(exc)
                failed.append(page)
                continue
            try:
                page_results, _ = self._parse_response(body, [page])
            except OcrResponseError as exc:
                errors.append(exc)
                failed.append(page)
                continue
            pages.extend(page_results)
        return pages, errors, failed, None

    def _slice_pages(self, pdf_path: Path, groups: Sequence[Sequence[int]]) -> list[bytes]:
        """用 pypdf 把每组目标页拷贝到独立内存子 PDF 字节流。"""
        from pypdf import PdfReader, PdfWriter

        try:
            reader = PdfReader(str(pdf_path))
            out: list[bytes] = []
            for group in groups:
                writer = PdfWriter()
                for page_index in group:
                    writer.add_page(reader.pages[page_index])
                buf = io.BytesIO()
                writer.write(buf)
                out.append(buf.getvalue())
            return out
        except OcrError:
            raise
        except Exception as exc:  # pypdf 解析/裁剪失败 → 批级失败。
            raise OcrResponseError(f"failed to slice pages from pdf: {exc}") from exc

    def _post(self, pdf_bytes: bytes, *, dpi: int, lang: str) -> dict[str, Any]:
        """发 multipart 请求并返回 200 JSON body；错误映射为 OcrError。"""
        import httpx

        headers = {"Authorization": f"Bearer {self._config.api_token}"}
        url = f"{self._config.base_url.rstrip('/')}/api/v1/ocr/pages"
        files = {"file": ("slice.pdf", pdf_bytes, "application/pdf")}
        data = {"dpi": str(dpi), "lang": lang}
        try:
            with httpx.Client(
                transport=self._transport_factory(),
                timeout=self._config.timeout_s,
            ) as client:
                resp = client.post(url, files=files, data=data, headers=headers)
        except httpx.TimeoutException as exc:
            raise OcrTimeoutError(
                f"sidecar timeout after {self._config.timeout_s}s: {exc}"
            ) from exc
        except httpx.ConnectError as exc:
            raise OcrUnavailableError(f"sidecar unreachable: {exc}") from exc
        except httpx.HTTPError as exc:
            raise OcrUnavailableError(f"sidecar request failed: {exc}") from exc

        if resp.status_code in _UNAVAILABLE_STATUS_CODES:
            raise OcrUnavailableError(f"sidecar returned HTTP {resp.status_code}")
        if resp.status_code != 200:
            raise OcrResponseError(f"sidecar returned HTTP {resp.status_code}")
        try:
            body = resp.json()
        except (json.JSONDecodeError, ValueError) as exc:
            raise OcrResponseError(f"sidecar returned non-JSON body: {exc}") from exc
        if not isinstance(body, dict):
            raise OcrResponseError("sidecar response is not a JSON object")
        return body

    def _parse_response(
        self, body: dict[str, Any], batch: list[int]
    ) -> tuple[list[OcrPageResult], str]:
        """校验响应结构并按 ``slice_index`` 映射回原 0-based 页索引。"""
        raw_pages = body.get("pages")
        if not isinstance(raw_pages, list) or len(raw_pages) != len(batch):
            count = len(raw_pages) if isinstance(raw_pages, list) else "invalid"
            raise OcrResponseError(f"sidecar returned {count} pages, expected {len(batch)}")
        pages: list[OcrPageResult] = []
        for position, raw in enumerate(raw_pages):
            if not isinstance(raw, dict):
                raise OcrResponseError(f"sidecar page entry {position} is not an object")
            slice_index = raw.get("slice_index")
            if slice_index != position:
                raise OcrResponseError(
                    f"sidecar slice_index mismatch at position {position}: {slice_index!r}"
                )
            text = raw.get("text")
            if not isinstance(text, str):
                raise OcrResponseError(f"sidecar page {slice_index} has invalid text field")
            confidence = raw.get("confidence")
            if confidence is not None and (
                isinstance(confidence, bool) or not isinstance(confidence, (int, float))
            ):
                raise OcrResponseError(
                    f"sidecar page {slice_index} has invalid confidence field"
                )
            elapsed_ms = raw.get("elapsed_ms", 0.0)
            if isinstance(elapsed_ms, bool) or not isinstance(elapsed_ms, (int, float)):
                elapsed_ms = 0.0
            pages.append(
                OcrPageResult(
                    page_index=batch[position],
                    text=text,
                    confidence=float(confidence) if confidence is not None else None,
                    elapsed_ms=float(elapsed_ms),
                )
            )
        engine = body.get("engine")
        return pages, engine if isinstance(engine, str) and engine else "paddleocr"
