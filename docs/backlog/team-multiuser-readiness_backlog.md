# 团队化多用户共用改造提案（team-multiuser-readiness）

> 起源：会话调研（2026-11-30，用户提问「项目完善为 5-10 人团队可用的项目还需要做哪些功能」，5 路 subagent 并行探索认证授权 / 部署运维 / 数据隔离 / 配置与可观测 / 功能全景）；依据 [MICROSERVICES_ANALYSIS](../analysis/MICROSERVICES_ANALYSIS.md)（MCP HTTP 化 / 向量库独立化的演进排序）、[STORAGE_SCALING_ANALYSIS](../analysis/STORAGE_SCALING_ANALYSIS.md)（存储改造触发条件）、[FUTURE_OPTIMIZATION_ROADMAP](../reference/FUTURE_OPTIMIZATION_ROADMAP.md) §6.4（「多用户场景再引入 Collection 或 Namespace 级权限」预留）。
>
> **状态：草案（机器起草 2026-11-30，待人工裁决）**。三问为初答；立项与否、分期取舍与系列前缀（建议 TU，已占用前缀见 [MOC 文档谱系](../MOC.md#文档谱系)）由用户裁决；推进按 [README 约定](README.md)（默认单文件晋升为规格）。
>
> 移交记录：T1「sidecar 托管对齐」于 2026-11-30 拆分移交 [22_MULTI_SIDECAR_MANAGEMENT_SPEC_frozen.md](../frozen/22_MULTI_SIDECAR_MANAGEMENT_SPEC_frozen.md)（MS 系列，已冻结），§3 该行只保留移交指针。
>
> 关联：[18_AGENTIC_COLLECTION_ISOLATION_SPEC_frozen](../frozen/18_AGENTIC_COLLECTION_ISOLATION_SPEC_frozen.md) §2.2 / §9（collection 定界**不是安全边界**的明示出处）、[14_AGENTIC_UPLOAD_ROOTS_SPEC_frozen](../frozen/14_AGENTIC_UPLOAD_ROOTS_SPEC_frozen.md)（PathGuard 契约）、[19_PAGEINDEX_TREE_RETRIEVAL_SPEC_frozen](../frozen/19_PAGEINDEX_TREE_RETRIEVAL_SPEC_frozen.md)（sidecar 架构先例）、[pageindex-followups_backlog](pageindex-followups_backlog.md)（401→500 错误语义缺陷）、[MCP_PROTOCOL_LAYER_ANALYSIS](../analysis/MCP_PROTOCOL_LAYER_ANALYSIS.md)（协议层切换触发条件）。

---

## 1. 已观察到的现状（探索证据）

当前系统是**单用户、单实例、本机部署**架构，功能面完整（5 种检索模式 + OCR + MCP + Web UI + 评估 + 3012 全绿测试），但以下事实使 5-10 人共用不成立：

### 1.1 身份与鉴权：全局一把钥匙

- 全代码库搜 `user_id` / `tenant` 零命中；鉴权为单一共享 `RAG_API_TOKEN`（`src/api/deps.py:202-216` `require_auth` 二值门），泄漏即全员失守且无法撤销个别人。
- 未配置 token 时强制 loopback 绑定（`src/api/security.py:56-69`），fail-fast 设计良好——但只为单用户服务。
- 前端 token 存 localStorage、手工粘贴（`frontend/lib/api.ts:8`），无登录页、无过期/登出。
- MCP server 仅 stdio 本地信任模型（`src/mcp_server/server.py`），不适用于远程多客户端。

### 1.2 数据隔离：所有状态全局共享

- Chat 会话两表无 owner 字段（`src/core/chat/session_store.py`），任何知道 `session_id` 的人可读/删他人会话（`src/api/routes/chat.py`）。
- collection 只是检索定界标签，任何持 token 者可读写任意 collection；AC 规格 §2.2 / §9 明示**定界不是安全边界**（sidecar `file_read` 可越界、答案文本不经路径过滤）。
- tasks_db / 摄取历史 / 图片库均全局共享，无 per-user 配额与审计日志（仅全局 `max_upload_mb`）。

### 1.3 部署与并发：手工裸跑单实例

- 无 Dockerfile / compose / k8s；部署 = 主 venv + 3 个 sidecar venv（`.venv-ocr`、pageindex、sirchmunk）+ Node 22 构建前端。
- `scripts/start_api.py:107-110` uvicorn 单 worker；仅 sirchmunk 支持 `--manage-sidecar` 托管，OCR（:8586）/ PageIndex sidecar 需手动各自启动。
- 存储单实例假设强：BM25 全量 JSON 整索引重写 + 启动加载进内存（`bm25_indexer.py:382-393`）；4 个 SQLite 单连接 + 进程内锁（`session_store.py:97` docstring 明说单连接设计）；Chroma 内嵌于 `data/db/chroma/`（MICROSERVICES_ANALYSIS 已指出 MCP Server 与 Dashboard 双进程并发访问的锁冲突）。
- CI 明确不做 CD（`.github/workflows/ci.yml` 首行注释）。

### 1.4 运维与公平性：无防护无账本

- LLM 层零重试、零限流、零并发控制（全 src/ 搜不到 Semaphore）；usage 只散落在 trace JSONL，无累计账本——多人共用一个 key 会被单用户打爆。
- 无 `/metrics` 端点、无 Prometheus/OTel、零告警零错误上报；trace 只能看本地文件。
- 配置单一 `config/settings.yaml`，无 dev/prod profile；密钥仅 `${VAR}` 插值，无 secret 管理与轮换。
- `data/` 目录即全部状态，无备份脚本。

## 2. 决策三问（初答）

1. **解决了哪个已经观察到的问题？**——是：以上 1.1–1.4 均为本次调研实证的架构事实，不是猜测；且文档早已预告（ROADMAP §6.4 权限预留、MICROSERVICES_ANALYSIS 演进排序、MCP_PROTOCOL_LAYER_ANALYSIS 切换触发条件之一即「多客户端共享」），团队化需求是这些触发条件的直接命中。
2. **是否有更简单、改动更小的方案？**——有，且本提案按此设计分期：最小可用集不做 SSO/LDAP、不做多租户、不动存储引擎（PER-USER TOKEN + owner 字段 + 容器编排即可支撑 5-10 人），存储改造严格按 [STORAGE_SCALING_ANALYSIS](../analysis/STORAGE_SCALING_ANALYSIS.md) 触发条件后置；现有可插拔架构（`src/libs/` 工厂 + 配置驱动）使向量库/DB 切换零业务代码改动，进一步压低 T3 成本。
3. **如何通过测试、指标或用户流程确认它确实有效？**——测试：per-user 隔离用例（用户 A 不可读/删 B 的会话与 collection）、越权 403 矩阵、容器冒烟；指标：`/metrics` 上线、LLM 用量按用户可查；用户流程：两名用户同时登录互不可见对方会话、审计日志可回答「谁在何时删除了什么」。

## 3. 分期范围（建议）

### T1 — 团队共用最小集（先行）

| 项 | 内容 | 证据锚点 |
|----|------|----------|
| 容器化 | Dockerfile + docker-compose（主服务 + sirchmunk/OCR/PageIndex sidecar + 数据卷） | 部署现状 §1.3 |
| per-user 鉴权 | 用户表 + per-user API token（可撤销/过期），替换共享 token；前端登录页；保留 loopback fail-fast 语义 | §1.1 |
| 会话归属 | `chat_sessions` / `chat_messages` 加 owner 字段 + 列表/读取/删除按用户过滤 | §1.2 |
| sidecar 托管对齐 | **已移交** [22_MULTI_SIDECAR_MANAGEMENT_SPEC_frozen.md](../frozen/22_MULTI_SIDECAR_MANAGEMENT_SPEC_frozen.md)（MS 系列，已冻结） | §1.3 |

### T2 — 公平性与可观测

| 项 | 内容 | 证据锚点 |
|----|------|----------|
| collection ACL | collection 属主/成员授权（组共享库 + 个人私有库）；**须同步收口 AC §8/§9 遗留**（sidecar 越界读取、答案文本过滤），否则 ACL 是纸面边界 | §1.2 |
| LLM 用量与限流 | per-user token 用量账本 + 全局限流/排队；Dashboard 成本面板 | §1.4 |
| 指标与审计 | `/metrics` 端点；结构化操作审计（谁上传/删除/查询了什么） | §1.4 |
| 配置分层 | dev/prod profile；sirchmunk 401→500 错误语义修复（[pageindex-followups_backlog](pageindex-followups_backlog.md) 上游 issue 草稿） | §1.4 |

### T3 — 规模化（按触发条件后置）

| 项 | 触发条件 | 出处 |
|----|----------|------|
| MCP stdio → streamable-http | 多客户端远程共享（T1 完成后即命中，最优先） | [MICROSERVICES_ANALYSIS](../analysis/MICROSERVICES_ANALYSIS.md) ①、[MCP_PROTOCOL_LAYER_ANALYSIS](../analysis/MCP_PROTOCOL_LAYER_ANALYSIS.md) 触发条件 |
| Chroma client/server 分离 | 多 worker / 双进程并发访问 | MICROSERVICES_ANALYSIS ③ |
| SQLite → WAL/Postgres、BM25 索引服务化 | 多写入者共写那天再引入 | [STORAGE_SCALING_ANALYSIS](../analysis/STORAGE_SCALING_ANALYSIS.md) 结论 |

## 4. 边界与不做

- **不做多租户 SaaS / 组织级权限树**：目标是 5-10 人团队，两级（admin/member）+ collection ACL 足够。
- **首期不做 SSO / OAuth / LDAP**：per-user token 先行，SSO 在团队规模或公司要求变化时另立提案。
- **不做存储引擎替换的前置实现**：严格按 STORAGE_SCALING_ANALYSIS 触发条件，T3 未触发前不动。
- **不做配置热更新**：配置只读于启动的现有语义保持，变更走重启（变更审计属 T2 可选）。
- **不改 PathGuard / allowed_roots 契约**（[14_AGENTIC_UPLOAD_ROOTS_SPEC_frozen](../frozen/14_AGENTIC_UPLOAD_ROOTS_SPEC_frozen.md)）与 sidecar 进程隔离红线；T2 ACL 收口 AC 遗留时只增不改既有冻结契约。
- SX5.3 SSE 线程泄漏（上游规避中）多用户并发会放大：T1 不开启 deep 流式门控（`api.deep_progress_stream` 默认 false 维持），复验事项记 [sirchmunk-extension-followups_backlog](sirchmunk-extension-followups_backlog.md)。

## 5. 流转记录

- 2026-11-30：机器起草（5 路 subagent 并行探索代码库汇总；证据 = §1 各文件行号锚点 + docs/analysis 三份既有分析的预留结论）。
