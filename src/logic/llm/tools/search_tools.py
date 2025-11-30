"""PydanticAI tools for RAG multi-agent playbook generator."""

from typing import List, Optional
import re

from pydantic import Field
from pydantic_ai import RunContext

from logic.retrieval.search_query import SearchQuery, SearchFilters
from logic.retrieval.reranker import get_reranker
from logic.llm.traced_agent import AgentDeps
from utils.logging import Logger

logger = Logger.get_logger(suffix="rag-tools")


async def search_documents(
    ctx: RunContext[AgentDeps],
    query: str = Field(..., description="Search query for documentation"),
    vendor: Optional[str] = Field(
        None, description="Filter by vendor (azure, aws, gcp)"
    ),
    tags: Optional[List[str]] = Field(None, description="Filter by tags"),
    top_k: int = Field(10, description="Number of results to return (1-10)"),
) -> str:
    """
    Search documentation for relevant context.

    Use this tool when you need to find information from documentation
    to answer the user's question or create playbooks.

    Args:
        query: Natural language search query
        vendor: Optional vendor filter (auto-detected if not provided)
        tags: Optional tags filter
        top_k: Number of results (default: 10, max: 10)

    Returns:
        str: Formatted search results with context
    """
    try:
        logger.debug("")
        logger.debug("      🔍 search_documents tool called")
        logger.debug(f"        Query: {query[:80]}{'...' if len(query) > 80 else ''}")
        logger.debug(f"        Top-K: {top_k}")

        # Limit top_k to reasonable range for final results
        top_k = max(1, min(top_k, 10))

        # Fetch more results for reranking (2x the final count)
        fetch_k = top_k * 2  # e.g., fetch 20 to rerank to top 10

        # Auto-detect vendor if not provided
        if not vendor:
            vendor = detect_vendor(query)
            if vendor:
                logger.debug(f"        Auto-detected vendor: {vendor}")

        # Expand query for better results
        expanded_query = expand_query(query)
        if expanded_query != query:
            logger.debug(f"        Expanded query: {expanded_query[:80]}...")

        # Choose search strategy
        search_strategy = choose_search_strategy(query)
        logger.debug(f"        Strategy: {search_strategy}")

        # Build filters
        filters = None
        if vendor or tags:
            filters = SearchFilters(vendor=vendor, tags=tags)

        # Execute search
        search_query = SearchQuery()

        # Try primary search with chosen strategy
        # Fetch more results than needed for better reranking
        if search_strategy == "hybrid":
            results = await search_query.search(
                query=expanded_query, filters=filters, top_k=fetch_k, use_vector=True
            )
        elif search_strategy == "vector":
            results = await search_query.vector_search(
                query=expanded_query, filters=filters, top_k=fetch_k
            )
        elif search_strategy == "keyword":
            results = await search_query.keyword_search(
                query=expanded_query, filters=filters, top_k=fetch_k
            )
        else:
            # Default to hybrid
            results = await search_query.search(
                query=expanded_query, filters=filters, top_k=fetch_k, use_vector=True
            )

        # Fallback search if no results
        if not results and filters:
            logger.debug("        No results found, trying fallback search...")

            # First fallback: remove tags filter
            if filters.tags:
                relaxed_filters = SearchFilters(vendor=filters.vendor)
                results = await search_query.search(
                    query=expanded_query,
                    filters=relaxed_filters,
                    top_k=fetch_k,
                    use_vector=True,
                )

            # Second fallback: remove all filters
            if not results:
                logger.debug("        Trying without filters...")
                results = await search_query.search(
                    query=expanded_query, filters=None, top_k=fetch_k, use_vector=True
                )

        # If still no results, suggest alternatives
        if not results:
            logger.info("        ⚠ No results found")
            alternative_queries = suggest_alternative_queries(query)
            return (
                f"No relevant documentation found for query: '{query}'\n\n"
                f"Try these alternative queries:\n"
                + "\n".join(f"- {alt}" for alt in alternative_queries)
            )

        # Rerank results for improved quality
        # Fetch 2x more from search, then LLM reranks to best top_k
        logger.debug(f"        🔄 Reranking {len(results)} results to top {top_k}...")
        reranker = get_reranker()

        try:
            # Rerank SearchResult objects directly
            results = await reranker.rerank(
                query=query,
                documents=results,  # Pass SearchResult objects
                top_n=top_k,  # Return only top_k RankedSearchResult objects
                vendor=vendor,
            )
            logger.debug(f"        ✓ Reranked to top {len(results)} results")
        except Exception as e:
            logger.warning(f"        ⚠ Reranking failed, using original scores: {e}")
            # Keep top_k original SearchResult objects
            results = results[:top_k]

        # Format results for LLM
        from logic.llm.tools.formatting import format_search_results_for_llm

        formatted = format_search_results_for_llm(results)

        logger.debug(f"        ✓ Returned {len(results)} results")
        logger.debug("")
        return formatted

    except Exception as e:
        logger.error(f"search_documents tool failed: {e}", exc_info=True)
        return f"Error searching documentation: {str(e)}"


def detect_vendor(query: str) -> Optional[str]:
    """
    Auto-detect cloud vendor from query text.

    Args:
        query: User's query text

    Returns:
        Optional[str]: Detected vendor ("azure", "aws", "gcp") or None
    """
    query_lower = query.lower()

    # Azure detection
    azure_keywords = [
        "azure",
        "az ",
        "microsoft cloud",
        "app service",
        "azure functions",
        "cosmos db",
        "azure sql",
        "vnet",
        "azure vm",
        "resource group",
    ]
    if any(keyword in query_lower for keyword in azure_keywords):
        return "azure"

    # AWS detection
    aws_keywords = [
        "aws",
        "amazon web services",
        "ec2",
        "s3",
        "lambda",
        "dynamodb",
        "cloudformation",
        "vpc",
        "rds",
        "iam",
    ]
    if any(keyword in query_lower for keyword in aws_keywords):
        return "aws"

    # GCP detection
    gcp_keywords = [
        "gcp",
        "google cloud",
        "compute engine",
        "cloud functions",
        "bigquery",
        "cloud storage",
        "app engine",
    ]
    if any(keyword in query_lower for keyword in gcp_keywords):
        return "gcp"

    return None


def expand_query(query: str) -> str:
    """
    Expand query with synonyms and related terms for better search results.

    Args:
        query: Original query

    Returns:
        str: Expanded query
    """
    # Simple expansion strategy: add common synonyms
    # In production, you might use a more sophisticated approach
    # like word embeddings or a thesaurus API

    expansions = {
        "create": "create provision setup deploy",
        "server": "server vm virtual machine instance compute",
        "network": "network networking vnet vpc subnet",
        "database": "database db data store storage",
        "frontend": "frontend front-end web ui interface",
        "backend": "backend back-end api service",
        "configure": "configure setup config configuration",
        "deploy": "deploy deployment publish release",
        "storage": "storage blob object file s3",
        "function": "function serverless lambda",
    }

    expanded = query
    for term, expansion in expansions.items():
        # Use word boundaries to avoid partial matches
        pattern = r"\b" + re.escape(term) + r"\b"
        if re.search(pattern, query.lower()):
            expanded = re.sub(
                pattern, expansion, expanded, flags=re.IGNORECASE, count=1
            )

    return expanded


def choose_search_strategy(query: str) -> str:
    """
    Choose the best search strategy based on query characteristics.

    Args:
        query: User's query

    Returns:
        str: Search strategy ("hybrid", "vector", "keyword")
    """
    query_lower = query.lower()

    # Keyword search is best for:
    # - Technical terms, error codes, specific commands
    # - Short queries with exact matches
    # - Queries with lots of technical jargon
    if len(query.split()) <= 3 or any(
        indicator in query_lower
        for indicator in [
            "error",
            "code",
            "command",
            "syntax",
            "az ",
            "aws ",
            "gcloud ",
        ]
    ):
        return "keyword"

    # Vector search is best for:
    # - Conceptual or abstract queries
    # - "How do I" questions
    # - Long natural language questions
    # - Queries about concepts rather than specific terms
    if len(query.split()) > 15 or any(
        indicator in query_lower
        for indicator in [
            "how do i",
            "how to",
            "what is",
            "why",
            "when should i",
            "best practice",
            "recommend",
        ]
    ):
        return "vector"

    # Hybrid search is the default - combines both approaches
    # Best for medium-length queries with mix of technical and conceptual terms
    return "hybrid"


def suggest_alternative_queries(query: str) -> List[str]:
    """
    Suggest alternative queries if no results found.

    Args:
        query: Original query that returned no results

    Returns:
        List[str]: List of suggested alternative queries
    """
    suggestions = []

    # Detect vendor and suggest vendor-specific query
    vendor = detect_vendor(query)
    if vendor:
        suggestions.append(
            f"Try searching for '{query}' in {vendor} documentation only"
        )
    else:
        suggestions.append(
            f"Try adding a cloud provider name: 'azure {query}', 'aws {query}', or 'gcp {query}'"
        )

    # Suggest simpler query
    words = query.split()
    if len(words) > 5:
        simple_query = " ".join(words[:5])
        suggestions.append(f"Try a simpler query: '{simple_query}'")

    # Suggest broader query
    if "how do i" in query.lower() or "how to" in query.lower():
        # Extract main action/noun
        main_terms = [
            w
            for w in words
            if w.lower() not in ["how", "do", "i", "to", "a", "an", "the"]
        ]
        if main_terms:
            suggestions.append(f"Try broader terms: '{' '.join(main_terms[:3])}'")

    # Generic suggestions
    suggestions.append("Try using different technical terms or synonyms")
    suggestions.append(
        "Check if the documentation for this topic exists in the indexed sources"
    )

    return suggestions
