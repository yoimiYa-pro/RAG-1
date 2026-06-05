"""Dependency injection container skeleton.

Concrete implementations are wired in later modules (M6–M12, M3–M5).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import cast

from app.config import get_settings
from app.interfaces import (
    IChunkStrategy,
    IDocumentParser,
    IDocumentRepository,
    IEmbedder,
    IEvalHarness,
    IFileStore,
    ILLMClient,
    IReranker,
    ISessionRepository,
    IVectorStore,
)
from app.interfaces.knowledge_base import IKnowledgeBaseRepository
from app.orchestrators.conversation import ConversationManager, create_conversation_manager
from app.orchestrators.ingestion import IngestionOrchestrator, create_ingestion_orchestrator
from app.orchestrators.rag_qa import RagQaOrchestrator, create_rag_qa_orchestrator
from app.orchestrators.search import SearchOrchestrator, create_search_orchestrator
from app.orchestrators.summarize import SummarizeOrchestrator, create_summarize_orchestrator
from app.orchestrators.writing import WritingOrchestrator, create_writing_orchestrator
from app.repositories import (
    SqlDocumentRepository,
    SqlSessionRepository,
    create_engine_from_url,
    create_session_factory,
    init_database,
)
from app.repositories.kb_repo import SqlKnowledgeBaseRepository
from app.services import (
    QdrantVectorStore,
    QueryRewriteMode,
    RetrievalService,
    create_bge_reranker,
    create_chunk_strategy,
    create_citation_aligner,
    create_context_summarizer,
    create_document_parser,
    create_embedder,
    create_eval_harness,
    create_followup_suggestion_generator,
    create_llm_client,
    create_metrics_sink,
    create_query_rewriter,
    create_retrieval_service,
    create_search_scope_filter_builder,
    create_url_fetcher,
    create_web_content_extractor,
    reset_bge_reranker_cache,
    reset_embedder_cache,
)
from app.services.folder_watch import FolderWatchService, create_folder_watch_service
from app.services.folder_watch_processed import JsonFolderWatchProcessedStore
from app.services.near_duplicate import create_near_duplicate_detector_from_settings
from app.storage import LocalFileStore

logger = logging.getLogger(__name__)


@dataclass
class AppDependencies:
    """Holds injectable service instances for FastAPI routes and orchestrators."""

    embedder: IEmbedder | None = None
    vector_store: IVectorStore | None = None
    retrieval: RetrievalService | None = None
    conversation: ConversationManager | None = None
    ingestion: IngestionOrchestrator | None = None
    rag_qa: RagQaOrchestrator | None = None
    search: SearchOrchestrator | None = None
    summarize: SummarizeOrchestrator | None = None
    writing: WritingOrchestrator | None = None
    llm_client: ILLMClient | None = None
    document_parser: IDocumentParser | None = None
    document_repo: IDocumentRepository | None = None
    kb_repo: IKnowledgeBaseRepository | None = None
    session_repo: ISessionRepository | None = None
    file_store: IFileStore | None = None
    eval_harness: IEvalHarness | None = None
    folder_watch: FolderWatchService | None = None


def create_dependencies() -> AppDependencies:
    """Build dependency container; implementations registered in later modules."""
    settings = get_settings()
    file_store: IFileStore = LocalFileStore(settings.file_store_dir)
    engine = create_engine_from_url(settings.sqlite_url)
    init_database(engine)
    session_factory = create_session_factory(engine)
    document_repo: IDocumentRepository = SqlDocumentRepository(session_factory)
    kb_repo: IKnowledgeBaseRepository = SqlKnowledgeBaseRepository(session_factory)
    session_repo: ISessionRepository = SqlSessionRepository(session_factory)
    vector_store: IVectorStore = QdrantVectorStore(url=settings.qdrant_url)
    embedder: IEmbedder = create_embedder(settings)
    document_parser: IDocumentParser = create_document_parser(settings)
    metrics_sink = create_metrics_sink(settings)
    llm_client: ILLMClient = create_llm_client(settings, metrics_sink=metrics_sink)
    reranker: IReranker | None = None
    if settings.rerank_enabled:
        try:
            reranker = create_bge_reranker(
                model_path=settings.rerank_model_path,
                use_mock=settings.rerank_use_mock,
            )
        except Exception:
            logger.warning(
                "Failed to load reranker; falling back to vector-only retrieval",
                exc_info=True,
            )
    retrieval: RetrievalService = create_retrieval_service(
        embedder=embedder,
        vector_store=vector_store,
        default_top_k=settings.top_k,
        candidate_k=settings.retrieve_candidate_k,
        reranker=reranker,
        hybrid_search_enabled=settings.hybrid_search_enabled,
        metrics_sink=metrics_sink,
    )
    conversation: ConversationManager = create_conversation_manager(
        session_repo=session_repo,
        max_context_turns=settings.max_context_turns,
        max_context_tokens=settings.max_context_tokens,
        summarizer=(
            create_context_summarizer(llm_client) if settings.context_summary_enabled else None
        ),
        context_summary_enabled=settings.context_summary_enabled,
        context_summary_keep_recent_turns=settings.context_summary_keep_recent_turns,
    )
    chunk_strategy: IChunkStrategy = create_chunk_strategy(settings)
    near_duplicate_detector = create_near_duplicate_detector_from_settings(
        vector_store=vector_store,
        document_repo=document_repo,
        settings=settings,
    )
    ingestion: IngestionOrchestrator = create_ingestion_orchestrator(
        document_parser=document_parser,
        embedder=embedder,
        vector_store=vector_store,
        document_repo=document_repo,
        file_store=file_store,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        embedding_batch_size=settings.embedding_batch_size,
        chunk_strategy=chunk_strategy,
        multi_kb_enabled=settings.multi_kb_enabled,
        default_kb_id=settings.default_kb_id,
        kb_repo=kb_repo,
        url_import_enabled=settings.url_import_enabled,
        url_fetcher=create_url_fetcher(settings),
        web_extractor=create_web_content_extractor(),
        near_duplicate_detector=near_duplicate_detector,
    )
    citation_aligner = create_citation_aligner()
    query_rewriter = None
    if settings.query_rewrite_enabled:
        raw_mode = settings.query_rewrite_mode.strip().lower()
        rewrite_mode: QueryRewriteMode = "multi_query"
        if raw_mode in ("multi_query", "hyde", "both"):
            rewrite_mode = cast(QueryRewriteMode, raw_mode)
        else:
            logger.warning(
                "Invalid query_rewrite_mode=%s; falling back to multi_query",
                settings.query_rewrite_mode,
            )
        query_rewriter = create_query_rewriter(
            llm_client,
            mode=rewrite_mode,
            max_queries=settings.query_rewrite_max_queries,
        )
    followup_generator = None
    if settings.followup_suggestions_enabled:
        followup_generator = create_followup_suggestion_generator(llm_client)
    rag_qa: RagQaOrchestrator = create_rag_qa_orchestrator(
        conversation=conversation,
        retrieval=retrieval,
        llm_client=llm_client,
        document_repo=document_repo,
        top_k=settings.top_k,
        score_threshold=settings.score_threshold,
        citation_alignment_enabled=settings.citation_alignment_enabled,
        citation_aligner=citation_aligner,
        query_rewrite_enabled=settings.query_rewrite_enabled,
        query_rewriter=query_rewriter,
        scoped_qa_enabled=settings.scoped_qa_enabled,
        multi_kb_enabled=settings.multi_kb_enabled,
        scope_filter_builder=create_search_scope_filter_builder(),
        sse_stage_events_enabled=settings.sse_stage_events_enabled,
        followup_suggestions_enabled=settings.followup_suggestions_enabled,
        followup_generator=followup_generator,
    )
    search: SearchOrchestrator = create_search_orchestrator(
        retrieval=retrieval,
        document_repo=document_repo,
        top_k=settings.top_k,
        scoped_qa_enabled=settings.scoped_qa_enabled,
        multi_kb_enabled=settings.multi_kb_enabled,
        scope_filter_builder=create_search_scope_filter_builder(),
    )
    summarize: SummarizeOrchestrator = create_summarize_orchestrator(
        retrieval=retrieval,
        llm_client=llm_client,
        document_repo=document_repo,
        document_parser=document_parser,
        top_k=settings.top_k,
    )
    writing: WritingOrchestrator = create_writing_orchestrator(
        retrieval=retrieval,
        llm_client=llm_client,
        top_k=settings.top_k,
    )
    eval_harness: IEvalHarness | None = None
    if settings.eval_enabled:
        eval_harness = create_eval_harness(retrieval, settings)
    folder_watch: FolderWatchService = create_folder_watch_service(
        enabled=settings.folder_watch_enabled,
        watch_path=settings.folder_watch_path,
        debounce_sec=settings.folder_watch_debounce_sec,
        ingestion=ingestion,
        parser=document_parser,
        processed_store=JsonFolderWatchProcessedStore(settings.folder_watch_processed_path),
    )
    return AppDependencies(
        embedder=embedder,
        file_store=file_store,
        document_repo=document_repo,
        kb_repo=kb_repo,
        session_repo=session_repo,
        vector_store=vector_store,
        document_parser=document_parser,
        llm_client=llm_client,
        retrieval=retrieval,
        conversation=conversation,
        ingestion=ingestion,
        rag_qa=rag_qa,
        search=search,
        summarize=summarize,
        writing=writing,
        eval_harness=eval_harness,
        folder_watch=folder_watch,
    )


_container: AppDependencies | None = None


def get_container() -> AppDependencies:
    """Return singleton dependency container."""
    global _container
    if _container is None:
        _container = create_dependencies()
    return _container


def reset_container() -> None:
    """Reset container (for tests)."""
    global _container
    _container = None
    reset_embedder_cache()
    reset_bge_reranker_cache()
