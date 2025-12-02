# Document Versioning System

## Overview

The versioning system tracks changes to documentation over time, enabling the system to:
- Detect when documentation has been updated
- Maintain version history
- Trigger automatic re-processing of changed documents
- Support temporal queries (e.g., "what did this look like last month?")

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                  VERSIONING WORKFLOW                          │
└──────────────────────────────────────────────────────────────┘
                              │
                              ▼
         ┌────────────────────────────────────┐
         │   1. Document Fetched              │
         │   • Git SHA captured               │
         │   • Content hash computed          │
         └────────────────────────────────────┘
                              │
                              ▼
         ┌────────────────────────────────────┐
         │   2. Compare with Existing         │
         │   • Check git SHA                  │
         │   • Check content hash             │
         └────────────────────────────────────┘
                              │
                 ┌────────────┴────────────┐
                 ▼                         ▼
         ┌──────────────┐          ┌──────────────┐
         │  Unchanged   │          │   Changed    │
         └──────────────┘          └──────────────┘
                 │                         │
                 ▼                         ▼
     Update last_scraped_at     Increment version
                                 Re-process document
                                 Update search index
```

## Version Tracking Strategies

### 1. Git SHA Tracking

For GitHub-sourced documentation, the system tracks the git commit SHA:

**How It Works**:
```python
# When fetching from GitHub API
from logic.fetching.github_fetcher import GitHubDocumentFetcher

fetcher = GitHubDocumentFetcher()
result = fetcher.fetch_single_document("articles/vm.md")

# Result includes git SHA
print(result.git_sha)  # "a1b2c3d4e5f6..."
```

**Database Storage**:
```sql
-- Document model includes git_sha field
SELECT id, url, git_sha, version
FROM documents
WHERE url = 'https://docs.microsoft.com/azure/virtual-machines/';

-- Result:
-- id  | url                              | git_sha     | version
-- 123 | https://docs.microsoft.com/...   | a1b2c3d4... | 3
```

**Advantages**:
- Precise change tracking
- Links to exact GitHub commit
- Can fetch historical versions
- Official source of truth

**Limitations**:
- Only works for GitHub sources
- Requires API access

### 2. Content Hash

For all documents (including non-GitHub), SHA-256 hash of content:

**How It Works**:
```python
import hashlib

def compute_content_hash(content: str) -> str:
    """Compute SHA-256 hash of document content."""
    return hashlib.sha256(content.encode()).hexdigest()

# Example
content = "# Azure Virtual Machines\n\nThis is the content..."
hash_value = compute_content_hash(content)
print(hash_value)  # "b8f7d3e9a1c4..."
```

**Database Storage**:
```sql
-- All documents have content_hash
CREATE INDEX idx_content_hash ON documents(content_hash);

-- Find documents with specific content hash
SELECT * FROM documents WHERE content_hash = 'b8f7d3e9a1c4...';
```

**Advantages**:
- Works for any source
- Detects any content change
- Simple and reliable
- No external dependencies

**Limitations**:
- Doesn't capture structural changes (e.g., whitespace)
- No link to source control

### 3. Version Counter

Each document maintains an integer version counter:

```sql
-- Version increments on each change
UPDATE documents
SET version = version + 1,
    version_created_at = NOW()
WHERE id = 123;
```

**Version History**:
```python
# Document model tracks version lifecycle
class Document:
    version: int  # Increments on each update
    version_created_at: datetime  # When this version was created
    first_scraped_at: datetime  # Original ingestion time
    last_scraped_at: datetime  # Most recent check
    last_processed_at: datetime  # Most recent processing
```

## Change Detection Logic

The ingestion orchestrator implements intelligent change detection:

**Location**: `src/applications/ingestion/ingest_documents.py`

```python
async def _process_single_document(
    self,
    doc_data: CreateDocumentSchema,
    force_refresh: bool = False,
) -> str:
    """
    Process document and detect changes.

    Returns: "new", "updated", or "unchanged"
    """
    # Check if document exists
    existing_doc = await self.doc_repo.get_by_url(doc_data.url)

    if not existing_doc:
        # New document - create it
        await self.doc_repo.create(doc_data)
        return "new"

    # Document exists - check if content changed
    # Use git_sha for GitHub sources, content_hash for others
    content_unchanged = (
        (doc_data.git_sha and existing_doc.git_sha == doc_data.git_sha) or
        (existing_doc.content_hash == doc_data.content_hash)
    )

    if content_unchanged and not force_refresh:
        # Content unchanged - just update timestamp
        await self.doc_repo.update(
            existing_doc.id,
            {"last_scraped_at": datetime.now(UTC)}
        )
        return "unchanged"

    # Content changed - increment version and update
    await self.doc_repo.update(existing_doc.id, {
        "content": doc_data.content,
        "content_hash": doc_data.content_hash,
        "git_sha": doc_data.git_sha,
        "version": existing_doc.version + 1,
        "version_created_at": datetime.now(UTC),
        "status": "pending",  # Trigger re-processing
        "last_scraped_at": datetime.now(UTC),
    })
    return "updated"
```

## Automated Change Detection

The system includes a scheduled service for monitoring documentation changes:

**Location**: `src/applications/monitoring/change_detector.py`

### DocumentChangeDetector

Runs periodically to check for updates:

```python
from applications.monitoring.change_detector import DocumentChangeDetector
from tools.database import async_session_factory

# Initialize detector
detector = DocumentChangeDetector(
    session_factory=async_session_factory,
    check_interval_hours=24,  # Check daily
    batch_size=100,  # Check 100 docs at a time
    max_concurrent=5  # Max 5 concurrent checks
)

# Start scheduled monitoring
detector.start()

# Manually trigger check for specific source
stats = await detector.check_for_changes(source_filter="azure")
print(f"Checked: {stats['checked']}, Updated: {stats['updated']}")

# Force check specific document
await detector.force_check_document(document_id=123, session=session)
```

### How It Works

1. **Find Stale Documents**:
   ```python
   # Get documents not checked in last 24 hours
   threshold = datetime.now() - timedelta(hours=24)
   stale_docs = await doc_repo.get_stale_documents(
       threshold=threshold,
       limit=100
   )
   ```

2. **Fetch Latest Content**:
   ```python
   # Use GitHub API to get latest content
   latest_content, git_sha = await fetcher.fetch_latest_from_github(
       file_path=doc.metadata["file_path"]
   )
   ```

3. **Compare Hashes**:
   ```python
   new_hash = compute_content_hash(latest_content)

   if new_hash == doc.content_hash:
       # No change - update timestamp
       pass
   else:
       # Content changed - trigger re-indexing
       await handle_document_update(
           url=doc.url,
           new_content=latest_content,
           new_git_sha=git_sha,
           session=session
       )
   ```

### Configuration

Configure via `settings.toml`:

```toml
[monitoring]
ENABLE_CHANGE_DETECTION = true
CHECK_INTERVAL_HOURS = 24  # Check daily
BATCH_SIZE = 100  # Check 100 docs per batch
MAX_CONCURRENT_CHECKS = 5  # Parallel checks
```

## Document Update Handler

When changes are detected, the update handler coordinates re-processing:

**Location**: `src/applications/monitoring/document_updater.py`

```python
async def handle_document_update(
    url: str,
    new_content: str,
    new_git_sha: Optional[str],
    session: AsyncSession
):
    """
    Handle document update workflow.

    1. Update document in database
    2. Mark old chunks for deletion
    3. Trigger re-chunking
    4. Generate new embeddings
    5. Update search index
    """
    # Update document
    doc = await doc_repo.get_by_url(url)
    new_hash = compute_content_hash(new_content)

    await doc_repo.update(doc.id, {
        "content": new_content,
        "content_hash": new_hash,
        "git_sha": new_git_sha,
        "version": doc.version + 1,
        "version_created_at": datetime.now(UTC),
        "status": "pending",
    })

    # Delete old chunks
    await chunk_repo.delete_by_document_id(doc.id)

    # Trigger re-processing
    from applications.processing.chunk_documents import process_pending_documents

    await process_pending_documents(
        db_session=session,
        document_ids=[doc.id],
        generate_embeddings=True
    )
```

## Version History Queries

The system supports temporal queries:

### Get Document Version History
```sql
-- Not yet implemented - would require separate versions table
-- Future enhancement: Keep full version history
CREATE TABLE document_versions (
    id SERIAL PRIMARY KEY,
    document_id INTEGER REFERENCES documents(id),
    version INTEGER NOT NULL,
    content TEXT NOT NULL,
    content_hash VARCHAR(64) NOT NULL,
    git_sha VARCHAR(64),
    created_at TIMESTAMP NOT NULL
);
```

### Current Implementation
Currently, only the latest version is stored:
```python
# Get current version
doc = await doc_repo.get_by_id(document_id)
print(f"Version {doc.version} created at {doc.version_created_at}")
```

### Find Recently Updated Documents
```python
from datetime import datetime, timedelta

# Find docs updated in last 7 days
threshold = datetime.now() - timedelta(days=7)
recent_docs = await doc_repo.find_updated_since(threshold)

for doc in recent_docs:
    print(f"{doc.url} - v{doc.version} ({doc.version_created_at})")
```

### Query by Version
```python
# Find all version 3+ documents (multiple updates)
mature_docs = await doc_repo.filter(version__gte=3)
```

## Monitoring and Metrics

### Change Detection Metrics

The system logs comprehensive metrics:

```python
# Sample output from change detector
"""
================================================================================
CHANGE DETECTION SWEEP STARTED
================================================================================
Found 100 documents to check

✓ Updated: https://docs.microsoft.com/azure/vm (v2 → v3)
○ Unchanged: https://docs.microsoft.com/azure/storage
✗ Failed to check: https://docs.microsoft.com/azure/bad-link (404 error)

================================================================================
CHANGE DETECTION SWEEP COMPLETED
================================================================================
Duration: 45.23s
Checked: 100
Updated: 5
Unchanged: 90
Failed: 5
================================================================================
"""
```

### Database Metrics

Track versioning statistics:

```sql
-- Average version number (indicates update frequency)
SELECT source, AVG(version) as avg_version
FROM documents
GROUP BY source;

-- Documents with most updates
SELECT url, version, version_created_at
FROM documents
ORDER BY version DESC
LIMIT 10;

-- Update frequency by source
SELECT
    source,
    COUNT(*) FILTER (WHERE version = 1) as never_updated,
    COUNT(*) FILTER (WHERE version = 2) as updated_once,
    COUNT(*) FILTER (WHERE version >= 3) as updated_multiple
FROM documents
GROUP BY source;
```

## API Endpoints

### Trigger Manual Check
```bash
POST /api/v1/monitoring/check-changes
{
    "source": "azure",
    "force": false
}
```

### Get Change Detection Stats
```bash
GET /api/v1/monitoring/stats
```

Response:
```json
{
    "last_check": "2024-12-01T10:00:00Z",
    "checked_count": 100,
    "updated_count": 5,
    "unchanged_count": 90,
    "failed_count": 5,
    "next_check": "2024-12-02T10:00:00Z"
}
```

### Force Check Specific Document
```bash
POST /api/v1/monitoring/check-document/{document_id}
```

## Best Practices

### 1. Regular Monitoring
- Enable automated change detection
- Run daily for production docs
- Monitor failure rate

### 2. Handling Updates
- Automatically re-process changed documents
- Keep search index fresh
- Log all version changes

### 3. Performance Optimization
- Use batch processing (100 docs at a time)
- Implement exponential backoff for retries
- Cache unchanged documents

### 4. Error Handling
- Log failures with context
- Retry failed checks
- Alert on high failure rate

## Cost Considerations

### GitHub API Usage
- Each check consumes 1-2 API calls
- 100 docs = ~150 API calls
- Daily checks for 10K docs = ~15K API calls/day
- Well within 5K/hour rate limit if spread out

### Processing Costs
- Re-chunking: Minimal (<$0.01 per doc)
- Re-embedding: ~$0.10 per 1M tokens
- Re-indexing: Minimal (<$0.01 per doc)

### Storage Costs
- PostgreSQL: ~$0.02/GB/month
- Blob Storage: ~$0.02/GB/month
- Search Index: ~$75/month (Basic tier)

## Troubleshooting

### Issue: Change detection not running
```bash
# Check if enabled in config
grep ENABLE_CHANGE_DETECTION settings.toml

# Check scheduler status
GET /api/v1/monitoring/status
```

### Issue: Documents not updating despite changes
```python
# Force refresh specific document
await ingest_documents(
    source="azure",
    document_ids=["articles/vm.md"],
    force_refresh=True
)
```

### Issue: Too many false positives (unchanged docs marked as changed)
```python
# Check content normalization in hash computation
# Current: Normalizes whitespace and case
def compute_content_hash(content: str) -> str:
    normalized = content.strip().lower()
    return hashlib.sha256(normalized.encode()).hexdigest()
```

## Future Enhancements

### Full Version History
- Store all versions in separate table
- Enable rollback to previous versions
- Support "diff" between versions

### Smart Change Detection
- Detect structural vs content changes
- Ignore insignificant changes (typos, formatting)
- Prioritize important sections

### Change Notifications
- Webhook integration
- Slack/Teams notifications
- Email digests for major changes

## Related Documentation

- [Data Ingestion](data-ingestion.md) - How documents are initially ingested
- [Multi-Agent System](multi-agent-system.md) - How fresh docs improve answers
- [Document Search Tool](document-search-tool.md) - Searching across versions
