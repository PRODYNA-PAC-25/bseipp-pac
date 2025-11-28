"""
Chunk repository for database operations.

Handles CRUD operations for chunks using the repository pattern.
"""

from typing import List, Optional
from sqlalchemy import select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession

from data.models import Chunk
from data.schemas.chunk import CreateChunkSchema, UpdateChunkSchema
from utils.logging import Logger

logger = Logger.get_logger(suffix="chunk_repository")


class ChunkRepository:
    """
    Repository for chunk database operations.

    Encapsulates all database queries for chunks, providing a clean
    interface for the application layer.
    """

    def __init__(self, session: AsyncSession):
        """
        Initialize repository with database session.

        Args:
            session: Async SQLAlchemy session
        """
        self.session = session

    async def create(self, chunk_data: CreateChunkSchema) -> Chunk:
        """
        Create a new chunk.

        Note: This method does not commit the transaction. The caller is responsible
        for committing or rolling back the transaction.

        Args:
            chunk_data: Chunk creation schema

        Returns:
            Chunk: Created chunk (not yet committed)
        """
        chunk = Chunk(**chunk_data.model_dump())
        self.session.add(chunk)
        await self.session.flush()
        await self.session.refresh(chunk)

        logger.debug(
            f"Created chunk: {chunk.id} - doc_id={chunk.document_id}, index={chunk.chunk_index}"
        )
        return chunk

    async def create_many(self, chunks_data: List[CreateChunkSchema]) -> List[Chunk]:
        """
        Bulk create chunks efficiently.

        Note: This method does not commit the transaction. The caller is responsible
        for committing or rolling back the transaction.

        Args:
            chunks_data: List of chunk creation schemas

        Returns:
            List[Chunk]: Created chunks (not yet committed)
        """
        chunks = [Chunk(**chunk_data.model_dump()) for chunk_data in chunks_data]
        self.session.add_all(chunks)
        await self.session.flush()

        # Refresh all chunks to get their IDs
        for chunk in chunks:
            await self.session.refresh(chunk)

        logger.debug(f"Created {len(chunks)} chunks in bulk")
        return chunks

    async def get_by_id(self, chunk_id: int) -> Optional[Chunk]:
        """
        Get chunk by ID.

        Args:
            chunk_id: Chunk ID

        Returns:
            Optional[Chunk]: Chunk if found, None otherwise
        """
        result = await self.session.execute(select(Chunk).where(Chunk.id == chunk_id))
        return result.scalar_one_or_none()

    async def get_by_document_id(
        self, document_id: int, order_by_index: bool = True
    ) -> List[Chunk]:
        """
        Get all chunks for a document.

        Args:
            document_id: Document ID
            order_by_index: Whether to order by chunk_index (default: True)

        Returns:
            List[Chunk]: List of chunks for the document
        """
        query = select(Chunk).where(Chunk.document_id == document_id)

        if order_by_index:
            query = query.order_by(Chunk.chunk_index)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_by_document_id_and_index(
        self, document_id: int, chunk_index: int
    ) -> Optional[Chunk]:
        """
        Get a specific chunk by document ID and index.

        Args:
            document_id: Document ID
            chunk_index: Chunk index

        Returns:
            Optional[Chunk]: Chunk if found, None otherwise
        """
        result = await self.session.execute(
            select(Chunk).where(
                Chunk.document_id == document_id, Chunk.chunk_index == chunk_index
            )
        )
        return result.scalar_one_or_none()

    async def update(
        self, chunk_id: int, update_data: UpdateChunkSchema
    ) -> Optional[Chunk]:
        """
        Update a chunk.

        Note: This method does not commit the transaction. The caller is responsible
        for committing or rolling back the transaction.

        Args:
            chunk_id: Chunk ID
            update_data: Chunk update schema

        Returns:
            Optional[Chunk]: Updated chunk if found
        """
        # Only update fields that were explicitly set
        update_dict = update_data.model_dump(exclude_unset=True)

        await self.session.execute(
            update(Chunk).where(Chunk.id == chunk_id).values(**update_dict)
        )
        await self.session.flush()

        return await self.get_by_id(chunk_id)

    async def update_embeddings(
        self, chunk_id: int, embedding: List[float], model: str
    ) -> Optional[Chunk]:
        """
        Update chunk embedding.

        Note: This method does not commit the transaction. The caller is responsible
        for committing or rolling back the transaction.

        Args:
            chunk_id: Chunk ID
            embedding: Embedding vector
            model: Model used for embedding (e.g., "text-embedding-ada-002")

        Returns:
            Optional[Chunk]: Updated chunk if found
        """
        await self.session.execute(
            update(Chunk)
            .where(Chunk.id == chunk_id)
            .values(embedding=embedding, embedding_model=model)
        )
        await self.session.flush()

        logger.debug(f"Updated embedding for chunk {chunk_id} using model {model}")
        return await self.get_by_id(chunk_id)

    async def delete(self, chunk_id: int) -> bool:
        """
        Delete a chunk.

        Note: This method does not commit the transaction. The caller is responsible
        for committing or rolling back the transaction.

        Args:
            chunk_id: Chunk ID

        Returns:
            bool: True if deleted, False if not found
        """
        result = await self.session.execute(delete(Chunk).where(Chunk.id == chunk_id))
        await self.session.flush()

        return result.rowcount > 0

    async def delete_by_document_id(self, document_id: int) -> int:
        """
        Delete all chunks for a document.

        Note: This method does not commit the transaction. The caller is responsible
        for committing or rolling back the transaction.

        Useful when re-chunking a document with updated content.

        Args:
            document_id: Document ID

        Returns:
            int: Number of chunks deleted
        """
        result = await self.session.execute(
            delete(Chunk).where(Chunk.document_id == document_id)
        )
        await self.session.flush()

        deleted_count = result.rowcount
        logger.debug(f"Deleted {deleted_count} chunks for document {document_id}")
        return deleted_count

    async def count_by_document_id(self, document_id: int) -> int:
        """
        Count chunks for a document.

        Args:
            document_id: Document ID

        Returns:
            int: Number of chunks
        """
        result = await self.session.execute(
            select(Chunk).where(Chunk.document_id == document_id)
        )
        return len(list(result.scalars().all()))

    async def get_chunks_without_embeddings(self, limit: int = 100) -> List[Chunk]:
        """
        Get chunks that don't have embeddings yet.

        Useful for batch embedding generation.

        Args:
            limit: Maximum number of chunks to return

        Returns:
            List[Chunk]: Chunks without embeddings
        """
        result = await self.session.execute(
            select(Chunk).where(Chunk.embedding == None).limit(limit)  # noqa: E711
        )
        return list(result.scalars().all())
