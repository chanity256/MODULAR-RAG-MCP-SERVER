"""libs.ocr — 主 venv OCR 适配层（PDF_SCAN_OCR_FALLBACK_SPEC §3.2.2，阶段 OCR2）。

导入本包即完成后端注册（``fake`` / ``paddleocr_http``），与
``libs.tree_search`` 等包的工厂注册先例一致。主 venv 永不
``import paddleocr`` / ``paddle`` / ``pypdfium2``（红线
``no-paddleocr-import``）：本包只经 HTTP 调用独立 sidecar 进程
（``scripts/ocr/``，.venv-ocr）。
"""

from __future__ import annotations

from libs.ocr.base_ocr import (
    BaseOcrBackend,
    OcrBatchResult,
    OcrError,
    OcrPageResult,
    OcrResponseError,
    OcrTimeoutError,
    OcrUnavailableError,
)
from libs.ocr.fake_backend import FakeOcrBackend
from libs.ocr.http_backend import PaddleOcrHttpBackend
from libs.ocr.ocr_factory import OcrBackendRouteError, OcrFactory

__all__ = [
    "BaseOcrBackend",
    "OcrPageResult",
    "OcrBatchResult",
    "OcrError",
    "OcrUnavailableError",
    "OcrTimeoutError",
    "OcrResponseError",
    "OcrFactory",
    "OcrBackendRouteError",
    "FakeOcrBackend",
    "PaddleOcrHttpBackend",
]
