"""
Unit tests for document chunking orchestrator.

Tests the full workflow of chunking documents and generating embeddings.
"""

import hashlib
import pytest
import pytest_asyncio
from datetime import datetime, UTC
from unittest.mock import Mock, patch

from applications.processing.chunk_documents import (
    DocumentChunkingOrchestrator,
    process_pending_documents,
    process_single_document,
)
from data.repositories.document_repository import DocumentRepository
from data.repositories.chunk_repository import ChunkRepository
from data.schemas.document import CreateDocumentSchema, UpdateDocumentSchema


@pytest_asyncio.fixture
async def sample_document(db_session):
    """Create a sample document for testing."""
    doc_repo = DocumentRepository(db_session)

    test_content = """# Test Document

## Introduction

This is a test document for chunking.

## Main Content

This section has the main content with enough text to create multiple chunks
when we use a small target token size for testing purposes.

### Subsection

More detailed content in a subsection.

## Conclusion

Final thoughts and summary."""

    content_hash = hashlib.sha256(test_content.encode()).hexdigest()

    # Use unique URL with timestamp to avoid conflicts
    import time

    unique_url = f"https://github.com/test/repo/blob/main/test-{time.time()}.md"

    doc_data = CreateDocumentSchema(
        url=unique_url,
        title="Test Document",
        source="azure",
        content=test_content,
        content_type="markdown",
        content_hash=content_hash,
        status="pending",
        last_scraped_at=datetime.now(UTC).replace(tzinfo=None),
    )

    doc = await doc_repo.create(doc_data)
    # Don't commit here - let the test transaction handle it
    return doc


class TestDocumentChunkingOrchestrator:
    """Test cases for DocumentChunkingOrchestrator."""

    @pytest.mark.asyncio
    async def test_process_document_basic(self, db_session, sample_document):
        """Test basic document processing without embeddings."""
        orchestrator = DocumentChunkingOrchestrator(db_session)

        result = await orchestrator.process_document(
            document_id=sample_document.id,
            generate_embeddings=False,
            index_in_search=False,
        )

        assert result["document_id"] == sample_document.id
        assert result["chunks_created"] > 0
        assert result["total_tokens"] > 0
        assert result["embeddings_generated"] is False
        assert result["indexed_in_search"] is False
        assert result["status"] == "processed"

        # Verify document status updated
        doc_repo = DocumentRepository(db_session)
        updated_doc = await doc_repo.get_by_id(sample_document.id)
        assert updated_doc.status == "processed"

        # Verify chunks were created
        chunk_repo = ChunkRepository(db_session)
        chunks = await chunk_repo.get_by_document_id(sample_document.id)
        assert len(chunks) == result["chunks_created"]
        assert all(chunk.chunking_strategy == "markdown" for chunk in chunks)

    @pytest.mark.asyncio
    async def test_process_document_with_embeddings(self, db_session, sample_document):
        """Test document processing with embedding generation."""
        orchestrator = DocumentChunkingOrchestrator(db_session)

        # Mock the Azure OpenAI client
        with patch(
            "applications.processing.chunk_documents.AzureOpenAIClient"
        ) as mock_client_class:
            mock_client = Mock()
            mock_client.generate_embeddings.return_value = [
                [0.1, 0.2, 0.3] for _ in range(10)
            ]  # Mock embeddings
            mock_client_class.return_value = mock_client

            result = await orchestrator.process_document(
                document_id=sample_document.id,
                generate_embeddings=True,
                index_in_search=False,
            )

            assert result["embeddings_generated"] is True
            assert result["indexed_in_search"] is False

            # Verify chunks have embeddings
            chunk_repo = ChunkRepository(db_session)
            chunks = await chunk_repo.get_by_document_id(sample_document.id)
            assert all(chunk.embedding is not None for chunk in chunks)
            assert all(
                chunk.embedding_model == "text-embedding-ada-002" for chunk in chunks
            )

    @pytest.mark.asyncio
    async def test_process_document_not_found(self, db_session):
        """Test processing non-existent document."""
        orchestrator = DocumentChunkingOrchestrator(db_session)

        with pytest.raises(ValueError, match="Document.*not found"):
            await orchestrator.process_document(document_id=99999)

    @pytest.mark.asyncio
    async def test_process_document_invalid_status(self, db_session, sample_document):
        """Test processing document with invalid status."""
        # Update document to 'processed' status
        doc_repo = DocumentRepository(db_session)
        await doc_repo.update(
            sample_document.id, UpdateDocumentSchema(status="processed")
        )
        await db_session.commit()

        orchestrator = DocumentChunkingOrchestrator(db_session)

        with pytest.raises(ValueError, match="invalid status"):
            await orchestrator.process_document(document_id=sample_document.id)

    @pytest.mark.asyncio
    async def test_process_document_rechunking(self, db_session, sample_document):
        """Test re-chunking a document (deletes existing chunks)."""
        orchestrator = DocumentChunkingOrchestrator(db_session)
        chunk_repo = ChunkRepository(db_session)

        # First processing
        await orchestrator.process_document(
            document_id=sample_document.id,
            generate_embeddings=False,
            index_in_search=False,
        )
        await db_session.commit()

        # Reset document status to pending for re-processing
        doc_repo = DocumentRepository(db_session)
        await doc_repo.update(
            sample_document.id, UpdateDocumentSchema(status="pending")
        )
        await db_session.commit()

        # Second processing (should delete old chunks and create new ones)
        result2 = await orchestrator.process_document(
            document_id=sample_document.id,
            generate_embeddings=False,
            index_in_search=False,
        )
        await db_session.commit()

        # Should have same or similar number of chunks
        chunks = await chunk_repo.get_by_document_id(sample_document.id)
        assert len(chunks) == result2["chunks_created"]

    @pytest.mark.asyncio
    async def test_process_document_error_handling(self, db_session, sample_document):
        """Test that errors during processing mark document as failed."""
        orchestrator = DocumentChunkingOrchestrator(db_session)

        # Mock chunker to raise an error
        with patch.object(
            orchestrator.markdown_chunker,
            "chunk_document",
            side_effect=Exception("Chunking error"),
        ):
            with pytest.raises(Exception, match="Chunking error"):
                await orchestrator.process_document(
                    document_id=sample_document.id,
                    generate_embeddings=False,
                    index_in_search=False,
                )

        # Document should be marked as failed
        doc_repo = DocumentRepository(db_session)
        doc = await doc_repo.get_by_id(sample_document.id)
        assert doc.status == "failed"

    @pytest.mark.asyncio
    async def test_process_document_embedding_failure_continues(
        self, db_session, sample_document
    ):
        """Test that embedding failures don't stop processing."""
        orchestrator = DocumentChunkingOrchestrator(db_session)

        # Mock Azure OpenAI to raise an error
        with patch(
            "applications.processing.chunk_documents.AzureOpenAIClient",
            side_effect=Exception("API error"),
        ):
            result = await orchestrator.process_document(
                document_id=sample_document.id,
                generate_embeddings=True,
                index_in_search=False,
            )

            # Processing should complete despite embedding failure
            assert result["status"] == "processed"
            assert result["embeddings_generated"] is False
            assert result["indexed_in_search"] is False
            assert result["chunks_created"] > 0

    @pytest.mark.asyncio
    async def test_chunk_ordering(self, db_session, sample_document):
        """Test that chunks are ordered correctly by chunk_index."""
        orchestrator = DocumentChunkingOrchestrator(db_session)

        await orchestrator.process_document(
            document_id=sample_document.id,
            generate_embeddings=False,
            index_in_search=False,
        )

        # Get chunks
        chunk_repo = ChunkRepository(db_session)
        chunks = await chunk_repo.get_by_document_id(
            sample_document.id, order_by_index=True
        )

        # Verify sequential ordering
        indices = [chunk.chunk_index for chunk in chunks]
        assert indices == list(range(len(indices)))

    @pytest.mark.asyncio
    async def test_token_counts_accurate(self, db_session, sample_document):
        """Test that token counts are stored correctly."""
        orchestrator = DocumentChunkingOrchestrator(db_session)

        result = await orchestrator.process_document(
            document_id=sample_document.id,
            generate_embeddings=False,
            index_in_search=False,
        )

        # Get chunks
        chunk_repo = ChunkRepository(db_session)
        chunks = await chunk_repo.get_by_document_id(sample_document.id)

        # All chunks should have positive token counts
        assert all(chunk.token_count > 0 for chunk in chunks)

        # Total tokens should match result
        total_tokens = sum(chunk.token_count for chunk in chunks)
        assert total_tokens == result["total_tokens"]


class TestConvenienceFunctions:
    """Test cases for convenience functions."""

    @pytest.mark.asyncio
    async def test_process_pending_documents(self, db_session):
        """Test processing multiple pending documents."""
        doc_repo = DocumentRepository(db_session)

        # Use unique URLs with timestamp
        import time

        base_time = time.time()

        # Create multiple pending documents
        for i in range(3):
            content = f"# Document {i}\n\nContent for document {i}."
            doc_data = CreateDocumentSchema(
                url=f"https://example.com/doc-{base_time}-{i}.md",
                title=f"Document {i}",
                source="azure",
                content=content,
                content_type="markdown",
                content_hash=hashlib.sha256(content.encode()).hexdigest(),
                status="pending",
            )
            await doc_repo.create(doc_data)

        await db_session.commit()

        # Process pending documents
        stats = await process_pending_documents(
            db_session=db_session,
            limit=100,
            generate_embeddings=False,
            index_in_search=False,
        )

        # Should process at least our 3 documents
        assert stats["processed"] >= 3
        assert stats["failed"] == 0
        assert stats["total_chunks"] > 0
        assert stats["total_tokens"] > 0
        assert stats["total_indexed"] == 0  # No indexing requested

    @pytest.mark.asyncio
    async def test_process_pending_documents_with_limit(self, db_session):
        """Test processing with limit parameter."""
        doc_repo = DocumentRepository(db_session)

        import time

        base_time = time.time()

        # Create 5 pending documents with unique URLs
        for i in range(5):
            content = f"# Document {i}\n\nContent for document {i}."
            doc_data = CreateDocumentSchema(
                url=f"https://example.com/limit-test-{base_time}-{i}.md",
                title=f"Document {i}",
                source="azure",
                content=content,
                content_type="markdown",
                content_hash=hashlib.sha256(content.encode()).hexdigest(),
                status="pending",
            )
            await doc_repo.create(doc_data)

        await db_session.commit()

        # Count our specific pending documents before processing
        pending_before = await doc_repo.get_pending_processing(limit=100)
        our_docs_before = [
            d for d in pending_before if f"limit-test-{base_time}-" in d.url
        ]
        assert len(our_docs_before) == 5

        # Process only 2 documents
        stats = await process_pending_documents(
            db_session=db_session,
            limit=2,
            generate_embeddings=False,
            index_in_search=False,
        )

        assert stats["processed"] == 2

        # Verify 3 of our documents still pending
        pending_after = await doc_repo.get_pending_processing(limit=100)
        our_docs_after = [
            d for d in pending_after if f"limit-test-{base_time}-" in d.url
        ]
        assert len(our_docs_after) == 3

    @pytest.mark.asyncio
    async def test_process_single_document(self, db_session, sample_document):
        """Test processing a single document by ID."""
        result = await process_single_document(
            db_session=db_session,
            document_id=sample_document.id,
            generate_embeddings=False,
            index_in_search=False,
        )

        assert result["document_id"] == sample_document.id
        assert result["status"] == "processed"
        assert result["chunks_created"] > 0
        assert result["indexed_in_search"] is False

    @pytest.mark.asyncio
    async def test_process_pending_documents_with_failures(self, db_session):
        """Test that failures don't stop batch processing."""
        doc_repo = DocumentRepository(db_session)

        import time

        base_time = time.time()

        # Create valid documents with unique URLs
        doc_ids = []
        for i in range(2):
            content = f"# Document {i}\n\nContent for document {i}."
            doc_data = CreateDocumentSchema(
                url=f"https://example.com/failure-test-{base_time}-{i}.md",
                title=f"Document {i}",
                source="azure",
                content=content,
                content_type="markdown",
                content_hash=hashlib.sha256(content.encode()).hexdigest(),
                status="pending",
            )
            doc = await doc_repo.create(doc_data)
            doc_ids.append(doc.id)

        await db_session.commit()

        # Mock to cause failure on first document
        with patch(
            "applications.processing.chunk_documents.DocumentChunkingOrchestrator.process_document"
        ) as mock_process:
            # First call fails, second succeeds
            mock_process.side_effect = [
                Exception("Processing error"),
                {
                    "document_id": doc_ids[1],
                    "chunks_created": 3,
                    "total_tokens": 100,
                    "embeddings_generated": False,
                    "indexed_in_search": False,
                    "status": "processed",
                },
            ]

            stats = await process_pending_documents(
                db_session=db_session,
                limit=2,
                generate_embeddings=False,
                index_in_search=False,
            )

            # One should succeed, one should fail
            assert stats["processed"] == 1
            assert stats["failed"] == 1
