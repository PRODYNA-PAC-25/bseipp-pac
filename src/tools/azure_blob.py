"""
Azure Blob Storage client for storing raw documents.

This module provides a wrapper for uploading, downloading, and managing
documents in Azure Blob Storage.
"""

from typing import Optional, List

from azure.storage.blob import BlobServiceClient

from src.utils.config import settings
from src.utils.logging import Logger
from src.utils.exceptions import ServiceIntegrationException

logger = Logger.get_logger(suffix="azure_blob")


class AzureBlobClient:
    """
    Client for Azure Blob Storage operations.

    Used to store raw documents, versioned content, and backup data.
    """

    def __init__(self, container_name: str = "documents"):
        """
        Initialize Azure Blob Storage client.

        Args:
            container_name: Name of the blob container

        Configuration from settings:
        - AZURE_STORAGE_CONNECTION_STRING: Connection string (from Key Vault)
        """
        self.connection_string = settings.get("AZURE_STORAGE_CONNECTION_STRING")
        self.container_name = container_name

        if not self.connection_string:
            raise ValueError(
                "Azure Storage connection string not configured. "
                "Set AZURE_STORAGE_CONNECTION_STRING in settings."
            )

        self.blob_service_client = BlobServiceClient.from_connection_string(
            self.connection_string
        )
        self.container_client = self.blob_service_client.get_container_client(
            self.container_name
        )

        # Create container if it doesn't exist
        try:
            self.container_client.create_container()
            logger.info(f"Created blob container: {self.container_name}")
        except Exception:
            logger.debug(f"Container {self.container_name} already exists")

    def upload_blob(self, blob_name: str, data: bytes, overwrite: bool = True) -> str:
        """
        Upload data to blob storage.

        Args:
            blob_name: Name/path of the blob
            data: Byte data to upload
            overwrite: Whether to overwrite existing blob

        Returns:
            str: Blob URL

        Raises:
            ServiceIntegrationException: If upload fails
        """
        try:
            blob_client = self.container_client.get_blob_client(blob_name)
            blob_client.upload_blob(data, overwrite=overwrite)

            logger.info(f"Uploaded blob: {blob_name}")
            return blob_client.url

        except Exception as e:
            logger.error(f"Failed to upload blob {blob_name}: {str(e)}")
            raise ServiceIntegrationException(
                service_name="Azure Blob Storage",
                operation="upload_blob",
                parameters={"blob_name": blob_name},
                original_error=e,
            )

    def download_blob(self, blob_name: str) -> bytes:
        """
        Download blob data.

        Args:
            blob_name: Name/path of the blob

        Returns:
            bytes: Blob content

        Raises:
            ServiceIntegrationException: If download fails
        """
        try:
            blob_client = self.container_client.get_blob_client(blob_name)
            download_stream = blob_client.download_blob()
            data = download_stream.readall()

            logger.debug(f"Downloaded blob: {blob_name}")
            return data

        except Exception as e:
            logger.error(f"Failed to download blob {blob_name}: {str(e)}")
            raise ServiceIntegrationException(
                service_name="Azure Blob Storage",
                operation="download_blob",
                parameters={"blob_name": blob_name},
                original_error=e,
            )

    def delete_blob(self, blob_name: str) -> None:
        """
        Delete a blob.

        Args:
            blob_name: Name/path of the blob

        Raises:
            ServiceIntegrationException: If deletion fails
        """
        try:
            blob_client = self.container_client.get_blob_client(blob_name)
            blob_client.delete_blob()

            logger.info(f"Deleted blob: {blob_name}")

        except Exception as e:
            logger.error(f"Failed to delete blob {blob_name}: {str(e)}")
            raise ServiceIntegrationException(
                service_name="Azure Blob Storage",
                operation="delete_blob",
                parameters={"blob_name": blob_name},
                original_error=e,
            )

    def list_blobs(self, prefix: Optional[str] = None) -> List[str]:
        """
        List blobs in the container.

        Args:
            prefix: Optional prefix to filter blobs

        Returns:
            List[str]: List of blob names

        Raises:
            ServiceIntegrationException: If listing fails
        """
        try:
            blobs = self.container_client.list_blobs(name_starts_with=prefix)
            blob_names = [blob.name for blob in blobs]

            logger.debug(f"Listed {len(blob_names)} blobs with prefix: {prefix}")
            return blob_names

        except Exception as e:
            logger.error(f"Failed to list blobs: {str(e)}")
            raise ServiceIntegrationException(
                service_name="Azure Blob Storage",
                operation="list_blobs",
                parameters={"prefix": prefix},
                original_error=e,
            )


# Global client instance
_client: Optional[AzureBlobClient] = None


def get_azure_blob_client(container_name: str = "documents") -> AzureBlobClient:
    """
    Get the global Azure Blob Storage client instance.

    Args:
        container_name: Name of the blob container

    Returns:
        AzureBlobClient: Singleton client instance
    """
    global _client
    if _client is None or _client.container_name != container_name:
        _client = AzureBlobClient(container_name=container_name)
    return _client
