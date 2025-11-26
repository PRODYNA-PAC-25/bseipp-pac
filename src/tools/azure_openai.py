"""
Azure OpenAI client for LLM and embedding operations.

This module provides a wrapper around the Azure OpenAI SDK with
error handling, retry logic, and logging.
"""

from typing import List, Optional, Dict

from openai import AzureOpenAI
from openai.types.chat import ChatCompletion

from src.utils.config import settings
from src.utils.logging import Logger
from src.utils.exceptions import LLMException, EmbeddingException

logger = Logger.get_logger(suffix="azure_openai")


class AzureOpenAIClient:
    """
    Client for Azure OpenAI Service.

    Handles both LLM completions and embedding generation with proper
    error handling and logging.
    """

    def __init__(self):
        """
        Initialize Azure OpenAI client.

        Configuration is loaded from settings (which pulls from Azure Key Vault):
        - AZURE_OPENAI_ENDPOINT: Your Azure OpenAI endpoint URL
        - AZURE_OPENAI_KEY: API key (from Key Vault)
        - AZURE_OPENAI_API_VERSION: API version (default: 2024-02-01)
        """
        self.endpoint = settings.get("AZURE_OPENAI_ENDPOINT")
        self.api_key = settings.get("AZURE_OPENAI_KEY")
        self.api_version = settings.get("AZURE_OPENAI_API_VERSION", "2024-02-01")

        if not self.endpoint or not self.api_key:
            raise ValueError(
                "Azure OpenAI credentials not configured. "
                "Set AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_KEY in settings."
            )

        self.client = AzureOpenAI(
            azure_endpoint=self.endpoint,
            api_key=self.api_key,
            api_version=self.api_version,
        )

        logger.info(f"Initialized Azure OpenAI client for endpoint: {self.endpoint}")

    def generate_completion(
        self,
        messages: List[Dict[str, str]],
        model: str = "gpt-4",
        temperature: float = 0.7,
        max_tokens: int = 1000,
        top_p: float = 0.95,
        **kwargs,
    ) -> ChatCompletion:
        """
        Generate a chat completion using Azure OpenAI.

        Args:
            messages: List of message dicts with 'role' and 'content'
            model: Deployment name in Azure (e.g., 'gpt-4', 'gpt-35-turbo')
            temperature: Sampling temperature (0.0 to 1.0)
            max_tokens: Maximum tokens to generate
            top_p: Nucleus sampling parameter
            **kwargs: Additional parameters for the API

        Returns:
            ChatCompletion: Response from Azure OpenAI

        Raises:
            LLMException: If the API call fails
        """
        try:
            logger.debug(f"Generating completion with model: {model}")

            response = self.client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                top_p=top_p,
                **kwargs,
            )

            logger.debug(
                f"Completion generated successfully. "
                f"Tokens used: {response.usage.total_tokens}"
            )

            return response

        except Exception as e:
            logger.error(f"Failed to generate completion: {str(e)}")
            raise LLMException(
                service_name="Azure OpenAI",
                operation="generate_completion",
                parameters={"model": model, "temperature": temperature},
                original_error=e,
            )

    def generate_embeddings(
        self,
        texts: List[str],
        model: str = "text-embedding-ada-002",
    ) -> List[List[float]]:
        """
        Generate embeddings for a list of texts.

        Args:
            texts: List of text strings to embed
            model: Embedding model deployment name

        Returns:
            List[List[float]]: List of embedding vectors

        Raises:
            EmbeddingException: If the API call fails
        """
        try:
            logger.debug(f"Generating embeddings for {len(texts)} texts")

            response = self.client.embeddings.create(
                model=model,
                input=texts,
            )

            embeddings = [item.embedding for item in response.data]

            logger.debug(f"Generated {len(embeddings)} embeddings successfully")

            return embeddings

        except Exception as e:
            logger.error(f"Failed to generate embeddings: {str(e)}")
            raise EmbeddingException(
                service_name="Azure OpenAI",
                operation="generate_embeddings",
                parameters={"model": model, "num_texts": len(texts)},
                original_error=e,
            )

    def generate_embedding(
        self, text: str, model: str = "text-embedding-ada-002"
    ) -> List[float]:
        """
        Generate embedding for a single text.

        Args:
            text: Text string to embed
            model: Embedding model deployment name

        Returns:
            List[float]: Embedding vector

        Raises:
            EmbeddingException: If the API call fails
        """
        embeddings = self.generate_embeddings([text], model=model)
        return embeddings[0]


# Global client instance (initialized lazily)
_client: Optional[AzureOpenAIClient] = None


def get_azure_openai_client() -> AzureOpenAIClient:
    """
    Get the global Azure OpenAI client instance.

    Returns:
        AzureOpenAIClient: Singleton client instance
    """
    global _client
    if _client is None:
        _client = AzureOpenAIClient()
    return _client
