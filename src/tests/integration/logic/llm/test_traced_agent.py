"""Integration tests for TracedAgent with Azure OpenAI."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from logic.llm.traced_agent import TracedAgent, AgentDeps
from utils.config import settings


@pytest.mark.asyncio
class TestTracedAgentIntegration:
    """Integration tests for TracedAgent with real Azure OpenAI calls."""

    async def test_traced_agent_ping_pong(self, db_session: AsyncSession):
        """Test that TracedAgent can respond to ping with pong."""
        # Create agent using TEST_PROMPT from Langfuse
        agent = TracedAgent(
            prompt_name=settings.langfuse.prompts.TEST_PROMPT,
            enable_langfuse=True,
        )

        # Prepare dependencies
        deps = AgentDeps(db_session=db_session)

        # Run ping test
        result = await agent.call_and_log_run(
            user_input="ping",
            span_name="test_ping_pong",
            metadata={"test": "ping_pong"},
        )

        # Verify response is pong
        assert result is not None
        assert result.output is not None
        assert "pong" in result.output.lower()
