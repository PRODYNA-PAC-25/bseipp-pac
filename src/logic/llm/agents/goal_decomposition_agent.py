"""Goal Decomposition Agent - Breaks user goals into specific subtasks."""

from typing import List, Optional
from pydantic import BaseModel, Field

from logic.llm.traced_agent import TracedAgent
from logic.llm.tools.search_tools import detect_vendor
from logic.llm.model_router import get_model_router, TaskType
from utils.config import settings
from utils.logging import Logger

logger = Logger.get_logger(suffix="goal-decomposition-agent")


class Subtask(BaseModel):
    """Represents a single subtask in the goal decomposition."""

    id: str = Field(
        ..., description="Unique identifier for the subtask (e.g., 'task-1')"
    )
    title: str = Field(..., description="Clear, specific title for the subtask")
    description: str = Field(
        ..., description="Brief description of what needs to be accomplished"
    )
    keywords: List[str] = Field(
        ...,
        description="Keywords for documentation search (technical terms, service names)",
    )
    complexity: str = Field(
        ..., description="Estimated complexity: 'simple', 'medium', or 'complex'"
    )
    dependencies: List[str] = Field(
        default_factory=list, description="IDs of tasks that must complete first"
    )


class GoalDecompositionOutput(BaseModel):
    """Output from goal decomposition agent."""

    vendor: str = Field(
        ..., description="Detected cloud vendor: 'azure', 'aws', 'gcp', or 'multi'"
    )
    goal_summary: str = Field(..., description="One sentence summary of user's goal")
    subtasks: List[Subtask] = Field(
        ..., description="List of specific subtasks (3-7 tasks)"
    )


class GoalDecompositionAgent(TracedAgent):
    """
    Agent that breaks down high-level user goals into specific subtasks.

    This is the first agent in the multi-agent playbook generation workflow.
    It analyzes user's request, detects the cloud vendor, and breaks the goal
    into 3-7 specific, actionable subtasks with dependencies.

    Extends TracedAgent to inherit:
    - Azure OpenAI integration
    - Langfuse tracing
    - Prompt management (uses 'goal-decomposition' prompt)

    Output:
    - Structured JSON with vendor, goal summary, and list of subtasks
    - Each subtask has: id, title, description, keywords, complexity, dependencies
    """

    def __init__(self, enable_langfuse: bool = True, **agent_kwargs):
        """
        Initialize Goal Decomposition Agent.

        Uses GPT-4o-mini for cost-efficient goal parsing via model router.

        Args:
            enable_langfuse: Whether to use Langfuse for tracing
            **agent_kwargs: Additional Agent initialization arguments
        """
        # Use the goal-decomposition prompt from Langfuse
        prompt_name = settings.langfuse.prompts.GOAL_DECOMPOSITION_PROMPT

        # Use model router to select appropriate model for task
        model_router = get_model_router()
        model_config = model_router.get_model_for_task(TaskType.GOAL_DECOMPOSITION)

        super().__init__(
            prompt_name=prompt_name,
            enable_langfuse=enable_langfuse,
            output_type=GoalDecompositionOutput,
            model_deployment=model_config.deployment_name,
            **agent_kwargs,
        )

        logger.info(
            f"GoalDecompositionAgent initialized with prompt: {prompt_name}, "
            f"model: {model_config.deployment_name} "
            f"(temp={model_config.temperature}, cost=${model_config.estimated_cost_per_1k_tokens}/1K)"
        )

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
            user_goal: User's high-level goal (e.g., "Create Azure server with frontend and backend")
            span_name: Optional span name for Langfuse tracing
            metadata: Optional metadata for logging

        Returns:
            GoalDecompositionOutput: Structured output with vendor, goal summary, and subtasks

        Example:
            ```python
            agent = GoalDecompositionAgent()
            result = await agent.decompose_goal(
                "I want to create a new server on Azure with a frontend and backend"
            )
            print(result.vendor)  # "azure"
            print(result.subtasks[0].title)  # "Create Azure Virtual Machine"
            ```
        """
        try:
            logger.info("  → Goal Decomposition Agent called")
            logger.info(
                f"    Input: {user_goal[:100]}{'...' if len(user_goal) > 100 else ''}"
            )

            # Pre-detect vendor to help the agent
            detected_vendor = detect_vendor(user_goal)
            if detected_vendor:
                logger.info(f"    Pre-detected vendor: {detected_vendor}")

            # Prepare input with vendor hint if detected
            user_input = user_goal
            if detected_vendor:
                user_input = f"[Vendor: {detected_vendor}]\n\n{user_goal}"

            # Call agent
            result = await self.call_and_log_run(
                user_input=user_input,
                span_name=span_name or f"goal_decomposition_{user_goal[:30]}",
                metadata={
                    "goal": user_goal,
                    "pre_detected_vendor": detected_vendor,
                    **(metadata or {}),
                },
                trace_id=trace_id,
            )

            output: GoalDecompositionOutput = result.output

            logger.info(f"    Output: {len(output.subtasks)} subtasks identified")
            logger.info(f"      Vendor: {output.vendor}")
            logger.info(f"      Summary: {output.goal_summary}")
            for i, subtask in enumerate(output.subtasks, 1):
                logger.info(
                    f"      Task {i}: {subtask.title} (complexity: {subtask.complexity})"
                )

            return output

        except Exception as e:
            logger.error(f"Goal decomposition failed: {e}", exc_info=True)
            raise
