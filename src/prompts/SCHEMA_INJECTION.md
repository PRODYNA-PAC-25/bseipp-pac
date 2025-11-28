# Schema Injection via Template Variables

## Overview

The RAG agents now automatically inject the output schema into Langfuse prompts using template variables. This means you don't need to hardcode schemas in the prompts - they're dynamically generated from the Pydantic models.

## How It Works

1. **TracedAgent** automatically generates schema documentation from the `output_type` Pydantic model
2. The schema is passed as a template variable `{{output_schema}}` to Langfuse
3. Langfuse prompts can reference this variable to get the current schema

## Usage in Langfuse Prompts

In your Langfuse prompt, simply add:

```
{{output_schema}}
```

This will be replaced with:

```
REQUIRED OUTPUT FIELDS:
- field1 (string): Description of field1
- field2 (object): Description of field2
- field3 (array): Description of field3

JSON Schema:
```json
{
  "type": "object",
  "properties": {
    "field1": {"type": "string", "description": "..."},
    "field2": {"type": "object", ...},
    ...
  },
  "required": ["field1", "field2", "field3"]
}
```
```

## Benefits

✅ **Single Source of Truth**: Schema is defined once in Pydantic models
✅ **Automatic Updates**: Change the model, schema updates everywhere
✅ **No Duplication**: No need to manually sync schemas between code and prompts
✅ **Type Safety**: Pydantic validation ensures correctness
✅ **Less Error-Prone**: No risk of schema drift between code and prompts

## Example

### Before (Hardcoded):
```markdown
Your output must have these fields:
- goal (string)
- vendor (string)
- overview (string)
- dependencies_graph (object)
- post_deployment (object)
```

### After (Dynamic):
```markdown
Follow this output schema:

{{output_schema}}
```

## Current Agents Using This

- `GoalDecompositionAgent` → `GoalDecompositionOutput`
- `PlaybookGenerationAgent` → `PlaybookGenerationOutput`
- `SynthesisAgent` → `SynthesisOutput`

## Updating Langfuse Prompts

To use this feature, update your Langfuse prompts to include `{{output_schema}}` where you want the schema documentation to appear. Remove any hardcoded schema specifications.

### Recommended Placement

Put `{{output_schema}}` near the end of your prompt, after all task-specific instructions:

```markdown
# Your Agent Prompt

[Task-specific instructions...]

[Examples and guidelines...]

## Output Requirements

{{output_schema}}

Make sure to include ALL required fields listed above.
```

## Schema Format

The generated schema includes:

1. **Required Fields List**: Simple bullet list of field names, types, and descriptions
2. **Full JSON Schema**: Complete JSON Schema for reference

This provides both human-readable and machine-parseable formats.
