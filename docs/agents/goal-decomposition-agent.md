# Goal Decomposition Agent

## Overview

The Goal Decomposition Agent is the first agent in the multi-agent playbook generation workflow. It analyzes a user's high-level goal and breaks it down into 3-7 specific, actionable subtasks with dependencies and keywords for documentation search.

**Location**: `src/logic/llm/agents/goal_decomposition_agent.py`

## Purpose

**Input**: High-level user goal (natural language)
```
"Create an Azure server with a frontend and backend"
```

**Output**: Structured decomposition with subtasks
```json
{
    "vendor": "azure",
    "goal_summary": "Deploy frontend and backend on Azure VM",
    "subtasks": [
        {"id": "task-1", "title": "Create VM", ...},
        {"id": "task-2", "title": "Configure Network", ...},
        ...
    ]
}
```

## Architecture

```
┌──────────────────────────────────────────────────┐
│        GOAL DECOMPOSITION WORKFLOW               │
└──────────────────────────────────────────────────┘
                      │
           User Goal Input
                      │
                      ▼
        ┌─────────────────────────┐
        │  Pre-Processing         │
        │  • Detect vendor        │
        │  • Normalize input      │
        └─────────────────────────┘
                      │
                      ▼
        ┌─────────────────────────┐
        │  LLM Processing         │
        │  • Load prompt          │
        │  • Call GPT-4o-mini     │
        │  • Parse JSON output    │
        └─────────────────────────┘
                      │
                      ▼
        ┌─────────────────────────┐
        │  Output Validation      │
        │  • Validate schema      │
        │  • Check constraints    │
        │  • Return structured    │
        └─────────────────────────┘
                      │
                      ▼
         GoalDecompositionOutput
```

## Key Features

### 1. Cloud Vendor Detection

The agent detects which cloud provider the user is targeting:

```python
from logic.llm.tools.search_tools import detect_vendor

vendor = detect_vendor("Create an Azure VM")
# Returns: "azure"

vendor = detect_vendor("Set up EC2 instance on AWS")
# Returns: "aws"

vendor = detect_vendor("Deploy to Google Cloud")
# Returns: "gcp"
```

**Supported Vendors**:
- **Azure**: Keywords like "azure", "az", "vnet", "app service"
- **AWS**: Keywords like "aws", "ec2", "s3", "lambda"
- **GCP**: Keywords like "gcp", "google cloud", "compute engine"
- **Multi**: When multiple vendors mentioned
- **Any**: When no specific vendor detected

### 2. Subtask Generation

The agent breaks goals into 3-7 subtasks:

**Guidelines**:
- Minimum 3 subtasks (too few = not useful)
- Maximum 7 subtasks (too many = overwhelming)
- Each subtask should be independently achievable
- Subtasks should have clear dependencies

**Example Decomposition**:
```json
{
    "subtasks": [
        {
            "id": "task-1",
            "title": "Create Virtual Machine",
            "description": "Provision Ubuntu VM with appropriate sizing",
            "keywords": ["azure vm", "virtual machine", "ubuntu"],
            "complexity": "simple",
            "dependencies": []
        },
        {
            "id": "task-2",
            "title": "Configure Network Security",
            "description": "Set up NSG rules for HTTP/HTTPS",
            "keywords": ["nsg", "network security", "firewall"],
            "complexity": "simple",
            "dependencies": ["task-1"]
        },
        {
            "id": "task-3",
            "title": "Deploy Backend API",
            "description": "Install Node.js and deploy API code",
            "keywords": ["node.js", "api deployment", "pm2"],
            "complexity": "medium",
            "dependencies": ["task-1", "task-2"]
        }
    ]
}
```

### 3. Dependency Analysis

The agent identifies task dependencies:

**Dependency Types**:
- **Sequential**: task-2 must wait for task-1
- **Parallel**: task-2 and task-3 can run simultaneously
- **Prerequisite**: task-4 requires task-1, task-2, task-3

**Dependency Graph**:
```
task-1 (VM Creation)
  │
  ├──> task-2 (Network Security)
  │      │
  │      └──> task-4 (Frontend Deployment)
  │
  └──> task-3 (Backend Deployment)
         │
         └──> task-4 (Frontend Deployment)
```

### 4. Complexity Assessment

Each subtask is assigned a complexity level:

**Complexity Levels**:
- **simple**: Single straightforward action (create resource, run command)
- **medium**: Multiple steps or configuration required
- **complex**: Multi-step workflow with decision points

**Impact on Model Selection**:
- Simple tasks → GPT-4o-mini (fast, cheap)
- Medium tasks → GPT-4o (balanced)
- Complex tasks → GPT-4o-large (deep reasoning)

### 5. Keyword Generation

The agent generates search keywords for each subtask:

**Keyword Strategy**:
- Include vendor-specific terms ("azure vm" not just "vm")
- Mix general and specific keywords
- Include related technologies
- 3-5 keywords per subtask

**Example**:
```json
{
    "keywords": [
        "azure virtual machine",
        "ubuntu vm creation",
        "vm sizing best practices"
    ]
}
```

These keywords are used by the Playbook Generation Agent to search documentation.

## Implementation

### Class Definition

```python
class GoalDecompositionAgent(TracedAgent):
    """
    Agent that breaks down high-level user goals into specific subtasks.

    Extends TracedAgent to inherit:
    - Azure OpenAI integration
    - Langfuse tracing
    - Prompt management
    """

    def __init__(self, enable_langfuse: bool = True):
        prompt_name = "goal-decomposition"
        model_config = get_model_router().get_model_for_task(TaskType.GOAL_DECOMPOSITION)

        super().__init__(
            prompt_name=prompt_name,
            enable_langfuse=enable_langfuse,
            output_type=GoalDecompositionOutput,
            model_deployment=model_config.deployment_name
        )
```

### Main Method

```python
async def decompose_goal(
    self,
    user_goal: str,
    span_name: Optional[str] = None,
    metadata: Optional[dict] = None,
    trace_id: Optional[str] = None,
) -> GoalDecompositionOutput:
    """
    Decompose a high-level user goal into specific subtasks.

    Args:
        user_goal: User's goal (e.g., "Create Azure VM with database")
        span_name: Optional Langfuse span name
        metadata: Optional metadata for logging
        trace_id: Optional Langfuse trace ID

    Returns:
        GoalDecompositionOutput with vendor, summary, and subtasks
    """
```

### Usage Example

```python
from logic.llm.agents import GoalDecompositionAgent

# Initialize agent
agent = GoalDecompositionAgent(enable_langfuse=True)

# Decompose goal
result = await agent.decompose_goal(
    user_goal="I want to create a server on Azure with PostgreSQL and Redis"
)

# Access output
print(f"Vendor: {result.vendor}")
print(f"Summary: {result.goal_summary}")
print(f"Subtasks: {len(result.subtasks)}")

for subtask in result.subtasks:
    print(f"- {subtask.title} (depends on: {subtask.dependencies})")
```

## Output Schema

The agent returns a `GoalDecompositionOutput` Pydantic model:

**Location**: `src/data/schemas/agents.py`

```python
class Subtask(BaseModel):
    """Single subtask in the decomposition."""
    id: str  # e.g., "task-1"
    title: str
    description: str
    keywords: List[str]
    complexity: str  # "simple", "medium", or "complex"
    dependencies: List[str]  # List of task IDs this depends on

class GoalDecompositionOutput(BaseModel):
    """Output from Goal Decomposition Agent."""
    vendor: str  # "azure", "aws", "gcp", "multi", or "any"
    goal_summary: str  # One-sentence summary
    subtasks: List[Subtask]  # 3-7 subtasks

    @validator('subtasks')
    def validate_subtask_count(cls, v):
        if len(v) < 3 or len(v) > 7:
            raise ValueError('Must have 3-7 subtasks')
        return v
```

## Model Configuration

The agent uses **GPT-4o-mini** for cost-effective goal parsing:

```python
# From model_router.py
TaskType.GOAL_DECOMPOSITION -> {
    "deployment_name": "gpt-4o-mini",
    "temperature": 0.3,  # Low temp for consistent parsing
    "max_tokens": 2000,
    "estimated_cost_per_1k_tokens": 0.00015
}
```

**Why GPT-4o-mini?**
- Fast response time (<2 seconds)
- Cost-effective ($0.15 per 1M tokens)
- Sufficient reasoning for structured parsing
- Consistent output quality

## Prompt Engineering

The agent uses a carefully crafted system prompt:

**Prompt Location**: `src/prompts/langfuse/goal-decomposition.md`

**Key Prompt Elements**:

1. **Role Definition**:
   ```
   You are an expert DevOps engineer specializing in cloud infrastructure...
   ```

2. **Task Description**:
   ```
   Break down the user's high-level goal into 3-7 specific, actionable subtasks...
   ```

3. **Output Format**:
   ```json
   {
       "vendor": "azure|aws|gcp|multi|any",
       "goal_summary": "One sentence summary",
       "subtasks": [...]
   }
   ```

4. **Constraints**:
   - 3-7 subtasks
   - Clear dependencies
   - Specific keywords
   - Complexity assessment

5. **Examples**:
   - Input/output pairs for common scenarios
   - Shows desired level of detail
   - Demonstrates dependency relationships

## Tracing and Logging

The agent provides comprehensive tracing via Langfuse:

### Trace Structure
```
Span: goal_decomposition_abc123
├─ Input: user_goal
├─ Metadata:
│  ├─ pre_detected_vendor: "azure"
│  └─ session_id: "xyz-789"
├─ Prompt:
│  ├─ Name: "goal-decomposition"
│  ├─ Version: 3
│  └─ Tokens: 450 input, 850 output
├─ Model: gpt-4o-mini
├─ Cost: $0.0002
└─ Output: GoalDecompositionOutput
```

### Logging Example
```
[INFO] Goal Decomposition Agent called
[INFO]   Input: Create an Azure server with frontend and backend
[INFO]   Pre-detected vendor: azure
[INFO]   Output: 4 subtasks identified
[INFO]     Vendor: azure
[INFO]     Summary: Deploy frontend and backend on Azure VM
[INFO]     Task 1: Create Azure Virtual Machine (complexity: simple)
[INFO]     Task 2: Configure Network Security (complexity: simple)
[INFO]     Task 3: Deploy Backend API (complexity: medium)
[INFO]     Task 4: Deploy Frontend App (complexity: medium)
```

## Performance Metrics

### Typical Performance
- **Latency**: 1-3 seconds
- **Token Usage**:
  - Input: 300-500 tokens (prompt + user goal)
  - Output: 500-1,500 tokens (depends on subtask count)
- **Cost**: ~$0.0002-0.0003 per request
- **Success Rate**: >99% (validated output schema)

### Error Handling

**Common Errors**:

1. **Invalid subtask count**:
   ```python
   # Agent must return 3-7 subtasks
   # Caught by Pydantic validation
   ```

2. **Circular dependencies**:
   ```python
   # task-1 depends on task-2, task-2 depends on task-1
   # Detected in synthesis phase
   ```

3. **Missing dependencies**:
   ```python
   # task-3 references non-existent task-999
   # Caught by validation
   ```

## Configuration

Configure via `settings.toml`:

```toml
[langfuse.prompts]
GOAL_DECOMPOSITION_PROMPT = "goal-decomposition"

[llm]
# Model routing configuration
DEFAULT_MODEL = "gpt-4o"
GOAL_DECOMPOSITION_MODEL = "gpt-4o-mini"
TEMPERATURE = 0.3
MAX_TOKENS = 2000
```

## Best Practices

### Prompt Engineering
1. **Provide clear examples** in the system prompt
2. **Specify output format** with JSON schema
3. **Set constraints** (3-7 subtasks, dependency format)
4. **Include edge cases** (multi-vendor, vague goals)

### Error Recovery
1. **Validate output immediately** using Pydantic
2. **Retry on validation failures** with clarifying prompt
3. **Log all failures** with full context
4. **Provide fallback** for unparseable goals

### Testing
1. **Test common scenarios**: Single VM, multi-tier app, microservices
2. **Test edge cases**: Vague goals, multi-vendor, missing info
3. **Test error handling**: Invalid output, API failures
4. **Measure performance**: Latency, token usage, cost

## Limitations

### Current Limitations
1. **No follow-up questions**: Agent can't ask user for clarification
2. **No context memory**: Each request is independent
3. **Fixed subtask range**: Always 3-7, can't adapt
4. **English only**: No multi-language support

### Future Enhancements
1. **Interactive mode**: Ask clarifying questions
2. **Context awareness**: Remember previous decompositions
3. **Dynamic sizing**: Adjust subtask count based on complexity
4. **Multi-language**: Support other languages

## Troubleshooting

### Issue: Agent returns too few/many subtasks
```python
# Check prompt constraints in Langfuse
# Adjust: "Return exactly 3-7 subtasks (aim for 4-5)"
```

### Issue: Dependencies are incorrect
```python
# Enhance prompt with dependency examples
# Add validation logic to detect circular dependencies
```

### Issue: Keywords not specific enough
```python
# Update prompt: "Include vendor-specific terms in keywords"
# Example: "azure virtual machine" not just "virtual machine"
```

### Issue: Vendor detection fails
```python
# Check detect_vendor() logic in search_tools.py
# Add more vendor-specific keywords to detection
```

## Related Documentation

- [Multi-Agent System](../multi-agent-system.md) - Overall workflow
- [Playbook Generation Agent](playbook-generation-agent.md) - Next agent in pipeline
- [Synthesis Agent](synthesis-agent.md) - Final agent in pipeline
- [Model Router](../multi-agent-system.md#model-routing) - Model selection logic
