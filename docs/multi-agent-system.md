# Multi-Agent Playbook Generation System

## Overview

The multi-agent system is the core of the playbook generation workflow. It uses three specialized AI agents working in sequence to transform a high-level user goal into a detailed, executable DevOps playbook.

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                  MULTI-AGENT WORKFLOW                         │
└──────────────────────────────────────────────────────────────┘

    User Goal: "Create Azure server with frontend and backend"
                              │
                              ▼
         ┌────────────────────────────────────┐
         │  AGENT 1: Goal Decomposition      │
         │  • Analyze user's goal            │
         │  • Detect cloud vendor            │
         │  • Break into 3-7 subtasks        │
         │  • Identify dependencies          │
         │  • Generate search keywords       │
         │  Model: GPT-4o-mini               │
         └────────────────────────────────────┘
                              │
                    Subtasks + Keywords
                              │
                              ▼
         ┌────────────────────────────────────┐
         │  AGENT 2: Playbook Generation     │
         │  (Runs for each subtask)          │
         │  • Search documentation           │
         │  • Extract relevant info          │
         │  • Create detailed steps          │
         │  • Include commands + code        │
         │  • Add troubleshooting            │
         │  Model: GPT-4o / GPT-4o-large     │
         └────────────────────────────────────┘
                              │
                    Individual Playbooks
                              │
                              ▼
         ┌────────────────────────────────────┐
         │  AGENT 3: Synthesis               │
         │  • Combine all playbooks          │
         │  • Create execution phases        │
         │  • Resolve dependencies           │
         │  • Identify parallelization       │
         │  • Add prerequisites              │
         │  Model: GPT-4o                    │
         └────────────────────────────────────┘
                              │
                              ▼
         ┌────────────────────────────────────┐
         │  FINAL OUTPUT                     │
         │  Comprehensive Execution Plan      │
         │  • Multiple phases                │
         │  • Detailed steps                 │
         │  • Complete commands              │
         │  • Troubleshooting guide          │
         │  • Documentation sources          │
         └────────────────────────────────────┘
```

## System Components

### Orchestrator

**Location**: `src/applications/rag/playbook_orchestrator.py`

The orchestrator coordinates all three agents:

```python
from applications.rag.playbook_orchestrator import PlaybookOrchestrator
from tools.database import get_async_session

# Initialize orchestrator
async with get_async_session() as session:
    orchestrator = PlaybookOrchestrator(
        session=session,
        enable_langfuse=True  # Enable tracing
    )

    # Generate playbook
    result = await orchestrator.generate_playbook(
        user_goal="Create an Azure VM with PostgreSQL and Redis"
    )

    # Access results
    execution_plan = result["execution_plan"]
    print(f"Phases: {len(execution_plan.execution_plan.phases)}")
    print(f"Tasks: {sum(len(p.tasks) for p in execution_plan.execution_plan.phases)}")
```

**Key Features**:
- Manages agent lifecycle
- Registers tools with agents
- Handles errors gracefully
- Provides comprehensive logging
- Supports Langfuse tracing

### Agent Architecture

All agents extend `TracedAgent`, which provides:

**Location**: `src/logic/llm/traced_agent.py`

```python
class TracedAgent:
    """
    Base class for all agents with built-in tracing and prompt management.

    Features:
    - Azure OpenAI integration
    - Langfuse prompt versioning
    - Automatic tracing
    - Structured output (Pydantic)
    - Error handling
    """
```

**Common Features**:
1. **Prompt Management**: Prompts stored in Langfuse, versioned
2. **Output Validation**: All outputs are Pydantic models
3. **Tracing**: Full observability via Langfuse
4. **Error Handling**: Graceful failures with detailed logs
5. **Model Selection**: Automatic model routing based on complexity

## Agent Workflow

### Step 1: Goal Decomposition

**Agent**: `GoalDecompositionAgent`
**Model**: GPT-4o-mini (fast and cost-effective)
**Purpose**: Break down user's high-level goal into specific subtasks

**Input**:
```
"Create an Azure server with a frontend React app and backend Node.js API"
```

**Processing**:
1. Analyze goal for cloud vendor mentions
2. Identify main components (server, frontend, backend)
3. Determine necessary infrastructure
4. Create dependency graph
5. Generate search keywords

**Output**:
```json
{
    "vendor": "azure",
    "goal_summary": "Deploy React frontend and Node.js backend on Azure VM",
    "subtasks": [
        {
            "id": "task-1",
            "title": "Create Azure Virtual Machine",
            "description": "Provision a VM to host both applications",
            "keywords": ["azure vm", "virtual machine creation", "linux vm"],
            "complexity": "simple",
            "dependencies": []
        },
        {
            "id": "task-2",
            "title": "Configure Network Security",
            "description": "Set up NSG rules for HTTP/HTTPS traffic",
            "keywords": ["azure nsg", "network security", "firewall rules"],
            "complexity": "simple",
            "dependencies": ["task-1"]
        },
        {
            "id": "task-3",
            "title": "Deploy Node.js Backend",
            "description": "Install Node.js, deploy API, configure PM2",
            "keywords": ["node.js deployment", "pm2", "azure api"],
            "complexity": "medium",
            "dependencies": ["task-1", "task-2"]
        },
        {
            "id": "task-4",
            "title": "Deploy React Frontend",
            "description": "Build React app, configure nginx, setup reverse proxy",
            "keywords": ["react deployment", "nginx", "reverse proxy"],
            "complexity": "medium",
            "dependencies": ["task-1", "task-2", "task-3"]
        }
    ]
}
```

**See**: [Goal Decomposition Agent Details](agents/goal-decomposition-agent.md)

### Step 2: Playbook Generation (Per Subtask)

**Agent**: `PlaybookGenerationAgent`
**Model**: GPT-4o or GPT-4o-large (based on complexity)
**Purpose**: Create detailed, executable playbook for each subtask

**Input** (for task-1):
```json
{
    "task_id": "task-1",
    "task_title": "Create Azure Virtual Machine",
    "task_description": "Provision a VM to host both applications",
    "keywords": ["azure vm", "virtual machine creation", "linux vm"],
    "vendor": "azure"
}
```

**Processing**:
1. **Search Documentation** (using search_documents tool):
   - Query 1: "azure virtual machine creation ubuntu linux"
   - Query 2: "azure vm sizing web application hosting"
   - Returns top 10 relevant chunks per query

2. **Extract Information**:
   - VM creation commands
   - Sizing recommendations
   - Best practices
   - Common issues

3. **Generate Playbook**:
   - Detailed steps with explanations
   - Complete CLI commands with parameter descriptions
   - Code snippets (Bash, PowerShell, Terraform)
   - Verification commands
   - Troubleshooting section (2-3 common issues)

**Output**:
```json
{
    "task_id": "task-1",
    "title": "Create Azure Virtual Machine",
    "playbook": {
        "overview": "This playbook guides you through creating an Azure Ubuntu VM...",
        "estimated_time": "15-20 minutes",
        "prerequisites": [
            "Azure CLI installed and configured",
            "Active Azure subscription",
            "Resource group created"
        ],
        "steps": [
            {
                "step": 1,
                "title": "Create Resource Group (if not exists)",
                "description": "Resource groups provide a logical container for Azure resources. All resources must be in a resource group.",
                "commands": [
                    "az group create \\",
                    "  --name myResourceGroup \\        # Name for your resource group",
                    "  --location eastus                # Azure region"
                ],
                "code_snippets": [],
                "verification": "az group show --name myResourceGroup",
                "troubleshooting": [
                    "Error 'resource group already exists': Use existing group or choose different name",
                    "Error 'location not found': Run 'az account list-locations' to see valid locations"
                ]
            },
            {
                "step": 2,
                "title": "Create Virtual Machine",
                "description": "Provision Ubuntu VM with appropriate sizing for web hosting. Standard_B2s provides 2 vCPUs and 4GB RAM, suitable for small applications.",
                "commands": [
                    "az vm create \\",
                    "  --resource-group myResourceGroup \\",
                    "  --name myVM \\",
                    "  --image Ubuntu2204 \\            # Ubuntu 22.04 LTS",
                    "  --size Standard_B2s \\           # 2 vCPU, 4GB RAM",
                    "  --admin-username azureuser \\",
                    "  --generate-ssh-keys \\           # Auto-generate SSH keys",
                    "  --public-ip-sku Standard \\",
                    "  --output json"
                ],
                "verification": "az vm show --resource-group myResourceGroup --name myVM --show-details",
                "troubleshooting": [
                    "Error 'quota exceeded': Choose smaller VM size or request quota increase",
                    "Error 'SSH key generation failed': Specify --ssh-key-value with existing public key",
                    "VM stuck in 'Creating' state: Check Activity Log for detailed errors"
                ]
            }
        ],
        "sources": [
            {
                "title": "Create a Linux VM - Azure CLI",
                "source": "azure",
                "url": "https://docs.microsoft.com/azure/virtual-machines/linux/quick-create-cli",
                "relevance": "Primary guide for VM creation using Azure CLI"
            }
        ]
    }
}
```

**See**: [Playbook Generation Agent Details](agents/playbook-generation-agent.md)

### Step 3: Synthesis

**Agent**: `SynthesisAgent`
**Model**: GPT-4o (complex reasoning)
**Purpose**: Combine individual playbooks into unified execution plan

**Input**:
- Original user goal
- All playbooks from step 2
- Dependency graph from step 1

**Processing**:
1. **Analyze Dependencies**:
   - Identify prerequisite tasks
   - Find parallelization opportunities
   - Group related tasks

2. **Create Execution Phases**:
   - Phase 1: Infrastructure (parallel tasks)
   - Phase 2: Configuration (sequential tasks)
   - Phase 3: Deployment (dependent tasks)

3. **Merge Content**:
   - Combine prerequisites
   - Preserve all step details
   - Aggregate documentation sources
   - Add architecture overview
   - Create post-deployment checklist

**Output**:
```json
{
    "goal": "Deploy React frontend and Node.js backend on Azure VM",
    "vendor": "azure",
    "estimated_total_time": "45-60 minutes",
    "prerequisites": [
        "Azure CLI installed and configured",
        "Active Azure subscription with VM quota",
        "Node.js 18+ installed locally",
        "React application source code"
    ],
    "execution_plan": {
        "phases": [
            {
                "phase": 1,
                "name": "Infrastructure Provisioning",
                "description": "Set up Azure VM and network security",
                "estimated_time": "15-20 minutes",
                "can_parallelize": false,
                "tasks": [
                    {
                        "task_id": "task-1",
                        "title": "Create Azure Virtual Machine",
                        "why_first": "VM must exist before configuring security or deploying applications",
                        "steps": [ /* full steps from playbook */ ]
                    },
                    {
                        "task_id": "task-2",
                        "title": "Configure Network Security",
                        "why_first": "Security rules must be in place before exposing applications",
                        "steps": [ /* full steps from playbook */ ]
                    }
                ]
            },
            {
                "phase": 2,
                "name": "Application Deployment",
                "description": "Deploy backend API and frontend app",
                "estimated_time": "25-35 minutes",
                "can_parallelize": false,
                "tasks": [
                    {
                        "task_id": "task-3",
                        "title": "Deploy Node.js Backend",
                        "why_first": "Backend must be running before frontend can connect",
                        "steps": [ /* full steps from playbook */ ]
                    },
                    {
                        "task_id": "task-4",
                        "title": "Deploy React Frontend",
                        "why_first": "Frontend depends on backend API endpoints",
                        "steps": [ /* full steps from playbook */ ]
                    }
                ]
            }
        ]
    },
    "dependencies_graph": {
        "task-1": [],
        "task-2": ["task-1"],
        "task-3": ["task-1", "task-2"],
        "task-4": ["task-1", "task-2", "task-3"]
    },
    "all_sources": [ /* combined from all playbooks */ ],
    "architecture_overview": "Single Azure VM hosting both frontend and backend...",
    "post_deployment": [
        "Configure custom domain and SSL certificate",
        "Set up Azure Monitor for application insights",
        "Enable automated backups for VM"
    ]
}
```

**See**: [Synthesis Agent Details](agents/synthesis-agent.md)

## Model Routing

The system uses intelligent model routing to balance cost and quality:

**Location**: `src/logic/llm/model_router.py`

```python
class ModelRouter:
    """
    Routes tasks to appropriate models based on complexity.

    Routing Strategy:
    - GPT-4o-mini: Simple tasks (parsing, classification)
    - GPT-4o: Standard tasks (playbook generation)
    - GPT-4o-large: Complex tasks (long context, deep reasoning)
    """

    def get_model_for_task(self, task_type: TaskType) -> ModelConfig:
        """
        Select model based on task type.

        Rules:
        - Goal decomposition → GPT-4o-mini (fast parsing)
        - Playbook generation → GPT-4o or GPT-4o-large (based on subtask count)
        - Synthesis → GPT-4o (complex reasoning)
        - Reranking → GPT-4o-mini (fast scoring)
        """
```

**Cost Optimization**:
- Goal decomposition: ~500 tokens input, 1K tokens output = ~$0.005
- Playbook generation: ~5K tokens input, 3K tokens output = ~$0.05 per subtask
- Synthesis: ~10K tokens input, 4K tokens output = ~$0.10
- **Total per playbook**: ~$0.20-0.50 depending on complexity

## Prompt Management

All prompts are stored in Langfuse for versioning and A/B testing:

**Location**: `src/prompts/langfuse/`

### Prompt Files
1. `goal-decomposition.md` - Goal decomposition system prompt
2. `playbook-generation.md` - Playbook generation system prompt
3. `playbook-synthesis.md` - Synthesis system prompt
4. `document-reranking.md` - Reranking scoring prompt

### Updating Prompts
```python
# Update prompts in Langfuse
python src/prompts/update_langfuse_prompts.py

# Agents automatically fetch latest prompt version
# No code changes needed
```

### Prompt Versioning
```python
# Fetch specific prompt version
prompt = langfuse.get_prompt(
    name="goal-decomposition",
    version=3  # Or label="production"
)
```

## Tracing and Observability

The system provides full observability via Langfuse:

### Trace Structure
```
Trace: playbook_generation_abc123
├─ Span: goal_decomposition_abc1
│  ├─ Input: user_goal
│  ├─ Prompt: goal-decomposition v3
│  ├─ Model: gpt-4o-mini
│  └─ Output: GoalDecompositionOutput
│
├─ Span: playbook_generation_task-1_abc1
│  ├─ Input: task details
│  ├─ Tool Call: search_documents (query: "azure vm creation")
│  ├─ Tool Call: search_documents (query: "azure vm sizing")
│  ├─ Prompt: playbook-generation v2
│  ├─ Model: gpt-4o
│  └─ Output: PlaybookGenerationOutput
│
├─ Span: playbook_generation_task-2_abc1
│  └─ ... (similar structure)
│
└─ Span: synthesis_abc1
   ├─ Input: all playbooks + dependencies
   ├─ Prompt: playbook-synthesis v1
   ├─ Model: gpt-4o
   └─ Output: SynthesisOutput
```

### Viewing Traces
- **Langfuse Dashboard**: https://cloud.langfuse.com
- **API**: Query traces programmatically
- **Metrics**: Token usage, latency, cost per agent

## Agent Communication

Agents don't directly communicate - orchestrator manages data flow:

```python
# Orchestrator coordinates agents
class PlaybookOrchestrator:
    async def generate_playbook(self, user_goal: str):
        # 1. Goal decomposition
        decomposition = await self.goal_agent.decompose_goal(user_goal)

        # 2. Generate playbooks (one per subtask)
        playbooks = []
        for subtask in decomposition.subtasks:
            playbook = await self.playbook_agent.generate_playbook(
                task_id=subtask.id,
                task_title=subtask.title,
                task_description=subtask.description,
                keywords=subtask.keywords,
                vendor=decomposition.vendor
            )
            playbooks.append(playbook)

        # 3. Synthesize
        execution_plan = await self.synthesis_agent.synthesize_playbooks(
            original_goal=user_goal,
            vendor=decomposition.vendor,
            playbooks=playbooks,
            subtask_dependencies=build_dependency_graph(decomposition.subtasks)
        )

        return execution_plan
```

## Error Handling

The system implements comprehensive error handling:

### Agent-Level Errors
```python
try:
    result = await agent.call_and_log_run(user_input)
except Exception as e:
    logger.error(f"Agent failed: {e}", exc_info=True)
    # Return graceful failure or retry
```

### Tool Errors
```python
# search_documents tool handles failures
try:
    results = await search_documents(query="...")
except Exception as e:
    return f"Search failed: {str(e)}\nTry alternative query or contact support"
```

### Orchestrator Errors
```python
# Orchestrator catches all errors and provides context
try:
    result = await orchestrator.generate_playbook(user_goal)
except Exception as e:
    logger.error(f"Playbook generation failed: {e}")
    # Return error to user with suggestions
```

## Performance Optimization

### Parallel Processing
Currently sequential, but could parallelize:
```python
# Future: Generate playbooks in parallel
import asyncio

playbooks = await asyncio.gather(*[
    playbook_agent.generate_playbook(**subtask)
    for subtask in decomposition.subtasks
])
```

### Caching
- Search results cached within session
- Embeddings cached in vector store
- Prompt templates cached in memory

### Token Optimization
- Limit search results to top 10 per query
- Maximum 2 searches per playbook
- Compress context for synthesis

## API Integration

The multi-agent system is exposed via REST API:

**Endpoint**: `POST /api/v1/playbook/generate`

```bash
curl -X POST http://localhost:8000/api/v1/playbook/generate \
  -H "Content-Type: application/json" \
  -d '{
    "user_goal": "Create Azure VM with PostgreSQL",
    "format": "json"
  }'
```

**Response**:
```json
{
    "execution_plan": { /* SynthesisOutput */ },
    "session_id": "abc-123",
    "trace_id": "xyz-789",
    "metadata": {
        "num_subtasks": 3,
        "num_playbooks": 3,
        "num_phases": 2
    }
}
```

## Configuration

Configure via `settings.toml`:

```toml
[langfuse]
LANGFUSE_PUBLIC_KEY = "${LANGFUSE_PUBLIC_KEY}"
LANGFUSE_SECRET_KEY = "${LANGFUSE_SECRET_KEY}"
LANGFUSE_HOST = "https://cloud.langfuse.com"
PROMPT_LABEL = "production"

[langfuse.prompts]
GOAL_DECOMPOSITION_PROMPT = "goal-decomposition"
PLAYBOOK_GENERATION_PROMPT = "playbook-generation"
PLAYBOOK_SYNTHESIS_PROMPT = "playbook-synthesis"

[rag]
MAX_SEARCH_RESULTS = 10
MAX_SEARCHES_PER_TASK = 2
ENABLE_RERANKING = true
```

## Best Practices

### Prompt Engineering
1. **Be explicit**: Specify exact output format
2. **Provide examples**: Show desired output structure
3. **Set constraints**: Limit search calls, token usage
4. **Test variations**: Use Langfuse for A/B testing

### Error Recovery
1. **Graceful degradation**: Return partial results if possible
2. **Detailed logging**: Log all errors with context
3. **User feedback**: Provide actionable error messages

### Cost Management
1. **Use mini models**: Goal decomposition, reranking
2. **Limit context**: Only include relevant chunks
3. **Cache results**: Reuse search results when possible
4. **Monitor usage**: Track tokens per request

## Related Documentation

- [Goal Decomposition Agent](agents/goal-decomposition-agent.md)
- [Playbook Generation Agent](agents/playbook-generation-agent.md)
- [Synthesis Agent](agents/synthesis-agent.md)
- [Document Search Tool](document-search-tool.md)
- [Reranker](reranker.md)
