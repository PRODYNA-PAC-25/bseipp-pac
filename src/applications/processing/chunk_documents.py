"""
Document processing orchestrator.

Coordinates the workflow of chunking documents and generating embeddings.
"""

from typing import Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession

from data.repositories.document_repository import DocumentRepository
from data.repositories.chunk_repository import ChunkRepository
from data.schemas.document import UpdateDocumentSchema
from data.schemas.chunk import CreateChunkSchema
from logic.chunking.markdown_chunker import MarkdownChunker
from tools.azure_openai import AzureOpenAIClient
from utils.logging import Logger

logger = Logger.get_logger(suffix="chunk_documents")


class DocumentChunkingOrchestrator:
    """
    Orchestrates document chunking and embedding generation.

    Workflow:
    1. Fetch document from database
    2. Validate document status (must be 'pending')
    3. Update status to 'processing'
    4. Chunk the document using appropriate strategy
    5. Store chunks in database (bulk operation)
    6. Optionally generate embeddings
    7. Update document status to 'processed'
    8. Commit transaction (orchestrator level)
    """

    def __init__(self, db_session: AsyncSession):
        """
        Initialize orchestrator.

        Args:
            db_session: Database session for repository operations
        """
        self.db_session = db_session
        self.doc_repo = DocumentRepository(db_session)
        self.chunk_repo = ChunkRepository(db_session)

        # Initialize chunker with defaults from architecture (750 tokens, 125 overlap)
        self.markdown_chunker = MarkdownChunker(target_tokens=750, overlap_tokens=125)

    async def process_document(
        self,
        document_id: int,
        generate_embeddings: bool = True,
        index_in_search: bool = True,
    ) -> Dict[str, Any]:
        """
        Chunk a document and optionally generate embeddings and index in search.

        Args:
            document_id: ID of document to process
            generate_embeddings: Whether to generate embeddings for chunks
            index_in_search: Whether to index chunks in Azure AI Search (requires embeddings)

        Returns:
            Dict with processing stats:
            {
                'document_id': int,
                'chunks_created': int,
                'total_tokens': int,
                'embeddings_generated': bool,
                'indexed_in_search': bool,
                'status': str
            }

        Raises:
            ValueError: If document not found or in invalid state
            Exception: On processing errors
        """
        logger.debug(f"Starting processing for document {document_id}")

        # Fetch document
        document = await self.doc_repo.get_by_id(document_id)
        if not document:
            raise ValueError(f"Document {document_id} not found")

        # Validate status
        if document.status not in ["pending", "processing"]:
            raise ValueError(
                f"Document {document_id} has invalid status '{document.status}' "
                f"(expected 'pending' or 'processing')"
            )

        try:
            # Update status to processing
            await self.doc_repo.update(
                document_id, UpdateDocumentSchema(status="processing")
            )
            await self.db_session.flush()

            # Delete existing chunks if any (re-chunking)
            existing_count = await self.chunk_repo.delete_by_document_id(document_id)
            if existing_count > 0:
                logger.debug(
                    f"Deleted {existing_count} existing chunks for document {document_id}"
                )

            # Chunk the document
            chunk_results = await self._chunk_document(document)
            logger.debug(
                f"Created {len(chunk_results)} chunks for document {document_id}"
            )

            # Convert to schemas and store in database
            chunk_schemas = [
                CreateChunkSchema(
                    document_id=document_id,
                    content=result.content,
                    chunk_index=result.chunk_index,
                    chunking_strategy=result.chunking_strategy,
                    token_count=result.token_count,
                    preceding_context=result.preceding_context,
                    following_context=result.following_context,
                    chunk_metadata=result.metadata,
                )
                for result in chunk_results
            ]

            # Bulk create chunks
            created_chunks = await self.chunk_repo.create_many(chunk_schemas)
            await self.db_session.flush()

            # Calculate stats
            total_tokens = sum(chunk.token_count for chunk in created_chunks)

            # Generate embeddings if requested
            embeddings_generated = False
            if generate_embeddings and created_chunks:
                try:
                    await self._generate_embeddings(created_chunks)
                    embeddings_generated = True
                    logger.info(
                        f"Generated embeddings for {len(created_chunks)} chunks"
                    )
                except Exception as e:
                    logger.error(f"Failed to generate embeddings: {e}")
                    # Continue processing, embeddings can be generated later

            # Index in Azure AI Search if requested
            indexed_in_search = False
            if index_in_search and embeddings_generated and created_chunks:
                try:
                    from applications.indexing.index_chunks import (
                        ChunkIndexingOrchestrator,
                    )

                    indexing_orchestrator = ChunkIndexingOrchestrator(self.db_session)
                    chunk_ids = [chunk.id for chunk in created_chunks]

                    # Index without regenerating embeddings (already done)
                    index_result = await indexing_orchestrator.index_chunks_by_ids(
                        chunk_ids=chunk_ids,
                        generate_embeddings=False,
                        batch_size=100,
                    )

                    indexed_in_search = True
                    logger.info(
                        f"Indexed {index_result['uploaded']}/{len(created_chunks)} "
                        f"chunks in Azure AI Search"
                    )
                except Exception as e:
                    logger.error(f"Failed to index chunks in search: {e}")
                    # Continue processing, indexing can be done later
            elif index_in_search and not embeddings_generated:
                logger.warning(
                    "Skipping search indexing because embeddings were not generated"
                )

            # Update document status to processed
            await self.doc_repo.update(
                document_id, UpdateDocumentSchema(status="processed")
            )
            await self.db_session.flush()

            logger.debug(f"Successfully processed document {document_id}")

            return {
                "document_id": document_id,
                "chunks_created": len(created_chunks),
                "total_tokens": total_tokens,
                "embeddings_generated": embeddings_generated,
                "indexed_in_search": indexed_in_search,
                "status": "processed",
            }

        except Exception as e:
            logger.error(f"Failed to process document {document_id}: {e}")

            # Mark document as failed
            try:
                await self.doc_repo.update(
                    document_id, UpdateDocumentSchema(status="failed")
                )
                await self.db_session.flush()
            except Exception as update_error:
                logger.error(f"Failed to update document status: {update_error}")

            raise

    async def _chunk_document(self, document):
        """
        Chunk a document using appropriate strategy based on content type.

        Args:
            document: Document ORM model

        Returns:
            List of ChunkResult objects
        """
        # Select chunker based on content type
        if document.content_type == "markdown":
            chunker = self.markdown_chunker
        else:
            # For now, fallback to markdown chunker for all types
            # Can add more strategies later (HTML, plain text, etc.)
            logger.warning(
                f"No specific chunker for content_type='{document.content_type}', "
                f"using markdown chunker"
            )
            chunker = self.markdown_chunker

        # Chunk the content
        metadata = document.doc_metadata or {}
        chunk_results = chunker.chunk_document(
            content=document.content, metadata=metadata
        )

        return chunk_results

    async def _generate_embeddings(self, chunks):
        """
        Generate embeddings for chunks using Azure OpenAI.

        Args:
            chunks: List of Chunk ORM models

        Raises:
            Exception: If embedding generation fails
        """
        try:
            client = AzureOpenAIClient()
        except Exception as e:
            logger.error(f"Failed to initialize Azure OpenAI client: {e}")
            raise

        # Batch embeddings for efficiency (max 16 at a time per API limit)
        batch_size = 16

        for i in range(0, len(chunks), batch_size):
            batch = chunks[i : i + batch_size]
            texts = [chunk.content for chunk in batch]

            try:
                # Generate embeddings
                embeddings = client.generate_embeddings(
                    texts=texts, model="text-embedding-ada-002"
                )

                # Update chunks with embeddings
                for chunk, embedding in zip(batch, embeddings):
                    await self.chunk_repo.update_embeddings(
                        chunk_id=chunk.id,
                        embedding=embedding,
                        model="text-embedding-ada-002",
                    )

                await self.db_session.flush()

                logger.debug(f"Generated embeddings for batch {i // batch_size + 1}")

            except Exception as e:
                logger.error(f"Failed to generate embeddings for batch: {e}")
                raise


async def process_pending_documents(
    db_session: AsyncSession,
    limit: int = 10,
    generate_embeddings: bool = True,
    index_in_search: bool = True,
) -> Dict[str, Any]:
    """
    Process pending documents (chunk + optionally embed + index).

    Convenience function that can be called from:
    - API endpoint
    - Background job
    - CLI command

    Args:
        db_session: Database session
        limit: Maximum number of documents to process
        generate_embeddings: Whether to generate embeddings
        index_in_search: Whether to index in Azure AI Search

    Returns:
        Dict with processing statistics:
        {
            'processed': int,
            'failed': int,
            'total_chunks': int,
            'total_tokens': int,
            'total_indexed': int
        }
    """
    orchestrator = DocumentChunkingOrchestrator(db_session)
    doc_repo = DocumentRepository(db_session)

    # Get pending documents
    pending_docs = await doc_repo.get_pending_processing(limit=limit)

    # Extract IDs upfront to avoid detached instance issues after rollback
    doc_ids = [doc.id for doc in pending_docs]

    stats = {
        "processed": 0,
        "failed": 0,
        "total_chunks": 0,
        "total_tokens": 0,
        "total_indexed": 0,
    }

    logger.info(f"Processing {len(doc_ids)} pending documents")

    for doc_id in doc_ids:
        try:
            result = await orchestrator.process_document(
                document_id=doc_id,
                generate_embeddings=generate_embeddings,
                index_in_search=index_in_search,
            )
            await db_session.commit()  # Commit each document separately

            stats["processed"] += 1
            stats["total_chunks"] += result["chunks_created"]
            stats["total_tokens"] += result["total_tokens"]
            if result.get("indexed_in_search", False):
                stats["total_indexed"] += result["chunks_created"]

        except Exception as e:
            await db_session.rollback()
            logger.error(f"Failed to process document {doc_id}: {e}")
            stats["failed"] += 1

    logger.info(
        f"Processing complete: {stats['processed']} processed, "
        f"{stats['failed']} failed, {stats['total_chunks']} chunks created, "
        f"{stats['total_indexed']} indexed"
    )

    return stats


async def process_single_document(
    db_session: AsyncSession,
    document_id: int,
    generate_embeddings: bool = True,
    index_in_search: bool = True,
) -> Dict[str, Any]:
    """
    Process a single document by ID.

    Args:
        db_session: Database session
        document_id: ID of document to process
        generate_embeddings: Whether to generate embeddings
        index_in_search: Whether to index in Azure AI Search

    Returns:
        Dict with processing results

    Raises:
        ValueError: If document not found
        Exception: On processing errors
    """
    orchestrator = DocumentChunkingOrchestrator(db_session)

    result = await orchestrator.process_document(
        document_id=document_id,
        generate_embeddings=generate_embeddings,
        index_in_search=index_in_search,
    )
    await db_session.commit()

    return result
