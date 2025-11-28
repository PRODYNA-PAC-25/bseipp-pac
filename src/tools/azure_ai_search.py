"""
Azure AI Search client for vector and hybrid search operations.

This module provides a wrapper around the Azure AI Search SDK for
document indexing and retrieval.
"""

from typing import List, Dict, Any, Optional

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.models import VectorizedQuery

from utils.config import settings
from utils.logging import Logger
from utils.exceptions import VectorSearchException

logger = Logger.get_logger(suffix="azure_ai_search")


class AzureAISearchClient:
    """
    Client for Azure AI Search (formerly Cognitive Search).

    Provides vector search, hybrid search, and document indexing capabilities.
    """

    def __init__(self, index_name: str = "documents"):
        """
        Initialize Azure AI Search client.

        Args:
            index_name: Name of the search index to use

        Configuration from settings:
        - AZURE_SEARCH_ENDPOINT: Your search service endpoint
        - AZURE_SEARCH_KEY: Admin API key (from Key Vault)
        """
        # Try reading from nested config first (settings.toml format)
        self.endpoint = getattr(
            settings.azure_search, "endpoint", None
        ) or settings.get("AZURE_SEARCH_ENDPOINT")
        self.api_key = settings.get("AZURE_SEARCH_KEY")  # Secrets are stored flat
        self.index_name = index_name

        if not self.endpoint or not self.api_key:
            raise ValueError(
                "Azure AI Search credentials not configured. "
                "Set azure_search.endpoint in settings.toml and AZURE_SEARCH_KEY in .secrets.toml"
            )

        self.credential = AzureKeyCredential(self.api_key)

        # Client for search operations
        self.search_client = SearchClient(
            endpoint=self.endpoint,
            index_name=self.index_name,
            credential=self.credential,
        )

        # Client for index management
        self.index_client = SearchIndexClient(
            endpoint=self.endpoint,
            credential=self.credential,
        )

        logger.info(f"Initialized Azure AI Search client for index: {self.index_name}")

    def vector_search(
        self,
        query_vector: List[float],
        top_k: int = 10,
        filters: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Perform vector similarity search.

        Args:
            query_vector: Query embedding vector
            top_k: Number of results to return
            filters: OData filter expression (e.g., "source eq 'azure'")

        Returns:
            List[Dict]: Search results with scores

        Raises:
            VectorSearchException: If the search fails
        """
        try:
            logger.debug(f"Performing vector search (top_k={top_k})")

            # Create vectorized query
            vector_query = VectorizedQuery(
                vector=query_vector,
                k_nearest_neighbors=top_k,
                fields="embedding",  # Field name that stores embeddings
            )

            # Execute search
            results = self.search_client.search(
                search_text=None,  # Pure vector search
                vector_queries=[vector_query],
                filter=filters,
                select=["id", "title", "content", "source", "metadata"],
            )

            # Convert results to list
            documents = []
            for result in results:
                documents.append(
                    {
                        "id": result.get("id"),
                        "title": result.get("title"),
                        "content": result.get("content"),
                        "source": result.get("source"),
                        "metadata": result.get("metadata"),
                        "score": result.get("@search.score"),
                    }
                )

            logger.debug(f"Vector search returned {len(documents)} results")
            return documents

        except Exception as e:
            logger.error(f"Vector search failed: {str(e)}")
            raise VectorSearchException(
                service_name="Azure AI Search",
                operation="vector_search",
                parameters={"top_k": top_k, "filters": filters},
                original_error=e,
            )

    def hybrid_search(
        self,
        query_text: str,
        query_vector: List[float],
        top_k: int = 10,
        filters: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Perform hybrid search (vector + keyword).

        Combines vector similarity search with traditional full-text search
        for better results.

        Args:
            query_text: Query text for keyword search
            query_vector: Query embedding for vector search
            top_k: Number of results to return
            filters: OData filter expression

        Returns:
            List[Dict]: Search results with combined scores

        Raises:
            VectorSearchException: If the search fails
        """
        try:
            logger.debug(f"Performing hybrid search (top_k={top_k})")

            # Create vectorized query
            vector_query = VectorizedQuery(
                vector=query_vector,
                k_nearest_neighbors=top_k,
                fields="embedding",
            )

            # Execute hybrid search
            results = self.search_client.search(
                search_text=query_text,  # Keyword search
                vector_queries=[vector_query],  # Vector search
                filter=filters,
                select=["id", "title", "content", "source", "metadata"],
                top=top_k,
            )

            # Convert results to list
            documents = []
            for result in results:
                documents.append(
                    {
                        "id": result.get("id"),
                        "title": result.get("title"),
                        "content": result.get("content"),
                        "source": result.get("source"),
                        "metadata": result.get("metadata"),
                        "score": result.get("@search.score"),
                    }
                )

            logger.debug(f"Hybrid search returned {len(documents)} results")
            return documents

        except Exception as e:
            logger.error(f"Hybrid search failed: {str(e)}")
            raise VectorSearchException(
                service_name="Azure AI Search",
                operation="hybrid_search",
                parameters={"query_text": query_text, "top_k": top_k},
                original_error=e,
            )

    def upload_documents(self, documents: List[Dict[str, Any]]) -> None:
        """
        Upload or update documents in the search index.

        Args:
            documents: List of document dicts with required fields

        Raises:
            VectorSearchException: If the upload fails
        """
        try:
            logger.debug(f"Uploading {len(documents)} documents to index")

            self.search_client.upload_documents(documents=documents)

            logger.info(f"Successfully uploaded {len(documents)} documents")

        except Exception as e:
            logger.error(f"Document upload failed: {str(e)}")
            raise VectorSearchException(
                service_name="Azure AI Search",
                operation="upload_documents",
                parameters={"num_documents": len(documents)},
                original_error=e,
            )

    def delete_documents(self, document_ids: List[str]) -> None:
        """
        Delete documents from the search index.

        Args:
            document_ids: List of document IDs to delete

        Raises:
            VectorSearchException: If the deletion fails
        """
        try:
            logger.debug(f"Deleting {len(document_ids)} documents from index")

            documents_to_delete = [{"id": doc_id} for doc_id in document_ids]
            self.search_client.delete_documents(documents=documents_to_delete)

            logger.info(f"Successfully deleted {len(document_ids)} documents")

        except Exception as e:
            logger.error(f"Document deletion failed: {str(e)}")
            raise VectorSearchException(
                service_name="Azure AI Search",
                operation="delete_documents",
                parameters={"num_documents": len(document_ids)},
                original_error=e,
            )


# Global client instance (initialized lazily)
_client: Optional[AzureAISearchClient] = None


def get_azure_search_client(index_name: str = "documents") -> AzureAISearchClient:
    """
    Get the global Azure AI Search client instance.

    Args:
        index_name: Name of the search index

    Returns:
        AzureAISearchClient: Singleton client instance
    """
    global _client
    if _client is None or _client.index_name != index_name:
        _client = AzureAISearchClient(index_name=index_name)
    return _client
