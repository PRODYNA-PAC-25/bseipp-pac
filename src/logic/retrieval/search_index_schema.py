"""
Azure AI Search index schema for document chunks.

Defines the fields, vector search configuration, and HNSW parameters
for indexing and searching document chunks with embeddings.
"""

from azure.search.documents.indexes.models import (
    SearchIndex,
    SearchField,
    SearchFieldDataType,
    SimpleField,
    SearchableField,
    VectorSearch,
    VectorSearchProfile,
    HnswAlgorithmConfiguration,
    HnswParameters,
    VectorSearchAlgorithmMetric,
)


def get_chunk_index_schema(index_name: str) -> SearchIndex:
    """
    Define the Azure AI Search index schema for chunks.

    Args:
        index_name: Name of the search index

    Returns:
        SearchIndex: Configured index schema with vector search support

    Field Types:
    - SimpleField: Retrievable but not searchable (IDs, numbers, filters)
    - SearchableField: Full-text searchable (content, titles)
    - SearchField with vector config: Vector similarity search

    Index Design:
    - Hybrid search: BM25 (keyword) + vector (semantic)
    - Metadata filtering: vendor, tags, dates, version
    - 1536-dim vectors: text-embedding-ada-002
    - HNSW algorithm: Fast approximate nearest neighbor
    """
    return SearchIndex(
        name=index_name,
        fields=[
            # === Identifiers ===
            SimpleField(
                name="chunk_id",
                type=SearchFieldDataType.String,
                key=True,
                filterable=False,
            ),
            SimpleField(
                name="document_id",
                type=SearchFieldDataType.Int32,
                filterable=True,
                sortable=True,
            ),
            SimpleField(
                name="chunk_index",
                type=SearchFieldDataType.Int32,
                filterable=False,
                sortable=True,
            ),
            # === Content (searchable for BM25) ===
            SearchableField(
                name="content",
                type=SearchFieldDataType.String,
                analyzer_name="en.microsoft",  # English analyzer for better tokenization
            ),
            SearchableField(
                name="title",
                type=SearchFieldDataType.String,
                analyzer_name="en.microsoft",
            ),
            # === Vector Embedding (for semantic search) ===
            SearchField(
                name="content_vector",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                vector_search_dimensions=1536,  # text-embedding-ada-002
                vector_search_profile_name="chunk-vector-profile",
            ),
            # === Metadata for Filtering ===
            SimpleField(
                name="source",
                type=SearchFieldDataType.String,
                filterable=True,
                facetable=True,
            ),
            SimpleField(
                name="vendor",
                type=SearchFieldDataType.String,
                filterable=True,
                facetable=True,
            ),
            SimpleField(
                name="content_type",
                type=SearchFieldDataType.String,
                filterable=True,
            ),
            SimpleField(
                name="chunking_strategy",
                type=SearchFieldDataType.String,
                filterable=True,
            ),
            # === Versioning & Tracking ===
            SimpleField(
                name="document_version",
                type=SearchFieldDataType.Int32,
                filterable=True,
                sortable=True,
            ),
            SimpleField(
                name="git_sha",
                type=SearchFieldDataType.String,
                filterable=True,
            ),
            SimpleField(
                name="last_scraped_at",
                type=SearchFieldDataType.DateTimeOffset,
                filterable=True,
                sortable=True,
            ),
            # === Context Fields (lower weight in search) ===
            SearchableField(
                name="preceding_context",
                type=SearchFieldDataType.String,
                analyzer_name="en.microsoft",
            ),
            SearchableField(
                name="following_context",
                type=SearchFieldDataType.String,
                analyzer_name="en.microsoft",
            ),
            # === Tags (array for multi-value filtering) ===
            # Note: Must use SearchField (not SearchableField) for Collection types
            # SearchableField incorrectly converts Collection(String) to plain String
            SearchField(
                name="tags",
                type=SearchFieldDataType.Collection(SearchFieldDataType.String),
                searchable=True,
                filterable=True,
                facetable=True,
            ),
            # === Timestamps ===
            SimpleField(
                name="indexed_at",
                type=SearchFieldDataType.DateTimeOffset,
                filterable=True,
                sortable=True,
            ),
        ],
        vector_search=VectorSearch(
            profiles=[
                VectorSearchProfile(
                    name="chunk-vector-profile",
                    algorithm_configuration_name="chunk-hnsw-config",
                )
            ],
            algorithms=[
                HnswAlgorithmConfiguration(
                    name="chunk-hnsw-config",
                    parameters=HnswParameters(
                        metric=VectorSearchAlgorithmMetric.COSINE,
                        # m: Max connections per layer (trade-off: recall vs index size)
                        # Higher = better recall, larger index
                        m=4,
                        # ef_construction: Candidate pool size during index build
                        # Higher = better quality index, slower build
                        ef_construction=400,
                        # ef_search: Candidate pool size during search
                        # Higher = better recall, slower search
                        ef_search=500,
                    ),
                )
            ],
        ),
    )
