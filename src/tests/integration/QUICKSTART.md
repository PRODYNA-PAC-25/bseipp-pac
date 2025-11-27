# Integration Tests Quick Start

## TL;DR - Run All Integration Tests

```bash
# Set environment and run
ENV_FOR_DYNACONF=testing PYTHONPATH=$(pwd) poetry run pytest tests/integration/ -v -s
```

## Prerequisites Checklist

- [ ] Azure OpenAI service with `text-embedding-ada-002` deployment
- [ ] Azure AI Search service (Basic tier or higher)
- [ ] PostgreSQL database running
- [ ] Test database `sre_test` created
- [ ] Valid credentials in `.secrets.toml`
- [ ] Settings configured in `settings.toml`

## Quick Setup

### 1. Copy and configure secrets

```bash
# If you haven't already
cp .secrets.toml.example .secrets.toml
# Edit .secrets.toml with your Azure credentials
```

Required in `.secrets.toml`:
```toml
[default]
AZURE_OPENAI_ENDPOINT = "https://your-resource.openai.azure.com/"
AZURE_OPENAI_KEY = "your-key-here"
AZURE_SEARCH_KEY = "your-search-key-here"
```

### 2. Configure test settings

In `settings.toml`, ensure you have:
```toml
[testing.azure_search]
endpoint = "https://your-search.search.windows.net"
index_name = "pac-chunks-test"  # Use test-specific index
api_version = "2024-07-01"
```

### 3. Create test database

```bash
psql -U postgres -c "CREATE DATABASE sre_test;"
```

## Run Tests

### All Integration Tests

```bash
ENV_FOR_DYNACONF=testing PYTHONPATH=$(pwd) poetry run pytest tests/integration/ -v -s
```

### Single Most Comprehensive Test

This one test covers the entire workflow (chunking → embeddings → indexing → search):

```bash
ENV_FOR_DYNACONF=testing PYTHONPATH=$(pwd) poetry run pytest \
  tests/integration/applications/indexing/test_azure_search_integration.py::TestAzureSearchIntegration::test_end_to_end_indexing_workflow \
  -v -s
```

Expected output:
```
✓ Index created: pac-chunks-test with 16 fields
✓ Document chunked into 6 chunks
✓ Generated embeddings for 6 chunks
✓ Indexed 6 chunks in Azure AI Search
✓ All 6 chunks have valid 1536-dim embeddings
✓ End-to-end indexing workflow completed successfully
PASSED
```

### Test Hybrid Search

```bash
ENV_FOR_DYNACONF=testing PYTHONPATH=$(pwd) poetry run pytest \
  tests/integration/applications/indexing/test_azure_search_integration.py::TestAzureSearchIntegration::test_hybrid_search_query \
  -v -s
```

## What Gets Tested?

1. ✅ **Azure AI Search index creation** with vector search config
2. ✅ **Document chunking** with markdown parsing
3. ✅ **Embedding generation** via Azure OpenAI API (real API calls)
4. ✅ **Batch indexing** chunks with vectors into Azure AI Search
5. ✅ **Hybrid search** (BM25 + vector similarity)
6. ✅ **Filtered search** (by vendor, tags)
7. ✅ **Keyword search** (BM25 only)
8. ✅ **Vector search** (semantic similarity only)
9. ✅ **Similar chunks** (vector similarity)
10. ✅ **Reindexing** workflow
11. ✅ **Error handling** and validation

## Costs

Approximately **$0.01 per full test run** (mostly Azure OpenAI embeddings).

## Troubleshooting

### Import errors
```bash
# Add explicit PYTHONPATH
export PYTHONPATH=/Users/bseipp/Documents/bseipp-pac/src
```

### Azure credentials not found
```bash
# Verify secrets file exists and has correct format
cat .secrets.toml | grep AZURE
```

### Database connection failed
```bash
# Check PostgreSQL is running
pg_isready

# Verify test database exists
psql -U postgres -c "\l" | grep sre_test
```

### Tests are slow
This is normal! Integration tests make real API calls:
- Embedding generation: ~2-3 seconds per batch
- Search indexing: ~2 seconds for index propagation
- Total time: ~15-30 seconds per test

### Rate limit errors
Azure OpenAI has rate limits. Wait 10-30 seconds between runs.

## Safety Notes

⚠️ **These tests:**
- Make real API calls (costs money)
- Create/delete data in Azure Search
- Should NOT run in CI/CD
- Should be run manually before releases

✅ **These tests:**
- Clean up after themselves (search index documents)
- Use separate test database
- Use separate test search index
- Are safe to run repeatedly
