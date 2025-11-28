# Quick Start Guide

Get PAC up and running in 5 minutes and perform your first bulk ingestion.

## Prerequisites

- Python 3.12+
- PostgreSQL 14+ with pgvector extension
- Poetry for dependency management
- Azure subscription with:
  - Azure OpenAI service (text-embedding-ada-002, GPT-4, GPT-3.5-turbo)
  - Azure AI Search service

## Installation

### 1. Clone the Repository

```bash
git clone <repository-url>
cd bseipp-pac
```

### 2. Install Dependencies

```bash
cd src
poetry install
```

### 3. Configure Environment

Create `.secrets.toml` in the `src/` directory:

```toml
# Azure OpenAI
AZURE_OPENAI_API_KEY = "your-api-key"
AZURE_OPENAI_ENDPOINT = "https://your-resource.openai.azure.com/"

# Azure AI Search
AZURE_SEARCH_KEY = "your-search-admin-key"

# Database
DATABASE_URL = "postgresql+asyncpg://user:password@localhost:5432/sre"
```

Create `settings.toml` for non-sensitive configuration:

```toml
[default]
environment = "local"

[default.azure_openai]
api_version = "2024-02-15-preview"
deployment_name_gpt4 = "gpt-4"
deployment_name_gpt35 = "gpt-35-turbo"
deployment_name_embedding = "text-embedding-ada-002"

[default.azure_search]
endpoint = "https://your-service.search.windows.net"
index_name = "pac-chunks"
api_version = "2024-07-01"

[default.database]
echo = false
pool_size = 10
max_overflow = 20
```

### 4. Initialize Database

```bash
# Run migrations
ENV_FOR_DYNACONF=local poetry run alembic upgrade head
```

### 5. Create Search Index

```bash
# Create Azure AI Search index
ENV_FOR_DYNACONF=local poetry run python -c "
import asyncio
from logic.retrieval.azure_search_client import get_search_client

async def main():
    client = get_search_client()
    result = await client.create_or_update_index()
    print(f'✓ Index created: {result[\"index_name\"]}')

asyncio.run(main())
"
```

## Your First Ingestion

### Test with Limited Documents

```bash
# Fetch and store 10 documents (no processing)
ENV_FOR_DYNACONF=local poetry run python scripts/bulk_ingest.py \
  --source azure \
  --limit 10 \
  -v

# Output:
# ✓ Fetched 10 documents
# ✓ New: 10, Updated: 0, Unchanged: 0
```

### Complete Pipeline (Fetch + Process + Index)

```bash
# Fetch, chunk, embed, and index 10 documents
ENV_FOR_DYNACONF=local poetry run python scripts/bulk_ingest.py \
  --source azure \
  --limit 10 \
  --process \
  -v

# Output:
# ✓ Fetched 10 documents
# ✓ Created 87 chunks
# ✓ Generated 87 embeddings
# ✓ Indexed 87 chunks
# Estimated cost: $0.13
```

### Process Existing Documents

If you've already fetched documents and want to process them:

```bash
# Process documents already in database
ENV_FOR_DYNACONF=local poetry run python scripts/bulk_ingest.py \
  --source azure \
  --process-only \
  -v
```

## Verify Your Data

### Check Database

```bash
ENV_FOR_DYNACONF=local poetry run python -c "
import asyncio
from tools.database import get_db_session_ctx
from sqlalchemy import select, func
from data.models import Document, Chunk

async def main():
    async with get_db_session_ctx() as session:
        # Count documents
        doc_result = await session.execute(select(func.count(Document.id)))
        doc_count = doc_result.scalar()

        # Count chunks
        chunk_result = await session.execute(select(func.count(Chunk.id)))
        chunk_count = chunk_result.scalar()

        # Count chunks with embeddings
        embedded_result = await session.execute(
            select(func.count(Chunk.id)).where(Chunk.embedding != None)
        )
        embedded_count = embedded_result.scalar()

        print(f'Documents: {doc_count:,}')
        print(f'Chunks: {chunk_count:,}')
        print(f'Embeddings: {embedded_count:,}')

asyncio.run(main())
"
```

### Test Search

```bash
ENV_FOR_DYNACONF=local poetry run python -c "
import asyncio
from logic.retrieval.search_query import SearchQueryEngine
from tools.database import get_db_session_ctx

async def main():
    async with get_db_session_ctx() as session:
        engine = SearchQueryEngine(session)
        results = await engine.hybrid_search(
            query='how to create a virtual machine',
            top_k=5
        )

        print(f'Found {len(results)} results:')
        for i, result in enumerate(results, 1):
            print(f'{i}. {result[\"title\"]} (score: {result[\"score\"]:.2f})')
            print(f'   {result[\"content\"][:100]}...')

asyncio.run(main())
"
```

## Next Steps

Now that you have data ingested, you can:

1. **Generate Playbooks** - [Playbook Generation Guide](../guides/playbook-generation.md)
2. **Ingest More Data** - [Bulk Ingestion Guide](../guides/bulk-ingestion.md)
3. **Understand the Architecture** - [System Overview](../architecture/overview.md)
4. **Run Tests** - [Testing Guide](../development/testing.md)

## Use Cases

### What Can PAC Do?

PAC helps users accomplish cloud infrastructure tasks by generating step-by-step playbooks:

**Example User Goals:**
- "I want to create a new Azure virtual machine with a public IP"
- "How do I set up an AWS S3 bucket with lifecycle policies?"
- "Deploy a multi-tier application on GCP with load balancing"
- "Configure Azure Virtual Network peering between two regions"

**What You Get:**
- Goal decomposed into subtasks with dependencies
- Retrieval-augmented playbooks for each subtask
- Synthesized execution plan with phases
- Source citations for every step
- Estimated time and prerequisites

## Troubleshooting

### Port Already in Use

If PostgreSQL port 5432 is in use:

```bash
# Check what's using the port
lsof -i :5432

# Use a different port in DATABASE_URL
DATABASE_URL = "postgresql+asyncpg://user:password@localhost:5433/sre"
```

### Azure OpenAI Rate Limits

If you hit rate limits during embedding generation:

```python
# Adjust batch size in settings.toml
[default.embedding]
batch_size = 16  # Reduce from default 100
```

### Database Connection Errors

```bash
# Test PostgreSQL connection
psql -U your_user -d sre -h localhost

# If connection fails, check:
# 1. PostgreSQL is running: brew services list
# 2. Database exists: psql -l
# 3. User has permissions: \du in psql
```

### Search Index Not Found

```bash
# Recreate the index
ENV_FOR_DYNACONF=local poetry run python -c "
import asyncio
from logic.retrieval.azure_search_client import get_search_client

async def main():
    client = get_search_client()
    await client.create_or_update_index()
    print('✓ Index recreated')

asyncio.run(main())
"
```

## Common Commands Reference

```bash
# Full ingestion (100 docs)
ENV_FOR_DYNACONF=local poetry run python scripts/bulk_ingest.py \
  --source azure --limit 100 --process -v

# Clean database and start fresh
ENV_FOR_DYNACONF=local poetry run python scripts/bulk_ingest.py \
  --source azure --clean --limit 10 --process

# Dry run to preview
ENV_FOR_DYNACONF=local poetry run python scripts/bulk_ingest.py \
  --source azure --dry-run --limit 100

# Resume interrupted ingestion
ENV_FOR_DYNACONF=local poetry run python scripts/bulk_ingest.py \
  --source azure --resume --process

# Run unit tests
ENV_FOR_DYNACONF=testing poetry run pytest tests/unit/ -v

# Run integration tests
ENV_FOR_DYNACONF=testing poetry run pytest tests/integration/ -v
```

## Getting Help

- 📖 Read the [full documentation](../README.md)
- 🐛 Report issues on GitHub
- 💬 Ask questions in Discussions
- 📧 Email support team
