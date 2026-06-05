"""FastAPI dependency providers for API routes (M2)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException

from app.config import get_settings
from app.dependencies import get_container
from app.interfaces import IDocumentRepository, IFileStore, IVectorStore
from app.interfaces.eval_harness import IEvalHarness
from app.interfaces.knowledge_base import IKnowledgeBaseRepository
from app.interfaces.upload_guard import IUploadGuard
from app.orchestrators.conversation import ConversationManager
from app.orchestrators.ingestion import IngestionOrchestrator
from app.orchestrators.rag_qa import RagQaOrchestrator
from app.orchestrators.search import SearchOrchestrator
from app.orchestrators.summarize import SummarizeOrchestrator
from app.orchestrators.writing import WritingOrchestrator
from app.services.upload_guard import create_upload_guard


def get_upload_guard() -> IUploadGuard:
    return create_upload_guard(get_settings())


def get_ingestion() -> IngestionOrchestrator:
    container = get_container()
    if container.ingestion is None:
        msg = "ingestion orchestrator not configured"
        raise RuntimeError(msg)
    return container.ingestion


def get_conversation() -> ConversationManager:
    container = get_container()
    if container.conversation is None:
        msg = "conversation manager not configured"
        raise RuntimeError(msg)
    return container.conversation


def get_rag_qa() -> RagQaOrchestrator:
    container = get_container()
    if container.rag_qa is None:
        msg = "rag_qa orchestrator not configured"
        raise RuntimeError(msg)
    return container.rag_qa


def get_document_repo() -> IDocumentRepository:
    container = get_container()
    if container.document_repo is None:
        msg = "document repository not configured"
        raise RuntimeError(msg)
    return container.document_repo


def get_file_store() -> IFileStore:
    container = get_container()
    if container.file_store is None:
        msg = "file store not configured"
        raise RuntimeError(msg)
    return container.file_store


def get_search() -> SearchOrchestrator:
    container = get_container()
    if container.search is None:
        msg = "search orchestrator not configured"
        raise RuntimeError(msg)
    return container.search


def get_summarize() -> SummarizeOrchestrator:
    container = get_container()
    if container.summarize is None:
        msg = "summarize orchestrator not configured"
        raise RuntimeError(msg)
    return container.summarize


def get_writing() -> WritingOrchestrator:
    container = get_container()
    if container.writing is None:
        msg = "writing orchestrator not configured"
        raise RuntimeError(msg)
    return container.writing


def get_kb_repo() -> IKnowledgeBaseRepository:
    container = get_container()
    if container.kb_repo is None:
        msg = "knowledge base repository not configured"
        raise RuntimeError(msg)
    return container.kb_repo


def get_vector_store() -> IVectorStore:
    container = get_container()
    if container.vector_store is None:
        msg = "vector store not configured"
        raise RuntimeError(msg)
    return container.vector_store


def get_eval_harness() -> IEvalHarness:
    settings = get_settings()
    if not settings.eval_enabled:
        raise HTTPException(status_code=404, detail="Evaluation API is disabled")
    container = get_container()
    if container.eval_harness is None:
        msg = "eval harness not configured"
        raise RuntimeError(msg)
    return container.eval_harness


UploadGuardDep = Annotated[IUploadGuard, Depends(get_upload_guard)]
IngestionDep = Annotated[IngestionOrchestrator, Depends(get_ingestion)]
ConversationDep = Annotated[ConversationManager, Depends(get_conversation)]
RagQaDep = Annotated[RagQaOrchestrator, Depends(get_rag_qa)]
DocumentRepoDep = Annotated[IDocumentRepository, Depends(get_document_repo)]
FileStoreDep = Annotated[IFileStore, Depends(get_file_store)]
SearchDep = Annotated[SearchOrchestrator, Depends(get_search)]
SummarizeDep = Annotated[SummarizeOrchestrator, Depends(get_summarize)]
WritingDep = Annotated[WritingOrchestrator, Depends(get_writing)]
EvalHarnessDep = Annotated[IEvalHarness, Depends(get_eval_harness)]
KnowledgeBaseRepoDep = Annotated[IKnowledgeBaseRepository, Depends(get_kb_repo)]
VectorStoreDep = Annotated[IVectorStore, Depends(get_vector_store)]
