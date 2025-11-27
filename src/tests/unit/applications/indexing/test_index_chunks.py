"""
Unit tests for chunk indexing orchestrator.
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch

from applications.indexing.index_chunks import ChunkIndexingOrchestrator
from data.models import Chunk, Document
from utils.exceptions import ValidationException, EmbeddingException


@pytest.fixture
def mock_session():
    """Mock async database session."""
    session = AsyncMock()
    session.commit = AsyncMock()
    session.flush = AsyncMock()
    return session


@pytest.fixture
def mock_chunk_repo():
    """Mock chunk repository."""
    with patch("applications.indexing.index_chunks.ChunkRepository") as mock_repo_class:
        mock_repo = AsyncMock()
        mock_repo_class.return_value = mock_repo
        yield mock_repo


@pytest.fixture
def mock_search_repo():
    """Mock search repository."""
    with patch(
        "applications.indexing.index_chunks.SearchRepository"
    ) as mock_repo_class:
        mock_repo = AsyncMock()
        mock_repo_class.return_value = mock_repo
        yield mock_repo


@pytest.fixture
def mock_openai_client():
    """Mock Azure OpenAI client."""
    with patch(
        "applications.indexing.index_chunks.get_azure_openai_client"
    ) as mock_get_client:
        mock_client = Mock()
        mock_client.generate_embeddings = Mock()
        mock_get_client.return_value = mock_client
        yield mock_client


@pytest.fixture
def sample_document():
    """Create a sample document."""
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
    )
    return doc


@pytest.fixture
def sample_chunk_with_embedding(sample_document):
    """Create a chunk with embedding."""
    chunk = Chunk(
        id=1,
        document_id=sample_document.id,
        content="Test chunk content",
        chunk_index=0,
        chunking_strategy="semantic",
        token_count=100,
        embedding=[0.1] * 1536,
        embedding_model="text-embedding-ada-002",
    )
    chunk.document = sample_document
    return chunk


@pytest.fixture
def sample_chunk_without_embedding(sample_document):
    """Create a chunk without embedding."""
    chunk = Chunk(
        id=2,
        document_id=sample_document.id,
        content="Test chunk content 2",
        chunk_index=1,
        chunking_strategy="semantic",
        token_count=100,
        embedding=None,
    )
    chunk.document = sample_document
    return chunk


class TestChunkIndexingOrchestratorInit:
    """Tests for ChunkIndexingOrchestrator initialization."""

    def test_init(
        self,
        mock_session,
        mock_chunk_repo,
        mock_search_repo,
        mock_openai_client,
    ):
        """Test orchestrator initialization."""
        orchestrator = ChunkIndexingOrchestrator(mock_session)

        assert orchestrator.db_session == mock_session
        assert orchestrator.chunk_repo is not None
        assert orchestrator.search_repo is not None
        assert orchestrator.openai_client is not None


class TestIndexChunksByIds:
    """Tests for index_chunks_by_ids method."""

    @pytest.mark.asyncio
    async def test_index_chunks_with_embeddings(
        self,
        mock_session,
        mock_chunk_repo,
        mock_search_repo,
        mock_openai_client,
        sample_chunk_with_embedding,
    ):
        """Test indexing chunks that already have embeddings."""
        orchestrator = ChunkIndexingOrchestrator(mock_session)

        # Mock chunk repository
        mock_chunk_repo.get_by_id.return_value = sample_chunk_with_embedding

        # Mock search repository
        mock_search_repo.index_chunks.return_value = {
            "uploaded": 1,
            "failed": 0,
            "total": 1,
        }

        result = await orchestrator.index_chunks_by_ids(
            chunk_ids=[1], generate_embeddings=False
        )

        assert result["total"] == 1
        assert result["embeddings_generated"] == 0
        assert result["uploaded"] == 1
        assert result["failed"] == 0
        assert result["duration_seconds"] >= 0

    @pytest.mark.asyncio
    async def test_index_chunks_generate_embeddings(
        self,
        mock_session,
        mock_chunk_repo,
        mock_search_repo,
        mock_openai_client,
        sample_chunk_without_embedding,
    ):
        """Test indexing chunks with embedding generation."""
        orchestrator = ChunkIndexingOrchestrator(mock_session)

        # Mock chunk repository
        mock_chunk_repo.get_by_id.return_value = sample_chunk_without_embedding

        # Mock embedding generation
        mock_openai_client.generate_embeddings.return_value = [[0.1] * 1536]

        # Mock update_embeddings to set the embedding on the chunk
        async def mock_update_embeddings(chunk_id, embedding, model):
            sample_chunk_without_embedding.embedding = embedding

        mock_chunk_repo.update_embeddings = AsyncMock(
            side_effect=mock_update_embeddings
        )

        # Mock search repository
        mock_search_repo.index_chunks.return_value = {
            "uploaded": 1,
            "failed": 0,
            "total": 1,
        }

        result = await orchestrator.index_chunks_by_ids(
            chunk_ids=[2], generate_embeddings=True
        )

        assert result["total"] == 1
        assert result["embeddings_generated"] == 1
        assert result["uploaded"] == 1

        # Verify embedding was generated
        mock_openai_client.generate_embeddings.assert_called_once()

    @pytest.mark.asyncio
    async def test_index_chunks_missing_embeddings_no_generate(
        self,
        mock_session,
        mock_chunk_repo,
        mock_search_repo,
        mock_openai_client,
        sample_chunk_without_embedding,
    ):
        """Test indexing fails when embeddings missing and generation disabled."""
        orchestrator = ChunkIndexingOrchestrator(mock_session)

        # Mock chunk repository
        mock_chunk_repo.get_by_id.return_value = sample_chunk_without_embedding

        with pytest.raises(ValidationException) as exc_info:
            await orchestrator.index_chunks_by_ids(
                chunk_ids=[2], generate_embeddings=False
            )

        assert "missing embeddings" in str(exc_info.value).lower()

    @pytest.mark.asyncio
    async def test_index_chunks_not_found(
        self,
        mock_session,
        mock_chunk_repo,
        mock_search_repo,
        mock_openai_client,
    ):
        """Test indexing fails when chunks not found."""
        orchestrator = ChunkIndexingOrchestrator(mock_session)

        # Mock chunk repository returning None
        mock_chunk_repo.get_by_id.return_value = None

        with pytest.raises(ValidationException) as exc_info:
            await orchestrator.index_chunks_by_ids(chunk_ids=[999])

        assert "No chunks found" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_index_chunks_batch_processing(
        self,
        mock_session,
        mock_chunk_repo,
        mock_search_repo,
        mock_openai_client,
        sample_chunk_without_embedding,
        sample_document,
    ):
        """Test embedding generation with batching."""
        orchestrator = ChunkIndexingOrchestrator(mock_session)

        # Create multiple chunks
        chunks = []
        for i in range(5):
            chunk = Chunk(
                id=i,
                document_id=sample_document.id,
                content=f"Chunk {i}",
                chunk_index=i,
                chunking_strategy="semantic",
                token_count=100,
                embedding=None,
            )
            chunks.append(chunk)

        # Mock chunk repository to return chunks sequentially
        mock_chunk_repo.get_by_id.side_effect = chunks

        # Mock embedding generation
        mock_openai_client.generate_embeddings.return_value = [
            [0.1] * 1536 for _ in range(5)
        ]

        # Mock update_embeddings to set the embedding on each chunk
        async def mock_update_embeddings(chunk_id, embedding, model):
            chunks[chunk_id].embedding = embedding

        mock_chunk_repo.update_embeddings = AsyncMock(
            side_effect=mock_update_embeddings
        )

        # Mock search repository
        mock_search_repo.index_chunks.return_value = {
            "uploaded": 5,
            "failed": 0,
            "total": 5,
        }

        result = await orchestrator.index_chunks_by_ids(
            chunk_ids=[0, 1, 2, 3, 4],
            generate_embeddings=True,
            batch_size=3,  # Should process in 2 batches (3 + 2)
        )

        assert result["total"] == 5
        assert result["embeddings_generated"] == 5
        assert result["uploaded"] == 5


class TestIndexDocument:
    """Tests for index_document method."""

    @pytest.mark.asyncio
    async def test_index_document_success(
        self,
        mock_session,
        mock_chunk_repo,
        mock_search_repo,
        mock_openai_client,
        sample_chunk_with_embedding,
    ):
        """Test indexing all chunks for a document."""
        orchestrator = ChunkIndexingOrchestrator(mock_session)

        # Mock chunk repository
        mock_chunk_repo.get_by_document_id.return_value = [sample_chunk_with_embedding]
        mock_chunk_repo.get_by_id.return_value = sample_chunk_with_embedding

        # Mock search repository
        mock_search_repo.index_chunks.return_value = {
            "uploaded": 1,
            "failed": 0,
            "total": 1,
        }

        result = await orchestrator.index_document(
            document_id=1, generate_embeddings=False
        )

        assert result["total"] == 1
        assert result["uploaded"] == 1

    @pytest.mark.asyncio
    async def test_index_document_no_chunks(
        self,
        mock_session,
        mock_chunk_repo,
        mock_search_repo,
        mock_openai_client,
    ):
        """Test indexing document with no chunks fails."""
        orchestrator = ChunkIndexingOrchestrator(mock_session)

        # Mock chunk repository returning empty list
        mock_chunk_repo.get_by_document_id.return_value = []

        with pytest.raises(ValidationException) as exc_info:
            await orchestrator.index_document(document_id=999)

        assert "No chunks found" in str(exc_info.value)


class TestReindexAll:
    """Tests for reindex_all method."""

    @pytest.mark.asyncio
    async def test_reindex_all_no_regenerate(
        self,
        mock_session,
        mock_chunk_repo,
        mock_search_repo,
        mock_openai_client,
    ):
        """Test full reindex without regenerating embeddings."""
        orchestrator = ChunkIndexingOrchestrator(mock_session)

        # Mock search repository
        mock_search_repo.reindex_all.return_value = {
            "total": 10,
            "uploaded": 10,
            "failed": 0,
            "batches": 1,
            "skipped": 0,
        }

        result = await orchestrator.reindex_all(regenerate_embeddings=False)

        assert result["total"] == 10
        assert result["embeddings_regenerated"] == 0
        assert result["uploaded"] == 10

    @pytest.mark.asyncio
    async def test_reindex_all_with_regenerate(
        self,
        mock_session,
        mock_chunk_repo,
        mock_search_repo,
        mock_openai_client,
        sample_chunk_with_embedding,
    ):
        """Test full reindex with embedding regeneration."""
        orchestrator = ChunkIndexingOrchestrator(mock_session)

        # Mock database query for regeneration
        mock_result = Mock()
        mock_result.scalars.return_value.all.return_value = [
            sample_chunk_with_embedding
        ]
        mock_session.execute.return_value = mock_result

        # Mock embedding generation
        mock_openai_client.generate_embeddings.return_value = [[0.1] * 1536]
        mock_chunk_repo.update_embeddings = AsyncMock()

        # Mock search repository
        mock_search_repo.reindex_all.return_value = {
            "total": 1,
            "uploaded": 1,
            "failed": 0,
            "batches": 1,
            "skipped": 0,
        }

        result = await orchestrator.reindex_all(regenerate_embeddings=True, limit=10)

        assert result["total"] == 1
        assert result["embeddings_regenerated"] == 1
        assert result["uploaded"] == 1


class TestDeleteDocumentFromIndex:
    """Tests for delete_document_from_index method."""

    @pytest.mark.asyncio
    async def test_delete_document_from_index(
        self,
        mock_session,
        mock_chunk_repo,
        mock_search_repo,
        mock_openai_client,
    ):
        """Test deleting document from search index."""
        orchestrator = ChunkIndexingOrchestrator(mock_session)

        # Mock search repository
        mock_search_repo.delete_document_chunks.return_value = {
            "deleted": 5,
            "document_id": 1,
        }

        result = await orchestrator.delete_document_from_index(document_id=1)

        assert result["deleted"] == 5
        assert result["document_id"] == 1


class TestGenerateEmbeddingsBatch:
    """Tests for _generate_embeddings_batch internal method."""

    @pytest.mark.asyncio
    async def test_generate_embeddings_batch_empty(
        self,
        mock_session,
        mock_chunk_repo,
        mock_search_repo,
        mock_openai_client,
    ):
        """Test batch embedding generation with empty list."""
        orchestrator = ChunkIndexingOrchestrator(mock_session)

        count = await orchestrator._generate_embeddings_batch([])

        assert count == 0

    @pytest.mark.asyncio
    async def test_generate_embeddings_batch_success(
        self,
        mock_session,
        mock_chunk_repo,
        mock_search_repo,
        mock_openai_client,
        sample_chunk_without_embedding,
    ):
        """Test successful batch embedding generation."""
        orchestrator = ChunkIndexingOrchestrator(mock_session)

        # Mock embedding generation
        mock_openai_client.generate_embeddings.return_value = [[0.1] * 1536]
        mock_chunk_repo.update_embeddings = AsyncMock()

        count = await orchestrator._generate_embeddings_batch(
            [sample_chunk_without_embedding]
        )

        assert count == 1
        mock_openai_client.generate_embeddings.assert_called_once()
        mock_chunk_repo.update_embeddings.assert_called_once()

    @pytest.mark.asyncio
    async def test_generate_embeddings_batch_api_failure(
        self,
        mock_session,
        mock_chunk_repo,
        mock_search_repo,
        mock_openai_client,
        sample_chunk_without_embedding,
    ):
        """Test embedding generation failure raises EmbeddingException."""
        orchestrator = ChunkIndexingOrchestrator(mock_session)

        # Mock API failure
        mock_openai_client.generate_embeddings.side_effect = Exception("API Error")

        with pytest.raises(EmbeddingException):
            await orchestrator._generate_embeddings_batch(
                [sample_chunk_without_embedding]
            )
