<!-- 规格定位：本地工作目录改名（Switchyard）与本机环境修复的操作规格。基线：RN 系列已冻结（frozen/ 现有最大编号 23）。不涉及任何仓库内文件改动，零 src/ 行为变更，全部动作落在本机环境与 Factory automation 配置。 -->

# 本地工作目录改名与环境修复规格 (LOCAL_WORKSPACE_RENAME)

> 版本：0.1 — 立项（2026-12-01）
>
> 起源与决策依据：由 local-workspace-rename_backlog.md 提案单文件晋升（原文见 git 历史）；承接 [23_SWITCHYARD_RENAME_SPEC_frozen.md](../frozen/23_SWITCHYARD_RENAME_SPEC_frozen.md) §2.2 Out of Scope「本地目录名不动」。立项裁决采纳提案方案 C（改名 + 最小修复 + 顺带修正 RN7 automation 漂移）。
>
> 基线：RN 系列已收口冻结（2026-12-01，frozen/ 最大编号 23）；项目品牌、`fork` 仓库名、包名、CLI 入口均已切换 Switchyard，本地目录仍为旧名全大写 `MODULAR-RAG-MCP-SERVER`
>
> 日期：2026-12-01

## 目录

- 1 项目概述
- 2 核心目标与范围
- 3 技术选型与模块设计
- 4 测试方案
- 5 任务排期与进度
- 6 验收清单
- 7 实现合入后的回写清单

---

## 1. 项目概述

### 1.1 结论速览

| 问题 | 结论 |
|------|------|
| 要解决什么问题？ | RN 系列收口后项目品牌、GitHub `fork` 仓库名、包名、CLI 入口均已是 Switchyard，但本地工作目录仍叫 `MODULAR-RAG-MCP-SERVER`，观感不匹配；且 SD4 两个周 automation 的 prompt 内嵌旧仓库 URL（RN7 漂移，改名后仅靠 GitHub 301 未断）与旧目录路径（目前靠 macOS 大小写不敏感文件系统碰巧解析），前者即使不改目录也该修 |
| 定位是什么？ | 本机环境操作规格：目录改名 + 4 个 venv 重建 + SD4 automation prompt 更新（Factory 侧配置，非仓库文件）；**不改任何仓库内受跟踪文件、不改任何代码行为** |
| 实施范围（已决策） | 方案 C：WR0 准备 → WR1 目录改名 → WR2 重建 4 个 venv → WR3 更新 SD4.2 / SD4.3 automation prompt → WR4 验证收口 |
| 主要代价 | 一次性的本机环境重建（4 个 venv 逐个重建、IDE / 会话用新路径重开、下周一 automation run 前必须完成 WR3，否则 run 必失败）；目录改名期间须关闭占用该目录的进程 / 会话 |

### 1.2 决策依据（承接提案三问）

1. **解决了哪个已经观察到的问题？** 目录名与项目新名 Switchyard 不匹配（用户提出）；顺带核实出 SD4 automation prompt 的 RN7 漂移（push / PR 仍指 `chanity256/MODULAR-RAG-MCP-SERVER`）与旧路径依赖，是两处已存在的真实缺陷。
2. **是否有更简单、改动更小的方案？** 方案 A（不改名）成本 ≈ 0，但目录观感问题不解决且 automation 漂移仍在；方案 B 只做改名 + 最小修复；方案 C 与 B 改动面几乎相同（改的是同两份 prompt），漂移本来就该修，搭车零额外成本——故采纳 C。
3. **如何确认有效？** 四项收口确认（§4 / WR4）：`git` 在新路径下正常；禁网全量 pytest 全绿（主 venv 重建后）；`start_api.py --manage-sidecar` 冒烟三 sidecar 健康；下周一 SD4.2 / SD4.3 automation run 均成功。

### 1.3 改名影响面（2026-12-01 实查）

| # | 受影响项 | 核实结果 |
|---|----------|----------|
| 1 | 4 个 venv | `.venv` / `.venv-ocr` / `.venv-pageindex` / `.venv-sirchmunk` 创建时把绝对路径写入脚本 shebang 与 `pyvenv.cfg`，目录改名后入口点（`pytest` / `pip` / sidecar 启动脚本）失效，需逐个重建 |
| 2 | SD4 两个周 automation | prompt 内嵌仓库根目录 `~/Desktop/Project/Job-Search/reference/MODULAR-RAG-MCP-SERVER`（旧名全大写，目前靠 macOS 大小写不敏感文件系统碰巧解析）；目录改名后该路径不存在，周一 run 必失败。**已发生的 RN7 漂移**：两个 prompt 的 push / PR 还指向旧仓库名 `chanity256/MODULAR-RAG-MCP-SERVER`（RN7 改名后仅靠 GitHub 301 重定向未断，未同步）——此项即使不改目录也该修 |
| 3 | Factory 共享 worktree | `~/.factory/worktrees/61910d2d/MODULAR-RAG-MCP-SERVER`（main）沿用旧名；automation prompt 实际操作的是主目录（REPO）而非该 worktree，改名主目录不影响它，仅名称观感问题 |
| 4 | IDE / Factory 会话 | 已打开的会话与 IDE 工作区指向旧绝对路径，改名后需用新路径重新打开（一次性操作） |
| 5 | 运行时数据路径 | **无需处理**：RA 规格的 `resolve_project_root()` 按代码位置推导项目根（[16_ROOT_ANCHOR_SPEC_frozen.md](../frozen/16_ROOT_ANCHOR_SPEC_frozen.md)），RN §1.2 已验证无任何 `basename(repo)` / 目录名依赖；`data/`、`logs/` 随目录整体移动，相对路径不断 |
| 6 | `origin` 上游 remote | 只读不推（AGENTS.md D1 纪律），目录改名不影响；除非上游 `jerry-ai-dev` 仓库也改名，否则不动 |

## 2. 核心目标与范围

### 2.1 In Scope

| 模块 | 名称 | 优先级 | 一句话目标 |
|------|------|--------|-----------|
| 本机环境 | 目录改名 | 承诺（WR1） | `MODULAR-RAG-MCP-SERVER` → `Switchyard`（同卷 `mv`，瞬时；`git` 历史 / 分支 / remote 存于目录内 `.git/`，零影响） |
| 本机环境 | venv 重建 | 承诺（WR2） | 主 `.venv`（`python -m venv .venv && pip install -e .`）+ `.venv-ocr` / `.venv-pageindex` / `.venv-sirchmunk` 按 `scripts/` 下各自 setup / start 脚本重建 |
| Factory 配置 | SD4 automation prompt 更新 | 承诺（WR3） | SD4.2 / SD4.3 两份 prompt：REPO 路径改新目录；push / PR 仓库名 `chanity256/MODULAR-RAG-MCP-SERVER` → `chanity256/Switchyard`（消除 RN7 漂移，独立于 WR1 也成立） |
| 本机环境 | 验证收口 | 承诺（WR4） | §1.2 第 3 问的四项确认全过 |

### 2.2 Out of Scope（明确不做）

- **`origin` 上游 remote 与 `jerry-ai-dev` 仓库名不动**：只读不推，无权且无必要改名。
- **Factory 共享 worktree 目录名不改**：`~/.factory/worktrees/61910d2d/MODULAR-RAG-MCP-SERVER` 为托管目录，无功能影响，仅名称观感。
- **`git` 历史 / GitHub 仓库 / 分支 / `fork` remote 不动**：目录改名对其零影响，RN7 已完成仓库层改名。
- **不手改 venv 的 shebang / `pyvenv.cfg`**：venv 不可重定位，逐文件手改不可靠且无测试覆盖，一律重建。
- **不改任何仓库内受跟踪文件**：无任何代码 / 配置 / CI 依赖目录名（RN §1.2 已验证，影响面 §1.3 #5 零命中）；本规格的交付物在本机环境与 Factory automation 配置，仓库内仅文档登记随立项完成。
- **IDE / Factory 会话重开不入规格任务**：一次性本机操作，并入 WR0 准备与 WR4 验证。

## 3. 技术选型与模块设计

本规格无运行架构变化，是纯本机操作序列。执行策略：**先裁决方案，再按「改名 → 修复依赖它的环境 → 修复独立漂移 → 验证」推进**，独立漂移（RN7 automation URL）与改名解耦、但同任务（WR3）一次做完：

```
方案裁决（A 不改名 / B 最小修复 / C 改名 + 修正漂移）──▶ 采纳 C
WR0 准备（关占用进程 / 工作树干净 / automation 无进行中 run）
──▶ WR1 目录改名（同卷 mv，瞬时）
──▶ WR2 重建 4 个 venv（主 venv + 三个 sidecar venv，顺序不限）
──▶ WR3 更新 SD4.2 / SD4.3 automation prompt（REPO 路径 + 仓库 URL，经 Factory EditAutomation）
──▶ WR4 验证收口（四项确认，含下周一 automation run 观测）
```

方案对比（立项裁决采纳 C）：

| 方案 | 内容 | 裁决 |
|------|------|------|
| A：不改名 | RN §2.2 的既有裁决，无任何代码依赖，纯观感问题，成本 ≈ 0 | 不采纳：目录观感问题不解决，automation 漂移与旧路径侥幸解析仍在 |
| B：改名 + 最小修复 | `mv` 改名后只重建 4 个 venv、更新两个 automation prompt 的 REPO 路径、用新路径重开会话 | 不采纳：漂移修复与 B 的改动面几乎相同（同两份 prompt），分开做反而两次操作 |
| C：B + 顺带修正 automation 旧仓库 URL | push / PR 指向 `chanity256/Switchyard`，消除 RN7 漂移 | **采纳**：漂移本来就该修，搭车零额外成本 |

排序理由：

1. WR0 是前置门：目录被进程占用时 `mv` 会失败或产生悬空句柄；automation 若有进行中 run，改名会中断它。
2. WR1 是本体的最小原子操作；`git` 全部状态存于目录内 `.git/`，与目录名无关。
3. WR2 紧跟 WR1：venv 绝对路径失效是改名唯一的功能性破坏，重建后主开发流（pytest / pip / sidecar）才可用。
4. WR3 与 WR1 / WR2 无依赖顺序，但必须在下一个周一 09:00（北京时间）前完成，否则 SD4 automation run 必失败；并入同一任务顺带消除 RN7 漂移。
5. WR4 的第四项（automation run 成功）天然滞后一周，作为收口门最后观测；其余三项在 WR2 / WR3 后即可执行。

## 4. 测试方案

- **仓库内守卫（本规格改动时）**：文档改动后跑 `pytest tests/unit/test_docs_links.py tests/unit/test_spec_structure.py`（零坏链 + 规格结构 + MOC 登记全量校验）；本规格不改 `src/` / `tests/`，无既有测试语义变更。
- **git 完整性**：新路径下 `git status` / `git log` / `git fetch fork && git fetch origin` 正常，历史零丢失（WR1 后即可验）。
- **主 venv 重建验证**：WR2 后跑禁网全量 pytest（CI 等价命令：`NO_PROXY='*' pytest tests -q --disable-socket --allow-unix-socket --allow-hosts=127.0.0.1,localhost,::1`）与 `python scripts/check_redlines.py`，结果与重建前基线一致（当前基线：全绿 / 0 违规）。
- **sidecar venv 重建验证**：WR2 后跑 `python scripts/start_api.py --manage-sidecar` 冒烟，三个 sidecar（sirchmunk → pageindex → ocr）正常拉起与健康探活（MS 规格契约）。
- **automation 验证**：WR3 后经 Factory 侧核对两份 prompt 的新路径与新 URL；WR4 观测下周一 SD4.2 / SD4.3 run 均成功（新路径 + 新仓库 URL，无 301 依赖）。

## 5. 任务排期与进度

| 编号 | 任务 | 验收标准 | 状态 |
|------|------|----------|------|
| WR0 | 准备：关闭占用目录的进程 / 会话 / IDE 工作区，确认工作树干净、SD4 automation 无进行中 run；预估下一个周一 09:00 前可完成 WR1–WR3 | `git status` 工作树干净；无进行中 automation run；目录无占用进程 | [ ] |
| WR1 | 目录改名 `MODULAR-RAG-MCP-SERVER` → `Switchyard`（同卷 `mv`） | 新路径下 `git status` / `git log` / `git fetch fork && git fetch origin` 正常，历史零丢失 | [ ] |
| WR2 | 重建 4 个 venv：主 `.venv`（`python -m venv .venv && pip install -e .`）；`.venv-ocr` / `.venv-pageindex` / `.venv-sirchmunk` 按 `scripts/` 下各自 setup / start 脚本重建 | 禁网全量 pytest 全绿、`check_redlines.py` 0 违规（与重建前基线一致）；`start_api.py --manage-sidecar` 冒烟三 sidecar 健康探活通过 | [ ] |
| WR3 | 更新 SD4.2 / SD4.3 两个 automation prompt（经 Factory EditAutomation）：REPO 路径改新目录 `.../Switchyard`；push / PR 仓库名 `chanity256/MODULAR-RAG-MCP-SERVER` → `chanity256/Switchyard`（消除 RN7 漂移） | 两份 prompt 内旧目录路径与旧仓库名零残留；下周一 09:00 前完成 | [ ] |
| WR4 | 验证收口：§1.2 第 3 问四项确认全过（git 完整性 / 禁网全量 pytest / sidecar 冒烟 / 下周一两个 automation run 成功） | 四项确认全部通过并在本表回填实测结果；全部收口后本规格按流程冻结入 `docs/frozen/`（编号取 frozen/ 现有最大 +1）并同步 MOC | [ ] |

> 进度备注：交付后在各任务下回填状态与关键实测数据；全部收口后本规格移入 `docs/frozen/` 并更新 MOC.md。

## 6. 验收清单

- [ ] 本地目录名为 `Switchyard`，新路径下 `git status` / `git log` / `git fetch fork` / `git fetch origin` 正常，历史零丢失
- [ ] 4 个 venv 在新路径下可用：禁网全量 pytest 全绿、`check_redlines.py` 0 违规，`start_api.py --manage-sidecar` 三个 sidecar 健康探活通过
- [ ] SD4.2 / SD4.3 automation prompt 内旧目录路径与旧仓库名（`MODULAR-RAG-MCP-SERVER`）零残留，push / PR 指向 `chanity256/Switchyard`
- [ ] 下周一 SD4.2 / SD4.3 两个 automation run 均成功（新路径 + 新仓库 URL）
- [ ] 仓库内无任何受跟踪文件因本规格改动（文档登记除外）；回写完成（§7）

## 7. 实现合入后的回写清单

- `docs/MOC.md`：本规格登记（分区索引 + 谱系表，已随立项完成）；收口冻结时同步移动
- `docs/backlog/README.md`：原提案条目移除（已随立项完成）
- 根目录 `README.md`：文档导航表 specs / backlog 条目同步（已随立项完成）
- Factory 侧（不入仓库）：SD4.2 / SD4.3 automation prompt 更新记录（WR3）
