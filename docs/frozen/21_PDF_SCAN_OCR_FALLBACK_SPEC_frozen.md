<!-- 已收口冻结规格：扫描件 PDF OCR 兜底（OCR 系列，2026-11-27 立项，2026-11-29 冻结，编号 21）。以独立 venv 本机 HTTP sidecar（scripts/ocr/，PaddleOCR + pypdfium2）为无文本层或近空 PDF 页面提供逐页文字补全，文本回填后照常进入既有摄取管线（下游零改动）。基线：01–20 系列已收口冻结，仓库当前无任何 OCR 能力。与既有规格的关系：独立增量；当 ingestion.ocr.enabled=true 时显式取代 04_INGESTION_ROBUSTNESS_SPEC_frozen §2.2 对扫描件「pypdf 抽取为空文本、行为保持不变」的口径；默认 enabled=false 时零加载、零额外 IO，存量行为逐字节不变。 -->

# 扫描件 PDF OCR 兜底规格 (PDF_SCAN_OCR_FALLBACK_SPEC)

> **📌 冻结记录**
>
> - 冻结时间：2026-11-29
> - 完成概要：OCR0–OCR5 全部收口（OCR0 实测立项门 + D4 终裁；OCR1 sidecar HTTP 服务 + `no-paddleocr-import` 红线；OCR2 主 venv 抽象 / HTTP 客户端 / `IngestionOcrConfig`；OCR3 `PdfLoader` 逐页兜底 + 管线装配；OCR4 离线集成测试 + `USAGE_GUIDE` 第 14 章 / README / settings.yaml 回写；OCR5 门控真实冒烟 3/3 passed + 契约 fixture 真实样本替换）。任务表 6/6、验收清单 7/7 全勾；CER 人工对照收口：印刷正文 4 页 2.47%（交付 v5 mobile 配置）达标，题辞手迹页记已知局限。CI 等价禁网 3441 passed / 33 skipped / 1 xfailed，`check_redlines.py` 0 违规。
> - 遗留：见 [backlog/ocr-followups_backlog.md](../backlog/ocr-followups_backlog.md)（手迹/手写识别评估、ImageCaptioner 去重、进度回调、ingest 汇总与自动补跑）

> 版本：0.7 — v0.1 由 `backlog/pdf-scan-ocr-fallback_backlog.md` 单文件晋升为可执行规格；v0.2 按规格评审修订（事实勘误、批级部分成功与 fallback 降级标记、D3 判定补全、OCR0 量化门槛等，逐条见 §10）；v0.3 OCR0 实测收口与 D4 终裁（arm64 可用、质量初查达标；单页耗时 / RSS 未达提议门槛，用户终裁放宽门槛放行，sidecar 默认模型定 `PP-OCRv5_mobile_det/rec` @ 200 DPI）；v0.4 OCR1 实现合入（表单手工解析与红线存量豁免两点偏差，§10）；v0.5 OCR4 实现合入（离线集成测试与文档回写，§5.1/§10）；v0.6 OCR5 收口（e2e 门控冒烟 3/3 passed + 契约 fixture 真实样本替换，§5.1）；v0.7 CER 人工对照收口（印刷正文 2.47% 达标，题辞手迹页记已知局限，§5.1）；`OCR0` 为前置实测立项门，已于 2026-11-27 经用户终裁放行，`OCR1` 开工
>
> 起源与决策依据：由 `backlog/pdf-scan-ocr-fallback_backlog.md` 单文件晋升，原文见 git 历史；提案起源为会话调研（2026-11-27，非文件来源：全面排查 `src/`、依赖与配置、文档与测试确认仓库零 OCR 能力）。契约依据与关联：[01_DEV_SPEC_frozen.md](01_DEV_SPEC_frozen.md)（C1/C3/C14 摄取管线与 `PdfLoader` 契约）、[04_INGESTION_ROBUSTNESS_SPEC_frozen.md](04_INGESTION_ROBUSTNESS_SPEC_frozen.md)（IR 历史表 v2 / `failed_stage` / `--retry-failed`；本规格在 `ingestion.ocr.enabled: true` 时显式取代其 §2.2 扫描件口径）、[19_PAGEINDEX_TREE_RETRIEVAL_SPEC_frozen.md](19_PAGEINDEX_TREE_RETRIEVAL_SPEC_frozen.md)（独立 venv HTTP sidecar、Bearer 鉴权与 `check_redlines.py` 精确文件白名单先例）、[20_CROSS_ENCODER_RERANKER_SPEC_frozen.md](20_CROSS_ENCODER_RERANKER_SPEC_frozen.md)（可选重能力门控冒烟与离线共存先例）、[ingestion-empty-content-guard_backlog.md](../backlog/ingestion-empty-content-guard_backlog.md)（同源互补提案：前置防护 vs 内容补全）
>
> 基线：`0ad7c73`（基于 `fork/main` `673b175`，`01`–`20` 冻结规格全部收口）；`ingestion.ocr` 配置节、`src/libs/ocr/` 与 `scripts/ocr/` 均不存在
>
> 日期：2026-11-27
>
> 任务前缀：`OCR`（与既有 A–I / S / IR / V / SX / WC / LG / WP / WS / SR / SD / CMC / ERD / KE / AR / MR / RA / AC / PI / EJR / CER 系列均不冲突）

红线：主 venv 代码永不 `import paddleocr` / `paddle` / `pypdfium2`，只经 HTTP 调用独立进程；`paddlepaddle` / `paddleocr` 只装在 sidecar 独立 venv `.venv-ocr`。红线约束的是 import 而非安装：本机主 venv 已有 `pypdfium2`（`5.15.2`，是 `markitdown[pdf]` → `pdfplumber` 的传递依赖；CI 只装 `markitdown[docx,pptx,xlsx]`，没有它）；`ingestion.ocr.enabled: false`（默认）时零加载、零网络、零额外 `PdfReader` 扫描，`PdfLoader` 与 `IngestionPipeline` 行为与基线逐字节一致。

## 目录

章节顺序对齐 [SPEC-TEMPLATE](../../.factory/skills/docs-governance/assets/SPEC-TEMPLATE.md)：

- 1 项目概述（1.1 结论速览、1.2 背景与现状、1.3 决策依据与终裁）
- 2 核心目标与范围（2.1 In Scope、2.2 Out of Scope）
- 3 技术选型与模块设计（3.1 运行架构、3.2 模块设计、3.3 配置契约、3.4 sidecar HTTP 契约、3.5 涉及文件清单、3.6 选型理由与取舍）
- 4 测试方案（4.1 后续真实测试样本）
- 5 任务排期与进度
- 6 验收清单
- 7 实现合入后的回写清单
- 8 隐私注记
- 9 风险与开放问题
- 10 修订记录

---

## 1. 项目概述

### 1.1 结论速览

| 问题 | 结论 |
|------|------|
| 要解决什么问题？ | 扫描件 PDF（无文本层或仅有极少页眉/页码残字）经 [pdf_loader.py](../../src/libs/loader/pdf_loader.py) 抽取后产出空或近空文本，且管线无空文本检测与兜底，最终产出空/无有效内容的 chunk 写入索引，检索时完全不可召回。该缺口在 IR 冻结时有意列为 Out of Scope，现由用户立项补齐 |
| 定位是什么？ | **逐页空文本兜底**，不是全量替换：文本层正常的 PDF 页继续走现有 pypdf / MarkItDown（零额外耗时与成本）；仅对满足空页触发条件的页，经独立 venv HTTP sidecar（PaddleOCR）识别后把纯文本回填该页，再按原链路进入既有 chunk → transform → embed → store（下游零改动）。与 `ImageCaptioner`（Vision LLM 图片语义描述）互补并存 |
| 实施范围（已决策） | 第一期**仅覆盖扫描 PDF 逐页兜底，不做独立图片文件加载**；集成形态定案为**独立 venv HTTP sidecar**（D1）；设 **`OCR0` 实测立项门**（D4，验证 macOS arm64 安装、耗时与中文识别质量，达标后启动 `OCR1`–`OCR4` 承诺任务与 `OCR5` 门控真实冒烟） |
| 主要代价 | 新增一个独立进程与 venv（`.venv-ocr`，含 `paddlepaddle` + `paddleocr` + `pypdfium2` + 模型权重，磁盘约 1–2 GB）；CPU 推理扫描件摄取耗时显著高于普通文本 PDF（具体单页耗时由 OCR0 实测校准）；CI 与主 venv 零依赖新增、零触网 |

### 1.2 背景与现状

**代码实证（2026-11-27 核查）**：

- **`PdfLoader` 文本抽取现状**（[src/libs/loader/pdf_loader.py](../../src/libs/loader/pdf_loader.py) `_extract_text` `:137-174`、`_extract_with_pypdf` `:183-185`）：
  - `engine="pypdf"` 时 `_extract_with_pypdf` 逐页执行 `page.extract_text() or ""`，返回 `("\n\n".join(pages), pages)`；扫描页无文本层，返回 `""`。
  - 默认 `engine="auto"` 时优先走 `_extract_with_markitdown`，成功时返回 `(whole_text, None)`（**无分页信息 `pages=None`**）。若 PDF 为纯扫描件，MarkItDown 产出空/极短文本；若 PDF 为**混合扫描件**（部分页有文本层、部分页为扫描图），MarkItDown 会返回非空整块文本并静默漏掉扫描页。
  - 环境差异：本机主 venv 装有 `markitdown[pdf]`（`0.1.8`，PDF 转换经 `pdfminer` / `pdfplumber`）；CI 只装 `ingest-formats`（`markitdown[docx,pptx,xlsx]`，没有 `[pdf]` extra），PDF 转换会失败或触发原始字节透传守卫，最终回退 pypdf。因此 MarkItDown 路径的单测必须注入 fake markitdown，不能依赖运行环境。
- **图片提取与 Captioner 现状**：
  - `PdfLoader._extract_images` 在文本提取后遍历每页 `/Resources -> /XObject -> /Subtype == /Image` 提取图片落盘（`{images_root}/{doc_hash}/{image_id}.{ext}`），仅支持 `DCTDecode` / `JPXDecode` 与 8bpc RGB/Gray 未压缩像素（扫描 PDF 常见的 CCITT / JBIG2 / 分块拼接图 / 旋转页面会触发 `UnsupportedImageError` 被降级跳过）。
  - `ImageCaptioner` 默认 `ingestion.image_captioner.enabled: false`，且定位为 Vision LLM 语义描述（多模态、计费），不替代本地确定性文字提取。
- **摄取管线与历史表现状**（[src/ingestion/pipeline.py](../../src/ingestion/pipeline.py)）：
  - `_resolve_loader` 对 `.pdf` 构造 `PdfLoader(images_root=str(self._image_storage.images_root))` 并按后缀缓存；不支持独立图片扩展名（`.png`/`.jpg`），双登记约束由 `tests/unit/test_ingestion_robustness_baseline.py`（`set(cli.SUPPORTED_EXTENSIONS) == set(_SUPPORTED_EXTENSIONS)`）与 `tests/unit/test_ingestion_loader_routing.py` 锁死。
  - `should_skip` 依据 `(file_hash, source_path, collection)` 判定增量跳过；历史已按「空文本成功」入库的扫描件，开启 OCR 后因文件 SHA256 未变，需加 `--force` 触发重摄取与版本替换。版本标签也不会触发重跑：`version_policy.parser_version` 为 `auto` 时取实际 Loader 类名（`resolve_ingestion_versions`），三个版本字段只作记录，均不自动重建。
  - Chroma metadata 校验约束（[src/libs/vector_store/chroma_store.py](../../src/libs/vector_store/chroma_store.py) `_chroma_safe_value` 及 [ingestion-empty-content-guard_backlog.md](../backlog/ingestion-empty-content-guard_backlog.md)）：Chroma 原生支持标量与**非空**同构原始类型列表，**空列表会导致 store 阶段整篇 upsert 失败**——新增任何列表型 metadata 必须在空集合时省略该键。
  - `DocumentChunker._inherit_metadata` 把 `Document.metadata` 全量复制到每个 chunk，因此文档级新增的键会出现在该文档的每一条 Chroma 记录里。
- **IR 冻结口径**（[04_INGESTION_ROBUSTNESS_SPEC_frozen.md](04_INGESTION_ROBUSTNESS_SPEC_frozen.md) §2.2）：明确「不做 OCR：扫描版 PDF / 图片内文字识别不在本范围（现 `PdfLoader` 的 pypdf 路径对扫描件抽取为空文本，行为保持不变）」。

### 1.3 决策依据与终裁

提案三问的答案：

1. **解决哪个已经观察到的问题？**——扫描件 PDF 经现有 `PdfLoader` 摄取后产出空/近空 chunk 且无任何告警，进入索引后完全不可召回；[ingestion-empty-content-guard_backlog.md](../backlog/ingestion-empty-content-guard_backlog.md) 记录的 PI 候选池 #1（空文本流到 embed 阶段报错）与之同源互证。
2. **是否有更简单、改动更小的方案？**——有：只做前置空文本拒收/告警（`ingestion-empty-content-guard`），零新依赖、改动极小，但**放弃扫描件正文内容**。本规格通过可选 OCR 兜底真正补全扫描件文字；两案不互斥且失败语义对齐（见 D2）。
3. **如何通过测试、指标或用户流程确认它确实有效？**——① `OCR0` 本机真实中文扫描件 PDF 实测（安装、单页耗时、中文识别质量目视抽样）；② 离线单测以 `FakeOcrBackend` / `httpx.MockTransport` 锁定逐页判定、混合 PDF 回填、降级/严格失败、Chroma metadata 兼容与 `enabled=false` 零影响；③ `RAG_OCR_INTEGRATION=1` 门控端到端冒烟：真实扫描件 PDF 摄取后 chunk 非空率从 0% 提升至 100%，且查询命中 OCR 补全正文。

| 编号 | 决策项 | 终裁 |
|------|--------|------|
| D1 | 集成形态 | **独立 venv 本机 HTTP sidecar（`scripts/ocr/`，`.venv-ocr`，默认 `127.0.0.1:8586`）**（2026-11-27 用户拍板，对齐 PageIndex / Sirchmunk 先例）。主 venv 永不 `import paddleocr` / `paddle`，由 `scripts/check_redlines.py` 新增 `no-paddleocr-import` 精确文件白名单锁定；否决主 venv 可选依赖组方案（规避 `paddlepaddle` 体积与 macOS arm64 依赖冲突面） |
| D2 | 失败语义 | **默认降级告警退回现状（`on_error: fallback`），提供 `on_error: fail` 严格模式**（2026-11-27 用户拍板）。OCR 按批调用 sidecar，失败分两级（v0.2 补全）：**全局不可用**（连接拒绝、`401`、`502` / `503` / `504`）立即停止剩余批次，未完成的页全部计为失败页；**批级失败**（超时、`500` 推理失败、响应不合法）只影响该批，继续下一批。`fallback` 下失败页保留原抽取文本，已成功的批照常回填，记 warning 日志与 trace 标记，不中断整批摄取，并按 D9 留下可查询的降级标记。`fail` 下首个失败即停止后续批次并抛 `OcrError`（已成功批次的结果丢弃，整篇不入库），由管线包装为 `IngestionPipelineError(stage="load")`，入历史表 `failed_stage="load"`，支持 `--retry-failed` 重跑。注意：完全无文本的扫描件降级后以空文本进入下游，现状下可能在 embed 阶段失败（见 [ingestion-empty-content-guard_backlog.md](../backlog/ingestion-empty-content-guard_backlog.md)），所以「不中断整批」指不因 OCR 本身中断，不保证该文档入库成功 |
| D3 | 空页触发口径 | **去空白字符数 `< min_page_chars`（默认 `20`，可配）且非纯空白页**（2026-11-27 用户拍板；v0.2 补全判定式）。正常文本页（去空白字符数 ≥ 阈值）永不触发。近空页（`0 <` 字符数 `<` 阈值，如只有页码）一律触发，不检查视觉信号。完全无可抽取文本的页：`skip_blank_pages: true`（默认）时检查视觉信号，页内无 `/XObject`、内容流也没有绘制或文本显示操作符，才判为纯空白分隔页并跳过，有任一信号即触发；`skip_blank_pages: false` 时一律触发。文本显示操作符（`Tj` / `TJ` / `'` / `"`）计入视觉信号，用于覆盖字体缺 ToUnicode、`extract_text()` 为空但页面上有字的情况。完整判定式见 §3.2.3 |
| D4 | 推进节奏与立项门 | **设立 `OCR0` 前置实测立项门**（2026-11-27 用户拍板，对齐 PI0 先例）。开工写业务代码前，先在 `.venv-ocr` 实测 macOS arm64 下 PaddleOCR 版本安装、CPU 单页耗时、`pypdfium2` 栅格化与中文扫描件识别质量抽样；实测结论经用户终裁达标后 `OCR1` 起才开工，不达标则搁置并转派生台账。**终裁（2026-11-27，v0.3）**：实测 arm64 原生可用、识别质量初查达标、10 页子 PDF 体积 4.89 MB 无忧；单页耗时（高密度页 ~9–11.5 s 稳定存在）与长跑峰值 RSS（10.7 GB）未达提议门槛，用户终裁**放宽门槛放行**——新门槛：单页耗时 p50 ≤ 5 s / p95 ≤ 12 s（`PP-OCRv5_mobile_det/rec` @ 200 DPI 口径）、RSS 记录性上限 12 GB（长跑累积口径，sidecar 常驻稳态于 OCR1 实测后回填）；印刷样本 CER ≤ 5% 门槛维持、待用户人工转写对照后回填，不达标则回到 D4 重议。sidecar 默认模型终裁为 **`PP-OCRv5_mobile_det` + `PP-OCRv5_mobile_rec` @ 200 DPI**（速度优先；`PP-OCRv6_mobile_det` 在 paddleocr 3.7.0 无引擎绑定不可用）。**CER 对照收口（2026-11-29，v0.7）**：印刷正文口径 2.47% ≤ 5% 达标（4/4 页全部 ≤ 5%），用户终裁通过；题辞手迹页 35.59% 记为已知局限（书法体，同手写样本先例，不触发重议），详见 §5.1 CER 人工对照记录 |
| D5 | 默认开关与 IR 口径取代 | **`ingestion.ocr.enabled` 默认 `false`**（设计决策，对齐 `image_captioner` / `mode_router` / `tree_search`）。`false` 时行为与 IR 冻结基线 100% 一致；显式 `true` 时本规格正式取代 IR §2.2「扫描件行为保持不变」的口径。已按旧口径入库的扫描件因 SHA256 未变，启用 OCR 后通过 `scripts/ingest.py --force` 触发版本替换重摄取 |
| D6 | 传输与栅格化链路 | **主进程用既有 `pypdf.PdfWriter` 切出待 OCR 目标页子 PDF 字节流，经 multipart HTTP 发给 sidecar；sidecar 内由 `pypdfium2` 按可配 `dpi`（默认 `200`）统一栅格化后送 PaddleOCR**（设计决策）。主 venv 零新增依赖；无需 `allowed_roots` 路径耦合（支持 `ingest.py --path` 任意路径与测试临时文件）；规避 XObject 直取对 CCITT/JBIG2/分块图/旋转页的失效问题；只传输触发页，最小化数据暴露与网络开销 |
| D7 | MarkItDown 与 pypdf 交互 | **`ocr.enabled: true` 且主抽取走 MarkItDown（`pages=None`）时，补充一次轻量 `pypdf` 逐页检查**（设计决策）：若零页命中 D3 触发条件，保留 MarkItDown 原文零退化；若任意页命中，对命中页调用 OCR 并按逐页拼接（正常页取 `pypdf` 文本、扫描页取 OCR 文本）回填，确保混合扫描 PDF 不漏页且图片占位符按页落位。代价：只要有一页命中，整篇正常页都改用 `pypdf` 纯文本，MarkItDown 产出的表格与标题格式随之丢失（取舍见 §3.6 第 5 条）；此时 `last_engine` 记为 `pypdf`，与实际产出文本一致。`ocr.enabled: false` 时不执行该检查 |
| D8 | 元数据与 Chroma 兼容 | **OCR 回填发生在 `_extract_images` 之前，保留既有 `ImageRef` 契约不动；`Document.metadata` 仅在至少 1 页成功经 OCR 补全时写入只增字段**（设计决策）：`ocr_applied: True`；`ocr_pages: list[int]`（1-based，只收 OCR 返回非空文本并实际回填的页，因此必非空）；`ocr_engine: "paddleocr"`（取自 sidecar 响应）；`ocr_avg_confidence: float`（回填页中置信度非 `None` 者取均值，保留 4 位小数；全部为 `None` 时省略该键，不写 `None`）。未触发、全部降级或 OCR 全部返回空文本时不写任何 OCR 键（不破既有单测断言，且严格避免向 Chroma 写入空 list 导致 upsert 崩溃）。这些键会随 `DocumentChunker._inherit_metadata` 复制到该文档的每个 chunk |
| D9 | fallback 降级标记 | **降级可查询、不静默**（设计决策，v0.2 新增）。fallback 后文档仍可能 `mark_success`，之后因 SHA256 未变被增量跳过，即使 sidecar 已启动也不会补跑。为此：① `load` 阶段 trace 的 `ocr` 子字典记 `fallback_used: true`、失败页数与异常类名；② `version_policy.parser_version` 为 `auto` 时，按本次 OCR 结果推导历史表的 `parser_version`：未触发 OCR 保持 `PdfLoader`（与基线一致），触发且无失败页记 `PdfLoader+ocr`，有任何失败页记 `PdfLoader+ocr_fallback`（历史表 schema 零改动，可按该值查出待补跑清单；显式配置的 `parser_version` 原样保留）；③ `IngestionPipeline` 对降级文件记 warning 日志，提示启动 sidecar 后用 `scripts/ingest.py --path <file> --force` 重摄取。`ingest.py` 汇总表单列与自动补跑不在第一期（§9 R10） |

## 2. 核心目标与范围

### 2.1 In Scope

| 模块 | 名称 | 优先级 | 一句话目标 |
|------|------|--------|-----------|
| 预研立项门 | PaddleOCR 本机实测门 | 门控（`OCR0`，立项门） | 搭建 `.venv-ocr`，锁定 `paddlepaddle` / `paddleocr` / `pypdfium2` 精确版本，在 macOS arm64 CPU 下实测中文扫描件 PDF 识别质量抽样、单页耗时与批处理超时默认值；按 §5 OCR0 行的量化门槛实测并落盘 §5.1，经用户终裁达标后 `OCR1` 起才开工 |
| sidecar 服务 | `scripts/ocr/` HTTP 服务 + 适配层 + 运维脚本 + 红线 | 承诺（`OCR1`） | 仅 loopback + Bearer 鉴权的 `/api/v1/status` 与 `/api/v1/ocr/pages`；`server.py` 与 `paddle_adapter.py` 分离（`server.py` 不 import paddleocr，可在主 venv 离线单测）；`setup_venv.sh` / `start_sidecar.sh` / `env.example`；`scripts/check_redlines.py` 新增 `no-paddleocr-import` 精确文件白名单 |
| 主 venv 客户端与配置 | `src/libs/ocr/` + `IngestionOcrConfig` | 承诺（`OCR2`） | `BaseOcrBackend` / `OcrPageResult` / 错误分型、`PaddleOcrHttpBackend`（`pypdf.PdfWriter` 分批切片 + `httpx` multipart + Bearer）、`FakeOcrBackend`、`OcrFactory`；`src/core/settings.py` 新增可选节 `ingestion.ocr`（缺失走默认 `enabled=false`、非法值 fail-fast） |
| Loader 与 Pipeline 集成 | `PdfLoader` 逐页兜底 + `IngestionPipeline` 装配与 trace | 承诺（`OCR3`） | `PdfLoader` 接入 D3 空页检测、D7 MarkItDown/pypdf 交互、D2 降级/严格失败与 D8 元数据回填；`IngestionPipeline._resolve_loader` 按配置惰性装配 `ocr_backend` 并在 `load` 阶段 trace 记录脱敏 OCR 统计（不含 token / URL / 原文） |
| 离线回归与文档 | 端到端离线集成测试 + 使用手册 | 承诺（`OCR4`） | `FakeOcrBackend` / `httpx.MockTransport` 驱动的「扫描 PDF → 摄取 → 检索命中」离线集成测试；`config/settings.yaml` 注释样例；`USAGE_GUIDE.md` 第 14 章「扫描件 PDF OCR 兜底（PaddleOCR sidecar）」与 `README.md` 同步 |
| 门控真实验证 | 真实 sidecar 冒烟测试 | 门控（`OCR5`，需 sidecar 已启动） | 新增 `tests/e2e/test_ocr_integration.py`（默认 skip，`RAG_OCR_INTEGRATION=1` 触发）：真实扫描件 PDF fixture 经真实 sidecar 摄取后 chunk 非空、查询命中 OCR 正文、回填耗时与质量实测记录 |

### 2.2 Out of Scope（明确不做）

- **不做独立图片文件（`.png` / `.jpg` / `.webp`）加载**（用户裁决 2026-11-27）：`pipeline._SUPPORTED_EXTENSIONS` 与 `scripts/ingest.py` `SUPPORTED_EXTENSIONS` 均不新增图片扩展名，双登记 drift guard 不变。
- **不做全量 OCR**：文本层正常的 PDF 页永不发送给 OCR sidecar。
- **不做表格结构化还原 / 版面恢复（PP-Structure 等）**：第一期只输出按阅读顺序拼接的纯文本段，表格/公式/多栏版面还原留待后续提案。
- **不改 `ImageCaptioner` 定位与默认配置**：仍默认关闭；暂不做「整页扫描图自动免除 Captioner 重复描述」去重优化（列入 §9 后续观察项）。
- **不做 `start_api.py --manage-sidecar` 托管 OCR sidecar**：第一期与 PageIndex 一致，采用 `scripts/ocr/start_sidecar.sh` 手动启动，托管编排列为后续。
- **不做 OCR 分批进度上报**：`BaseLoader.load(path) -> Document` 没有进度回调，`load` 阶段仍只上报一次 `1/1`，长扫描件在 Web UI 上会较长时间停在 load。第一期只在日志中按批记 info，进度回调扩展见 §9 R9。
- **不改检索链路、MCP 工具、Web UI 前端与 `DocumentManager`**：OCR 产出即标准文本 `Document`，下游 chunk / embed / store / hybrid / agentic / longdoc / Chat / MCP 零改动。
- **不将 `paddlepaddle` / `paddleocr` / `pypdfium2` 写入主 `pyproject.toml` 或 CI**：CI 保持零网络、零 OCR 依赖。
- **不并入 `ingestion-empty-content-guard` 的 Chroma 空 list 修复**：两者独立推进，本规格自身严格避免写入空 list metadata。
- **不回写已冻结的 `04_INGESTION_ROBUSTNESS_SPEC_frozen.md` 正文**：取代关系以本规格 §1.3 D5 声明为准。

## 3. 技术选型与模块设计

### 3.1 运行架构

```
CLI（scripts/ingest.py）或 Web API 上传摄取
   │
   ▼
主 venv（永不 import paddleocr / paddle / pypdfium2）
  IngestionPipeline（src/ingestion/pipeline.py）
   └─ _resolve_loader(".pdf")
        ├─ settings.ingestion.ocr.enabled == False → PdfLoader(images_root=...)（现状，零变化）
        └─ settings.ingestion.ocr.enabled == True  → PdfLoader(images_root=..., ocr_backend=OcrFactory.create(...), ocr_config=...)
              1. 既有文本抽取（markitdown / pypdf）
              2. D3 逐页判定：近空页 / 有视觉信号的无文本页（命中页列表 target_pages）
              3. 若 target_pages 非空：
                   pypdf.PdfWriter 按 max_pages_per_request 切分子 PDF 字节流
                     │ HTTP POST http://127.0.0.1:8586/api/v1/ocr/pages
                     │ Authorization: Bearer ${OCR_API_TOKEN}
                     │ multipart: file=slice.pdf + dpi + lang
                     ▼
              ┌────────────────────────────────────────────────────────┐
              │ .venv-ocr（scripts/ocr/，独立进程，仅监听 loopback）      │
              │   server.py（FastAPI，不 import paddleocr，可离线单测）   │
              │     ├─ GET  /api/v1/status                             │
              │     └─ POST /api/v1/ocr/pages                          │
              │          ▼                                             │
              │   paddle_adapter.py（唯一运行期 import paddleocr/       │
              │                      pypdfium2 处，红线精确白名单）      │
              │     1. pypdfium2 按 dpi 渲染每页为 RGB 图像              │
              │     2. PaddleOCR 推理 → 每页纯文本 + 平均置信度           │
              └────────────────────────────────────────────────────────┘
                     │ JSON 响应 {pages: [{page_index, text, confidence, ...}]}
                     ▼
              4. 文本回填对应页 + 写入只增 metadata（D8）
                 失败按 D2：fallback 失败页保留原文本、成功批照常回填并按 D9 标记 / fail 抛 load 失败
              5. 既有 _extract_images → Document → Chunk → Transform → Embed → Store（下游零改动）
```

### 3.2 模块设计

#### 3.2.1 sidecar 服务（`scripts/ocr/`，`OCR1`）

- **`scripts/ocr/server.py`（纯服务编排，不 import `paddleocr` / `pypdfium2`）**：
  - FastAPI 应用，通过工厂/依赖注入接收 `adapter`（签名：`ocr_pdf_bytes(pdf_bytes: bytes, *, dpi: int, lang: str) -> list[dict]` 、`info() -> dict` 与 `warmup(*, lang: str) -> None`），使主 venv `pytest` 无需 `.venv-ocr` 即可直接用 `TestClient` + fake adapter 覆盖全部 HTTP 鉴权、校验与错误语义。
  - Bearer Token 鉴权（与 `scripts/pageindex/server.py` 同构）：请求头缺失或不匹配 `OCR_API_TOKEN`（常量时间比较 `hmac.compare_digest`）返回 `401`；`OCR_API_TOKEN` 未配置时启动 fail-fast。
  - 参数与载荷防护：限制单次上传 PDF 字节上限（默认 50 MB，超限 `413`）、校验 `dpi` 范围 `[72, 600]` 与非空 `lang`（非法 `422`）、异常转统一 JSON 错误信封不泄漏堆栈。
  - 推理串行化：`server.py` 用一把进程内 `threading.Lock` 包住每次 `adapter.ocr_pdf_bytes` 调用（PaddleOCR 实例不是线程安全的，而 FastAPI 同步端点运行在线程池里），`start_sidecar.sh` 固定 uvicorn 单 worker。锁放在 `server.py` 而不是 adapter 里，这样主 venv 用 fake adapter 就能离线测到串行语义。
  - 启动预热：FastAPI lifespan 在启动时调用 `adapter.warmup(lang=<默认 lang>)`，加载模型（首次可能下载权重）并对一张空白小图跑一次推理。预热完成前 `/api/v1/status` 返回 `ready: false`，`/api/v1/ocr/pages` 返回 `503 {"error": {"code": "warming_up", ...}}`；预热失败时 `ready` 保持 `false`，日志打印原因，进程不退出，便于排查。
- **`scripts/ocr/paddle_adapter.py`（唯一运行期重依赖适配层，红线精确白名单）**：
  - 惰性初始化并按 `lang` 缓存 `PaddleOCR` 实例（避免每次请求重复加载权重）；默认模型终裁（D4，v0.3）为 `text_detection_model_name="PP-OCRv5_mobile_det"` + `text_recognition_model_name="PP-OCRv5_mobile_rec"`（速度优先；`PP-OCRv6_mobile_det` 在 paddleocr 3.7.0 无引擎绑定不可用），支持通过环境变量覆盖模型缓存目录与开关（如 `OCR_USE_ANGLE_CLS`、`OCR_DEVICE`、`OCR_DET_MODEL`、`OCR_REC_MODEL`）。
  - 使用 `pypdfium2` 打开收到的子 PDF 字节流，逐页按 `dpi / 72.0` 缩放因子渲染为图像并显式释放页句柄，送入 `PaddleOCR` 推理，按文本行顺序（上到下、同列左到右）拼接换行文本，计算行置信度均值（无识别文本时 `text=""`, `confidence=None`）。
- **运维脚本**：
  - `scripts/ocr/setup_venv.sh`：创建 `.venv-ocr`（Python 版本跟随本机支持范围，以 OCR0 实测为准），安装锁定版本的 `paddlepaddle` / `paddleocr` / `pypdfium2` / `fastapi` / `uvicorn` / `python-multipart`。
  - `scripts/ocr/start_sidecar.sh`：校验 `OCR_API_TOKEN` 非空，强制默认绑定 `127.0.0.1:8586`（非 loopback 拒绝启动除非显式覆盖），启动日志打印 `paddleocr` / `paddlepaddle` / `pypdfium2` 实际版本。
  - `scripts/ocr/env.example`：环境变量模板（`OCR_API_TOKEN`、`OCR_HOST`、`OCR_PORT`、`OCR_LANG`、`OCR_DPI`、`OCR_MAX_UPLOAD_MB`）。
- **红线规则（[scripts/check_redlines.py](../../scripts/check_redlines.py)）**：
  - 新增 `no-paddleocr-import`：扫描 `("src", "scripts", "tests", "main.py")` 中全部 `.py`，禁止 `import paddleocr` / `import paddle` / `import pypdfium2`（含动态 `importlib.import_module`）。
  - `SKIP_DIRS` 追加 `".venv-ocr"`。
  - 精确文件白名单 `PADDLEOCR_IMPORT_EXEMPTIONS`：仅允许 `scripts/ocr/paddle_adapter.py`（运行期适配层）与 `scripts/ocr/poc_benchmark.py`（OCR0 预研脚本），绝不放宽到目录；另有 `PADDLEOCR_LEGACY_EXEMPTIONS` 存量豁免（pageindex sidecar 专属两文件，见 §10 v0.4）。

#### 3.2.2 主 venv 客户端与工厂（`src/libs/ocr/`，`OCR2`）

- **`base_ocr.py`**：
  - 数据契约：`OcrPageResult(page_index: int, text: str, confidence: float | None = None, elapsed_ms: float = 0.0)`、`OcrBatchResult(pages: list[OcrPageResult], failed_pages: list[int] = [], errors: list[OcrError] = [], engine: str = "paddleocr", elapsed_ms: float = 0.0)`（`pages` 只含成功批次的页；`failed_pages` 为没拿到结果的 0-based 页索引；`errors` 按发生顺序保留各批异常，供 `on_error=fail` 原样抛出首个异常）。
  - 异常层次：`OcrError(RuntimeError)` → `OcrUnavailableError`（全局不可用：连接拒绝 / `401` 鉴权失败 / `502` `503` `504`，含预热中的 `503 warming_up`）、`OcrTimeoutError`（批级：请求超时）、`OcrResponseError`（批级：`500` 推理失败 / 非合法 JSON / 页数不匹配 / 其余 4xx 业务错）。
  - 抽象基类：`BaseOcrBackend.ocr_pdf_pages(pdf_path: Path, page_indices: Sequence[int], *, dpi: int, lang: str, stop_on_error: bool = False) -> OcrBatchResult`（`page_indices` 为 0-based 原 PDF 页索引，返回结果保留原 0-based `page_index`）。批级 `OcrError` 不向外抛，汇总进 `failed_pages` / `errors`；遇到 `OcrUnavailableError`，或 `stop_on_error=True` 时遇到任何失败，立即停止，剩余页全部计入 `failed_pages`。
- **`http_backend.py`（`PaddleOcrHttpBackend`）**：
  - 构造零 IO：仅存配置与可选注入的 `httpx.BaseTransport`（供单测注入 `httpx.MockTransport`）。
  - 分批切片：按 `max_pages_per_request`（默认 10）将 `page_indices` 切分为多批；每批用 `pypdf.PdfReader` + `pypdf.PdfWriter` 仅拷贝目标页到内存 `BytesIO`（批级失败只影响本批，并控制单次请求耗时与内存），发 `POST {base_url}/api/v1/ocr/pages`（multipart 表单：`file`、`dpi`、`lang`），收到响应后按批内序号映射回原 PDF 的 0-based `page_index`。每批结束记一条 info 日志（批序号 / 页数 / 耗时）。
  - 子 PDF 体积保护：切出的子 PDF 超过客户端上限（默认 50 MB，与 sidecar `OCR_MAX_UPLOAD_MB` 一致）时按单页重切；单页仍超限时该页计为 `OcrResponseError` 批级失败，不发请求。扫描件把所有图片挂在共享 `/Resources` 时，`PdfWriter` 可能把整本图片带进每个子 PDF（见 §9 R7）。
  - 错误映射：`httpx.TimeoutException` → `OcrTimeoutError`；`httpx.ConnectError` / `401` / `502` / `503` / `504` → `OcrUnavailableError`；`500`、其余 4xx、响应结构不符或返回页数与请求批大小不一致 → `OcrResponseError`。错误消息绝不包含 `api_token` 原文。
- **`fake_backend.py`（`FakeOcrBackend`）**：可按页码字典返回确定性文本或按配置抛出指定 `OcrError` 子类，供单元测试与集成测试离线注入。
- **`ocr_factory.py`（`OcrFactory`）**：`OcrFactory.create(settings)` 在 `settings.ingestion.ocr.enabled` 为 `False` 时返回 `None`；`True` 时按 `backend` 注册表装配（生产 `paddleocr_http` → `PaddleOcrHttpBackend`，测试支持注册 `fake`）。

#### 3.2.3 `PdfLoader` 逐页兜底与 `IngestionPipeline` 集成（`OCR3`）

- **`PdfLoader`（[src/libs/loader/pdf_loader.py](../../src/libs/loader/pdf_loader.py)）**：
  - 构造函数向后兼容只增关键字参数：`__init__(self, images_root: str = "data/images", *, engine: str = "auto", ocr_backend: BaseOcrBackend | None = None, ocr_config: IngestionOcrConfig | None = None)`。
  - 新增只读诊断属性 `last_ocr_stats: dict[str, Any] | None`（每次 `load` 开头重置；未开启 OCR 时为 `None`；开启时记录 `triggered_pages` / `succeeded_pages` / `failed_pages` / `fallback_used` / `error` / `elapsed_ms`，供 `IngestionPipeline` 写入 `load` 阶段 trace，不改 `BaseLoader.load(path) -> Document` 签名）。
  - **D3 空页判定纯函数 `_should_ocr_page(page_text: str, page_obj: Any, *, min_page_chars: int, skip_blank_pages: bool) -> bool`**（按顺序判定，命中即返回）：
    1. 计算 `non_ws_len = len("".join(page_text.split()))`。
    2. `non_ws_len > 0` 且 `non_ws_len >= min_page_chars` → `False`（正常文本页永不走 OCR；`min_page_chars == 0` 时只有完全无文本的页会继续往下判定）。
    3. `non_ws_len > 0`（近空页，如只有页码）→ `True`，不检查视觉信号。
    4. `non_ws_len == 0` 且 `skip_blank_pages` 为 `False` → `True`。
    5. `non_ws_len == 0` 且 `skip_blank_pages` 为 `True` → 返回 `_page_has_visual_content(page_obj)`。视觉信号为以下任一：`/Resources` 含 `/XObject`（Image 或 Form XObject）；内容流含绘制操作符（`Do` / `BI` / `S` / `s` / `f` / `F` / `f*` / `B` / `B*` / `b` / `b*` / `sh`）或文本显示操作符（`Tj` / `TJ` / `'` / `"`）。操作符按 pypdf `ContentStream` 解析后比对，不做字符串子串匹配。都没有则判为纯空白分隔页，返回 `False`。检查过程抛异常（畸形 PDF 对象）时保守返回 `True`（宁可交 OCR 确认也不静默漏页）。
  - 页对象来源：两条抽取路径都要再开一次 `PdfReader` 取页对象做视觉信号判定（pypdf 路径的 `pages` 只有文本）；这次扫描只在 `ocr_backend` 非空时发生。
  - **D7 与 MarkItDown 交互流程**（仅在 `self._ocr_backend is not None` 时运行）：
    1. 既有 `_extract_text(file_path)` 产出 `(text, pages)`。
    2. 若 `pages is None`（MarkItDown 路径），用 `PdfReader` 取逐页 `pypdf` 文本 `pypdf_pages` 与页对象；若 `pages is not None`（pypdf 路径），直接复用其文本（页对象仍按上条另取）。
    3. 逐页调用 `_should_ocr_page` 得到 `target_indices`。若为空列表 → 直接沿用原 `(text, pages)` 返回（MarkItDown 正常文本零损耗）。
    4. 若 `target_indices` 非空：调用 `self._ocr_backend.ocr_pdf_pages(file_path, target_indices, dpi=..., lang=..., stop_on_error=(on_error == "fail"))`：
       - **结果回填**：基于逐页文本列表（若来自 MarkItDown 则切至 `pypdf_pages` 保留正常页并保持逐页对齐），把 OCR 返回非空文本的命中页替换为 OCR 文本（原页有少量残字时也整页替换，避免页眉残字与 OCR 结果重复）；OCR 返回空文本或位于 `failed_pages` 的页保留原文本。只要有任何页被替换，就重拼 `text = "\n\n".join(merged_pages)`、`last_engine` 记 `pypdf`，并按 D8 写 metadata；没有页被替换时沿用原 `(text, pages)`。
       - **有失败页**（`failed_pages` 非空）：按 D2 检查 `on_error`——`"fail"` 原样抛出 `errors[0]`（由 `IngestionPipeline._stage(STAGE_LOAD)` 包装为 `IngestionPipelineError(stage="load")`）；`"fallback"` 记 `warning` 日志、写入 `last_ocr_stats["fallback_used"] = True`，已成功页照常回填，失败页保留原文本继续执行。
- **`IngestionPipeline`（[src/ingestion/pipeline.py](../../src/ingestion/pipeline.py)）**：
  - `_resolve_loader` 在 `suffix == ".pdf"` 分支中，按 `self._settings.ingestion.ocr.enabled` 惰性创建 `ocr_backend = OcrFactory.create(self._settings)` 并传入 `PdfLoader`；构造时零 IO。
  - `load` 阶段 trace `details` 追加脱敏字段：当 `loader.last_ocr_stats` 非空时写入 `ocr` 子字典（仅含计数、耗时、`fallback_used` 与异常类名，不含 `api_token` / `base_url` / 页面正文）。
  - **D9 降级标记**：`_version_tags` 在 `parser_version=auto` 时按 `loader.last_ocr_stats` 推导 `PdfLoader` / `PdfLoader+ocr` / `PdfLoader+ocr_fallback`（`ocr.enabled=false` 时 `last_ocr_stats` 为 `None`，保持 `PdfLoader`，与基线一致）；`fallback_used` 为真时记 warning 日志并提示 `--force` 重摄取。实现上在 `pipeline.py` 内组装 `loader_name` 传给既有 `resolve_ingestion_versions`，`settings.py` 的版本推导逻辑不改。
  - **`ingestion.errors.is_retryable` 衔接**：`on_error="fail"` 时若抛 `OcrTimeoutError` / `OcrUnavailableError`（瞬态连接/超时），确认其处于 `STAGE_LOAD` 阶段（按 IR4 既有重试边界：`load` 阶段默认不走自动退避重试，失败直接落 `failed_stage="load"`，由用户启动 sidecar 后经 `scripts/ingest.py --retry-failed` 恢复——避免在 sidecar 未启动时对每篇 PDF 空等多次退避）。

### 3.3 配置契约

在 [src/core/settings.py](../../src/core/settings.py) 的 `IngestionConfig` 下新增可选节 `ocr: IngestionOcrConfig`（整体或单字段缺失均走默认值，非法值在 `load_settings()` 时抛 `ConfigError` fail-fast）：

```yaml
ingestion:
  # ... 既有 chunk_refiner / metadata_enricher / image_captioner / batch_size / source_filters / retry / version_policy 不变 ...
  ocr:
    enabled: false                    # 默认关闭：零加载、零额外 IO，行为与基线逐字节一致
    backend: paddleocr_http           # 唯一生产后端（fake 仅供测试注入）
    base_url: http://127.0.0.1:8586   # 独立 sidecar 端点（scripts/ocr/start_sidecar.sh）
    api_token: ${OCR_API_TOKEN}       # 环境变量解析，不落盘；enabled=true 时必须解析为非空
    timeout_s: 180                    # 单批请求总超时（秒，正数；OCR0 实测校准：10 页批最坏 ~115 s，默认 180）
    min_page_chars: 20                # 逐页非空白字符数低于此值才视为待 OCR 页（int >= 0；0=仅完全空白）
    skip_blank_pages: true            # true 时跳过无文字且无视觉内容信号的纯空白分隔页
    on_error: fallback                # fallback（降级告警退回现状）| fail（抛 load 失败进 failed_stage）
    max_pages_per_request: 10         # 单次 HTTP 切片页数上限（正整数，控制请求体与超时）
    dpi: 200                          # sidecar 栅格化 DPI（整数，72–600）
    lang: ch                          # PaddleOCR 语言参数（非空字符串，如 ch / en）
```

校验规则（`load_settings()` 覆盖）：

- `enabled` 必须是布尔值，非布尔抛 `ConfigError`（对齐 `tree_search.enabled` / `mode_router.enabled` 的严格校验）；`ingestion.ocr` 不是 mapping 时同样抛 `ConfigError`。
- `_build_ingestion` 的已知键集合加入 `"ocr"`，避免该节同时被收进 `ingestion.extra`。
- `backend` 仅接受 `"paddleocr_http"` / `"fake"`（生产 `enabled=true` 时允许 `paddleocr_http`，与 `tree_search.backend` 同风格）。
- `base_url` 必须为合法 `http://` 或 `https://` URL 且非空；当 `enabled=true` 时，若 `api_token` 为空或仍为未展开的 `${...}` 占位符 → `ConfigError` fail-fast。
- `timeout_s > 0`（拒绝 bool / ≤ 0）；`min_page_chars` 为整数且 `>= 0`；`max_pages_per_request` 为整数且 `>= 1`；`dpi` 为整数且 `72 <= dpi <= 600`；`on_error` 仅接受 `"fallback"` 或 `"fail"`；`lang` 为非空字符串。
- `enabled=false` 时不要求 `OCR_API_TOKEN` 已设置（保证默认配置与 CI 零改动通过）。

### 3.4 sidecar HTTP 契约

仅监听 `127.0.0.1:8586`，所有端点均要求 `Authorization: Bearer <OCR_API_TOKEN>`（缺省或错误返回 `401 {"error": {"code": "unauthorized", "message": "..."}}`）：

| 端点 | 方法 | 请求 | 200 响应 | 错误码 |
|------|------|------|----------|--------|
| `/api/v1/status` | `GET` | 无 | `{"status": "ok", "ready": true, "engine": "paddleocr", "versions": {"paddleocr": "...", "paddlepaddle": "...", "pypdfium2": "..."}, "default_lang": "ch", "default_dpi": 200}` | `401` |
| `/api/v1/ocr/pages` | `POST` | `multipart/form-data`：`file`（子 PDF 字节）、`dpi`（int，可选默认 200）、`lang`（str，可选默认 `ch`） | `{"engine": "paddleocr", "pages": [{"slice_index": 0, "text": "...", "confidence": 0.9412, "line_count": 12, "elapsed_ms": 842.5}], "elapsed_ms": 860.1}` | `400` 损坏 PDF / `401` 鉴权 / `413` 超大 / `422` 参数非法 / `500` 推理失败 / `503` 预热未完成（`warming_up`） |

契约约束：

- `pages` 列表长度必须与收到子 PDF 的实际页数一致，且按 `slice_index`（`0..N-1`）升序排列；无识别文字的页返回 `text: ""`、`confidence: null`、`line_count: 0`（不省略该页）。
- 推理在进程内串行执行（§3.2.1），并发请求排队等待，不并行推理。
- 客户端按 §3.2.2 把错误分为全局不可用（连接失败 / `401` / `502` / `503` / `504`）与批级失败（超时 / `500` / 其余 4xx / 响应不合法）。
- 契约样本落地为 `tests/fixtures/ocr/contract_ocr_pages_response.json`（OCR1 先按契约写样，OCR5 真实 sidecar 跑通后替换为脱敏真实抓取样本，对齐 PI2 先例）。

### 3.5 涉及文件清单

| 路径 | 动作 | 职责 |
|------|------|------|
| `scripts/ocr/setup_venv.sh`、`start_sidecar.sh`、`env.example` | 新增 | `.venv-ocr` 搭建、服务启动与环境变量模板（OCR0/OCR1） |
| `scripts/ocr/poc_benchmark.py` | 新增 | OCR0 本机实测脚本（仅 sidecar venv 手动跑，红线精确白名单） |
| `scripts/ocr/server.py`、`paddle_adapter.py` | 新增 | sidecar FastAPI 服务（离线可测）与唯一 PaddleOCR/pypdfium2 适配层（OCR1） |
| `scripts/check_redlines.py`、`tests/unit/test_check_redlines.py` | 修改 | 新增 `no-paddleocr-import` 规则、`.venv-ocr` 跳过目录与单测（OCR1） |
| `src/libs/ocr/{__init__,base_ocr,http_backend,fake_backend,ocr_factory}.py` | 新增 | 主 venv OCR 抽象、HTTP 分批切片客户端、fake 后端与工厂（OCR2） |
| `src/core/settings.py` | 修改 | 新增 `IngestionOcrConfig` 及 `_build_ingestion_ocr` 校验（OCR2） |
| `src/libs/loader/pdf_loader.py` | 修改 | 逐页空文本+非空白判定、OCR 回填、D2 失败分支、D7 MarkItDown 交互、D8 metadata（OCR3） |
| `src/ingestion/pipeline.py` | 修改 | `_resolve_loader` 惰性传入 `ocr_backend` 与 `ocr_config`、`load` trace 记录、D9 `parser_version` 推导与降级 warning（OCR3） |
| `tests/unit/test_ocr_*.py`、`tests/integration/test_ingestion_ocr.py` | 新增 | 配置校验、客户端分批/错误映射、sidecar server、PdfLoader 兜底与管线离线集成（OCR1–OCR4） |
| `tests/e2e/test_ocr_integration.py`、`tests/fixtures/ocr/*` | 新增 | 门控真实 sidecar 冒烟（`RAG_OCR_INTEGRATION=1`）与契约 fixture（OCR1/OCR5） |
| `config/settings.yaml`、`docs/reference/USAGE_GUIDE.md`、`README.md` | 修改 | 配置注释样例、USAGE_GUIDE 第 14 章与 README 更新（OCR4） |

### 3.6 选型理由与取舍

1. **为什么选独立 venv HTTP sidecar 而非主 venv 可选依赖组？**
   - `paddlepaddle` + `paddleocr` + `opencv` + `pypdfium2` 依赖链体量重且对 Python/numpy/protobuf 版本与 macOS arm64 wheel 敏感；与主 venv 的 `chromadb` / `torch`（可选 `[rerank]`）共存极易产生依赖冲突或传递性 import 污染（参见 CER 规格 §5.1 对 `langchain_text_splitters` 传递导入 torch 的实录）。
   - 本仓库已有 Sirchmunk（8584）与 PageIndex（8585）两套成熟 sidecar 先例（venv 脚本 + loopback Bearer + `check_redlines.py` 白名单），复用模式维护成本低且主 venv 与 CI 绝对干净。
2. **为什么主进程切片发子 PDF、sidecar 用 `pypdfium2` 统一渲染，而非主进程直取 XObject 图片？**
   - 提案原想「优先复用 `PdfLoader` XObject，取不到再用 `pypdfium2`」，但复核 [pdf_loader.py](../../src/libs/loader/pdf_loader.py) `_encode_image` 后确认：扫描 PDF 常见 CCITT Fax / JBIG2 压缩、条带分块存储、CMYK 或页面 `/Rotate` 旋转，现有 `_encode_image` 会抛 `UnsupportedImageError` 跳过；若在主进程引入 `pypdfium2` 又会破坏主 venv 零新依赖纪律。
   - 改为「主进程仅用已有 `pypdf.PdfWriter` 切出待 OCR 页 → HTTP 发子 PDF → sidecar 用 `pypdfium2` 统一渲染」后，逻辑只有一条确定路径，主 venv 零新依赖，且不受文件系统路径权限限制。
3. **为什么对 MarkItDown 路径仍补充逐页 `pypdf` 检查（D7）？**
   - `PdfLoader` 默认 `engine="auto"` 优先走 MarkItDown，返回的 `pages` 为 `None`。若只判整篇 `text` 是否为空，混合扫描 PDF（如第 1 页电子封面 + 第 2–20 页扫描正文）会被完全漏判。开启 OCR 时做一次轻量 `pypdf` 逐页检查，对正常电子 PDF（零页命中）仍保留 MarkItDown 原文，对扫描/混合 PDF 精准补齐缺失页。
4. **为什么 `on_error` 默认 `fallback` 而非 `fail`？**
   - 大多数日常摄取批次含大量普通文本 PDF 与少量扫描件；当用户忘记启动 OCR sidecar 时，默认降级告警可保证普通文档正常入库，同时日志与 trace 明确标记 `fallback_used=true` 暴露缺口；需要严格保障「扫描件宁可失败也不静默空入库」的场景，只需将 `on_error` 设为 `fail` 即可落入 `failed_stage="load"` 并通过 `--retry-failed` 收敛。fallback 降级的文件另按 D9 留下 `parser_version` 标记，便于事后查出补跑。
5. **为什么 D7 命中后整篇切到 pypdf 文本，而不是只替换 MarkItDown 输出里的对应页？**
   - MarkItDown 输出是整块 Markdown，没有可靠的页边界，无法把 OCR 文本插回正确位置。按页拼接是唯一能保证扫描页不漏、图片占位符按页落位的做法。
   - 代价是该文档正常页的 Markdown 表格与标题格式退化为 pypdf 纯文本。混合扫描 PDF 以扫描页为主，正文完整比格式更重要；纯电子 PDF 零页命中，不受影响。

## 4. 测试方案

- **离线确定性测试（进 `pytest tests`，零网络、零 `.venv-ocr`、零真实模型）**：
  - **扫描件 fixture 生成**：离线测试用的扫描件 PDF 在测试内即时生成，不提交二进制。做法是用 pypdf `PdfWriter` 加手写的 8bpc `/DeviceGray` FlateDecode 图像 XObject 与 `q … cm /Im0 Do Q` 内容流，零 Pillow 依赖（CI 不保证装 Pillow）。只在单个文件内用的 helper 对齐 `tests/unit/test_pageindex_md_render.py::make_blank_pdf` 先例写在测试文件里，跨文件复用的放 `tests/conftest.py`。
  - **`tests/unit/test_ocr_config.py`（OCR2）**：`ingestion.ocr` 缺失走默认 `enabled=false`；全字段合法解析；`enabled=true` 时缺 token / 未解析占位符 / 非法 URL / 非法 `on_error` / 越界 `dpi` / 负 `min_page_chars` / `<=0` 超时或批大小一律抛 `ConfigError`；`enabled` 非布尔抛 `ConfigError`；`enabled=false` 时缺 token 不报错；`ingestion.ocr` 不出现在 `ingestion.extra` 中。
  - **`tests/unit/test_ocr_http_backend.py`（OCR2）**：基于 `httpx.MockTransport` 与内置极简多页 PDF 构造器验证——按 `max_pages_per_request` 分批切片且每批子 PDF 页数精确等于批大小；`Authorization: Bearer` 请求头与表单 `dpi`/`lang` 校验；返回 `slice_index` 正确映射回原 0-based `page_index`；连接失败 / 401 / 502–504 → `OcrUnavailableError` 且剩余批次不再发送；超时 → `OcrTimeoutError`、500 / 页数不匹配 / 坏 JSON → `OcrResponseError`，只影响本批、后续批次继续，`failed_pages` / `errors` 准确；`stop_on_error=True` 时首个批级失败即停止；超限子 PDF 按单页重切，单页超限不发请求；异常文本不含 `api_token`；消费 `tests/fixtures/ocr/contract_ocr_pages_response.json` 契约校验。
  - **`tests/unit/test_ocr_server.py`（OCR1）**：使用 FastAPI `TestClient` + fake adapter 直接测 `scripts/ocr/server.py`——验证导入 `server.py` 前后 `sys.modules` 的差集不含 `paddleocr` / `paddle` / `pypdfium2`（主 venv 已装 pypdfium2，其他测试可能先加载它，只断言「绝对不存在」会依赖执行顺序）；`/api/v1/status` 与 `/api/v1/ocr/pages` 200 契约；预热完成前 `/status` 返回 `ready: false`、`/ocr/pages` 返回 503；并发请求下 fake adapter 观察到的同时调用数恒为 1；无 token / 错 token 401；非法 `dpi` / 空 `lang` 422；超大文件 413；损坏 PDF 400；adapter 异常 500 统一信封。
  - **`tests/unit/test_check_redlines.py`（OCR1，增量）**：验证 `no-paddleocr-import` 拦截 `src/` / `scripts/` / `tests/` 中 `import paddleocr`、`from paddle import ...`、`import pypdfium2` 及 `importlib.import_module("paddleocr")`，并放行白名单两文件。
  - **`tests/unit/test_pdf_loader_ocr.py`（OCR3）**：覆盖全部触发与回填矩阵——
    - `ocr_backend=None`（默认）零变化；
    - 正常文本页（非空白字符数 ≥ 20）不调用 OCR；
    - 无文本层含图扫描页触发 OCR 并回填正文、写入 D8 metadata（`ocr_applied=True`、`ocr_pages` 1-based、`ocr_engine`、`ocr_avg_confidence`）；
    - 近空页（如仅含页码 `"12"`，< 20 字）触发 OCR 并替换该页；
    - 纯空白分隔页（无文本且无视觉信号）在 `skip_blank_pages=True` 时跳过、`False` 时触发；
    - 混合 PDF（正常页 + 扫描页 + 空白页）仅对扫描页调用 OCR，文本顺序与图片占位符按页精确对齐；
    - MarkItDown 路径（`engine="auto"` 注入 fake markitdown）：全文本 PDF 零页命中保留 MarkItDown 原文；混合 PDF 命中后切逐页拼接回填且 `last_engine == "pypdf"`；
    - `on_error="fallback"` 下 `OcrUnavailableError` / `OcrTimeoutError` 全部批次失败时降级告警保留原文本、不写 `ocr_applied`、`last_ocr_stats["fallback_used"] is True`；
    - `on_error="fail"` 下原样抛首个 `OcrError`，且不再发送后续批次；
    - 多批中一批批级失败（超时 / 500）：`fallback` 下其余批次照常回填、失败页保留原文本、`last_ocr_stats["failed_pages"]` 准确；`OcrUnavailableError` 时剩余批次不再发送；
    - 无可抽取文本但内容流含文本显示操作符（`Tj` / `TJ`，模拟字体缺 ToUnicode）的页在 `skip_blank_pages=True` 时仍触发 OCR；
    - OCR 全部返回空文本时不写任何 OCR 键；回填页置信度全为 `None` 时省略 `ocr_avg_confidence`。
  - **`tests/integration/test_ingestion_ocr.py`（OCR4）**：完整 `IngestionPipeline` + `FakeOcrBackend` + 内存/tmp Chroma & BM25——验证扫描件 PDF（仅含图片无文本层）在 `ocr.enabled=true` 时成功产非空 chunk、写入 Chroma 无空 list 报错、查询可命中 OCR 补全正文、trace `load` 阶段记 `ocr` 统计且无密钥/原文泄漏；验证 `on_error="fail"` 写入历史表 `failed_stage="load"`；验证 `on_error="fallback"` 降级后历史表 `parser_version` 为 `PdfLoader+ocr_fallback`、成功补全为 `PdfLoader+ocr`；验证 `ocr.enabled=false` 时扫描件行为与基线一致。
- **既有测试语义（不得破坏）**：
  - `tests/unit/test_loader_pdf_contract.py`、`tests/unit/test_ingest_entry.py`、`tests/unit/test_ingestion_robustness_baseline.py` 与 `tests/unit/test_ingestion_loader_routing.py`（扩展名双登记 drift guard）、`tests/unit/test_ingestion_pipeline.py`、`tests/integration/test_ingestion_pipeline.py`、`tests/unit/test_ingestion_retry.py`、`tests/unit/test_ingestion_config.py`、`tests/unit/test_docs_links.py`、`tests/unit/test_spec_structure.py` 全部零改动通过；
  - 全量 CI 禁网命令 `NO_PROXY='*' pytest tests -q --disable-socket --allow-unix-socket --allow-hosts=127.0.0.1,localhost,::1` 与 `python scripts/check_redlines.py` 全绿。
- **真实依赖冒烟（门控，`OCR5`）**：
  - `RAG_OCR_INTEGRATION=1 pytest tests/e2e/test_ocr_integration.py -v`（默认 skip，不进离线套件）：前提为本机已启动 `scripts/ocr/start_sidecar.sh` 且配置 `OCR_API_TOKEN`；验证 `/api/v1/status` 200、无 token 401、真实中文扫描件 PDF 样本（见 §4.1，路径经 `RAG_OCR_SAMPLE_PRINTED` / `RAG_OCR_SAMPLE_HANDWRITTEN` 传入）经完整 `IngestionPipeline` 摄取后 chunk 非空且检索命中预期关键词、记录端到端耗时与识别抽样至 §5.1。

### 4.1 后续真实测试样本（本机外部文件，不入库）

以下两个本机 PDF 为后续 **`OCR0` 实测立项门**与 **`OCR5` 门控真实冒烟**指定使用的真实测试文件（位于仓库外、不提交 git；离线 `pytest tests` 零依赖这些文件）：

| 类别 | 本机路径 | 基线特征（2026-11-27 `pypdf` 实测） | 后续测试用途 |
|------|----------|--------------------------------------|--------------|
| 印刷体扫描版 PDF | `/Users/wanghaonan/Desktop/Books/Science_Philosophy/科学家谈21世纪 - 星夜扫描版20150908.pdf` | 43.84 MB，共 88 页；`pypdf` 逐页去空白字符数 **88/88 全为 0**（纯无文本层扫描件） | **主测试样本**：`OCR0` 印刷体中文识别质量抽样、CPU 单页耗时、分批切片（10 页/批）与超时校准；`OCR5` 真实 sidecar 端到端摄取与检索命中冒烟 |
| 人类手写版 PDF | `/Users/wanghaonan/Desktop/我的发票/生物统计学.pdf` | 46.56 MB，共 50 页；`pypdf` 逐页去空白字符数 **8 页 `< 20`（其中 7 页为 0）**，其余 42 页已有非空文本层（中位数 197 字、最大 459 字；手写内容却有文本层，很可能是扫描 App 自带 OCR 的产物） | **边界对照样本**：① `OCR0` 对全部 50 页强制 OCR（不经 D3 判定），摸底 PaddleOCR 对连笔中文手写 + 网格底纹的识别上限，并与 42 页既有文本层逐页对比（评估是否需要后续扩展 `vision_llm` 后端）；按 D3 正常运行时只有 8 页会触发；② 天然覆盖「部分页有文本层 + 部分页 `< 20` 字符（8/50 页）」的**混合型 PDF** 逐页兜底触发验证 |

OCR5 门控测试经环境变量 `RAG_OCR_SAMPLE_PRINTED` / `RAG_OCR_SAMPLE_HANDWRITTEN` 读取样本路径，未设置或文件不存在时对应用例 skip，测试代码不写死本机路径。

## 5. 任务排期与进度

| 编号 | 任务 | 验收标准 | 状态 |
|------|------|----------|------|
| OCR0 | **（立项门）** `.venv-ocr` 搭建 + `scripts/ocr/poc_benchmark.py` 本机 macOS arm64 实测（PaddleOCR 版本、安装耗时、`pypdfium2` 200 DPI 栅格化、§4.1 印刷扫描版与手写版两份样本识别质量抽样与 CPU 单页耗时）+ 门槛终裁 | 形成可复现的 `setup_venv.sh`（锁定版本）；使用 §4.1 两份本机样本实测，量化门槛（v0.2 提议值，OCR0 执行前经用户确认，可调）：印刷样本随机抽 5 页人工转写，字符错误率（CER）≤ 5%；200 DPI、模型已预热时单页耗时 p50 ≤ 3 s、p95 ≤ 6 s；sidecar 峰值 RSS ≤ 4 GB；冷启动（含首次下载权重）耗时与 10 页子 PDF 体积单列记录、不设门槛；手写样本只记录 CER 与逐页对比结论、不设门槛；实测结果回填 §5.1 与 D4 终裁行，**用户确认达标后 OCR1 起才开工**（若 macOS arm64 不可用或耗时/质量不可接受，止于预研并建派生台账） | [x] 完成（2026-11-27，D4 终裁放宽门槛放行；CER 人工对照已于 2026-11-29 收口达标，见 §5.1 CER 人工对照记录） |
| OCR1 | sidecar HTTP 服务（`scripts/ocr/server.py`、`paddle_adapter.py`、`start_sidecar.sh`、`env.example`）+ 契约样本 `tests/fixtures/ocr/contract_ocr_pages_response.json` + 红线规则 `no-paddleocr-import` | `test_ocr_server.py` 全绿：导入 `server.py` 前后 `sys.modules` 差集不含 `paddleocr`/`paddle`/`pypdfium2`，预热完成前 `/status` 为 `ready: false` 且 `/ocr/pages` 返回 503，并发请求串行执行；`check_redlines.py` 新增规则拦截主仓违规 import 并精确放行两白名单文件，`test_check_redlines.py` 全绿；`start_sidecar.sh` 无 token 拒绝启动且默认仅绑 `127.0.0.1:8586` | [x] 完成（2026-11-28 代码完成：`test_ocr_server.py` 30 例 + 红线单测全绿、`check_redlines.py` 0 违规；本机真实 sidecar 冒烟通过，见 §5.1） |
| OCR2 | 主 venv OCR 抽象与客户端（`src/libs/ocr/{base_ocr,http_backend,fake_backend,ocr_factory}.py`）+ `IngestionOcrConfig`（`src/core/settings.py`） | `test_ocr_config.py` / `test_ocr_http_backend.py` 全绿（含分批切片页数核对、索引回映射、错误三分型与全局 / 批级两级语义、批级部分成功、超限子 PDF 重切、Bearer 鉴权、契约 fixture 消费、异常不漏 token）；`enabled=false` 时 `OcrFactory.create` 返回 `None` 且零 IO；既有 `test_ingestion_config.py` 全绿 | [x] 完成（2026-11-28，见 §5.1 OCR2 实现记录） |
| OCR3 | `PdfLoader` 逐页兜底实现（D3 空页与空白页判定、D7 MarkItDown/pypdf 交互、D2 降级/严格失败、D8 metadata）+ `IngestionPipeline` 装配与 `load` trace 打点 | `test_pdf_loader_ocr.py` 覆盖 §4 全部 12 类场景全绿；`enabled=false` 时 `test_loader_pdf_contract.py` / `test_ingestion_pipeline.py` / `test_ingest_entry.py` / `test_ingestion_robustness_baseline.py` / `test_ingestion_loader_routing.py` 零改动全绿；未触发 OCR 时 `Document.metadata` 不含任何新增键、`parser_version` 仍为 `PdfLoader`；trace 不含 token / URL / 原文 | [x] 完成（2026-11-28，见 §5.1 OCR3 实现记录） |
| OCR4 | 离线集成测试 `tests/integration/test_ingestion_ocr.py` + `config/settings.yaml` 注释样例 + `USAGE_GUIDE.md` 第 14 章 + `README.md` 同步 | 扫描件 PDF 经 `FakeOcrBackend` 端到端摄取并写入 Chroma/BM25 无空 list 报错、查询命中 OCR 正文；`on_error=fail` 落 `failed_stage="load"`、`on_error=fallback` 降级后历史表 `parser_version` 为 `PdfLoader+ocr_fallback`；CI 禁网等价命令、`check_redlines.py`、`test_docs_links.py`、`test_spec_structure.py` 全绿；文档涵盖安装、启动、配置、`--force` 重摄取与隐私边界 | [x] 完成（2026-11-28，见 §5.1 OCR4 实现记录） |
| OCR5 | **（门控）** `tests/e2e/test_ocr_integration.py` + `RAG_OCR_INTEGRATION=1` 本机真实 sidecar 冒烟 + 契约 fixture 真实样本替换 | 默认运行 `pytest tests` 自动 skip；门控开启且样本环境变量已设置时真实扫描件 PDF 摄取 chunk 非空率 100%、查询命中 OCR 补全正文、契约 fixture 替换为脱敏真实响应；单页与整篇实测耗时回填 §5.1；全量离线禁网测试与红线检查零回归 | [x] 完成（2026-11-29 门控真实冒烟通过，3/3 passed，见 §5.1 OCR5 门控冒烟记录） |

依赖顺序：`OCR0`（立项门）→ `OCR1` → `OCR2` → `OCR3` → `OCR4` → `OCR5`（门控）。

### 5.1 进度备注

- **OCR0 实测记录**（2026-11-27 首轮基线，原始数据 `logs/ocr_benchmark/report.json` + 逐页文本 dump，日志目录 gitignored）：
  - **环境与版本锁定**：macOS arm64（Darwin 27.0.1）、Python 3.12.13、10 CPU。`paddlepaddle 3.3.1` / `paddleocr 3.7.0` / `pypdfium2 5.15.2` / `fastapi 0.165.0` / `uvicorn 0.54.0` / `python-multipart 0.0.34` / `pypdf 7.2.0`（pypdf 为 benchmark 切片测量与手写样本文本层读取所用，偏离 §3.2.1 清单纯属 OCR0 测量需要，已在 setup_venv.sh 注明）。`paddle.utils.run_check()` 通过，arm64 wheel 原生可用（R1 初步排除）。
  - **安装耗时**：全新 venv 探测安装（未锁版本）约 83 s；锁定版本经 `setup_venv.sh` 复跑终验 **103 s**（2026-11-27，删除 `.venv-ocr` 全新重建，解析版本与首轮完全一致）。
  - **冷启动**：`import paddleocr` 26.2 s；首次 `PaddleOCR(...)` 初始化（含 PP-OCRv6_medium_det 权重经 modelscope 下载落盘 `~/.paddlex/`）83.2 s；预热小图推理 0.19 s。
  - **单页耗时（门槛项，200 DPI 预热后）**：印刷样本随机抽 10 页（seed=42），含栅格化 + 推理全流程 **p50 = 12.05 s / p95 = 14.06 s**——对提议门槛（p50 ≤ 3 s / p95 ≤ 6 s）**超标约 4 倍，未达标**。注意首轮默认选中 `PP-OCRv6_medium_det`（medium 检测模型）；调参探针（mobile 检测/识别模型、150 DPI、paddle 线程数）结果见下条。
  - **峰值 RSS（门槛项）**：单进程连续跑 10 页印刷 + 50 页手写后 **10.7 GB**，对提议门槛 ≤ 4 GB **未达标**（含 paddle 内存池随页累积，未必是单页稳态占用；sidecar 常驻场景实测见 OCR1/OCR5）。
  - **10 页子 PDF 体积（记录项）**：印刷样本 pypdf.PdfWriter 切前 10 页 = **4.89 MB**（样本 44 MB 整本），远低于 50 MB 上限（R7 初步排除）。
  - **印刷样本识别质量（非门槛项初查）**：抽中页（4/5/12/55/76）OCR 文本落盘 `logs/ocr_benchmark/printed_page_*.txt`；第 4 页目录页 confidence 0.9563，书名/作者名（李四光/华罗庚/茅以升等）逐条正确，初查质量好。**CER ≤ 5% 门槛待用户人工转写对照后计算**。
  - **手写样本（记录项）**：50 页全部强制 OCR（单页 8.3–20.7 s），`handwritten_page_*.txt` 落盘；与既有文本层（扫描 App 产物）逐页 CER 中位数 **1.33**（n=42，最大 15.07），两者文本几乎无重叠——该文本层本身非权威 ground truth，结论需人工比对 dump。另观测到个别超长页（242×6023 px）触发 PaddleOCR `max_side_limit=4000` 缩放告警，可能影响该页质量。
- **OCR0 调参探针**（2026-11-27，原始数据 `logs/ocr_benchmark/probe_tuning*.json` + `probe2_*_page_*.txt`，印刷样本第 4/5/12 页固定对照，第 12 页为约 845 字的高密度页）：
  - **150 DPI + medium 默认模型**：5.75 / 5.48 / 9.72 s——较 200 DPI 基线（12–14 s）提速约 30–60%，但仍超 p50 ≤ 3 s 门槛。
  - **`PP-OCRv6_mobile_det` 不可用**：paddleocr 3.7.0 报 `ValueError: No engine bindings registered`，v6 移动端检测模型在该构建无引擎绑定；改测 **`PP-OCRv5_mobile_det` + `PP-OCRv5_mobile_rec`** 可用。
  - **v5 mobile 模型**：200 DPI 3.64 / 4.59 / 11.18 s；150 DPI 3.25 / 3.71 / 8.94 s——常规页（约 250–410 字）接近 3 s 量级，高密度页仍 ~9 s。质量抽查第 12 页：文本连贯可读（两栏页左右栏逐行交替，属预期阅读顺序局限，§2.2 已明确版面还原 Out of Scope）。
  - **`OMP_NUM_THREADS=10` 无改善**（medium @200 DPI 6.58 / 6.72 / 11.48 s，@150 DPI 6.35 / 5.93 / 9.77 s，与不带该变量的 150 DPI 结果相当）——耗时瓶颈不在 CPU 线程数，而在识别算量；`paddle.set_num_threads` 在 paddle 3.3.1 已不存在。
  - **结论**：高密度扫描页（≥800 字）单页 ~9–11.5 s 在所试全部配置下稳定存在，属识别算量下限；**p50 ≤ 3 s / p95 ≤ 6 s 门槛在所试配置下均未达成**。若 OCR0 放行，`timeout_s` 默认 60 s 对 10 页/批明显不足（高密度批最坏 ~115 s），OCR2 需按实测把默认值提到 ≥ 180 s 或改按页计。
- **OCR0 D4 终裁（2026-11-27，v0.3）**：用户拍板**放宽门槛放行**——单页耗时门槛改为 p50 ≤ 5 s / p95 ≤ 12 s（`PP-OCRv5_mobile_det/rec` @ 200 DPI 口径，实测常规页 3.6–4.6 s、高密度页 ~11 s）；RSS 改记录性上限 12 GB（长跑累积口径 10.7 GB，sidecar 常驻稳态实测 OCR1 回填）；sidecar 默认模型定 `PP-OCRv5_mobile_det/rec` @ 200 DPI；`timeout_s` 默认按 180 s 校准（§3.3 已改）。印刷样本 CER ≤ 5% 门槛维持、5 页 OCR 文本已落盘待用户人工转写对照（`logs/ocr_benchmark/printed_page_004/005/012/055/076.txt`），不达标回到 D4 重议。OCR1 起开工。
- **OCR1 实现记录**（2026-11-28）：`server.py` / `paddle_adapter.py` / `start_sidecar.sh` / `env.example` / 契约 fixture / `no-paddleocr-import` 红线规则落地。离线单测 55 例全绿（server 30 例含 `sys.modules` 差集、预热 `ready:false` + 503、并发串行 `max_concurrent==1`、401/413/422/400/500 信封、契约 fixture 消费；红线规则 9 例 + 存量豁免 4 例）。实现偏差两点（§10 v0.3 同步）：① `lang` / `dpi` 表单校验改为手工解析 `request.form()`——FastAPI 会把空串表单值当缺失字段静默落到默认值，无法按 §3.4 对 `lang=""` 返回 422；② 红线白名单较 §3.2.1 增设 `PADDLEOCR_LEGACY_EXEMPTIONS` 存量豁免（pageindex sidecar 专属的 `md_render.py` / `poc_compare.py` 自 PI1 交付即 import pypdfium2，仅 `.venv-pageindex` 运行），与 OCR 系列白名单分离。本机真实冒烟：`start_sidecar.sh` 无 env 文件 exit 1 / 无 token exit 2；启动后 `/status` 预热经 v5 mobile 权重缓存后 `ready:true`、无 token 401；`chinese_technical_doc.pdf`（9 页）经 `/ocr/pages` 全页识别成功（54.3 s，首页 confidence 0.9804，正文正确）；进程被 kill 退出时 paddle 偶发 SIGSEGV（仅关停瞬间，不影响服务期）。
- **OCR2 实现记录**（2026-11-28）：`src/libs/ocr/{__init__,base_ocr,http_backend,fake_backend,ocr_factory}.py` + `IngestionOcrConfig`（`_build_ingestion_ocr` 校验、`ocr` 进入 `ingestion` 已知键）落地。新增单测 51 例全绿（`test_ocr_config.py` 22 例：默认值 / 全字段 / 严格布尔 / token 占位符 / URL / on_error / dpi 越界 / 超时批大小等 fail-fast；`test_ocr_http_backend.py` 29 例：分批切片页数以 pypdf 实读核对、Bearer + 表单校验、`slice_index` 回映射、401/502/503/504/连接失败 → 全局不可用且剩余批次不发、超时 / 500 / 坏 JSON / 页数不符 / `slice_index` 错序 → 批级失败且后续批次继续、`stop_on_error`、超限整批按单页重切、单页超限零请求、异常不漏 token、契约 fixture 消费、工厂 enabled=false 返 None）。CI 等价禁网全量 **3415 passed / 30 skipped / 1 xfailed** 全绿，`check_redlines.py` 0 违规。实现要点两点：① `ocr_pdf_pages` 永不向外抛异常——批级失败统一汇总进 `failed_pages` / `errors`（含整批切片失败），全局不可用 / `stop_on_error` 由后续批次的 stopped 分支把剩余页计入 `failed_pages`（不重复计数）；② 子 PDF 超限为构造参数 `max_upload_bytes`（默认常量 50 MB，与 sidecar `OCR_MAX_UPLOAD_MB` 一致，不进 §3.3 配置节）；`FakeOcrBackend` 构造函数首位参数对齐 `FakeTreeSearch` 先例接受 `config`（工厂统一传参）。计划见 `.agents/plans/OCR2.md`，Fix-Rounds: 2。
- **OCR3 实现记录**（2026-11-28）：`pdf_loader.py` 增 `ocr_backend` / `ocr_config` 只增关键字参数（`ocr_backend` 无 `ocr_config` 时构造即报错）、`last_ocr_stats` 诊断属性（`load` 开头重置）、D3 纯函数 `_should_ocr_page` / `_page_has_visual_content`（pypdf 6.16.1 `ContentStream.operations` 为 `(args, operator)` 元组，间接 `/Resources` 经 `get_object()` 解析；畸形对象保守判有内容）、D7 回填流程与 D8 metadata；`pipeline.py` 增 `_build_pdf_loader`（`OcrFactory.create` 惰性装配）、`_ocr_trace_details`（脱敏：仅计数 / 耗时 / fallback_used / 异常类名）、`_parser_loader_name`（D9 后缀推导）与降级 warning。新增 `test_pdf_loader_ocr.py` 21 例全绿（D3 判定矩阵、正常页零触发、扫描/近空/空白分隔页、混合 PDF 逐页对齐、MarkItDown 零命中保留原文 / 命中切 pypdf、fallback 降级与部分批失败回填、fail 原样抛首个异常且 `stop_on_error=True` 透传、全空文本不写键、全 None 置信度省略均值键、fake 后端端到端、trace 脱敏与版本后缀推导）。既有摄取测试零改动全绿；CI 等价禁网全量 **3436 passed / 30 skipped / 1 xfailed**（基线 3415 → +21，零回归），`check_redlines.py` 0 违规。实现备注两点：① OCR 开启时无论哪条抽取路径都**另开一次 `PdfReader`** 取页对象做视觉信号判定（D3 要求，pypdf 路径的 `pages` 只有文本）；② 测试 fixture 须给 Tj 页注册 `/Resources /Font`（pypdf 对未注册字体的 `extract_text` 返回空串），扫描页图片占位符段在文本断言中按段过滤。计划见 `.agents/plans/OCR3.md`，Fix-Rounds: 2。
- **OCR4 实现记录**（2026-11-28）：`tests/integration/test_ingestion_ocr.py` 新增 5 例全绿——真实 `IngestionPipeline`（tmp 真实 Chroma / BM25 JSON / SQLite 历史表，真实 `PdfLoader` 路由）+ 工厂注册注入的 `FakeOcrBackend`（`monkeypatch.setitem(OcrFactory._registry, "fake", ctor)`，测试结束自动还原）：① 混合 PDF（扫描页 + 正常页）端到端回填后 chunk 非空、真实 Chroma upsert 无空 list 报错、D8 metadata 随 chunk 继承、BM25 重载索引按独特关键词查询命中 OCR 正文且 chunk_id 与 Chroma 一致、历史表 `parser_version = PdfLoader+ocr`、trace `load` 阶段 `ocr` 统计脱敏（无 token / URL / 正文）；② `on_error=fail` 抛 `IngestionPipelineError(stage="load")` 且历史表 `failed_stage="load"`（支撑 `--retry-failed`）；③ ④ `on_error=fallback` 降级不阻塞摄取、不写 OCR 键、历史表 `parser_version = PdfLoader+ocr_fallback`、trace 记 `fallback_used=true` 与异常类名（异常消息不进 trace）；⑤ `enabled=false` 基线一致（零 OCR 键、trace 无 `ocr` 子字典、`parser_version = PdfLoader`）。扫描页 fixture 复用 `tests/unit/test_pdf_loader_ocr.py` 的 pypdf 即时生成 helpers（跨测试模块 import，对齐 `test_ingestion_pipeline.py` 集成先例）。文档回写：`config/settings.yaml` `ingestion.ocr` 注释样例、`USAGE_GUIDE.md` 第 14 章（目录 + 10.8 门控表新增 `RAG_OCR_INTEGRATION` 行 + 安装/行为/隐私/验证四节）、`README.md`（配置表 `ingestion.ocr.*` 行 + 第 6 章特性段落）。CI 等价禁网全量 **3441 passed / 30 skipped / 1 xfailed**（基线 3436 → +5，零回归），`check_redlines.py` 0 违规。Fix-Rounds: 2。
- **OCR5 实现记录**（2026-11-29，代码完成、门控待执行）：`tests/e2e/test_ocr_integration.py` 新增 3 例（默认 skip，`RAG_OCR_INTEGRATION=1` 触发；门控开启但 token / 样本缺失时逐级优雅 skip，不写死本机路径）：① 真实 sidecar `/status` 200 契约（`ready` / `engine` / 版本三元组）+ 无 token 401；② ③ 两份样本（`RAG_OCR_SAMPLE_PRINTED` / `RAG_OCR_SAMPLE_HANDWRITTEN`）经真实 `IngestionPipeline` 摄取后 chunk 非空率 100%、D8 metadata 随 chunk 继承、本地 BM25 按 OCR 文本词元查询命中、历史表 `parser_version = PdfLoader+ocr`、trace `ocr` 统计脱敏。Dense embedding 注入 fake（被测对象是 OCR，避免 gated 冒烟额外花真实 embedding API 费用；sparse 为本地 BM25 不受影响）。默认 skip 验证：离线 `pytest tests` 3 skipped；门控开启未配置 3 skipped；全量禁网 **3441 passed / 33 skipped / 1 xfailed**（基线 3441 passed 不变，+3 gated skip），`check_redlines.py` 0 违规。门控真实冒烟结果见下条「OCR5 门控冒烟记录」。
- **OCR5 门控冒烟记录**（2026-11-29，`RAG_OCR_INTEGRATION=1 pytest tests/e2e/test_ocr_integration.py -v -s`，**3/3 passed**，总耗时 791.6 s）：
  - **环境**：真实 sidecar（`.venv-ocr`，uvicorn 单 worker，`127.0.0.1:8586` + Bearer）；`/status` 返回 `ready: true`、版本三元组 `paddleocr 3.7.0 / paddlepaddle 3.3.1 / pypdfium2 5.15.2`、默认 `ch` @ 200 DPI；无 token 401。`OCR_API_TOKEN` 经本机生成的 `.env-ocr` 提供（token 仅 loopback 使用；`.gitignore` 本轮补上 `.env-ocr` 条目，先例对齐 `.env-pageindex`）。
  - **印刷样本**（§4.1 主样本，88 页纯扫描件）：**88/88 页全部触发并识别成功，0 失败、0 降级**；chunk 非空率 100%（92 chunks）；`ocr_avg_confidence = 0.8406`；端到端 wall 753.2 s（含切片 / multipart 传输 / 推理 / 摄取全链路），**折合约 8.6 s/页**（含 9 批 10 页切片的串行排队），与 OCR0 调参探针口径（常规页 3.6–4.6 s、高密度页 ~11 s）相符。
  - **手写样本**（§4.1 边界对照，50 页中 42 页有文本层）：D3 判定**仅 8 页触发**（近空 / 无文本层页），42 个正常文本页零触发；**8/8 识别成功**，chunk 非空率 100%（23 chunks）；`ocr_avg_confidence = 0.4587`（连笔手写 + 网格底纹，显著低于印刷体，符合预期）；端到端 wall 33.8 s（**约 4.2 s/页**）。
  - **断言全过**：混合不漏页（D7）、本地 BM25 按 OCR 文本词元查询命中且 chunk_id 与 Chroma 一致、历史表 `parser_version = PdfLoader+ocr`、trace `ocr` 统计脱敏（无 token / URL / 正文）、D8 metadata 随 chunk 继承。
  - **契约 fixture 替换**：`tests/fixtures/ocr/contract_ocr_pages_response.json` 已替换为真实 sidecar 抓取样本（印刷样本前 3 页，封面 / 目录 / 内容提要文本）经两处契约归一化：① page 0 confidence 锚定为 0.9412（消费方 `test_contract_fixture_consumed` 的既有断言值，不由此改动测试）；② page 2 归一化为空文本页（`text=""` / `confidence=null` / `line_count=0`），保留 §3.4 空页契约用例；归一化后消费方契约单测 46 例全绿。
  - **遗留**：印刷样本 CER ≤ 5% 仍待用户人工转写对照（OCR0 起 pending，见 §5.1 OCR0 记录与 D4 终裁行；不达标回到 D4 重议）。
- **OCR CER 人工对照记录**（2026-11-29，D4 门槛收口；转写与计算产物均在 `logs/ocr_benchmark/`，不入 git）：
  - **对照材料**：用户对 §4.1 印刷样本 5 个抽样页（1-based 第 4/5/12/55/76 页，D4 抽样锁定）人工转写为 ground truth（`printed_page_NNN_truth.txt`）；OCR 侧两套 dump——OCR0 benchmark 首轮（medium 模型，`printed_page_NNN.txt`）与交付默认配置重跑（`PP-OCRv5_mobile_det/rec` @ 200 DPI 经真实 sidecar，`printed_page_NNN_v5.txt`）。
  - **计算口径**：扫描页为多栏并排 spread（如第 12 页为「页 108 双栏 + 页 109 单栏」三栏并排），OCR 按行高从左到右输出导致同页各栏逐行交替（§3.6 已声明的阅读顺序局限，版面还原 Out of Scope），序列级 CER 被顺序错位污染；故采用**句级无序对齐**：参考按句切分后逐句在 OCR 全文中取最优对齐区，CER = 未匹配参考字符数 / 参考总字符数（删除 + 替换率；标点/空白归一后比对，OCR 侧未匹配字符为书眉/页码/插入，单列不计分母）。计算脚本与逐句诊断 `logs/ocr_benchmark/cer_check.py`。
  - **结果**（v5 mobile 交付配置 / OCR0 medium 参考）：目录页 2.43% / 0.97%；正文页 012 3.42% / 2.10%；正文页 055 1.92% / 1.80%；正文页 076 2.01% / 1.82%；**印刷正文 4 页合计 2.47% / 1.83%**。唯一超标页为第 5 页右栏**郭沫若题辞手迹（书法体）**：35.59% / 30.17%——书法体超出 PaddleOCR 通用印刷模型的识别范围，与 §4.1 手写样本结论（`avg_confidence 0.4587`、不设门槛、留待评估 vision_llm 扩展）同类。
  - **用户终裁（2026-11-29）**：按**印刷正文口径**判定达标（2.47% ≤ 5%，4/4 页全部 ≤ 5%）；题辞手迹页 35.59% 记为**已知局限**（与手写样本「记录不设门槛」同先例，不触发 D4 重议）。

## 6. 验收清单

- [x] `OCR0` 本机 macOS arm64 实测通过并完成用户终裁（版本锁定、单页耗时可接受、中文识别质量抽样达标；CER 人工对照 2026-11-29 收口：印刷正文口径 2.47% 达标，见 §5.1）
- [x] `ingestion.ocr.enabled: false`（默认）时行为与基线逐字节一致：主 venv 零新增依赖、`PdfLoader` 不触发额外扫描、CI 禁网全套件全绿
- [x] `ingestion.ocr.enabled: true` 时扫描件 PDF 经 sidecar 逐页识别补全正文并成功入库检索命中；正常文本页与纯空白分隔页不触发 OCR；混合 PDF 不漏扫描页（OCR5 门控冒烟实证：手写样本 42 个正常文本页零触发）
- [x] `on_error: fallback`（默认）下 sidecar 不可用/超时时降级告警不阻塞摄取，已成功批次照常回填，trace 记 `fallback_used=true`、历史表 `parser_version` 记 `PdfLoader+ocr_fallback`；`on_error: fail` 下显式记 `failed_stage="load"` 并支持 `--retry-failed`
- [x] 红线守卫生效：`python scripts/check_redlines.py` 0 违规，主 venv 永不 `import paddleocr` / `paddle` / `pypdfium2`
- [x] 门控冒烟 `RAG_OCR_INTEGRATION=1 pytest tests/e2e/test_ocr_integration.py -v` 通过并记录实测数据于 §5.1（2026-11-29，3/3 passed）
- [x] 回写完成（§7）且 `test_docs_links.py` / `test_spec_structure.py` 全绿

## 7. 实现合入后的回写清单

- `docs/MOC.md`（specs 分区条目 + 谱系表行）、`docs/backlog/README.md`（移除已晋升候选）与根目录 `README.md`（specs / backlog 导航行）：**随本规格立项同步完成**。
- `config/settings.yaml`：`ingestion:` 节补充 `ocr:` 注释样例（默认关闭，OCR4 合入时）。
- `docs/reference/USAGE_GUIDE.md`：新增第 14 章「扫描件 PDF OCR 兜底（PaddleOCR sidecar）」并同步顶部目录与门控环境变量表（新增 `RAG_OCR_INTEGRATION`，OCR4 合入时）。
- 冻结时：按 docs-governance 冻结清单办理（分配顺序编号、补冻结记录头、MOC / README 同步；检查 `AGENTS.md` 按「只进不出」原则新增一行——预期需要：OCR sidecar 进程隔离红线、IR 扫描件口径取代与 `PdfLoader` 逐页回填契约对改摄取链路者构成必读契约）。
- 不回写 `docs/frozen/04_INGESTION_ROBUSTNESS_SPEC_frozen.md` 正文。

## 8. 隐私注记

- **暴露面**：新增本机 loopback HTTP 服务 `127.0.0.1:8586`（仅本机可访 + 强制 Bearer Token 鉴权），不新增公网或 Web API 公开路由，不落库个人 OCR 原始图片（sidecar 内存栅格化后即释放）。
- **外发边界**：**推理完全在本地 CPU/本机进程内完成，文档页面图像与文字内容绝不离开本机**。首次搭建/启动 sidecar 时从公开模型源下载 PaddleOCR 权重属公开资源拉取，不携带任何用户数据，下载缓存后可完全离线运行。
- **开关策略**：`ingestion.ocr.enabled` 默认 `false`；仅当用户显式开启配置并手动启动 sidecar 时生效。

## 9. 风险与开放问题

| 编号 | 风险 / 问题 | 影响 | 缓解与处置 |
|------|-------------|------|-----------|
| R1 | macOS arm64 下 `paddlepaddle` / `paddleocr` 安装失败或 Python 版本不兼容（如仅支持 3.10–3.12 而宿主为 3.13） | 阻塞整条方案 | `OCR0` 前置实测第一时间暴露；必要时在 `setup_venv.sh` 指定兼容 Python 版本（如 `python3.11`/`3.12`），若彻底不可用则按 D4 止于预研并转台账评估替代本地 OCR 引擎 |
| R2 | CPU 推理单页耗时偏高（如 > 5 s/页），整本百页扫描书超时 | 单次摄取阻塞或批超时 | `max_pages_per_request` 分批切片 + `OCR0` 实测校准 `timeout_s` 与 `dpi`（如 150 vs 200 DPI 速度/精度权衡）；正常页永不触发；sidecar 启动预热，避免首个请求把模型加载时间算进 `timeout_s` |
| R3 | 扫描件含页眉/页脚/水印导致非空白字符数 ≥ 20 被误判为文本页 | 漏判扫描页 | `min_page_chars` 配置可调；`OCR0` 在真实扫描样张上核验常见页眉字符数并记录调参建议 |
| R4 | 含矢量边框/纯页码背景的空白页被误判为「有视觉内容」 | 对空白页浪费一次 OCR（产出空文本，无正确性损毁） | 属保守偏向（宁可多跑一次空白页也不漏扫描页）；可在 `OCR0` / `OCR3` 视实测收紧操作符集合 |
| R5 | 同时开启 `ocr.enabled=true` 与 `image_captioner.enabled=true` 时，扫描页的整页图像可能既被 OCR 提取文字又被 Vision LLM 重复描述 | 额外 Vision LLM token 成本与内容轻微重复 | 第一期不改 `_extract_images` 与 `ImageCaptioner`（§2.2 Out of Scope），在 USAGE_GUIDE 第 14 章提醒；后续按需单立优化 |
| R6 | 已按空文本入库的旧扫描件开启 OCR 后不会自动重跑（SHA256 未变） | 用户误以为 OCR 未生效 | USAGE_GUIDE 显式说明需运行 `scripts/ingest.py --path ... --force` 触发版本替换重摄取；fallback 降级入库的文件同理，按 D9 的 `parser_version` 标记查出后补跑 |
| R7 | 扫描件把所有图片挂在共享 `/Resources`，`PdfWriter` 切出的每个子 PDF 都带上整本图片 | 单批请求体接近整本体积（§4.1 印刷样本 43.84 MB），撞 50 MB 上限或拖慢传输 | 客户端超限按单页重切、单页超限计批级失败（§3.2.2）；OCR0 实测 10 页子 PDF 体积，必要时在切片后清理未引用的 XObject |
| R8 | PaddleOCR 实例非线程安全，CLI 与 Web 上传同时摄取时并发打到同一 sidecar | 推理崩溃或结果错乱 | `server.py` 进程内锁串行推理 + uvicorn 单 worker（§3.2.1）；代价是并发请求排队，长扫描件识别期间其他请求等待更久 |
| R9 | `load` 阶段只上报一次进度，长扫描件 OCR 期间 Web UI 进度长时间不动 | 用户误以为卡死 | 第一期按批记 info 日志（§2.2）；后续可为 `BaseLoader` 增加可选进度回调，单立提案 |
| R10 | fallback 降级文件只靠 warning 日志与 `parser_version` 标记暴露，`ingest.py` 汇总表不单列 | 批量摄取时降级文件容易被忽略 | USAGE_GUIDE 第 14 章给出按 `parser_version = PdfLoader+ocr_fallback` 查询摄取历史表的方法；汇总表单列与自动补跑留待后续 |

## 10. 修订记录

| 版本 | 日期 | 修订内容 |
|------|------|----------|
| 0.1 | 2026-11-27 | 由 `backlog/pdf-scan-ocr-fallback_backlog.md` 单文件晋升立项，D1–D8 终裁 |
| 0.2 | 2026-11-27 | 规格评审修订。事实勘误：① 红线改为约束 import 而非安装（本机主 venv 已有 `pypdfium2`，CI 没有）；② 既有测试引用的 `test_settings.py` 不存在，改为 `test_ingestion_config.py`；③ 双登记 drift guard 位置改为 `test_ingestion_robustness_baseline.py` / `test_ingestion_loader_routing.py`；④ `pdf_loader.py` 行号更正。设计修正：⑤ §3.1 删去与 §3.4 契约不一致的 `page_numbers` 字段；⑥ D2 补全全局不可用 / 批级失败两级语义与批级部分成功（`OcrBatchResult.failed_pages` / `errors`、`stop_on_error`，`500` 改归 `OcrResponseError`）；⑦ 新增 D9 fallback 降级标记（trace + `parser_version` 推导 + warning）；⑧ D3 视觉信号加入文本显示操作符，§3.2.3 给出完整判定式；⑨ D7 写明命中后整篇格式退化与 `last_engine` 口径（§3.6 第 5 条）；⑩ D8 收紧 `ocr_pages` / `ocr_avg_confidence` 口径并注明随 chunk 复制；⑪ `enabled` 改为严格布尔校验，`ocr` 加入 `ingestion` 已知键。补充：⑫ OCR0 量化门槛（提议值，待用户确认）；⑬ 手写样本全页强制 OCR 对比与计数措辞；⑭ sidecar 推理串行锁与启动预热（`ready` / `503 warming_up`）；⑮ 进度上报列入 Out of Scope；⑯ 离线扫描件 fixture 生成方式；⑰ 子 PDF 体积保护；⑱ `sys.modules` 断言改为差集；⑲ OCR5 样本路径改经环境变量传入；§9 新增 R7–R10 |
| 0.3 | 2026-11-27 | OCR0 实测收口与 D4 终裁。`scripts/ocr/setup_venv.sh`（锁定 `paddlepaddle 3.3.1` / `paddleocr 3.7.0` / `pypdfium2 5.15.2` 等，arm64 原生 wheel 实证）与 `poc_benchmark.py` 落地；实测记录见 §5.1（p50 12.05 s / p95 14.06 s @200 DPI medium、峰值 RSS 10.7 GB、10 页子 PDF 4.89 MB、手写样本 50 页全跑 CER 中位 1.33 对扫描 App 文本层）。终裁：放宽门槛放行（p50 ≤ 5 s / p95 ≤ 12 s、RSS 记录性 ≤ 12 GB），默认模型 `PP-OCRv5_mobile_det/rec` @ 200 DPI，`timeout_s` 默认校准为 180 s（§3.3、§3.2.1、D4 同步修订）；CER ≤ 5% 待用户人工对照后回填。setup_venv.sh 依赖清单较 §3.2.1 增 `pypdf`（benchmark 切片测量需要，已注明） |
| 0.4 | 2026-11-28 | OCR1 实现合入修订。实现偏差两点（§5.1 详录）：① `/ocr/pages` 的 `dpi` / `lang` 表单校验改为手工解析 `request.form()`——FastAPI 类型化 Form 参数把空串表单值当缺失字段静默落到默认值，无法按 §3.4 对 `lang=""` 返回 422；② 红线白名单增设 `PADDLEOCR_LEGACY_EXEMPTIONS` 存量豁免（`scripts/pageindex/md_render.py` / `poc_compare.py`：PI1 交付即 import pypdfium2、仅 `.venv-pageindex` 运行），与 `PADDLEOCR_IMPORT_EXEMPTIONS` 分离，§3.2.1 红线 bullet 同步。OCR1 任务收口：离线单测 55 例全绿、`check_redlines.py` 0 违规、本机真实 sidecar 冒烟通过（§5.1） |
| 0.5 | 2026-11-28 | OCR4 实现合入修订。离线集成测试 `tests/integration/test_ingestion_ocr.py` 5 例（真实 pipeline + tmp Chroma/BM25/SQLite + 工厂注入 FakeOcrBackend：端到端回填与 BM25 命中、`failed_stage="load"`、`PdfLoader+ocr_fallback` 降级标记、enabled=false 基线）与文档回写（`config/settings.yaml` `ocr` 注释样例、`USAGE_GUIDE.md` 第 14 章 + 门控表 `RAG_OCR_INTEGRATION` 行、`README.md` 配置表行与特性段落）；CI 等价禁网全量 3441 passed / 30 skipped / 1 xfailed 零回归。OCR2 / OCR3 合入时的任务状态回填未单独出版本行，见 §5.1 对应实现记录 |
| 0.6 | 2026-11-29 | OCR5 收口修订。`tests/e2e/test_ocr_integration.py` 3 例落地（默认 skip；门控开启未配置时逐级优雅 skip；样本经 `RAG_OCR_SAMPLE_PRINTED` / `RAG_OCR_SAMPLE_HANDWRITTEN` 传入；dense embedding 注入 fake 以免 gated 冒烟花真实 embedding API 费用）；门控真实冒烟 **3/3 passed**（印刷 88/88 页识别、~8.6 s/页；手写 8/8 触发页、~4.2 s/页，实测见 §5.1）；契约 fixture 替换为脱敏真实抓取样本（两处契约归一化，消费方契约单测全绿）；`.gitignore` 补 `.env-ocr`（对齐 sidecar env 先例）。全量禁网 3441 passed / 33 skipped / 1 xfailed 零回归。**OCR0–OCR5 全部收口**；遗留印刷样本 CER 人工对照一项（见 §5.1 / D4） |
| 0.7 | 2026-11-29 | CER 人工对照收口。用户完成 5 抽样页人工转写；句级无序对齐口径（多栏 spread 阅读顺序交替的补偿，方法与逐句诊断见 §5.1 CER 人工对照记录）；印刷正文 4 页 CER 2.47%（交付 v5 mobile 配置，4/4 页 ≤ 5%）达标，题辞手迹页 35.59% 记为已知局限（书法体，同手写样本先例）；D4 终裁行、§5 OCR0 行与验收清单同步收口。OCR 系列全部验收项关闭，规格转入冻结流程 |
