"""Capability service implementations (M6–M10, M8)."""

from app.services.chunk_strategy import (
    DefaultChunkStrategy,
    StructureAwareChunkStrategy,
    create_chunk_strategy,
)
from app.services.citation_alignment import (
    RegexCitationAligner,
    create_citation_aligner,
    extract_cited_indices,
)
from app.services.context_summarizer import LlmContextSummarizer, create_context_summarizer
from app.services.embedding_bge import (
    BGE_DIM,
    BgeEmbedder,
    MockBgeBackend,
    create_bge_embedder,
    reset_bge_embedder_cache,
)
from app.services.embedding_dashscope import create_dashscope_embedder
from app.services.embedding_factory import create_embedder, reset_embedder_cache
from app.services.eval_harness import OfflineEvalHarness, create_eval_harness
from app.services.followup_suggestions import (
    LlmFollowupSuggestionGenerator,
    create_followup_suggestion_generator,
)
from app.services.llm_deepseek import DeepSeekLLMClient
from app.services.llm_factory import create_llm_client
from app.services.llm_ollama import OllamaLLMClient
from app.services.metrics import (
    CallMetric,
    LoggingMetricsSink,
    NullMetricsSink,
    create_metrics_sink,
    elapsed_ms,
    safe_record,
)
from app.services.multi_query_fusion import dedupe_queries, reciprocal_rank_fusion
from app.services.parser_langchain import (
    LangchainDocumentParser,
    chunk_segments,
    create_document_parser,
)
from app.services.query_rewriter import LlmQueryRewriter, QueryRewriteMode, create_query_rewriter
from app.services.reranker_bge import BgeReranker, create_bge_reranker, reset_bge_reranker_cache
from app.services.retrieval import RetrievalService, create_retrieval_service
from app.services.search_scope import (
    DefaultSearchScopeFilterBuilder,
    create_search_scope_filter_builder,
    normalize_scope_list,
)
from app.services.url_fetch import create_url_fetcher
from app.services.vector_qdrant import QdrantVectorStore
from app.services.web_extract import create_web_content_extractor

__all__ = [
    "DefaultChunkStrategy",
    "StructureAwareChunkStrategy",
    "LlmContextSummarizer",
    "RegexCitationAligner",
    "BgeReranker",
    "BGE_DIM",
    "BgeEmbedder",
    "DeepSeekLLMClient",
    "OllamaLLMClient",
    "create_llm_client",
    "LangchainDocumentParser",
    "create_document_parser",
    "MockBgeBackend",
    "OfflineEvalHarness",
    "CallMetric",
    "LoggingMetricsSink",
    "NullMetricsSink",
    "DefaultSearchScopeFilterBuilder",
    "QdrantVectorStore",
    "LlmQueryRewriter",
    "RetrievalService",
    "chunk_segments",
    "QueryRewriteMode",
    "create_query_rewriter",
    "LlmFollowupSuggestionGenerator",
    "create_followup_suggestion_generator",
    "dedupe_queries",
    "reciprocal_rank_fusion",
    "create_bge_embedder",
    "create_chunk_strategy",
    "create_citation_aligner",
    "create_context_summarizer",
    "extract_cited_indices",
    "create_bge_reranker",
    "create_dashscope_embedder",
    "create_embedder",
    "create_eval_harness",
    "create_metrics_sink",
    "create_search_scope_filter_builder",
    "create_url_fetcher",
    "create_web_content_extractor",
    "create_retrieval_service",
    "elapsed_ms",
    "normalize_scope_list",
    "safe_record",
    "reset_bge_embedder_cache",
    "reset_bge_reranker_cache",
    "reset_embedder_cache",
]
