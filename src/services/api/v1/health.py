"""
Health check endpoint.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.tools.database import get_db_session

router = APIRouter()


@router.get("/health")
async def health_check():
    """
    Health check endpoint.

    Returns:
        dict: Health status
    """
    return {
        "status": "healthy",
        "service": "Document Assistant API",
        "version": "0.1.0",
    }


@router.get("/health/db")
async def health_check_db(db: AsyncSession = Depends(get_db_session)):
    """
    Database health check.

    Args:
        db: Database session

    Returns:
        dict: Database health status
    """
    try:
        # Try a simple query
        await db.execute("SELECT 1")
        return {
            "status": "healthy",
            "database": "connected",
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "database": "disconnected",
            "error": str(e),
        }
