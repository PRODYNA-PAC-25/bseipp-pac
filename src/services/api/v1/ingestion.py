"""
Ingestion API endpoints.

Endpoints for triggering document ingestion from various sources.
"""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from src.applications.ingestion.ingest_documents import ingest_documents
from src.data.schemas.document import IngestionRequest, IngestionResponse
from src.tools.database import get_db_session
from src.utils.logging import Logger

router = APIRouter()
logger = Logger.get_logger(suffix="ingestion_api")


@router.post("/", response_model=IngestionResponse)
async def trigger_ingestion(
    request: IngestionRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db_session),
):
    """
    Trigger document ingestion from a source.

    This endpoint starts an ingestion task in the background and returns immediately.

    Args:
        request: Ingestion request with source and options
        background_tasks: FastAPI background tasks
        db: Database session

    Returns:
        IngestionResponse: Task ID and status
    """
    # Validate source
    valid_sources = ["azure", "aws", "gcp", "all"]
    if request.source not in valid_sources:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid source. Must be one of: {', '.join(valid_sources)}",
        )

    # Generate task ID
    task_id = str(uuid.uuid4())

    logger.info(
        f"Triggering ingestion for source: {request.source} (task_id: {task_id})"
    )

    # Determine which sources to ingest
    if request.source == "all":
        sources = ["azure"]  # For now, only Azure is implemented
    else:
        sources = [request.source]

    # Add ingestion task to background
    for source in sources:
        background_tasks.add_task(
            run_ingestion_task,
            db=db,
            task_id=task_id,
            source=source,
            urls=request.urls,
            force_refresh=request.force_refresh,
        )

    return IngestionResponse(
        task_id=task_id,
        status="started",
        documents_queued=len(request.urls) if request.urls else 0,
        message=f"Ingestion started for source: {request.source}",
    )


async def run_ingestion_task(
    db: AsyncSession,
    task_id: str,
    source: str,
    urls: Optional[list[str]] = None,
    force_refresh: bool = False,
):
    """
    Background task to run ingestion.

    Args:
        db: Database session
        task_id: Task ID
        source: Source to ingest from
        urls: Specific URLs (optional)
        force_refresh: Force refresh flag
    """
    try:
        logger.info(f"Running ingestion task {task_id} for source: {source}")

        # Run ingestion
        stats = await ingest_documents(
            db_session=db,
            source=source,
            document_ids=urls,
            force_refresh=force_refresh,
            limit=20,  # Limit to 20 docs for demo
        )

        logger.info(f"Ingestion task {task_id} completed: {stats}")

    except Exception as e:
        logger.error(f"Ingestion task {task_id} failed: {str(e)}")


@router.get("/status")
async def get_ingestion_status(db: AsyncSession = Depends(get_db_session)):
    """
    Get ingestion statistics.

    Args:
        db: Database session

    Returns:
        dict: Statistics by source
    """
    from src.data.repositories.document_repository import DocumentRepository

    repo = DocumentRepository(db)

    stats = {}
    for source in ["azure", "aws", "gcp"]:
        count = await repo.count_by_source(source)
        stats[source] = count

    return {
        "total_documents": sum(stats.values()),
        "by_source": stats,
    }
