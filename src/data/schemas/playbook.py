"""
Pydantic schemas for playbook-related API requests and responses.
"""

from typing import Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


class PlaybookGenerationRequest(BaseModel):
    """Schema for playbook generation request."""

    user_goal: str = Field(
        ...,
        description="High-level user goal (e.g., 'Create Azure server with frontend and backend')",
        min_length=10,
        max_length=1000,
    )
    session_id: Optional[str] = Field(
        default=None,
        description="Optional session ID for tracking (auto-generated if not provided)",
    )
    metadata: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Optional metadata for logging and tracking",
    )
    format: str = Field(
        default="json",
        description="Output format: 'json' or 'markdown'",
        pattern="^(json|markdown)$",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "user_goal": "Create an Azure virtual machine with a web server and database",
                "format": "json",
            }
        }
    )


class PlaybookGenerationResponse(BaseModel):
    """Schema for playbook generation response (JSON format)."""

    session_id: str = Field(..., description="Session identifier")
    trace_id: str = Field(..., description="Langfuse trace identifier")
    execution_plan: Dict[str, Any] = Field(
        ..., description="Complete execution plan with phases and tasks"
    )
    goal_decomposition: Dict[str, Any] = Field(
        ..., description="Original goal decomposition into subtasks"
    )
    metadata: Dict[str, Any] = Field(..., description="Additional metadata")
    message: str = Field(
        default="Playbook generated successfully", description="Status message"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "session_id": "550e8400-e29b-41d4-a716-446655440000",
                "trace_id": "660e8400-e29b-41d4-a716-446655440001",
                "execution_plan": {
                    "goal": "Create Azure VM with web server",
                    "vendor": "azure",
                    "execution_plan": {"phases": []},
                },
                "goal_decomposition": {
                    "vendor": "azure",
                    "subtasks": [],
                },
                "metadata": {
                    "original_goal": "Create Azure VM with web server",
                    "vendor": "azure",
                    "num_subtasks": 3,
                    "num_playbooks": 3,
                    "num_phases": 2,
                },
                "message": "Playbook generated successfully",
            }
        }
    )


class PlaybookGenerationMarkdownResponse(BaseModel):
    """Schema for playbook generation response (Markdown format)."""

    session_id: str = Field(..., description="Session identifier")
    trace_id: str = Field(..., description="Langfuse trace identifier")
    markdown: str = Field(..., description="Markdown-formatted execution plan")
    metadata: Dict[str, Any] = Field(..., description="Additional metadata")
    message: str = Field(
        default="Playbook generated successfully", description="Status message"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "session_id": "550e8400-e29b-41d4-a716-446655440000",
                "trace_id": "660e8400-e29b-41d4-a716-446655440001",
                "markdown": "# Create Azure VM with web server\n\n...",
                "metadata": {
                    "original_goal": "Create Azure VM with web server",
                    "vendor": "azure",
                },
                "message": "Playbook generated successfully",
            }
        }
    )


class PlaybookErrorResponse(BaseModel):
    """Schema for error responses."""

    error: str = Field(..., description="Error type")
    message: str = Field(..., description="Error message")
    session_id: Optional[str] = Field(
        default=None, description="Session identifier (if available)"
    )
    details: Optional[Dict[str, Any]] = Field(
        default=None, description="Additional error details"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "error": "ValidationError",
                "message": "User goal must be at least 10 characters",
                "session_id": "550e8400-e29b-41d4-a716-446655440000",
            }
        }
    )
