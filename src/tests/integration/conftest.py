"""
Shared fixtures for integration tests.

Integration tests use real Azure services and database connections.
"""

from urllib.parse import quote_plus

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory

# Import settings
try:
    from config import settings
except ImportError:
    from utils.config import settings

try:
    from data.models.base import Base
except ImportError:
    Base = None


def run_migrations(connection):
    """Apply all alembic migrations to the test database."""
    if Base is None or settings is None:
        return

    config = Config("alembic.ini")
    config.set_main_option("script_location", "alembic")

    port = f":{settings.database.PORT}" if settings.database.PORT else ""
    password = getattr(settings.database, "PASSWORD", "")
    escaped_password = password.replace("%", "%%") if password else ""
    config.set_main_option(
        "sqlalchemy.url",
        f"postgresql+asyncpg://{settings.database.USER}:{escaped_password}@{settings.database.URL}{port}/{settings.database.NAME}",
    )

    script = ScriptDirectory.from_config(config)

    def upgrade(rev, context):
        return script._upgrade_revs("head", rev)

    context = MigrationContext.configure(
        connection, opts={"target_metadata": Base.metadata, "fn": upgrade}
    )

    with context.begin_transaction():
        with Operations.context(context):
            context.run_migrations()


@pytest_asyncio.fixture(scope="function")
async def test_engine():
    """Create a fresh engine for each test to avoid event loop issues."""
    port = f":{settings.database.PORT}" if settings.database.PORT else ""
    db_password = getattr(settings.database, "PASSWORD", "")
    password = quote_plus(db_password) if db_password else ""

    engine = create_async_engine(
        f"postgresql+asyncpg://{settings.database.USER}:{password}@{settings.database.URL}{port}/{settings.database.NAME}",
        pool_size=5,
        max_overflow=0,
        pool_pre_ping=True,
        echo=False,
    )

    yield engine

    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def setup_database(test_engine):
    """Run migrations using the test-specific engine."""
    if Base is None or settings is None:
        pytest.skip("Database models not available")

    async with test_engine.connect() as conn:
        await conn.run_sync(run_migrations)
        await conn.commit()

    yield


@pytest_asyncio.fixture(scope="function")
async def transactional_session(test_engine, setup_database):
    """Each test gets its own connection and transaction that always rolls back."""
    async with test_engine.connect() as conn:
        # Start a transaction that will be rolled back after the test
        trans = await conn.begin()

        try:
            session = AsyncSession(
                bind=conn,
                expire_on_commit=False,
                autoflush=False,
                join_transaction_mode="create_savepoint",
            )

            yield session

            await session.close()
        finally:
            # Always rollback to ensure test isolation
            # This undoes any commits made during the test
            if trans.is_active:
                await trans.rollback()


@pytest_asyncio.fixture
async def db_session(transactional_session: AsyncSession):
    """Alias for transactional_session - main fixture for database access."""
    yield transactional_session
