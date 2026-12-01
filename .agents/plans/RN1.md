# Plan: [RN1] 后端元数据与入口品牌改名 Switchyard

Status: implemented

## Files
按修改顺序：

1. `pyproject.toml` — `[project] name` → `switchyard-mcp-server`；description 品牌段 → Switchyard；`authors` → `Switchyard`；`[project.scripts]` 入口名 → `switchyard-mcp-server`
2. `main.py` — L1 docstring 品牌名、L37 启动日志品牌名
3. `src/api/app.py` — L66 FastAPI `title` → `Switchyard API`、L68 `description` 品牌名
4. `scripts/start_api.py` — L60 argparse description 品牌名
5. `src/libs/loader/markitdown_loader.py` — L10 docstring 与 L42 `INSTALL_HINT` 的安装提示包名

## Order
先改 `pyproject.toml`（名称权威源），再改消费方（main.py / app.py / start_api.py / markitdown_loader.py），使 `pip install -e .` 验证在最后一步反映全部改名。

## Risks
- 纯字符串替换，无 import / 行为变化；`[project.scripts]` 入口名是唯一对外 CLI 标识，改名后旧命令 `modular-rag-mcp-server` 不再存在（规格 §1.3 已拍板）。
- `markitdown_loader.py` 的 `INSTALL_HINT` 被 D6 错误通道引用（CER 规格口径：加载失败提示 `pip install -e ".[rerank]"` 与此处同类），改名需与 pyproject 同步，否则提示指向不存在的包名。
- 既有测试断言：本任务 5 个文件无名称断言锁定（锁定项在 RN4/RN5/RN6），全量禁网 pytest 应保持全绿。

## Verification
1. `rg -i 'modular[-_ ]?rag'` 对上述 5 个文件零残留
2. 禁网全量 pytest（CI 等价命令）全绿
3. `pip uninstall -y modular-rag-mcp-server && pip install -e .` 后旧包无残留、`pip show switchyard-mcp-server` 可见、CLI 入口名 `switchyard-mcp-server` 生效（`command -v` 检查）
4. `python scripts/check_redlines.py` 0 违规

## Deviations
（实现偏离时在同一提交内回填）
