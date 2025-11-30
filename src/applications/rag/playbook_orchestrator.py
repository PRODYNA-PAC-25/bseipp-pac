"""Playbook Orchestrator - Coordinates multi-agent playbook generation workflow."""

from typing import Optional, Dict, Any
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from logic.llm.agents import (
    GoalDecompositionAgent,
    PlaybookGenerationAgent,
    SynthesisAgent,
)
from logic.llm.tools import search_documents
from utils.logging import Logger

logger = Logger.get_logger(suffix="playbook-orchestrator")


class PlaybookOrchestrator:
    """
    Orchestrates the multi-agent playbook generation workflow.

    This is the main entry point for generating comprehensive playbooks
    from high-level user goals. It coordinates three agents:

    1. GoalDecompositionAgent: Breaks user goal into subtasks
    2. PlaybookGenerationAgent: Generates detailed playbook for each subtask
    3. SynthesisAgent: Combines playbooks into comprehensive execution plan

    The orchestrator:
    - Initializes all agents with proper configuration
    - Registers tools (search_documents) with agents that need them
    - Manages the multi-step workflow
    - Handles errors gracefully
    - Logs all operations for debugging
    """

    def __init__(self, session: AsyncSession, enable_langfuse: bool = True):
        """
        Initialize Playbook Orchestrator.

        Args:
            session: Database session for agent dependencies
            enable_langfuse: Whether to enable Langfuse tracing
        """
        self.session = session
        self.enable_langfuse = enable_langfuse

        # Initialize agents
        self.goal_decomposition_agent = GoalDecompositionAgent(
            enable_langfuse=enable_langfuse
        )

        self.playbook_generation_agent = PlaybookGenerationAgent(
            enable_langfuse=enable_langfuse
        )

        self.synthesis_agent = SynthesisAgent(enable_langfuse=enable_langfuse)

        # Register search_documents tool with playbook generation agent
        # This allows the agent to search documentation when creating playbooks
        self.playbook_generation_agent.tool(search_documents)

        logger.info("PlaybookOrchestrator initialized with all agents")

    async def generate_playbook(
        self,
        user_goal: str,
        session_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        trace_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Generate a comprehensive playbook from a high-level user goal.

        This method orchestrates the entire workflow:
        1. Decompose goal into subtasks
        2. Generate playbook for each subtask (using search_documents tool)
        3. Synthesize all playbooks into final execution plan

        Args:
            user_goal: User's high-level goal (e.g., "Create Azure server with frontend and backend")
            session_id: Optional session ID for tracking
            metadata: Optional metadata for logging
            trace_id: Optional trace ID for Langfuse (bundles all agent calls in one trace)

        Returns:
            Dict containing:
            - execution_plan: SynthesisOutput (comprehensive execution plan)
            - goal_decomposition: Original subtasks
            - playbooks: Individual playbooks for each subtask
            - session_id: Session identifier
            - trace_id: Langfuse trace identifier
            - metadata: Additional metadata

        Example:
            ```python
            orchestrator = PlaybookOrchestrator(session)
            result = await orchestrator.generate_playbook(
                "I want to create a new server on Azure with a frontend and backend"
            )
            print(result['execution_plan'].execution_plan.phases[0].name)
            ```
        """
        session_id = session_id or str(uuid4())
        trace_id = trace_id or str(uuid4())  # Single trace for entire workflow

        try:
            logger.info("=" * 80)
            logger.info("PLAYBOOK GENERATION STARTED")
            logger.info("=" * 80)
            logger.info(f"Goal: {user_goal}")
            logger.info(f"Session ID: {session_id}")
            logger.info("")

            # Step 1: Goal Decomposition
            logger.info("─" * 80)
            logger.info("STEP 1: GOAL DECOMPOSITION")
            logger.info("─" * 80)

            goal_decomposition = await self.goal_decomposition_agent.decompose_goal(
                user_goal=user_goal,
                span_name=f"goal_decomp_{session_id[:8]}",
                metadata={
                    "session_id": session_id,
                    "trace_id": trace_id,
                    **(metadata or {}),
                },
                trace_id=trace_id,
            )

            logger.info(
                f"✓ Decomposed into {len(goal_decomposition.subtasks)} subtasks"
            )
            logger.debug(f"  Vendor: {goal_decomposition.vendor}")
            for i, subtask in enumerate(goal_decomposition.subtasks, 1):
                deps_str = (
                    f" (depends on: {', '.join(subtask.dependencies)})"
                    if subtask.dependencies
                    else ""
                )
                logger.debug(f"    {i}. {subtask.title}{deps_str}")
            logger.info("")

            # Step 2: Playbook Generation (for each subtask)
            logger.info("─" * 80)
            logger.info(
                f"STEP 2: PLAYBOOK GENERATION ({len(goal_decomposition.subtasks)} subtasks)"
            )
            logger.info("─" * 80)
            playbooks = []

            for i, subtask in enumerate(goal_decomposition.subtasks, 1):
                logger.info(
                    f"Generating playbook {i}/{len(goal_decomposition.subtasks)}: {subtask.title}"
                )

                playbook = await self.playbook_generation_agent.generate_playbook(
                    task_id=subtask.id,
                    task_title=subtask.title,
                    task_description=subtask.description,
                    keywords=subtask.keywords,
                    vendor=goal_decomposition.vendor,
                    span_name=f"playbook_{subtask.id}_{session_id[:8]}",
                    metadata={
                        "session_id": session_id,
                        "trace_id": trace_id,
                        "subtask_index": i,
                        "total_subtasks": len(goal_decomposition.subtasks),
                        **(metadata or {}),
                    },
                    trace_id=trace_id,
                )

                playbooks.append(playbook)
                logger.info(
                    f"  ✓ Generated ({len(playbook.playbook.steps)} steps, {playbook.playbook.estimated_time})"
                )
                logger.debug(f"    - Sources: {len(playbook.playbook.sources)}")
                logger.info("")

            # Build dependency graph
            dependencies_graph = {
                subtask.id: subtask.dependencies
                for subtask in goal_decomposition.subtasks
            }

            # Step 3: Synthesis
            logger.info("─" * 80)
            logger.info("STEP 3: SYNTHESIS")
            logger.info("─" * 80)

            execution_plan = await self.synthesis_agent.synthesize_playbooks(
                original_goal=user_goal,
                vendor=goal_decomposition.vendor,
                playbooks=playbooks,
                subtask_dependencies=dependencies_graph,
                span_name=f"synthesis_{session_id[:8]}",
                metadata={
                    "session_id": session_id,
                    "trace_id": trace_id,
                    "num_playbooks": len(playbooks),
                    **(metadata or {}),
                },
                trace_id=trace_id,
            )

            logger.info(
                f"✓ Synthesized into {len(execution_plan.execution_plan.phases)} phases"
            )
            logger.info("")
            logger.info("=" * 80)
            logger.info("COMPLETE EXECUTION PLAN")
            logger.info("=" * 80)

            # Pretty-print the entire execution plan with all details
            import json

            execution_plan_dict = execution_plan.model_dump()

            # Log complete JSON for full inspection (INFO level for easy copy)
            logger.info("\n" + "─" * 80)
            logger.info("COMPLETE EXECUTION PLAN (JSON):")
            logger.info("─" * 80)
            logger.info(json.dumps(execution_plan_dict, indent=2))
            logger.info("─" * 80)

            # Log high-level summary (INFO level)
            logger.info(f"\n📋 Goal: {execution_plan_dict.get('goal', 'N/A')}")
            logger.info(
                f"🏢 Vendor: {execution_plan_dict.get('vendor', 'N/A').upper()}"
            )
            logger.info(
                f"⏱️  Total Time: {execution_plan_dict.get('estimated_total_time', 'N/A')}"
            )
            logger.info(
                f"📦 Prerequisites: {len(execution_plan_dict.get('prerequisites', []))}"
            )
            logger.info(
                f"🔄 Phases: {len(execution_plan_dict.get('execution_plan', {}).get('phases', []))}"
            )

            # Log structured breakdown (DEBUG level for detailed inspection)
            logger.debug("\n📋 DETAILED BREAKDOWN:")
            logger.debug("─" * 80)

            # Prerequisites
            if execution_plan_dict.get("prerequisites"):
                logger.debug("\n📦 Prerequisites:")
                for i, prereq in enumerate(execution_plan_dict["prerequisites"], 1):
                    logger.debug(f"  {i}. {prereq}")

            # Phases and Tasks
            if execution_plan_dict.get("execution_plan", {}).get("phases"):
                logger.debug("\n🔄 Execution Phases:")
                for phase in execution_plan_dict["execution_plan"]["phases"]:
                    logger.debug(f"\n  Phase {phase['phase']}: {phase['name']}")
                    logger.debug(f"  ⏱️  {phase.get('estimated_time', 'N/A')}")
                    logger.debug(f"  📝 {phase.get('description', 'N/A')}")

                    if phase.get("tasks"):
                        logger.debug(f"  \n  Tasks ({len(phase['tasks'])}):")
                        for task in phase["tasks"]:
                            logger.debug(
                                f"\n    🎯 {task.get('task_id', 'N/A')}: {task.get('title', 'N/A')}"
                            )
                            if task.get("why_first"):
                                logger.debug(f"       Why: {task['why_first']}")

                            # Log ALL steps with full details
                            if task.get("steps"):
                                logger.debug(f"       Steps ({len(task['steps'])}):")
                                for step in task["steps"]:
                                    if isinstance(step, dict):
                                        logger.debug(
                                            f"\n         Step {step.get('step', '?')}: {step.get('title', 'N/A')}"
                                        )
                                        if step.get("description"):
                                            logger.debug(
                                                f"         📝 {step['description']}"
                                            )

                                        # Commands
                                        if step.get("commands"):
                                            logger.debug("         💻 Commands:")
                                            for cmd in step["commands"]:
                                                logger.debug(f"            $ {cmd}")

                                        # Code snippets
                                        if step.get("code_snippets"):
                                            for snippet in step["code_snippets"]:
                                                lang = snippet.get("language", "bash")
                                                code = snippet.get("code", "")
                                                logger.debug(
                                                    f"         📄 {lang.upper()} Code:"
                                                )
                                                for line in code.split("\n"):
                                                    logger.debug(f"            {line}")

                                        # Verification
                                        if step.get("verification"):
                                            logger.debug(
                                                f"         ✅ Verify: {step['verification']}"
                                            )

                                        # Troubleshooting
                                        if step.get("troubleshooting"):
                                            logger.debug("         🔧 Troubleshooting:")
                                            for issue in step["troubleshooting"]:
                                                logger.debug(f"            - {issue}")
                                    else:
                                        logger.debug(f"         - {step}")

            # Dependencies
            if execution_plan_dict.get("dependencies_graph"):
                logger.debug("\n🔗 Task Dependencies:")
                for task_id, deps in execution_plan_dict["dependencies_graph"].items():
                    if deps:
                        logger.debug(f"  {task_id} depends on: {', '.join(deps)}")

            # Sources
            if execution_plan_dict.get("all_sources"):
                logger.debug(
                    f"\n📚 Documentation Sources ({len(execution_plan_dict['all_sources'])}):"
                )
                for source in execution_plan_dict["all_sources"][:10]:  # Show first 10
                    logger.debug(
                        f"  - {source.get('title', 'Unknown')} ({source.get('source', 'Unknown')})"
                    )
                if len(execution_plan_dict["all_sources"]) > 10:
                    logger.debug(
                        f"  ... and {len(execution_plan_dict['all_sources']) - 10} more sources"
                    )

            logger.info("\n" + "=" * 80)
            logger.info("PLAYBOOK GENERATION COMPLETED SUCCESSFULLY")
            logger.info("=" * 80)
            logger.info("")

            # Return comprehensive result
            return {
                "execution_plan": execution_plan,
                "goal_decomposition": goal_decomposition,
                "playbooks": playbooks,
                "session_id": session_id,
                "trace_id": trace_id,
                "metadata": {
                    "original_goal": user_goal,
                    "vendor": goal_decomposition.vendor,
                    "num_subtasks": len(goal_decomposition.subtasks),
                    "num_playbooks": len(playbooks),
                    "num_phases": len(execution_plan.execution_plan.phases),
                    **(metadata or {}),
                },
            }

        except Exception as e:
            logger.error(
                f"Playbook generation failed for session {session_id}: {e}",
                exc_info=True,
            )
            raise

    async def generate_playbook_markdown(
        self,
        user_goal: str,
        session_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        trace_id: Optional[str] = None,
    ) -> str:
        """
        Generate playbook and return as markdown string.

        Convenience method that calls generate_playbook() and formats
        the execution plan as human-readable markdown.

        Args:
            user_goal: User's high-level goal
            session_id: Optional session ID for tracking
            metadata: Optional metadata for logging
            trace_id: Optional trace ID for Langfuse

        Returns:
            str: Markdown-formatted execution plan

        Example:
            ```python
            orchestrator = PlaybookOrchestrator(session)
            markdown = await orchestrator.generate_playbook_markdown(
                "Create Azure server with frontend and backend"
            )
            print(markdown)
            ```
        """
        result = await self.generate_playbook(
            user_goal=user_goal,
            session_id=session_id,
            metadata=metadata,
            trace_id=trace_id,
        )

        # Format execution plan as markdown
        from logic.llm.tools.formatting import format_execution_plan

        markdown = format_execution_plan(result["execution_plan"].model_dump())

        return markdown
