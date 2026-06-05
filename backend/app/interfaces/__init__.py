"""Abstract interfaces for dependency injection."""

from app.interfaces.chunk_strategy import IChunkStrategy
from app.interfaces.citation_aligner import ICitationAligner
from app.interfaces.embedder import IEmbedder
from app.interfaces.eval_harness import IEvalHarness
from app.interfaces.file_store import IFileStore
from app.interfaces.llm_client import ILLMClient
from app.interfaces.metrics_sink import IMetricsSink
from app.interfaces.parser import IDocumentParser
from app.interfaces.query_rewriter import IQueryRewriter
from app.interfaces.repository import IDocumentRepository, ISessionRepository
from app.interfaces.reranker import IReranker
from app.interfaces.search_scope import ISearchScopeFilterBuilder
from app.interfaces.upload_guard import IUploadGuard
from app.interfaces.vector_store import IVectorStore

__all__ = [
    "IChunkStrategy",
    "ICitationAligner",
    "IEvalHarness",
    "IMetricsSink",
    "IDocumentParser",
    "IDocumentRepository",
    "IEmbedder",
    "IFileStore",
    "ILLMClient",
    "IReranker",
    "ISearchScopeFilterBuilder",
    "ISessionRepository",
    "IQueryRewriter",
    "IUploadGuard",
    "IVectorStore",
]
