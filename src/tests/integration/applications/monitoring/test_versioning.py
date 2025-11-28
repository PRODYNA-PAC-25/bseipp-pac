"""
Integration tests for document versioning and change tracking.

Tests the complete versioning workflow including:
- Version tracking with timestamps
- Change detection
- Version snapshots
- Change logs
"""

import pytest
import hashlib
import uuid
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession

from data.models import DocumentVersion, DocumentChangeLog
from data.repositories.document_repository import DocumentRepository
from data.schemas.document import CreateDocumentSchema, UpdateDocumentSchema


def make_unique_url(base: str) -> str:
    """Create a unique URL using UUID to avoid duplicates."""
    unique_id = uuid.uuid4()
    return f"{base}-{unique_id}"


@pytest.mark.asyncio
class TestDocumentVersioning:
    """Test suite for document versioning functionality."""

    async def test_document_version_fields(self, db_session: AsyncSession):
        """Test that documents are created with correct version fields."""
        doc_repo = DocumentRepository(db_session)

        # Create a document
        doc_data = CreateDocumentSchema(
            url=make_unique_url("https://example.com/test-doc"),
            title="Test Document",
            source="azure",
            content="Initial content",
            content_hash=hashlib.sha256(b"Initial content").hexdigest(),
            git_sha="abc123",
            version=1,
        )

        doc = await doc_repo.create(doc_data)
        await db_session.commit()
        await db_session.refresh(doc)

        # Verify version fields
        assert doc.version == 1
        assert doc.version_created_at is not None
        assert doc.first_scraped_at is not None
        assert isinstance(doc.version_created_at, datetime)
        assert isinstance(doc.first_scraped_at, datetime)

    async def test_version_increment_on_update(self, db_session: AsyncSession):
        """Test that version increments when document is updated."""
        doc_repo = DocumentRepository(db_session)

        # Create initial document with explicit timestamp
        initial_time = datetime.utcnow()
        doc_data = CreateDocumentSchema(
            url=make_unique_url("https://example.com/test-version"),
            title="Version Test",
            source="azure",
            content="Version 1 content",
            content_hash=hashlib.sha256(b"Version 1 content").hexdigest(),
            version=1,
            version_created_at=initial_time,
        )

        doc = await doc_repo.create(doc_data)
        await db_session.commit()
        await db_session.refresh(doc)

        initial_version = doc.version

        # Wait a moment to ensure timestamp difference
        import asyncio

        await asyncio.sleep(0.1)

        # Update version with new timestamp (after sleep)
        new_content = "Version 2 content"
        new_hash = hashlib.sha256(new_content.encode()).hexdigest()
        new_version_time = datetime.utcnow()  # This will be after initial_time

        await doc_repo.update(
            doc.id,
            UpdateDocumentSchema(
                content=new_content,
                content_hash=new_hash,
                version=doc.version + 1,
                version_created_at=new_version_time,
            ),
        )
        await db_session.commit()
        await db_session.refresh(doc)

        # Verify version incremented and timestamp changed
        assert doc.version == initial_version + 1
        assert doc.version_created_at > initial_time
        assert doc.content_hash == new_hash

    async def test_version_snapshot_creation(self, db_session: AsyncSession):
        """Test that version snapshots are created correctly."""
        doc_repo = DocumentRepository(db_session)

        # Create document
        content = "Original content for snapshot test"
        doc_data = CreateDocumentSchema(
            url=make_unique_url("https://example.com/snapshot-test"),
            title="Snapshot Test",
            source="azure",
            content=content,
            content_hash=hashlib.sha256(content.encode()).hexdigest(),
            version=1,
        )

        doc = await doc_repo.create(doc_data)
        await db_session.commit()

        # Manually create a version snapshot (simulating the update workflow)
        snapshot = DocumentVersion(
            document_id=doc.id,
            version=doc.version,
            created_at=doc.version_created_at,
            content=doc.content,
            content_hash=doc.content_hash,
            git_sha=doc.git_sha,
            content_size_bytes=len(content.encode("utf-8")),
            changed_by="test",
        )
        db_session.add(snapshot)
        await db_session.commit()
        await db_session.refresh(snapshot)

        # Verify snapshot
        assert snapshot.document_id == doc.id
        assert snapshot.version == doc.version
        assert snapshot.content == doc.content
        assert snapshot.content_hash == doc.content_hash
        assert snapshot.content_size_bytes == len(content.encode("utf-8"))

    async def test_change_log_creation(self, db_session: AsyncSession):
        """Test that change logs are created correctly."""
        doc_repo = DocumentRepository(db_session)

        # Create document
        doc_data = CreateDocumentSchema(
            url=make_unique_url("https://example.com/changelog-test"),
            title="Change Log Test",
            source="azure",
            content="Initial content",
            content_hash=hashlib.sha256(b"Initial content").hexdigest(),
            version=1,
        )

        doc = await doc_repo.create(doc_data)
        await db_session.commit()

        # Create a change log entry
        old_hash = doc.content_hash
        new_content = "Updated content"
        new_hash = hashlib.sha256(new_content.encode()).hexdigest()

        change_log = DocumentChangeLog(
            document_id=doc.id,
            old_version=1,
            new_version=2,
            old_content_hash=old_hash,
            new_content_hash=new_hash,
            changed_at=datetime.utcnow(),
            chunks_deleted=5,
            chunks_created=7,
            reindex_duration_seconds=1.5,
            reindex_status="completed",
            triggered_by="test",
        )
        db_session.add(change_log)
        await db_session.commit()
        await db_session.refresh(change_log)

        # Verify change log
        assert change_log.document_id == doc.id
        assert change_log.old_version == 1
        assert change_log.new_version == 2
        assert change_log.old_content_hash == old_hash
        assert change_log.new_content_hash == new_hash
        assert change_log.chunks_deleted == 5
        assert change_log.chunks_created == 7
        assert change_log.reindex_status == "completed"

    async def test_get_stale_documents(self, db_session: AsyncSession):
        """Test retrieving stale documents that need checking."""
        doc_repo = DocumentRepository(db_session)

        # Create documents with different scraped times
        old_time = datetime.utcnow() - timedelta(hours=48)
        recent_time = datetime.utcnow() - timedelta(hours=1)

        # Old document (stale)
        old_doc_data = CreateDocumentSchema(
            url=make_unique_url("https://example.com/old-doc"),
            title="Old Document",
            source="azure",
            content="Old content",
            content_hash=hashlib.sha256(b"Old content").hexdigest(),
            version=1,
            last_scraped_at=old_time,
        )
        old_doc = await doc_repo.create(old_doc_data)

        # Recent document (not stale)
        recent_doc_data = CreateDocumentSchema(
            url=make_unique_url("https://example.com/recent-doc"),
            title="Recent Document",
            source="azure",
            content="Recent content",
            content_hash=hashlib.sha256(b"Recent content").hexdigest(),
            version=1,
            last_scraped_at=recent_time,
        )
        recent_doc = await doc_repo.create(recent_doc_data)

        await db_session.commit()

        # Check for stale documents (older than 24 hours)
        threshold = datetime.utcnow() - timedelta(hours=24)
        stale_docs = await doc_repo.get_stale_documents(threshold)

        # Verify only old document is returned
        stale_urls = [doc.url for doc in stale_docs]
        assert old_doc.url in stale_urls
        assert recent_doc.url not in stale_urls

    async def test_get_documents_changed_after(self, db_session: AsyncSession):
        """Test retrieving documents changed after a specific date."""
        doc_repo = DocumentRepository(db_session)

        # Create documents with different version creation times
        # Use far enough in past to avoid overlap with other tests
        old_time = datetime.utcnow() - timedelta(days=30)
        recent_time = datetime.utcnow() - timedelta(minutes=5)

        # Old document (30 days ago)
        old_doc_data = CreateDocumentSchema(
            url=make_unique_url("https://example.com/old-change"),
            title="Old Change",
            source="azure",
            content="Content 1",
            content_hash=hashlib.sha256(b"Content 1").hexdigest(),
            version=1,
            version_created_at=old_time,
        )
        old_doc = await doc_repo.create(old_doc_data)

        # Recent document (5 minutes ago)
        recent_doc_data = CreateDocumentSchema(
            url=make_unique_url("https://example.com/recent-change"),
            title="Recent Change",
            source="azure",
            content="Content 2",
            content_hash=hashlib.sha256(b"Content 2").hexdigest(),
            version=2,
            version_created_at=recent_time,
        )
        recent_doc = await doc_repo.create(recent_doc_data)

        await db_session.commit()

        # Get documents changed in last 7 days
        cutoff = datetime.utcnow() - timedelta(days=7)
        recent_docs = await doc_repo.get_documents_changed_after(cutoff)

        # Verify recent document is in results and old document is not
        # (Other test documents may also be in results, we just verify ours are correct)
        recent_urls = [doc.url for doc in recent_docs]
        assert recent_doc.url in recent_urls, "Recent document should be in results"
        assert old_doc.url not in recent_urls, "Old document should not be in results"

    async def test_version_history_query(self, db_session: AsyncSession):
        """Test querying version history for a document."""
        doc_repo = DocumentRepository(db_session)

        # Create document with multiple version snapshots
        doc_data = CreateDocumentSchema(
            url=make_unique_url("https://example.com/history-test"),
            title="History Test",
            source="azure",
            content="Version 1",
            content_hash=hashlib.sha256(b"Version 1").hexdigest(),
            version=3,  # Simulating it's been updated twice
        )

        doc = await doc_repo.create(doc_data)
        await db_session.commit()

        # Create version snapshots for v1, v2, v3
        for version in [1, 2, 3]:
            content = f"Version {version}"
            snapshot = DocumentVersion(
                document_id=doc.id,
                version=version,
                created_at=datetime.utcnow() - timedelta(days=3 - version),
                content=content,
                content_hash=hashlib.sha256(content.encode()).hexdigest(),
                content_size_bytes=len(content.encode()),
                changed_by="system",
            )
            db_session.add(snapshot)

        await db_session.commit()

        # Query version history
        from sqlalchemy import select

        result = await db_session.execute(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == doc.id)
            .order_by(DocumentVersion.version.desc())
        )
        versions = list(result.scalars().all())

        # Verify all versions are present
        assert len(versions) == 3
        assert versions[0].version == 3  # Most recent first
        assert versions[1].version == 2
        assert versions[2].version == 1

    async def test_content_hash_detection(self, db_session: AsyncSession):
        """Test that content hash correctly detects changes."""
        doc_repo = DocumentRepository(db_session)

        # Use unique content with UUID to avoid conflicts with previous test runs
        unique_id = str(uuid.uuid4())
        content1 = f"This is the original content {unique_id}"
        content2 = f"This is different content {unique_id}"
        content3 = f"This is the original content {unique_id}"  # Same as content1

        hash1 = hashlib.sha256(content1.encode()).hexdigest()
        hash2 = hashlib.sha256(content2.encode()).hexdigest()
        hash3 = hashlib.sha256(content3.encode()).hexdigest()

        # Verify hash detects changes
        assert hash1 != hash2, "Different content should have different hashes"
        assert hash1 == hash3, "Same content should have same hash"

        # Create document with hash
        doc_data = CreateDocumentSchema(
            url=make_unique_url("https://example.com/hash-test"),
            title="Hash Test",
            source="azure",
            content=content1,
            content_hash=hash1,
            version=1,
        )

        doc = await doc_repo.create(doc_data)
        await db_session.commit()

        # Query by content hash
        found_doc = await doc_repo.get_by_content_hash(hash1)
        assert found_doc is not None
        assert found_doc.id == doc.id

        # Query by different hash that shouldn't exist
        fake_hash = hashlib.sha256(
            f"nonexistent content {uuid.uuid4()}".encode()
        ).hexdigest()
        not_found = await doc_repo.get_by_content_hash(fake_hash)
        assert not_found is None

    async def test_multiple_version_snapshots_cleanup(self, db_session: AsyncSession):
        """Test that old version snapshots are cleaned up (keep last 3)."""
        doc_repo = DocumentRepository(db_session)

        # Create document
        doc_data = CreateDocumentSchema(
            url=make_unique_url("https://example.com/cleanup-test"),
            title="Cleanup Test",
            source="azure",
            content="Initial",
            content_hash=hashlib.sha256(b"Initial").hexdigest(),
            version=1,
        )

        doc = await doc_repo.create(doc_data)
        await db_session.commit()

        # Create 5 version snapshots
        for version in range(1, 6):
            snapshot = DocumentVersion(
                document_id=doc.id,
                version=version,
                created_at=datetime.utcnow() - timedelta(days=5 - version),
                content=f"Version {version}",
                content_hash=hashlib.sha256(f"Version {version}".encode()).hexdigest(),
                content_size_bytes=len(f"Version {version}"),
                changed_by="system",
            )
            db_session.add(snapshot)

        await db_session.commit()

        # Import cleanup function
        from applications.monitoring.document_updater import _cleanup_old_versions

        # Clean up old versions (keep last 3)
        await _cleanup_old_versions(doc.id, keep_last=3, session=db_session)
        await db_session.commit()

        # Verify only last 3 versions remain
        from sqlalchemy import select

        result = await db_session.execute(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == doc.id)
            .order_by(DocumentVersion.version.desc())
        )
        remaining_versions = list(result.scalars().all())

        assert len(remaining_versions) == 3
        assert remaining_versions[0].version == 5
        assert remaining_versions[1].version == 4
        assert remaining_versions[2].version == 3

    async def test_change_log_statistics(self, db_session: AsyncSession):
        """Test that change log captures useful statistics."""
        doc_repo = DocumentRepository(db_session)

        # Create document
        doc_data = CreateDocumentSchema(
            url=make_unique_url("https://example.com/stats-test"),
            title="Stats Test",
            source="azure",
            content="Initial content",
            content_hash=hashlib.sha256(b"Initial content").hexdigest(),
            version=1,
        )

        doc = await doc_repo.create(doc_data)
        await db_session.commit()

        # Create change log with statistics
        change_log = DocumentChangeLog(
            document_id=doc.id,
            old_version=1,
            new_version=2,
            old_content_hash="old_hash_123",
            new_content_hash="new_hash_456",
            changed_at=datetime.utcnow(),
            lines_added=15,
            lines_removed=8,
            change_percentage=23.5,
            chunks_deleted=10,
            chunks_created=12,
            reindex_duration_seconds=2.5,
            reindex_status="completed",
            triggered_by="scheduler",
        )
        db_session.add(change_log)
        await db_session.commit()
        await db_session.refresh(change_log)

        # Verify statistics
        assert change_log.lines_added == 15
        assert change_log.lines_removed == 8
        assert change_log.change_percentage == 23.5
        assert change_log.chunks_deleted == 10
        assert change_log.chunks_created == 12
        assert change_log.reindex_duration_seconds == 2.5
        assert change_log.triggered_by == "scheduler"

        # Calculate net change
        net_chunk_change = change_log.chunks_created - change_log.chunks_deleted
        assert net_chunk_change == 2, "Should have 2 more chunks after update"
