"""
Chunk indexing orchestrator.

Coordinates embedding generation and search index operations for chunks.
Provides methods for both incremental and bulk indexing workflows.
"""

from typing import List, Dict, Any, Optional
from datetime import datetime, UTC

from sqlalchemy.ext.asyncio import AsyncSession

from data.repositories.chunk_repository import ChunkRepository
from data.repositories.search_repository import SearchRepository
from tools.azure_openai import get_azure_openai_client
from utils.logging import Logger
from utils.exceptions import ValidationException, EmbeddingException

logger = Logger.get_logger(suffix="index_chunks")


class ChunkIndexingOrchestrator:
    """
    Orchestrates chunk indexing workflow.

    Coordinates:
    1. Embedding generation (Azure OpenAI)
    2. Search index upload (Azure AI Search)
    3. Error handling and retry logic
    4. Batch processing for efficiency

    Usage patterns:
    - Incremental: After chunking new documents
    - Bulk: Reindex entire database after schema changes
    - Selective: Reindex specific documents after updates
    """

    def __init__(self, db_session: AsyncSession):
        """
        Initialize indexing orchestrator.

        Args:
            db_session: Database session for repository operations
        """
        self.db_session = db_session
        self.chunk_repo = ChunkRepository(db_session)
        self.search_repo = SearchRepository(db_session)
        self.openai_client = get_azure_openai_client()

    async def index_chunks_by_ids(
        self,
        chunk_ids: List[int],
        generate_embeddings: bool = True,
        embedding_model: str = "text-embedding-ada-002",
        batch_size: int = 100,
    ) -> Dict[str, Any]:
        """
        Index specific chunks by their IDs.

        Workflow:
        1. Fetch chunks from database
        2. Generate embeddings if needed (batch API calls)
        3. Upload to Azure AI Search

        Args:
            chunk_ids: List of chunk IDs to index
            generate_embeddings: Whether to generate embeddings first
            embedding_model: Model to use for embeddings
            batch_size: Number of chunks per batch for both embedding and upload

        Returns:
            Dict: Indexing statistics
            {
                "total": int,
                "embeddings_generated": int,
                "uploaded": int,
                "failed": int,
                "duration_seconds": float
            }

        Raises:
            ValidationException: If no chunks found
            EmbeddingException: If embedding generation fails
        """
        start_time = datetime.now(UTC)

        try:
            logger.debug(
                f"Starting indexing for {len(chunk_ids)} chunks "
                f"(generate_embeddings={generate_embeddings})"
            )

            # Fetch chunks
            chunks = []
            for chunk_id in chunk_ids:
                chunk = await self.chunk_repo.get_by_id(chunk_id)
                if chunk:
                    chunks.append(chunk)

            if not chunks:
                raise ValidationException(f"No chunks found for IDs: {chunk_ids}")

            logger.debug(f"Found {len(chunks)} chunks")

            # Generate embeddings if needed
            embeddings_generated = 0
            if generate_embeddings:
                chunks_needing_embeddings = [c for c in chunks if c.embedding is None]

                if chunks_needing_embeddings:
                    logger.debug(
                        f"Generating embeddings for {len(chunks_needing_embeddings)} chunks"
                    )

                    embeddings_generated = await self._generate_embeddings_batch(
                        chunks_needing_embeddings,
                        model=embedding_model,
                        batch_size=batch_size,
                    )

                    logger.debug(f"Generated {embeddings_generated} embeddings")

            # Verify all chunks now have embeddings
            chunks_without_embeddings = [c.id for c in chunks if c.embedding is None]
            if chunks_without_embeddings:
                raise ValidationException(
                    f"Chunks still missing embeddings: {chunks_without_embeddings}. "
                    "Set generate_embeddings=True or generate embeddings separately."
                )

            # Upload to search index
            logger.debug(f"Uploading {len(chunks)} chunks to search index")
            upload_result = await self.search_repo.index_chunks(
                chunk_ids=[c.id for c in chunks], batch_size=batch_size
            )

            # Calculate duration
            duration = (datetime.now(UTC) - start_time).total_seconds()

            result = {
                "total": len(chunks),
                "embeddings_generated": embeddings_generated,
                "uploaded": upload_result["uploaded"],
                "failed": upload_result["failed"],
                "duration_seconds": round(duration, 2),
            }

            logger.debug(
                f"Indexing complete: {result['uploaded']}/{result['total']} "
                f"chunks uploaded in {result['duration_seconds']}s"
            )

            return result

        except Exception as e:
            logger.error(f"Failed to index chunks: {e}")
            raise

    async def index_document(
        self,
        document_id: int,
        generate_embeddings: bool = True,
        embedding_model: str = "text-embedding-ada-002",
        batch_size: int = 100,
    ) -> Dict[str, Any]:
        """
        Index all chunks for a document.

        This is the primary method called after document chunking.

        Args:
            document_id: Document ID to index
            generate_embeddings: Whether to generate embeddings
            embedding_model: Model for embeddings
            batch_size: Batch size for processing

        Returns:
            Dict: Indexing statistics (same format as index_chunks_by_ids)

        Raises:
            ValidationException: If document has no chunks
        """
        try:
            logger.info(f"Indexing document_id={document_id}")

            # Get all chunk IDs for this document
            chunks = await self.chunk_repo.get_by_document_id(document_id)

            if not chunks:
                raise ValidationException(
                    f"No chunks found for document_id={document_id}"
                )

            chunk_ids = [c.id for c in chunks]
            logger.info(f"Found {len(chunk_ids)} chunks for document")

            # Use index_chunks_by_ids for the actual work
            return await self.index_chunks_by_ids(
                chunk_ids=chunk_ids,
                generate_embeddings=generate_embeddings,
                embedding_model=embedding_model,
                batch_size=batch_size,
            )

        except Exception as e:
            logger.error(f"Failed to index document {document_id}: {e}")
            raise

    async def reindex_all(
        self,
        regenerate_embeddings: bool = False,
        embedding_model: str = "text-embedding-ada-002",
        batch_size: int = 100,
        skip: int = 0,
        limit: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Reindex all chunks in the database.

        WARNING: Heavy operation for large databases.
        Use skip/limit for incremental reindexing.

        Use cases:
        - After search index schema changes
        - After embedding model changes (set regenerate_embeddings=True)
        - Disaster recovery

        Args:
            regenerate_embeddings: Whether to regenerate all embeddings
            embedding_model: Model to use if regenerating
            batch_size: Batch size for processing
            skip: Number of chunks to skip (pagination)
            limit: Maximum chunks to process (None = all)

        Returns:
            Dict: Indexing statistics
            {
                "total": int,
                "embeddings_regenerated": int,
                "uploaded": int,
                "failed": int,
                "skipped": int,
                "duration_seconds": float
            }
        """
        start_time = datetime.now(UTC)

        try:
            logger.warning(
                f"Starting full reindex "
                f"(regenerate_embeddings={regenerate_embeddings}, "
                f"skip={skip}, limit={limit})"
            )

            embeddings_regenerated = 0

            if regenerate_embeddings:
                logger.warning(
                    "Regenerating ALL embeddings - this may take a while and incur costs"
                )

                # Get all chunks (paginated)
                from sqlalchemy import select
                from data.models import Chunk

                query = select(Chunk).order_by(Chunk.id).offset(skip)
                if limit:
                    query = query.limit(limit)

                result = await self.db_session.execute(query)
                chunks = list(result.scalars().all())

                logger.info(f"Regenerating embeddings for {len(chunks)} chunks")

                embeddings_regenerated = await self._generate_embeddings_batch(
                    chunks, model=embedding_model, batch_size=batch_size
                )

                await self.db_session.commit()
                logger.info(f"Regenerated {embeddings_regenerated} embeddings")

            # Reindex all chunks with embeddings
            logger.info("Uploading chunks to search index")
            upload_result = await self.search_repo.reindex_all(
                batch_size=batch_size, skip=skip, limit=limit
            )

            # Calculate duration
            duration = (datetime.now(UTC) - start_time).total_seconds()

            result = {
                "total": upload_result["total"],
                "embeddings_regenerated": embeddings_regenerated,
                "uploaded": upload_result["uploaded"],
                "failed": upload_result["failed"],
                "skipped": upload_result.get("skipped", skip),
                "duration_seconds": round(duration, 2),
            }

            logger.info(
                f"Reindex complete: {result['uploaded']}/{result['total']} "
                f"chunks uploaded in {result['duration_seconds']}s"
            )

            return result

        except Exception as e:
            logger.error(f"Failed to reindex all chunks: {e}")
            raise

    async def delete_document_from_index(self, document_id: int) -> Dict[str, Any]:
        """
        Remove a document's chunks from the search index.

        Use this before reindexing a document after content changes.

        Args:
            document_id: Document ID to remove

        Returns:
            Dict: Deletion statistics
            {
                "deleted": int,
                "document_id": int
            }
        """
        try:
            logger.info(f"Deleting document_id={document_id} from search index")

            result = await self.search_repo.delete_document_chunks(document_id)

            logger.info(
                f"Deleted {result['deleted']} chunks for document_id={document_id}"
            )

            return result

        except Exception as e:
            logger.error(f"Failed to delete document from index: {e}")
            raise

    async def _generate_embeddings_batch(
        self,
        chunks: List[Any],
        model: str = "text-embedding-ada-002",
        batch_size: int = 100,
    ) -> int:
        """
        Generate embeddings for chunks in batches.

        This is an internal method that handles the actual embedding API calls
        and database updates.

        Args:
            chunks: List of Chunk ORM objects
            model: Embedding model name
            batch_size: Number of texts per API call

        Returns:
            int: Number of embeddings generated

        Raises:
            EmbeddingException: If API calls fail
        """
        if not chunks:
            return 0

        try:
            generated_count = 0

            # Process in batches
            for i in range(0, len(chunks), batch_size):
                batch = chunks[i : i + batch_size]
                texts = [chunk.content for chunk in batch]

                logger.debug(
                    f"Generating embeddings for batch {i // batch_size + 1} "
                    f"({len(texts)} texts)"
                )

                # Call Azure OpenAI
                embeddings = self.openai_client.generate_embeddings(
                    texts=texts, model=model
                )

                # Update chunks in database
                for chunk, embedding in zip(batch, embeddings):
                    await self.chunk_repo.update_embeddings(
                        chunk_id=chunk.id, embedding=embedding, model=model
                    )
                    generated_count += 1

                logger.debug(f"Generated {len(embeddings)} embeddings")

            # Flush changes to database
            await self.db_session.flush()

            logger.debug(f"Generated {generated_count} embeddings total")
            return generated_count

        except Exception as e:
            logger.error(f"Failed to generate embeddings: {e}")
            raise EmbeddingException(
                service_name="Azure OpenAI",
                operation="generate_embeddings_batch",
                parameters={"model": model, "batch_size": batch_size},
                original_error=e,
            )
