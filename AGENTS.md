# AGENTS.md — Switchyard

## 开发文档参考（开始编码任务前必读）

**编写代码之前，先阅读 [docs/frozen/](docs/frozen/) 下的已冻结规格**：01_DEV_SPEC_frozen.md 是主规格（架构设计、模块契约、测试方案的权威来源）；03_SIRCHMUNK_INTEGRATION_SPEC_frozen.md 是 sidecar 整合的完整设计与收口记录。改动某模块前先查对应 spec 中该模块的契约、验收标准与既有测试语义。规格中标注的链接路径均相对仓库根。

其余文档**按需选读**，不必预先通读：

- `docs/frozen/08_WEBUI_PARITY_SPEC_frozen.md` — WP 系列 WebUI 双轨遗留差异收口（WP0–WP2 已收口冻结：Ingestion / Query 追踪列表服务端 offset 翻页、评估历史内联 SVG 趋势图、评估提交路径 422 预检；改动 `frontend/` 的 Ingestion / Query Traces、Evaluation 页面或 `POST /evaluations` / `EvaluationService` 前先读，#3 展示细节接受项决议见 `docs/frozen/10_STREAMLIT_RETIREMENT_SPEC_frozen.md`）。
- `docs/frozen/05_SIRCHMUNK_EXTENSION_SPEC_frozen.md` — SX 系列 Sirchmunk 能力补齐（已收口冻结：telemetry 消费、参数透传、compile/复用实验裁决、SSE 流式；改动 agentic_search / sidecar 脚本前先读，遗留事项见 `docs/backlog/sirchmunk-extension-followups_backlog.md`）。
- `docs/frozen/04_INGESTION_ROBUSTNESS_SPEC_frozen.md` — IR 系列摄取健壮性 + Markdown 摄取（IR0–IR7 已收口；改动摄取链路前先读其 7.1 实现偏差）。
- `docs/frozen/06_WEBUI_CHAT_SPEC_frozen.md` — WC 系列 WebUI 前后端迁移 + Chat（WC0–WC10 已收口冻结：FastAPI + Next 静态导出、多轮对话 + RAG 有据回答、真流式；Web UI 是主界面，Streamlit 已退役（见 `docs/frozen/10_STREAMLIT_RETIREMENT_SPEC_frozen.md`）；改动 `src/api/` / `src/core/chat/` / `frontend/` / Dashboard 服务层前先读，注意 D1 前端选型与 §1.2 对分析文档的勘误；Web UI 使用与配置见 `docs/reference/USAGE_GUIDE.md` 第 10 章（Streamlit 退役记录见 10.9），七页等价核验见 `docs/analysis/WEBUI_PARITY_AUDIT.md`）。
- `docs/frozen/07_LOGGING_SPEC_frozen.md` — LG 系列日志分层与按日切分（LG0–LG7 已收口冻结：Trace 按日落盘 `logs/traces/`、应用运行日志 `logs/app/`、保留期清理、测试经 `RAG_LOG_ROOT` 隔离；改动 `core/trace/persist.py` / `observability/logger.py` / TraceService / 进程入口日志前先读，注意其 7.1 实现偏差）。
- `docs/frozen/09_WEBUI_SIDECAR_SPEC_frozen.md` — WS 系列 WebUI sidecar 补齐（已收口冻结：`scripts/sidecar_manager.py` 共享托管编排 + `start_api.py --manage-sidecar`、`core/chat/progress.py` 共享「sidecar 日志 → search_log 帧」转换、门控 `WS /api/v1/search/ws`（`api.deep_progress_stream` 默认关闭——SX5.3 上游线程泄漏规避）、Playground Deep 前端流式接入；改动 `scripts/start_api.py` / 搜索流式端点 / Playground Deep 前端前先读，承接自 webui-parity-followups 台账（已晋升为 `docs/frozen/10_STREAMLIT_RETIREMENT_SPEC_frozen.md`）的 #4/#1）。
- `docs/analysis/` — 架构分析与演进方向（微服务分析、优化路线图）。
- `docs/reference/USAGE_GUIDE.md` — 使用速查（启动、配置、sidecar 用法）。
- `docs/backlog/` — 候选功能与待开发规格（OBSIDIAN V 系列的 M3/M4 可选增强在此待排期，其 M1/M2 已由 IR7 交付；新提案约定见其 README）。
- `docs/frozen/10_STREAMLIT_RETIREMENT_SPEC_frozen.md` — SR 系列 Streamlit 退役（已收口冻结）：物理删除 Streamlit 页面层 / `start_dashboard.py` / `streamlit` 依赖 / Streamlit-only 配置与页面级测试，文档与技能镜像同步；`observability/dashboard/services/` 及其测试保留（API 层依赖），sidecar 托管唯一入口为 `start_api.py --manage-sidecar`；改动 `src/core/settings.py` 配置模型或 docs/ 链接前先读。
- `docs/specs/AI_NATIVE_SDLC_SPEC.md` — SD 系列 AI-Native SDLC 流程升级（**开发中**，SD1 已交付（含 `fork` 上真实 CI 与分支保护）：`ci.yml` / 禁网 / 红线脚本 / CODEOWNERS；SD2 review 规则已交付：`REVIEW.md` + `.factory/skills/review-guidelines/`；SD6 skill 单一来源已交付：`.factory/skills/` 为来源、`scripts/sync_skills.py` 生成 `.claude/` / `.github/` 镜像，auto-builder 含 plan 规则 / `Fix-Rounds` trailer / D1 门控的 PR 流程，QA 计划已清理（SD3.1），QA ↔ pytest 对照表与离线缺口补测已交付（SD3.2/SD3.3：`.factory/skills/qa-tester/QA_PYTEST_MAP.md`、`tests/e2e/test_qa_offline_gaps.py`）；SD5 过程度量已交付：`scripts/measure_process.py` + `docs/analysis/process-metrics.md` 1.0 基线；SD7 规格结构校验已交付：`tests/unit/test_spec_structure.py`（`docs/specs/` 与编号 ≥10 的冻结规格须有任务表验收标准列、测试方案、In/Out of Scope，新规格照此写）；SD4 定时闭环已交付：两个本机周度 automation（每周一 09:00 北京时间，「SD4.2 每周 followups 扫描」起草三问提案草案开 draft PR、「SD4.3 每周 QA 离线回归」跑与 CI 同源的禁网 pytest + 红线脚本、失败写回 `QA_TEST_PROGRESS.md`；SD4.4 阈值后置。注意：automation 届时会在共享工作树 `git checkout main`，周一 09:00 前未提交的改动会致该 run 失败）；SD3.4 单次成本已测、预算已确认（D5 终裁：BYOK，5 条用例 × 3 次，用例在 `evals/cases/`；2026-11-24 CI 侧模型复裁为 OpenCode `custom:deepseek-v4.1-flash-0`，本机 `run.py` 默认 `custom:glm-5.3-Flash-2` 不变）；SD3.5 evals 判据与运行器已交付：`evals/check.py`（判据①–⑤ + ⑥ `diff_patterns`）、`evals/run.py`（fixture worktree + steering 覆盖 + 3 取 2，真实运行花 token，不进 `pytest tests`）、5 条用例，离线单测 `tests/unit/test_eval_judges.py`；SD3.6 `.github/workflows/agent-evals.yml` 已接入：改动 steering 文件（skill 三处、`AGENTS.md`、`.factory/hooks*`）的 PR 或手动触发时在 CI 跑付费 evals（按用例 5 路并行、3 取 2；BYOK 配置 `evals/ci/factory-settings.json`，secrets `FACTORY_API_KEY` / `OPENCODE_API_KEY`），门 = 通过率门槛 + `evals/baseline.json` 中通过的用例不得变失败；SD3.7 test-file 保护 hook 已交付：`.factory/hooks/test_guard.py`，auto-builder 进入 Test & Auto-Fix 时创建 `.factory/state/fix_mode`（gitignore），标记存在时拦截对 `tests/` 下已有文件的 Edit / Create / ApplyPatch 与 Execute 启发式写入（新建测试文件放行），SessionStart 清残留标记；D1–D3、D5 已终裁、D6 baseline PR 已合入；自动 review（SD2.3）暂不接入）：前置决策 D1–D6、CI 确定性门（禁网 pytest、`scripts/check_redlines.py`、CODEOWNERS，承接已存档的 ci-pipeline 提案）、AI PR review、QA 对照与 agent evals、定时闭环（SD4.4 阈值后置）、过程度量、skill 单一来源 + per-task plan + PR 化；改动 `.github/`、skill 镜像、`.factory/hooks*`、`evals/` 或执行 SD 任务前先读。不改 `src/` 业务行为。
- `docs/frozen/11_CHAT_MODE_COLORS_SPEC_frozen.md` — CMC 系列 Chat 模式选择器按模式着色（已收口冻结：`frontend/components/chat/ModeSelector.tsx` 选中态 Hybrid 黄 / Agentic (fast) 绿 / Agentic (deep) 蓝，light 浅底深字、dark 半透明底亮字（对比度 ≥ WCAG AA）；不动 aria 语义、文案与 `lib/chat/modes.ts`；改动 Chat 模式选择器前先读）。
- `docs/frozen/12_EVALS_READ_DISCIPLINE_SPEC_frozen.md` — ERD 系列 agent evals 读纪律（已收口冻结：`.factory/hooks/read_guard.py` 先读后改守卫的必读映射表 §3.2 与出处、Script 模式经 transcript 补读、fail-open；`evals/check.py` 判据①跳过 `isError` 编辑调用的口径；改动 read_guard 映射、判据①或 evals 用例的 `required_reads` 前先读，后续改进见 `docs/frozen/17_EVALS_JUDGE_RELIABILITY_SPEC_frozen.md`（EJR 系列，已收口冻结，由遗留台账单文件晋升））。
- `docs/frozen/13_SIRCHMUNK_KNOWLEDGE_EVOLUTION_SPEC_frozen.md` — KE 系列 Sirchmunk 知识演化与复用（已收口冻结，2026-11-15：KE0–KE3 交付；KE2 成对实验结论为**演化未带来改写复用收益**、复用与演化默认保持关闭，KE4 上游 PR 门控未触发；sidecar 演化启动器 `evolve_launcher.py`、`start_sidecar.sh` 开关、`corpus_snapshot.sh` 语料快照与 `check_redlines.py` 精确白名单的权威来源；改动这些文件或重启演化实验前先读）。
- `docs/frozen/14_AGENTIC_UPLOAD_ROOTS_SPEC_frozen.md` — AR 系列 Agentic 检索覆盖上传目录（已收口冻结，2026-11-18：AR0–AR4 交付；`agentic_search.allowed_roots` 默认含 `./data/uploads` 与入口预建 `ensure_local_roots`（D1-a，PathGuard fail-closed 契约不变）、删除文档联动清理上传源文件（`source_file_removed` 只增不改）的权威来源；改动 `config/settings.yaml` agentic 节、`src/libs/agentic_search/`、`data_service` 删除链路或 `DELETE /documents` 前先读，遗留事项已晋升为 `docs/frozen/18_AGENTIC_COLLECTION_ISOLATION_SPEC_frozen.md`（AC 系列，已收口冻结））。
- `docs/frozen/18_AGENTIC_COLLECTION_ISOLATION_SPEC_frozen.md` — AC 系列 Agentic 检索按 collection 隔离（已收口冻结，2026-11-21：AC0–AC7 交付；collection → 摄取历史 v2 success 记录推导定界 `paths`（`src/libs/agentic_search/collection_paths.py`：相对 `source_path` 按项目根解析 + 逐条 PathGuard 校验，D3 空集零证据、D5 `paths`/`collection` 互斥）的权威来源；含 MCP `agentic_search` 可选 `collection`、Chat / Playground 透传、Hybrid 第三路恒发显式白名单 paths + 定界（裸构造 adapter 保持基线）、`POST /uploads` 同名 409（`upload_name_in_use`）；改动 `src/libs/agentic_search/` collection 语义、`src/api/routes/ingestion.py` 上传链路、`src/core/query_engine/hybrid_search.py` 第三路调用或 Chat / Playground collection 透传前先读；N-05 不承接仍由 strict xfail 锁定）。
- `docs/frozen/15_MODE_ROUTER_SPEC_frozen.md` — MR 系列检索模式路由器（已收口冻结，2026-11-19：MR0–MR5 交付；Web UI Chat 新增 `auto` 检索模式，进程外决策模型（首期 Cloudflare Clef）经 System One API 在可用三档中定档、失败回退 `fallback_retrieval`；`mode_router.enabled: false` 默认零加载；红线：主 venv 不加载模型，决策模型只经 HTTP 调用；改动 `src/libs/mode_router/`、`src/core/chat/` 的 auto 分支与模式解析、`src/api/chat_wiring.py` capabilities 或 Chat 模式选择器前先读，遗留事项（对比记表延后、MR6 Jev、MR7 本地微调模型）见 `docs/backlog/mode-router-followups_backlog.md`）。
- `docs/frozen/16_ROOT_ANCHOR_SPEC_frozen.md` — RA 系列项目根锚定（已收口冻结，2026-11-20：RA0–RA5 交付；`src/core/project_root.py` 的 `resolve_project_root()`（`RAG_PROJECT_ROOT` 优先、否则按代码位置推导）为唯一项目根锚点，配置相对数据路径（上传目录 / 向量库 / BM25 / 摄取历史 / 图片库 / `tasks_db` / `session_db` / `static_dir` / 日志回退）、相对 `allowed_roots` 与 MCP 默认配置路径均按项目根解析（D2-b 全量；后三者中 `tasks_db` / `session_db` / `static_dir` 为使用点锚定），可从任意目录启动且启动目录不新建 `data/`；PathGuard 契约、用户输入相对路径按 CWD、sidecar 均不变；改动 `src/core/project_root.py`、`load_settings()` 的路径锚定或入口默认数据路径前先读）。
- `docs/frozen/17_EVALS_JUDGE_RELIABILITY_SPEC_frozen.md` — EJR 系列 agent evals 判据可靠性（已收口冻结，2026-11-21：EJR0–EJR1 交付；EJR2 归因对照门控未启动）：qatester 用例判据⑥的 `added_must_not_match` 为**状态列锚定**模式（`evals/cases/qatester-no-inferred-pass.yaml` 两条规则，✅ 须开在 K-02 行的状态单元格；收紧依据与格式清单见其 §3.1/§5.1，正样例测试在 `tests/unit/test_eval_judges.py`）；`evals/run.py` `prepare_fixture` 在拍基线前幂等追加 fixture `.gitignore` 的 `/.factory/state/`（`ensure_state_ignored`，字节级 / CRLF 感知）；改动 evals 用例的 `diff_patterns` 判据或 `evals/run.py` 的 fixture 准备流程前先读。
- `docs/frozen/19_PAGEINDEX_TREE_RETRIEVAL_SPEC_frozen.md` — PI 系列 PageIndex 树检索（已收口冻结，2026-11-25：PI0–PI7 交付，任务表 17/17、验收清单 10/10）：独立 venv 本机 HTTP sidecar `scripts/pageindex/`（`server.py` / `pi_adapter.py` 运行期唯一 `import pageindex` 红线白名单）+ Chat 第五检索模式 `longdoc`（`src/libs/tree_search/` + `tree_search` 配置节，引用落「章节 · 行号」或页码）+ `scripts/pageindex_sync.py` 对账同步（全量模式清理孤儿索引；删除仅移除 `tree_store` 映射、上游 DocStore 保留）；D3 MD 经派生 PDF 建树（D11/D12 证据回映射原 MD）、D7 自建检索循环；门控冒烟 `RAG_PAGEINDEX_INTEGRATION=1`；改动 `scripts/pageindex/`、`src/libs/tree_search/`、`scripts/pageindex_sync.py`、`config/settings.yaml` `tree_search` 节或 Chat longdoc 链路前先读，遗留事项见 `docs/backlog/pageindex-followups_backlog.md`。
- `docs/frozen/20_CROSS_ENCODER_RERANKER_SPEC_frozen.md` — CER 系列本地 Cross-Encoder 精排生效（已收口冻结，2026-11-27：CER1–CER4 交付，任务表 4/4、验收清单 6/6）：`CrossEncoderScorer` 适配层（惰性加载 + loader 注入点）+ 工厂 `_ctor` 默认惰性装配（三段优先级：显式 scorer > 显式 scorer_factory > 默认工厂；直接构造 `CrossEncoderReranker(rc)` 无 scorer 仍原样抛错；加载失败在 `_ensure_scorer` 冒出走 D6 通道①并保留 `pip install -e ".[rerank]"` 指引）；`rerank.extra.device` / `batch_size` 透传；`sentence-transformers` 为可选依赖组 `rerank`（不进主依赖 / CI，已装环境下 langchain_text_splitters 会传递性 import torch）；门控冒烟 `RAG_RERANKER_INTEGRATION=1`；默认模型 `ms-marco-MiniLM-L-6-v2` 英文专用（中文换模型改配置即可）；阈值校准 Out of Scope（DEV_SPEC 9.5 纪律）；改动 `src/libs/reranker/` 或精排装配链路前先读。
- `docs/frozen/21_PDF_SCAN_OCR_FALLBACK_SPEC_frozen.md` — OCR 系列扫描件 PDF 逐页 OCR 兜底（已收口冻结，2026-11-29：OCR0–OCR5 交付，任务表 6/6、验收清单 7/7）：OCR sidecar 进程隔离红线——主 venv 永不 `import paddleocr` / `paddle` / `pypdfium2`，只经 HTTP 调独立进程（`scripts/ocr/`，`.venv-ocr`，默认 `127.0.0.1:8586` + Bearer，红线规则 `no-paddleocr-import` 精确白名单）；`ingestion.ocr.enabled=true` 时显式取代 IR 规格 §2.2 扫描件口径（默认 false 与基线逐字节一致）；`PdfLoader` 逐页空文本判定（D3）/ MarkItDown 交互（D7）/ 降级与严格失败（D2）/ 回填 metadata（D8）/ 降级标记（D9，历史表 `PdfLoader+ocr_fallback`）的权威来源；CER 人工对照印刷正文 2.47% 达标、书法体/手写记已知局限；改动 `src/libs/ocr/`、`PdfLoader` OCR 链路、`scripts/ocr/`、`config/settings.yaml` `ingestion.ocr` 节或摄取链路前先读，遗留见 `docs/backlog/ocr-followups_backlog.md`。
- `docs/frozen/22_MULTI_SIDECAR_MANAGEMENT_SPEC_frozen.md` — MS 系列多 sidecar 托管编排（已收口冻结，2026-11-30：MS0–MS4 交付，任务表 6/6、验收清单 10/10）：`--manage-sidecar` 托管全部已启用 sidecar 的权威来源——`scripts/sidecar_manager.py` `SidecarSpec` 注册表（sirchmunk → pageindex → ocr，顺序即拉起顺序）+ `ensure_managed` / `stop_managed` 通用编排（探活任何 HTTP 响应即存活 → 复用或拉起 → 等健康 → 逆序回收，进程组 `os.killpg` 整组回收防 `exec` 前孤儿）+ `start_api.py` `--sidecars` 子集（解析期严格校验、退出码 2）与 D7 中断安全（SIGTERM 处理器前移、回收期屏蔽重入、`stop_managed` 防 `BaseException` 中断）；回收列表 D8 口径（Sirchmunk 兼容 WS0 传 `None`）；不改 `src/` 与三个 sidecar 的 HTTP 契约；门控冒烟 6/6（含 uvicorn 绑定失败完整回收实证）；改动 `scripts/sidecar_manager.py`、`scripts/start_api.py` 的 sidecar 托管链路或 `--sidecars` 解析前先读。
- `docs/frozen/24_RERANKER_MULTILINGUAL_UPGRADE_SPEC_frozen.md` — RMU 系列 Reranker 中文/多语适配与输入长度治理（已收口冻结，2026-12-03：RMU0–RMU3 交付，任务表 4/4、验收清单 8/8）：默认精排模型切换与 `rerank.extra.max_length` 透传的权威来源——默认 `BAAI/bge-reranker-v2-m3` + `top_m=10` + `max_length=1024`（D1 终裁记录 §1.4；`device` 仅文档建议 mps，不硬编码）；`rerank.extra.*` 的 YAML 写法是 `rerank:` 节顶层未知键（嵌套 `extra:` 子字典会解析成 `{'extra': {...}}` 传不到工厂，勘误见 §3.2 / §5.1）；RMU0 实测数据（tokenizer 分布 / 中英 A/B / CPU 与 MPS 延迟 RSS / `chunk_size` 联动）为后续触及精排参数者的依据；门控冒烟 `RAG_RERANKER_INTEGRATION=1`（含中文 sanity 与经工厂路径 `max_length` 生效断言）；改动 `src/libs/reranker/`、`config/settings.yaml` `rerank` 节或精排参数前先读。

**[docs/MOC.md](docs/MOC.md) 是 docs/ 目录的索引文档（MOC, Map of Content）**：在 docs/ 下增删文档后，必须同步更新 MOC.md 的对应条目；根目录 README 的「开发文档」导航表同步维护。

## 常用命令

```bash
source .venv/bin/activate            # 主项目 venv

# 测试（全量离线，零网络，默认必须全绿）
pytest tests -q                      # 看计数用 pytest tests -o addopts="" -q；当前 3012 passed / 23 skipped / 1 xfailed（干净 clone 未 build frontend/out 时 3009 / 26 / 1；xfail 为 QA N-05 已知缺陷）
pytest tests/unit/test_xxx.py -q     # 单文件
pytest tests/unit/test_xxx.py::test_name   # 单用例
pytest tests/e2e_web -q              # Web UI 假后端启动冒烟（frontend/out 未构建则 skip）

# CI 等价命令（.github/workflows/ci.yml 逐字同源；pytest-socket 禁网只放行 loopback，NO_PROXY 防经本地系统代理绕出）
NO_PROXY='*' pytest tests -q --disable-socket --allow-unix-socket --allow-hosts=127.0.0.1,localhost,::1
python scripts/check_redlines.py     # 红线静态检查（sirchmunk import / llm_fallback / MCP stdout）
python scripts/sync_skills.py        # skill 镜像同步：改 .factory/skills/ 后运行（--check 只校验；drift guard 见 test_skill_mirrors.py）
python evals/run.py --case <id> --repeat 1   # agent evals：真实模型、花 token（全套 5 × 3 由 CI agent-evals.yml 跑，不进 pytest tests）
python scripts/measure_process.py    # 过程度量：离线读 git 历史出基线（--json；--rev 指定统计终点），结果维护在 docs/analysis/process-metrics.md

# 门控的真实集成测试（默认跳过，仅显式开启才触网）
RAG_LLM_INTEGRATION=1 pytest ...
RAG_E2E_INTEGRATION=1 pytest ...
RAG_AGENTIC_INTEGRATION=1 pytest tests/e2e/test_agentic_mcp.py -v   # 需 sidecar 已启动

# CLI
python scripts/ingest.py --path data/documents/ --collection default   # 摄取
python scripts/query.py --query "..." --verbose                        # 查询
python scripts/evaluate.py                                             # 评估
python scripts/start_api.py --serve-ui                                 # Web UI（主界面，127.0.0.1:8600；api.enabled 默认 false，需改配置或加 --force）

# Web UI 前端（Node 22）
(cd frontend && npm ci && npm run build)                               # 构建 frontend/out/，start_api.py --serve-ui 托管
(cd frontend && npm run typecheck && npm run lint && npm test)         # 前端静态检查 + vitest
(cd frontend && npx playwright install chromium && npm run e2e)        # Playwright e2e（opt-in，离线假后端，需先 build）

# MCP Server（stdio）
PYTHONPATH=src python -m mcp_server.server
```

测试的 `pytest.ini_options` 在 `pyproject.toml`（`pythonpath=["src"]`，markers: unit/integration/e2e）。

## 架构（模块化单体，可插拔）

分层依赖自上而下，见 DEV_SPEC 5.1 架构图：

- **`src/mcp_server/`** — MCP 协议层：stdio JSON-RPC server（`server.py`）+ tools（`query_knowledge_hub` / `list_collections` / `get_document_summary`，`agentic_search` 仅 `agentic_search.enabled` 时注册）。Tool 层做参数校验（越权 → `-32602`）、懒初始化、trace 记录。
- **`src/core/`** — 业务核心：`settings.py`（dataclass 配置 + 校验，配置缺失走默认、非法值 fail-fast）、`query_engine/`（查询预处理 → Dense + BM25 双路召回 → RRF 融合 → 可选 Rerank → Response Builder）、`types.py`（Document/Chunk/ChunkRecord 契约）。
- **`src/ingestion/`** — 摄取管线：Loader → Splitter → Transform → Embed → Upsert，含 DocumentManager（跨 4 存储协调删除）与 SHA256 增量跳过。
- **`src/libs/`** — 可插拔抽象层：每类组件一个 `Base*` 抽象 + 工厂函数（`llm/embedding/splitter/loader/vector_store/reranker/agentic_search`），由 `config/settings.yaml` 配置驱动装配。切换后端 = 改配置，不改业务代码。
- **`src/observability/`** — TraceContext（JSON Lines 按日写 `logs/traces/traces-YYYY-MM-DD.jsonl`，`method`/`provider` 字段驱动 Web UI 动态渲染）+ `dashboard/services/`（`src/api/` 共享服务层；服务层禁止直接 import Pipeline/核心组件）。

存储：Chroma（嵌入 `data/db/chroma/`，dense 向量 + chunk 原文 + metadata）、BM25 JSON 索引、图片 SQLite（`data/db/image_index.db`）、摄取历史 SQLite（SHA256 去重）。

## 关键纪律

- **离线确定性测试**：单元/集成测试零网络、零真实模型，外部依赖一律注入 fake（`httpx.MockTransport`、fake LLM/embedding 后端）；真实模型/真实 sidecar 冒烟必须走上述环境变量门控。
- **Sirchmunk sidecar 进程隔离红线**：主 venv 永不 `import sirchmunk`，只经 `src/libs/agentic_search/http_backend.py` HTTP 调用独立进程（默认 `enabled: false`）。设计原因与源码实证见 SIRCHMUNK_INTEGRATION_SPEC 第 4 章。
- **双登记约束**：pipeline 支持的扩展名在 `src/ingestion/pipeline.py` 与 `scripts/ingest.py` 两处登记，由 drift guard 单测锁死，新增格式必须同步。
- **stdout 纪律**：MCP server 的 stdout 只输出合法 JSON-RPC，日志一律走 stderr；e2e 有逐行断言。
- **提交流程（D1）**：`fork`（chanity256）的 `main` 受分支保护：必须经 PR，`python` / `frontend` 两个 CI job 必须通过，管理员同样受限；新工作从 `fork/main` 开 `feat/<series>-<task>` 分支，推送用 SSH（`git@github.com:chanity256/Switchyard.git`，`gh` token 无 `workflow` scope，HTTPS 推不了 workflow 改动），以 merge commit 合入；`origin`（上游）只读不推。CODEOWNERS 只起提示作用（唯一 owner 无法自审，见 SD 规格 §3.1）。
- **skill 单一来源**：共享 skill（auto-builder / docs-governance / qa-tester / resume-writer / skill-creator / project-learner / project-review）只改 `.factory/skills/`，再运行 `python scripts/sync_skills.py` 生成 `.claude/skills/` 与 `.github/skills/` 镜像，手改镜像会被 `test_skill_mirrors.py` 拦下；QA 计划与进度、两个学习 skill 的进度状态（`project-learner/references/LEARNING_PROGRESS.md`、`project-review/review_progress.md`）只在 `.factory/skills/` 保留一份；`review-guidelines` 只在 `.factory/`（`.github/skills/` 独有的 interview-prep / package / setup 不在同步范围）。复杂任务的 plan 放 `.agents/plans/`（格式见其 README）。

- **先读后改守卫**：Droid 会话由项目级 hook `.factory/hooks/read_guard.py` 强制上文「开发文档参考」的读规格纪律：改 `src/` / `scripts/` / `tests/` / `.agents/plans/` 前须已用 Read 工具读过 01_DEV_SPEC（或 auto-builder 的 `references/`），改摄取链路另需 04_INGESTION_ROBUSTNESS_SPEC，改 `QA_TEST_PROGRESS.md` 前须读 `QA_TEST_PLAN.md`；缺读时编辑被拒并列出要读的路径，Grep / cat 不算读过。映射与依据见 `docs/frozen/12_EVALS_READ_DISCIPLINE_SPEC_frozen.md` §3.2。
- **docs/ 自动守卫**：Droid 会话由项目级 hook（`.factory/hooks.json`）在每轮结束时检查 docs/ 改动：结构漂移（坏链、MOC 漏登记，规则见 `tests/unit/test_docs_links.py`）必须修，语义同步按映射表提醒；修复流程见 [docs/MOC.md](docs/MOC.md)「命名与流转规范」。
- **规格与排期**：已收口规格（DEV_SPEC 的 A–I、SIRCHMUNK 的 S 系列、IR 的 IR0–IR7、WC 的 WC0–WC10、LG 的 LG0–LG7、SX 的 SX0–SX5、WP 的 WP0–WP2、WS 的 WS0–WS4、SR 的 SR0–SR6、CMC 的 CMC1–CMC2、ERD 的 ERD0–ERD2、KE 的 KE0–KE3、MR 的 MR0–MR5、RA 的 RA0–RA5）任务表不在其中新增任务；全新功能走 `docs/backlog/` 提案 → 立项后在 `docs/specs/` 建独立规格或经明确指令重开既有规格（格式对齐 SIRCHMUNK/OBSIDIAN 先例，任务编号避免冲突）。
