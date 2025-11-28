# Data Pipeline Architecture

The PAC data pipeline transforms raw documentation into searchable, semantically-chunked content with embeddings. This document explains the complete ETL workflow.

## Pipeline Overview

```
┌─────────────┐
│   Sources   │  Azure Docs, AWS Docs, GCP Docs (GitHub repos)
└──────┬──────┘
       │
       ▼
┌─────────────┐
│  Fetching   │  Git clone + file reading OR GitHub API (incremental)
└──────┬──────┘
       │
       ▼
┌─────────────┐
│   Storage   │  PostgreSQL (documents table with content, metadata)
└──────┬──────┘
       │
       ▼
┌─────────────┐
│  Chunking   │  Markdown-aware heading-based greedy packing
└──────┬──────┘
       │
       ▼
┌─────────────┐
│  Embedding  │  Azure OpenAI text-embedding-ada-002 (1536 dims)
└──────┬──────┘
       │
       ▼
┌─────────────┐
│  Indexing   │  Azure AI Search (hybrid BM25 + vector)
└─────────────┘
```

## Phase 1: Document Fetching

### Git Clone Strategy (Bulk)

**Use Case**: Initial ingestion, full refresh

**Implementation**: `logic/fetching/git_repo_fetcher.py`

**Process**:
1. Clone repository with `--depth=1 --filter=blob:none --sparse`
2. Sparse checkout specific documentation paths
3. Walk directory tree and read files
4. Handle encoding (UTF-8, UTF-16 LE with BOM detection)
5. Extract frontmatter metadata (YAML)
6. Generate content hash (SHA-256)

**Performance**:
- Azure docs (~85,000 files): ~2 min clone + 3 min processing
- Memory efficient: streaming file reads
- Disk usage: ~500MB (sparse checkout)

**Code Example**:
```python
from logic.fetching.git_repo_fetcher import GitRepoFetcher

fetcher = GitRepoFetcher(
    source_name="azure",
    repo_url="https://github.com/MicrosoftDocs/azure-docs.git",
    base_path="articles",
    file_patterns=["*.md"],
)

documents = await fetcher.fetch_all()
# Returns List[FetchedDocument] with content, metadata, hash
```

### GitHub API Strategy (Incremental)

**Use Case**: Incremental updates, CI/CD pipelines

**Implementation**: `logic/fetching/github_api_fetcher.py`

**Process**:
1. Use GitHub API to fetch file tree
2. Compare with last scrape timestamp
3. Download only changed files
4. Same parsing as git clone strategy

**Performance**:
- API rate limits: 5000 requests/hour (authenticated)
- Faster for small updates (<100 files)
- No disk usage for cloning

**Code Example**:
```python
from logic.fetching.github_api_fetcher import GitHubApiFetcher

fetcher = GitHubApiFetcher(
    source_name="azure",
    repo_url="https://github.com/MicrosoftDocs/azure-docs.git",
    base_path="articles",
    github_token=os.getenv("GITHUB_TOKEN"),
)

documents = await fetcher.fetch_updated_since(
    since=datetime(2024, 11, 1, tzinfo=UTC)
)
```

### Encoding Handling

**Challenge**: Microsoft docs use UTF-16 LE with BOM

**Solution**:
```python
# Detect and decode properly
raw_bytes = file_path.read_bytes()

# Try UTF-16 LE with BOM first
if raw_bytes.startswith(b'\xff\xfe'):
    content = raw_bytes.decode('utf-16-le')
else:
    # Fallback to UTF-8
    content = raw_bytes.decode('utf-8', errors='ignore')
```

## Phase 2: Document Storage

### Data Model

**Table**: `documents`

```sql
CREATE TABLE documents (
    id SERIAL PRIMARY KEY,
    url TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    source TEXT NOT NULL,  -- 'azure', 'aws', 'gcp'
    content TEXT NOT NULL,
    content_type TEXT DEFAULT 'markdown',
    content_hash TEXT NOT NULL,  -- SHA-256
    status TEXT DEFAULT 'pending',  -- 'pending', 'processing', 'processed', 'failed'
    doc_metadata JSONB DEFAULT '{}',
    git_sha TEXT,  -- Git commit SHA for versioning
    last_scraped_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_documents_source ON documents(source);
CREATE INDEX idx_documents_status ON documents(status);
CREATE INDEX idx_documents_hash ON documents(content_hash);
```

### Repository Pattern

**Implementation**: `data/repositories/document_repository.py`

**Key Methods**:
```python
class DocumentRepository:
    async def create(self, document_data: CreateDocumentSchema) -> Document
    async def get_by_url(self, url: str) -> Optional[Document]
    async def get_by_content_hash(self, hash: str) -> Optional[Document]
    async def upsert(self, document_data) -> tuple[Document, bool]
    async def get_pending_processing(self, limit: int) -> List[Document]
```

### Upsert Logic

**Deduplication Strategy**:
```python
# Check if document exists by URL
existing = await doc_repo.get_by_url(url)

if existing:
    # Check if content changed
    if existing.content_hash != new_hash:
        # Update document, mark as 'pending' for reprocessing
        await doc_repo.update(existing.id, {..., status='pending'})
        return (updated_doc, False)  # Not new
    else:
        # Content unchanged, skip
        return (existing, False)
else:
    # New document
    await doc_repo.create(document_data)
    return (new_doc, True)  # Is new
```

### Ingestion Orchestrator

**Implementation**: `applications/ingestion/ingest_documents.py`

**Process**:
```python
class DocumentIngestionOrchestrator:
    async def ingest_from_source(
        self,
        source: str,
        force_refresh: bool = False,
        limit: Optional[int] = None,
        process_immediately: bool = False,
    ) -> Dict[str, Any]:
        # 1. Select fetcher (git clone or GitHub API)
        # 2. Fetch documents
        # 3. Upsert to database
        # 4. Optionally trigger processing
        # 5. Return statistics
```

## Phase 3: Document Chunking

### Chunking Strategy

**Algorithm**: Markdown-aware heading-based greedy packing

**Implementation**: `logic/chunking/markdown_chunker.py`

**Parameters**:
- Target tokens: 750 (optimal for retrieval)
- Overlap tokens: 125 (preserves context)
- Tokenizer: tiktoken (cl100k_base for GPT-3.5/4)

**Process**:
1. Parse markdown to extract heading hierarchy (h1-h6)
2. Split content at heading boundaries into sections
3. Track heading path (e.g., "Setup > Installation > Prerequisites")
4. Greedily pack sections into chunks targeting 750 tokens
5. Add 125 token overlap from previous chunk
6. For sections >750 tokens, split at paragraph boundaries
7. Store preceding/following context (100 tokens each)

**Why This Approach**:
- ✅ Preserves document structure (headings kept intact)
- ✅ Maintains semantic coherence (related content stays together)
- ✅ Optimal retrieval chunk size (not too small, not too large)
- ✅ Context preservation (overlap + surrounding snippets)

**Code Example**:
```python
from logic.chunking.markdown_chunker import MarkdownChunker

chunker = MarkdownChunker(target_tokens=750, overlap_tokens=125)

chunks = chunker.chunk_document(
    content=document.content,
    metadata={"source": "azure", "vendor": "azure"}
)

for chunk in chunks:
    print(f"Chunk {chunk.chunk_index}")
    print(f"  Tokens: {chunk.token_count}")
    print(f"  Headings: {chunk.metadata['heading_paths']}")
    print(f"  Content: {chunk.content[:100]}...")
```

### Chunk Data Model

**Table**: `chunks`

```sql
CREATE TABLE chunks (
    id SERIAL PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    chunking_strategy TEXT DEFAULT 'markdown',
    token_count INTEGER NOT NULL,
    embedding VECTOR(1536),  -- pgvector type
    embedding_model TEXT,
    preceding_context TEXT,
    following_context TEXT,
    chunk_metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(document_id, chunk_index)
);

CREATE INDEX idx_chunks_document ON chunks(document_id);
CREATE INDEX idx_chunks_embedding ON chunks USING ivfflat (embedding vector_cosine_ops);
```

### Chunk Repository

**Implementation**: `data/repositories/chunk_repository.py`

**Key Methods**:
```python
class ChunkRepository:
    async def create_many(self, chunks: List[CreateChunkSchema]) -> List[Chunk]
    async def get_by_document_id(self, doc_id: int) -> List[Chunk]
    async def delete_by_document_id(self, doc_id: int) -> int
    async def get_chunks_without_embeddings(self, limit: int) -> List[Chunk]
    async def update_embeddings(self, chunk_id: int, embedding: List[float], model: str)
```

### Chunking Orchestrator

**Implementation**: `applications/processing/chunk_documents.py`

**Process**:
```python
class DocumentChunkingOrchestrator:
    async def process_document(
        self,
        document_id: int,
        generate_embeddings: bool = True,
        index_in_search: bool = True,
    ) -> Dict[str, Any]:
        # 1. Fetch document
        # 2. Update status to 'processing'
        # 3. Delete existing chunks (if reprocessing)
        # 4. Chunk document
        # 5. Store chunks in database
        # 6. Generate embeddings (if requested)
        # 7. Index in search (if requested)
        # 8. Update status to 'processed'
        # 9. Return statistics
```

## Phase 4: Embedding Generation

### Azure OpenAI Integration

**Model**: text-embedding-ada-002
**Dimensions**: 1536
**Cost**: $0.0001 per 1K tokens

**Implementation**: `tools/azure_openai.py`

**Batch Processing**:
```python
class AzureOpenAIClient:
    def generate_embeddings(
        self,
        texts: List[str],
        model: str = "text-embedding-ada-002"
    ) -> List[List[float]]:
        # Batch up to 16 texts per API call (OpenAI limit)
        # Returns list of 1536-dimensional vectors
```

**Orchestrator Integration**:
```python
# In ChunkIndexingOrchestrator
async def _generate_embeddings_batch(
    self,
    chunks: List[Chunk],
    model: str = "text-embedding-ada-002",
    batch_size: int = 100,
) -> int:
    # Process in batches of 100 chunks
    for batch in chunks[::100]:
        texts = [chunk.content for chunk in batch]
        embeddings = self.openai_client.generate_embeddings(texts, model)

        # Update database
        for chunk, embedding in zip(batch, embeddings):
            await chunk_repo.update_embeddings(
                chunk_id=chunk.id,
                embedding=embedding,
                model=model
            )

    await session.flush()
    return len(chunks)
```

**Error Handling**:
- Retry logic with exponential backoff
- Rate limit handling (429 errors)
- Partial batch recovery
- Transaction rollback on failure

## Phase 5: Search Indexing

### Azure AI Search Schema

**Implementation**: `logic/retrieval/search_index_schema.py`

**Index Schema**:
```python
{
    "name": "pac-chunks",
    "fields": [
        {"name": "chunk_id", "type": "Edm.Int32", "key": True},
        {"name": "document_id", "type": "Edm.Int32", "filterable": True},
        {"name": "chunk_index", "type": "Edm.Int32"},
        {"name": "content", "type": "Edm.String", "searchable": True},
        {"name": "content_vector", "type": "Collection(Edm.Single)", "dimensions": 1536, "vectorSearchProfile": "vector-profile"},
        {"name": "title", "type": "Edm.String", "searchable": True},
        {"name": "source", "type": "Edm.String", "filterable": True, "facetable": True},
        {"name": "vendor", "type": "Edm.String", "filterable": True, "facetable": True},
        {"name": "tags", "type": "Collection(Edm.String)", "filterable": True, "facetable": True},
        {"name": "git_sha", "type": "Edm.String", "filterable": True},
        {"name": "indexed_at", "type": "Edm.DateTimeOffset"},
    ],
    "vectorSearch": {
        "algorithms": [
            {"name": "vector-config", "kind": "hnsw"}
        ]
    }
}
```

### Indexing Orchestrator

**Implementation**: `applications/indexing/index_chunks.py`

**Process**:
```python
class ChunkIndexingOrchestrator:
    async def index_chunks_by_ids(
        self,
        chunk_ids: List[int],
        generate_embeddings: bool = True,
        batch_size: int = 100,
    ) -> Dict[str, Any]:
        # 1. Fetch chunks from database
        # 2. Generate embeddings if needed
        # 3. Verify all chunks have embeddings
        # 4. Upload to Azure AI Search (batched)
        # 5. Return statistics
```

### Batch Upload

**Implementation**: `logic/retrieval/azure_search_client.py`

**Process**:
```python
async def upsert_chunks(
    self,
    chunks: List[Dict[str, Any]]
) -> Dict[str, Any]:
    # Convert chunk data to search documents
    documents = [
        {
            "chunk_id": chunk.id,
            "document_id": chunk.document_id,
            "content": chunk.content,
            "content_vector": chunk.embedding,
            "title": chunk.document.title,
            "source": chunk.document.source,
            # ... other fields
        }
        for chunk in chunks
    ]

    # Upload to Azure AI Search
    result = self.search_client.upload_documents(documents)
    return {"uploaded": succeeded, "failed": failed}
```

## Bulk Ingestion Script

### CLI Tool

**Implementation**: `scripts/bulk_ingest.py`

**Usage**:
```bash
# Fetch + process + index
ENV_FOR_DYNACONF=local poetry run python scripts/bulk_ingest.py \
  --source azure \
  --limit 100 \
  --process \
  -v

# Process only (skip fetch)
ENV_FOR_DYNACONF=local poetry run python scripts/bulk_ingest.py \
  --source azure \
  --process-only \
  -v

# Clean database first
ENV_FOR_DYNACONF=local poetry run python scripts/bulk_ingest.py \
  --source azure \
  --clean \
  --limit 10 \
  --process
```

### Orchestrator

**Two-Phase Design**:

**Phase 1**: Fetch and Store
- Clone repository
- Read and parse files
- Upsert to database
- Commit transaction

**Phase 2**: Process Documents
- Get pending documents
- Chunk each document
- Generate embeddings
- Index in Azure AI Search
- Update document status
- Commit transaction

**State Management**:
- Save state to `.ingestion_state.json`
- Resume from last checkpoint with `--resume`
- Track processed URLs to avoid duplicates

### Progress Tracking

```python
# Uses tqdm for progress bars
Phase 1: Fetching documents
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 100/100 documents

Phase 2: Processing documents
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 100/100 documents

Statistics:
  Documents: 100 fetched, 100 new, 0 updated
  Chunks: 873 created
  Embeddings: 873 generated
  Indexed: 873 chunks
  Duration: 5.2 minutes
  Estimated cost: $1.34
```

## Performance Characteristics

### Throughput

**Single Document**:
- Fetching: 10-50ms (cached) to 500ms (network)
- Chunking: 50-200ms (depends on size)
- Embedding: 100-500ms (batch of 16)
- Indexing: 50-200ms (batch of 100)

**Bulk Processing** (1000 documents):
- Phase 1 (fetch + store): ~5 minutes
- Phase 2 (chunk + embed + index): ~15 minutes
- Total: ~20 minutes
- Cost: ~$13-15 (embeddings)

### Optimization Strategies

**Batching**:
- Embedding API: 16 texts per call (OpenAI limit)
- Search index upload: 100 chunks per call (Azure limit)
- Database operations: Bulk inserts with `create_many()`

**Async Processing**:
- All I/O operations are async (SQLAlchemy, HTTP clients)
- Concurrent document processing (limited by rate limits)
- Connection pooling for database

**Caching**:
- Content hash to skip unchanged documents
- Check embeddings before regenerating
- Index upsert (not delete + insert)

## Monitoring and Observability

### Logging Levels

**INFO**: High-level progress
```python
logger.info(f"Phase 1: Fetching documents from {source}")
logger.info(f"Processed {count} documents")
```

**DEBUG**: Detailed operations
```python
logger.debug(f"Starting processing for document {doc_id}")
logger.debug(f"Created {chunk_count} chunks")
logger.debug(f"Generated {embedding_count} embeddings")
```

### Metrics

```python
@dataclass
class IngestionStats:
    documents_fetched: int = 0
    documents_new: int = 0
    documents_updated: int = 0
    documents_unchanged: int = 0
    documents_processed: int = 0
    documents_failed: int = 0
    chunks_created: int = 0
    embeddings_generated: int = 0
    chunks_indexed: int = 0
    duration_seconds: float = 0
    estimated_embedding_cost: float = 0
```

## Error Handling

### Strategies

1. **Document-level isolation**: Failures don't affect other documents
2. **Transaction management**: Commit after each document in Phase 2
3. **State persistence**: Resume from checkpoint on interruption
4. **Detailed logging**: All errors logged with context
5. **Status tracking**: Documents marked as 'failed' for retry

### Common Errors

**Encoding errors**:
```python
# Handle with fallback decoding
content = raw_bytes.decode('utf-8', errors='ignore')
```

**Rate limit errors**:
```python
# Retry with exponential backoff
@retry(wait=exponential(min=1, max=60), stop=after_attempt(5))
async def call_embedding_api():
    ...
```

**Database deadlocks**:
```python
# Process documents sequentially in Phase 2
# Commit after each document
```

## Next Steps

- [Database Schema](database-schema.md) - Detailed PostgreSQL schema
- [Vector Search](vector-search.md) - Azure AI Search configuration
- [Bulk Ingestion Guide](../guides/bulk-ingestion.md) - User guide
