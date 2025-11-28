import contextlib
from typing import Any, AsyncIterator
from urllib.parse import quote_plus

from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from utils.config import settings
import logging

logger = logging.getLogger(__name__)


class DatabaseSessionManager:
    def __init__(self, host: str, engine_kwargs: dict[str, Any] = {}):
        self.host = host
        self._engine = create_async_engine(host, **engine_kwargs)
        self._sessionmaker = async_sessionmaker(autocommit=False, bind=self._engine)

    async def close(self):
        if self._engine is None:
            raise Exception("DatabaseSessionManager is not initialized")
        await self._engine.dispose()

        self._engine = None
        self._sessionmaker = None

    @contextlib.asynccontextmanager
    async def connect(self) -> AsyncIterator[AsyncConnection]:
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


port = f":{settings.database.PORT}" if settings.database.PORT else ""
password = getattr(settings.database, "PASSWORD", "")
if password:
    password = quote_plus(password)
    db_url = f"postgresql+asyncpg://{settings.database.USER}:{password}@{settings.database.URL}{port}/{settings.database.NAME}"
    logger.info(
        f"Connecting to database at {settings.database.URL}{port}/{settings.database.NAME} with password"
    )
else:
    db_url = f"postgresql+asyncpg://{settings.database.USER}@{settings.database.URL}{port}/{settings.database.NAME}"
    logger.info(
        f"Connecting to database at {settings.database.URL}{port}/{settings.database.NAME} without password"
    )

sessionmanager = DatabaseSessionManager(
    db_url,
    engine_kwargs={
        "pool_size": 50,
        "max_overflow": 10,
        "pool_recycle": 120,
        "pool_timeout": 120,  # Increase timeout for connection acquisition
        "pool_pre_ping": True,  # Verify connections before use
    },
)


async def get_db_session():
    async with sessionmanager.session() as session:
        yield session


@contextlib.asynccontextmanager
async def get_db_session_ctx():
    async with sessionmanager.session() as session:
        yield session
