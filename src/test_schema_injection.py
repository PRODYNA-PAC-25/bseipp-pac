#!/usr/bin/env python3
"""
Quick test script to verify dynamic schema injection is working correctly.
"""

import json
from logic.llm.traced_agent import TracedAgent
from logic.llm.agents.goal_decomposition_agent import GoalDecompositionOutput
from logic.llm.agents.playbook_generation_agent import PlaybookGenerationOutput
from logic.llm.agents.synthesis_agent import SynthesisOutput


def test_schema_generation():
    """Test that schema generation works for all output types."""

    print("=" * 80)
    print("TESTING DYNAMIC SCHEMA INJECTION")
    print("=" * 80)

    # Test 1: GoalDecompositionOutput
    print("\n1. Testing GoalDecompositionOutput schema generation...")
    print("-" * 80)
    schema_docs = TracedAgent._generate_schema_docs_static(GoalDecompositionOutput)

    if not schema_docs:
        print("❌ FAILED: No schema generated!")
        return False

    try:
        schema = json.loads(schema_docs)
        print("✓ Valid JSON schema generated")
        print(f"✓ Schema type: {schema.get('type')}")
        print(f"✓ Required fields: {schema.get('required', [])}")
        print(f"✓ Properties count: {len(schema.get('properties', {}))}")

        # Check key fields
        if "vendor" in schema.get("properties", {}):
            print("✓ Contains 'vendor' field")
        if "subtasks" in schema.get("properties", {}):
            print("✓ Contains 'subtasks' field")

        print(f"\nFirst 500 chars of schema:\n{schema_docs[:500]}...")
    except json.JSONDecodeError as e:
        print(f"❌ FAILED: Invalid JSON - {e}")
        return False

    # Test 2: PlaybookGenerationOutput
    print("\n\n2. Testing PlaybookGenerationOutput schema generation...")
    print("-" * 80)
    schema_docs = TracedAgent._generate_schema_docs_static(PlaybookGenerationOutput)

    if not schema_docs:
        print("❌ FAILED: No schema generated!")
        return False

    try:
        schema = json.loads(schema_docs)
        print("✓ Valid JSON schema generated")
        print(f"✓ Schema type: {schema.get('type')}")
        print(f"✓ Required fields: {schema.get('required', [])}")
        print(f"✓ Properties count: {len(schema.get('properties', {}))}")

        # Check key fields
        if "playbook" in schema.get("properties", {}):
            print("✓ Contains 'playbook' field")
        if "task_id" in schema.get("properties", {}):
            print("✓ Contains 'task_id' field")

        # Check for nested definitions
        if "$defs" in schema or "definitions" in schema:
            defs = schema.get("$defs", schema.get("definitions", {}))
            print(f"✓ Contains nested definitions: {list(defs.keys())[:5]}")

    except json.JSONDecodeError as e:
        print(f"❌ FAILED: Invalid JSON - {e}")
        return False

    # Test 3: SynthesisOutput
    print("\n\n3. Testing SynthesisOutput schema generation...")
    print("-" * 80)
    schema_docs = TracedAgent._generate_schema_docs_static(SynthesisOutput)

    if not schema_docs:
        print("❌ FAILED: No schema generated!")
        return False

    try:
        schema = json.loads(schema_docs)
        print("✓ Valid JSON schema generated")
        print(f"✓ Schema type: {schema.get('type')}")
        print(f"✓ Required fields: {schema.get('required', [])}")
        print(f"✓ Properties count: {len(schema.get('properties', {}))}")

        # Check key fields that were causing validation errors
        if "dependencies_graph" in schema.get("properties", {}):
            print("✓ Contains 'dependencies_graph' field (was missing before!)")
        if "post_deployment" in schema.get("properties", {}):
            print("✓ Contains 'post_deployment' field (was missing before!)")
        if "execution_plan" in schema.get("properties", {}):
            print("✓ Contains 'execution_plan' field")

        # Check for nested definitions
        if "$defs" in schema or "definitions" in schema:
            defs = schema.get("$defs", schema.get("definitions", {}))
            print(f"✓ Contains nested definitions: {list(defs.keys())}")

    except json.JSONDecodeError as e:
        print(f"❌ FAILED: Invalid JSON - {e}")
        return False

    # Test 4: Check that it returns empty string for non-pydantic types
    print("\n\n4. Testing non-Pydantic types (should return empty)...")
    print("-" * 80)

    empty_result = TracedAgent._generate_schema_docs_static(str)
    if empty_result == "":
        print("✓ Correctly returns empty string for str type")
    else:
        print("❌ FAILED: Should return empty string for str type")
        return False

    empty_result = TracedAgent._generate_schema_docs_static(None)
    if empty_result == "":
        print("✓ Correctly returns empty string for None type")
    else:
        print("❌ FAILED: Should return empty string for None type")
        return False

    print("\n" + "=" * 80)
    print("✓ ALL TESTS PASSED!")
    print("=" * 80)
    print("\nThe schema injection system is working correctly.")
    print("Schemas are being generated dynamically from Pydantic models.")
    print(
        "These will be injected into Langfuse prompts via {{output_schema}} placeholder."
    )

    return True


if __name__ == "__main__":
    success = test_schema_generation()
    exit(0 if success else 1)
