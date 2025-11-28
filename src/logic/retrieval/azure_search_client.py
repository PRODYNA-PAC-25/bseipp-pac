"""
Azure AI Search client wrapper.

Handles index management, document indexing, and hybrid search queries
for the vector retrieval system.
"""

from typing import List, Dict, Any, Optional

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.models import VectorizedQuery

from logic.retrieval.search_index_schema import get_chunk_index_schema
from utils.config import settings
from utils.logging import Logger
from utils.exceptions import ValidationException

logger = Logger.get_logger(suffix="azure_search")


class AzureSearchClient:
    """
    Client for Azure AI Search operations.

    Provides methods for:
    - Index management (create, update, delete)
    - Document operations (upsert, delete)
    - Hybrid search (BM25 + vector)
    - Query building and filtering
    """

    def __init__(self):
        """
        Initialize Azure AI Search clients from settings.

        Configuration loaded from settings.azure_search:
        - endpoint: Azure Search service URL
        - index_name: Name of the search index
        - api_version: API version to use

        Credentials loaded from secrets:
        - AZURE_SEARCH_KEY: Admin key for the service

        Raises:
            ValidationException: If required config is missing
        """
        self.endpoint = settings.get("azure_search.endpoint")
        self.index_name = settings.get("azure_search.index_name")
        self.api_version = settings.get("azure_search.api_version", "2024-07-01")
        self.api_key = settings.get("AZURE_SEARCH_KEY")

        if not self.endpoint or not self.index_name or not self.api_key:
            raise ValidationException(
                "Azure AI Search not configured. "
                "Set azure_search.endpoint, azure_search.index_name in settings.toml "
                "and AZURE_SEARCH_KEY in .secrets.toml or environment."
            )

        # Azure credentials
        self.credential = AzureKeyCredential(self.api_key)

        # Index management client (for creating/updating indexes)
        self.index_client = SearchIndexClient(
            endpoint=self.endpoint,
            credential=self.credential,
        )

        # Document operations client (for search and CRUD)
        self.search_client = SearchClient(
            endpoint=self.endpoint,
            index_name=self.index_name,
            credential=self.credential,
        )

        logger.info(
            f"Initialized Azure Search client: {self.endpoint}/{self.index_name}"
        )

    async def create_or_update_index(self) -> Dict[str, Any]:
        """
        Create or update the search index with the latest schema.

        This is idempotent - safe to call multiple times.
        Updates existing index if schema has changed.

        Returns:
            Dict: Status information
            {
                "index_name": str,
                "created": bool,  # True if created, False if updated
                "field_count": int,
                "vector_dimensions": int
            }

        Raises:
            Exception: If index creation/update fails
        """
        try:
            logger.info(f"Creating/updating index: {self.index_name}")

            # Get the index schema
            index_schema = get_chunk_index_schema(self.index_name)

            # Create or update index
            # This is idempotent - updates if exists, creates if not
            result = self.index_client.create_or_update_index(index_schema)

            logger.info(
                f"Index '{self.index_name}' created/updated successfully "
                f"with {len(result.fields)} fields"
            )

            return {
                "index_name": result.name,
                "created": True,  # Can't easily distinguish create vs update
                "field_count": len(result.fields),
                "vector_dimensions": 1536,
            }

        except Exception as e:
            logger.error(f"Failed to create/update index: {e}")
            raise

    async def upsert_chunks(self, chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Upload or update chunks in the search index.

        This is an upsert operation - creates new documents or updates existing
        ones based on the chunk_id key field.

        Args:
            chunks: List of chunk documents to index
                Each dict should have fields matching the index schema:
                - chunk_id (required): Unique identifier
                - content (required): Chunk text
                - content_vector (required): 1536-dim embedding
                - document_id, title, source, vendor, tags, etc.

        Returns:
            Dict: Upload statistics
            {
                "uploaded": int,  # Number of chunks uploaded
                "failed": int,     # Number that failed
                "total": int
            }

        Raises:
            Exception: If upload fails completely
        """
        if not chunks:
            return {"uploaded": 0, "failed": 0, "total": 0}

        try:
            logger.debug(f"Upserting {len(chunks)} chunks to search index")

            # Upload documents (upserts based on chunk_id key)
            result = self.search_client.upload_documents(documents=chunks)

            # Count successes/failures
            succeeded = sum(1 for r in result if r.succeeded)
            failed = len(result) - succeeded

            if failed > 0:
                logger.warning(f"Failed to upload {failed}/{len(chunks)} chunks")
                # Log first few failures for debugging
                for r in result:
                    if not r.succeeded:
                        logger.error(f"Upload failed for {r.key}: {r.error_message}")

            logger.debug(f"Successfully uploaded {succeeded}/{len(chunks)} chunks")

            return {
                "uploaded": succeeded,
                "failed": failed,
                "total": len(chunks),
            }

        except Exception as e:
            logger.error(f"Failed to upload chunks: {e}")
            raise

    async def hybrid_search(
        self,
        query: str,
        vector: Optional[List[float]] = None,
        filters: Optional[str] = None,
        top_k: int = 50,
    ) -> List[Dict[str, Any]]:
        """
        Perform hybrid search combining BM25 and vector similarity.

        Args:
            query: Text query for BM25 keyword search
            vector: Optional 1536-dim embedding for vector search
            filters: Optional OData filter expression
                Examples:
                - "vendor eq 'azure'"
                - "vendor eq 'aws' and document_version ge 2"
                - "tags/any(t: t eq 'networking' or t eq 'security')"
            top_k: Number of results to return (default: 50)

        Returns:
            List[Dict]: Search results with scores and metadata
            Each result contains:
            - chunk_id, document_id, chunk_index
            - content, title
            - score: Combined BM25 + vector score
            - source, vendor, tags
            - All other indexed fields

        Note:
            - If vector is None, performs text-only search (BM25)
            - If query is empty, performs vector-only search
            - Hybrid search combines both with automatic score normalization
        """
        try:
            logger.debug(
                f"Hybrid search: query='{query[:50]}...', "
                f"vector={'provided' if vector else 'none'}, "
                f"filters={filters}, top_k={top_k}"
            )

            # Build vector query if embedding provided
            vector_queries = []
            if vector:
                vector_queries.append(
                    VectorizedQuery(
                        vector=vector,
                        k_nearest_neighbors=top_k,
                        fields="content_vector",
                    )
                )

            # Execute search
            results = self.search_client.search(
                search_text=query if query else None,
                vector_queries=vector_queries if vector_queries else None,
                filter=filters,
                top=top_k,
                select=[
                    "chunk_id",
                    "document_id",
                    "chunk_index",
                    "content",
                    "title",
                    "source",
                    "vendor",
                    "tags",
                    "document_version",
                    "git_sha",
                    "content_type",
                    "chunking_strategy",
                    "preceding_context",
                    "following_context",
                    "last_scraped_at",
                    "indexed_at",
                ],
            )

            # Convert to list of dicts
            search_results = []
            for result in results:
                result_dict = {
                    "chunk_id": result["chunk_id"],
                    "document_id": result["document_id"],
                    "chunk_index": result["chunk_index"],
                    "content": result["content"],
                    "title": result.get("title", ""),
                    "score": result.get("@search.score", 0.0),
                    "source": result.get("source", ""),
                    "vendor": result.get("vendor", ""),
                    "tags": result.get("tags", []),
                    "document_version": result.get("document_version", 1),
                    "git_sha": result.get("git_sha"),
                    "content_type": result.get("content_type", ""),
                    "chunking_strategy": result.get("chunking_strategy", ""),
                    "preceding_context": result.get("preceding_context"),
                    "following_context": result.get("following_context"),
                    "last_scraped_at": result.get("last_scraped_at"),
                    "indexed_at": result.get("indexed_at"),
                }
                search_results.append(result_dict)

            logger.info(f"Found {len(search_results)} results")
            return search_results

        except Exception as e:
            logger.error(f"Hybrid search failed: {e}")
            raise

    async def delete_by_document_id(self, document_id: int) -> Dict[str, Any]:
        """
        Delete all chunks for a document from the search index.

        Useful for reindexing a document after content changes.

        Args:
            document_id: ID of document whose chunks to delete

        Returns:
            Dict: Deletion statistics
            {
                "deleted": int,
                "document_id": int
            }

        Note:
            This performs a search to find matching chunks, then deletes them.
            For large documents, this may take multiple operations due to
            Azure Search's batch limits.
        """
        try:
            logger.info(f"Deleting chunks for document_id={document_id}")

            # Find all chunks for this document
            results = self.search_client.search(
                search_text="*",  # Match all
                filter=f"document_id eq {document_id}",
                select=["chunk_id"],
                top=1000,  # Max chunks per document (should be plenty)
            )

            # Extract chunk IDs
            chunk_ids = [r["chunk_id"] for r in results]

            if not chunk_ids:
                logger.info(f"No chunks found for document_id={document_id}")
                return {"deleted": 0, "document_id": document_id}

            # Delete documents by ID
            delete_results = self.search_client.delete_documents(
                documents=[{"chunk_id": cid} for cid in chunk_ids]
            )

            deleted_count = sum(1 for r in delete_results if r.succeeded)

            logger.info(f"Deleted {deleted_count} chunks for document_id={document_id}")

            return {"deleted": deleted_count, "document_id": document_id}

        except Exception as e:
            logger.error(f"Failed to delete chunks for document {document_id}: {e}")
            raise

    async def delete_index(self) -> Dict[str, Any]:
        """
        Delete the entire search index.

        WARNING: This is destructive and cannot be undone!
        Use with caution.

        Returns:
            Dict: Confirmation
            {"index_name": str, "deleted": bool}
        """
        try:
            logger.warning(f"Deleting index: {self.index_name}")

            self.index_client.delete_index(self.index_name)

            logger.info(f"Index '{self.index_name}' deleted successfully")

            return {"index_name": self.index_name, "deleted": True}

        except Exception as e:
            logger.error(f"Failed to delete index: {e}")
            raise


# Global client instance (lazy initialization)
_search_client: Optional[AzureSearchClient] = None


def get_search_client() -> AzureSearchClient:
    """
    Get the global Azure Search client instance.

    Returns:
        AzureSearchClient: Singleton client instance

    Note:
        Client is initialized on first access.
        Reuses existing instance on subsequent calls.
    """
    global _search_client
    if _search_client is None:
        _search_client = AzureSearchClient()
    return _search_client
