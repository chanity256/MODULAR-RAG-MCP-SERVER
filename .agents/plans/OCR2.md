# Plan: [OCR2] 主 venv OCR 抽象与客户端 + IngestionOcrConfig

Status: implemented

## Deviations

实现与计划一致，两点实现澄清（已随 §5.1 回填规格）：

1. `ocr_pdf_pages` 对整批切片失败（如源 PDF 损坏）同样转批级失败汇总，不外抛——`OcrError` 统一在批次循环层捕获。
2. `FakeOcrBackend` 构造函数首位参数对齐 `FakeTreeSearch` 先例接受 `config`（工厂统一传参）；`texts` 改关键字传参。

测试编写期修正（非实现缺陷，发生在 fix_mode 外）：两例测试请求的页索引超出构造 PDF 页数；`failed_pages` 剩余页重复计数的实现缺陷由测试暴露后修复（Fix-Rounds: 2）。

## Files

新增（按实现顺序）：

1. `src/libs/ocr/__init__.py` — 包出口 + 导入即注册后端（对齐 `libs/tree_search/__init__.py` 先例）。
2. `src/libs/ocr/base_ocr.py` — `OcrPageResult` / `OcrBatchResult` / 异常层次（`OcrError` → `OcrUnavailableError` / `OcrTimeoutError` / `OcrResponseError`）/ `BaseOcrBackend.ocr_pdf_pages(...)`。
3. `src/libs/ocr/http_backend.py` — `PaddleOcrHttpBackend`（注册 `paddleocr_http`）：pypdf 切片分批、multipart POST、错误映射、体积保护、注入 transport。
4. `src/libs/ocr/fake_backend.py` — `FakeOcrBackend`（注册 `fake`）。
5. `src/libs/ocr/ocr_factory.py` — `OcrFactory.create(settings)`：`enabled=false` → `None`；否则按注册表路由。
6. `src/core/settings.py`（修改）— `IngestionOcrConfig` dataclass + `_build_ingestion_ocr` 校验；`IngestionConfig` 增 `ocr` 字段；`_build_ingestion` 已知键集合加入 `"ocr"`。
7. `tests/unit/test_ocr_config.py` — 配置校验矩阵（§3.3 + §4 test plan）。
8. `tests/unit/test_ocr_http_backend.py` — `httpx.MockTransport` + pypdf 极简多页 PDF 构造器（§4 test plan 全部用例）。

## Order

先 `base_ocr.py`（契约与异常）→ `http_backend.py` / `fake_backend.py`（两个注册方）→ `ocr_factory.py` → `__init__.py` → `settings.py` → 两个测试文件。

关键契约决策（来源 §3.2.2，实现照此对齐）：

- `ocr_pdf_pages` **永不向外抛异常**：批级失败（超时 / `500` / 其余 4xx / 响应不合法 / 子 PDF 超限）记入 `failed_pages` + `errors`；`OcrUnavailableError`（连接拒绝 / `401` / `502` / `503` / `504`）立即停止后续批次，剩余页计入 `failed_pages`。`stop_on_error=True` 时任何失败同样停止。`errors` 里只保留实际发生的异常，未发送批次不补错误条目。`on_error=fail` 的抛出动作在 OCR3 的 `PdfLoader`（`errors[0]`），不在本层。
- 批切片：`max_pages_per_request` 来自构造时的 `IngestionOcrConfig`；`dpi` / `lang` / `stop_on_error` 为调用参数（OCR3 按配置传入）。
- 子 PDF 体积上限为构造参数（默认常量 50 MB，与 sidecar `OCR_MAX_UPLOAD_MB` 一致；不在 §3.3 配置节内）。
- 客户端校验响应：`pages` 为 list、长度等于批大小、`slice_index` 位置对齐升序；不符 → `OcrResponseError`。
- 错误消息只含状态码 / 异常摘要，绝不含 `api_token`。
- 配置校验：`enabled` 严格布尔、`backend ∈ {paddleocr_http, fake}`、`base_url` 非空 http(s) URL、`timeout_s > 0`、`min_page_chars ≥ 0`、`max_pages_per_request ≥ 1`、`dpi ∈ [72, 600]`、`on_error ∈ {fallback, fail}`、`lang` 非空、`skip_blank_pages` 严格布尔；`enabled=true` 时 `api_token` 必须非空且非未展开 `${...}` 占位符；`enabled=false` 时不要求 token。`ingestion.ocr` 进入 `_build_ingestion` 已知键，不落 `ingestion.extra`。

## Risks

- **基线零变化**：默认 `enabled=false`，`OcrFactory.create` 返回 `None`、零 IO；OCR2 不触碰 `pdf_loader.py` / `pipeline.py`，既有摄取测试语义不受影响。
- **红线**：`src/libs/ocr/` 只用 `pypdf` + `httpx`（均为既有主 venv 依赖，`pdf_loader.py` 已 import pypdf），绝不 import `paddleocr` / `paddle` / `pypdfium2`（`no-paddleocr-import` 红线扫描 `src/`，改完跑 `check_redlines.py` 确认 0 违规）。
- **multipart 解析**：主 venv 不引新依赖；测试 handler 用轻量手工 boundary 解析取 `file` / `dpi` / `lang` 表单字段。
- **settings.py 回归**：`_build_ingestion` 已知键扩容属只增改动；`test_ingestion_config.py` 全绿为验收项。

## Verification

- `pytest tests/unit/test_ocr_config.py tests/unit/test_ocr_http_backend.py -q` 全绿（预计 20+ 用例）。
- `pytest tests/unit/test_ingestion_config.py tests/unit/test_settings_tree_search.py -q` 回归全绿（settings 只增不改）。
- `python scripts/check_redlines.py` 0 违规（红线规则扫描 src/ 新文件）。
- `NO_PROXY='*' pytest tests -q --disable-socket --allow-unix-socket --allow-hosts=127.0.0.1,localhost,::1` CI 等价禁网全绿。

## Deviations

（实现偏离时在此回填，同一提交内更新。）
