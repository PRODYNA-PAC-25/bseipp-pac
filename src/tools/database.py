"""
Database session manager for PostgreSQL using SQLAlchemy async.

This module provides database session management with connection pooling
for Azure Database for PostgreSQL.
"""

import contextlib
from typing import Any, AsyncIterator
from urllib.parse import quote_plus

from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.utils.config import settings
from src.utils.logging import Logger

logger = Logger.get_logger(suffix="database")


class DatabaseSessionManager:
    """
    Manages database connections and sessions using SQLAlchemy async.

    Provides context managers for connections and sessions with proper
    cleanup and error handling.
    """

    def __init__(self, host: str, engine_kwargs: dict[str, Any] = {}):
        self.host = host
        self._engine = create_async_engine(host, **engine_kwargs)
        self._sessionmaker = async_sessionmaker(autocommit=False, bind=self._engine)

    async def close(self):
        """Close the database engine and clean up resources."""
        if self._engine is None:
            raise Exception("DatabaseSessionManager is not initialized")
        await self._engine.dispose()

        self._engine = None
        self._sessionmaker = None

    @contextlib.asynccontextmanager
    async def connect(self) -> AsyncIterator[AsyncConnection]:
        """
        Context manager for database connections.

        Yields:
            AsyncConnection: Database connection

        Raises:
            Exception: If DatabaseSessionManager is not initialized
        """
        if self._engine is None:
            raise Exception("DatabaseSessionManager is not initialized")

        async with self._engine.begin() as connection:
            try:
                yield connection
            except Exception:
                await connection.rollback()
                raise

    @contextlib.asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """
        Context manager for database sessions.

        Yields:
            AsyncSession: Database session

        Raises:
            Exception: If DatabaseSessionManager is not initialized
        """
        if self._sessionmaker is None:
            raise Exception("DatabaseSessionManager is not initialized")

        session = self._sessionmaker()
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# Initialize the global session manager
# In production, these values come from Azure Key Vault via settings
def get_database_url() -> str:
    """
    Construct database URL from settings.

    For Azure PostgreSQL, the URL format is:
    postgresql+asyncpg://username:password@server.postgres.database.azure.com:5432/dbname
    """
    # Try to get from settings.toml structure first
    db_user = settings.get("database.USER") or settings.get("DATABASE_USER", "admin")
    db_password = settings.get("database.PASSWORD") or settings.get(
        "DATABASE_PASSWORD", ""
    )
    db_host = settings.get("database.URL") or settings.get("DATABASE_HOST", "localhost")
    db_port = settings.get("database.PORT") or settings.get("DATABASE_PORT", 5432)
    db_name = settings.get("database.NAME") or settings.get("DATABASE_NAME", "pac")

    # URL encode the password to handle special characters
    password = quote_plus(db_password) if db_password else ""

    url = f"postgresql+asyncpg://{db_user}:{password}@{db_host}:{db_port}/{db_name}"

    logger.info(f"Connecting to database at {db_host}:{db_port}/{db_name}")

    return url


# Global session manager instance
sessionmanager = DatabaseSessionManager(
    get_database_url(),
    engine_kwargs={
        "pool_size": 20,  # Connection pool size
        "max_overflow": 10,  # Additional connections beyond pool_size
        "pool_recycle": 3600,  # Recycle connections after 1 hour
        "pool_pre_ping": True,  # Verify connections before using
    },
)


async def get_db_session():
    """
    Dependency function for FastAPI to inject database sessions.

    Usage in FastAPI:
        @app.get("/items")
        async def get_items(db: AsyncSession = Depends(get_db_session)):
            # use db session
            pass
    """
    async with sessionmanager.session() as session:
        yield session


@contextlib.asynccontextmanager
async def get_db_session_ctx():
    """
    Context manager for getting database sessions outside of FastAPI.

    Usage:
        async with get_db_session_ctx() as session:
            # use session
            pass
    """
    async with sessionmanager.session() as session:
        yield session
