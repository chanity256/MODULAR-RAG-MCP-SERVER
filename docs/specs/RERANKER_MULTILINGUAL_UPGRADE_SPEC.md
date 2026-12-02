<!-- 开发中规格：Reranker 中文/多语适配与输入长度治理（RMU 系列，2026-12-02 立项）。解决默认英文 Cross-Encoder（ms-marco-MiniLM-L-6-v2）在中文语料下约 83% [UNK] 且 >512 token 静默截断的问题：补齐 rerank.extra.max_length 透传以控制输入长度与推理成本上界，并经 RMU0 实测与 D1 终裁后切换默认多语模型、补齐中文/双语门控冒烟与使用文档。契约依据：20_CROSS_ENCODER_RERANKER_SPEC_frozen.md（CER 冻结契约）与 01_DEV_SPEC_frozen.md D6 / B7.8 / §9.5。不改 CER / B7.8 / D6 既有契约与测试语义。 -->

# Reranker 中文/多语适配与输入长度治理规格 (RERANKER_MULTILINGUAL_UPGRADE_SPEC)

> 版本：0.1 — 立项版（2026-12-02，由 `backlog/reranker-multilingual-upgrade_backlog.md` 单文件晋升为可执行规格）；`RMU0` 为默认模型切换的前置实测与 D1 终裁门，`RMU1`（`max_length` 透传）具独立价值、可在 D1 前独立实施
>
> 起源与决策依据：由 `backlog/reranker-multilingual-upgrade_backlog.md` 单文件晋升，原文见 git 历史；提案起源为会话调研（2026-12-02，非文件来源：评估「`chunk_size` 上调是否必须更换 reranker」的论断并在本机实测默认模型）。契约依据与关联：[20_CROSS_ENCODER_RERANKER_SPEC_frozen.md](../frozen/20_CROSS_ENCODER_RERANKER_SPEC_frozen.md)（CER 冻结契约：Scorer 协议、工厂三段优先级、D6 通道①/② 失败划分、门控冒烟；§2.2「模型选型对比 / 更换 / 微调」Out of Scope、§3.4 风险 6 默认模型英文专用）、[01_DEV_SPEC_frozen.md](../frozen/01_DEV_SPEC_frozen.md)（D6 / B7.8 / §9.5 阈值纪律）、[USAGE_GUIDE.md](../reference/USAGE_GUIDE.md) 第 13 章「本地 Cross-Encoder 精排」
>
> 基线：`da6ca36`（基于 `fork/main` `024989d`，`01`–`23` 冻结规格全部收口）；[config/settings.yaml](../../config/settings.yaml) 当前为 `rerank.backend: cross_encoder`、`model: cross-encoder/ms-marco-MiniLM-L-6-v2`、`top_m: 30`；[CrossEncoderScorer](../../src/libs/reranker/cross_encoder_scorer.py) 仅透传 `device` / `batch_size`，尚无 `max_length` 透传；本机主 venv 已装 `sentence-transformers 6.3.0` / `transformers 5.24.1`
>
> 日期：2026-12-02
>
> 任务前缀：`RMU`（取 `RERANKER_MULTILINGUAL_UPGRADE` 首字母缩写；与既有 A–I / G / S / IR / V / MR / SX / KE / WC / LG / SD / WP / WS / SR / CMC / ERD / EJR / AR / RA / AC / TU / CER / OCR / PI / MS / RN / WR 系列均不冲突）

## 目录

章节顺序对齐 [SPEC-TEMPLATE](../../.factory/skills/docs-governance/assets/SPEC-TEMPLATE.md)：

- 1 项目概述（1.1 结论速览、1.2 决策依据：承接提案三问、1.3 背景与现状实测、1.4 前置决策门 D1）
- 2 核心目标与范围（2.1 In Scope、2.2 Out of Scope）
- 3 技术选型与模块设计（3.1 候选方案与取舍、3.2 `max_length` 透传设计、3.3 RMU0 实测实验方案与裁决门槛、3.4 默认配置与文档更新、3.5 涉及文件清单）
- 4 测试方案
- 5 任务排期与进度（5.1 进度备注）
- 6 验收清单
- 7 实现合入后的回写清单
- 8 隐私注记

---

## 1. 项目概述

### 1.1 结论速览

| 问题 | 结论 |
|------|------|
| 要解决什么问题？ | 默认 `cross-encoder/ms-marco-MiniLM-L-6-v2` 在本机中文技术文本实测中约 **83% token 为 `[UNK]`**（831 / 1002），且 query + passage 共用 512 token 上限、超长**静默截断**（尾部相关句得分与纯无关填充文本完全相同）。当前中文查询的精排阶段 `fallback=false` 看似正常，实则用大量 `[UNK]` 的前半截 chunk 打分，排序可信度无保证 |
| 定位是什么？ | CER 冻结规格之后的独立增量：① 在 `CrossEncoderScorer` 与工厂默认装配中新增 `rerank.extra.max_length` 透传（不改 `RerankConfig` 字段、不破既有契约）；② 通过 RMU0 实测与 D1 终裁选定中文/多语默认模型与 `max_length` 初始值；③ 更新 `config/settings.yaml`、`USAGE_GUIDE.md` 第 13 章与门控真实模型冒烟 |
| 实施范围 | `RMU0`（前置实测与 D1 选型终裁）、`RMU1`（`max_length` 透传 + 离线单测，不依赖 D1）为承诺任务；`RMU2`（默认配置与文档更新）与 `RMU3`（中文/多语门控冒烟与共存复验）门控于 RMU0 的 D1 终裁 |
| 主要代价 | 候选多语模型（如 `BAAI/bge-reranker-v2-m3` 约 568M 参数，下载约 2 GB 级）相对 MiniLM（约 22M / 90 MB）在磁盘、常驻内存与 CPU 推理延迟上明显更重；必须通过 `max_length` 封顶与 RMU0 本机 arm64 实测决定选型或降级到 `bge-reranker-base` |
| 前置决策门 | `D1`（RMU0 实测收口后由用户终裁默认模型、`max_length` 初始值与 `device` 建议）：在 D1 拍板前不修改 `config/settings.yaml` 的默认模型值 |

### 1.2 决策依据（承接提案三问）

1. **解决了哪个已经观察到的问题？**
   - 本机实测（2026-12-02，`sentence-transformers 6.3.0` / `transformers 5.24.1`）确认：中文语料下默认 MiniLM 读不懂中文（1000 字常见技术中文切出 1002 token，其中 831 个为 `[UNK]`，占比约 83%），且超过 512 token 的部分静默截断（相关句放 chunk 开头得分 5.03，放约 900 字填充之后得分 3.717，与纯无关填充文本完全一致）。若后续上调 `chunk_size`，英文也会进入截断区。
2. **是否有更简单、改动更小的方案？**
   - **只改 `rerank.model` 一行**：CER 冻结规格已支持「换模型 = 改配置」，可解决语言问题，但 `BAAI/bge-reranker-v2-m3` 的 tokenizer 上限高达 8192（待 RMU0 实测），`CrossEncoder` 不传 `max_length` 时按模型默认长度计算，`top_m=30` 在 CPU 上的延迟与内存不可控；而 [CrossEncoderScorer](../../src/libs/reranker/cross_encoder_scorer.py) 当前只透传 `device` / `batch_size`，没有 `max_length` 入口，故单改配置不足以治理输入长度与成本。
   - **改模型 + `rerank.extra.max_length` 透传（采用）**：仅增一处可选参数透传与配置切换，不改 Scorer 协议、工厂三段优先级与 D6 回退契约，改动小且对所有 cross-encoder 模型均有益。
   - **备选降级**：若 RMU0 实测表明 `bge-reranker-v2-m3` 延迟/内存不可接受，D1 可降级选 `BAAI/bge-reranker-base`（中英双语、体量更小）或将默认配置改为 `rerank.backend: none`（退回 RRF 原序），不引入高复杂度方案。
3. **如何通过测试、指标或用户流程确认它确实有效？**
   - **RMU0 实测证据**：现有语料抽样的 tokenizer 分布（token 数、`[UNK]` 率、512 / 1024 截断率）+ 中英文评估集排序 A/B（RRF 原序 vs MiniLM vs 候选多语模型，hit@k / MRR）+ 本机 arm64 CPU / MPS 延迟与内存实测。
   - **RMU1 离线确定性证据**：fake loader 单测锁定 `max_length` 透传、省略不传（保持既有鸭子类型 fake 零 diff）、非法值回退 `None` 与构造零 IO。
   - **RMU3 门控冒烟证据**：`RAG_RERANKER_INTEGRATION=1` 下真模型中英文相关性 sanity（含中文相关 > 无关断言）、`max_length` 生效校验、端到端 `fallback=false` 与已装依赖离线禁网全量套件全绿。

### 1.3 背景与现状实测（2026-12-02 复核）

#### 1.3.1 默认 MiniLM 本机实测数据

当前配置：`rerank.backend: cross_encoder`、`model: cross-encoder/ms-marco-MiniLM-L-6-v2`、`top_m: 30`；`splitter.chunk_size: 1000` / `chunk_overlap: 200`（按字符计，`RecursiveCharacterTextSplitter` 的 `len`）。本仓语料以中文为主（`data/uploads/` 含中文 docx / xlsx / md，[golden_test_set.json](../../tests/fixtures/golden_test_set.json) 含中文问题）。

实测环境：主 venv，`sentence-transformers 6.3.0` / `transformers 5.24.1`，本地 HF 缓存（`HF_HUB_OFFLINE=1`）：

| # | 观察 | 实测数据 |
|---|------|---------|
| 1 | 窗口上限 512 token（query 与 passage **共用**） | `CrossEncoder.max_length = 512`，`tokenizer.model_max_length = 512` |
| 2 | 中文大部分是 `[UNK]` | 1000 字常见技术中文 → 1002 token，其中 **831 个 `[UNK]`（约 83%）**；生僻字逐字 `[UNK]` |
| 3 | 超长静默截断，相关信号丢失 | transformers 仅打 warning（`1002 > 512`）不报错；相关句放开头得分 **5.03**，放约 900 字填充之后得分 **3.717**，与纯无关填充文本得分**完全相同** |
| 4 | 英文 token 占用较低 | 英文 1000 字符 → 192 token（约 5.2 字符/token），`chunk_size=1000` 时英文远未触顶 |
| 5 | Embedding 非紧约束 | `qwen3-embedding-8b` 上下文远大于 512，长度瓶颈在 reranker |

`chunk_size` 与 MiniLM 512 窗口的估算关系（英文按 ~5 字符/token、中文按 ~1 字/token）：

| `chunk_size`（字符） | 英文 token | 中文 token | MiniLM（512，含 query） |
|--------------------|-----------|-----------|------------------------|
| 1000（现状） | ~190 | ~1000 | 英文安全；中文已截断且多为 `[UNK]` |
| 2000 | ~390 | ~2000 | 英文仍安全；中文截断更严重 |
| 4000 | ~770 | ~4000 | 双双超限 |

复现要点（未入库，按需重跑）：

```python
from sentence_transformers import CrossEncoder
m = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", device="cpu")
t = m.tokenizer
ids = t(chinese_1000_chars)["input_ids"]
print(len(ids), sum(i == t.unk_token_id for i in ids))     # token 数 / UNK 数
print(m.predict([(q, hit + filler), (q, filler + hit), (q, filler)]))  # 截断对照
```

#### 1.3.2 源码与测试现状核查（2026-12-02 实查）

| # | 核查项 | 核实结果 |
|---|--------|---------|
| 1 | 上游 `CrossEncoder` 签名 | 本机 `sentence-transformers 6.3.0` 的 `CrossEncoder.__init__` 原生支持关键字参数 `max_length: int | None = None`（与 `device: str | None = None` 同级），无需额外包装或 monkeypatch |
| 2 | 适配层与默认工厂 | [cross_encoder_scorer.py](../../src/libs/reranker/cross_encoder_scorer.py) 与 [cross_encoder_reranker.py](../../src/libs/reranker/cross_encoder_reranker.py) 的 `_make_default_scorer_factory` 目前只读取并透传 `device` / `batch_size`（`batch_size` 非正 int 时回退默认 32）；无 `max_length` 透传 |
| 3 | 既有测试鸭子类型兼容 | [test_cross_encoder_scorer.py](../../tests/unit/test_cross_encoder_scorer.py) 的 `test_default_loader_passes_device`（`_FakeCrossEncoder.__init__(self, model_name, device=None)`）与 [test_cross_encoder_reranker.py](../../tests/unit/test_cross_encoder_reranker.py) 的 `test_default_factory_reads_extra_device_and_batch_size` / `test_default_factory_invalid_batch_size_falls_back`（`_FakeScorer.__init__(self, model_name, *, device=None, batch_size=32)`）均不接受多余关键字参数；`max_length` 为 `None` 时**必须不传入该关键字参数**，方可保证既有用例零改动通过 |
| 4 | 下游分数阈值影响（关闭原提案 §4.5 疑虑） | 全仓 `src/` 检索确认：`HybridSearch`（[hybrid_search.py](../../src/core/query_engine/hybrid_search.py) 第 246–251 行）中 `agentic_search.trigger_score_threshold` 作用于 `prelim`（**rerank 前**的 RRF 融合分数）；`src/` 内没有任何代码路径将 rerank 输出分数与数值阈值比较。因此换模型导致的 logit 尺度变化**不影响任何既有触发或回退逻辑** |
| 5 | 现有金标集语言分布 | [golden_test_set.json](../../tests/fixtures/golden_test_set.json) 共 5 条用例，其中 4 条为英文、仅 1 条为中文（「文档分块策略有哪些」）；单靠该文件不足以评估中文精排质量，RMU0 需从现有中文语料抽样构造独立评测题集（不改 `golden_test_set.json`，遵循 DEV_SPEC §9.5） |

### 1.4 前置决策门（D1）

`RMU0` 完成后、修改 [config/settings.yaml](../../config/settings.yaml) 默认模型（`RMU2`）之前，须经用户对以下三项给出书面终裁（记录回本节与 §5.1）：

1. **默认模型选择**：采用候选 A（`BAAI/bge-reranker-v2-m3`），或按延迟/内存约束降级为候选 C（`BAAI/bge-reranker-base` / `-large`），或保持 `rerank.backend: none`（放弃默认本地精排）。
2. **`rerank.extra.max_length` 默认值**：按 RMU0 语料 token 分布与延迟曲线在 `512` / `1024`（或不设默认、仅保留注释示例）之间拍板。
3. **默认设备建议（`rerank.extra.device`）**：按本机 arm64 CPU vs MPS 实测结果决定是否保留 `null`（交上游自动选择）或在 `USAGE_GUIDE.md` 给出显式建议。

> 注：`RMU1`（`rerank.extra.max_length` 透传代码与离线单测）对任意 cross-encoder 模型均有独立价值，**不依赖 D1**，可在 RMU0 之前或并行实施。

---

## 2. 核心目标与范围

### 2.1 In Scope

| 模块 | 名称 | 优先级 | 一句话目标 |
|------|------|--------|-----------|
| 实验与决策 | RMU0 前置实测与 D1 选型终裁 | 承诺（RMU0，RMU2 前置门） | 在本机完成现有语料 tokenizer 分布、中英文排序质量 A/B（RRF vs MiniLM vs v2-m3 vs base）与 CPU / MPS 延迟内存实测，输出可复核数据供用户完成 D1 终裁 |
| libs/reranker | RMU1 `rerank.extra.max_length` 透传 | 承诺（RMU1，独立于 D1） | 在 `CrossEncoderScorer` 与 `_make_default_scorer_factory` 中增加可选 `max_length` 正整数校验与条件透传（`None` 时不传该关键字以保持既有 fake 零 diff），补离线单测 |
| 配置与文档 | RMU2 默认配置与 USAGE_GUIDE 更新 | 门控（RMU2，D1 终裁后） | 按 D1 终裁更新 `config/settings.yaml` 的 `rerank` 节（模型、`extra.max_length` 与注释）及 `docs/reference/USAGE_GUIDE.md` 第 13 章（默认模型、下载体积、`max_length` 调优与延迟参考） |
| 门控冒烟 | RMU3 多语真实模型集成验证 | 门控（RMU3，RMU1 + RMU2 后） | 扩展 `tests/e2e/test_cross_encoder_integration.py`（默认 skip，`RAG_RERANKER_INTEGRATION=1`）：保留英文 sanity，补中文相关性 sanity 与 `max_length` 生效校验，实测记录延迟/内存并复验已装依赖下 CI 禁网全量套件全绿 |

### 2.2 Out of Scope（明确不做）

- **破坏 B7.8 / D6 / CER 冻结契约**：Scorer 协议 `(query, texts) -> scores`、推理期异常内部回退（通道②）、加载期失败经 `_ensure_scorer` 抛 `RuntimeError`（通道①并保留 `pip install -e ".[rerank]"` / `HF_ENDPOINT` 指引）、工厂三段优先级、直接构造 `CrossEncoderReranker(rc)` 抛错、构造零 IO 均不变。
- **`sentence-transformers` 进主依赖或 CI**：仍留在 `pyproject.toml` 可选依赖组 `rerank`；CI 保持禁网且不装该组，离线测试一律 fake loader。
- **修改 `splitter.chunk_size` / 切分策略或重跑语料摄取**：chunk 长度分布仅作为 RMU0 确定 `max_length` 的只读输入；切分调整与 Chroma / BM25 重建不在本规格范围。
- **滑窗多次打分（候选 D）与按语言双模型路由（候选 E）**：复杂度高、延迟或内存成倍增加，本规格不做；仅在 `max_length` 落地后若仍有明确长 chunk 收益再另起提案。
- **模型微调与分数阈值校准**：延续 DEV_SPEC §9.5 纪律，不做阈值校准（§1.3.2 已确认下游无消费 rerank 分数阈值的逻辑）。
- **LLM Reranker（B7.7）与 MCP / API / Chat 装配点改动**：默认惰性装配已覆盖全部查询入口，无需改动调用方。
- **新增 `RerankConfig` 结构化字段**：`max_length` 沿用 `rerank.extra` 自由 dict 语义（与 CER2 `device` / `batch_size` 一致），不改 `src/core/settings.py`。

---

## 3. 技术选型与模块设计

### 3.1 候选方案与取舍

| 方案 | 改动面 | 优点 | 代价 / 风险 | 结论 |
|------|--------|------|------------|------|
| A. 换 `BAAI/bge-reranker-v2-m3` | 改配置 1 行 | 多语（含中文），XLM-R 系 tokenizer，中文 `[UNK]` 率预期接近 0；窗口上限高（公开资料 8192，待 RMU0 实测） | 约 568M 参数（MiniLM 约 22M），首次下载约 2 GB 级；CPU 延迟与常驻内存远高于 MiniLM；不设 `max_length` 时长输入成本超线性增长 | **首选（配合 B，经 RMU0 验证后 D1 终裁）** |
| B. `rerank.extra.max_length` 透传 | `cross_encoder_scorer.py` + `cross_encoder_reranker.py` 小改动 + 离线单测 | 截断位置显式可控、推理延迟与内存有上界；对任意 Cross-Encoder 模型通用 | 极小代码增量；需确保 `max_length=None` 时不破坏既有鸭子类型 fake 单测 | **采用（RMU1 承诺交付）** |
| C. 换 `BAAI/bge-reranker-base` / `-large` | 改配置 1 行 | 中英双语，体量小于 v2-m3（base 约 278M，待 RMU0 实测） | 窗口 512（待实测），长 chunk 仍会截断 | **备选降级（A 延迟/内存超限时 D1 启用）** |
| D. 精排前滑窗截取取 max 分 | Scorer 侧多次打分 | 长 chunk 尾部不丢信号 | 打分次数成倍增长、延迟与实现复杂度高 | 否决（Out of Scope） |
| E. 按语言路由（英文 MiniLM / 中文 bge） | 语言检测 + 双模型常驻 | 英文保持极低延迟 | 双模型常驻内存翻倍、混合语言 chunk 难判定 | 否决（Out of Scope） |

### 3.2 `max_length` 透传设计（RMU1）

```
config/settings.yaml
  rerank:
    extra:
      device: cpu          # 可选，已有
      batch_size: 32       # 可选，已有（正 int，非法回退 32）
      max_length: 1024     # 可选，新增（正 int，非法回退 None + warning）
          │
          ▼
_make_default_scorer_factory(rerank_config)     [src/libs/reranker/cross_encoder_reranker.py]
  ├─ 读取 extra.get("max_length")
  ├─ 校验：isinstance(v, int) and not isinstance(v, bool) and v > 0
  │    ├─ 合法 → max_length = v
  │    └─ 缺失 / None / 非法 → max_length = None（非 None 非法值记 warning 日志）
  └─ 构造闭包（零 IO）：
       kwargs = {"device": device, "batch_size": batch_size}
       if max_length is not None:
           kwargs["max_length"] = max_length    # 条件传参：None 时保持基线调用形态，既有 _FakeScorer 零 diff
       scorer = CrossEncoderScorer(rerank_config.model, **kwargs)
       scorer.ensure_loaded()
          │
          ▼
CrossEncoderScorer.__init__(model_name, *, loader=None, device=None, batch_size=32, max_length=None)
  ├─ 构造零 IO：只存 self._max_length = max_length，不做 import、不加载模型
  └─ _default_loader(model_name):                [src/libs/reranker/cross_encoder_scorer.py]
       from sentence_transformers import CrossEncoder
       kwargs: dict[str, Any] = {"device": self._device}
       if self._max_length is not None:
           kwargs["max_length"] = self._max_length   # 条件传参：None 时保持基线调用形态，既有 _FakeCrossEncoder 零 diff
       return CrossEncoder(model_name, **kwargs)
```

关键契约细节：

1. **零 IO 与零配置破坏**：`CrossEncoderScorer.__init__` 新增关键字参数 `max_length: int | None = None`，只赋值不校验不 IO；`RerankConfig` 与 `src/core/settings.py` 不做改动。
2. **校验口径对齐 `batch_size`**：`_make_default_scorer_factory` 中 `batch_size` 对非正 int（含 `bool`、`0`、负数、字符串）静默回退默认 `32`（由 `test_default_factory_invalid_batch_size_falls_back` 锁定）。`max_length` 采用同一口径：合法正整数（`isinstance(v, int) and not isinstance(v, bool) and v > 0`）才透传；非 `None` 的非法值回退为 `None`（交模型默认窗口）并打一条 `warning` 日志（不让自由 dict 中的拼写或类型失误导致进程启动或查询崩溃）。
3. **条件关键字传参（向后兼容既有测试 fake）**：对齐 AC4（[hybrid_search.py](../../src/core/query_engine/hybrid_search.py) 第 264 行）先例——仅在 `max_length is not None` 时才向 `CrossEncoderScorer(...)` 与 `CrossEncoder(...)` 传入 `max_length=` 关键字参数；当 `max_length is None` 时调用签名与 CER2 基线逐字节一致，确保既有 `test_default_loader_passes_device`、`test_default_factory_reads_extra_device_and_batch_size`、`test_default_factory_invalid_batch_size_falls_back` 零改动全绿。
4. **直接传入 `CrossEncoderScorer(..., max_length=...)` 的兜底校验**：若调用方绕过工厂直接构造 `CrossEncoderScorer(model, max_length=...)` 且传入非正 int（如 `0` / `-1` / `True`），在 `ensure_loaded()` 阶段抛出可读 `RuntimeError`（或规范化报错），不把非法值透传给上游 `CrossEncoder` 产生晦涩异常。
5. **`loader` 注入点兼容**：`loader: Callable[[str], ScorerLike] | None` 签名不变（单测验证 `_default_loader` 的 `max_length` 透传时，沿用 `test_default_loader_passes_device` 的 `monkeypatch.setitem(sys.modules, "sentence_transformers", fake_mod)` 模式）。

### 3.3 RMU0 实测实验方案与裁决门槛

RMU0 在本机 `.venv` 中离线/门控运行临时评测脚本（实验脚本不进生产 `src/`，实测结论与关键数据记入本规格 §5.1），覆盖四项：

1. **Tokenizer 分布（现有语料）**：从本机 Chroma（`data/db/chroma/`）按 collection 抽样 N 条真实中文/混合 chunk（至少 50 条，或全量若不足），分别用 `ms-marco-MiniLM-L-6-v2`、`BAAI/bge-reranker-v2-m3`、`BAAI/bge-reranker-base` 的 tokenizer 统计：
   - token 长度分布（p50 / p90 / p95 / max）与模型官方 `model_max_length`；
   - `[UNK]` token 占比；
   - 在 `max_length=512` 与 `max_length=1024` 下的被截断 chunk 比例。
2. **排序质量 A/B（中英双语）**：构造可复现的评测题集（含 [golden_test_set.json](../../tests/fixtures/golden_test_set.json) 现有 5 题 + 从现有中文语料抽样补充 10–15 条中文查询及其相关 chunk，不改动 `golden_test_set.json`），固定同一组 RRF top-30 候选，对比四组精排结果：
   - 基线 0：不精排（RRF 原序）；
   - 基线 1：`ms-marco-MiniLM-L-6-v2`（现状）；
   - 候选 A：`BAAI/bge-reranker-v2-m3`（分别测 `max_length=512`、`1024`）；
   - 候选 C：`BAAI/bge-reranker-base`（`max_length=512`）。
   - 记录中文子集与英文子集的 `Hit@1` / `Hit@3` / `MRR`，显式检验「MiniLM 在中文上是否弱于 RRF 原序」。
3. **成本与延迟（本机 macOS arm64）**：使用真实长度 chunk（非短句，每条 ~800–1000 字，`top_m=30`）：
   - 首次下载体积、冷启动 `ensure_loaded()` 加载时间、热模型单次 `rerank` 延迟（p50 / p95，测 `max_length=512` 与 `1024`）、进程 RSS 内存增量；
   - 对比 `device: cpu` 与 `device: mps`（验证 MPS 在当前 torch 2.15.0 + macOS arm64 下是否可用、数值一致且带来有效加速）。
4. **`chunk_size` 联动参考**：依据第 1 项的字符/token 换算比，给出 `chunk_size=1000`（现状）与 `chunk_size=2000`（未来可能调整）对应的安全 `max_length` 建议值（仅记入结论，不改动 `splitter.chunk_size`）。

**D1 建议裁决参考门槛**（供用户终裁时对照，非硬编码自动化门）：

| 维度 | 选候选 A（`bge-reranker-v2-m3`） | 降级候选 C（`bge-reranker-base`） | 退回 `none` |
|------|----------------------------------|-----------------------------------|------------|
| 中文 `[UNK]` 率 | < 1% | < 1% | — |
| 中文排序质量（MRR / Hit@3） | 显著优于 MiniLM 且不劣于 RRF 原序 | 显著优于 MiniLM 且不劣于 RRF 原序 | 候选 A / C 均未优于 RRF 原序 |
| 英文排序质量 | 不明显回退（相对 MiniLM） | 不明显回退 | — |
| `top_m=30` 热模型单次延迟（CPU 或 MPS） | 可接受交互延迟（参考 ≤ 1.5 s） | 候选 A 超时延/内存预算但 C 可接受（参考 ≤ 0.8 s） | 两者均超出可接受交互预算 |

### 3.4 默认配置与文档更新（RMU2，门控于 D1）

D1 终裁后按裁决结果执行：

- **[config/settings.yaml](../../config/settings.yaml)** `rerank` 节：
  - 更新 `rerank.model` 为 D1 终裁模型（或若 D1 裁决退回 `none`，更新 `rerank.backend`）；
  - 在 `rerank.extra` 写入 D1 终裁的 `max_length`（及必要时的 `device` 注释示例），同步更新上方注释（替换原「默认模型为英文专用」说明）。
- **[docs/reference/USAGE_GUIDE.md](../reference/USAGE_GUIDE.md)** 第 13 章「本地 Cross-Encoder 精排」：
  - 更新默认模型名称、首次下载体积、多语支持说明；
  - 新增 `rerank.extra.max_length` 参数说明（默认值、长度与延迟/内存的权衡、与 `chunk_size` 的关系）；
  - 补充 RMU0 实测的 CPU / MPS 延迟与内存参考，以及低配机器改回 `bge-reranker-base` / 英文纯语料改回 `ms-marco-MiniLM-L-6-v2` / 关闭精排（`backend: none`）的配置指引。

### 3.5 涉及文件清单

| 任务 | 预计改动文件 | 说明 |
|------|-------------|------|
| RMU0 | 仅更新本规格 §1.4 / §5.1（实验脚本不入 `src/`） | 本机实测与 D1 终裁记录 |
| RMU1 | `src/libs/reranker/cross_encoder_scorer.py`、`src/libs/reranker/cross_encoder_reranker.py`、`tests/unit/test_cross_encoder_scorer.py`、`tests/unit/test_cross_encoder_reranker.py` | `max_length` 透传与离线单测（仅追加新用例，既有用例零 diff） |
| RMU2 | `config/settings.yaml`、`docs/reference/USAGE_GUIDE.md`（及必要时 `README.md` 特性句） | 按 D1 终裁更新默认配置与第 13 章 |
| RMU3 | `tests/e2e/test_cross_encoder_integration.py`、本规格 §5 / §6 | 门控冒烟新增中文 sanity 与 `max_length` 校验 + 实测回填 |

---

## 4. 测试方案

- **离线确定性测试**（进 `pytest tests`，零网络、零真实模型、零 torch 下载）：
  - [tests/unit/test_cross_encoder_scorer.py](../../tests/unit/test_cross_encoder_scorer.py)（仅追加，不改既有用例）：
    1. `CrossEncoderScorer("m", max_length=512)` 构造零 IO（meta_path 屏蔽导入不触发 `sentence_transformers`）；
    2. `_default_loader` 在 `max_length=512` 时向 `CrossEncoder` 透传 `max_length=512`（断言捕获 kwargs 含 `max_length=512`）；
    3. `_default_loader` 在 `max_length=None`（默认）时**不传** `max_length` 关键字（锁定对既有 `_FakeCrossEncoder(model_name, device=None)` 的兼容）；
    4. 直接传入非法 `max_length`（`0` / `-1` / `True`）在 `ensure_loaded()` 抛可读 `RuntimeError`。
  - [tests/unit/test_cross_encoder_reranker.py](../../tests/unit/test_cross_encoder_reranker.py)（仅追加，不改既有用例）：
    1. `rerank.extra = {"max_length": 512}` 时，默认工厂向 `CrossEncoderScorer` 透传 `max_length=512`；
    2. `rerank.extra` 未设 `max_length` 或为 `None` 时，默认工厂**不传** `max_length` 关键字（锁定既有 `_FakeScorer` 兼容）；
    3. `rerank.extra = {"max_length": bad}`（`0` / `-5` / `True` / `"512"`）时回退 `None`（不传 `max_length`）且记录 warning 日志，不阻断精排。
- **既有测试语义（必须零改动全绿）**：
  - `tests/unit/test_cross_encoder_scorer.py`（含 `test_constructor_is_zero_io`、`test_default_loader_passes_device`、`test_import_error_wrapped_with_install_hint`、`test_load_failure_wrapped_with_mirror_hint`、`test_inference_error_propagates_raw` 等全部 14 例）；
  - `tests/unit/test_cross_encoder_reranker.py`（含 `test_no_scorer_raises_on_rerank`、`test_factory_without_scorer_still_creates`、`test_default_factory_reads_extra_device_and_batch_size`、`test_default_factory_invalid_batch_size_falls_back`、`test_default_factory_load_failure_walks_d6_channel1` 等全部既有用例）；
  - `tests/unit/test_reranker_fallback.py`、`tests/unit/test_reranker_factory.py`、`tests/unit/test_query_entry.py`、`tests/unit/test_hybrid_search.py`；
  - `tests/unit/test_docs_links.py`、`tests/unit/test_spec_structure.py`、`python scripts/check_redlines.py`。
- **真实依赖冒烟（门控）**：`RAG_RERANKER_INTEGRATION=1 pytest tests/e2e/test_cross_encoder_integration.py -v -s`（默认 skip，不进 `pytest tests`）：
  - 保留既有英文相关性 sanity 与模型缓存断言；
  - 新增**中文相关性 sanity**（中文 query 下相关中文段落得分 > 无关中文段落得分）；
  - 新增 **`max_length` 生效校验**（按配置创建 `CrossEncoderScorer` 并 `ensure_loaded()` 后，断言 `model.max_length == configured_max_length`）；
  - 端到端 `CoreReranker(settings)`（`top_m=30`）`fallback=false`、trace `rerank` 阶段 `backend=cross_encoder` 且无 `error`；
  - 打印并记录本机真实长度 `top_m=30` 延迟与常驻内存增量至 §5.1。
- **已装依赖离线共存验收**：在已装 `[rerank]` 且已缓存新模型的本机 `.venv` 中复跑 CI 禁网等价命令（`NO_PROXY='*' pytest tests -q --disable-socket --allow-unix-socket --allow-hosts=127.0.0.1,localhost,::1`），必须 100% 全绿、零误触真模型或联网。

---

## 5. 任务排期与进度

| 编号 | 任务 | 验收标准 | 状态 |
|------|------|----------|------|
| RMU0 | （前置实测门）按 §3.3 在本机完成 tokenizer 分布、中英文排序 A/B（RRF vs MiniLM vs v2-m3 vs base）与 CPU / MPS 延迟及内存实测，输出数据交用户完成 D1 终裁 | §5.1 完整落盘 4 项实测数据（语料抽样 tokenizer 表、中英 A/B 的 Hit@1/Hit@3/MRR 对照表、真实长度 `top_m=30` CPU/MPS 延迟与 RSS 表、`chunk_size` 联动建议）；§1.4 D1 三项裁决获用户明确确认；未修改 `src/` 与 `config/settings.yaml` | 未开始 |
| RMU1 | `rerank.extra.max_length` 透传（§3.2：`CrossEncoderScorer` 新增可选 `max_length` 与条件传参、`_make_default_scorer_factory` 正整数校验与非法值回退 `None` + warning 日志）+ 离线单测 | `test_cross_encoder_scorer.py` 与 `test_cross_encoder_reranker.py` 既有用例零改动全绿；新增单测覆盖构造零 IO、正整数透传、`None` 不传关键字兼容、非法值处理；`src/core/settings.py` 零 diff；CI 禁网命令与 `check_redlines.py` 全绿 | 未开始 |
| RMU2 | （门控：D1 终裁后）按 D1 终裁更新 `config/settings.yaml` `rerank` 节与 `docs/reference/USAGE_GUIDE.md` 第 13 章 | `config/settings.yaml` 默认模型、`extra.max_length`（及注释）与 D1 终裁一致，且经 `load_settings()` 解析合法；`USAGE_GUIDE.md` 第 13 章同步默认模型、下载体积、`max_length` 调优、CPU/MPS 实测延迟参考与降级/关闭指引；`test_docs_links.py` 全绿 | 未开始 |
| RMU3 | （门控：RMU1 + RMU2 后）扩展 `tests/e2e/test_cross_encoder_integration.py` 中文 sanity 与 `max_length` 生效断言，执行 `RAG_RERANKER_INTEGRATION=1` 真实模型冒烟并复验共存 | 门控默认 skip；门控开启时英文 + 中文相关性 sanity、`max_length` 生效、端到端 `fallback=false` 全通过；`scripts/query.py --query "<中文问题>" --verbose` rerank 段 `backend=cross_encoder` 无 fallback 且延迟/内存记入 §5.1；已装依赖下 CI 禁网全量套件全绿、`check_redlines.py` 0 违规 | 未开始 |

依赖关系：

- `RMU1` 不依赖 D1，可与 `RMU0` 并行或先行落地；
- `RMU0` → 用户确认 `D1` 终裁 → `RMU2` → `RMU3`。

### 5.1 进度备注

- **2026-12-02（立项）**：由 `docs/backlog/reranker-multilingual-upgrade_backlog.md` 单文件晋升为本规格 v0.1。前置源码核查已确认：`sentence-transformers 6.3.0` 原生支持 `CrossEncoder(..., max_length=...)`；`src/` 下游无任何基于 rerank 分数的阈值消费（关闭原提案 §4.5 疑虑）；`golden_test_set.json` 仅 1 条中文用例，RMU0 需补充中文语料评测题。等待执行 RMU0 / RMU1。

---

## 6. 验收清单

- [ ] RMU0 四项实测数据落盘 §5.1，D1 终裁（默认模型、`max_length` 初始值、`device` 建议）经用户确认
- [ ] `rerank.extra.max_length` 透传落地且既有 `test_cross_encoder_scorer.py` / `test_cross_encoder_reranker.py` 用例零改动全绿
- [ ] `config/settings.yaml` 与 `docs/reference/USAGE_GUIDE.md` 第 13 章按 D1 终裁完成更新
- [ ] `RAG_RERANKER_INTEGRATION=1 pytest tests/e2e/test_cross_encoder_integration.py -v -s` 全过（含英文 + 中文 sanity、`max_length` 生效校验、端到端 `fallback=false`），并记录真实长度 `top_m=30` 延迟与内存
- [ ] `scripts/query.py` 中文查询 `--verbose` 验证 `backend=cross_encoder`、`fallback=false`
- [ ] 全量离线 CI 禁网等价命令、`python scripts/check_redlines.py`、`test_docs_links.py`、`test_spec_structure.py` 全绿
- [ ] 回写完成（§7）

---

## 7. 实现合入后的回写清单

- `docs/MOC.md`（谱系表 + `specs/` 分区移入 + `backlog/` 分区移除）、`docs/backlog/README.md`（「当前候选」表移除）、根目录 `README.md`（导航表移至 `docs/specs/`）：**随本规格立项同步完成**，不属后续回写。
- `config/settings.yaml`：`rerank` 节默认模型与 `extra.max_length`（RMU2 合入时）。
- `docs/reference/USAGE_GUIDE.md`：第 13 章「本地 Cross-Encoder 精排」（RMU2 合入时）。
- `AGENTS.md`：**立项与开发阶段不改**（steering 文件，避免触发付费 agent evals）；仅在全部任务收口冻结时按 docs-governance §3 第 5 条评估是否新增冻结规格必读条目（`max_length` 条件透传与多语默认模型若对改 `src/libs/reranker/` 构成必读契约，冻结时一次性写入）。
- `01_DEV_SPEC_frozen.md` 与 `20_CROSS_ENCODER_RERANKER_SPEC_frozen.md` 不回写（冻结文档只读；D6 / B7.8 / CER 既有契约不变）。

---

## 8. 隐私注记

不涉及外发第三方服务：Cross-Encoder 推理完全在本地进程内完成，用户查询与文档片段不离开本机。切换多语模型后，首次使用会从 Hugging Face（或用户配置的 `HF_ENDPOINT` 镜像）下载公开模型权重（视 D1 选型约 1–2 GB 级），仅拉取公开权重文件、不携带任何用户数据；模型缓存于 HF 标准缓存目录，与项目数据目录（`data/`）隔离。不新增网络路由、不落库个人内容。
