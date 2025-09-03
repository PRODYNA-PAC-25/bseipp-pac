# Runbook: Agent Workflow

## Flow
1. Parse user query → goal, vendor, date, tags.
2. Generate subtasks (Networking, Identity, etc.).
3. Build query contexts.
4. Hybrid retrieval (AI Search).
5. Strict pre-filter (vendor/date/tags).
6. Reranker (LLM).
7. Instruction synthesis (LLM).
8. Return playbook with citations.

## Observability
- Trace per query_id.
- Log: filters applied, candidate count, reranker scores, final sources.

## Failure Modes
- No results after filter → relax tags, retry.
- Reranker JSON invalid → retry once, then fall back to semantic-only.
- Synthesis timeout → return partial + cite missing.
