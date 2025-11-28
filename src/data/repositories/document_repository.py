"""
Document repository for database operations.

Handles CRUD operations for documents using the repository pattern.
"""

from typing import List, Optional
from datetime import datetime
from sqlalchemy import select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession

from data.models import Document
from data.schemas.document import CreateDocumentSchema, UpdateDocumentSchema
from utils.logging import Logger

logger = Logger.get_logger(suffix="document_repository")


class DocumentRepository:
    """
    Repository for document database operations.

    Encapsulates all database queries for documents, providing a clean
    interface for the application layer.
    """

    def __init__(self, session: AsyncSession):
        """
        Initialize repository with database session.

        Args:
            session: Async SQLAlchemy session
        """
        self.session = session

    async def create(self, document_data: CreateDocumentSchema) -> Document:
        """
        Create a new document.

        Note: This method does not commit the transaction. The caller is responsible
        for committing or rolling back the transaction.

        Args:
            document_data: Document creation schema

        Returns:
            Document: Created document (not yet committed)
        """
        document = Document(**document_data.model_dump())
        self.session.add(document)
        await self.session.flush()
        await self.session.refresh(document)

        logger.debug(f"Created document: {document.id} - {document.title}")
        return document

    async def get_by_id(self, document_id: int) -> Optional[Document]:
        """
        Get document by ID.

        Args:
            document_id: Document ID

        Returns:
            Optional[Document]: Document if found, None otherwise
        """
        result = await self.session.execute(
            select(Document).where(Document.id == document_id)
        )
        return result.scalar_one_or_none()

    async def get_by_url(self, url: str) -> Optional[Document]:
        """
        Get document by URL.

        Args:
            url: Document URL

        Returns:
            Optional[Document]: Document if found, None otherwise
        """
        result = await self.session.execute(select(Document).where(Document.url == url))
        return result.scalar_one_or_none()

    async def get_by_content_hash(self, content_hash: str) -> Optional[Document]:
        """
        Get document by content hash.

        Useful for detecting if content has changed.

        Args:
            content_hash: SHA-256 hash of content

        Returns:
            Optional[Document]: Document if found, None otherwise
        """
        result = await self.session.execute(
            select(Document).where(Document.content_hash == content_hash)
        )
        return result.scalar_one_or_none()

    async def get_by_source(
        self, source: str, limit: int = 100, offset: int = 0
    ) -> List[Document]:
        """
        Get documents by source.

        Args:
            source: Source name (azure, aws, gcp, etc.)
            limit: Maximum number of results
            offset: Offset for pagination

        Returns:
            List[Document]: List of documents
        """
        result = await self.session.execute(
            select(Document)
            .where(Document.source == source)
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def get_all(self, limit: int = 100, offset: int = 0) -> List[Document]:
        """
        Get all documents with pagination.

        Args:
            limit: Maximum number of results
            offset: Offset for pagination

        Returns:
            List[Document]: List of documents
        """
        result = await self.session.execute(
            select(Document).limit(limit).offset(offset)
        )
        return list(result.scalars().all())

    async def update(
        self, document_id: int, update_data: UpdateDocumentSchema
    ) -> Optional[Document]:
        """
        Update a document.

        Note: This method does not commit the transaction. The caller is responsible
        for committing or rolling back the transaction.

        Args:
            document_id: Document ID
            update_data: Document update schema

        Returns:
            Optional[Document]: Updated document if found
        """
        # Only update fields that were explicitly set
        update_dict = update_data.model_dump(exclude_unset=True)

        await self.session.execute(
            update(Document).where(Document.id == document_id).values(**update_dict)
        )
        await self.session.flush()

        return await self.get_by_id(document_id)

    async def delete(self, document_id: int) -> bool:
        """
        Delete a document.

        Note: This method does not commit the transaction. The caller is responsible
        for committing or rolling back the transaction.

        Args:
            document_id: Document ID

        Returns:
            bool: True if deleted, False if not found
        """
        result = await self.session.execute(
            delete(Document).where(Document.id == document_id)
        )
        await self.session.flush()

        return result.rowcount > 0

    async def upsert(
        self, document_data: CreateDocumentSchema
    ) -> tuple[Document, bool]:
        """
        Create or update document based on URL.

        Args:
            document_data: Document creation schema (must include 'url')

        Returns:
            tuple[Document, bool]: (Document, is_new)
                - Document: The created or updated document
                - is_new: True if created, False if updated
        """
        url = document_data.url

        existing = await self.get_by_url(url)

        if existing:
            # Update existing document - convert create schema to update schema
            logger.debug(f"Updating existing document: {existing.id}")
            # Exclude unset fields and None values to preserve existing data
            update_data = document_data.model_dump(
                exclude_unset=True, exclude_none=True
            )
            update_schema = UpdateDocumentSchema(**update_data)
            updated = await self.update(existing.id, update_schema)
            return updated, False
        else:
            # Create new document
            logger.debug(f"Creating new document from URL: {url}")
            created = await self.create(document_data)
            return created, True

    async def count_by_source(self, source: str) -> int:
        """
        Count documents by source.

        Args:
            source: Source name

        Returns:
            int: Count of documents
        """
        result = await self.session.execute(
            select(Document).where(Document.source == source)
        )
        return len(list(result.scalars().all()))

    async def get_pending_processing(self, limit: int = 10) -> List[Document]:
        """
        Get documents pending processing.

        Args:
            limit: Maximum number to return

        Returns:
            List[Document]: Documents with status='pending'
        """
        result = await self.session.execute(
            select(Document).where(Document.status == "pending").limit(limit)
        )
        return list(result.scalars().all())

    async def get_documents_by_status(
        self, status: str, limit: Optional[int] = None
    ) -> List[Document]:
        """
        Get documents by status.

        Args:
            status: Document status (pending, processed, failed)
            limit: Maximum number to return (None for all)

        Returns:
            List[Document]: Documents with specified status
        """
        query = select(Document).where(Document.status == status)
        if limit:
            query = query.limit(limit)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    # Version tracking methods

    async def get_stale_documents(
        self, threshold: datetime, limit: Optional[int] = None
    ) -> List[Document]:
        """
        Get documents that haven't been checked since threshold.

        Used by change detector to find documents needing update checks.

        Args:
            threshold: DateTime threshold (e.g., 24 hours ago)
            limit: Maximum number to return (None for all)

        Returns:
            List[Document]: Documents with last_scraped_at < threshold
        """
        query = (
            select(Document)
            .where(
                (Document.last_scraped_at < threshold)
                | (Document.last_scraped_at.is_(None))
            )
            .order_by(Document.last_scraped_at.asc().nullsfirst())
        )

        if limit:
            query = query.limit(limit)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_by_version(
        self, document_id: int, version: int
    ) -> Optional[Document]:
        """
        Get a document by specific version number.

        Args:
            document_id: Document ID
            version: Version number

        Returns:
            Optional[Document]: Document if found at that version
        """
        result = await self.session.execute(
            select(Document)
            .where(Document.id == document_id)
            .where(Document.version == version)
        )
        return result.scalar_one_or_none()

    async def get_documents_changed_after(
        self, after: datetime, limit: Optional[int] = None
    ) -> List[Document]:
        """
        Get documents that were updated after a specific date.

        Args:
            after: DateTime to filter from
            limit: Maximum number to return (None for all)

        Returns:
            List[Document]: Recently updated documents
        """
        query = (
            select(Document)
            .where(Document.version_created_at > after)
            .order_by(Document.version_created_at.desc())
        )

        if limit:
            query = query.limit(limit)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_document_version_history(self, url: str) -> List[Document]:
        """
        Get all version timestamps for a document by URL.

        Args:
            url: Document URL

        Returns:
            List[Document]: All versions of this document
        """
        result = await self.session.execute(
            select(Document)
            .where(Document.url == url)
            .order_by(Document.version.desc())
        )
        return list(result.scalars().all())
