# Document Search Tool

## Overview

The document search tool enables agents to query the ingested documentation using hybrid search (vector + keyword) and intelligent reranking.

**Location**: `src/logic/llm/tools/search_tools.py`

## Purpose

Provide agents with access to relevant documentation chunks to answer questions and generate accurate playbooks.

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                    SEARCH WORKFLOW                            │
└──────────────────────────────────────────────────────────────┘
                              │
                       Search Query
                              │
                              ▼
         ┌────────────────────────────────────┐
         │  1. Query Processing               │
         │  • Detect vendor                   │
         │  • Expand query                    │
         │  • Choose strategy                 │
         └────────────────────────────────────┘
                              │
                              ▼
         ┌────────────────────────────────────┐
         │  2. Azure AI Search                │
         │  • Vector search (embeddings)      │
         │  • Keyword search (BM25)           │
         │  • Metadata filtering              │
         │  • Return top-K (20)               │
         └────────────────────────────────────┘
                              │
                              ▼
         ┌────────────────────────────────────┐
         │  3. LLM Reranking                  │
         │  • Score actionability (1-5)       │
         │  • Score topical fit (1-5)         │
         │  • Score temporal fit (1-5)        │
         │  • Compute composite score         │
         │  • Return top-N (10)               │
         └────────────────────────────────────┘
                              │
                              ▼
         ┌────────────────────────────────────┐
         │  4. Format for LLM                 │
         │  • Include chunk content           │
         │  • Add metadata                    │
         │  • Return formatted string         │
         └────────────────────────────────────┘
```

## search_documents Tool

The main tool used by agents:

```python
async def search_documents(
    ctx: RunContext[AgentDeps],
    query: str,
    vendor: Optional[str] = None,
    tags: Optional[List[str]] = None,
    top_k: int = 10,
) -> str:
    """
    Search documentation for relevant context.

    Args:
        query: Natural language search query
        vendor: Optional vendor filter (auto-detected if not provided)
        tags: Optional tags filter
        top_k: Number of results to return (1-10)

    Returns:
        Formatted search results with context
    """
```

### Usage by Agents

```python
# Agents call this tool during execution
from logic.llm.tools import search_documents

# In PlaybookGenerationAgent
results = await search_documents(
    query="azure virtual machine creation ubuntu",
    vendor="azure",
    top_k=10
)

# Results are formatted for LLM consumption
print(results)
```

## Search Strategies

### 1. Hybrid Search (Default)

Combines vector and keyword search:

```python
# Uses both approaches
results = await search_query.search(
    query=query,
    filters=filters,
    top_k=20,
    use_vector=True  # Enable hybrid
)
```

**Advantages**:
- Finds semantically similar content (vector)
- Matches exact terms (keyword)
- Best overall relevance

### 2. Vector Search

Semantic similarity using embeddings:

```python
results = await search_query.vector_search(
    query=query,
    filters=filters,
    top_k=20
)
```

**Best For**:
- Conceptual questions
- "How do I..." queries
- Long natural language questions

### 3. Keyword Search

BM25 keyword matching:

```python
results = await search_query.keyword_search(
    query=query,
    filters=filters,
    top_k=20
)
```

**Best For**:
- Technical terms
- Error codes
- Specific commands

## Strategy Selection

Automatic selection based on query characteristics:

```python
def choose_search_strategy(query: str) -> str:
    """
    Choose best search strategy.

    Returns: "hybrid", "vector", or "keyword"
    """
    query_lower = query.lower()

    # Keyword search for technical/short queries
    if len(query.split()) <= 3 or "error" in query_lower:
        return "keyword"

    # Vector search for conceptual/long queries
    if len(query.split()) > 15 or "how do i" in query_lower:
        return "vector"

    # Hybrid by default
    return "hybrid"
```

## Query Enhancement

### Vendor Detection

Automatically detect cloud provider:

```python
def detect_vendor(query: str) -> Optional[str]:
    """
    Auto-detect vendor from query.

    Returns: "azure", "aws", "gcp", or None
    """
    query_lower = query.lower()

    # Azure keywords
    if any(k in query_lower for k in ["azure", "az ", "vnet", "app service"]):
        return "azure"

    # AWS keywords
    if any(k in query_lower for k in ["aws", "ec2", "s3", "lambda"]):
        return "aws"

    # GCP keywords
    if any(k in query_lower for k in ["gcp", "google cloud", "compute engine"]):
        return "gcp"

    return None
```

### Query Expansion

Add synonyms for better recall:

```python
def expand_query(query: str) -> str:
    """
    Expand query with synonyms.

    Example:
        "create server" → "create provision setup deploy server vm virtual machine"
    """
    expansions = {
        "create": "create provision setup deploy",
        "server": "server vm virtual machine instance compute",
        "database": "database db data store storage",
        # ... more expansions
    }

    expanded = query
    for term, expansion in expansions.items():
        if term in query.lower():
            expanded = expanded.replace(term, expansion, 1)

    return expanded
```

## Filtering

### By Vendor
```python
filters = SearchFilters(vendor="azure")
results = await search_query.search(query, filters=filters)
```

### By Tags
```python
filters = SearchFilters(
    vendor="azure",
    tags=["compute", "virtual-machines"]
)
```

### Fallback Strategy

If no results with filters, progressively relax:

```python
# Try with filters
results = await search(query, filters=SearchFilters(vendor="azure", tags=["vm"]))

if not results:
    # Fallback 1: Remove tags
    results = await search(query, filters=SearchFilters(vendor="azure"))

if not results:
    # Fallback 2: No filters
    results = await search(query, filters=None)
```

## Result Format

Results are formatted for LLM consumption:

```
Found 5 relevant documentation chunks:

=== CHUNK 1 ===
Source: azure
Title: Quickstart: Create a Linux VM - Azure CLI
Score: 0.87 (Search: 0.82, Actionability: 5/5, Topic: 5/5, Temporal: 4/5)
Content:
You can create an Azure virtual machine using the Azure CLI...

[Full chunk content]

---

=== CHUNK 2 ===
Source: azure
Title: VM Sizing Best Practices
Score: 0.78
Content:
...
```

## Integration with Reranking

Search results are automatically reranked:

```python
# 1. Search returns top 20 results
search_results = await search_query.search(query, top_k=20)

# 2. Rerank to top 10 (see reranker.md)
reranker = get_reranker()
ranked_results = await reranker.rerank(
    query=query,
    documents=search_results,
    top_n=10,
    vendor=vendor
)

# 3. Format for LLM
formatted = format_search_results_for_llm(ranked_results)
```

## Performance Metrics

- **Latency**: 200-500ms (search) + 500-1000ms (reranking)
- **Total**: ~1 second per search
- **Cost**: ~$0.001 per search (reranking)
- **Accuracy**: 85-90% relevance (with reranking)

## Alternative Queries

If no results found, suggest alternatives:

```python
def suggest_alternative_queries(query: str) -> List[str]:
    """
    Suggest alternative queries when no results found.
    """
    suggestions = []

    # Suggest vendor-specific query
    if not detect_vendor(query):
        suggestions.append(f"Try: 'azure {query}' or 'aws {query}'")

    # Suggest simpler query
    if len(query.split()) > 5:
        simple_query = " ".join(query.split()[:5])
        suggestions.append(f"Try simpler: '{simple_query}'")

    # Generic suggestions
    suggestions.append("Try different technical terms or synonyms")

    return suggestions
```

## Configuration

```toml
[search]
DEFAULT_TOP_K = 10
FETCH_K_MULTIPLIER = 2  # Fetch 2x for reranking
MAX_CHUNK_SIZE = 1500
ENABLE_RERANKING = true

[search.filters]
DEFAULT_VENDOR = null  # Auto-detect
ALLOWED_VENDORS = ["azure", "aws", "gcp"]
```

## Best Practices

1. **Use vendor filters** when known for better results
2. **Fetch more than needed** (2x) for reranking
3. **Enable reranking** for best quality
4. **Implement fallbacks** for zero-result queries
5. **Log search metrics** for optimization

## Troubleshooting

### Issue: No results found
```python
# Check if documents indexed
# Try broader query
# Remove filters
# Check vendor detection
```

### Issue: Irrelevant results
```python
# Enable reranking
# Use more specific keywords
# Add vendor/tag filters
# Expand query with synonyms
```

### Issue: Slow searches
```python
# Reduce top_k
# Disable reranking for simple queries
# Check Azure Search performance tier
# Optimize embedding generation
```

## Related Documentation

- [Data Ingestion](data-ingestion.md) - How docs are indexed
- [Reranker](reranker.md) - How results are improved
- [Multi-Agent System](multi-agent-system.md) - How agents use search
- [Playbook Generation Agent](agents/playbook-generation-agent.md) - Primary user of search
