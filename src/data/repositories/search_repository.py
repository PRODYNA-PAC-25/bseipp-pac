"""
Search repository for indexing chunks in Azure AI Search.

This repository bridges PostgreSQL (source of truth) and Azure Search
(search/retrieval layer), handling transformations and batch uploads.
"""

from typing import List, Dict, Any, Optional
from datetime import datetime, UTC

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from data.models import Chunk
from logic.retrieval.azure_search_client import get_search_client
from utils.logging import Logger
from utils.exceptions import ValidationException

logger = Logger.get_logger(suffix="search_repository")


class SearchRepository:
    """
    Repository for indexing chunks in Azure AI Search.

    Provides methods to:
    - Index specific chunks or entire documents
    - Transform PostgreSQL models to Azure Search format
    - Handle batch uploads and error recovery
    - Reindex all chunks (for schema changes)
    - Delete chunks from search index
    """

    def __init__(self, session: AsyncSession):
        """
        Initialize search repository.

        Args:
            session: Async SQLAlchemy session for reading chunks/documents
        """
        self.session = session
        self.search_client = get_search_client()

    async def index_chunks(
        self, chunk_ids: List[int], batch_size: int = 100
    ) -> Dict[str, Any]:
        """
        Index specific chunks by their IDs.

        Fetches chunks from PostgreSQL, transforms to Azure Search format,
        and uploads in batches.

        Args:
            chunk_ids: List of chunk IDs to index
            batch_size: Number of chunks to upload per batch (default: 100)

        Returns:
            Dict: Upload statistics
            {
                "total": int,
                "uploaded": int,
                "failed": int,
                "batches": int
            }

        Raises:
            ValidationException: If no chunks found or embeddings missing
        """
        if not chunk_ids:
            return {"total": 0, "uploaded": 0, "failed": 0, "batches": 0}

        try:
            logger.debug(f"Indexing {len(chunk_ids)} chunks")

            # Fetch chunks with their parent documents
            result = await self.session.execute(
                select(Chunk)
                .where(Chunk.id.in_(chunk_ids))
                .options(selectinload(Chunk.document))
            )
            chunks = list(result.scalars().all())

            if not chunks:
                raise ValidationException(f"No chunks found for IDs: {chunk_ids}")

            # Validate embeddings exist
            missing_embeddings = [c.id for c in chunks if c.embedding is None]
            if missing_embeddings:
                raise ValidationException(
                    f"Chunks missing embeddings: {missing_embeddings}. "
                    "Generate embeddings before indexing."
                )

            # Transform to search documents
            search_docs = [self._chunk_to_search_document(chunk) for chunk in chunks]

            # Upload in batches
            total_uploaded = 0
            total_failed = 0
            num_batches = 0

            for i in range(0, len(search_docs), batch_size):
                batch = search_docs[i : i + batch_size]
                result = await self.search_client.upsert_chunks(batch)

                total_uploaded += result["uploaded"]
                total_failed += result["failed"]
                num_batches += 1

                logger.debug(
                    f"Batch {num_batches}: uploaded {result['uploaded']}/{len(batch)}"
                )

            logger.debug(
                f"Indexing complete: {total_uploaded}/{len(chunks)} chunks uploaded"
            )

            return {
                "total": len(chunks),
                "uploaded": total_uploaded,
                "failed": total_failed,
                "batches": num_batches,
            }

        except Exception as e:
            logger.error(f"Failed to index chunks: {e}")
            raise

    async def index_document_chunks(
        self, document_id: int, batch_size: int = 100
    ) -> Dict[str, Any]:
        """
        Index all chunks for a specific document.

        Useful after document ingestion or reprocessing.

        Args:
            document_id: Document ID whose chunks to index
            batch_size: Number of chunks to upload per batch

        Returns:
            Dict: Upload statistics (same format as index_chunks)

        Raises:
            ValidationException: If document not found or has no chunks
        """
        try:
            logger.info(f"Indexing chunks for document_id={document_id}")

            # Fetch all chunks for this document
            result = await self.session.execute(
                select(Chunk)
                .where(Chunk.document_id == document_id)
                .options(selectinload(Chunk.document))
                .order_by(Chunk.chunk_index)
            )
            chunks = list(result.scalars().all())

            if not chunks:
                raise ValidationException(
                    f"No chunks found for document_id={document_id}"
                )

            # Use index_chunks for the actual upload
            chunk_ids = [chunk.id for chunk in chunks]
            return await self.index_chunks(chunk_ids, batch_size=batch_size)

        except Exception as e:
            logger.error(f"Failed to index document chunks: {e}")
            raise

    async def reindex_all(
        self, batch_size: int = 100, skip: int = 0, limit: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Reindex all chunks in the database.

        WARNING: This is a heavy operation for large databases.
        Use skip/limit for incremental reindexing.

        Args:
            batch_size: Number of chunks per upload batch
            skip: Number of chunks to skip (for pagination)
            limit: Maximum number of chunks to reindex (None = all)

        Returns:
            Dict: Upload statistics
            {
                "total": int,
                "uploaded": int,
                "failed": int,
                "batches": int,
                "skipped": int
            }

        Use cases:
        - After search index schema changes
        - After embedding model changes (regenerate embeddings first)
        - Disaster recovery
        """
        try:
            logger.warning(
                f"Starting full reindex (skip={skip}, limit={limit}, batch_size={batch_size})"
            )

            # Build query for all chunks with embeddings
            query = (
                select(Chunk)
                .where(Chunk.embedding.isnot(None))
                .options(selectinload(Chunk.document))
                .order_by(Chunk.id)
                .offset(skip)
            )

            if limit:
                query = query.limit(limit)

            result = await self.session.execute(query)
            chunks = list(result.scalars().all())

            if not chunks:
                logger.info("No chunks found to reindex")
                return {
                    "total": 0,
                    "uploaded": 0,
                    "failed": 0,
                    "batches": 0,
                    "skipped": skip,
                }

            logger.info(f"Found {len(chunks)} chunks to reindex")

            # Transform to search documents
            search_docs = [self._chunk_to_search_document(chunk) for chunk in chunks]

            # Upload in batches
            total_uploaded = 0
            total_failed = 0
            num_batches = 0

            for i in range(0, len(search_docs), batch_size):
                batch = search_docs[i : i + batch_size]
                upload_result = await self.search_client.upsert_chunks(batch)

                total_uploaded += upload_result["uploaded"]
                total_failed += upload_result["failed"]
                num_batches += 1

                logger.info(
                    f"Reindex batch {num_batches}: {total_uploaded}/{len(chunks)} uploaded"
                )

            logger.info(
                f"Reindex complete: {total_uploaded}/{len(chunks)} chunks uploaded"
            )

            return {
                "total": len(chunks),
                "uploaded": total_uploaded,
                "failed": total_failed,
                "batches": num_batches,
                "skipped": skip,
            }

        except Exception as e:
            logger.error(f"Failed to reindex chunks: {e}")
            raise

    async def delete_document_chunks(self, document_id: int) -> Dict[str, Any]:
        """
        Delete all chunks for a document from the search index.

        Useful before reindexing a document after content changes.

        Args:
            document_id: Document ID whose chunks to delete

        Returns:
            Dict: Deletion statistics from Azure Search
            {
                "deleted": int,
                "document_id": int
            }
        """
        try:
            logger.info(f"Deleting chunks from search for document_id={document_id}")

            result = await self.search_client.delete_by_document_id(document_id)

            logger.info(
                f"Deleted {result['deleted']} chunks for document_id={document_id}"
            )

            return result

        except Exception as e:
            logger.error(f"Failed to delete document chunks from search: {e}")
            raise

    def _chunk_to_search_document(self, chunk: Chunk) -> Dict[str, Any]:
        """
        Transform a Chunk ORM model to Azure Search document format.

        This method extracts all relevant fields from the Chunk and its
        parent Document, formats them for Azure Search, and generates
        the unique chunk_id key.

        Args:
            chunk: Chunk ORM model (with .document relationship loaded)

        Returns:
            Dict: Azure Search document matching the index schema

        Raises:
            ValidationException: If document relationship not loaded
        """
        if chunk.document is None:
            raise ValidationException(
                f"Chunk {chunk.id} has no document relationship loaded. "
                "Use selectinload(Chunk.document) when querying."
            )

        doc = chunk.document

        # Extract tags from document metadata
        tags = []
        if doc.doc_metadata and "tags" in doc.doc_metadata:
            tags = doc.doc_metadata.get("tags", [])
            # Ensure tags is a list of strings
            if not isinstance(tags, list):
                tags = [str(tags)]

        # Extract vendor from source or metadata
        vendor = doc.doc_metadata.get("vendor", "") if doc.doc_metadata else ""
        if not vendor:
            # Infer vendor from source (e.g., "azure" -> "azure")
            vendor = doc.source.lower()

        # Generate unique chunk_id (format: doc{id}_chunk{index})
        chunk_id = f"doc{doc.id}_chunk{chunk.chunk_index}"

        # Ensure embedding is a proper list (convert from PostgreSQL ARRAY type)
        embedding = list(chunk.embedding) if chunk.embedding is not None else None

        # Build search document
        search_doc = {
            # Identifiers
            "chunk_id": chunk_id,
            "document_id": doc.id,
            "chunk_index": chunk.chunk_index,
            # Content
            "content": chunk.content,
            "title": doc.title,
            # Vector
            "content_vector": embedding,
            # Metadata
            "source": doc.source,
            "vendor": vendor,
            "tags": tags,
            "content_type": doc.content_type,
            "chunking_strategy": chunk.chunking_strategy,
            # Versioning
            "document_version": doc.version,
            "git_sha": doc.git_sha,
            # Context
            "preceding_context": chunk.preceding_context,
            "following_context": chunk.following_context,
            # Timestamps - Azure Search requires ISO8601 with timezone (DateTimeOffset)
            # Format: "2025-11-27T14:53:34.370085Z" or "2025-11-27T14:53:34.370085+00:00"
            "last_scraped_at": (
                doc.last_scraped_at.replace(tzinfo=UTC).isoformat()
                if doc.last_scraped_at
                else None
            ),
            "indexed_at": datetime.now(UTC).isoformat(),
        }

        return search_doc
