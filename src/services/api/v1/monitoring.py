"""
Monitoring API endpoints.

Provides endpoints for document change detection, re-indexing,
and version history management.
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from data.repositories.document_repository import DocumentRepository
from applications.monitoring.change_detector import DocumentChangeDetector
from applications.monitoring.document_updater import force_reindex_document
from utils.database import get_db_session, get_db_session_ctx
from utils.logging import Logger

logger = Logger.get_logger(suffix="monitoring_api")

router = APIRouter(prefix="/monitoring", tags=["monitoring"])


@router.post("/check-changes")
async def trigger_change_check(
    source: Optional[str] = Query(
        None, description="Optional source filter (azure, aws, gcp)"
    ),
    session: AsyncSession = Depends(get_db_session),
):
    """
    Manually trigger change detection for all or specific sources.

    This endpoint initiates a change detection sweep to check if any
    documentation has been updated at the source. If changes are detected,
    automatic re-indexing is triggered.

    Args:
        source: Optional source filter (azure, aws, gcp). If None, checks all sources.
        session: Database session (injected)

    Returns:
        Statistics about the change detection sweep:
        - checked: Number of documents checked
        - updated: Number of documents that were re-indexed
        - unchanged: Number of documents with no changes
        - failed: Number of documents that failed to check

    Example:
        POST /api/v1/monitoring/check-changes
        POST /api/v1/monitoring/check-changes?source=azure
    """
    logger.info(f"Manual change detection triggered (source={source or 'all'})")

    try:
        detector = DocumentChangeDetector(
            session_factory=lambda: get_db_session_ctx().__aenter__()
        )

        stats = await detector.check_for_changes(source_filter=source)

        return {
            "status": "completed",
            "source": source or "all",
            "stats": stats,
            "message": (
                f"Checked {stats['checked']} documents: "
                f"{stats['updated']} updated, "
                f"{stats['unchanged']} unchanged, "
                f"{stats['failed']} failed"
            ),
        }

    except Exception as e:
        logger.error(f"Change detection failed: {e}")
        raise HTTPException(
            status_code=500, detail=f"Change detection failed: {str(e)}"
        )


@router.post("/reindex/{document_id}")
async def force_reindex(
    document_id: int, session: AsyncSession = Depends(get_db_session)
):
    """
    Force re-indexing of a specific document regardless of changes.

    This endpoint is useful for:
    - Manual updates after fixing data issues
    - Re-indexing after processing errors
    - Testing the re-indexing workflow

    Args:
        document_id: ID of the document to re-index
        session: Database session (injected)

    Returns:
        Status and details about the re-indexing operation

    Raises:
        404: If document not found
        500: If re-indexing fails

    Example:
        POST /api/v1/monitoring/reindex/123
    """
    logger.info(f"Force re-index requested for document {document_id}")

    doc_repo = DocumentRepository(session)
    doc = await doc_repo.get_by_id(document_id)

    if not doc:
        raise HTTPException(status_code=404, detail=f"Document {document_id} not found")

    try:
        success = await force_reindex_document(document_id, session)
        await session.commit()

        if success:
            return {
                "status": "completed",
                "document_id": document_id,
                "url": doc.url,
                "message": f"Successfully re-indexed document {document_id}",
            }
        else:
            return {
                "status": "no_change",
                "document_id": document_id,
                "url": doc.url,
                "message": "Document content unchanged - no re-indexing needed",
            }

    except Exception as e:
        await session.rollback()
        logger.error(f"Force re-index failed for document {document_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Re-indexing failed: {str(e)}")


@router.get("/document/{document_id}/versions")
async def get_document_versions(
    document_id: int, session: AsyncSession = Depends(get_db_session)
):
    """
    Get version history for a specific document.

    Returns all version snapshots and change logs for the document,
    providing a complete audit trail.

    Args:
        document_id: ID of the document
        session: Database session (injected)

    Returns:
        Document version history with timestamps and change statistics

    Raises:
        404: If document not found

    Example:
        GET /api/v1/monitoring/document/123/versions
    """
    from data.models import DocumentVersion, DocumentChangeLog
    from sqlalchemy import select

    doc_repo = DocumentRepository(session)
    doc = await doc_repo.get_by_id(document_id)

    if not doc:
        raise HTTPException(status_code=404, detail=f"Document {document_id} not found")

    # Get version snapshots
    versions_result = await session.execute(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version.desc())
    )
    versions = list(versions_result.scalars().all())

    # Get change logs
    changes_result = await session.execute(
        select(DocumentChangeLog)
        .where(DocumentChangeLog.document_id == document_id)
        .order_by(DocumentChangeLog.changed_at.desc())
    )
    change_logs = list(changes_result.scalars().all())

    return {
        "document_id": document_id,
        "url": doc.url,
        "title": doc.title,
        "current_version": doc.version,
        "versions": [
            {
                "version": v.version,
                "created_at": v.created_at.isoformat(),
                "content_hash": v.content_hash[:8],
                "git_sha": v.git_sha[:8] if v.git_sha else None,
                "size_bytes": v.content_size_bytes,
                "changed_by": v.changed_by,
            }
            for v in versions
        ],
        "change_history": [
            {
                "from_version": c.old_version,
                "to_version": c.new_version,
                "changed_at": c.changed_at.isoformat(),
                "chunks_deleted": c.chunks_deleted,
                "chunks_created": c.chunks_created,
                "reindex_duration_seconds": c.reindex_duration_seconds,
                "status": c.reindex_status,
                "triggered_by": c.triggered_by,
            }
            for c in change_logs
        ],
    }


@router.get("/stats")
async def get_monitoring_stats(session: AsyncSession = Depends(get_db_session)):
    """
    Get overall monitoring and versioning statistics.

    Provides a dashboard view of the system's health:
    - Document counts by source
    - Recent changes
    - Re-indexing performance
    - Stale documents

    Args:
        session: Database session (injected)

    Returns:
        Comprehensive monitoring statistics

    Example:
        GET /api/v1/monitoring/stats
    """
    from datetime import datetime, timedelta
    from sqlalchemy import select, func
    from data.models import Document, DocumentChangeLog

    doc_repo = DocumentRepository(session)

    # Total documents by source
    sources_result = await session.execute(
        select(Document.source, func.count(Document.id)).group_by(Document.source)
    )
    by_source = {source: count for source, count in sources_result.all()}

    # Recent changes (last 7 days)
    seven_days_ago = datetime.utcnow() - timedelta(days=7)
    recent_changes = await doc_repo.get_documents_changed_after(seven_days_ago)

    # Stale documents (not checked in 48 hours)
    threshold = datetime.utcnow() - timedelta(hours=48)
    stale_docs = await doc_repo.get_stale_documents(threshold, limit=100)

    # Re-indexing stats (last 7 days)
    reindex_stats_result = await session.execute(
        select(
            func.count(DocumentChangeLog.id),
            func.avg(DocumentChangeLog.reindex_duration_seconds),
            func.sum(DocumentChangeLog.chunks_created),
            func.sum(DocumentChangeLog.chunks_deleted),
        )
        .where(DocumentChangeLog.changed_at > seven_days_ago)
        .where(DocumentChangeLog.reindex_status == "completed")
    )
    reindex_count, avg_duration, total_chunks_created, total_chunks_deleted = (
        reindex_stats_result.one()
    )

    return {
        "total_documents": sum(by_source.values()),
        "by_source": by_source,
        "recent_changes_7d": len(recent_changes),
        "stale_documents": len(stale_docs),
        "reindexing_stats_7d": {
            "count": reindex_count or 0,
            "avg_duration_seconds": round(float(avg_duration or 0), 2),
            "total_chunks_created": total_chunks_created or 0,
            "total_chunks_deleted": total_chunks_deleted or 0,
        },
        "timestamp": datetime.utcnow().isoformat(),
    }
