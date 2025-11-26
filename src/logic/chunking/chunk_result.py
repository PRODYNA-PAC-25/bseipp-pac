"""
Data class for chunking results.

Represents a single chunk with all its metadata.
"""

from dataclasses import dataclass
from typing import Optional, Dict, Any


@dataclass
class ChunkResult:
    """
    Result of chunking a document section.

    Attributes:
        content: The chunk content
        chunk_index: Index of this chunk within the document (0, 1, 2...)
        token_count: Number of tokens in the chunk
        chunking_strategy: Strategy used for chunking (e.g., "markdown", "sliding_window")
        preceding_context: Context before this chunk (for better retrieval)
        following_context: Context after this chunk (for better retrieval)
        metadata: Additional metadata (e.g., heading path, section info)
    """

    content: str
    chunk_index: int
    token_count: int
    chunking_strategy: str
    preceding_context: Optional[str] = None
    following_context: Optional[str] = None
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        """Initialize metadata if not provided."""
        if self.metadata is None:
            self.metadata = {}
