"""Document ingestion orchestration (M3)."""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.exceptions import (
    AppError,
    DuplicateFileHashError,
    ExternalServiceError,
    NotFoundError,
    ValidationAppError,
)
from app.interfaces import (
    IChunkStrategy,
    IDocumentParser,
    IDocumentRepository,
    IEmbedder,
    IFileStore,
    IVectorStore,
)
from app.interfaces.knowledge_base import IKnowledgeBaseRepository
from app.interfaces.near_duplicate import INearDuplicateDetector
from app.interfaces.url_fetcher import IUrlFetcher
from app.interfaces.web_extractor import IWebContentExtractor
from app.orchestrators._async_utils import run_sync
from app.schemas.types import (
    ChunkRecord,
    DocumentMeta,
    IngestFile,
    IngestResult,
    IngestWarning,
    VectorPoint,
)
from app.services.chunk_strategy import DefaultChunkStrategy
from app.services.embedding_batch import embed_in_batches
from app.services.ingest_hash_lock import lock_for_file_hash
from app.services.parser_langchain import file_extension
from app.services.search_scope import normalize_scope_list
from app.services.url_import_utils import (
    build_url_import_text,
    compute_url_hash,
    normalize_url,
    url_to_filename,
)

logger = logging.getLogger("rag_kb")


def compute_file_hash(content: bytes) -> str:
    """Return SHA-256 hex digest of file content."""
    return hashlib.sha256(content).hexdigest()


def _file_type_from_filename(filename: str) -> str:
    ext = file_extension(filename)
    return ext.lstrip(".") or "unknown"


class IngestionOrchestrator:
    """Orchestrate save → parse → chunk → embed → vector + metadata persistence."""

    def __init__(
        self,
        *,
        document_parser: IDocumentParser,
        embedder: IEmbedder,
        vector_store: IVectorStore,
        document_repo: IDocumentRepository,
        file_store: IFileStore,
        chunk_size: int = 512,
        chunk_overlap: int = 64,
        embedding_batch_size: int = 32,
        chunk_strategy: IChunkStrategy | None = None,
        multi_kb_enabled: bool = False,
        default_kb_id: str = "default",
        kb_repo: IKnowledgeBaseRepository | None = None,
        url_import_enabled: bool = False,
        url_fetcher: IUrlFetcher | None = None,
        web_extractor: IWebContentExtractor | None = None,
        near_duplicate_detector: INearDuplicateDetector | None = None,
    ) -> None:
        self._parser = document_parser
        self._embedder = embedder
        self._vector_store = vector_store
        self._document_repo = document_repo
        self._file_store = file_store
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap
        self._embedding_batch_size = embedding_batch_size
        self._chunk_strategy: IChunkStrategy = chunk_strategy or DefaultChunkStrategy()
        self._multi_kb_enabled = multi_kb_enabled
        self._default_kb_id = default_kb_id
        self._kb_repo = kb_repo
        self._url_import_enabled = url_import_enabled
        self._url_fetcher = url_fetcher
        self._web_extractor = web_extractor
        self._near_duplicate_detector = near_duplicate_detector

    def _resolve_kb_and_tags(
        self,
        file: IngestFile,
        existing: DocumentMeta | None,
    ) -> tuple[str, list[str]]:
        if existing is not None:
            kb_id = existing.kb_id
            tags = list(existing.tags)
        else:
            kb_id = self._default_kb_id
            tags = []
        if file.kb_id is not None:
            candidate = file.kb_id.strip()
            if candidate:
                kb_id = candidate
        if file.tags is not None:
            tags = normalize_scope_list(file.tags)
        if (
            self._multi_kb_enabled
            and self._kb_repo is not None
            and self._kb_repo.get_knowledge_base(kb_id) is None
        ):
            raise NotFoundError(
                message="知识库不存在",
                detail=f"kb_id={kb_id}",
            )
        return kb_id, tags

    def _build_vector_payload(
        self,
        *,
        chunk_id: str,
        document_id: str,
        filename: str,
        position_meta: dict[str, Any],
        content: str,
        kb_id: str,
        tags: list[str],
    ) -> dict[str, object]:
        payload: dict[str, object] = {
            "chunk_id": chunk_id,
            "document_id": document_id,
            "filename": filename,
            "position_meta": position_meta,
            "content": content,
        }
        if self._multi_kb_enabled:
            payload["kb_id"] = kb_id
            payload["tags"] = tags
        return payload

    async def ingest(self, file: IngestFile) -> IngestResult:
        """Run the full ingestion pipeline for an uploaded file."""
        if not file.content:
            raise ValidationAppError(message="文件内容为空")
        if not file.filename.strip():
            raise ValidationAppError(message="文件名无效")
        if not self._parser.supports(file.filename):
            raise ValidationAppError(
                message="不支持的文件格式",
                detail=file.filename,
            )

        file_hash = compute_file_hash(file.content)
        lock = await lock_for_file_hash(file_hash)
        async with lock:
            return await self._ingest_locked(file, file_hash)

    async def ingest_url(
        self,
        url: str,
        *,
        kb_id: str | None = None,
        tags: list[str] | None = None,
    ) -> IngestResult:
        """Fetch a web page, extract main text, and run the ingestion pipeline (IM22)."""
        if not self._url_import_enabled:
            raise NotFoundError(
                message="URL 导入未启用",
                detail="url_import_enabled=false",
            )
        if self._url_fetcher is None or self._web_extractor is None:
            raise ExternalServiceError(
                message="URL 导入组件未配置",
                detail="url_fetcher or web_extractor missing",
            )

        normalized = normalize_url(url)
        fetched = await run_sync(self._url_fetcher.fetch, normalized)
        extracted = await run_sync(
            self._web_extractor.extract,
            fetched.html,
            page_url=fetched.final_url,
        )
        if not extracted.text.strip():
            raise ValidationAppError(
                message="无法从网页提取有效正文",
                detail=fetched.final_url,
            )

        filename = url_to_filename(extracted.title, fetched.final_url)
        body = build_url_import_text(
            extracted.text,
            source_url=fetched.final_url,
            title=extracted.title,
        )
        ingest_file = IngestFile(
            content=body.encode("utf-8"),
            filename=filename,
            kb_id=kb_id,
            tags=tags,
        )
        if not self._parser.supports(filename):
            raise ValidationAppError(
                message="URL 导入生成的文件格式不受支持",
                detail=filename,
            )

        file_hash = compute_url_hash(normalized)
        lock = await lock_for_file_hash(file_hash)
        async with lock:
            return await self._ingest_locked(ingest_file, file_hash)

    async def _ingest_locked(self, file: IngestFile, file_hash: str) -> IngestResult:
        existing = await run_sync(self._document_repo.find_by_hash, file_hash)
        if existing is not None and existing.status == "indexed":
            logger.info(
                "ingest skipped duplicate hash document_id=%s",
                existing.id,
            )
            return self._result_for_existing_indexed(existing)

        document_id = existing.id if existing is not None else str(uuid.uuid4())
        now = datetime.now(UTC)
        file_type = _file_type_from_filename(file.filename)
        kb_id, doc_tags = self._resolve_kb_and_tags(file, existing)

        if existing is not None:
            await run_sync(self._prepare_reindex, document_id)
            meta = DocumentMeta(
                id=document_id,
                filename=file.filename,
                file_type=file_type,
                file_path=existing.file_path,
                file_hash=file_hash,
                status="indexing",
                chunk_count=0,
                kb_id=kb_id,
                tags=doc_tags,
                created_at=existing.created_at,
                updated_at=now,
            )
            await run_sync(self._document_repo.update_document, meta)
        else:
            meta = DocumentMeta(
                id=document_id,
                filename=file.filename,
                file_type=file_type,
                file_path="",
                file_hash=file_hash,
                status="indexing",
                chunk_count=0,
                kb_id=kb_id,
                tags=doc_tags,
                created_at=now,
                updated_at=now,
            )
            try:
                await run_sync(self._document_repo.create_document, meta)
            except DuplicateFileHashError:
                raced = await run_sync(self._document_repo.find_by_hash, file_hash)
                if raced is None:
                    raise
                logger.info(
                    "ingest dedup after hash conflict document_id=%s status=%s",
                    raced.id,
                    raced.status,
                )
                if raced.status == "indexed":
                    return self._result_for_existing_indexed(raced)
                if raced.status == "indexing":
                    return IngestResult(
                        document_id=raced.id,
                        chunk_count=raced.chunk_count,
                        status="indexing",
                        skipped=True,
                    )
                document_id = raced.id
                meta = raced.model_copy(
                    update={
                        "filename": file.filename,
                        "file_type": file_type,
                        "status": "indexing",
                        "chunk_count": 0,
                        "kb_id": kb_id,
                        "tags": doc_tags,
                        "updated_at": now,
                    },
                )
                await run_sync(self._prepare_reindex, document_id)
                await run_sync(self._document_repo.update_document, meta)

        try:
            file_path = await run_sync(
                self._file_store.save,
                file.content,
                file.filename,
                document_id,
            )
            meta.file_path = file_path
            meta.updated_at = datetime.now(UTC)
            await run_sync(self._document_repo.update_document, meta)

            segments = await run_sync(self._parser.parse, file_path)
            chunked = self._chunk_strategy.chunk(
                segments,
                chunk_size=self._chunk_size,
                chunk_overlap=self._chunk_overlap,
                source_filename=file.filename,
            )
            if not chunked:
                raise ValidationAppError(
                    message="文档解析后无有效文本",
                    detail=file.filename,
                )

            texts = [segment.text for segment in chunked]
            vectors = await run_sync(
                embed_in_batches,
                self._embedder,
                texts,
                self._embedding_batch_size,
            )
            if len(vectors) != len(chunked):
                raise AppError(
                    "ingestion_error",
                    "嵌入向量数量与分块数不一致",
                    status_code=500,
                )

            chunk_records: list[ChunkRecord] = []
            vector_points: list[VectorPoint] = []
            for index, (segment, vector) in enumerate(zip(chunked, vectors, strict=True)):
                chunk_id = str(uuid.uuid4())
                chunk_records.append(
                    ChunkRecord(
                        id=chunk_id,
                        document_id=document_id,
                        chunk_index=index,
                        content=segment.text,
                        position_meta=segment.position_meta,
                    )
                )
                vector_points.append(
                    VectorPoint(
                        id=chunk_id,
                        vector=vector,
                        payload=self._build_vector_payload(
                            chunk_id=chunk_id,
                            document_id=document_id,
                            filename=file.filename,
                            position_meta=segment.position_meta,
                            content=segment.text,
                            kb_id=kb_id,
                            tags=doc_tags,
                        ),
                    )
                )

            await run_sync(self._vector_store.upsert, vector_points)
            try:
                await run_sync(
                    self._document_repo.add_chunks,
                    document_id,
                    chunk_records,
                )
            except Exception:
                await run_sync(
                    self._vector_store.delete_by_document,
                    document_id,
                )
                raise

            done_at = datetime.now(UTC)
            indexed_meta = DocumentMeta(
                id=document_id,
                filename=file.filename,
                file_type=file_type,
                file_path=file_path,
                file_hash=file_hash,
                status="indexed",
                chunk_count=len(chunk_records),
                kb_id=kb_id,
                tags=doc_tags,
                created_at=meta.created_at,
                updated_at=done_at,
            )
            await run_sync(self._document_repo.update_document, indexed_meta)

            logger.info(
                "ingest completed document_id=%s chunk_count=%s",
                document_id,
                len(chunk_records),
            )
            warnings = await run_sync(
                self._collect_near_duplicate_warnings,
                document_id=document_id,
                vectors=vectors,
            )
            return IngestResult(
                document_id=document_id,
                chunk_count=len(chunk_records),
                status="indexed",
                warnings=warnings,
            )
        except AppError:
            await run_sync(self._mark_failed, document_id)
            raise
        except Exception as exc:
            await run_sync(self._mark_failed, document_id)
            logger.exception("ingest failed document_id=%s", document_id)
            raise ExternalServiceError(
                message="文档入库失败，请稍后重试",
                detail=str(exc),
            ) from exc

    async def reindex_document(self, document_id: str) -> IngestResult:
        """Re-run ingestion for an existing document (R4)."""
        existing = await run_sync(self._document_repo.get_document, document_id)
        if existing is None:
            raise NotFoundError(
                message="文档不存在",
                detail=f"document_id={document_id}",
            )
        try:
            file_path = existing.file_path or self._file_store.get_path(document_id)
        except NotFoundError as exc:
            raise NotFoundError(
                message="无法重新索引：原始文件不存在",
                detail=f"document_id={document_id}",
            ) from exc
        content = await run_sync(Path(file_path).read_bytes)
        if not content:
            raise ValidationAppError(message="文件内容为空，无法重新索引")

        now = datetime.now(UTC)
        await run_sync(self._prepare_reindex, document_id)
        indexing_meta = DocumentMeta(
            id=document_id,
            filename=existing.filename,
            file_type=existing.file_type,
            file_path=existing.file_path,
            file_hash=existing.file_hash,
            status="indexing",
            chunk_count=0,
            kb_id=existing.kb_id,
            tags=list(existing.tags),
            created_at=existing.created_at,
            updated_at=now,
        )
        await run_sync(self._document_repo.update_document, indexing_meta)
        logger.info("reindex started document_id=%s", document_id)
        return await self.ingest(
            IngestFile(
                content=content,
                filename=existing.filename,
                kb_id=existing.kb_id,
                tags=list(existing.tags),
            ),
        )

    def delete_document(self, document_id: str) -> None:
        """Remove vectors, metadata, and stored file for a document."""
        if self._document_repo.get_document(document_id) is None:
            raise NotFoundError(
                message="文档不存在",
                detail=f"document_id={document_id}",
            )
        self._vector_store.delete_by_document(document_id)
        self._document_repo.delete_document(document_id)
        try:
            self._file_store.delete(document_id)
        except AppError:
            logger.debug("file delete skipped for document_id=%s", document_id)
        except Exception:
            logger.debug("file delete failed for document_id=%s", document_id)
        logger.info("delete_document completed document_id=%s", document_id)

    def _prepare_reindex(self, document_id: str) -> None:
        self._vector_store.delete_by_document(document_id)
        self._document_repo.clear_chunks(document_id)
        try:
            self._file_store.delete(document_id)
        except Exception:
            logger.debug("file delete skipped for document_id=%s", document_id)

    def _mark_failed(self, document_id: str) -> None:
        try:
            self._vector_store.delete_by_document(document_id)
        except Exception:
            logger.warning(
                "vector cleanup failed during mark_failed document_id=%s",
                document_id,
            )
        existing = self._document_repo.get_document(document_id)
        if existing is None:
            return
        failed_meta = DocumentMeta(
            id=document_id,
            filename=existing.filename,
            file_type=existing.file_type,
            file_path=existing.file_path,
            file_hash=existing.file_hash,
            status="failed",
            chunk_count=existing.chunk_count,
            kb_id=existing.kb_id,
            tags=list(existing.tags),
            created_at=existing.created_at,
            updated_at=datetime.now(UTC),
        )
        try:
            self._document_repo.update_document(failed_meta)
        except AppError:
            logger.warning("could not mark document failed document_id=%s", document_id)

    def _collect_near_duplicate_warnings(
        self,
        *,
        document_id: str,
        vectors: list[list[float]],
    ) -> list[IngestWarning]:
        if self._near_duplicate_detector is None:
            return []
        return self._near_duplicate_detector.check(
            document_id=document_id,
            vectors=vectors,
        )

    @staticmethod
    def _result_for_existing_indexed(existing: DocumentMeta) -> IngestResult:
        return IngestResult(
            document_id=existing.id,
            chunk_count=existing.chunk_count,
            status="indexed",
            skipped=True,
        )


def create_ingestion_orchestrator(
    *,
    document_parser: IDocumentParser,
    embedder: IEmbedder,
    vector_store: IVectorStore,
    document_repo: IDocumentRepository,
    file_store: IFileStore,
    chunk_size: int = 512,
    chunk_overlap: int = 64,
    embedding_batch_size: int = 32,
    chunk_strategy: IChunkStrategy | None = None,
    multi_kb_enabled: bool = False,
    default_kb_id: str = "default",
    kb_repo: IKnowledgeBaseRepository | None = None,
    url_import_enabled: bool = False,
    url_fetcher: IUrlFetcher | None = None,
    web_extractor: IWebContentExtractor | None = None,
    near_duplicate_detector: INearDuplicateDetector | None = None,
) -> IngestionOrchestrator:
    """Build ingestion orchestrator with injectable dependencies."""
    return IngestionOrchestrator(
        document_parser=document_parser,
        embedder=embedder,
        vector_store=vector_store,
        document_repo=document_repo,
        file_store=file_store,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        embedding_batch_size=embedding_batch_size,
        chunk_strategy=chunk_strategy,
        multi_kb_enabled=multi_kb_enabled,
        default_kb_id=default_kb_id,
        kb_repo=kb_repo,
        url_import_enabled=url_import_enabled,
        url_fetcher=url_fetcher,
        web_extractor=web_extractor,
        near_duplicate_detector=near_duplicate_detector,
    )
