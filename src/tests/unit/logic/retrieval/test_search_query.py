"""
Unit tests for search query interface.
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch

from logic.retrieval.search_query import SearchFilters, SearchResult, SearchQuery


class TestSearchFilters:
    """Tests for SearchFilters dataclass."""

    def test_filters_to_odata_empty(self):
        """Test empty filters returns None."""
        filters = SearchFilters()
        assert filters.to_odata() is None

    def test_filters_to_odata_vendor(self):
        """Test vendor filter."""
        filters = SearchFilters(vendor="azure")
        assert filters.to_odata() == "vendor eq 'azure'"

    def test_filters_to_odata_source(self):
        """Test source filter."""
        filters = SearchFilters(source="azure-docs")
        assert filters.to_odata() == "source eq 'azure-docs'"

    def test_filters_to_odata_tags_single(self):
        """Test tags filter with single tag."""
        filters = SearchFilters(tags=["compute"])
        assert filters.to_odata() == "search.in(tags, 'compute', ',')"

    def test_filters_to_odata_tags_multiple(self):
        """Test tags filter with multiple tags."""
        filters = SearchFilters(tags=["compute", "networking"])
        assert filters.to_odata() == "search.in(tags, 'compute,networking', ',')"

    def test_filters_to_odata_content_type(self):
        """Test content_type filter."""
        filters = SearchFilters(content_type="markdown")
        assert filters.to_odata() == "content_type eq 'markdown'"

    def test_filters_to_odata_min_version(self):
        """Test min_version filter."""
        filters = SearchFilters(min_version=2)
        assert filters.to_odata() == "document_version ge 2"

    def test_filters_to_odata_git_sha(self):
        """Test git_sha filter."""
        filters = SearchFilters(git_sha="abc123")
        assert filters.to_odata() == "git_sha eq 'abc123'"

    def test_filters_to_odata_combined(self):
        """Test multiple filters combined with AND."""
        filters = SearchFilters(
            vendor="azure", tags=["compute"], content_type="markdown"
        )

        odata = filters.to_odata()

        # Check all filters are present and combined with 'and'
        assert "vendor eq 'azure'" in odata
        assert "search.in(tags, 'compute', ',')" in odata
        assert "content_type eq 'markdown'" in odata
        assert " and " in odata


class TestSearchResult:
    """Tests for SearchResult dataclass."""

    @pytest.fixture
    def sample_search_result_dict(self):
        """Sample raw search result from Azure Search."""
        return {
            "chunk_id": "doc1_chunk0",
            "document_id": 1,
            "chunk_index": 0,
            "content": "This is test content",
            "title": "Test Document",
            "score": 0.95,
            "source": "azure-docs",
            "vendor": "azure",
            "tags": ["compute", "vm"],
            "document_version": 1,
            "git_sha": "abc123",
            "content_type": "markdown",
            "chunking_strategy": "semantic",
            "preceding_context": "Some context before",
            "following_context": "Some context after",
            "last_scraped_at": "2024-01-01T00:00:00Z",
            "indexed_at": "2024-01-01T01:00:00Z",
        }

    def test_from_search_result(self, sample_search_result_dict):
        """Test creating SearchResult from dict."""
        result = SearchResult.from_search_result(sample_search_result_dict)

        assert result.chunk_id == "doc1_chunk0"
        assert result.document_id == 1
        assert result.chunk_index == 0
        assert result.content == "This is test content"
        assert result.title == "Test Document"
        assert result.score == 0.95
        assert result.source == "azure-docs"
        assert result.vendor == "azure"
        assert result.tags == ["compute", "vm"]
        assert result.document_version == 1
        assert result.git_sha == "abc123"
        assert result.content_type == "markdown"
        assert result.chunking_strategy == "semantic"

    def test_get_full_context_all_fields(self, sample_search_result_dict):
        """Test getting full context with all fields present."""
        result = SearchResult.from_search_result(sample_search_result_dict)

        full_context = result.get_full_context()

        assert "Some context before" in full_context
        assert "This is test content" in full_context
        assert "Some context after" in full_context

    def test_get_full_context_no_preceding(self, sample_search_result_dict):
        """Test getting full context without preceding context."""
        sample_search_result_dict["preceding_context"] = None

        result = SearchResult.from_search_result(sample_search_result_dict)
        full_context = result.get_full_context()

        assert "This is test content" in full_context
        assert "Some context after" in full_context
        assert len(full_context.split()) == 7  # content + following

    def test_get_full_context_no_context(self, sample_search_result_dict):
        """Test getting full context with no surrounding context."""
        sample_search_result_dict["preceding_context"] = None
        sample_search_result_dict["following_context"] = None

        result = SearchResult.from_search_result(sample_search_result_dict)
        full_context = result.get_full_context()

        assert full_context == "This is test content"


class TestSearchQuery:
    """Tests for SearchQuery class."""

    @pytest.fixture
    def mock_search_client(self):
        """Mock Azure Search client."""
        with patch("logic.retrieval.search_query.get_search_client") as mock_get_client:
            mock_client = Mock()
            mock_client.hybrid_search = AsyncMock()
            mock_get_client.return_value = mock_client
            yield mock_client

    @pytest.fixture
    def mock_openai_client(self):
        """Mock Azure OpenAI client."""
        with patch(
            "logic.retrieval.search_query.get_azure_openai_client"
        ) as mock_get_client:
            mock_client = Mock()
            mock_client.generate_embedding = Mock()
            mock_get_client.return_value = mock_client
            yield mock_client

    @pytest.fixture
    def sample_search_results(self):
        """Sample search results from Azure Search."""
        return [
            {
                "chunk_id": "doc1_chunk0",
                "document_id": 1,
                "chunk_index": 0,
                "content": "Test content 1",
                "title": "Test Doc 1",
                "score": 0.95,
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
                "indexed_at": "2024-01-01T01:00:00Z",
            },
            {
                "chunk_id": "doc2_chunk0",
                "document_id": 2,
                "chunk_index": 0,
                "content": "Test content 2",
                "title": "Test Doc 2",
                "score": 0.85,
                "source": "azure",
                "vendor": "azure",
                "tags": ["networking"],
                "document_version": 1,
                "git_sha": "def456",
                "content_type": "markdown",
                "chunking_strategy": "semantic",
                "preceding_context": None,
                "following_context": None,
                "last_scraped_at": "2024-01-01T00:00:00Z",
                "indexed_at": "2024-01-01T01:00:00Z",
            },
        ]

    @pytest.mark.asyncio
    async def test_search_with_vector(
        self, mock_search_client, mock_openai_client, sample_search_results
    ):
        """Test hybrid search with vector embedding."""
        query_interface = SearchQuery()

        # Mock embedding generation
        mock_openai_client.generate_embedding.return_value = [0.1] * 1536

        # Mock search results
        mock_search_client.hybrid_search.return_value = sample_search_results

        results = await query_interface.search(
            query="test query", use_vector=True, top_k=10
        )

        assert len(results) == 2
        assert isinstance(results[0], SearchResult)
        assert results[0].chunk_id == "doc1_chunk0"
        assert results[1].chunk_id == "doc2_chunk0"

        # Verify embedding was generated
        mock_openai_client.generate_embedding.assert_called_once()

    @pytest.mark.asyncio
    async def test_search_without_vector(
        self, mock_search_client, mock_openai_client, sample_search_results
    ):
        """Test search without vector (text-only)."""
        query_interface = SearchQuery()

        # Mock search results
        mock_search_client.hybrid_search.return_value = sample_search_results

        results = await query_interface.search(
            query="test query", use_vector=False, top_k=10
        )

        assert len(results) == 2

        # Verify no embedding was generated
        mock_openai_client.generate_embedding.assert_not_called()

        # Verify search was called with None vector
        call_kwargs = mock_search_client.hybrid_search.call_args[1]
        assert call_kwargs["vector"] is None

    @pytest.mark.asyncio
    async def test_search_with_filters(
        self, mock_search_client, mock_openai_client, sample_search_results
    ):
        """Test search with filters."""
        query_interface = SearchQuery()

        # Mock search results
        mock_search_client.hybrid_search.return_value = sample_search_results

        filters = SearchFilters(vendor="azure", tags=["compute"])
        results = await query_interface.search(
            query="test query", filters=filters, use_vector=False
        )

        assert len(results) == 2

        # Verify filter was passed
        call_kwargs = mock_search_client.hybrid_search.call_args[1]
        assert "vendor eq 'azure'" in call_kwargs["filters"]

    @pytest.mark.asyncio
    async def test_keyword_search(
        self, mock_search_client, mock_openai_client, sample_search_results
    ):
        """Test keyword-only search."""
        query_interface = SearchQuery()

        # Mock search results
        mock_search_client.hybrid_search.return_value = sample_search_results

        results = await query_interface.keyword_search(query="test query", top_k=10)

        assert len(results) == 2

        # Verify no vector was used
        call_kwargs = mock_search_client.hybrid_search.call_args[1]
        assert call_kwargs["vector"] is None

    @pytest.mark.asyncio
    async def test_vector_search(
        self, mock_search_client, mock_openai_client, sample_search_results
    ):
        """Test vector-only search."""
        query_interface = SearchQuery()

        # Mock embedding generation
        mock_openai_client.generate_embedding.return_value = [0.1] * 1536

        # Mock search results
        mock_search_client.hybrid_search.return_value = sample_search_results

        results = await query_interface.vector_search(query="test query", top_k=10)

        assert len(results) == 2

        # Verify query text was empty (vector-only)
        call_args = mock_search_client.hybrid_search.call_args[1]
        assert call_args["query"] == ""
        assert call_args["vector"] is not None

    @pytest.mark.asyncio
    async def test_search_by_vendor(
        self, mock_search_client, mock_openai_client, sample_search_results
    ):
        """Test convenience method for searching by vendor."""
        query_interface = SearchQuery()

        # Mock
        mock_openai_client.generate_embedding.return_value = [0.1] * 1536
        mock_search_client.hybrid_search.return_value = sample_search_results

        results = await query_interface.search_by_vendor(
            query="test query", vendor="azure", top_k=10
        )

        assert len(results) == 2

        # Verify vendor filter was applied
        call_kwargs = mock_search_client.hybrid_search.call_args[1]
        assert "vendor eq 'azure'" in call_kwargs["filters"]

    @pytest.mark.asyncio
    async def test_search_by_tags(
        self, mock_search_client, mock_openai_client, sample_search_results
    ):
        """Test convenience method for searching by tags."""
        query_interface = SearchQuery()

        # Mock
        mock_openai_client.generate_embedding.return_value = [0.1] * 1536
        mock_search_client.hybrid_search.return_value = sample_search_results

        results = await query_interface.search_by_tags(
            query="test query", tags=["compute", "vm"], top_k=10
        )

        assert len(results) == 2

        # Verify tags filter was applied
        call_kwargs = mock_search_client.hybrid_search.call_args[1]
        assert "search.in(tags," in call_kwargs["filters"]

    @pytest.mark.asyncio
    async def test_get_similar_chunks(
        self, mock_search_client, mock_openai_client, sample_search_results
    ):
        """Test finding similar chunks."""
        query_interface = SearchQuery()

        # Mock embedding generation
        mock_openai_client.generate_embedding.return_value = [0.1] * 1536

        # Mock search results
        mock_search_client.hybrid_search.return_value = sample_search_results

        results = await query_interface.get_similar_chunks(
            chunk_content="This is a test chunk", top_k=5
        )

        assert len(results) == 2

        # Verify vector search was used (empty query)
        call_kwargs = mock_search_client.hybrid_search.call_args[1]
        assert call_kwargs["query"] == ""
        assert call_kwargs["vector"] is not None
        assert call_kwargs["top_k"] == 5

    @pytest.mark.asyncio
    async def test_search_no_results(self, mock_search_client, mock_openai_client):
        """Test search with no results."""
        query_interface = SearchQuery()

        # Mock empty results
        mock_search_client.hybrid_search.return_value = []

        results = await query_interface.search(
            query="nonexistent query", use_vector=False
        )

        assert len(results) == 0
