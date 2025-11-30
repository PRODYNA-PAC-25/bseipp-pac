"""Synthesis Agent - Combines playbooks into comprehensive execution plan."""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

from logic.llm.traced_agent import TracedAgent
from logic.llm.agents.playbook_generation_agent import PlaybookGenerationOutput
from logic.llm.model_router import get_model_router, TaskType
from utils.config import settings
from utils.logging import Logger

logger = Logger.get_logger(suffix="synthesis-agent")


class ExecutionTask(BaseModel):
    """Task within a phase of the execution plan."""

    task_id: str = Field(..., description="Task identifier")
    title: str = Field(..., description="Task title")
    steps: List[Any] = Field(
        default_factory=list, description="Steps from the playbook (can be simplified)"
    )
    parallel_execution_possible: bool = Field(
        default=False, description="Whether this task can run in parallel with others"
    )
    parallel_with: List[str] = Field(
        default_factory=list, description="Task IDs this can run in parallel with"
    )
    why_first: Optional[str] = Field(
        None, description="Explanation of why this task comes first (if applicable)"
    )
    note: Optional[str] = Field(
        None, description="Additional notes about task execution"
    )


class ExecutionPhase(BaseModel):
    """Phase in the execution plan."""

    phase: int = Field(..., description="Phase number")
    name: str = Field(..., description="Phase name")
    description: str = Field(..., description="What this phase accomplishes")
    estimated_time: str = Field(..., description="Estimated time for this phase")
    tasks: List[ExecutionTask] = Field(..., description="Tasks in this phase")


class ExecutionPlanDetail(BaseModel):
    """Detailed execution plan structure."""

    phases: List[ExecutionPhase] = Field(..., description="Ordered phases of execution")


class PostDeployment(BaseModel):
    """Post-deployment steps and recommendations."""

    validation: str = Field(
        ..., description="How to validate entire deployment succeeded"
    )
    next_steps: List[str] = Field(
        default_factory=list, description="Suggested follow-up tasks"
    )
    security_recommendations: List[str] = Field(
        default_factory=list, description="Security best practices to apply"
    )


class SynthesisOutput(BaseModel):
    """Output from synthesis agent."""

    goal: str = Field(..., description="Original user goal")
    vendor: str = Field(..., description="Cloud vendor")
    overview: str = Field(
        ..., description="High-level description of what plan accomplishes"
    )
    architecture: str = Field(
        ..., description="Brief description of resulting architecture"
    )
    prerequisites: List[str] = Field(
        default_factory=list, description="Global prerequisites for all tasks"
    )
    estimated_total_time: str = Field(..., description="Total estimated time")
    execution_plan: ExecutionPlanDetail = Field(
        ..., description="Detailed execution plan"
    )
    dependencies_graph: Dict[str, List[str]] = Field(
        ...,
        description="Task dependency graph (task_id -> list of dependency task_ids)",
    )
    post_deployment: PostDeployment = Field(..., description="Post-deployment steps")
    all_sources: List[Dict[str, str]] = Field(
        default_factory=list, description="Aggregated sources from all playbooks"
    )


class SynthesisAgent(TracedAgent):
    """
    Agent that synthesizes multiple playbooks into a comprehensive execution plan.

    This is the third agent in the multi-agent playbook generation workflow.
    It takes all the generated playbooks, analyzes dependencies, creates logical
    execution phases, and produces a unified plan.

    Extends TracedAgent to inherit:
    - Azure OpenAI integration
    - Langfuse tracing
    - Prompt management (uses 'playbook-synthesis' prompt)

    Output:
    - Structured JSON with goal, vendor, execution plan with phases
    - Dependencies graph showing task relationships
    - Post-deployment validation and recommendations
    """

    def __init__(self, enable_langfuse: bool = True, **agent_kwargs):
        """
        Initialize Synthesis Agent.

        Uses GPT-4o (standard) for complex synthesis via model router.

        Args:
            enable_langfuse: Whether to use Langfuse for tracing
            **agent_kwargs: Additional Agent initialization arguments
        """
        # Use the playbook-synthesis prompt from Langfuse
        prompt_name = settings.langfuse.prompts.PLAYBOOK_SYNTHESIS_PROMPT

        # Use model router to select appropriate model for task
        model_router = get_model_router()
        model_config = model_router.get_model_for_task(TaskType.SYNTHESIS)

        super().__init__(
            prompt_name=prompt_name,
            enable_langfuse=enable_langfuse,
            output_type=SynthesisOutput,
            model_deployment=model_config.deployment_name,
            **agent_kwargs,
        )

        logger.info(
            f"SynthesisAgent initialized with prompt: {prompt_name}, "
            f"model: {model_config.deployment_name} "
            f"(temp={model_config.temperature}, cost=${model_config.estimated_cost_per_1k_tokens}/1K)"
        )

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
        Synthesize multiple playbooks into a comprehensive execution plan.

        The agent will:
        1. Analyze all playbooks and their dependencies
        2. Identify logical execution phases
        3. Order tasks to respect dependencies
        4. Identify parallelization opportunities
        5. Create unified prerequisites and post-deployment steps

        Args:
            original_goal: User's original goal
            vendor: Cloud vendor (azure, aws, gcp)
            playbooks: List of generated playbooks for each subtask
            subtask_dependencies: Dependency graph from goal decomposition
            span_name: Optional span name for Langfuse tracing
            metadata: Optional metadata for logging

        Returns:
            SynthesisOutput: Comprehensive execution plan with phases, dependencies, etc.

        Example:
            ```python
            agent = SynthesisAgent()
            result = await agent.synthesize_playbooks(
                original_goal="Create Azure server with frontend and backend",
                vendor="azure",
                playbooks=[playbook1, playbook2, playbook3],
                subtask_dependencies={"task-1": [], "task-2": ["task-1"], ...}
            )
            print(result.execution_plan.phases[0].name)  # First phase name
            ```
        """
        try:
            logger.debug("  → Synthesis Agent called")
            logger.debug(f"    Playbooks to synthesize: {len(playbooks)}")
            total_steps = sum(len(pb.playbook.steps) for pb in playbooks)
            logger.debug(f"    Total steps across playbooks: {total_steps}")

            # Prepare structured input for the agent
            playbooks_summary = []
            all_sources = []

            for pb in playbooks:
                playbooks_summary.append(
                    {
                        "task_id": pb.task_id,
                        "title": pb.title,
                        "overview": pb.playbook.overview,
                        "estimated_time": pb.playbook.estimated_time,
                        "num_steps": len(pb.playbook.steps),
                        "prerequisites": pb.playbook.prerequisites,
                        "sources": [
                            {
                                "title": s.title,
                                "source": s.source,
                                "relevance": s.relevance,
                            }
                            for s in pb.playbook.sources
                        ],
                    }
                )
                all_sources.extend(
                    [
                        {"title": s.title, "source": s.source}
                        for s in pb.playbook.sources
                    ]
                )

            user_input = f"""Original Goal: {original_goal}
Vendor: {vendor}

Dependencies Graph:
{subtask_dependencies}

Playbooks:
{playbooks_summary}

Create a comprehensive execution plan that:
1. Groups tasks into logical phases (Infrastructure, Configuration, Deployment, etc.)
2. Orders tasks to respect dependencies
3. Identifies which tasks can run in parallel
4. Provides unified prerequisites and post-deployment steps
5. Estimates total time
6. Includes architecture overview

CRITICAL - PRESERVE DETAIL:
- In the ExecutionTask "steps" field, include FULL step objects from the playbooks
- Each step object must contain: step, title, description, commands, code_snippets, verification, troubleshooting
- DO NOT simplify steps to just strings or titles
- Keep ALL commands with their parameters and comments
- Preserve ALL troubleshooting information
- Maintain ALL code snippets and examples

Example structure for steps field:
"steps": [
  {{
    "step": 1,
    "title": "Full step title",
    "description": "Complete description...",
    "commands": ["az command with all params..."],
    "code_snippets": [{{"language": "bash", "code": "..."}}],
    "verification": "How to verify...",
    "troubleshooting": ["Issue 1...", "Issue 2..."]
  }}
]

NOT like this: "steps": ["Create VNet", "Configure subnet"]"""

            # Call agent
            result = await self.call_and_log_run(
                user_input=user_input,
                span_name=span_name or f"playbook_synthesis_{original_goal[:30]}",
                metadata={
                    "goal": original_goal,
                    "vendor": vendor,
                    "num_playbooks": len(playbooks),
                    "num_sources": len(all_sources),
                    **(metadata or {}),
                },
                trace_id=trace_id,
            )

            output: SynthesisOutput = result.output

            logger.debug("    Output: Execution plan created")
            logger.debug(f"      Phases: {len(output.execution_plan.phases)}")
            for phase in output.execution_plan.phases:
                tasks_count = len(phase.tasks)
                logger.debug(
                    f"        Phase {phase.phase}: {phase.name} ({tasks_count} tasks)"
                )
            logger.debug(f"      Total estimated time: {output.estimated_total_time}")
            logger.debug(f"      Global prerequisites: {len(output.prerequisites)}")

            return output

        except Exception as e:
            logger.error(f"Playbook synthesis failed: {e}", exc_info=True)
            raise
