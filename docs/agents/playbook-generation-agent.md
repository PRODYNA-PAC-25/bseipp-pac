# Playbook Generation Agent

## Overview

The Playbook Generation Agent creates detailed, executable playbooks for individual subtasks. It uses the `search_documents` tool to find relevant documentation and generates comprehensive step-by-step instructions.

**Location**: `src/logic/llm/agents/playbook_generation_agent.py`

## Purpose

**Input**: Single subtask from goal decomposition
```json
{
    "task_id": "task-1",
    "task_title": "Create Azure Virtual Machine",
    "task_description": "Provision Ubuntu VM for hosting applications",
    "keywords": ["azure vm", "ubuntu", "linux vm"],
    "vendor": "azure"
}
```

**Output**: Detailed playbook with steps, commands, and troubleshooting
```json
{
    "task_id": "task-1",
    "title": "Create Azure Virtual Machine",
    "playbook": {
        "overview": "...",
        "steps": [...],
        "prerequisites": [...],
        "sources": [...]
    }
}
```

## Key Features

### 1. Documentation Search

The agent uses the `search_documents` tool (max 2 searches per task):

```python
# Tool registration
self.playbook_generation_agent.tool(search_documents)

# Agent calls tool during execution
search_results = await search_documents(
    query="azure virtual machine creation ubuntu",
    vendor="azure",
    top_k=10
)
```

**Search Strategy**:
- **Query 1**: Broad search covering main topic
- **Query 2**: Specific search for details or troubleshooting
- Each query returns top 10 reranked results
- Results include full content, not just summaries

### 2. Comprehensive Step Generation

Each step includes:

**Required Elements**:
- **Title**: Clear action (e.g., "Create Resource Group")
- **Description**: Why this step matters (2-3 sentences)
- **Commands**: Complete, copy-paste ready commands with inline comments
- **Code Snippets**: Full code examples (not excerpts)
- **Verification**: Commands to verify success
- **Troubleshooting**: 2-3 common issues with solutions

**Example Step**:
```json
{
    "step": 1,
    "title": "Create Virtual Machine",
    "description": "Provision Ubuntu 22.04 VM with appropriate sizing. Standard_B2s provides 2 vCPUs and 4GB RAM, suitable for small web applications.",
    "commands": [
        "az vm create \\",
        "  --resource-group myResourceGroup \\  # Resource group name",
        "  --name myVM \\                      # VM name",
        "  --image Ubuntu2204 \\               # Ubuntu 22.04 LTS",
        "  --size Standard_B2s \\              # 2 vCPU, 4GB RAM",
        "  --admin-username azureuser \\",
        "  --generate-ssh-keys                 # Auto-generate SSH keys"
    ],
    "code_snippets": [],
    "verification": "az vm show --name myVM --resource-group myResourceGroup",
    "troubleshooting": [
        "Error 'quota exceeded': Request quota increase or use smaller VM size",
        "Timeout during creation: Check Activity Log for network or quota issues"
    ]
}
```

### 3. Multiple Implementation Methods

Playbooks provide various approaches:

- **CLI**: Azure CLI, AWS CLI, gcloud commands
- **Portal**: Web UI instructions
- **IaC**: Terraform, ARM templates, CloudFormation
- **SDK**: Python, Node.js code examples

### 4. Source Attribution

All information is attributed to documentation sources:

```json
{
    "sources": [
        {
            "title": "Quickstart: Create a Linux VM - Azure CLI",
            "source": "azure",
            "url": "https://docs.microsoft.com/...",
            "relevance": "Primary guide for VM creation using Azure CLI"
        }
    ]
}
```

## Implementation

### Class Definition

```python
class PlaybookGenerationAgent(TracedAgent):
    """
    Agent that generates detailed playbooks for specific subtasks.

    Uses GPT-4o or GPT-4o-large based on task complexity.
    Registered with search_documents tool for documentation access.
    """

    def __init__(self, enable_langfuse: bool = True):
        prompt_name = "playbook-generation"
        model_config = get_model_router().get_model_for_task(TaskType.PLAYBOOK_GENERATION)

        super().__init__(
            prompt_name=prompt_name,
            enable_langfuse=enable_langfuse,
            output_type=PlaybookGenerationOutput,
            model_deployment=model_config.deployment_name
        )
```

### Main Method

```python
async def generate_playbook(
    self,
    task_id: str,
    task_title: str,
    task_description: str,
    keywords: List[str],
    vendor: str,
    span_name: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    trace_id: Optional[str] = None,
) -> PlaybookGenerationOutput:
    """
    Generate detailed playbook for a subtask.

    Uses search_documents tool to find relevant documentation.
    """
```

### Usage Example

```python
from logic.llm.agents import PlaybookGenerationAgent

# Initialize and register tool
agent = PlaybookGenerationAgent(enable_langfuse=True)
agent.tool(search_documents)

# Generate playbook
result = await agent.generate_playbook(
    task_id="task-1",
    task_title="Create Azure VM",
    task_description="Provision Ubuntu VM for hosting",
    keywords=["azure vm", "ubuntu", "linux vm"],
    vendor="azure"
)

# Access output
print(f"Steps: {len(result.playbook.steps)}")
print(f"Prerequisites: {result.playbook.prerequisites}")
print(f"Estimated time: {result.playbook.estimated_time}")
```

## Output Schema

```python
class PlaybookStep(BaseModel):
    step: int
    title: str
    description: str
    commands: List[str]
    code_snippets: List[CodeSnippet]
    verification: str
    troubleshooting: List[str]

class Playbook(BaseModel):
    overview: str
    estimated_time: str
    prerequisites: List[str]
    steps: List[PlaybookStep]
    sources: List[DocumentSource]

class PlaybookGenerationOutput(BaseModel):
    task_id: str
    title: str
    playbook: Playbook
```

## Model Configuration

Uses **GPT-4o** or **GPT-4o-large** based on complexity:

```python
# From model_router.py
def get_model_for_playbook_generation(subtask_count: int, complexity: str):
    if subtask_count <= 3 and complexity == "simple":
        return "gpt-4o-mini"
    elif subtask_count >= 6 or complexity == "complex":
        return "gpt-4o-large"
    else:
        return "gpt-4o"
```

**Why GPT-4o/large?**
- Needs to synthesize multiple documentation chunks
- Requires deep understanding for accurate steps
- Must generate comprehensive troubleshooting
- Higher quality output justifies cost

## Performance Metrics

- **Latency**: 5-15 seconds (includes 2 searches + generation)
- **Token Usage**: 5K-10K input, 2K-4K output
- **Cost**: ~$0.05-0.10 per playbook
- **Success Rate**: >95% (complete playbooks)

## Best Practices

1. **Comprehensive Searches**: Use broad queries to get diverse results
2. **Detailed Steps**: Don't skip intermediate steps
3. **Real Examples**: Use actual commands, not placeholders
4. **Practical Troubleshooting**: Address real issues users encounter

## Related Documentation

- [Multi-Agent System](../multi-agent-system.md)
- [Goal Decomposition Agent](goal-decomposition-agent.md)
- [Synthesis Agent](synthesis-agent.md)
- [Document Search Tool](../document-search-tool.md)
