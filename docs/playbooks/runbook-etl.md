# Runbook: ETL Pipeline

## Trigger
- Blob created/updated → Event Grid → Durable Functions orchestrator.

## Activities
1. Assign new version + effective_from/effective_to.
2. Normalize doc with Document Intelligence.
3. Chunk into ~500–1000 tokens with overlap.
4. Diff with checksums.
5. LLM ETL → unified schema + metadata tags.
6. Embed changed chunks.
7. Upsert into Azure AI Search.

## Observability
- Correlation ID = doc_id + version.
- Trace each activity in App Insights.

## Failure Modes
- Parsing failure → DLQ.
- Embedding failure → retry with backoff.
- Index failure → manual replay via admin tool.
