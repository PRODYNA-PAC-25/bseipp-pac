"""
Unit tests for Azure AI Search index schema.
"""

from azure.search.documents.indexes.models import SearchIndex

from logic.retrieval.search_index_schema import get_chunk_index_schema


class TestSearchIndexSchema:
    """Tests for search index schema generation."""

    def test_get_chunk_index_schema_returns_search_index(self):
        """Test that schema function returns a SearchIndex object."""
        schema = get_chunk_index_schema("test-index")

        assert isinstance(schema, SearchIndex)
        assert schema.name == "test-index"

    def test_schema_has_required_fields(self):
        """Test that schema includes all required fields."""
        schema = get_chunk_index_schema("test-index")

        field_names = {field.name for field in schema.fields}

        # Identifiers
        assert "chunk_id" in field_names
        assert "document_id" in field_names
        assert "chunk_index" in field_names

        # Content
        assert "content" in field_names
        assert "title" in field_names

        # Vector
        assert "content_vector" in field_names

        # Metadata
        assert "source" in field_names
        assert "vendor" in field_names
        assert "tags" in field_names
        assert "content_type" in field_names
        assert "chunking_strategy" in field_names

        # Versioning
        assert "document_version" in field_names
        assert "git_sha" in field_names
        assert "last_scraped_at" in field_names

        # Context
        assert "preceding_context" in field_names
        assert "following_context" in field_names

        # Timestamps
        assert "indexed_at" in field_names

    def test_chunk_id_is_key_field(self):
        """Test that chunk_id is configured as the key field."""
        schema = get_chunk_index_schema("test-index")

        chunk_id_field = next(f for f in schema.fields if f.name == "chunk_id")

        assert chunk_id_field.key is True

    def test_content_vector_dimensions(self):
        """Test that content_vector has correct dimensions for text-embedding-ada-002."""
        schema = get_chunk_index_schema("test-index")

        vector_field = next(f for f in schema.fields if f.name == "content_vector")

        assert vector_field.vector_search_dimensions == 1536

    def test_vector_search_configuration(self):
        """Test that vector search is properly configured."""
        schema = get_chunk_index_schema("test-index")

        assert schema.vector_search is not None
        assert len(schema.vector_search.profiles) == 1
        assert schema.vector_search.profiles[0].name == "chunk-vector-profile"

        assert len(schema.vector_search.algorithms) == 1
        assert schema.vector_search.algorithms[0].name == "chunk-hnsw-config"

    def test_hnsw_parameters(self):
        """Test HNSW algorithm parameters."""
        schema = get_chunk_index_schema("test-index")

        hnsw_config = schema.vector_search.algorithms[0]
        params = hnsw_config.parameters

        assert params.m == 4
        assert params.ef_construction == 400
        assert params.ef_search == 500

    def test_filterable_fields(self):
        """Test that metadata fields are filterable."""
        schema = get_chunk_index_schema("test-index")

        filterable_field_names = {
            field.name for field in schema.fields if field.filterable
        }

        assert "document_id" in filterable_field_names
        assert "source" in filterable_field_names
        assert "vendor" in filterable_field_names
        assert "content_type" in filterable_field_names
        assert "chunking_strategy" in filterable_field_names
        assert "document_version" in filterable_field_names
        assert "git_sha" in filterable_field_names
        assert "tags" in filterable_field_names

    def test_searchable_fields(self):
        """Test that content fields are searchable."""
        schema = get_chunk_index_schema("test-index")

        searchable_field_names = {
            field.name for field in schema.fields if field.searchable
        }

        assert "content" in searchable_field_names
        assert "title" in searchable_field_names
        assert "content_vector" in searchable_field_names
        assert "preceding_context" in searchable_field_names
        assert "following_context" in searchable_field_names
        assert "tags" in searchable_field_names
