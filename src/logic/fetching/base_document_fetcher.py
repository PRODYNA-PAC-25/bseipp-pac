"""
Base abstract class for document fetchers.

This module provides an abstract base class for fetching documents from various sources.
It mirrors the BaseScr aper interface but is designed for API-based fetching rather than
web scraping.
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
from pathlib import Path
import re
import logging

logger = logging.getLogger(__name__)


class DocumentFetchResult:
    """
    Result of fetching a single document.

    Attributes:
        url: Unique identifier/URL for the document
        title: Document title
        content: Raw document content (Markdown, HTML, or text)
        content_type: Type of content ("markdown", "html", "text")
        metadata: Additional metadata about the document
        git_sha: Git SHA if fetched from Git (optional)
        success: Whether fetch was successful
        error: Error message if fetch failed
    """

    def __init__(
        self,
        url: str,
        title: str,
        content: str,
        content_type: str = "markdown",
        metadata: Optional[Dict[str, Any]] = None,
        git_sha: Optional[str] = None,
        success: bool = True,
        error: Optional[str] = None,
    ):
        self.url = url
        self.title = title
        self.content = content
        self.content_type = content_type
        self.metadata = metadata or {}
        self.git_sha = git_sha
        self.success = success
        self.error = error

    def __repr__(self) -> str:
        status = "success" if self.success else f"failed: {self.error}"
        return f"<DocumentFetchResult(url={self.url}, status={status})>"


class BaseDocumentFetcher(ABC):
    """
    Abstract base class for document fetchers.

    Document fetchers retrieve documents from external sources via APIs
    or other non-scraping methods. Examples: GitHub API, AWS docs API, etc.

    Subclasses must implement:
    - fetch_documents(): Fetch multiple documents
    - fetch_single_document(): Fetch a single document by identifier
    """

    def __init__(self, source_name: str):
        """
        Initialize the fetcher.

        Args:
            source_name: Name of the source (e.g., "azure", "aws")
        """
        self.source_name = source_name
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")

    @abstractmethod
    def fetch_documents(
        self, limit: Optional[int] = None, **kwargs
    ) -> List[DocumentFetchResult]:
        """
        Fetch multiple documents from the source.

        Args:
            limit: Maximum number of documents to fetch (None for all)
            **kwargs: Additional source-specific parameters

        Returns:
            List of DocumentFetchResult objects

        Raises:
            Exception: If fetching fails catastrophically
        """
        pass

    @abstractmethod
    def fetch_single_document(self, document_id: str, **kwargs) -> DocumentFetchResult:
        """
        Fetch a single document by its identifier.

        Args:
            document_id: Unique identifier for the document (e.g., file path, URL)
            **kwargs: Additional source-specific parameters

        Returns:
            DocumentFetchResult object

        Raises:
            Exception: If document not found or fetch fails
        """
        pass

    def get_source_info(self) -> Dict[str, Any]:
        """
        Get information about this document source.

        Returns:
            Dictionary with source metadata
        """
        return {
            "source_name": self.source_name,
            "fetcher_class": self.__class__.__name__,
        }

    def validate_result(self, result: DocumentFetchResult) -> bool:
        """
        Validate a fetch result.

        Args:
            result: DocumentFetchResult to validate

        Returns:
            True if valid, False otherwise
        """
        if not result.success:
            self.logger.warning(f"Fetch failed for {result.url}: {result.error}")
            return False

        if not result.content or len(result.content.strip()) == 0:
            self.logger.warning(f"Empty content for {result.url}")
            return False

        if not result.title:
            self.logger.warning(f"Missing title for {result.url}")
            return False

        return True

    def _extract_title(self, content: str, filename: str) -> str:
        """
        Extract title from frontmatter, first heading, or filename.

        Args:
            content: Markdown content
            filename: Fallback filename

        Returns:
            Extracted title
        """
        # Try frontmatter title
        frontmatter = self._extract_frontmatter(content)
        if "title" in frontmatter:
            return frontmatter["title"]

        # Try first H1 heading
        match = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
        if match:
            return match.group(1).strip()

        # Fallback to filename without extension
        return Path(filename).stem.replace("-", " ").replace("_", " ").title()

    def _extract_frontmatter(self, content: str) -> Dict[str, Any]:
        """
        Extract YAML frontmatter from Markdown content.

        Args:
            content: Markdown content

        Returns:
            Dictionary of frontmatter key-value pairs
        """
        metadata = {}

        # Match YAML frontmatter (--- ... ---)
        match = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
        if not match:
            return metadata

        frontmatter_text = match.group(1)

        # Simple key-value parsing (handles most common cases)
        # For production, consider using a YAML parser
        for line in frontmatter_text.split("\n"):
            if ":" in line:
                key, value = line.split(":", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                metadata[key] = value

        return metadata

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}(source={self.source_name})>"
