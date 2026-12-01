# Plan: [RN6] logger 名称体系改名 switchyard

Status: implemented

## Files
1. `src/observability/logger.py` — 根名默认值 `"modular-rag"` → `"switchyard"`；`_TRACES_LOGGER_NAME` → `"switchyard.traces"`；`"modular-rag.app-logging"` → `"switchyard.app-logging"`
2. 21 个 `get_logger("modular-rag.*")` 调用点文件（每文件 1–2 处）：ingestion（pipeline ×2 / document_manager / storage ×3 / transform ×3 / embedding ×3）、query_engine ×5、trace ×2、response ×1、loader ×2、ocr ×1
3. 5 个测试文件同步：`test_jsonl_logger.py`（5 处）、`test_app_logging.py`（6 处）、`test_ingestion_pipeline.py`（2 处）、`test_loader_pdf_contract.py`（2 处 `caplog.at_level`）、`test_pdf_loader_ocr.py`（1 处）

## Order
先改 `logger.py`（根名权威源），再批量改调用点（机械替换 `modular-rag` → `switchyard`，经 grep 核实各文件命中均为 logger 名），最后同步测试文件。

## Risks
- 全部命中经 `rg -n 'modular-rag'` 盘点，src/tests 内**仅** logger 名字符串（无包名/URL 混杂），逐文件 `change_all` 替换安全；`scripts/sirchmunk/ke2_results.json` 为实验存档（Out of Scope），不碰。
- 既有测试语义显式变更（规格 §4 第 2/3 条）：logger 名断言与 `caplog.at_level` 目标值；其余语义不动。
- 生产 trace 落盘（`src/core/trace/persist.py`）不含 `logger` 字段（规格 v0.2 已核实），Web UI 追踪页不消费该字段；仅应用运行日志 `logs/app/*.log` 的名称列变化。
- `test_ingestion_pipeline.py` 的 handler 清理目标名与 logger.py 的 `_TRACES_LOGGER_NAME` 必须一致替换，否则 handler 清理失效导致日志泄漏到其他测试（隔离性回归）。

## Verification
1. `rg -n 'modular-rag' src/ tests/` 零残留
2. 禁网全量 pytest（CI 等价命令）exit 0
3. `python scripts/check_redlines.py` 0 违规
4. 冒烟：`get_logger()` 默认名 / `JSONFormatter` 输出含 `switchyard*`（由 test_jsonl_logger / test_app_logging 覆盖）

## Deviations
（实现偏离时在同一提交内回填）
