"""
Pydantic schemas for document reranking.

This module contains schemas used by the DocumentReranker for scoring
and reordering search results based on actionability, topical fit, and temporal relevance.
"""

from typing import List
from pydantic import BaseModel, Field


class DocumentScore(BaseModel):
    """Scoring for a single document."""

    chunk_id: str = Field(..., description="Chunk ID being scored")
    actionability: int = Field(
        ...,
        ge=1,
        le=5,
        description="1-5: Does it contain concrete steps/commands/config?",
    )
    topical_fit: int = Field(
        ...,
        ge=1,
        le=5,
        description="1-5: Does it match the specific goal and vendor?",
    )
    temporal_fit: int = Field(
        ...,
        ge=1,
        le=5,
        description="1-5: Is it current and relevant to latest practices?",
    )
    reasoning: str = Field(
        ..., description="Brief explanation of scores (1-2 sentences)"
    )


class RerankingOutput(BaseModel):
    """Output from reranking agent."""

    scores: List[DocumentScore] = Field(..., description="Scores for each document")
