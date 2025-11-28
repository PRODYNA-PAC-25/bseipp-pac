# Bulk Ingestion Guide

Complete guide to ingesting documentation at scale using the `bulk_ingest.py` script.

## Overview

The bulk ingestion script provides a robust, resumable workflow for:
1. **Fetching** documentation from Git repositories
2. **Storing** documents in PostgreSQL with deduplication
3. **Processing** documents into semantic chunks
4. **Generating** embeddings using Azure OpenAI
5. **Indexing** chunks in Azure AI Search

## Quick Start

###Basic Usage

```bash
# Fetch and store 100 documents (no processing)
ENV_FOR_DYNACONF=local poetry run python scripts/bulk_ingest.py \
  --source azure \
  --limit 100

# Complete pipeline: fetch + chunk + embed + index
ENV_FOR_DYNACONF=local poetry run python scripts/bulk_ingest.py \
  --source azure \
  --limit 100 \
  --process

# Process documents already in database
ENV_FOR_DYNACONF=local poetry run python scripts/bulk_ingest.py \
  --source azure \
  --process-only
```

## Command-Line Options

### Source Selection

```bash
--source SOURCE    # Required: 'azure', 'aws', 'gcp'
```

**Supported Sources**:
- `azure`: Microsoft Azure documentation
- `aws`: Amazon Web Services documentation (coming soon)
- `gcp`: Google Cloud Platform documentation (coming soon)

### Pipeline Control

```bash
--process          # Chunk, embed, and index after fetching
--process-only     # Skip fetch, process existing documents
--clean            # Delete all documents before starting
```

**Workflow Examples**:

```bash
# Fetch only (fast, no costs)
python scripts/bulk_ingest.py --source azure

# Fetch + process (complete pipeline)
python scripts/bulk_ingest.py --source azure --process

# Process existing documents (skip fetch phase)
python scripts/bulk_ingest.py --source azure --process-only

# Clean slate (useful for testing)
python scripts/bulk_ingest.py --source azure --clean --limit 10 --process
```

### Limits and Filters

```bash
--limit N          # Process only first N documents
--force            # Force refresh even if content unchanged
```

**Examples**:

```bash
# Test with 10 documents
python scripts/bulk_ingest.py --source azure --limit 10 --process

# Force reprocess all documents
python scripts/bulk_ingest.py --source azure --force --process
```

### Fetching Strategy

```bash
--incremental      # Use GitHub API instead of git clone
```

**Git Clone (Default)**:
- Pros: Fast for bulk ingestion, handles large repos
- Cons: Requires disk space, clones entire repo
- Use when: Initial ingestion, full refresh

**GitHub API** (`--incremental`):
- Pros: No disk usage, faster for small updates
- Cons: API rate limits, slower for bulk
- Use when: Incremental updates, CI/CD

**Example**:

```bash
# Initial ingestion (git clone)
python scripts/bulk_ingest.py --source azure --limit 1000 --process

# Daily updates (GitHub API)
python scripts/bulk_ingest.py --source azure --incremental --process
```

### Resumability

```bash
--resume           # Resume from last checkpoint
```

**How It Works**:
- State saved to `.ingestion_state.json` every 10 documents
- Tracks processed URLs to avoid duplicates
- Automatically resumes on interruption

**Example**:

```bash
# Start ingestion
python scripts/bulk_ingest.py --source azure --limit 1000 --process

# ... interrupted with Ctrl+C ...

# Resume from checkpoint
python scripts/bulk_ingest.py --source azure --resume --process
```

### Output Control

```bash
-v, --verbose      # Increase verbosity (DEBUG logs)
--log-file FILE    # Write logs to file
--no-progress      # Disable progress bars
--dry-run          # Preview without executing
```

**Examples**:

```bash
# Verbose output with DEBUG logs
python scripts/bulk_ingest.py --source azure --process -v

# Log to file
python scripts/bulk_ingest.py --source azure --process --log-file ingestion.log

# Dry run to preview
python scripts/bulk_ingest.py --source azure --limit 100 --dry-run
```

## Ingestion Workflow

### Phase 1: Fetch and Store

```
┌──────────────────┐
│   Git Clone      │  Clone repo with sparse checkout
│   (2-3 minutes)  │  → Read markdown files
└────────┬─────────┘  → Parse frontmatter
         │            → Generate content hash
         ▼
┌──────────────────┐
│   Deduplication  │  Check URL + content hash
│                  │  → New: Insert
└────────┬─────────┘  → Changed: Update + mark pending
         │            → Unchanged: Skip
         ▼
┌──────────────────┐
│   Database       │  Store in 'documents' table
│   (PostgreSQL)   │  Status: 'pending'
└──────────────────┘
```

**What Happens**:
1. Repository cloned to temporary directory
2. Files read and parsed (UTF-8/UTF-16 support)
3. Document URL + hash checked against database
4. New/changed documents inserted/updated
5. Transaction committed
6. Statistics returned

**Output**:
```
Cloning azure documentation repository...
✓ Repository cloned and files discovered
Now processing and storing documents in database...

Phase 1: Fetching documents
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 100/100 documents

Statistics:
  Documents fetched: 100
  New: 85
  Updated: 12
  Unchanged: 3
```

### Phase 2: Process Documents

```
┌──────────────────┐
│   Chunking       │  Markdown-aware heading-based
│   (750 tokens,   │  → Parse heading hierarchy
│    125 overlap)  │  → Greedily pack sections
└────────┬─────────┘  → Add overlap
         │            → Store chunk metadata
         ▼
┌──────────────────┐
│   Embedding      │  Azure OpenAI text-embedding-ada-002
│   Generation     │  → Batch 100 chunks
│                  │  → 1536-dim vectors
└────────┬─────────┘  → Update database
         │
         ▼
┌──────────────────┐
│   Indexing       │  Azure AI Search
│   (Azure Search) │  → Batch 100 chunks
│                  │  → Upsert documents
└──────────────────┘  → Update indexed_at timestamp
```

**What Happens**:
1. Get documents with `status='pending'`
2. For each document:
   - Chunk into 750-token pieces
   - Generate embeddings (batch API calls)
   - Upload to Azure AI Search
   - Update status to 'processed'
3. Commit transaction after each document
4. Statistics accumulated

**Output**:
```
Phase 2: Processing documents
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 100/100 documents

Statistics:
  Documents processed: 100
  Chunks created: 873
  Embeddings generated: 873
  Indexed: 873 chunks
  Failed: 0
  Duration: 15.3 minutes
  Estimated cost: $1.34
```

## Performance Tuning

### Batch Sizes

**Embedding Generation**:
```python
# In settings.toml
[default.embedding]
batch_size = 100  # Process 100 chunks at once

# Or in code
index_result = await indexing_orchestrator.index_chunks_by_ids(
    chunk_ids=chunk_ids,
    batch_size=100,  # Adjust for rate limits
)
```

**Search Index Upload**:
```python
# Azure AI Search batch limit: 1000 documents
upload_result = await search_repo.index_chunks(
    chunk_ids=chunk_ids,
    batch_size=100,  # Conservative, can go higher
)
```

### Concurrency

**Database Connections**:
```toml
# settings.toml
[default.database]
pool_size = 10        # Connection pool size
max_overflow = 20     # Additional connections when pool exhausted
```

**Rate Limits**:
- Azure OpenAI: Varies by deployment (check quotas)
- GitHub API: 5000 requests/hour (authenticated)
- Azure AI Search: 1000 documents/batch, rate limited

**Recommendation**: Start conservative, monitor errors, increase gradually

### Memory Usage

**Git Clone**:
- Sparse checkout: ~500MB for Azure docs
- Temporary files cleaned after processing

**Database**:
- Connection pooling reuses connections
- Async operations don't block

**Embeddings**:
- Batch processing keeps memory bounded
- Vectors stored in database, not held in memory

## Cost Estimation

### Embedding Costs

**Azure OpenAI text-embedding-ada-002**:
- $0.0001 per 1K tokens
- 1536 dimensions per embedding

**Calculation**:
```python
# Average document: 10 chunks × 750 tokens = 7,500 tokens
# Cost per document: 7,500 / 1000 × $0.0001 = $0.00075

# 1,000 documents:
# → 10,000 chunks
# → 7,500,000 tokens
# → $0.75

# 10,000 documents:
# → 100,000 chunks
# → 75,000,000 tokens
# → $7.50
```

**Actual Costs** (Azure docs sample):
- 100 documents: ~$0.13
- 1,000 documents: ~$1.30
- 10,000 documents: ~$13.00

### Azure AI Search Costs

**Free Tier**:
- 50MB storage
- ~5,000 chunks

**Basic Tier** ($75/month):
- 2GB storage
- ~200,000 chunks
- Recommended for development

**Standard S1** ($250/month):
- 25GB storage
- ~2.5M chunks
- Recommended for production

### Total Cost Example

**Ingest 10,000 Azure docs**:
- Embeddings: $13.00 (one-time)
- Search tier: $75-250/month (ongoing)
- Database: Free (local) or ~$20/month (Azure PostgreSQL)

**Total first month**: ~$88-283
**Ongoing monthly**: ~$75-250

## Monitoring and Debugging

### Progress Tracking

```
Phase 1: Fetching documents
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 100/100 documents [02:15<00:00, 1.35s/doc]

Phase 2: Processing documents
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 100/100 documents [15:30<00:00, 9.30s/doc]
```

**What to Watch**:
- Document processing rate (should be 1-2 docs/sec)
- Chunk creation rate (should be 10-20 chunks/sec)
- Embedding generation (should be 50-100 embeddings/min)
- Index upload rate (should be 100-200 chunks/min)

### Verbose Logging

```bash
# Enable DEBUG logs
python scripts/bulk_ingest.py --source azure --process -v
```

**Sample Output**:
```
2024-11-28 10:15:23 - cocreate - INFO - Phase 1: Fetching documents from azure
2024-11-28 10:15:23 - cocreate - INFO - Using GitCloneFetcher for azure
2024-11-28 10:15:23 - cocreate - DEBUG - Cloning repository: https://github.com/MicrosoftDocs/azure-docs.git
2024-11-28 10:17:45 - cocreate - DEBUG - Repository cloned successfully
2024-11-28 10:17:45 - cocreate - DEBUG - Reading files from articles/
2024-11-28 10:20:12 - cocreate - DEBUG - Found 100 markdown files
2024-11-28 10:20:12 - cocreate - INFO - Processing Phase 2: Chunking and embedding
```

### Log Files

```bash
# Write logs to file
python scripts/bulk_ingest.py --source azure --process --log-file ingestion.log

# Tail logs in real-time
tail -f ingestion.log
```

### State Files

**Location**: `.ingestion_state.json` in current directory

**Contents**:
```json
{
  "session_id": "20241128_101523",
  "source": "azure",
  "started_at": "2024-11-28T10:15:23Z",
  "processed_urls": [
    "https://github.com/.../doc1.md",
    "https://github.com/.../doc2.md",
    ...
  ],
  "processed_count": 573
}
```

**Resume Example**:
```bash
# Ingestion interrupted at document 573/1000
python scripts/bulk_ingest.py --source azure --resume --process

# Output:
# Resuming from session: 20241128_101523
# Already processed: 573 documents
# Remaining: 427 documents
```

## Troubleshooting

### Common Issues

#### 1. Git Clone Fails

**Error**: `Failed to clone repository`

**Solutions**:
```bash
# Check network connectivity
ping github.com

# Try with explicit credentials
export GIT_ASKPASS=echo
export GIT_USERNAME=your-username
export GIT_PASSWORD=your-token

# Use --incremental to skip git clone
python scripts/bulk_ingest.py --source azure --incremental --process
```

#### 2. Rate Limit Errors

**Error**: `Rate limit exceeded (429)`

**Solutions**:
```python
# Reduce batch size in settings.toml
[default.embedding]
batch_size = 16  # Down from 100

# Add delay between batches
[default.embedding]
rate_limit_delay = 1.0  # seconds
```

#### 3. Out of Memory

**Error**: `MemoryError` or process killed

**Solutions**:
```bash
# Reduce limit
python scripts/bulk_ingest.py --source azure --limit 100 --process

# Process in smaller batches
for i in {0..9}; do
  python scripts/bulk_ingest.py --source azure --process-only --limit 100 --offset $((i * 100))
done
```

#### 4. Database Connection Errors

**Error**: `Cannot connect to database`

**Solutions**:
```bash
# Test database connection
psql -U your_user -d sre -h localhost

# Check DATABASE_URL in .secrets.toml
# Verify PostgreSQL is running
brew services list | grep postgresql

# Restart PostgreSQL
brew services restart postgresql
```

#### 5. Search Index Errors

**Error**: `Index not found`

**Solutions**:
```python
# Recreate index
python -c "
import asyncio
from logic.retrieval.azure_search_client import get_search_client

async def main():
    client = get_search_client()
    result = await client.create_or_update_index()
    print(f'✓ Index created: {result[\"index_name\"]}')

asyncio.run(main())
"
```

### Debug Mode

```bash
# Maximum verbosity
python scripts/bulk_ingest.py \
  --source azure \
  --limit 10 \
  --process \
  -vvv \
  --log-file debug.log
```

### Performance Profiling

```bash
# Profile with cProfile
python -m cProfile -o profile.stats scripts/bulk_ingest.py --source azure --limit 10 --process

# Analyze with snakeviz
pip install snakeviz
snakeviz profile.stats
```

## Best Practices

### Development Workflow

```bash
# 1. Start small
python scripts/bulk_ingest.py --source azure --limit 10 --process -v

# 2. Test deduplication
python scripts/bulk_ingest.py --source azure --limit 10 --process
# → Should show "Unchanged: 10"

# 3. Test force refresh
python scripts/bulk_ingest.py --source azure --limit 10 --force --process

# 4. Scale up gradually
python scripts/bulk_ingest.py --source azure --limit 100 --process
python scripts/bulk_ingest.py --source azure --limit 1000 --process
python scripts/bulk_ingest.py --source azure --process  # All
```

### Production Workflow

```bash
# 1. Initial ingestion (one-time)
python scripts/bulk_ingest.py --source azure --process --log-file initial_ingestion.log

# 2. Daily incremental updates
# (Run via cron or CI/CD)
0 2 * * * cd /path/to/project && \
  ENV_FOR_DYNACONF=production poetry run python scripts/bulk_ingest.py \
  --source azure \
  --incremental \
  --process \
  --log-file daily_update.log

# 3. Weekly full refresh
0 3 * * 0 cd /path/to/project && \
  ENV_FOR_DYNACONF=production poetry run python scripts/bulk_ingest.py \
  --source azure \
  --force \
  --process \
  --log-file weekly_refresh.log
```

### Testing Changes

```bash
# Use test database
ENV_FOR_DYNACONF=testing poetry run python scripts/bulk_ingest.py \
  --source azure \
  --clean \
  --limit 10 \
  --process

# Verify results
ENV_FOR_DYNACONF=testing poetry run pytest tests/integration/
```

## Advanced Usage

### Custom Source Configuration

**Add new source** in `utils/config.py`:

```python
SOURCES = {
    "azure": {
        "repo_url": "https://github.com/MicrosoftDocs/azure-docs.git",
        "base_path": "articles",
        "file_patterns": ["*.md"],
    },
    "aws": {
        "repo_url": "https://github.com/awsdocs/aws-docs.git",
        "base_path": "docs",
        "file_patterns": ["*.md"],
    },
}
```

### Selective Processing

```python
# Process specific document IDs
from applications.ingestion.ingest_documents import DocumentIngestionOrchestrator

async with get_db_session_ctx() as session:
    orchestrator = DocumentIngestionOrchestrator(session)
    await orchestrator.ingest_from_source(
        source="azure",
        document_ids=[1, 2, 3, 4, 5],  # Specific IDs only
        process_immediately=True,
    )
```

### Parallel Processing

```python
# Process multiple sources concurrently
import asyncio

async def ingest_all_sources():
    tasks = [
        ingest_source("azure"),
        ingest_source("aws"),
        ingest_source("gcp"),
    ]
    results = await asyncio.gather(*tasks)
    return results

asyncio.run(ingest_all_sources())
```

## Next Steps

- [Document Processing Guide](document-processing.md) - Deep dive into chunking
- [Vector Search Guide](vector-search.md) - Querying indexed chunks
- [Architecture Overview](../architecture/data-pipeline.md) - System design
