"""Integration tests for PlaybookOrchestrator end-to-end workflow."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from applications.rag import PlaybookOrchestrator
from logic.llm.agents import SynthesisOutput


@pytest.mark.asyncio
class TestPlaybookOrchestratorIntegration:
    """
    Integration tests for PlaybookOrchestrator with real Azure OpenAI and Azure Search.

    These tests verify the entire multi-agent workflow:
    1. Goal decomposition
    2. Playbook generation (with search_documents tool)
    3. Synthesis into execution plan

    Requirements:
    - Azure OpenAI API key and endpoint configured
    - Langfuse prompts created:
      - goal-decomposition
      - playbook-generation
      - playbook-synthesis
    - Azure Search index with some indexed documentation
    """

    async def test_simple_azure_vm_playbook(self, db_session: AsyncSession):
        """
        Test generating a playbook for a simple Azure VM creation task.

        This is a simpler test case with fewer subtasks to ensure
        basic functionality works before trying complex scenarios.
        """
        # Initialize orchestrator
        orchestrator = PlaybookOrchestrator(session=db_session, enable_langfuse=True)

        # Simple goal: just create an Azure VM
        user_goal = "How do I create a virtual machine in Azure?"

        # Generate playbook
        result = await orchestrator.generate_playbook(
            user_goal=user_goal, metadata={"test": "simple_azure_vm"}
        )

        # Verify result structure
        assert result is not None
        assert "execution_plan" in result
        assert "goal_decomposition" in result
        assert "playbooks" in result
        assert "session_id" in result

        # Verify goal decomposition
        goal_decomp = result["goal_decomposition"]
        assert goal_decomp.vendor == "azure"
        assert len(goal_decomp.subtasks) >= 1
        assert len(goal_decomp.subtasks) <= 7

        # Verify playbooks generated
        playbooks = result["playbooks"]
        assert len(playbooks) == len(goal_decomp.subtasks)

        for playbook in playbooks:
            assert playbook.task_id is not None
            assert playbook.title is not None
            assert len(playbook.playbook.steps) > 0
            assert len(playbook.playbook.prerequisites) >= 0
            assert playbook.playbook.estimated_time is not None

        # Verify execution plan
        execution_plan: SynthesisOutput = result["execution_plan"]
        assert execution_plan.vendor == "azure"
        # Note: synthesis agent may rephrase the goal slightly
        assert "azure" in execution_plan.goal.lower()
        assert (
            "virtual machine" in execution_plan.goal.lower()
            or "vm" in execution_plan.goal.lower()
        )
        assert len(execution_plan.execution_plan.phases) >= 1
        assert len(execution_plan.dependencies_graph) == len(goal_decomp.subtasks)

        # Verify dependencies are valid
        for task_id, deps in execution_plan.dependencies_graph.items():
            assert task_id in [st.id for st in goal_decomp.subtasks]
            for dep in deps:
                assert dep in [st.id for st in goal_decomp.subtasks]

        # Log comprehensive summary for debugging
        print(f"\n{'=' * 80}")
        print("PLAYBOOK GENERATION COMPLETE")
        print(f"{'=' * 80}")
        print(f"\nOriginal Goal: {user_goal}")
        print(f"Synthesized Goal: {execution_plan.goal}")
        print(f"Vendor: {goal_decomp.vendor}")
        print(f"Estimated Total Time: {execution_plan.estimated_total_time}")

        print(f"\n{'-' * 80}")
        print("OVERVIEW")
        print(f"{'-' * 80}")
        print(execution_plan.overview)

        print(f"\n{'-' * 80}")
        print("ARCHITECTURE")
        print(f"{'-' * 80}")
        print(execution_plan.architecture)

        print(f"\n{'-' * 80}")
        print(f"PREREQUISITES ({len(execution_plan.prerequisites)})")
        print(f"{'-' * 80}")
        for i, prereq in enumerate(execution_plan.prerequisites, 1):
            print(f"{i}. {prereq}")

        print(f"\n{'-' * 80}")
        print(f"SUBTASKS ({len(goal_decomp.subtasks)})")
        print(f"{'-' * 80}")
        for subtask in goal_decomp.subtasks:
            deps = (
                f" [depends on: {', '.join(subtask.dependencies)}]"
                if subtask.dependencies
                else ""
            )
            print(f"  {subtask.id}: {subtask.title}")
            print(f"     Complexity: {subtask.complexity}{deps}")
            print(f"     Keywords: {', '.join(subtask.keywords)}")

        print(f"\n{'-' * 80}")
        print(f"EXECUTION PLAN ({len(execution_plan.execution_plan.phases)} phases)")
        print(f"{'-' * 80}")
        for phase in execution_plan.execution_plan.phases:
            print(f"\nPhase {phase.phase}: {phase.name}")
            print(f"  Time: {phase.estimated_time}")
            print(f"  Description: {phase.description}")
            print("  Tasks:")
            for task in phase.tasks:
                parallel_info = (
                    f" (can run parallel with: {', '.join(task.parallel_with)})"
                    if task.parallel_with
                    else ""
                )
                print(f"    • {task.task_id}: {task.title}{parallel_info}")
                print(f"      Steps: {len(task.steps)}")

        print(f"\n{'-' * 80}")
        print("POST-DEPLOYMENT")
        print(f"{'-' * 80}")
        print(f"Validation: {execution_plan.post_deployment.validation}")
        print(f"\nNext Steps ({len(execution_plan.post_deployment.next_steps)}):")
        for step in execution_plan.post_deployment.next_steps:
            print(f"  • {step}")
        print(
            f"\nSecurity Recommendations ({len(execution_plan.post_deployment.security_recommendations)}):"
        )
        for rec in execution_plan.post_deployment.security_recommendations:
            print(f"  • {rec}")

        print(f"\n{'-' * 80}")
        print(f"SOURCES ({len(execution_plan.all_sources)})")
        print(f"{'-' * 80}")
        for source in execution_plan.all_sources[:5]:  # Show first 5
            print(f"  • {source['title']} (source: {source['source']})")
        if len(execution_plan.all_sources) > 5:
            print(f"  ... and {len(execution_plan.all_sources) - 5} more")

        print(f"\n{'=' * 80}\n")

    async def test_complex_azure_server_playbook(self, db_session: AsyncSession):
        """
        Test generating a playbook for a complex multi-tier Azure deployment.

        This is the full test case from the requirements:
        "I want to create a new server on Azure with a frontend and backend"
        """
        # Initialize orchestrator
        orchestrator = PlaybookOrchestrator(session=db_session, enable_langfuse=True)

        # Complex goal: multi-tier application
        user_goal = "I want to create a new server on Azure with a frontend and backend what do I need to do"

        # Generate playbook
        result = await orchestrator.generate_playbook(
            user_goal=user_goal, metadata={"test": "complex_azure_server"}
        )

        # Verify result structure
        assert result is not None
        goal_decomp = result["goal_decomposition"]
        playbooks = result["playbooks"]
        execution_plan: SynthesisOutput = result["execution_plan"]

        # Verify vendor detection
        assert goal_decomp.vendor == "azure"

        # Verify subtasks cover key areas
        subtask_titles = [st.title.lower() for st in goal_decomp.subtasks]

        # Should have tasks related to VM/compute
        assert any(
            "vm" in title or "virtual machine" in title or "compute" in title
            for title in subtask_titles
        )

        # Should have networking-related tasks
        assert any("network" in title or "vnet" in title for title in subtask_titles)

        # Verify playbooks have detailed steps
        for playbook in playbooks:
            assert len(playbook.playbook.steps) >= 2, (
                f"Playbook {playbook.task_id} has too few steps"
            )

            # Check that steps have commands or code snippets
            has_commands = any(step.commands for step in playbook.playbook.steps)
            has_code = any(step.code_snippets for step in playbook.playbook.steps)
            assert has_commands or has_code, (
                f"Playbook {playbook.task_id} has no commands or code"
            )

        # Verify execution plan is comprehensive
        assert len(execution_plan.execution_plan.phases) >= 2, (
            "Should have multiple phases"
        )
        assert len(execution_plan.prerequisites) > 0, "Should have prerequisites"
        assert execution_plan.post_deployment is not None
        assert len(execution_plan.post_deployment.security_recommendations) > 0

        # Log full plan for debugging
        print("\n=== Complex Playbook Generation Summary ===")
        print(f"Goal: {user_goal}")
        print(f"Vendor: {goal_decomp.vendor}")
        print(f"Estimated Total Time: {execution_plan.estimated_total_time}")
        print("\nArchitecture:")
        print(f"  {execution_plan.architecture}")
        print(f"\nSubtasks ({len(goal_decomp.subtasks)}):")
        for subtask in goal_decomp.subtasks:
            deps = (
                f" [depends on: {', '.join(subtask.dependencies)}]"
                if subtask.dependencies
                else ""
            )
            print(
                f"  - {subtask.id}: {subtask.title} (complexity: {subtask.complexity}){deps}"
            )
        print(f"\nExecution Plan ({len(execution_plan.execution_plan.phases)} phases):")
        for phase in execution_plan.execution_plan.phases:
            print(f"\n  Phase {phase.phase}: {phase.name}")
            print(f"  Time: {phase.estimated_time}")
            print(f"  Description: {phase.description}")
            for task in phase.tasks:
                parallel = (
                    f" (parallel with: {', '.join(task.parallel_with)})"
                    if task.parallel_with
                    else ""
                )
                print(f"    - {task.task_id}: {task.title}{parallel}")

    async def test_markdown_output(self, db_session: AsyncSession):
        """
        Test that markdown output generation works correctly.
        """
        orchestrator = PlaybookOrchestrator(session=db_session, enable_langfuse=True)

        user_goal = "How do I create a virtual network in Azure?"

        # Generate markdown output
        markdown = await orchestrator.generate_playbook_markdown(
            user_goal=user_goal, metadata={"test": "markdown_output"}
        )

        # Verify markdown structure
        assert markdown is not None
        assert isinstance(markdown, str)
        assert len(markdown) > 100, "Markdown output is too short"

        # Check for expected markdown elements
        assert "# " in markdown, "Should have headers"
        assert "## " in markdown, "Should have subheaders"
        assert "**" in markdown, "Should have bold text"

        # Check for key sections
        assert "Prerequisites" in markdown or "prerequisites" in markdown
        assert "Phase" in markdown or "phase" in markdown

        # Log markdown for inspection
        print("\n=== Markdown Output (first 1000 chars) ===")
        print(markdown)

    async def test_vendor_detection(self, db_session: AsyncSession):
        """
        Test that vendor is correctly detected from different query formats.
        """
        orchestrator = PlaybookOrchestrator(session=db_session, enable_langfuse=True)

        test_cases = [
            ("How do I create a VNet in Azure?", "azure"),
            ("I want to deploy a Lambda function on AWS", "aws"),
            ("Set up a GCP Cloud Function", "gcp"),
        ]

        for user_goal, expected_vendor in test_cases:
            result = await orchestrator.generate_playbook(
                user_goal=user_goal,
                metadata={"test": f"vendor_detection_{expected_vendor}"},
            )

            detected_vendor = result["goal_decomposition"].vendor
            assert detected_vendor == expected_vendor, (
                f"Expected vendor '{expected_vendor}' but got '{detected_vendor}' "
                f"for goal: '{user_goal}'"
            )

            print(f"\n✓ Vendor detection: '{user_goal}' → {detected_vendor}")
