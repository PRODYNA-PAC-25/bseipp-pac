"""
Main FastAPI application.

Entry point for the Document Assistant API.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.services.api.v1.router import api_router
from src.tools.database import sessionmanager
from src.utils.config import settings
from src.utils.logging import Logger

logger = Logger.get_logger(suffix="main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for FastAPI.

    Handles startup and shutdown events:
    - Startup: Initialize database connection
    - Shutdown: Close database connection
    """
    logger.info("Starting Document Assistant API")

    # Startup
    yield

    # Shutdown
    logger.info("Shutting down Document Assistant API")
    if sessionmanager._engine is not None:
        await sessionmanager.close()


# Create FastAPI application
app = FastAPI(
    title="Document Assistant API",
    description="AI-powered documentation assistant with hybrid search and LLM integration",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS middleware
origins = [
    "http://localhost:3000",  # React default
    "http://localhost:8080",  # Vue default
    "http://127.0.0.1:3000",
    "http://127.0.0.1:8080",
]

if settings.get("ENVIRONMENT") != "production":
    origins.append("*")  # Allow all in development

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routes
app.include_router(api_router, prefix="/api/v1")


# Root endpoint
@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "name": "Document Assistant API",
        "version": "0.1.0",
        "docs": "/docs",
        "health": "/api/v1/health",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "src.services.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )
