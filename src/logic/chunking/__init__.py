"""
Chunking logic for splitting documents into smaller pieces.

This module provides various chunking strategies for splitting documents
into semantically meaningful chunks for RAG (Retrieval Augmented Generation).
"""

from .base_chunker import BaseChunker
from .chunk_result import ChunkResult
from .markdown_chunker import MarkdownChunker

__all__ = ["BaseChunker", "ChunkResult", "MarkdownChunker"]
