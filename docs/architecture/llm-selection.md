# LLM Selection Strategy

## Task Routing
- **Small Models (GPT-4o-mini):**
  - Parse query
  - Extract metadata/tags
  - Reranker
- **Medium Models (GPT-4o):**
  - Summarization, clarifications
- **Large Models (GPT-4o-large):**
  - Instruction synthesis
  - Complex reasoning

## Benefits
- ~64% cost reduction vs. naive all-large.
- Lower latency for parsing/reranker (<300ms).
- Preserves accuracy where it matters (synthesis).
