# Platform Automation Co-Create (PAC) Documentation

Welcome to the PAC documentation. This system provides an AI-powered documentation assistant that ingests, indexes, and retrieves vendor-specific cloud documentation to generate step-by-step playbooks for infrastructure tasks.

## Documentation Structure

### Getting Started
- [Quick Start Guide](getting-started/quickstart.md) - Get up and running in 5 minutes
- [Installation](getting-started/installation.md) - Detailed installation instructions
- [Configuration](getting-started/configuration.md) - Environment setup and settings

### Architecture
- [System Overview](architecture/overview.md) - High-level architecture and design principles
- [Data Pipeline](architecture/data-pipeline.md) - ETL workflow from ingestion to indexing
- [RAG Workflow](architecture/agentic-workflow.md) - Multi-agent retrieval and synthesis
- [Database Schema](architecture/database-schema.md) - PostgreSQL data models
- [Vector Search](architecture/vector-search.md) - Azure AI Search integration

### User Guides
- [Bulk Ingestion](guides/bulk-ingestion.md) - How to ingest documentation at scale
- [Document Processing](guides/document-processing.md) - Chunking and embedding workflow
- [Search and Retrieval](guides/search-retrieval.md) - Querying the knowledge base
- [Playbook Generation](guides/playbook-generation.md) - Using the RAG agents

### API Reference
- [Repository Pattern](api/repositories.md) - Data access layer
- [Orchestrators](api/orchestrators.md) - Business logic coordination
- [Azure Integrations](api/azure-integrations.md) - OpenAI and AI Search clients
- [CLI Tools](api/cli-tools.md) - Command-line scripts

### Development
- [Project Structure](development/project-structure.md) - Codebase organization
- [Testing Guide](development/testing.md) - Unit and integration tests
- [Contributing](development/contributing.md) - How to contribute
- [Troubleshooting](development/troubleshooting.md) - Common issues and solutions

### Operations
- [Deployment](operations/deployment.md) - Production deployment guide
- [Monitoring](operations/monitoring.md) - Observability and logging
- [Cost Management](operations/cost-management.md) - Azure costs and optimization
- [Maintenance](operations/maintenance.md) - Routine maintenance tasks

## Quick Links

### For Users
- 📚 [What can this system do?](getting-started/quickstart.md#use-cases)
- 🚀 [How do I run bulk ingestion?](guides/bulk-ingestion.md)
- 🔍 [How do I search documentation?](guides/search-retrieval.md)
- 🎯 [How do I generate playbooks?](guides/playbook-generation.md)

### For Developers
- 🏗️ [Architecture decisions](architecture/overview.md)
- 📖 [Code structure](development/project-structure.md)
- 🧪 [Running tests](development/testing.md)
- 🔧 [Local development setup](getting-started/installation.md#local-development)

### For Operators
- ☁️ [Azure resource requirements](operations/deployment.md#azure-resources)
- 💰 [Cost estimates](operations/cost-management.md)
- 📊 [Monitoring dashboards](operations/monitoring.md)

## System Overview

PAC is a RAG (Retrieval-Augmented Generation) system designed to help users accomplish cloud infrastructure tasks by:

1. **Ingesting** documentation from multiple cloud vendors (Azure, AWS, GCP)
2. **Processing** documents into semantic chunks with embeddings
3. **Indexing** chunks in Azure AI Search for hybrid retrieval
4. **Retrieving** relevant documentation based on user queries
5. **Generating** step-by-step playbooks using multi-agent LLM workflow

### Key Features

- ✅ **Multi-vendor Support** - Azure, AWS, GCP documentation
- ✅ **Version Tracking** - Git-based versioning with SHA tracking
- ✅ **Hybrid Search** - BM25 keyword + vector similarity
- ✅ **Smart Chunking** - Markdown-aware with heading preservation
- ✅ **Multi-agent RAG** - Decomposition → Retrieval → Synthesis
- ✅ **Cost Optimized** - Strategic LLM routing (small for planning, large for synthesis)
- ✅ **Async Architecture** - SQLAlchemy async, efficient batch processing

## Technology Stack

- **Language**: Python 3.12
- **Database**: PostgreSQL with pgvector
- **Search**: Azure AI Search (hybrid search)
- **Embeddings**: Azure OpenAI (text-embedding-ada-002)
- **LLMs**: Azure OpenAI (GPT-4 for synthesis, GPT-3.5 for planning)
- **ORM**: SQLAlchemy async
- **Testing**: pytest with async support
- **Dependencies**: Poetry for package management

## License

[Add your license here]

## Support

- 📧 Email: [support email]
- 🐛 Issues: [GitHub Issues link]
- 💬 Discussions: [GitHub Discussions link]
