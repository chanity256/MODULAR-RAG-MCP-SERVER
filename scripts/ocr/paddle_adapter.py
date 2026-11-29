"""PaddleOCR 运行期适配层（OCR1，PDF_SCAN_OCR_FALLBACK_SPEC §3.2.1）。

本文件是**全仓唯一运行期 import paddleocr / paddle / pypdfium2 处**
（check_redlines.py ``no-paddleocr-import`` 精确白名单），仅运行于 .venv-ocr
sidecar venv；主 venv 永不 import 本文件，经 HTTP 调用（进程隔离红线）。

- ``PaddleOcrAdapter.info()`` 只读包元数据（importlib.metadata），不触发重依赖导入；
- ``warmup(lang)`` 惰性构建 PaddleOCR 实例并对空白小图跑一次推理（lifespan 预热）；
- ``ocr_pdf_bytes(pdf_bytes, dpi, lang)`` 用 pypdfium2 按 dpi 渲染每页送推理，
  按文本行顺序拼接、行置信度均值（无识别文本时 text=""、confidence=None）。

默认模型终裁（D4，v0.3）：PP-OCRv5_mobile_det + PP-OCRv5_mobile_rec（速度优先；
PP-OCRv6_mobile_det 在 paddleocr 3.7.0 无引擎绑定不可用），可用环境变量覆盖。
"""

from __future__ import annotations

import os
import time
from typing import Any

#: §3.2.1：adapter 对无法解析的子 PDF 抛 ``ValueError``（server 映射 400），
#: 其余异常视为推理失败（500）。

DEFAULT_DET_MODEL = "PP-OCRv5_mobile_det"
DEFAULT_REC_MODEL = "PP-OCRv5_mobile_rec"


def _collect(result) -> tuple[list[str], list[float]]:
    """兼容 PaddleOCR 3.x predict 返回结构，抽出文本行与行置信度。"""
    texts: list[str] = []
    scores: list[float] = []
    items = result if isinstance(result, (list, tuple)) else [result]
    for res in items:
        data = res.json.get("res", res.json) if hasattr(res, "json") else res
        if isinstance(data, dict) and data.get("rec_texts") is not None:
            texts.extend(data["rec_texts"])
            scores.extend(data.get("rec_scores") or [])
    return texts, scores


class PaddleOcrAdapter:
    """惰性初始化、按 lang 缓存的 PaddleOCR 适配层。"""

    def __init__(self, *, det_model: str | None = None, rec_model: str | None = None,
                 device: str | None = None, use_textline_orientation: bool = False) -> None:
        self._det = det_model or os.environ.get("OCR_DET_MODEL", DEFAULT_DET_MODEL)
        self._rec = rec_model or os.environ.get("OCR_REC_MODEL", DEFAULT_REC_MODEL)
        self._device = device or os.environ.get("OCR_DEVICE") or None
        self._use_textline_orientation = use_textline_orientation or (
            os.environ.get("OCR_USE_ANGLE_CLS", "").lower() in {"1", "true", "yes"}
        )
        self._engines: dict[str, Any] = {}

    def _engine(self, lang: str):
        if lang not in self._engines:
            from paddleocr import PaddleOCR

            kwargs: dict[str, Any] = {
                "lang": lang,
                "use_doc_orientation_classify": False,
                "use_doc_unwarping": False,
                "use_textline_orientation": self._use_textline_orientation,
                "text_detection_model_name": self._det,
                "text_recognition_model_name": self._rec,
            }
            if self._device:
                kwargs["device"] = self._device
            self._engines[lang] = PaddleOCR(**kwargs)
        return self._engines[lang]

    def info(self) -> dict:
        # 只读包元数据，不 import paddleocr / paddle（预热未完成时 /status 也要能答）。
        from importlib.metadata import version

        return {
            "engine": "paddleocr",
            "versions": {
                "paddleocr": version("paddleocr"),
                "paddlepaddle": version("paddlepaddle"),
                "pypdfium2": version("pypdfium2"),
            },
        }

    def warmup(self, *, lang: str) -> None:
        import numpy as np

        img = np.full((256, 256, 3), 255, dtype=np.uint8)
        self._engine(lang).predict(img)

    def ocr_pdf_bytes(self, pdf_bytes: bytes, *, dpi: int, lang: str) -> list[dict]:
        import numpy as np
        import pypdfium2 as pdfium

        try:
            doc = pdfium.PdfDocument(pdf_bytes)
        except Exception as exc:  # 损坏 / 非 PDF 字节 → server 400 invalid_pdf
            raise ValueError(f"cannot open pdf: {exc}") from exc
        engine = self._engine(lang)
        pages: list[dict] = []
        try:
            for index in range(len(doc)):
                page = doc[index]
                try:
                    bitmap = page.render(scale=dpi / 72.0, rev_byteorder=True)
                    img = bitmap.to_pil()
                finally:
                    page.close()  # 显式释放页句柄（§3.2.1）
                t0 = time.perf_counter()
                result = engine.predict(np.asarray(img))
                elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
                texts, scores = _collect(result)
                pages.append({
                    "slice_index": index,
                    "text": "\n".join(t for t in texts if t),
                    "confidence": round(sum(scores) / len(scores), 4) if scores else None,
                    "line_count": len(texts),
                    "elapsed_ms": elapsed_ms,
                })
        finally:
            doc.close()
        return pages


def create_adapter() -> PaddleOcrAdapter:
    """按环境变量构建生产 adapter（OCR_DET_MODEL / OCR_REC_MODEL / OCR_DEVICE / OCR_USE_ANGLE_CLS）。"""
    return PaddleOcrAdapter()
