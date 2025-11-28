"""
Document Update Handler.

Handles the re-indexing workflow when document content changes.
"""

import hashlib
from datetime import datetime
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from data.repositories.document_repository import DocumentRepository
from data.repositories.chunk_repository import ChunkRepository
from data.repositories.search_repository import SearchRepository
from data.models import Document, DocumentVersion, DocumentChangeLog
from data.schemas.document import UpdateDocumentSchema
from applications.processing.chunk_documents import process_single_document
from utils.logging import Logger

logger = Logger.get_logger(suffix="document_updater")


async def handle_document_update(
    url: str, new_content: str, new_git_sha: Optional[str], session: AsyncSession
) -> bool:
    """
    Handle document update when content has changed.

    Workflow:
    1. Fetch existing document
    2. Compute new content hash
    3. Check if content actually changed
    4. Create version snapshot
    5. Update document metadata
    6. Delete old chunks (database + search index)
    7. Re-chunk and re-index new content
    8. Log the change

    Args:
        url: Document URL
        new_content: New content from source
        new_git_sha: New Git SHA (if applicable)
        session: Database session

    Returns:
        bool: True if document was updated

    Raises:
        Exception: If re-indexing fails
    """
    start_time = datetime.utcnow()

    doc_repo = DocumentRepository(session)
    chunk_repo = ChunkRepository(session)
    search_repo = SearchRepository()

    # 1. Get existing document
    existing_doc = await doc_repo.get_by_url(url)

    if not existing_doc:
        logger.error(f"Document not found for URL: {url}")
        return False

    # 2. Compute new hash
    new_hash = _compute_content_hash(new_content)

    # 3. Check if content changed
    if new_hash == existing_doc.content_hash:
        logger.info(f"No content change detected for {url}")
        # Update last_scraped_at
        await doc_repo.update(
            existing_doc.id, UpdateDocumentSchema(last_scraped_at=datetime.utcnow())
        )
        return False

    old_version = existing_doc.version
    new_version = old_version + 1

    logger.info("=" * 80)
    logger.info(f"DOCUMENT UPDATE: {url}")
    logger.info("=" * 80)
    logger.info(f"Version: {old_version} → {new_version}")
    logger.info(f"Hash: {existing_doc.content_hash[:8]} → {new_hash[:8]}")
    logger.info("=" * 80)

    try:
        # 4. Create version snapshot (before updating)
        await _create_version_snapshot(existing_doc, session)

        # 5. Update document with new content
        logger.info("Updating document metadata...")
        await doc_repo.update(
            existing_doc.id,
            UpdateDocumentSchema(
                status="processing",
                version=new_version,
                version_created_at=datetime.utcnow(),
                content=new_content,
                content_hash=new_hash,
                git_sha=new_git_sha,
                last_scraped_at=datetime.utcnow(),
            ),
        )
        await session.flush()

        # Refresh to get updated document
        await session.refresh(existing_doc)

        # 6. Delete old chunks
        logger.info("Deleting old chunks...")
        old_chunks = await chunk_repo.get_by_document_id(existing_doc.id)
        old_chunk_ids = [chunk.id for chunk in old_chunks]
        num_old_chunks = len(old_chunk_ids)

        logger.info(f"  Database: {num_old_chunks} chunks")
        await chunk_repo.delete_by_document_id(existing_doc.id)
        await session.flush()

        logger.info(f"  Search index: {num_old_chunks} vectors")
        await search_repo.delete_chunks(old_chunk_ids)

        # 7. Re-chunk and re-index
        logger.info("Re-chunking and re-indexing...")
        await process_single_document(existing_doc.id, session)

        # Get new chunks for stats
        new_chunks = await chunk_repo.get_by_document_id(existing_doc.id)
        num_new_chunks = len(new_chunks)

        # 8. Mark as processed
        await doc_repo.update(
            existing_doc.id,
            UpdateDocumentSchema(
                status="processed", last_processed_at=datetime.utcnow()
            ),
        )

        # 9. Log the change
        duration = (datetime.utcnow() - start_time).total_seconds()

        change_log = DocumentChangeLog(
            document_id=existing_doc.id,
            old_version=old_version,
            new_version=new_version,
            old_content_hash=existing_doc.content_hash if old_version > 1 else new_hash,
            new_content_hash=new_hash,
            changed_at=datetime.utcnow(),
            chunks_deleted=num_old_chunks,
            chunks_created=num_new_chunks,
            reindex_duration_seconds=duration,
            reindex_status="completed",
            triggered_by="change_detector",
        )
        session.add(change_log)

        await session.flush()

        logger.info("=" * 80)
        logger.info("UPDATE COMPLETED SUCCESSFULLY")
        logger.info("=" * 80)
        logger.info(f"Old chunks: {num_old_chunks}")
        logger.info(f"New chunks: {num_new_chunks}")
        logger.info(f"Duration: {duration:.2f}s")
        logger.info("=" * 80)

        return True

    except Exception as e:
        # Mark as failed and log error
        logger.error(f"Failed to update document {url}: {e}")

        await doc_repo.update(existing_doc.id, UpdateDocumentSchema(status="failed"))

        # Log failed change
        duration = (datetime.utcnow() - start_time).total_seconds()
        change_log = DocumentChangeLog(
            document_id=existing_doc.id,
            old_version=old_version,
            new_version=new_version,
            old_content_hash=existing_doc.content_hash,
            new_content_hash=new_hash,
            changed_at=datetime.utcnow(),
            reindex_duration_seconds=duration,
            reindex_status="failed",
            error_message=str(e),
            triggered_by="change_detector",
        )
        session.add(change_log)

        await session.flush()
        raise


async def _create_version_snapshot(
    doc: Document, session: AsyncSession
) -> DocumentVersion:
    """
    Create a snapshot of the current document version.

    Args:
        doc: Document to snapshot
        session: Database session

    Returns:
        DocumentVersion: Created version snapshot
    """
    logger.info(f"Creating version snapshot (v{doc.version})...")

    version_snapshot = DocumentVersion(
        document_id=doc.id,
        version=doc.version,
        created_at=doc.version_created_at or datetime.utcnow(),
        content=doc.content,
        content_hash=doc.content_hash,
        git_sha=doc.git_sha,
        content_size_bytes=len(doc.content.encode("utf-8")),
        changed_by="system",
    )

    session.add(version_snapshot)
    await session.flush()

    logger.info(f"  Snapshot created: {version_snapshot.content_size_bytes} bytes")

    # Clean up old versions (keep last 3)
    await _cleanup_old_versions(doc.id, keep_last=3, session=session)

    return version_snapshot


async def _cleanup_old_versions(
    document_id: int, keep_last: int, session: AsyncSession
):
    """
    Clean up old version snapshots, keeping only the last N.

    Args:
        document_id: Document ID
        keep_last: Number of versions to keep
        session: Database session
    """
    from sqlalchemy import select, delete

    # Get all versions ordered by version number (descending)
    result = await session.execute(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version.desc())
    )
    all_versions = list(result.scalars().all())

    if len(all_versions) <= keep_last:
        return

    # Delete versions beyond keep_last
    versions_to_delete = all_versions[keep_last:]
    version_ids = [v.id for v in versions_to_delete]

    logger.info(
        f"Cleaning up {len(version_ids)} old versions (keeping last {keep_last})"
    )

    await session.execute(
        delete(DocumentVersion).where(DocumentVersion.id.in_(version_ids))
    )
    await session.flush()


def _compute_content_hash(content: str) -> str:
    """
    Compute SHA-256 hash of content.

    Normalizes content before hashing (trim whitespace).

    Args:
        content: Content to hash

    Returns:
        str: Hex digest of SHA-256 hash
    """
    normalized = content.strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


async def force_reindex_document(document_id: int, session: AsyncSession) -> bool:
    """
    Force re-indexing of a document regardless of content changes.

    Useful for:
    - Manual updates
    - Fixing processing errors
    - Testing re-indexing logic

    Args:
        document_id: Document ID to re-index
        session: Database session

    Returns:
        bool: True if successful

    Raises:
        Exception: If re-indexing fails
    """
    logger.info(f"Force re-indexing document {document_id}...")

    doc_repo = DocumentRepository(session)
    doc = await doc_repo.get_by_id(document_id)

    if not doc:
        logger.error(f"Document {document_id} not found")
        return False

    # Trigger re-indexing with existing content
    return await handle_document_update(
        url=doc.url, new_content=doc.content, new_git_sha=doc.git_sha, session=session
    )
