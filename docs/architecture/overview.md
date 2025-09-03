# AI Documentation Assistant — Architecture Overview

## Purpose
An AI-powered documentation assistant that ingests, versions, and indexes heterogeneous sources (Azure, AWS, GCP docs, blogs, internal wikis). Users ask questions in natural language and receive **step-by-step, version-aware, vendor-specific instruction sets** with citations.

## High-Level Components
- **ETL Pipeline:** Event-driven ingestion, normalization, chunking, versioning, embeddings, and indexing.
- **Vector Search:** Azure AI Search for hybrid keyword + embedding retrieval.
- **Agent Workflow:** Parses user queries, generates subtasks, retrieves chunks, reranks, and synthesizes instructions.
- **LLM Routing:** Small models for parsing & reranking, large models for synthesis.
- **Observability:** Telemetry, provenance, and trust baked in.

## Key Design Principles
- Determinism: stable chunk IDs for diffs/provenance.
- Modularity: ETL and Agent workflows loosely coupled.
- Trust: every step cites its source doc + version.
- Cost Efficiency: multi-model strategy + diff-based reindexing.
