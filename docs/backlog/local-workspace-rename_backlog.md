# 本地工作目录改名与环境修复

> **起源**：[23_SWITCHYARD_RENAME_SPEC_frozen.md](../frozen/23_SWITCHYARD_RENAME_SPEC_frozen.md) §2.2 Out of Scope「**本地目录名不动**」（L103：仓库文件夹名不改，无任何代码依赖）；会话调研（2026-12-01，用户提出本地目录名与项目新名 Switchyard 不匹配并询问影响面，非文件来源）。
>
> **状态**：草案（2026-12-01，待人工裁决）。立项时建议任务系列前缀 **WR**（Workspace Rename，与既有 A–I / S / IR / WC / LG / SX / WP / WS / SR / CMC / ERD / KE / MR / RA / AC / PI / CER / OCR / MS / RN / SD / V / TU 全部系列不冲突）。

## 决策三问

### 1. 它解决了哪个已经观察到的问题？

RN 系列收口后，项目品牌、GitHub `fork` 仓库名、包名、CLI 入口均已是 Switchyard，但本地工作目录仍叫 `Modular-RAG-MCP-Server`，观感不匹配。用户希望改名；本提案核实了改名的**真实影响面**（注意：`git` 历史、分支、remote 均存于目录内 `.git/`，与目录名无关，零影响）：

| # | 受影响项 | 核实结果（2026-12-01 实查） |
|---|----------|---------------------------|
| 1 | 4 个 venv | `.venv` / `.venv-ocr` / `.venv-pageindex` / `.venv-sirchmunk` 创建时把绝对路径写入脚本 shebang 与 `pyvenv.cfg`，目录改名后入口点（`pytest` / `pip` / sidecar 启动脚本）失效，需逐个重建 |
| 2 | SD4 两个周 automation | prompt 内嵌仓库根目录 `~/Desktop/Project/Job-Search/reference/MODULAR-RAG-MCP-SERVER`（旧名全大写，**目前靠 macOS 大小写不敏感文件系统碰巧解析**）；目录改名后该路径不存在，周一 run 必失败。**已发生的 RN7 漂移**：两个 prompt 的 push / PR 还指向旧仓库名 `chanity256/MODULAR-RAG-MCP-SERVER`（RN7 改名后仅靠 GitHub 301 重定向未断，未同步）——此项即使不改目录也该修 |
| 3 | Factory 共享 worktree | `~/.factory/worktrees/61910d2d/MODULAR-RAG-MCP-SERVER`（main）沿用旧名；automation prompt 实际操作的是主目录（REPO）而非该 worktree，改名主目录不影响它，仅名称观感问题 |
| 4 | IDE / Factory 会话 | 当前打开的会话与 IDE 工作区指向旧绝对路径，改名后需用新路径重新打开（一次性操作） |
| 5 | 运行时数据路径 | **无需处理**：RA 规格的 `resolve_project_root()` 按代码位置推导项目根（[16_ROOT_ANCHOR_SPEC_frozen.md](../frozen/16_ROOT_ANCHOR_SPEC_frozen.md)），RN §1.2 已验证无任何 `basename(repo)` / 目录名依赖；`data/`、`logs/` 随目录整体移动，相对路径不断 |
| 6 | `origin` 上游 remote | 只读不推（AGENTS.md D1 纪律），目录改名不影响；除非上游 `jerry-ai-dev` 仓库也改名，否则不动 |

### 2. 是否有更简单、改动更小的方案？

三个候选方案：

- **方案 A：不改名**（RN §2.2 的既有裁决）。依据仍成立：无任何代码依赖目录名，纯观感问题，成本 ≈ 0。推荐给「改名收益 < 操作成本」的场景。
- **方案 B：改名 + 最小修复**：`mv` 改名后只重建 4 个 venv、更新两个 automation prompt 的 REPO 路径、用新路径重开会话。目录观感问题解决。
- **方案 C：方案 B + 顺带修正 automation 的旧仓库 URL**（push / PR 指向 `chanity256/Switchyard`，消除 RN7 漂移）。改动面与 B 几乎相同（改的是同两份 prompt），**建议作为合入形态**：漂移本来就该修，搭车零额外成本。

不做的替代：不重建 venv 而手改 shebang / `pyvenv.cfg`——venv 不可重定位，逐文件手改不可靠且无测试覆盖，不采纳。

### 3. 如何通过测试、指标或用户流程确认它确实有效？

- `git status` / `git log` / `git fetch fork` 在新路径下正常（历史零丢失）；
- 禁网全量 `pytest tests -q` 全绿（主 venv 重建后）；
- `python scripts/start_api.py --manage-sidecar` 冒烟：三个 sidecar venv 重建后可正常拉起与健康探活；
- 下周一 SD4.2 / SD4.3 两个 automation run 均成功（新路径 + 新仓库 URL）。

## 候选任务草案（立项时按 WR 编号收编）

| 任务 | 内容 | 备注 |
|------|------|------|
| WR0 | 准备：关闭占用目录的进程 / 会话 / IDE 工作区，确认工作树干净、automation 无进行中 run | 前置 |
| WR1 | 目录改名 `mv Modular-RAG-MCP-Server Switchyard`（同卷瞬时） | 纯观感目标本体 |
| WR2 | 重建 4 个 venv：主 `.venv`（`python -m venv .venv && pip install -e .`）；`.venv-ocr` / `.venv-pageindex` / `.venv-sirchmunk` 按 `scripts/` 下各自 setup / start 脚本重建 | 改名后入口点失效，必须做 |
| WR3 | 更新 SD4.2 / SD4.3 两个 automation prompt：REPO 路径改新目录；push / PR 仓库名 `chanity256/MODULAR-RAG-MCP-SERVER` → `chanity256/Switchyard`（消除 RN7 漂移，独立于 WR1 也成立） | 经 Factory EditAutomation 修改 |
| WR4 | 验证：决策三问 #3 的四项确认全过 | 收口门 |

Out of Scope（建议）：`origin` 上游 remote 与 `jerry-ai-dev` 仓库名（只读，不动）；Factory 共享 worktree 目录名（托管目录，无功能影响）；`git` 历史 / GitHub 仓库（目录改名零影响）。
