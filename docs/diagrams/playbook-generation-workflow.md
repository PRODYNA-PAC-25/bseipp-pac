# Playbook Generation Workflow - User Story

This diagram shows the end-to-end workflow for generating a DevOps playbook from a high-level user goal. The system uses a multi-agent architecture with three specialized agents that work together to decompose goals, search documentation, and synthesize comprehensive execution plans.

## Workflow Diagram

```mermaid
sequenceDiagram
    actor User
    participant Orchestrator as Orchestration Agent
    participant GoalAgent as Goal Decomposition Agent
    participant PlaybookAgent as Playbook Generation Agent
    participant AzureSearch as Azure AI Search
    participant Reranker as LLM Reranker
    participant SynthesisAgent as Synthesis Agent

    User->>Orchestrator: POST /playbook/generate

    Orchestrator->>GoalAgent: Decompose goal
    GoalAgent-->>Orchestrator: Subtasks (3-7 tasks)
    loop For each subtask
        Orchestrator->>PlaybookAgent: Generate Playbook
        PlaybookAgent->>AzureSearch: Fetch document chunks
        AzureSearch-->>PlaybookAgent: 20 documents (fetch_k = 2x)
        PlaybookAgent->>Reranker: Rerank documents
        Reranker-->>PlaybookAgent: 10 documents (top_k)

        PlaybookAgent-->>Orchestrator: Detailed Playbook + Sources
    end

    Orchestrator->>SynthesisAgent: Synthesize Playbook

    SynthesisAgent-->>Orchestrator: Unified Execution Plan

    Orchestrator-->>User: Response
```

## Workflow Summary

1. **User Request**: User submits a high-level goal (e.g., "Create Azure VM with web server and database")

2. **Goal Decomposition**: Goal Decomposition Agent analyzes the request and breaks it into 3-7 specific subtasks with dependencies

3. **Playbook Generation** (for each subtask):
   - Playbook Agent searches documentation via Azure AI Search
   - Search returns 20 documents (fetching 2x for better reranking)
   - LLM Reranker scores documents and returns top 10 most relevant
   - Agent generates detailed playbook with steps, commands, and troubleshooting

4. **Synthesis**: Synthesis Agent combines all playbooks into a unified execution plan with proper phase grouping and dependency management

5. **Response**: Complete execution plan returned to user in JSON or Markdown format

## Key Components

- **Orchestration Agent**: Coordinates the multi-agent workflow (FastAPI backend + PlaybookOrchestrator)
- **Goal Decomposition Agent**: Breaks user goals into subtasks (GPT-4o-mini)
- **Playbook Generation Agent**: Creates detailed playbooks using documentation search (GPT-4o)
- **Azure AI Search**: Hybrid search (vector + BM25) for documentation retrieval
- **LLM Reranker**: Scores documents on actionability, topical fit, temporal fit (GPT-4o)
- **Synthesis Agent**: Combines playbooks into unified execution plan (GPT-4o/GPT-4o-large)

## Reranking Process

The system fetches 2x documents (e.g., 20) from Azure AI Search, then uses LLM-based reranking to score and select the top N (e.g., 10) most relevant documents based on:

- **Actionability (40%)**: Concrete steps, commands, configuration examples
- **Topical Fit (20%)**: Relevance to specific goal and cloud vendor
- **Temporal Fit (10%)**: Currency and alignment with latest practices
- **Search Score (30%)**: Original hybrid search relevance

This two-stage approach (fetch → rerank) significantly improves result quality compared to search alone.
