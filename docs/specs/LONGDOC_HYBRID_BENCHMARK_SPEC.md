<!-- 规格定位：LongDoc（PageIndex 树检索）与生产 Hybrid Search 的对比评测规格。基线：PI 系列与 RMU 系列均已收口冻结（frozen/ 现有最大编号 24）。独立门控评测脚本 + 离线单测，不改 `src/` 检索算法、不改 `config/settings.yaml` 默认值、不改 `EvalRunner` / `EvaluationService`。 -->

# LongDoc 与 Hybrid Search 生产对比评测规格 (LONGDOC_HYBRID_BENCHMARK)

> 版本：0.1 — 立项版（2026-12-04）：由提案立项为可执行规格，并按立项评审意见修订（官方题库口径勘误、A-Lite 抽样重设计、PI0.6 Hybrid 基线未经精排的实证、本地 PageIndex 版本差异、基线配置口径、页/行回溯方案、证据上限归一、盲审去标识、成本预估与预算门、Suite B 语料阻塞、链路对称）。勘误清单见 §1.3
>
> 起源与决策依据：由 longdoc-hybrid-benchmark_backlog.md 提案单文件晋升（该草案从未入库，原文不在 git 历史；三问答案并入 §1.2，评审更正记入 §1.3）。起源为会话调研（2026-12-04，官方 [VectifyAI/pageindex-benchmarks](https://github.com/VectifyAI/pageindex-benchmarks/tree/main) 拆解、本项目 LongDoc 规格与测试盘点、评估框架与 Hybrid 基线盘点；非文件来源）。契约依据 [19_PAGEINDEX_TREE_RETRIEVAL_SPEC_frozen.md](../frozen/19_PAGEINDEX_TREE_RETRIEVAL_SPEC_frozen.md)（§2.2 Out of Scope、§10.8 PI0.6 基线）、[24_RERANKER_MULTILINGUAL_UPGRADE_SPEC_frozen.md](../frozen/24_RERANKER_MULTILINGUAL_UPGRADE_SPEC_frozen.md)（Hybrid 精排新基线）、[pageindex-followups_backlog.md](../backlog/pageindex-followups_backlog.md)（PDF 题无区分度、主链路无 PDF 页码 metadata）
>
> 基线：PI0–PI7 已收口冻结（2026-11-25，Chat `longdoc` 模式可用）；CER（2026-11-27）与 RMU（2026-12-03）已收口，生产精排为 `BAAI/bge-reranker-v2-m3`（`top_m=10`）；frozen/ 现有最大编号 24
>
> 日期：2026-12-04

## 目录

- 1 项目概述（1.1 结论速览 / 1.2 决策依据 / 1.3 立项评审勘误 / 1.4 前置决策 / 1.5 已核实现状）
- 2 核心目标与范围（2.1 In Scope / 2.2 Out of Scope）
- 3 技术选型与模块设计（3.1 运行架构 / 3.2 测试集 / 3.3 对照组 / 3.4 指标 / 3.5 Hybrid 页行回溯 / 3.6 盲审 / 3.7 可复现与隔离 / 3.8 成本预估与预算门 / 3.9 选型理由）
- 4 测试方案
- 5 任务排期与进度
- 6 验收清单
- 7 实现合入后的回写清单
- 8 隐私与许可证注记
- 9 变更记录

---

## 1. 项目概述

### 1.1 结论速览

| 问题 | 结论 |
|------|------|
| 要解决什么问题？ | 当前没有任何「生产链路」上的 LongDoc 与 Hybrid 量化对比：PI0.6 只有 5 道 PDF 题且两路全 1.00，跑在原型脚本上，且其 Hybrid 路实际**未经精排**（§1.3 #3）；侧车换模与 RMU 精排升级后也没有复测，更没有端到端问答质量数据 |
| 定位是什么？ | 只读旁路评测：独立门控脚本直接装配 Chat 同源的两个检索适配器 + 同一 `AnswerGenerator`；不替换、不改动任何生产链路 |
| 实施范围 | 承诺：LB0 前置决策与阻塞处置、LB1 语料与题集、LB2 运行器与离线单测、LB3 盲审与统计、LB5 归档；门控：LB4 Phase 1 实测（预算确认后）、LB6 A-Full 扩展（结果不显著且用户批准时） |
| 主要代价 | 真实 token：A-Lite 建树约 5M token 量级、Phase 1 在线 + 盲审约数百万 token（§3.8，按 PI0.6 线性外推）；LongDoc 单题 P50 约 65 s，Phase 1 墙钟以小时计 |

### 1.2 决策依据（承接提案三问）

1. **解决了哪个已经观察到的问题？**——长 PDF 场景缺乏有区分度的对比数据（PI0.6 PDF 仅 5 题且 `tree/pdf` 与 `hybrid/pdf` 同为 hit 1.00）；PI0.6 的 Hybrid 数字是「不精排的 RRF」结果（§1.3 #3），侧车模型已切到 `deepseek-v4.1-flash`、生产精排已升级为 `bge-reranker-v2-m3`，均未复测；从未在同一生成模型下比较端到端回答质量。因此无法回答「LongDoc 相比 Hybrid 在召回、精确度、问答正确率上赢多少、输在哪里、值不值几十秒延迟与建树 token」，也缺少未来讨论 `longdoc` 进入 Mode Router 的实证依据。
2. **是否有更简单、改动更小的方案？**——有，且已采纳：不改造 `EvalRunner` / `scripts/evaluate.py` / Web UI `EvaluationService`，沿用 PI0 / RMU0 / KE2 的惯例，写独立门控脚本 `scripts/benchmark_longdoc_vs_hybrid.py`，先在轻量题集（A-Lite + B + C）上拿到首轮结论，再决定是否扩全量或把指标回流 `evaluate.py`。
3. **如何确认有效？**——指标计算（页/行重叠、K 上限归一、MRR、预算统计、盲审映射与还原、`paired_p`）全部有零网络 fake 注入的离线单测并进 `pytest tests`；门控实测产出按题型分桶的四层指标报告（§3.4），明确两种模式各自占优的题型与成本边界；全程走 Chat 同源的检索与生成入口。

### 1.3 立项评审勘误（对原提案的更正）

以下每条都经代码、本地数据或官方仓库原文核实（2026-12-04）：

| # | 原提案表述 | 核实结果 | 本规格处理 |
|---|------------|----------|------------|
| 1 | XCO「跨 6–8 家公司」 | 官方 20 道 XCO 跨 2–8 家：2 家 7 题、3 家 5 题、4/5/7 家各 1 题、6 家 2 题、8 家 3 题；52 SET 与 28 WHY 全部是**单公司单文件**，证据分布在 2–7 个不同页（均值 3.48） | §1.5.1 按实际分布描述 |
| 2 | A-Lite「2 家公司 10 份 10-K，15 SET / 9 WHY / 6 XCO」 | 不可行：任意两家公司可覆盖的 XCO 均为 0（XCO 按同一财年跨公司出题）；也没有一对能同时凑出 15 SET + 9 WHY（最接近 JPM+WMT 14/9、AAPL+JPM 15/7） | 改为财年横截面抽样（D3，§3.2） |
| 3 | PI0.6 基线过时是「因为精排从 MiniLM 升级到 bge」 | PI0.6 的 Hybrid 根本没有精排：`scripts/pageindex/poc_main_routes.py:137` 调用 `Reranker(settings).rerank(results, query)` 参数顺序颠倒（签名为 `rerank(query, results, *, trace)`），本地明细 `data/db/pageindex/poc/main_hybrid_{md,pdf}.jsonl` 30/30 条均记 `rerank_error: "query must be a string, got list"`，退回 RRF 排名；且 PI0.6（11-22）早于 CER（11-27） | `Hybrid-NoRerank` 升为必跑对照组，用于与 PI0.6 衔接（§3.3） |
| 4 | 未提本地 PageIndex 版本 | 本地 sidecar 锁定 `pageindex==0.7.4`（`scripts/pageindex/setup_venv.sh:8`），官方为 0.4.4（本地）/ 0.7.0（云端）；本项目检索循环为自建 `tree_loop.py`（PI D7，`max_loops=3` / `max_nodes=5`），官方为多轮 agent 工具调用 | 官方预建 `library-w70/` 不复用；官方榜单只作口径不同的旁证（其中 DeepSeek V4.1 Flash (high) 一行可作外部参照点） |
| 5 | 「当前生产配置」 | 工作区 `config/settings.yaml` 有未提交改动（`chunk_refiner` / `metadata_enricher` 的 `use_llm`、`image_captioner`、`ingestion.ocr`、`mode_router`、`tree_search` 均被打开），仓库默认均为关闭 | 基线口径单列为 D2；每次运行落配置快照（§3.7） |
| 6 | Hybrid chunk 回溯直接用文本匹配 / 未说明来源 | `use_llm: true` 时 ChunkRefiner 会重写 chunk 文本，文本匹配失效；splitter 不填 `start_offset` / `end_offset`（`src/core/types.py:218-219` 字段恒为 `None`）；`PageLocator` 只在 PoC `poc_main_routes.py:185` | 改为按 `chunk_id` 序号离线重放 Loader + Splitter 回溯（§3.5） |
| 7 | 未考虑证据条数上限 | 官方每题 2–14 条证据，LongDoc `max_nodes=5`、Hybrid 送入生成 `max_context_chunks=8`；8 家公司的 XCO 对 LongDoc 结构上不可能完整召回 | 召回按 min(K, gold 数) 归一并单列「上限受限题」（§3.4） |
| 8 | 「去路由名盲审」 | `AnswerGenerator.build_context`（`src/core/chat/answer_generator.py:69-85`）给 longdoc 证据加 `· 章节 · L起–止` / `p.N` 位置头，Hybrid 只有来源名；回答中的引用格式会暴露路由 | 引用与位置标记归一化后再送 Judge（§3.6）；「同 prompt」改述为「同模板、上下文位置头不同」 |
| 9 | 双边「100% 入库」 | 1.7 MB 原大文件因 Chroma `images` 空 list 校验至今进不了 Hybrid 库（spec 19 §10.8 #6，[ingestion-empty-content-guard_backlog.md](../backlog/ingestion-empty-content-guard_backlog.md)） | 列为 LB0 前置阻塞（D6） |
| 10 | Hybrid 入口用 `QueryService` | Chat 实际经 `HybridChatRetriever(QueryService)`（`src/observability/dashboard/services/chat_retrievers.py:59,232`）；Hybrid 在线成本不为 0（查询 embedding 走远程 `qwen3-embedding-8b`） | 两边都用 `*ChatRetriever`；在线成本含 embedding 调用（§3.4 ④） |
| 11 | Suite C「扩展 `golden_test_set.json`」 | 该文件只有 5 条，按 `expected_chunk_ids` 标注，与某次摄取绑定 | Suite C 按新题集构建（§3.2） |
| 12 | 小项 | 12 个 LongDoc 单测文件正好 220 例；RMU 中文 MRR 对 MiniLM 是 0.291→0.962、对不精排 RRF 是 0.763→0.962；`CompositeEvaluator` 会把 RAGAS 异常写成 error 字符串返回（`src/observability/evaluation/composite_evaluator.py:75-76`），并非完全静默 | §1.5 按核实口径表述 |

### 1.4 前置决策

| # | 决策点 | 结论 / 建议 | 状态 |
|---|--------|-------------|------|
| D1 | 任务前缀 | `LB`（立项时核查与全部既有系列无冲突） | 已定 |
| D2 | 基线配置口径 | **终裁 a（2026-12-05）**：以仓库已提交的 `config/settings.yaml` 默认值为基线，仅在进程内覆盖 `tree_search.enabled=true` 与各对照组参数；工作区未提交改动不进基线 | 已定 |
| D3 | Suite A-Lite 抽样 | **终裁 a（2026-12-05）**：取文件名年份 2024 的 8 家公司横截面（8 份 10-K），纳入其可覆盖的全部 22 题（12 SET / 5 WHY / 5 XCO），零抽样偏差 | 已定 |
| D4 | Judge 模型与采信门槛 | **终裁（2026-12-05）**：Judge 用 GLM 家族（OpenCode 订阅，模型 id `glm-5.3-flash`），与生成器 / sidecar 模型（`deepseek-v4.1-flash`）不同家族；人工抽检 ≥ 15% 样本，逐条 `key_points` 判定一致率 **≥ 0.85** 才采信，否则先修 rubric 再重判 | 已定 |
| D5 | 重复轮次 | **终裁（2026-12-05）**：端到端每题每组 ×3 轮报均值与方差（对齐官方口径）；Hybrid 检索结果确定，首轮缓存、后两轮复用；LongDoc 检索每轮真实调用 | 已定 |
| D6 | Suite B 语料阻塞 | **终裁 b（2026-12-05）**：Suite B 剔除 1.7 MB 原大文件 `data/documents/大模型应用学习路线拆解/大模型应用_算法学习路线+八股+面试实战4.md`（1,703,013 字节）及以其为目标的 17 题（PI0-Q01–Q12、Q21–Q25，12 `locate` + 5 `synthesize`，已按 `path` 字段核定），Suite B 缩为 8 题（PI0-Q13–Q20，均在 `应用开发项目与开源架构解析.md` 上），报告注明已知限制；摄取修复仍由 [ingestion-empty-content-guard_backlog.md](../backlog/ingestion-empty-content-guard_backlog.md) 独立推进，不阻塞本规格 | 已定 |
| D7 | 预算确认门 | LB4 与 LB6 均「花真实 token，执行前须用户确认」（PI0.4b / PI0.6 先例），确认时附 §3.8 估算与 LB1 实测页数 | 已定 |
| D8 | 实现入口 | 独立门控脚本，不改 `EvalRunner` / `evaluate.py` / `EvaluationService`（§1.2 第 2 问） | 已定 |

### 1.5 已核实现状

#### 1.5.1 官方 `VectifyAI/pageindex-benchmarks`

- `main` 分支两个目录共用 40 份 SEC 10-K（AAPL / BA / BRK / JPM / NVDA / PFE / WMT / XOM 各 5 年）与 100 道题：`financial-qa/`（本地 `pageindex==0.4.4`，41 个模型配置 × 3 轮）与 `new-agent-vs-legacy/`（云端 0.7.0 新 agent vs 本地 0.4.4）。无第三方标准数据集。
- `financial-qa/questions/questions.json`：52 `SET` / 28 `WHY` / 20 `XCO`；字段 `id,type,type_name,companies,files,question,answer,key_points,evidence,calculation,candidate_id`；每题 `key_points` 2–6 条（均值 4.11）、`evidence` 2–14 条（均值 5.81），证据精确到 `{file, page, quote}`。
- **`files` 与证据文件不一致**：XCO 题的 `files` 含不满足筛选条件、因而没有证据条目的候选公司。语料必须按 `files` 建，否则被排除的公司不在库里，题目会变简单。
- 官方方法的局限：无任何 Vector / BM25 / Hybrid 基线；不计算检索层 Recall / Precision / MRR；只评二元全对 Accuracy（漏一条即 0）；盲审评分，`paired_p` 为配对置换检验；仓库无 `LICENSE` 文件。

#### 1.5.2 本项目 LongDoc 测试与 PI0.6 基线

- 12 个 LongDoc 单测文件共 220 例 + 4 例门控冒烟（`tests/e2e/test_pageindex_integration.py`，`RAG_PAGEINDEX_INTEGRATION=1`），只验证协议契约、PathGuard、MD → 派生 PDF → 原 MD 行号回映射与 trace 脱敏，不评检索质量。
- PI0.6（spec 19 §10.8，30 题：MD 25 = 17 `locate` + 8 `synthesize`，PDF 5 = 4 + 1）：tree/md hit 0.64、sRec 0.607、证据精度 0.427、locatable 1.00、P50 65.2 s、约 8.9K token/题；hybrid/md hit 0.32、sRec 0.30、精度 0.124、locatable 0.00、P50 0.92 s。PDF 两路 hit 均 1.00。
- 缺口：PDF 无区分度；tree 路跑在原型 `poc_compare.py` 上（早于 PI1 生产模块）；Hybrid 路未经精排（§1.3 #3）；无端到端问答数据。

#### 1.5.3 现有评估框架的缺口

1. `EvalRunner` 只调裸 `HybridSearch.search()`（`src/observability/evaluation/eval_runner.py:165`），不经 Reranker、不调 `AnswerGenerator`；`scripts/evaluate.py:92` 只支持 `hybrid` / `agentic` / `hybrid+agentic`；`EvaluationService` 写死 `EvalRunner(HybridSearch)`（`evaluation_service.py:73`）。spec 19 §2.2 明确 `evaluate.py` 不感知 `longdoc`。
2. `CustomEvaluator` 只按 `expected_chunk_ids` 精确匹配算 `hit_rate` / `mrr` / `hit_at_k`，对 LongDoc 证据 ID 恒为 0，且无 precision、NDCG 与页/行重叠。
3. `RagasEvaluator` 缺 `answer` 时抛 `ValueError`，`CompositeEvaluator` 把异常转成 error 字符串返回，指标为空。
4. 不采集分阶段耗时、LLM token 与建库成本。

#### 1.5.4 公平对比的结构性不对等

| 维度 | Hybrid（生产） | LongDoc（生产） | 处理 |
|------|----------------|-----------------|------|
| 粒度与上下文体量 | chunk 1000 字（重叠 200），`top_k_final=10`，Chat 送入 8 条（约 8K 字） | 整节/多页节点，单节点上限 `MAX_EVIDENCE_CHARS=8000`，`max_nodes=5`（可达约 40K 字） | 默认配置 + 上下文预算对齐消融（§3.3） |
| 定位元数据 | 只有 `source_path` 与 `chunk_index`，无 section / 行号 / PDF 页码（产品口径 locatable 0.00） | 原生 `section` + `line_start/end`（MD）或 `page_start/end`（PDF） | 拆两条轴：内容级页/节命中（离线回溯，§3.5）与产品级 Locatability |
| 得分语义 | Cross-Encoder logit | 序位合成分 | 不比分数阈值，只比排序与覆盖指标 |
| 语料一致性 | Chroma + BM25 | `tree_store` + collection 定界 ∩ PathGuard | 同 collection、同物理文件集；评测前断言双边全部入库（§3.7） |

## 2. 核心目标与范围

### 2.1 In Scope

| 模块 | 名称 | 优先级 | 一句话目标 |
|------|------|--------|-----------|
| P0 | 前置决策与阻塞处置 | 承诺（LB0） | D2–D6 终裁回填；Suite B 语料阻塞有明确处置路径 |
| P0 | 语料与题集 | 承诺（LB1） | A-Lite / B / C 三套题集统一 schema，隔离语料双边入库一致 |
| P0 | 对比运行器 | 承诺（LB2） | Chat 同源两路检索 + 同一生成器，确定性指标全部离线可测 |
| P0 | 盲审与统计 | 承诺（LB3） | 去标识盲审、逐条 key point 判定、`paired_p` |
| P1 | Phase 1 实测 | 门控（LB4，D7 预算确认后） | A-Lite + B + C + D 四对照组 ×3 轮落地四层指标 |
| P2 | A-Full 扩展 | 门控（LB6，LB4 结论不显著且用户批准） | 官方 40 份 / 100 题全量复核 |
| P0 | 归档与演进建议 | 承诺（LB5） | 分析报告落盘，给出 `evaluate.py` 改造与 Mode Router 的明确建议 |

### 2.2 Out of Scope（明确不做）

- **不把官方 PDF、`questions.json` 或其衍生全文提交进 git**：仓库无 `LICENSE`，只作为 gitignored `cache/benchmarks/` 下的本机外部资产，脚本提供路径配置与 SHA256 清单校验。
- **不改 `src/` 检索算法与 `config/settings.yaml` 默认值**：各对照组参数只做进程内覆盖、不落盘，避免边测边调参污染结论。
- **不把付费真实评测放进默认 `pytest tests`**：真实运行一律走 `RAG_BENCHMARK_LIVE=1` 门控。
- **不改 Web UI Evaluation 页面、`EvaluationService`、`EvalRunner`、`scripts/evaluate.py`**：是否回流由 LB5 裁决，另起提案。
- **不实施 D6 依赖的摄取修复**：`_chroma_safe_value` 修复走其自身提案；本规格只消费结果。
- **不复刻官方 41 个模型横评、不复用官方预建树**：固定同一生成模型，聚焦检索架构对比；本地版本与检索循环不同（§1.3 #4）。
- **不调整 LongDoc 默认参数**（`max_nodes` / `max_loops` / `max_token_budget`）：证据上限效应通过 §3.4 归一与单列处理，不通过改默认值处理。
- **不改 Mode Router**：`longdoc` 不进 auto 候选是 spec 19 D10 的冻结决定（`src/api/chat_wiring.py:34`）；LB5 若建议纳入，须另起提案并重开相关规格。

## 3. 技术选型与模块设计

### 3.1 运行架构

```
scripts/benchmark_longdoc_vs_hybrid.py（主 venv；RAG_BENCHMARK_LIVE=1 才触网）
  │  载入配置快照（D2）→ 进程内覆盖各对照组参数
  │
  ├─ Hybrid 组：HybridChatRetriever(QueryService)
  │     Dense + BM25 → RRF → [Reranker bge-reranker-v2-m3]（NoRerank 组关闭）
  │
  ├─ LongDoc 组：TreeChatRetriever(PageIndexHttpBackend) ──HTTP──▶ PageIndex sidecar（.venv-pageindex，严格串行）
  │
  ├─ 同一 AnswerGenerator（settings.llm，同模板）→ 回答 + 引用
  │
  ├─ 离线指标：PageSpanMapper（§3.5）→ 页/行命中、Recall/Precision/MRR、上下文效率、延迟与 token
  ├─ 盲审：去标识 + 归一化（§3.6）→ Judge（D4）→ 还原映射 → Key-Point Recall / Strict Accuracy / …
  └─ 输出：cache/benchmarks/<run_id>/（JSONL 明细 + 汇总 + 配置快照 + 盲审表）
```

红线：主 venv 不 `import pageindex`（`scripts/check_redlines.py` 规则 `no-pageindex-import`），LongDoc 只经 HTTP；sidecar 单进程同步端点、上游 DocStore 有锁（spec 19 R6），LongDoc 查询严格串行。

### 3.2 测试集

统一 schema（JSONL）：`id` / `suite` / `type` / `question` / `files` / `gold_spans`（PDF 为 `{file, page}`，MD 为 `{file, line_start, line_end}`）/ `key_points` / `reference_answer`。

| 测试套 | 来源 | 规模与构成 | 目的 |
|--------|------|------------|------|
| **A-Lite** | 官方 10-K + `questions.json` | D3-a：文件名年份 2024 的 8 份 10-K（pypdf 实测共 1,583 页，LB1 清单见 `cache/benchmarks/lb1/corpus_manifest_alite.json`），全部 22 题（12 SET / 5 WHY / 5 XCO），无跨年混合题（已核实）；语料按题目 `files` 字段建 | 长 PDF 多页枚举、跨页归因、跨文档条件筛选 |
| **A-Full**（门控） | 同上 | 40 份 / 100 题 | LB6 全量复核 |
| **B** | `tests/fixtures/pageindex/poc_questions.jsonl` 的 PI0-Q13–Q20 共 8 题（5 `locate` + 3 `synthesize`）+ 补 `key_points` 与参考答案 | 中文长 MD `应用开发项目与开源架构解析.md`（468 KB）；D6-b 剔除 1.7 MB 文件 `大模型应用_算法学习路线+八股+面试实战4.md` 及其 17 题（Chroma 空 list 校验摄取缺陷，见 §1.4 D6，修复由 ingestion-empty-content-guard 提案独立推进）；原 `target_sections`（章节名）经 `scripts/pageindex/heading_index.py` 的标题索引转为行区间写入 `gold_spans`（转换规则：章节标题行至下一同级或更高级标题前一行）；5 道 PDF 题不进 B（区分度已证无效，记为已知限制） | 刷新 PI0.6 中文 MD 基线 |
| **C** | 新写 20 题（不沿用 5 条 `golden_test_set.json`） | `exact-term` 精确词/标识符、`single-fact` 短事实、`multi-short-doc` 大量短文档；按原文片段标 `gold_spans`；出题人不看任何一路的检索结果 | 防主场偏置：检验 Hybrid 在关键词与短事实上的优势；RMU 已记录「对着 chunk 出题偏向 BM25」，报告须注明 |
| **D** | 在 A-Lite + B 上运行 | `Hybrid-BudgetMatched` 消融 + 双边建库耗时 / token / 磁盘 | 区分「找得准」与「喂得多」；计入建库成本 |

所有题目与 `key_points` 补写须逐条经用户确认后定稿（PI0.2 补题先例）。

### 3.3 对照组

全部共享同一 `AnswerGenerator`、同一生成模型（D2 口径下的 `settings.llm`）与同一 prompt 模板；上下文位置头按各自证据元数据渲染。

1. **`Hybrid-Prod`**：`Dense(qwen3-embedding-8b, top 20) + BM25(top 20) → RRF → bge-reranker-v2-m3(top_m=10)`，`top_k_final=10`，送入生成 8 条。
2. **`Hybrid-NoRerank`**（必跑）：`QueryService(rerank_enabled=False)`；量化精排贡献，并与 PI0.6（实际为不精排）衔接。
3. **`Hybrid-BudgetMatched`**：先跑 `LongDoc-Prod` 得到平均送入上下文字符数 C̄，再令 `max_context_chunks = ceil(C̄ / Hybrid 平均 chunk 字符数)`，同步把 `retrieval.top_k_final` 与 `rerank.top_m` 放大到不小于该值（进程内覆盖）；记录精排延迟随 `top_m` 的上升（RMU 实测 MPS、`top_m=10` 约 1.74 s）。
4. **`LongDoc-Prod`**：`TreeChatRetriever` → `PageIndexHttpBackend` → sidecar `tree_loop.py`（`max_nodes=5`、`max_loops=3`、`max_token_budget=32000`）。

### 3.4 指标

| 层 | 指标 | 口径 |
|----|------|------|
| ① 检索 | `Span Recall@K` | 命中的 gold 页（PDF）或行区间（MD，区间重叠即命中）数 ÷ **min(K, \|gold\|)**；同时报未归一的原始比值 |
| | `Evidence Precision@K` | 返回的 K 条证据中命中任一 gold 的比例 |
| | `Full-Evidence Recall` | 全部 gold 被命中的题占比；**只在 \|gold\| ≤ K 的题上计算**，另报「上限受限题」数与占比 |
| | `MRR` | 首个命中证据的倒数排名 |
| | `Product Locatability` | 生产输出原生带有效且正确的 `page` 或 `section + line` 的比例 |
| | `Unmappable Rate` | Hybrid chunk 无法回溯到原文位置的比例（§3.5），超过 5% 时该组检索层指标标注不可靠 |
| ② 上下文效率 | `Avg Context Chars / Tokens`、`Evidence Density` | 送入生成器的平均上下文量；命中 gold 的证据字符占比 |
| ③ 端到端 | `Key-Point Recall` | Judge 逐条判定 `key_points` 覆盖率（0–1 连续分） |
| | `Strict Accuracy` | 官方同口径：全部覆盖且无矛盾 |
| | `Contradiction Rate` | 串年份 / 串公司 / 捏造 / 与原文矛盾的比例 |
| | `Citation Faithfulness` | 回答中 `[n]` 引用能否被对应证据支撑（单独评，§3.6） |
| | `paired_p` | 双侧配对符号翻转置换检验，10,000 次、固定随机种子；整体报 p；分桶 n < 10 只报描述统计 |
| ④ 性能与成本 | 在线延迟 P50 / P95 / Max | 来自 trace 分阶段耗时（Hybrid：embed / dense / sparse / rrf / rerank / gen；LongDoc：tree_search / gen） |
| | 在线调用成本 | 单题 LLM 调用次数、prompt / completion token、查询 embedding 调用；LongDoc 含 sidecar 返回的 token |
| | 离线建库成本 | 建库耗时（秒 / 100 页）、token（Hybrid：embedding，以及 D2 口径下启用的 LLM transform；LongDoc：建树）、磁盘占用 |

所有指标按套件与题型分桶报告。

### 3.5 Hybrid 页/行回溯（`PageSpanMapper`）

- 不依赖 chunk 文本匹配原文：`chunk_id` 形如 `{doc_id}_{index:04d}_{hash8}`（`src/ingestion/chunking/document_chunker.py:143-156`），`doc_id` 为文档 SHA256，metadata 含 `chunk_index`。
- 回溯流程：对同一物理文件用同一配置**离线重放 Loader + DocumentChunker**（确定性、零 LLM，不经 Refiner / Enricher / Captioner），按 `chunk_index` 取未改写的原始片段 → 在 Loader 输出文本中定位字符区间 → PDF 按 `PdfLoader` 逐页抽取再以 `"\n\n"` 拼接的分页边界换算页号；MD 把 Loader 文本区间映射回原文件行号（Loader 可能改写 MD 结构，用锚点串匹配，失败计入 `Unmappable Rate`）。
- 重放校验：重放得到的片段经同一 hash 规则复算，须与入库 `chunk_id` 的 `hash8` 一致；不一致即配置漂移，该文件整体标记不可回溯。
- 重放时图片抽取写入临时目录，不触碰生产图片库。

### 3.6 盲审与归一化

- 送 Judge 前：去掉组名与配置；回答中的 `[n]` 统一重编号为中性标记；删除回答里的位置回显（`p.N`、`L起–止`、`· 章节` 等模式）；组的顺序按题随机打乱，映射表单独落盘，评完再还原。
- `Key-Point Recall` / `Strict Accuracy` / `Contradiction Rate`：Judge 只看题目、参考答案、`key_points` 与归一化后的回答。
- `Citation Faithfulness`：单独一轮，Judge 看回答句子与其引用的证据原文（证据也去掉位置头）。
- rubric 参考官方 `grading/` 并改为逐条判定；支持可选双审与人工抽检样本导出（D4）。

### 3.7 可复现与隔离

- 每次运行在 `cache/benchmarks/<run_id>/` 落：配置快照及其 SHA256、git commit、`pageindex` 版本（sidecar `/status` 的 `pageindex_version`）、sidecar `LLM_MODEL`、生成与 Judge 模型名、题集与语料清单的 SHA256。
- 语料隔离：A / B / C 各用独立 collection，数据路径指向隔离目录（经配置快照或 `RAG_PROJECT_ROOT`，RA 规格口径），sidecar `PAGEINDEX_STORAGE` 同样隔离；不写入用户日常库。语料所在目录须在 `tree_search` 与 `agentic_search` 的 `allowed_roots` 内且不触发 `denied_substrings`，LB1 核查。
- 入库一致性：LongDoc 建树经 `scripts/pageindex_sync.py` 从摄取历史 success 记录对账生成，评测前断言 Chroma / BM25 的文件集合与 `tree_store` 映射集合完全一致，不一致即中止。

### 3.8 成本预估与预算门

按 PI0.6 实测线性外推（306 页 merge 建树约 1.1M token、972 s @ 并发 3，即约 3.6K token/页、3.2 s/页），LB1 以实际页数回填（A-Lite 8 份 2024 10-K 已 pypdf 实测共 1,583 页）：

| 项 | A-Lite（D3-a，实测 1,583 页，LB1 pypdf 实测 2026-12-05） | A-Full（7,318 页） |
|----|-----------------------------|--------------------|
| LongDoc 建树 | **LB1 实测 48m07s**（8 份 PDF 全部成功，约 1.83 s/页 @ 并发 3，快于 PI0.6 的 3.2 s/页外推）；token 仍为外推约 5.7M（sidecar 不回传建树 token，LB4 以 trace 复核）；单份最长 JPM 436 页实测通过、未触 `index_timeout_s=1800` | token 外推约 26M；按实测速率修正约 **3.7 h** |
| Hybrid 建库（embedding） | **LB1 实测**：3 collection 共 8,799 chunk（A-Lite 8,368 / B 320 / C 111）、57 images；墙钟 A-Lite 约 19.5 min（含 2 文件空 chunk 失败重跑）、B 约 17 s、C 约 39 s | 约 5 倍 |
| 一致性检查 | **LB1 实测 PASS**：Chroma/BM25 与 tree_store 文件集合按 collection 完全重合（BM25↔Chroma chunk_id 集合精确相等：8,368 / 320 / 111） | 同左 |
| 磁盘 | 隔离 runtime data 376 MB + 官方仓库缓存 617 MB（均 gitignored） | 约 5 倍 |
| Hybrid 建库 | embedding 约 5–6K chunk；D2-b 且开启 LLM transform 时另加每 chunk 1–2 次 LLM 调用 | 约 5 倍 |
| 单份最长文件建树 | — | 436 页外推约 1,390 s，接近 `index_timeout_s=1800`，LB1 记录实测 |

Phase 1（A-Lite 22 + B 8 + C 20 = 50 题，4 组 × 3 轮，D3-a / D6-b 终裁口径）：LongDoc 检索约 8.9K token/题 × 50 × 3 ≈ 1.3M token；生成 600 次；Judge 每条回答 1–2 次（逐条判定恒发，引用核验在回答含 `[n]` 标记时才发），合计约 600–1,200 次；token 随上下文体量变化，LB2 用 fake 运行统计调用次数后给出精确上限。D7：LB4 与 LB6 执行前把上述估算与实测页数提交用户确认。

### 3.9 选型理由

1. **独立脚本 vs 改造 `EvalRunner`**：改造要同时动 `EvalRunner`、`evaluate.py`、`EvaluationService` 与 Web UI，且 spec 19 §2.2 明确评估链路不感知 `longdoc`；先用独立脚本拿证据，代价最小、可回滚。
2. **`*ChatRetriever` vs 直接 `HybridSearch` / 原型脚本**：Chat 同源才能代表用户实际体验；PI0.6 的原型路径恰恰因调用方式偏差丢了精排（§1.3 #3）。
3. **按 `chunk_id` 重放回溯 vs 文本模糊匹配**：重放不受 LLM 改写影响，且可用 hash 复算自校验。
4. **财年横截面 vs 按公司抽样**：只有横截面能保留 XCO 题；按公司抽样 XCO 为 0。

## 4. 测试方案

- **离线确定性测试（进 `pytest tests`）**：新增单测覆盖页/行重叠与 `min(K, |gold|)` 归一、`Full-Evidence Recall` 上限过滤、MRR、上下文效率、`PageSpanMapper`（PDF 分页边界、MD 行映射、hash 复算不一致即标记）、题集 schema 校验（含 `target_sections` → 行区间转换）、盲审去标识与还原（断言送 Judge 的文本不含组名、配置名、位置回显）、`paired_p`（固定种子下的确定性断言与边界：全同、全胜、空集）、编排主流程（注入 fake `QueryService` / `TreeChatRetriever` / `AnswerGenerator` / Judge，断言 LongDoc 串行调用、Hybrid 后两轮复用缓存、配置快照落盘）；零网络、零真实模型、零外部 PDF（用 `tests/fixtures/` 小样本构造）。
- **门控真实运行（`RAG_BENCHMARK_LIVE=1`）**：需 PageIndex sidecar 已启动并配置有效 LLM / embedding / Judge 凭据；未设开关时脚本只允许 `--dry-run`（fake 后端）。不在默认 CI 中运行。
- **红线与结构**：`scripts/check_redlines.py` 0 违规；本规格受 `tests/unit/test_spec_structure.py` 约束。
- **既有测试语义（不得破坏）**：`tests/unit/test_tree_search_*.py`、`tests/unit/test_pageindex_*.py`、`tests/unit/test_tree_chat_retriever.py`、`tests/unit/test_chat_retrievers.py`、`tests/unit/test_eval_runner.py`、`tests/unit/test_evaluate_*.py`、`tests/unit/test_custom_evaluator.py`、`tests/unit/test_ragas_evaluator.py`、`tests/unit/test_composite_evaluator.py`、`tests/unit/test_check_redlines.py`、`tests/unit/test_docs_links.py` 保持零回归；全量禁网 pytest 全绿。

## 5. 任务排期与进度

| 编号 | 任务 | 验收标准 | 状态 |
|------|------|----------|------|
| LB0 | 前置决策终裁与阻塞处置 | D2–D6 终裁结果回填 §1.4；D6 选 a 时其依赖提案已立项并交付、1.7 MB 文件可成功入 Hybrid 库，选 b 时 Suite B 剔除清单定稿 | 已完成（2026-12-05：D2-a / D3-a / D4 GLM `glm-5.3-flash` + 0.85 / D5 ×3 / D6-b，剔除清单见 §1.4 D6） |
| LB1 | 语料与题集构建 | 官方仓库本地缓存于 gitignored `cache/benchmarks/`，按 D3 生成语料清单（含 SHA256 与实际页数，按 `files` 字段建）；A-Lite / B / C 三套题集统一 schema 并经用户逐条确认；B 的 `gold_spans` 经标题索引转换并抽检；隔离语料双边入库，一致性检查断言文件集合完全重合；建库耗时 / token / 磁盘实测记录；§3.8 估算以实测回填 | 已完成（2026-12-05：官方仓库缓存 628 MB；A-Lite 22 / B 8 / C 20 题集经确认，B 行区间经生产 `HeadingIndex` 重算与 fixture 8/8 零漂移；双边入库 A-Lite 8 PDF 8,368 chunk + B 320 + C 111，树 19 文件全部成功；一致性检查 PASS；建树实测 48m07s / 1,583 页，见 `cache/benchmarks/lb1/build_cost.json`；期间落地空 chunk 防御修复，见 §1.4 D6 关联与 ingestion-empty-content-guard 台账） |
| LB2 | 对比运行器 `scripts/benchmark_longdoc_vs_hybrid.py` + 离线单测 | 四个对照组经 `HybridChatRetriever` / `TreeChatRetriever` + 同一 `AnswerGenerator` 装配；`PageSpanMapper` 与 ①②④ 层指标实现；配置快照与版本记录落盘；`RAG_BENCHMARK_LIVE=1` 门控；§4 离线单测全绿并进 `pytest tests`；`check_redlines.py` 0 违规 | 已完成（2026-12-05：四组装配 + LongDoc 先跑出预算 C̄、Hybrid 首轮缓存后两轮复用（D5）；`PageSpanMapper` chunk_index 对位重放 + hash 复算漂移检测，重放多于 stored 合法（LB1 空 chunk 防御）；`--dry-run` 零网络冒烟 4 组 ×3 轮 records/summary 落盘；离线单测 18 例全绿，`test_spec_structure` / `test_docs_links` 全绿，`check_redlines.py` 0 违规） |
| LB3 | 盲审 Judge 与统计模块 + 离线单测 | 去标识与归一化、映射还原、逐条 `key_points` 判定、`Strict Accuracy` / `Contradiction Rate` / `Citation Faithfulness`、`paired_p` 实现；离线单测覆盖去标识断言与统计边界 | 已完成（2026-12-05：`scripts/benchmark_blind_judge.py`——`[n]`→中性 `[Ck]` 重编号 + 位置回显剥除（对齐生产位置头格式）+ 盲审映射单独落盘评后还原 + Judge 输入禁组名断言；逐条判定与 Citation 单独一轮；`paired_p` 双侧符号翻转 10,000 次固定种子，n<10 只报描述统计；D4 人工抽检 ≥15% 按组分层导出 + `--audit-results` 一致率门 0.85；LB2 运行器补 `answer`/`evidence` 字段；离线单测 26 例全绿（含去标识断言与全同/全胜/空集/单配对边界），LB2 回归 18 例全绿） |
| LB4 | Phase 1 门控实测（D7 预算确认后） | A-Lite + B + C 共 50 题（D3-a / D6-b 终裁口径）四组 × 3 轮完成，Suite D 消融与建库成本落地；四层指标全部有数；人工抽检 ≥ 15% 盲审样本，一致率达到 D4 门槛；`Unmappable Rate` 记录在案 | 门控未触发 |
| LB5 | 结果归档与演进建议 | `docs/analysis/longdoc-vs-hybrid-benchmark.md` 落盘（分题型对比、差异归因、延迟-成本-准确率边界、选档建议，只含聚合数据与脱敏示例）并登记 MOC；对是否改造 `evaluate.py`、是否讨论 `longdoc` 进入 Mode Router 给出明确建议，推进项另起 backlog 提案；`tests/unit/test_docs_links.py` 全绿 | 未开始 |
| LB6 | （门控）A-Full 扩展验证 | 仅当 LB4 主要对比 `paired_p ≥ 0.05` 且用户批准建树与查询预算时触发；验收同 LB4，补 3 轮方差，并与官方榜单做口径不同的旁证对照 | 门控未触发 |

> 进度备注：交付后在各任务行回填状态与关键实测数据；全部收口（含门控任务的触发或不触发裁决）后本规格移入 `docs/frozen/` 并更新 MOC.md。

## 6. 验收清单

- [ ] §1.4 D2–D6 终裁结果已回填，D6 阻塞已按终裁处置
- [ ] 三套题集统一 schema、用户逐条确认；语料清单含 SHA256 与实际页数，且未进 git
- [ ] 评测前一致性检查通过：Hybrid 与 LongDoc 的语料文件集合完全一致
- [ ] 运行器经 Chat 同源的两个检索适配器与同一 `AnswerGenerator` 运行，四个对照组齐全
- [ ] 每次运行落配置快照、git commit、`pageindex` 版本与模型名
- [ ] 送 Judge 的文本经单测证明不含组名、配置名与位置回显
- [ ] 四层指标按套件与题型分桶报告，含 `min(K, |gold|)` 归一值、上限受限题数与 `Unmappable Rate`
- [ ] 人工抽检一致率达到 D4 门槛
- [ ] 全量禁网 pytest 全绿、`check_redlines.py` 0 违规、`test_docs_links.py` 全绿
- [ ] 回写完成（§7）

## 7. 实现合入后的回写清单

- `docs/analysis/longdoc-vs-hybrid-benchmark.md`：新增分析报告（LB5），登记 `docs/MOC.md` 分区索引与谱系表本行「后续」列。
- [pageindex-followups_backlog.md](../backlog/pageindex-followups_backlog.md)：「PDF 题无区分度」一项注明由本规格 Suite A 承接及结论；补记 PI0.6 Hybrid 路未经精排的实证（§1.3 #3），原型脚本本身不改。
- `docs/reference/USAGE_GUIDE.md`：如需长期复跑，增补评测脚本用法与门控开关（LB5 决定）。
- 根目录 `README.md` 与 `docs/MOC.md`：规格状态随进度回填（不写进 `AGENTS.md`）。

## 8. 隐私与许可证注记

- **外部语料**：SEC 10-K 是公开披露文件，但官方仓库无 `LICENSE`；原始 PDF、`questions.json` 及其衍生全文只放 gitignored `cache/benchmarks/`，归档报告只含聚合指标与脱敏误差摘要。
- **外发边界**：门控运行会把语料与问题经 sidecar 与 `AnswerGenerator` 发往配置的 LLM 端点，并把回答与证据发往 Judge 端点（新增外发对象，D4 终裁时明确服务商）。Suite B 的中文长 MD 是个人笔记，外发边界与生产 LongDoc / Chat 一致；归档遵循 RMU0 `cache/rmu0/` 先例，不落原始私有片段与个人路径。
- **开关策略**：默认不触网；只有显式设置 `RAG_BENCHMARK_LIVE=1` 才调用真实服务，LB4 / LB6 另需用户预算确认（D7）。

## 9. 变更记录

- 2026-12-04：草案（会话调研整理）。
- 2026-12-04：v0.1 立项为规格（单文件晋升），按立项评审意见修订，见 §1.3。
- 2026-12-05：LB0 前置决策终裁回填 §1.4（D2-a 仓库默认基线 / D3-a 2024 单横截面 / D4 Judge 为 OpenCode 订阅 `glm-5.3-flash`、采信门槛 0.85 / D5 每组每题 ×3 轮 / D6-b Suite B 剔除 1.7 MB 文件及 17 题）；Phase 1 题量 67 → 50。
- 2026-12-05：LB1 交付（题集 + 语料 + 双边入库 + 一致性检查 PASS + 成本实测回填 §3.8）。期间实证并修复「裸页码 chunk 被 ChunkRefiner 清空致整文件摄取失败」缺陷（pipeline transform 后过滤空 chunk + 单测，ingestion-empty-content-guard 台账已记录，该提案其余项仍待立项）。
