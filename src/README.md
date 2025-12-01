# AI-Powered Documentation Assistant

An intelligent, enterprise-ready system for ingesting, processing, and querying technical documentation from multiple sources (Azure, AWS, GCP, blogs) using Azure OpenAI and hybrid search.

## 🎯 Project Overview

This system provides:
- **Multi-source ingestion**: Azure, AWS, GCP documentation via GitHub API or Git clone
- **Intelligent chunking**: Semantic and structure-aware strategies with overlap handling
- **Hybrid search**: Vector similarity + keyword search with Azure AI Search
- **Multi-agent playbook generation**: Three-agent system for automated DevOps playbook creation
- **LLM routing**: Automatic model selection (GPT-4o-mini, GPT-4o, GPT-4o-large) based on task complexity
- **LLM-based reranking**: GPT-4o scoring documents on actionability, topical fit, and temporal relevance
- **Evaluation framework**: Automated prompt and retrieval quality assessment
- **Langfuse integration**: Prompt management, versioning, and LLM tracing
- **Enterprise-ready**: Azure Key Vault, Application Insights, comprehensive logging

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     INGESTION LAYER                         │
│  GitHub API/Git Clone → Versioning → Enrichment → Storage  │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    PROCESSING LAYER                         │
│  Chunking → Embeddings (Ada-002) → Azure AI Search Index   │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│              RETRIEVAL & RERANKING                          │
│  Query → Hybrid Search → LLM Reranking (GPT-4o) → Results  │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│           MULTI-AGENT PLAYBOOK GENERATION                   │
│  Goal Decomposition → Playbook Generation → Synthesis      │
│  (Model Router: GPT-4o-mini/GPT-4o/GPT-4o-large)          │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                      API LAYER                              │
│  FastAPI → /playbook/generate → JSON/Markdown Response     │
└─────────────────────────────────────────────────────────────┘
```

### Technology Stack

**Backend:**
- FastAPI (async Python web framework)
- SQLAlchemy 2.0 (ORM with async support)
- PostgreSQL 15+ with pgvector (vector database)

**Azure Services:**
- Azure OpenAI (GPT-4o-mini, GPT-4o, GPT-4o-large, text-embedding-ada-002)
- Azure AI Search (hybrid vector + keyword search)
- Azure Database for PostgreSQL (structured data)
- Azure Blob Storage (raw documents)
- Azure Key Vault (secrets management)
- Azure Application Insights (monitoring)

**ML/NLP:**
- Langfuse (prompt management, LLM tracing)
- BeautifulSoup4 (markdown parsing)
- GitHub API & Git (documentation fetching)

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

# Playbook generation (JSON format)
curl -X POST http://localhost:8000/api/v1/playbook/generate \
  -H "Content-Type: application/json" \
  -d '{"user_goal": "Create an Azure VM with web server and database", "format": "json"}'

# Playbook generation (Markdown format)
curl -X POST http://localhost:8000/api/v1/playbook/generate \
  -H "Content-Type: application/json" \
  -d '{"user_goal": "Create an Azure VM with web server and database", "format": "markdown"}'

# Check playbook health
curl http://localhost:8000/api/v1/playbook/health
```

### API Documentation

Once the server is running, interactive API documentation is available at:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## 📁 Project Structure

```
src/
├── services/           # API Layer (FastAPI routes)
│   ├── api/v1/        # API endpoints
│   │   ├── health.py      # Health check
│   │   ├── ingestion.py   # Document ingestion API
│   │   ├── monitoring.py  # Monitoring & metrics API
│   │   ├── playbook.py    # Playbook generation API
│   │   └── router.py      # Main router
│   └── main.py        # FastAPI app
├── applications/       # Business Logic (use cases)
│   ├── ingestion/     # Document ingestion workflows
│   ├── processing/    # Document processing pipelines
│   ├── indexing/      # Azure AI Search indexing workflows
│   ├── retrieval/     # Query & search workflows
│   ├── rag/           # Multi-agent playbook generation (RAG)
│   ├── monitoring/    # Document versioning & change tracking
│   └── evaluation/    # Evaluation workflows
├── logic/             # Domain Logic (algorithms)
│   ├── chunking/      # Chunking strategies (semantic, structural)
│   ├── embedding/     # Embedding generation
│   ├── retrieval/     # Search algorithms & reranking
│   ├── llm/           # LLM selection, prompting, agents
│   │   ├── agents/        # Multi-agent system
│   │   │   ├── goal_decomposition_agent.py
│   │   │   ├── playbook_generation_agent.py
│   │   │   └── synthesis_agent.py
│   │   ├── model_router.py    # Intelligent model selection
│   │   └── traced_agent.py    # Langfuse-traced agents
│   ├── fetching/      # Document fetching (GitHub API, Git clone)
│   └── analysis/      # Text analysis utilities
├── data/              # Data Layer
│   ├── models/        # SQLAlchemy models
│   ├── schemas/       # Pydantic schemas & dataclasses
│   │   ├── agents.py      # Agent input/output schemas
│   │   ├── chunk.py       # Chunk schemas
│   │   ├── document.py    # Document schemas
│   │   ├── playbook.py    # Playbook API schemas
│   │   ├── reranking.py   # Reranking schemas
│   │   └── search.py      # Search schemas
│   └── repositories/  # Data access layer
├── prompts/           # Langfuse Prompt Management
│   ├── langfuse/      # Prompt markdown files
│   │   ├── goal-decomposition.md
│   │   ├── playbook-generation.md
│   │   └── playbook-synthesis.md
│   └── update_langfuse_prompts.py  # Sync script
├── tools/             # Infrastructure Tools
│   ├── azure_openai.py      # OpenAI client
│   ├── azure_ai_search.py   # AI Search client
│   ├── azure_blob.py        # Blob Storage client
│   ├── azure_keyvault.py    # Key Vault client
│   ├── github_client.py     # GitHub API client
│   └── database.py          # DB session manager
└── utils/             # Utilities
    ├── config.py      # Configuration (dynaconf)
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

**Development Environment (~$160-220/month):**
- PostgreSQL (Basic): ~$25/month
- Azure OpenAI (GPT-4o pricing):
  - Input: $2.50 per 1M tokens
  - Output: $10.00 per 1M tokens
  - Embeddings (Ada-002): $0.10 per 1M tokens
  - Monthly estimate: ~$50-150/month (depending on usage)
- Azure AI Search (Basic): ~$75/month
- Blob Storage: ~$5/month
- Key Vault, App Insights: ~$5/month

**Token Usage Examples:**
- 1 playbook generation: ~5,000-15,000 tokens (Goal Decomposition + Playbook Generation + Synthesis)
- 1 document reranking (10 docs): ~2,000-5,000 tokens
- 1 embedding generation (1500 tokens): $0.00015

**Production Environment:** See [docs/pricing/cost-analysis.md](docs/pricing/cost-analysis.md)

## 📚 Documentation

Comprehensive documentation is available throughout the repository:

### Architecture & Design
- [System Architecture](docs/architecture/01-system-overview.md)
- [Component Specifications](docs/architecture/02-component-specifications.md)
- [LLM Selection Strategy](docs/design-decisions/llm-selection-strategy.md)
- [Chunking Strategy](docs/design-decisions/chunking-strategy.md)
- [Retrieval Strategy](docs/design-decisions/retrieval-strategy.md)

### Component Documentation
- [Document Fetching System](logic/fetching/README.md) - GitHub API vs Git clone strategies
- [Langfuse Prompts](prompts/README.md) - Multi-agent prompt management
- [Integration Tests](tests/integration/README.md) - Testing with real Azure services
- [Integration Tests Quick Start](tests/integration/QUICKSTART.md) - Fast testing guide
- [Hybrid Fetching Implementation](HYBRID_FETCHING.md) - Git clone + API approach

### Deployment & Operations
- [Terraform Infrastructure](infrastructure/terraform/README.md) - Azure infrastructure provisioning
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
- **Multi-source fetching**: GitHub API & Git clone for Azure, AWS, GCP docs
  - **Azure**: Microsoft Azure documentation (azure-docs)
  - **AWS**: 30 AWS service repositories (EC2, Lambda, S3, RDS, IAM, CloudFormation, and more)
  - **GCP**: Google Cloud Platform documentation (configurable)
- **Hybrid fetching strategy**: Fast git clone for bulk ingestion, API for incremental updates
- **Versioning**: Track document changes via git SHA and content hash
- **Metadata enrichment**: Frontmatter parsing, auto-tag generation
- **Smart chunking**: Semantic and structure-aware strategies with overlap handling

### Advanced Retrieval
- **Hybrid search**: Vector similarity (1536-dim embeddings) + BM25 keyword search
- **LLM-based reranking**: GPT-4o scores documents on:
  - Actionability (1-5): Concrete steps, commands, configuration
  - Topical fit (1-5): Relevance to specific goal and cloud vendor
  - Temporal fit (1-5): Currency and alignment with latest practices
- **Composite scoring**: Weighted combination (30% search, 40% actionability, 20% topical, 10% temporal)
- **Context building**: Assemble optimal context for LLMs with chunk overlap

### Multi-Agent Playbook Generation
- **Goal Decomposition Agent**: Breaks user goals into 3-7 specific subtasks
  - Detects cloud vendor (Azure, AWS, GCP, multi)
  - Identifies task dependencies
  - Generates search keywords
  - Assigns complexity levels (simple, medium, complex)
- **Playbook Generation Agent**: Creates detailed playbooks for each subtask
  - Searches documentation (2 searches max per task)
  - Provides step-by-step instructions
  - Includes CLI commands, code snippets, verification steps
  - Comprehensive troubleshooting (2-3 issues per step)
- **Synthesis Agent**: Combines playbooks into unified execution plan
  - Groups tasks into logical phases
  - Respects dependencies and parallelization opportunities
  - Preserves all detail from original playbooks
  - Generates architecture overview and post-deployment steps

### LLM Orchestration
- **Model routing**: Intelligent model selection based on task complexity
  - GPT-4o-mini: Simple tasks (subtask count ≤3, low complexity)
  - GPT-4o: Standard tasks (subtask count 4-5, medium complexity)
  - GPT-4o-large: Complex tasks (subtask count ≥6, high complexity)
- **Prompt management**: Langfuse-managed versioned prompts
- **LLM tracing**: Full observability via Langfuse traces
- **Cost tracking**: Token usage monitoring per agent and total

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
