from dataclasses import dataclass
from functools import update_wrapper
from typing import Any, Callable, Literal, ParamSpec, TypeVar, Union
from uuid import uuid4

import httpx
from langfuse import Langfuse
from openai import AsyncAzureOpenAI
from pydantic_ai import Agent
from pydantic_ai.agent import AgentRunResult
from pydantic_ai.messages import ModelRequest, UserContent, UserPromptPart
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.output import OutputSpec
from pydantic_ai.providers.openai import OpenAIProvider
from sqlalchemy.ext.asyncio import AsyncSession

from utils.config import settings
from utils.logging import Logger

logger = Logger.get_logger("llm-client")

T = TypeVar("T")
P = ParamSpec("P")


def inherit_signature_from(
    original: Callable[P, T],
) -> Callable[[Callable[..., T]], Callable[P, T]]:
    """Add the signature of one function to the signature of another."""

    def wrapper(f: Callable[..., T]) -> Callable[P, T]:
        return update_wrapper(f, original)

    return wrapper


class LangfuseClient:
    _langfuse: Langfuse | None = None

    @staticmethod
    def _create_client() -> Langfuse:
        try:
            return Langfuse(
                public_key=settings.langfuse.PUBLIC_KEY,
                secret_key=settings.langfuse.SECRET_KEY,
                host=settings.langfuse.HOST_URL,
                environment=settings.langfuse.ENVIRONMENT,
            )
        except Exception as e:
            logger.error(f"Failed to create Langfuse client: {e}")
            raise RuntimeError(f"Langfuse client creation failed: {e}") from e

    @classmethod
    def get_client(cls) -> Langfuse:
        if cls._langfuse is None:
            cls._langfuse = cls._create_client()
        return cls._langfuse


@dataclass
class AgentDeps:
    """Dependencies passed to the Agent for tool calls."""

    db_session: AsyncSession


class TracedAgent(Agent):
    @inherit_signature_from(Agent.__init__)
    def __init__(
        self,
        prompt_name: str,
        *,
        enable_langfuse: bool = True,
        output_type: OutputSpec = str,
        model_provider: Literal["azure_openai"] = "azure_openai",
        model_deployment: str | None = None,  # Override for multi-model routing
        trace_name: str | None = None,
        prompt_version: str | None = None,
        prompt_label: str | None = None,
        system_prompt_override: str | None = None,
        template_vars: dict[str, Any] | None = None,
        **agent_kwargs,
    ) -> None:
        if not prompt_name or not prompt_name.strip():
            raise ValueError("prompt_name is required")

        self.prompt_name = prompt_name.strip()
        self.enable_langfuse = enable_langfuse
        self.trace_name = trace_name or f"{self.prompt_name}_{uuid4()}"
        self.prompt_version = prompt_version or settings.get("langfuse.DEFAULT_VERSION")
        self.prompt_label = prompt_label or settings.get("langfuse.DEFAULT_LABEL")

        if self.prompt_version and self.prompt_label:
            raise ValueError(
                "Only set either prompt_version or prompt_label, never both"
            )

        self.system_prompt_override = system_prompt_override
        self.template_vars = template_vars or {}
        self._output_type = output_type  # Store for schema generation

        # Generate schema documentation dynamically
        schema_docs = self._generate_schema_docs_static(output_type)
        if schema_docs:
            self.template_vars.setdefault("output_schema", schema_docs)

        # Resolve prompt and model
        self._resolved_system_prompt = self._resolve_system_prompt(
            self.system_prompt_override,
            self.prompt_version,
            self.prompt_label,
            self.template_vars,
        )
        model = self._create_model(
            model_provider=model_provider, model_deployment=model_deployment
        )

        super().__init__(
            model=model,
            system_prompt=self._resolved_system_prompt,
            output_type=output_type,
            name=self.trace_name,
            deps_type=AgentDeps,
            instrument=True,
            **agent_kwargs,
        )

    @property
    def prompt(self) -> str:
        return self._resolved_system_prompt

    async def call_and_log_run(
        self,
        user_input: Union[str, list, UserContent],  # now accepts multimodal
        span_name: str | None = None,
        metadata: dict[str, Any] | None = None,
        trace_id: str | None = None,
    ) -> AgentRunResult[Any]:
        langfuse_client = LangfuseClient.get_client()
        if not span_name:
            span_name = str(uuid4())

        # Use provided trace_id for multi-agent workflows, or create new one
        session_id = trace_id or str(uuid4())
        langfuse_client.update_current_trace(session_id=session_id, metadata=metadata)

        # Pass through as-is: strings, mixed lists, or UserContent (media)
        payload = user_input

        result = await self.run(payload)

        input_text = self._extract_prompt_from_result(result)
        langfuse_client.update_current_trace(input=input_text, output=result.output)
        return result

    @staticmethod
    def _create_model(
        model_provider: Literal["azure_openai"] = "azure_openai",
        model_deployment: str | None = None,
    ):
        if model_provider == "azure_openai":
            # Use override deployment or default from settings
            chat_deployment = model_deployment or settings.azure_openai.chat_deployment

            client = AsyncAzureOpenAI(
                azure_endpoint=settings.azure_openai.endpoint,
                api_version=settings.azure_openai.api_version,
                api_key=settings.AZURE_OPENAI_KEY,
                max_retries=5,  # Retry up to 5 times on rate limits (429 errors)
                timeout=httpx.Timeout(
                    60.0, connect=10.0
                ),  # 60s total, 10s connect timeout
                http_client=httpx.AsyncClient(
                    limits=httpx.Limits(
                        max_connections=10,  # Max concurrent connections
                        max_keepalive_connections=5,  # Keep-alive pool size
                    )
                ),
            )

            logger.debug(f"Using Azure OpenAI deployment: {chat_deployment}")

            return OpenAIChatModel(
                chat_deployment,
                provider=OpenAIProvider(openai_client=client),
            )
        raise ValueError(f"Unsupported model_provider: {model_provider}")

    def _resolve_system_prompt(
        self,
        system_prompt: str | None,
        prompt_version: str | None,
        prompt_label: str | None,
        template_vars: dict[str, Any],
    ) -> str:
        if system_prompt is not None:
            return system_prompt

        if not self.enable_langfuse:
            raise ValueError("system_prompt required when enable_langfuse=False")

        langfuse_client = LangfuseClient.get_client()
        prompt_data = langfuse_client.get_prompt(
            self.prompt_name, version=prompt_version, label=prompt_label
        )
        logger.debug(f"Loaded prompt '{self.prompt_name}' from Langfuse")

        # Log prompt details to verify content
        has_output_schema = "{{output_schema}}" in prompt_data.prompt
        logger.info(
            f"Prompt '{self.prompt_name}' - has {{{{output_schema}}}} placeholder: {has_output_schema}"
        )
        if prompt_data.config:
            logger.debug(f"Prompt config: {prompt_data.config}")

        compiled_prompt = prompt_data.compile(**template_vars)
        logger.debug(f"Compiled prompt length: {len(compiled_prompt)} chars")

        return compiled_prompt

    @staticmethod
    def _extract_prompt_from_result(result) -> str | None:
        """
        Gets the most recent user's prompt text from the result's new messages.
        """
        for message in result.new_messages():
            if isinstance(message, ModelRequest):
                for part in message.parts:
                    if isinstance(part, UserPromptPart):
                        return part.content
        return None

    @staticmethod
    def _generate_schema_docs_static(output_type: OutputSpec) -> str:
        """
        Generate schema documentation from Pydantic model.
        Simply returns the JSON schema formatted as markdown.
        """
        from pydantic import BaseModel
        import json

        if output_type is None or output_type is str:
            return ""

        # Check if it's a Pydantic model
        if not (isinstance(output_type, type) and issubclass(output_type, BaseModel)):
            return ""

        # Get JSON schema - that's it!
        schema = output_type.model_json_schema()

        return json.dumps(schema, indent=2)
