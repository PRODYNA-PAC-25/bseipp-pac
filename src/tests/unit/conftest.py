from contextlib import ExitStack
from urllib.parse import quote_plus

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, create_async_engine

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory

# Import optional dependencies - not all tests need the FastAPI app
try:
    from app import app as actual_app
except ImportError:
    actual_app = None

# Try multiple import paths for settings
settings = None
try:
    from config import settings
except ImportError:
    try:
        from utils.config import settings
    except ImportError:
        pass

try:
    from data.models.base import Base
except ImportError:
    try:
        from models import Base
    except ImportError:
        Base = None

try:
    from tools.database import get_db_session, sessionmanager
except ImportError:
    try:
        from utils.db_session_manager import get_db_session, sessionmanager
    except ImportError:
        get_db_session = None
        sessionmanager = None


@pytest.fixture(scope="session", autouse=True)
def set_test_settings():
    # Ensure testing config is loaded
    if settings and hasattr(settings, "configure"):
        settings.configure(FORCE_ENV_FOR_DYNACONF="testing")


@pytest.fixture()
def app():
    # Provide the FastAPI app for HTTP tests
    if actual_app is None:
        pytest.skip("FastAPI app not available")
    with ExitStack():
        yield actual_app


@pytest_asyncio.fixture
async def client(app):
    # HTTP client bound to the app
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac


def run_migrations(connection: AsyncConnection):
    # Apply all alembic migrations to the test database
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
async def setup_database(test_engine):
    # Run migrations using the test-specific engine instead of sessionmanager
    if Base is None or settings is None:
        pytest.skip("Database models not available")

    async with test_engine.connect() as conn:
        await conn.run_sync(run_migrations)
        await conn.commit()

    yield
    # Engine cleanup happens automatically via test_engine fixture


@pytest_asyncio.fixture(scope="function")
async def test_engine():
    """Create a fresh engine for each test to avoid event loop issues"""
    port = f":{settings.database.PORT}" if settings.database.PORT else ""
    db_password = getattr(settings.database, "PASSWORD", "")
    password = quote_plus(db_password) if db_password else ""

    engine = create_async_engine(
        f"postgresql+asyncpg://{settings.database.USER}:{password}@{settings.database.URL}{port}/{settings.database.NAME}",
        pool_size=5,
        max_overflow=0,
        pool_pre_ping=True,  # Test connections before using them
        echo=False,
    )

    yield engine

    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def transactional_session(test_engine, setup_database):
    """Each test gets its own connection and transaction"""
    # Create a connection from the test-specific engine
    async with test_engine.connect() as conn:
        # Begin a transaction
        async with conn.begin():
            # Create a session bound to this connection
            session = AsyncSession(
                bind=conn,
                expire_on_commit=False,
                autoflush=False,
                join_transaction_mode="create_savepoint",
            )

            try:
                yield session
            finally:
                await session.close()
                # Transaction will be rolled back automatically when exiting the context


@pytest_asyncio.fixture
async def db_session(transactional_session: AsyncSession):
    # Alias for transactional_session
    yield transactional_session


@pytest.fixture()
def session_override(app, db_session: AsyncSession):
    # Override FastAPI dependency for API tests
    if app is None or get_db_session is None:
        return

    async def get_db_session_override():
        yield db_session

    app.dependency_overrides[get_db_session] = get_db_session_override
    yield
    # Clean up
    app.dependency_overrides.clear()
