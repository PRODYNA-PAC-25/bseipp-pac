# Data Extraction Workflow

## Trigger Flow
1. Document arrives in **Azure Blob Storage**.
2. **Event Grid** triggers a **Durable Function orchestrator**.

## Steps
- **Assign version:** New doc version + effective_from; previous closes with effective_to.
- **Normalize:** Use Azure AI Document Intelligence (Layout/Read) to extract headings, paragraphs, tables.
- **Chunk:** Heading-based greedy packing (~500–1000 tokens), with 100–150 token overlap.
- **Diff:** Compute checksums to detect changed chunks vs. previous version.
- **LLM ETL:** 
  - Transform chunk into unified schema.
  - Extract metadata tags (vendor, services, compliance).
- **Embeddings:** Generate embeddings with `text-embedding-3-large`.
- **Index:** Upsert into Azure AI Search with metadata (`vendor`, `tags`, `effective_from/to`, `version`).

## Latency (per doc, async)
~1–3 min end-to-end (parallelized).  
Not user-facing.
