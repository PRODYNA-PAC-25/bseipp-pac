"""
Unit tests for document repository.

Tests basic CRUD operations against the test database.
"""

import pytest
import hashlib
from datetime import datetime, UTC

from data.repositories.document_repository import DocumentRepository
from data.schemas.document import CreateDocumentSchema, UpdateDocumentSchema


@pytest.mark.asyncio
class TestDocumentRepository:
    """Test cases for DocumentRepository."""

    async def test_create_document(self, db_session):
        """Test creating a new document."""
        repo = DocumentRepository(db_session)

        test_content = "# Test Document\n\nThis is a test document."
        content_hash = hashlib.sha256(test_content.encode()).hexdigest()

        # Use unique URL with timestamp to avoid conflicts
        import time

        unique_url = f"https://github.com/test/repo/blob/main/test-{time.time()}.md"

        doc_data = CreateDocumentSchema(
            url=unique_url,
            title="Test Document",
            source="azure",
            content=test_content,
            content_type="markdown",
            content_hash=content_hash,
            git_sha="abc123def456",
            doc_metadata={"category": "test", "tags": ["testing"]},
            status="pending",
            last_scraped_at=datetime.now(UTC).replace(tzinfo=None),
        )

        doc = await repo.create(doc_data)

        assert doc.id is not None
        assert doc.title == "Test Document"
        assert doc.source == "azure"
        assert doc.git_sha == "abc123def456"
        assert doc.content_hash == content_hash

    async def test_get_by_id(self, db_session):
        """Test retrieving document by ID."""
        repo = DocumentRepository(db_session)

        # Create a document first
        doc_data = CreateDocumentSchema(
            url="https://github.com/test/repo/blob/main/get_by_id.md",
            title="Get By ID Test",
            source="azure",
            content="Test content",
            content_type="markdown",
            content_hash=hashlib.sha256(b"Test content").hexdigest(),
        )
        created = await repo.create(doc_data)

        # Retrieve it
        retrieved = await repo.get_by_id(created.id)

        assert retrieved is not None
        assert retrieved.id == created.id
        assert retrieved.title == "Get By ID Test"

    async def test_get_by_url(self, db_session):
        """Test retrieving document by URL."""
        repo = DocumentRepository(db_session)

        url = "https://github.com/test/repo/blob/main/get_by_url.md"
        doc_data = CreateDocumentSchema(
            url=url,
            title="Get By URL Test",
            source="azure",
            content="Test content",
            content_type="markdown",
            content_hash=hashlib.sha256(b"Test content").hexdigest(),
        )
        created = await repo.create(doc_data)

        # Retrieve by URL
        retrieved = await repo.get_by_url(url)

        assert retrieved is not None
        assert retrieved.id == created.id
        assert retrieved.url == url

    async def test_update_document(self, db_session):
        """Test updating a document."""
        repo = DocumentRepository(db_session)

        # Create a document
        doc_data = CreateDocumentSchema(
            url="https://github.com/test/repo/blob/main/update.md",
            title="Original Title",
            source="azure",
            content="Original content",
            content_type="markdown",
            content_hash=hashlib.sha256(b"Original content").hexdigest(),
            version=1,
        )
        created = await repo.create(doc_data)

        # Update it
        update_data = UpdateDocumentSchema(
            title="Updated Title",
            version=2,
            git_sha="new_sha_123",
        )
        updated = await repo.update(created.id, update_data)

        assert updated.title == "Updated Title"
        assert updated.version == 2
        assert updated.git_sha == "new_sha_123"

    async def test_delete_document(self, db_session):
        """Test deleting a document."""
        repo = DocumentRepository(db_session)

        # Create a document
        doc_data = CreateDocumentSchema(
            url="https://github.com/test/repo/blob/main/delete.md",
            title="To Delete",
            source="azure",
            content="Delete me",
            content_type="markdown",
            content_hash=hashlib.sha256(b"Delete me").hexdigest(),
        )
        created = await repo.create(doc_data)

        # Delete it
        deleted = await repo.delete(created.id)
        assert deleted is True

        # Verify it's gone
        retrieved = await repo.get_by_id(created.id)
        assert retrieved is None

    async def test_upsert_creates_new(self, db_session):
        """Test upsert creates a new document when URL doesn't exist."""
        repo = DocumentRepository(db_session)

        doc_data = CreateDocumentSchema(
            url="https://github.com/test/repo/blob/main/upsert_new.md",
            title="Upsert New",
            source="azure",
            content="New content",
            content_type="markdown",
            content_hash=hashlib.sha256(b"New content").hexdigest(),
        )

        doc, is_new = await repo.upsert(doc_data)

        assert is_new is True
        assert doc.title == "Upsert New"

    async def test_upsert_updates_existing(self, db_session):
        """Test upsert updates an existing document when URL exists."""
        repo = DocumentRepository(db_session)

        url = "https://github.com/test/repo/blob/main/upsert_existing.md"

        # Create initial document
        doc_data = CreateDocumentSchema(
            url=url,
            title="Original",
            source="azure",
            content="Original content",
            content_type="markdown",
            content_hash=hashlib.sha256(b"Original content").hexdigest(),
            git_sha="old_sha",
        )
        await repo.create(doc_data)

        # Upsert with new data
        updated_data = CreateDocumentSchema(
            url=url,
            title="Updated",
            source="azure",
            content="Updated content",
            content_type="markdown",
            content_hash=hashlib.sha256(b"Updated content").hexdigest(),
            git_sha="new_sha",
        )

        doc, is_new = await repo.upsert(updated_data)

        assert is_new is False
        assert doc.title == "Updated"
        assert doc.git_sha == "new_sha"

    async def test_count_by_source(self, db_session):
        """Test counting documents by source."""
        repo = DocumentRepository(db_session)

        # Create documents with different sources
        for i in range(3):
            doc_data = CreateDocumentSchema(
                url=f"https://github.com/test/azure_{i}.md",
                title=f"Azure Doc {i}",
                source="azure",
                content=f"Content {i}",
                content_type="markdown",
                content_hash=hashlib.sha256(f"Content {i}".encode()).hexdigest(),
            )
            await repo.create(doc_data)

        for i in range(2):
            doc_data = CreateDocumentSchema(
                url=f"https://github.com/test/aws_{i}.md",
                title=f"AWS Doc {i}",
                source="aws",
                content=f"Content {i}",
                content_type="markdown",
                content_hash=hashlib.sha256(f"Content {i}".encode()).hexdigest(),
            )
            await repo.create(doc_data)

        azure_count = await repo.count_by_source("azure")
        aws_count = await repo.count_by_source("aws")

        assert azure_count >= 3
        assert aws_count >= 2

    async def test_get_pending_processing(self, db_session):
        """Test getting documents pending processing."""
        repo = DocumentRepository(db_session)

        # Create pending documents
        for i in range(3):
            doc_data = CreateDocumentSchema(
                url=f"https://github.com/test/pending_{i}.md",
                title=f"Pending Doc {i}",
                source="azure",
                content=f"Content {i}",
                content_type="markdown",
                content_hash=hashlib.sha256(f"Content {i}".encode()).hexdigest(),
                status="pending",
            )
            await repo.create(doc_data)

        pending = await repo.get_pending_processing(limit=10)

        assert len(pending) >= 3
        assert all(doc.status == "pending" for doc in pending)
