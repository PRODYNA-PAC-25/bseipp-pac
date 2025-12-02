# Data Ingestion Pipeline

## Overview

The data ingestion pipeline is responsible for fetching, processing, and storing documentation from multiple cloud providers (Azure, AWS, GCP) into the system. It supports both bulk initial ingestion and incremental updates.

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                    INGESTION WORKFLOW                         │
└──────────────────────────────────────────────────────────────┘
                              │
                              ▼
         ┌────────────────────────────────────┐
         │   1. Document Fetching             │
         │   • GitHub API (incremental)       │
         │   • Git Clone (bulk)               │
         └────────────────────────────────────┘
                              │
                              ▼
         ┌────────────────────────────────────┐
         │   2. Change Detection              │
         │   • Git SHA comparison             │
         │   • Content hash comparison        │
         │   • Version tracking               │
         └────────────────────────────────────┘
                              │
                              ▼
         ┌────────────────────────────────────┐
         │   3. Database Storage              │
         │   • Store raw content              │
         │   • Update metadata                │
         │   • Track version history          │
         └────────────────────────────────────┘
                              │
                              ▼
         ┌────────────────────────────────────┐
         │   4. Processing (Optional)         │
         │   • Chunking                       │
         │   • Embedding generation           │
         │   • Index creation                 │
         └────────────────────────────────────┘
```

## Components

### 1. Document Fetchers

The system supports two fetching strategies, each optimized for different use cases:

#### GitHub API Fetcher
**Location**: `src/logic/fetching/github_fetcher.py`

**Best For**:
- Incremental updates
- Fetching specific documents
- When you need git SHA tracking
- API rate limits allow (5000 requests/hour)

**How It Works**:
```python
from logic.fetching.github_fetcher import get_github_fetcher_for_source

# Get fetcher for a source
fetcher = get_github_fetcher_for_source("azure")

# Fetch all documents
results = fetcher.fetch_documents(limit=100)

# Fetch specific document
result = fetcher.fetch_single_document("articles/virtual-machines.md")
```

**Advantages**:
- Precise change tracking via git SHA
- Lower bandwidth usage
- Can fetch individual files
- Access to GitHub metadata

**Limitations**:
- API rate limits (5000/hour)
- Slower for bulk ingestion
- Requires GitHub token

#### Git Clone Fetcher
**Location**: `src/logic/fetching/git_repo_fetcher.py`

**Best For**:
- Initial bulk ingestion
- Large documentation repositories
- When speed is priority
- Offline processing

**How It Works**:
```python
from logic.fetching.git_repo_fetcher import get_git_fetcher_for_source

# Get fetcher for a source
fetcher = get_git_fetcher_for_source("aws")

# Fetch all documents (clones entire repo)
results = fetcher.fetch_documents()
```

**Advantages**:
- Very fast for bulk operations
- No API rate limits
- Works offline after initial clone
- Can process entire repos

**Limitations**:
- Higher bandwidth for initial clone
- Less granular control
- Requires disk space for clones

### 2. Document Ingestion Orchestrator

**Location**: `src/applications/ingestion/ingest_documents.py`

The orchestrator coordinates the entire ingestion workflow:

```python
from applications.ingestion.ingest_documents import ingest_documents
from tools.database import get_async_session

# Initial bulk ingestion (fast)
async with get_async_session() as session:
    stats = await ingest_documents(
        db_session=session,
        source="azure",
        use_bulk_clone=True,
        process_immediately=True,
        generate_embeddings=True
    )
    print(f"Ingested: {stats['new']} new, {stats['updated']} updated")

# Incremental update (API-based)
async with get_async_session() as session:
    stats = await ingest_documents(
        db_session=session,
        source="azure",
        use_bulk_clone=False,  # Use GitHub API
        process_immediately=True
    )
```

**Key Parameters**:
- `source`: Which documentation to ingest (`"azure"`, `"aws"`, `"gcp"`)
- `document_ids`: Optional list of specific documents to fetch
- `force_refresh`: Force re-ingestion even if content unchanged
- `limit`: Maximum documents to process (for testing)
- `use_bulk_clone`: `True` for git clone, `False` for GitHub API
- `process_immediately`: Auto-process (chunk + embed) new documents
- `generate_embeddings`: Whether to generate embeddings

### 3. Change Detection

The system uses multiple strategies to detect document changes:

#### Git SHA Tracking
For GitHub sources, the system tracks the git commit SHA:
```python
# Document model includes git_sha field
existing_doc.git_sha == new_doc.git_sha  # No change if equal
```

#### Content Hash
For all sources, SHA-256 hash of content:
```python
import hashlib

content_hash = hashlib.sha256(content.encode()).hexdigest()
```

**Change Detection Logic**:
```python
# Check if content changed
content_unchanged = (
    (doc_data.git_sha and existing_doc.git_sha == doc_data.git_sha) or
    (existing_doc.content_hash == doc_data.content_hash)
)

if content_unchanged and not force_refresh:
    # Only update last_scraped_at timestamp
    return "unchanged"
else:
    # Content changed - increment version and update
    version = existing_doc.version + 1
    return "updated"
```

## Database Schema

Documents are stored in PostgreSQL with the following structure:

```sql
CREATE TABLE documents (
    id SERIAL PRIMARY KEY,
    url VARCHAR(2048) UNIQUE NOT NULL,
    title VARCHAR(512) NOT NULL,
    source VARCHAR(128) NOT NULL,

    -- Content
    content TEXT NOT NULL,
    content_type VARCHAR(32) DEFAULT 'html',

    -- Versioning
    content_hash VARCHAR(64) NOT NULL,
    git_sha VARCHAR(64),
    version INTEGER DEFAULT 1,
    version_created_at TIMESTAMP NOT NULL,

    -- Metadata
    metadata JSONB,

    -- Processing status
    status VARCHAR(32) DEFAULT 'pending',

    -- Timestamps
    first_scraped_at TIMESTAMP NOT NULL,
    last_scraped_at TIMESTAMP,
    last_processed_at TIMESTAMP,

    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL
);

-- Indexes for performance
CREATE INDEX idx_source_status ON documents(source, status);
CREATE INDEX idx_content_hash ON documents(content_hash);
CREATE INDEX idx_git_sha ON documents(git_sha);
CREATE INDEX idx_last_scraped_at ON documents(last_scraped_at);
```

## Supported Sources

### Azure Documentation
- **Repository**: `MicrosoftDocs/azure-docs`
- **Content Type**: Markdown
- **Typical Size**: ~50,000 documents
- **Update Frequency**: Daily

### AWS Documentation
The system supports 30+ AWS service repositories:
- **Core Services**: EC2, S3, Lambda, RDS, DynamoDB
- **Networking**: VPC, CloudFront, Route53
- **Security**: IAM, KMS, Secrets Manager
- **Infrastructure**: CloudFormation, CDK
- **Content Type**: Markdown, AsciiDoc
- **Typical Size**: ~5,000-10,000 documents per service

### GCP Documentation
- **Repository**: Configurable
- **Content Type**: Markdown
- **Status**: Supported, configuration required

## Processing Pipeline

After ingestion, documents can be automatically processed:

### 1. Chunking
**Location**: `src/applications/processing/chunk_documents.py`

Documents are split into semantically meaningful chunks:
```python
from applications.processing.chunk_documents import process_pending_documents

stats = await process_pending_documents(
    db_session=session,
    limit=100,
    generate_embeddings=True
)
```

**Chunking Strategy**:
- Markdown-aware splitting
- Preserves heading hierarchy
- Configurable chunk size (default: 1500 tokens)
- Overlap between chunks (default: 200 tokens)

### 2. Embedding Generation
**Location**: `src/logic/embedding/`

Generate vector embeddings for semantic search:
- **Model**: Azure OpenAI `text-embedding-ada-002`
- **Dimensions**: 1536
- **Batch Size**: 16 documents
- **Cost**: ~$0.10 per 1M tokens

### 3. Indexing
**Location**: `src/applications/indexing/index_chunks.py`

Store chunks in Azure AI Search for hybrid retrieval:
- Vector search (cosine similarity)
- Keyword search (BM25)
- Metadata filtering

## Configuration

Configuration is managed via `settings.toml` and environment variables:

```toml
[ingestion]
# GitHub API settings
github_token = "${GITHUB_TOKEN}"
github_api_version = "2022-11-28"

# Fetching settings
default_branch = "main"
fetch_timeout_seconds = 30
max_retries = 3

# Processing settings
auto_process_on_ingest = false
chunk_size = 1500
chunk_overlap = 200

[ingestion.sources.azure]
enabled = true
owner = "MicrosoftDocs"
repo = "azure-docs"
paths = ["articles/**/*.md"]

[ingestion.sources.aws]
enabled = true
repositories = [
    "awsdocs/amazon-ec2-user-guide",
    "awsdocs/aws-lambda-developer-guide",
    # ... 30+ more
]
```

## API Usage

The ingestion system is exposed via FastAPI endpoints:

### Trigger Ingestion
```bash
POST /api/v1/ingestion/ingest
{
    "source": "azure",
    "use_bulk_clone": false,
    "process_immediately": true,
    "limit": 100
}
```

### Check Ingestion Status
```bash
GET /api/v1/ingestion/stats
```

Response:
```json
{
    "azure": {
        "total": 5000,
        "pending": 0,
        "processed": 5000,
        "failed": 0
    },
    "aws": {
        "total": 15000,
        "pending": 100,
        "processed": 14900,
        "failed": 0
    }
}
```

## Best Practices

### Initial Setup
1. **Use bulk clone for first ingestion**:
   ```python
   await ingest_documents(source="azure", use_bulk_clone=True)
   ```

2. **Process in batches**:
   ```python
   await ingest_documents(source="azure", limit=1000, process_immediately=True)
   ```

3. **Monitor progress** via logs and API

### Ongoing Updates
1. **Use GitHub API for incremental updates**:
   ```python
   await ingest_documents(source="azure", use_bulk_clone=False)
   ```

2. **Schedule regular checks** (see `versioning.md`)

3. **Process immediately** for fresh content:
   ```python
   await ingest_documents(
       source="azure",
       use_bulk_clone=False,
       process_immediately=True
   )
   ```

### Error Handling
- Failed documents are logged with full stack traces
- Status is set to `"failed"` in database
- Can re-trigger ingestion with `force_refresh=True`
- Automatic retry logic with exponential backoff

## Performance Considerations

### GitHub API Rate Limits
- **Authenticated**: 5,000 requests/hour
- **Unauthenticated**: 60 requests/hour
- Monitor via response headers:
  ```python
  X-RateLimit-Remaining: 4999
  X-RateLimit-Reset: 1640000000
  ```

### Disk Space
- Git clones require temporary storage
- Azure docs: ~2GB
- AWS docs (all services): ~5GB
- Clean up clones after ingestion

### Processing Time
- **Bulk ingestion** (git clone): 5-10 minutes for 10K docs
- **API ingestion**: 30-60 seconds per 100 docs
- **Chunking**: 1-2 seconds per document
- **Embedding generation**: 0.1 seconds per chunk

### Cost Estimates
- **GitHub API**: Free (up to rate limits)
- **Embeddings**: ~$0.10 per 1M tokens (~$5 for 50K docs)
- **Storage**: ~$0.01/GB/month (PostgreSQL + Blob)

## Troubleshooting

### Common Issues

**Issue**: API rate limit exceeded
```
Solution: Switch to bulk clone or wait for rate limit reset
await ingest_documents(source="azure", use_bulk_clone=True)
```

**Issue**: Document content unchanged but needs reprocessing
```python
Solution: Use force_refresh
await ingest_documents(source="azure", force_refresh=True)
```

**Issue**: Ingestion fails for specific documents
```
Solution: Check logs for specific errors, validate document format
# Re-ingest specific documents
await ingest_documents(
    source="azure",
    document_ids=["articles/problematic-doc.md"],
    force_refresh=True
)
```

**Issue**: Out of disk space during git clone
```
Solution: Increase disk space or use selective paths in config
[ingestion.sources.azure]
paths = ["articles/compute/**/*.md"]  # Only compute docs
```

## Related Documentation

- [Versioning System](versioning.md) - How document versions are tracked
- [Multi-Agent System](multi-agent-system.md) - How ingested docs are used
- [Document Search Tool](document-search-tool.md) - How to query ingested docs
- [Reranker](reranker.md) - How search results are improved
