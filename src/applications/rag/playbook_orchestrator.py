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
            logger.info("Analyzing user goal and breaking into subtasks...")
            logger.info("")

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

            logger.info("✓ Goal decomposed successfully")
            logger.info(f"  Vendor: {goal_decomposition.vendor}")
            logger.info(f"  Subtasks: {len(goal_decomposition.subtasks)}")
            for i, subtask in enumerate(goal_decomposition.subtasks, 1):
                deps_str = (
                    f" (depends on: {', '.join(subtask.dependencies)})"
                    if subtask.dependencies
                    else ""
                )
                logger.info(f"    {i}. {subtask.title}{deps_str}")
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
                    f"Subtask {i}/{len(goal_decomposition.subtasks)}: {subtask.title}"
                )
                logger.info(f"  Description: {subtask.description}")
                logger.info(f"  Keywords: {', '.join(subtask.keywords)}")
                logger.info(f"  Complexity: {subtask.complexity}")
                logger.info("  Generating detailed playbook...")
                logger.info("")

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
                logger.info("  ✓ Playbook generated:")
                logger.info(f"    - Steps: {len(playbook.playbook.steps)}")
                logger.info(f"    - Sources: {len(playbook.playbook.sources)}")
                logger.info(f"    - Estimated time: {playbook.playbook.estimated_time}")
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
            logger.info(
                f"Combining {len(playbooks)} playbooks into unified execution plan..."
            )
            logger.info("")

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

            logger.info("✓ Synthesis complete")
            logger.info("  Execution plan:")
            logger.info(f"    - Phases: {len(execution_plan.execution_plan.phases)}")
            for phase in execution_plan.execution_plan.phases:
                logger.info(
                    f"      Phase {phase.phase}: {phase.name} ({len(phase.tasks)} tasks)"
                )
            logger.info(
                f"    - Total estimated time: {execution_plan.estimated_total_time}"
            )
            logger.info(f"    - Prerequisites: {len(execution_plan.prerequisites)}")
            logger.info("")
            logger.info("=" * 80)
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
