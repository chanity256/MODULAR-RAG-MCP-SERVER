<!-- 已收口冻结规格：多 sidecar 托管编排（MS 系列，2026-11-30 立项，2026-11-30 冻结，编号 22）。把 `start_api.py --manage-sidecar` 从只托管 Sirchmunk 扩展到 OCR、PageIndex 三个 sidecar：sidecar 注册表（SidecarSpec）+ 通用编排（探活 → 复用或拉起 → 等健康 → 逆序回收），可选 `--sidecars` 子集，启动中途中断（D7）与 uvicorn 启动失败均完整回收。基线：fork/main @ 2108c5a（WS 系列 09 冻结、OCR 系列 21 冻结、PI 系列 19 冻结）。与其他规格的关系：承接 ocr-followups 候选池 #3（拆分移交）与 19 PI 规格 §2.2 Out of Scope 的「托管 PageIndex sidecar」；扩展 09 WS0 的托管编排，不改其既有语义；不改 src/ 业务行为与三个 sidecar 的 HTTP 契约与启动脚本语义。改动 scripts/sidecar_manager.py、scripts/start_api.py 的 sidecar 托管链路前先读本规格。 -->

# 多 sidecar 托管编排规格（MULTI_SIDECAR_MANAGEMENT / MS 系列）

> **📌 冻结记录**
>
> - 冻结时间：2026-11-30
> - 完成概要：MS0–MS4 共 6 项任务全部收口（MS0 前置决策 D1–D9 确认；MS1 `sidecar_manager.py` 注册表 + `ensure_managed` / `stop_managed` 通用编排；MS2 `start_api.py` 多 sidecar 托管 + `--sidecars` 子集 + D7 中断安全；MS3 USAGE_GUIDE / README / settings.yaml 文档同步；MS3.1 评审 5 项 P1/P2 修复——默认探活透传 `status_path`、回收期屏蔽重入 SIGTERM + 处理器兜底恢复、独立进程组 `os.killpg` 回收、红线子进程导入可失败化、SIGTERM 单测有效性；MS4 门控真实冒烟 6/6 通过，含中断双发与 uvicorn 绑定失败完整回收实证）。相关三测试文件 60 例全绿、既有用例零断言弱化；验收清单 10/10 全勾；`check_redlines.py` 0 违规；CI 等价禁网全量 pytest 3482 passed / 33 skipped / 1 xfailed。无遗留台账（§7 风险均为已接受口径或已实证未发生，R5 SIGSEGV 未复现）。

> 本规格让 `python scripts/start_api.py --manage-sidecar` 一条命令托管**全部已启用的 sidecar**（Sirchmunk / OCR / PageIndex）：启动前逐个探活，未运行则拉起并等健康，主进程退出（含启动中途被中断）时按相反顺序回收由本入口拉起的实例。范围只覆盖 `scripts/` 启动编排、对应单测与文档，**不改 `src/` 业务行为，不改三个 sidecar 的 HTTP 契约与启动脚本语义**。

- **版本**：v0.3（2026-11-30）
- **修订记录**：v0.1（2026-11-30）立项；v0.2（2026-11-30）按规格评审修订（见 §9）；v0.3（2026-11-30）按代码评审（`36da72fa`）增补 `MS3.1` P1/P2 修复任务（见 §9）
- **起源**：会话需求（2026-11-30，用户指出「托管只覆盖 sirchmunk，OCR / PageIndex 需手动另开终端，忘起即降级、退出后可能残留」；非文件来源）；[ocr-followups_backlog.md](../backlog/ocr-followups_backlog.md) 候选池 #3（`--manage-sidecar` 托管 OCR sidecar）；[19_PAGEINDEX_TREE_RETRIEVAL_SPEC_frozen.md](../frozen/19_PAGEINDEX_TREE_RETRIEVAL_SPEC_frozen.md) §2.2 Out of Scope「托管 PageIndex sidecar，托管编排列为后续」；[21_PDF_SCAN_OCR_FALLBACK_SPEC_frozen.md](../frozen/21_PDF_SCAN_OCR_FALLBACK_SPEC_frozen.md) §2.2 同口径；[team-multiuser-readiness_backlog.md](../backlog/team-multiuser-readiness_backlog.md) T1「sidecar 托管对齐」（同一事项，2026-11-30 移交本规格）
- **扩展对象**：[09_WEBUI_SIDECAR_SPEC_frozen.md](../frozen/09_WEBUI_SIDECAR_SPEC_frozen.md) WS0（`scripts/sidecar_manager.py` + `start_api.py --manage-sidecar`）
- **流转方式**：拆分移交（ocr-followups 台账 #3 与 team-multiuser 提案 T1「sidecar 托管对齐」移交本规格，两份文档留在 backlog/ 并记录去向）+ 跳过提案（PageIndex 部分由用户直接提出）
- **基线**：`fork/main` @ `2108c5a`；`--manage-sidecar` 只托管 Sirchmunk；`tests/unit/test_sidecar_manager.py` 6 例、`tests/unit/test_start_api_sidecar.py` 5 例
- **任务前缀**：MS（Multi-Sidecar；与 A–I / S / IR / SX / WC / LG / WP / WS / SR / V / G / CMC / ERD / KE / MR / RA / EJR / AR / AC / PI / CER / OCR / SD 均不冲突）

## 目录

| 章节 | 内容 |
|------|------|
| §0 | 结论速览 |
| §1 | 背景与现状、三问、前置决策 |
| §2 | 核心目标与范围（In / Out of Scope） |
| §3 | 技术设计（3.1 运行架构、3.2 注册表与编排函数、3.3 `start_api.py` 契约、3.4 `--sidecars` 解析、3.5 文件清单） |
| §4 | 测试方案 |
| §5 | 任务排期与进度跟踪 |
| §6 | 验收清单 |
| §7 | 风险与开放问题 |
| §8 | 实现合入后的回写清单 |
| §9 | 修订记录 |

---

## 0. 结论速览

- **现状确认**：项目**没有**多 sidecar 托管。`scripts/sidecar_manager.py` 的脚本路径（`SIDECAR_SCRIPT = scripts/sirchmunk/start_sidecar.sh`）、探活路径（`/api/v1/search/status`）、启用开关（`settings.agentic_search`）全部写死为 Sirchmunk；`start_api.py` 只调用一次 `ensure_sidecar(settings)`。OCR 与 PageIndex 冻结规格都把托管明确列为 Out of Scope、留待后续。
- **做法**：把 `sidecar_manager.py` 从「单一 Sirchmunk」改为「sidecar 注册表 + 通用编排」。注册表登记三个 sidecar 的名称、配置路径、探活路径、启动脚本与启动超时；`start_api.py --manage-sidecar` 遍历注册表，对**配置已启用**的 sidecar 逐个执行既有的「探活 → 复用或拉起 → 等健康」流程，退出时逆序回收。
- **顺带修复 WS0 的生命周期漏洞**：现状拉起 sidecar 在 `try ... finally` 之外、`SIGTERM` 处理器在拉起之后才注册、超时分支只裸调 `terminate()`。串行拉起三个 sidecar 时这些漏洞会被放大，本规格一并收紧（§3.3）。
- **兼容**：`--manage-sidecar` 仍为布尔开关、默认不托管；Sirchmunk 的探活、复用、降级语义不变；`ensure_sidecar` / `sidecar_healthy` / `stop_sidecar` 的公开签名保留，既有 11 例单测零断言改动。
- **新增**：可选 `--sidecars <name,...>` 只托管列出的子集（默认 = 全部已启用）。
- **红线不变**：管理器只用 `subprocess` + `urllib`，主 venv 不 import `sirchmunk` / `pageindex` / `litellm` / `paddleocr` / `paddle` / `pypdfium2`（与 `scripts/check_redlines.py` 的拦截集合一致）。

## 1. 背景与现状

### 1.1 三问

1. **解决了哪个已观察到的问题？** OCR 与 PageIndex sidecar 只能手动另开终端启动。忘了启动时，OCR 兜底按 21 规格 D2 静默降级（扫描件以空文本进入下游），Chat `longdoc` 模式报后端不可用；主服务退出后，手动启动的 sidecar 留在后台占用端口与内存（OCR sidecar 常驻 PaddleOCR 模型）。
2. **有没有更简单的方案？** 对比过两种：
   - 只在文档里写「三个终端分别启动」：现状即如此，问题正是由它造成，否决。
   - 写一个外部 shell 脚本串起三个 `start_sidecar.sh`：需要另写信号转发与回收逻辑，与 WS0 已有的 Python 编排重复，且绕过 `settings.yaml` 的启用开关，否决。
   - 采用方案：复用 WS0 的编排函数，只把写死的 Sirchmunk 常量抽成注册表。改动集中在 `scripts/sidecar_manager.py` 与 `scripts/start_api.py` 两个文件。
3. **如何确认有效？** 离线单测覆盖注册表、逐个拉起、复用、降级、中途中断与逆序回收；门控真实冒烟验证三个 sidecar 同时启用时一条命令拉起，`SIGTERM` / `Ctrl-C`（含启动中途）后三个端口全部释放、无残留进程（§4.3）。

### 1.2 现状盘点

| sidecar | 配置开关（`Settings` 字段） | 默认 `base_url` | 探活路径 | 启动脚本 | 独立 venv / env 文件 | 进程就绪特征 |
|---------|----------------------------|-----------------|----------|----------|----------------------|--------------|
| Sirchmunk | `agentic_search.enabled`（仓库配置为 `true`） | `http://127.0.0.1:8584` | `/api/v1/search/status` | `scripts/sirchmunk/start_sidecar.sh` | `.venv-sirchmunk` / `.env-sirchmunk` | `exec sirchmunk serve`（KE1 演化分支先跑 preflight 再 `exec evolve_launcher.py`） |
| OCR | `ingestion.ocr.enabled`（默认 `false`，仓库配置节注释掉） | `http://127.0.0.1:8586` | `/api/v1/status` | `scripts/ocr/start_sidecar.sh` | `.venv-ocr` / `.env-ocr` | `exec python server.py`；HTTP 先起，模型预热在后台线程，预热完成前 `/status` 返回 `ready: false`、`/ocr/pages` 返回 `503 warming_up` |
| PageIndex | `tree_search.enabled`（默认 `false`） | `http://127.0.0.1:8585` | `/api/v1/status` | `scripts/pageindex/start_sidecar.sh` | `.venv-pageindex` / `.env-pageindex` | `exec python server.py`；无预热阶段 |

共同点（来自三个 `start_sidecar.sh` 与 `server.py`）：

- 三个脚本都以 `exec` 结尾，`bash` 进程被 Python 服务进程替换，所以对 `Popen` 句柄发 `SIGTERM` 就能直接终止服务进程（WS0 的回收方式对三者都成立）。
- 三个探活端点都要求 Bearer 鉴权。OCR 与 PageIndex 无 token 时返回 `401`；Sirchmunk 的上游 auth middleware 会把 `401` 包装成 `500`（见 [pageindex-followups_backlog.md](../backlog/pageindex-followups_backlog.md) §2.1）。WS0 的 `sidecar_healthy` 捕获全部 `HTTPError`、把任何 HTTP 响应视为进程存活，所以对三者都适用，探活不需要带 token。
- 缺 venv 时脚本 `exit 1`，缺 env 文件时 `exit 1`；OCR 缺 `OCR_API_TOKEN` 时 `exit 2`，PageIndex 缺 `PAGEINDEX_API_TOKEN` 时 `server.py` 退出。WS0 的「脚本提前退出 → 警告并降级为仅启动主服务」逻辑可直接复用。
- Sirchmunk 脚本的默认 venv / env 路径是相对路径，依赖 `cwd = 仓库根`；WS0 已用 `cwd=str(root)` 拉起。OCR / PageIndex 脚本自行 `cd "$REPO_ROOT"`，不依赖调用方 CWD。
- 三个脚本的监听地址都来自各自的 `.env-*`（或同名环境变量），**不读** `settings.yaml`。主项目的 `base_url` 与 `.env-*` 的 `*_HOST` / `*_PORT` 必须人工保持一致（§7 R7）。

现有托管代码中写死 Sirchmunk 的位置：

- `scripts/sidecar_manager.py`：常量 `SIDECAR_SCRIPT`（绝对路径，`ensure_sidecar` 的 `root` 参数只作 `cwd`，不参与脚本定位）；`sidecar_healthy` 内的路径 `/api/v1/search/status`；`ensure_sidecar` 内的 `getattr(settings, "agentic_search")`；日志文案「启动 sirchmunk sidecar」「检查 .env-sirchmunk 与 venv」。
- `scripts/start_api.py`：`_manage_sidecar` 只读 `agentic_search.enabled`，为 `false` 时直接返回，不会考虑其他 sidecar。

现有托管代码的生命周期漏洞（本规格一并修复）：

- `start_api.py` 先调用 `_manage_sidecar`，之后才注册 `SIGTERM` 处理器并进入 `try ... finally`。拉起期间（最坏等满超时）收到 `Ctrl-C` 或 `SIGTERM` 不会进入 `finally`，已拉起的实例和正在轮询的子进程都会残留。只托管一个 sidecar 时窗口较小，串行托管三个时窗口变成最长三个超时之和。
- `sidecar_manager.ensure_sidecar` 的超时分支只调用 `proc.terminate()`，不 `wait()`，也不在超时后升级为 `kill()`。
- `SIGTERM` 处理器注册后从不恢复，在测试进程中会残留。

### 1.3 前置决策

v0.1 给出建议值，v0.2 按评审补齐 D7–D9。MS1 开工前由用户确认，确认结果回填「终裁」列。

| 编号 | 决策点 | 建议 | 理由 | 终裁 |
|------|--------|------|------|------|
| D1 | `--manage-sidecar` 的语义 | **扩展为「托管全部已启用的 sidecar」**，仍为布尔开关；新增可选 `--sidecars sirchmunk,ocr,pageindex` 收窄范围 | 用户直觉是「一个开关管全部」；sidecar 是否需要由 `settings.yaml` 的 `enabled` 决定，已有唯一真相来源。保持布尔开关可让既有单测 `parse_args(["--manage-sidecar"]).manage_sidecar is True` 不变 ✅ 按建议确认（2026-11-30） |
| D2 | 探活口径 | **只做存活探测**（任何 HTTP 响应即存活，沿用 WS0），不等待 OCR 预热 `ready: true` | 管理器不持有 token 也能工作；OCR 预热期间的请求已有 `503 warming_up → OcrUnavailableError → 降级` 的既定处理（21 规格 D2）。每次启动 OCR sidecar 都有一段预热窗口（`import paddleocr` 实测约 26 s，另加模型加载；首次还要下载权重），等预热会把 API 启动拖慢同样的时长 ✅ 按建议确认（2026-11-30） |
| D3 | 拉起顺序 | **串行**：Sirchmunk → PageIndex → OCR；回收按相反顺序 | 串行实现与日志都简单；OCR / PageIndex 的 HTTP 在秒级起来（OCR 预热在后台线程），串行总耗时主要由 Sirchmunk 决定。并发拉起列为 Out of Scope ✅ 按建议确认（2026-11-30） |
| D4 | 启动超时 | **每个 sidecar 独立超时常量**，三者默认 60 s（沿用 `SIDECAR_STARTUP_TIMEOUT_S`），登记在注册表；不进 `settings.yaml` | 超时只约束 HTTP 存活，60 s 对三者都足够；配置化没有已观察到的需求 ✅ 按建议确认（2026-11-30） |
| D5 | 单个 sidecar 失败 | **不致命**：该 sidecar 警告并跳过，其余 sidecar 与主服务照常启动 | 与 WS0 同口径；各功能本身已有降级路径（agentic 降级、OCR `on_error: fallback`、longdoc 报不可用） ✅ 按建议确认（2026-11-30） |
| D6 | sidecar 输出 | **继承主进程终端**（沿用 WS0），不重定向、不加前缀 | 改日志落盘需对齐 07 LG 规格的 `logs/app/` 分层，另立提案；三个 sidecar 启动横幅（`== start ... sidecar ==`）已能区分来源 ✅ 按建议确认（2026-11-30） |
| D7 | 启动中途被中断 | **视同退出**：进入托管循环前注册 `SIGTERM` 处理器，拉起循环与 `uvicorn.run` 放在同一个 `try ... finally` 中；正在轮询的子进程由 `ensure_managed` 自己回收后重抛 | 否则串行拉起期间按 `Ctrl-C` 会留下孤儿进程，正是本规格要解决的问题 ✅ 按建议确认（2026-11-30） |
| D8 | 回收列表口径 | **只有本入口拉起的非 `None` 句柄进入回收**；Sirchmunk 为兼容 WS0，额外保留「尝试过 Sirchmunk 就把 `ensure_sidecar` 的返回值（可能为 `None`）传给一次 `stop_sidecar`」，`None` 为无操作 | 保住既有用例 `stops == [None]` 零改动；「复用的实例不被回收」的判据统一为「从不对其收到非 `None` 句柄的 `stop_sidecar` 调用」，对进程无副作用 ✅ 按建议确认（2026-11-30） |
| D9 | `--sidecars` 取值规则 | **解析期严格校验**：逗号分隔，每段去首尾空白，必须是小写注册表名；空串、空段（`","`、`"ocr,"`）、未知名、大小写不符一律 argparse 报错（退出码 2）；重复项去重；执行顺序固定按注册表 D3 顺序，与参数顺序无关 | 规则可机器判定，错误尽早暴露；顺序固定避免回收顺序随参数变化 ✅ 按建议确认（2026-11-30） |

## 2. 核心目标与范围

### 2.1 In Scope

| 模块 | 任务 | 一句话目标 |
|------|------|-----------|
| `scripts/sidecar_manager.py` | MS1 注册表与通用编排 | 三个 sidecar 登记为 `SidecarSpec`；新增 `ensure_managed(spec, settings)` 与 `stop_managed(procs)`；保留 `ensure_sidecar` / `sidecar_healthy` / `stop_sidecar` 兼容入口；超时与中断路径完整回收 |
| `scripts/start_api.py` | MS2 多 sidecar 托管 | `--manage-sidecar` 遍历已启用 sidecar，按 D3 串行拉起、逆序回收；新增 `--sidecars` 子集过滤（D9）；按 D7 修复启动中途中断的回收 |
| `docs/` + `README.md` + `config/settings.yaml` 注释 | MS3 文档同步 | USAGE_GUIDE 第 5、10.1、12.1、14.1–14.3 节与 README 启动说明改为「`--manage-sidecar` 托管全部已启用 sidecar」 |
| `scripts/sidecar_manager.py`、`scripts/start_api.py` 与对应单测 | MS3.1 评审 P1/P2 修复 | 透传 `spec.status_path` 探活、屏蔽回收期重入 `SIGTERM` 并兜底恢复处理器、按进程组回收防 `exec` 前孤儿、补强红线与信号单测有效性 |
| 本机真实环境 | MS4 门控冒烟 | 三个 sidecar 同时启用时一条命令拉起、复用外部实例、启动中途中断与正常退出后均无残留，结果记入 §5.1 |

### 2.2 Out of Scope

- **其他入口的托管**：`scripts/ingest.py`（CLI 摄取用 OCR）、`scripts/pageindex_sync.py`（用 PageIndex）、MCP stdio server（用 Sirchmunk）不加 `--manage-sidecar`。注册表抽出后这些入口接入成本很低，有需求时另立提案。
- **等待 OCR 预热完成**（见 D2）以及任何带 token 的就绪探测。
- **并发拉起**（见 D3）与超时配置化（见 D4）。
- **sidecar 日志落盘 / 加前缀**（见 D6）。
- **主进程被 `SIGKILL` 或崩溃时的回收**：无法在本进程内处理（需进程组 / 外部 supervisor），维持 WS0 口径。
- **端口被无关进程占用的识别**：任何 HTTP 响应都算存活，占用端口的其他服务会被误判为「外部实例，复用」。维持 WS0 口径，记入 §7 R2。
- **`base_url` 与 `.env-*` 端口一致性校验**：管理器不解析 `.env-*`，只在超时提示中给出排查方向（§7 R7）。
- **改动三个 `start_sidecar.sh`、`server.py` 或 HTTP 契约**；改动 `src/` 下任何业务代码（含 OCR / tree_search 客户端的错误语义）。
- **venv 自动搭建**：venv 或 env 文件缺失时只警告，不代为执行 `setup_venv.sh` / 复制 `env.example`。

## 3. 技术设计

### 3.1 运行架构

```
python scripts/start_api.py --serve-ui --manage-sidecar [--sidecars ocr,pageindex]
        │
        ├─ argparse：--sidecars 按 D9 校验，非法即退出码 2（与是否传 --manage-sidecar 无关）
        ├─ load_settings() ──► 读取 agentic_search / tree_search / ingestion.ocr 的 enabled 与 base_url
        │
        ├─ 注册 SIGTERM → SystemExit 处理器（保存原处理器）
        ├─ try:
        │     for spec in REGISTRY（D3 顺序：sirchmunk → pageindex → ocr）:
        │         不在 --sidecars 中 → 直接忽略（不打印）
        │         选中但配置未启用 → stderr 打印跳过
        │         探活 base_url + status_path ── 有响应 → 复用（打印 base_url，不接管）
        │                                    └─ 无响应 → Popen(["bash", root / spec.script], cwd=root)
        │                                                 轮询探活至 startup_timeout_s
        │                                                 成功 → 立即追加到 managed
        │                                                 脚本退出 → 警告，跳过（D5）
        │                                                 超时 → stop_sidecar(proc)，警告，跳过
        │                                                 轮询中被中断 → stop_sidecar(proc) 后重抛（D7）
        │     uvicorn.run(app)
        │  finally:
        │     stop_managed(managed)   ← 逆序；单个失败不影响其余
        │     恢复原 SIGTERM 处理器
```

### 3.2 注册表与编排函数（`scripts/sidecar_manager.py`）

```python
@dataclass(frozen=True)
class SidecarSpec:
    name: str                      # "sirchmunk" | "pageindex" | "ocr"（--sidecars 取值）
    settings_path: tuple[str, ...] # ("agentic_search",) / ("tree_search",) / ("ingestion", "ocr")
    status_path: str               # "/api/v1/search/status" / "/api/v1/status"
    script: Path                   # 相对仓库根：Path("scripts/<name>/start_sidecar.sh")
    hint: str                      # 失败提示，如 "检查 .venv-ocr 与 .env-ocr（OCR_API_TOKEN）"
    startup_timeout_s: float = SIDECAR_STARTUP_TIMEOUT_S

SIRCHMUNK: SidecarSpec
REGISTRY: tuple[SidecarSpec, ...]  # 顺序即 D3 拉起顺序
SIDECAR_SCRIPT = _ROOT / SIRCHMUNK.script  # 保留模块级绝对路径常量（向后兼容）
```

- 配置对象沿 `settings_path` 逐级 `getattr` 取得，读 `enabled` 与 `base_url`。只读 `Settings`，不改配置模型。
- **脚本路径解析**：`script = spec.script if spec.script.is_absolute() else root / spec.script`；存在性检查与 `Popen` 使用同一个解析结果。单测可传 `root=tmp_path` 直接覆盖「脚本缺失」分支。默认 `root=_ROOT`，既有用例断言的命令 `["bash", <仓库根>/scripts/sirchmunk/start_sidecar.sh]` 不变。
- `sidecar_healthy(base_url, timeout=2.0, *, status_path="/api/v1/search/status")`：新增关键字参数，默认值保持 Sirchmunk 路径，既有调用与单测不变。
- `ensure_managed(spec, settings, *, root=_ROOT, probe=None, startup_timeout_s=None) -> Popen | None`：WS0 `ensure_sidecar` 的通用版。返回语义：未启用 / 复用 / 失败返回 `None`，拉起成功返回进程句柄。相对 WS0 的变化：
  - 默认探活（`probe is None`）绑定 `spec.status_path`：`lambda url: sidecar_healthy(url, status_path=spec.status_path)`（MS3.1 P1 修复：不直接赋 `sidecar_healthy`，避免 PageIndex / OCR 误探 `/api/v1/search/status` 404）；
  - 拉起子进程以独立进程组启动（`start_new_session=True` 或 `process_group=0`），`stop_sidecar` 优先通过 `os.killpg` 向进程组发 `SIGTERM` / `SIGKILL`（非组长或单测 fake 句柄回退 `proc.terminate()` / `proc.kill()`），防止 `start_sidecar.sh` 在 `exec` 之前（如 KE1 `preflight.sh` 或版本探测 python 子进程）遇 `SIGTERM` / 超时留下孤儿（MS3.1 P2）；
  - 超时分支改为调用 `stop_sidecar(proc)`（TERM → 等 10 s → KILL），不再裸调 `terminate()`；
  - 轮询循环捕获 `BaseException`（含 `KeyboardInterrupt` / `SystemExit`），先 `stop_sidecar(proc)` 再原样重抛；
  - 复用分支日志打印 `base_url`（含端口），超时提示附带「核对 `settings.yaml` 的 `base_url` 与 `.env-*` 端口是否一致」；
  - 日志前缀改为 `[sidecar:<name>]`。
- `ensure_sidecar(settings, ...)`：保留为 `ensure_managed(SIRCHMUNK, settings, ...)` 的薄包装，签名不变。
- `stop_sidecar(proc)`：语义不变（`None` 或已退出为无操作；MS3.1 补进程组信号发送与 fake 句柄回退）。
- `stop_managed(procs: Sequence[Popen | None]) -> None`：按**逆序**逐个调用模块属性 `stop_sidecar`（运行时经模块全局名查找，`monkeypatch.setattr(sidecar_manager, "stop_sidecar", ...)` 能拦截）；单个调用抛异常时打印警告并继续回收其余项；若循环中途收到 `BaseException`（二次 `SIGTERM` / `Ctrl-C`），先继续回收剩余项再原样重抛（MS3.1 P1）。
- 仅依赖 Python 标准库（`subprocess` / `time` / `urllib` / `dataclasses` / `pathlib` / `collections.abc`；MS3.1 进程组回收可引入 `os` / `signal`），不引入任何第三方或 sidecar 模块。

### 3.3 `start_api.py` 编排契约

- `--manage-sidecar`：布尔，默认 `False`（不变）。不传时完全不进入托管路径，不注册信号处理器（既有用例 `test_manage_sidecar_default_off_never_touches_sidecar` 的语义）。
- **选中与跳过**：未被 `--sidecars` 选中的 sidecar 直接忽略、不打印；选中但配置未启用的打印 `[api] --manage-sidecar：<settings 路径>.enabled=false，跳过 <name>` 到 stderr，不报错。Sirchmunk 的提示保留子串 `agentic_search.enabled=false`（既有用例断言）。
- **调用入口**：Sirchmunk 经 `sidecar_manager.ensure_sidecar(settings)` 调用（运行时从模块取属性，既有用例替换该属性断言顺序）；PageIndex / OCR 经 `sidecar_manager.ensure_managed(spec, settings)` 调用。
- **回收列表（D8）**：
  - Sirchmunk 被选中且已启用时，`ensure_sidecar` 的返回值无论是否为 `None` 都立即追加进 `managed`（WS0 兼容口径：失败或复用时 `stop_sidecar(None)` 为无操作）；
  - PageIndex / OCR 只有非 `None` 句柄才追加；
  - `finally` 中调用 `stop_managed(managed)`。
  - 由此既有用例的断言保持成立：拉起成功时顺序为 `["ensure", "uvicorn", "stop:True"]`；拉起失败时 `stops == [None]`；仓库默认配置下 PageIndex / OCR 未启用，不产生额外的 `ensure` / `stop` 调用。
- **中断安全（D7）**：
  - 传 `--manage-sidecar` 时，在进入拉起循环**之前**注册 `SIGTERM → SystemExit(0)` 处理器，并保存原处理器；
  - 拉起循环与 `uvicorn.run` 位于同一个 `try`，`finally` 先屏蔽重入 `SIGTERM`（`signal.signal(signal.SIGTERM, signal.SIG_IGN)`，`_raise_exit` 触发时亦同步屏蔽，防止回收期间二次 `SIGTERM` 中断 `stop_managed`），再在内层 `try ... finally` 中执行 `stop_managed(managed)` 并保证无论是否抛出 `BaseException` 都恢复原 `SIGTERM` 处理器（MS3.1 P1）；
  - 每个 sidecar 拉起成功后立即追加到 `managed`，因此第 2 / 3 个 sidecar 启动中途被中断时，第 1 个仍会被回收；正在轮询的子进程由 `ensure_managed` 自行回收（§3.2）。
- 若实现中发现必须修改既有断言，停下来在 §5.1 写明原因，经用户确认后再改。

### 3.4 `--sidecars` 解析（D9）

| 输入 | 结果 |
|------|------|
| 不传 | 注册表全部 |
| `ocr` | `{ocr}` |
| `"ocr, pageindex"` | `{pageindex, ocr}`（去空白；执行顺序按注册表：pageindex → ocr） |
| `ocr,sirchmunk` | 执行顺序 sirchmunk → ocr |
| `ocr,ocr` | `{ocr}`（去重） |
| `""` / `","` / `"ocr,"` / `",ocr"` | argparse 报错，退出码 2（空段） |
| `foo` / `OCR` | argparse 报错，退出码 2（未知名；大小写严格） |
| 合法值但未传 `--manage-sidecar` | stderr 提示「`--sidecars` 仅在 `--manage-sidecar` 时生效，已忽略」，正常启动 |
| 非法值且未传 `--manage-sidecar` | 解析期即报错，退出码 2（不会走到上一行的提示） |

实现为 argparse 的 `type=` 回调，返回 `frozenset[str]`；执行时按 `REGISTRY` 顺序过滤。

### 3.5 涉及文件清单

| 文件 | 改动 |
|------|------|
| `scripts/sidecar_manager.py` | 注册表、`ensure_managed`、`stop_managed`、`sidecar_healthy` 增加 `status_path`、`ensure_sidecar` 改为包装、超时与中断回收 |
| `scripts/start_api.py` | `--sidecars` 参数、多 sidecar 遍历、信号处理器前移与恢复、`try ... finally` 覆盖拉起循环、模块 docstring 更新 |
| `tests/unit/test_sidecar_manager.py` | 只新增用例，既有 6 例不改 |
| `tests/unit/test_start_api_sidecar.py` | 只新增用例，既有 5 例不改 |
| `docs/reference/USAGE_GUIDE.md`、`README.md`、`config/settings.yaml`（注释） | MS3 文档同步 |

## 4. 测试方案

全部离线确定性：零网络、零子进程、零真实 sidecar。`Popen`、探活函数与 `uvicorn.run` 一律注入 fake（沿用 `test_sidecar_manager.py` / `test_start_api_sidecar.py` 的 monkeypatch 方式）。

**既有测试语义（本规格不得破坏）**：`test_sidecar_manager.py` 6 例（401 视为存活、连接错误视为宕机、未启用不探活、复用不拉起、拉起并等健康且命令为仓库根下 Sirchmunk 脚本、脚本退出不致命）；`test_start_api_sidecar.py` 5 例（开关默认关、默认路径不碰 sidecar、agentic 关闭只提示、`ensure → uvicorn → stop` 顺序、失败不致命且 `stops == [None]`）；`test_start_api_entry.py` 全部用例。

### 4.1 MS1 单测（`tests/unit/test_sidecar_manager.py` 新增）

- 注册表：三个 `name` 唯一；顺序为 sirchmunk → pageindex → ocr；`script` 均为相对路径且 `_ROOT / script` 真实存在；`status_path` 与 §1.2 一致；`SIDECAR_SCRIPT == _ROOT / SIRCHMUNK.script`。
- `sidecar_healthy` 使用传入的 `status_path` 拼接 URL（fake `urlopen` 记录 URL）；不传时仍为 `/api/v1/search/status`；`HTTPError(500)` 同样视为存活（Sirchmunk 401→500 场景）。
- `ensure_managed` 对 OCR / PageIndex 各覆盖：未启用不探活不拉起；探活成功只复用（返回 `None`，日志含 `base_url`）；拉起后轮询到健康（返回句柄，命令为 `["bash", str(root / spec.script)]`、`cwd` 为 `root`）；脚本提前退出返回 `None` 且输出含该 sidecar 的 `hint`；`root=tmp_path` 下脚本缺失返回 `None` 且不调用 `Popen`。
- 超时：fake probe 恒为 `False`、超时设为极小值，断言调用了 `stop_sidecar(proc)`（fake proc 记录 `terminate` / `wait` / `kill`，覆盖 `wait` 超时后升级 `kill`）。
- 中断：fake probe 在第 2 次调用时抛 `KeyboardInterrupt`，断言当前 proc 被回收且异常原样重抛。
- `ingestion.ocr` 的嵌套配置路径被正确解析（`SimpleNamespace(ingestion=SimpleNamespace(ocr=...))`）。
- `stop_managed`：按逆序调用；中间一项抛异常时其余项仍被回收；`monkeypatch` 替换模块属性 `stop_sidecar` 能拦截。
- 红线：导入 `sidecar_manager` 前后 `sys.modules` 差集不含 `sirchmunk` / `pageindex` / `litellm` / `paddleocr` / `paddle` / `pypdfium2`（对齐 21 规格 OCR1 的差集断言写法，避免依赖执行顺序）。
- **MS3.1 补强**：
  - `ensure_managed` 默认 `probe=None` 路径（monkeypatch `urllib.request.urlopen`）：验证 `PAGEINDEX` 与 `OCR` 实际探活 URL 拼接各自 `spec.status_path`（`/api/v1/status`），而非回退到 `/api/v1/search/status`（P1）；
  - 进程组拉起与回收：断言 `Popen` 传入 `start_new_session=True`（或 `process_group=0`），`stop_sidecar` 对进程组长优先走 `os.killpg`、对非组长 / fake 句柄平滑回退 `terminate()` / `kill()`（P2）；
  - `stop_managed` 循环内遇到 `KeyboardInterrupt` / `SystemExit` 时仍继续回收剩余句柄并最终重抛该 `BaseException`（P1）；
  - `test_import_redline_no_sidecar_modules` 改为在干净独立子进程中导入检测（或 AST 检查），避免测试模块顶层已加载 `sidecar_manager.py` 导致 `sys.modules` 差集恒空、测试无法失败（P2）。

### 4.2 MS2 单测（`tests/unit/test_start_api_sidecar.py` 新增）

- `--sidecars` 解析：§3.4 表格逐行覆盖（含退出码 2 的五种非法输入、去空白、去重、执行顺序按注册表、未传 `--manage-sidecar` 时合法值只提示）。
- 三者都启用：拉起顺序 sirchmunk → pageindex → ocr，全部在 `uvicorn` 之前；回收顺序 ocr → pageindex → sirchmunk，全部在 `uvicorn` 之后。
- 只启用 OCR（`agentic_search.enabled=false`）：Sirchmunk 打印跳过提示，OCR 仍被托管。这一条直接对应「现状 `agentic_search.enabled=false` 时整个托管路径提前返回」的缺陷。
- `--sidecars ocr`：只托管 OCR，Sirchmunk 即使已启用也不探活、不打印。
- 中间一个失败（PageIndex 返回 `None`）：其余照常拉起，`stop_sidecar` 只收到 Sirchmunk 的返回值与 OCR 句柄，API 照常启动。
- 复用外部实例：被复用的 PageIndex / OCR 不触发 `stop_sidecar`；被复用的 Sirchmunk 只收到 `stop_sidecar(None)`。
- **启动中途中断**：Sirchmunk 拉起成功后，fake `ensure_managed`（PageIndex）抛 `KeyboardInterrupt`；断言 `uvicorn.run` 未调用、Sirchmunk 句柄被回收、异常向外传播。另一条用 `SystemExit`（模拟 `SIGTERM` 处理器触发）同样断言回收。
- 信号处理器：`main()` 返回后 `signal.getsignal(SIGTERM)` 恢复为调用前的值；不传 `--manage-sidecar` 时从未修改。
- 既有 5 例零断言改动全绿（§3.3 D8 口径）。
- **MS3.1 补强**：
  - 回收期重入与恢复：进入 `stop_managed` 时 `SIGTERM` 已被屏蔽为 `SIG_IGN`；当 `stop_managed` 抛出 `BaseException`（如 `KeyboardInterrupt` / `SystemExit`）时，内层 `finally` 仍把 `SIGTERM` 处理器恢复为 `prev_sigterm`（P1）；
  - 信号单测有效性：`test_sigterm_handler_restored_after_main` 在 `ensure_sidecar` / `uvicorn.run` 回调内断言自定义 `SIGTERM` 处理器在运行期间已生效、退出后已恢复；`test_sigterm_handler_never_touched_without_flag` 监控 `signal.signal` 断言未传 `--manage-sidecar` 时从未调用（P2）。

### 4.3 MS4 门控真实冒烟（手动执行，不进 `pytest tests`）

前置：

- 三个 venv 与 env 文件已按 USAGE_GUIDE 第 4、12.1、14.1 节搭好；`config/settings.yaml` 临时启用 `agentic_search` / `tree_search` / `ingestion.ocr`。
- 在启动 `start_api.py` 的 shell 中先 `export SIRCHMUNK_API_TOKEN=... PAGEINDEX_API_TOKEN=... OCR_API_TOKEN=...`。`load_settings()` 在 `tree_search` / `ingestion.ocr` 启用时强校验 token 可解析（`src/core/settings.py` 的 `_build_ingestion_ocr` / `_build_tree_search`），而 `.env-*` 只被各自的 `start_sidecar.sh` 读取，`start_api.py` 不会加载它们。
- 核对三处 `base_url` 与 `.env-*` 的 `*_PORT` 一致（§7 R7）。

场景：

1. 三者均未运行：`python scripts/start_api.py --force --manage-sidecar` 后，三个端口的 `/status` 在超时内有响应；API 正常服务。
2. `Ctrl-C` 与 `kill -TERM <api pid>` 各一次：退出后 `lsof -iTCP:8584,8585,8586 -sTCP:LISTEN` 为空，`ps` 无残留 sidecar 进程。
3. 预先手动启动 PageIndex，再用托管启动：PageIndex 日志显示「复用」及其 `base_url`；API 退出后 PageIndex 仍在运行（未被接管）。
4. 临时移走 `.env-ocr`（shell 中保留 `OCR_API_TOKEN`，让 `load_settings()` 通过，才能走到脚本因缺 env 文件退出的路径）：OCR 警告并跳过，另两个与 API 正常；恢复文件。
5. `--sidecars ocr`：只有 8586 被拉起。
6. 启动中途中断：Sirchmunk 就绪后、OCR 或 PageIndex 仍在启动时按 `Ctrl-C`；退出后三个端口无监听、无残留进程。

结果（耗时、端口、进程检查输出）记入 §5.1。三个 sidecar 自身的功能冒烟已由各自冻结规格的门控测试覆盖（`RAG_AGENTIC_INTEGRATION` / `RAG_PAGEINDEX_INTEGRATION` / OCR 门控），本规格不重复。

### 4.4 回归门

- `NO_PROXY='*' pytest tests -q --disable-socket --allow-unix-socket --allow-hosts=127.0.0.1,localhost,::1` 全绿（与 CI 同源）。
- `python scripts/check_redlines.py` 0 违规。
- 文档改动后 `pytest tests/unit/test_docs_links.py tests/unit/test_spec_structure.py -q` 全绿。

## 5. 任务排期与进度跟踪

| 编号 | 任务 | 验收标准 | 状态 |
|------|------|----------|------|
| MS0 | 前置决策 D1–D9 确认 | §1.3「终裁」列全部回填；如有推翻建议值，同步修订 §2 / §3 / §4 | [x] 完成（2026-11-30）D1–D9 全部按建议值确认 |
| MS1 | `sidecar_manager.py` 注册表与通用编排（§3.2） | §4.1 新增用例全绿；`test_sidecar_manager.py` 既有 6 例零断言改动；`check_redlines.py` 0 违规 | [x] 完成（2026-11-30）新增 18 例全绿、既有 6 例零改动；红线 0 违规 |
| MS2 | `start_api.py` 多 sidecar 托管 + `--sidecars` + 中断安全（§3.3 / §3.4） | §4.2 新增用例全绿；`test_start_api_sidecar.py` 既有 5 例与 `test_start_api_entry.py` 零断言改动；CI 等价禁网全量 pytest 全绿 | [x] 完成（2026-11-30）新增 11 例全绿、既有 5 例 + entry 9 例零改动；CI 等价禁网全量 3471 passed / 33 skipped / 1 xfailed |
| MS3 | 文档同步（§8 回写清单） | USAGE_GUIDE / README / `settings.yaml` 注释与实现一致；`test_docs_links.py` 全绿 | [x] 完成（2026-11-30）USAGE_GUIDE 2.1 / 5 / 10.1 / 12.1 / 14.1 / 14.3、README 启动说明与导航表、settings.yaml 三处注释已同步；`test_docs_links.py` + `test_spec_structure.py` 全绿 |
| MS3.1 | 评审 P1 / P2 缺陷修复（§3.2 / §3.3 / §4.1 / §4.2） | 5 项 P1/P2（① `ensure_managed` 默认探活透传 `spec.status_path`；② 回收期屏蔽重入 `SIGTERM` + `stop_managed` 防 `BaseException` 中断 + 内层 `finally` 恢复处理器；③ 独立进程组拉起与 `os.killpg` 回收防 `exec` 前孤儿；④ 红线导入单测独立子进程/AST 可失败化；⑤ `SIGTERM` 单测运行期生效与未调用断言）全部修复并补齐单测；既有单测零断言弱化；`check_redlines.py` 0 违规；CI 等价禁网全量 pytest 全绿 | [x] 完成（2026-11-30）5 项全部修复并补单测（新增 8 例 + 改造 3 例）；既有用例零断言弱化；红线 0 违规；CI 等价禁网全量 3482 passed / 33 skipped / 1 xfailed |
| MS4 | 门控真实冒烟（§4.3） | 6 个场景全部通过并记录于 §5.1；正常退出与启动中途中断后三个端口均无监听、无残留进程 | [x] 完成（2026-11-30）6 场景全过 + 附带实证 uvicorn 绑定失败也完整回收；各场景数据见 §5.1 |

> 状态回填约定：完成一项回填「[x] 完成（日期）+ 实测数据」，实现偏差记入 §5.1。

### 5.1 进度备注

- v0.1（2026-11-30）：立项。现状核查结论见 §0 / §1.2。立项时已同步 [ocr-followups_backlog.md](../backlog/ocr-followups_backlog.md) #3 与 [backlog/README.md](../backlog/README.md) 的移交指针。
- v0.2（2026-11-30）：按规格评审修订，补 D7–D9，详见 §9。
- v0.2 补记（2026-11-30）：[team-multiuser-readiness_backlog.md](../backlog/team-multiuser-readiness_backlog.md)（PR #52 合入）T1「sidecar 托管对齐」与本规格为同一事项，按拆分移交承接，起源已补；规格内容不变。
- MS0（2026-11-30）：用户确认 D1–D9 全部按建议值（§1.3 终裁列已回填），未修订 §2 / §3 / §4。
- MS1 / MS2（2026-11-30）：完成。实现偏差两处，均在 §3 框架内：① `sidecar_manager.py` 不使用 `from __future__ import annotations`（既有单测经 importlib 按路径加载本模块且未注册 sys.modules，字符串化注解会让 `@dataclass` 类型解析崩溃；模块无前向引用，改用运行期类型注解）；② `_manage_sidecars` 改为接收调用方持有的 `managed` 列表就地追加（原实现「返回后赋值」在拉起中途抛异常时丢失已拉起句柄，D7 中断用例暴露，按 §3.3「拉起成功后立即追加」口径修正）。实测：新增 29 例（`test_sidecar_manager.py` 18 例 + `test_start_api_sidecar.py` 11 例）全绿；既有 `test_sidecar_manager.py` 6 例、`test_start_api_sidecar.py` 5 例、`test_start_api_entry.py` 9 例零断言改动全绿；`check_redlines.py` 0 违规；CI 等价禁网全量 pytest 3471 passed / 33 skipped / 1 xfailed（xfail 为已知 QA N-05）。Fix-Rounds: 3。
- MS3（2026-11-30）：完成。USAGE_GUIDE 第 2.1（`start_api.py` / `sidecar_manager.py` 目录注释）、第 5 节（托管全部已启用 sidecar + `--sidecars` + D7 中断回收 + D2 存活探测口径 + R7 端口一致性）、10.1 注意项、12.1 第 4 步（补托管启动选项）、14.1（补托管启动选项 + R1 预热提示与 `--force` 补跑）、14.3 隐私边界措辞；README 启动说明（覆盖三个 sidecar）与「开发文档」导航表 MS 状态；`config/settings.yaml` `agentic_search` / `tree_search` / `ingestion.ocr` 三处注释补托管选项。`test_docs_links.py` 2 例、`test_spec_structure.py` 全绿。
- MS3.1 规划（2026-11-30）：对 `36da72fa` 代码评审识别出 2 项 P1 与 3 项 P2 缺陷，已按用户要求合入本规格作为任务 `MS3.1`（排在 MS4 门控真实冒烟之前），详见 §3.2 / §3.3 / §4.1 / §4.2 / §5。
- MS3.1（2026-11-30）：完成。① 默认探活经 lambda 绑定 `spec.status_path`；② `_raise_exit` 触发时同步置 `SIG_IGN`、`finally` 先屏蔽重入再在内层 `try/finally` 中回收并恢复原处理器，`stop_managed` 捕获 `BaseException` 记录首个中断、继续回收剩余项后原样重抛；③ 拉起加 `start_new_session=True`，新增 `_signal_proc`：`os.getpgid` 成功且 pgid == pid（自建组长）时 `os.killpg` 整组发信，fake 句柄 / 非组长 / 查询失败回退 `terminate()` / `kill()`；④ 红线单测改为干净子进程导入断言（旧写法差集恒空、永不失败）；⑤ 两个 `SIGTERM` 单测补运行期生效断言与 `signal.signal` 监控断言，并新增回收期屏蔽 / 恢复 / 重抛用例。测试：新增 8 例（默认探活×2、进程组拉起×2、killpg 组长×1、非组长回退×1、PID 消失回退×1、`stop_managed` BaseException×2 参数化、回收期屏蔽×2 参数化——计数按断言组为 8）、改造 3 例（红线子进程化、两个 SIGTERM 有效性），三文件共 60 例全绿；既有用例零断言弱化（仅我方新增用例自我修正：超时/进程组用例补 `os.getpgid` mock 防 fake pid 命中真实进程组、回收期用例删除误复制的 `run_calls == []` 断言）；`check_redlines.py` 0 违规；CI 等价禁网全量 pytest 3482 passed / 33 skipped / 1 xfailed。Fix-Rounds: 1。
- MS4（2026-11-30）：门控真实冒烟 6/6 通过（本机，`settings.yaml` 临时启用三 sidecar、token 经 shell 导出、冒烟后已恢复备份并确认无残留）：① 一条命令拉起三者 + API——全端口 4 s 内就绪（8584 无 token 500 包装 401、8585/8586 401 均按存活放行，OCR 带 token `/api/v1/status` 返回 `ready: true`，预热在本机缓存下秒级完成，未观察到 26 s 量级窗口）；② `kill -TERM <api>` 后 uvicorn 优雅关闭、三 sidecar 逆序回收，四端口 4 s 内全部释放、无残留进程；③ 预先手动启动 PageIndex 再托管启动——日志打印 `[sidecar:pageindex] sidecar 已在运行（http://127.0.0.1:8585），直接复用`，API 退出后 8585 仍被手动实例监听（未被接管未回收）；④ 移走 `.env-ocr`（shell 保留 `OCR_API_TOKEN`）——OCR 脚本秒退 `exit=1`，警告 `检查 .venv-ocr 与 .env-ocr（OCR_API_TOKEN）` 后跳过，另两个 sidecar 与 API 正常，退出时仅回收另两个；⑤ `--sidecars ocr`——仅 8586 拉起，已启用的 Sirchmunk / PageIndex 零日志零探活；⑥ 启动中途中断两发——3.5 s SIGINT 落在 API 刚绑定 uvicorn 时（三 sidecar 逆序回收）、1.5 s SIGINT 落在 OCR `ensure_managed` 轮询 `time.sleep(1)` 时（KeyboardInterrupt 栈迹证实，正在轮询的 OCR 子进程先由 ensure_managed 回收、再由 finally 逆序回收 pageindex/sirchmunk），两次退出后四端口全释放、无残留，退出码 130。附带实证：首次运行时 8600 被遗留旧 API 实例占用，uvicorn 绑定失败退出同样触发 finally 完整回收三 sidecar（D7 对「主服务自身启动失败」同样成立）。R5 未复现：OCR sidecar 收 TERM 干净退出，无 SIGSEGV 输出。

## 6. 验收清单

- [x] 仓库默认配置（仅 `agentic_search.enabled=true`）下，`--manage-sidecar` 只托管 Sirchmunk，探活 / 复用 / 降级 / 回收语义与 WS0 一致；未启用的 PageIndex / OCR 只在 stderr 打印跳过提示。（既有 5 例 + MS1/MS2 新增单测）
- [x] `agentic_search.enabled=false` 而 OCR 或 PageIndex 启用时，`--manage-sidecar` 仍托管后者。（单测 test_ocr_only_enabled_manages_ocr_while_agentic_disabled）
- [x] 三者都启用时一条命令拉起，`SIGTERM` / `Ctrl-C` 后无残留进程、无端口占用（MS4 实测）。
- [x] 启动中途被中断时，已拉起与正在拉起的 sidecar 都被回收（单测 + MS4 实测两发 SIGINT）。
- [x] 外部已运行的实例只复用、不回收。（MS4 场景 3 实测）
- [x] 任一 sidecar 启动失败不阻断其余 sidecar 与 API。（MS4 场景 4 实测 + 单测）
- [x] `--sidecars` 的非法输入在解析期以退出码 2 拒绝（§3.4）。（单测逐行覆盖）
- [x] 既有 `test_sidecar_manager.py`（6 例）、`test_start_api_sidecar.py`（5 例）、`test_start_api_entry.py`（9 例）零断言改动全绿。
- [x] `check_redlines.py` 0 违规；CI 等价禁网全量 pytest 全绿（3482 passed / 33 skipped / 1 xfailed）。
- [x] 文档回写完成（§8）。

## 7. 风险与开放问题

| # | 风险 | 影响 | 处理 |
|---|------|------|------|
| R1 | 每次启动 OCR sidecar 都有预热窗口（`import paddleocr` 实测约 26 s，另加模型加载；首次启用还要下载权重，OCR0 对 `PP-OCRv6_medium_det` 实测首次初始化 83.2 s，交付默认 `PP-OCRv5_mobile` 未单列）。窗口内上传的扫描件会命中 `503 warming_up` 并降级 | 默认 `on_error: fallback` 下这些文档仍可能 `mark_success`，历史表记 `parser_version = PdfLoader+ocr_fallback`；不会落 `failed_stage`，`--retry-failed` 不会重跑，普通重新摄取也会因 SHA256 未变被跳过 | D2 接受。USAGE_GUIDE 14 章注明「托管启动后等 `/status` 返回 `ready: true` 再上传扫描件」；降级文件按 21 规格 D9 与 USAGE_GUIDE 14.2 用 `python scripts/ingest.py --path <file> --force` 补跑。只有 `on_error: fail`（落 `failed_stage="load"`）或纯空文本在 embed 阶段失败时才用 `--retry-failed` |
| R2 | 端口被无关 HTTP 服务占用时，探活误判为外部实例并走复用分支 | 对应功能调用失败 | 维持 WS0 口径（§2.2）；复用日志打印 `base_url`（含端口），便于排查 |
| R3 | 三个 sidecar 的输出混在同一终端 | 排障时难以区分 | 各脚本启动横幅可区分来源；日志落盘另立提案（D6） |
| R4 | 串行拉起时 Sirchmunk 启动慢会推迟另两个 sidecar | API 启动变慢，最坏为三个超时之和（180 s） | 只在 sidecar 不可用时才会走到超时；该窗口内的中断已按 D7 回收。如实测不可接受，再评估并发拉起 |
| R5 | OCR sidecar 被 `SIGTERM` 时 paddle 偶发 `SIGSEGV`（ocr-followups 已知局限 #3） | 退出时终端出现崩溃输出，不影响回收结果 | `stop_sidecar` 只关心进程是否退出；MS4 记录现象，不做规避 |
| R6 | 用户依赖「`--manage-sidecar` 只管 Sirchmunk」的旧行为 | 启用了 OCR / PageIndex 的用户会多拉起进程 | 这正是本规格目标；`--sidecars sirchmunk` 可恢复旧行为，USAGE_GUIDE 写明 |
| R7 | `settings.yaml` 的 `base_url` 与 `.env-*` 的 `*_HOST` / `*_PORT` 不一致（启动脚本只读 `.env-*`） | 管理器拉起 sidecar 后轮询错误端口直到超时，再回收刚拉起的进程；功能不可用 | 超时提示附带「核对 `base_url` 与 `.env-*` 端口」；USAGE_GUIDE 第 5 / 12.1 / 14.1 节注明两侧须一致；不做自动校验（§2.2） |

## 8. 实现合入后的回写清单

- `docs/reference/USAGE_GUIDE.md`：第 2.1 节目录说明（`sidecar_manager.py` 一行）、第 5 节 Web UI 路径（含 `--sidecars` 与 R7 端口一致性）、10.1 注意项、12.1（PageIndex 启动步骤补「或用 `--manage-sidecar`」）、14.1（OCR 同上 + R1 预热提示与 `--force` 补跑）、14.3 隐私边界（「仅显式开启并手动启动 sidecar 时生效」改为「仅显式开启，并手动启动或经 `--manage-sidecar` 托管启动 sidecar 时生效」）。
- `README.md`：启动说明中「`--manage-sidecar` 由启动器自动托管」改为覆盖三个 sidecar；「开发文档」导航表本规格状态。
- `config/settings.yaml`：`agentic_search` / `tree_search` / `ingestion.ocr` 三处「true 需先启动 sidecar」注释补「或 `start_api.py --manage-sidecar` 托管」。
- `docs/backlog/ocr-followups_backlog.md` #3 与 `docs/backlog/README.md`：移交指针**立项时已同步**；冻结时改指冻结文件。
- `docs/MOC.md`：specs/ 分区与文档谱系行的状态更新；冻结时按编号纪律移入 frozen/。
- AGENTS.md 只在冻结时新增「必读」条目（docs-governance §3 第 5 条），开发期间不改。

## 9. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| v0.1 | 2026-11-30 | 立项：现状核查（只托管 Sirchmunk）、三个 sidecar 的启动与探活差异盘点、D1–D6 建议值、MS0–MS4 任务表 |
| v0.2 | 2026-11-30 | 规格评审修订。设计：① 新增 D7 启动中途中断的回收（信号处理器前移并在 `finally` 恢复、拉起循环进 `try`、轮询中断回收当前子进程、超时改调 `stop_sidecar`），§1.2 补现状漏洞盘点，§4.2 / §4.3 补中断用例与冒烟场景 6；② 新增 D8 回收列表口径，消除「既有 `stops == [None]` 零改动」与「复用不进回收」的冲突；③ `stop_managed(procs)` 在 §3.2 补签名与语义，§4.1 补单测；④ 新增 D9 与 §3.4 `--sidecars` 解析表（空段、去空白、去重、大小写、顺序、解析期校验），§3.1 改为未选中项静默忽略；⑤ `SidecarSpec.script` 明确为相对仓库根并按 `root` 解析，保留 `SIDECAR_SCRIPT` 绝对常量。事实勘误：⑥ R1 补跑方式改为 `ingest.py --path <file> --force`，预热窗口改为每次启动都有、83.2 s 注明为 v6 medium 数据；⑦ §0 / §4.1 红线模块集合补 `litellm` / `pypdfium2`；⑧ §1.2 注明 Sirchmunk 无 token 返回 500；⑨ R2 处理改为复用日志打印 `base_url`。完善：⑩ §4.3 前置补 token 导出与场景 4 注意事项；⑪ 新增 R7 端口错配；⑫ §8 补 USAGE_GUIDE 14.3、标注移交指针已同步，§6 第 1 条措辞修正 |
| v0.3 | 2026-11-30 | 代码评审（commit `36da72fa`）增补 `MS3.1` 任务：录入 2 项 P1（`ensure_managed` 默认探活透传 `spec.status_path`；回收期屏蔽重入 `SIGTERM`、`stop_managed` 防 `BaseException` 中断及内层 `finally` 恢复处理器）与 3 项 P2（独立进程组拉起与 `os.killpg` 回收防 `exec` 前孤儿；红线导入单测独立子进程/AST 改造；`SIGTERM` 单测补运行期与未调用断言），同步更新 §2.1 / §3.2 / §3.3 / §4.1 / §4.2 / §5 |
