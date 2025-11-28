# Langfuse Prompts

This directory contains the system prompts used by the RAG multi-agent playbook generation system. These prompts are stored in Langfuse for prompt management and versioning.

## Overview

The playbook generation system uses three agents, each with its own specialized prompt:

1. **Goal Decomposition Agent** - Breaks user goals into subtasks
2. **Playbook Generation Agent** - Creates detailed playbooks for each subtask
3. **Synthesis Agent** - Combines playbooks into unified execution plan

## Prompt Files

### [`langfuse/goal-decomposition.md`](langfuse/goal-decomposition.md)
- **Langfuse Name**: `goal-decomposition`
- **Purpose**: Analyzes high-level user goals and breaks them into 3-7 specific, actionable subtasks
- **Key Responsibilities**:
  - Detect cloud vendor (Azure, AWS, GCP)
  - Create specific, actionable subtasks
  - Identify dependencies between tasks
  - Generate keywords for documentation search
  - Assign complexity levels

### [`langfuse/playbook-generation.md`](langfuse/playbook-generation.md)
- **Langfuse Name**: `playbook-generation`
- **Purpose**: Generates detailed, production-ready playbooks for individual subtasks
- **Key Responsibilities**:
  - Search documentation (2 searches max)
  - Create comprehensive step-by-step instructions
  - Provide complete commands with inline comments
  - Include multiple methods (CLI, Portal, SDK, IaC)
  - Add detailed verification and troubleshooting (2-3 issues per step)

### [`langfuse/playbook-synthesis.md`](langfuse/playbook-synthesis.md)
- **Langfuse Name**: `playbook-synthesis`
- **Purpose**: Combines multiple playbooks into a comprehensive execution plan
- **Key Responsibilities**:
  - Group tasks into logical phases
  - Order tasks respecting dependencies
  - Identify parallelization opportunities
  - **PRESERVE ALL DETAIL** from original playbooks (commands, verification, troubleshooting)
  - Create unified prerequisites and post-deployment steps

## Using These Prompts

### In Langfuse UI

1. Navigate to your Langfuse project
2. Go to the "Prompts" section
3. Create or update prompts with these names:
   - `goal-decomposition`
   - `playbook-generation`
   - `playbook-synthesis`
4. Copy the content from the corresponding `.md` files
5. Publish the prompts

### In Code

The agents automatically fetch prompts from Langfuse based on the configured names in [`settings.toml`](../settings.toml):

```toml
[langfuse.prompts]
GOAL_DECOMPOSITION_PROMPT = "goal-decomposition"
PLAYBOOK_GENERATION_PROMPT = "playbook-generation"
PLAYBOOK_SYNTHESIS_PROMPT = "playbook-synthesis"
```

## Prompt Versioning

- Each prompt file includes a version number and last updated date
- When making changes:
  1. Update the version number (use semantic versioning)
  2. Update the "Last Updated" date
  3. Update the prompt in Langfuse
  4. Test with the integration tests
  5. Commit the changes to the repo

## Testing Changes

After updating prompts, run the integration tests to verify they work correctly:

```bash
# Run all RAG tests with verbose logging
ENV_FOR_DYNACONF=testing poetry run pytest tests/integration/applications/rag/ -v -s --log-cli-level=INFO

# Run specific test
ENV_FOR_DYNACONF=testing poetry run pytest tests/integration/applications/rag/test_playbook_orchestrator.py::test_generate_playbook -v -s --log-cli-level=INFO
```

## Prompt Design Philosophy

### Verbosity by Design
The prompts are intentionally verbose and detailed to generate production-ready playbooks:
- Complete commands with all parameters
- Inline comments explaining every parameter
- Multiple implementation methods (CLI, Portal, SDK, IaC)
- Detailed verification steps with expected output
- Comprehensive troubleshooting (2-3 issues per step with root cause, solution, prevention)

### Structured Output
All prompts use structured JSON output with Pydantic models for:
- Type safety and validation
- Consistent formatting
- Easy parsing and processing
- Clear contracts between agents

### Detail Preservation
The synthesis prompt emphasizes preserving ALL detail from the original playbooks:
- Full step objects (not simplified strings)
- All commands with inline comments
- All code snippets
- All verification steps
- All troubleshooting information

## Iteration Guidelines

When iterating on prompts:

1. **Test Incrementally**: Make small changes and test each one
2. **Use Real Examples**: Test with realistic user goals
3. **Check All Paths**: Test different vendors (Azure, AWS, GCP)
4. **Verify Detail**: Ensure synthesis doesn't lose information
5. **Monitor Token Usage**: Balance detail with cost
6. **Compare Results**: Keep examples of good outputs for regression testing

## Example Workflow

1. User submits goal: "Create Azure server with frontend and backend"
2. **Goal Decomposition Agent** breaks it into 4 subtasks with dependencies
3. **Playbook Generation Agent** creates detailed playbook for each (uses search tool)
4. **Synthesis Agent** combines into 5-phase execution plan preserving all detail
5. Output includes: architecture overview, prerequisites, phased tasks with full steps, validation, security recommendations

## Prompt Maintenance

### Regular Reviews
- Review prompts quarterly for:
  - Accuracy with latest cloud provider updates
  - Quality of generated playbooks
  - Token usage and cost efficiency
  - User feedback and common issues

### Metrics to Track
- Average playbook quality (user ratings)
- Token usage per agent call
- Time to generate complete playbook
- Error rate in generated commands
- User edit frequency (how often users modify outputs)

### Improvement Process
1. Collect feedback from users and logs
2. Identify common issues or gaps
3. Update prompt in this repo
4. Test changes thoroughly
5. Update version in Langfuse
6. Monitor impact on metrics

## Related Documentation

- [Playbook Orchestrator](../applications/rag/playbook_orchestrator.py) - Main workflow coordinator
- [Agent Implementations](../logic/llm/agents/) - Agent code
- [Integration Tests](../tests/integration/applications/rag/) - Test suite
- [Architecture Docs](../../docs/architecture/) - System architecture

## Support

For issues or questions:
- Check the [development docs](../../docs/development/)
- Review [integration tests](../tests/integration/applications/rag/) for usage examples
- See [troubleshooting guide](../../docs/guides/bulk-ingestion.md#troubleshooting)
