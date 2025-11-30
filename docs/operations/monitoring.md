# Monitoring Guide

Guide for monitoring PAC system health, performance, and costs.

## Overview

PAC monitoring focuses on three key areas:
1. **Application Health** - System availability and errors
2. **Data Pipeline** - Ingestion and indexing metrics
3. **LLM Operations** - Token usage, latency, and costs

## Current Monitoring Setup

### 1. Langfuse LLM Observability

**Status**: ✅ Configured

Langfuse provides LLM call tracing, cost tracking, and performance monitoring.

**Configuration** ([settings.toml:15-26](../src/settings.toml)):
```toml
[default.langfuse]
HOST_URL = "https://cloud.langfuse.com"
PROMPT_LABEL = "production"
ENVIRONMENT = "default"

[default.langfuse.prompts]
TEST_PROMPT = "test-prompt"
GOAL_DECOMPOSITION_PROMPT = "goal-decomposition"
PLAYBOOK_GENERATION_PROMPT = "playbook-generation"
PLAYBOOK_SYNTHESIS_PROMPT = "playbook-synthesis"
```

**Access Dashboard**:
- URL: https://cloud.langfuse.com
- View traces, costs, and performance metrics
- Set up alerts for high costs or errors

**Key Metrics**:
- LLM call latency (P50, P95, P99)
- Token usage per request
- Cost per query
- Error rates by prompt type

### 2. Application Logging

**Configuration** ([settings.toml:10-13](../src/settings.toml)):
```toml
[default.log]
level = "INFO"
save = false
save_path = "./log"
```

**Log Levels**:
- `DEBUG` - Detailed operations (use for troubleshooting)
- `INFO` - Normal operations (default for dev)
- `WARNING` - Unexpected events (default for production)
- `ERROR` - Failures requiring attention

**Enable File Logging** (production):
```toml
[production.log]
level = "WARNING"
save = true
save_path = "/var/log/pac"
```

**View Logs**:
```bash
# Real-time monitoring
tail -f /var/log/pac/pac.log

# Search for errors
grep -i error /var/log/pac/pac.log

# Filter by date
grep "2025-01-15" /var/log/pac/pac.log
```

### 3. Database Monitoring

**Azure Portal Metrics**:
- Navigate to: Azure Portal → PostgreSQL flexible server → Monitoring
- Key metrics:
  - CPU usage
  - Memory usage
  - Connection count
  - Query performance
  - Storage usage

**Connection Pool Health**:
```bash
cd src
ENV_FOR_DYNACONF=default poetry run python -c "
import asyncio
from tools.database import get_db_session_ctx
from sqlalchemy import text

async def check():
    async with get_db_session_ctx() as session:
        result = await session.execute(text('''
            SELECT count(*) as active_connections
            FROM pg_stat_activity
            WHERE datname = 'pac_db'
        '''))
        print(f'Active connections: {result.scalar()}')

asyncio.run(check())
"
```

### 4. Azure AI Search Monitoring

**Index Statistics**:
```bash
cd src
ENV_FOR_DYNACONF=default poetry run python -c "
import asyncio
from logic.retrieval.azure_search_client import get_search_client

async def check():
    client = get_search_client()
    stats = await client.get_index_statistics()
    print(f'Index: {stats[\"name\"]}')
    print(f'Documents: {stats[\"document_count\"]:,}')
    print(f'Storage: {stats[\"storage_size\"] / 1024 / 1024:.2f} MB')

asyncio.run(check())
"
```

**Azure Portal Metrics**:
- Navigate to: Azure Portal → Azure AI Search → Monitoring
- Key metrics:
  - Query latency
  - Query volume
  - Indexing rate
  - Storage usage

## Key Metrics to Track

### Application Metrics

| Metric | Target | Alert Threshold |
|--------|--------|-----------------|
| System uptime | 99.9% | < 99% |
| API response time | < 2s P95 | > 5s P95 |
| Error rate | < 0.1% | > 1% |
| Database connections | < 80% pool | > 90% pool |

### Data Pipeline Metrics

| Metric | Target | Alert Threshold |
|--------|--------|-----------------|
| Ingestion success rate | > 99% | < 95% |
| Chunking time per doc | < 500ms | > 2s |
| Embedding time per batch | < 1s | > 5s |
| Indexing time per batch | < 2s | > 10s |

### LLM Metrics

| Metric | Target | Alert Threshold |
|--------|--------|-----------------|
| Query latency P95 | < 5s | > 10s |
| Cost per query | < $0.10 | > $0.50 |
| Token usage efficiency | > 80% | < 60% |
| LLM error rate | < 1% | > 5% |

## Monitoring Dashboards

### 1. Database Health Check

**Script**: `scripts/health_check_db.py`

```python
"""Database health check script."""
import asyncio
from sqlalchemy import text
from tools.database import get_db_session_ctx

async def check_database():
    """Check database health and statistics."""
    async with get_db_session_ctx() as session:
        # Connection test
        await session.execute(text("SELECT 1"))
        print("✓ Database connection: OK")

        # Document count
        result = await session.execute(
            text("SELECT COUNT(*) FROM documents")
        )
        doc_count = result.scalar()
        print(f"✓ Documents: {doc_count:,}")

        # Chunk count
        result = await session.execute(
            text("SELECT COUNT(*) FROM chunks")
        )
        chunk_count = result.scalar()
        print(f"✓ Chunks: {chunk_count:,}")

        # Chunks with embeddings
        result = await session.execute(
            text("SELECT COUNT(*) FROM chunks WHERE embedding IS NOT NULL")
        )
        embedded_count = result.scalar()
        print(f"✓ Embeddings: {embedded_count:,}")

        # Recent documents
        result = await session.execute(
            text("""
                SELECT COUNT(*) FROM documents
                WHERE last_scraped_at > NOW() - INTERVAL '7 days'
            """)
        )
        recent_count = result.scalar()
        print(f"✓ Documents updated (7 days): {recent_count:,}")

        # Failed documents
        result = await session.execute(
            text("SELECT COUNT(*) FROM documents WHERE status = 'failed'")
        )
        failed_count = result.scalar()
        if failed_count > 0:
            print(f"⚠ Failed documents: {failed_count}")
        else:
            print("✓ No failed documents")

if __name__ == "__main__":
    asyncio.run(check_database())
```

**Run**:
```bash
cd src
ENV_FOR_DYNACONF=default poetry run python scripts/health_check_db.py
```

### 2. Search Index Health Check

**Script**: `scripts/health_check_search.py`

```python
"""Azure AI Search health check script."""
import asyncio
from logic.retrieval.azure_search_client import get_search_client

async def check_search():
    """Check Azure AI Search health."""
    client = get_search_client()

    # Index statistics
    stats = await client.get_index_statistics()
    print(f"✓ Index: {stats['name']}")
    print(f"✓ Documents: {stats['document_count']:,}")
    print(f"✓ Storage: {stats['storage_size'] / 1024 / 1024:.2f} MB")

    # Test search
    results = await client.search(
        search_text="virtual machine",
        top=1
    )
    if results:
        print("✓ Search query: OK")
    else:
        print("⚠ Search query returned no results")

if __name__ == "__main__":
    asyncio.run(check_search())
```

**Run**:
```bash
cd src
ENV_FOR_DYNACONF=default poetry run python scripts/health_check_search.py
```

### 3. End-to-End RAG Test

**Script**: `scripts/health_check_rag.py`

```python
"""End-to-end RAG workflow health check."""
import asyncio
from applications.rag.playbook_orchestrator import PlaybookOrchestrator
from tools.database import get_db_session_ctx

async def check_rag():
    """Test full RAG workflow."""
    async with get_db_session_ctx() as session:
        orchestrator = PlaybookOrchestrator(session)

        # Test query
        test_query = "How do I create an Azure virtual machine?"

        print(f"Testing RAG with: {test_query}")

        try:
            result = await orchestrator.generate_playbook(
                user_goal=test_query,
                vendor_filter="azure"
            )

            print("✓ RAG workflow: OK")
            print(f"✓ Generated {len(result.subtasks)} subtasks")
            print(f"✓ Total tokens: {result.total_tokens:,}")
            print(f"✓ Estimated cost: ${result.estimated_cost:.4f}")

        except Exception as e:
            print(f"✗ RAG workflow failed: {e}")
            raise

if __name__ == "__main__":
    asyncio.run(check_rag())
```

**Run**:
```bash
cd src
ENV_FOR_DYNACONF=default poetry run python scripts/health_check_rag.py
```

## Cost Monitoring

### Azure OpenAI Cost Tracking

**Via Langfuse**:
1. Go to https://cloud.langfuse.com
2. Navigate to: Dashboard → Costs
3. View costs by:
   - Model (gpt-4o vs text-embedding-ada-002)
   - Time period
   - Prompt type

**Via Azure Portal**:
1. Navigate to: Azure OpenAI resource → Cost analysis
2. Group by: Resource, Meter
3. View historical costs and trends

### Expected Costs

Based on [costs-latency.md](../architecture/costs-latency.md):

**Data Extraction (ETL)**:
- Embeddings: ~$150/month
- Total: ~$700-1,000/month

**Agentic Workflow (Queries)**:
- Parsing (mini): ~$2/month
- Reranker (mini): ~$30/month
- Synthesis (large): ~$560/month
- Total: ~$900-1,000/month

**Overall**: ~$1.6k-2k/month for 20k queries, 500 doc updates

### Cost Optimization

**1. Reduce Embedding Costs**:
- Batch operations (16 texts per call)
- Cache embeddings (don't regenerate unchanged content)
- Use content hash to skip unchanged documents

**2. Optimize LLM Usage**:
- Use GPT-4o-mini for parsing and reranking (64% cost reduction)
- Use GPT-4o only for final synthesis
- Implement prompt caching (if available)

**3. Monitor Query Patterns**:
- Track most expensive queries in Langfuse
- Optimize prompts to reduce token usage
- Implement rate limiting for users

## Alerting Setup

### Langfuse Alerts

Configure alerts in Langfuse dashboard:

1. **High Cost Alert**:
   - Condition: Daily cost > $100
   - Action: Email notification

2. **High Latency Alert**:
   - Condition: P95 latency > 10s
   - Action: Email notification

3. **High Error Rate Alert**:
   - Condition: Error rate > 5%
   - Action: Email notification

### Database Alerts

Configure in Azure Portal → PostgreSQL → Alerts:

1. **High CPU**:
   - Metric: CPU percent
   - Condition: > 80% for 5 minutes
   - Action: Email notification

2. **Low Storage**:
   - Metric: Storage percent
   - Condition: > 85%
   - Action: Email notification

3. **Connection Limit**:
   - Metric: Active connections
   - Condition: > 90% of max
   - Action: Email notification

### Azure Search Alerts

Configure in Azure Portal → Azure AI Search → Alerts:

1. **High Query Latency**:
   - Metric: Search latency
   - Condition: P95 > 1s
   - Action: Email notification

2. **High Error Rate**:
   - Metric: Failed requests
   - Condition: > 1% of total
   - Action: Email notification

## Performance Monitoring

### Query Performance Analysis

**Slow Query Detection** (PostgreSQL):

```sql
-- Enable pg_stat_statements extension
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;

-- View slowest queries
SELECT
    query,
    calls,
    mean_exec_time,
    max_exec_time,
    total_exec_time
FROM pg_stat_statements
WHERE query NOT LIKE '%pg_stat_statements%'
ORDER BY mean_exec_time DESC
LIMIT 10;
```

**Index Usage Analysis**:

```sql
-- Check index usage
SELECT
    schemaname,
    tablename,
    indexname,
    idx_scan,
    idx_tup_read,
    idx_tup_fetch
FROM pg_stat_user_indexes
WHERE schemaname = 'public'
ORDER BY idx_scan DESC;
```

### LLM Performance Analysis

**Via Langfuse**:

1. Navigate to: Traces → Filter by prompt type
2. Analyze:
   - Token usage per call
   - Latency percentiles
   - Cost per call
   - Error rates

**Export Metrics**:
```bash
# Langfuse provides API for programmatic access
# See: https://langfuse.com/docs/api
```

## Document Versioning Monitoring

**Track Version Changes**:

```sql
-- Documents with recent version updates
SELECT
    id,
    url,
    version,
    version_created_at,
    last_scraped_at
FROM documents
WHERE version > 1
    AND version_created_at > NOW() - INTERVAL '7 days'
ORDER BY version_created_at DESC
LIMIT 20;
```

**Version History Statistics**:

```sql
-- Count documents by version
SELECT
    version,
    COUNT(*) as document_count
FROM documents
GROUP BY version
ORDER BY version DESC;
```

**Change Log Analysis** (if implemented):

```sql
-- Recent document changes
SELECT
    document_id,
    old_version,
    new_version,
    changed_at,
    reindex_status,
    chunks_deleted,
    chunks_created
FROM document_change_log
WHERE changed_at > NOW() - INTERVAL '7 days'
ORDER BY changed_at DESC;
```

## Scheduled Monitoring Tasks

### Daily Health Checks

Create a cron job or scheduled task:

```bash
# /etc/cron.d/pac-monitoring
# Run health checks daily at 6 AM
0 6 * * * cd /path/to/bseipp-pac/src && \
  ENV_FOR_DYNACONF=production poetry run python scripts/health_check_db.py >> /var/log/pac/health.log 2>&1

0 6 * * * cd /path/to/bseipp-pac/src && \
  ENV_FOR_DYNACONF=production poetry run python scripts/health_check_search.py >> /var/log/pac/health.log 2>&1
```

### Weekly Reports

Generate weekly reports:

```bash
# Weekly stats report
0 9 * * 1 cd /path/to/bseipp-pac/src && \
  ENV_FOR_DYNACONF=production poetry run python scripts/weekly_report.py | \
  mail -s "PAC Weekly Report" admin@example.com
```

**Example Report Script** (`scripts/weekly_report.py`):

```python
"""Generate weekly statistics report."""
import asyncio
from datetime import datetime, timedelta
from sqlalchemy import text
from tools.database import get_db_session_ctx

async def generate_report():
    """Generate weekly statistics."""
    week_ago = datetime.now() - timedelta(days=7)

    async with get_db_session_ctx() as session:
        print("PAC Weekly Report")
        print("=" * 50)
        print(f"Period: {week_ago.date()} to {datetime.now().date()}")
        print()

        # New documents
        result = await session.execute(text("""
            SELECT COUNT(*) FROM documents
            WHERE first_scraped_at > :week_ago
        """), {"week_ago": week_ago})
        new_docs = result.scalar()
        print(f"New documents: {new_docs:,}")

        # Updated documents
        result = await session.execute(text("""
            SELECT COUNT(*) FROM documents
            WHERE version > 1
            AND version_created_at > :week_ago
        """), {"week_ago": week_ago})
        updated_docs = result.scalar()
        print(f"Updated documents: {updated_docs:,}")

        # Total documents and chunks
        result = await session.execute(text("SELECT COUNT(*) FROM documents"))
        total_docs = result.scalar()
        result = await session.execute(text("SELECT COUNT(*) FROM chunks"))
        total_chunks = result.scalar()

        print(f"Total documents: {total_docs:,}")
        print(f"Total chunks: {total_chunks:,}")
        print()

        # Top sources
        result = await session.execute(text("""
            SELECT source, COUNT(*) as count
            FROM documents
            GROUP BY source
            ORDER BY count DESC
        """))
        print("Documents by source:")
        for row in result:
            print(f"  {row.source}: {row.count:,}")

if __name__ == "__main__":
    asyncio.run(generate_report())
```

## Troubleshooting Common Issues

### High Database Connection Count

**Symptoms**:
- "Too many connections" errors
- Slow query performance

**Diagnosis**:
```sql
SELECT count(*) FROM pg_stat_activity WHERE datname = 'pac_db';
```

**Solutions**:
1. Increase `pool_size` in settings.toml
2. Check for connection leaks (ensure sessions are closed)
3. Scale up PostgreSQL tier in Azure

### High LLM Costs

**Symptoms**:
- Daily cost spikes in Langfuse
- Budget alerts triggered

**Diagnosis**:
1. Check Langfuse dashboard for expensive queries
2. Analyze token usage per prompt type
3. Review recent code changes

**Solutions**:
1. Optimize prompts to reduce tokens
2. Implement caching for repeated queries
3. Add rate limiting
4. Review multi-model strategy (use mini models more)

### Search Index Out of Sync

**Symptoms**:
- Search returns stale results
- Document count mismatch between DB and index

**Diagnosis**:
```bash
# Compare counts
cd src
ENV_FOR_DYNACONF=default poetry run python -c "
import asyncio
from sqlalchemy import text, func
from data.models import Chunk
from tools.database import get_db_session_ctx
from logic.retrieval.azure_search_client import get_search_client

async def check():
    # DB count
    async with get_db_session_ctx() as session:
        result = await session.execute(text('SELECT COUNT(*) FROM chunks'))
        db_count = result.scalar()

    # Search count
    search = get_search_client()
    stats = await search.get_index_statistics()
    search_count = stats['document_count']

    print(f'Database: {db_count:,} chunks')
    print(f'Search index: {search_count:,} documents')
    print(f'Difference: {abs(db_count - search_count):,}')

asyncio.run(check())
"
```

**Solutions**:
1. Reindex all documents:
   ```bash
   ENV_FOR_DYNACONF=default poetry run python scripts/bulk_ingest.py \
     --source azure \
     --process-only
   ```

## Next Steps

- [Deployment Guide](deployment.md) - Setup and configuration
- [Maintenance Guide](maintenance.md) - Routine operations
- [Architecture Overview](../architecture/overview.md) - System design

## References

- [Langfuse Documentation](https://langfuse.com/docs)
- [Azure Monitor Documentation](https://learn.microsoft.com/azure/azure-monitor/)
- [PostgreSQL Monitoring](https://www.postgresql.org/docs/current/monitoring.html)
