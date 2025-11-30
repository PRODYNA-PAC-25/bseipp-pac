"""
Search query interface for retrieving relevant chunks.

Provides high-level methods for hybrid search with filtering,
query expansion, and result reranking.
"""

from typing import List, Optional

from data.schemas.search import SearchFilters, SearchResult
from logic.retrieval.azure_search_client import get_search_client
from tools.azure_openai import get_azure_openai_client
from utils.logging import Logger

logger = Logger.get_logger(suffix="search_query")


class SearchQuery:
    """
    High-level interface for searching indexed chunks.

    Provides methods for:
    - Hybrid search (BM25 + vector)
    - Filtered search (by vendor, source, tags)
    - Keyword-only search
    - Vector-only search
    """

    def __init__(self):
        """Initialize search query interface with Azure clients."""
        self.search_client = get_search_client()
        self.openai_client = get_azure_openai_client()

    async def search(
        self,
        query: str,
        filters: Optional[SearchFilters] = None,
        top_k: int = 50,
        use_vector: bool = True,
        embedding_model: str = "text-embedding-ada-002",
    ) -> List[SearchResult]:
        """
        Perform hybrid search for relevant chunks.

        This is the primary search method that combines BM25 keyword search
        with vector semantic search for best results.

        Args:
            query: Natural language query
            filters: Optional structured filters
            top_k: Number of results to return (default: 50)
            use_vector: Whether to use vector search (default: True)
            embedding_model: Model for query embedding

        Returns:
            List[SearchResult]: Ranked search results

        Example:
            ```python
            query = SearchQuery()
            results = await query.search(
                "How do I configure Azure Virtual Network?",
                filters=SearchFilters(vendor="azure", tags=["networking"]),
                top_k=10
            )
            for result in results:
                print(f"{result.title}: {result.score}")
            ```
        """
        try:
            logger.info(f"Searching for: '{query[:100]}...' (top_k={top_k})")

            # Generate query embedding if using vector search
            query_vector = None
            if use_vector:
                logger.debug(f"Generating query embedding with {embedding_model}")
                query_vector = self.openai_client.generate_embedding(
                    text=query, model=embedding_model
                )

            # Convert filters to OData
            filter_str = filters.to_odata() if filters else None

            # Execute search
            raw_results = await self.search_client.hybrid_search(
                query=query, vector=query_vector, filters=filter_str, top_k=top_k
            )

            # Convert to structured results
            results = [SearchResult.from_search_result(r) for r in raw_results]

            logger.info(f"Found {len(results)} results")

            return results

        except Exception as e:
            logger.error(f"Search failed: {e}")
            raise

    async def keyword_search(
        self,
        query: str,
        filters: Optional[SearchFilters] = None,
        top_k: int = 50,
    ) -> List[SearchResult]:
        """
        Perform keyword-only search (BM25).

        Useful when:
        - Looking for specific terms or technical keywords
        - Query is already a well-formed search query
        - Want faster results without embedding generation

        Args:
            query: Keyword query
            filters: Optional structured filters
            top_k: Number of results

        Returns:
            List[SearchResult]: Ranked results by BM25 score
        """
        logger.info(f"Keyword search for: '{query[:100]}...'")

        filter_str = filters.to_odata() if filters else None

        raw_results = await self.search_client.hybrid_search(
            query=query, vector=None, filters=filter_str, top_k=top_k
        )

        results = [SearchResult.from_search_result(r) for r in raw_results]

        logger.info(f"Found {len(results)} keyword results")

        return results

    async def vector_search(
        self,
        query: str,
        filters: Optional[SearchFilters] = None,
        top_k: int = 50,
        embedding_model: str = "text-embedding-ada-002",
    ) -> List[SearchResult]:
        """
        Perform vector-only search (semantic similarity).

        Useful when:
        - Query is conceptual or abstract
        - Looking for semantic similarity over keyword matches
        - Query terms don't match document vocabulary

        Args:
            query: Natural language query
            filters: Optional structured filters
            top_k: Number of results
            embedding_model: Model for query embedding

        Returns:
            List[SearchResult]: Ranked results by cosine similarity
        """
        logger.info(f"Vector search for: '{query[:100]}...'")

        # Generate query embedding
        query_vector = self.openai_client.generate_embedding(
            text=query, model=embedding_model
        )

        filter_str = filters.to_odata() if filters else None

        # Empty query for vector-only search
        raw_results = await self.search_client.hybrid_search(
            query="", vector=query_vector, filters=filter_str, top_k=top_k
        )

        results = [SearchResult.from_search_result(r) for r in raw_results]

        logger.info(f"Found {len(results)} vector results")

        return results

    async def search_by_vendor(
        self, query: str, vendor: str, top_k: int = 50
    ) -> List[SearchResult]:
        """
        Search within a specific vendor's documentation.

        Args:
            query: Search query
            vendor: Vendor name ("azure", "aws", "gcp")
            top_k: Number of results

        Returns:
            List[SearchResult]: Results filtered to vendor
        """
        filters = SearchFilters(vendor=vendor)
        return await self.search(query=query, filters=filters, top_k=top_k)

    async def search_by_tags(
        self, query: str, tags: List[str], top_k: int = 50
    ) -> List[SearchResult]:
        """
        Search for documents with specific tags.

        Args:
            query: Search query
            tags: List of tags to match (OR logic)
            top_k: Number of results

        Returns:
            List[SearchResult]: Results with matching tags
        """
        filters = SearchFilters(tags=tags)
        return await self.search(query=query, filters=filters, top_k=top_k)

    async def get_similar_chunks(
        self,
        chunk_content: str,
        filters: Optional[SearchFilters] = None,
        top_k: int = 10,
        embedding_model: str = "text-embedding-ada-002",
    ) -> List[SearchResult]:
        """
        Find chunks similar to a given chunk.

        Useful for:
        - Finding related documentation
        - Discovering alternative explanations
        - Building context for a specific chunk

        Args:
            chunk_content: Content of the source chunk
            filters: Optional filters
            top_k: Number of similar chunks to return
            embedding_model: Model for embedding

        Returns:
            List[SearchResult]: Similar chunks ranked by similarity
        """
        logger.info(f"Finding chunks similar to: '{chunk_content[:100]}...'")

        # Use vector search with the chunk content as query
        return await self.vector_search(
            query=chunk_content,
            filters=filters,
            top_k=top_k,
            embedding_model=embedding_model,
        )
