"""
Pytest configuration for scraping tests.

This conftest overrides the parent conftest to avoid importing
non-existent modules that aren't needed for unit tests.
"""

import pytest

# Override parent fixtures that require database/app setup
# These tests don't need database or FastAPI app


@pytest.fixture(scope="session", autouse=True)
def set_test_settings():
    """Override parent fixture - no settings needed for these tests."""
    pass


@pytest.fixture
def app():
    """Override parent fixture - no app needed for these tests."""
    return None


@pytest.fixture
async def setup_database():
    """Override parent fixture - no database needed for these tests."""
    pass


@pytest.fixture
def session_override():
    """Override parent fixture - no session override needed for these tests."""
    pass
