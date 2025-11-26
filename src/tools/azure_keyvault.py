"""
Azure Key Vault client for secure secrets management.

This module provides access to secrets stored in Azure Key Vault,
ensuring no credentials are hardcoded in the application.
"""

from typing import Optional

from azure.identity import DefaultAzureCredential
from azure.keyvault.secrets import SecretClient

from src.utils.logging import Logger
from src.utils.exceptions import ServiceIntegrationException

logger = Logger.get_logger(suffix="azure_keyvault")


class AzureKeyVaultClient:
    """
    Client for Azure Key Vault operations.

    Retrieves secrets like database passwords, API keys, and connection strings
    from Azure Key Vault instead of storing them in code or config files.
    """

    def __init__(self, vault_url: Optional[str] = None):
        """
        Initialize Azure Key Vault client.

        Args:
            vault_url: Key Vault URL (e.g., https://your-vault.vault.azure.net/)
                      If None, reads from AZURE_KEY_VAULT_URL environment variable

        Uses DefaultAzureCredential which supports:
        - Managed Identity (in production on Azure)
        - Azure CLI (local development)
        - Environment variables
        """
        if vault_url is None:
            import os

            vault_url = os.getenv("AZURE_KEY_VAULT_URL")

        if not vault_url:
            raise ValueError(
                "Azure Key Vault URL not configured. "
                "Set AZURE_KEY_VAULT_URL environment variable."
            )

        self.vault_url = vault_url
        self.credential = DefaultAzureCredential()
        self.client = SecretClient(vault_url=vault_url, credential=self.credential)

        logger.info(f"Initialized Azure Key Vault client for: {vault_url}")

    def get_secret(self, secret_name: str) -> str:
        """
        Retrieve a secret from Key Vault.

        Args:
            secret_name: Name of the secret in Key Vault

        Returns:
            str: Secret value

        Raises:
            ServiceIntegrationException: If retrieval fails
        """
        try:
            secret = self.client.get_secret(secret_name)
            logger.debug(f"Retrieved secret: {secret_name}")
            return secret.value

        except Exception as e:
            logger.error(f"Failed to retrieve secret {secret_name}: {str(e)}")
            raise ServiceIntegrationException(
                service_name="Azure Key Vault",
                operation="get_secret",
                parameters={"secret_name": secret_name},
                original_error=e,
            )

    def set_secret(self, secret_name: str, secret_value: str) -> None:
        """
        Store a secret in Key Vault.

        Args:
            secret_name: Name of the secret
            secret_value: Value to store

        Raises:
            ServiceIntegrationException: If storage fails
        """
        try:
            self.client.set_secret(secret_name, secret_value)
            logger.info(f"Stored secret: {secret_name}")

        except Exception as e:
            logger.error(f"Failed to store secret {secret_name}: {str(e)}")
            raise ServiceIntegrationException(
                service_name="Azure Key Vault",
                operation="set_secret",
                parameters={"secret_name": secret_name},
                original_error=e,
            )


# Global client instance
_client: Optional[AzureKeyVaultClient] = None


def get_azure_keyvault_client(vault_url: Optional[str] = None) -> AzureKeyVaultClient:
    """
    Get the global Azure Key Vault client instance.

    Args:
        vault_url: Optional Key Vault URL

    Returns:
        AzureKeyVaultClient: Singleton client instance
    """
    global _client
    if _client is None:
        _client = AzureKeyVaultClient(vault_url=vault_url)
    return _client
