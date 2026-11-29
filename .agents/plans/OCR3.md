# Plan: [OCR3] PdfLoader 逐页兜底 + IngestionPipeline 装配与 trace

Status: implemented

## Deviations

实现与计划一致，三点备注（已随 §5.1 回填规格）：

1. OCR 开启时无论抽取路径都另开一次 `PdfReader` 取页对象（D3 要求）。
2. 测试 fixture：Tj 页须注册 `/Resources /Font`（pypdf 对未注册字体 `extract_text` 返回空串）；扫描页图片占位符段在文本断言中按段过滤（`_extract_images` 按页追加占位符属正确生产行为，OCR 回填先于图片提取故占位符仍与页对齐）。
3. `_append_segment` 对空 current 直接返回 segment：连续空文本页在占位符之间会坍缩空段，测试期望按此语义校准。

Fix-Rounds: 2（两轮均为测试 fixture/期望缺陷：字体未注册、占位符段未过滤、matrix 构造器缺参；实现缺陷零个）。

## Files

1. `src/libs/loader/pdf_loader.py`（修改）— 构造函数只增关键字参数 `ocr_backend` / `ocr_config`；`last_ocr_stats` 只读诊断属性；D3 纯函数 `_should_ocr_page` + `_page_has_visual_content`；D7 OCR 回填流程（在 `_extract_images` 之前）；D8 metadata 键。
2. `src/ingestion/pipeline.py`（修改）— `_resolve_loader` 按配置惰性装配 `OcrFactory.create` + 传入 `ocr_config`；`load` 阶段 trace `ocr` 子字典（脱敏：仅计数 / 耗时 / fallback_used / 异常类名）；`_version_tags` 按 `last_ocr_stats` 推导 `PdfLoader+ocr` / `PdfLoader+ocr_fallback`（组装 loader_name，settings 不改）；降级 warning 日志。
3. `tests/unit/test_pdf_loader_ocr.py`（新增）— §4 test plan 全部触发与回填矩阵（12 类场景）。

## Order

先 `pdf_loader.py`（判定函数 → 回填流程 → load 接线）→ `pipeline.py`（装配 → trace → 版本标记 → warning）→ 测试。

## 关键契约（来源 §3.2.3 / D2 / D3 / D7 / D8 / D9）

- `_should_ocr_page`：`non_ws > 0 且 < min_page_chars` → True（近空页，不看视觉信号）；`non_ws ≥ min_page_chars` → False；`non_ws == 0`：`skip_blank_pages=False` → True，否则看 `_page_has_visual_content`（/XObject 非空，或内容流含绘制 / 文本显示操作符；pypdf `ContentStream` 解析后比对，不做子串匹配；异常保守 True）。
- 页对象来源：无论哪条抽取路径，OCR 开启时**另开一次 `PdfReader`** 取页对象（pypdf 路径的 `pages` 只有文本）。
- D7：`pages is None`（MarkItDown）时先取 `pypdf` 逐页文本；零命中沿用原 `(text, pages)` 零退化；有命中且至少一页被替换 → 整篇按 `"\n\n".join(merged_pages)` 重拼、`last_engine="pypdf"`；无替换沿用原文。
- 回填规则：OCR 返回**非空文本**的命中页整页替换；空文本 / `failed_pages` 页保留原文本。
- D2：调用后端传 `stop_on_error=(on_error == "fail")`；`fail` 下有 `errors` 原样抛 `errors[0]`（由 `_stage(STAGE_LOAD)` 包装为 `IngestionPipelineError(stage="load")`，IR4 `NON_RETRYABLE_STAGES` 已含 load，确认零改动）；`fallback` 下记 warning + `fallback_used=True`，已成功页照常回填。
- D8：仅 ≥1 页实际回填时写 `ocr_applied=True` / `ocr_pages`（1-based，仅回填页）/ `ocr_engine`（sidecar 响应）/ `ocr_avg_confidence`（非 None 均值 4 位，全 None 省略）；空 list 不写。
- `last_ocr_stats`：`triggered_pages` / `succeeded_pages` / `failed_pages` / `fallback_used` / `error`（异常类名）/ `elapsed_ms`；`load` 开头重置，未开启 OCR 恒 `None`。
- D9：`_version_tags` 在 `parser_version=auto` 时按 stats 推导后缀（未触发 → `PdfLoader`；触发无失败 → `+ocr`；有失败页 → `+ocr_fallback`），经 `loader_name` 参数传给既有 `resolve_ingestion_versions`；对降级文件记 warning（提示 `--force` 重摄取）。

## Risks

- **基线零变化**（验收硬项）：`ocr_backend=None`（默认）时 `load` 路径与现在逐字节一致——OCR 流程整体在 `if self._ocr_backend is not None` 分支内；`test_loader_pdf_contract.py` / `test_ingestion_pipeline.py` / `test_ingest_entry.py` / `test_ingestion_robustness_baseline.py` / `test_ingestion_loader_routing.py` 零改动全绿。
- **Chroma 空 list**：`ocr_pages` 仅在实际回填（≥1 页）时写入，天然非空。
- **pypdf 版本形态**：pypdf 6.16.1 中 `ContentStream.operations` 为 `(args, operator_bytes)` 元组、空页 ops 为空、间接 `/Resources` 需 `get_object()`——已实测确认。
- **MarkItDown 路径测试**：CI 无 markitdown[pdf]，测试用 `sys.modules` 注入 fake markitdown（对齐既有 `test_loader_pdf_contract.py` 先例）。

## Verification

- `pytest tests/unit/test_pdf_loader_ocr.py -q` 全绿（预计 15+ 用例）。
- 既有零改动回归：`pytest tests/unit/test_loader_pdf_contract.py tests/unit/test_ingestion_pipeline.py tests/unit/test_ingest_entry.py tests/unit/test_ingestion_robustness_baseline.py tests/unit/test_ingestion_loader_routing.py tests/unit/test_ingestion_retry.py -q`。
- CI 等价禁网全量 + `python scripts/check_redlines.py` 全绿。

## Deviations

（实现偏离时在此回填，同一提交内更新。）
