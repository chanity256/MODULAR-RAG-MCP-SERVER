"""OCR 抽象契约 — PDF_SCAN_OCR_FALLBACK_SPEC §3.2.2（阶段 OCR2）。

主 venv 侧的 OCR 数据契约、异常层次与后端抽象。主 venv 永不
``import paddleocr`` / ``paddle`` / ``pypdfium2``（红线规则
``no-paddleocr-import``）：真实识别经 ``PaddleOcrHttpBackend`` HTTP
调用独立 sidecar（``scripts/ocr/``，.venv-ocr 进程）。

错误两级语义（D2）：

- 全局不可用 ``OcrUnavailableError``：连接拒绝 / ``401`` 鉴权失败 /
  ``502`` ``503`` ``504``（含预热中的 ``503 warming_up``）——sidecar
  本身不可用，立即停止全部剩余批次。
- 批级失败 ``OcrTimeoutError`` / ``OcrResponseError``：只影响本批，
  后续批次继续。

批级异常不向外抛，统一汇总进 ``OcrBatchResult.failed_pages`` /
``errors``；``on_error=fail`` 时的抛出动作在调用方（``PdfLoader``，
OCR3）按 ``errors[0]`` 原样抛出。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence


class OcrError(RuntimeError):
    """OCR 后端错误基类（全局不可用与批级失败的共同父类）。"""


class OcrUnavailableError(OcrError):
    """全局不可用：连接拒绝 / 401 / 502 / 503 / 504，立即停止全部剩余批次。"""


class OcrTimeoutError(OcrError):
    """批级失败：单批请求超时。"""


class OcrResponseError(OcrError):
    """批级失败：500 推理失败 / 非合法 JSON / 页数不匹配 / 其余 4xx 业务错。"""


@dataclass
class OcrPageResult:
    """单页识别结果。``page_index`` 为原 PDF 的 0-based 页索引。"""

    page_index: int
    text: str
    confidence: float | None = None
    elapsed_ms: float = 0.0


@dataclass
class OcrBatchResult:
    """一次 ``ocr_pdf_pages`` 调用的汇总结果。

    ``pages`` 只含成功批次的页；``failed_pages`` 为没拿到结果的 0-based
    页索引；``errors`` 按发生顺序保留各批异常，供 ``on_error=fail``
    原样抛出首个异常。
    """

    pages: list[OcrPageResult] = field(default_factory=list)
    failed_pages: list[int] = field(default_factory=list)
    errors: list[OcrError] = field(default_factory=list)
    engine: str = "paddleocr"
    elapsed_ms: float = 0.0


class BaseOcrBackend(ABC):
    """OCR 后端抽象：把原 PDF 的指定页识别为文本。

    ``page_indices`` 为 0-based 原 PDF 页索引，返回结果保留原 0-based
    ``page_index``。实现不得向外抛 ``OcrError``：批级失败汇总进
    ``failed_pages`` / ``errors``；遇 ``OcrUnavailableError``（全局
    不可用），或 ``stop_on_error=True`` 时遇到任何失败，立即停止，
    剩余页全部计入 ``failed_pages``。
    """

    @property
    def backend_name(self) -> str:
        """后端标识（与 ``settings.ingestion.ocr.backend`` 注册键一致）。"""
        return type(self).__name__

    @abstractmethod
    def ocr_pdf_pages(
        self,
        pdf_path: Path,
        page_indices: Sequence[int],
        *,
        dpi: int,
        lang: str,
        stop_on_error: bool = False,
    ) -> OcrBatchResult:
        """识别 ``pdf_path`` 中 ``page_indices`` 指定的页。

        Args:
            pdf_path: 原 PDF 文件路径。
            page_indices: 待识别的 0-based 页索引（按给定顺序分批）。
            dpi: sidecar 栅格化 DPI。
            lang: PaddleOCR 语言参数。
            stop_on_error: True 时首个失败即停止后续批次。
        """
