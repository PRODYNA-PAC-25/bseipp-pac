# Integration Tests

This directory contains integration tests that interact with real external services (Azure OpenAI, Azure AI Search, PostgreSQL, etc.) without mocking.

## ⚠️ Important Notes

- **These tests make real API calls** and may incur costs
- **Requires valid Azure credentials** in `.secrets.toml`
- **Requires running PostgreSQL** database
- Tests will **create and delete data** in Azure Search
- Run these tests **sparingly** (not in CI/CD pipelines)

## Prerequisites

### 1. Azure Services Setup

You need the following Azure services provisioned:

#### Azure OpenAI
- Deployment: `text-embedding-ada-002` (for embeddings)
- Required in `.secrets.toml`:
  ```toml
  AZURE_OPENAI_ENDPOINT = "https://your-openai-resource.openai.azure.com/"
  AZURE_OPENAI_KEY = "your-api-key"
  ```

#### Azure AI Search
- Service tier: Basic or higher (for vector search)
- Required in `.secrets.toml`:
  ```toml
  AZURE_SEARCH_KEY = "your-search-admin-key"
  ```
- Required in `settings.toml`:
  ```toml
  [testing.azure_search]
  endpoint = "https://your-search-service.search.windows.net"
  index_name = "pac-chunks-test"  # Use different index for testing
  ```

### 2. Database Setup

Tests use the testing database configured in `settings.toml`:

```toml
[testing.database]
HOST = "localhost"
PORT = 5432
NAME = "sre_test"
USER = "your_user"
# PASSWORD in .secrets.toml
```

Ensure the test database exists:
```bash
psql -U postgres -c "CREATE DATABASE sre_test;"
```

### 3. Environment Configuration

Set the environment to testing:
```bash
export ENV_FOR_DYNACONF=testing
```

## Running Integration Tests

### Run All Integration Tests

```bash
ENV_FOR_DYNACONF=testing PYTHONPATH=/Users/bseipp/Documents/bseipp-pac/src poetry run pytest tests/integration/ -v --tb=short
```

### Run Specific Integration Test Suite

```bash
# Azure Search integration tests
ENV_FOR_DYNACONF=testing PYTHONPATH=/Users/bseipp/Documents/bseipp-pac/src poetry run pytest tests/integration/applications/indexing/test_azure_search_integration.py -v
```

### Run Individual Test

```bash
ENV_FOR_DYNACONF=testing PYTHONPATH=/Users/bseipp/Documents/bseipp-pac/src poetry run pytest tests/integration/applications/indexing/test_azure_search_integration.py::TestAzureSearchIntegration::test_end_to_end_indexing_workflow -v -s
```

The `-s` flag shows print statements for progress tracking.

## Test Coverage

### `test_azure_search_integration.py`

**TestAzureSearchIntegration**

1. **`test_create_search_index`**
   - Creates Azure AI Search index
   - Verifies schema and configuration
   - No database interaction needed

2. **`test_end_to_end_indexing_workflow`** 🌟 **Most Comprehensive**
   - Complete workflow from document to search
   - Steps:
     1. Creates search index
     2. Chunks document (markdown parsing)
     3. Generates embeddings (Azure OpenAI API call)
     4. Indexes chunks with vectors (Azure Search API call)
     5. Verifies data in database and search index
   - Tests: ~6 chunks, 6 API calls (embeddings + indexing)
   - Duration: ~15-20 seconds

3. **`test_hybrid_search_query`**
   - Tests hybrid search (BM25 + vector similarity)
   - Tests filtered search (by vendor, tags)
   - Tests keyword-only search
   - Tests vector-only (semantic) search
   - Verifies result structure and relevance

4. **`test_search_by_vendor`**
   - Tests vendor-specific filtering
   - Verifies filter application

5. **`test_reindexing_document`**
   - Tests document reindexing workflow
   - Verifies deletion and re-upload

6. **`test_similar_chunks_search`**
   - Tests vector similarity search
   - Finds chunks similar to a given chunk

**TestAzureSearchErrorHandling**

7. **`test_index_chunks_without_embeddings_fails`**
   - Verifies validation logic
   - Ensures chunks without embeddings are rejected

8. **`test_search_empty_index`**
   - Tests search on empty/non-matching queries
   - Verifies graceful handling

## Expected Costs

Based on Azure pricing (as of 2024):

- **Azure OpenAI (text-embedding-ada-002)**
  - ~$0.0001 per 1K tokens
  - Per test run: ~$0.001-0.002 (negligible)

- **Azure AI Search (Basic tier)**
  - Fixed monthly cost (~$75/month)
  - Per-query costs: negligible

**Total per test run: < $0.01**

## Cleanup

Tests automatically clean up:
- Search index documents (via `cleanup_test_index` fixture)
- Database test documents (via pytest transaction rollback)

However, the search index itself persists. To fully clean up:

```python
from logic.retrieval.azure_search_client import get_search_client
import asyncio

async def cleanup():
    client = get_search_client()
    await client.delete_index()

asyncio.run(cleanup())
```

## Troubleshooting

### "Module not found" errors
Ensure `PYTHONPATH` is set:
```bash
export PYTHONPATH=/Users/bseipp/Documents/bseipp-pac/src
```

### "Azure Search not configured"
Check `.secrets.toml` and `settings.toml` have correct credentials and endpoints.

### "Database connection failed"
Ensure PostgreSQL is running and test database exists:
```bash
pg_isready
psql -U postgres -c "CREATE DATABASE sre_test;"
```

### "Rate limit exceeded"
Azure OpenAI has rate limits. Wait a few seconds between test runs.

### Tests timeout
Increase pytest timeout:
```bash
poetry run pytest tests/integration/ --timeout=120
```

## Best Practices

1. **Run integration tests manually** before major releases
2. **Don't run in CI/CD** (use unit tests with mocks instead)
3. **Use separate test index** to avoid impacting production data
4. **Monitor Azure costs** when running tests frequently
5. **Review test output** with `-s` flag to see progress
6. **Run tests sequentially** to avoid rate limits

## Example Output

```
tests/integration/applications/indexing/test_azure_search_integration.py::TestAzureSearchIntegration::test_end_to_end_indexing_workflow

✓ Index created: pac-chunks-test with 16 fields

✓ Document chunked into 6 chunks
✓ Generated embeddings for 6 chunks
✓ Indexed 6 chunks in Azure AI Search
✓ All 6 chunks have valid 1536-dim embeddings

✓ End-to-end indexing workflow completed successfully
PASSED [100%]
```
