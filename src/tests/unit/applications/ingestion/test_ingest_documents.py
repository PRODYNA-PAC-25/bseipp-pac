"""
Unit tests for document ingestion orchestrator.

Tests the DocumentIngestionOrchestrator which coordinates:
- Fetching documents from GitHub API or git clone
- Detecting document changes (content_hash, git_sha)
- Creating/updating documents in database
- Tracking ingestion statistics
"""

import hashlib
from unittest.mock import Mock, patch

import pytest

from applications.ingestion.ingest_documents import (
    DocumentIngestionOrchestrator,
    ingest_documents,
)
from data.schemas.document import CreateDocumentSchema
from logic.fetching.base_document_fetcher import DocumentFetchResult


class TestDocumentIngestionOrchestrator:
    """Test cases for DocumentIngestionOrchestrator."""

    @pytest.mark.asyncio
    async def test_process_single_document_new(self, db_session, sample_fetch_result):
        """Test processing a new document (doesn't exist in database)."""
        orchestrator = DocumentIngestionOrchestrator(db_session)

        # Convert fetch result to schema
        doc_schema = orchestrator._fetch_result_to_doc_data(sample_fetch_result)

        # Process the document
        result = await orchestrator._process_single_document(doc_schema)

        assert result == "new"

        # Verify document was created in database
        from data.repositories.document_repository import DocumentRepository

        repo = DocumentRepository(db_session)
        doc = await repo.get_by_url(sample_fetch_result.url)

        assert doc is not None
        assert doc.title == sample_fetch_result.title
        assert doc.content == sample_fetch_result.content
        assert doc.status == "pending"
        assert doc.version == 1

    @pytest.mark.asyncio
    async def test_process_single_document_unchanged(
        self, db_session, sample_fetch_result
    ):
        """Test processing a document that hasn't changed (same content_hash)."""
        orchestrator = DocumentIngestionOrchestrator(db_session)

        # First, create the document
        doc_schema = orchestrator._fetch_result_to_doc_data(sample_fetch_result)
        await orchestrator._process_single_document(doc_schema)

        # Process again with same content
        result = await orchestrator._process_single_document(doc_schema)

        assert result == "unchanged"

        # Verify document wasn't duplicated, only timestamp updated
        from data.repositories.document_repository import DocumentRepository

        repo = DocumentRepository(db_session)
        doc = await repo.get_by_url(sample_fetch_result.url)

        assert doc.version == 1  # Version should not increment
        assert doc.last_scraped_at is not None

    @pytest.mark.asyncio
    async def test_process_single_document_updated(
        self, db_session, sample_fetch_result
    ):
        """Test processing a document with changed content."""
        orchestrator = DocumentIngestionOrchestrator(db_session)

        # First, create the document
        doc_schema = orchestrator._fetch_result_to_doc_data(sample_fetch_result)
        await orchestrator._process_single_document(doc_schema)

        # Modify the content
        sample_fetch_result.content = "# Updated Content\n\nThis is new content."
        sample_fetch_result.git_sha = "new_sha_456"

        # Process with changed content
        doc_schema_updated = orchestrator._fetch_result_to_doc_data(sample_fetch_result)
        result = await orchestrator._process_single_document(doc_schema_updated)

        assert result == "updated"

        # Verify document was updated
        from data.repositories.document_repository import DocumentRepository

        repo = DocumentRepository(db_session)
        doc = await repo.get_by_url(sample_fetch_result.url)

        assert doc.version == 2  # Version should increment
        assert doc.content == "# Updated Content\n\nThis is new content."
        assert doc.git_sha == "new_sha_456"

    @pytest.mark.asyncio
    async def test_process_single_document_force_refresh(
        self, db_session, sample_fetch_result
    ):
        """Test force refresh updates document even if content unchanged."""
        orchestrator = DocumentIngestionOrchestrator(db_session)

        # First, create the document
        doc_schema = orchestrator._fetch_result_to_doc_data(sample_fetch_result)
        await orchestrator._process_single_document(doc_schema)

        # Process again with force_refresh=True (content unchanged)
        result = await orchestrator._process_single_document(
            doc_schema, force_refresh=True
        )

        assert result == "updated"

        # Verify version was incremented even though content is the same
        from data.repositories.document_repository import DocumentRepository

        repo = DocumentRepository(db_session)
        doc = await repo.get_by_url(sample_fetch_result.url)

        assert doc.version == 2

    @pytest.mark.asyncio
    async def test_process_documents_batch(self, db_session, sample_fetch_results):
        """Test processing multiple documents at once."""
        orchestrator = DocumentIngestionOrchestrator(db_session)

        # Convert fetch results to schemas
        doc_schemas = [
            orchestrator._fetch_result_to_doc_data(r) for r in sample_fetch_results
        ]

        # Process all documents
        stats = await orchestrator._process_documents(doc_schemas)

        assert stats["total"] == len(sample_fetch_results)
        assert stats["new"] == len(sample_fetch_results)
        assert stats["updated"] == 0
        assert stats["unchanged"] == 0
        assert stats["failed"] == 0

    @pytest.mark.asyncio
    async def test_process_documents_mixed_results(
        self, db_session, sample_fetch_results
    ):
        """Test processing with mix of new, updated, and unchanged documents."""
        orchestrator = DocumentIngestionOrchestrator(db_session)

        # First pass - create all documents
        doc_schemas = [
            orchestrator._fetch_result_to_doc_data(r) for r in sample_fetch_results
        ]
        await orchestrator._process_documents(doc_schemas)

        # Second pass - update one, keep others unchanged
        sample_fetch_results[0].content = "# Updated Content"
        sample_fetch_results[0].git_sha = "new_sha"

        doc_schemas_updated = [
            orchestrator._fetch_result_to_doc_data(r) for r in sample_fetch_results
        ]
        stats = await orchestrator._process_documents(doc_schemas_updated)

        assert stats["total"] == len(sample_fetch_results)
        assert stats["new"] == 0
        assert stats["updated"] == 1
        assert stats["unchanged"] == len(sample_fetch_results) - 1
        assert stats["failed"] == 0

    @pytest.mark.asyncio
    async def test_fetch_result_to_doc_data_conversion(self, sample_fetch_result):
        """Test conversion from DocumentFetchResult to CreateDocumentSchema."""
        orchestrator = DocumentIngestionOrchestrator(Mock())

        doc_schema = orchestrator._fetch_result_to_doc_data(sample_fetch_result)

        assert isinstance(doc_schema, CreateDocumentSchema)
        assert doc_schema.url == sample_fetch_result.url
        assert doc_schema.title == sample_fetch_result.title
        assert doc_schema.content == sample_fetch_result.content
        assert doc_schema.content_type == sample_fetch_result.content_type
        assert doc_schema.git_sha == sample_fetch_result.git_sha
        assert doc_schema.status == "pending"
        assert doc_schema.version == 1
        assert (
            doc_schema.content_hash
            == hashlib.sha256(sample_fetch_result.content.encode()).hexdigest()
        )

    @pytest.mark.asyncio
    async def test_ingest_from_source_github_api(
        self, db_session, mock_github_fetcher, sample_fetch_results
    ):
        """Test full ingestion workflow using GitHub API fetcher."""
        with patch(
            "applications.ingestion.ingest_documents.get_github_fetcher_for_source",
            return_value=mock_github_fetcher,
        ):
            # Mock the fetcher to return sample results
            mock_github_fetcher.fetch_documents = Mock(
                return_value=sample_fetch_results
            )

            orchestrator = DocumentIngestionOrchestrator(db_session)
            stats = await orchestrator.ingest_from_source(
                source="azure", use_bulk_clone=False
            )

            assert stats["total"] == len(sample_fetch_results)
            assert stats["new"] == len(sample_fetch_results)
            assert stats["failed"] == 0

    @pytest.mark.asyncio
    async def test_ingest_from_source_with_limit(
        self, db_session, mock_github_fetcher, sample_fetch_results
    ):
        """Test ingestion with limit parameter."""
        with patch(
            "applications.ingestion.ingest_documents.get_github_fetcher_for_source",
            return_value=mock_github_fetcher,
        ):
            mock_github_fetcher.fetch_documents = Mock(
                return_value=sample_fetch_results[:2]
            )

            orchestrator = DocumentIngestionOrchestrator(db_session)
            stats = await orchestrator.ingest_from_source(
                source="azure", limit=2, use_bulk_clone=False
            )

            assert stats["total"] == 2

    @pytest.mark.asyncio
    async def test_ingest_documents_convenience_function(
        self, db_session, mock_github_fetcher, sample_fetch_results
    ):
        """Test the convenience function for document ingestion."""
        with patch(
            "applications.ingestion.ingest_documents.get_github_fetcher_for_source",
            return_value=mock_github_fetcher,
        ):
            mock_github_fetcher.fetch_documents = Mock(
                return_value=sample_fetch_results
            )

            stats = await ingest_documents(
                db_session=db_session, source="azure", use_bulk_clone=False
            )

            assert stats["total"] == len(sample_fetch_results)
            assert stats["new"] == len(sample_fetch_results)

    @pytest.mark.asyncio
    async def test_error_handling_in_batch_processing(
        self, db_session, sample_fetch_result
    ):
        """Test that errors in individual documents don't stop batch processing."""
        orchestrator = DocumentIngestionOrchestrator(db_session)

        # Create valid schema
        valid_schema = orchestrator._fetch_result_to_doc_data(sample_fetch_result)

        # Create a schema that will cause an error when processed
        # by having a URL that's the same as the first but different content
        # This should trigger an error in the update logic
        duplicate_url_schema = CreateDocumentSchema(
            url=sample_fetch_result.url,  # Same URL
            title="Duplicate URL Doc",
            source="test",
            content="Different content that should cause issues",
            content_type="markdown",
            content_hash="differenthash123",
        )

        # Mock the repository to raise an exception on the second document
        original_process = orchestrator._process_single_document

        async def mock_process_with_error(doc_data, force_refresh=False):
            if doc_data.title == "Duplicate URL Doc":
                raise Exception("Simulated database error")
            return await original_process(doc_data, force_refresh)

        orchestrator._process_single_document = mock_process_with_error

        schemas = [valid_schema, duplicate_url_schema]

        stats = await orchestrator._process_documents(schemas)

        # Valid document should succeed, second should fail
        assert stats["total"] == 2
        assert stats["new"] == 1
        assert stats["failed"] == 1


# ============================================================================
# Fixtures
# ============================================================================


@pytest.fixture
def sample_fetch_result():
    """Create a sample DocumentFetchResult for testing."""
    return DocumentFetchResult(
        url="https://github.com/MicrosoftDocs/azure-docs/blob/main/articles/test.md",
        title="Test Document",
        content="# Test Document\n\nThis is test content.",
        content_type="markdown",
        success=True,
        git_sha="abc123def456",
        metadata={
            "source": "azure",
            "path": "articles/test.md",
            "repo": "azure-docs",
        },
    )


@pytest.fixture
def sample_fetch_results():
    """Create multiple sample DocumentFetchResults for testing."""
    results = []
    for i in range(3):
        results.append(
            DocumentFetchResult(
                url=f"https://github.com/MicrosoftDocs/azure-docs/blob/main/articles/test-{i}.md",
                title=f"Test Document {i}",
                content=f"# Test Document {i}\n\nThis is test content {i}.",
                content_type="markdown",
                success=True,
                git_sha=f"sha{i}abc123",
                metadata={
                    "source": "azure",
                    "path": f"articles/test-{i}.md",
                    "repo": "azure-docs",
                },
            )
        )
    return results


@pytest.fixture
def mock_github_fetcher():
    """Create a mock GitHub fetcher."""
    fetcher = Mock()
    fetcher.source_name = "azure"
    fetcher.owner = "MicrosoftDocs"
    fetcher.repo_name = "azure-docs"
    return fetcher
