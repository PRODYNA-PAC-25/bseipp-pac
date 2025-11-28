# Prompt Deployment Guide

## Current State

### What We've Done

1. ✅ **Created comprehensive prompt files** in `/prompts/langfuse/`:
   - `goal-decomposition.md` (221 lines) - Breaks user goals into subtasks
   - `playbook-generation.md` (380 lines) - Generates detailed playbooks with verbosity requirements
   - `playbook-synthesis.md` (486 lines) - Combines playbooks with detail preservation
   - All prompts now use `{{output_schema}}` template variable for dynamic schema injection

2. ✅ **Implemented dynamic schema injection**:
   - [traced_agent.py](../logic/llm/traced_agent.py) - Added `_generate_schema_docs_static()` method
   - Automatically generates schema documentation from Pydantic models
   - Schema passed as `{{output_schema}}` template variable to Langfuse prompts
   - **Single source of truth**: Change the Pydantic model, schema updates everywhere

3. ✅ **Cleaned up agent code**:
   - Removed hardcoded schemas from [playbook_generation_agent.py](../logic/llm/agents/playbook_generation_agent.py)
   - Removed hardcoded schemas from [synthesis_agent.py](../logic/llm/agents/synthesis_agent.py)
   - Agents now only contain task-specific instructions
   - Schema automatically injected by TracedAgent base class

4. ✅ **Added comprehensive logging**:
   - Beautiful formatted INFO-level logs throughout RAG workflow
   - Visual separators (═, ─), status symbols (✓, →, 🔍)
   - Clear progress tracking

5. ✅ **Created update script**: `update_langfuse_prompts.py` to sync prompts to Langfuse

6. ✅ **Documentation**:
   - [SCHEMA_INJECTION.md](SCHEMA_INJECTION.md) - Explains dynamic schema injection system

### What Needs to Happen

The Langfuse prompts need to be updated to match the new detailed format. Currently, they're using an older version that causes test failures.

## Test Failure Analysis

### Current Error

```
pydantic_core._pydantic_core.ValidationError: 2 validation errors for SynthesisOutput
dependencies_graph
  Field required [type=missing, input_value={...}]
post_deployment
  Field required [type=missing, input_value={...}]
```

### Root Cause

The synthesis agent in Langfuse is using an old prompt that doesn't include the `dependencies_graph` and `post_deployment` fields in the output schema.

### Why It Matters

The old Langfuse prompts also:
- Simplify steps to strings (losing commands, verification, troubleshooting)
- Don't emphasize verbosity requirements
- Don't preserve detail during synthesis

## Deployment Options

### Option 1: Update Langfuse Prompts via UI (Recommended)

**Steps:**
1. Log into your Langfuse account at https://cloud.langfuse.com
2. Navigate to your project → Prompts section
3. For each prompt (`goal-decomposition`, `playbook-generation`, `playbook-synthesis`):
   - Click on the prompt name
   - Click "Create new version"
   - Copy the content from the corresponding `.md` file in `prompts/langfuse/`
   - Paste into the Langfuse editor
   - Save and set as active version

**Pros:**
- Visual interface, easy to see what you're doing
- Can test different versions side by side
- Immediate rollback if needed

**Cons:**
- Manual process
- Need to do this for 3 prompts

### Option 2: Use the Update Script

**Steps:**
1. Set environment variables:
   ```bash
   export LANGFUSE_PUBLIC_KEY='your-public-key'
   export LANGFUSE_SECRET_KEY='your-secret-key'
   ```

2. Run the update script:
   ```bash
   cd /Users/bseipp/Documents/bseipp-pac/src
   python prompts/update_langfuse_prompts.py
   ```

**Pros:**
- Automated, updates all 3 prompts at once
- Can be part of CI/CD pipeline
- Consistent with version control

**Cons:**
- Requires API keys to be set up
- Less visibility into what's changing

### Option 3: Keep Using Inline Modifications (Current State)

The code modifications in the agent files already add verbosity requirements inline. This means:
- Playbook generation will be detailed (commands, troubleshooting, etc.)
- Synthesis will try to preserve detail

**However**, the synthesis agent will still fail validation because the Langfuse prompt doesn't include `dependencies_graph` and `post_deployment` in the output.

**This option requires at minimum updating the synthesis prompt in Langfuse.**

## Recommended Path Forward

### Immediate Action (Required)

Update **at least** the `playbook-synthesis` prompt in Langfuse to fix the test failure:

1. Go to Langfuse → Prompts → `playbook-synthesis`
2. Copy content from `prompts/langfuse/playbook-synthesis.md`
3. Create new version and activate it

### Complete Deployment (Recommended)

Update all three prompts for maximum quality:

1. Update `goal-decomposition` prompt
2. Update `playbook-generation` prompt
3. Update `playbook-synthesis` prompt
4. Run tests to verify:
   ```bash
   ENV_FOR_DYNACONF=testing poetry run pytest tests/integration/applications/rag/ -v -s --log-cli-level=INFO
   ```

## Verification Steps

After updating prompts:

### 1. Run Integration Tests

```bash
cd /Users/bseipp/Documents/bseipp-pac/src
ENV_FOR_DYNACONF=testing poetry run pytest tests/integration/applications/rag/ -v -s --log-cli-level=INFO
```

**Expected Results:**
- ✅ All 4 tests pass
- ✅ Beautiful formatted logs showing workflow progress
- ✅ Playbooks contain detailed commands with inline comments
- ✅ Execution plan preserves all detail (not simplified to strings)

### 2. Manual Quality Check

Run a real playbook generation and inspect the output:

```python
from applications.rag.playbook_orchestrator import PlaybookOrchestrator
from utils.database import get_session

async def test_playbook():
    async with get_session() as session:
        orchestrator = PlaybookOrchestrator(session)
        result = await orchestrator.generate_playbook(
            "Create an Azure VM with a web server and database"
        )

        # Check first task's first step
        first_task = result['execution_plan'].execution_plan.phases[0].tasks[0]
        first_step = first_task.steps[0]

        # Verify detail preservation
        assert isinstance(first_step, dict), "Steps should be dicts, not strings"
        assert 'commands' in first_step, "Should have commands array"
        assert 'troubleshooting' in first_step, "Should have troubleshooting"
        assert len(first_step['troubleshooting']) >= 2, "Should have 2-3 troubleshooting items"

        print("✓ Playbook quality verified!")
```

### 3. Check Specific Quality Indicators

Look for these in the generated playbooks:

- ✅ Commands have inline comments: `--name <value>  # Explanation`
- ✅ Multiple methods provided: CLI + Portal/SDK/IaC
- ✅ 2-3 troubleshooting items per step
- ✅ Each troubleshooting has: error message, cause, solution, prevention
- ✅ Verification sections with exact commands
- ✅ Complete code snippets (not excerpts)

## Cost Considerations

### Token Usage Impact

The new verbose prompts will increase token usage:

**Before:**
- Prompt tokens: ~500-800 per agent call
- Output tokens: ~1000-2000 per playbook

**After (estimated):**
- Prompt tokens: ~1500-2500 per agent call (3x increase)
- Output tokens: ~3000-5000 per playbook (2-3x increase due to detail)

**Total Cost per Playbook Generation:**
- Before: ~$0.10-0.20 for full workflow
- After: ~$0.30-0.60 for full workflow

**Is it worth it?**
- ✅ Generates production-ready playbooks
- ✅ Complete commands users can copy-paste
- ✅ Comprehensive troubleshooting saves debugging time
- ✅ Multiple implementation methods (CLI, Portal, SDK)

The increased cost is offset by the value of having complete, executable playbooks that don't require follow-up questions or debugging.

## Rollback Plan

If you need to rollback after updating Langfuse prompts:

1. In Langfuse UI:
   - Go to Prompts → [prompt-name]
   - Click "Versions" tab
   - Find the previous version
   - Click "Set as active"

2. Or, keep the old prompt versions saved locally for reference:
   ```bash
   # Before updating, export current prompts
   mkdir -p prompts/backups/
   # (manually copy current Langfuse prompts to backup files)
   ```

## Maintenance

### When to Update Prompts

Update prompts when:
- Cloud provider docs change (new services, deprecated features)
- Quality issues reported (missing information, unclear instructions)
- Token usage needs optimization
- New output formats required

### Version Control

- Each `.md` file includes version number and last updated date
- Increment version when making changes:
  - Major (1.0 → 2.0): Breaking changes to output format
  - Minor (1.0 → 1.1): New features, enhanced instructions
  - Patch (1.0.0 → 1.0.1): Bug fixes, clarifications

### Testing After Changes

Always run integration tests after prompt updates:
```bash
ENV_FOR_DYNACONF=testing poetry run pytest tests/integration/applications/rag/ -v -s --log-cli-level=INFO
```

## Support

For issues:
- Check test output for specific errors
- Review Langfuse trace logs for agent behavior
- Compare generated playbooks against examples in prompt files
- See [README.md](README.md) for detailed prompt documentation

## Quick Reference

| File | Lines | Purpose | Status |
|------|-------|---------|--------|
| `goal-decomposition.md` | 213 | Break goals into subtasks | ✅ Ready |
| `playbook-generation.md` | 371 | Generate detailed playbooks | ✅ Ready |
| `playbook-synthesis.md` | 477 | Combine into execution plan | ✅ Ready |
| `update_langfuse_prompts.py` | 150 | Sync prompts to Langfuse | ✅ Ready |
| `README.md` | 171 | Documentation hub | ✅ Ready |

## Next Steps

1. **Immediate**: Update `playbook-synthesis` prompt in Langfuse (fixes test failure)
2. **Short-term**: Update all 3 prompts for full verbosity
3. **Validation**: Run integration tests and verify playbook quality
4. **Monitoring**: Track token usage and playbook quality metrics
5. **Iteration**: Gather user feedback and refine prompts as needed
