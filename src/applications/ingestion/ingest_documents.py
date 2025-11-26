"""
Document ingestion orchestrator.

Coordinates the entire ingestion workflow:
1. Fetch documents from external sources (GitHub API or Git clone)
2. Check for changes (versioning)
3. Store in database
4. Optionally process immediately (chunk + embed)
"""

import hashlib
from datetime import datetime, UTC
from typing import List, Dict, Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from logic.fetching.github_fetcher import get_github_fetcher_for_source
from logic.fetching.git_repo_fetcher import get_git_fetcher_for_source
from logic.fetching.base_document_fetcher import DocumentFetchResult
from data.repositories.document_repository import DocumentRepository
from data.schemas.document import CreateDocumentSchema, UpdateDocumentSchema
from utils.exceptions import ValidationException
import logging

logger = logging.getLogger(__name__)


class DocumentIngestionOrchestrator:
    """
    Orchestrates the document ingestion workflow.

    Responsibilities:
    - Coordinate fetching from multiple sources (GitHub API)
    - Detect document changes (versioning)
    - Store documents in database
    - Update document status
    """

    def __init__(self, db_session: AsyncSession):
        """
        Initialize ingestion orchestrator.

        Args:
            db_session: Database session for repository operations
        """
        self.db_session = db_session
        self.doc_repo = DocumentRepository(db_session)

    async def ingest_from_source(
        self,
        source: str,
        document_ids: Optional[List[str]] = None,
        force_refresh: bool = False,
        limit: Optional[int] = None,
        use_bulk_clone: bool = False,
        process_immediately: bool = False,
        generate_embeddings: bool = True,
    ) -> Dict[str, Any]:
        """
        Ingest documents from a specific source.

        Args:
            source: Source name (azure, aws, etc.)
            document_ids: Specific document IDs/paths to ingest (optional, if None fetches all)
            force_refresh: Force re-ingestion even if content hasn't changed
            limit: Maximum number of documents to ingest (for testing)
            use_bulk_clone: If True, uses git clone for bulk ingestion (faster for initial load).
                          If False, uses GitHub API (better for incremental updates)
            process_immediately: If True, automatically chunk and embed newly ingested documents
            generate_embeddings: Whether to generate embeddings (only applies if process_immediately=True)

        Returns:
            Dict: Ingestion statistics (includes processing stats if process_immediately=True)
        """
        logger.info(f"Starting ingestion from source: {source}")

        # Get fetcher for source
        fetcher = self._get_fetcher(source, use_bulk_clone)
        if not fetcher:
            raise ValidationException(f"No fetcher configured for source: {source}")

        fetcher_type = "Git clone" if use_bulk_clone else "GitHub API"
        logger.info(f"Using {fetcher_type} fetcher for {source}")

        if document_ids:
            # Fetch specific documents by path/ID
            logger.info(f"Fetching {len(document_ids)} specific documents")
            fetch_results = []
            for doc_id in document_ids:
                try:
                    result = fetcher.fetch_single_document(doc_id)
                    fetch_results.append(result)
                except Exception as e:
                    logger.error(f"Failed to fetch {doc_id}: {str(e)}")
        else:
            # Fetch all documents
            logger.info("Fetching all documents from repository")
            fetch_results = fetcher.fetch_documents(limit=limit)

        # Convert fetch results to document data
        doc_data_list = [
            self._fetch_result_to_doc_data(r) for r in fetch_results if r.success
        ]

        # Process and store documents
        stats = await self._process_documents(doc_data_list, force_refresh)

        # Optionally process documents immediately (chunk + embed)
        if process_immediately and (stats["new"] > 0 or stats["updated"] > 0):
            logger.info("Processing newly ingested documents immediately")
            from applications.processing.chunk_documents import (
                process_pending_documents,
            )

            processing_stats = await process_pending_documents(
                db_session=self.db_session,
                limit=stats["new"] + stats["updated"],  # Process all new/updated
                generate_embeddings=generate_embeddings,
            )
            stats["processing"] = processing_stats

        logger.info(f"Ingestion complete. Stats: {stats}")
        return stats

    async def _process_documents(
        self,
        doc_data_list: List[CreateDocumentSchema],
        force_refresh: bool = False,
    ) -> Dict[str, Any]:
        """
        Process and store fetched documents.

        Args:
            doc_data_list: List of CreateDocumentSchema instances
            force_refresh: Force update even if content unchanged

        Returns:
            Dict: Statistics (new, updated, unchanged, failed)
        """
        stats = {
            "total": len(doc_data_list),
            "new": 0,
            "updated": 0,
            "unchanged": 0,
            "failed": 0,
        }

        for doc_data in doc_data_list:
            try:
                result = await self._process_single_document(doc_data, force_refresh)
                stats[result] += 1

            except Exception as e:
                logger.error(f"Failed to process document {doc_data.url}: {str(e)}")
                stats["failed"] += 1

        return stats

    async def _process_single_document(
        self,
        doc_data: CreateDocumentSchema,
        force_refresh: bool = False,
    ) -> str:
        """
        Process a single scraped document.

        Args:
            doc_data: Document creation schema with scraped data
            force_refresh: Force update even if content unchanged

        Returns:
            str: Result status (new, updated, unchanged)
        """
        # Check if document exists
        existing_doc = await self.doc_repo.get_by_url(doc_data.url)

        if not existing_doc:
            # New document
            logger.info(f"New document: {doc_data.url}")
            await self.doc_repo.create(doc_data)
            return "new"

        # Document exists - check if content changed
        # Use git_sha for GitHub sources, content_hash for others
        content_unchanged = (
            doc_data.git_sha and existing_doc.git_sha == doc_data.git_sha
        ) or (existing_doc.content_hash == doc_data.content_hash)

        if content_unchanged and not force_refresh:
            # Content unchanged
            logger.debug(f"Content unchanged: {doc_data.url}")

            # Update last_scraped_at timestamp
            update_schema = UpdateDocumentSchema(
                last_scraped_at=datetime.now(UTC).replace(tzinfo=None),
            )
            await self.doc_repo.update(existing_doc.id, update_schema)

            return "unchanged"

        # Content changed - update document
        logger.info(f"Content changed: {doc_data.url}")

        # Convert CreateDocumentSchema fields to UpdateDocumentSchema
        update_schema = UpdateDocumentSchema(
            url=doc_data.url,
            title=doc_data.title,
            source=doc_data.source,
            content=doc_data.content,
            content_type=doc_data.content_type,
            content_hash=doc_data.content_hash,
            git_sha=doc_data.git_sha,
            doc_metadata=doc_data.doc_metadata,
            version=existing_doc.version + 1,
            status="pending",
            last_scraped_at=datetime.now(UTC).replace(tzinfo=None),
        )
        await self.doc_repo.update(existing_doc.id, update_schema)

        return "updated"

    def _fetch_result_to_doc_data(
        self, fetch_result: DocumentFetchResult
    ) -> CreateDocumentSchema:
        """
        Convert a DocumentFetchResult to CreateDocumentSchema.

        Args:
            fetch_result: Result from document fetcher

        Returns:
            CreateDocumentSchema ready for database storage
        """
        # Compute content hash
        content_hash = hashlib.sha256(fetch_result.content.encode()).hexdigest()

        return CreateDocumentSchema(
            url=fetch_result.url,
            title=fetch_result.title,
            source=fetch_result.metadata.get("source", "unknown"),
            content=fetch_result.content,
            content_type=fetch_result.content_type,
            content_hash=content_hash,
            git_sha=fetch_result.git_sha,
            doc_metadata=fetch_result.metadata,
            status="pending",
            version=1,
            last_scraped_at=datetime.now(UTC).replace(tzinfo=None),
        )

    def _get_fetcher(self, source: str, use_bulk_clone: bool = False):
        """
        Get fetcher instance for source.

        Args:
            source: Source name
            use_bulk_clone: If True, returns Git clone fetcher. If False, returns API fetcher.

        Returns:
            Fetcher instance or None if not configured
        """
        try:
            if use_bulk_clone:
                # Use Git clone for bulk ingestion (faster)
                fetcher = get_git_fetcher_for_source(source)
                logger.info(f"Retrieved Git clone fetcher for {source}")
            else:
                # Use GitHub API for incremental updates
                fetcher = get_github_fetcher_for_source(source)
                logger.info(f"Retrieved GitHub API fetcher for {source}")

            return fetcher
        except (ValueError, AttributeError) as e:
            # No configuration for this source
            logger.error(f"No fetcher available for {source}: {e}")
            return None

    async def get_ingestion_stats(self) -> Dict[str, Any]:
        """
        Get ingestion statistics.

        Returns:
            Dict: Statistics by source
        """
        stats = {}

        for source in ["azure", "aws", "gcp"]:
            count = await self.doc_repo.count_by_source(source)
            stats[source] = count

        return stats


async def ingest_documents(
    db_session: AsyncSession,
    source: str,
    document_ids: Optional[List[str]] = None,
    force_refresh: bool = False,
    limit: Optional[int] = None,
    use_bulk_clone: bool = False,
    process_immediately: bool = False,
    generate_embeddings: bool = True,
) -> Dict[str, Any]:
    """
    Convenience function to ingest documents from GitHub.

    Args:
        db_session: Database session
        source: Source to ingest from (e.g., "azure", "aws")
        document_ids: Specific document IDs/paths (optional)
        force_refresh: Force re-ingestion
        limit: Max documents to ingest
        use_bulk_clone: If True, uses git clone for bulk ingestion (faster).
                       If False, uses GitHub API (better for incremental updates)
        process_immediately: If True, automatically chunk and embed newly ingested documents
        generate_embeddings: Whether to generate embeddings (only applies if process_immediately=True)

    Returns:
        Dict: Ingestion statistics (includes processing stats if process_immediately=True)

    Examples:
        # Initial bulk ingestion (fast)
        await ingest_documents(db, "azure", use_bulk_clone=True)

        # Incremental update (API-based)
        await ingest_documents(db, "azure", use_bulk_clone=False)

        # Fetch specific documents
        await ingest_documents(db, "azure", document_ids=["articles/vm.md"])

        # Ingest and process immediately (chunk + embed)
        await ingest_documents(db, "azure", process_immediately=True)
    """
    orchestrator = DocumentIngestionOrchestrator(db_session)
    return await orchestrator.ingest_from_source(
        source=source,
        document_ids=document_ids,
        force_refresh=force_refresh,
        limit=limit,
        use_bulk_clone=use_bulk_clone,
        process_immediately=process_immediately,
        generate_embeddings=generate_embeddings,
    )
