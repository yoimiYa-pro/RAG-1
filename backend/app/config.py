"""Application configuration (M13)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_DASHSCOPE_PROVIDERS = frozenset({"dashscope", "cloud", "api", "openai"})

# backend/app/config.py -> repo root (dev.ps1 run uses cwd=backend/)
_PROJECT_ROOT = Path(__file__).resolve().parents[2]

_DEFAULT_ALLOWED_UPLOAD_MIME: frozenset[str] = frozenset(
    {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "text/markdown",
        "text/plain",
        "application/octet-stream",
    }
)

_MULTIMODAL_UPLOAD_MIME: frozenset[str] = frozenset(
    {
        "image/png",
        "image/jpeg",
        "image/webp",
        "image/gif",
    }
)


def effective_allowed_upload_mime(settings: Settings) -> frozenset[str]:
    """MIME whitelist; image types allowed only when multimodal ingest is enabled."""
    base = settings.allowed_upload_mime
    if settings.multimodal_enabled:
        return base | _MULTIMODAL_UPLOAD_MIME
    return base


def default_allowed_upload_mime() -> frozenset[str]:
    """Return the default upload MIME whitelist."""
    return _DEFAULT_ALLOWED_UPLOAD_MIME


def _env_file_candidates() -> tuple[str | Path, ...]:
    root_env = _PROJECT_ROOT / ".env"
    cwd_env = Path(".env")
    files: list[str | Path] = []
    if root_env.is_file():
        files.append(root_env)
    if cwd_env.is_file() and cwd_env.resolve() != root_env.resolve():
        files.append(cwd_env)
    return tuple(files) if files else (".env",)


class Settings(BaseSettings):
    """Runtime settings loaded from environment / .env file."""

    model_config = SettingsConfigDict(
        env_file=_env_file_candidates(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_provider: str = "deepseek"
    llm_timeout_sec: float = 60.0
    llm_max_retries: int = 3
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-chat"
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_model: str = "llama3.2"
    config_validation_enabled: bool = True
    expected_embedding_dimensions: int = 1024
    # local | dashscope (Alibaba Bailian OpenAI-compatible embeddings)
    embedding_provider: str = "dashscope"
    embedding_dimensions: int = 1024
    bge_model_path: str = "BAAI/bge-m3"
    bge_use_mock: bool = False
    bge_use_query_instruction: bool = True
    # auto | cpu | cuda | cuda:0 (local BGE only)
    bge_device: str = "cpu"
    dashscope_api_key: str = ""
    dashscope_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    dashscope_embedding_model: str = "text-embedding-v4"
    qdrant_url: str = "http://localhost:6333"
    sqlite_url: str = "sqlite+aiosqlite:///./data/rag.db"
    file_store_dir: str = "./data/files"
    chunk_size: int = 512
    chunk_overlap: int = 64
    embedding_batch_size: int = 32
    top_k: int = 5
    rerank_enabled: bool = False
    rerank_model_path: str = "BAAI/bge-reranker-v2-m3"
    rerank_use_mock: bool = False
    retrieve_candidate_k: int = 20
    hybrid_search_enabled: bool = False
    score_threshold: float = 0.0
    citation_alignment_enabled: bool = False
    query_rewrite_enabled: bool = False
    query_rewrite_mode: str = "multi_query"
    query_rewrite_max_queries: int = 3
    scoped_qa_enabled: bool = False
    multi_kb_enabled: bool = False
    default_kb_id: str = "default"
    chinese_chunking_enabled: bool = False
    markdown_structure_chunking_enabled: bool = False
    eval_enabled: bool = False
    eval_dataset_path: str = "./eval/dataset.jsonl"
    metrics_enabled: bool = False
    readiness_enabled: bool = False
    deepseek_health_probe: bool = False
    health_probe_timeout_sec: float = 3.0
    max_context_turns: int = 10
    max_context_tokens: int = 8000
    context_summary_enabled: bool = False
    context_summary_keep_recent_turns: int = 4
    sse_stage_events_enabled: bool = False
    pdf_source_preview_enabled: bool = False
    ocr_enabled: bool = False
    structured_table_parsing_enabled: bool = False
    url_import_enabled: bool = False
    url_fetch_timeout_sec: float = 15.0
    url_max_response_bytes: int = 2_097_152
    folder_watch_enabled: bool = False
    folder_watch_path: str = ""
    folder_watch_debounce_sec: float = 2.0
    folder_watch_processed_path: str = "./data/folder_watch_processed.json"
    near_duplicate_detection_enabled: bool = False
    near_duplicate_similarity_threshold: float = 0.92
    conversation_export_enabled: bool = False
    followup_suggestions_enabled: bool = False
    voice_input_enabled: bool = False
    tts_enabled: bool = False
    knowledge_graph_enabled: bool = False
    multimodal_enabled: bool = False
    multimodal_vision_provider: str = "none"
    multimodal_vision_api_key: str = ""
    multimodal_vision_base_url: str = ""
    multimodal_vision_model: str = ""
    knowledge_graph_max_nodes: int = 150
    knowledge_graph_max_edges: int = 300
    knowledge_graph_max_chunks_per_document: int = 30
    knowledge_graph_min_entity_freq: int = 2
    knowledge_graph_min_cooccur_weight: int = 2
    knowledge_graph_top_entities: int = 60
    log_level: str = "INFO"
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    auth_enabled: bool = False
    auth_token: str = ""
    rate_limit_per_minute: int = 0
    max_upload_size_mb: int = 50
    allowed_upload_mime: Annotated[
        frozenset[str],
        NoDecode,
        Field(default_factory=default_allowed_upload_mime),
    ]

    @field_validator("allowed_upload_mime", mode="before")
    @classmethod
    def _parse_allowed_upload_mime(cls, value: object) -> frozenset[str]:
        if value is None or value == "":
            return default_allowed_upload_mime()
        if isinstance(value, frozenset):
            return value
        if isinstance(value, (set, list, tuple)):
            return frozenset(str(item).strip().lower() for item in value if str(item).strip())
        if isinstance(value, str):
            parts = [part.strip().lower() for part in value.split(",") if part.strip()]
            return frozenset(parts) if parts else default_allowed_upload_mime()
        msg = "allowed_upload_mime must be a comma-separated string or collection of MIME types"
        raise TypeError(msg)

    @model_validator(mode="after")
    def _validate_startup_config(self) -> Settings:
        """Fail fast on inconsistent embedding / provider configuration."""
        if not self.config_validation_enabled:
            return self
        expected = self.expected_embedding_dimensions
        if self.embedding_dimensions != expected:
            msg = (
                f"EMBEDDING_DIMENSIONS 必须与 Qdrant 集合一致 ({expected})，"
                f"当前为 {self.embedding_dimensions}"
            )
            raise ValueError(msg)
        if self._requires_dashscope_api_key() and not self.dashscope_api_key.strip():
            raise ValueError("EMBEDDING_PROVIDER=dashscope 需配置 DASHSCOPE_API_KEY")
        return self

    def _requires_dashscope_api_key(self) -> bool:
        if self.bge_use_mock:
            return False
        return self.embedding_provider.strip().lower() in _DASHSCOPE_PROVIDERS


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings(allowed_upload_mime=default_allowed_upload_mime())


def reset_settings() -> None:
    """Clear settings cache (for tests)."""
    get_settings.cache_clear()
