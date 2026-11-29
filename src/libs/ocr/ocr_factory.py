"""OCR 工厂 — PDF_SCAN_OCR_FALLBACK_SPEC §3.2.2（阶段 OCR2）。

与 ``libs/*`` 其它工厂同一注册机制：后端实现通过
``OcrFactory.register(backend)`` 装饰器登记构造函数，
``create`` 按 ``settings.ingestion.ocr.backend`` 路由。

注册方：
- ``paddleocr_http``（OCR2，HTTP sidecar，唯一生产后端）
- ``fake``（OCR2，确定性测试后端；测试注入用，不作生产选择）

``enabled=false``（默认）时 ``create`` 返回 ``None`` 且零 IO，
保证基线行为与配置零改动。
"""

from __future__ import annotations

from typing import Any, Callable

from core.settings import Settings
from libs.ocr.base_ocr import BaseOcrBackend

__all__ = ["OcrFactory", "OcrBackendRouteError"]


class OcrBackendRouteError(RuntimeError):
    """OCR backend 路由/构造错误。"""


class OcrFactory:
    """OCR 工厂：按配置 backend 路由到具体实现。"""

    # backend 名 -> 构造函数 (ocr_config, **kwargs) -> BaseOcrBackend
    _registry: dict[str, Callable[..., BaseOcrBackend]] = {}

    @classmethod
    def register(cls, backend: str) -> Callable[[Callable[..., BaseOcrBackend]], Callable[..., BaseOcrBackend]]:
        """装饰器：注册一个 backend 的构造函数。"""

        def decorator(ctor: Callable[..., BaseOcrBackend]) -> Callable[..., BaseOcrBackend]:
            cls._registry[backend] = ctor
            return ctor

        return decorator

    @classmethod
    def is_registered(cls, backend: str) -> bool:
        return backend in cls._registry

    @classmethod
    def available_backends(cls) -> list[str]:
        return sorted(cls._registry)

    @classmethod
    def create(cls, settings: Settings, **kwargs: Any) -> BaseOcrBackend | None:
        """按 ``settings.ingestion.ocr`` 创建后端；未启用返回 ``None``。

        Raises:
            OcrBackendRouteError: enabled=true 且 backend 未注册时。
        """
        ocr_config = settings.ingestion.ocr
        if not ocr_config.enabled:
            return None
        ctor = cls._registry.get(ocr_config.backend)
        if ctor is None:
            raise OcrBackendRouteError(
                f"unknown ingestion.ocr backend: {ocr_config.backend!r}. "
                f"registered: {cls.available_backends() or '(none)'}."
            )
        return ctor(ocr_config, **kwargs)
