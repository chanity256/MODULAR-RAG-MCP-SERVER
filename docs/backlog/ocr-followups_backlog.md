# OCR 规格遗留事项（followups）

> 起源：[21_PDF_SCAN_OCR_FALLBACK_SPEC_frozen](../frozen/21_PDF_SCAN_OCR_FALLBACK_SPEC_frozen.md)（OCR 系列，已收口冻结 2026-11-29，OCR0–OCR5 全部交付）。冻结时按 docs-governance 冻结清单把「不做 / 负结果 / 已知局限」从规格 §2.2 / §5.1 / §9 归位到本台账；推进任何一项按 [README 约定](README.md)另立提案。
>
> 移交记录：候选池 #3（`--manage-sidecar` 托管 OCR sidecar）于 2026-11-30 拆分移交 [22_MULTI_SIDECAR_MANAGEMENT_SPEC_frozen.md](../frozen/22_MULTI_SIDECAR_MANAGEMENT_SPEC_frozen.md)（MS 系列，同时覆盖 PageIndex，已冻结），该行只保留移交指针。
>
> 性质：第 1 类是已知局限记录（非候选，含 CER 终裁口径）；第 2 类是规格内明示「后续按需」的可行动候选池。

---

## 1. 决议与已知局限

| # | 事项 | 决议 / 现状 |
|---|------|------------|
| 1 | **书法体 / 手写识别超出 PaddleOCR 通用印刷模型范围** | CER 人工对照终裁（2026-11-29）：印刷正文 4 页 2.47%（交付 v5 mobile 配置）达标；郭沫若题辞手迹页 CER 35.59% 记已知局限，不触发 D4 重议。§4.1 手写样本（生物统计学）同口径：连笔中文 + 网格底纹 `avg_confidence 0.4587`，与扫描 App 文本层 CER 中位 1.33（两者几乎无重叠，文本层本身非权威 ground truth）。若需覆盖手写/手迹，评估「vision_llm 后端」或手写 OCR 模型，另立提案 |
| 2 | **多栏 / 双栏页阅读顺序逐行交替** | PaddleOCR 按行高从左到右输出，同页多栏内容交替拼接（CER 对照实测：页 108 双栏 + 页 109 单栏三栏并排逐行交错）。版面还原（PP-Structure 等）在冻结规格 §2.2 明确 Out of Scope；按栏重排 / 版面分析属后续提案 |
| 3 | **sidecar 关停时 paddle 偶发 SIGSEGV**（OCR1 冒烟与 OCR5 冒烟均复现） | 仅发生在进程被 kill 的关停瞬间，服务期无影响；无本侧规避动作，属上游 paddle 行为，观察即可 |
| 4 | **长扫描件摄取期间 Web UI 进度停留在 load 1/1** | `BaseLoader.load` 无进度回调（冻结规格 §9 R9）；第一期按批 info 日志，进度回调扩展留待后续 |

## 2. 候选池（可行动，未排期）

| # | 事项 | 来源与说明 |
|---|------|-----------|
| 1 | **同时开启 OCR + ImageCaptioner 时扫描页整页图像重复消费** | 冻结规格 §9 R5：整页图像既被 OCR 提文字又被 Vision LLM 描述（额外 token 成本）；去重优化需改 `_extract_images` / Captioner 契约，冻结规格 Out of Scope |
| 2 | **`ingest.py` 汇总表单列降级文件 + 自动补跑** | 冻结规格 §9 R10：fallback 降级文件现仅靠 warning 日志与历史表 `parser_version = PdfLoader+ocr_fallback` 标记暴露（查询方法见 USAGE_GUIDE 第 14 章）；汇总表单列与 sidecar 就绪后自动补跑未做 |
| 3 | **`--manage-sidecar` 托管 OCR sidecar** | 冻结规格 §2.2：第一期手动 `scripts/ocr/start_sidecar.sh` 启动；托管编排列后续（对齐 `start_api.py --manage-sidecar` 的 Sirchmunk 先例）。**已移交** [22_MULTI_SIDECAR_MANAGEMENT_SPEC_frozen.md](../frozen/22_MULTI_SIDECAR_MANAGEMENT_SPEC_frozen.md)（MS 系列，2026-11-30 立项并同时覆盖 PageIndex，已冻结交付） |
| 4 | **OCR 分批进度上报** | 同第 1 类 #4 的可行动面：为 `BaseLoader` 增加可选进度回调，单立提案 |
