"""
Document Reranking Strategy.

Improves retrieval quality by reordering search results based on:
- Actionability (does it contain step-by-step instructions?)
- Topical fit (does it match the user's specific goal?)
- Temporal relevance (is it current/up-to-date?)

Uses LLM-based scoring for intelligent reranking beyond simple vector similarity.
"""

from typing import List, Optional
from pydantic import BaseModel, Field

from tools.azure_openai import get_azure_openai_client
from logic.llm.model_router import get_model_router, TaskType
from logic.llm.traced_agent import LangfuseClient
from logic.retrieval.search_query import SearchResult, RankedSearchResult
from utils.config import settings
from utils.logging import Logger

logger = Logger.get_logger(suffix="reranker")


class DocumentScore(BaseModel):
    """Scoring for a single document."""

    chunk_id: str = Field(..., description="Chunk ID being scored")
    actionability: int = Field(
        ...,
        ge=1,
        le=5,
        description="1-5: Does it contain concrete steps/commands/config?",
    )
    topical_fit: int = Field(
        ...,
        ge=1,
        le=5,
        description="1-5: Does it match the specific goal and vendor?",
    )
    temporal_fit: int = Field(
        ...,
        ge=1,
        le=5,
        description="1-5: Is it current and relevant to latest practices?",
    )
    reasoning: str = Field(
        ..., description="Brief explanation of scores (1-2 sentences)"
    )


class RerankingOutput(BaseModel):
    """Output from reranking agent."""

    scores: List[DocumentScore] = Field(..., description="Scores for each document")


class DocumentReranker:
    """
    Reranks search results using LLM-based scoring.

    Strategy:
    1. Take top-K results from hybrid search (e.g., top 20)
    2. Use GPT-4o-mini to score each document on three dimensions:
       - Actionability: Contains concrete steps/commands
       - Topical Fit: Matches specific user goal
       - Temporal Fit: Current and up-to-date
    3. Combine scores with original search score
    4. Return reranked top-N (e.g., top 5)

    Why This Improves Quality:
    - Hybrid search (BM25 + vector) finds semantically relevant docs
    - Reranker prioritizes *actionable* docs with specific steps
    - Reduces hallucination by surfacing concrete instructions
    - Cost-efficient: Uses mini model for fast scoring

    Example:
        reranker = DocumentReranker()

        # Get top 20 from search
        search_results = await search_engine.hybrid_search(query, top_k=20)

        # Rerank to get best 5
        reranked = await reranker.rerank(
            query="Create Azure VM",
            documents=search_results,
            top_n=5
        )

        for doc in reranked:
            print(f"{doc.title}: {doc.composite_score:.2f}")
    """

    # Weights for composite scoring
    WEIGHTS = {
        "original_score": 0.3,  # 30% from search relevance
        "actionability": 0.4,  # 40% from actionability (most important)
        "topical_fit": 0.2,  # 20% from topic match
        "temporal_fit": 0.1,  # 10% from recency
    }

    def __init__(self):
        """Initialize reranker with model router and Langfuse prompt."""
        self.openai_client = get_azure_openai_client()
        self.model_router = get_model_router()
        self.langfuse_client = LangfuseClient.get_client()
        self.prompt_name = settings.langfuse.prompts.DOCUMENT_RERANKING_PROMPT
        logger.info(f"DocumentReranker initialized with prompt: {self.prompt_name}")

    async def rerank(
        self,
        query: str,
        documents: List[SearchResult],
        top_n: int = 5,
        vendor: Optional[str] = None,
    ) -> List[RankedSearchResult]:
        """
        Rerank SearchResult objects based on actionability and relevance.

        Args:
            query: User's goal/query
            documents: List of SearchResult objects from search
            top_n: Number of top results to return
            vendor: Optional vendor filter (azure, aws, gcp)

        Returns:
            List of RankedSearchResult objects sorted by composite score (best first).

        Example:
            results = await reranker.rerank(
                query="How do I create an Azure virtual machine?",
                documents=search_results,
                top_n=5,
                vendor="azure"
            )
        """
        if not documents:
            return []

        logger.debug("")
        logger.debug("=" * 80)
        logger.debug("🔄 RERANKING STARTED")
        logger.debug("=" * 80)
        logger.debug(f"Query: {query[:80]}")
        logger.debug(f"Input: {len(documents)} documents from search")
        logger.debug(f"Target: Return top {top_n} after LLM scoring")

        # Get model configuration for reranking task
        model_config = self.model_router.get_model_for_task(TaskType.RERANKING)
        logger.debug(
            f"Model: {model_config.deployment_name} (temp={model_config.temperature})"
        )

        # Show original scores from search
        logger.debug("\nOriginal Scores (from Azure Search):")
        for i, doc in enumerate(documents[:5], 1):  # Show first 5
            logger.debug(
                f"  {i}. Chunk {doc.chunk_id}: {doc.score:.3f} - {doc.title[:50]}"
            )
        if len(documents) > 5:
            logger.debug(f"  ... and {len(documents) - 5} more")

        # Prepare context for LLM
        logger.debug(
            f"\nStep 1: Formatting {len(documents)} documents for LLM scoring..."
        )
        docs_context = self._format_documents_for_scoring(documents)

        # Load prompt from Langfuse
        logger.debug(f"Step 2: Loading prompt '{self.prompt_name}' from Langfuse...")
        prompt_data = self.langfuse_client.get_prompt(
            self.prompt_name, label=settings.langfuse.PROMPT_LABEL
        )

        # Compile prompt with template variables
        system_prompt = prompt_data.compile(
            query=query, vendor=vendor or "any", docs_context=docs_context
        )
        logger.debug(f"✓ Prompt compiled ({len(system_prompt)} chars)")

        # Call LLM for scoring
        logger.debug(f"Step 3: Calling LLM to score {len(documents)} documents...")
        logger.debug(
            "  Scoring dimensions: actionability (1-5), topical_fit (1-5), temporal_fit (1-5)"
        )
        try:
            response = self.openai_client.generate_completion(
                messages=[
                    {"role": "system", "content": system_prompt},
                ],
                model=model_config.deployment_name,
                temperature=model_config.temperature,
                top_p=model_config.top_p,
                max_tokens=model_config.max_tokens,
                response_format={"type": "json_object"},
            )

            # Parse response
            import json

            scores_data = json.loads(response.choices[0].message.content)
            reranking_output = RerankingOutput(**scores_data)
            logger.info(
                f"✓ LLM returned scores for {len(reranking_output.scores)} documents"
            )

        except Exception as e:
            logger.error(f"❌ Reranking failed: {e}")
            # Fallback: return documents sorted by original score
            return self._fallback_ranking(documents, top_n)

        # Combine scores
        logger.debug("Step 4: Computing composite scores...")
        logger.debug(
            "  Weights: 30% original, 40% actionability, 20% topical, 10% temporal"
        )
        ranked_docs = self._compute_composite_scores(documents, reranking_output)
        logger.debug(f"✓ Computed {len(ranked_docs)} composite scores")

        # Sort by composite score (descending)
        logger.debug("Step 5: Sorting by composite score...")
        ranked_docs.sort(key=lambda d: d.composite_score, reverse=True)

        # Return top N
        top_docs = ranked_docs[:top_n]

        logger.debug(f"\n{'=' * 80}")
        logger.debug(
            f"✅ RERANKING COMPLETE: {len(documents)} → {len(top_docs)} documents"
        )
        logger.debug(f"{'=' * 80}")
        logger.debug("\nTop Ranked Documents:")
        for i, doc in enumerate(top_docs, 1):
            logger.debug(f"  {i}. Chunk {doc.chunk_id}: {doc.title[:50]}")
            logger.debug(
                f"     Composite: {doc.composite_score:.3f} | "
                f"Original: {doc.score:.2f} | "
                f"Action: {doc.actionability}/5 | "
                f"Topic: {doc.topical_fit}/5 | "
                f"Temporal: {doc.temporal_fit}/5"
            )
            logger.debug(f"     Reasoning: {doc.reasoning[:80]}...")
        logger.debug("=" * 80)
        logger.debug("")

        return top_docs

    def _format_documents_for_scoring(self, documents: List[SearchResult]) -> str:
        """Format SearchResult objects for LLM prompt."""
        formatted = []
        for doc in documents:
            formatted.append(
                f"Chunk ID: {doc.chunk_id}\n"
                f"Title: {doc.title}\n"
                f"Content: {doc.content[:500]}...\n"
                f"---"
            )
        return "\n\n".join(formatted)

    def _compute_composite_scores(
        self,
        documents: List[SearchResult],
        reranking_output: RerankingOutput,
    ) -> List[RankedSearchResult]:
        """Compute composite scores and convert SearchResult to RankedSearchResult."""
        # Create lookup for scores
        scores_by_id = {score.chunk_id: score for score in reranking_output.scores}

        # Normalize original search scores to 0-1 range using min-max normalization
        # Azure Search scores are unbounded, so we need to normalize across the batch
        original_scores = [doc.score for doc in documents]
        min_score = min(original_scores)
        max_score = max(original_scores)
        score_range = max_score - min_score

        ranked_docs = []
        for doc in documents:
            chunk_id = doc.chunk_id
            score_data = scores_by_id.get(chunk_id)

            if not score_data:
                logger.warning(f"No score found for chunk {chunk_id}, skipping")
                continue

            # Normalize scores to 0-1 range
            # Original score: min-max normalization across batch
            if score_range > 0:
                original_norm = (doc.score - min_score) / score_range
            else:
                # All scores are the same, use 0.5 as neutral value
                original_norm = 0.5

            # LLM scores: already on 1-5 scale, normalize to 0-1
            actionability_norm = score_data.actionability / 5.0
            topical_norm = score_data.topical_fit / 5.0
            temporal_norm = score_data.temporal_fit / 5.0

            # Compute weighted composite
            composite = (
                self.WEIGHTS["original_score"] * original_norm
                + self.WEIGHTS["actionability"] * actionability_norm
                + self.WEIGHTS["topical_fit"] * topical_norm
                + self.WEIGHTS["temporal_fit"] * temporal_norm
            )

            # Convert SearchResult to RankedSearchResult
            ranked_doc = RankedSearchResult.from_search_result(
                search_result=doc,
                actionability=score_data.actionability,
                topical_fit=score_data.topical_fit,
                temporal_fit=score_data.temporal_fit,
                composite_score=composite,
                reasoning=score_data.reasoning,
            )

            ranked_docs.append(ranked_doc)

        return ranked_docs

    def _fallback_ranking(
        self, documents: List[SearchResult], top_n: int
    ) -> List[RankedSearchResult]:
        """Fallback ranking when LLM scoring fails - use original search scores."""
        logger.warning("Using fallback ranking (original search scores only)")

        ranked_docs = []
        for doc in documents[:top_n]:
            # Convert to RankedSearchResult with default scores
            ranked_doc = RankedSearchResult.from_search_result(
                search_result=doc,
                actionability=3,  # Default moderate score
                topical_fit=3,
                temporal_fit=3,
                composite_score=doc.score,  # Use original search score
                reasoning="Fallback: LLM scoring unavailable",
            )
            ranked_docs.append(ranked_doc)

        return ranked_docs

    def explain_ranking(self, ranked_doc: RankedSearchResult) -> str:
        """
        Generate human-readable explanation of ranking.

        Args:
            ranked_doc: RankedSearchResult with scores

        Returns:
            Explanation string

        Example:
            explanation = reranker.explain_ranking(ranked_docs[0])
            print(explanation)
            # Output:
            # This document scored 0.89 because:
            # - High actionability (5/5): Contains step-by-step CLI commands
            # - Strong topic match (4/5): Directly addresses VM creation on Azure
            # - Current (5/5): Uses latest Azure Portal interface
            # - Composite score: 0.89
        """
        return (
            f"This document scored {ranked_doc.composite_score:.2f} because:\n"
            f"- Actionability: {ranked_doc.actionability}/5\n"
            f"- Topic Match: {ranked_doc.topical_fit}/5\n"
            f"- Recency: {ranked_doc.temporal_fit}/5\n"
            f"- Original Search Score: {ranked_doc.score:.2f}\n"
            f"- Reasoning: {ranked_doc.reasoning}"
        )


# Global reranker instance
_reranker: DocumentReranker | None = None


def get_reranker() -> DocumentReranker:
    """
    Get the global DocumentReranker instance.

    Returns:
        DocumentReranker: Singleton reranker instance
    """
    global _reranker
    if _reranker is None:
        _reranker = DocumentReranker()
    return _reranker
