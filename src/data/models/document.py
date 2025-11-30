"""
Document model for storing ingested documentation.

Represents a single document (web page, article, etc.) from any source.
"""

from datetime import datetime, UTC
from typing import Optional

from sqlalchemy import String, Text, Integer, JSON, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import BaseModel


class Document(BaseModel):
    """
    Represents a document ingested from external sources.

    A document is a single web page or article from Azure, AWS, GCP docs, etc.
    Each document can have multiple chunks for retrieval.
    """

    __tablename__ = "documents"

    # Document identification
    url: Mapped[str] = mapped_column(
        String(2048), unique=True, nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    source: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    # Source examples: "azure", "aws", "gcp", "blog", "wiki"

    # Content
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # Raw HTML or markdown content
    content_type: Mapped[str] = mapped_column(String(32), default="html")
    # html, markdown, text

    # Versioning
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    # SHA-256 hash of content for change detection
    git_sha: Mapped[Optional[str]] = mapped_column(
        String(64), nullable=True, index=True
    )
    # Git SHA from GitHub API (for GitHub sources)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    version_created_at: Mapped[datetime] = mapped_column(
        nullable=False, default=lambda: datetime.now(UTC).replace(tzinfo=None)
    )
    # When this version was created (for temporal queries)

    # Document metadata (stored as JSON for flexibility)
    doc_metadata: Mapped[Optional[dict]] = mapped_column(
        "metadata", JSON, nullable=True
    )
    # Example: {"category": "compute", "product": "virtual-machines", "tags": ["iaas", "vm"]}

    # Processing status
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    # pending, processing, processed, failed

    # Timestamps
    first_scraped_at: Mapped[datetime] = mapped_column(
        nullable=False, default=lambda: datetime.now(UTC).replace(tzinfo=None)
    )
    # When document was first ingested
    last_scraped_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    last_processed_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)

    # Relationships
    chunks = relationship(
        "Chunk", back_populates="document", cascade="all, delete-orphan"
    )

    # Indexes for common queries
    __table_args__ = (
        Index("idx_source_status", "source", "status"),
        Index("idx_content_hash", "content_hash"),
        Index("idx_version_created_at", "version_created_at"),
        Index("idx_last_scraped_at", "last_scraped_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<Document(id={self.id}, source={self.source}, title={self.title[:50]})>"
        )
