# AI-Powered Documentation Assistant - Documentation

Welcome to the comprehensive documentation for the AI-Powered Documentation Assistant system.

## Overview

This system is an intelligent, enterprise-ready solution for ingesting, processing, and querying technical documentation from multiple cloud providers (Azure, AWS, GCP) using Azure OpenAI and hybrid search.

## Documentation Structure

### Core System Documentation

#### 1. [Data Ingestion](data-ingestion.md)
Complete guide to the document ingestion pipeline:
- **GitHub API Fetcher**: Incremental updates, precise change tracking
- **Git Clone Fetcher**: Bulk ingestion, fast initial load
- **Change Detection**: Git SHA tracking and content hashing
- **Processing Pipeline**: Chunking, embedding generation, indexing
- **Supported Sources**: Azure, AWS (30+ services), GCP
- **Best Practices**: Initial setup, ongoing updates, error handling

**Key Topics**:
- Fetching strategies (API vs. Git clone)
- Database schema and versioning
- Configuration and API usage
- Performance considerations and cost estimates

#### 2. [Versioning System](versioning.md)
How document versions are tracked and managed:
- **Version Tracking Strategies**: Git SHA, content hash, version counter
- **Automated Change Detection**: Scheduled monitoring service
- **Document Update Handler**: Re-processing workflow
- **Monitoring and Metrics**: Change detection statistics
- **API Endpoints**: Manual checks and stats

**Key Topics**:
- Change detection logic
- Version comparison methods
- Automated monitoring configuration
- Temporal queries and version history

#### 3. [Multi-Agent System](multi-agent-system.md)
The core playbook generation workflow:
- **Three-Agent Architecture**: Goal decomposition → Playbook generation → Synthesis
- **Orchestrator**: Coordinates agent workflow
- **Model Routing**: Intelligent model selection (GPT-4o-mini, GPT-4o, GPT-4o-large)
- **Prompt Management**: Langfuse-based versioning
- **Tracing**: Full observability via Langfuse

**Key Topics**:
- Agent workflow and communication
- Model selection strategy
- Error handling and recovery
- Performance optimization
- Cost management

#### 4. [Document Search Tool](document-search-tool.md)
How agents query documentation:
- **Hybrid Search**: Vector (semantic) + Keyword (BM25)
- **Search Strategies**: Automatic strategy selection
- **Query Enhancement**: Vendor detection, query expansion
- **Filtering**: By vendor, tags, with fallback
- **Result Formatting**: Optimized for LLM consumption

**Key Topics**:
- Search strategies (hybrid, vector, keyword)
- Vendor detection and query expansion
- Filtering and fallback mechanisms
- Integration with reranking

#### 5. [Reranker](reranker.md)
Improving search quality with LLM-based scoring:
- **Three Scoring Dimensions**: Actionability, topical fit, temporal relevance
- **Composite Scoring**: Weighted combination of scores
- **LLM-Based**: Uses GPT-4o-mini for fast, accurate scoring
- **Performance**: 30-40% quality improvement over search-only

**Key Topics**:
- Scoring dimensions and weights
- LLM prompt engineering
- Performance metrics and cost
- Fallback behavior

### Agent Documentation

Detailed documentation for each agent in the multi-agent system:

#### 1. [Goal Decomposition Agent](agents/goal-decomposition-agent.md)
Breaks high-level goals into subtasks:
- **Model**: GPT-4o-mini (fast, cost-effective)
- **Features**: Vendor detection, subtask generation, dependency analysis, complexity assessment
- **Output**: 3-7 subtasks with keywords and dependencies
- **Performance**: 1-3 seconds, ~$0.0003 per request

**Key Sections**:
- Subtask generation guidelines
- Dependency analysis
- Complexity assessment
- Keyword generation strategy

#### 2. [Playbook Generation Agent](agents/playbook-generation-agent.md)
Creates detailed playbooks for each subtask:
- **Model**: GPT-4o or GPT-4o-large (based on complexity)
- **Tools**: Uses `search_documents` (max 2 searches per task)
- **Features**: Comprehensive steps, multiple implementation methods, source attribution
- **Output**: Detailed playbook with commands, code, verification, troubleshooting
- **Performance**: 5-15 seconds, ~$0.05-0.10 per playbook

**Key Sections**:
- Documentation search strategy
- Comprehensive step generation
- Multiple implementation methods (CLI, Portal, IaC, SDK)
- Source attribution

#### 3. [Synthesis Agent](agents/synthesis-agent.md)
Combines playbooks into unified execution plan:
- **Model**: GPT-4o (complex reasoning)
- **Features**: Phase creation, dependency resolution, parallelization detection
- **Output**: Comprehensive execution plan with phases, dependencies, architecture
- **Performance**: 10-20 seconds, ~$0.10-0.15 per synthesis

**Key Sections**:
- Phase creation patterns
- Dependency resolution
- Parallelization detection
- Complete step preservation

## Diagrams

Architecture and workflow diagrams are available in the [`diagrams/`](diagrams/) directory:
- System architecture overview
- Data ingestion pipeline
- Multi-agent workflow
- Search and reranking flow
- Versioning and change detection

## Presentations

Presentation materials are available in the [`presentations/`](presentations/) directory.

## Quick Start

### Understanding the System

1. **Start with [Multi-Agent System](multi-agent-system.md)** to understand the overall architecture
2. **Read [Data Ingestion](data-ingestion.md)** to learn how documents are loaded
3. **Review [Document Search Tool](document-search-tool.md)** to see how agents find information
4. **Explore individual agents** in the [`agents/`](agents/) directory

### For Developers

1. **Code Locations**: Each document references source code locations
2. **Configuration**: Settings are in `src/settings.toml`
3. **API Endpoints**: REST API documentation in each relevant doc
4. **Testing**: Unit and integration test examples included

### For Operations

1. **Deployment**: See main `README.md` in project root
2. **Monitoring**: Review versioning and change detection docs
3. **Cost Optimization**: Check performance sections in each doc
4. **Troubleshooting**: Each doc includes troubleshooting section

## Key Concepts

### Data Flow

```
Documentation Sources (GitHub/Git)
    ↓
Ingestion (Fetch + Store)
    ↓
Processing (Chunk + Embed)
    ↓
Indexing (Azure AI Search)
    ↓
Query (Hybrid Search + Reranking)
    ↓
Multi-Agent Processing
    ↓
Playbook Generation
```

### Agent Workflow

```
User Goal
    ↓
Goal Decomposition Agent → Subtasks
    ↓
Playbook Generation Agent (per subtask) → Individual Playbooks
    ↓
Synthesis Agent → Unified Execution Plan
```

## Cost Estimates

### Per Playbook Generation
- Goal Decomposition: ~$0.0003
- Playbook Generation: ~$0.05-0.10 per subtask
- Synthesis: ~$0.10-0.15
- Search + Reranking: ~$0.001 per search
- **Total**: ~$0.20-0.50 depending on complexity

### Monthly Operational Costs
- Azure OpenAI: ~$50-150/month (depends on usage)
- Azure AI Search (Basic): ~$75/month
- PostgreSQL (Basic): ~$25/month
- Storage (Blob + Database): ~$10/month
- **Total**: ~$160-260/month

## Performance Benchmarks

### Ingestion
- Initial bulk ingestion: 5-10 minutes for 10K docs
- Incremental updates: 30-60 seconds per 100 docs
- Chunking: 1-2 seconds per document
- Embedding generation: 0.1 seconds per chunk

### Search
- Hybrid search: 200-500ms
- Reranking: 500-1000ms
- Total search time: ~1 second

### Playbook Generation
- Goal decomposition: 1-3 seconds
- Playbook per subtask: 5-15 seconds
- Synthesis: 10-20 seconds
- **Total**: 30-60 seconds for typical playbook (3-5 subtasks)

## Technology Stack

### Backend
- **FastAPI**: Async Python web framework
- **SQLAlchemy 2.0**: ORM with async support
- **PostgreSQL 15+**: Database with pgvector extension

### Azure Services
- **Azure OpenAI**: GPT-4o-mini, GPT-4o, GPT-4o-large, text-embedding-ada-002
- **Azure AI Search**: Hybrid vector + keyword search
- **Azure Database for PostgreSQL**: Structured data storage
- **Azure Blob Storage**: Raw document storage
- **Azure Key Vault**: Secrets management
- **Azure Application Insights**: Monitoring and tracing

### ML/NLP
- **Langfuse**: Prompt management, LLM tracing, versioning
- **PydanticAI**: Agent framework with structured outputs
- **BeautifulSoup4**: Markdown parsing
- **GitHub API**: Documentation fetching

## Contributing to Documentation

When adding or updating documentation:

1. **Follow the existing structure**: Each doc has similar sections (Overview, Architecture, Implementation, etc.)
2. **Include code examples**: Show real usage patterns
3. **Reference source code**: Include file paths for all code references
4. **Add diagrams**: Use mermaid or images in `diagrams/`
5. **Cross-reference**: Link to related documentation
6. **Update this README**: Add new docs to the table of contents

## Support and Resources

### Project Resources
- **Main README**: `../README.md` (project root)
- **Source Code**: `../src/`
- **Tests**: `../src/tests/`
- **Infrastructure**: `../infrastructure/terraform/`

### External Documentation
- [Azure OpenAI Documentation](https://learn.microsoft.com/azure/ai-services/openai/)
- [Azure AI Search Documentation](https://learn.microsoft.com/azure/search/)
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [Langfuse Documentation](https://langfuse.com/docs)
- [PydanticAI Documentation](https://ai.pydantic.dev/)

## Version History

- **v1.0** (2024-12-01): Initial comprehensive documentation
  - Data ingestion pipeline
  - Versioning system
  - Multi-agent system overview
  - Individual agent documentation
  - Document search tool
  - Reranker documentation

## Future Enhancements

Documentation planned for future releases:
- Evaluation framework details
- Monitoring and observability guide
- Security and compliance documentation
- Performance tuning guide
- Multi-language support
- Custom agent development guide

---

**Questions or Issues?**
- Check the troubleshooting sections in each document
- Review the main project `README.md`
- Examine the source code (all locations referenced)
