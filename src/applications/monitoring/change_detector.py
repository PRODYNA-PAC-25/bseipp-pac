"""
Document Change Detector Service.

Scheduled service that monitors documentation sources for changes
and triggers re-indexing when updates are detected.
"""

import hashlib
from datetime import datetime, timedelta
from typing import Optional, Dict
from sqlalchemy.ext.asyncio import AsyncSession

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from data.repositories.document_repository import DocumentRepository
from data.models import Document
from logic.fetching.github_fetcher import GitHubDocumentFetcher
from utils.config import settings
from utils.logging import Logger

logger = Logger.get_logger(suffix="change_detector")


class DocumentChangeDetector:
    """
    Scheduled service to detect documentation changes.

    Runs periodically to check for updates in documentation sources
    and triggers re-indexing when changes are detected.
    """

    def __init__(
        self,
        session_factory,
        check_interval_hours: Optional[int] = None,
        batch_size: Optional[int] = None,
        max_concurrent: Optional[int] = None,
    ):
        """
        Initialize change detector.

        Args:
            session_factory: Factory function to create database sessions
            check_interval_hours: How often to check for changes (default from settings)
            batch_size: Number of documents to check per batch (default from settings)
            max_concurrent: Maximum concurrent checks (default from settings)
        """
        self.session_factory = session_factory
        self.scheduler = AsyncIOScheduler()

        # Load configuration
        self.check_interval_hours = (
            check_interval_hours or settings.monitoring.CHECK_INTERVAL_HOURS
        )
        self.batch_size = batch_size or settings.monitoring.BATCH_SIZE
        self.max_concurrent = (
            max_concurrent or settings.monitoring.MAX_CONCURRENT_CHECKS
        )

        # Initialize fetchers for different sources
        self.fetchers = {
            "azure": GitHubDocumentFetcher(),
            # Add more fetchers as needed:
            # 'aws': AwsFetcher(),
            # 'gcp': GcpFetcher()
        }

    def start(self):
        """Start the scheduled change detection job."""
        if not settings.monitoring.ENABLE_CHANGE_DETECTION:
            logger.info("Change detection is disabled in configuration")
            return

        self.scheduler.add_job(
            self.check_for_changes,
            "interval",
            hours=self.check_interval_hours,
            id="doc_change_detector",
            name="Documentation Change Detector",
            next_run_time=datetime.now(),  # Run immediately on startup
        )
        self.scheduler.start()

        logger.info(
            f"Started change detector "
            f"(checking every {self.check_interval_hours} hours, "
            f"batch size: {self.batch_size})"
        )

    def stop(self):
        """Stop the scheduled change detection job."""
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
            logger.info("Stopped change detector")

    async def check_for_changes(
        self, source_filter: Optional[str] = None
    ) -> Dict[str, int]:
        """
        Check all documentation sources for changes.

        Args:
            source_filter: Optional source to check (azure, aws, gcp)
                         If None, checks all sources

        Returns:
            Dict with statistics: checked, updated, unchanged, failed
        """
        logger.info("=" * 80)
        logger.info("CHANGE DETECTION SWEEP STARTED")
        logger.info("=" * 80)

        start_time = datetime.utcnow()

        async with self.session_factory() as session:
            doc_repo = DocumentRepository(session)

            # Get documents that need checking
            threshold = datetime.utcnow() - timedelta(hours=self.check_interval_hours)

            docs_to_check = await doc_repo.get_stale_documents(
                threshold=threshold, limit=self.batch_size
            )

            # Filter by source if specified
            if source_filter:
                docs_to_check = [
                    doc for doc in docs_to_check if doc.source == source_filter
                ]

            logger.info(f"Found {len(docs_to_check)} documents to check")

            if not docs_to_check:
                logger.info("No stale documents found - all up to date")
                return {"checked": 0, "updated": 0, "unchanged": 0, "failed": 0}

            stats = {"checked": 0, "updated": 0, "failed": 0, "unchanged": 0}

            # Check each document
            for doc in docs_to_check:
                try:
                    changed = await self._check_document(doc, session)
                    stats["checked"] += 1

                    if changed:
                        stats["updated"] += 1
                        logger.info(
                            f"✓ Updated: {doc.url} "
                            f"(v{doc.version - 1} → v{doc.version})"
                        )
                    else:
                        stats["unchanged"] += 1
                        logger.debug(f"○ Unchanged: {doc.url}")

                except Exception as e:
                    stats["failed"] += 1
                    logger.error(f"✗ Failed to check {doc.url}: {e}")

            # Commit all changes
            await session.commit()

            duration = (datetime.utcnow() - start_time).total_seconds()

            logger.info("=" * 80)
            logger.info("CHANGE DETECTION SWEEP COMPLETED")
            logger.info("=" * 80)
            logger.info(f"Duration: {duration:.2f}s")
            logger.info(f"Checked: {stats['checked']}")
            logger.info(f"Updated: {stats['updated']}")
            logger.info(f"Unchanged: {stats['unchanged']}")
            logger.info(f"Failed: {stats['failed']}")
            logger.info("=" * 80)

            return stats

    async def _check_document(self, doc: Document, session: AsyncSession) -> bool:
        """
        Check if a specific document has changed.

        Args:
            doc: Document to check
            session: Database session

        Returns:
            bool: True if content changed and update triggered
        """
        source = doc.source

        if source not in self.fetchers:
            logger.warning(f"No fetcher configured for source: {source}")
            # Update last_scraped_at even if we can't check
            doc_repo = DocumentRepository(session)
            await doc_repo.update(doc.id, {"last_scraped_at": datetime.utcnow()})
            return False

        fetcher = self.fetchers[source]

        # Fetch latest content based on source type
        if source == "azure":
            return await self._check_azure_doc(doc, fetcher, session)
        # Add more source types as needed
        # elif source == 'aws':
        #     return await self._check_aws_doc(doc, fetcher, session)

        return False

    async def _check_azure_doc(
        self, doc: Document, fetcher: GitHubDocumentFetcher, session: AsyncSession
    ) -> bool:
        """
        Check if Azure documentation has changed.

        Uses GitHub API to fetch latest content and compare.

        Args:
            doc: Document to check
            fetcher: GitHub fetcher instance
            session: Database session

        Returns:
            bool: True if content changed and re-indexing triggered
        """
        # Extract file path from doc metadata
        if not doc.doc_metadata or "file_path" not in doc.doc_metadata:
            logger.warning(f"No file_path in metadata for {doc.url}")
            return False

        file_path = doc.doc_metadata["file_path"]

        try:
            # Fetch latest content from GitHub
            # Note: This is a simplified example - you may need to adjust
            # based on your GithubFetcher implementation
            latest_content, git_sha = await self._fetch_latest_from_github(
                file_path, fetcher
            )

            if not latest_content:
                logger.warning(f"Could not fetch latest content for {doc.url}")
                return False

            # Compute hash of new content
            new_hash = self._compute_content_hash(latest_content)

            # Check if content changed
            if new_hash == doc.content_hash:
                # No change - just update last_scraped_at
                doc_repo = DocumentRepository(session)
                await doc_repo.update(doc.id, {"last_scraped_at": datetime.utcnow()})
                return False

            # Content changed - trigger re-indexing
            logger.info(
                f"Content change detected for {doc.url}: "
                f"{doc.content_hash[:8]} → {new_hash[:8]}"
            )

            # Import here to avoid circular dependency
            from applications.monitoring.document_updater import handle_document_update

            await handle_document_update(
                url=doc.url,
                new_content=latest_content,
                new_git_sha=git_sha,
                session=session,
            )

            return True

        except Exception as e:
            logger.error(f"Error checking Azure doc {doc.url}: {e}")
            raise

    async def _fetch_latest_from_github(
        self, file_path: str, fetcher: GitHubDocumentFetcher
    ) -> tuple[Optional[str], Optional[str]]:
        """
        Fetch latest file content from GitHub.

        Args:
            file_path: Path to file in repo
            fetcher: GitHub fetcher instance

        Returns:
            tuple: (content, git_sha) or (None, None) if not found
        """
        # This is a placeholder - implement based on your GithubFetcher API
        # You may need to add a method to fetch individual files
        logger.debug(f"Fetching {file_path} from GitHub")

        # Example implementation (adjust based on your fetcher):
        try:
            content = await fetcher.fetch_file_content(
                owner="MicrosoftDocs", repo="azure-docs", path=file_path
            )
            git_sha = await fetcher.get_file_sha(
                owner="MicrosoftDocs", repo="azure-docs", path=file_path
            )
            return content, git_sha
        except Exception as e:
            logger.error(f"Failed to fetch {file_path}: {e}")
            return None, None

    def _compute_content_hash(self, content: str) -> str:
        """
        Compute SHA-256 hash of content.

        Normalizes content before hashing (trim whitespace, lowercase).

        Args:
            content: Content to hash

        Returns:
            str: Hex digest of SHA-256 hash
        """
        normalized = content.strip().lower()
        return hashlib.sha256(normalized.encode()).hexdigest()

    async def force_check_document(
        self, document_id: int, session: AsyncSession
    ) -> bool:
        """
        Force check a specific document for changes.

        Useful for manual triggering or testing.

        Args:
            document_id: Document ID to check
            session: Database session

        Returns:
            bool: True if updated, False otherwise
        """
        doc_repo = DocumentRepository(session)
        doc = await doc_repo.get_by_id(document_id)

        if not doc:
            logger.error(f"Document {document_id} not found")
            return False

        logger.info(f"Force checking document: {doc.url}")

        try:
            changed = await self._check_document(doc, session)
            await session.commit()
            return changed
        except Exception as e:
            logger.error(f"Error force checking document {document_id}: {e}")
            await session.rollback()
            raise
