"""
Pydantic schemas for chunk-related API requests and responses.
"""

from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, ConfigDict


class CreateChunkSchema(BaseModel):
    """Schema for creating a new chunk in the repository."""

    document_id: int = Field(..., description="ID of the parent document")
    content: str = Field(..., description="Chunk content")
    chunk_index: int = Field(
        ..., description="Index of chunk within document (0, 1, 2...)"
    )
    chunking_strategy: str = Field(
        ..., description="Strategy used (semantic, structure_aware, sliding_window)"
    )
    token_count: int = Field(..., description="Number of tokens in chunk")

    # Optional fields
    preceding_context: Optional[str] = Field(
        default=None, description="Context before this chunk (100 tokens)"
    )
    following_context: Optional[str] = Field(
        default=None, description="Context after this chunk (100 tokens)"
    )
    embedding: Optional[List[float]] = Field(
        default=None, description="Embedding vector for semantic search"
    )
    embedding_model: Optional[str] = Field(
        default=None,
        description="Model used for embeddings (e.g., text-embedding-ada-002)",
    )
    chunk_metadata: Optional[Dict[str, Any]] = Field(
        default=None, description="Additional chunk metadata", alias="metadata"
    )

    model_config = ConfigDict(
        populate_by_name=True
    )  # Allow both 'metadata' and 'chunk_metadata'


class UpdateChunkSchema(BaseModel):
    """Schema for updating an existing chunk."""

    content: Optional[str] = None
    chunk_index: Optional[int] = None
    chunking_strategy: Optional[str] = None
    token_count: Optional[int] = None
    preceding_context: Optional[str] = None
    following_context: Optional[str] = None
    embedding: Optional[List[float]] = None
    embedding_model: Optional[str] = None
    chunk_metadata: Optional[Dict[str, Any]] = Field(default=None, alias="metadata")

    model_config = ConfigDict(
        populate_by_name=True
    )  # Allow both 'metadata' and 'chunk_metadata'


class ChunkResponse(BaseModel):
    """Schema for chunk API responses."""

    id: int
    document_id: int
    content: str
    chunk_index: int
    chunking_strategy: str
    token_count: Optional[int] = None
    preceding_context: Optional[str] = None
    following_context: Optional[str] = None
    embedding: Optional[List[float]] = None
    embedding_model: Optional[str] = None
    chunk_metadata: Optional[Dict[str, Any]] = Field(default=None, alias="metadata")
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        from_attributes=True,  # Allows creating from ORM models
        populate_by_name=True,
    )


# Alias for internal use
ChunkSchema = ChunkResponse


class ChunkList(BaseModel):
    """Schema for paginated chunk list."""

    chunks: List[ChunkResponse]
    total: int
    page: int
    page_size: int


class ProcessingRequest(BaseModel):
    """Schema for triggering document processing (chunking + embedding)."""

    document_id: Optional[int] = Field(
        default=None, description="Specific document ID to process (optional)"
    )
    generate_embeddings: bool = Field(
        default=True, description="Whether to generate embeddings for chunks"
    )
    limit: int = Field(
        default=10, description="Maximum number of pending documents to process"
    )


class ProcessingResponse(BaseModel):
    """Schema for processing API response."""

    task_id: str = Field(..., description="Processing task ID")
    status: str = Field(..., description="Task status (started, completed, failed)")
    documents_processed: int = Field(..., description="Number of documents processed")
    chunks_created: int = Field(..., description="Number of chunks created")
    message: str = Field(..., description="Status message")
