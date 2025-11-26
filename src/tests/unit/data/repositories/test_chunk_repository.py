"""
Unit tests for chunk repository.

Tests basic CRUD operations against the test database.
"""

import hashlib
import pytest
import pytest_asyncio
from datetime import datetime, UTC

from data.repositories.chunk_repository import ChunkRepository
from data.repositories.document_repository import DocumentRepository
from data.schemas.chunk import CreateChunkSchema, UpdateChunkSchema
from data.schemas.document import CreateDocumentSchema


@pytest_asyncio.fixture
async def sample_document(db_session):
    """Create a sample document for testing chunks."""
    doc_repo = DocumentRepository(db_session)

    test_content = "# Test Document\n\nThis is a test document for chunking."
    content_hash = hashlib.sha256(test_content.encode()).hexdigest()

    # Use unique URL with timestamp to avoid conflicts
    import time

    unique_url = f"https://github.com/test/repo/blob/main/chunk-test-{time.time()}.md"

    doc_data = CreateDocumentSchema(
        url=unique_url,
        title="Chunk Test Document",
        source="azure",
        content=test_content,
        content_type="markdown",
        content_hash=content_hash,
        status="pending",
        last_scraped_at=datetime.now(UTC).replace(tzinfo=None),
    )

    doc = await doc_repo.create(doc_data)
    return doc


@pytest.mark.asyncio
class TestChunkRepository:
    """Test cases for ChunkRepository."""

    async def test_create_chunk(self, db_session, sample_document):
        """Test creating a new chunk."""
        repo = ChunkRepository(db_session)

        chunk_data = CreateChunkSchema(
            document_id=sample_document.id,
            content="# Test Document\n\nThis is a test.",
            chunk_index=0,
            chunking_strategy="markdown",
            token_count=12,
            preceding_context=None,
            following_context="More content follows...",
            chunk_metadata={"heading": "Test Document"},
        )

        chunk = await repo.create(chunk_data)

        assert chunk.id is not None
        assert chunk.document_id == sample_document.id
        assert chunk.chunk_index == 0
        assert chunk.chunking_strategy == "markdown"
        assert chunk.token_count == 12
        assert chunk.embedding is None  # No embedding yet

    async def test_create_many_chunks(self, db_session, sample_document):
        """Test bulk creating chunks."""
        repo = ChunkRepository(db_session)

        chunks_data = [
            CreateChunkSchema(
                document_id=sample_document.id,
                content=f"Chunk {i} content",
                chunk_index=i,
                chunking_strategy="markdown",
                token_count=10 + i,
                chunk_metadata={"section": f"Section {i}"},
            )
            for i in range(3)
        ]

        chunks = await repo.create_many(chunks_data)

        assert len(chunks) == 3
        assert all(chunk.id is not None for chunk in chunks)
        assert [chunk.chunk_index for chunk in chunks] == [0, 1, 2]
        assert [chunk.token_count for chunk in chunks] == [10, 11, 12]

    async def test_get_by_id(self, db_session, sample_document):
        """Test retrieving chunk by ID."""
        repo = ChunkRepository(db_session)

        # Create a chunk
        chunk_data = CreateChunkSchema(
            document_id=sample_document.id,
            content="Test chunk content",
            chunk_index=0,
            chunking_strategy="markdown",
            token_count=5,
        )
        created = await repo.create(chunk_data)

        # Retrieve it
        retrieved = await repo.get_by_id(created.id)

        assert retrieved is not None
        assert retrieved.id == created.id
        assert retrieved.content == "Test chunk content"

    async def test_get_by_document_id(self, db_session, sample_document):
        """Test retrieving all chunks for a document."""
        repo = ChunkRepository(db_session)

        # Create multiple chunks
        chunks_data = [
            CreateChunkSchema(
                document_id=sample_document.id,
                content=f"Chunk {i}",
                chunk_index=i,
                chunking_strategy="markdown",
                token_count=5,
            )
            for i in range(3)
        ]
        await repo.create_many(chunks_data)

        # Retrieve all chunks
        chunks = await repo.get_by_document_id(sample_document.id)

        assert len(chunks) == 3
        # Should be ordered by chunk_index
        assert [chunk.chunk_index for chunk in chunks] == [0, 1, 2]

    async def test_get_by_document_id_and_index(self, db_session, sample_document):
        """Test retrieving a specific chunk by document ID and index."""
        repo = ChunkRepository(db_session)

        # Create chunks
        chunks_data = [
            CreateChunkSchema(
                document_id=sample_document.id,
                content=f"Chunk {i}",
                chunk_index=i,
                chunking_strategy="markdown",
                token_count=5,
            )
            for i in range(3)
        ]
        await repo.create_many(chunks_data)

        # Retrieve specific chunk
        chunk = await repo.get_by_document_id_and_index(sample_document.id, 1)

        assert chunk is not None
        assert chunk.chunk_index == 1
        assert chunk.content == "Chunk 1"

    async def test_update_chunk(self, db_session, sample_document):
        """Test updating a chunk."""
        repo = ChunkRepository(db_session)

        # Create a chunk
        chunk_data = CreateChunkSchema(
            document_id=sample_document.id,
            content="Original content",
            chunk_index=0,
            chunking_strategy="markdown",
            token_count=10,
        )
        created = await repo.create(chunk_data)

        # Update it
        update_data = UpdateChunkSchema(
            content="Updated content",
            token_count=15,
        )
        updated = await repo.update(created.id, update_data)

        assert updated is not None
        assert updated.content == "Updated content"
        assert updated.token_count == 15
        assert updated.chunk_index == 0  # Unchanged

    async def test_update_embeddings(self, db_session, sample_document):
        """Test updating chunk embeddings."""
        repo = ChunkRepository(db_session)

        # Create a chunk without embedding
        chunk_data = CreateChunkSchema(
            document_id=sample_document.id,
            content="Test content",
            chunk_index=0,
            chunking_strategy="markdown",
            token_count=5,
        )
        created = await repo.create(chunk_data)
        assert created.embedding is None

        # Add embedding
        test_embedding = [0.1, 0.2, 0.3, 0.4, 0.5]
        updated = await repo.update_embeddings(
            created.id, test_embedding, "text-embedding-ada-002"
        )

        assert updated is not None
        assert updated.embedding == test_embedding
        assert updated.embedding_model == "text-embedding-ada-002"

    async def test_delete_chunk(self, db_session, sample_document):
        """Test deleting a chunk."""
        repo = ChunkRepository(db_session)

        # Create a chunk
        chunk_data = CreateChunkSchema(
            document_id=sample_document.id,
            content="To be deleted",
            chunk_index=0,
            chunking_strategy="markdown",
            token_count=5,
        )
        created = await repo.create(chunk_data)

        # Delete it
        deleted = await repo.delete(created.id)
        assert deleted is True

        # Verify it's gone
        retrieved = await repo.get_by_id(created.id)
        assert retrieved is None

    async def test_delete_by_document_id(self, db_session, sample_document):
        """Test deleting all chunks for a document."""
        repo = ChunkRepository(db_session)

        # Create multiple chunks
        chunks_data = [
            CreateChunkSchema(
                document_id=sample_document.id,
                content=f"Chunk {i}",
                chunk_index=i,
                chunking_strategy="markdown",
                token_count=5,
            )
            for i in range(3)
        ]
        await repo.create_many(chunks_data)

        # Delete all chunks for the document
        deleted_count = await repo.delete_by_document_id(sample_document.id)

        assert deleted_count == 3

        # Verify they're all gone
        chunks = await repo.get_by_document_id(sample_document.id)
        assert len(chunks) == 0

    async def test_count_by_document_id(self, db_session, sample_document):
        """Test counting chunks for a document."""
        repo = ChunkRepository(db_session)

        # Initially no chunks
        count = await repo.count_by_document_id(sample_document.id)
        assert count == 0

        # Create some chunks
        chunks_data = [
            CreateChunkSchema(
                document_id=sample_document.id,
                content=f"Chunk {i}",
                chunk_index=i,
                chunking_strategy="markdown",
                token_count=5,
            )
            for i in range(5)
        ]
        await repo.create_many(chunks_data)

        # Count again
        count = await repo.count_by_document_id(sample_document.id)
        assert count == 5

    async def test_get_chunks_without_embeddings(self, db_session, sample_document):
        """Test retrieving chunks that don't have embeddings."""
        repo = ChunkRepository(db_session)

        # Create chunks, some with embeddings and some without
        chunks_data = [
            CreateChunkSchema(
                document_id=sample_document.id,
                content=f"Chunk {i}",
                chunk_index=i,
                chunking_strategy="markdown",
                token_count=5,
                embedding=[0.1, 0.2]
                if i % 2 == 0
                else None,  # Even indexed have embeddings
                embedding_model="test-model" if i % 2 == 0 else None,
            )
            for i in range(4)
        ]
        await repo.create_many(chunks_data)
        await db_session.flush()  # Flush to make visible in this transaction

        # Get all chunks for this document and filter those without embeddings
        all_doc_chunks = await repo.get_by_document_id(sample_document.id)
        chunks_without_embeddings = [
            chunk for chunk in all_doc_chunks if chunk.embedding is None
        ]

        assert len(chunks_without_embeddings) == 2
        # Should be chunks with indices 1 and 3
        assert all(chunk.embedding is None for chunk in chunks_without_embeddings)
        assert sorted([chunk.chunk_index for chunk in chunks_without_embeddings]) == [
            1,
            3,
        ]

    async def test_cascade_delete(self, db_session, sample_document):
        """Test that chunks are deleted when document is deleted (cascade)."""
        chunk_repo = ChunkRepository(db_session)
        doc_repo = DocumentRepository(db_session)

        # Create chunks
        chunks_data = [
            CreateChunkSchema(
                document_id=sample_document.id,
                content=f"Chunk {i}",
                chunk_index=i,
                chunking_strategy="markdown",
                token_count=5,
            )
            for i in range(3)
        ]
        await chunk_repo.create_many(chunks_data)

        # Verify chunks exist
        chunks_before = await chunk_repo.get_by_document_id(sample_document.id)
        assert len(chunks_before) == 3

        # Delete the document
        await doc_repo.delete(sample_document.id)
        await db_session.commit()  # Commit to trigger cascade

        # Verify chunks are gone (cascade delete)
        chunks_after = await chunk_repo.get_by_document_id(sample_document.id)
        assert len(chunks_after) == 0
