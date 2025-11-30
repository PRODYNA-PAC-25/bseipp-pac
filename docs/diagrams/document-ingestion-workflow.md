# Document Ingestion Workflow - User Story

This diagram shows the end-to-end workflow for ingesting, processing, and indexing documentation from external sources (GitHub repositories). The system supports both bulk ingestion (git clone) and incremental updates (GitHub API).

## Workflow Diagram

```mermaid
sequenceDiagram
    actor User
    participant API as Ingestion API
    participant Orchestrator as Ingestion Orchestrator
    participant Fetcher as Document Fetcher
    participant Database as PostgreSQL
    participant Chunker as Document Chunker
    participant Embedder as Azure OpenAI
    participant Search as Azure AI Search

    User->>API: POST /ingestion<br/>{source, options}

    API->>Orchestrator: Fetch and store documents
    Orchestrator->>Fetcher: Fetch documents from source
    Note right of Fetcher: Git clone (bulk)<br/>or<br/>GitHub API (incremental)
    Fetcher-->>Orchestrator: Document list

    loop For each document
        Orchestrator->>Database: Check if document exists
        Database-->>Orchestrator: Existing document or null

        alt Document new or changed
            Orchestrator->>Database: Store/update document (status: pending)
        else Document unchanged
            Orchestrator->>Database: Update last_scraped_at
        end
    end

    Orchestrator-->>API: Ingestion stats (new, updated, unchanged)

    opt If process_immediately flag set
        API->>Chunker: Process pending documents

        loop For each pending document
            Chunker->>Database: Get document
            Chunker->>Chunker: Chunk into 750-token pieces<br/>(125 token overlap)
            Chunker->>Database: Store chunks

            Chunker->>Embedder: Generate embeddings (batch)
            Embedder-->>Chunker: 1536-dim vectors
            Chunker->>Database: Update chunks with embeddings

            Chunker->>Search: Index chunks (batch)
            Search-->>Chunker: Confirmation

            Chunker->>Database: Update document (status: processed)
        end

        Chunker-->>API: Processing stats
    end

    API-->>User: Response (ingestion + processing stats)
```

## Workflow Summary

1. **User Request**: User triggers ingestion for a source (azure, aws, gcp) with optional flags

2. **Document Fetching**:
   - **Bulk Mode** (git clone): Clones entire repository, fast for initial ingestion
   - **Incremental Mode** (GitHub API): Fetches individual files, better for updates
   - Fetcher returns list of documents with content, metadata, and git SHA

3. **Deduplication & Storage** (for each document):
   - Check if document exists by URL
   - Compare content hash or git SHA to detect changes
   - **New**: Insert with status 'pending'
   - **Changed**: Update content, increment version, set status 'pending'
   - **Unchanged**: Update last_scraped_at timestamp only

4. **Processing** (optional, if `process_immediately=True`):
   - **Chunking**: Split into 750-token pieces with 125-token overlap
   - **Embedding**: Generate 1536-dim vectors using Ada-002 (batch of 16)
   - **Indexing**: Upload to Azure AI Search (batch of 100)
   - Update document status to 'processed'

5. **Response**: Return statistics (new, updated, unchanged documents + processing stats)

## Key Components

- **Ingestion API**: FastAPI endpoint triggering background ingestion tasks
- **Ingestion Orchestrator**: Coordinates fetching, deduplication, and storage
- **Document Fetcher**:
  - Git clone fetcher for bulk ingestion (fast, requires disk space)
  - GitHub API fetcher for incremental updates (no disk, API rate limits)
- **PostgreSQL Database**: Stores documents, chunks, and embeddings
- **Document Chunker**: Markdown-aware heading-based chunking with overlap
- **Azure OpenAI**: Generates embeddings (text-embedding-ada-002)
- **Azure AI Search**: Hybrid search index (vector + BM25)

## Ingestion Modes

### Bulk Ingestion (Git Clone)
- **Use case**: Initial ingestion, full refresh
- **Pros**: Fast for large repos, no API limits
- **Cons**: Requires disk space (~500MB for Azure docs)
- **Example**: `--source azure --process` (default)

### Incremental Updates (GitHub API)
- **Use case**: Daily updates, CI/CD pipelines
- **Pros**: No disk usage, fetches only changed files
- **Cons**: API rate limits (5000/hour), slower for bulk
- **Example**: `--source azure --incremental --process`

## Processing Options

### Fetch Only (Fast)
- Download and store documents
- No chunking, embedding, or indexing
- Status remains 'pending'
- **Cost**: Free (no AI services used)

### Fetch + Process (Complete)
- Download, chunk, embed, and index
- Documents ready for search immediately
- Status becomes 'processed'
- **Cost**: ~$0.13 per 100 documents (embedding costs)

### Process Existing
- Skip fetch, process documents already in database
- Useful for reprocessing after chunking strategy changes
- **Example**: `--process-only`

## Deduplication & Versioning

Documents are deduplicated using:
1. **URL** as unique identifier
2. **Git SHA** (for GitHub sources) or **content hash** to detect changes
3. **Version counter** incremented on each update
4. **Timestamp** tracking (created_at, updated_at, last_scraped_at)

This ensures:
- No duplicate documents
- Efficient change detection
- Version history tracking
- Minimal reprocessing of unchanged content

## Change Detection & Re-indexing (Scheduled Background Process)

A separate scheduled service runs periodically to monitor for documentation changes:

```mermaid
sequenceDiagram
    participant Scheduler as Change Detector<br/>(Scheduled Job)
    participant Database as PostgreSQL
    participant Fetcher as GitHub API
    participant Updater as Document Updater

    Note over Scheduler: Runs every N hours

    Scheduler->>Database: Get stale documents<br/>(last_scraped_at > threshold)
    Database-->>Scheduler: Document list

    loop For each stale document
        Scheduler->>Fetcher: Fetch latest content + git SHA
        Fetcher-->>Scheduler: Latest content

        Scheduler->>Scheduler: Compare content hash

        alt Content changed
            Scheduler->>Updater: Trigger re-indexing

            Note over Updater: Re-indexing workflow
            Updater->>Database: Create version snapshot (v1, v2, v3...)
            Updater->>Database: Update document<br/>(increment version, new hash)
            Updater->>Database: Delete old chunks
            Updater->>Database: Delete from search index
            Updater->>Updater: Re-chunk document
            Updater->>Updater: Generate embeddings
            Updater->>Database: Store new chunks
            Updater->>Database: Index in search
            Updater->>Database: Log change (DocumentChangeLog)

            Updater-->>Scheduler: Re-indexing complete
        else Content unchanged
            Scheduler->>Database: Update last_scraped_at only
        end
    end
```

### Change Detection Workflow

1. **Scheduled Check**: Job runs every N hours (configurable, default: 24 hours)

2. **Find Stale Documents**: Query documents where `last_scraped_at` is older than threshold

3. **Fetch Latest Content**: Use GitHub API to fetch latest file content and git SHA

4. **Compare Hashes**: Compare new content hash with stored hash

5. **If Changed** - Trigger re-indexing:
   - Create version snapshot (stores old content, hash, git SHA)
   - Update document (increment version counter, new content, new hash)
   - Delete old chunks from database and search index
   - Re-chunk the document with new content
   - Generate new embeddings
   - Index new chunks in Azure AI Search
   - Log change in `DocumentChangeLog` table

6. **If Unchanged** - Update `last_scraped_at` timestamp only

### Version Management

- **Version Snapshots**: Stored in `DocumentVersion` table (keeps last 3 versions)
- **Version Counter**: Increments on each content change (1, 2, 3, ...)
- **Change Logging**: `DocumentChangeLog` tracks all updates with metrics:
  - Old/new version and hash
  - Chunks deleted/created
  - Re-indexing duration
  - Status (completed/failed)
  - Error messages if failed

### Benefits

- **Automatic updates**: No manual intervention needed
- **Version history**: Can rollback or compare versions
- **Audit trail**: Complete log of all changes
- **Efficient**: Only processes changed documents
- **Resilient**: Failed re-indexing is logged and can be retried
