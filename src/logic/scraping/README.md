# Document Fetching System

This directory contains the document fetching/scraping infrastructure for ingesting documentation from external sources (primarily GitHub repositories).

## Architecture Overview

The system uses a **hybrid approach** for optimal performance:

1. **Git Clone Fetcher** (`git_repo_fetcher.py`) - For bulk initial ingestion
2. **GitHub API Fetcher** (`github_fetcher.py`) - For incremental updates

## When to Use Each Fetcher

### Git Clone Fetcher - For Bulk Ingestion

**Use when:**
- Initial ingestion of a new documentation source
- Fetching thousands of documents at once
- You need maximum speed for large repositories

**Advantages:**
- **Fast**: Clones entire repo in minutes (vs hours with API)
- **No rate limits**: Git clone doesn't count against API quota
- **Efficient**: Downloads all files at once

**Disadvantages:**
- Requires temporary disk storage (~100MB-1GB during clone)
- Downloads entire repository (not just .md files)
- More complex cleanup

**Example:**
```python
from src.applications.ingestion.ingest_documents import ingest_documents

# Initial bulk ingestion using git clone (FAST)
stats = await ingest_documents(
    db_session=db,
    source="azure",
    use_bulk_clone=True,  # Use git clone for speed
    limit=None  # Fetch all documents
)
```

### GitHub API Fetcher - For Incremental Updates

**Use when:**
- Updating existing documents
- Fetching specific documents by path
- Small batches (<100 documents)

**Advantages:**
- **Selective**: Only fetches files you need
- **No disk storage**: Works entirely in memory
- **Rich metadata**: Gets GitHub metadata automatically

**Disadvantages:**
- **Slow**: API rate limited to 5000 requests/hour
- **Sequential**: Fetches one file at a time
- Rate limit delays between requests

**Example:**
```python
# Incremental update using API (selective)
stats = await ingest_documents(
    db_session=db,
    source="azure",
    use_bulk_clone=False,  # Use API for selective updates
    limit=100
)

# Fetch specific documents
stats = await ingest_documents(
    db_session=db,
    source="azure",
    document_ids=["articles/virtual-machines.md", "articles/storage.md"],
    use_bulk_clone=False
)
```

## Performance Comparison

| Operation | Git Clone | GitHub API |
|-----------|-----------|------------|
| 5000 documents | ~2-5 minutes | ~45-60 minutes |
| 100 documents | ~2-5 minutes | ~3-5 minutes |
| 10 documents | ~2-5 minutes | ~30 seconds |
| Single document | ~2-5 minutes | ~1 second |

**Recommendation:** Use Git clone for initial bulk ingestion (>1000 docs), then use API for daily incremental updates.

## Configuration

Settings are in `settings.toml`:

```toml
[default.github]
# API rate limiting
rate_limit_delay = 0.5  # Delay between API requests (seconds)

# Git clone settings
temp_clone_dir = "/tmp/pac_clones"  # Temp directory for clones
shallow_clone = true  # Use --depth 1 for faster clones
default_branch = "main"

# Repository configuration
[default.github.repos.azure]
owner = "MicrosoftDocs"
name = "azure-docs"
base_path = "articles"  # Subdirectory to search for .md files
branch = "main"
```

## Document Versioning

Both fetchers support versioning using:
- **git_sha**: Git commit SHA for each file (preferred for GitHub sources)
- **content_hash**: SHA256 hash of content (fallback)

The ingestion orchestrator uses these to detect changes:
```python
# Check if content changed
content_unchanged = (
    (git_sha and existing_doc.git_sha == git_sha) or
    (existing_doc.content_hash == content_hash)
)
```

## Storage

Documents are **not** saved as files on disk. They're stored in PostgreSQL:

- `content` (TEXT) - Full Markdown content
- `title` (VARCHAR) - Document title
- `url` (TEXT) - GitHub URL
- `content_hash` (VARCHAR) - SHA256 for change detection
- `git_sha` (VARCHAR) - GitHub commit SHA
- `doc_metadata` (JSONB) - Frontmatter and metadata
- `status` (VARCHAR) - Processing status (pending, processed, etc.)
- Timestamps: `created_at`, `updated_at`, `last_scraped_at`

## File Structure

```
src/logic/scraping/
├── README.md                    # This file
├── base_document_fetcher.py     # Abstract base class for fetchers
├── github_fetcher.py            # GitHub API-based fetcher
├── git_repo_fetcher.py          # Git clone-based fetcher
└── __init__.py
```

## Adding New Sources

To add a new documentation source (e.g., AWS, GCP):

### 1. Add configuration to `settings.toml`
```toml
[default.github.repos.aws]
owner = "awsdocs"
name = "aws-docs"
base_path = "docs"
branch = "main"
```

### 2. Add factory functions

In `github_fetcher.py`:
```python
def get_aws_github_fetcher() -> GitHubDocumentFetcher:
    aws_config = settings.github.repos.aws
    client = GitHubClient()
    return GitHubDocumentFetcher(
        source_name="aws",
        owner=aws_config.owner,
        repo_name=aws_config.name,
        base_path=aws_config.base_path,
        github_client=client,
    )

def get_github_fetcher_for_source(source: str):
    if source == "azure":
        return get_azure_github_fetcher()
    elif source == "aws":
        return get_aws_github_fetcher()  # Add this
    # ...
```

In `git_repo_fetcher.py`:
```python
def get_aws_git_fetcher() -> GitRepoFetcher:
    aws_config = settings.github.repos.aws
    repo_url = f"https://github.com/{aws_config.owner}/{aws_config.name}.git"
    return GitRepoFetcher(
        source_name="aws",
        repo_url=repo_url,
        base_path=aws_config.base_path,
        branch=aws_config.branch,
    )

def get_git_fetcher_for_source(source: str):
    if source == "azure":
        return get_azure_git_fetcher()
    elif source == "aws":
        return get_aws_git_fetcher()  # Add this
    # ...
```

### 3. Use the new source
```python
# Bulk ingestion
await ingest_documents(db, "aws", use_bulk_clone=True)

# Incremental update
await ingest_documents(db, "aws", use_bulk_clone=False, limit=100)
```

## Testing

Run tests:
```bash
# Test GitHub API fetcher
pytest tests/unit/logic/scraping/test_github_fetcher.py -v

# Test Git clone fetcher
pytest tests/unit/logic/scraping/test_git_repo_fetcher.py -v

# Test all scraping
pytest tests/unit/logic/scraping/ -v
```

## Recommended Workflow

### Initial Setup (First Time)
1. Use Git clone for bulk ingestion:
   ```python
   await ingest_documents(db, "azure", use_bulk_clone=True)
   ```
2. This takes ~2-5 minutes for 5000+ documents

### Daily Updates (Scheduled)
1. Use API for incremental updates:
   ```python
   await ingest_documents(db, "azure", use_bulk_clone=False, limit=100)
   ```
2. Fetches only recently changed documents
3. Much faster than re-cloning entire repo

### Specific Document Updates
1. Use API with document_ids:
   ```python
   await ingest_documents(
       db,
       "azure",
       document_ids=["articles/vm.md"],
       use_bulk_clone=False
   )
   ```

## Troubleshooting

### Git Clone Fails
- Check git is installed: `git --version`
- Check repo URL is correct
- Check you have network access to GitHub
- Check temp directory has enough space (~1GB)

### API Rate Limit Exceeded
- Wait for rate limit to reset (check with `client.get_rate_limit()`)
- Increase `rate_limit_delay` in settings
- Use git clone for bulk operations instead

### Documents Not Updating
- Check `git_sha` or `content_hash` in database
- Use `force_refresh=True` to force update
- Check GitHub repo has new commits

## Future Enhancements

- [ ] Parallel cloning for multiple repos
- [ ] Incremental clone (git pull instead of full clone)
- [ ] Support for other git hosts (GitLab, Bitbucket)
- [ ] Webhook integration for real-time updates
- [ ] Delta fetching (only changed files since last fetch)
