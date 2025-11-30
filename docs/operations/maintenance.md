# Maintenance Guide

Routine maintenance tasks and operational procedures for PAC.

## Overview

Regular maintenance ensures system reliability, performance, and cost-effectiveness. This guide covers daily, weekly, and monthly tasks.

## Daily Tasks

### 1. Monitor System Health

**Check Database Connections**:
```bash
cd src
ENV_FOR_DYNACONF=default poetry run python -c "
import asyncio
from sqlalchemy import text
from tools.database import get_db_session_ctx

async def check():
    async with get_db_session_ctx() as session:
        result = await session.execute(text('SELECT 1'))
        print('✓ Database: OK')

asyncio.run(check())
"
```

**Check Search Index**:
```bash
cd src
ENV_FOR_DYNACONF=default poetry run python -c "
import asyncio
from logic.retrieval.azure_search_client import get_search_client

async def check():
    client = get_search_client()
    stats = await client.get_index_statistics()
    print(f'✓ Search Index: {stats[\"document_count\"]:,} documents')

asyncio.run(check())
"
```

**Review Langfuse Dashboard**:
1. Visit: https://cloud.langfuse.com
2. Check:
   - Daily cost trends
   - Error rates
   - Query latency P95

### 2. Check Failed Documents

**Query Failed Documents**:
```bash
cd src
ENV_FOR_DYNACONF=default poetry run python -c "
import asyncio
from sqlalchemy import text
from tools.database import get_db_session_ctx

async def check():
    async with get_db_session_ctx() as session:
        result = await session.execute(text('''
            SELECT id, url, status, updated_at
            FROM documents
            WHERE status = 'failed'
            ORDER BY updated_at DESC
            LIMIT 10
        '''))

        failed = result.fetchall()
        if failed:
            print(f'⚠ Found {len(failed)} failed documents:')
            for doc in failed:
                print(f'  ID {doc.id}: {doc.url}')
        else:
            print('✓ No failed documents')

asyncio.run(check())
"
```

**Retry Failed Documents**:
```bash
cd src
ENV_FOR_DYNACONF=default poetry run python -c "
import asyncio
from data.repositories.document_repository import DocumentRepository
from applications.processing.chunk_documents import DocumentChunkingOrchestrator
from tools.database import get_db_session_ctx

async def retry():
    async with get_db_session_ctx() as session:
        repo = DocumentRepository(session)
        orchestrator = DocumentChunkingOrchestrator(session)

        # Get failed documents
        failed = await repo.get_by_status('failed', limit=10)

        for doc in failed:
            print(f'Retrying document {doc.id}: {doc.url}')
            try:
                await orchestrator.process_document(
                    document_id=doc.id,
                    generate_embeddings=True,
                    index_in_search=True
                )
                print(f'✓ Success')
            except Exception as e:
                print(f'✗ Failed: {e}')

        await session.commit()

asyncio.run(retry())
"
```

### 3. Review Logs

**Check for Errors**:
```bash
# If file logging enabled
grep -i error /var/log/pac/pac.log | tail -20

# Check recent warnings
grep -i warning /var/log/pac/pac.log | tail -20
```

## Weekly Tasks

### 1. Run Incremental Ingestion

Update documentation from sources:

```bash
cd src
ENV_FOR_DYNACONF=default poetry run python scripts/bulk_ingest.py \
  --source azure \
  --limit 1000 \
  --process \
  -v >> /var/log/pac/ingestion_$(date +%Y%m%d).log 2>&1
```

**Recommended Schedule** (cron):
```bash
# Weekly ingestion on Sunday at 2 AM
0 2 * * 0 cd /path/to/bseipp-pac/src && \
  ENV_FOR_DYNACONF=production poetry run python scripts/bulk_ingest.py \
  --source azure \
  --limit 1000 \
  --process \
  -v >> /var/log/pac/ingestion_$(date +\%Y\%m\%d).log 2>&1
```

### 2. Database Maintenance

**Vacuum Database** (reclaim storage):
```sql
-- Connect to database
psql -h bseipp-pac-postgres.postgres.database.azure.com \
  -U dbadmin \
  -d pac_db

-- Run vacuum
VACUUM ANALYZE documents;
VACUUM ANALYZE chunks;
VACUUM ANALYZE document_versions;
VACUUM ANALYZE document_change_log;
```

**Update Statistics**:
```sql
ANALYZE documents;
ANALYZE chunks;
```

**Check Index Health**:
```sql
-- Check for bloated indexes
SELECT
    schemaname,
    tablename,
    indexname,
    pg_size_pretty(pg_relation_size(indexrelid)) AS index_size
FROM pg_stat_user_indexes
WHERE schemaname = 'public'
ORDER BY pg_relation_size(indexrelid) DESC;

-- Reindex if needed (caution: locks table)
REINDEX INDEX CONCURRENTLY idx_documents_url;
```

### 3. Review Performance

**Slow Query Analysis**:
```sql
-- Enable pg_stat_statements if not already
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;

-- Top 10 slowest queries
SELECT
    substring(query, 1, 100) AS short_query,
    calls,
    round(mean_exec_time::numeric, 2) AS mean_ms,
    round(max_exec_time::numeric, 2) AS max_ms,
    round((100 * total_exec_time / sum(total_exec_time) OVER ())::numeric, 2) AS percent_total
FROM pg_stat_statements
WHERE query NOT LIKE '%pg_stat_statements%'
ORDER BY mean_exec_time DESC
LIMIT 10;
```

**Index Usage Analysis**:
```sql
-- Unused indexes
SELECT
    schemaname,
    tablename,
    indexname,
    idx_scan
FROM pg_stat_user_indexes
WHERE schemaname = 'public'
    AND idx_scan = 0
ORDER BY pg_relation_size(indexrelid) DESC;
```

### 4. Cost Review

**Review Azure Costs**:
1. Azure Portal → Cost Management + Billing → Cost analysis
2. Group by: Resource
3. Compare to expected costs (~$1,660/month)

**Review LLM Costs**:
1. Langfuse → Dashboard → Costs
2. Check cost per query
3. Identify expensive patterns

**Expected Weekly Costs**:
- Azure OpenAI: ~$200-250/week
- Azure Search: ~$60/week
- PostgreSQL: ~$40-50/week
- **Total**: ~$300-360/week

## Monthly Tasks

### 1. Database Backup Verification

**Verify Automated Backups**:
```bash
# List available backups via Azure CLI
az postgres flexible-server backup list \
  --resource-group <your-rg> \
  --server-name bseipp-pac-postgres
```

**Test Restore** (on test environment):
```bash
# Restore to new server
az postgres flexible-server restore \
  --resource-group <your-rg> \
  --name bseipp-pac-postgres-restore-test \
  --source-server bseipp-pac-postgres \
  --restore-time "2025-01-15T10:00:00Z"
```

### 2. Archive Old Document Versions

If versioning is enabled ([versioning-strategy.md](../architecture/versioning-strategy.md)):

```sql
-- Archive versions older than 90 days
-- (Requires blob storage integration)

-- First, identify candidates
SELECT
    id,
    document_id,
    version,
    created_at,
    content_size_bytes
FROM document_versions
WHERE created_at < NOW() - INTERVAL '90 days'
ORDER BY created_at
LIMIT 100;

-- Export to blob storage (via application code)
-- Then delete from database
```

**Cleanup Script** (`scripts/archive_old_versions.py`):
```python
"""Archive old document versions to blob storage."""
import asyncio
from datetime import datetime, timedelta
from sqlalchemy import select
from data.models import DocumentVersion
from data.repositories.document_version_repository import DocumentVersionRepository
from tools.database import get_db_session_ctx

async def archive_old_versions(days: int = 90):
    """Archive document versions older than specified days."""
    cutoff_date = datetime.now() - timedelta(days=days)

    async with get_db_session_ctx() as session:
        repo = DocumentVersionRepository(session)

        # Get old versions
        stmt = select(DocumentVersion).where(
            DocumentVersion.created_at < cutoff_date
        )
        result = await session.execute(stmt)
        old_versions = result.scalars().all()

        print(f"Found {len(old_versions)} versions older than {days} days")

        # TODO: Export to blob storage
        # TODO: Delete from database

        await session.commit()

if __name__ == "__main__":
    asyncio.run(archive_old_versions(days=90))
```

### 3. Security Updates

**Update Dependencies**:
```bash
cd src

# Check for outdated packages
poetry show --outdated

# Update dependencies
poetry update

# Run tests after update
ENV_FOR_DYNACONF=testing poetry run pytest tests/unit/ -v
```

**Review Security Advisories**:
```bash
# Check for security vulnerabilities
poetry export -f requirements.txt | \
  pip-audit -r /dev/stdin
```

### 4. Rotate API Keys

**Azure OpenAI**:
1. Azure Portal → Azure OpenAI → Keys and Endpoint
2. Regenerate Key 2
3. Update `.secrets.toml` with new key
4. Test deployment
5. Regenerate Key 1 (next month)

**Azure Search**:
1. Azure Portal → Azure AI Search → Keys
2. Regenerate secondary admin key
3. Update `.secrets.toml`
4. Test
5. Regenerate primary (next month)

**GitHub Token**:
1. GitHub → Settings → Developer settings → Personal access tokens
2. Create new token with same permissions
3. Update `.secrets.toml`
4. Delete old token

### 5. Capacity Planning

**Review Storage Growth**:
```sql
-- Database size
SELECT
    pg_database.datname,
    pg_size_pretty(pg_database_size(pg_database.datname)) AS size
FROM pg_database
WHERE datname = 'pac_db';

-- Table sizes
SELECT
    schemaname,
    tablename,
    pg_size_pretty(pg_total_relation_size(schemaname || '.' || tablename)) AS size
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY pg_total_relation_size(schemaname || '.' || tablename) DESC;
```

**Review Search Index Storage**:
```bash
cd src
ENV_FOR_DYNACONF=default poetry run python -c "
import asyncio
from logic.retrieval.azure_search_client import get_search_client

async def check():
    client = get_search_client()
    stats = await client.get_index_statistics()
    print(f'Storage: {stats[\"storage_size\"] / 1024 / 1024:.2f} MB')
    print(f'Documents: {stats[\"document_count\"]:,}')
    print(f'Avg per doc: {stats[\"storage_size\"] / stats[\"document_count\"] / 1024:.2f} KB')

asyncio.run(check())
"
```

**Forecast Growth**:
- Documents per month: ~500 new + 100 updated
- Chunks per document: ~8-10 average
- Storage per chunk: ~3-5 KB
- Expected monthly growth: ~30-50 MB database + search index

## Quarterly Tasks

### 1. Performance Optimization Review

**Analyze Query Patterns**:
```sql
-- Most common query patterns
SELECT
    substring(query, 1, 100) AS query_pattern,
    calls,
    round(mean_exec_time::numeric, 2) AS mean_ms,
    round((100 * calls / sum(calls) OVER ())::numeric, 2) AS percent_calls
FROM pg_stat_statements
WHERE query NOT LIKE '%pg_stat_statements%'
ORDER BY calls DESC
LIMIT 20;
```

**Add Missing Indexes** (if needed):
```sql
-- Check for sequential scans on large tables
SELECT
    schemaname,
    tablename,
    seq_scan,
    seq_tup_read,
    idx_scan,
    seq_tup_read / seq_scan AS avg_seq_tup
FROM pg_stat_user_tables
WHERE seq_scan > 0
    AND schemaname = 'public'
ORDER BY seq_tup_read DESC;
```

### 2. Cost Optimization Review

**Analyze LLM Usage**:
1. Review Langfuse cost trends (3 months)
2. Identify optimization opportunities:
   - Reduce prompt tokens
   - Use more mini models
   - Implement caching

**Azure Resource Optimization**:
1. Review Azure Advisor recommendations
2. Consider:
   - Right-sizing PostgreSQL (if underutilized)
   - Reserved capacity for OpenAI (30% savings)
   - Search tier optimization

### 3. Documentation Update

**Review and Update**:
- [ ] Architecture diagrams (if changed)
- [ ] Deployment procedures (if changed)
- [ ] Cost estimates (actual vs expected)
- [ ] Performance benchmarks
- [ ] This maintenance guide

### 4. Disaster Recovery Drill

**Test Backup Restore**:
1. Restore database to test environment
2. Verify data integrity
3. Test application against restored database
4. Document restoration time

**Test Reindexing**:
1. Delete search index
2. Recreate from database
3. Measure time and cost
4. Verify search functionality

## Emergency Procedures

### Database Connection Pool Exhausted

**Symptoms**:
- "Too many connections" errors
- Application hangs on database operations

**Immediate Actions**:
1. Check active connections:
   ```sql
   SELECT count(*) FROM pg_stat_activity WHERE datname = 'pac_db';
   ```

2. Kill idle connections (if needed):
   ```sql
   SELECT pg_terminate_backend(pid)
   FROM pg_stat_activity
   WHERE datname = 'pac_db'
     AND state = 'idle'
     AND state_change < NOW() - INTERVAL '10 minutes';
   ```

3. Increase pool size in `settings.toml`

4. Restart application

### Search Index Corrupted

**Symptoms**:
- Search returns no results
- Index statistics show 0 documents
- 400/500 errors from Azure Search

**Recovery**:
1. Delete corrupted index:
   ```bash
   cd src
   ENV_FOR_DYNACONF=default poetry run python -c "
   import asyncio
   from logic.retrieval.azure_search_client import get_search_client

   async def delete():
       client = get_search_client()
       await client.delete_index()
       print('✓ Index deleted')

   asyncio.run(delete())
   "
   ```

2. Recreate index:
   ```bash
   cd src
   ENV_FOR_DYNACONF=default poetry run python -c "
   import asyncio
   from logic.retrieval.azure_search_client import get_search_client

   async def create():
       client = get_search_client()
       await client.create_or_update_index()
       print('✓ Index created')

   asyncio.run(create())
   "
   ```

3. Reindex all documents:
   ```bash
   ENV_FOR_DYNACONF=default poetry run python scripts/bulk_ingest.py \
     --source azure \
     --process-only \
     -v
   ```

### Azure OpenAI Rate Limit Exceeded

**Symptoms**:
- 429 errors from OpenAI
- "Rate limit exceeded" in logs

**Immediate Actions**:
1. Check Langfuse for spike in usage
2. Identify source of high traffic
3. Implement rate limiting (if not already)

**Long-term Solutions**:
1. Increase TPM quota in Azure Portal
2. Implement request queuing
3. Add caching layer

### Database Disk Full

**Symptoms**:
- Write operations fail
- "disk full" errors in logs

**Immediate Actions**:
1. Check storage usage:
   ```sql
   SELECT pg_size_pretty(pg_database_size('pac_db'));
   ```

2. Clear old data (if applicable):
   ```sql
   -- Delete old versions
   DELETE FROM document_versions
   WHERE created_at < NOW() - INTERVAL '180 days';
   ```

3. Increase storage in Azure Portal:
   ```bash
   az postgres flexible-server update \
     --resource-group <your-rg> \
     --name bseipp-pac-postgres \
     --storage-size 256
   ```

## Maintenance Checklist

### Daily
- [ ] Check system health (database, search, OpenAI)
- [ ] Review Langfuse dashboard
- [ ] Check for failed documents

### Weekly
- [ ] Run incremental ingestion
- [ ] Database vacuum and analyze
- [ ] Review performance metrics
- [ ] Review costs

### Monthly
- [ ] Verify backups
- [ ] Archive old versions (if enabled)
- [ ] Update dependencies
- [ ] Rotate API keys
- [ ] Capacity planning review

### Quarterly
- [ ] Performance optimization review
- [ ] Cost optimization review
- [ ] Update documentation
- [ ] Disaster recovery drill

## Monitoring Automation

See [Monitoring Guide](monitoring.md) for automated health checks and alerting setup.

## Support Resources

- **Azure Support**: https://portal.azure.com → Support
- **PostgreSQL Docs**: https://www.postgresql.org/docs/14/
- **Langfuse Docs**: https://langfuse.com/docs
- **Internal Docs**: [Project Documentation](../README.md)

## Maintenance Log

Keep a log of maintenance activities:

**Example Format**:
```
Date: 2025-01-15
Task: Monthly backup verification
Status: ✓ Completed
Notes: Restored backup from 2025-01-14, verified data integrity. Restore time: 8 minutes.
Performed by: Admin

Date: 2025-01-10
Task: Database vacuum
Status: ✓ Completed
Notes: Reclaimed 2.3 GB storage. Updated all table statistics.
Performed by: Admin
```

Store in: `/var/log/pac/maintenance.log` or project wiki
