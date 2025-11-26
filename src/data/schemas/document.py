"""
Pydantic schemas for document-related API requests and responses.
"""

from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field


class DocumentBase(BaseModel):
    """Base document schema with common fields."""

    url: str = Field(..., description="URL of the document")
    title: str = Field(..., description="Document title")
    source: str = Field(..., description="Source (azure, aws, gcp, blog)")
    content: str = Field(..., description="Document content")
    content_type: str = Field(
        default="html", description="Content type (html, markdown, text)"
    )
    metadata: Optional[Dict[str, Any]] = Field(
        default=None, description="Additional metadata"
    )


class DocumentCreate(DocumentBase):
    """Schema for creating a new document."""

    pass


class DocumentUpdate(BaseModel):
    """Schema for updating an existing document."""

    title: Optional[str] = None
    content: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    status: Optional[str] = None


class DocumentResponse(DocumentBase):
    """Schema for document API responses."""

    id: int
    content_hash: str
    version: int
    status: str
    created_at: datetime
    updated_at: datetime
    last_scraped_at: Optional[datetime] = None
    last_processed_at: Optional[datetime] = None

    class Config:
        from_attributes = True  # Allows creating from ORM models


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
