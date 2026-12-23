"""Typed Pydantic v2 configuration schema covering all Section 3.2 categories."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from backend.contracts.common import BaseContract, make_id, utc_now
from backend.contracts.models import ModelCatalogEntry, ModelProfile
from backend.contracts.policies import AutonomyLevel, PermissionLevel
from backend.intelligence.providers.catalog import SPECTOR_FREE_FALLBACK_CHAIN
from backend.security.command_policy import validate_guard_rule_spec


class SystemConfig(BaseContract):
    operation_mode: Literal["local_first", "hybrid"] = "local_first"
    offline_mode: Literal["strict", "hybrid"] = "hybrid"
    timezone: str = Field(default="America/Sao_Paulo", min_length=1)
    data_dir: str = Field(default="data", min_length=1)


class ModelsConfig(BaseContract):
    default_provider: str = Field(default="local", min_length=1)
    local_endpoint: str = Field(default="http://127.0.0.1:11434", min_length=1)
    llama_cpp_endpoint: str = Field(default="http://127.0.0.1:8080", min_length=1)
    models_dir: str = Field(default="data/models", min_length=1)
    cloud_monthly_budget_usd: float = Field(default=10.0, ge=0.0)
    cloud_prices_per_million: dict[str, tuple[float, float, float]] = Field(
        default_factory=lambda: {"gpt-4o-mini": (0.15, 0.60, 0.075)}
    )
    default_model: str = Field(default="qwen2.5:3b", min_length=1)
    num_ctx: int = Field(default=4096, ge=512, le=131072)
    profiles: dict[str, str] = Field(
        default_factory=lambda: {
            "knowledge": "qwen2.5:3b",
            "general": "qwen2.5:3b",
            "specialist": "qwen3:4b-instruct",
            "deep_reasoning": "qwen3:4b-instruct",
        }
    )
    catalog: list[ModelCatalogEntry] = Field(default_factory=list)


class RoutingConfig(BaseContract):
    strategy: Literal["adaptive", "fixed"] = "adaptive"
    default_profile: ModelProfile = ModelProfile.GENERAL
    preserve_context_on_switch: bool = True


class PersonalityConfig(BaseContract):
    current_tone: Literal["adaptive", "direct", "technical", "formal", "casual"] = "adaptive"
    custom_instructions: str = Field(default="", max_length=1000)
    humor_level: float = Field(default=0.35, ge=0.0, le=1.0)
    sarcasm_level: float = Field(default=0.15, ge=0.0, le=1.0)
    empathy_level: float = Field(default=0.70, ge=0.0, le=1.0)
    formality_level: float = Field(default=0.50, ge=0.0, le=1.0)
    energy_level: float = Field(default=0.65, ge=0.0, le=1.0)
    interaction_context: Literal["adaptive", "routine", "informal"] = "adaptive"


class AutonomyConfig(BaseContract):
    default_level: AutonomyLevel = AutonomyLevel.COLLABORATOR
    domain_levels: dict[str, AutonomyLevel] = Field(default_factory=dict)


class GuardCommandRule(BaseContract):
    """Operator-defined command authorization rule (trusted / blocked / require_approval)."""

    id: str = Field(default_factory=lambda: make_id("rule"), min_length=1, max_length=64)
    mode: Literal["trusted", "blocked", "require_approval"]
    pattern: str = Field(min_length=1, max_length=240)
    match: Literal["executable", "prefix", "exact"] = "prefix"
    allowed_dirs: list[str] = Field(default_factory=list)
    note: str = Field(default="", max_length=240)
    created_by: str = Field(default="operator", min_length=1, max_length=64)
    created_at: str = Field(default_factory=lambda: utc_now().isoformat())

    @model_validator(mode="after")
    def _validate_rule_safety(self) -> "GuardCommandRule":
        normalized = validate_guard_rule_spec(
            mode=self.mode,
            pattern=self.pattern,
            match=self.match,
            allowed_dirs=self.allowed_dirs,
        )
        object.__setattr__(self, "pattern", normalized)
        return self


class PermissionsConfig(BaseContract):
    default_max_auto: PermissionLevel = PermissionLevel.P1
    allowed_project_dirs: list[str] = Field(default_factory=lambda: ["/home/borges/dev"])
    allowed_shell_dirs: list[str] = Field(
        default_factory=lambda: ["/home/borges/dev", "/home/borges/minha-mente"]
    )
    blocked_shell_patterns: list[str] = Field(default_factory=list)
    command_rules: list[GuardCommandRule] = Field(default_factory=list)
    allow_model_self_grant: Literal[False] = False

    @field_validator("default_max_auto")
    @classmethod
    def _reject_sensitive_default(cls, value: PermissionLevel) -> PermissionLevel:
        if value in (PermissionLevel.P3, PermissionLevel.P4):
            raise ValueError("default_max_auto cannot be P3 or P4")
        return value

    @model_validator(mode="after")
    def _validate_rules_within_allowed_dirs(self) -> "PermissionsConfig":
        for rule in self.command_rules:
            if rule.allowed_dirs:
                validate_guard_rule_spec(
                    mode=rule.mode,
                    pattern=rule.pattern,
                    match=rule.match,
                    allowed_dirs=rule.allowed_dirs,
                    configured_allowed_dirs=self.allowed_shell_dirs,
                )
        return self


class CommunicationConfig(BaseContract):
    immediate_acknowledgement: bool = True
    progress_updates: Literal["adaptive", "verbose", "minimal"] = "adaptive"
    notify_on_discovery: bool = True
    notify_on_failure: bool = True
    notify_on_completion: bool = True
    suppress_redundant_updates: bool = True
    allow_background_interaction: bool = True
    browser_mode: str = "ambos"
    browser_preferred: str = "zen-browser"
    capture_dir: str = "/tmp/oros-captures"


class MemoryConfig(BaseContract):
    persistent_enabled: bool = True
    fts5_enabled: bool = True
    retention_days: int = Field(default=365, ge=1, le=3650)
    max_short_term_turns: int = Field(default=12, ge=1, le=200)


class ExecutionConfig(BaseContract):
    max_concurrent_tasks: int = Field(default=3, ge=1, le=64)
    resource_aware: bool = True
    persistent_jobs: bool = True
    default_timeout_seconds: int = Field(default=60, ge=1, le=3600)


class ResourcesConfig(BaseContract):
    max_cpu_percent: int = Field(default=85, ge=10, le=100)
    max_ram_percent: int = Field(default=85, ge=10, le=100)
    max_vram_mb: int = Field(default=3400, ge=256, le=262144)
    whisper_vram_reserve_mb: int = Field(default=1400, ge=0, le=16384)
    gpu_inference_exclusive: bool = True
    model_idle_unload_seconds: float = Field(default=300.0, ge=0.0, le=86400.0)
    lifecycle_poll_interval_seconds: float = Field(default=15.0, ge=0.05, le=3600.0)


class KnowledgeConfig(BaseContract):
    vault_path: str = Field(default="/home/borges/minha-mente", min_length=1)
    selective_retrieval: bool = True
    backup_before_edit: bool = True


class SpeechConfig(BaseContract):
    default_model: Literal["tiny", "base", "small", "medium"] = "base"
    device: Literal["cpu", "cuda", "auto"] = "cpu"
    compute_type: str = Field(default="int8", min_length=1)
    language: str = Field(default="pt", min_length=2, max_length=10)
    beam_size: int = Field(default=2, ge=1, le=10)
    vad_enabled: bool = True
    vad_threshold: float = Field(default=0.25, ge=0.0, le=1.0)
    vad_min_silence_ms: int = Field(default=550, ge=50, le=5000)
    vad_speech_pad_ms: int = Field(default=320, ge=0, le=2000)
    vad_min_speech_ms: int = Field(default=180, ge=40, le=2000)
    vad_rms_threshold: float = Field(default=0.008, ge=0.0001, le=0.5)
    confidence_min_score: float = Field(default=0.65, ge=0.0, le=1.0)
    confidence_max_no_speech_prob: float = Field(default=0.68, ge=0.0, le=1.0)
    confidence_min_avg_logprob: float = Field(default=-0.85, ge=-5.0, le=0.0)
    vocabulary_path: str = Field(
        default="backend/config/defaults/speech_vocabulary.yaml", min_length=1
    )
    custom_terms: list[str] = Field(default_factory=list)
    hotwords_exclude: list[str] = Field(default_factory=lambda: [".cache", "agy", "py"])
    conservative_correction: bool = True
    vram_estimate_mb_gpu: int = Field(default=1400, ge=256, le=16384)
    coordinate_vram_with_router: bool = True


class EvolutionConfig(BaseContract):
    enabled: bool = True
    prompt_changes: Literal["configurable", "approval_required", "disabled"] = "configurable"
    personality_changes: Literal["configurable", "approval_required", "disabled"] = "configurable"
    core_changes_require_approval: Literal[True] = True
    security_changes_require_approval: Literal[True] = True


DEFAULT_PLACEHOLDER_BILLING_ACCOUNT_REF = "default-zero-cost"


class GooglePlacesBillingConfig(BaseContract):
    mode: Literal["zero_cost"] = "zero_cost"
    monthly_budget_brl: Literal[0.0] = 0.0
    allow_paid_overage: Literal[False] = False
    safety_margin_percent: int = Field(default=5, ge=1, le=50)
    fail_closed: Literal[True] = True
    require_verified_sku: Literal[True] = True
    require_exclusive_billing_declaration: bool = True
    block_on_catalog_expiration: bool = True
    block_on_billing_discrepancy: bool = True
    block_on_detected_cost: Literal[True] = True
    reset_timezone: str = "America/Los_Angeles"
    max_catalog_age_days: int = Field(default=90, ge=1, le=365)
    persist_usage: Literal[True] = True
    atomic_reservations: Literal[True] = True
    count_uncertain_requests: Literal[True] = True
    count_retries: Literal[True] = True
    count_pagination: Literal[True] = True


class GooglePlacesQuotasConfig(BaseContract):
    distribution_mode: Literal["adaptive", "intensive"] = "adaptive"
    monthly_hard_limit: Literal[True] = True
    daily_limit: bool = True
    minute_limit: bool = True
    per_search_limit: bool = True
    max_requests_per_search: int = Field(default=5, ge=1, le=50)


class GooglePlacesRequestsConfig(BaseContract):
    allow_wildcard_fieldmask: Literal[False] = False
    allow_unknown_fields: Literal[False] = False
    allow_direct_requests: Literal[False] = False
    auto_fetch_photos: bool = False
    auto_fetch_reviews: bool = False
    allow_legacy_api: Literal[False] = False


class GooglePlacesRoutingConfig(BaseContract):
    prefer_free_skus: bool = True
    optimize_quota_usage: bool = True
    automatic_fallback: bool = True
    fallback_providers: list[str] = Field(
        default_factory=lambda: ["browser_use_maps_fallback"]
    )


class GooglePlacesConfig(BaseContract):
    enabled: bool = False
    licensing_authorized: bool = False
    licensing_authorization_mode: Literal["none", "operator_declared"] = "none"
    licensing_authorized_by: str = ""
    licensing_authorized_at: str = ""
    exclusive_billing_declared: bool = False
    exclusive_billing_declared_by: str = ""
    exclusive_billing_declared_at: str = ""
    billing_account_ref: str = Field(default=DEFAULT_PLACEHOLDER_BILLING_ACCOUNT_REF, min_length=1)
    billing: GooglePlacesBillingConfig = Field(default_factory=GooglePlacesBillingConfig)
    quotas: GooglePlacesQuotasConfig = Field(default_factory=GooglePlacesQuotasConfig)
    requests: GooglePlacesRequestsConfig = Field(default_factory=GooglePlacesRequestsConfig)
    routing: GooglePlacesRoutingConfig = Field(default_factory=GooglePlacesRoutingConfig)

    @property
    def is_placeholder_billing_ref(self) -> bool:
        return self.billing_account_ref.strip().lower() == DEFAULT_PLACEHOLDER_BILLING_ACCOUNT_REF

    @property
    def billing_account_status(self) -> str:
        # Never report "verified" for placeholder or operator-only declarations.
        if self.exclusive_billing_declared:
            return "operator_declared_exclusive"
        if self.is_placeholder_billing_ref:
            return "unverified_placeholder"
        return "unverified_unconfirmed"

    @property
    def licensing_status(self) -> str:
        return "operator_authorized_unverified_legal" if self.licensing_authorized else "unauthorized"


class SpectorPricingConfig(BaseContract):
    """Explicit commercial pricing parameters (None means pending configuration)."""

    hourly_cost_brl: float | None = Field(default=None, gt=0)
    target_margin_rate: float | None = Field(default=None, ge=0.0, lt=1.0)
    proportional_tax_rate: float | None = Field(default=None, ge=0.0, lt=1.0)
    expenses_brl: float = Field(default=0.0, ge=0.0)
    setup_infra_brl: float = Field(default=0.0, ge=0.0)
    monthly_infra_brl: float = Field(default=0.0, ge=0.0)
    integration_unit_cost_brl: float = Field(default=0.0, ge=0.0)


class SpectorBigQueryConfig(BaseContract):
    """BigQuery + Base dos Dados regional CNPJ feeder settings (Zero-Cost default)."""

    enabled: bool = False
    project_id: str = ""
    credentials_path: str = ""
    sandbox_only: bool = True
    allow_paid_queries: Literal[False] = False
    monthly_free_limit_bytes: int = Field(default=1_099_511_627_776, ge=1_048_576)
    safety_margin_percent: int = Field(default=10, ge=1, le=50)
    max_bytes_per_query: int = Field(default=10 * 1024**3, ge=1_048_576)
    quota_db_path: str = "data/spector-bigquery-quota.sqlite3"
    auto_prepare_region: bool = False
    include_simples: bool = False
    dataset_project: str = "basedosdados"
    dataset_name: str = "br_rf_cnpj"


class SpectorConfig(BaseContract):
    enabled: bool = True
    default_provider: Literal["local", "llama_cpp", "openai", "groq", "gemini", "openrouter"] = "local"
    task_providers: dict[str, Literal["local", "llama_cpp", "openai", "groq", "gemini", "openrouter"]] = Field(
        default_factory=dict
    )
    task_models: dict[str, str] = Field(default_factory=dict)
    openai_model: str = "gpt-4o-mini"
    free_models_only: bool = True
    free_fallback_chain: list[str] = Field(default_factory=lambda: list(SPECTOR_FREE_FALLBACK_CHAIN))
    max_output_tokens: int = Field(default=512, ge=1, le=16384)
    default_city: str = ""
    default_state: str = ""
    default_region: str = ""
    default_radius_km: int = Field(default=30, ge=5, le=250)
    default_country: str = "BR"
    default_max_candidates: int = Field(default=10, ge=1, le=50)
    default_min_rating: float = Field(default=4.0, ge=0.0, le=5.0)
    auto_enrich_corporate: bool = True
    auto_deep_scan: bool = False
    free_sources_only: bool = True
    auto_outreach: bool = False
    enabled_sources: list[str] = Field(
        default_factory=lambda: ["google_places", "browser_use_maps_fallback"]
    )
    cnpj_local_path: str = "data/spector-cnpj-local.sqlite3"
    bigquery: SpectorBigQueryConfig = Field(default_factory=SpectorBigQueryConfig)
    google_places: GooglePlacesConfig = Field(default_factory=GooglePlacesConfig)
    pricing: SpectorPricingConfig = Field(default_factory=SpectorPricingConfig)
    service_catalog_overrides: dict[str, dict[str, Any]] = Field(default_factory=dict)
    out_of_scope_items: list[str] = Field(
        default_factory=lambda: [
            "Hardware, equipamentos físicos, servidores locais ou infraestrutura predial/elétrica",
            "Logística física, transporte, frete, entrega ou operação presencial",
            "Gestão de tráfego pago, compra de mídia/anúncios, social media ou produção de conteúdo",
            "Assessoria contábil, fiscal, jurídica ou financeira",
            "Mão de obra operacional ou atendimento humano terceirizado fora de software e automação",
        ]
    )


class ResearchRuntimeConfig(BaseContract):
    """Configuração do O.R.O.S. Research Runtime (Answer Engine compartilhado)."""

    enabled: bool = True
    searxng_url: str = Field(default="http://127.0.0.1:8081", min_length=1)
    redis_url: str = Field(default="redis://127.0.0.1:6379/0", min_length=1)
    qdrant_url: str = Field(default="http://127.0.0.1:6333", min_length=1)
    qdrant_collection: str = Field(default="oros_research", min_length=1)
    embedding_model: str = Field(default="BAAI/bge-m3", min_length=1)
    reranker_model: str = Field(default="BAAI/bge-reranker-v2-m3", min_length=1)
    max_parallel_queries: int = Field(default=5, ge=1, le=20)
    cache_ttl_seconds: int = Field(default=86400, ge=60, le=604800)
    max_chars_per_source: int = Field(default=6000, ge=200, le=20000)
    allow_playwright_fallback: bool = False
    cloud_model_for_complex_reasoning: bool = False
    monthly_cloud_budget_usd: float = Field(default=10.0, ge=0.0)


_PLAIN_API_KEY_RE = re.compile(
    r"(?:^|[\s=:])(?:sk-[A-Za-z0-9_-]{12,}|AIza[0-9A-Za-z_-]{20,}|Bearer\s+[A-Za-z0-9._-]{16,})"
)


class VoiceAsrConfig(BaseContract):
    provider: Literal["local"] = "local"
    model: str = Field(default="auto", min_length=1)
    language: Literal["auto", "pt", "en"] = "auto"
    partial_interval_ms: int = Field(default=320, ge=80, le=2000)
    window_overlap_ms: int = Field(default=400, ge=0, le=2000)
    max_window_seconds: float = Field(default=12.0, ge=2.0, le=30.0)
    engine: Literal["faster-whisper", "nemotron"] = "nemotron"
    nemotron_python: str = Field(default=".venv-nemotron/bin/python", min_length=1)


class VoiceTtsConfig(BaseContract):
    # Legacy defaults load existing YAML; active TTS selection is persisted
    # by backend.voice_manager.config.ActiveVoiceConfig.
    provider: Literal["local"] = "local"
    model: str = Field(default="auto", min_length=1)
    voice: str = Field(default="piper:pt_BR-cadu-medium", min_length=1)
    rate: str = Field(default="+2%", min_length=1)
    min_chunk_chars: int = Field(default=28, ge=8, le=240)
    max_chunk_chars: int = Field(default=180, ge=40, le=600)


class VoiceLlmConfig(BaseContract):
    provider: Literal["local", "llama_cpp", "api"] = "local"
    model: str = Field(default="auto", min_length=1)
    fallback: Literal["local", "llama_cpp", "none"] = "local"
    api_model: str = Field(default="gpt-4o-mini", min_length=1)
    api_provider: str = Field(default="openai", min_length=1)
    api_key_env: str = Field(default="OPENAI_API_KEY", min_length=1)
    timeout_seconds: float = Field(default=25.0, ge=1.0, le=180.0)

    @field_validator("api_key_env")
    @classmethod
    def _validate_api_key_env_name(cls, value: str) -> str:
        if _PLAIN_API_KEY_RE.search(value) or not re.match(r"^[A-Z][A-Z0-9_]{2,63}$", value):
            raise ValueError("api_key_env must be an environment variable name, never a literal secret")
        return value


class VoiceAudioConfig(BaseContract):
    input_device: str = Field(default="default", min_length=1)
    output_device: str = Field(default="default", min_length=1)
    sample_rate: int = Field(default=16000, ge=8000, le=48000)
    frame_ms: int = Field(default=20, ge=10, le=100)
    capture_queue_max_frames: int = Field(default=150, ge=10, le=2000)
    playback_queue_max_chunks: int = Field(default=64, ge=4, le=512)
    aec_enabled: bool = True
    aec_filter_length: int = Field(default=256, ge=64, le=2048)
    aec_step_size: float = Field(default=0.25, gt=0.0, le=1.0)


class VoiceRealtimeConfig(BaseContract):
    enabled: bool = True
    barge_in: bool = True
    continuous_capture: bool = True
    barge_in_min_speech_ms: int = Field(default=140, ge=40, le=1500)
    end_of_turn_silence_ms: int = Field(default=400, ge=150, le=4000)
    short_pause_tolerance_ms: int = Field(default=200, ge=50, le=2000)
    max_turn_seconds: float = Field(default=20.0, ge=3.0, le=120.0)
    allow_silent_profile_switch: Literal[False] = False
    require_confirmation: bool = False


class VoiceConfig(BaseContract):
    profile: Literal["local", "hybrid"] = "local"
    asr: VoiceAsrConfig = Field(default_factory=VoiceAsrConfig)
    tts: VoiceTtsConfig = Field(default_factory=VoiceTtsConfig)
    llm: VoiceLlmConfig = Field(default_factory=VoiceLlmConfig)
    audio: VoiceAudioConfig = Field(default_factory=VoiceAudioConfig)
    realtime: VoiceRealtimeConfig = Field(default_factory=VoiceRealtimeConfig)

    @model_validator(mode="after")
    def _validate_profile_consistency(self) -> "VoiceConfig":
        # Reject any plaintext API key pattern accidentally placed inside config fields
        for val in (self.asr.model, self.tts.model, self.tts.voice, self.llm.model, self.llm.api_model):
            if _PLAIN_API_KEY_RE.search(val):
                raise ValueError("Plaintext API keys must never be stored in VoiceConfig")
        if self.profile == "local" and self.llm.provider not in ("local", "llama_cpp"):
            raise ValueError("Voice profile 'local' requires llm.provider to be 'local' or 'llama_cpp'")
        if self.profile == "hybrid" and self.llm.provider != "api":
            raise ValueError("Voice profile 'hybrid' requires llm.provider to be 'api'")
        if self.realtime.short_pause_tolerance_ms >= self.realtime.end_of_turn_silence_ms:
            raise ValueError("short_pause_tolerance_ms must be smaller than end_of_turn_silence_ms")
        return self


class IntelligenceConfig(BaseContract):
    """Grupos lógicos de roteamento e provedores de inteligência (Fase 2).

    Os grupos são categorias de roteamento, não nomes fixos de provedor.
    O usuário escolhe modelos e prioridades pela interface.
    """

    execution_mode: Literal["local", "cloud"] = "cloud"
    local_provider: Literal["local", "llama_cpp"] = "local"
    local_model: str = Field(default="auto", min_length=1)
    cloud_strategy: Literal["litellm_auto", "fixed"] = "litellm_auto"
    cloud_provider: str = ""
    cloud_model: str = ""
    routing_groups: dict[str, list[str]] = Field(
        default_factory=lambda: {
            "oros-primary": [],
            "oros-fast": [],
            "oros-reasoning": [],
            "oros-backup": [],
            "oros-local": [],
        }
    )
    cloud_budget_enabled: bool = Field(default=True, ge=0, le=1)


class OrosConfig(BaseContract):
    """Root validated O.R.O.S. configuration model."""

    system: SystemConfig = Field(default_factory=SystemConfig)
    models: ModelsConfig = Field(default_factory=ModelsConfig)
    routing: RoutingConfig = Field(default_factory=RoutingConfig)
    personality: PersonalityConfig = Field(default_factory=PersonalityConfig)
    autonomy: AutonomyConfig = Field(default_factory=AutonomyConfig)
    permissions: PermissionsConfig = Field(default_factory=PermissionsConfig)
    communication: CommunicationConfig = Field(default_factory=CommunicationConfig)
    memory: MemoryConfig = Field(default_factory=MemoryConfig)
    execution: ExecutionConfig = Field(default_factory=ExecutionConfig)
    resources: ResourcesConfig = Field(default_factory=ResourcesConfig)
    knowledge: KnowledgeConfig = Field(default_factory=KnowledgeConfig)
    speech: SpeechConfig = Field(default_factory=SpeechConfig)
    evolution: EvolutionConfig = Field(default_factory=EvolutionConfig)
    spector: SpectorConfig = Field(default_factory=SpectorConfig)
    research_runtime: ResearchRuntimeConfig = Field(default_factory=ResearchRuntimeConfig)
    voice: VoiceConfig = Field(default_factory=VoiceConfig)
    intelligence: IntelligenceConfig = Field(default_factory=IntelligenceConfig)
