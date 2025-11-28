# Documentation Versioning & Re-indexing Strategy

**Version**: 1.0
**Last Updated**: 2025-11-28

## Overview

This document describes the versioning and automated re-indexing strategy for the PAC (Playbook AI Co-Creator) documentation system. The system tracks changes to source documentation and automatically re-processes content when updates are detected.

## Architecture Components

### 1. Version Tracking Schema

Each document in the database maintains versioning metadata:

```python
class Document(BaseModel):
    # Versioning fields
    content_hash: str           # SHA-256 hash for change detection
    git_sha: Optional[str]      # Git commit SHA from source
    version: int                # Incremental version number
    last_scraped_at: datetime   # Last fetch timestamp
    last_processed_at: datetime # Last processing timestamp
    status: str                 # pending, processing, processed, failed
```

**Key Fields:**
- **`content_hash`**: SHA-256 hash of normalized content (whitespace-trimmed, lowercased)
- **`git_sha`**: GitHub commit SHA for GitHub-sourced docs (enables Git-level tracking)
- **`version`**: Integer counter that increments with each content change
- **`last_scraped_at`**: When the document was last fetched from source
- **`last_processed_at`**: When chunks were last generated and indexed

### 2. Change Detection Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                    Scheduled Change Detection                    │
└─────────────────────────────────────────────────────────────────┘
                               │
                               ▼
                    ┌──────────────────────┐
                    │  Fetch Latest Docs   │
                    │  from Sources        │
                    └──────────────────────┘
                               │
                               ▼
                    ┌──────────────────────┐
                    │  Compute Content     │
                    │  Hash (SHA-256)      │
                    └──────────────────────┘
                               │
                               ▼
                    ┌──────────────────────┐
                    │  Query DB for        │
                    │  Existing Document   │
                    │  by URL              │
                    └──────────────────────┘
                               │
                ┌──────────────┴──────────────┐
                ▼                             ▼
        ┌───────────────┐           ┌────────────────┐
        │  Hash Match   │           │  Hash Changed  │
        │  (No Change)  │           │  (Update)      │
        └───────────────┘           └────────────────┘
                │                             │
                ▼                             ▼
        ┌───────────────┐           ┌────────────────┐
        │  Skip Update  │           │  Trigger       │
        │  (Log Event)  │           │  Re-indexing   │
        └───────────────┘           └────────────────┘
```

### 3. Re-indexing Workflow

When a content change is detected:

```python
async def handle_document_update(
    url: str,
    new_content: str,
    new_git_sha: Optional[str],
    session: AsyncSession
):
    """
    Handle document update when content has changed.

    Steps:
    1. Increment version number
    2. Update content and metadata
    3. Delete old chunks from database
    4. Delete old vectors from Azure Search
    5. Re-chunk the new content
    6. Generate new embeddings
    7. Index new chunks
    8. Update document status
    """
    doc_repo = DocumentRepository(session)
    chunk_repo = ChunkRepository(session)

    # 1. Get existing document
    existing_doc = await doc_repo.get_by_url(url)

    if not existing_doc:
        # New document - create it
        await create_new_document(url, new_content, new_git_sha, session)
        return

    # 2. Compute new hash
    new_hash = hashlib.sha256(new_content.encode()).hexdigest()

    # 3. Check if content changed
    if new_hash == existing_doc.content_hash:
        logger.info(f"No change detected for {url}")
        await doc_repo.update(existing_doc.id, {
            "last_scraped_at": datetime.utcnow()
        })
        return

    logger.info(
        f"Content changed for {url} "
        f"(v{existing_doc.version} -> v{existing_doc.version + 1})"
    )

    # 4. Mark document as processing
    await doc_repo.update(existing_doc.id, {
        "status": "processing",
        "version": existing_doc.version + 1,
        "content": new_content,
        "content_hash": new_hash,
        "git_sha": new_git_sha,
        "last_scraped_at": datetime.utcnow()
    })

    # 5. Delete old chunks from database
    old_chunks = await chunk_repo.get_by_document_id(existing_doc.id)
    old_chunk_ids = [chunk.id for chunk in old_chunks]

    await chunk_repo.delete_by_document_id(existing_doc.id)
    logger.info(f"Deleted {len(old_chunk_ids)} old chunks from database")

    # 6. Delete old vectors from Azure Search
    search_repo = SearchRepository()
    await search_repo.delete_chunks(old_chunk_ids)
    logger.info(f"Deleted {len(old_chunk_ids)} vectors from Azure Search")

    # 7. Re-chunk and re-index
    try:
        await process_document(existing_doc.id, session)

        # 8. Mark as processed
        await doc_repo.update(existing_doc.id, {
            "status": "processed",
            "last_processed_at": datetime.utcnow()
        })

        logger.info(f"Successfully re-indexed {url} (v{existing_doc.version})")

    except Exception as e:
        # Mark as failed
        await doc_repo.update(existing_doc.id, {"status": "failed"})
        logger.error(f"Failed to re-index {url}: {e}")
        raise
```

### 4. Scheduled Change Detection Job

```python
# applications/monitoring/change_detector.py

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from datetime import datetime
import asyncio

class DocumentChangeDetector:
    """
    Scheduled service to detect documentation changes.

    Runs periodically to check for updates in documentation sources
    and triggers re-indexing when changes are detected.
    """

    def __init__(
        self,
        session_factory,
        check_interval_hours: int = 24
    ):
        self.session_factory = session_factory
        self.scheduler = AsyncIOScheduler()
        self.check_interval_hours = check_interval_hours

    def start(self):
        """Start the scheduled change detection job."""
        self.scheduler.add_job(
            self.check_for_changes,
            'interval',
            hours=self.check_interval_hours,
            id='doc_change_detector',
            name='Documentation Change Detector'
        )
        self.scheduler.start()
        logger.info(
            f"Started change detector "
            f"(checking every {self.check_interval_hours} hours)"
        )

    async def check_for_changes(self):
        """Check all documentation sources for changes."""
        logger.info("Starting change detection sweep...")

        async with self.session_factory() as session:
            doc_repo = DocumentRepository(session)

            # Get all documents that haven't been checked recently
            threshold = datetime.utcnow() - timedelta(
                hours=self.check_interval_hours
            )
            docs_to_check = await doc_repo.get_stale_documents(threshold)

            logger.info(f"Found {len(docs_to_check)} documents to check")

            # Check each source
            sources = {
                'azure': self._check_azure_docs,
                'aws': self._check_aws_docs,
                'gcp': self._check_gcp_docs
            }

            stats = {
                'checked': 0,
                'updated': 0,
                'failed': 0,
                'unchanged': 0
            }

            for doc in docs_to_check:
                source = doc.source
                if source not in sources:
                    logger.warning(f"Unknown source: {source}")
                    continue

                try:
                    changed = await sources[source](doc, session)
                    stats['checked'] += 1

                    if changed:
                        stats['updated'] += 1
                    else:
                        stats['unchanged'] += 1

                except Exception as e:
                    stats['failed'] += 1
                    logger.error(f"Failed to check {doc.url}: {e}")

            await session.commit()

            logger.info(
                f"Change detection complete: "
                f"{stats['checked']} checked, "
                f"{stats['updated']} updated, "
                f"{stats['unchanged']} unchanged, "
                f"{stats['failed']} failed"
            )

    async def _check_azure_docs(
        self,
        doc: Document,
        session: AsyncSession
    ) -> bool:
        """
        Check if Azure documentation has changed.

        Uses GitHub API to fetch latest content and compare.

        Returns:
            bool: True if content changed and re-indexing triggered
        """
        fetcher = GithubFetcher()

        # Extract file path from URL
        # Example: https://docs.microsoft.com/azure/virtual-machines/...
        file_path = extract_file_path_from_url(doc.url)

        # Fetch latest content from GitHub
        latest_content, git_sha = await fetcher.fetch_file(
            owner="MicrosoftDocs",
            repo="azure-docs",
            file_path=file_path
        )

        # Trigger re-indexing if changed
        if latest_content:
            return await handle_document_update(
                url=doc.url,
                new_content=latest_content,
                new_git_sha=git_sha,
                session=session
            )

        return False

    async def _check_aws_docs(
        self,
        doc: Document,
        session: AsyncSession
    ) -> bool:
        """Check if AWS documentation has changed."""
        # Similar implementation for AWS docs
        pass

    async def _check_gcp_docs(
        self,
        doc: Document,
        session: AsyncSession
    ) -> bool:
        """Check if GCP documentation has changed."""
        # Similar implementation for GCP docs
        pass
```

### 5. Integration with FastAPI

```python
# services/main.py

from applications.monitoring.change_detector import DocumentChangeDetector

@app.on_event("startup")
async def start_change_detector():
    """Start the change detection service on application startup."""

    if settings.monitoring.ENABLE_CHANGE_DETECTION:
        detector = DocumentChangeDetector(
            session_factory=get_session,
            check_interval_hours=settings.monitoring.CHECK_INTERVAL_HOURS
        )
        detector.start()

        logger.info("Change detection service started")
```

### 6. API Endpoints for Manual Triggering

```python
# services/api/v1/monitoring.py

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/monitoring", tags=["monitoring"])

@router.post("/check-changes")
async def trigger_change_check(
    source: Optional[str] = None,
    session: AsyncSession = Depends(get_session)
):
    """
    Manually trigger change detection for all or specific sources.

    Args:
        source: Optional source filter (azure, aws, gcp)
    """
    detector = DocumentChangeDetector(session)
    stats = await detector.check_for_changes(source_filter=source)

    return {
        "status": "completed",
        "stats": stats
    }

@router.post("/reindex/{document_id}")
async def force_reindex_document(
    document_id: int,
    session: AsyncSession = Depends(get_session)
):
    """
    Force re-indexing of a specific document regardless of changes.

    Useful for:
    - Manual updates
    - Fixing processing errors
    - Testing re-indexing logic
    """
    doc_repo = DocumentRepository(session)
    doc = await doc_repo.get_by_id(document_id)

    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Force re-process
    await handle_document_update(
        url=doc.url,
        new_content=doc.content,
        new_git_sha=doc.git_sha,
        session=session
    )

    return {
        "status": "reindexing",
        "document_id": document_id,
        "url": doc.url
    }
```

## Historical Version Storage

### Option 1: Full Version History Table

```python
class DocumentVersion(BaseModel):
    """Historical versions of documents."""

    __tablename__ = "document_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"))
    version: Mapped[int]
    content: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str]
    git_sha: Mapped[Optional[str]]
    created_at: Mapped[datetime]

    # What changed in this version
    change_summary: Mapped[Optional[str]]
    change_type: Mapped[str]  # 'content', 'metadata', 'structure'
```

**Pros:**
- Complete audit trail
- Can compare any two versions
- Rollback capability

**Cons:**
- Storage intensive
- Requires archival strategy for old versions

### Option 2: Change Log Only

```python
class DocumentChangeLog(BaseModel):
    """Log of document changes without full content."""

    __tablename__ = "document_change_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"))
    old_version: Mapped[int]
    new_version: Mapped[int]
    old_content_hash: Mapped[str]
    new_content_hash: Mapped[str]
    changed_at: Mapped[datetime]

    # Summary of changes
    lines_added: Mapped[int]
    lines_removed: Mapped[int]
    change_percentage: Mapped[float]  # % of content changed

    # Re-indexing metadata
    chunks_deleted: Mapped[int]
    chunks_created: Mapped[int]
    reindex_duration_seconds: Mapped[float]
```

**Pros:**
- Lightweight
- Still provides audit trail
- Performance metrics

**Cons:**
- Can't recover old versions
- Limited comparison capability

### Recommended Approach

**Hybrid Strategy:**
1. **Keep last 3 versions** in `document_versions` table
2. **Log all changes** in `document_change_log` table
3. **Archive old versions** to Azure Blob Storage (cold tier)

```python
# Configuration
KEEP_VERSIONS = 3  # Keep last 3 versions in DB
ARCHIVE_TO_BLOB = True  # Archive older versions to blob storage
ARCHIVE_AFTER_DAYS = 90  # Archive versions older than 90 days
```

## Monitoring & Alerting

### Key Metrics to Track

```python
# Prometheus metrics
change_detection_runs = Counter(
    'change_detection_runs_total',
    'Total number of change detection runs'
)

documents_updated = Counter(
    'documents_updated_total',
    'Total number of documents updated',
    ['source']
)

reindex_duration = Histogram(
    'reindex_duration_seconds',
    'Time taken to re-index a document',
    ['source']
)

reindex_failures = Counter(
    'reindex_failures_total',
    'Total number of re-indexing failures',
    ['source', 'error_type']
)
```

### Alert Conditions

1. **High Failure Rate**: > 10% of re-indexing operations fail
2. **Stale Content**: Documents not checked in > 48 hours
3. **Long Processing Time**: Re-indexing takes > 5 minutes per document
4. **Large Changes**: > 50% content change detected (possible data corruption)

## Configuration

```toml
# settings.toml

[default.monitoring]
ENABLE_CHANGE_DETECTION = true
CHECK_INTERVAL_HOURS = 24
BATCH_SIZE = 100  # Documents to check per batch
MAX_CONCURRENT_CHECKS = 10

[default.versioning]
KEEP_VERSIONS = 3
ARCHIVE_TO_BLOB = true
ARCHIVE_AFTER_DAYS = 90
ENABLE_CHANGE_LOG = true

[production.monitoring]
CHECK_INTERVAL_HOURS = 12  # More frequent in production
ALERT_ON_FAILURE_RATE = 0.10  # Alert if > 10% fail
```

## Deployment Considerations

### For Development
- Manual triggering via API endpoints
- Longer check intervals (24 hours)
- No archival to blob storage

### For Production
- Automated scheduling (12-hour intervals)
- Monitoring and alerting enabled
- Blob storage archival for old versions
- Rate limiting to avoid overwhelming sources

## Testing Strategy

```python
# tests/integration/applications/monitoring/test_change_detector.py

class TestChangeDetector:
    """Test suite for change detection and re-indexing."""

    async def test_detect_content_change(self):
        """Test that content changes are detected correctly."""
        # Create initial document
        # Modify content
        # Verify change detected and version incremented
        pass

    async def test_no_change_detection(self):
        """Test that unchanged content is handled efficiently."""
        # Fetch same content twice
        # Verify no re-indexing triggered
        pass

    async def test_reindex_workflow(self):
        """Test complete re-indexing workflow."""
        # Modify document
        # Verify old chunks deleted
        # Verify new chunks created
        # Verify search index updated
        pass

    async def test_version_history(self):
        """Test version history is maintained correctly."""
        # Create document with 5 updates
        # Verify version numbers increment
        # Verify old versions archived
        pass
```

## Summary

This versioning strategy provides:

1. ✅ **Automated change detection** via scheduled jobs
2. ✅ **Intelligent re-indexing** only when content changes
3. ✅ **Version tracking** with content hashing and Git SHA
4. ✅ **Historical audit trail** with configurable retention
5. ✅ **Monitoring and alerting** for production reliability
6. ✅ **Manual controls** for testing and troubleshooting

The system balances **accuracy** (detecting all changes) with **efficiency** (avoiding unnecessary re-processing) while providing **observability** into the documentation lifecycle.
