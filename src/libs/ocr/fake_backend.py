"""确定性 Fake OCR 后端 — PDF_SCAN_OCR_FALLBACK_SPEC §3.2.2（阶段 OCR2）。

按页码字典返回确定性文本或按配置抛出指定 ``OcrError`` 子类，供单元
测试与集成测试离线注入（零网络、零模型）。工厂键 ``fake`` 仅测试使用，
生产 ``enabled=true`` 时应选 ``paddleocr_http``。

行为与 ``PaddleOcrHttpBackend`` 同语义：批级异常（超时 / 响应类）汇总进
``failed_pages`` / ``errors`` 不外抛；``OcrUnavailableError`` 记入
``errors`` 并由 ``ocr_pdf_pages`` 停止剩余批次。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from libs.ocr.base_ocr import (
    BaseOcrBackend,
    OcrBatchResult,
    OcrError,
    OcrPageResult,
)
from libs.ocr.ocr_factory import OcrFactory

__all__ = ["FakeOcrBackend"]


@OcrFactory.register("fake")
class FakeOcrBackend(BaseOcrBackend):
    """离线确定性 OCR 后端（测试注入用）。"""

    def __init__(
        self,
        config: Any | None = None,
        *,
        texts: dict[int, str] | None = None,
        confidence: float = 0.99,
        error: OcrError | None = None,
        error_pages: Sequence[int] | None = None,
    ) -> None:
        """Args:
            config: ``IngestionOcrConfig``（工厂统一传入；本后端忽略，
                仅为对齐注册构造函数签名）。
            texts: ``{0-based 页索引: 识别文本}``；缺失页返回空文本。
            confidence: 返回页的固定置信度。
            error: 配置的异常；非 None 时对 ``error_pages`` 内的页（缺省
                为全部请求页）注入该异常，模拟批级失败或全局不可用。
            error_pages: 注入异常的页索引集合；None 表示全部页。
        """
        self._texts = dict(texts or {})
        self._confidence = confidence
        self._error = error
        self._error_pages = set(error_pages) if error_pages is not None else None

    @property
    def backend_name(self) -> str:
        return "fake"

    def ocr_pdf_pages(
        self,
        pdf_path: Path,
        page_indices: Sequence[int],
        *,
        dpi: int,
        lang: str,
        stop_on_error: bool = False,
    ) -> OcrBatchResult:
        result = OcrBatchResult(engine="fake")
        indices = [int(i) for i in page_indices]
        if self._error is None:
            result.pages = [
                OcrPageResult(
                    page_index=i,
                    text=self._texts.get(i, ""),
                    confidence=self._confidence,
                )
                for i in indices
            ]
            return result

        error = self._error
        for i in indices:
            if self._error_pages is None or i in self._error_pages:
                result.errors.append(error)
                result.failed_pages.append(i)
            else:
                result.pages.append(
                    OcrPageResult(
                        page_index=i,
                        text=self._texts.get(i, ""),
                        confidence=self._confidence,
                    )
                )
        return result
