"""
Multi-Model Routing Strategy.

Intelligently selects the best LLM model for each task based on:
- Task complexity
- Cost constraints
- Performance requirements
- Query type

This implements the cost-optimization strategy where:
- GPT-4o-mini: Fast, cheap tasks (parsing, classification, extraction)
- GPT-4o: Standard tasks (retrieval, generation, reranking with structured output)
- GPT-4o-large: Complex reasoning (synthesis, multi-step planning)
"""

from enum import Enum
from typing import Dict
from dataclasses import dataclass

from utils.config import settings
from utils.logging import Logger

logger = Logger.get_logger(suffix="model-router")


class TaskType(str, Enum):
    """Types of tasks that require LLM processing."""

    GOAL_DECOMPOSITION = "goal_decomposition"
    PLAYBOOK_GENERATION = "playbook_generation"
    SYNTHESIS = "synthesis"
    RERANKING = "reranking"
    CLASSIFICATION = "classification"
    EXTRACTION = "extraction"


class ModelSize(str, Enum):
    """Available model sizes."""

    MINI = "mini"  # gpt-4o-mini (fast, cheap)
    STANDARD = "standard"  # gpt-4o (balanced)
    LARGE = "large"  # gpt-4o-large (expensive, best quality)


@dataclass
class ModelConfig:
    """Configuration for a specific model."""

    deployment_name: str
    temperature: float
    top_p: float
    max_tokens: int
    estimated_cost_per_1k_tokens: float


@dataclass
class TaskConfig:
    """Configuration for a specific task type."""

    model_size: ModelSize
    temperature: float
    top_p: float
    max_tokens: int
    description: str


class ModelRouter:
    """
    Routes tasks to appropriate LLM models based on task type and requirements.

    Cost Optimization Strategy:
    - Use mini models (GPT-4o-mini) for simple tasks: ~64% cost reduction
    - Use standard models (GPT-4o) for balanced tasks
    - Reserve large models (GPT-4o-large) for complex reasoning

    Example:
        router = ModelRouter()

        # Get model for goal decomposition (uses mini)
        model_config = router.get_model_for_task(TaskType.GOAL_DECOMPOSITION)
        print(f"Using: {model_config.deployment_name}")
        # Output: Using: gpt-4o-mini

        # Get model for synthesis (uses standard)
        model_config = router.get_model_for_task(TaskType.SYNTHESIS)
        print(f"Using: {model_config.deployment_name}")
        # Output: Using: gpt-4o
    """

    # Cost per 1K tokens (approximate Azure OpenAI pricing)
    COSTS = {
        "mini": 0.0001,  # $0.10 per 1M tokens
        "standard": 0.001,  # $1.00 per 1M tokens
        "large": 0.003,  # $3.00 per 1M tokens
    }

    def __init__(self):
        """Initialize model router with configuration from settings."""
        self.model_deployments = {
            ModelSize.MINI: settings.azure_openai.models.mini,
            ModelSize.STANDARD: settings.azure_openai.models.standard,
            ModelSize.LARGE: settings.azure_openai.models.large,
        }

        # Task-specific configurations
        self.task_configs: Dict[TaskType, TaskConfig] = {
            TaskType.GOAL_DECOMPOSITION: TaskConfig(
                model_size=ModelSize.MINI,
                temperature=settings.llm_params.goal_decomposition.temperature,
                top_p=settings.llm_params.goal_decomposition.top_p,
                max_tokens=settings.llm_params.goal_decomposition.max_tokens,
                description="Parse user goal into structured subtasks (deterministic)",
            ),
            TaskType.PLAYBOOK_GENERATION: TaskConfig(
                model_size=ModelSize.STANDARD,
                temperature=settings.llm_params.playbook_generation.temperature,
                top_p=settings.llm_params.playbook_generation.top_p,
                max_tokens=settings.llm_params.playbook_generation.max_tokens,
                description="Generate detailed playbooks from documentation (balanced)",
            ),
            TaskType.SYNTHESIS: TaskConfig(
                model_size=ModelSize.STANDARD,
                temperature=settings.llm_params.synthesis.temperature,
                top_p=settings.llm_params.synthesis.top_p,
                max_tokens=settings.llm_params.synthesis.max_tokens,
                description="Combine playbooks into execution plan (creative)",
            ),
            TaskType.RERANKING: TaskConfig(
                model_size=ModelSize.STANDARD,  # Upgraded from MINI for reliable JSON output
                temperature=settings.llm_params.reranking.temperature,
                top_p=settings.llm_params.reranking.top_p,
                max_tokens=settings.llm_params.reranking.max_tokens,
                description="Score document relevance (deterministic)",
            ),
            TaskType.CLASSIFICATION: TaskConfig(
                model_size=ModelSize.MINI,
                temperature=0.0,
                top_p=1.0,
                max_tokens=100,
                description="Classify query type or vendor (deterministic)",
            ),
            TaskType.EXTRACTION: TaskConfig(
                model_size=ModelSize.MINI,
                temperature=0.1,
                top_p=0.95,
                max_tokens=500,
                description="Extract structured data from text (deterministic)",
            ),
        }

        logger.info("ModelRouter initialized")
        logger.info(f"  Model deployments: {self.model_deployments}")
        logger.info(f"  Task configurations: {len(self.task_configs)} tasks")

    def get_model_for_task(
        self,
        task_type: TaskType,
        override_model: ModelSize | None = None,
    ) -> ModelConfig:
        """
        Get the appropriate model configuration for a task.

        Args:
            task_type: Type of task to perform
            override_model: Optional model size override (for testing/comparison)

        Returns:
            ModelConfig with deployment name, parameters, and cost estimate

        Example:
            # Get default model for goal decomposition
            config = router.get_model_for_task(TaskType.GOAL_DECOMPOSITION)

            # Override to use large model
            config = router.get_model_for_task(
                TaskType.GOAL_DECOMPOSITION,
                override_model=ModelSize.LARGE
            )
        """
        task_config = self.task_configs[task_type]

        # Use override model if provided, otherwise use configured model
        model_size = override_model or task_config.model_size
        deployment_name = self.model_deployments[model_size]

        config = ModelConfig(
            deployment_name=deployment_name,
            temperature=task_config.temperature,
            top_p=task_config.top_p,
            max_tokens=task_config.max_tokens,
            estimated_cost_per_1k_tokens=self.COSTS[model_size.value],
        )

        logger.debug(
            f"Selected model for {task_type.value}: "
            f"{deployment_name} "
            f"(temp={config.temperature}, "
            f"cost=${config.estimated_cost_per_1k_tokens}/1K tokens)"
        )

        return config

    def estimate_cost(
        self,
        task_type: TaskType,
        estimated_tokens: int,
    ) -> float:
        """
        Estimate cost for a task.

        Args:
            task_type: Type of task
            estimated_tokens: Estimated token count (prompt + completion)

        Returns:
            Estimated cost in dollars

        Example:
            cost = router.estimate_cost(
                TaskType.GOAL_DECOMPOSITION,
                estimated_tokens=500
            )
            print(f"Estimated cost: ${cost:.4f}")
            # Output: Estimated cost: $0.0001
        """
        config = self.get_model_for_task(task_type)
        cost = (estimated_tokens / 1000) * config.estimated_cost_per_1k_tokens
        return cost

    def get_cost_comparison(self, task_type: TaskType, tokens: int) -> Dict[str, float]:
        """
        Compare costs across different model sizes for a task.

        Useful for understanding cost savings from multi-model strategy.

        Args:
            task_type: Type of task
            tokens: Estimated token count

        Returns:
            Dict mapping model size to estimated cost

        Example:
            comparison = router.get_cost_comparison(
                TaskType.GOAL_DECOMPOSITION,
                tokens=1000
            )
            print(comparison)
            # Output: {'mini': 0.0001, 'standard': 0.001, 'large': 0.003}
        """
        costs = {}
        for model_size in ModelSize:
            config = self.get_model_for_task(task_type, override_model=model_size)
            costs[model_size.value] = (
                tokens / 1000
            ) * config.estimated_cost_per_1k_tokens
        return costs

    def get_cost_savings_report(self) -> Dict[str, any]:
        """
        Generate report showing cost savings from multi-model strategy.

        Compares cost if all tasks used the large model vs optimized routing.

        Returns:
            Dict with savings statistics

        Example:
            report = router.get_cost_savings_report()
            print(f"Cost savings: {report['savings_percentage']:.1f}%")
        """
        # Typical token counts per task type
        typical_tokens = {
            TaskType.GOAL_DECOMPOSITION: 800,
            TaskType.PLAYBOOK_GENERATION: 3000,
            TaskType.SYNTHESIS: 4000,
            TaskType.RERANKING: 300,
        }

        optimized_cost = 0
        all_large_cost = 0

        for task_type, tokens in typical_tokens.items():
            # Cost with optimized routing
            optimized_cost += self.estimate_cost(task_type, tokens)

            # Cost if using large model for everything
            large_config = self.get_model_for_task(
                task_type, override_model=ModelSize.LARGE
            )
            all_large_cost += (
                tokens / 1000
            ) * large_config.estimated_cost_per_1k_tokens

        savings_amount = all_large_cost - optimized_cost
        savings_percentage = (savings_amount / all_large_cost) * 100

        return {
            "optimized_cost": optimized_cost,
            "all_large_cost": all_large_cost,
            "savings_amount": savings_amount,
            "savings_percentage": savings_percentage,
        }


# Global router instance
_router: ModelRouter | None = None


def get_model_router() -> ModelRouter:
    """
    Get the global ModelRouter instance.

    Returns:
        ModelRouter: Singleton router instance
    """
    global _router
    if _router is None:
        _router = ModelRouter()
    return _router
