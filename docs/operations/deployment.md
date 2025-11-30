# Deployment Guide

Guide for deploying PAC components. Current architecture uses Azure-managed services with script-based deployment.

## Current Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Azure Resources                           │
├─────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌──────────────────┐         ┌──────────────────┐         │
│  │  Azure OpenAI    │         │  Azure AI Search │         │
│  │                  │         │                  │         │
│  │ swedencentral... │         │ search-bseipp-   │         │
│  │                  │         │ pac-2025...      │         │
│  │  • GPT-4o        │         │  • pac-chunks    │         │
│  │  • ada-002       │         │  • Hybrid search │         │
│  └──────────────────┘         └──────────────────┘         │
│                                                               │
│  ┌──────────────────┐                                        │
│  │  PostgreSQL      │                                        │
│  │  Flexible Server │                                        │
│  │                  │                                        │
│  │ bseipp-pac-      │                                        │
│  │ postgres...      │                                        │
│  │  • pac_db        │                                        │
│  │  • pgvector      │                                        │
│  └──────────────────┘                                        │
│                                                               │
└─────────────────────────────────────────────────────────────┘

                          ▲
                          │
                   HTTPS/SSH
                          │
                          │
         ┌────────────────┴────────────────┐
         │   Development/Deployment Host   │
         │                                  │
         │  • Python scripts                │
         │  • bulk_ingest.py                │
         │  • Alembic migrations            │
         │  • Local development             │
         └──────────────────────────────────┘
```

## Existing Azure Resources

### 1. PostgreSQL Flexible Server

**Name**: `bseipp-pac-postgres.postgres.database.azure.com`
**Database**: `pac_db`
**User**: `dbadmin` (from settings.toml)

**Current Configuration**:
- PostgreSQL 14+
- pgvector extension enabled
- Configured in [settings.toml:4-8](../src/settings.toml)

**Access Test**:
```bash
cd src
ENV_FOR_DYNACONF=default poetry run python -c "
import asyncio
from tools.database import get_db_session_ctx
from sqlalchemy import text

async def test():
    async with get_db_session_ctx() as session:
        result = await session.execute(text('SELECT version()'))
        print(result.scalar())

asyncio.run(test())
"
```

### 2. Azure AI Search

**Endpoint**: `https://search-bseipp-pac-2025.search.windows.net`
**Index**: `pac-chunks`
**API Version**: `2024-07-01`

**Current Configuration**:
- Hybrid search (BM25 + vector)
- Configured in [settings.toml:42-45](../src/settings.toml)

**Access Test**:
```bash
cd src
ENV_FOR_DYNACONF=default poetry run python -c "
import asyncio
from logic.retrieval.azure_search_client import get_search_client

async def test():
    client = get_search_client()
    stats = await client.get_index_statistics()
    print(f'Index: {stats[\"name\"]}')
    print(f'Documents: {stats[\"document_count\"]:,}')

asyncio.run(test())
"
```

### 3. Azure OpenAI

**Endpoint**: `https://swedencentral.api.cognitive.microsoft.com/`
**Deployments**:
- `gpt-4o` - Chat model
- `text-embedding-ada-002` - Embeddings

**Current Configuration**:
- API version: `2024-08-01-preview`
- Configured in [settings.toml:47-53](../src/settings.toml)

**Access Test**:
```bash
cd src
ENV_FOR_DYNACONF=default poetry run python -c "
from tools.azure_openai import get_openai_client

client = get_openai_client()
print('✓ Azure OpenAI client initialized')
print(f'Endpoint: {client.endpoint}')
"
```

## Configuration Files

### Current Setup

The project uses dynaconf for configuration management:

**[src/settings.toml](../src/settings.toml)** - Non-sensitive settings (committed to git):
- Database connection details (host, port, user, database name)
- Azure service endpoints
- Feature flags
- Environment-specific settings

**[src/.secrets.toml](../src/.secrets.toml)** - Sensitive credentials (gitignored):
- Azure OpenAI API keys
- Azure Search admin keys
- Database passwords
- GitHub tokens
- Langfuse API keys

**Environment Switcher**:
```bash
# Use default environment
ENV_FOR_DYNACONF=default poetry run python script.py

# Use testing environment (local PostgreSQL)
ENV_FOR_DYNACONF=testing poetry run pytest

# Use production environment
ENV_FOR_DYNACONF=production poetry run python script.py
```

### Production Configuration

For production deployment, create a `[production]` section in your files:

**settings.toml additions**:
```toml
[production]
BASE_ENV = "production"

[production.database]
URL = "bseipp-pac-postgres.postgres.database.azure.com"
NAME = "pac_db"
PORT = 5432
USER = "dbadmin"

[production.log]
level = "WARNING"
save = true
save_path = "/var/log/pac"

[production.monitoring]
ENABLE_CHANGE_DETECTION = true
CHECK_INTERVAL_HOURS = 12
```

**.secrets.toml additions**:
```toml
[production]
AZURE_OPENAI_KEY = "production-key-here"
AZURE_SEARCH_KEY = "production-search-key"

[production.database]
PASSWORD = "production-db-password"

[production.github]
personal_access_token = "ghp_production_token"
```

## Deployment Workflows

### Initial Setup

1. **Clone Repository**:
   ```bash
   git clone <your-repo>
   cd bseipp-pac/src
   ```

2. **Install Dependencies**:
   ```bash
   poetry install
   ```

3. **Configure Secrets**:
   ```bash
   cp .secrets.toml.example .secrets.toml
   # Edit .secrets.toml with your Azure credentials
   ```

4. **Run Migrations**:
   ```bash
   ENV_FOR_DYNACONF=default poetry run alembic upgrade head
   ```

5. **Create Search Index**:
   ```bash
   ENV_FOR_DYNACONF=default poetry run python -c "
   import asyncio
   from logic.retrieval.azure_search_client import get_search_client

   async def main():
       client = get_search_client()
       result = await client.create_or_update_index()
       print(f'✓ Index created: {result}')

   asyncio.run(main())
   "
   ```

### Data Ingestion Deployment

**Bulk Ingestion** (see [Bulk Ingestion Guide](../guides/bulk-ingestion.md)):

```bash
# Fetch and process 100 Azure docs
ENV_FOR_DYNACONF=default poetry run python scripts/bulk_ingest.py \
  --source azure \
  --limit 100 \
  --process \
  -v
```

**Scheduled Ingestion** (cron/scheduler):

```bash
# Add to crontab for daily ingestion
0 2 * * * cd /path/to/bseipp-pac/src && \
  ENV_FOR_DYNACONF=production poetry run python scripts/bulk_ingest.py \
  --source azure \
  --limit 500 \
  --process >> /var/log/pac/ingestion.log 2>&1
```

### Database Migrations

**Apply Migrations**:
```bash
# Check current version
ENV_FOR_DYNACONF=default poetry run alembic current

# Apply all pending migrations
ENV_FOR_DYNACONF=default poetry run alembic upgrade head

# Rollback one migration
ENV_FOR_DYNACONF=default poetry run alembic downgrade -1
```

**Create New Migration**:
```bash
# After modifying models in data/models/
ENV_FOR_DYNACONF=default poetry run alembic revision \
  --autogenerate \
  -m "Add new field to documents table"

# Review generated migration in alembic/versions/
# Then apply it
ENV_FOR_DYNACONF=default poetry run alembic upgrade head
```

### Search Index Management

**Update Index Schema**:
```bash
cd src
ENV_FOR_DYNACONF=default poetry run python -c "
import asyncio
from logic.retrieval.azure_search_client import get_search_client

async def main():
    client = get_search_client()
    # This will update the index if schema changed
    result = await client.create_or_update_index()
    print(f'✓ Index updated: {result}')

asyncio.run(main())
"
```

**Reindex All Documents**:
```bash
# Reprocess all documents and reindex
ENV_FOR_DYNACONF=default poetry run python scripts/bulk_ingest.py \
  --source azure \
  --process-only \
  -v
```

## API Deployment (Future)

If you plan to deploy a FastAPI service in the future:

### Option 1: Azure Container Apps

1. Create Dockerfile (see [Docker Setup](#docker-setup))
2. Push to Azure Container Registry
3. Deploy to Container Apps
4. See detailed steps in Azure Container Apps documentation

### Option 2: Azure App Service

1. Deploy as Python web app
2. Configure startup command: `uvicorn services.main:app --host 0.0.0.0 --port 8000`
3. Set environment variables for secrets
4. Enable continuous deployment from GitHub

### Option 3: Azure Virtual Machine

1. Provision Ubuntu VM
2. Install Python, Poetry, dependencies
3. Clone repository
4. Run with systemd service
5. Use nginx as reverse proxy

## Security Best Practices

### 1. Secrets Management

- ✅ **NEVER** commit `.secrets.toml` to git (already in .gitignore)
- ✅ Use environment-specific secrets (default, testing, production)
- ✅ Rotate API keys quarterly
- ⚠️ Consider Azure Key Vault for enterprise deployments

### 2. Database Security

- ✅ Use SSL for PostgreSQL connections (Azure default)
- ✅ Restrict firewall to specific IPs (not 0.0.0.0/0)
- ✅ Use strong passwords (20+ characters)
- ⚠️ Enable Azure AD authentication for PostgreSQL

### 3. Network Security

- ✅ Use HTTPS for all Azure API calls (default)
- ✅ Restrict Azure Search to admin key only (not query keys)
- ⚠️ Consider VNet integration for production
- ⚠️ Enable Azure DDoS Protection Standard

### 4. Code Security

- ✅ Pre-commit hooks for linting (see [.pre-commit-config.yaml](../src/.pre-commit-config.yaml))
- ✅ Unit tests run before commit
- ⚠️ Add dependency vulnerability scanning (Dependabot)
- ⚠️ Add SAST scanning (CodeQL)

## Monitoring & Logging

### Current Logging

Configured in [settings.toml](../src/settings.toml):

```toml
[default.log]
level = "INFO"
save = false
save_path = "./log"
```

**Enable File Logging**:
```toml
[production.log]
level = "WARNING"
save = true
save_path = "/var/log/pac"
```

### Langfuse Integration

LLM observability is configured in [settings.toml:15-26](../src/settings.toml):

```toml
[default.langfuse]
HOST_URL = "https://cloud.langfuse.com"
PROMPT_LABEL = "production"
ENVIRONMENT = "default"
```

View traces at: https://cloud.langfuse.com

### Monitoring Recommendations

For production, consider adding:

1. **Application Insights** - APM and distributed tracing
2. **Azure Monitor** - Resource metrics and alerts
3. **Log Analytics** - Centralized log aggregation
4. **Prometheus + Grafana** - Custom metrics dashboards

See [Monitoring Guide](monitoring.md) for details.

## Backup & Recovery

### Database Backups

Azure PostgreSQL Flexible Server includes automated backups:

- **Retention**: 7 days (default)
- **Frequency**: Automated
- **Recovery**: Point-in-time restore via Azure Portal

**Manual Backup**:
```bash
# Backup database
pg_dump -h bseipp-pac-postgres.postgres.database.azure.com \
  -U dbadmin \
  -d pac_db \
  -F c \
  -f pac_db_backup_$(date +%Y%m%d).dump

# Restore from backup
pg_restore -h bseipp-pac-postgres.postgres.database.azure.com \
  -U dbadmin \
  -d pac_db \
  -c \
  pac_db_backup_20250101.dump
```

### Search Index Backup

Azure Search doesn't support direct backup. To recover:

1. **Database is source of truth** - All documents are in PostgreSQL
2. **Reindex from database**:
   ```bash
   ENV_FOR_DYNACONF=production poetry run python scripts/bulk_ingest.py \
     --source azure \
     --process-only
   ```

## Troubleshooting

### Connection Issues

**PostgreSQL Connection Failed**:
```bash
# Check firewall rules
az postgres flexible-server firewall-rule list \
  --resource-group <your-rg> \
  --name bseipp-pac-postgres

# Add your IP
az postgres flexible-server firewall-rule create \
  --resource-group <your-rg> \
  --name bseipp-pac-postgres \
  --rule-name AllowMyIP \
  --start-ip-address <your-ip> \
  --end-ip-address <your-ip>
```

**Azure Search Not Found**:
```bash
# Verify endpoint
curl https://search-bseipp-pac-2025.search.windows.net/indexes/pac-chunks?api-version=2024-07-01 \
  -H "api-key: <your-admin-key>"
```

**Azure OpenAI Rate Limits**:
```bash
# Check deployment quotas in Azure Portal
# Settings → Model deployments → View quotas
# Increase TPM (tokens per minute) if needed
```

### Migration Issues

**Migration Conflicts**:
```bash
# Reset to specific revision
ENV_FOR_DYNACONF=default poetry run alembic downgrade <revision-id>

# Regenerate migration
ENV_FOR_DYNACONF=default poetry run alembic revision \
  --autogenerate \
  -m "Fix migration conflict"
```

**Database Out of Sync**:
```bash
# Stamp current state without running migrations
ENV_FOR_DYNACONF=default poetry run alembic stamp head
```

## Cost Optimization

### Current Monthly Costs (Estimated)

| Resource | Configuration | Est. Cost |
|----------|---------------|-----------|
| Azure OpenAI | Pay-per-use | $500-1,000 |
| Azure AI Search | Standard S1 | ~$250 |
| PostgreSQL | Flexible Server | ~$150-200 |
| **Total** | | **~$900-1,450/month** |

### Cost Reduction Strategies

1. **Use Reserved Capacity** - 30% discount for 1-year commit
2. **Right-size PostgreSQL** - Scale down if underutilized
3. **Optimize Embedding Costs** - Batch operations, cache results
4. **Monitor Query Costs** - Track GPT-4o usage in Langfuse

## Deployment Checklist

### Initial Deployment
- [ ] Azure resources created (PostgreSQL, Search, OpenAI)
- [ ] Firewall rules configured
- [ ] `.secrets.toml` created with credentials
- [ ] Database migrations applied
- [ ] Search index created
- [ ] Bulk ingestion test (10 docs)
- [ ] RAG workflow test

### Production Deployment
- [ ] Production configuration in `settings.toml` and `.secrets.toml`
- [ ] Database backups verified
- [ ] Monitoring configured (Langfuse minimum)
- [ ] Scheduled ingestion job configured
- [ ] Documentation updated
- [ ] Rollback procedure tested

## Next Steps

- [Monitoring Guide](monitoring.md) - Set up observability
- [Maintenance Guide](maintenance.md) - Routine operations
- [Bulk Ingestion Guide](../guides/bulk-ingestion.md) - Data pipeline usage

## Support

- **Azure Issues**: Azure Portal → Support
- **Database Issues**: Check PostgreSQL logs in Azure Portal
- **Application Issues**: Check local logs or Langfuse traces
