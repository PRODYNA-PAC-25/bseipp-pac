# AI-Powered Documentation Assistant

An intelligent, enterprise-ready system for ingesting, processing, and querying technical documentation from multiple sources (Azure, AWS, GCP, blogs) using Azure OpenAI and hybrid search.

## 🎯 Project Overview

This system provides:
- **Multi-source ingestion**: Azure, AWS, GCP documentation + third-party content
- **Intelligent chunking**: Semantic and structure-aware strategies
- **Hybrid search**: Vector similarity + keyword search with Azure AI Search
- **LLM routing**: Automatic model selection (GPT-4 vs GPT-3.5) based on query complexity
- **Reranking**: Cross-encoder reranking for improved relevance
- **Evaluation framework**: Automated prompt and retrieval quality assessment
- **Enterprise-ready**: Azure Key Vault, Application Insights, comprehensive logging

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│                   INGESTION LAYER                       │
│  Web Scrapers → Versioning → Enrichment → Storage      │
└─────────────────────────────────────────────────────────┘
                         ↓
┌─────────────────────────────────────────────────────────┐
│                  PROCESSING LAYER                        │
│  Chunking → Embeddings → Azure AI Search Indexing      │
└─────────────────────────────────────────────────────────┘
                         ↓
┌─────────────────────────────────────────────────────────┐
│               RETRIEVAL & SERVING                        │
│  Query → Hybrid Search → Reranking → LLM → Response    │
└─────────────────────────────────────────────────────────┘
```

### Technology Stack

**Backend:**
- FastAPI (async Python web framework)
- SQLAlchemy 2.0 (ORM with async support)
- PostgreSQL 15+ with pgvector (vector database)

**Azure Services:**
- Azure OpenAI (GPT-4, GPT-3.5-turbo, Ada-002 embeddings)
- Azure AI Search (hybrid vector + keyword search)
- Azure Database for PostgreSQL (structured data)
- Azure Blob Storage (raw documents)
- Azure Key Vault (secrets management)
- Azure Application Insights (monitoring)

**ML/NLP:**
- Sentence Transformers (semantic chunking, reranking)
- BeautifulSoup4 (web scraping)

## 🚀 Quick Start

### Prerequisites

- Python 3.10+
- Azure subscription ([free trial](https://azure.microsoft.com/free/))
- Azure CLI ([install](https://docs.microsoft.com/cli/azure/install-azure-cli))
- Terraform ([install](https://www.terraform.io/downloads))
- Docker (optional, for local development)

### 1. Clone and Setup

```bash
# Install dependencies
make install-dev

# Copy environment template
cp .env.example .env
```

### 2. Provision Azure Infrastructure

```bash
# Login to Azure
az login

# Navigate to Terraform directory
cd infrastructure/terraform

# Copy variables template
cp terraform.tfvars.example terraform.tfvars

# Edit terraform.tfvars with your values
nano terraform.tfvars

# Initialize and apply
terraform init
terraform plan
terraform apply

# Copy outputs to .env file
terraform output -raw env_file_template > ../../.env
```

⏱️ This takes ~10-15 minutes to provision all Azure resources.

### 3. Setup Database

```bash
# Start local Postgres (optional, for development)
make docker-up

# Run migrations
make migrate
```

### 4. Run the Application

```bash
# Start FastAPI server
make run

# Server runs at http://localhost:8000
# API docs at http://localhost:8000/docs
```

### 5. Test the API

```bash
# Health check
curl http://localhost:8000/health

# Query endpoint (example)
curl -X POST http://localhost:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -d '{"query": "How do I create an Azure OpenAI resource?"}'
```

## 📁 Project Structure

```
src/
├── services/           # API Layer (FastAPI routes)
│   ├── api/v1/        # API endpoints
│   └── main.py        # FastAPI app
├── applications/       # Business Logic (use cases)
│   ├── ingestion/     # Document ingestion workflows
│   ├── processing/    # Document processing pipelines
│   ├── retrieval/     # Query & search workflows
│   └── evaluation/    # Evaluation workflows
├── logic/             # Domain Logic (algorithms)
│   ├── chunking/      # Chunking strategies
│   ├── retrieval/     # Search algorithms
│   ├── reranking/     # Reranking logic
│   ├── llm/           # LLM selection & prompting
│   └── scraping/      # Web scraping
├── data/              # Data Layer
│   ├── models/        # SQLAlchemy models
│   ├── schemas/       # Pydantic schemas
│   └── repositories/  # Data access layer
├── tools/             # Infrastructure Tools
│   ├── azure_openai.py      # OpenAI client
│   ├── azure_ai_search.py   # AI Search client
│   ├── azure_blob.py        # Blob Storage client
│   ├── azure_keyvault.py    # Key Vault client
│   └── database.py          # DB session manager
└── utils/             # Utilities
    ├── config.py      # Configuration
    ├── logging.py     # Logging setup
    └── exceptions.py  # Custom exceptions
```

## 🔧 Development

### Available Commands

```bash
# Development
make run              # Start API server with hot reload
make docker-up        # Start local PostgreSQL
make docker-down      # Stop Docker services

# Testing
make test             # Run all tests
make test-cov         # Run tests with coverage

# Code Quality
make lint             # Run linters
make format           # Format code

# Database
make migrate          # Run migrations
make migrate-create NAME=add_feature  # Create migration

# Infrastructure
make tf-plan          # Preview Terraform changes
make tf-apply         # Apply infrastructure changes
```

### Running Tests

```bash
# All tests
pytest

# With coverage
pytest --cov=src --cov-report=html

# Unit tests only
pytest tests/unit/

# Integration tests
pytest tests/integration/
```

## 📊 Cost Estimates

**Development Environment (~$160-190/month):**
- PostgreSQL (Basic): ~$25/month
- Azure OpenAI (pay-per-use): ~$50-100/month
- Azure AI Search (Basic): ~$75/month
- Blob Storage: ~$5/month
- Other services: ~$5/month

**Production Environment:** See [docs/pricing/cost-analysis.md](docs/pricing/cost-analysis.md)

## 📚 Documentation

Comprehensive documentation is available in the `docs/` directory:

- [System Architecture](docs/architecture/01-system-overview.md)
- [Component Specifications](docs/architecture/02-component-specifications.md)
- [LLM Selection Strategy](docs/design-decisions/llm-selection-strategy.md)
- [Chunking Strategy](docs/design-decisions/chunking-strategy.md)
- [Retrieval Strategy](docs/design-decisions/retrieval-strategy.md)
- [Developer Implementation Guide](docs/developer-handoff/implementation-guide.md)
- [Deployment Guide](docs/developer-handoff/deployment-guide.md)
- [Cost Analysis](docs/pricing/cost-analysis.md)
- [Compliance Considerations](docs/legal/compliance-considerations.md)

## 🔒 Security

- ✅ No hardcoded secrets (Azure Key Vault integration)
- ✅ Environment-based configuration
- ✅ TLS 1.2+ for all connections
- ✅ Private networking (VNet integration)
- ✅ RBAC for Azure resources
- ✅ Secrets rotation supported
- ✅ Audit logging via Application Insights

## 🎯 Key Features

### Intelligent Document Processing
- **Multi-source scraping**: Azure, AWS, GCP docs, tech blogs
- **Versioning**: Track document changes over time
- **Metadata enrichment**: Auto-generate tags and categories
- **Smart chunking**: Semantic and structure-aware strategies

### Advanced Retrieval
- **Hybrid search**: Vector similarity + keyword search
- **Reranking**: Cross-encoder for improved relevance
- **Query routing**: Classify and route queries intelligently
- **Context building**: Assemble optimal context for LLMs

### LLM Orchestration
- **Model selection**: Auto-select GPT-4 vs GPT-3.5 based on complexity
- **Prompt management**: Templated, versioned prompts
- **Parameter optimization**: Dynamic temperature, top_p, etc.
- **Cost tracking**: Monitor token usage and costs

### Evaluation Framework
- **Prompt evaluation**: A/B testing and ranking
- **Retrieval metrics**: Precision, recall, MRR
- **Answer validation**: Quality scoring
- **Benchmarking**: End-to-end performance testing

## 🤝 Contributing

This project follows clean architecture principles:
1. **services/** - Thin API layer, routing only
2. **applications/** - Business workflows, orchestration
3. **logic/** - Pure algorithms, no external dependencies
4. **data/** - Database interactions only
5. **tools/** - External service clients
6. **utils/** - Helpers and configuration

## 🆘 Support

For issues and questions:
- Check [docs/developer-handoff/troubleshooting.md](docs/developer-handoff/troubleshooting.md)
- Review [Terraform README](infrastructure/terraform/README.md) for infrastructure issues

## 🎓 Learning Resources

- [Azure OpenAI Documentation](https://learn.microsoft.com/azure/ai-services/openai/)
- [Azure AI Search Documentation](https://learn.microsoft.com/azure/search/)
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [Terraform Azure Provider](https://registry.terraform.io/providers/hashicorp/azurerm/latest/docs)

---

**Built with ❤️ using Azure AI Services**
