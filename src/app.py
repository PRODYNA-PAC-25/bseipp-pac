from contextlib import asynccontextmanager

import boto3
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from scalar_fastapi import get_scalar_api_reference

from src.config import settings
from src.routers import (
    healthz,
)
from src.utils import Logger
from src.utils.db_session_manager import sessionmanager
from src.utils.lifespans import Lifespans

logger = Logger.get_logger(suffix="app")


@asynccontextmanager
async def configure_db_connection(app: FastAPI):
    """
    Handles db disconect on shut down
    """
    yield
    if sessionmanager._engine is not None:
        await sessionmanager.close()


app = FastAPI(
    title="SRE API",
    description="Backend for SRE applications",
    version="0.1.0",
    lifespan=Lifespans(
        [
            configure_db_connection,
        ]
    ),
    docs_url=None,
    redoc_url=None,
)

try:
    sts = boto3.client("sts")
    ident = sts.get_caller_identity()
    logger.info("AWS caller: %s", ident["Arn"])
except Exception:
    logger.warning("AWS credentials not available")

origins = []
if settings.BASE_ENV != "main":
    origins.extend(
        [
            "http://localhost:3000",  # React default
            "http://localhost:8080",  # Vue default
            "http://127.0.0.1:3000",
            "http://127.0.0.1:8080",
        ]
    )
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/scalar", include_in_schema=False)
async def scalar_html():
    return get_scalar_api_reference(
        openapi_url="/openapi.json",
        title=app.title,
    )


app.include_router(healthz.router)
