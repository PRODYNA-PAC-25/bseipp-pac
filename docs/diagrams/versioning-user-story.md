# Document Versioning & Change Detection - User Story

Scheduled background process that monitors documentation for changes and automatically re-indexes when updates are detected.

## User Story Diagram

```mermaid
sequenceDiagram
    participant Scheduler as Change Detector
    participant Fetcher as GitHub API
    participant Updater as Document Updater
    participant DocumentProcessor as Document Processor
    participant Search as Azure AI Search
    participant Database as PostgreSQL

    Scheduler->>Database: Get stale documents
    Database-->>Scheduler: Document list

    Scheduler->>Fetcher: Fetch latest content
    Fetcher-->>Scheduler: Content + git SHA

    alt Content changed
        Scheduler->>Updater: Trigger re-indexing

        Updater->>Database: Create version snapshot
        Updater->>Database: Cleanup old data
        Updater->>Search: Cleanup old vectors

        Updater->>DocumentProcessor: Process new document

        Updater-->>Scheduler: Complete
    else Content unchanged
        Scheduler->>Database: Update timestamp
    end
```

## Workflow Summary

1. **Scheduled check**: Job runs every N hours (default: 24 hours)

2. **Find stale documents**: Query documents not checked recently

3. **Fetch latest**: Use GitHub API to get current content and git SHA

4. **Compare hashes**: Check if content has changed

5. **If changed** - Re-index:
   - Create version snapshot (v1, v2, v3...)
   - Update document with new content
   - Delete old chunks from database and search
   - Re-chunk, re-embed, re-index
   - Log change with metrics

6. **If unchanged**: Update timestamp only

## Key Points

- **Automatic**: Runs on schedule without manual intervention
- **Version snapshots**: Stores last 3 versions for rollback
- **Change logging**: Tracks all updates with metrics (duration, chunks changed, status)
- **Efficient**: Only processes changed documents
- **Resilient**: Failed re-indexing is logged and can be retried
