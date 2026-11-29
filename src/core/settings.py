"""配置加载与校验（阶段 A3）。

集中放置 ``Settings`` 数据结构与加载/校验逻辑：
- ``load_settings(path) -> Settings``：读取 YAML -> 解析为 Settings -> 校验必填字段。
- ``validate_settings(settings) -> None``：把"必填字段检查"集中化，错误信息包含字段路径。
- ``Settings`` 仅做结构与最小校验，不在这里做任何网络/IO 的"业务初始化"。

设计原则：
- fail-fast：缺失关键字段时立即抛出可读错误（明确指出缺的是哪个字段路径）。
- 配置驱动：后续 Libs/Core 各工厂读取 ``Settings`` 决定具体实现。
- 环境变量引用：形如 ``"${ENV_VAR}"`` 的值在加载时解析为对应环境变量值（缺失时保留原值并记录）。
"""

from __future__ import annotations

import os
import re
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from core.project_root import resolve_data_path, resolve_project_root

__all__ = [
    "ConfigError",
    "LLMConfig",
    "EmbeddingConfig",
    "VisionLLMConfig",
    "VectorStoreConfig",
    "SplitterConfig",
    "RetrievalConfig",
    "RerankConfig",
    "EvaluationConfig",
    "ObservabilityConfig",
    "ChunkRefinerConfig",
    "MetadataEnricherConfig",
    "ImageCaptionerConfig",
    "IngestionConfig",
    "IngestionRetryConfig",
    "IngestionVersionPolicyConfig",
    "IngestionSourceFiltersConfig",
    "ModeRouterSettings",
    "TreeSearchConfig",
    "resolve_ingestion_versions",
    "Settings",
    "load_settings",
    "validate_settings",
]

# 形如 ${VAR_NAME} 的环境变量引用。
_ENV_REF_PATTERN = re.compile(r"^\$\{(?P<name>[A-Z_][A-Z0-9_]*)\}$")


class ConfigError(ValueError):
    """配置错误，``message`` 中包含出错字段的路径（例如 ``embedding.provider``）。"""


# ---------------------------------------------------------------------------
# 嵌套配置数据类
# ---------------------------------------------------------------------------


@dataclass
class LLMConfig:
    provider: str
    model: str
    # provider-specific 可选字段（阶段 B 各 provider 实现会按 provider 读取）
    azure_endpoint: str | None = None
    api_key: str | None = None
    base_url: str | None = None
    deployment_name: str | None = None
    temperature: float = 0.0
    max_tokens: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class EmbeddingConfig:
    provider: str
    model: str
    api_key: str | None = None
    base_url: str | None = None
    azure_endpoint: str | None = None
    api_version: str | None = None
    dimensions: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class VisionLLMConfig:
    provider: str
    model: str
    base_url: str | None = None  # G14：OpenAI 兼容端点（智谱/DashScope 兼容模式等）
    azure_endpoint: str | None = None
    api_key: str | None = None
    api_version: str | None = None
    deployment_name: str | None = None
    max_image_size: int = 2048
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class VectorStoreConfig:
    backend: str
    persist_path: str = "./data/db/chroma"
    collection: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class SplitterConfig:
    """文档切分配置（阶段 B3 引入）。

    默认 provider=recursive（对应 B7.5 的 RecursiveCharacterTextSplitter）。
    若配置缺失该节，``load_settings`` 会以默认值兜底，保证向后兼容。
    """

    provider: str = "recursive"
    chunk_size: int = 1000
    chunk_overlap: int = 200
    separators: list[str] | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class RetrievalConfig:
    sparse_backend: str
    fusion_algorithm: str
    top_k_dense: int = 20
    top_k_sparse: int = 20
    top_k_final: int = 10
    rrf_k: int = 60
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class RerankConfig:
    backend: str
    model: str | None = None
    top_m: int = 30
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class EvaluationConfig:
    backends: list[str]
    golden_test_set: str = "./tests/fixtures/golden_test_set.json"
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class ObservabilityConfig:
    """可观测性配置（LOGGING_SPEC 第 6 章）。

    ``log_file`` 以 ``.jsonl`` 结尾为单文件模式，否则视为目录、按本地日期切分；
    ``app_log_dir`` 仅在进程入口调用 ``setup_app_logging`` 时启用；
    ``retention_days`` 为按日文件保留天数，``0`` 表示不清理。
    """

    enabled: bool = True
    log_file: str = "./logs/traces"
    app_log_dir: str = "./logs/app"
    retention_days: int = 30
    log_level: str = "INFO"
    detail_level: str = "standard"
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class ChunkRefinerConfig:
    """Chunk 精炼配置（阶段 C5 引入）。

    默认 ``use_llm=False``（仅规则去噪）；打开后经 LLMFactory 创建 LLM
    做智能重写，失败自动降级回规则结果。
    """

    use_llm: bool = False
    prompt_path: str = "config/prompts/chunk_refinement.txt"
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class MetadataEnricherConfig:
    """元数据增强配置（阶段 C6 引入，可选节）。

    默认 ``use_llm=False``（规则兜底生成 title/summary/tags）；
    打开后经 LLM 生成语义元数据，失败降级回规则结果。
    """

    use_llm: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class ImageCaptionerConfig:
    """图片描述生成配置（阶段 C7 引入，可选节）。

    默认 ``enabled=False``（保留 image_refs 并标记
    ``has_unprocessed_images``，不阻塞 ingestion）；打开后经 Vision LLM
    生成 caption 写入 ``metadata["image_captions"]``，单图失败降级。
    """

    enabled: bool = False
    prompt_path: str = "config/prompts/image_captioning.txt"
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class IngestionRetryConfig:
    """摄取失败重试配置（INGESTION_ROBUSTNESS_SPEC 第 6 章，可选节）。

    缺省 ``max_attempts=1`` 即不重试，行为与基线一致；``>1`` 时仅对可重试
    错误按 ``initial_backoff_s * backoff_multiplier**n``（±``backoff_jitter``
    比例抖动）退避。
    """

    max_attempts: int = 1
    initial_backoff_s: float = 2.0
    backoff_multiplier: float = 2.0
    backoff_jitter: float = 0.2
    extra: dict[str, Any] = field(default_factory=dict)


#: ``version_policy`` 三个版本字段取该值时由 ``resolve_ingestion_versions`` 推导。
VERSION_AUTO = "auto"


@dataclass
class IngestionVersionPolicyConfig:
    """版本元数据与不兼容检测配置（可选节）。

    三个版本字段为 ``auto`` 时按以下口径推导（见 ``resolve_ingestion_versions``），
    否则原样使用显式字符串：

    - ``parser_version``：``auto`` → 实际使用的 Loader 类名（未知时 ``unknown``）。
    - ``chunk_version``：``auto`` → ``{splitter.provider}/{chunk_size}/{chunk_overlap}/refine={llm|rule}``。
    - ``embedding_version``：``auto`` → ``{embedding.provider}/{embedding.model}/{dimensions|default}``。

    ``on_embedding_mismatch``：``stale`` = 告警并跳过；``rebuild`` = 提示需全量重建
    （均不自动重建）。
    """

    parser_version: str = VERSION_AUTO
    chunk_version: str = VERSION_AUTO
    embedding_version: str = VERSION_AUTO
    on_embedding_mismatch: str = "stale"
    extra: dict[str, Any] = field(default_factory=dict)


# Note: 过滤先于扩展名筛选等取舍 — 见
# .agents/notes/implemented/feature/2026-10-07-source-filters-before-extension.md
@dataclass
class IngestionSourceFiltersConfig:
    """目录扫描 include/exclude 过滤配置（INGESTION_ROBUSTNESS_SPEC 3.8.2，可选节）。

    glob 列表语义：``include_patterns`` 空 = 全部受理；``exclude_patterns``
    优先于 include。缺省 exclude 与 Obsidian 场景对齐，排除噪音目录。
    """

    include_patterns: list[str] = field(default_factory=list)
    exclude_patterns: list[str] = field(
        default_factory=lambda: [".obsidian/**", ".trash/**", "templates/**"]
    )
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class IngestionOcrConfig:
    """Ingestion OCR 兜底配置（可选节，PDF_SCAN_OCR_FALLBACK_SPEC §3.3）。

    默认 ``enabled=False``：零加载、零额外 IO，行为与基线一致。识别经
    独立 sidecar（``scripts/ocr/``，.venv-ocr 进程，loopback 8586 +
    Bearer Token）HTTP 完成；主 venv 永不 ``import paddleocr`` / ``paddle``
    / ``pypdfium2``（红线 ``no-paddleocr-import``）。

    ``api_token`` 经 ``${ENV}`` 解析；环境变量缺失时 ``_resolve_env`` 保留
    占位符原值，``enabled=true`` 时视为缺失（fail-fast）。
    """

    enabled: bool = False
    backend: str = "paddleocr_http"  # paddleocr_http（生产）| fake（测试注入）
    base_url: str = "http://127.0.0.1:8586"
    api_token: str | None = None
    # 单批请求总超时（秒；OCR0 实测校准：10 页批最坏 ~115 s，默认 180）。
    timeout_s: float = 180.0
    # 逐页非空白字符数低于此值才视为待 OCR 页（0 = 仅完全无文本的页）。
    min_page_chars: int = 20
    # true 时跳过无文字且无视觉内容信号的纯空白分隔页（D3）。
    skip_blank_pages: bool = True
    # fallback（降级告警退回现状）| fail（抛 load 失败进 failed_stage）。
    on_error: str = "fallback"
    # 单次 HTTP 切片页数上限（控制请求体与超时）。
    max_pages_per_request: int = 10
    # sidecar 栅格化 DPI（72–600）。
    dpi: int = 200
    # PaddleOCR 语言参数（如 ch / en）。
    lang: str = "ch"
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class IngestionConfig:
    """Ingestion Pipeline 配置（可选节，缺失时走默认值）。"""

    chunk_refiner: ChunkRefinerConfig = field(default_factory=ChunkRefinerConfig)
    metadata_enricher: MetadataEnricherConfig = field(default_factory=MetadataEnricherConfig)
    image_captioner: ImageCaptionerConfig = field(default_factory=ImageCaptionerConfig)
    # 编码批大小（C10 BatchProcessor 使用；批次内单次调用底层 provider）。
    batch_size: int = 32
    retry: IngestionRetryConfig = field(default_factory=IngestionRetryConfig)
    version_policy: IngestionVersionPolicyConfig = field(
        default_factory=IngestionVersionPolicyConfig
    )
    source_filters: IngestionSourceFiltersConfig = field(
        default_factory=IngestionSourceFiltersConfig
    )
    ocr: IngestionOcrConfig = field(default_factory=IngestionOcrConfig)
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class ApiSettings:
    """Web API（FastAPI）配置（可选节，WEBUI_CHAT_SPEC §7.1）。

    ``api_token`` 经 ``${ENV}`` 解析；环境变量缺失时 ``_resolve_env`` 保留占位符
    原值，是否视为"未配置"由 ``api.security.normalize_token`` 统一判定。
    """

    enabled: bool = False
    host: str = "127.0.0.1"
    port: int = 8600
    api_token: str | None = None
    allowed_origins: list[str] = field(default_factory=lambda: ["http://localhost:3000"])
    serve_ui: bool = False
    static_dir: str = "./frontend/out"
    tasks_db: str = "./data/db/tasks.db"
    max_upload_mb: int = 100
    # WS2：Playground Deep 进度日志流式端点（WS /api/v1/search/ws）开关。
    # 默认 false：run_stream 走 sidecar search_stream，命中 SX5.3 上游线程泄漏
    # （每请求约 10 线程不回收），上游修复并验证回落后再建议开启。
    deep_progress_stream: bool = False


@dataclass
class AgenticSearchConfig:
    """Agentic 检索（Sirchmunk HTTP sidecar）配置（可选节，S1.1）。

    默认 ``enabled=False``：零加载、``tools/list`` 不出现 agentic 工具，
    保证向后兼容。``base_url`` 指向独立进程 ``sirchmunk serve``（绑定
    127.0.0.1 + Bearer Token）；主 venv 永不 import sirchmunk
    （SIRCHMUNK_INTEGRATION_SPEC 第 3/4 章）。
    """

    enabled: bool = False
    backend: str = "sirchmunk_http"
    base_url: str = "http://127.0.0.1:8584"
    api_token: str | None = None
    mode: str = "FAST"  # FAST | DEEP（DEEP 另受 allow_deep 门控）
    allow_deep: bool = False
    # httpx 总超时（秒）；须低于 MCP 客户端的工具超时。
    timeout_s: float = 30.0
    top_k_files: int = 5
    max_loops: int = 6
    max_token_budget: int = 32000
    # 目录扫描深度上限（SX2）；None = 不发送，走上游默认。
    max_depth: int | None = None
    # DEEP 目录扫描开关（SX2，上游 SearchRequest 同名字段默认 True）。
    enable_dir_scan: bool = True
    # ---- 第三路触发策略（S2.2；策略实现见 query_engine/agentic_trigger.py）----
    # tool_only：永不自动触发（默认，安全值）；fallback：主路信号不足时触发；
    # always：每次查询都触发（仅实验/评估）。
    trigger: str = "tool_only"
    # fallback 判定的 top 分数下限。cross-encoder 分数是未校准 logits，
    # 此默认值仅是占位、未经校准；阈值必须在独立校准集上标定，
    # 禁止用评估 golden set 调参（DEV_SPEC 9.5 纪律）。
    trigger_score_threshold: float = 0.5
    # fallback 判定的结果数下限（融合后结果数低于该值视为信号不足）。
    trigger_min_results: int = 1
    # PathGuard 白名单根目录（同时是证据过滤边界；enabled 时必须非空）。
    allowed_roots: list[str] = field(default_factory=list)
    # 白名单内的强制排除子串（fail-closed，宁可误拒）。
    denied_substrings: list[str] = field(default_factory=lambda: [".env", ".git", "data/db"])
    extra: dict[str, Any] = field(default_factory=dict)


# PAGEINDEX_TREE_RETRIEVAL_SPEC PI5：第四档真实模式 longdoc 追加进 Chat 可配模式；
# auto 候选与 mode_router.fallback_retrieval 不含它（D10，见 MODE_ROUTER_FALLBACK_MODES）。
CHAT_RETRIEVAL_MODES = ("hybrid", "agentic_fast", "agentic_deep", "longdoc")

# mode_router.fallback_retrieval 只接受既有三档（D10：longdoc 不进入 auto 候选与
# fallback 口径），独立常量避免 CHAT_RETRIEVAL_MODES 扩容改变校验与报错文案。
MODE_ROUTER_FALLBACK_MODES = ("hybrid", "agentic_fast", "agentic_deep")


@dataclass
class ChatSettings:
    """Chat 配置（可选节，WEBUI_CHAT_SPEC §7.1）。缺失走默认，非法值 fail-fast。"""

    enabled: bool = True
    history_max_turns: int = 10
    history_max_tokens: int = 32000
    relevance_filter: bool = True
    query_rewrite: bool = True
    default_retrieval: str = "hybrid"  # hybrid | agentic_fast | agentic_deep
    max_context_chunks: int = 8
    session_db: str = "./data/db/chat_sessions.db"
    max_connections: int = 100
    # 瞬态错误的额外重试次数（0 = 不重试）。
    pipeline_max_retries: int = 1
    # D6：默认检索失败即 error 帧；true 才降级纯聊天（grounded=false）。
    fallback_to_chat_only: bool = False
    # SX5.3：默认同步 search()；true 才走 search_stream（存在线程泄漏风险）。
    agentic_progress_stream: bool = False


@dataclass
class ModeRouterSettings:
    """检索模式路由器配置（可选节，MODE_ROUTER_SPEC §3.3）。

    默认 ``enabled=False``：零加载，存量行为完全不变。决策模型经进程外
    HTTP 端点调用（首期 Cloudflare Clef），主 venv 不加推理依赖。
    ``account_id`` / ``api_token`` 经 ``${ENV}`` 解析；环境变量缺失时
    ``_resolve_env`` 保留占位符原值，``enabled=true`` 时视为缺失
    （fail-fast）。
    """

    enabled: bool = False
    # backend 随任务开放：MR1 只接受 cloudflare_workers_ai；
    # typesafe 在 MR6、openai_compatible 在 MR7 交付时加入（见 _MODE_ROUTER_PENDING_BACKENDS）。
    backend: str = "cloudflare_workers_ai"
    # Workers AI：clef | clef-flash；TypeSafe：固定版本号；本地：部署名。
    model: str = "clef-flash"
    # 仅 cloudflare_workers_ai 需要；单独成字段是因为 _resolve_env 只解析整串 ${VAR}。
    account_id: str | None = None
    # 可选覆盖（AI Gateway 或本地端点）；缺省按 backend 拼 URL。
    base_url: str | None = None
    # Workers AI API token / TypeSafe API key；从环境变量解析，不落盘。
    api_token: str | None = None
    # 决策发生在每轮检索之前，超时即回退；上限 10（MODE_ROUTER_SPEC §3.3）。
    timeout_s: float = 3.0
    # D8：choice 答案 confidence 低于该值回退 fallback_retrieval；None 不启用。
    min_confidence: float | None = None
    # 决策失败 / 超时 / 输出非法 / 低置信度时的兜底模式（三档之一）。
    fallback_retrieval: str = "hybrid"
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class TreeSearchConfig:
    """PageIndex 树检索（独立 HTTP sidecar）配置（可选节，PAGEINDEX_TREE_RETRIEVAL_SPEC §3.3）。

    默认 ``enabled=False``：零加载，Chat 不出现 Longdoc 模式，capabilities 既有
    键与值不变。sidecar 经 HTTP 调用（Bearer + 127.0.0.1）；主 venv 永不
    ``import pageindex``（红线，与 Sirchmunk 同构）。
    """

    enabled: bool = False
    backend: str = "pageindex_http"
    base_url: str = "http://127.0.0.1:8585"
    api_token: str | None = None
    # 整次 /search 总超时（PI0.6 实测校准：tree max 198.6s / P95 137.4s）。
    timeout_s: float = 240.0
    # pageindex_sync 单文档 /index 超时（MD 含转换；PI0.6 校准：最慢单篇 merge
    # 972s @306 页、并发 3）。
    index_timeout_s: float = 1800.0
    max_nodes: int = 5
    max_loops: int = 3
    max_token_budget: int = 32000
    # PathGuard 白名单根目录（enabled 时必须非空；相对根按项目根锚定）。
    allowed_roots: list[str] = field(default_factory=list)
    # 白名单内的强制排除子串（fail-closed，宁可误拒）。
    denied_substrings: list[str] = field(default_factory=lambda: [".env", ".git", "data/db"])
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class Settings:
    """全局配置聚合，供各工厂/模块读取。"""

    llm: LLMConfig
    embedding: EmbeddingConfig
    vision_llm: VisionLLMConfig
    vector_store: VectorStoreConfig
    splitter: SplitterConfig
    retrieval: RetrievalConfig
    rerank: RerankConfig
    evaluation: EvaluationConfig
    observability: ObservabilityConfig
    ingestion: IngestionConfig = field(default_factory=IngestionConfig)
    agentic_search: AgenticSearchConfig = field(default_factory=AgenticSearchConfig)
    chat: ChatSettings = field(default_factory=ChatSettings)
    mode_router: ModeRouterSettings = field(default_factory=ModeRouterSettings)
    tree_search: TreeSearchConfig = field(default_factory=TreeSearchConfig)
    api: ApiSettings = field(default_factory=ApiSettings)
    # 原始配置（便于后续模块读取未显式建模的字段）
    raw: dict[str, Any] = field(default_factory=dict, repr=False)


# ---------------------------------------------------------------------------
# 加载与校验
# ---------------------------------------------------------------------------

# 每个顶层节内必填的字段（缺失即报错）。值为 None 表示该节本身可选。
_REQUIRED_FIELDS: dict[str, list[str]] = {
    "llm": ["provider", "model"],
    "embedding": ["provider", "model"],
    "vision_llm": ["provider", "model"],
    "vector_store": ["backend"],
    "retrieval": ["sparse_backend", "fusion_algorithm"],
    "rerank": ["backend"],
    "evaluation": ["backends"],
    # observability 有合理默认值，不强制必填
}


def _resolve_env(value: Any) -> Any:
    """解析 ``${ENV_VAR}`` 形式的环境变量引用；未匹配则原样返回。"""
    if isinstance(value, str):
        match = _ENV_REF_PATTERN.match(value)
        if match:
            env_name = match.group("name")
            return os.environ.get(env_name, value)
    return value


def _is_unresolved_env(value: Any) -> bool:
    """值是否仍是未解析的 ``${VAR}`` 占位符（环境变量缺失时 ``_resolve_env`` 保留原值）。"""
    return isinstance(value, str) and _ENV_REF_PATTERN.match(value.strip()) is not None


def _require_section(data: dict[str, Any], section: str) -> dict[str, Any]:
    sec = data.get(section)
    if sec is None:
        raise ConfigError(f"missing required config section: {section}")
    if not isinstance(sec, dict):
        raise ConfigError(f"config section '{section}' must be a mapping, got {type(sec).__name__}")
    return sec


def _require_field(section: str, sec: dict[str, Any], field_name: str) -> Any:
    if field_name not in sec:
        raise ConfigError(f"missing required field: {section}.{field_name}")
    value = sec[field_name]
    if value is None or (isinstance(value, str) and value.strip() == ""):
        raise ConfigError(f"empty required field: {section}.{field_name}")
    return _resolve_env(value)


def _opt(section: dict[str, Any], key: str, default: Any = None) -> Any:
    if key in section and section[key] is not None:
        return _resolve_env(section[key])
    return default


def _extra(section: dict[str, Any], known: set[str]) -> dict[str, Any]:
    return {k: _resolve_env(v) for k, v in section.items() if k not in known}


def _build_llm(sec: dict[str, Any]) -> LLMConfig:
    known = {
        "provider", "model", "azure_endpoint", "api_key", "base_url",
        "deployment_name", "temperature", "max_tokens",
    }
    return LLMConfig(
        provider=_require_field("llm", sec, "provider"),
        model=_require_field("llm", sec, "model"),
        azure_endpoint=_opt(sec, "azure_endpoint"),
        api_key=_opt(sec, "api_key"),
        base_url=_opt(sec, "base_url"),
        deployment_name=_opt(sec, "deployment_name"),
        temperature=float(_opt(sec, "temperature", 0.0)),
        max_tokens=_opt(sec, "max_tokens"),
        extra=_extra(sec, known),
    )


def _build_embedding(sec: dict[str, Any]) -> EmbeddingConfig:
    known = {
        "provider", "model", "api_key", "base_url",
        "azure_endpoint", "api_version", "dimensions",
    }
    return EmbeddingConfig(
        provider=_require_field("embedding", sec, "provider"),
        model=_require_field("embedding", sec, "model"),
        api_key=_opt(sec, "api_key"),
        base_url=_opt(sec, "base_url"),
        azure_endpoint=_opt(sec, "azure_endpoint"),
        api_version=_opt(sec, "api_version"),
        dimensions=_opt(sec, "dimensions"),
        extra=_extra(sec, known),
    )


def _build_vision_llm(sec: dict[str, Any]) -> VisionLLMConfig:
    known = {
        "provider", "model", "base_url", "azure_endpoint", "api_key",
        "api_version", "deployment_name", "max_image_size",
    }
    return VisionLLMConfig(
        provider=_require_field("vision_llm", sec, "provider"),
        model=_require_field("vision_llm", sec, "model"),
        base_url=_opt(sec, "base_url"),
        azure_endpoint=_opt(sec, "azure_endpoint"),
        api_key=_opt(sec, "api_key"),
        api_version=_opt(sec, "api_version"),
        deployment_name=_opt(sec, "deployment_name"),
        max_image_size=int(_opt(sec, "max_image_size", 2048)),
        extra=_extra(sec, known),
    )


def _build_vector_store(sec: dict[str, Any]) -> VectorStoreConfig:
    known = {"backend", "persist_path", "collection"}
    # persist_path 按项目根锚定（ROOT_ANCHOR_SPEC RA3）：相对路径解析为
    # <项目根>/...，绝对路径原样；设置交付即绝对，工厂与存储层不再按 CWD 解析。
    # 空值 / 空白先回退默认再锚定（resolve_data_path("") 会返回项目根本身，
    # 不能让 YAML 的 persist_path: "" 把 Chroma 建到仓库根）。
    raw_persist = _opt(sec, "persist_path", "./data/db/chroma")
    if not str(raw_persist).strip():
        raw_persist = "./data/db/chroma"
    persist_path = resolve_data_path(raw_persist)
    return VectorStoreConfig(
        backend=_require_field("vector_store", sec, "backend"),
        persist_path=str(persist_path),
        collection=_opt(sec, "collection"),
        extra=_extra(sec, known),
    )


def _build_splitter(sec: dict[str, Any]) -> SplitterConfig:
    """splitter 为可选节，缺失时由调用方传空 dict 走默认值。"""
    known = {"provider", "chunk_size", "chunk_overlap", "separators"}
    return SplitterConfig(
        provider=_opt(sec, "provider", "recursive"),
        chunk_size=int(_opt(sec, "chunk_size", 1000)),
        chunk_overlap=int(_opt(sec, "chunk_overlap", 200)),
        separators=_opt(sec, "separators"),
        extra=_extra(sec, known),
    )


def _build_retrieval(sec: dict[str, Any]) -> RetrievalConfig:
    known = {
        "sparse_backend", "fusion_algorithm",
        "top_k_dense", "top_k_sparse", "top_k_final", "rrf_k",
    }
    return RetrievalConfig(
        sparse_backend=_require_field("retrieval", sec, "sparse_backend"),
        fusion_algorithm=_require_field("retrieval", sec, "fusion_algorithm"),
        top_k_dense=int(_opt(sec, "top_k_dense", 20)),
        top_k_sparse=int(_opt(sec, "top_k_sparse", 20)),
        top_k_final=int(_opt(sec, "top_k_final", 10)),
        rrf_k=int(_opt(sec, "rrf_k", 60)),
        extra=_extra(sec, known),
    )


def _build_rerank(sec: dict[str, Any]) -> RerankConfig:
    known = {"backend", "model", "top_m"}
    return RerankConfig(
        backend=_require_field("rerank", sec, "backend"),
        model=_opt(sec, "model"),
        top_m=int(_opt(sec, "top_m", 30)),
        extra=_extra(sec, known),
    )


def _build_evaluation(sec: dict[str, Any]) -> EvaluationConfig:
    backends = _require_field("evaluation", sec, "backends")
    if not isinstance(backends, list) or not backends:
        raise ConfigError("invalid field: evaluation.backends must be a non-empty list")
    known = {"backends", "golden_test_set"}
    return EvaluationConfig(
        backends=list(backends),
        golden_test_set=_opt(sec, "golden_test_set", "./tests/fixtures/golden_test_set.json"),
        extra=_extra(sec, known),
    )


_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


def _build_observability(sec: dict[str, Any]) -> ObservabilityConfig:
    logging_sec = sec.get("logging", {}) if isinstance(sec.get("logging"), dict) else {}
    known = {"enabled", "log_file", "app_log_dir", "retention_days", "logging", "detail_level"}
    log_level = str(_opt(logging_sec, "log_level", "INFO")).strip().upper()
    if log_level not in _LOG_LEVELS:
        raise ConfigError(
            f"invalid field: observability.logging.log_level must be one of {', '.join(_LOG_LEVELS)}"
        )
    retention_days = _opt(sec, "retention_days", 30)
    if isinstance(retention_days, bool) or not isinstance(retention_days, int) or retention_days < 0:
        raise ConfigError("invalid field: observability.retention_days must be a non-negative integer")
    return ObservabilityConfig(
        enabled=bool(_opt(sec, "enabled", True)),
        log_file=_opt(sec, "log_file", "./logs/traces"),
        app_log_dir=_opt(sec, "app_log_dir", "./logs/app"),
        retention_days=retention_days,
        log_level=log_level,
        detail_level=_opt(sec, "detail_level", "standard"),
        extra=_extra(sec, known),
    )


def _build_ingestion(sec: dict[str, Any]) -> IngestionConfig:
    """ingestion 为可选节，缺失时由调用方传空 dict 走默认值。"""
    cr_sec = sec.get("chunk_refiner") or {}
    if not isinstance(cr_sec, dict):
        raise ConfigError("config section 'ingestion.chunk_refiner' must be a mapping")
    cr_known = {"use_llm", "prompt_path"}
    refiner = ChunkRefinerConfig(
        use_llm=bool(_opt(cr_sec, "use_llm", False)),
        prompt_path=_opt(cr_sec, "prompt_path", "config/prompts/chunk_refinement.txt"),
        extra=_extra(cr_sec, cr_known),
    )
    me_sec = sec.get("metadata_enricher") or {}
    if not isinstance(me_sec, dict):
        raise ConfigError("config section 'ingestion.metadata_enricher' must be a mapping")
    enricher = MetadataEnricherConfig(
        use_llm=bool(_opt(me_sec, "use_llm", False)),
        extra=_extra(me_sec, {"use_llm"}),
    )
    ic_sec = sec.get("image_captioner") or {}
    if not isinstance(ic_sec, dict):
        raise ConfigError("config section 'ingestion.image_captioner' must be a mapping")
    captioner = ImageCaptionerConfig(
        enabled=bool(_opt(ic_sec, "enabled", False)),
        prompt_path=_opt(ic_sec, "prompt_path", "config/prompts/image_captioning.txt"),
        extra=_extra(ic_sec, {"enabled", "prompt_path"}),
    )
    raw_batch_size = _opt(sec, "batch_size", 32)
    if not isinstance(raw_batch_size, int) or isinstance(raw_batch_size, bool) or raw_batch_size < 1:
        raise ConfigError("config field 'ingestion.batch_size' must be a positive integer")
    return IngestionConfig(
        chunk_refiner=refiner,
        metadata_enricher=enricher,
        image_captioner=captioner,
        batch_size=raw_batch_size,
        retry=_build_ingestion_retry(sec.get("retry")),
        version_policy=_build_ingestion_version_policy(sec.get("version_policy")),
        source_filters=_build_ingestion_source_filters(sec.get("source_filters")),
        ocr=_build_ingestion_ocr(sec.get("ocr")),
        extra=_extra(
            sec,
            {
                "chunk_refiner", "metadata_enricher", "image_captioner", "batch_size",
                "retry", "version_policy", "source_filters", "ocr",
            },
        ),
    )


def _is_number(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float))


def _build_ingestion_retry(raw: Any) -> IngestionRetryConfig:
    """ingestion.retry 为可选节；整体或单字段缺失均走默认值。"""
    sec = raw or {}
    if not isinstance(sec, dict):
        raise ConfigError("config section 'ingestion.retry' must be a mapping")
    max_attempts = _opt(sec, "max_attempts", 1)
    if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or max_attempts < 1:
        raise ConfigError("config field 'ingestion.retry.max_attempts' must be an integer >= 1")
    initial_backoff_s = _opt(sec, "initial_backoff_s", 2.0)
    if not _is_number(initial_backoff_s) or initial_backoff_s < 0:
        raise ConfigError(
            "config field 'ingestion.retry.initial_backoff_s' must be a non-negative number"
        )
    backoff_multiplier = _opt(sec, "backoff_multiplier", 2.0)
    if not _is_number(backoff_multiplier) or backoff_multiplier <= 1:
        raise ConfigError(
            "config field 'ingestion.retry.backoff_multiplier' must be a number > 1"
        )
    backoff_jitter = _opt(sec, "backoff_jitter", 0.2)
    if not _is_number(backoff_jitter) or not 0.0 <= float(backoff_jitter) < 1.0:
        raise ConfigError(
            "config field 'ingestion.retry.backoff_jitter' must be a number in [0, 1)"
        )
    known = {"max_attempts", "initial_backoff_s", "backoff_multiplier", "backoff_jitter"}
    return IngestionRetryConfig(
        max_attempts=max_attempts,
        initial_backoff_s=float(initial_backoff_s),
        backoff_multiplier=float(backoff_multiplier),
        backoff_jitter=float(backoff_jitter),
        extra=_extra(sec, known),
    )


def _build_ingestion_version_policy(raw: Any) -> IngestionVersionPolicyConfig:
    """ingestion.version_policy 为可选节；整体或单字段缺失均走默认值。"""
    sec = raw or {}
    if not isinstance(sec, dict):
        raise ConfigError("config section 'ingestion.version_policy' must be a mapping")
    versions: dict[str, str] = {}
    for key in ("parser_version", "chunk_version", "embedding_version"):
        value = _opt(sec, key, VERSION_AUTO)
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(
                f"config field 'ingestion.version_policy.{key}' must be a non-empty string"
            )
        versions[key] = value.strip()
    on_mismatch = _opt(sec, "on_embedding_mismatch", "stale")
    if not isinstance(on_mismatch, str) or on_mismatch not in {"stale", "rebuild"}:
        raise ConfigError(
            "config field 'ingestion.version_policy.on_embedding_mismatch' must be "
            f"stale/rebuild, got {on_mismatch!r}"
        )
    known = {"parser_version", "chunk_version", "embedding_version", "on_embedding_mismatch"}
    return IngestionVersionPolicyConfig(
        **versions,
        on_embedding_mismatch=on_mismatch,
        extra=_extra(sec, known),
    )


def _build_ingestion_source_filters(raw: Any) -> IngestionSourceFiltersConfig:
    """ingestion.source_filters 为可选节；整体或单字段缺失均走默认值。"""
    sec = raw or {}
    if not isinstance(sec, dict):
        raise ConfigError("config section 'ingestion.source_filters' must be a mapping")
    known = {"include_patterns", "exclude_patterns"}
    fields: dict[str, list[str]] = {}
    for key, default in (
        ("include_patterns", []),
        ("exclude_patterns", [".obsidian/**", ".trash/**", "templates/**"]),
    ):
        value = _opt(sec, key, default)
        if not isinstance(value, list):
            raise ConfigError(
                f"config field 'ingestion.source_filters.{key}' must be a list of strings"
            )
        for item in value:
            if not isinstance(item, str) or not item.strip():
                raise ConfigError(
                    f"config field 'ingestion.source_filters.{key}' "
                    f"must contain non-empty strings, got {item!r}"
                )
        fields[key] = list(value)
    return IngestionSourceFiltersConfig(
        include_patterns=fields["include_patterns"],
        exclude_patterns=fields["exclude_patterns"],
        extra=_extra(sec, known),
    )


_INGESTION_OCR_BACKENDS = ("paddleocr_http", "fake")
_INGESTION_OCR_ON_ERROR = ("fallback", "fail")
_INGESTION_OCR_DPI_RANGE = (72, 600)


def _build_ingestion_ocr(raw: Any) -> IngestionOcrConfig:
    """ingestion.ocr 为可选节；整体或单字段缺失均走默认值（PDF_SCAN_OCR_FALLBACK_SPEC §3.3）。"""
    sec = raw or {}
    if not isinstance(sec, dict):
        raise ConfigError("config section 'ingestion.ocr' must be a mapping")
    enabled = _opt(sec, "enabled", False)
    if not isinstance(enabled, bool):
        raise ConfigError(f"config field 'ingestion.ocr.enabled' must be a boolean, got {enabled!r}")
    backend = _opt(sec, "backend", "paddleocr_http")
    if not isinstance(backend, str) or backend not in _INGESTION_OCR_BACKENDS:
        raise ConfigError(
            f"config field 'ingestion.ocr.backend' must be one of "
            f"{'/'.join(_INGESTION_OCR_BACKENDS)}, got {backend!r}"
        )
    base_url = _opt(sec, "base_url", "http://127.0.0.1:8586")
    if not isinstance(base_url, str) or not base_url.strip() or not base_url.startswith(
        ("http://", "https://")
    ):
        raise ConfigError(
            "config field 'ingestion.ocr.base_url' must be a non-empty http(s) URL, got %r"
            % (base_url,)
        )
    api_token = _opt(sec, "api_token")
    if api_token is not None and (not isinstance(api_token, str) or not api_token.strip()):
        raise ConfigError("config field 'ingestion.ocr.api_token' must be a non-empty string")
    on_error = _opt(sec, "on_error", "fallback")
    if not isinstance(on_error, str) or on_error not in _INGESTION_OCR_ON_ERROR:
        raise ConfigError(
            f"config field 'ingestion.ocr.on_error' must be one of "
            f"{'/'.join(_INGESTION_OCR_ON_ERROR)}, got {on_error!r}"
        )
    lang = _opt(sec, "lang", "ch")
    if not isinstance(lang, str) or not lang.strip():
        raise ConfigError("config field 'ingestion.ocr.lang' must be a non-empty string")

    def _positive_number(key: str, default: float) -> float:
        value = _opt(sec, key, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            raise ConfigError(f"config field 'ingestion.ocr.{key}' must be a positive number")
        return float(value)

    def _int_in_range(key: str, default: int, minimum: int, maximum: int | None) -> int:
        value = _opt(sec, key, default)
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            raise ConfigError(
                f"config field 'ingestion.ocr.{key}' must be an integer >= {minimum}"
            )
        if maximum is not None and value > maximum:
            raise ConfigError(
                f"config field 'ingestion.ocr.{key}' must be an integer <= {maximum}"
            )
        return value

    timeout_s = _positive_number("timeout_s", 180.0)
    min_page_chars = _int_in_range("min_page_chars", 20, 0, None)
    max_pages_per_request = _int_in_range("max_pages_per_request", 10, 1, None)
    dpi = _int_in_range("dpi", 200, _INGESTION_OCR_DPI_RANGE[0], _INGESTION_OCR_DPI_RANGE[1])
    skip_blank_pages = _opt(sec, "skip_blank_pages", True)
    if not isinstance(skip_blank_pages, bool):
        raise ConfigError(
            "config field 'ingestion.ocr.skip_blank_pages' must be a boolean, "
            f"got {skip_blank_pages!r}"
        )

    # 跨字段要求放最后：先保证各字段自身格式合法，再校验 enabled 组合约束。
    if enabled and (api_token is None or _is_unresolved_env(api_token)):
        raise ConfigError(
            "config field 'ingestion.ocr.api_token' is required when enabled=true"
            " (unresolved ${...} placeholders count as missing)"
        )

    known = {
        "enabled", "backend", "base_url", "api_token", "timeout_s", "min_page_chars",
        "skip_blank_pages", "on_error", "max_pages_per_request", "dpi", "lang",
    }
    return IngestionOcrConfig(
        enabled=enabled,
        backend=backend,
        base_url=base_url,
        api_token=api_token,
        timeout_s=timeout_s,
        min_page_chars=min_page_chars,
        skip_blank_pages=skip_blank_pages,
        on_error=on_error,
        max_pages_per_request=max_pages_per_request,
        dpi=dpi,
        lang=lang,
        extra=_extra(sec, known),
    )


def resolve_ingestion_versions(
    settings: Settings, *, loader_name: str | None = None
) -> dict[str, str]:
    """按 ``ingestion.version_policy`` 推导当次运行的三个版本标识。

    ``auto`` 口径见 ``IngestionVersionPolicyConfig`` docstring；``loader_name``
    由调用方传入实际使用的 Loader 类名（仅用于 ``parser_version=auto``）。

    Returns:
        ``{"parser_version", "chunk_version", "embedding_version"}``，
        可直接作为 ``mark_success`` / ``mark_failed`` 的关键字参数展开。
    """
    policy = settings.ingestion.version_policy
    parser = policy.parser_version
    if parser == VERSION_AUTO:
        parser = loader_name or "unknown"
    chunk = policy.chunk_version
    if chunk == VERSION_AUTO:
        splitter = settings.splitter
        refine = "llm" if settings.ingestion.chunk_refiner.use_llm else "rule"
        chunk = (
            f"{splitter.provider}/{splitter.chunk_size}/{splitter.chunk_overlap}/refine={refine}"
        )
    embedding = policy.embedding_version
    if embedding == VERSION_AUTO:
        emb = settings.embedding
        embedding = f"{emb.provider}/{emb.model}/{emb.dimensions or 'default'}"
    return {
        "parser_version": parser,
        "chunk_version": chunk,
        "embedding_version": embedding,
    }


def _build_agentic_search(sec: dict[str, Any]) -> AgenticSearchConfig:
    """agentic_search 为可选节，缺失时由调用方传空 dict 走默认值。"""
    enabled = bool(_opt(sec, "enabled", False))
    backend = _opt(sec, "backend", "sirchmunk_http")
    if not isinstance(backend, str) or not backend.strip():
        raise ConfigError("config field 'agentic_search.backend' must be a non-empty string")
    base_url = _opt(sec, "base_url", "http://127.0.0.1:8584")
    if not isinstance(base_url, str) or not base_url.startswith(("http://", "https://")):
        raise ConfigError(
            "config field 'agentic_search.base_url' must be an http(s) URL, got %r" % (base_url,)
        )
    mode = _opt(sec, "mode", "FAST")
    if not isinstance(mode, str) or mode.upper() not in {"FAST", "DEEP"}:
        raise ConfigError(
            f"config field 'agentic_search.mode' must be FAST or DEEP, got {mode!r}"
        )
    timeout_s = _opt(sec, "timeout_s", 30.0)
    if isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float)) or timeout_s <= 0:
        raise ConfigError("config field 'agentic_search.timeout_s' must be a positive number")
    allowed_roots_raw = _opt(sec, "allowed_roots", [])
    if not isinstance(allowed_roots_raw, list) or any(
        not isinstance(r, str) or not r.strip() for r in allowed_roots_raw
    ):
        raise ConfigError(
            "config field 'agentic_search.allowed_roots' must be a list of non-empty strings"
        )
    denied_raw = _opt(sec, "denied_substrings", [".env", ".git", "data/db"])
    if not isinstance(denied_raw, list) or any(not isinstance(d, str) for d in denied_raw):
        raise ConfigError(
            "config field 'agentic_search.denied_substrings' must be a list of strings"
        )

    def _positive_int(key: str, default: int) -> int:
        value = _opt(sec, key, default)
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ConfigError(f"config field 'agentic_search.{key}' must be a positive integer")
        return value

    top_k_files = _positive_int("top_k_files", 5)
    max_loops = _positive_int("max_loops", 6)
    max_token_budget = _positive_int("max_token_budget", 32000)
    max_depth = _opt(sec, "max_depth", None)
    if max_depth is not None and (
        isinstance(max_depth, bool) or not isinstance(max_depth, int) or max_depth < 1
    ):
        raise ConfigError(
            "config field 'agentic_search.max_depth' must be a positive integer or null"
        )
    enable_dir_scan = _opt(sec, "enable_dir_scan", True)
    if not isinstance(enable_dir_scan, bool):
        raise ConfigError("config field 'agentic_search.enable_dir_scan' must be a boolean")

    # 触发策略（S2.2）：策略名非法 fail-fast；阈值/下限字段即使当前
    # 策略用不到也照常校验，保证配置整体一致。
    trigger = _opt(sec, "trigger", "tool_only")
    if not isinstance(trigger, str) or trigger not in {"tool_only", "fallback", "always"}:
        raise ConfigError(
            f"config field 'agentic_search.trigger' must be tool_only/fallback/always, "
            f"got {trigger!r}"
        )
    trigger_score_threshold = _opt(sec, "trigger_score_threshold", 0.5)
    if isinstance(trigger_score_threshold, bool) or not isinstance(
        trigger_score_threshold, (int, float)
    ) or not 0.0 <= float(trigger_score_threshold) <= 1.0:
        raise ConfigError(
            "config field 'agentic_search.trigger_score_threshold' must be a number in [0, 1]"
        )
    trigger_min_results = _opt(sec, "trigger_min_results", 1)
    if isinstance(trigger_min_results, bool) or not isinstance(trigger_min_results, int) or (
        trigger_min_results < 0
    ):
        raise ConfigError(
            "config field 'agentic_search.trigger_min_results' must be a non-negative integer"
        )


    # 跨字段要求放最后：先保证各字段自身格式合法，再校验组合约束。
    if enabled and not allowed_roots_raw:
        raise ConfigError(
            "config field 'agentic_search.allowed_roots' must be non-empty when enabled=true"
        )

    # 白名单按项目根锚定（ROOT_ANCHOR_SPEC RA2，D3-a）：相对根经
    # resolve_data_path 解析为 ``<项目根>/...`` 的绝对路径，PathGuard /
    # ensure_local_roots 收到的恒为绝对根；绝对路径原样保留，``~`` 先展开。
    # PathGuard 自身的相对输入按 CWD 解析契约不变（用户显式传入的 paths
    # 不在此列）。
    allowed_roots = [str(resolve_data_path(raw_root)) for raw_root in allowed_roots_raw]

    known = {
        "enabled", "backend", "base_url", "api_token", "mode", "allow_deep",
        "timeout_s", "top_k_files", "max_loops", "max_token_budget",
        "max_depth", "enable_dir_scan", "trigger", "trigger_score_threshold", "trigger_min_results",
        "allowed_roots", "denied_substrings",
    }
    return AgenticSearchConfig(
        enabled=enabled,
        backend=backend,
        base_url=base_url,
        api_token=_opt(sec, "api_token"),
        mode=mode.upper(),
        allow_deep=bool(_opt(sec, "allow_deep", False)),
        timeout_s=float(timeout_s),
        top_k_files=top_k_files,
        max_loops=max_loops,
        max_token_budget=max_token_budget,
        max_depth=max_depth,
        enable_dir_scan=enable_dir_scan,
        trigger=trigger,
        trigger_score_threshold=float(trigger_score_threshold),
        trigger_min_results=trigger_min_results,
        allowed_roots=allowed_roots,
        denied_substrings=list(denied_raw),
        extra=_extra(sec, known),
    )


def _build_chat(sec: dict[str, Any]) -> ChatSettings:
    """chat 为可选节，缺失时由调用方传空 dict 走默认值。"""
    defaults = ChatSettings()

    def _bool(key: str) -> bool:
        value = _opt(sec, key, getattr(defaults, key))
        if not isinstance(value, bool):
            raise ConfigError(f"config field 'chat.{key}' must be a boolean, got {value!r}")
        return value

    def _int(key: str, *, minimum: int = 1) -> int:
        value = _opt(sec, key, getattr(defaults, key))
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            kind = "a positive" if minimum >= 1 else "a non-negative"
            raise ConfigError(f"config field 'chat.{key}' must be {kind} integer, got {value!r}")
        return value

    default_retrieval = _opt(sec, "default_retrieval", defaults.default_retrieval)
    # "auto"（MODE_ROUTER_SPEC MR1）：此处只做取值合法性；是否具备路由器
    # （mode_router.enabled）由 validate_settings 跨节校验。
    if default_retrieval != "auto" and (
        not isinstance(default_retrieval, str) or default_retrieval not in CHAT_RETRIEVAL_MODES
    ):
        raise ConfigError(
            f"config field 'chat.default_retrieval' must be one of "
            f"{'/'.join(CHAT_RETRIEVAL_MODES)}/auto, got {default_retrieval!r}"
        )
    session_db = _opt(sec, "session_db", defaults.session_db)
    if not isinstance(session_db, str) or not session_db.strip():
        raise ConfigError("config field 'chat.session_db' must be a non-empty string")

    return ChatSettings(
        enabled=_bool("enabled"),
        history_max_turns=_int("history_max_turns"),
        history_max_tokens=_int("history_max_tokens"),
        relevance_filter=_bool("relevance_filter"),
        query_rewrite=_bool("query_rewrite"),
        default_retrieval=default_retrieval,
        max_context_chunks=_int("max_context_chunks"),
        session_db=session_db,
        max_connections=_int("max_connections"),
        pipeline_max_retries=_int("pipeline_max_retries", minimum=0),
        fallback_to_chat_only=_bool("fallback_to_chat_only"),
        agentic_progress_stream=_bool("agentic_progress_stream"),
    )


# backend 交付状态（MODE_ROUTER_SPEC §3.3）：MR1 只接受 cloudflare_workers_ai；
# 其余取值 fail-fast 并指出对应任务。
_MODE_ROUTER_DELIVERED_BACKENDS = ("cloudflare_workers_ai",)
_MODE_ROUTER_PENDING_BACKENDS = {"typesafe": "MR6", "openai_compatible": "MR7"}
# 托管后端（enabled 时要求 api_token）；本地后端凭据可选。
_MODE_ROUTER_MANAGED_BACKENDS = ("cloudflare_workers_ai", "typesafe")
_MODE_ROUTER_CF_MODELS = ("clef", "clef-flash")


def _build_mode_router(sec: dict[str, Any]) -> ModeRouterSettings:
    """mode_router 为可选节，缺失时由调用方传空 dict 走默认值。"""
    defaults = ModeRouterSettings()

    enabled = _opt(sec, "enabled", False)
    if not isinstance(enabled, bool):
        raise ConfigError(f"config field 'mode_router.enabled' must be a boolean, got {enabled!r}")
    backend = _opt(sec, "backend", defaults.backend)
    if not isinstance(backend, str) or not backend.strip():
        raise ConfigError("config field 'mode_router.backend' must be a non-empty string")
    if backend in _MODE_ROUTER_PENDING_BACKENDS:
        raise ConfigError(
            f"config field 'mode_router.backend' value {backend!r} is not delivered yet; "
            f"see MODE_ROUTER_SPEC {_MODE_ROUTER_PENDING_BACKENDS[backend]}"
        )
    if backend not in _MODE_ROUTER_DELIVERED_BACKENDS:
        raise ConfigError(
            f"config field 'mode_router.backend' must be one of "
            f"{'/'.join(_MODE_ROUTER_DELIVERED_BACKENDS)}, got {backend!r}"
        )
    model = _opt(sec, "model", defaults.model)
    if not isinstance(model, str) or not model.strip():
        raise ConfigError("config field 'mode_router.model' must be a non-empty string")
    if backend == "cloudflare_workers_ai" and model not in _MODE_ROUTER_CF_MODELS:
        raise ConfigError(
            f"config field 'mode_router.model' must be one of "
            f"{'/'.join(_MODE_ROUTER_CF_MODELS)} for backend 'cloudflare_workers_ai', got {model!r}"
        )
    base_url = _opt(sec, "base_url")
    if base_url is not None and (
        not isinstance(base_url, str) or not base_url.startswith(("http://", "https://"))
    ):
        raise ConfigError(
            "config field 'mode_router.base_url' must be an http(s) URL or null, got %r" % (base_url,)
        )
    account_id = _opt(sec, "account_id")
    if account_id is not None and (not isinstance(account_id, str) or not account_id.strip()):
        raise ConfigError("config field 'mode_router.account_id' must be a non-empty string")
    api_token = _opt(sec, "api_token")
    if api_token is not None and (not isinstance(api_token, str) or not api_token.strip()):
        raise ConfigError("config field 'mode_router.api_token' must be a non-empty string")
    timeout_s = _opt(sec, "timeout_s", defaults.timeout_s)
    if (
        isinstance(timeout_s, bool)
        or not isinstance(timeout_s, (int, float))
        or not 0 < float(timeout_s) <= 10
    ):
        raise ConfigError(
            "config field 'mode_router.timeout_s' must be a positive number <= 10, got %r" % (timeout_s,)
        )
    min_confidence = _opt(sec, "min_confidence")
    if min_confidence is not None:
        if (
            isinstance(min_confidence, bool)
            or not isinstance(min_confidence, (int, float))
            or not 0 < float(min_confidence) < 1
        ):
            raise ConfigError(
                "config field 'mode_router.min_confidence' must be a number in (0, 1) or null,"
                " got %r" % (min_confidence,)
            )
        if backend == "openai_compatible":
            raise ConfigError(
                "config field 'mode_router.min_confidence' must be null for backend"
                " 'openai_compatible' (no confidence available)"
            )
        min_confidence = float(min_confidence)
    fallback_retrieval = _opt(sec, "fallback_retrieval", defaults.fallback_retrieval)
    if not isinstance(fallback_retrieval, str) or fallback_retrieval not in MODE_ROUTER_FALLBACK_MODES:
        raise ConfigError(
            f"config field 'mode_router.fallback_retrieval' must be one of "
            f"{'/'.join(MODE_ROUTER_FALLBACK_MODES)}, got {fallback_retrieval!r}"
        )

    # 跨字段要求放最后：enabled=true 才要求凭据（false 时零加载，
    # 对齐 agentic allowed_roots 先例）；未解析的 ${...} 占位符视为缺失。
    if enabled and backend == "cloudflare_workers_ai" and (
        account_id is None or _is_unresolved_env(account_id)
    ):
        raise ConfigError(
            "config field 'mode_router.account_id' is required when enabled=true"
            " (unresolved ${...} placeholders count as missing)"
        )
    if enabled and backend in _MODE_ROUTER_MANAGED_BACKENDS and (
        api_token is None or _is_unresolved_env(api_token)
    ):
        raise ConfigError(
            "config field 'mode_router.api_token' is required when enabled=true"
            " (unresolved ${...} placeholders count as missing)"
        )

    known = {
        "enabled", "backend", "model", "account_id", "base_url", "api_token",
        "timeout_s", "min_confidence", "fallback_retrieval",
    }
    return ModeRouterSettings(
        enabled=enabled,
        backend=backend,
        model=model,
        account_id=account_id,
        base_url=base_url,
        api_token=api_token,
        timeout_s=float(timeout_s),
        min_confidence=min_confidence,
        fallback_retrieval=fallback_retrieval,
        extra=_extra(sec, known),
    )


# PageIndex 树检索可用 backend（3.3「未知 backend fail-fast」；settings 不 import
# libs，故以常量登记，mode_router delivered-backend 先例）。
_TREE_SEARCH_BACKENDS = ("pageindex_http", "fake")

# sidecar 只允许 loopback（3.3：不做字符串前缀匹配，拒 `http://127.0.0.1.evil.com`）。
_TREE_SEARCH_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _build_tree_search(sec: dict[str, Any]) -> TreeSearchConfig:
    """tree_search 为可选节，缺失时由调用方传空 dict 走默认值（PAGEINDEX_TREE_RETRIEVAL_SPEC §3.3）。"""
    enabled = _opt(sec, "enabled", False)
    if not isinstance(enabled, bool):
        raise ConfigError(f"config field 'tree_search.enabled' must be a boolean, got {enabled!r}")
    backend = _opt(sec, "backend", "pageindex_http")
    if not isinstance(backend, str) or backend not in _TREE_SEARCH_BACKENDS:
        raise ConfigError(
            f"config field 'tree_search.backend' must be one of "
            f"{'/'.join(_TREE_SEARCH_BACKENDS)}, got {backend!r}"
        )
    base_url = _opt(sec, "base_url", "http://127.0.0.1:8585")
    if not isinstance(base_url, str) or not base_url.startswith(("http://", "https://")):
        raise ConfigError(
            "config field 'tree_search.base_url' must be an http(s) URL, got %r" % (base_url,)
        )
    api_token = _opt(sec, "api_token")
    if api_token is not None and (not isinstance(api_token, str) or not api_token.strip()):
        raise ConfigError("config field 'tree_search.api_token' must be a non-empty string")

    def _positive_number(key: str, default: float) -> float:
        value = _opt(sec, key, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            raise ConfigError(f"config field 'tree_search.{key}' must be a positive number")
        return float(value)

    def _positive_int(key: str, default: int) -> int:
        value = _opt(sec, key, default)
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ConfigError(f"config field 'tree_search.{key}' must be a positive integer")
        return value

    timeout_s = _positive_number("timeout_s", 240.0)
    index_timeout_s = _positive_number("index_timeout_s", 1800.0)
    max_nodes = _positive_int("max_nodes", 5)
    max_loops = _positive_int("max_loops", 3)
    max_token_budget = _positive_int("max_token_budget", 32000)

    allowed_roots_raw = _opt(sec, "allowed_roots", [])
    if not isinstance(allowed_roots_raw, list) or any(
        not isinstance(r, str) or not r.strip() for r in allowed_roots_raw
    ):
        raise ConfigError(
            "config field 'tree_search.allowed_roots' must be a list of non-empty strings"
        )
    denied_raw = _opt(sec, "denied_substrings", [".env", ".git", "data/db"])
    if not isinstance(denied_raw, list) or any(not isinstance(d, str) for d in denied_raw):
        raise ConfigError(
            "config field 'tree_search.denied_substrings' must be a list of strings"
        )

    # 跨字段要求放最后：先保证各字段自身格式合法，再校验 enabled 组合约束。
    if enabled:
        parsed = urllib.parse.urlsplit(base_url)
        if parsed.scheme != "http" or (parsed.hostname or "") not in _TREE_SEARCH_LOOPBACK_HOSTS:
            raise ConfigError(
                "config field 'tree_search.base_url' must be an http URL on loopback "
                "(127.0.0.1 / localhost / ::1) when enabled=true"
            )
        if not allowed_roots_raw:
            raise ConfigError(
                "config field 'tree_search.allowed_roots' must be non-empty when enabled=true"
            )
        if api_token is None or _is_unresolved_env(api_token):
            raise ConfigError(
                "config field 'tree_search.api_token' is required when enabled=true"
                " (unresolved ${...} placeholders count as missing)"
            )

    # 白名单按项目根锚定（ROOT_ANCHOR_SPEC RA2，与 agentic_search 同法）。
    allowed_roots = [str(resolve_data_path(raw_root)) for raw_root in allowed_roots_raw]

    known = {
        "enabled", "backend", "base_url", "api_token", "timeout_s", "index_timeout_s",
        "max_nodes", "max_loops", "max_token_budget", "allowed_roots", "denied_substrings",
    }
    return TreeSearchConfig(
        enabled=enabled,
        backend=backend,
        base_url=base_url,
        api_token=api_token,
        timeout_s=timeout_s,
        index_timeout_s=index_timeout_s,
        max_nodes=max_nodes,
        max_loops=max_loops,
        max_token_budget=max_token_budget,
        allowed_roots=allowed_roots,
        denied_substrings=list(denied_raw),
        extra=_extra(sec, known),
    )


def _build_api(sec: dict[str, Any]) -> ApiSettings:
    """api 为可选节，缺失时由调用方传空 dict 走默认值。"""
    defaults = ApiSettings()

    def _flag(key: str, default: bool) -> bool:
        value = _opt(sec, key, default)
        if not isinstance(value, bool):
            raise ConfigError(f"config field 'api.{key}' must be a boolean, got {value!r}")
        return value

    def _text(key: str, default: str) -> str:
        value = _opt(sec, key, default)
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(f"config field 'api.{key}' must be a non-empty string")
        return value.strip()

    port = _opt(sec, "port", defaults.port)
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise ConfigError(f"config field 'api.port' must be an integer in [1, 65535], got {port!r}")
    api_token = _opt(sec, "api_token")
    if api_token is not None and not isinstance(api_token, str):
        raise ConfigError("config field 'api.api_token' must be a string or null")
    origins = _opt(sec, "allowed_origins", list(defaults.allowed_origins))
    if not isinstance(origins, list) or any(
        not isinstance(o, str) or not o.strip() for o in origins
    ):
        raise ConfigError("config field 'api.allowed_origins' must be a list of non-empty strings")
    max_upload_mb = _opt(sec, "max_upload_mb", defaults.max_upload_mb)
    if isinstance(max_upload_mb, bool) or not isinstance(max_upload_mb, int) or max_upload_mb < 1:
        raise ConfigError(f"config field 'api.max_upload_mb' must be a positive integer, got {max_upload_mb!r}")
    return ApiSettings(
        enabled=_flag("enabled", defaults.enabled),
        host=_text("host", defaults.host),
        port=port,
        api_token=api_token,
        allowed_origins=[o.strip() for o in origins],
        serve_ui=_flag("serve_ui", defaults.serve_ui),
        static_dir=_text("static_dir", defaults.static_dir),
        tasks_db=_text("tasks_db", defaults.tasks_db),
        max_upload_mb=max_upload_mb,
        deep_progress_stream=_flag("deep_progress_stream", defaults.deep_progress_stream),
    )


def validate_settings(settings: Settings) -> None:
    """集中化的必填字段检查。

    ``load_settings`` 在构造时已做了一次必填校验；本函数对外暴露同样的检查能力，
    便于在配置被修改后或测试中独立调用。任何缺失/非法字段均抛出 ``ConfigError``，
    错误信息包含字段路径（例如 ``embedding.provider``）。
    """
    # 重新对每个已建模字段做非空/类型断言（构造时已校验，这里做防御性二次检查）。
    checks: list[tuple[str, Any]] = [
        ("llm.provider", settings.llm.provider),
        ("llm.model", settings.llm.model),
        ("embedding.provider", settings.embedding.provider),
        ("embedding.model", settings.embedding.model),
        ("vision_llm.provider", settings.vision_llm.provider),
        ("vision_llm.model", settings.vision_llm.model),
        ("vector_store.backend", settings.vector_store.backend),
        ("retrieval.sparse_backend", settings.retrieval.sparse_backend),
        ("retrieval.fusion_algorithm", settings.retrieval.fusion_algorithm),
        ("rerank.backend", settings.rerank.backend),
    ]
    for path, value in checks:
        if value is None or (isinstance(value, str) and value.strip() == ""):
            raise ConfigError(f"empty required field: {path}")
    if not settings.evaluation.backends:
        raise ConfigError("invalid field: evaluation.backends must be a non-empty list")

    # 跨节校验（MODE_ROUTER_SPEC MR1）：各节自身合法后，再校验节间组合约束。
    mode_router = settings.mode_router
    if mode_router.fallback_retrieval in ("agentic_fast", "agentic_deep"):
        if not settings.agentic_search.enabled:
            raise ConfigError(
                f"config field 'mode_router.fallback_retrieval' value "
                f"{mode_router.fallback_retrieval!r} requires agentic_search.enabled=true"
            )
        if mode_router.fallback_retrieval == "agentic_deep" and not settings.agentic_search.allow_deep:
            raise ConfigError(
                "config field 'mode_router.fallback_retrieval' value 'agentic_deep'"
                " requires agentic_search.allow_deep=true"
            )
    if settings.chat.default_retrieval == "auto" and not mode_router.enabled:
        raise ConfigError(
            "config field 'chat.default_retrieval' value 'auto' requires mode_router.enabled=true"
        )
    # 跨节校验（PAGEINDEX_TREE_RETRIEVAL_SPEC §3.2 / §3.3）：默认检索模式
    # longdoc 要求树检索 sidecar 已启用。
    if settings.chat.default_retrieval == "longdoc" and not settings.tree_search.enabled:
        raise ConfigError(
            "config field 'chat.default_retrieval' value 'longdoc' requires tree_search.enabled=true"
        )


def load_settings(path: str | os.PathLike[str] | None = None) -> Settings:
    """读取 YAML -> 解析为 Settings -> 校验必填字段。

    Args:
        path: 配置文件路径。缺省（``None``）时按项目根锚定取
            ``<项目根>/config/settings.yaml``（ROOT_ANCHOR_SPEC RA1，
            项目根由 :func:`core.project_root.resolve_project_root` 解析，
            ``RAG_PROJECT_ROOT`` 可覆盖）；**显式传入的相对路径仍按进程
            CWD 解析**（CLI 用户输入路径的既有语义，Out of Scope 不改）。

    Returns:
        ``Settings`` 对象。

    Raises:
        ConfigError: 配置文件缺失、不可解析或缺少必填字段时。
        FileNotFoundError: 配置文件不存在时（由调用方决定是否转成 ConfigError）。
    """
    if path is None:
        path = resolve_project_root() / "config" / "settings.yaml"
    p = Path(path)
    if not p.exists():
        raise ConfigError(f"config file not found: {p}")
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"failed to parse YAML config {p}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"config root must be a mapping, got {type(data).__name__}")

    # 逐节构建并做必填校验。
    llm = _build_llm(_require_section(data, "llm"))
    embedding = _build_embedding(_require_section(data, "embedding"))
    vision_llm = _build_vision_llm(_require_section(data, "vision_llm"))
    vector_store = _build_vector_store(_require_section(data, "vector_store"))
    retrieval = _build_retrieval(_require_section(data, "retrieval"))
    rerank = _build_rerank(_require_section(data, "rerank"))
    evaluation = _build_evaluation(_require_section(data, "evaluation"))

    # 可选节：缺失时使用默认值。
    splitter_sec = data.get("splitter") or {}
    obs_sec = data.get("observability") or {}
    ingestion_sec = data.get("ingestion") or {}
    agentic_sec = data.get("agentic_search") or {}
    if not isinstance(splitter_sec, dict):
        raise ConfigError("config section 'splitter' must be a mapping")
    if not isinstance(obs_sec, dict):
        raise ConfigError("config section 'observability' must be a mapping")
    if not isinstance(ingestion_sec, dict):
        raise ConfigError("config section 'ingestion' must be a mapping")
    if not isinstance(agentic_sec, dict):
        raise ConfigError("config section 'agentic_search' must be a mapping")
    chat_sec = data.get("chat") or {}
    if not isinstance(chat_sec, dict):
        raise ConfigError("config section 'chat' must be a mapping")
    mode_router_sec = data.get("mode_router") or {}
    if not isinstance(mode_router_sec, dict):
        raise ConfigError("config section 'mode_router' must be a mapping")
    tree_search_sec = data.get("tree_search") or {}
    if not isinstance(tree_search_sec, dict):
        raise ConfigError("config section 'tree_search' must be a mapping")
    api_sec = data.get("api") or {}
    if not isinstance(api_sec, dict):
        raise ConfigError("config section 'api' must be a mapping")
    splitter = _build_splitter(splitter_sec)
    observability = _build_observability(obs_sec)
    ingestion = _build_ingestion(ingestion_sec)
    agentic_search = _build_agentic_search(agentic_sec)
    chat = _build_chat(chat_sec)
    mode_router = _build_mode_router(mode_router_sec)
    tree_search = _build_tree_search(tree_search_sec)
    api = _build_api(api_sec)

    settings = Settings(
        llm=llm,
        embedding=embedding,
        vision_llm=vision_llm,
        vector_store=vector_store,
        splitter=splitter,
        retrieval=retrieval,
        rerank=rerank,
        evaluation=evaluation,
        observability=observability,
        ingestion=ingestion,
        agentic_search=agentic_search,
        chat=chat,
        mode_router=mode_router,
        tree_search=tree_search,
        api=api,
        raw=data,
    )
    validate_settings(settings)
    return settings
