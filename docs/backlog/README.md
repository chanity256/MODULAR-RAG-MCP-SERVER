# 候选功能（backlog/）

存放**待选功能**的提案与**遗留事项台账**：已有初步想法、但尚未立项排期。

## 约定

- 每个候选功能一个文档，命名 `<kebab-case>_backlog.md`（如 `graph-rag_backlog.md`）。
- 文档内容建议至少回答三个问题（对齐 [FUTURE_OPTIMIZATION_ROADMAP 第 10 章](../reference/FUTURE_OPTIMIZATION_ROADMAP.md)的决策原则）：
  1. 它解决了哪个已经观察到的问题？
  2. 是否有更简单、改动更小的方案？
  3. 如何通过测试、指标或用户流程确认它确实有效？
- 尚无法回答上述三问的，只在此目录以草案形式记录，不进入排期。
- 文件头写「起源：<链接>」，说明想法来自哪份分析、路线图条目或冻结规格。
- **晋升路径**（默认单文件晋升）：立项时把提案 `git mv` 到 [specs/](../specs/) 并改写为规格（先纯移动提交，再改写提交；格式对齐 frozen/ 中 SIRCHMUNK / WEBUI_CHAT / LOGGING 先例），三问答案并入规格第 1 章「决策依据」。例外：
  - 多个提案合并进一个规格，或规格大幅推翻提案时，原提案立项时即移入 [frozen/](../frozen/) 存为 `*_backlog_frozen.md`（不参与编号），规格引用它作决策依据。
  - 提案只有一部分被某规格承接时（如 OBSIDIAN M1/M2 → IR7），本文档留在此目录，删去已移交内容的细节，并在文件头记录移交去向。
- 冻结规格的遗留事项新建 `<topic>-followups_backlog.md` 台账，不写回冻结文档。
- 文档离开本目录（立项、存档）后，从下方「当前候选」表移除；历史谱系见 [MOC 文档谱系](../MOC.md#文档谱系)。

## 当前候选

只列本目录下实际存在的文档。

| 文档 | 一句话说明 |
|------|-----------|
| [OBSIDIAN_RAG_SPEC_backlog.md](OBSIDIAN_RAG_SPEC_backlog.md) | Obsidian Vault RAG 扩展规格（V 系列；M1/M2 Markdown 摄取已移交 INGESTION_ROBUSTNESS_SPEC 阶段 IR7，剩余 M3/M4 待排期） |
| [sirchmunk-extension-followups_backlog.md](sirchmunk-extension-followups_backlog.md) | Sirchmunk SX 规格遗留事项台账：明确不做（llm_fallback 等 5 项；evolver 随 KE 系列收口，负结果已记回本台账）、实验负结果存档（编译 GX 不通过；复用经 KE2 补充数据后维持关闭）、已知缺陷与候选池（流式线程泄漏等 7 项） |
| [mode-router-followups_backlog.md](mode-router-followups_backlog.md) | 检索模式路由器（MR）规格遗留事项台账：#1 同一问题集合 auto 与人工三选一对比记表（延后）；#2 接入 Jev（已决议不接入，2026-11-19，仅留档）；#3 接入本地微调模型（待端点） |
| [pageindex-followups_backlog.md](pageindex-followups_backlog.md) | PageIndex 树检索（PI）规格遗留事项台账（PI0 收口 2026-11-23 起）：决议与已知限制 5 项（PDF 题无区分度、agentic_deep/pdf 无效路等）、上游 issue 草稿 3 份（401→500、DEEP PDF 证据恒空、DocStore 不去重）、产品缺陷候选池 2 项（摄取空文本防护、Chroma `images` 空 list 校验）、可选优化（flash 混合建树，裁决维持 submit 基线）、PI2 代码审查遗留（PI2.1 批次待排期：孤儿派生 PDF 无 GC、`API_VERSION` 双份、plan 笔误；安全/契约类 3 项已随审查修复）、PI3 代码审查遗留（`_positive_int` 闭包去重，待排期） |
| [ocr-followups_backlog.md](ocr-followups_backlog.md) | 扫描件 PDF OCR 兜底（OCR）规格遗留事项台账（冻结 2026-11-29）：已知局限 4 项（书法体/手写识别超范围（CER 终裁 35.59% 记局限）、多栏阅读顺序交替、sidecar 关停 SIGSEGV、load 进度停留）、候选池 4 项（Captioner 去重、ingest 汇总单列与自动补跑、--manage-sidecar 托管（已移交 [22 MS 冻结规格](../frozen/22_MULTI_SIDECAR_MANAGEMENT_SPEC_frozen.md)）、分批进度回调） |
| [retrieval-trace-mining_backlog.md](retrieval-trace-mining_backlog.md) | 检索 Trace 挖掘管线提案（草案）：从 `logs/traces/` 与 `chat_sessions.db` 提取「问题 → 回答 → 所选检索模式」，作 MODE_ROUTER 标注集扩充 / 持续校准数据源；六个待研究问题未立项 |
| [ingestion-empty-content-guard_backlog.md](ingestion-empty-content-guard_backlog.md) | 摄取异常内容前置防护提案（草案，机器起草 2026-11-23 待人工核实）：Chroma 空 list metadata（`images` / `heading_outline`）store 阶段失败互证 PI 台账候选池 #2，最小修复点 `_chroma_safe_value`；空文本防护（候选池 #1）关联待裁决（已由下行草案承接） |
| [ingestion-empty-text-chunk-guard_backlog.md](ingestion-empty-text-chunk-guard_backlog.md) | 摄取空文本 chunk 前置防护提案（草案，机器起草 2026-11-30 待人工核实）：MD 摄取空文本 chunk（`texts[17] must be non-empty string`）embed 阶段失败互证 PI 台账候选池 #1，embed 前置校验/切分侧丢弃两个候选面，与同族 store 阶段草案协调待人工 triage |
| [team-multiuser-readiness_backlog.md](team-multiuser-readiness_backlog.md) | 团队化多用户共用改造提案（草案，机器起草 2026-11-30 待人工裁决）：5-10 人团队共用的差距实证（全局单 token、会话/collection 无归属、单 worker 无容器化、LLM 无限流无账本）与 T1（容器化 + per-user 鉴权 + 会话归属 + sidecar 托管对齐（已移交 [22 MS 冻结规格](../frozen/22_MULTI_SIDECAR_MANAGEMENT_SPEC_frozen.md)））/ T2（collection ACL + 用量限流 + 指标审计）/ T3（MCP HTTP 化 + 存储服务化，按触发条件后置）分期建议 |
| [local-workspace-rename_backlog.md](local-workspace-rename_backlog.md) | 本地工作目录改名与环境修复提案（草案，2026-12-01 待人工裁决；承接 [23 RN 冻结规格](../frozen/23_SWITCHYARD_RENAME_SPEC_frozen.md) §2.2「本地目录名不动」）：6 项受影响面实查（4 venv 绝对路径、SD4 两 automation 旧路径 + 旧仓库 URL 的 RN7 漂移、Factory worktree、IDE 会话、运行时路径无需处理、origin 不动）与 A/B/C 三方案对比（建议 C：改名 + 重建 venv + 顺带修正 automation 漂移），WR 前缀建议 |
