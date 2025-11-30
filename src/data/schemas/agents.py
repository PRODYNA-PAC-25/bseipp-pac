"""
Pydantic schemas for LLM agent inputs and outputs.

This module contains all schemas used by the multi-agent playbook generation workflow:
- Goal Decomposition Agent schemas
- Playbook Generation Agent schemas
- Synthesis Agent schemas
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


# ==============================================================================
# Goal Decomposition Agent Schemas
# ==============================================================================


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


# ==============================================================================
# Playbook Generation Agent Schemas
# ==============================================================================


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


# ==============================================================================
# Synthesis Agent Schemas
# ==============================================================================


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
