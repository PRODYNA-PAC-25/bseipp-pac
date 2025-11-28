"""
Pydantic schemas for document-related API requests and responses.
"""

from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


class CreateDocumentSchema(BaseModel):
    """Schema for creating a new document in the repository."""

    url: str = Field(..., description="URL of the document")
    title: str = Field(..., description="Document title")
    source: str = Field(..., description="Source (azure, aws, gcp, blog)")
    content: str = Field(..., description="Document content")
    content_type: str = Field(
        default="html", description="Content type (html, markdown, text)"
    )
    content_hash: str = Field(..., description="SHA-256 hash of content")

    # Optional fields
    git_sha: Optional[str] = Field(
        default=None, description="Git SHA from GitHub API (for GitHub sources)"
    )
    doc_metadata: Optional[Dict[str, Any]] = Field(
        default=None, description="Additional document metadata", alias="metadata"
    )
    status: str = Field(default="pending", description="Processing status")
    version: int = Field(default=1, description="Document version")
    version_created_at: Optional[datetime] = Field(
        default=None, description="Timestamp when this version was created"
    )
    first_scraped_at: Optional[datetime] = Field(
        default=None, description="Timestamp when document was first ingested"
    )
    last_scraped_at: Optional[datetime] = Field(
        default=None, description="Last scraped timestamp"
    )
    last_processed_at: Optional[datetime] = Field(
        default=None, description="Last processed timestamp"
    )

    model_config = ConfigDict(
        populate_by_name=True
    )  # Allow both 'metadata' and 'doc_metadata'


class UpdateDocumentSchema(BaseModel):
    """Schema for updating an existing document."""

    url: Optional[str] = None
    title: Optional[str] = None
    source: Optional[str] = None
    content: Optional[str] = None
    content_type: Optional[str] = None
    content_hash: Optional[str] = None
    git_sha: Optional[str] = None
    doc_metadata: Optional[Dict[str, Any]] = Field(default=None, alias="metadata")
    status: Optional[str] = None
    version: Optional[int] = None
    version_created_at: Optional[datetime] = None
    first_scraped_at: Optional[datetime] = None
    last_scraped_at: Optional[datetime] = None
    last_processed_at: Optional[datetime] = None

    model_config = ConfigDict(
        populate_by_name=True
    )  # Allow both 'metadata' and 'doc_metadata'


class DocumentResponse(BaseModel):
    """Schema for document API responses."""

    id: int
    url: str
    title: str
    source: str
    content: str
    content_type: str
    content_hash: str
    git_sha: Optional[str] = None
    doc_metadata: Optional[Dict[str, Any]] = Field(default=None, alias="metadata")
    version: int
    status: str
    created_at: datetime
    updated_at: datetime
    version_created_at: datetime
    first_scraped_at: datetime
    last_scraped_at: Optional[datetime] = None
    last_processed_at: Optional[datetime] = None

    model_config = ConfigDict(
        from_attributes=True,  # Allows creating from ORM models
        populate_by_name=True,
    )


# Alias for internal use
DocumentSchema = DocumentResponse


class DocumentList(BaseModel):
    """Schema for paginated document list."""

    documents: list[DocumentResponse]
    total: int
    page: int
    page_size: int


class IngestionRequest(BaseModel):
    """Schema for triggering document ingestion."""

    source: str = Field(..., description="Source to ingest (azure, aws, gcp, all)")
    urls: Optional[list[str]] = Field(
        default=None, description="Specific URLs to ingest (optional)"
    )
    force_refresh: bool = Field(
        default=False, description="Force re-ingestion even if not changed"
    )


class IngestionResponse(BaseModel):
    """Schema for ingestion API response."""

    task_id: str = Field(..., description="Ingestion task ID")
    status: str = Field(..., description="Task status (started, completed, failed)")
    documents_queued: int = Field(
        ..., description="Number of documents queued for ingestion"
    )
    message: str = Field(..., description="Status message")
