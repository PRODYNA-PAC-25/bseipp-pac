"""
Base class for document chunking strategies.

Defines the interface that all chunking strategies must implement.
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any

from .chunk_result import ChunkResult


class BaseChunker(ABC):
    """
    Abstract base class for document chunking strategies.

    All chunking implementations should inherit from this class and
    implement the chunk_document method.
    """

    def __init__(self, target_tokens: int = 750, overlap_tokens: int = 125):
        """
        Initialize the chunker with target size and overlap.

        Args:
            target_tokens: Target number of tokens per chunk (default: 750, middle of 500-1000)
            overlap_tokens: Number of tokens to overlap between chunks (default: 125, middle of 100-150)
        """
        self.target_tokens = target_tokens
        self.overlap_tokens = overlap_tokens

    @abstractmethod
    def chunk_document(
        self, content: str, metadata: Dict[str, Any] = None
    ) -> List[ChunkResult]:
        """
        Chunk a document into smaller pieces.

        Args:
            content: Document content to chunk
            metadata: Optional metadata about the document

        Returns:
            List[ChunkResult]: List of chunks with metadata

        Raises:
            ValueError: If content is empty or invalid
        """
        pass

    def _validate_content(self, content: str) -> None:
        """
        Validate that content is suitable for chunking.

        Args:
            content: Content to validate

        Raises:
            ValueError: If content is empty or invalid
        """
        if not content or not content.strip():
            raise ValueError("Content cannot be empty")
