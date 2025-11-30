"""
Integration tests for Azure AI Search with real Azure services.

These tests require valid Azure credentials and will make actual API calls.
They test the full end-to-end workflow:
1. Document ingestion → chunking
2. Embedding generation (Azure OpenAI)
3. Search index creation (Azure AI Search)
4. Chunk indexing with embeddings
5. Hybrid search queries
6. Cleanup

Set ENV_FOR_DYNACONF=testing to run these tests.
Ensure .secrets.toml has valid Azure credentials.
"""

import hashlib
import time
import pytest
import pytest_asyncio
from datetime import datetime, UTC

from applications.processing.chunk_documents import DocumentChunkingOrchestrator
from applications.indexing.index_chunks import ChunkIndexingOrchestrator
from data.repositories.document_repository import DocumentRepository
from data.repositories.chunk_repository import ChunkRepository
from data.schemas.document import CreateDocumentSchema
from logic.retrieval.azure_search_client import get_search_client
from logic.retrieval.search_query import SearchQuery, SearchFilters
from utils.exceptions import ValidationException


# Mark all tests in this module as integration tests
pytestmark = pytest.mark.integration


@pytest_asyncio.fixture
async def azure_search_azure_search_db_session(test_engine):
    """
    Non-transactional database session for Azure Search tests.

    Azure Search tests need real persisted data since Azure Search is an external service
    that can't participate in database transactions. This fixture commits data to the database
    and manually cleans it up after the test.
    """
    from sqlalchemy.ext.asyncio import AsyncSession
    from sqlalchemy.orm import sessionmaker

    async_session = sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with async_session() as session:
        yield session
        # Session will be closed automatically


@pytest_asyncio.fixture
async def cleanup_test_index():
    """
    Fixture to ensure test index is cleaned up after tests.

    This runs after each test to delete any test documents from the search index.
    """
    test_doc_ids = []

    yield test_doc_ids

    # Cleanup: delete all test documents from search index
    if test_doc_ids:
        try:
            search_client = get_search_client()
            for doc_id in test_doc_ids:
                await search_client.delete_by_document_id(doc_id)
        except Exception as e:
            print(f"Cleanup warning: Failed to delete test documents: {e}")


@pytest_asyncio.fixture
async def test_document(azure_search_azure_search_db_session):
    """
    Create a test document for integration testing.

    Uses a non-transactional session since Azure Search needs persisted data.
    Cleanup is handled manually after the test.
    """
    doc_repo = DocumentRepository(azure_search_azure_search_db_session)

    # Realistic test content about Azure Virtual Networks
    test_content = """# Azure Virtual Network Overview

## Introduction

Azure Virtual Network (VNet) is the fundamental building block for your private network in Azure. VNet enables many types of Azure resources, such as Azure Virtual Machines (VM), to securely communicate with each other, the internet, and on-premises networks.

## Key Concepts

### Address Space

When you create a VNet, you must specify a custom private IP address space using public and private (RFC 1918) addresses. Azure assigns resources in a virtual network a private IP address from the address space that you assign.

### Subnets

Subnets enable you to segment the virtual network into one or more sub-networks and allocate a portion of the virtual network's address space to each subnet. You can then deploy Azure resources in a specific subnet.

### Regions and Subscriptions

A VNet is scoped to a single region/location; however, multiple virtual networks from different regions can be connected together using Virtual Network Peering.

## Security Features

### Network Security Groups

You can filter network traffic to and from Azure resources in an Azure virtual network with a network security group. A network security group contains security rules that allow or deny inbound network traffic to, or outbound network traffic from, several types of Azure resources.

### Application Security Groups

Application security groups enable you to configure network security as a natural extension of an application's structure, allowing you to group virtual machines and define network security policies based on those groups.

### Azure Firewall

Azure Firewall is a managed, cloud-based network security service that protects your Azure Virtual Network resources. It's a fully stateful firewall as a service with built-in high availability and unrestricted cloud scalability.

## Connectivity Options

### VPN Gateway

A VPN gateway is a specific type of virtual network gateway that is used to send encrypted traffic between an Azure virtual network and an on-premises location over the public Internet.

### ExpressRoute

ExpressRoute lets you extend your on-premises networks into the Microsoft cloud over a private connection with the help of a connectivity provider.

### Virtual Network Peering

Virtual network peering enables you to seamlessly connect two or more Virtual Networks in Azure. The virtual networks appear as one for connectivity purposes.

## Best Practices

1. Plan your address space carefully to avoid overlapping with on-premises networks
2. Use network security groups to control traffic flow
3. Implement a hub-and-spoke network topology for better management
4. Use Azure Firewall for centralized network security
5. Monitor your virtual networks using Azure Network Watcher

## Conclusion

Azure Virtual Networks provide the foundation for building secure, isolated networks in Azure. Understanding VNets and their features is essential for any Azure architect or administrator.
"""

    content_hash = hashlib.sha256(test_content.encode()).hexdigest()

    # Use unique URL with timestamp
    unique_url = f"https://docs.microsoft.com/azure/vnet/test-{time.time()}.md"

    doc_data = CreateDocumentSchema(
        url=unique_url,
        title="Azure Virtual Network Overview - Integration Test",
        source="azure-docs",
        content=test_content,
        content_type="markdown",
        content_hash=content_hash,
        status="pending",
        doc_metadata={
            "vendor": "azure",
            "tags": ["networking", "vnet", "security"],
            "category": "networking",
        },
        last_scraped_at=datetime.now(UTC).replace(tzinfo=None),
    )

    doc = await doc_repo.create(doc_data)
    await azure_search_azure_search_db_session.commit()

    yield doc

    # Cleanup: Delete document and its chunks from database after test
    try:
        from data.repositories.chunk_repository import ChunkRepository

        chunk_repo = ChunkRepository(azure_search_azure_search_db_session)
        chunks = await chunk_repo.get_by_document_id(doc.id)
        for chunk in chunks:
            await azure_search_azure_search_db_session.delete(chunk)

        await azure_search_azure_search_db_session.delete(doc)
        await azure_search_azure_search_db_session.commit()
        print(f"\n✓ Cleaned up document {doc.id} from database")
    except Exception as e:
        print(f"\n⚠️  Failed to clean up document {doc.id}: {e}")


class TestAzureSearchIntegration:
    """
    Integration tests for Azure AI Search with real Azure services.

    WARNING: These tests make real API calls and may incur costs.
    """

    @pytest.mark.asyncio
    async def test_create_search_index(self):
        """
        Test creating the Azure AI Search index with the actual service.

        This verifies that:
        - Azure Search credentials are valid
        - Index schema is correct
        - Index can be created successfully
        """
        search_client = get_search_client()

        # Create or update the index
        result = await search_client.create_or_update_index()

        assert result["index_name"] is not None
        assert result["field_count"] > 0
        assert result["vector_dimensions"] == 1536

        print(
            f"\n✓ Index created: {result['index_name']} with {result['field_count']} fields"
        )

    @pytest.mark.asyncio
    async def test_end_to_end_indexing_workflow(
        self, azure_search_db_session, test_document, cleanup_test_index
    ):
        """
        Test the complete end-to-end workflow with real Azure services.

        Workflow:
        1. Create search index
        2. Chunk document
        3. Generate embeddings (Azure OpenAI)
        4. Index chunks with embeddings (Azure AI Search)
        5. Verify chunks are indexed

        This is the most comprehensive integration test.
        """
        # Track document for cleanup
        cleanup_test_index.append(test_document.id)

        # Step 1: Ensure search index exists
        search_client = get_search_client()
        await search_client.create_or_update_index()

        # Step 2: Chunk the document
        chunk_orchestrator = DocumentChunkingOrchestrator(azure_search_db_session)
        chunk_result = await chunk_orchestrator.process_document(
            document_id=test_document.id,
            generate_embeddings=False,  # We'll do embeddings in next step
            index_in_search=False,  # We'll index separately
        )
        await azure_search_db_session.commit()

        assert chunk_result["status"] == "processed"
        assert chunk_result["chunks_created"] > 0

        chunks_created = chunk_result["chunks_created"]
        print(f"\n✓ Document chunked into {chunks_created} chunks")

        # Verify chunks in database
        chunk_repo = ChunkRepository(azure_search_db_session)
        chunks = await chunk_repo.get_by_document_id(test_document.id)
        assert len(chunks) == chunks_created

        # Step 3 & 4: Generate embeddings and index (using ChunkIndexingOrchestrator)
        indexing_orchestrator = ChunkIndexingOrchestrator(azure_search_db_session)

        index_result = await indexing_orchestrator.index_document(
            document_id=test_document.id,
            generate_embeddings=True,  # Real Azure OpenAI call
            embedding_model="text-embedding-ada-002",
            batch_size=16,
        )
        await azure_search_db_session.commit()

        assert index_result["total"] == chunks_created
        assert index_result["embeddings_generated"] == chunks_created
        assert index_result["uploaded"] == chunks_created
        assert index_result["failed"] == 0

        print(
            f"✓ Generated embeddings for {index_result['embeddings_generated']} chunks"
        )
        print(f"✓ Indexed {index_result['uploaded']} chunks in Azure AI Search")

        # Step 5: Verify chunks have embeddings in database
        chunks_with_embeddings = await chunk_repo.get_by_document_id(test_document.id)
        assert all(chunk.embedding is not None for chunk in chunks_with_embeddings)
        assert all(
            chunk.embedding_model == "text-embedding-ada-002"
            for chunk in chunks_with_embeddings
        )
        assert all(len(chunk.embedding) == 1536 for chunk in chunks_with_embeddings)

        print(
            f"✓ All {len(chunks_with_embeddings)} chunks have valid 1536-dim embeddings"
        )

        # Step 6: Wait briefly for Azure Search to index (eventual consistency)
        import asyncio

        await asyncio.sleep(2)

        print("\n✓ End-to-end indexing workflow completed successfully")

    @pytest.mark.asyncio
    async def test_hybrid_search_query(
        self, azure_search_azure_search_db_session, test_document, cleanup_test_index
    ):
        """
        Test hybrid search with real Azure services.

        This test:
        1. Indexes test document with embeddings
        2. Performs hybrid search (BM25 + vector)
        3. Verifies search results
        """
        # Track document for cleanup
        cleanup_test_index.append(test_document.id)

        # Setup: Ensure index exists and clean stale data
        search_client = get_search_client()
        await search_client.create_or_update_index()

        # Clean up any stale data from previous test runs
        try:
            await search_client.delete_by_document_id(test_document.id)
            import asyncio

            await asyncio.sleep(2)
            print(f"\n✓ Cleaned stale data for document {test_document.id}")
        except Exception:
            pass  # No stale data

        # Chunk and index the document
        chunk_orchestrator = DocumentChunkingOrchestrator(
            azure_search_azure_search_db_session
        )
        await chunk_orchestrator.process_document(
            document_id=test_document.id,
            generate_embeddings=False,
            index_in_search=False,
        )
        await azure_search_azure_search_db_session.commit()

        # Generate embeddings and index
        indexing_orchestrator = ChunkIndexingOrchestrator(
            azure_search_azure_search_db_session
        )
        result = await indexing_orchestrator.index_document(
            document_id=test_document.id, generate_embeddings=True
        )
        await azure_search_azure_search_db_session.commit()

        expected_chunks = result["uploaded"]
        print(f"\n✓ Uploaded {expected_chunks} chunks to Azure Search")

        # Poll for document to be searchable (eventual consistency)
        query_interface = SearchQuery()
        max_retries = 10
        retry_delay = 3

        for attempt in range(max_retries):
            await asyncio.sleep(retry_delay)

            test_results = await query_interface.search(
                query="network security",
                use_vector=True,
                top_k=20,
            )

            found = [r for r in test_results if r.document_id == test_document.id]

            if len(found) > 0:
                print(f"✓ Document searchable after {(attempt + 1) * retry_delay}s")
                break

            if attempt < max_retries - 1:
                print(f"  Polling... ({attempt + 1}/{max_retries})")
        else:
            print(f"\n⚠️  Timeout waiting for document {test_document.id}")

        # Test 1: Hybrid search with relevant query
        query_interface = SearchQuery()

        results = await query_interface.search(
            query="What are network security groups in Azure VNet?",
            use_vector=True,
            top_k=10,
        )

        assert len(results) > 0, "Should find relevant chunks"

        # Verify result structure
        # Note: Filter to only our test document since other test documents may still be indexed
        test_results = [r for r in results if r.document_id == test_document.id]

        # Debug: Log what document IDs were actually found
        if len(test_results) == 0:
            found_doc_ids = [r.document_id for r in results]
            print(f"\n⚠️  Test document {test_document.id} not found in results")
            print(f"    Found document IDs: {found_doc_ids}")
            print(
                f"    Expected document_id: {test_document.id} (type: {type(test_document.id)})"
            )
            if results:
                print(
                    f"    Sample result document_id: {results[0].document_id} (type: {type(results[0].document_id)})"
                )

        assert len(test_results) > 0, (
            f"Should find chunks for document {test_document.id}"
        )

        top_result = test_results[0]
        assert top_result.chunk_id is not None
        assert top_result.document_id == test_document.id
        assert top_result.content is not None
        assert top_result.score > 0
        assert (
            "network security" in top_result.content.lower()
            or "security" in top_result.content.lower()
        )

        print(f"\n✓ Hybrid search found {len(results)} results")
        print(f"  Top result score: {top_result.score:.3f}")
        print(f"  Top result preview: {top_result.content[:100]}...")

        # Test 2: Search with filters
        results_filtered = await query_interface.search(
            query="Azure Virtual Network",
            filters=SearchFilters(vendor="azure", tags=["networking"]),
            use_vector=True,
            top_k=5,
        )

        assert len(results_filtered) > 0
        assert all(r.vendor == "azure" for r in results_filtered)
        assert all("networking" in r.tags for r in results_filtered)

        print(f"✓ Filtered search found {len(results_filtered)} results")

        # Test 3: Keyword-only search
        keyword_results = await query_interface.keyword_search(
            query="ExpressRoute VPN Gateway",
            top_k=5,
        )

        assert len(keyword_results) > 0
        print(f"✓ Keyword search found {len(keyword_results)} results")

        # Test 4: Vector-only search (semantic)
        vector_results = await query_interface.vector_search(
            query="How do I connect my on-premises network to Azure?",
            top_k=5,
        )

        assert len(vector_results) > 0
        print(f"✓ Vector search found {len(vector_results)} results")

    @pytest.mark.asyncio
    async def test_search_by_vendor(
        self, azure_search_db_session, test_document, cleanup_test_index
    ):
        """
        Test vendor-specific search with real Azure services.
        """
        # Track document for cleanup
        cleanup_test_index.append(test_document.id)

        # Setup: Index document
        search_client = get_search_client()
        await search_client.create_or_update_index()

        chunk_orchestrator = DocumentChunkingOrchestrator(azure_search_db_session)
        await chunk_orchestrator.process_document(
            document_id=test_document.id,
            generate_embeddings=False,
            index_in_search=False,
        )
        await azure_search_db_session.commit()

        indexing_orchestrator = ChunkIndexingOrchestrator(azure_search_db_session)
        await indexing_orchestrator.index_document(
            document_id=test_document.id, generate_embeddings=True
        )
        await azure_search_db_session.commit()

        # Wait for indexing
        import asyncio

        await asyncio.sleep(2)

        # Test vendor search
        query_interface = SearchQuery()
        results = await query_interface.search_by_vendor(
            query="virtual network",
            vendor="azure",
            top_k=10,
        )

        assert len(results) > 0
        assert all(r.vendor == "azure" for r in results)

        print(f"\n✓ Vendor search (azure) found {len(results)} results")

    @pytest.mark.asyncio
    async def test_reindexing_document(
        self, azure_search_db_session, test_document, cleanup_test_index
    ):
        """
        Test reindexing a document after updates.

        This verifies:
        1. Initial indexing
        2. Deletion from search index
        3. Reindexing with updated content
        """
        # Track document for cleanup
        cleanup_test_index.append(test_document.id)

        # Setup: Clean stale data first
        search_client = get_search_client()
        await search_client.create_or_update_index()

        # Clean up any stale data from previous test runs
        try:
            await search_client.delete_by_document_id(test_document.id)
            import asyncio

            await asyncio.sleep(2)
            print(f"\n✓ Cleaned stale data for document {test_document.id}")
        except Exception:
            pass  # No stale data

        # Initial indexing
        chunk_orchestrator = DocumentChunkingOrchestrator(azure_search_db_session)
        await chunk_orchestrator.process_document(
            document_id=test_document.id,
            generate_embeddings=False,
            index_in_search=False,
        )
        await azure_search_db_session.commit()

        indexing_orchestrator = ChunkIndexingOrchestrator(azure_search_db_session)
        initial_result = await indexing_orchestrator.index_document(
            document_id=test_document.id, generate_embeddings=True
        )
        await azure_search_db_session.commit()

        initial_chunks = initial_result["uploaded"]
        print(f"\n✓ Initial indexing: {initial_chunks} chunks")

        # Wait for Azure Search indexing to complete (eventual consistency)
        await asyncio.sleep(5)

        # Delete from search index
        delete_result = await indexing_orchestrator.delete_document_from_index(
            document_id=test_document.id
        )

        # The delete should match what we just uploaded (not stale data from previous runs)
        assert delete_result["deleted"] == initial_chunks
        print(f"✓ Deleted {delete_result['deleted']} chunks from search index")

        # Reindex
        reindex_result = await indexing_orchestrator.index_document(
            document_id=test_document.id,
            generate_embeddings=False,  # Already have embeddings
        )
        await azure_search_db_session.commit()

        assert reindex_result["uploaded"] == initial_chunks
        print(f"✓ Reindexed {reindex_result['uploaded']} chunks")

    @pytest.mark.asyncio
    async def test_similar_chunks_search(
        self, azure_search_db_session, test_document, cleanup_test_index
    ):
        """
        Test finding similar chunks using vector similarity.
        """
        # Track document for cleanup
        cleanup_test_index.append(test_document.id)

        # Setup: Index document
        search_client = get_search_client()
        await search_client.create_or_update_index()

        chunk_orchestrator = DocumentChunkingOrchestrator(azure_search_db_session)
        await chunk_orchestrator.process_document(
            document_id=test_document.id,
            generate_embeddings=False,
            index_in_search=False,
        )
        await azure_search_db_session.commit()

        indexing_orchestrator = ChunkIndexingOrchestrator(azure_search_db_session)
        await indexing_orchestrator.index_document(
            document_id=test_document.id, generate_embeddings=True
        )
        await azure_search_db_session.commit()

        # Wait for indexing
        import asyncio

        await asyncio.sleep(2)

        # Get a chunk from the database
        chunk_repo = ChunkRepository(azure_search_db_session)
        chunks = await chunk_repo.get_by_document_id(test_document.id)
        reference_chunk = chunks[0]

        # Find similar chunks
        query_interface = SearchQuery()
        similar_results = await query_interface.get_similar_chunks(
            chunk_content=reference_chunk.content,
            top_k=5,
        )

        assert len(similar_results) > 0
        # The reference chunk itself should be in the results (highest similarity)
        assert any(
            r.chunk_id == f"doc{test_document.id}_chunk{reference_chunk.chunk_index}"
            for r in similar_results
        )

        print(f"\n✓ Found {len(similar_results)} similar chunks")
        print(f"  Top similarity score: {similar_results[0].score:.3f}")


class TestAzureSearchErrorHandling:
    """
    Integration tests for error handling with real Azure services.
    """

    @pytest.mark.asyncio
    async def test_index_chunks_without_embeddings_fails(
        self, azure_search_db_session, test_document, cleanup_test_index
    ):
        """
        Test that indexing chunks without embeddings fails gracefully.
        """
        # Track document for cleanup
        cleanup_test_index.append(test_document.id)

        # Chunk document without embeddings
        chunk_orchestrator = DocumentChunkingOrchestrator(azure_search_db_session)
        await chunk_orchestrator.process_document(
            document_id=test_document.id,
            generate_embeddings=False,  # No embeddings
            index_in_search=False,
        )
        await azure_search_db_session.commit()

        # Try to index without embeddings
        indexing_orchestrator = ChunkIndexingOrchestrator(azure_search_db_session)

        with pytest.raises(ValidationException) as exc_info:
            await indexing_orchestrator.index_document(
                document_id=test_document.id,
                generate_embeddings=False,  # Don't generate
            )

        assert "missing embeddings" in str(exc_info.value).lower()
        print("\n✓ Correctly rejected indexing chunks without embeddings")

    @pytest.mark.asyncio
    async def test_search_empty_index(self):
        """
        Test searching when index has no documents returns empty results.
        """
        # Ensure index exists
        search_client = get_search_client()
        await search_client.create_or_update_index()

        # Search with query that won't match anything
        query_interface = SearchQuery()
        results = await query_interface.search(
            query="NonExistentUniqueQuery12345XYZ",
            use_vector=False,  # Just keyword search
            top_k=10,
        )

        # Should return empty results, not error
        assert isinstance(results, list)
        print(f"\n✓ Empty query returned {len(results)} results (expected behavior)")
