<!-- 规格定位：项目整体改名为 Switchyard（调车场）的标识层替换规格。基线：MS 系列已冻结（frozen/ 现有最大编号 22）。独立增量，不改任何 src/ 业务行为。 -->

# 项目改名 Switchyard 规格 (SWITCHYARD_RENAME)

> **📌 冻结记录**
>
> - 冻结时间：2026-12-01
> - 完成概要：RN1–RN7 共 7 项任务全部交付收口（任务表 7/7）——后端元数据与入口品牌（包名 / CLI 入口 `switchyard-mcp-server`）、前端品牌（`switchyard-web` + 标签页 / 侧边栏）、使用与参考文档、MCP `serverInfo.name`、配置 header、logger 名称体系（28 文件全改 `switchyard*`）、GitHub fork rename `chanity256/Switchyard` + SSH remote + skills/steering 同步（PR #55，steering 改动仅触发 1 次 agent-evals，5 用例全过无回退）；每任务禁网全量 pytest exit 0、红线 0 违规、守卫全绿；frozen 历史 URL / 实验存档 / 测试语料按 §2.2 白名单保留旧名。无遗留台账。

> 版本：0.2 — 规格评审修订（2026-12-01）：修正 RN8 误改上游只读 `origin` 问题、合并原 RN7/RN8 为单一 RN7（同 PR 仅触发 1 次付费 evals）、更正 RN6 trace/Web UI 消费判断、补全遗漏文件与白名单及 §1.3 目标值表、校准全库统计口径
>
> 起源与决策依据：跳过提案——用户在会话中直接拍板（2026-12-01），决策依据见第 1、2 章
>
> 基线：MS 系列已收口冻结（2026-11-30，frozen/ 最大编号 22）；Python 模块全部按 `src.*` 顶层名导入，与项目名无关
>
> 日期：2026-12-01

## 目录

- 1 项目概述
- 2 核心目标与范围
- 3 技术选型与模块设计
- 4 测试方案
- 5 任务排期与进度
- 6 验收清单
- 7 实现合入后的回写清单

---

## 1. 项目概述

### 1.1 结论速览

| 问题 | 结论 |
|------|------|
| 要解决什么问题？ | 项目名「Modular RAG MCP Server」只描述技术栈，无辨识度、不可承载演进；新名 Switchyard（调车场）对应项目最有辨识度的两点——auto 路由在检索模式间调度、sidecar 像车厢一样挂接/回收，且能容纳未来新增检索模式或 sidecar 不过时 |
| 定位是什么？ | 纯标识层改名：品牌文字、包名、logger 名、User-Agent、MCP serverInfo、前端品牌、文档与 skill 描述、个人 fork 仓库名；**不改任何 import 路径、不改任何业务行为** |
| 实施范围（已决策） | RN1–RN7 均为承诺任务（原 RN7 skills 与 RN8 仓库层合并为 RN7，在同一个 PR 中一次性同步 steering 文件与 SSH 地址）；上游只读 `origin` remote 保持原地址不变 |
| 主要代价 | 一次性的测试断言同步（9 个测试文件：6 个源码断言硬锁定 + 3 个测试内 header 语义同步）；RN7 改动 `AGENTS.md` 与 skills（均为 steering 文件）将合并触发 **1 次**付费 `agent-evals`（SD3.6；注：`evals/baseline.json` 当前仍为旧模型 GLM 产物，CI 已切换为 `deepseek-v4.1-flash`，存在已知基线漂移风险）；历史 URL、实验存档与测试语料保留旧名（有意为之） |

### 1.2 背景与现状（改名影响面盘点）

2026-12-01 全库扫描核实（`git grep -inE 'modular[-_ ]?rag'`，共 95 个受跟踪文件 / 448 处命中；扣除 `scripts/sirchmunk/` 实验存档后约 170 处）：

- **Python import 零改动**：`pyproject.toml` 的 `name` 只是元数据（`packages.find where=["src"]`，模块名 `mcp_server` / `core` / `ingestion` / `libs` / `api` 与项目名无关）；`[project.scripts]` 入口名是纯字符串。
- **CI 零硬编码**：`.github/workflows/` 无仓库 slug 与项目名；CODEOWNERS 只有用户路径。
- **无目录名假设**：无任何脚本/测试用 `basename(repo)` 判断目录名。
- **远端仓库结构**：`fork` 为个人可写仓库（`chanity256/MODULAR-RAG-MCP-SERVER.git`，当前 HTTPS，RN7 改名并切 SSH）；`origin` 为上游只读仓库（`jerry-ai-dev/MODULAR-RAG-MCP-SERVER.git`），无权改名且保持原址不变。
- **涉及的 9 个测试文件**（6 个硬锁定 + 3 个语义同步）：
  - **硬锁定（6 个，改源码即会触发断言失败）**：
    - `tests/integration/test_mcp_server.py:69` 断言 MCP `serverInfo.name == "modular-rag-mcp-server"`（源：`src/mcp_server/protocol_handler.py:28` `SERVER_NAME`）
    - `tests/unit/test_jsonl_logger.py`、`tests/unit/test_app_logging.py`、`tests/integration/test_ingestion_pipeline.py:56-57` 断言/操作 logger 名 `modular-rag` / `modular-rag.traces`
    - `tests/unit/test_loader_pdf_contract.py:226,242`、`tests/unit/test_pdf_loader_ocr.py:435` 的 `caplog.at_level(logger="modular-rag.loader.pdf")`
  - **测试内语义同步（3 个，自构造请求头字符串）**：
    - `tests/unit/test_llm_extra_headers.py:58-59`、`tests/unit/test_openai_vision_llm.py:166,174`、`tests/unit/test_embedding_providers_smoke.py:149,156` 中的 `x-opencode-session` / `User-Agent` 测试值
- **docs/ 共 33 处**（不含本规格与 `docs/MOC.md`）：
  - `docs/frozen/` 15 处（`03` 架构图文字 1 处 + `12` / `17` 历史 GitHub URL 14 处，均冻结只读）
  - `docs/specs/AI_NATIVE_SDLC_SPEC.md` 12 处（L244 为 SSH 推送地址需同步，其余 10 行共 11 处为历史 PR/run 链接与实验记录，保留）
  - `docs/reference/USAGE_GUIDE.md` 5 处、`docs/reference/FUTURE_OPTIMIZATION_ROADMAP.md` 1 处（均在 RN3 更新）
- **skills**：
  - `.factory/skills/` 命中 9 个文件：其中 8 个需改名（`qa-tester/SKILL.md`、`qa-tester/QA_TEST_PLAN.md` 仅改 L1 标题、`project-review/SKILL.md`、`project-review/references/question_bank.md`、`resume-writer/SKILL.md`、`resume-writer/references/project_highlights.md`、`review-guidelines/SKILL.md` 仅改 checklist 块外、`docs-governance/assets/docs-guard/docs_guard.py` L3 先行项目名），`qa-tester/scripts/qa_bootstrap.py`（L40 查询词）保留；镜像由 `scripts/sync_skills.py` 生成。
  - `.github/skills/` 独有非同步文件命中 3 个：`interview-prep/SKILL.md`、`interview-prep/references/report_template.md`、`setup/references/settings_template.yaml`。

### 1.3 新名称形态统一表（改名后各标识的目标值）

| 标识 | 旧值 | 新值 |
|------|------|------|
| 品牌名（文档 / UI） | Modular RAG（MCP Server） | Switchyard（首次出现处标注中文别称「调车场」） |
| GitHub `fork` 仓库 slug / SSH | `chanity256/MODULAR-RAG-MCP-SERVER` | `chanity256/Switchyard` / `git@github.com:chanity256/Switchyard.git`（文档路径示例同步用 `Switchyard`；`origin` 保持上游原址不变） |
| Python 包名 / CLI 入口名 | `modular-rag-mcp-server` | `switchyard-mcp-server` |
| `pyproject.toml` authors | `Modular RAG MCP Server` | `Switchyard` |
| FastAPI `title` / `description` | `Modular RAG API` / `Web API for the Modular RAG knowledge hub (read-only resources).` | `Switchyard API` / `Web API for the Switchyard knowledge hub (read-only resources).` |
| MCP `serverInfo.name` | `modular-rag-mcp-server` | `switchyard-mcp-server` |
| logger 根名 | `modular-rag`（含 `modular-rag.traces`、`modular-rag.app-logging` 等子名） | `switchyard`（全部子名同步，如 `switchyard.traces`、`switchyard.loader.pdf`、`switchyard.app-logging`） |
| User-Agent | `modular-rag-mcp-server/1.0`；pageindex 为 `modular-rag-pageindex/1.0`；单测简写 `modular-rag/1.0` | `switchyard-mcp-server/1.0`；pageindex 为 `switchyard-pageindex/1.0`；单测简写 `switchyard/1.0` |
| `x-opencode-session` header | `modular-rag-chat` / `modular-rag-vision` / `modular-rag-pageindex` | `switchyard-chat` / `switchyard-vision` / `switchyard-pageindex` |
| MCP 配置键（README / USAGE_GUIDE 示例） | `"modular-rag"` | `"switchyard"` |
| npm 包名 | `modular-rag-web` | `switchyard-web` |

## 2. 核心目标与范围

### 2.1 In Scope

| 模块 | 名称 | 优先级 | 一句话目标 |
|------|------|--------|-----------|
| P0 | 后端元数据与入口品牌 | 承诺（RN1） | `pyproject.toml` / `main.py` / FastAPI title 与 description / `scripts/start_api.py` argparse / `markitdown_loader.py` 安装提示改为新名 |
| P0 | 前端品牌 | 承诺（RN2） | 标签页标题、侧边栏品牌、`frontend/NOTICE`、npm 包名与 lock、静态导出重建 |
| P0 | 使用与参考文档 | 承诺（RN3） | `README.md` / `docs/reference/USAGE_GUIDE.md` / `docs/reference/FUTURE_OPTIMIZATION_ROADMAP.md` / `config/settings.yaml` 首行注释的品牌与配置示例 |
| P0 | MCP serverInfo | 承诺（RN4） | `SERVER_NAME` 改名 + 集成测试同步 |
| P0 | 配置 header | 承诺（RN5） | `config/settings.yaml` 与 `scripts/pageindex/env.example` 的 `User-Agent` / `x-opencode-session` header + 3 个测试文件同步 |
| P0 | logger 名称体系 | 承诺（RN6） | `src/observability/logger.py` 与全部 21 个调用点文件 + 5 个测试文件同步 |
| P0 | 仓库层改名 + skills / steering 同步 | 承诺（RN7） | GitHub `fork` rename 为 `chanity256/Switchyard`、`fork` remote 切 SSH（`origin` 保持上游不变），单一 PR 内完成 `.factory/skills/` 8 文件 + `sync_skills.py` + `.github/skills/` 3 个非同步文件 + `AGENTS.md` + `AI_NATIVE_SDLC_SPEC.md:244` SSH 地址更新 |

### 2.2 Out of Scope（明确不做）

- **frozen 规格中的既有文本与历史 URL（15 处）不回改**：`03_SIRCHMUNK_INTEGRATION_SPEC_frozen.md:104`（架构图）与 `12` / `17` 冻结规格里的历史 GitHub URL 属冻结审计记录，GitHub rename 后旧 URL 301 重定向仍可达；回改冻结文档违反「冻结只读」纪律。
- **`docs/specs/AI_NATIVE_SDLC_SPEC.md` 中的历史 PR/run 链接与实验记录（10 行）不回改**：仅 L244 活的 SSH 推送地址在 RN7 同步，其余历史链接依赖 GitHub 301。
- **改名记录文档自身**：`docs/specs/SWITCHYARD_RENAME_SPEC.md` 与 `docs/MOC.md` 中的改名说明条目保留旧名对照，属预期白名单。
- **实验结果与录制固件不改**：`scripts/sirchmunk/*_results.json`、`scripts/sirchmunk/deep_q5q6_results.md`、`tests/fixtures/evals/sd34_htm_run.jsonl`、`evals/baseline.json` 的 `source_run` 字段——这些是历史实验记录，改名等于伪造记录。
- **测试语料不改**：`tests/fixtures/` 下 `sample.txt` / PDF 生成脚本（`generate_complex_pdf.py` / `generate_qa_test_pdfs.py`）/ `mode_router/labeled_set.jsonl` / `pageindex/contract_search_response.json`、`tests/e2e_web/fake_api_server.py:478`、qa-tester 的查询词 `"What is Modular RAG?"`（`qa_bootstrap.py:40` 与 `QA_TEST_PLAN.md:227,314`）——它们是被检索的**内容**，不是项目标识；改动会影响 fixture 与用例语义。
- **上游只读 remote `origin` 不动**：`origin` 指向原作者仓库 `https://github.com/jerry-ai-dev/MODULAR-RAG-MCP-SERVER.git`，只读不推、不可改名，保持原地址不变。
- **Python import 路径不动**：无任何 import 依赖项目名（§1.2 已验证），不做包目录重命名。
- **本地目录名不动**：仓库文件夹名（含 worktree）不改，无任何代码依赖。
- **CI 工作流与 evals 判据不动**：零命中，无需改动。
- **本机未入库文件与外部客户端配置**：`.env-pageindex`（如已从 `env.example` 复制）及用户外部 MCP 客户端里已配置的 server key / CLI 入口名不在仓库范围，待 RN4/RN5 完成后按需手工同步。

## 3. 技术选型与模块设计

改名不是代码重构，无运行架构变化。执行策略上选择**由易到难、每步可独立验证**的分层推进，并将外部仓库 rename 与 steering/skills 改动合并在最后一步单一 PR 中完成，避免重复触发付费 `agent-evals` 与前后依赖倒置：

```
RN1 纯字符串（零测试锁定）──▶ RN2 前端 ──▶ RN3 文档
        （以上每步全量离线 pytest 应保持绿）
RN4 MCP serverInfo（单点 + 1 测试）
──▶ RN5 配置 header（1 配置 + 1 env + 3 测试文件）
──▶ RN6 logger 体系（22 源码文件 + 5 测试文件，最广）
──▶ RN7 仓库层 rename（fork → SSH）+ skills/镜像/AGENTS/SDLC 单一 PR 收口
```

排序理由：

1. RN1–RN3 无任何测试/契约锁定，机械替换即可，先用它们把「改错连带面」暴露出来。
2. RN4 是单点字符串 + 单行断言，风险最低的「有锁定」项。
3. RN5 的 header 字符串由测试内自建，语义同步简单，但涉及对外可见的 User-Agent 与会话头，放在核心代码之前。
4. RN6 触及面最广（`src/observability/logger.py` + 21 个调用点文件 + 5 个测试文件；生产 trace 落盘走 `src/core/trace/persist.py` 直接写 `trace.to_dict()`，不含 `logger` 字段，Web UI 追踪列表也不消费 `logger` 字段，仅应用运行日志 `logs/app/*.log` 与遗留 `JSONFormatter` / `get_trace_logger` 受影响），放最后一批代码任务，一次改完一次验证。
5. RN7 将「GitHub `fork` rename + 本地 `fork` remote 切 SSH」与「`.factory/skills/` + 镜像 + `AGENTS.md` + `AI_NATIVE_SDLC_SPEC.md:244` SSH 地址」合并：先在 GitHub 完成 rename 并切换 `fork` remote，再在**同一个 PR** 内完成全部 steering 文件、skill 镜像与 SSH 地址同步，既避免先改 SSH 后 rename 的依赖倒置，也确保 `.github/workflows/agent-evals.yml` 只触发 **1 次**。

## 4. 测试方案

- **离线确定性测试**：每步任务完成后跑全量禁网 pytest（CI 等价命令：`NO_PROXY='*' pytest tests -q --disable-socket --allow-unix-socket --allow-hosts=127.0.0.1,localhost,::1`），零网络、零真实模型。
- **静态守卫**：每步跑 `python scripts/check_redlines.py`；RN7 后跑 `pytest tests/unit/test_skill_mirrors.py tests/unit/test_review_guidelines.py`；文档改动后跑 `pytest tests/unit/test_docs_links.py tests/unit/test_spec_structure.py`。
- **前端验证**：RN2 后跑 `(cd frontend && npm run typecheck && npm run lint && npm test && npm run build)`；`frontend/out/` 重建后再经 `pytest tests/e2e_web -q` / `(cd frontend && npm run e2e)` 或人工打开页面确认标签页与侧边栏品牌。
- **MCP e2e**：RN4 后跑 `pytest tests/integration/test_mcp_server.py -q`（逐行 JSON-RPC 断言）。
- **既有测试语义**：本规格**显式变更**以下断言的目标值（旧名 → 新名），其余语义不得改变：
  1. `tests/integration/test_mcp_server.py` 的 `serverInfo.name` 断言；
  2. `tests/unit/test_jsonl_logger.py` / `tests/unit/test_app_logging.py` / `tests/integration/test_ingestion_pipeline.py` 的 logger 名断言与 handler 清理目标；
  3. `tests/unit/test_loader_pdf_contract.py` / `tests/unit/test_pdf_loader_ocr.py` 的 `caplog` logger 名；
  4. `tests/unit/test_llm_extra_headers.py` / `tests/unit/test_openai_vision_llm.py` / `tests/unit/test_embedding_providers_smoke.py` 的 header 测试值与断言。
- **日志与追踪说明**：RN6 仅影响应用运行日志（`logs/app/*.log`）的 logger 名称列及遗留 `JSONFormatter` / `get_trace_logger` 的 `logger` 字段；生产 trace 持久化（`src/core/trace/persist.py`）不含 `logger` 字段，`TraceService` 与前端追踪页均不引用该字段，无兼容风险。

## 5. 任务排期与进度

| 编号 | 任务 | 验收标准 | 状态 |
|------|------|----------|------|
| RN1 | 后端元数据与入口品牌：`pyproject.toml`（name / description / authors / `[project.scripts]` 入口名）、`main.py`（docstring + 启动日志）、`src/api/app.py`（title / description）、`scripts/start_api.py`（argparse description）、`src/libs/loader/markitdown_loader.py` 安装提示，按 §1.3 形态表替换 | 禁网全量 pytest 全绿；`rg -i 'modular[-_ ]?rag'` 在上述 5 个文件零残留；`pip uninstall -y modular-rag-mcp-server && pip install -e .` 无旧包残留且新 CLI 入口名 `switchyard-mcp-server` 生效 | 已完成（2026-12-01：禁网全量 pytest exit 0、5 文件残留零、`check_redlines` 0 违规、`pip uninstall/install -e .` 后 `pip show switchyard-mcp-server` 可见且 `.venv/bin/switchyard-mcp-server` 入口生效；read_guard 拦截 markitdown_loader 改动，补读 IR 规格 M5 契约后重试通过） |
| RN2 | 前端品牌：`frontend/package.json`（name → `switchyard-web` + description，用 `npm install --package-lock-only` 重生成 `frontend/package-lock.json`）、`frontend/app/layout.tsx`（title / description）、`frontend/components/Sidebar.tsx` 品牌文字、`frontend/NOTICE` | `(cd frontend && npm run typecheck && npm run lint && npm test && npm run build)` 全绿；`package-lock.json` 与 `package.json` 同名一致；`frontend/out/` 重建后 `pytest tests/e2e_web -q` 与浏览器标签页/侧边栏显示 Switchyard | 已完成（2026-12-01：typecheck / lint / vitest 285 passed / build 全绿；`npm install --package-lock-only` 重生成 lock（L2/L8 `switchyard-web`）；e2e_web exit 0；`out/index.html` 含 Switchyard 且旧名零出现） |
| RN3 | 使用与参考文档：`README.md`（标题、路径示例 `Switchyard`、MCP 配置键）、`docs/reference/USAGE_GUIDE.md`（同上及目录树）、`docs/reference/FUTURE_OPTIMIZATION_ROADMAP.md`（L1 标题）、`config/settings.yaml` 首行注释 | `pytest tests/unit/test_docs_links.py tests/unit/test_spec_structure.py` 全绿；上述 4 处文档/注释中旧名零残留（README 仅保留本规格登记行外） | 已完成（2026-12-01：README 标题 / 路径示例 / MCP 配置键 ×2、USAGE_GUIDE 架构图 / 目录树 / 配置示例 ×3、ROADMAP L1、settings.yaml L1 共 10 处改完；docs 守卫 25 项全绿；settings.yaml 剩余 5 处 header 归 RN5） |
| RN4 | MCP serverInfo：`src/mcp_server/protocol_handler.py:28` `SERVER_NAME` → `switchyard-mcp-server`，同步 `tests/integration/test_mcp_server.py:69` | `pytest tests/integration/test_mcp_server.py -q` 全绿；禁网全量 pytest 全绿；`check_redlines.py` 0 违规 | 已完成（2026-12-01：MCP 集成 7 passed、禁网全量 exit 0、红线 0 违规、两文件旧名残留零） |
| RN5 | 配置 header：`config/settings.yaml` 的 `User-Agent` ×3（→ `switchyard-mcp-server/1.0`）与 `x-opencode-session` ×2（→ `switchyard-chat` / `switchyard-vision`）、`scripts/pageindex/env.example`（→ `switchyard-pageindex` / `switchyard-pageindex/1.0`），同步 `test_llm_extra_headers.py` / `test_openai_vision_llm.py` / `test_embedding_providers_smoke.py` | 3 个测试文件全绿；禁网全量 pytest 全绿；`config/settings.yaml` 除首行注释与 5 处 header 外逐字节不变 | 已完成（2026-12-01：3 测试文件 49 passed、禁网全量 exit 0、settings.yaml diff 恰为 5 处 header、5 文件残留零） |
| RN6 | logger 名称体系：`src/observability/logger.py`（根名 `switchyard` / `switchyard.traces` / `switchyard.app-logging`）+ 全部 21 个 `get_logger("modular-rag.*")` 调用点文件，同步 5 个测试文件（`test_jsonl_logger.py` / `test_app_logging.py` / `test_ingestion_pipeline.py` / `test_loader_pdf_contract.py` / `test_pdf_loader_ocr.py`） | 禁网全量 pytest 全绿；`rg 'modular-rag' src/ tests/` 零残留；应用日志与 `JSONFormatter` 输出使用 `switchyard*` logger 名 | 已完成（2026-12-01：`logger.py` 根名 / traces / app-logging + 22 个调用点文件 + 5 个测试文件全部改 `switchyard*`；`rg 'modular-rag' src/ tests/` 零残留；禁网全量 exit 0；红线 0 违规） |
| RN7 | 仓库层改名 + skills / steering 同步（单一 PR 收口）：① GitHub 将 `fork`（`chanity256/MODULAR-RAG-MCP-SERVER`）rename 为 `chanity256/Switchyard`；② 本地将 `fork` remote 更新为 SSH `git@github.com:chanity256/Switchyard.git`（`origin` 保持上游 `https://github.com/jerry-ai-dev/MODULAR-RAG-MCP-SERVER.git` 不动）；③ 改 `.factory/skills/` 8 个文件（`qa-tester/SKILL.md`、`qa-tester/QA_TEST_PLAN.md` 仅改 L1 标题保留 L227/L314 查询词、`project-review/SKILL.md`、`project-review/references/question_bank.md` 含 L275 SSH 地址、`resume-writer/SKILL.md`、`resume-writer/references/project_highlights.md`、`review-guidelines/SKILL.md` 仅改 checklist 块外 L3/L6、`docs-governance/assets/docs-guard/docs_guard.py` L3 改为 `Switchyard`；`qa_bootstrap.py` 保留）→ 运行 `python scripts/sync_skills.py`；④ 手改 `.github/skills/` 独有 3 文件（`interview-prep/SKILL.md`、`interview-prep/references/report_template.md`、`setup/references/settings_template.yaml`）；⑤ 更新 `AGENTS.md`（L1 标题 + L93 D1 SSH 地址）与 `docs/specs/AI_NATIVE_SDLC_SPEC.md:244`（SSH 地址） | `git remote -v` 显示 `fork` 指向 `git@github.com:chanity256/Switchyard.git`、`origin` 保持上游原址；`git fetch fork && git fetch origin` 正常；旧 `chanity256/MODULAR-RAG-MCP-SERVER` URL 访问 301 可达；`pytest tests/unit/test_skill_mirrors.py tests/unit/test_review_guidelines.py tests/unit/test_docs_links.py` 与禁网全量 pytest 全绿；`.claude/` `.github/` 镜像与单一来源一致；PR 仅触发 1 次 `agent-evals` | 已完成（2026-12-01：① `gh repo rename` → `chanity256/Switchyard`；② `fork` remote 切 `git@github.com:chanity256/Switchyard.git`、`origin` 保持上游、旧 URL 301 实测；③ `.factory/skills/` 8 文件 + `sync_skills.py` 重生成 12 镜像；④ `.github/skills/` 独有 3 文件；⑤ `AGENTS.md` L1/L93 + `AI_NATIVE_SDLC_SPEC.md:244`；镜像/review-guidelines/docs/规格结构守卫 44 项全绿、红线 0、禁网全量 exit 0；全库残留仅剩 §2.2 白名单 + 本机未入库个人材料） |

> 进度备注：交付后在各任务下回填状态与关键实测数据；全部收口后本规格移入 `docs/frozen/` 并更新 MOC.md。

## 6. 验收清单

- [ ] 全库 `rg -i 'modular[-_ ]?rag'` 残留仅剩 §2.2 白名单：`docs/frozen/`（03/12/17）、`docs/specs/AI_NATIVE_SDLC_SPEC.md` 历史链接（L244 除外）、`docs/specs/SWITCHYARD_RENAME_SPEC.md` 与 `docs/MOC.md` 改名记录、`scripts/sirchmunk/*_results.json` 与 `deep_q5q6_results.md`、`tests/fixtures/` 语料与录制固件、`tests/e2e_web/fake_api_server.py:478`、`evals/baseline.json` `source_run`、qa-tester 查询词（`qa_bootstrap.py:40` 与 `QA_TEST_PLAN.md:227,314`）
- [ ] 禁网全量 pytest 全绿（CI 等价命令），`check_redlines.py` 0 违规
- [ ] `frontend` typecheck / lint / vitest / build 全绿，重建 `frontend/out/` 后页面标签页与侧边栏显示 Switchyard
- [ ] MCP `initialize` 返回 `serverInfo.name == "switchyard-mcp-server"`；`src/` 与 `tests/` 中 `modular-rag` 零残留，应用日志与 `JSONFormatter` 使用 `switchyard*` logger 名
- [ ] `fork` remote 已更新为 `git@github.com:chanity256/Switchyard.git`、`origin` 保持上游原址不变，双 `git fetch` 正常
- [ ] skill 镜像漂移守卫、review-guidelines 守卫、docs 链接与规格结构守卫全绿
- [ ] 回写完成（§7）

## 7. 实现合入后的回写清单

- `README.md`：标题与首段品牌、路径示例、MCP 配置示例（RN3）
- `docs/MOC.md`：本规格登记（分区索引 + 谱系表，已随立项完成）；收口冻结时同步移动
- `AGENTS.md`：标题行 + D1 SSH 地址（RN7 一并处理；与 skills 同 PR 仅触发 1 次付费 `agent-evals`）
- `docs/reference/USAGE_GUIDE.md`：品牌、目录树、路径示例、MCP 配置键（RN3）
- `docs/reference/FUTURE_OPTIMIZATION_ROADMAP.md`：L1 标题（RN3）
- `docs/specs/AI_NATIVE_SDLC_SPEC.md`：L244 SSH 推送地址（RN7）
- `config/settings.yaml`：首行注释（RN3）与 header（RN5）
- 本机外部环境（手工按需同步，不入仓库）：`.env-pageindex` 中的 `LLM_EXTRA_HEADERS`、外部 MCP 客户端配置中的 server key 与 CLI 入口名
