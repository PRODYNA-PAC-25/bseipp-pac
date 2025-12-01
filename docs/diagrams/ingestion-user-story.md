# Document Ingestion - User Story

Simple workflow showing how documentation is ingested, processed, and indexed for search.

## User Story Diagram

```mermaid
sequenceDiagram
    actor User
    participant Orchestrator as Ingestion Orchestrator
    participant Fetcher as Document Fetcher
    participant Database as PostgreSQL
    participant Processor as Document Processor
    participant Embedder as Azure OpenAI
    participant Search as Azure AI Search

    User->>Orchestrator: Fetch documents
    Orchestrator->>Fetcher: Fetch from source
    Fetcher-->>Orchestrator: Documents

    loop For each document
        Orchestrator->>Database: Upsert Documents
    end

    Orchestrator->>Processor: Process pending documents

    loop For each pending document
        Processor->>Processor: Chunk
        Processor->>Embedder: Generate embeddings
        Embedder-->>Processor: 1536-dim vectors
        Processor->>Search: Index chunks
    end

    Processor-->>User: Processing stats
```

## Workflow Summary

1. **User triggers ingestion** for a source (azure, aws_ec2, aws_s3, aws_lambda, etc., gcp)

2. **Fetching**: Document Fetcher retrieves docs using git clone (bulk) or GitHub API (incremental)

3. **Deduplication** (for each document):
   - Check if exists by URL
   - Compare content hash/git SHA
   - Store new, update changed, or skip unchanged

4. **Processing** (optional):
   - Chunk into 750-token pieces (125 overlap)
   - Generate embeddings (Azure OpenAI Ada-002)
   - Index in Azure AI Search
   - Mark as processed

5. **Response**: Return statistics

## Key Points

- **Two modes**: Bulk (git clone) for initial load, incremental (GitHub API) for updates
- **Deduplication**: Uses URL + content hash to avoid reprocessing
- **Versioning**: Increments version counter on content changes
- **Optional processing**: Can fetch-only or fetch + process in one step
