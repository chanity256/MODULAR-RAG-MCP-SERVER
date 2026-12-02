# 项目技术亮点清单（Switchyard）

> 更新口径：2026-12-02。依据当前源码、配置与 `docs/frozen/` 已收口规格整理，供简历编写时按岗位选取。
> 每个亮点包含技术要点、简历话术方向、可量化角度与证据路径；原亮点 1–11 的编号保持不变，新增能力从亮点 12 开始。

---

## 使用原则

1. **只写已交付能力**：`docs/backlog/`、在途规格中的未交付任务、未来扩展和接口预留，不得写成已经实现。
2. **区分事实与测量**：架构能力可以直接描述；性能、准确率和效率数字必须来自可复现测试，并注明数据集、模型、硬件与测试时间。
3. **不使用占位数字**：删除“提升 XX%”“效率提升数倍”等话术。没有实测结果时，写清技术机制和评估方法，不编造收益。
4. **保留系统边界**：默认关闭、条件注册、已知缺陷和小样本结果必须如实表达，避免把局部实验结论外推为通用能力。
5. **简历按需取舍**：一份项目经历通常选 4–6 条，不需要堆砌全部亮点。优先写“解决了什么问题 → 采用什么方案 → 如何保证可靠性 → 有什么证据”。

## 岗位速选

| 岗位方向 | 建议优先亮点 |
|---|---|
| RAG / 检索工程师 | 1 混合检索 → 12 PageIndex → 3 摄取 → 7 评估 → 13 OCR |
| Agent Engineer | 10 Agentic + Auto Router → 4 MCP → 6 Chat → 14 Sidecar → 11 AI 研发治理 |
| Backend / 架构 | 2 可插拔架构 → 8 文档生命周期 → 14 Sidecar → 9 工程化 → 15 项目根锚定 |
| LLM Application / 全栈 AI | 6 Chat + Web UI → 1 混合检索 → 10 Agentic → 7 评估 → 11 AI 研发治理 |
| AI 工程化 / 平台方向 | 11 AI 研发治理 → 9 离线 CI → 14 Sidecar → 7 评估 → 2 可插拔架构 |

---

## 亮点 1：多路混合检索与可插拔精排（Hybrid Search + RRF + Rerank）

**技术要点**：
- 设计“粗排召回 → 可选精排”的两段式检索架构，粗排依次执行 Dense Retrieval（语义向量、Cosine Similarity）与 Sparse Retrieval（BM25 关键词匹配）。
- 使用 RRF（Reciprocal Rank Fusion）融合多路排名，降低单一检索方式对语义漂移或关键词失配的敏感性。
- Hybrid 可注入 Agentic 第三路，支持 `tool_only` / `fallback` / `always` 触发策略、N 路 RRF 与失败降级。
- 精排支持 None、LLM Rerank、本地 Cross-Encoder 三种配置；精排失败时回退融合排名。
- 本地 Cross-Encoder 支持惰性加载、scorer 注入、`device` / `batch_size` 透传与可选依赖安装，避免主依赖和 CI 被 torch 生态绑定。

**简历话术方向**：
- “设计 Dense + BM25 双路召回与 RRF 融合架构，并可接入 Agentic 第三路，实现多路证据统一排序与失败降级。”
- “修复本地 Cross-Encoder 配置空转的装配断点，通过惰性加载、可选依赖和失败回退，让精排能力可配置、可测试、可运维。”

**可量化角度**：`hit_at_k@K`、MRR、Rerank 前后 Top-1 命中率、冷/热模型延迟、第三路触发率、精排降级率。

**边界提醒**：双路召回与编码当前是顺序执行，不写“并行”；当前未实现 NDCG 指标；没有对照实验时不写“Top-K 提升 XX%”。

**证据**：`src/core/query_engine/hybrid_search.py`、`src/libs/reranker/`、`docs/frozen/20_CROSS_ENCODER_RERANKER_SPEC_frozen.md`。

---

## 亮点 2：全链路可插拔架构（Factory + 配置驱动）

**技术要点**：
- 为 LLM、Embedding、Splitter、VectorStore、Reranker、Evaluator 等核心组件定义统一抽象接口，通过工厂模式和 YAML 配置完成装配。
- LLM 支持 Azure OpenAI、OpenAI、Ollama、DeepSeek 四类 Provider；Embedding 支持 OpenAI、Azure、Ollama 三类后端。
- Reranker 支持 None、LLM、Cross-Encoder；Vision LLM 采用独立抽象，避免与文本模型接口耦合。
- 在基础组件之外，扩展出 Agentic Search、Mode Router、Tree Search、OCR 等可配置能力域。
- 配置缺失走默认值、非法值 fail-fast，兼顾开箱即用与启动期错误暴露。

**简历话术方向**：
- “设计抽象接口 + 工厂模式 + YAML 配置驱动的组件装配体系，使 Provider 切换无需修改业务流程，并统一处理默认配置与非法配置。”
- “将检索、精排、Agentic、树检索和 OCR 解耦为独立能力域，降低新增后端对核心链路的侵入。”

**可量化角度**：4 类 LLM Provider、3 类 Embedding 后端、3 种精排模式；新增 Provider 所需改动文件数与业务代码零改动验证。

**边界提醒**：当前 VectorStore 实现为 Chroma，Splitter 实现为 recursive；Qdrant/Pinecone 等只能称扩展点。写“配置驱动装配”，不写“热切换”或“已支持多向量数据库”。

**证据**：`src/libs/`、`src/core/settings.py`、`config/settings.yaml`。

---

## 亮点 3：健壮的数据摄取与版本管理（Ingestion Pipeline）

**技术要点**：
- 实现 Load → Split → Transform → Embed → Store 五阶段流水线，覆盖 PDF、Office/HTML、Markdown 等格式。
- PDF 使用专用 PdfLoader；文本切分采用 RecursiveCharacterTextSplitter。Transform 提供 ChunkRefiner、MetadataEnricher、ImageCaptioner 三类可选增强及降级路径。
- 通过 SHA256 文件哈希、内容哈希与幂等写入支持增量摄取；chunk ID 使用 `{doc_id}_{index:04d}_{content_hash[:8]}`，保证定位稳定且可复现。
- Dense Embedding 与 BM25 编码依次执行，分别写入向量索引和 JSON 关键词索引。
- 摄取历史 v2 支持版本策略、source filters、失败重试、版本替换与跨存储回滚；CLI 提供 `--sync` / `--prune` / `--dry-run` / `--retry-failed` 等运维能力。

**简历话术方向**：
- “构建覆盖多格式解析、切分、可选 LLM 增强、双索引编码和存储的五阶段摄取管线，以哈希幂等、版本替换和失败回滚支撑重复运维。”
- “将摄取从一次性导入脚本升级为可同步、可清理、可重试、可回滚的数据生命周期流程。”

**可量化角度**：文档与 Chunk 数、增量跳过率、重试成功率、版本替换数、回滚次数、各阶段耗时与失败分布。

**边界提醒**：不写“双路并行编码”“真正的语义切分”或未经测量的“API 成本降低 XX%”；三个 LLM 增强均不能描述为始终启用。

**证据**：`src/ingestion/pipeline.py`、`src/ingestion/chunking/document_chunker.py`、`scripts/ingest.py`、`docs/frozen/04_INGESTION_ROBUSTNESS_SPEC_frozen.md`。

---

## 亮点 4：MCP 协议集成（Model Context Protocol）

**技术要点**：
- 遵循 MCP 标准，基于 JSON-RPC 2.0 + Stdio Transport 实现知识检索 Server。
- 提供 `query_knowledge_hub`、`list_collections`、`get_document_summary` 三个基础 Tool；`agentic_search.enabled=true` 时条件注册第四个 `agentic_search` Tool。
- 返回 TextContent、ImageContent 与结构化 Citation，支持 AI Client 获取可追溯的文本和关联原图。
- Tool 层负责参数校验、懒初始化、Trace 与错误映射；越权参数返回 `-32602`，Agentic 失败通过 `isError` 明确传递。
- stdout 只输出合法 JSON-RPC，日志统一走 stderr，避免协议帧被污染。

**简历话术方向**：
- “实现标准 MCP Stdio Server，将混合检索、collection 管理和 Agentic 检索封装为可调用工具，并提供 Citation 与多模态响应。”
- “通过严格 stdout 纪律、参数校验和结构化错误映射，保证长运行 MCP 会话的协议稳定性。”

**可量化角度**：3 个基础 Tool + 1 个条件注册 Tool、协议测试覆盖场景、工具调用成功率、错误分类与端到端延迟。

**边界提醒**：stdio 本身无网络依赖，不代表 LLM 或检索端到端离线；未经实际联调不写特定 Copilot/Claude Desktop 客户端“已验证即插即用”。

**证据**：`src/mcp_server/server.py`、`docs/frozen/01_DEV_SPEC_frozen.md`、`docs/frozen/18_AGENTIC_COLLECTION_ISOLATION_SPEC_frozen.md`。

---

## 亮点 5：PDF 图像抽取、可选 Caption 与关联原图返回

**技术要点**：
- Loader 从 PDF 抽取图片，在文本中保留 `[IMAGE: {id}]` 占位符，并维护图片与文档、Chunk 的关联。
- 可选 Vision LLM 生成结构化 Caption，写入 `metadata["image_captions"]`，用于展示和补充上下文。
- 文本检索命中后，可动态读取关联原图并编码为 Base64，通过 MCP ImageContent 返回。
- 复用文本 RAG 主链路，不引入 CLIP 等独立多模态向量系统，控制架构复杂度。

**简历话术方向**：
- “设计 PDF 图片抽取、占位符关联和 Base64 原图返回链路，让文本检索结果能够携带可追溯的视觉证据。”
- “将 Vision Caption 设计为可选元数据增强，在控制调用成本的同时保留多模态扩展能力。”

**可量化角度**：抽取图片数、图片关联成功率、Caption 覆盖率、带图查询返回率、原图读取失败率。

**边界提醒**：Caption 当前不注入 Chunk 正文，也不进入 Dense Embedding 输入，因此不能宣称“Caption 已被向量化”或“可通过 Caption 自然语言搜图”。不要写死 GPT-4o。

**证据**：`src/ingestion/transform/image_captioner.py`、`src/ingestion/embedding/dense_encoder.py`、`src/mcp_server/`。

---

## 亮点 6：多轮流式 Chat、Web UI 与全链路可观测性

**技术要点**：
- 基于 FastAPI + Next 构建 8 页 Web UI：Chat、Overview、Data Browser、Ingestion Manager、Ingestion Traces、Query Traces、Evaluation、Playground；Streamlit 页面层已退役。
- Chat 支持 WebSocket 多轮会话、查询改写、Token 真流式、取消与错误分类；引用编号与上下文同源同序，空检索时短路，取消时保留部分结果。
- 会话历史采用轮数与 Token 双预算，支持 Hybrid、Agentic Fast/Deep、Auto、Longdoc 等检索模式。
- 建立 Ingestion + Query 双链路 Trace，记录阶段耗时、候选数量、分数、`method` / `provider` 及 Agentic、Mode Routing、Tree Search 等扩展阶段。
- Trace 与应用日志分目录按日切分为 JSON Lines，默认保留 30 天；测试通过 `RAG_LOG_ROOT` 隔离日志。

**简历话术方向**：
- “构建多轮 WebSocket Chat，打通查询改写、流式生成、同源引用、取消与错误分类，并支持五种检索模式选择。”
- “建立覆盖摄取和查询的白盒 Trace 体系，以结构化日志驱动 Web UI 动态展示，支持定位坏 Case 和对比组件行为。”

**可量化角度**：8 个 Web UI 页面、历史最多 10 轮与 32K Token 预算、首 Token 延迟、取消率、引用覆盖率、Trace 阶段数与问题定位耗时。

**边界提醒**：不要继续写 Streamlit Dashboard；Query Trace 是动态阶段模型，不固定宣称只有 5 阶段。Deep 进度流默认关闭时，不描述为所有模式默认开启。

**证据**：`src/core/chat/`、`src/api/routes/chat.py`、`frontend/`、`docs/frozen/06_WEBUI_CHAT_SPEC_frozen.md`、`docs/frozen/07_LOGGING_SPEC_frozen.md`。

---

## 亮点 7：RAG 自动化评估与回归闭环

**技术要点**：
- 集成 Ragas 的 Faithfulness、Answer Relevancy、Context Precision，并实现 `hit_rate`、`mrr`、`hit_at_k` 自定义检索指标。
- CompositeEvaluator 支持多评估器并行执行、结果汇总和单评估器异常隔离。
- EvalRunner 基于 Golden Test Set 执行回归评估，持久化评估历史，并在 Web UI 展示指标与趋势。
- 当前 H5 验收口径为 `hit_at_k@5 >= 0.8`、`mrr >= 0.5`，用于项目回归门，不等同于通用生产质量承诺。

**简历话术方向**：
- “建立 Ragas + 自定义检索指标的自动化评估闭环，将检索策略调整转化为可回归、可对比、可追踪的量化实验。”
- “通过评估器异常隔离和历史趋势持久化，避免单指标失败阻塞整批评估，并支持策略演进复盘。”

**可量化角度**：各指标分数、Golden Set 规模、回归通过率、指标波动、评估耗时与失败隔离次数。

**边界提醒**：现有 Golden Test Set 仅 5 条；历史满分结果必须带样本口径，不能外推为普遍准确率。NDCG 不属于当前已实现指标，Agent Evals 与 RAG 质量评估分开描述。

**证据**：`src/core/evaluation/`、`src/libs/evaluator/`、`tests/fixtures/golden_test_set.json`、`docs/frozen/01_DEV_SPEC_frozen.md`。

---

## 亮点 8：跨存储文档生命周期管理（DocumentManager）

**技术要点**：
- DocumentManager 独立于 Pipeline，协调 Chroma、BM25、ImageStorage、FileIntegrity 四类存储的列表、详情与删除操作。
- 采用固定删除顺序和幂等设计；共享 `doc_hash` 时跳过部分物理删除，避免破坏其他文档仍在复用的数据。
- 与摄取版本替换、失败回滚和上传源文件联动删除结合，覆盖文档从导入到退役的完整生命周期。
- Pipeline 提供进度回调，Web UI 展示摄取进度和文档状态。

**简历话术方向**：
- “实现跨向量、关键词、图片和完整性记录的文档生命周期协调层，通过固定顺序、共享哈希保护和失败回滚降低多存储操作风险。”
- “将文档删除与上传源文件、版本替换和摄取历史联动，避免管理操作只清理单一索引。”

**可量化角度**：管理文档数、删除成功率、回滚次数、共享哈希保护次数、跨存储删除耗时与残留记录数。

**边界提醒**：写“协调删除与尽力而为一致性”，不写绝对“保障强一致性”；N-05 跨 collection 同内容覆盖仍是 strict xfail 锁定的已知遗留。

**证据**：`src/ingestion/document_manager.py`、`src/api/routes/ingestion.py`、`docs/frozen/04_INGESTION_ROBUSTNESS_SPEC_frozen.md`。

---

## 亮点 9：离线确定性测试与工程化质量门

**技术要点**：
- 建立 Unit → Integration → E2E 分层测试体系，默认测试零网络、零真实模型，外部服务通过 fake 或 `httpx.MockTransport` 注入。
- CI 包含 Python 与 Frontend 双 Job，执行禁网 pytest、红线静态检查、前端 typecheck/lint/vitest 等确定性校验。
- 通过 pytest-socket、loopback 白名单和 `NO_PROXY` 防止测试意外触网；真实模型与 Sidecar 冒烟均由显式环境变量门控。
- 静态红线守护 Sirchmunk/Paddle 进程隔离、MCP stdout 等关键约束；主分支通过 PR、必需 CI 与分支保护合入。
- 本地持久化采用 Chroma、BM25 JSON、摄取历史 SQLite、图片 SQLite 等嵌入式方案；Prompt 模板外置，支持独立迭代。

**简历话术方向**：
- “构建默认离线、外部依赖可注入的测试金字塔，并将禁网测试、架构红线和前端检查固化为 PR 必过质量门。”
- “将真实模型与 Sidecar 测试显式门控，兼顾日常 CI 的确定性和关键链路的真实集成验证。”

**可量化角度**：当次测试通过/跳过/xfail 数、CI 耗时、禁网拦截数、红线规则数、前端测试数与真实门控冒烟通过率。

**边界提醒**：测试总数必须引用当次 `pytest tests -o addopts="" -q` 等真实输出，不继续沿用“1198+/1200+、30 E2E”等历史数字；BM25 不是 SQLite。

**证据**：`tests/`、`.github/workflows/ci.yml`、`scripts/check_redlines.py`、`pyproject.toml`。

---

## 亮点 10：Agentic 检索、Collection 隔离与 Auto 模式路由

**技术要点**：
- 将上游 Sirchmunk Agentic 检索接入 MCP 独立 Tool、Chat/Playground、Hybrid 第三路三类入口，提供 FAST / DEEP 两档。
- 主进程仅通过 HTTP 调用独立 Sidecar，不直接导入 Sirchmunk；上传目录纳入允许根目录，并保留 PathGuard fail-closed 契约。
- KE 系列成对实验表明知识演化未带来改写复用收益，演化与复用默认保持关闭；该负结果只用于描述实验裁决，不包装为性能收益。
- Collection 定界从摄取历史 v2 success 记录推导 paths，经项目根解析、realpath 去重和逐条 PathGuard 校验；空集合返回零证据，避免越权扩大检索范围。
- Auto Router 在查询改写后调用进程外 Clef 决策模型，在 Hybrid、Agentic Fast、Agentic Deep 中定档；候选集受 `allow_deep` 约束。
- 非法输出、低置信、超时和模型不可达均回退到配置模式，Trace 记录决策结果与原因；主进程不加载路由模型。

**简历话术方向**：
- “构建 Agentic 检索三入口与 Collection 级路径定界，将摄取历史转化为可校验的访问白名单，并对空集合和坏记录执行 fail-closed。”
- “实现进程外 Auto Mode Router，把模式选择拆成可观测、可降级阶段，在模型异常时保持检索链路可用。”
- “通过成对实验评估知识演化与改写复用，在未发现收益时保持默认关闭，用数据约束功能扩张。”

**可量化角度**：3 类入口、2 种 Agentic 深度、路由命中率与回退率、路由决策延迟、越权拦截数、scoped-empty 次数、第三路触发率。

**历史实测参考**：MR 规格记录 zh-v2 留出集命中率 93.3%，真实门控冒烟决策耗时 269–1316 ms；仅适用于对应小样本、模型和环境，复用前需注明口径。

**边界提醒**：ReAct/CoT 属于上游 Sirchmunk 能力，不包装为自研算法；Deep 进度流默认关闭，不能声称所有流式能力默认开放。

**证据**：`src/libs/agentic_search/`、`src/libs/mode_router/`、`src/core/chat/`、`docs/frozen/15_MODE_ROUTER_SPEC_frozen.md`、`docs/frozen/18_AGENTIC_COLLECTION_ISOLATION_SPEC_frozen.md`。

---

## 亮点 11：Spec 驱动的 AI 研发流程治理

**技术要点**：
- 采用“冻结规格 → 任务拆解 → AI 实现 → 离线测试 → 修复 → PR 评审”的开发流程，关键架构决策和验收标准可追溯，人类保留终裁与审查职责。
- 共享 Skill 以 `.factory/skills/` 为单一来源，通过脚本生成 `.claude/`、`.github/` 镜像，并以漂移测试防止镜像被手工改坏；当前同步范围为 7 个共享 Skill。
- auto-builder、qa-tester 等 Skill 将实现、测试、修复和 QA 对照流程结构化，复杂任务保留 per-task plan 与修复轮次记录。
- Agent Evals 使用 5 条用例、每例 3 次、3 取 2 的真实模型实验，结合通过率门槛和 baseline 防回退；与离线 pytest 分离，避免 CI 不确定性和无控制 Token 消耗。
- 建立 read/docs/test guards、Skill 镜像校验、红线检查与过程度量，把 AI 编码过程变成可审计、可回归的工程流程。

**简历话术方向**：
- “设计 Spec 驱动的 AI 研发工作流，将任务计划、自动实现、离线验证、修复和 PR 评审串成可追溯闭环。”
- “为 AI 编码引入真实模型 Agent Evals、baseline 防回退和读写守卫，解决‘代码能生成但过程不可验证’的问题。”

**可量化角度**：7 个同步共享 Skill、5 条 Agent Eval 用例 × 3 次、3 取 2 判定、baseline 回退数、守卫拦截次数、自动修复轮次与 PR 一次通过率。

**边界提醒**：AI-Native SDLC 总体仍在途，只能列已交付子项；不写“5 大 Skill”“68 个任务全部无人自动完成”“效率提升数倍”或“人类仅需审查”。

**证据**：`.factory/skills/`、`scripts/sync_skills.py`、`evals/`、`.factory/hooks/`、`docs/specs/AI_NATIVE_SDLC_SPEC.md`。

---

## 亮点 12：PageIndex 长文档树检索（Longdoc）

**技术要点**：
- 通过独立 venv HTTP Sidecar 集成 PageIndex，主进程仅在适配层边界调用，避免依赖污染。
- Chat 新增 `longdoc` 模式，执行选文档、选节点、读原文的自建检索循环，并输出“章节 · 行号”或页码引用。
- Markdown 经派生 PDF 建树，通过 pandoc/headless Chromium 转换并注入 Bookmarks，证据最终回映射原 Markdown。
- `pageindex_sync.py` 支持 dry-run、哈希变更重建、孤儿索引清理与删除对账；删除仅移除树索引映射，上游 DocStore 保留。

**简历话术方向**：
- “实现面向长文档的树索引检索循环，将证据定位细化到章节、行号或页码，并打通 Markdown 派生 PDF 与原文件引用回映射。”
- “构建 Sidecar 索引对账机制，以哈希变更和孤儿清理保证树索引与文档生命周期一致。”

**可量化角度**：tree/md hit、section recall、locatable rate、Token 消耗、索引构建耗时、同步增量与孤儿清理数量。

**历史实测参考**：19 号规格的 30 题对照中，tree/md hit 为 0.64、旧管线为 0.28；Token 中位数 8.4K 对 69.6K；locatable 1.00、section recall 0.607。引用时必须保留该评测集口径，不能外推到所有文档。

**证据**：`scripts/pageindex/`、`src/libs/tree_search/`、`scripts/pageindex_sync.py`、`docs/frozen/19_PAGEINDEX_TREE_RETRIEVAL_SPEC_frozen.md`。

---

## 亮点 13：扫描 PDF 的进程隔离 OCR 兜底

**技术要点**：
- 通过独立 PaddleOCR Sidecar 处理扫描 PDF，主 venv 不导入 `paddleocr`、`paddle` 或 `pypdfium2`，仅经 HTTP 调用。
- PdfLoader 逐页结合空文本与视觉信号判断是否触发 OCR，避免扫描件空文本静默流入后续切分和索引。
- 支持降级与严格失败策略，回填 OCR metadata，并在摄取历史中以 `PdfLoader+ocr_fallback` 标记处理版本。
- `ingestion.ocr.enabled` 默认 false，关闭时保持既有摄取基线；OCR 与既有 MarkItDown 交互、异常路径均有明确契约。

**简历话术方向**：
- “为扫描 PDF 增加逐页 OCR 兜底，以独立进程隔离重型依赖，并通过严格失败、降级和元数据标记避免空文本静默入库。”
- “将 OCR 设计为默认关闭的可选能力，在扩展文档覆盖面的同时保持原摄取链路行为稳定。”

**可量化角度**：OCR 页数与触发率、逐页耗时、印刷/手写 CER、降级率、严格失败数、空文本恢复率。

**历史实测参考**：OCR 规格记录真实冒烟 88/88 页、约 8.6 秒/页；印刷正文 CER 2.47%，手迹 35.59%。印刷结果可作样本证据，手迹结果应作为已知限制披露。

**证据**：`src/libs/ocr/`、`src/libs/loader/pdf_loader.py`、`scripts/ocr/`、`docs/frozen/21_PDF_SCAN_OCR_FALLBACK_SPEC_frozen.md`。

---

## 亮点 14：多 Sidecar 统一托管与中断安全回收

**技术要点**：
- 通过 SidecarSpec 注册表统一托管 Sirchmunk、PageIndex、OCR，支持探活复用、按需拉起、健康等待和逆序回收。
- `start_api.py --manage-sidecar` 管理全部已启用 Sidecar，`--sidecars` 支持严格校验的子集选择。
- 使用进程组与 `os.killpg` 整组回收，防止启动脚本 `exec` 前产生孤儿进程。
- SIGTERM 处理器前移，回收期屏蔽重复信号；即使 uvicorn 绑定失败或只完成部分启动，也执行完整清理。

**简历话术方向**：
- “设计多 Sidecar 生命周期编排层，统一探活复用、健康等待、子集启动和逆序回收，降低多进程系统运维复杂度。”
- “通过进程组回收和中断安全处理覆盖启动中取消、重复 SIGTERM、端口绑定失败等边界，避免孤儿进程和资源泄漏。”

**可量化角度**：3 类托管 Sidecar、启动成功率、复用率、健康等待时间、回收耗时、孤儿进程数与异常启动清理成功率。

**历史实测参考**：22 号规格记录门控真实冒烟 6/6，包括 uvicorn 绑定失败后的完整回收；正式简历引用时可写“覆盖 6 类真实托管冒烟场景”，不要写成长期可用性指标。

**证据**：`scripts/sidecar_manager.py`、`scripts/start_api.py`、`docs/frozen/22_MULTI_SIDECAR_MANAGEMENT_SPEC_frozen.md`。

---

## 亮点 15：项目根锚定与可移植本地运行

**技术要点**：
- 以 `resolve_project_root()` 作为唯一项目根锚点：优先使用 `RAG_PROJECT_ROOT`，否则按代码位置推导。
- 上传目录、向量库、BM25、摄取历史、图片库、任务/会话数据库、静态目录和日志回退等相对数据路径统一按项目根解析。
- 相对 `allowed_roots` 与 MCP 默认配置路径同样锚定项目根，支持从任意 CWD 启动，且不在启动目录误建 `data/`。
- 保持 PathGuard 契约、用户输入相对路径按 CWD 解释和 Sidecar 行为不变，控制改造影响面。

**简历话术方向**：
- “统一项目根解析与数据路径锚定，消除任意目录启动时的路径漂移和误建数据目录问题，并保持既有安全边界兼容。”

**可量化角度**：覆盖的数据路径类别数、不同 CWD 启动冒烟场景、误建目录数、路径解析回归测试数。

**证据**：`src/core/project_root.py`、`src/core/settings.py`、`docs/frozen/16_ROOT_ANCHOR_SPEC_frozen.md`。

---

## 简历禁用或需改写的旧话术

| 旧话术 | 正确处理 |
|---|---|
| “Dense/Sparse 并行召回、并行编码” | 改为“双路召回/编码 + RRF 融合”，不宣称并行 |
| “可切换 Qdrant/Pinecone” | 当前实现为 Chroma，其他仅为扩展点 |
| “零代码热切换” | 改为“配置驱动装配，无需修改业务流程” |
| “Caption 注入正文并参与向量检索” | 当前仅写 metadata；保留关联原图返回能力 |
| “MCP 固定 3 个 Tool” | 3 个基础 Tool + 条件注册 Agentic Tool |
| “Hit Rate ≥90%、MRR ≥0.8” | 使用当前 H5 口径，并注明 Golden Set 仅 5 条 |
| “BM25 SQLite 持久化” | 改为 BM25 JSON；历史和图片索引使用 SQLite |
| “chunk_id=hash(source_path+section_path+content_hash)” | 使用真实格式 `{doc_id}_{index:04d}_{content_hash[:8]}` |
| “跨存储强一致” | 改为协调删除、回滚与尽力而为一致性，保留 N-05 边界 |
| “Top-K 提升 XX%、成本降低 XX%、效率数倍” | 没有独立实测就删除，不填占位数字 |
| “自研 ReAct/CoT Agent” | 改为集成上游 Sirchmunk FAST/DEEP |
| “5 大 Skill、68 任务全由 AI 自动完成、2 个月交付” | 使用可核实的 Skill、评测和任务记录，不编造覆盖率或工期 |
| “Streamlit Dashboard” | 统一为 FastAPI + Next Web UI |
| “NDCG 已实现” | 当前自定义指标为 hit_rate、MRR、hit_at_k |

> 最终生成简历时，优先从源码和当次测试补证数字。历史规格中的测量值只能作为带来源的实验结果，不应包装成持续在线服务的生产指标。
