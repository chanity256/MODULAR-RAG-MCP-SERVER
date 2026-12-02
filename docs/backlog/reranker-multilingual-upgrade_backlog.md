# Reranker 中文/多语适配与输入长度治理提案（reranker-multilingual-upgrade）

> 起源：会话调研（2026-12-02，评估「chunk_size 上调是否必须更换 reranker」的论断，并在本机实测默认模型；非文件来源）；依据 [20_CROSS_ENCODER_RERANKER_SPEC_frozen](../frozen/20_CROSS_ENCODER_RERANKER_SPEC_frozen.md) §2.2 Out of Scope「模型选型对比 / 更换 / 微调」与 §3 第 6 条「默认模型的语言适用范围」、[config/settings.yaml](../../config/settings.yaml) `rerank` 节注释（默认模型英文专用，中文/多语建议换 `BAAI/bge-reranker-v2-m3`）。
>
> **状态：草案（2026-12-02，未立项）**。§1 现象为本机实测，§3 中 bge 系模型参数来自公开资料、尚未在本机实测，标注为「待实测」。推进按 [README 约定](README.md)。
>
> 关联：[20_CROSS_ENCODER_RERANKER_SPEC_frozen](../frozen/20_CROSS_ENCODER_RERANKER_SPEC_frozen.md)（CER 冻结契约：Scorer 协议、B7.8 回退、工厂三段优先级、门控冒烟）、[01_DEV_SPEC_frozen](../frozen/01_DEV_SPEC_frozen.md) D6 / B7.8、[USAGE_GUIDE](../reference/USAGE_GUIDE.md) 第 13 章「本地 Cross-Encoder 精排」。

---

## 1. 已观察到的问题（本机实测，2026-12-02）

当前配置：`rerank.backend: cross_encoder`、`model: cross-encoder/ms-marco-MiniLM-L-6-v2`、`top_m: 30`；`splitter.chunk_size: 1000` / `chunk_overlap: 200`（按字符计，`RecursiveCharacterTextSplitter` 的 `len`）。本仓语料以中文为主（`data/uploads/` 含中文 docx / xlsx / md，`tests/fixtures/golden_test_set.json` 含中文问题）。

实测环境：主 venv，`sentence-transformers 6.3.0` / `transformers 5.24.1`，模型来自本地 HF 缓存（`HF_HUB_OFFLINE=1`）。

| # | 观察 | 实测数据 |
|---|------|---------|
| 1 | 窗口上限 512 token（query 与 passage **共用**） | `CrossEncoder.max_length = 512`，`tokenizer.model_max_length = 512` |
| 2 | **中文大部分是 `[UNK]`**（比「质量不可靠」更严重） | 1000 字常见技术中文 → 1002 token，其中 **831 个 `[UNK]`（约 83%）**；生僻字逐字 `[UNK]` |
| 3 | 超长**静默截断**，相关信号丢失 | transformers 只打 warning（`1002 > 512`）不报错。对照：相关句放 chunk 开头得分 **5.03**；放约 900 字填充之后得分 **3.717**，与纯无关填充文本得分**完全相同** |
| 4 | 英文占用比常用估算更低 | 英文 1000 字符 → 192 token（约 5.2 字符/token），chunk_size=1000 时英文远未触顶 |
| 5 | Embedding 不是紧约束 | `qwen3-embedding-8b` 上下文远大于 512，链路上的长度瓶颈在 reranker |

据此对 chunk_size 的影响（MiniLM，英文按 ~5 字符/token、中文按 ~1 字/token 估算）：

| chunk_size（字符） | 英文 token | 中文 token | MiniLM（512，含 query） |
|--------------------|-----------|-----------|------------------------|
| 1000（现状） | ~190 | ~1000 | 英文安全；中文已截断且多为 `[UNK]` |
| 2000 | ~390 | ~2000 | 英文仍安全；中文更严重 |
| 4000 | ~770 | ~4000 | 双双超限 |

结论：对中文语料，**当前 rerank 阶段实际在用大量 `[UNK]` 的前半截 chunk 打分**，trace 显示 `fallback=false`、看似正常，但精排结果的可信度未知，甚至可能弱于 RRF 融合原序（CER 规格 §3 第 6 条已预判，本次实测给出量化证据）。

复现脚本要点（未入库，按需重跑）：

```python
from sentence_transformers import CrossEncoder
m = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", device="cpu")
t = m.tokenizer
ids = t(chinese_1000_chars)["input_ids"]
print(len(ids), sum(i == t.unk_token_id for i in ids))     # token 数 / UNK 数
print(m.predict([(q, hit + filler), (q, filler + hit), (q, filler)]))  # 截断对照
```

## 2. 决策三问（初答，待人工裁决）

1. **解决了哪个已经观察到的问题？**——中文语料下默认 reranker 读不懂中文（约 83% `[UNK]`），且 >512 token 部分被静默截断；精排阶段对中文查询的排序质量没有保证。若后续上调 chunk_size，英文也会进入截断区。
2. **是否有更简单、改动更小的方案？**——
   - 最小方案：只改 `rerank.model` 一行（CER 规格已声明「换模型 = 改配置」）。能解决「读不懂中文」，但 bge-reranker-v2-m3 的 tokenizer 上限为 8192（待实测），CrossEncoder 默认按此长度跑，`top_m=30` 在 CPU 上的延迟和内存不受控；而 [CrossEncoderScorer](../../src/libs/reranker/cross_encoder_scorer.py) 目前只透传 `device` / `batch_size`，**没有 `max_length` 入口**，所以“只改配置”不足以控制成本。
   - 次小方案：改模型 + 在 `rerank.extra` 增加 `max_length` 透传（`CrossEncoder(..., max_length=...)`），两处小改动，不改 Scorer 协议与回退契约。
   - 备选：`rerank.backend: none`（诚实地关掉精排，退回 RRF），或改用已有的 `llm` backend（无窗口问题，但有 token 成本与延迟）。
3. **如何确认有效？**——见 §4：tokenizer 级指标（UNK 率、截断率）+ 金标集 A/B（MiniLM vs 新模型 vs 不精排）+ CPU 延迟/内存实测；门控冒烟补中文 sanity 断言。

## 3. 候选方案

| 方案 | 改动 | 优点 | 代价 / 风险 |
|------|------|------|------------|
| A. 换 `BAAI/bge-reranker-v2-m3` | 改配置 1 行 | 多语（含中文），XLM-R 系 tokenizer，中文 UNK 率预期接近 0；长度上限高（8192，待实测） | 约 568M 参数（MiniLM 约 22M），首次下载约 2 GB 级；CPU 延迟预期比 MiniLM（CER4 实测 top_m=30 热模型 11–12 ms，英文短样例）高一到两个数量级（待实测）；不设 `max_length` 时长输入代价随长度超线性增长 |
| B. `rerank.extra.max_length` 透传 | `cross_encoder_reranker._make_default_scorer_factory` 读取并校验正整数 → `CrossEncoderScorer(max_length=...)` → `CrossEncoder(max_length=...)`；settings.yaml 注释示例 | 截断位置显式可控，延迟有上界；对任何模型都有用 | 小代码改动，需离线单测（fake loader 断言透传）；需在 CER 冻结契约外开新规格或经明确指令重开 |
| C. 换 `BAAI/bge-reranker-base` / `-large` | 改配置 1 行 | 中英双语，体量小于 v2-m3（base 约 278M，待实测） | 窗口 512（待实测），长 chunk 仍会截断，需与 chunk_size 联动考虑 |
| D. 精排前对 chunk 做「query 相关窗口」截取（滑窗取最高分 / 首尾拼接） | Scorer 侧多次打分取 max | 长 chunk 不丢后半段信号 | 打分次数成倍增加；复杂度高，仅在 B 之后仍有收益时再考虑 |
| E. 按语言路由（英文 MiniLM、中文 bge） | 新增语言检测 + 双模型 | 英文保持低延迟 | 双模型内存、混合语言 chunk 难判定；不建议首期做 |

初步倾向：**A + B 一起做**（模型解决语言问题，`max_length` 解决成本与截断可控性），`max_length` 初始值在 512 / 1024 之间按 §4 实测定档；C 作为 A 延迟不可接受时的降级选项。

## 4. 待验证 / 立项前实验

1. **tokenizer 级**：对现有语料抽样 chunk（Chroma 中按 collection 抽 N 条），分别统计 MiniLM / v2-m3 / base 的 token 数分布、UNK 率、在 512 / 1024 下的截断比例。
2. **排序质量 A/B**：基于 `tests/fixtures/golden_test_set.json`（必要时补中文题），对比三组——不精排（RRF 原序）、MiniLM、新模型（含不同 `max_length`）——的 hit@k / MRR；顺带验证「MiniLM 在中文上是否弱于 RRF 原序」这一假设。
3. **成本**：CPU（本机 arm64）`top_m=30` 冷启动加载时间、热模型单次精排延迟、常驻内存；`device: mps` 是否可用及收益。
4. **chunk_size 联动**：若计划上调 chunk_size，按 1 的分布确定 `max_length`，避免 reranker 成为新的截断点；chunk_size 本身的调整（涉及重新摄取、BM25 / 向量库重建）不在本提案范围。
5. **阈值**：若下游有基于 rerank 分数的阈值或 fallback 判定（见 settings.yaml agentic 节关于「rerank 后分数触发」的注释），换模型后分数尺度变化，需核查是否受影响。

## 5. 边界与不做

- 不改 B7.8 / CER 冻结契约：Scorer 协议 `(query, texts) -> scores`、推理期异常回退原序 + `last_fallback=True`、工厂三段优先级、直接构造无 scorer 抛错、构造零 IO / 惰性加载。
- `sentence-transformers` 仍为可选依赖组 `rerank`，不进主依赖与 CI；离线测试一律 fake loader，真实模型只走 `RAG_RERANKER_INTEGRATION=1` 门控。
- 不做模型微调；不做阈值校准（延续 DEV_SPEC 9.5 纪律，除非 §4.5 发现现有逻辑依赖分数尺度）。
- chunk_size / 切分策略调整不在本提案范围（仅作为 §4.4 的联动输入）。

## 6. 流转记录

- 2026-12-02：起草（会话调研：评估外部论断 + 本机 MiniLM 实测 UNK 率 83%、静默截断对照、英文 5.2 字符/token；确认 `CrossEncoderScorer` 无 `max_length` 透传）。
