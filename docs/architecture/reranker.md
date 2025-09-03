# LLM Actionability Reranker

## Purpose
Reorder retrieved chunks by **usefulness for generating instructions**, not just similarity.

## Scoring Axes
- **Actionability:** Steps, code, config, CLI.
- **Topical Fit:** Matches goal, vendor, tags.
- **Time Fit:** Matches "latest" or "as-of" date policy.

## Prompt (Simplified)
System: "You score documentation chunks for usefulness in generating step-by-step instructions. Return JSON only."

Input: user goal, vendor, date policy, tags, chunks.

Output JSON:
```json
{
  "scores": [
    {"id":"...", "actionability":4, "topical_fit":5, "time_fit":5, "reasons":"clear CLI steps"},
    ...
  ]
}
