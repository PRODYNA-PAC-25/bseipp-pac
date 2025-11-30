"""Playbook Generation Agent - Creates detailed playbooks for subtasks."""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

from logic.llm.traced_agent import TracedAgent
from logic.llm.model_router import get_model_router, TaskType
from utils.config import settings
from utils.logging import Logger

logger = Logger.get_logger(suffix="playbook-generation-agent")


class PlaybookStep(BaseModel):
    """Represents a single step in a playbook."""

    step: int = Field(..., description="Step number")
    title: str = Field(..., description="Step title")
    description: str = Field(
        ..., description="Detailed explanation of what to do and why"
    )
    commands: List[str] = Field(
        default_factory=list, description="CLI commands to execute"
    )
    code_snippets: List[Dict[str, str]] = Field(
        default_factory=list, description="Code snippets with language and code"
    )
    verification: str = Field(..., description="How to verify this step succeeded")
    troubleshooting: List[str] = Field(
        default_factory=list, description="Common issues and solutions"
    )


class PlaybookValidation(BaseModel):
    """Validation steps for the entire playbook."""

    description: str = Field(
        ..., description="How to validate the entire task completed successfully"
    )
    tests: List[str] = Field(default_factory=list, description="Specific tests to run")


class PlaybookSource(BaseModel):
    """Source documentation used for the playbook."""

    title: str = Field(..., description="Document title")
    source: str = Field(..., description="Source identifier (e.g., 'azure-docs')")
    relevance: str = Field(
        ..., description="Relevance level: 'high', 'medium', or 'low'"
    )


class Playbook(BaseModel):
    """Detailed playbook for a single subtask."""

    overview: str = Field(
        ..., description="Brief description of what this accomplishes"
    )
    prerequisites: List[str] = Field(
        default_factory=list, description="Prerequisites required before starting"
    )
    estimated_time: str = Field(..., description="Estimated time to complete")
    steps: List[PlaybookStep] = Field(..., description="Step-by-step instructions")
    validation: PlaybookValidation = Field(
        ..., description="How to validate completion"
    )
    sources: List[PlaybookSource] = Field(
        default_factory=list, description="Documentation sources used"
    )


class PlaybookGenerationOutput(BaseModel):
    """Output from playbook generation agent."""

    task_id: str = Field(..., description="ID of the subtask this playbook is for")
    title: str = Field(..., description="Task title")
    playbook: Playbook = Field(..., description="Detailed playbook")


class PlaybookGenerationAgent(TracedAgent):
    """
    Agent that generates detailed step-by-step playbooks for specific subtasks.

    This is the second agent in the multi-agent playbook generation workflow.
    It takes a subtask (from GoalDecompositionAgent) and uses the search_documents
    tool to find relevant documentation, then generates a detailed, executable playbook.

    Extends TracedAgent to inherit:
    - Azure OpenAI integration
    - Langfuse tracing
    - Prompt management (uses 'playbook-generation' prompt)

    Tools:
    - search_documents: Search documentation for relevant information

    Output:
    - Structured JSON with task_id, title, and detailed playbook
    - Playbook includes: overview, prerequisites, steps, validation, sources
    """

    def __init__(self, enable_langfuse: bool = True, **agent_kwargs):
        """
        Initialize Playbook Generation Agent.

        Uses GPT-4o (standard) for context-rich generation via model router.

        Args:
            enable_langfuse: Whether to use Langfuse for tracing
            **agent_kwargs: Additional Agent initialization arguments
        """
        # Use the playbook-generation prompt from Langfuse
        prompt_name = settings.langfuse.prompts.PLAYBOOK_GENERATION_PROMPT

        # Use model router to select appropriate model for task
        model_router = get_model_router()
        model_config = model_router.get_model_for_task(TaskType.PLAYBOOK_GENERATION)

        super().__init__(
            prompt_name=prompt_name,
            enable_langfuse=enable_langfuse,
            output_type=PlaybookGenerationOutput,
            model_deployment=model_config.deployment_name,
            **agent_kwargs,
        )

        logger.info(
            f"PlaybookGenerationAgent initialized with prompt: {prompt_name}, "
            f"model: {model_config.deployment_name} "
            f"(temp={model_config.temperature}, cost=${model_config.estimated_cost_per_1k_tokens}/1K)"
        )

    async def generate_playbook(
        self,
        task_id: str,
        task_title: str,
        task_description: str,
        keywords: List[str],
        vendor: str,
        span_name: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        trace_id: Optional[str] = None,
    ) -> PlaybookGenerationOutput:
        """
        Generate a detailed playbook for a specific subtask.

        The agent will:
        1. Use search_documents tool to find relevant documentation
        2. Extract key information from search results
        3. Create a detailed, executable playbook with steps, commands, and verification

        Args:
            task_id: Unique task identifier (e.g., "task-1")
            task_title: Title of the subtask
            task_description: Description of what needs to be accomplished
            keywords: Keywords for documentation search
            vendor: Cloud vendor (azure, aws, gcp)
            span_name: Optional span name for Langfuse tracing
            metadata: Optional metadata for logging

        Returns:
            PlaybookGenerationOutput: Structured output with detailed playbook

        Example:
            ```python
            agent = PlaybookGenerationAgent()
            result = await agent.generate_playbook(
                task_id="task-1",
                task_title="Create Azure Virtual Machine",
                task_description="Provision a VM to host the application server",
                keywords=["azure virtual machine", "vm creation", "compute instance"],
                vendor="azure"
            )
            print(result.playbook.steps[0].title)  # First step
            ```
        """
        try:
            logger.debug("  → Playbook Generation Agent called")
            logger.debug(f"    Task: {task_title}")
            logger.debug(f"    Keywords: {', '.join(keywords)}")

            # Prepare structured input for the agent
            user_input = f"""Task ID: {task_id}
Task Title: {task_title}
Description: {task_description}
Keywords: {", ".join(keywords)}
Vendor: {vendor}

Generate a detailed, executable playbook for this task. Use the search_documents tool to find relevant documentation.

VERBOSITY REQUIREMENTS - Each step MUST include:
1. Detailed explanation (2-3 sentences) of what it does and why
2. COMPLETE, copy-paste ready commands with ALL parameters:
   - Include inline comments explaining each parameter
   - Show example values in <angle-brackets>
   - Provide multiple methods (CLI, Portal, SDK, IaC)
3. Code snippets must be COMPLETE (not excerpts):
   - All imports and dependencies
   - Inline comments for each section
   - Real configuration examples
4. Verification section with:
   - Exact commands to verify success
   - Expected output examples
5. Troubleshooting with at least 2-3 common issues:
   - Specific error messages
   - Root causes and fixes
   - Prevention tips

Example command format:
az network vnet create \\
  --name <your-vnet-name> \\              # Network name (e.g., prod-vnet-eastus)
  --resource-group <your-rg> \\           # Resource group name
  --address-prefix 10.0.0.0/16 \\        # CIDR range - 65k addresses
  --subnet-name default \\                # Initial subnet
  --subnet-prefix 10.0.0.0/24            # Subnet CIDR - 256 addresses

CRITICAL CONSTRAINT: You MUST make EXACTLY 2 search calls, no more. Make them count - use broad, comprehensive queries. DO NOT make more than 2 searches."""

            # Call agent (agent will use search_documents tool)
            result = await self.call_and_log_run(
                user_input=user_input,
                span_name=span_name or f"playbook_generation_{task_id}",
                metadata={
                    "task_id": task_id,
                    "task_title": task_title,
                    "vendor": vendor,
                    "keywords": keywords,
                    **(metadata or {}),
                },
                trace_id=trace_id,
            )

            output: PlaybookGenerationOutput = result.output

            logger.debug("    Output: Playbook created")
            logger.debug(f"      Steps: {len(output.playbook.steps)}")
            logger.debug(f"      Prerequisites: {len(output.playbook.prerequisites)}")
            logger.debug(f"      Sources: {len(output.playbook.sources)}")
            logger.debug(f"      Estimated time: {output.playbook.estimated_time}")

            return output

        except Exception as e:
            logger.error(
                f"Playbook generation failed for {task_id}: {e}", exc_info=True
            )
            raise
