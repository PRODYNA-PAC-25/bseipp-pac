
---

### `docs/architecture/instruction-synthesis.md`  
```markdown
# Instruction Synthesis

## Why a Second LLM Pass?
- Retrieval/reranking finds relevant evidence.
- Synthesis creates a **concrete, ordered plan** with commands, validations, pitfalls, and citations.

## Inputs
- User goal
- Vendor/date policy
- Top reranked chunks (~2–3 per subtask, ~2.5k tokens total)

## Prompt Highlights
- "Use ONLY provided context."
- Output structured markdown with:
  - Overview
  - Step-by-step (per subtask)
  - Validation and pitfalls
  - Citations

## Guardrails
- If info missing: state explicitly.
- Never mix vendors unless requested.
- Always cite `doc_id`, `version`, `source_uri`.

## Cost & Latency
- **Volume:** ~72M tokens/month.
- **Model:** GPT-4o-large (needed for reasoning).
- **Latency:** ~0.9–2.5s.
