"""
Chunk model for storing document chunks with embeddings.

Documents are split into chunks for efficient retrieval.
Each chunk has an embedding vector for semantic search.
"""

from typing import Optional

from sqlalchemy import String, Text, Integer, ForeignKey, Index, ARRAY, Float, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import BaseModel


class Chunk(BaseModel):
    """
    Represents a chunk of a document.

    Documents are split into smaller chunks (512-1024 tokens) for:
    - Efficient retrieval (find relevant sections, not entire docs)
    - Better LLM context (focused information)
    - Semantic search (embeddings work better on focused content)
    """

    __tablename__ = "chunks"

    # Document relationship
    document_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Chunk content
    content: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    # Order of this chunk within the document (0, 1, 2, ...)

    # Chunking metadata
    chunking_strategy: Mapped[str] = mapped_column(String(64), nullable=False)
    # semantic, structure_aware, sliding_window
    token_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Embedding vector for semantic search
    # Note: In production, you might use pgvector extension or Azure AI Search
    # For now, we'll use ARRAY for PostgreSQL
    embedding: Mapped[Optional[list[float]]] = mapped_column(
        ARRAY(Float),
        nullable=True,
    )
    embedding_model: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # text-embedding-ada-002, etc.

    # Chunk context (for better retrieval)
    preceding_context: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # A few sentences before this chunk
    following_context: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # A few sentences after this chunk

    # Metadata inherited from document (denormalized for search efficiency)
    chunk_metadata: Mapped[Optional[dict]] = mapped_column(
        "metadata", JSON, nullable=True
    )

    # Relationships
    document = relationship("Document", back_populates="chunks")

    # Indexes for common queries
    __table_args__ = (Index("idx_document_chunk", "document_id", "chunk_index"),)

    def __repr__(self) -> str:
        return f"<Chunk(id={self.id}, document_id={self.document_id}, index={self.chunk_index})>"
