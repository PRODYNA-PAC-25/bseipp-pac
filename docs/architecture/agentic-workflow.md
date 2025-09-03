# Agentic Workflow

## Steps
1. **Parse Query:** Extract goal, vendor(s), version/date policy, tags.
2. **Generate Subtasks:** Vendor-neutral categories (Networking, Identity, Compute, Security, CI/CD, Monitoring).
3. **Build Query Contexts:** Subtask + goal + vendor/tags + date.
4. **Retrieve Candidates:** Hybrid search (BM25 + vector), ~50 chunks/subtask.
5. **Strict Pre-filter:** Vendor, date policy, must-have tags.
6. **Reranker:** LLM scores each chunk for actionability, topical fit, and time fit (1–5).
7. **Synthesis:** Second LLM call turns reranked chunks into step-by-step playbook, with validations and citations.
8. **Return:** Ordered instructions with provenance.

## Latency (per query)
2–4s P50, 5–7s P90.
