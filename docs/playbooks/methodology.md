# Evaluation Methodology

## Golden Tasks
- Hand-curated queries with expected instruction sets.
- Example: "Design an Azure private AKS cluster with Firewall as of Sept 2024."

## Metrics
- **Retrieval:** nDCG@10, Recall@50.
- **Reranking:** nDCG improvement, Actionability@K.
- **Synthesis:** Human eval (clarity, completeness, correctness, citations).
- **End-to-End:** Task completion success, latency P50/P90, cost/query.

## Regression Testing
- Automated golden set runs after each change.
- Fail build if nDCG or task completion drops.
