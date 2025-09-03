# Costs & Latency

## Data Extraction (ETL)
- **Costs:** ~$700–1,000/month
  - Blob: $50
  - Event Grid + Functions: <$100
  - Doc Intelligence: $200–400
  - Embeddings: $150
  - AI Search indexing: $200–300
- **Latency:** ~1–3 min per doc (async, parallelized).

## Agentic Workflow (Queries)
- **Costs:** ~$900–1,000/month
  - AI Search queries: $200–300
  - Parsing (mini): ~$2
  - Reranker (mini): ~$30
  - Synthesis (large): ~$560
  - Infra overhead: ~$100
- **Latency:** 2–4s P50, 5–7s P90.

## Total Monthly
**~$1.6k–2k** for moderate scale (20k queries, 500 doc updates).
