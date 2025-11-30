"""Integration tests for Playbook API endpoints."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from services.main import app
from utils.logging import Logger

logger = Logger.get_logger(suffix="test-playbook-api")


class TestPlaybookAPI:
    """Test Playbook API endpoints."""

    @pytest.fixture
    def client(self):
        """Create test client for FastAPI app."""
        return TestClient(app)

    def test_playbook_health(self, client):
        """Test playbook health endpoint."""
        logger.info("Testing playbook health endpoint...")

        response = client.get("/api/v1/playbook/health")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "playbook-generation"
        assert "agents" in data
        assert len(data["agents"]) == 3

        logger.info("✓ Playbook health endpoint working")

    @pytest.mark.asyncio
    async def test_generate_playbook_json_format(
        self, client, db_session: AsyncSession
    ):
        """Test playbook generation with JSON format.

        This test verifies:
        1. API accepts valid playbook generation request
        2. Orchestrator runs successfully
        3. Response includes execution plan, decomposition, and metadata
        4. All phases and tasks are present in structured format
        """
        logger.info("=" * 80)
        logger.info("TEST: Generate Playbook - JSON Format")
        logger.info("=" * 80)

        request_data = {
            "user_goal": "Create a simple Azure virtual machine for testing",
            "format": "json",
        }

        logger.info(f"Request: {request_data}")
        logger.info("Calling POST /api/v1/playbook/generate...")

        response = client.post("/api/v1/playbook/generate", json=request_data)

        logger.info(f"Response status: {response.status_code}")

        # Assert successful response
        assert response.status_code == 200, f"Failed with: {response.text}"

        data = response.json()

        # Assert response structure
        logger.info("Validating response structure...")
        assert "session_id" in data
        assert "trace_id" in data
        assert "execution_plan" in data
        assert "goal_decomposition" in data
        assert "metadata" in data
        assert "message" in data

        logger.info(f"  Session ID: {data['session_id']}")
        logger.info(f"  Trace ID: {data['trace_id']}")

        # Assert execution plan structure
        execution_plan = data["execution_plan"]
        assert "goal" in execution_plan
        assert "vendor" in execution_plan
        assert execution_plan["vendor"] == "azure"
        assert "execution_plan" in execution_plan
        assert "phases" in execution_plan["execution_plan"]

        num_phases = len(execution_plan["execution_plan"]["phases"])
        logger.info(f"  Phases: {num_phases}")

        # Assert goal decomposition structure
        goal_decomposition = data["goal_decomposition"]
        assert "vendor" in goal_decomposition
        assert "subtasks" in goal_decomposition

        num_subtasks = len(goal_decomposition["subtasks"])
        logger.info(f"  Subtasks: {num_subtasks}")

        # Assert metadata
        metadata = data["metadata"]
        assert "original_goal" in metadata
        assert "vendor" in metadata
        assert metadata["vendor"] == "azure"
        assert "num_subtasks" in metadata
        assert "num_playbooks" in metadata
        assert "num_phases" in metadata

        logger.info("✓ All assertions passed")
        logger.info("=" * 80)

    @pytest.mark.asyncio
    async def test_generate_playbook_markdown_format(
        self, client, db_session: AsyncSession
    ):
        """Test playbook generation with Markdown format.

        This test verifies:
        1. API accepts markdown format request
        2. Response includes markdown-formatted execution plan
        3. Markdown contains expected sections (phases, steps, commands)
        """
        logger.info("=" * 80)
        logger.info("TEST: Generate Playbook - Markdown Format")
        logger.info("=" * 80)

        request_data = {
            "user_goal": "Create a simple Azure virtual machine for testing",
            "format": "markdown",
        }

        logger.info(f"Request: {request_data}")
        logger.info("Calling POST /api/v1/playbook/generate...")

        response = client.post("/api/v1/playbook/generate", json=request_data)

        logger.info(f"Response status: {response.status_code}")

        # Assert successful response
        assert response.status_code == 200, f"Failed with: {response.text}"

        data = response.json()

        # Assert response structure
        logger.info("Validating response structure...")
        assert "session_id" in data
        assert "trace_id" in data
        assert "markdown" in data
        assert "metadata" in data
        assert "message" in data

        # Assert markdown content
        markdown = data["markdown"]
        assert isinstance(markdown, str)
        assert len(markdown) > 0

        logger.info(f"  Markdown length: {len(markdown)} chars")

        # Check for expected markdown sections
        assert "# " in markdown  # Has headings
        assert "## " in markdown  # Has subheadings
        assert "Phase" in markdown or "phase" in markdown  # Has phases
        assert "Step" in markdown or "step" in markdown  # Has steps

        logger.info("  ✓ Markdown contains expected sections")

        # Assert metadata
        metadata = data["metadata"]
        assert "original_goal" in metadata
        assert "vendor" in metadata
        assert metadata["vendor"] == "azure"

        logger.info("✓ All assertions passed")
        logger.info("=" * 80)

    def test_generate_playbook_validation_error(self, client):
        """Test playbook generation with invalid input.

        This test verifies:
        1. API rejects requests with invalid user_goal
        2. Proper error response is returned
        """
        logger.info("=" * 80)
        logger.info("TEST: Generate Playbook - Validation Error")
        logger.info("=" * 80)

        # Too short user_goal
        request_data = {
            "user_goal": "short",  # Less than 10 characters
            "format": "json",
        }

        logger.info(f"Request: {request_data}")
        logger.info("Calling POST /api/v1/playbook/generate...")

        response = client.post("/api/v1/playbook/generate", json=request_data)

        logger.info(f"Response status: {response.status_code}")

        # Should return 422 Unprocessable Entity (Pydantic validation)
        assert response.status_code == 422

        data = response.json()
        logger.info(f"Error response: {data}")

        # Check error structure
        assert "detail" in data
        # Pydantic validation returns validation errors in detail array

        logger.info("✓ Validation error handled correctly")
        logger.info("=" * 80)

    def test_generate_playbook_invalid_format(self, client):
        """Test playbook generation with invalid format parameter.

        This test verifies:
        1. API rejects requests with invalid format
        2. Proper validation error is returned
        """
        logger.info("=" * 80)
        logger.info("TEST: Generate Playbook - Invalid Format")
        logger.info("=" * 80)

        request_data = {
            "user_goal": "Create a simple Azure virtual machine for testing",
            "format": "xml",  # Invalid format
        }

        logger.info(f"Request: {request_data}")
        logger.info("Calling POST /api/v1/playbook/generate...")

        response = client.post("/api/v1/playbook/generate", json=request_data)

        logger.info(f"Response status: {response.status_code}")

        # Should return 422 Unprocessable Entity (Pydantic validation)
        assert response.status_code == 422

        data = response.json()
        logger.info(f"Error response: {data}")

        assert "detail" in data

        logger.info("✓ Invalid format rejected correctly")
        logger.info("=" * 80)

    def test_root_endpoint(self, client):
        """Test root endpoint returns API information."""
        logger.info("Testing root endpoint...")

        response = client.get("/")

        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Document Assistant API"
        assert data["version"] == "0.1.0"
        assert "/docs" in data["docs"]

        logger.info("✓ Root endpoint working")

    def test_api_docs_available(self, client):
        """Test that API documentation is available."""
        logger.info("Testing API docs availability...")

        response = client.get("/docs")
        assert response.status_code == 200

        logger.info("✓ API docs available at /docs")
