"""Integration tests for DocumentReranker.

This test verifies the complete reranking flow:
1. Fetch N documents from search (with original BM25 + vector scores)
2. LLM scores each document on 3 dimensions (actionability, topical_fit, temporal_fit)
3. Compute composite scores (weighted combination of original + LLM scores)
4. Sort by composite score
5. Return top M documents

The test also verifies logging output to show reranking is working in e2e tests.
"""

import pytest

from logic.retrieval.reranker import get_reranker
from logic.retrieval.search_query import SearchResult
from utils.logging import Logger

logger = Logger.get_logger(suffix="test-reranker")


class TestDocumentReranker:
    """Test DocumentReranker functionality."""

    @pytest.fixture
    def sample_documents(self):
        """Sample search results for testing.

        These simulate SearchResult objects returned from Azure Search with:
        - chunk_id: Unique identifier
        - content: Document text content
        - title: Document title
        - source: Source identifier
        - score: Original hybrid search score (BM25 + vector, normalized 0-1)
        """
        return [
            SearchResult(
                chunk_id="chunk-1",
                document_id=1,
                chunk_index=0,
                content="To create an Azure VM, use the az vm create command with required parameters like resource group, name, and image. Example: az vm create --resource-group myRG --name myVM --image UbuntuLTS --size Standard_B2s. After creation, verify with az vm show.",
                title="Create Azure Virtual Machine - CLI Reference",
                score=0.85,  # High original score (good semantic match)
                source="azure-docs",
                vendor="azure",
                tags=["compute", "vm"],
                document_version=1,
                git_sha="abc123",
                content_type="markdown",
                chunking_strategy="semantic",
                preceding_context=None,
                following_context=None,
                last_scraped_at="2025-01-15T10:00:00Z",
                indexed_at="2025-01-15T10:30:00Z",
            ),
            SearchResult(
                chunk_id="chunk-2",
                document_id=2,
                chunk_index=0,
                content="Azure provides various compute options including Virtual Machines, Container Instances, and App Services. Each has different use cases and pricing models. Consider your workload requirements when choosing.",
                title="Azure Compute Services Overview",
                score=0.75,  # Medium original score (conceptual match)
                source="azure-docs",
                vendor="azure",
                tags=["compute", "overview"],
                document_version=1,
                git_sha="abc124",
                content_type="markdown",
                chunking_strategy="semantic",
                preceding_context=None,
                following_context=None,
                last_scraped_at="2025-01-15T10:00:00Z",
                indexed_at="2025-01-15T10:30:00Z",
            ),
            SearchResult(
                chunk_id="chunk-3",
                document_id=3,
                chunk_index=0,
                content="Virtual machine pricing depends on the size, region, and operating system. Use the Azure pricing calculator to estimate costs. Pay-as-you-go and reserved instances available.",
                title="Azure VM Pricing",
                score=0.70,  # Lower original score (tangentially related)
                source="azure-docs",
                vendor="azure",
                tags=["pricing", "vm"],
                document_version=1,
                git_sha="abc125",
                content_type="markdown",
                chunking_strategy="semantic",
                preceding_context=None,
                following_context=None,
                last_scraped_at="2025-01-15T10:00:00Z",
                indexed_at="2025-01-15T10:30:00Z",
            ),
            SearchResult(
                chunk_id="chunk-4",
                document_id=4,
                chunk_index=0,
                content="Step 1: Install Azure CLI. Step 2: Login with az login. Step 3: Create resource group with az group create. Step 4: Create VM with az vm create specifying all required parameters. Step 5: Connect via SSH or RDP.",
                title="Azure VM Quick Start Guide",
                score=0.68,  # Lower original score but HIGH actionability
                source="azure-docs",
                vendor="azure",
                tags=["quickstart", "vm"],
                document_version=1,
                git_sha="abc126",
                content_type="markdown",
                chunking_strategy="semantic",
                preceding_context=None,
                following_context=None,
                last_scraped_at="2025-01-15T10:00:00Z",
                indexed_at="2025-01-15T10:30:00Z",
            ),
            SearchResult(
                chunk_id="chunk-5",
                document_id=5,
                chunk_index=0,
                content="Azure Virtual Machines (VMs) are on-demand, scalable computing resources. VMs give you flexibility of virtualization without buying and maintaining physical hardware.",
                title="What is Azure Virtual Machines?",
                score=0.82,  # High original score but LOW actionability
                source="azure-docs",
                vendor="azure",
                tags=["overview", "vm"],
                document_version=1,
                git_sha="abc127",
                content_type="markdown",
                chunking_strategy="semantic",
                preceding_context=None,
                following_context=None,
                last_scraped_at="2025-01-15T10:00:00Z",
                indexed_at="2025-01-15T10:30:00Z",
            ),
        ]

    @pytest.mark.asyncio
    async def test_reranker_initialization(self):
        """Test that reranker initializes with Langfuse prompt."""
        reranker = get_reranker()

        assert reranker is not None
        assert reranker.prompt_name == "document-reranking"
        assert reranker.langfuse_client is not None
        assert reranker.model_router is not None

    @pytest.mark.asyncio
    async def test_rerank_basic(self, sample_documents):
        """Test basic reranking functionality.

        Verifies:
        1. All documents receive LLM scores
        2. Composite scores are computed correctly
        3. Documents are sorted by composite score
        4. Actionability-focused documents rank higher
        """
        logger.info("\n" + "=" * 80)
        logger.info("TEST: Basic Reranking Flow")
        logger.info("=" * 80)

        reranker = get_reranker()
        query = "How do I create an Azure virtual machine?"

        logger.info(f"\nQuery: {query}")
        logger.info(f"Input: {len(sample_documents)} documents")
        logger.info("\nOriginal Document Scores (from Azure Search):")
        for doc in sample_documents:
            logger.info(f"  Chunk {doc.chunk_id}: {doc.score:.2f} - {doc.title[:60]}")

        # Rerank - this will trigger LLM scoring
        reranked_docs = await reranker.rerank(
            query=query, documents=sample_documents, top_n=3, vendor="azure"
        )

        logger.info(f"\n✓ Reranked to top {len(reranked_docs)} documents")
        logger.info("\nReranked Results (with LLM scores):")
        for i, doc in enumerate(reranked_docs, 1):
            logger.info(f"\n  Rank {i}: Chunk {doc.chunk_id}")
            logger.info(f"    Title: {doc.title[:60]}")
            logger.info(f"    Original Score: {doc.score:.2f}")
            logger.info("    LLM Scores:")
            logger.info(f"      - Actionability: {doc.actionability}/5")
            logger.info(f"      - Topical Fit:   {doc.topical_fit}/5")
            logger.info(f"      - Temporal Fit:  {doc.temporal_fit}/5")
            logger.info(f"    Composite Score: {doc.composite_score:.3f}")
            logger.info(f"    Reasoning: {doc.reasoning[:100]}...")

        # Assertions with logging
        logger.info("\n🔍 Running Assertions:")

        logger.info("  ✓ Assertion 1: Checking document count = 3")
        assert len(reranked_docs) == 3, "Should return exactly 3 documents"
        logger.info(f"    ✅ Pass: Returned {len(reranked_docs)} documents")

        logger.info("  ✓ Assertion 2: All documents have required score attributes")
        assert all(hasattr(doc, "composite_score") for doc in reranked_docs)
        assert all(hasattr(doc, "actionability") for doc in reranked_docs)
        assert all(hasattr(doc, "topical_fit") for doc in reranked_docs)
        assert all(hasattr(doc, "temporal_fit") for doc in reranked_docs)
        logger.info(
            "    ✅ Pass: All documents have composite_score, actionability, topical_fit, temporal_fit"
        )

        logger.info("  ✓ Assertion 3: Documents sorted by composite score (descending)")
        scores = [doc.composite_score for doc in reranked_docs]
        logger.info(f"    Scores: {[f'{s:.3f}' for s in scores]}")
        assert scores == sorted(scores, reverse=True), (
            "Documents not sorted by composite score"
        )
        logger.info("    ✅ Pass: Documents correctly sorted")

        logger.info("  ✓ Assertion 4: Top document has high actionability")
        logger.info(
            f"    Top document: Chunk {reranked_docs[0].chunk_id} (actionability={reranked_docs[0].actionability}/5)"
        )
        assert reranked_docs[0].chunk_id in ["chunk-1", "chunk-4"], (
            f"Expected highly actionable doc, got chunk {reranked_docs[0].chunk_id}"
        )
        assert reranked_docs[0].actionability >= 4, (
            f"Top doc actionability too low: {reranked_docs[0].actionability}"
        )
        logger.info(
            f"    ✅ Pass: Top document is highly actionable (chunk {reranked_docs[0].chunk_id}, score {reranked_docs[0].actionability}/5)"
        )

        logger.info("\n" + "=" * 80)
        logger.info("✅ All Assertions Passed: Reranking works correctly")
        logger.info("=" * 80)

    @pytest.mark.asyncio
    async def test_rerank_simulates_search_flow(self, sample_documents):
        """Test that simulates the actual search flow: fetch 5, rerank to top 2.

        This mimics the real flow in search_tools.py:
        - Fetch fetch_k documents (e.g., 5)
        - LLM scores all 5
        - Sort by composite score
        - Return top_n (e.g., 2)
        """
        logger.info("\n" + "=" * 80)
        logger.info("TEST: Simulated Search Flow (Fetch 5 → Rerank to Top 2)")
        logger.info("=" * 80)

        reranker = get_reranker()
        query = "Azure VM creation"

        fetch_k = 5
        top_n = 2

        logger.info(f"\nQuery: {query}")
        logger.info(f"Fetch: {fetch_k} documents from search")
        logger.info(f"Rerank to: {top_n} documents")

        # Simulate: fetch 5 documents from search
        logger.info(
            f"\nStep 1: Fetched {len(sample_documents)} documents from Azure Search"
        )
        for doc in sample_documents:
            logger.info(f"  Chunk {doc.chunk_id}: score={doc.score:.2f}")

        # Step 2-5: LLM scores all, computes composite, sorts, trims
        logger.info("\nStep 2-5: LLM reranking...")
        reranked_docs = await reranker.rerank(
            query=query,
            documents=sample_documents,
            top_n=top_n,  # Return only top 2
            vendor="azure",
        )

        logger.info(f"\n✓ Returned top {len(reranked_docs)} documents:")
        for i, doc in enumerate(reranked_docs, 1):
            logger.info(
                f"  {i}. Chunk {doc.chunk_id}: composite={doc.composite_score:.3f}, actionability={doc.actionability}/5"
            )

        # Assertions with logging
        logger.info("\n🔍 Running Assertions:")

        logger.info(f"  ✓ Assertion 1: Document count = {top_n}")
        assert len(reranked_docs) == top_n, f"Should return exactly {top_n} documents"
        logger.info(f"    ✅ Pass: Returned {len(reranked_docs)} documents")

        logger.info("  ✓ Assertion 2: Documents sorted correctly")
        logger.info(
            f"    Doc 1 score: {reranked_docs[0].composite_score:.3f}, Doc 2 score: {reranked_docs[1].composite_score:.3f}"
        )
        assert reranked_docs[0].composite_score >= reranked_docs[1].composite_score, (
            "Documents not sorted correctly"
        )
        logger.info("    ✅ Pass: Documents correctly sorted")

        logger.info("\n✅ Flow works correctly: fetch N → rerank to top M")
        logger.info("=" * 80)

    @pytest.mark.asyncio
    async def test_rerank_empty_documents(self):
        """Test reranking with empty document list."""
        logger.info("\n" + "=" * 80)
        logger.info("TEST: Empty Documents Edge Case")
        logger.info("=" * 80)

        reranker = get_reranker()

        logger.info("\nTesting with empty document list...")
        reranked_docs = await reranker.rerank(query="test query", documents=[], top_n=5)

        logger.info("\n🔍 Running Assertion:")
        logger.info("  ✓ Assertion: Empty input returns empty output")
        assert len(reranked_docs) == 0
        logger.info(
            f"    ✅ Pass: Returned {len(reranked_docs)} documents (expected 0)"
        )

        logger.info("\n✅ Edge case handled correctly")
        logger.info("=" * 80)

    @pytest.mark.asyncio
    async def test_rerank_scoring_dimensions(self, sample_documents):
        """Test that all scoring dimensions are present and valid.

        Verifies:
        1. LLM scores are in valid range (1-5)
        2. Composite scores are normalized (0-1)
        3. Reasoning is provided for each score
        4. Composite = weighted combination of all scores
        """
        logger.info("\n" + "=" * 80)
        logger.info("TEST: Scoring Dimensions Validation")
        logger.info("=" * 80)

        reranker = get_reranker()
        query = "How do I create an Azure VM with specific configurations?"

        logger.info(f"\nQuery: {query}")
        reranked_docs = await reranker.rerank(
            query=query, documents=sample_documents, top_n=3, vendor="azure"
        )

        logger.info("\nValidating Scoring Dimensions:")
        logger.info("\n🔍 Running Assertions for Each Document:")

        for i, doc in enumerate(reranked_docs, 1):
            logger.info(f"\n  Document {i} (Chunk {doc.chunk_id}):")
            logger.info(f"    Actionability: {doc.actionability}/5")
            logger.info(f"    Topical Fit:   {doc.topical_fit}/5")
            logger.info(f"    Temporal Fit:  {doc.temporal_fit}/5")
            logger.info(f"    Original:      {doc.score:.3f}")
            logger.info(f"    Composite:     {doc.composite_score:.3f}")

            # Verify composite score calculation
            # Weights: 30% original, 40% actionability, 20% topical, 10% temporal
            expected_composite = (
                0.3 * doc.score
                + 0.4 * (doc.actionability / 5.0)
                + 0.2 * (doc.topical_fit / 5.0)
                + 0.1 * (doc.temporal_fit / 5.0)
            )
            logger.info(f"    Expected:      {expected_composite:.3f}")
            match = abs(doc.composite_score - expected_composite) < 0.001
            logger.info(f"    Match: {'✓' if match else '✗'}")

            # Assertions
            logger.info("    ✓ Checking score ranges...")
            assert 1 <= doc.actionability <= 5, (
                f"Actionability out of range: {doc.actionability}"
            )
            assert 1 <= doc.topical_fit <= 5, (
                f"Topical fit out of range: {doc.topical_fit}"
            )
            assert 1 <= doc.temporal_fit <= 5, (
                f"Temporal fit out of range: {doc.temporal_fit}"
            )
            assert 0 <= doc.composite_score <= 1, (
                f"Composite score out of range: {doc.composite_score}"
            )
            logger.info("      ✅ All scores in valid ranges")

            logger.info("    ✓ Checking reasoning exists...")
            assert doc.reasoning and len(doc.reasoning) > 0, "Missing reasoning"
            logger.info(f"      ✅ Reasoning provided ({len(doc.reasoning)} chars)")

            logger.info("    ✓ Checking composite score calculation...")
            assert abs(doc.composite_score - expected_composite) < 0.001, (
                f"Composite score mismatch: {doc.composite_score} != {expected_composite}"
            )
            logger.info("      ✅ Composite score correctly calculated")

        logger.info("\n✅ All scoring dimensions valid for all documents")
        logger.info("=" * 80)

    @pytest.mark.asyncio
    async def test_explain_ranking(self, sample_documents):
        """Test the explain_ranking utility method."""
        logger.info("\n" + "=" * 80)
        logger.info("TEST: Explain Ranking Utility")
        logger.info("=" * 80)

        reranker = get_reranker()
        query = "Create Azure VM"

        logger.info(f"\nQuery: {query}")
        logger.info("Getting top ranked document...")

        reranked_docs = await reranker.rerank(
            query=query, documents=sample_documents, top_n=1, vendor="azure"
        )

        logger.info(f"\nTop document: Chunk {reranked_docs[0].chunk_id}")
        logger.info(f"  Composite score: {reranked_docs[0].composite_score:.3f}")

        # Get explanation for top document
        explanation = reranker.explain_ranking(reranked_docs[0])
        logger.info(f"\nExplanation:\n{explanation}")

        # Assertions
        logger.info("\n🔍 Running Assertions:")

        logger.info("  ✓ Assertion 1: Explanation contains 'scored'")
        assert "scored" in explanation.lower()
        logger.info("    ✅ Pass: Contains scoring information")

        logger.info("  ✓ Assertion 2: Explanation contains 'actionability'")
        assert "actionability" in explanation.lower()
        logger.info("    ✅ Pass: Contains actionability information")

        logger.info("  ✓ Assertion 3: Explanation contains topic matching info")
        assert (
            "topic match" in explanation.lower() or "topical fit" in explanation.lower()
        )
        logger.info("    ✅ Pass: Contains topical fit information")

        logger.info("  ✓ Assertion 4: Explanation includes actionability score")
        assert str(reranked_docs[0].actionability) in explanation
        logger.info(
            f"    ✅ Pass: Includes actionability score ({reranked_docs[0].actionability})"
        )

        logger.info("\n✅ Explain ranking utility works correctly")
        logger.info("=" * 80)
