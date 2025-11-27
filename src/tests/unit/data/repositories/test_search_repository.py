"""
Unit tests for search repository.
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, UTC

from data.repositories.search_repository import SearchRepository
from data.models import Chunk, Document
from utils.exceptions import ValidationException


@pytest.fixture
def mock_session():
    """Mock async database session."""
    session = AsyncMock()
    return session


@pytest.fixture
def mock_search_client():
    """Mock Azure Search client."""
    with patch(
        "data.repositories.search_repository.get_search_client"
    ) as mock_get_client:
        mock_client = Mock()
        mock_client.upsert_chunks = AsyncMock()
        mock_client.delete_by_document_id = AsyncMock()
        mock_get_client.return_value = mock_client
        yield mock_client


@pytest.fixture
def sample_document():
    """Create a sample document for testing."""
    doc = Document(
        id=1,
        url="https://example.com/doc1",
        title="Test Document",
        source="azure",
        content="Test content",
        content_type="markdown",
        content_hash="abc123",
        version=1,
        status="processed",
        doc_metadata={"vendor": "azure", "tags": ["compute", "vm"]},
    )
    doc.last_scraped_at = datetime.now(UTC).replace(tzinfo=None)
    return doc


@pytest.fixture
def sample_chunk_with_embedding(sample_document):
    """Create a sample chunk with embedding."""
    chunk = Chunk(
        id=1,
        document_id=sample_document.id,
        content="Test chunk content",
        chunk_index=0,
        chunking_strategy="semantic",
        token_count=100,
        embedding=[0.1] * 1536,  # Mock embedding
        embedding_model="text-embedding-ada-002",
    )
    chunk.document = sample_document
    return chunk


class TestSearchRepositoryInit:
    """Tests for SearchRepository initialization."""

    def test_init(self, mock_session, mock_search_client):
        """Test repository initialization."""
        repo = SearchRepository(mock_session)

        assert repo.session == mock_session
        assert repo.search_client is not None


class TestIndexChunks:
    """Tests for index_chunks method."""

    @pytest.mark.asyncio
    async def test_index_chunks_empty_list(self, mock_session, mock_search_client):
        """Test indexing empty chunk list returns zero stats."""
        repo = SearchRepository(mock_session)

        result = await repo.index_chunks([])

        assert result["total"] == 0
        assert result["uploaded"] == 0
        assert result["failed"] == 0
        assert result["batches"] == 0

    @pytest.mark.asyncio
    async def test_index_chunks_success(
        self, mock_session, mock_search_client, sample_chunk_with_embedding
    ):
        """Test successful chunk indexing."""
        repo = SearchRepository(mock_session)

        # Mock database query result
        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = [
            sample_chunk_with_embedding
        ]
        mock_session.execute.return_value = mock_result

        # Mock search client upload
        mock_search_client.upsert_chunks.return_value = {
            "uploaded": 1,
            "failed": 0,
            "total": 1,
        }

        result = await repo.index_chunks([1])

        assert result["total"] == 1
        assert result["uploaded"] == 1
        assert result["failed"] == 0
        assert result["batches"] == 1

    @pytest.mark.asyncio
    async def test_index_chunks_missing_embeddings(
        self, mock_session, mock_search_client, sample_document
    ):
        """Test indexing fails when chunks missing embeddings."""
        repo = SearchRepository(mock_session)

        # Create chunk without embedding
        chunk_no_embedding = Chunk(
            id=1,
            document_id=sample_document.id,
            content="Test chunk",
            chunk_index=0,
            chunking_strategy="semantic",
            token_count=100,
            embedding=None,  # No embedding
        )
        chunk_no_embedding.document = sample_document

        # Mock database query result
        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = [chunk_no_embedding]
        mock_session.execute.return_value = mock_result

        with pytest.raises(ValidationException) as exc_info:
            await repo.index_chunks([1])

        assert "missing embeddings" in str(exc_info.value).lower()

    @pytest.mark.asyncio
    async def test_index_chunks_not_found(self, mock_session, mock_search_client):
        """Test indexing fails when chunks not found."""
        repo = SearchRepository(mock_session)

        # Mock empty database query result
        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        with pytest.raises(ValidationException) as exc_info:
            await repo.index_chunks([999])

        assert "No chunks found" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_index_chunks_batching(
        self, mock_session, mock_search_client, sample_document
    ):
        """Test chunk indexing with multiple batches."""
        repo = SearchRepository(mock_session)

        # Create 250 chunks (will be 3 batches of 100)
        chunks = []
        for i in range(250):
            chunk = Chunk(
                id=i,
                document_id=sample_document.id,
                content=f"Chunk {i}",
                chunk_index=i,
                chunking_strategy="semantic",
                token_count=100,
                embedding=[0.1] * 1536,
            )
            chunk.document = sample_document
            chunks.append(chunk)

        # Mock database query result
        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = chunks
        mock_session.execute.return_value = mock_result

        # Mock search client upload (called 3 times)
        mock_search_client.upsert_chunks.return_value = {
            "uploaded": 100,
            "failed": 0,
            "total": 100,
        }

        result = await repo.index_chunks(list(range(250)), batch_size=100)

        assert result["total"] == 250
        assert result["uploaded"] == 300  # 3 batches * 100 uploaded per batch
        assert result["batches"] == 3

        # Verify upsert was called 3 times
        assert mock_search_client.upsert_chunks.call_count == 3


class TestIndexDocumentChunks:
    """Tests for index_document_chunks method."""

    @pytest.mark.asyncio
    async def test_index_document_chunks_success(
        self, mock_session, mock_search_client, sample_chunk_with_embedding
    ):
        """Test indexing all chunks for a document."""
        repo = SearchRepository(mock_session)

        # Mock database query result
        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = [
            sample_chunk_with_embedding
        ]
        mock_session.execute.return_value = mock_result

        # Mock search client upload
        mock_search_client.upsert_chunks.return_value = {
            "uploaded": 1,
            "failed": 0,
            "total": 1,
        }

        result = await repo.index_document_chunks(document_id=1)

        assert result["total"] == 1
        assert result["uploaded"] == 1

    @pytest.mark.asyncio
    async def test_index_document_chunks_no_chunks(
        self, mock_session, mock_search_client
    ):
        """Test indexing document with no chunks fails."""
        repo = SearchRepository(mock_session)

        # Mock empty database query result
        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        with pytest.raises(ValidationException) as exc_info:
            await repo.index_document_chunks(document_id=999)

        assert "No chunks found" in str(exc_info.value)


class TestReindexAll:
    """Tests for reindex_all method."""

    @pytest.mark.asyncio
    async def test_reindex_all_no_chunks(self, mock_session, mock_search_client):
        """Test reindexing when no chunks exist."""
        repo = SearchRepository(mock_session)

        # Mock empty database query result
        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute.return_value = mock_result

        result = await repo.reindex_all()

        assert result["total"] == 0
        assert result["uploaded"] == 0
        assert result["skipped"] == 0

    @pytest.mark.asyncio
    async def test_reindex_all_with_limit(
        self, mock_session, mock_search_client, sample_chunk_with_embedding
    ):
        """Test reindexing with limit parameter."""
        repo = SearchRepository(mock_session)

        # Mock database query result
        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = [
            sample_chunk_with_embedding
        ]
        mock_session.execute.return_value = mock_result

        # Mock search client
        mock_search_client.upsert_chunks.return_value = {
            "uploaded": 1,
            "failed": 0,
            "total": 1,
        }

        result = await repo.reindex_all(limit=10, skip=5)

        assert result["total"] == 1
        assert result["uploaded"] == 1
        assert result["skipped"] == 5


class TestDeleteDocumentChunks:
    """Tests for delete_document_chunks method."""

    @pytest.mark.asyncio
    async def test_delete_document_chunks_success(
        self, mock_session, mock_search_client
    ):
        """Test successful deletion of document chunks."""
        repo = SearchRepository(mock_session)

        # Mock search client delete
        mock_search_client.delete_by_document_id.return_value = {
            "deleted": 5,
            "document_id": 1,
        }

        result = await repo.delete_document_chunks(document_id=1)

        assert result["deleted"] == 5
        assert result["document_id"] == 1


class TestChunkToSearchDocument:
    """Tests for _chunk_to_search_document transformation."""

    def test_chunk_to_search_document_success(
        self, mock_session, mock_search_client, sample_chunk_with_embedding
    ):
        """Test successful transformation of chunk to search document."""
        repo = SearchRepository(mock_session)

        search_doc = repo._chunk_to_search_document(sample_chunk_with_embedding)

        # Check required fields
        assert search_doc["chunk_id"] == "doc1_chunk0"
        assert search_doc["document_id"] == 1
        assert search_doc["chunk_index"] == 0
        assert search_doc["content"] == "Test chunk content"
        assert search_doc["title"] == "Test Document"
        assert search_doc["content_vector"] == sample_chunk_with_embedding.embedding
        assert search_doc["source"] == "azure"
        assert search_doc["vendor"] == "azure"
        assert search_doc["tags"] == ["compute", "vm"]
        assert search_doc["content_type"] == "markdown"
        assert search_doc["chunking_strategy"] == "semantic"
        assert search_doc["document_version"] == 1

    def test_chunk_to_search_document_no_document(
        self, mock_session, mock_search_client
    ):
        """Test transformation fails when document relationship not loaded."""
        repo = SearchRepository(mock_session)

        chunk = Chunk(
            id=1,
            document_id=1,
            content="Test",
            chunk_index=0,
            chunking_strategy="semantic",
            token_count=100,
            embedding=[0.1] * 1536,
        )
        chunk.document = None  # No document loaded

        with pytest.raises(ValidationException) as exc_info:
            repo._chunk_to_search_document(chunk)

        assert "no document relationship" in str(exc_info.value).lower()

    def test_chunk_to_search_document_no_tags(
        self, mock_session, mock_search_client, sample_document
    ):
        """Test transformation with document that has no tags."""
        repo = SearchRepository(mock_session)

        # Document with no tags in metadata
        sample_document.doc_metadata = {"vendor": "aws"}

        chunk = Chunk(
            id=1,
            document_id=sample_document.id,
            content="Test chunk",
            chunk_index=0,
            chunking_strategy="semantic",
            token_count=100,
            embedding=[0.1] * 1536,
        )
        chunk.document = sample_document

        search_doc = repo._chunk_to_search_document(chunk)

        assert search_doc["tags"] == []
        assert search_doc["vendor"] == "aws"
