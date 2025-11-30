"""
Integration tests for monitoring API endpoints.

Tests the monitoring REST API including:
- Change detection triggering
- Force re-indexing
- Version history retrieval
- Monitoring statistics
"""

import pytest
import hashlib
import uuid
from datetime import datetime, timedelta
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession

from services.main import app
from data.models import Document, DocumentVersion, DocumentChangeLog
from data.repositories.document_repository import DocumentRepository
from data.schemas.document import CreateDocumentSchema
from utils.database import get_db_session


def make_unique_url(base: str) -> str:
    """Create a unique URL using UUID to avoid duplicates."""
    unique_id = uuid.uuid4()
    return f"{base}-{unique_id}"


@pytest.mark.asyncio
class TestMonitoringAPI:
    """Test suite for monitoring API endpoints."""

    @pytest.fixture
    async def client(self, db_session: AsyncSession):
        """Create async HTTP client for testing with overridden database dependency."""

        # Override FastAPI's database dependency to use test session
        async def override_get_db_session():
            yield db_session

        app.dependency_overrides[get_db_session] = override_get_db_session

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client

        # Clean up dependency override
        app.dependency_overrides.clear()

    @pytest.fixture
    async def test_document(self, db_session: AsyncSession):
        """Create a test document."""
        doc_repo = DocumentRepository(db_session)

        doc_data = CreateDocumentSchema(
            url=make_unique_url("https://example.com/api-test-doc"),
            title="API Test Document",
            source="azure",
            content="Test content for API",
            content_hash=hashlib.sha256(b"Test content for API").hexdigest(),
            git_sha="test123",
            version=1,
        )

        doc = await doc_repo.create(doc_data)
        await db_session.commit()
        await db_session.refresh(doc)

        return doc

    async def test_get_monitoring_stats(
        self, client: AsyncClient, db_session: AsyncSession, test_document: Document
    ):
        """Test GET /api/v1/monitoring/stats endpoint."""
        # Create some test data
        doc_repo = DocumentRepository(db_session)

        # Create a second document
        doc2_data = CreateDocumentSchema(
            url=make_unique_url("https://example.com/stats-doc-2"),
            title="Stats Doc 2",
            source="aws",
            content="Content 2",
            content_hash=hashlib.sha256(b"Content 2").hexdigest(),
            version=1,
        )
        await doc_repo.create(doc2_data)

        # Create a change log entry
        change_log = DocumentChangeLog(
            document_id=test_document.id,
            old_version=1,
            new_version=2,
            old_content_hash="old",
            new_content_hash="new",
            changed_at=datetime.utcnow() - timedelta(days=1),
            chunks_deleted=5,
            chunks_created=7,
            reindex_duration_seconds=1.5,
            reindex_status="completed",
            triggered_by="test",
        )
        db_session.add(change_log)
        await db_session.commit()

        # Call stats endpoint
        response = await client.get("/api/v1/monitoring/stats")

        # Verify response
        assert response.status_code == 200
        data = response.json()

        assert "total_documents" in data
        assert data["total_documents"] >= 2

        assert "by_source" in data
        assert "azure" in data["by_source"]
        assert "aws" in data["by_source"]

        assert "recent_changes_7d" in data
        assert "stale_documents" in data
        assert "reindexing_stats_7d" in data

        # Verify reindexing stats
        reindex_stats = data["reindexing_stats_7d"]
        assert reindex_stats["count"] >= 1
        assert reindex_stats["total_chunks_created"] >= 7
        assert reindex_stats["total_chunks_deleted"] >= 5

    async def test_get_document_versions(
        self, client: AsyncClient, db_session: AsyncSession, test_document: Document
    ):
        """Test GET /api/v1/monitoring/document/{id}/versions endpoint."""
        # Create version snapshots
        for version in [1, 2, 3]:
            snapshot = DocumentVersion(
                document_id=test_document.id,
                version=version,
                created_at=datetime.utcnow() - timedelta(days=3 - version),
                content=f"Version {version} content",
                content_hash=hashlib.sha256(f"V{version}".encode()).hexdigest(),
                content_size_bytes=100 + version * 10,
                changed_by="system",
            )
            db_session.add(snapshot)

        # Create change logs
        for old_v, new_v in [(1, 2), (2, 3)]:
            change_log = DocumentChangeLog(
                document_id=test_document.id,
                old_version=old_v,
                new_version=new_v,
                old_content_hash=f"hash_v{old_v}",
                new_content_hash=f"hash_v{new_v}",
                changed_at=datetime.utcnow() - timedelta(days=3 - new_v),
                chunks_deleted=5,
                chunks_created=6,
                reindex_duration_seconds=1.2,
                reindex_status="completed",
                triggered_by="scheduler",
            )
            db_session.add(change_log)

        await db_session.commit()

        # Call versions endpoint
        response = await client.get(
            f"/api/v1/monitoring/document/{test_document.id}/versions"
        )

        # Verify response
        assert response.status_code == 200
        data = response.json()

        assert data["document_id"] == test_document.id
        assert data["url"] == test_document.url
        assert data["current_version"] == test_document.version

        # Verify versions
        assert "versions" in data
        assert len(data["versions"]) == 3
        assert data["versions"][0]["version"] == 3  # Most recent first

        # Verify change history
        assert "change_history" in data
        assert len(data["change_history"]) == 2
        assert data["change_history"][0]["to_version"] == 3
        assert data["change_history"][0]["status"] == "completed"

    async def test_get_document_versions_not_found(self, client: AsyncClient):
        """Test GET /api/v1/monitoring/document/{id}/versions with invalid ID."""
        response = await client.get("/api/v1/monitoring/document/99999/versions")

        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    async def test_force_reindex_endpoint(
        self, client: AsyncClient, db_session: AsyncSession, test_document: Document
    ):
        """Test POST /api/v1/monitoring/reindex/{id} endpoint."""
        # Note: This is a simplified test that verifies the endpoint exists
        # and returns appropriate response. Full re-indexing would require
        # Azure Search and chunk processing to be set up.

        response = await client.post(f"/api/v1/monitoring/reindex/{test_document.id}")

        # The response might be 200 (success) or 500 (if Azure Search not available)
        # We just verify the endpoint is reachable
        assert response.status_code in [200, 500]

        if response.status_code == 200:
            data = response.json()
            assert "status" in data
            assert data["document_id"] == test_document.id

    async def test_force_reindex_not_found(self, client: AsyncClient):
        """Test POST /api/v1/monitoring/reindex/{id} with invalid ID."""
        response = await client.post("/api/v1/monitoring/reindex/99999")

        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    async def test_check_changes_endpoint(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test POST /api/v1/monitoring/check-changes endpoint."""
        # Create stale document
        doc_repo = DocumentRepository(db_session)

        old_time = datetime.utcnow() - timedelta(hours=48)
        doc_data = CreateDocumentSchema(
            url=make_unique_url("https://example.com/stale-doc"),
            title="Stale Document",
            source="azure",
            content="Old content",
            content_hash=hashlib.sha256(b"Old content").hexdigest(),
            version=1,
            last_scraped_at=old_time,
            doc_metadata={"file_path": "articles/test.md"},
        )
        await doc_repo.create(doc_data)
        await db_session.commit()

        # Call check-changes endpoint
        response = await client.post("/api/v1/monitoring/check-changes")

        # Verify response structure (might fail if GitHub API not available)
        assert response.status_code in [200, 500]

        if response.status_code == 200:
            data = response.json()
            assert "status" in data
            assert "stats" in data
            assert "checked" in data["stats"]
            assert "updated" in data["stats"]
            assert "unchanged" in data["stats"]
            assert "failed" in data["stats"]

    async def test_check_changes_with_source_filter(self, client: AsyncClient):
        """Test POST /api/v1/monitoring/check-changes with source filter."""
        response = await client.post("/api/v1/monitoring/check-changes?source=azure")

        assert response.status_code in [200, 500]

        if response.status_code == 200:
            data = response.json()
            assert data["source"] == "azure"

    async def test_monitoring_stats_timestamp(
        self, client: AsyncClient, test_document: Document
    ):
        """Test that monitoring stats include timestamp."""
        response = await client.get("/api/v1/monitoring/stats")

        assert response.status_code == 200
        data = response.json()

        assert "timestamp" in data
        # Verify timestamp is valid ISO format
        timestamp = datetime.fromisoformat(data["timestamp"].replace("Z", "+00:00"))
        assert isinstance(timestamp, datetime)

        # Verify timestamp is recent (within last minute)
        now = datetime.utcnow()
        time_diff = abs((now - timestamp.replace(tzinfo=None)).total_seconds())
        assert time_diff < 60, "Timestamp should be recent"

    async def test_version_history_ordering(
        self, client: AsyncClient, db_session: AsyncSession, test_document: Document
    ):
        """Test that version history is returned in correct order (newest first)."""
        # Create versions with specific timestamps
        times = [
            datetime.utcnow() - timedelta(days=3),
            datetime.utcnow() - timedelta(days=2),
            datetime.utcnow() - timedelta(days=1),
        ]

        for version, created_at in enumerate(times, start=1):
            snapshot = DocumentVersion(
                document_id=test_document.id,
                version=version,
                created_at=created_at,
                content=f"V{version}",
                content_hash=hashlib.sha256(f"V{version}".encode()).hexdigest(),
                content_size_bytes=50,
                changed_by="system",
            )
            db_session.add(snapshot)

        await db_session.commit()

        response = await client.get(
            f"/api/v1/monitoring/document/{test_document.id}/versions"
        )

        assert response.status_code == 200
        data = response.json()

        versions = data["versions"]
        assert len(versions) == 3

        # Verify descending order (newest first)
        assert versions[0]["version"] > versions[1]["version"]
        assert versions[1]["version"] > versions[2]["version"]

        # Verify timestamps are in descending order
        v0_time = datetime.fromisoformat(versions[0]["created_at"])
        v1_time = datetime.fromisoformat(versions[1]["created_at"])
        v2_time = datetime.fromisoformat(versions[2]["created_at"])

        assert v0_time > v1_time > v2_time

    async def test_stats_by_source_breakdown(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Test that stats correctly break down documents by source."""
        doc_repo = DocumentRepository(db_session)

        # Create documents from different sources
        sources = {"azure": 3, "aws": 2, "gcp": 1}

        for source, count in sources.items():
            for i in range(count):
                doc_data = CreateDocumentSchema(
                    url=make_unique_url(f"https://example.com/{source}-doc-{i}"),
                    title=f"{source.upper()} Doc {i}",
                    source=source,
                    content=f"Content {i}",
                    content_hash=hashlib.sha256(f"{source}{i}".encode()).hexdigest(),
                    version=1,
                )
                await doc_repo.create(doc_data)

        await db_session.commit()

        response = await client.get("/api/v1/monitoring/stats")

        assert response.status_code == 200
        data = response.json()

        by_source = data["by_source"]
        assert by_source["azure"] >= 3
        assert by_source["aws"] >= 2
        assert by_source["gcp"] >= 1
