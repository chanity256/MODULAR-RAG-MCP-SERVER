# Switchyard（调车场）

> 一个可插拔、可观测的模块化 RAG（检索增强生成）服务框架，通过 MCP（Model Context Protocol）协议对外暴露工具接口，支持 Copilot / Claude 等 AI 助手直接调用。同时也是一份专为**大模型相关岗位学习与面试求职**设计的实战项目与配套教学资源。

---

## 📖 目录

- [项目概述](#-项目概述)
- [分支说明](#-分支说明)
- [快速开始](#-快速开始)
- [运行手册（10 分钟跑通全链路）](#️-运行手册10-分钟跑通全链路)

### 📚 开发文档（docs/）

| 目录 | 内容 |
|------|------|
| [docs/frozen/](docs/frozen/) | 已冻结文档：[01_DEV_SPEC_frozen.md](docs/frozen/01_DEV_SPEC_frozen.md)（主规格，架构参考）、[03_SIRCHMUNK_INTEGRATION_SPEC_frozen.md](docs/frozen/03_SIRCHMUNK_INTEGRATION_SPEC_frozen.md)（S 系列）、[05_SIRCHMUNK_EXTENSION_SPEC_frozen.md](docs/frozen/05_SIRCHMUNK_EXTENSION_SPEC_frozen.md)（SX 系列，Sirchmunk 能力补齐，已收口）、[04_INGESTION_ROBUSTNESS_SPEC_frozen.md](docs/frozen/04_INGESTION_ROBUSTNESS_SPEC_frozen.md)（IR 系列，IR0–IR7 已交付收口：摄取健壮性 + Markdown 摄取）、[06_WEBUI_CHAT_SPEC_frozen.md](docs/frozen/06_WEBUI_CHAT_SPEC_frozen.md)（WC 系列，WebUI + Chat，已收口）、[07_LOGGING_SPEC_frozen.md](docs/frozen/07_LOGGING_SPEC_frozen.md)（LG 系列，日志分层与按日切分，已收口）、[08_WEBUI_PARITY_SPEC_frozen.md](docs/frozen/08_WEBUI_PARITY_SPEC_frozen.md)（WP 系列，WebUI 双轨遗留差异收口，已收口）、[09_WEBUI_SIDECAR_SPEC_frozen.md](docs/frozen/09_WEBUI_SIDECAR_SPEC_frozen.md)（WS 系列，sidecar 托管编排 + Playground Deep 进度日志，已收口）、[10_STREAMLIT_RETIREMENT_SPEC_frozen.md](docs/frozen/10_STREAMLIT_RETIREMENT_SPEC_frozen.md)（SR 系列，Streamlit 退役，已收口）、[11_CHAT_MODE_COLORS_SPEC_frozen.md](docs/frozen/11_CHAT_MODE_COLORS_SPEC_frozen.md)（CMC 系列，Chat 模式选择器选中态按模式着色：黄 / 绿 / 蓝，兼顾明暗双模式文字对比度，已收口）、[12_EVALS_READ_DISCIPLINE_SPEC_frozen.md](docs/frozen/12_EVALS_READ_DISCIPLINE_SPEC_frozen.md)（ERD 系列，agent evals 读纪律：read_guard 先读后改守卫，evals 通过用例 1/5 → 4/5，已收口）、[13_SIRCHMUNK_KNOWLEDGE_EVOLUTION_SPEC_frozen.md](docs/frozen/13_SIRCHMUNK_KNOWLEDGE_EVOLUTION_SPEC_frozen.md)（KE 系列，Sirchmunk 知识演化与复用，已收口：演化启动器 + 成对实验收口，**演化未带来改写复用收益，默认保持关闭**，KE4 上游 PR 未触发）、[14_AGENTIC_UPLOAD_ROOTS_SPEC_frozen.md](docs/frozen/14_AGENTIC_UPLOAD_ROOTS_SPEC_frozen.md)（AR 系列，agentic 检索覆盖 Web UI 上传目录：白名单追加 `./data/uploads` + 入口预建 + 删除联动清理源文件，AR0–AR4 已收口，遗留已晋升为 AC 规格）、[15_MODE_ROUTER_SPEC_frozen.md](docs/frozen/15_MODE_ROUTER_SPEC_frozen.md)（MR 系列，检索模式路由器：Web UI Chat 新增 `auto` 模式，决策模型定档、失败回退；首期接入 Cloudflare Clef，MR0–MR5 已收口冻结（2026-11-19），MCP 侧不做，遗留见 MR 台账）、[16_ROOT_ANCHOR_SPEC_frozen.md](docs/frozen/16_ROOT_ANCHOR_SPEC_frozen.md)（RA 系列，项目根锚定：相对数据路径与 agentic 白名单按项目根而非启动目录 CWD 解析（`RAG_PROJECT_ROOT` 可覆盖），修复仓库外启动时 agentic 检索静默失效，RA0–RA5 已收口冻结（2026-11-20））、[17_EVALS_JUDGE_RELIABILITY_SPEC_frozen.md](docs/frozen/17_EVALS_JUDGE_RELIABILITY_SPEC_frozen.md)（EJR 系列，agent evals 判据可靠性：qatester 判据⑥误报收紧 + fixture 卫生，已交付并经冒烟验证（run 44750104692：qatester 3/3 通过、判据⑥ 0 失败），EJR0–EJR1 已收口冻结（2026-11-21），EJR2 归因对照门控未触发）、[18_AGENTIC_COLLECTION_ISOLATION_SPEC_frozen.md](docs/frozen/18_AGENTIC_COLLECTION_ISOLATION_SPEC_frozen.md)（AC 系列，agentic 检索按 collection 隔离：历史表定界 `paths` + MCP/Chat/Playground collection 透传 + 第三路白名单修复 + 同名上传 409，AC0–AC7 已收口冻结（2026-11-21），AC7 真实 sidecar 冒烟通过）、[02_ACCEPTANCE_GAPS_frozen.md](docs/frozen/02_ACCEPTANCE_GAPS_frozen.md)、[19_PAGEINDEX_TREE_RETRIEVAL_SPEC_frozen.md](docs/frozen/19_PAGEINDEX_TREE_RETRIEVAL_SPEC_frozen.md)（PI 系列，PI0–PI7 已收口冻结 2026-11-25：独立 venv sidecar + Chat longdoc 第五检索模式 + pageindex_sync 对账同步，任务表 17/17 / 验收清单 10/10，遗留见 pageindex-followups 台账）、[20_CROSS_ENCODER_RERANKER_SPEC_frozen.md](docs/frozen/20_CROSS_ENCODER_RERANKER_SPEC_frozen.md)（CER 系列，本地 Cross-Encoder 精排生效，CER1–CER4 已收口冻结 2026-11-27：scorer 适配层 + 工厂默认惰性装配 + 可选依赖组 `rerank` + 门控冒烟）、[21_PDF_SCAN_OCR_FALLBACK_SPEC_frozen.md](docs/frozen/21_PDF_SCAN_OCR_FALLBACK_SPEC_frozen.md)（OCR 系列，扫描件 PDF 逐页 OCR 兜底，OCR0–OCR5 已收口冻结 2026-11-29：独立 venv PaddleOCR sidecar + `PdfLoader` 逐页回填 + 默认降级/可选严格失败 + CER 印刷正文 2.47% 达标，遗留见 ocr-followups 台账）、[22_MULTI_SIDECAR_MANAGEMENT_SPEC_frozen.md](docs/frozen/22_MULTI_SIDECAR_MANAGEMENT_SPEC_frozen.md)（MS 系列，多 sidecar 托管编排，MS0–MS4 已收口冻结 2026-11-30：`--manage-sidecar` 托管全部已启用 sidecar + `--sidecars` 子集 + D7 启动中途中断回收 + 门控冒烟 6/6，验收清单 10/10）、[23_SWITCHYARD_RENAME_SPEC_frozen.md](docs/frozen/23_SWITCHYARD_RENAME_SPEC_frozen.md)（RN 系列，项目改名 Switchyard（调车场），RN0–RN7 已收口冻结 2026-12-01：纯标识层替换 + fork rename 切 SSH + skills/steering 同步，任务表 7/7，旧名保留白名单见其 §2.2）、[24_RERANKER_MULTILINGUAL_UPGRADE_SPEC_frozen.md](docs/frozen/24_RERANKER_MULTILINGUAL_UPGRADE_SPEC_frozen.md)（RMU 系列，Reranker 中文/多语适配与输入长度治理，RMU0–RMU3 已收口冻结 2026-12-03：默认精排模型切换 `bge-reranker-v2-m3`（D1 终裁，中文 MRR 0.962 vs MiniLM 0.291）+ `rerank.extra.max_length` 透传 + 默认配置 `top_m=10` / `max_length=1024` + 门控冒烟中英文 sanity 与 `max_length` 生效断言，任务表 4/4 / 验收清单 8/8） |
| [docs/specs/](docs/specs/) | 开发中规格：[AI_NATIVE_SDLC_SPEC.md](docs/specs/AI_NATIVE_SDLC_SPEC.md)（SD 系列，AI-Native SDLC 流程升级：CI 门、AI review、evals、定时闭环、过程度量、skill 单一来源；承接 ci-pipeline 提案。已交付：SD0 前置决策与 baseline 合入（main 已开分支保护，python / frontend 为 required checks）；SD1 CI 门（禁网 pytest + `check_redlines.py` 红线脚本 + CODEOWNERS，故意违规 PR 已实证拦截）；SD2 review 规则与自动 review 接入（验收进行中）；SD3a QA 用例与 pytest 对照补测；SD3b agent evals（判据与运行器 + `agent-evals.yml` + 基线校准 + test-file 保护 hook）；SD4 定时闭环（两个本机周度 automation：followups 扫描 / QA 离线回归，已 active）；SD5 过程度量基线；SD6 skill 单一来源 + per-task plan + PR 化；SD7 规格结构校验。收口计划：2026-11-23 SD4 第二次运行判定后收口（SD8），届时未满足的门控 / 可选项移入派生台账）、[LOCAL_WORKSPACE_RENAME_SPEC.md](docs/specs/LOCAL_WORKSPACE_RENAME_SPEC.md)（WR 系列，本地工作目录改名与环境修复：目录改名 Switchyard + canonical 路径重建 4 个 venv + SD4 automation / 测试基线修复 + 三 sidecar 分端验收，v0.2 可执行性修订 2026-12-01，执行前需 D1 用户批准）、[LONGDOC_HYBRID_BENCHMARK_SPEC.md](docs/specs/LONGDOC_HYBRID_BENCHMARK_SPEC.md)（LB 系列，LongDoc 与 Hybrid Search 生产对比评测：独立门控脚本 + 四对照组 + 四层指标，v0.1 立项 2026-12-04，LB0 前置决策待终裁，真实运行前须用户预算确认） |
| [docs/analysis/](docs/analysis/) | 分析与规划：[MICROSERVICES_ANALYSIS.md](docs/analysis/MICROSERVICES_ANALYSIS.md)、[SIRCHMUNK_CAPABILITY_GAP_ANALYSIS.md](docs/analysis/SIRCHMUNK_CAPABILITY_GAP_ANALYSIS.md)、[SIRCHMUNK_WEBUI_CHAT_REUSE_ANALYSIS.md](docs/analysis/SIRCHMUNK_WEBUI_CHAT_REUSE_ANALYSIS.md)（WebUI/Chat 复用分析）、[WEBUI_PARITY_AUDIT.md](docs/analysis/WEBUI_PARITY_AUDIT.md)（Streamlit ↔ Web UI 七页双轨等价核验）、[STORAGE_SCALING_ANALYSIS.md](docs/analysis/STORAGE_SCALING_ANALYSIS.md)、[MCP_PROTOCOL_LAYER_ANALYSIS.md](docs/analysis/MCP_PROTOCOL_LAYER_ANALYSIS.md)（MCP 协议层 vs 官方 SDK 对比）、[process-metrics.md](docs/analysis/process-metrics.md)（过程度量基线） |
| [docs/backlog/](docs/backlog/) | 候选功能与待开发规格（文件命名固定带 `_backlog` 后缀）：[OBSIDIAN_RAG_SPEC_backlog.md](docs/backlog/OBSIDIAN_RAG_SPEC_backlog.md)、[sirchmunk-extension-followups_backlog.md](docs/backlog/sirchmunk-extension-followups_backlog.md)（SX 规格遗留事项台账）、[retrieval-trace-mining_backlog.md](docs/backlog/retrieval-trace-mining_backlog.md)（检索 Trace 挖掘管线提案，草案）、[ingestion-empty-content-guard_backlog.md](docs/backlog/ingestion-empty-content-guard_backlog.md)（摄取异常内容前置防护提案，草案）、[ingestion-empty-text-chunk-guard_backlog.md](docs/backlog/ingestion-empty-text-chunk-guard_backlog.md)（摄取空文本 chunk 前置防护提案，草案）、[team-multiuser-readiness_backlog.md](docs/backlog/team-multiuser-readiness_backlog.md)（团队化多用户共用改造提案，草案）等（webui-parity-followups 台账已晋升为 [10_STREAMLIT_RETIREMENT_SPEC_frozen.md](docs/frozen/10_STREAMLIT_RETIREMENT_SPEC_frozen.md)；ci-pipeline 提案已并入 [AI_NATIVE_SDLC_SPEC.md](docs/specs/AI_NATIVE_SDLC_SPEC.md) 并存档；pdf-scan-ocr-fallback 提案已晋升并冻结为 [21_PDF_SCAN_OCR_FALLBACK_SPEC_frozen.md](docs/frozen/21_PDF_SCAN_OCR_FALLBACK_SPEC_frozen.md)，遗留见 [ocr-followups_backlog.md](docs/backlog/ocr-followups_backlog.md)） |
| [docs/reference/](docs/reference/) | 使用参考：[USAGE_GUIDE.md](docs/reference/USAGE_GUIDE.md)（速查手册）、[AI_NATIVE_SDLC_REFERENCE.md](docs/reference/AI_NATIVE_SDLC_REFERENCE.md)（AI-Native SDLC 参考手册：流程图 + 工具 / 文档准备清单）、[FUTURE_OPTIMIZATION_ROADMAP.md](docs/reference/FUTURE_OPTIMIZATION_ROADMAP.md)（优化路线图） |

---

## 🏗️ 项目概述

### 这个项目是什么

本项目将 RAG 面试中最常见的核心环节——**检索（Hybrid Search + Rerank）**、**多模态视觉处理（Image Captioning）**、**RAG 评估（Ragas + Custom）**、**生成（LLM Response）**——以及当下热门的应用协议 **MCP（Model Context Protocol）** 串联为一个完整的、可运行的工程项目。

**项目的一大亮点是极易适配到你自己的业务中**。得益于全链路可插拔架构，你可以快速将它结合到自己已有的项目里，无论你的背景和需求如何，都能找到适合自己的使用方式。具体的使用策略会在后文 [谁适合用这个项目 & 怎么用](#-谁适合用这个项目--怎么用) 中详细展开。

### 不只是项目，更是一整套思路

**比这个项目本身更有价值的，是它背后蕴含的一整套工程化思路**：

- 如何编写 **DEV_SPEC**（开发规格文档）来驱动开发
- 如何用 **Skill** 基于 Spec 自动完成代码编写
- 如何用 **Skill** 进行自动化测试、打包、环境配置
- 如何基于可插拔架构进行扩展（比如扩展到 Agent）

**学会了思路，你可以自己做全新的项目和扩展**。以上每一步的具体做法、设计思路，在笔记中都有对应的视频讲解，建议配合观看。

### 核心能力一览

| 模块 | 能力 | 说明 |
|------|------|------|
| **Ingestion Pipeline** | PDF → Markdown → Chunk → Transform → Embedding → Upsert | 全链路数据摄取，支持多模态图片描述（Image Captioning） |
| **Hybrid Search** | Dense (向量) + Sparse (BM25) + RRF Fusion + Rerank | 粗排召回 + 精排重排的两段式检索架构 |
| **MCP Server** | 标准 MCP 协议暴露 Tools | `query_knowledge_hub`、`list_collections`、`get_document_summary` |
| **Web UI** | FastAPI + Next 静态导出，单端口托管（主界面） | Chat（多轮对话 + 有据回答）+ 七个管理页：Overview / Data Browser / Ingestion Manager / Ingestion Traces / Query Traces / Evaluation / Query Playground |
| **Evaluation** | Ragas + Custom 评估体系 | 支持 golden test set 回归测试，拒绝"凭感觉"调优 |
| **Observability** | 全链路白盒化追踪 | Ingestion 与 Query 两条链路的每一个中间状态透明可见 |
| **Skill 驱动全流程** | 从编写到测试、打包、配置一键完成 | auto-builder / qa-tester / package / setup 等 Skill 覆盖完整开发生命周期（笔记中每个 Skill 的使用和设计思路均有讲解，请参考配套视频） |

### 技术亮点

**🔌 全链路可插拔架构**：LLM / Embedding / Reranker / Splitter / VectorStore / Evaluator 每一个核心环节均定义了抽象接口，支持"乐高积木式"替换，通过配置文件一键切换后端，零代码修改。

**🔍 混合检索 + 重排**：BM25 稀疏检索解决专有名词精确匹配 + Dense Embedding 解决同义词语义匹配，RRF 融合后可选 Cross-Encoder / LLM Rerank 精排，平衡查全率与查准率。

**🖼️ 多模态图像处理**：采用 Image-to-Text 策略，利用 Vision LLM 自动生成图片描述并缝合进 Chunk，复用纯文本 RAG 链路即可实现"搜文字出图"。

**📡 MCP 生态集成**：遵循 Model Context Protocol 标准，可直接对接 GitHub Copilot、Claude Desktop 等 MCP Client，零前端开发，一次开发处处可用。

**📊 可视化管理 + 自动化评估**：Web UI（FastAPI + Next）提供完整的数据管理、链路追踪与 Chat 能力，集成 Ragas 等评估框架，建立基于数据的迭代反馈回路。

**🧪 三层测试体系**：Unit / Integration / E2E 分层测试，覆盖独立模块逻辑、模块间交互、完整链路（MCP Client / Web UI）。

**🤖 Skill 驱动全流程**：内置 auto-builder（自动编码）、qa-tester（自动测试）、package（清理打包）、setup（一键配置）等 Agent Skill，覆盖从代码编写到测试、打包、部署的完整开发生命周期。每个 Skill 的使用方法和设计思路在笔记的项目部分均有讲解视频，可参考学习。

> 📖 详细架构设计、模块说明和任务排期请参阅 [docs/frozen/01_DEV_SPEC_frozen.md](docs/frozen/01_DEV_SPEC_frozen.md)（全部开发文档索引见 [docs/MOC.md](docs/MOC.md)）

---

## 📂 分支说明

本项目提供三个分支，面向不同使用场景，请根据自身需求选择：

### `main` — 最干净的完整代码

- 始终只有 **1 个 commit**，包含项目的最新完整代码
- **适合人群**：
  - 想要快速体验项目完整功能的同学
  - 时间紧迫，想要快速拿到一个项目去面试、跳过中间开发过程的同学
  - 想要直接在该项目基础上做二次扩展的同学
- **使用方式**：克隆后直接运行 Setup Skill 即可体验

### `dev` — 保留完整开发记录

- 代码与 `main` 完全一致，但保留了完整的 commit 历史
- 记录了从零开始逐步构建的每一步过程，包含大量中间节点
- **适合人群**：想了解项目是如何一步步从零搭建起来的同学，可以通过 commit 历史回溯开发思路

### `clean-start` — 干净起点，从零开始

- 仅包含工程骨架（Agent Skills + DEV_SPEC），所有任务进度清零
- 保留了完整的 Skill 配置，可以使用 Agent 辅助开发
- **适合人群**：
  - 时间充分、想要从头开发的同学（**强烈建议**）
  - 想要体验完整工作流的同学：写 Spec → 拆任务 → 写代码 → 写测试 → 迭代优化
  - 甚至可以基于自己的理解重新设计架构，用自己的思路实现，深度理解每一个模块
  - 使用我们讲的所有对应思路（Spec 驱动开发、测试先行、可插拔架构等）来完成整个项目
- **核心理念**：整个项目的代码编写是 **让 AI 基于 DEV_SPEC 来自动完成的**，你自己不需要手写代码。AI 通过 Skill 读取 Spec 中的任务定义、架构设计和接口规范，自动生成符合规格的代码。这个思路请参考笔记对应视频讲解：**5.1 项目 Skills 使用：如何让 AI 使用 Skill 遵循 DEV_SPEC 完成代码**。

---

## 🚀 快速开始

### 1. 克隆项目

```bash
git clone <repo-url>
cd Switchyard
```

### 2. 一键配置（Setup Skill）

本项目提供了 **Setup Skill** 一键完成所有环境配置，包括：Provider 选择 → API Key 配置 → 依赖安装 → 配置文件生成 → Dashboard 启动。

在 VS Code 中打开项目，通过 Copilot / Claude 对话框输入：

```
setup
```

Agent 会自动引导你完成全部配置流程。

> 💡 如果不熟悉 Skill 的使用方式，请观看配套笔记中的 **Setup Skill 使用讲解视频**。

---

## 🛠️ 运行手册（10 分钟跑通全链路）

> 本节面向想手动跑通 **ingest → query → dashboard → evaluate** 全流程的用户。以下所有命令均在仓库根目录执行，需先激活虚拟环境：
>
> ```bash
> # macOS / Linux
> source .venv/bin/activate
> # Windows (PowerShell)
> .\.venv\Scripts\Activate.ps1
> ```

### 1. 安装依赖

```bash
pip install -r requirements.txt
# 或
pip install -e .
```

### 2. 配置 API Key

编辑 `config/settings.yaml`（或使用环境变量），至少配置：

- `embedding`: provider（openai / azure / ollama）+ `api_key` + `model`
- `llm`: provider + `api_key`（仅在使用 LLM 增强 / LLM Rerank / Ragas 时必需）

```yaml
embedding:
  provider: openai
  model: text-embedding-3-small
  api_key: ${OPENAI_API_KEY}   # 支持环境变量占位符
```

> 想完全离线运行？把 `embedding.provider` 换成 `ollama` 并本地部署 `nomic-embed-text` 即可。

### 3. 首次摄取

把文档放入 `data/documents/`（或任意目录），然后：

```bash
python scripts/ingest.py --path data/documents/ --collection default
# 强制重摄取（跳过增量判定）
python scripts/ingest.py --path data/documents/ --collection default --force
# 查看逐阶段进度
python scripts/ingest.py --path data/documents/ -v
```

**支持格式**：`.pdf` 开箱即用；`.md` / `.markdown` 走 MarkdownLoader（Obsidian 语法感知：frontmatter / tags / wikilinks / 笔记嵌入，图片引用落盘图片索引）；`.docx` / `.pptx` / `.xlsx` / `.html` 走 markitdown，需额外安装可选依赖 `pip install '.[ingest-formats]'`（未安装时这些文件在 load 阶段失败并给出安装提示）。摄取 Obsidian 库时，`.obsidian/`、`.trash/`、`templates/` 目录默认被排除（`ingestion.source_filters` 可定制，见 [04_INGESTION_ROBUSTNESS_SPEC_frozen.md](docs/frozen/04_INGESTION_ROBUSTNESS_SPEC_frozen.md) 3.8，承接自 [OBSIDIAN_RAG_SPEC_backlog](docs/backlog/OBSIDIAN_RAG_SPEC_backlog.md) M1/M2）。

**增量与版本替换**：按 `(source_path, collection)` 判定，同一文件可分别摄取到不同 collection；文件内容变更后重摄取会先清理旧版本的 chunk / BM25 / 图片，不留残留。

**同步与重试模式**（`--sync` / `--prune` / `--retry-failed` 三者互斥）：

```bash
# 目录与存储对比：摄取新增/修改文件，清理磁盘上已删除的文档
python scripts/ingest.py --path data/documents/ --collection default --sync
# 只清理已删除的文档，不摄取
python scripts/ingest.py --path data/documents/ --collection default --prune
# 只打印计划（new / modified / unchanged / deleted / stale），不写任何存储；必须配合 --sync 或 --prune
python scripts/ingest.py --path data/documents/ --collection default --sync --dry-run
# 重跑该集合历史中失败的文件（--path 可省略，给出时限定范围）
python scripts/ingest.py --collection default --retry-failed
```

`--force` 不能与 `--sync` / `--prune` 同用。退出码：`0` 全部成功或跳过；`1` 有文件失败；`2` 用法或配置错误。

摄取产物：Chroma 向量库（`data/db/chroma/`）、BM25 索引（`data/db/bm25/`）、图片索引（`data/db/image_index.db`）、摄取历史（`data/db/ingestion_history.db`，表 `ingestion_history_v2`；首次打开旧库时自动迁移，旧表改名为 `ingestion_history_legacy_backup` 保留）。设计细节见 [04_INGESTION_ROBUSTNESS_SPEC_frozen.md](docs/frozen/04_INGESTION_ROBUSTNESS_SPEC_frozen.md)。

### 4. 查询验证

```bash
python scripts/query.py --query "如何配置 Azure？" --verbose
python scripts/query.py --query "bm25 scoring" --collection default --top-k 5
python scripts/query.py --query "部署密钥" --no-rerank   # 跳过精排
```

### 5. 启动 MCP Server（stdio）

```bash
PYTHONPATH=src python -m mcp_server.server
```

Server 通过 stdin/stdout 收发 JSON-RPC（MCP 2025-06-18），暴露三个 tools：`query_knowledge_hub`、`list_collections`、`get_document_summary`。开启 `agentic_search.enabled` 后会多出第四个工具 `agentic_search`（见下一节）。

### 5.1 Agentic 检索（sidecar，可选）

`agentic_search` 工具把查询转发给独立进程中的 [sirchmunk](https://github.com/modelscope/sirchmunk)（无索引 Agentic 检索：rg/rga 词法召回 + LLM 迭代探索），与 Dense + BM25 主链路互补，不替换它。sirchmunk 装在独立 venv 里，主项目 venv 永远不 import 它，只通过 HTTP 调用 `POST /api/v1/search`。完整设计与注意事项见 [`docs/frozen/03_SIRCHMUNK_INTEGRATION_SPEC_frozen.md`](docs/frozen/03_SIRCHMUNK_INTEGRATION_SPEC_frozen.md)。

**启动 sidecar**

```bash
brew install ripgrep ripgrep-all                     # 必须预装 rg / rga（否则 sirchmunk 会自行从 GitHub 下载）
bash scripts/sirchmunk/setup_venv.sh                 # 独立 venv + 锁定上游 commit b314e11
cp scripts/sirchmunk/env.example .env-sirchmunk      # 填入 LLM_API_KEY / SIRCHMUNK_API_TOKEN 等
bash scripts/sirchmunk/start_sidecar.sh              # 绑定 127.0.0.1:8584 + Bearer 鉴权
bash scripts/sirchmunk/preflight.sh                  # 健康检查：rg / rga / /api/v1/search/status
```

sirchmunk 只支持 OpenAI 兼容的 LLM 端点（无原生 Azure）。

**主项目配置**（`config/settings.yaml`）

```yaml
agentic_search:
  enabled: true
  base_url: http://127.0.0.1:8584
  api_token: ${SIRCHMUNK_API_TOKEN}   # 与 sidecar 使用同一 token
  mode: FAST                          # DEEP 单次可达数十秒，需同时设置 allow_deep: true
  allowed_roots: [./data/documents, ./data/uploads]   # enabled 时必须非空；uploads 为 Web UI 上传目录（AR1）
  denied_substrings: [.env, .git, data/db]
```

**白名单与隐私（AR 系列）**：`./data/uploads`（Web UI 上传目录）默认在白名单内——agentic 检索可覆盖上传文件，命中内容会经 sidecar 发给外部 LLM，不需要就从 `allowed_roots` 移除；进程入口会自动预建 `data/` 下的白名单根，白名单相对根与数据路径按「项目根」解析（环境变量 `RAG_PROJECT_ROOT` 优先、否则按代码位置推导），可从任意目录启动；Web UI 删除文档时，上传目录内的源文件在无其他 collection 引用时会一并删除（响应 `source_file_removed`）。collection 隔离（AC 系列）：带 `collection` 的 agentic 检索把检索起点收窄到该 collection 的摄取历史文件集（收窄检索起点与引用，不是安全边界，答案文本仍按不可信处理）；同名上传被摄取历史引用且内容不同时 `POST /uploads` 返回 409 `upload_name_in_use`。详见 [USAGE_GUIDE 4.4](docs/reference/USAGE_GUIDE.md)。

**工具参数**：`query`（必填）、`mode`（FAST / DEEP）、`paths`（可选，缺省为 `allowed_roots`）、`collection`（可选，与 `paths` 互斥：按摄取历史把检索起点定界到该 collection 的文件集，返回的证据与引用文件同样限定在定界集内，空集零证据返回——AC 系列）、`top_k`。返回带出处的答案与证据片段；证据不含页码（`page` 恒为空）。

**安全边界**：sirchmunk 的 `paths` 参数本身不是安全边界（其 ReAct `file_read` 可读任意绝对路径）。本项目用 PathGuard 做两层防护：调用前校验 `paths`，越出白名单或命中 `denied_substrings` 直接返回 `-32602`；调用后丢弃白名单外的证据。sidecar 只应监听 127.0.0.1，并始终开启 Bearer 鉴权。sidecar 不可达时工具返回 `isError: true` 的友好提示，不影响其他工具。

**旁路对比**：`python scripts/sirchmunk/compare.py --base-url http://127.0.0.1:8584 --token "$SIRCHMUNK_API_TOKEN" --repo-root .` 用 `tests/fixtures/agentic/golden_questions.json` 逐条调用 sidecar，输出命中文件、耗时与 Token 用量表（真实 LLM 调用，产生费用）。

**Agentic 第三路（HybridSearch 可选路由，S2，默认关闭）**：除独立 MCP 工具外，agentic 检索还可作为 HybridSearch 的可选第三路（Dense + BM25 + RRF + Rerank 主链路之外按条件触发）。`agentic_search.enabled` 默认为 `false`，关闭或未触发时与基线行为完全一致。关键配置（`config/settings.yaml` → `agentic_search` 节）：

- `trigger`：第三路触发策略——`tool_only`（默认，永不自动触发，只由 MCP 工具显式调用）/ `fallback`（主路信号不足时触发）/ `always`（仅实验/评估）；
- `trigger_score_threshold` / `trigger_min_results`：fallback 判定阈值（0.5 为未校准占位值，须在独立校准集上标定，禁止用评估 golden set 调参）；
- `mode` / `allow_deep` / `timeout_s` / `allowed_roots` / `denied_substrings`：与 MCP 工具共用，PathGuard fail-closed 同样适用（越权路径保留原 snippet 不抛错）。

CLI 用法：

```bash
# 查询时启用第三路并打印中间结果（触发状态/证据文件/Token/耗时）；
# enabled=false 时退出码 2 并提示改 config/settings.yaml
python scripts/query.py --query "如何配置 Azure？" --agentic --verbose

# 评估 A/B：hybrid（基线）/ agentic（纯第三路）/ hybrid+agentic（第三路注入 HybridSearch）
# source 级 hit/MRR（基于 expected_sources）与 chunk 级指标并列不混算，报告含延迟/Token 列
python scripts/evaluate.py --retrieval-mode hybrid+agentic --agentic-trigger always
```

**Dashboard 展示**：Query 追踪页基于 trace 的 `agentic_search` 阶段动态渲染（模式/Token/调用次数/证据文件列表），未启用时自然隐藏；系统总览页配置卡显示 agentic 开关与 backend。

**在线检索页（S4）**：Dashboard 导航「检索」分组 → 「在线检索」提供三模式在线查询，不写代码、不敲 CLI 也能检索。Normal / Fast / Deep 三个模式按钮默认选中 Normal；门控严格遵守 settings——Fast 需 `agentic_search.enabled: true`（否则置灰并悬停提示开启方法与 sidecar 启动），Deep 另需 `allow_deep: true`；collection 输入仅 Normal 模式显示，Deep 检索时提示「可能需要数十秒」。结果区共有 Markdown 答案与引用表（来源/页码/分数），Fast/Deep 额外展示 Agentic 答案、模式、Token、LLM 调用次数、耗时与证据文件；sidecar 不可用或参数非法以页面错误提示友好展示。每次检索自动写入 trace，可到「Query 追踪」页查看各阶段耗时。

**安全边界与默认关闭**：第三路复用 PathGuard fail-closed 防护，且 `enabled: false` 为默认口径——G0 终裁结论是本仓库自指语料上裸 rg 6/6 严格优于 sidecar，故 agentic 路默认不参与检索；是否启用由真实语料场景决定。真实 sidecar 的相关测试永不自动运行，须显式 `RAG_AGENTIC_INTEGRATION=1` 门控（见第 8 节）。

**知识簇复用与演化（SX4 / KE，默认关闭）**：sidecar 还支持知识簇复用（`SIRCHMUNK_ENABLE_CLUSTER_REUSE`，FAST 同题复用约 30 ms、0 token，改写命中取决于已存簇的语义近似度）与知识演化（`SIRCHMUNK_ENABLE_KNOWLEDGE_EVOLUTION`，经 sidecar venv 内 `evolve_launcher.py` 启动，仍为同一上游 ASGI 应用）。KE2 成对实验（675,979 token）结论：**演化未带来改写复用收益**（reword 复用命中 6/12 vs 关闭臂 6/12，Phase1 合并机制生效但未增加覆盖），两者默认均保持关闭；开启方式、实测边界与 Chat 副作用见 [USAGE_GUIDE 4.3](docs/reference/USAGE_GUIDE.md#43-配置环境变量)，完整裁决见 [KE 规格](docs/frozen/13_SIRCHMUNK_KNOWLEDGE_EVOLUTION_SPEC_frozen.md)。

**预编译与实验工具（SX3 / KE0–KE2）**：`scripts/sirchmunk/compile.sh` 可把 `README.md docs` 预编译成文档树与知识簇（SX3.2 实测本仓库自指语料无命中收益）；`corpus_snapshot.sh` 生成同 commit 逐字节可复现的不可变语料快照，`ke2_experiment.py` 为复用/演化成对实验 runner（门控运行，结果归档 `scripts/sirchmunk/ke2_results.{md,json}`），重启演化实验前先读 [KE 规格](docs/frozen/13_SIRCHMUNK_KNOWLEDGE_EVOLUTION_SPEC_frozen.md)。

### 6. 启动 Web UI（主界面）

```bash
(cd frontend && npm ci && npm run build)   # 首次或前端有改动时（Node 22）
python scripts/start_api.py --serve-ui     # http://127.0.0.1:8600
```

- `api.enabled` 默认 `false`：在 `config/settings.yaml` 设 `api.enabled: true`，或命令行追加 `--force`。
- 首页是 **Chat**（多轮对话 + RAG 有据回答，检索模式 Hybrid / Agentic (fast) / Agentic (deep)，可选开启 Auto 自动定档（MR 系列）与 Longdoc 树检索（PI 系列，默认关闭）），另有七个管理页：

| 页面 | 功能 |
|------|------|
| Query Playground | 三模式在线查询：Normal / Fast / Deep（agentic，默认关闭）、引用与 agentic 指标（Deep 无实时进度日志） |
| Overview | 组件配置卡片 + 数据资产统计 + 最近 trace 健康状态 |
| Data Browser | 文档/Chunk/图片浏览（集合筛选、关键词搜索、分页、带确认的删除） |
| Ingestion Manager | 上传文件 → 后台摄取任务（实时进度，刷新可恢复）、删除文档 |
| Ingestion Traces | 摄取历史、阶段耗时瀑布图 |
| Query Traces | 查询历史、来源筛选（hybrid / chat / agentic）、Dense/Sparse 对比、Rerank 前后变化、Chat 阶段 |
| Evaluation | 选择后端运行评估（后台任务）、指标卡片、持久化历史对比 |

- 非 loopback 访问须设环境变量 `RAG_API_TOKEN`（独立于 `SIRCHMUNK_API_TOKEN`）；前端开发模式、`api:`/`chat:` 配置、WS 帧协议、REST 路由索引、Playwright e2e 命令见 [docs/reference/USAGE_GUIDE.md 第 10 章](docs/reference/USAGE_GUIDE.md#10-web-ui-与-chat)。
- `start_api.py` 默认不托管 sidecar：用 agentic 检索时先手动 `bash scripts/sirchmunk/start_sidecar.sh`，或加 `--manage-sidecar` 由启动器自动托管**全部已启用的 sidecar**（Sirchmunk / PageIndex / OCR，拉起 / 等健康 / 退出回收；`--sidecars` 可只托管子集）。

**Longdoc 树检索（PI 系列，默认关闭）**：Chat 的第五种检索模式，面向「哪一节讲 X」「跨章节归纳」类长文档问题——文档在独立 venv 的本机 PageIndex sidecar（`127.0.0.1:8585` + Bearer）中建树索引，检索时沿树选节点返回**章节 · 行号（MD）/ 页码（PDF）级引用**，答案仍由本项目生成。代价：单次检索数十秒 + ~8K token（PI0.6 实测），建树一次性 ~200–330K token / 篇。开启三步：`bash scripts/pageindex/setup_venv.sh` 建 sidecar venv（系统需 pandoc 与 Chrome/Chromium）→ `cp scripts/pageindex/env.example .env-pageindex` 填 token 与 LLM 端点后 `bash scripts/pageindex/start_sidecar.sh` → `config/settings.yaml` 设 `tree_search.enabled: true` 并运行 `python scripts/pageindex_sync.py` 对账同步索引。**隐私注意**：同步（建树）会把该文档全文发给 sidecar 配置的 LLM 一次，检索时树结构与选中节点原文也会外发；默认关闭，启用即视为接受。完整步骤、运维与门控冒烟见 [USAGE_GUIDE 第 12 章](docs/reference/USAGE_GUIDE.md#12-longdoc-检索模式pageindex-sidecar)，设计与裁决见 [PAGEINDEX_TREE_RETRIEVAL_SPEC.md](docs/frozen/19_PAGEINDEX_TREE_RETRIEVAL_SPEC_frozen.md)。

**扫描件 PDF OCR 兜底（OCR 系列，默认关闭）**：扫描件 PDF（无文本层的页）经现有管线抽取为空文本、检索完全不可召回；开启 `ingestion.ocr.enabled` 后，满足空页触发条件的页被发给独立 venv 的本机 PaddleOCR sidecar（`127.0.0.1:8586` + Bearer）逐页识别并回填纯文本，再照常进入摄取管线（下游零改动），文本层正常的页零额外开销。推理完全在本机完成、内容不出本机；sidecar 不可用时默认降级告警不阻塞摄取（`on_error: fail` 可切严格模式）。开启三步：`bash scripts/ocr/setup_venv.sh` 建 sidecar venv → 配置 `OCR_API_TOKEN` 后 `bash scripts/ocr/start_sidecar.sh` → `config/settings.yaml` 设 `ingestion.ocr.enabled: true`。完整步骤、配置与门控冒烟见 [USAGE_GUIDE 第 14 章](docs/reference/USAGE_GUIDE.md#14-扫描件-pdf-ocr-兜底paddleocr-sidecar)，设计与裁决见 [21_PDF_SCAN_OCR_FALLBACK_SPEC_frozen.md](docs/frozen/21_PDF_SCAN_OCR_FALLBACK_SPEC_frozen.md)。

### 7. 运行评估

```bash
python scripts/evaluate.py                                   # 默认 golden set + composite 后端
python scripts/evaluate.py --evaluator custom --top-k 5      # 纯离线指标
python scripts/evaluate.py --test-set tests/fixtures/golden_test_set.json --collection default
python scripts/evaluate.py --retrieval-mode hybrid+agentic   # A/B：agentic 第三路（见 5.1，默认关闭）
```

### 8. 运行测试

```bash
pytest -q                          # 全量（默认全绿、离线、零网络）
pytest tests/unit -q               # 单元测试
pytest tests/integration -q        # 集成测试
pytest tests/e2e -q                # E2E（MCP client 模拟 / Dashboard 冒烟 / Recall 回归）
pytest tests/e2e_web -q            # Web UI 假后端启动冒烟（需先构建 frontend/out，否则 skip）
(cd frontend && npm run typecheck && npm run lint && npm test)   # 前端静态检查与单测
(cd frontend && npx playwright install chromium && npm run build && npm run e2e)   # 浏览器 e2e（opt-in，离线假后端）
RAG_LLM_INTEGRATION=1 pytest tests/integration/test_chunk_refiner_llm.py -v   # 真实 LLM（可选，产生费用）
RAG_AGENTIC_INTEGRATION=1 pytest tests/e2e/test_agentic_mcp.py -v               # 真实 sirchmunk sidecar 冒烟（需先启动 sidecar）
```

### 9. MCP Client 配置示例

**GitHub Copilot（VS Code）** — `.vscode/mcp.json`：

```json
{
  "servers": {
    "switchyard": {
      "type": "stdio",
      "command": "python",
      "args": ["-m", "mcp_server.server"],
      "env": { "PYTHONPATH": "/absolute/path/to/Switchyard/src" }
    }
  }
}
```

**Claude Desktop** — `claude_desktop_config.json`：

```json
{
  "mcpServers": {
    "switchyard": {
      "command": "python",
      "args": ["-m", "mcp_server.server"],
      "env": { "PYTHONPATH": "/absolute/path/to/Switchyard/src" }
    }
  }
}
```

配置完成后，在 Copilot / Claude 中即可直接调用 `query_knowledge_hub` 检索私有知识库。

`cwd` 为可选：server 按代码位置推导项目根，配置与数据路径均锚定到仓库根，从任意 CWD 启动行为一致（数据部署在仓库之外时设 `RAG_PROJECT_ROOT`）；`PYTHONPATH` 仍须指向仓库 `src/` 绝对路径。

### 配置说明（settings.yaml 关键字段）

| 字段 | 含义 |
|------|------|
| `llm.provider / model / api_key` | LLM 后端（azure / openai / deepseek / ollama） |
| `embedding.provider / model` | Embedding 后端（openai / azure / ollama） |
| `vision_llm.*` | 图片描述用的 Vision LLM（azure / dashscope） |
| `vector_store.backend / persist_path` | 向量库（chroma）与持久化目录 |
| `splitter.chunk_size / chunk_overlap` | 分块大小与重叠 |
| `ingestion.*` | Transform 开关（chunk_refiner / metadata_enricher / image_captioner 的 use_llm）与批大小 |
| `ingestion.retry.*` | 可选：失败重试（`max_attempts` 缺省 1 即不重试；>1 时仅超时/连接/5xx/429 等可重试错误按指数退避，上限 30s） |
| `ingestion.version_policy.*` | 可选：写入历史表的 parser / chunk / embedding 版本（缺省 `auto` 推导）；`on_embedding_mismatch: stale`（告警跳过）/ `rebuild`（提示全量重建，不自动执行） |
| `ingestion.ocr.*` | 可选：扫描件 PDF 逐页 OCR 兜底（默认关闭；独立 venv PaddleOCR sidecar，`on_error: fallback` 降级 / `fail` 严格，见 [USAGE_GUIDE 第 14 章](docs/reference/USAGE_GUIDE.md#14-扫描件-pdf-ocr-兜底paddleocr-sidecar)） |
| `retrieval.top_k_dense / top_k_sparse / top_k_final / rrf_k` | 混合检索各级候选数与 RRF 平滑常数 |
| `rerank.backend / model / top_m` | 精排后端（none / cross_encoder / llm） |
| `evaluation.backends / golden_test_set` | 评估后端组合与黄金测试集路径 |
| `observability.log_file` | JSON Lines trace 日志路径（Dashboard 追踪页数据源） |
| `agentic_search.*` | 可选 sirchmunk sidecar 检索（默认关闭；`base_url` / `api_token` / `mode` / `allowed_roots`，见 5.1 节） |
| `mode_router.*` | 可选 auto 检索模式的决策模型（默认关闭；backend / model / 凭据 / `fallback_retrieval`，见 [USAGE_GUIDE 第 11 章](docs/reference/USAGE_GUIDE.md#11-auto-检索模式mode_router)） |

### 常见问题排查

- **API Key 报错**：确认 `settings.yaml` 中 `api_key` 字段或对应环境变量（`OPENAI_API_KEY` / `AZURE_OPENAI_API_KEY`）已设置；Ollama 场景确认 `base_url`（默认 `http://localhost:11434`）可达。
- **依赖安装失败**：确认 Python ≥ 3.10；`pip install -r requirements.txt` 失败时可先升级 pip。Windows 下 `chromadb` / `pillow` 编译问题建议使用 Python 3.11+。
- **查询无结果**：先确认已摄取（`python scripts/query.py --query ...` 提示先摄取则运行 `scripts/ingest.py`）；Dashboard「Ingestion 追踪」页可查看各阶段是否成功。
- **MCP 连接问题**：确认配置中 `PYTHONPATH` 为绝对路径（`cwd` 可选，见第 9 节）；手动运行 `PYTHONPATH=src python -m mcp_server.server` 验证 server 可启动。
- **Ragas 未安装**：`ragas` 后端是可选依赖（`pip install ragas`），未安装时自动降级，`custom` 指标始终可用。
