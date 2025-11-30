"""
Main API router for v1 endpoints.

Aggregates all v1 route modules.
"""

from fastapi import APIRouter

from .health import router as health_router
from .ingestion import router as ingestion_router
from .monitoring import router as monitoring_router
from .playbook import router as playbook_router

api_router = APIRouter()

# Include route modules
api_router.include_router(health_router, tags=["health"])
api_router.include_router(ingestion_router, prefix="/ingest", tags=["ingestion"])
api_router.include_router(monitoring_router, tags=["monitoring"])
api_router.include_router(playbook_router, prefix="/playbook", tags=["playbook"])
