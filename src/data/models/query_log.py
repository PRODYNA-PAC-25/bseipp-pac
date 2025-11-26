"""
Query log model for tracking user queries and system performance.

Logs every query for analytics, evaluation, and cost tracking.
"""

from typing import Optional

from sqlalchemy import String, Text, Float, Integer, JSON, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from .base import BaseModel


class QueryLog(BaseModel):
    """
    Logs every user query for analytics and evaluation.

    Tracks:
    - Query text and response
    - Which LLM was used
    - Retrieved chunks
    - Latency and cost
    - User feedback (optional)
    """

    __tablename__ = "query_logs"

    # Query information
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    query_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # factual, conceptual, troubleshooting, code_example

    # Response information
    response_text: Mapped[str] = mapped_column(Text, nullable=False)
    response_sources: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    # List of document IDs and chunk IDs used

    # LLM information
    llm_model: Mapped[str] = mapped_column(String(64), nullable=False)
    # gpt-4, gpt-35-turbo
    llm_temperature: Mapped[float] = mapped_column(Float, nullable=False)
    llm_tokens_prompt: Mapped[int] = mapped_column(Integer, nullable=False)
    llm_tokens_completion: Mapped[int] = mapped_column(Integer, nullable=False)
    llm_cost: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    # Estimated cost in USD

    # Retrieval information
    retrieval_strategy: Mapped[str] = mapped_column(String(64), nullable=False)
    # hybrid_search, vector_only, keyword_only
    num_chunks_retrieved: Mapped[int] = mapped_column(Integer, nullable=False)
    num_chunks_reranked: Mapped[int] = mapped_column(Integer, nullable=False)

    # Performance metrics
    latency_retrieval_ms: Mapped[float] = mapped_column(Float, nullable=False)
    latency_llm_ms: Mapped[float] = mapped_column(Float, nullable=False)
    latency_total_ms: Mapped[float] = mapped_column(Float, nullable=False)

    # User feedback (optional)
    user_rating: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # 1-5 star rating
    user_feedback: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    was_helpful: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)

    # Session tracking
    session_id: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True, index=True
    )
    user_id: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True, index=True
    )

    def __repr__(self) -> str:
        return f"<QueryLog(id={self.id}, model={self.llm_model}, query={self.query_text[:50]})>"
