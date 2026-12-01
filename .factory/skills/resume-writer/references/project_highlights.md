# 项目技术亮点清单（Switchyard）

> 从冻结规格（docs/frozen/ 01–23 共 21 份编号规格）与源码提炼，供简历编写时按需选取。每个亮点附带"简历话术方向"和"可量化角度"。数字口径与 AGENTS.md 同步（最近校准：2026-12）。

---

## 亮点 1：多阶段混合检索架构（Hybrid Search + Cross-Encoder 精排）

**技术要点**：
- 设计并实现"粗排召回 → 精排重排"两段式检索架构
- 粗排阶段并行执行 Dense Retrieval（语义向量，Cosine Similarity）+ Sparse Retrieval（BM25 关键词匹配）
- 通过 RRF（Reciprocal Rank Fusion）算法融合双路结果，平衡查准率与查全率
- 精排支持三种可插拔模式：Cross-Encoder 本地模型 / LLM Rerank / None
- **Cross-Encoder 已真实落地**（CER 系列）：`CrossEncoderScorer` 适配层 + 工厂惰性装配（显式 scorer > 显式 scorer_factory > 默认工厂三段优先级）；`sentence-transformers` 为可选依赖组 `rerank`（不进主依赖 / CI），默认模型 `ms-marco-MiniLM-L-6-v2`（中文场景换模型改配置即可）
- 精排失败或依赖缺失时走统一降级通道回退至融合排名（Graceful Fallback），并保留 `pip install -e ".[rerank]"` 安装指引

**简历话术方向**：
- "设计并实现 Hybrid Search 混合检索引擎：BM25 稀疏检索与 Dense Embedding 稠密检索双路并行召回，经 RRF 融合，再由本地 Cross-Encoder 精排（惰性加载、可选依赖、不阻塞主链路）"
- "设计精排的优雅降级机制：模型加载失败自动回退融合排名并给出安装指引，在不牺牲可用性的前提下提升 Top-K 命中精度"

**可量化角度**：Hit Rate@K、MRR、NDCG、Rerank 前后 Top-1 命中率变化、端到端查询延迟

---

## 亮点 2：全链路可插拔架构（Factory + 配置驱动）

**技术要点**：
- `src/libs/` 下 **11 个组件族**统一抽象接口（Base 类）+ 工厂函数：llm / embedding / splitter / loader / vector_store / reranker / agentic_search / evaluator / mode_router / ocr / tree_search
- 工厂模式 + YAML 配置驱动，实现"改配置不改代码"的组件切换
- LLM Provider 支持四种后端：Azure OpenAI / OpenAI 兼容端点 / Ollama / DeepSeek
- Vision LLM 独立抽象（BaseVisionLLM），支持**任意 OpenAI 兼容视觉端点**（GLM-4V、DashScope 兼容模式、Ollama 路由等），并非绑定 GPT-4o
- 向量数据库接口预留扩展（当前默认 Chroma，可切换 Qdrant/Pinecone）

**简历话术方向**：
- "设计了覆盖 11 个组件族的全链路可插拔架构，基于抽象接口 + 工厂模式 + 配置驱动，实现 LLM / Embedding / 检索后端 / 精排 / 评估等组件的零代码热切换"
- "架构支持 Azure OpenAI、本地 Ollama、任意 OpenAI 兼容端点无缝切换，满足企业合规与成本优化需求"

**可量化角度**：11 个组件族、4 种 LLM Provider、配置切换零代码修改

---

## 亮点 3：智能数据摄取流水线（Ingestion Pipeline + 健壮性 + OCR 兜底）

**技术要点**：
- 自研五阶段流水线：Load → Split → Transform → Embed → Upsert
- PDF 解析采用 MarkItDown 转 canonical Markdown，保留文档结构；LangChain RecursiveCharacterTextSplitter 语义感知切分
- Transform 阶段三个 LLM 增强步骤：ChunkRefiner（智能重组去噪）、MetadataEnricher（自动 Title/Summary/Tags）、ImageCaptioner（Vision LLM 图片描述）
- SHA256 文件哈希 + 内容哈希实现增量摄取与幂等 Upsert
- **扫描件 PDF 逐页 OCR 兜底**（OCR 系列）：PaddleOCR 独立进程（独立 venv，默认 `127.0.0.1:8586` + Bearer 鉴权），主 venv 永不 `import paddleocr` / `paddle` / `pypdfium2`（红线规则 `no-paddleocr-import` 白名单锁定）；逐页空文本判定触发 OCR，支持降级与严格失败双模式，OCR 结果回填 metadata，摄取历史记录 `PdfLoader+ocr_fallback` 降级标记
- 摄取健壮性收口（IR 系列）：双登记约束由 drift guard 单测锁死、Markdown 摄取、上传目录支持、同名上传 409 冲突保护

**简历话术方向**：
- "设计并实现五阶段智能数据摄取流水线，整合文档解析、语义切分、LLM 增强（智能重组/元数据注入/图片描述）、双路向量化与幂等存储"
- "为扫描件 PDF 增加逐页 OCR 兜底：PaddleOCR 跑在完全隔离的独立进程（独立 venv + Bearer 鉴权），主进程零 import，红线脚本静态锁定依赖边界，兼顾降级容错与严格失败两种语义"

**可量化角度**：处理文档数、生成 Chunk 数、增量摄取跳过率、OCR 兜底页数、端到端摄取耗时

---

## 亮点 4：MCP 协议集成（Model Context Protocol）

**技术要点**：
- 遵循 MCP 标准（JSON-RPC 2.0 + Stdio Transport）实现知识检索 Server
- 暴露 **4 个标准 Tool**：query_knowledge_hub / list_collections / get_document_summary / **agentic_search**（仅在 `agentic_search.enabled=true` 时门控注册）
- agentic_search 工具支持可选 `collection` 参数实现按集合检索隔离（AC 系列）；越权参数校验返回 `-32602`
- 支持 GitHub Copilot、Claude Desktop 等主流 MCP Client 即插即用
- 返回格式支持 TextContent + ImageContent 多模态内容，含结构化 Citation 引用
- Stdio Transport 零配置、零网络依赖，天然适合私有知识库场景
- **stdout 纪律**：stdout 只输出合法 JSON-RPC、日志一律走 stderr，e2e 逐行断言

**简历话术方向**：
- "基于 MCP（Model Context Protocol）标准实现知识检索 Server，支持 GitHub Copilot / Claude Desktop 等 AI Agent 直接调用私有知识库，含门控注册的 Agentic 检索工具与按 collection 隔离"
- "实现引用透明的结构化响应（Citation），支持文本 + 图像多模态返回，增强 AI 输出的可信度"

**可量化角度**：4 个 MCP Tool、支持 N 种 MCP Client、工具调用成功率、端到端响应延迟

---

## 亮点 5：多模态图像处理（Image-to-Text）

**技术要点**：
- 采用 Image-to-Text 策略，复用纯文本 RAG 链路实现多模态检索
- Loader 阶段自动提取 PDF 图片并插入占位符标记
- Transform 阶段调用 Vision LLM（任意 OpenAI 兼容视觉端点，如 GLM-4V）生成结构化图片描述（Caption）
- 描述文本注入 Chunk 正文，被 Embedding 覆盖后可通过自然语言检索图片
- 检索命中后动态读取原始图片、编码 Base64 返回 MCP Client

**简历话术方向**：
- "设计 Image-to-Text 多模态处理方案，利用 Vision LLM 将文档图片转化为语义描述并嵌入检索链路，实现'搜文出图'能力"
- "无需引入 CLIP 等多模态向量库，复用纯文本 RAG 架构即可支持图像检索，降低架构复杂度"

**可量化角度**：处理图片数、图片描述平均长度、图片相关查询命中率

---

## 亮点 6：全链路可观测性与 Web UI 管理平台（7 页，Chat 为主界面）

**技术要点**：
- 设计双链路追踪体系：Ingestion Trace + Query Trace
- TraceContext 显式调用模式，低侵入记录各阶段耗时、候选数量、分数分布；JSON Lines **按日落盘** `logs/traces/`（LG 系列），应用日志 `logs/app/`，支持保留期清理
- **Web UI 为项目主界面**（FastAPI + Next 静态导出，Streamlit 已退役，SR 系列），共 **7 页**：系统总览、数据浏览器、Ingestion 管理、Ingestion 追踪、Query 追踪、评估面板、**Chat 对话与 Playground**
- **Chat 多轮对话 + 真流式**（WC 系列）：多轮会话持久化、RAG 有据回答、流式输出、引用来源面板与检索日志面板
- 检索模式选择器：auto / Hybrid / Agentic (fast) / Agentic (deep) / longdoc 五种模式，按模式着色（WCAG AA 对比度，CMC 系列）
- Dashboard 基于 Trace 中 method/provider 字段动态渲染，更换组件后自动适配；追踪列表服务端 offset 翻页（WP 系列）

**简历话术方向**：
- "构建全链路白盒化追踪体系（Ingestion + Query 双链路、按日落盘），每次检索过程透明可回溯，支持精准定位坏 Case"
- "实现 Web UI 全生命周期管理平台（7 页）：多轮对话式问答（真流式）、数据浏览、摄取管理、追踪分析、评估面板，Trace 驱动动态渲染，更换组件零适配成本"

**可量化角度**：追踪覆盖阶段数、Dashboard 页面数（7）、检索模式数（5）、问题定位效率提升

---

## 亮点 7：自动化评估体系

**技术要点**：
- 可插拔评估框架：Ragas（Faithfulness/Answer Relevancy/Context Precision）+ 自定义指标（Hit Rate/MRR）
- CompositeEvaluator 支持多评估器并行执行与结果汇总（composite / custom / ragas 三后端路由）
- EvalRunner 基于 Golden Test Set 进行回归评估；评估历史持久化，评估面板内联 SVG 趋势图展示指标趋势（WP 系列）
- 评估服务层与业务核心解耦（dashboard/services 禁止直接 import Pipeline）

**简历话术方向**：
- "建立基于 Ragas + 自定义指标的自动化评估闭环，拒绝'凭感觉调优'，每次策略调整都有量化分数支撑"
- "集成 Golden Test Set 回归测试，确保检索质量基线稳定（Hit Rate@K ≥ 90%, MRR ≥ 0.8）"

**可量化角度**：评估指标数、测试集规模、Hit Rate/MRR/Faithfulness 具体数值

---

## 亮点 8：文档生命周期管理（DocumentManager）

**技术要点**：
- DocumentManager 独立于 Pipeline，负责跨存储的协调操作
- 支持文档列表、详情查看、协调删除：Chroma + BM25 + ImageStorage + FileIntegrity 四路同步，**并联动清理上传源文件**（`source_file_removed` 事件只增不改，AR 系列）与摄取历史记录
- Pipeline 支持 on_progress 回调，Web UI 实时展示各阶段进度条
- 幂等 Upsert 设计：chunk_id = hash(source_path + section_path + content_hash)

**简历话术方向**：
- "实现跨存储协调的文档生命周期管理，删除操作五路同步（向量库/倒排索引/图片库/完整性记录/上传源文件），以只增不改的事件语义保障审计可追溯"

**可量化角度**：管理文档数、跨存储操作成功率、删除操作耗时

---

## 亮点 9：工程化实践

**技术要点**：
- TDD 开发：**3000+ 自动化测试全绿**（当前 3012 passed / 23 skipped / 1 xfailed；干净 clone 3009/26/1），分层测试金字塔 Unit → Integration → E2E，另有 Playwright 前端 e2e
- **21 份编号冻结规格**驱动开发（01–23）：DEV_SPEC 主规格 9 个开发阶段 68 个子任务之外，持续交付 IR/WC/LG/SX/WP/WS/SR/CMC/ERD/KE/MR/RA/AC/PI/CER/OCR/MS/RN 等专题规格系列
- SQLite Local-First 持久化（ingestion_history / image_index / BM25 索引 / tasks_db / session_db），零外部数据库依赖
- 配置驱动的零代码组件切换；Prompt 模板外置（config/prompts/，覆盖检索、重排、图像描述、Chat 改写/作答/相关性）
- 离线确定性测试纪律：单元/集成测试零网络、零真实模型，外部依赖一律注入 fake；真实模型/sidecar 冒烟走环境变量门控（RAG_LLM_INTEGRATION 等）

**简历话术方向**：
- "遵循 TDD 开发范式，累计编写 3000+ 自动化测试用例，覆盖单元/集成/E2E 三层，并坚持离线确定性测试（零网络、零真实模型、依赖全 fake 注入）"
- "采用 SQLite Local-First 持久化方案，零外部数据库依赖，pip install 即可运行"

**可量化角度**：测试用例数（3000+）、冻结规格数（21）、开发阶段数、子任务完成率

---

## 亮点 10：Agentic Search（Sirchmunk sidecar 进程隔离集成）

**技术要点**：
- 集成 Sirchmunk 迭代式 Agentic 检索引擎作为独立检索路径，支持 Agentic (fast) / Agentic (deep) 两档强度，经 Chat 与 MCP 工具双入口调用
- **进程隔离红线**：主 venv 永不 `import sirchmunk`，只经 HTTP 调用独立 sidecar 进程；`check_redlines.py` 静态检查 + 精确白名单锁死依赖边界（设计原因与源码实证见 SIRCHMUNK_INTEGRATION_SPEC 第 4 章）
- **检索范围定界**（AC / AR 系列）：collection → 摄取历史 v2 success 记录推导定界 paths，逐条 PathGuard 校验且 fail-closed；默认 allowed_roots 覆盖上传目录，入口预建本地根目录
- SSE 流式进度（SX 系列）：sidecar 日志帧转换为 search_log 帧透传至 Web UI Playground Deep 模式（默认门控关闭，规避上游线程泄漏）
- **知识演化实验裁决**（KE 系列）：成对实验证明演化未带来改写复用收益，演化与复用默认保持关闭——用数据否决特性而非堆功能

**简历话术方向**：
- "集成迭代式 Agentic 检索引擎作为独立检索路径，以进程隔离 sidecar 形式接入：主进程零 import、HTTP + SSE 流式交互、PathGuard fail-closed 定界检索范围，支持 Web UI 与 MCP 两种入口"
- "以成对实验量化评估知识演化/改写复用特性，用数据否决无收益功能并默认关闭，体现特性裁决的工程判断力"

**可量化角度**：sidecar 数、迭代检索轮次、PathGuard 校验覆盖、SSE 帧转换链路

---

## 亮点 11：Skill 驱动全流程 + AI-Native SDLC（AI Agent 自动化工程体系）

**技术要点**：
- **冻结规格驱动开发**：21 份冻结规格定义架构、模块契约、验收标准与测试方案，AI Agent 依规格实现；`read_guard` 先读后改守卫强制"读规格才能改代码"纪律（Grep/cat 不算读过）
- **8 个项目级 Agent Skill** 覆盖完整开发生命周期：auto-builder（读规格自动实现 + 最多 3 轮自动修复）、qa-tester（按 QA 计划执行全类型测试并自动修复）、docs-governance（文档分层治理）、skill-creator、project-learner、project-review、resume-writer、review-guidelines（代码评审准则）
- **skill 单一来源 + 镜像同步**：`.factory/skills/` 为唯一来源，`sync_skills.py` 生成 `.claude/` / `.github/` 镜像，drift guard 单测拦截手改镜像
- **CI 确定性门**（D1）：禁网 pytest（pytest-socket + NO_PROXY 白名单 loopback）、`check_redlines.py` 静态红线检查（sidecar import / llm_fallback / MCP stdout）、CODEOWNERS、分支保护（PR + 双 CI job 必过，管理员同受限）
- **Agent evals**（SD3.5/3.6 + ERD/EJR）：5 条真实模型用例 × 3 次运行 3 取 2，判据①–⑥（含 diff_patterns 状态列锚定等防误判设计）；`baseline.json` 门禁保证已通过用例不得变失败；CI 按用例并行触发付费 evals
- **行为守卫 hook**：`test_guard.py` 在自动修复阶段保护既有测试文件不被 AI 篡改（新建测试放行）
- **docs 分层治理**：specs / frozen / backlog / analysis / reference 五层文档生命周期 + MOC 索引 + 坏链/漏登记自动守卫单测
- **定时闭环与度量**：周度 automation（followups 扫描起草 + QA 离线回归）；`measure_process.py` 过程度量基线化

**简历话术方向**：
- "设计 AI-Native SDLC 工程体系：冻结规格驱动 + 8 个 Agent Skill + CI 确定性门（禁网测试/静态红线/分支保护），实现 Spec → 实现 → 测试 → 自动修复 → PR 的全流程闭环，人类仅做审查与决策"
- "为 AI Agent 的产出建立可度量的质量体系：真实模型 evals 判据化（5 用例 × 3 取 2 + baseline 门禁防回退）、行为守卫 hook（先读后改、测试文件保护），把'AI 写的代码是否合格'变成可回归验证的问题"
- "以 21 份冻结规格 + 分层文档治理 + 过程度量建立可持续演进的项目骨架，累计交付 21 份规格系列、3000+ 测试用例"

**可量化角度**：Skill 数量（8）、冻结规格数（21）、测试数（3000+）、evals 用例与通过率门、自动修复轮次（最多 3 轮）、开发周期（约 2 个月业余时间）

---

## 亮点 12：检索模式路由器（Mode Router）

**技术要点**：
- Chat 新增 `auto` 检索模式：进程外决策模型（首期 Cloudflare Clef）经 System One API 在可用检索模式（Hybrid / Agentic fast / Agentic deep）中定档
- 决策失败确定性回退 `fallback_retrieval`，保障可用性
- `mode_router.enabled: false` 默认**零加载**，不影响主链路；红线：主 venv 不加载决策模型，只经 HTTP 调用
- 模式选择器按模式着色（light/dark 双主题 WCAG AA 对比度，CMC 系列）
- 独立评测脚本 `eval_mode_router.py` 支持定档质量评测

**简历话术方向**：
- "实现检索模式自动路由：轻量决策模型按查询特征在 Hybrid / Agentic fast / Agentic deep 三档中智能定档，失败确定性回退，默认零加载不侵入主链路"

**可量化角度**：定档准确率、回退率、决策延迟

---

## 亮点 13：长文档树检索（PageIndex / longdoc 模式）

**技术要点**：
- 第五检索模式 `longdoc`：独立 venv HTTP sidecar（`scripts/pageindex/`），运行期唯一 `import pageindex` 红线白名单
- 树检索自建检索循环；**引用落"章节 · 行号"或页码粒度**，可精确溯源
- Markdown 经派生 PDF 建树（D3），证据回映射原 Markdown；对账同步脚本 `pageindex_sync.py`（全量模式清理孤儿索引；删除仅移除 tree_store 映射、上游 DocStore 保留）
- 门控冒烟 `RAG_PAGEINDEX_INTEGRATION=1`

**简历话术方向**：
- "为超长文档（报告/手册/合同）实现树状结构检索：独立 sidecar 建树 + 自建检索循环，引用精确到章节·行号/页码，与摄取管线对账同步防孤儿索引"

**可量化角度**：建树文档页数、章节级检索命中率、引用粒度

---

## 亮点 14：多 sidecar 进程隔离与托管编排（MS 系列）

**技术要点**：
- 三个独立 sidecar（sirchmunk → pageindex → ocr，顺序即拉起顺序）统一托管：`sidecar_manager.py` `SidecarSpec` 注册表 + `ensure_managed` / `stop_managed` 通用编排
- 编排语义：探活（任何 HTTP 响应即存活）→ 复用或拉起 → 等健康 → **逆序回收**；进程组 `os.killpg` 整组回收防 `exec` 前孤儿
- `start_api.py --manage-sidecar` 一键托管全部已启用 sidecar；`--sidecars` 子集解析期严格校验（非法值退出码 2）
- **中断安全**：SIGTERM 处理器前移、回收期屏蔽重入、`stop_managed` 防 `BaseException` 中断；门控冒烟含 uvicorn 绑定失败时完整回收的实证

**简历话术方向**：
- "设计多 sidecar 托管编排：统一注册表 + 探活/复用/健康等待/逆序回收的通用编排，进程组级回收防孤儿进程，SIGTERM 中断安全，单命令拉起整套依赖服务"

**可量化角度**：sidecar 数（3）、拉起/回收顺序管理、异常场景回收成功率（冒烟实证）

---

## 使用提示

- 亮点 11（AI-Native SDLC）与亮点 14（进程隔离红线）是全岗位通用的差异化加分项；用户勾选对应技术侧重时必须纳入 bullet points。
- 亮点 10 已从"扩展性叙事"升级为真实实现（Sirchmunk 集成 + collection 定界），面向 Agent 方向岗位优先使用。
