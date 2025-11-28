# Project Structure

Complete guide to the PAC codebase organization, design patterns, and architectural decisions.

## Directory Layout

```
bseipp-pac/
├── src/                          # Source code root
│   ├── applications/             # Application orchestrators (business logic)
│   │   ├── ingestion/           # Document ingestion workflows
│   │   ├── processing/          # Chunking and embedding workflows
│   │   ├── indexing/            # Search index management
│   │   └── rag/                 # Multi-agent RAG workflows
│   ├── data/                    # Data layer
│   │   ├── models/              # SQLAlchemy ORM models
│   │   ├── repositories/        # Repository pattern (data access)
│   │   └── schemas/             # Pydantic schemas (validation)
│   ├── logic/                   # Core business logic
│   │   ├── chunking/            # Chunking strategies
│   │   ├── fetching/            # Document fetchers (Git, GitHub API)
│   │   └── retrieval/           # Search and retrieval logic
│   ├── tools/                   # External service integrations
│   │   ├── azure_openai.py      # Azure OpenAI client
│   │   ├── database.py          # Database session management
│   │   └── github.py            # GitHub API client
│   ├── utils/                   # Utilities and helpers
│   │   ├── config.py            # Configuration management (dynaconf)
│   │   ├── logging.py           # Logging setup
│   │   └── exceptions.py        # Custom exceptions
│   ├── scripts/                 # CLI tools and scripts
│   │   └── bulk_ingest.py       # Bulk ingestion orchestrator
│   ├── tests/                   # Test suite
│   │   ├── unit/                # Unit tests
│   │   └── integration/         # Integration tests
│   ├── alembic/                 # Database migrations
│   │   └── versions/            # Migration scripts
│   ├── settings.toml            # Configuration (non-sensitive)
│   └── .secrets.toml            # Secrets (git-ignored)
├── docs/                        # Documentation
│   ├── architecture/            # System design docs
│   ├── guides/                  # User guides
│   ├── api/                     # API reference
│   └── development/             # Development docs
├── pyproject.toml               # Poetry dependencies
└── README.md                    # Project overview
```

## Design Patterns

### Repository Pattern

**Purpose**: Separate data access from business logic

**Structure**:
```
data/
├── models/              # ORM models (database schema)
│   ├── document.py
│   └── chunk.py
├── repositories/        # Data access layer
│   ├── document_repository.py
│   └── chunk_repository.py
└── schemas/             # Pydantic validation
    ├── document.py
    └── chunk.py
```

**Example**:

```python
# data/models/document.py - ORM Model
class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True)
    url = Column(String, unique=True, nullable=False)
    content = Column(Text, nullable=False)

# data/schemas/document.py - Pydantic Schema
class CreateDocumentSchema(BaseModel):
    url: str
    content: str
    title: str

# data/repositories/document_repository.py - Repository
class DocumentRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, doc_data: CreateDocumentSchema) -> Document:
        document = Document(**doc_data.model_dump())
        self.session.add(document)
        await self.session.flush()
        return document
```

**Benefits**:
- ✅ Testable (mock repositories easily)
- ✅ Maintainable (change queries without affecting business logic)
- ✅ Reusable (repositories used by multiple orchestrators)

### Orchestrator Pattern

**Purpose**: Coordinate complex multi-step workflows

**Structure**:
```
applications/
├── ingestion/
│   └── ingest_documents.py           # Fetch + store workflow
├── processing/
│   └── chunk_documents.py            # Chunk + embed workflow
├── indexing/
│   └── index_chunks.py               # Index workflow
└── rag/
    └── playbook_orchestrator.py      # Multi-agent RAG workflow
```

**Example**:

```python
# applications/processing/chunk_documents.py
class DocumentChunkingOrchestrator:
    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session
        self.doc_repo = DocumentRepository(db_session)
        self.chunk_repo = ChunkRepository(db_session)
        self.chunker = MarkdownChunker()

    async def process_document(
        self,
        document_id: int,
        generate_embeddings: bool = True,
    ) -> Dict[str, Any]:
        # 1. Fetch document
        document = await self.doc_repo.get_by_id(document_id)

        # 2. Update status
        await self.doc_repo.update(document_id, {"status": "processing"})

        # 3. Chunk document
        chunks = self.chunker.chunk_document(document.content)

        # 4. Store chunks
        await self.chunk_repo.create_many(chunks)

        # 5. Generate embeddings (if requested)
        if generate_embeddings:
            await self._generate_embeddings(chunks)

        # 6. Update status
        await self.doc_repo.update(document_id, {"status": "processed"})

        return {"chunks_created": len(chunks)}
```

**Benefits**:
- ✅ Transaction management at orchestrator level
- ✅ Coordinates multiple repositories
- ✅ Handles errors and rollbacks
- ✅ Clear workflow visibility

### Strategy Pattern (Chunking)

**Purpose**: Pluggable chunking algorithms

**Structure**:
```
logic/chunking/
├── base_chunker.py              # Abstract base class
├── markdown_chunker.py          # Markdown-aware strategy
└── chunk_result.py              # Result data class
```

**Example**:

```python
# logic/chunking/base_chunker.py
class BaseChunker(ABC):
    def __init__(self, target_tokens: int, overlap_tokens: int):
        self.target_tokens = target_tokens
        self.overlap_tokens = overlap_tokens

    @abstractmethod
    def chunk_document(
        self,
        content: str,
        metadata: Dict[str, Any]
    ) -> List[ChunkResult]:
        pass

# logic/chunking/markdown_chunker.py
class MarkdownChunker(BaseChunker):
    def chunk_document(self, content: str, metadata: Dict) -> List[ChunkResult]:
        # Markdown-specific implementation
        sections = self._parse_markdown_sections(content)
        chunks = self._pack_sections_into_chunks(sections, content)
        return chunks
```

**Benefits**:
- ✅ Easy to add new strategies (HTML, plain text, code)
- ✅ Consistent interface
- ✅ Testable in isolation

### Client Pattern (External Services)

**Purpose**: Encapsulate external API calls

**Structure**:
```
tools/
├── azure_openai.py              # Azure OpenAI client
├── github.py                    # GitHub API client
└── database.py                  # Database session factory
```

**Example**:

```python
# tools/azure_openai.py
class AzureOpenAIClient:
    def __init__(self):
        self.endpoint = settings.azure_openai.endpoint
        self.api_key = settings.get("AZURE_OPENAI_API_KEY")
        self.client = AzureOpenAI(
            endpoint=self.endpoint,
            api_key=self.api_key,
        )

    def generate_embeddings(
        self,
        texts: List[str],
        model: str = "text-embedding-ada-002"
    ) -> List[List[float]]:
        response = self.client.embeddings.create(
            input=texts,
            model=model,
        )
        return [item.embedding for item in response.data]

# Global singleton
_openai_client: Optional[AzureOpenAIClient] = None

def get_azure_openai_client() -> AzureOpenAIClient:
    global _openai_client
    if _openai_client is None:
        _openai_client = AzureOpenAIClient()
    return _openai_client
```

**Benefits**:
- ✅ Centralized configuration
- ✅ Easy to mock in tests
- ✅ Singleton pattern for connection reuse
- ✅ Retry logic and error handling

## Layer Architecture

```
┌─────────────────────────────────────────────┐
│  CLI / Scripts (bulk_ingest.py)            │  User interface
└──────────────────┬──────────────────────────┘
                   │
┌──────────────────▼──────────────────────────┐
│  Orchestrators (applications/)              │  Business logic
│  - DocumentIngestionOrchestrator           │  coordination
│  - DocumentChunkingOrchestrator            │
│  - ChunkIndexingOrchestrator               │
└──────────────────┬──────────────────────────┘
                   │
      ┌────────────┼────────────┐
      │            │            │
┌─────▼─────┐ ┌───▼────┐ ┌────▼─────┐
│ Repos     │ │ Logic  │ │ Tools    │  Core services
│ (data/)   │ │ (logic)│ │ (tools/) │
└───────────┘ └────────┘ └──────────┘
      │            │            │
      └────────────┼────────────┘
                   │
┌──────────────────▼──────────────────────────┐
│  External Services                          │  Infrastructure
│  - PostgreSQL                               │
│  - Azure OpenAI                             │
│  - Azure AI Search                          │
└─────────────────────────────────────────────┘
```

### Layer Responsibilities

**CLI Layer**:
- Parse command-line arguments
- Initialize orchestrators
- Handle user input/output
- Progress tracking

**Orchestrator Layer**:
- Coordinate multi-step workflows
- Manage transactions
- Error handling and rollback
- Statistics collection

**Service Layer**:
- **Repositories**: Database CRUD operations
- **Logic**: Core algorithms (chunking, retrieval)
- **Tools**: External API clients

**Infrastructure Layer**:
- Database connections
- API clients
- Configuration
- Logging

### Dependency Flow

**Rule**: Dependencies flow downward only

```
❌ Bad: Repository calls orchestrator
✅ Good: Orchestrator calls repository

❌ Bad: Model imports schema
✅ Good: Schema references model

❌ Bad: Logic imports orchestrator
✅ Good: Orchestrator imports logic
```

## Module Organization

### applications/

**Purpose**: High-level business workflows

**Modules**:

#### `ingestion/ingest_documents.py`
- **Class**: `DocumentIngestionOrchestrator`
- **Responsibilities**: Fetch documents from sources, upsert to database
- **Dependencies**: DocumentRepository, fetchers (GitRepoFetcher, GitHubApiFetcher)

#### `processing/chunk_documents.py`
- **Class**: `DocumentChunkingOrchestrator`
- **Responsibilities**: Chunk documents, generate embeddings, manage status
- **Dependencies**: DocumentRepository, ChunkRepository, MarkdownChunker, AzureOpenAIClient

#### `indexing/index_chunks.py`
- **Class**: `ChunkIndexingOrchestrator`
- **Responsibilities**: Generate embeddings, upload to search index
- **Dependencies**: ChunkRepository, SearchRepository, AzureOpenAIClient

#### `rag/playbook_orchestrator.py`
- **Class**: `PlaybookOrchestrator`
- **Responsibilities**: Multi-agent RAG workflow (decompose → retrieve → synthesize)
- **Dependencies**: Multiple agent classes, SearchQueryEngine

### data/

**Purpose**: Data models and access patterns

**Modules**:

#### `models/`
- **Files**: `__init__.py`, `document.py`, `chunk.py`
- **Content**: SQLAlchemy ORM models
- **Exports**: `Document`, `Chunk`, `Base`

#### `repositories/`
- **Files**: `document_repository.py`, `chunk_repository.py`, `search_repository.py`
- **Pattern**: One repository per model
- **Methods**: `create`, `get_by_id`, `update`, `delete`, domain-specific queries

#### `schemas/`
- **Files**: `document.py`, `chunk.py`
- **Content**: Pydantic models for validation
- **Types**: `CreateDocumentSchema`, `UpdateDocumentSchema`, `CreateChunkSchema`

### logic/

**Purpose**: Core algorithms and business logic

**Modules**:

#### `chunking/`
- **Files**: `base_chunker.py`, `markdown_chunker.py`, `chunk_result.py`
- **Pattern**: Strategy pattern for pluggable algorithms
- **Key Class**: `MarkdownChunker`

#### `fetching/`
- **Files**: `base_fetcher.py`, `git_repo_fetcher.py`, `github_api_fetcher.py`
- **Pattern**: Strategy pattern for different fetch methods
- **Key Classes**: `GitRepoFetcher`, `GitHubApiFetcher`

#### `retrieval/`
- **Files**: `azure_search_client.py`, `search_index_schema.py`, `search_query.py`
- **Responsibilities**: Azure AI Search integration, query building
- **Key Classes**: `AzureSearchClient`, `SearchQueryEngine`

### tools/

**Purpose**: External service integrations

**Modules**:

#### `azure_openai.py`
- **Class**: `AzureOpenAIClient`
- **Methods**: `generate_embeddings()`, `chat_completion()`
- **Pattern**: Singleton with global `get_azure_openai_client()`

#### `database.py`
- **Function**: `get_db_session_ctx()`
- **Returns**: Async context manager for database sessions
- **Pattern**: Connection pooling with SQLAlchemy async

#### `github.py`
- **Class**: `GitHubClient`
- **Methods**: `get_file_tree()`, `get_file_content()`
- **Authentication**: GitHub token from environment

### utils/

**Purpose**: Cross-cutting concerns

**Modules**:

#### `config.py`
- **Framework**: dynaconf
- **Files**: `settings.toml`, `.secrets.toml`
- **Usage**: `from utils.config import settings`

#### `logging.py`
- **Class**: `Logger`
- **Methods**: `get_logger(suffix)`
- **Format**: Structured logging with timestamps

#### `exceptions.py`
- **Classes**: Custom exception types
- **Examples**: `ValidationException`, `EmbeddingException`, `SearchException`

### scripts/

**Purpose**: CLI tools and automation

**Modules**:

#### `bulk_ingest.py`
- **Class**: `BulkIngestionOrchestrator`
- **Entry Point**: `asyncio.run(main())`
- **Features**: Argument parsing, progress bars, state management

### tests/

**Purpose**: Test suite

**Structure**:
```
tests/
├── unit/                     # Fast, isolated tests
│   ├── data/
│   │   └── repositories/    # Repository tests (mocked DB)
│   ├── logic/
│   │   ├── chunking/        # Chunking algorithm tests
│   │   └── fetching/        # Fetcher tests (mocked Git/GitHub)
│   └── applications/        # Orchestrator tests (mocked dependencies)
├── integration/             # Slow, real dependencies
│   ├── applications/
│   │   └── indexing/        # End-to-end Azure Search tests
│   └── rag/                 # End-to-end RAG workflow tests
└── fixtures/                # Test data and factories
```

## Configuration Management

### dynaconf Setup

**Files**:
- `settings.toml`: Non-sensitive config
- `.secrets.toml`: API keys, passwords (git-ignored)

**Structure**:
```toml
# settings.toml
[default]
environment = "local"

[default.azure_openai]
api_version = "2024-02-15-preview"
deployment_name_gpt4 = "gpt-4"
deployment_name_embedding = "text-embedding-ada-002"

[default.database]
pool_size = 10
max_overflow = 20

# .secrets.toml (git-ignored)
[default]
AZURE_OPENAI_API_KEY = "sk-..."
AZURE_SEARCH_KEY = "..."
DATABASE_URL = "postgresql+asyncpg://..."
```

### Environment-Specific Config

```bash
# Local development
ENV_FOR_DYNACONF=local poetry run python scripts/bulk_ingest.py

# Testing
ENV_FOR_DYNACONF=testing poetry run pytest

# Production
ENV_FOR_DYNACONF=production poetry run python scripts/bulk_ingest.py
```

**Overrides**:
```toml
[testing]
# Inherits from default
[testing.database]
pool_size = 5  # Override for testing

[production]
# Inherits from default
[production.database]
pool_size = 20  # Override for production
```

## Database Migrations

### Alembic Setup

**Configuration**: `alembic.ini` and `alembic/env.py`

**Commands**:
```bash
# Generate migration
ENV_FOR_DYNACONF=local poetry run alembic revision --autogenerate -m "Add git_sha field"

# Apply migrations
ENV_FOR_DYNACONF=local poetry run alembic upgrade head

# Rollback
ENV_FOR_DYNACONF=local poetry run alembic downgrade -1
```

**Migration File Structure**:
```python
# alembic/versions/001_initial_schema.py
def upgrade():
    op.create_table(
        'documents',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('url', sa.String(), nullable=False),
        # ...
    )

def downgrade():
    op.drop_table('documents')
```

## Async Architecture

### AsyncIO Patterns

**Database Sessions**:
```python
# Context manager pattern
async with get_db_session_ctx() as session:
    repo = DocumentRepository(session)
    doc = await repo.get_by_id(1)
    await session.commit()
```

**Concurrent Operations**:
```python
# Process multiple documents concurrently
tasks = [
    process_document(doc_id)
    for doc_id in doc_ids
]
results = await asyncio.gather(*tasks)
```

**Rate Limiting**:
```python
# Use semaphore for concurrent API calls
semaphore = asyncio.Semaphore(10)  # Max 10 concurrent

async def rate_limited_call(data):
    async with semaphore:
        return await api_call(data)
```

## Naming Conventions

### Files and Modules
- **Lowercase with underscores**: `document_repository.py`
- **Module-level exports**: Use `__all__` in `__init__.py`

### Classes
- **PascalCase**: `DocumentRepository`, `MarkdownChunker`
- **Suffix patterns**:
  - Repositories: `*Repository`
  - Orchestrators: `*Orchestrator`
  - Schemas: `Create*Schema`, `Update*Schema`
  - Clients: `*Client`

### Functions and Methods
- **Snake_case**: `get_by_id()`, `create_many()`
- **Async functions**: Prefix with `async def`
- **Private methods**: Prefix with `_` (e.g., `_parse_markdown_sections()`)

### Variables
- **Snake_case**: `document_id`, `chunk_count`
- **Constants**: `UPPERCASE_WITH_UNDERSCORES`

## Coding Standards

### Type Hints

```python
# Always use type hints
def process_document(
    document_id: int,
    generate_embeddings: bool = True
) -> Dict[str, Any]:
    ...

# Use Optional for nullable types
async def get_by_id(self, doc_id: int) -> Optional[Document]:
    ...

# Use List, Dict from typing
def create_many(self, chunks: List[CreateChunkSchema]) -> List[Chunk]:
    ...
```

### Docstrings

```python
def chunk_document(self, content: str, metadata: Dict[str, Any]) -> List[ChunkResult]:
    """
    Chunk a markdown document using heading-based greedy packing.

    Args:
        content: Markdown content to chunk
        metadata: Optional metadata about the document

    Returns:
        List[ChunkResult]: List of chunks with metadata

    Raises:
        ValueError: If content is empty
    """
    ...
```

### Error Handling

```python
# Use custom exceptions
from utils.exceptions import ValidationException

if not chunks:
    raise ValidationException("No chunks found")

# Log errors with context
try:
    result = await api_call()
except Exception as e:
    logger.error(f"API call failed: {e}", exc_info=True)
    raise
```

## Next Steps

- [Testing Guide](testing.md) - Unit and integration tests
- [Contributing Guide](contributing.md) - How to contribute
- [API Reference](../api/repositories.md) - Detailed API docs
