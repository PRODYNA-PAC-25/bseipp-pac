"""
Custom exception classes for the application.

These exceptions provide structured error handling throughout the application.
"""

from typing import Union

from pydantic import BaseModel


class BaseAppException(Exception):
    """Base exception class for the application."""

    pass


class NotFoundException(BaseAppException):
    """Exception raised when an entity is not found."""

    entity: str
    entity_id: Union[int, str]

    def __init__(self, entity: str, entity_id: Union[int, str]):
        self.message = f"{entity} with ID {entity_id} not found."
        self.entity = entity
        self.entity_id = entity_id
        super().__init__(self.message)


class IntegrityException(BaseAppException):
    """Exception raised for integrity issues, such as duplicate entries."""

    def __init__(self, detail: str = "Integrity constraint violated."):
        self.message = detail
        super().__init__(self.message)


class DuplicateEntryException(BaseAppException):
    """Exception raised for duplicate entries."""

    def __init__(self, detail: str = "Duplicate entry error."):
        self.message = detail
        super().__init__(self.message)


class PreconditionFailedException(BaseAppException):
    """Exception raised when a precondition for an operation is not met."""

    def __init__(self, detail: str = "Precondition failed."):
        self.message = detail
        super().__init__(self.message)


class ValidationException(BaseAppException):
    """Exception raised for validation errors."""

    def __init__(self, detail: str = "Validation error."):
        self.message = detail
        super().__init__(self.message)


class AuthorizationException(BaseAppException):
    """Exception raised for authorization errors."""

    def __init__(self, detail: str = "Authorization error."):
        self.message = detail
        super().__init__(self.message)


class BaseHTTPException(BaseModel):
    detail: str


class ServiceIntegrationException(Exception):
    """
    Base exception for errors that occur during integration with external services.
    """

    def __init__(
        self,
        service_name: str,
        operation: str = None,
        parameters: any = None,
        response=None,
        original_error: Exception = None,
        message=None,
    ):
        self.service_name = service_name
        self.operation = operation
        self.parameters = parameters
        self.response = response
        self.original_error = original_error

        if not message:
            message = f"Integration error with {service_name}"
            if operation:
                message += f" during {operation}"
            if original_error:
                message += f": {str(original_error)}"

        self.message = message
        super().__init__(self.message)

    def __str__(self):
        """Format the error with all available context for logs/debugging"""
        details = [self.message]

        if self.parameters:
            details.append(f"Parameters: {self.parameters}")

        if self.response:
            details.append(f"Response: {self.response}")

        if self.original_error:
            details.append(
                f"Original error: {type(self.original_error).__name__}: {str(self.original_error)}"
            )

        return "\n".join(details)


# New exceptions for document assistant
class ScrapingException(ServiceIntegrationException):
    """Exception raised when web scraping fails."""

    pass


class EmbeddingException(ServiceIntegrationException):
    """Exception raised when embedding generation fails."""

    pass


class LLMException(ServiceIntegrationException):
    """Exception raised when LLM API calls fail."""

    pass


class VectorSearchException(ServiceIntegrationException):
    """Exception raised when vector search fails."""

    pass
