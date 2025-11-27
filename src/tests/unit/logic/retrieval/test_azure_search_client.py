"""
Unit tests for Azure AI Search client.
"""

import pytest
from unittest.mock import Mock, patch

from logic.retrieval.azure_search_client import AzureSearchClient
from utils.exceptions import ValidationException


@pytest.fixture
def mock_settings():
    """Mock settings for Azure Search configuration."""
    with patch("logic.retrieval.azure_search_client.settings") as mock:
        mock.get.side_effect = lambda key, default=None: {
            "azure_search.endpoint": "https://test-search.search.windows.net",
            "azure_search.index_name": "test-index",
            "azure_search.api_version": "2024-07-01",
            "AZURE_SEARCH_KEY": "test-key-12345",
        }.get(key, default)
        yield mock


@pytest.fixture
def mock_search_clients():
    """Mock Azure Search SDK clients."""
    with (
        patch(
            "logic.retrieval.azure_search_client.SearchIndexClient"
        ) as mock_index_client,
        patch("logic.retrieval.azure_search_client.SearchClient") as mock_search_client,
    ):
        yield {
            "index_client": mock_index_client,
            "search_client": mock_search_client,
        }


class TestAzureSearchClientInit:
    """Tests for AzureSearchClient initialization."""

    def test_init_with_valid_config(self, mock_settings, mock_search_clients):
        """Test successful initialization with valid configuration."""
        client = AzureSearchClient()

        assert client.endpoint == "https://test-search.search.windows.net"
        assert client.index_name == "test-index"
        assert client.api_version == "2024-07-01"
        assert client.api_key == "test-key-12345"

    def test_init_missing_endpoint(self, mock_settings, mock_search_clients):
        """Test initialization fails when endpoint is missing."""
        mock_settings.get.side_effect = lambda key, default=None: {
            "azure_search.endpoint": None,
            "azure_search.index_name": "test-index",
            "AZURE_SEARCH_KEY": "test-key",
        }.get(key, default)

        with pytest.raises(ValidationException) as exc_info:
            AzureSearchClient()

        assert "not configured" in str(exc_info.value)

    def test_init_missing_index_name(self, mock_settings, mock_search_clients):
        """Test initialization fails when index_name is missing."""
        mock_settings.get.side_effect = lambda key, default=None: {
            "azure_search.endpoint": "https://test.search.windows.net",
            "azure_search.index_name": None,
            "AZURE_SEARCH_KEY": "test-key",
        }.get(key, default)

        with pytest.raises(ValidationException):
            AzureSearchClient()

    def test_init_missing_api_key(self, mock_settings, mock_search_clients):
        """Test initialization fails when API key is missing."""
        mock_settings.get.side_effect = lambda key, default=None: {
            "azure_search.endpoint": "https://test.search.windows.net",
            "azure_search.index_name": "test-index",
            "AZURE_SEARCH_KEY": None,
        }.get(key, default)

        with pytest.raises(ValidationException):
            AzureSearchClient()


class TestAzureSearchClientMethods:
    """Tests for AzureSearchClient methods."""

    @pytest.fixture
    def client(self, mock_settings, mock_search_clients):
        """Create a test client instance."""
        return AzureSearchClient()

    @pytest.mark.asyncio
    async def test_create_or_update_index_success(
        self, client, mock_search_clients, mock_settings
    ):
        """Test successful index creation."""
        # Mock the index client response
        mock_index = Mock()
        mock_index.name = "test-index"
        mock_index.fields = [Mock(), Mock(), Mock()]  # 3 fields

        mock_search_clients[
            "index_client"
        ].return_value.create_or_update_index.return_value = mock_index

        result = await client.create_or_update_index()

        assert result["index_name"] == "test-index"
        assert result["created"] is True
        assert result["field_count"] == 3
        assert result["vector_dimensions"] == 1536

    @pytest.mark.asyncio
    async def test_upsert_chunks_empty_list(self, client):
        """Test upserting empty chunk list returns zero stats."""
        result = await client.upsert_chunks([])

        assert result["uploaded"] == 0
        assert result["failed"] == 0
        assert result["total"] == 0

    @pytest.mark.asyncio
    async def test_upsert_chunks_success(self, client, mock_search_clients):
        """Test successful chunk upload."""
        chunks = [
            {"chunk_id": "doc1_chunk0", "content": "test 1"},
            {"chunk_id": "doc1_chunk1", "content": "test 2"},
        ]

        # Mock successful upload responses
        mock_result1 = Mock(succeeded=True)
        mock_result2 = Mock(succeeded=True)

        mock_search_clients[
            "search_client"
        ].return_value.upload_documents.return_value = [mock_result1, mock_result2]

        result = await client.upsert_chunks(chunks)

        assert result["uploaded"] == 2
        assert result["failed"] == 0
        assert result["total"] == 2

    @pytest.mark.asyncio
    async def test_upsert_chunks_partial_failure(self, client, mock_search_clients):
        """Test chunk upload with some failures."""
        chunks = [
            {"chunk_id": "doc1_chunk0", "content": "test 1"},
            {"chunk_id": "doc1_chunk1", "content": "test 2"},
            {"chunk_id": "doc1_chunk2", "content": "test 3"},
        ]

        # Mock mixed success/failure responses
        mock_result1 = Mock(succeeded=True)
        mock_result2 = Mock(succeeded=False, key="doc1_chunk1", error_message="Error")
        mock_result3 = Mock(succeeded=True)

        mock_search_clients[
            "search_client"
        ].return_value.upload_documents.return_value = [
            mock_result1,
            mock_result2,
            mock_result3,
        ]

        result = await client.upsert_chunks(chunks)

        assert result["uploaded"] == 2
        assert result["failed"] == 1
        assert result["total"] == 3

    @pytest.mark.asyncio
    async def test_hybrid_search_with_vector(self, client, mock_search_clients):
        """Test hybrid search with both query text and vector."""
        # Mock search results
        mock_result = {
            "chunk_id": "doc1_chunk0",
            "document_id": 1,
            "chunk_index": 0,
            "content": "test content",
            "title": "Test Doc",
            "@search.score": 0.95,
            "source": "azure",
            "vendor": "azure",
            "tags": ["compute"],
            "document_version": 1,
            "git_sha": "abc123",
            "content_type": "markdown",
            "chunking_strategy": "semantic",
            "preceding_context": None,
            "following_context": None,
            "last_scraped_at": "2024-01-01T00:00:00Z",
            "indexed_at": "2024-01-01T00:00:00Z",
        }

        mock_search_results = [mock_result]
        mock_search_clients[
            "search_client"
        ].return_value.search.return_value = mock_search_results

        query_vector = [0.1] * 1536
        results = await client.hybrid_search(
            query="test query", vector=query_vector, top_k=10
        )

        assert len(results) == 1
        assert results[0]["chunk_id"] == "doc1_chunk0"
        assert results[0]["score"] == 0.95

    @pytest.mark.asyncio
    async def test_hybrid_search_text_only(self, client, mock_search_clients):
        """Test search with text query only (no vector)."""
        mock_search_clients["search_client"].return_value.search.return_value = []

        results = await client.hybrid_search(query="test query", vector=None, top_k=10)

        assert len(results) == 0

        # Verify search was called with correct parameters
        search_call = mock_search_clients["search_client"].return_value.search
        assert search_call.called

    @pytest.mark.asyncio
    async def test_hybrid_search_with_filters(self, client, mock_search_clients):
        """Test search with OData filters."""
        mock_search_clients["search_client"].return_value.search.return_value = []

        results = await client.hybrid_search(
            query="test query",
            vector=None,
            filters="vendor eq 'azure'",
            top_k=10,
        )

        assert results == []

        # Verify filter was passed to search
        search_call = mock_search_clients["search_client"].return_value.search
        call_kwargs = search_call.call_args[1]
        assert call_kwargs["filter"] == "vendor eq 'azure'"

    @pytest.mark.asyncio
    async def test_delete_by_document_id_success(self, client, mock_search_clients):
        """Test deleting chunks by document ID."""
        # Mock search results for finding chunks
        mock_search_results = [
            {"chunk_id": "doc1_chunk0"},
            {"chunk_id": "doc1_chunk1"},
        ]
        mock_search_clients[
            "search_client"
        ].return_value.search.return_value = mock_search_results

        # Mock delete results
        mock_delete_result1 = Mock(succeeded=True)
        mock_delete_result2 = Mock(succeeded=True)
        mock_search_clients[
            "search_client"
        ].return_value.delete_documents.return_value = [
            mock_delete_result1,
            mock_delete_result2,
        ]

        result = await client.delete_by_document_id(document_id=1)

        assert result["deleted"] == 2
        assert result["document_id"] == 1

    @pytest.mark.asyncio
    async def test_delete_by_document_id_no_chunks(self, client, mock_search_clients):
        """Test deleting when no chunks exist for document."""
        mock_search_clients["search_client"].return_value.search.return_value = []

        result = await client.delete_by_document_id(document_id=999)

        assert result["deleted"] == 0
        assert result["document_id"] == 999

    @pytest.mark.asyncio
    async def test_delete_index_success(self, client, mock_search_clients):
        """Test successful index deletion."""
        result = await client.delete_index()

        assert result["index_name"] == "test-index"
        assert result["deleted"] is True

        # Verify delete was called
        mock_search_clients[
            "index_client"
        ].return_value.delete_index.assert_called_once_with("test-index")


class TestGetSearchClient:
    """Tests for get_search_client singleton."""

    def test_get_search_client_singleton(self, mock_settings, mock_search_clients):
        """Test that get_search_client returns the same instance."""
        from logic.retrieval.azure_search_client import (
            get_search_client,
        )

        # Reset global client
        import logic.retrieval.azure_search_client as module

        module._search_client = None

        client1 = get_search_client()
        client2 = get_search_client()

        assert client1 is client2
