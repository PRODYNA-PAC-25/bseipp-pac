"""
Dataclass schemas for search queries and results.

This module contains dataclasses used by the search system for:
- Search filters (vendor, tags, content_type, etc.)
- Search results (from Azure Search)
- Ranked search results (extended with LLM reranking scores)
"""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass


@dataclass
class SearchFilters:
    """
    Structured filters for search queries.

    Provides type-safe filter construction that translates to
    Azure Search OData filter expressions.
    """

    vendor: Optional[str] = None  # "azure", "aws", "gcp"
    source: Optional[str] = None  # "azure-docs", "aws-docs"
    tags: Optional[List[str]] = None  # ["networking", "compute"]
    content_type: Optional[str] = None  # "markdown", "html"
    min_version: Optional[int] = None  # Minimum document version
    git_sha: Optional[str] = None  # Specific git commit

    def to_odata(self) -> Optional[str]:
        """
        Convert filters to Azure Search OData filter expression.

        Returns:
            Optional[str]: OData filter string, or None if no filters

        Examples:
            - vendor="azure" -> "vendor eq 'azure'"
            - vendor="azure", tags=["compute"] ->
              "vendor eq 'azure' and tags/any(t: t eq 'compute')"
            - tags=["compute", "networking"] ->
              "tags/any(t: t eq 'compute' or t eq 'networking')"
        """
        filters = []

        if self.vendor:
            filters.append(f"vendor eq '{self.vendor}'")

        if self.source:
            filters.append(f"source eq '{self.source}'")

        if self.tags:
            # For Collection fields, use tags/any(t: ...) lambda syntax
            # Multiple tags are OR'd together: tag1 OR tag2 OR tag3
            if len(self.tags) == 1:
                filters.append(f"tags/any(t: t eq '{self.tags[0]}')")
            else:
                tag_conditions = " or ".join(f"t eq '{tag}'" for tag in self.tags)
                filters.append(f"tags/any(t: {tag_conditions})")

        if self.content_type:
            filters.append(f"content_type eq '{self.content_type}'")

        if self.min_version:
            filters.append(f"document_version ge {self.min_version}")

        if self.git_sha:
            filters.append(f"git_sha eq '{self.git_sha}'")

        if not filters:
            return None

        return " and ".join(filters)


@dataclass
class SearchResult:
    """
    Structured search result with metadata.

    Wraps Azure Search results with convenient accessors.
    """

    chunk_id: str
    document_id: int
    chunk_index: int
    content: str
    title: str
    score: float
    source: str
    vendor: str
    tags: List[str]
    document_version: int
    git_sha: Optional[str]
    content_type: str
    chunking_strategy: str
    preceding_context: Optional[str]
    following_context: Optional[str]
    last_scraped_at: Optional[str]
    indexed_at: Optional[str]

    @classmethod
    def from_search_result(cls, result: Dict[str, Any]) -> "SearchResult":
        """
        Create SearchResult from Azure Search result dict.

        Args:
            result: Raw result from azure_search_client

        Returns:
            SearchResult: Structured result object
        """
        return cls(
            chunk_id=result["chunk_id"],
            document_id=result["document_id"],
            chunk_index=result["chunk_index"],
            content=result["content"],
            title=result["title"],
            score=result["score"],
            source=result["source"],
            vendor=result["vendor"],
            tags=result["tags"],
            document_version=result["document_version"],
            git_sha=result["git_sha"],
            content_type=result["content_type"],
            chunking_strategy=result["chunking_strategy"],
            preceding_context=result["preceding_context"],
            following_context=result["following_context"],
            last_scraped_at=result["last_scraped_at"],
            indexed_at=result["indexed_at"],
        )

    def get_full_context(self) -> str:
        """
        Get chunk content with surrounding context.

        Returns:
            str: Combined preceding + content + following context
        """
        parts = []

        if self.preceding_context:
            parts.append(self.preceding_context)

        parts.append(self.content)

        if self.following_context:
            parts.append(self.following_context)

        return " ".join(parts)


@dataclass
class RankedSearchResult(SearchResult):
    """
    SearchResult extended with LLM-based reranking scores.

    Extends the base SearchResult with three scoring dimensions:
    - actionability: Does it contain concrete steps/commands? (1-5)
    - topical_fit: Does it match the specific goal? (1-5)
    - temporal_fit: Is it current/up-to-date? (1-5)

    The composite_score combines the original search score with LLM scores
    using weighted averaging for final ranking.
    """

    # Reranking scores (1-5 scale)
    actionability: int = 3
    topical_fit: int = 3
    temporal_fit: int = 3

    # Composite score (0-1 scale, weighted combination)
    composite_score: float = 0.0

    # LLM reasoning for the scores
    reasoning: str = ""

    @classmethod
    def from_search_result(
        cls,
        search_result: SearchResult,
        actionability: int = 3,
        topical_fit: int = 3,
        temporal_fit: int = 3,
        composite_score: float = 0.0,
        reasoning: str = "",
    ) -> "RankedSearchResult":
        """
        Create RankedSearchResult from a SearchResult with ranking scores.

        Args:
            search_result: Base SearchResult from search
            actionability: LLM score for actionability (1-5)
            topical_fit: LLM score for topical fit (1-5)
            temporal_fit: LLM score for temporal fit (1-5)
            composite_score: Weighted composite score (0-1)
            reasoning: LLM explanation for scores

        Returns:
            RankedSearchResult: Extended result with ranking scores
        """
        return cls(
            # Copy all fields from SearchResult
            chunk_id=search_result.chunk_id,
            document_id=search_result.document_id,
            chunk_index=search_result.chunk_index,
            content=search_result.content,
            title=search_result.title,
            score=search_result.score,
            source=search_result.source,
            vendor=search_result.vendor,
            tags=search_result.tags,
            document_version=search_result.document_version,
            git_sha=search_result.git_sha,
            content_type=search_result.content_type,
            chunking_strategy=search_result.chunking_strategy,
            preceding_context=search_result.preceding_context,
            following_context=search_result.following_context,
            last_scraped_at=search_result.last_scraped_at,
            indexed_at=search_result.indexed_at,
            # Add ranking fields
            actionability=actionability,
            topical_fit=topical_fit,
            temporal_fit=temporal_fit,
            composite_score=composite_score,
            reasoning=reasoning,
        )
