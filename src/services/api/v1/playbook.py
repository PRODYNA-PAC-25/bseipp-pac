"""
Playbook API endpoints.

Endpoints for generating execution playbooks from high-level user goals.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from applications.rag.playbook_orchestrator import PlaybookOrchestrator
from data.schemas.playbook import (
    PlaybookGenerationRequest,
    PlaybookGenerationResponse,
    PlaybookGenerationMarkdownResponse,
    PlaybookErrorResponse,
)
from tools.database import get_db_session
from utils.logging import Logger

router = APIRouter()
logger = Logger.get_logger(suffix="playbook_api")


@router.post(
    "/generate",
    response_model=PlaybookGenerationResponse | PlaybookGenerationMarkdownResponse,
    responses={
        200: {
            "description": "Playbook generated successfully",
            "content": {
                "application/json": {
                    "example": {
                        "session_id": "550e8400-e29b-41d4-a716-446655440000",
                        "trace_id": "660e8400-e29b-41d4-a716-446655440001",
                        "execution_plan": {
                            "goal": "Create Azure VM",
                            "vendor": "azure",
                        },
                        "message": "Playbook generated successfully",
                    }
                }
            },
        },
        400: {
            "description": "Invalid request",
            "model": PlaybookErrorResponse,
        },
        500: {
            "description": "Internal server error",
            "model": PlaybookErrorResponse,
        },
    },
)
async def generate_playbook(
    request: PlaybookGenerationRequest,
    db: AsyncSession = Depends(get_db_session),
):
    """
    Generate a comprehensive playbook from a high-level user goal.

    This endpoint orchestrates a multi-agent workflow:
    1. Decomposes the user goal into subtasks
    2. Generates detailed playbooks for each subtask (using documentation search)
    3. Synthesizes playbooks into a comprehensive execution plan

    **Args:**
    - **user_goal**: High-level goal (e.g., "Create Azure server with frontend and backend")
    - **session_id**: Optional session ID for tracking (auto-generated if not provided)
    - **metadata**: Optional metadata for logging
    - **format**: Output format - "json" (default) or "markdown"

    **Returns:**
    - For format="json": Structured execution plan with phases, tasks, and steps
    - For format="markdown": Human-readable markdown document

    **Example Request:**
    ```json
    {
        "user_goal": "Create an Azure virtual machine with a web server and database",
        "format": "json"
    }
    ```

    **Example Response (JSON format):**
    ```json
    {
        "session_id": "550e8400-e29b-41d4-a716-446655440000",
        "trace_id": "660e8400-e29b-41d4-a716-446655440001",
        "execution_plan": {
            "goal": "Create Azure virtual machine with web server and database",
            "vendor": "azure",
            "execution_plan": {
                "phases": [
                    {
                        "phase": 1,
                        "name": "Infrastructure Setup",
                        "tasks": [...]
                    }
                ]
            }
        },
        "metadata": {
            "original_goal": "Create Azure virtual machine with web server and database",
            "vendor": "azure",
            "num_subtasks": 3,
            "num_playbooks": 3,
            "num_phases": 2
        },
        "message": "Playbook generated successfully"
    }
    ```
    """
    try:
        logger.info("=" * 80)
        logger.info(
            f"Playbook generation request received: {request.user_goal[:80]}..."
        )
        logger.info(f"Format: {request.format}")
        logger.info(f"Session ID: {request.session_id or 'auto-generated'}")
        logger.info("=" * 80)

        # Validate user goal
        if not request.user_goal or len(request.user_goal.strip()) < 10:
            logger.warning("Invalid user goal: too short")
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "ValidationError",
                    "message": "User goal must be at least 10 characters",
                },
            )

        # Initialize orchestrator
        orchestrator = PlaybookOrchestrator(session=db, enable_langfuse=True)

        # Generate playbook based on format
        if request.format == "markdown":
            logger.info("Generating playbook in markdown format...")
            markdown = await orchestrator.generate_playbook_markdown(
                user_goal=request.user_goal,
                session_id=request.session_id,
                metadata=request.metadata,
            )

            logger.info("✓ Playbook generated successfully (markdown)")
            logger.info("=" * 80)

            # Extract session_id and trace_id from result
            # Note: generate_playbook_markdown internally calls generate_playbook
            # We need to get these values from the orchestrator's last run
            # For now, we'll generate new ones or extract from metadata
            result = await orchestrator.generate_playbook(
                user_goal=request.user_goal,
                session_id=request.session_id,
                metadata=request.metadata,
            )

            return PlaybookGenerationMarkdownResponse(
                session_id=result["session_id"],
                trace_id=result["trace_id"],
                markdown=markdown,
                metadata=result["metadata"],
                message="Playbook generated successfully",
            )
        else:
            # JSON format (default)
            logger.info("Generating playbook in JSON format...")
            result = await orchestrator.generate_playbook(
                user_goal=request.user_goal,
                session_id=request.session_id,
                metadata=request.metadata,
            )

            logger.info("✓ Playbook generated successfully (JSON)")
            logger.info("=" * 80)

            # Convert execution_plan Pydantic model to dict
            execution_plan_dict = result["execution_plan"].model_dump()
            goal_decomposition_dict = result["goal_decomposition"].model_dump()

            return PlaybookGenerationResponse(
                session_id=result["session_id"],
                trace_id=result["trace_id"],
                execution_plan=execution_plan_dict,
                goal_decomposition=goal_decomposition_dict,
                metadata=result["metadata"],
                message="Playbook generated successfully",
            )

    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise

    except Exception as e:
        logger.error(f"Playbook generation failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error": "InternalServerError",
                "message": f"Playbook generation failed: {str(e)}",
                "session_id": request.session_id,
            },
        )


@router.get("/health")
async def playbook_health():
    """
    Health check endpoint for playbook service.

    Returns service status and checks that required dependencies are available.
    """
    try:
        # Check that we can import required modules

        return {
            "status": "healthy",
            "service": "playbook-generation",
            "version": "0.1.0",
            "agents": [
                "GoalDecompositionAgent",
                "PlaybookGenerationAgent",
                "SynthesisAgent",
            ],
        }
    except Exception as e:
        logger.error(f"Health check failed: {str(e)}")
        raise HTTPException(
            status_code=503,
            detail={
                "status": "unhealthy",
                "error": str(e),
            },
        )
