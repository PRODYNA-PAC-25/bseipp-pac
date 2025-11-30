"""
Document version models for historical tracking and audit trail.

Provides version history storage and change logging for documentation updates.
"""

from datetime import datetime, UTC
from typing import Optional

from sqlalchemy import String, Text, Integer, Float, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import BaseModel


class DocumentVersion(BaseModel):
    """
    Historical versions of documents.

    Stores complete snapshots of document content at different points in time.
    Used for audit trail, rollback capability, and version comparison.

    Retention strategy:
    - Keep last 3 versions in database
    - Archive older versions to Azure Blob Storage (cold tier)
    """

    __tablename__ = "document_versions"

    # Link to parent document
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Version info
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        nullable=False, default=lambda: datetime.now(UTC).replace(tzinfo=None)
    )

    # Content snapshot
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    git_sha: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    # Change metadata
    change_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Auto-generated summary or manual note

    changed_by: Mapped[str] = mapped_column(
        String(64), default="system", nullable=False
    )
    # system, user, api, scheduler

    # Size tracking for storage management
    content_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)

    # Relationship
    document = relationship("Document", backref="versions")

    # Indexes for common queries
    __table_args__ = (
        Index("idx_document_version", "document_id", "version"),
        Index("idx_created_at", "created_at"),
        Index("idx_document_created", "document_id", "created_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<DocumentVersion(id={self.id}, "
            f"document_id={self.document_id}, "
            f"version={self.version})>"
        )


class DocumentChangeLog(BaseModel):
    """
    Audit log of document changes.

    Lightweight record of all document updates without full content storage.
    Provides change statistics, re-indexing metrics, and audit trail.
    """

    __tablename__ = "document_change_log"

    # Link to document
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Version transition
    old_version: Mapped[int] = mapped_column(Integer, nullable=False)
    new_version: Mapped[int] = mapped_column(Integer, nullable=False)

    # Content hashes
    old_content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    new_content_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    # Change timestamp
    changed_at: Mapped[datetime] = mapped_column(
        nullable=False, default=lambda: datetime.now(UTC).replace(tzinfo=None)
    )

    # Change statistics
    lines_added: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    lines_removed: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    change_percentage: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    # Percentage of content that changed

    # Re-indexing metadata
    chunks_deleted: Mapped[int] = mapped_column(Integer, default=0)
    chunks_created: Mapped[int] = mapped_column(Integer, default=0)
    reindex_duration_seconds: Mapped[Optional[float]] = mapped_column(
        Float, nullable=True
    )
    reindex_status: Mapped[str] = mapped_column(String(32), default="pending")
    # pending, in_progress, completed, failed

    # Error tracking
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Change trigger
    triggered_by: Mapped[str] = mapped_column(String(64), default="system")
    # system, scheduler, manual, api

    # Relationship
    document = relationship("Document", backref="change_logs")

    # Indexes for common queries
    __table_args__ = (
        Index("idx_document_changed_at", "document_id", "changed_at"),
        Index("idx_changed_at", "changed_at"),
        Index("idx_reindex_status", "reindex_status"),
    )

    def __repr__(self) -> str:
        return (
            f"<DocumentChangeLog(id={self.id}, "
            f"document_id={self.document_id}, "
            f"v{self.old_version}→v{self.new_version})>"
        )
