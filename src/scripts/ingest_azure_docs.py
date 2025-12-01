#!/usr/bin/env python3
"""
Azure Documentation Ingestion Script

Orchestrates the complete pipeline for Azure docs: fetch documents → store in DB → chunk → embed → index

Usage:
    # Fetch and store only (fast, no costs)
    poetry run python scripts/ingest_azure_docs.py --source azure

    # Complete pipeline (fetch + process + embed + index)
    poetry run python scripts/ingest_azure_docs.py --source azure --process

    # Test with limited documents
    poetry run python scripts/ingest_azure_docs.py --source azure --limit 10 --process

    # Dry run
    poetry run python scripts/ingest_azure_docs.py --source azure --dry-run --limit 100

    # Resume interrupted ingestion
    poetry run python scripts/ingest_azure_docs.py --source azure --resume --process

Note: For AWS documentation, use scripts/ingest_aws_docs.py
"""

import argparse
import asyncio
import json
import logging
import sys
from datetime import datetime, UTC
from pathlib import Path
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict

from tqdm import tqdm

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from applications.ingestion.ingest_documents import DocumentIngestionOrchestrator
from applications.processing.chunk_documents import DocumentChunkingOrchestrator
from applications.indexing.index_chunks import ChunkIndexingOrchestrator
from data.repositories.document_repository import DocumentRepository
from data.repositories.chunk_repository import ChunkRepository
from tools.database import get_db_session_ctx


@dataclass
class IngestionState:
    """Track ingestion state for resume capability."""

    session_id: str
    source: str
    started_at: str
    processed_urls: List[str]
    processed_count: int
    total_fetched: int = 0

    def save(self, state_file: Path):
        """Save state to JSON file."""
        state_file.parent.mkdir(parents=True, exist_ok=True)
        with open(state_file, "w") as f:
            json.dump(asdict(self), f, indent=2)

    @classmethod
    def load(cls, state_file: Path) -> Optional["IngestionState"]:
        """Load state from JSON file."""
        if not state_file.exists():
            return None
        with open(state_file, "r") as f:
            data = json.load(f)
        return cls(**data)


@dataclass
class IngestionStats:
    """Collect statistics during ingestion."""

    # Fetching stats
    documents_fetched: int = 0
    documents_new: int = 0
    documents_updated: int = 0
    documents_unchanged: int = 0
    documents_failed: int = 0

    # Processing stats
    documents_processed: int = 0
    chunks_created: int = 0

    # Embedding stats
    embeddings_generated: int = 0
    embedding_api_calls: int = 0

    # Indexing stats
    chunks_indexed: int = 0
    chunks_index_failed: int = 0

    # Cost estimation
    estimated_embedding_cost: float = 0.0

    # Timing
    duration_seconds: float = 0.0

    def avg_chunks_per_doc(self) -> float:
        """Calculate average chunks per document."""
        if self.documents_processed == 0:
            return 0.0
        return self.chunks_created / self.documents_processed


class BulkIngestionOrchestrator:
    """Orchestrates bulk document ingestion with progress tracking."""

    def __init__(
        self,
        source: str,
        limit: Optional[int] = None,
        incremental: bool = False,
        force: bool = False,
        dry_run: bool = False,
        resume: bool = False,
        process: bool = False,
        process_only: bool = False,
        clean: bool = False,
        verbose: int = 0,
        log_file: Optional[str] = None,
        no_progress: bool = False,
    ):
        self.source = source
        self.limit = limit
        self.incremental = incremental
        self.force = force
        self.dry_run = dry_run
        self.resume = resume
        self.process = process
        self.process_only = process_only
        self.clean = clean
        self.verbose = verbose
        self.no_progress = no_progress

        # Setup logging
        self._setup_logging(log_file)

        # Statistics
        self.stats = IngestionStats()

        # State management
        self.state_file = Path.home() / ".pac" / "ingestion_state.json"
        self.state: Optional[IngestionState] = None

        # Progress bars
        self.progress_bars: Dict[str, tqdm] = {}

    def _setup_logging(self, log_file: Optional[str]):
        """Configure logging to file and console."""
        # Determine log file path
        if log_file:
            log_path = Path(log_file)
        else:
            timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
            log_path = Path("logs") / f"bulk_ingest_{timestamp}.log"

        log_path.parent.mkdir(parents=True, exist_ok=True)

        # Configure logging level
        log_level = logging.WARNING
        if self.verbose == 1:
            log_level = logging.INFO
        elif self.verbose >= 2:
            log_level = logging.DEBUG

        # Setup handlers
        logging.basicConfig(
            level=log_level,
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            handlers=[
                logging.FileHandler(log_path),
                logging.StreamHandler(sys.stdout)
                if self.verbose > 0
                else logging.NullHandler(),
            ],
        )

        self.logger = logging.getLogger(__name__)
        self.log_file_path = log_path
        self.logger.info(f"Logging to {log_path}")

    def _create_progress_bar(self, name: str, total: int, desc: str) -> tqdm:
        """Create a progress bar."""
        if self.no_progress:
            return None

        pbar = tqdm(total=total, desc=desc, unit="doc", leave=True, dynamic_ncols=True)
        self.progress_bars[name] = pbar
        return pbar

    def _update_progress(self, name: str, n: int = 1):
        """Update a progress bar."""
        if name in self.progress_bars and self.progress_bars[name]:
            self.progress_bars[name].update(n)

    def _close_progress_bars(self):
        """Close all progress bars."""
        for pbar in self.progress_bars.values():
            if pbar:
                pbar.close()

    async def run(self) -> IngestionStats:
        """Execute the bulk ingestion workflow."""
        start_time = datetime.now(UTC)

        try:
            # Check for resume
            if self.resume:
                self.state = IngestionState.load(self.state_file)
                if self.state:
                    self.logger.info(f"Resuming from session {self.state.session_id}")
                    self.logger.info(
                        f"Previously processed: {self.state.processed_count} documents"
                    )
                else:
                    self.logger.warning("No state file found, starting fresh")
                    self.resume = False

            # Initialize state if not resuming
            if not self.state:
                session_id = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
                self.state = IngestionState(
                    session_id=session_id,
                    source=self.source,
                    started_at=datetime.now(UTC).isoformat(),
                    processed_urls=[],
                    processed_count=0,
                )

            # Phase 1: Fetch and Store Documents (skip if process_only)
            if not self.process_only:
                await self._phase_fetch_and_store()
            else:
                self.logger.info("Skipping fetch phase (--process-only mode)")
                print("\nSkipping fetch phase - processing existing documents only\n")

            # Phase 2: Process Documents (if requested OR process_only)
            if self.process or self.process_only:
                await self._phase_process_documents()

            # Calculate duration
            end_time = datetime.now(UTC)
            self.stats.duration_seconds = (end_time - start_time).total_seconds()

            # Print final summary
            self._print_summary()

            return self.stats

        except KeyboardInterrupt:
            self.logger.warning("Interrupted by user")
            self.state.save(self.state_file)
            self.logger.info(
                f"State saved to {self.state_file}. Resume with --resume flag"
            )
            raise
        except Exception as e:
            self.logger.error(f"Fatal error: {e}", exc_info=True)
            raise
        finally:
            self._close_progress_bars()

    async def _clean_database(self):
        """Delete all existing documents from database and reset ID sequence."""
        self.logger.info("Cleaning database - deleting all existing documents")

        if self.dry_run:
            print("\n[DRY RUN] Would delete all existing documents from database")
            return

        async with get_db_session_ctx() as session:
            # Get count before deletion
            from sqlalchemy import select, func, text
            from data.models import Document

            result = await session.execute(select(func.count(Document.id)))
            count_before = result.scalar()

            if count_before == 0:
                self.logger.info("Database is already empty")
                print("\n✓ Database is already empty - nothing to clean\n")
                # Reset sequence even if empty
                await session.execute(
                    text("ALTER SEQUENCE documents_id_seq RESTART WITH 1")
                )
                await session.commit()
                return

            print(f"\nDeleting {count_before:,} existing documents from database...")

            # Delete all documents (cascades to chunks due to foreign key)
            from sqlalchemy import delete

            await session.execute(delete(Document))

            # Reset the ID sequence to 1
            await session.execute(
                text("ALTER SEQUENCE documents_id_seq RESTART WITH 1")
            )
            await session.execute(text("ALTER SEQUENCE chunks_id_seq RESTART WITH 1"))

            await session.commit()

            self.logger.info(
                f"Deleted {count_before:,} documents and reset ID sequences"
            )
            print(f"✓ Deleted {count_before:,} documents and reset ID sequences\n")

    async def _phase_fetch_and_store(self):
        """Phase 1: Fetch documents from source and store in database."""
        self.logger.info(f"Phase 1: Fetching documents from {self.source}")

        # Clean database if requested
        if self.clean:
            await self._clean_database()

        if self.dry_run:
            print(f"\n[DRY RUN] Would fetch documents from {self.source}")
            print(f"  - Use git clone: {not self.incremental}")
            print(f"  - Limit: {self.limit or 'none'}")
            print(f"  - Force refresh: {self.force}")
            return

        # Print progress message for user
        if not self.incremental:
            print(f"\nCloning {self.source} documentation repository...")
            print(
                "This may take 2-3 minutes for large repos (no progress bar available)"
            )
            print("The process is running - please wait...\n")

        async with get_db_session_ctx() as session:
            orchestrator = DocumentIngestionOrchestrator(session)

            # Fetch documents
            self.logger.info("Fetching documents...")
            result = await orchestrator.ingest_from_source(
                source=self.source,
                document_ids=None,
                force_refresh=self.force,
                limit=self.limit,
                use_bulk_clone=not self.incremental,
                process_immediately=False,  # We'll process separately
                generate_embeddings=False,
            )

            print("✓ Repository cloned and files discovered")
            print("Now processing and storing documents in database...\n")

            # Commit the transaction to persist documents
            await session.commit()
            self.logger.info("Transaction committed successfully")

            # Update statistics
            self.stats.documents_fetched = result.get("total", 0)
            self.stats.documents_new = result.get("new", 0)
            self.stats.documents_updated = result.get("updated", 0)
            self.stats.documents_unchanged = result.get("unchanged", 0)
            self.stats.documents_failed = result.get("failed", 0)

            # Update state
            self.state.total_fetched = self.stats.documents_fetched

            self.logger.info(f"Fetched {self.stats.documents_fetched} documents")
            self.logger.info(f"  - New: {self.stats.documents_new}")
            self.logger.info(f"  - Updated: {self.stats.documents_updated}")
            self.logger.info(f"  - Unchanged: {self.stats.documents_unchanged}")
            self.logger.info(f"  - Failed: {self.stats.documents_failed}")

    async def _phase_process_documents(self):
        """Phase 2: Process documents (chunk, embed, index)."""
        self.logger.info("Phase 2: Processing documents")

        if self.dry_run:
            print(f"\n[DRY RUN] Would process {self.stats.documents_fetched} documents")
            print("  - Chunk documents")
            print("  - Generate embeddings")
            print("  - Index in Azure Search")
            # Estimate cost
            estimated_chunks = self.stats.documents_fetched * 12  # Avg 12 chunks/doc
            estimated_cost = (
                (estimated_chunks * 1536) / 1000 * 0.0001
            )  # Ada-002 pricing
            print(f"  - Estimated cost: ${estimated_cost:.2f}")
            return

        async with get_db_session_ctx() as session:
            doc_repo = DocumentRepository(session)
            chunk_repo = ChunkRepository(session)

            # Get pending documents
            pending_docs = await doc_repo.get_documents_by_status("pending")

            if not pending_docs:
                self.logger.info("No pending documents to process")
                return

            self.logger.info(f"Processing {len(pending_docs)} pending documents")

            # Create progress bar
            self._create_progress_bar(
                "processing", len(pending_docs), "Processing documents"
            )

            # Process each document
            chunking_orchestrator = DocumentChunkingOrchestrator(session)
            indexing_orchestrator = ChunkIndexingOrchestrator(session)

            for doc in pending_docs:
                try:
                    # Skip if already processed (resume case)
                    if doc.url in self.state.processed_urls:
                        self._update_progress("processing")
                        continue

                    # Chunk document
                    chunk_result = await chunking_orchestrator.process_document(
                        document_id=doc.id,
                        generate_embeddings=False,
                        index_in_search=False,
                    )

                    chunks_created = chunk_result.get("chunks_created", 0)
                    self.stats.chunks_created += chunks_created
                    self.stats.documents_processed += 1

                    # Get chunks for this document
                    chunks = await chunk_repo.get_by_document_id(doc.id)

                    # Generate embeddings and index
                    if chunks:
                        chunk_ids = [c.id for c in chunks]
                        index_result = await indexing_orchestrator.index_chunks_by_ids(
                            chunk_ids=chunk_ids, batch_size=100
                        )

                        self.stats.embeddings_generated += index_result.get(
                            "embeddings_generated", 0
                        )
                        self.stats.chunks_indexed += index_result.get("uploaded", 0)
                        self.stats.chunks_index_failed += index_result.get("failed", 0)

                    # Update state
                    self.state.processed_urls.append(doc.url)
                    self.state.processed_count += 1

                    # Save state periodically (every 10 documents)
                    if self.state.processed_count % 10 == 0:
                        self.state.save(self.state_file)

                    self._update_progress("processing")

                except Exception as e:
                    self.logger.error(f"Failed to process document {doc.url}: {e}")
                    self.stats.documents_failed += 1
                    self._update_progress("processing")
                    continue

            # Commit all changes (embeddings, index uploads, document status updates)
            await session.commit()
            self.logger.info("Processing phase committed successfully")

            # Calculate embedding cost
            # Ada-002: $0.0001 per 1K tokens, 1536 dimensions per embedding
            self.stats.embedding_api_calls = (
                self.stats.embeddings_generated + 99
            ) // 100
            self.stats.estimated_embedding_cost = (
                self.stats.embeddings_generated * 1536 / 1000 * 0.0001
            )

            self.logger.info(f"Processed {self.stats.documents_processed} documents")
            self.logger.info(f"  - Chunks created: {self.stats.chunks_created}")
            self.logger.info(
                f"  - Embeddings generated: {self.stats.embeddings_generated}"
            )
            self.logger.info(f"  - Chunks indexed: {self.stats.chunks_indexed}")

    def _print_summary(self):
        """Print final statistics summary."""
        duration_min = self.stats.duration_seconds / 60

        print("\n" + "=" * 63)
        print(" " * 20 + "INGESTION COMPLETE")
        print("=" * 63)
        print(f"Source: {self.source}")
        print(f"Duration: {duration_min:.1f}m ({self.stats.duration_seconds:.0f}s)")
        print()

        # Documents fetched
        print("\U0001f4e5 DOCUMENTS FETCHED")
        print(f"\u251c\u2500 Total fetched: {self.stats.documents_fetched:,}")
        print(f"\u251c\u2500 New: {self.stats.documents_new:,}")
        print(f"\u251c\u2500 Updated: {self.stats.documents_updated:,}")
        print(f"\u251c\u2500 Unchanged: {self.stats.documents_unchanged:,}")
        print(f"\u2514\u2500 Failed: {self.stats.documents_failed:,}")
        print()

        # Processing stats (if applicable)
        if self.process and self.stats.documents_processed > 0:
            print("\U0001f4c4 PROCESSING")
            print(
                f"\u251c\u2500 Documents processed: {self.stats.documents_processed:,}"
            )
            print(f"\u251c\u2500 Chunks created: {self.stats.chunks_created:,}")
            print(f"\u2514\u2500 Avg chunks/doc: {self.stats.avg_chunks_per_doc():.1f}")
            print()

            # Embeddings
            print("\U0001f522 EMBEDDINGS")
            print(
                f"\u251c\u2500 Embeddings generated: {self.stats.embeddings_generated:,}"
            )
            print(
                f"\u251c\u2500 Estimated cost: ${self.stats.estimated_embedding_cost:.2f}"
            )
            print(f"\u2514\u2500 API calls: {self.stats.embedding_api_calls:,}")
            print()

            # Indexing
            print("\U0001f50d INDEXING")
            print(f"\u251c\u2500 Chunks indexed: {self.stats.chunks_indexed:,}")
            print(f"\u2514\u2500 Failed: {self.stats.chunks_index_failed:,}")
            print()

            # Cost estimate
            print("\U0001f4b0 COST ESTIMATE")
            print(
                f"\u2514\u2500 Embeddings: ${self.stats.estimated_embedding_cost:.2f}"
            )
            print()

        print(f"Log saved to: {self.log_file_path}")
        print("=" * 63)


def parse_args():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Bulk ingestion of documentation into RAG system",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Fetch and store only (fast, no costs)
  python scripts/bulk_ingest.py --source azure

  # Complete pipeline (fetch + process + embed + index)
  python scripts/bulk_ingest.py --source azure --process

  # Process only (skip fetch, use existing documents)
  python scripts/bulk_ingest.py --source azure --process-only

  # Clean database before fetch (useful for testing)
  python scripts/bulk_ingest.py --source azure --clean --limit 10

  # Test with limited documents
  python scripts/bulk_ingest.py --source azure --limit 10 --process

  # Dry run to preview
  python scripts/bulk_ingest.py --source azure --dry-run --limit 100

  # Resume interrupted ingestion
  python scripts/bulk_ingest.py --source azure --resume --process
        """,
    )

    # Source selection
    parser.add_argument(
        "--source",
        required=True,
        choices=["azure", "aws", "gcp"],
        help="Documentation source to ingest",
    )

    # Pipeline control
    parser.add_argument(
        "--process",
        action="store_true",
        help="Process documents immediately (chunk + embed + index)",
    )
    parser.add_argument(
        "--process-only",
        action="store_true",
        help="Skip fetching, only process documents already in database with status=pending",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Delete all existing documents from database before fetching (useful for testing)",
    )

    # Fetching method
    parser.add_argument(
        "--incremental",
        action="store_true",
        help="Use GitHub API for incremental updates (default: git clone)",
    )
    parser.add_argument(
        "--limit", type=int, help="Limit number of documents (for testing)"
    )

    # Control flow
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be done without making changes",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force re-ingestion even if content unchanged",
    )
    parser.add_argument(
        "--resume", action="store_true", help="Resume interrupted ingestion"
    )

    # Output control
    parser.add_argument(
        "--verbose",
        "-v",
        action="count",
        default=0,
        help="Increase verbosity (can be repeated: -v, -vv)",
    )
    parser.add_argument(
        "--log-file",
        type=str,
        help="Log file path (default: logs/bulk_ingest_TIMESTAMP.log)",
    )
    parser.add_argument(
        "--no-progress",
        action="store_true",
        help="Disable progress bars (for logging/CI)",
    )

    return parser.parse_args()


async def main():
    """Main entry point."""
    args = parse_args()

    # Auto-enable process when process_only is used
    if args.process_only:
        args.process = True

    orchestrator = BulkIngestionOrchestrator(
        source=args.source,
        limit=args.limit,
        incremental=args.incremental,
        force=args.force,
        dry_run=args.dry_run,
        resume=args.resume,
        process=args.process,
        process_only=args.process_only,
        clean=args.clean,
        verbose=args.verbose,
        log_file=args.log_file,
        no_progress=args.no_progress,
    )

    try:
        await orchestrator.run()
        sys.exit(0)
    except KeyboardInterrupt:
        print("\n\nInterrupted by user. State saved for resume.")
        sys.exit(130)
    except Exception as e:
        print(f"\nFatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
