# Synthesis Agent

## Overview

The Synthesis Agent combines individual playbooks into a unified execution plan with phases, dependencies, and a comprehensive architecture overview.

**Location**: `src/logic/llm/agents/synthesis_agent.py`

## Purpose

**Input**: All playbooks + dependency graph
```json
{
    "original_goal": "Deploy frontend and backend on Azure",
    "vendor": "azure",
    "playbooks": [playbook1, playbook2, playbook3],
    "subtask_dependencies": {"task-1": [], "task-2": ["task-1"], ...}
}
```

**Output**: Comprehensive execution plan
```json
{
    "goal": "...",
    "vendor": "azure",
    "execution_plan": {
        "phases": [
            {
                "phase": 1,
                "name": "Infrastructure Provisioning",
                "tasks": [...]
            }
        ]
    },
    "dependencies_graph": {...},
    "all_sources": [...]
}
```

## Key Features

### 1. Phase Creation

Groups tasks into logical execution phases:

**Common Phase Patterns**:
- **Phase 1: Infrastructure** - Create VMs, networks, storage
- **Phase 2: Configuration** - Install software, configure services
- **Phase 3: Deployment** - Deploy applications, configure load balancers
- **Phase 4: Validation** - Run tests, verify health

### 2. Dependency Resolution

Ensures tasks execute in correct order:

```python
# Example dependencies
{
    "task-1": [],                    # No dependencies
    "task-2": ["task-1"],           # Depends on task-1
    "task-3": ["task-1"],           # Also depends on task-1
    "task-4": ["task-2", "task-3"]  # Depends on both
}
```

### 3. Parallelization Detection

Identifies tasks that can run concurrently:

```json
{
    "phase": 1,
    "can_parallelize": true,
    "tasks": [
        {"task_id": "task-2"},  # Both depend only on task-1
        {"task_id": "task-3"}   # Can run in parallel
    ]
}
```

### 4. Complete Step Preservation

The synthesis agent maintains ALL step details:

**Critical Requirement**: Do NOT simplify steps
```json
// CORRECT - Full step objects
"steps": [
    {
        "step": 1,
        "title": "Create VNet",
        "description": "...",
        "commands": [...],
        "verification": "...",
        "troubleshooting": [...]
    }
]

// WRONG - Simplified strings
"steps": ["Create VNet", "Configure subnet"]
```

## Implementation

### Class Definition

```python
class SynthesisAgent(TracedAgent):
    """
    Agent that synthesizes multiple playbooks into comprehensive execution plan.

    Uses GPT-4o for complex reasoning and organization.
    """

    def __init__(self, enable_langfuse: bool = True):
        prompt_name = "playbook-synthesis"
        model_config = get_model_router().get_model_for_task(TaskType.SYNTHESIS)

        super().__init__(
            prompt_name=prompt_name,
            enable_langfuse=enable_langfuse,
            output_type=SynthesisOutput,
            model_deployment=model_config.deployment_name
        )
```

### Main Method

```python
async def synthesize_playbooks(
    self,
    original_goal: str,
    vendor: str,
    playbooks: List[PlaybookGenerationOutput],
    subtask_dependencies: Dict[str, List[str]],
    span_name: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    trace_id: Optional[str] = None,
) -> SynthesisOutput:
    """
    Synthesize multiple playbooks into execution plan.
    """
```

## Output Schema

```python
class ExecutionTask(BaseModel):
    task_id: str
    title: str
    why_first: str  # Explanation of task ordering
    steps: List[PlaybookStep]  # Full step objects, not strings!

class ExecutionPhase(BaseModel):
    phase: int
    name: str
    description: str
    estimated_time: str
    can_parallelize: bool
    tasks: List[ExecutionTask]

class ExecutionPlan(BaseModel):
    phases: List[ExecutionPhase]

class SynthesisOutput(BaseModel):
    goal: str
    vendor: str
    estimated_total_time: str
    prerequisites: List[str]
    execution_plan: ExecutionPlan
    dependencies_graph: Dict[str, List[str]]
    all_sources: List[DocumentSource]
    architecture_overview: str
    post_deployment: List[str]
```

## Model Configuration

Uses **GPT-4o** for synthesis:

```python
# Requires complex reasoning
# Must understand dependencies
# Needs to organize large context
TaskType.SYNTHESIS -> {
    "deployment_name": "gpt-4o",
    "temperature": 0.5,
    "max_tokens": 4000
}
```

## Performance Metrics

- **Latency**: 10-20 seconds
- **Token Usage**: 10K-20K input, 3K-5K output
- **Cost**: ~$0.10-0.15 per synthesis
- **Success Rate**: >90%

## Best Practices

1. **Preserve Detail**: Keep all step information
2. **Logical Phases**: Group related tasks
3. **Clear Dependencies**: Explain why tasks are ordered
4. **Unified Prerequisites**: Merge prerequisites from all playbooks
5. **Complete Sources**: Include all documentation references

## Related Documentation

- [Multi-Agent System](../multi-agent-system.md)
- [Goal Decomposition Agent](goal-decomposition-agent.md)
- [Playbook Generation Agent](playbook-generation-agent.md)
