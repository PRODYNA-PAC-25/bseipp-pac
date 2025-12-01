"""
Helper script for bulk AWS documentation ingestion.

This script ingests documentation from all configured AWS repositories using
the existing ingestion infrastructure with progress bars.

Usage:
    # Ingest all AWS docs with immediate processing
    cd src && poetry run python scripts/ingest_aws_docs.py

    # Ingest with limit per repository (for testing)
    cd src && poetry run python scripts/ingest_aws_docs.py --limit 10

    # Fetch only (skip processing/embedding)
    cd src && poetry run python scripts/ingest_aws_docs.py --no-process

    # Use GitHub API instead of git clone
    cd src && poetry run python scripts/ingest_aws_docs.py --use-api

    # Disable progress bars (for CI/logging)
    cd src && poetry run python scripts/ingest_aws_docs.py --no-progress
"""

import asyncio
import argparse
import sys
from pathlib import Path
from typing import Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from tqdm import tqdm

# Add src directory to path
script_dir = Path(__file__).parent.resolve()
src_dir = script_dir.parent
if str(src_dir) not in sys.path:
    sys.path.insert(0, str(src_dir))

from applications.ingestion.ingest_documents import ingest_documents  # noqa: E402
from tools.database import get_db_session  # noqa: E402
from utils.logging import Logger  # noqa: E402
from utils.config import settings  # noqa: E402

logger = Logger.get_logger(suffix="aws_ingestion")

# All AWS repository sources configured in settings.toml
AWS_SOURCES = [
    # Core Compute & Networking
    "aws_ec2",
    "aws_lambda",
    "aws_ecs",
    "aws_eks",
    "aws_elastic_beanstalk",
    "aws_vpc",
    # Storage
    "aws_s3",
    "aws_efs",
    # Databases
    "aws_rds",
    "aws_dynamodb",
    "aws_aurora",
    "aws_redshift",
    "aws_elasticache",
    # Security & Identity
    "aws_iam",
    "aws_kms",
    "aws_secrets_manager",
    "aws_waf",
    # Monitoring & Management
    "aws_cloudwatch",
    "aws_cloudtrail",
    "aws_systems_manager",
    "aws_cloudformation",
    # Application Integration
    "aws_sqs",
    "aws_sns",
    "aws_eventbridge",
    # Analytics & ML
    "aws_sagemaker",
    "aws_athena",
    "aws_glue",
    # Developer Tools
    "aws_codepipeline",
    "aws_codebuild",
    "aws_codedeploy",
]


async def ingest_all_aws_docs(
    db_session: AsyncSession,
    limit_per_repo: int | None = None,
    use_bulk_clone: bool = True,
    process_immediately: bool = True,
    no_progress: bool = False,
) -> Dict[str, Any]:
    """
    Ingest documentation from all configured AWS repositories.

    Args:
        db_session: Async database session
        limit_per_repo: Limit documents per repository (for testing)
        use_bulk_clone: Use git clone (fast) vs GitHub API (selective)
        process_immediately: Process documents immediately (chunk + embed + index)
        no_progress: Disable progress bars (for CI/logging)

    Returns:
        Dictionary with aggregated statistics
    """
    total_stats = {
        "repositories": len(AWS_SOURCES),
        "successful": 0,
        "failed": 0,
        "new_documents": 0,
        "updated_documents": 0,
        "unchanged_documents": 0,
        "failed_repositories": [],
    }

    print("\n" + "=" * 80)
    print("AWS Documentation Ingestion")
    print("=" * 80)
    print(f"Repositories: {len(AWS_SOURCES)}")
    print(
        f"Mode: {'Git Clone (bulk)' if use_bulk_clone else 'GitHub API (incremental)'}"
    )
    print(f"Limit per repo: {limit_per_repo or 'None (fetch all)'}")
    print(f"Process immediately: {process_immediately}")
    print("=" * 80 + "\n")

    # Create progress bar for repositories
    pbar = tqdm(
        AWS_SOURCES,
        desc="Ingesting AWS repositories",
        unit="repo",
        disable=no_progress,
        leave=True,
        dynamic_ncols=True,
    )

    for source in pbar:
        try:
            pbar.set_description(f"Ingesting {source}")

            # Verify configuration exists
            source_config = getattr(settings.github.repos, source, None)
            if not source_config:
                logger.warning(f"⚠️  Configuration not found for {source}, skipping")
                total_stats["failed"] += 1
                total_stats["failed_repositories"].append(
                    {"source": source, "error": "Configuration not found"}
                )
                pbar.set_postfix_str("❌ Config not found")
                continue

            # Show repository being cloned
            pbar.set_postfix_str(f"Cloning {source_config.name}...")

            # Ingest documents
            stats = await ingest_documents(
                db_session=db_session,
                source=source,
                use_bulk_clone=use_bulk_clone,
                limit=limit_per_repo,
                process_immediately=process_immediately,
            )

            # Aggregate statistics
            total_stats["new_documents"] += stats.get("new", 0)
            total_stats["updated_documents"] += stats.get("updated", 0)
            total_stats["unchanged_documents"] += stats.get("unchanged", 0)
            total_stats["successful"] += 1

            # Update progress with success stats
            pbar.set_postfix_str(
                f"✓ {stats.get('new', 0)}N {stats.get('updated', 0)}U {stats.get('unchanged', 0)}S"
            )

        except Exception as e:
            logger.error(f"   ✗ Failed to ingest {source}: {str(e)}", exc_info=True)
            total_stats["failed"] += 1
            total_stats["failed_repositories"].append(
                {"source": source, "error": str(e)}
            )
            pbar.set_postfix_str(f"❌ {str(e)[:50]}")
            continue

    pbar.close()

    # Final summary
    print("\n" + "=" * 80)
    print("AWS Documentation Ingestion Complete")
    print("=" * 80)
    print(
        f"Repositories processed: {total_stats['successful']}/{total_stats['repositories']}"
    )
    print(f"Failed repositories: {total_stats['failed']}")
    print(f"Total new documents: {total_stats['new_documents']}")
    print(f"Total updated documents: {total_stats['updated_documents']}")
    print(f"Total unchanged documents: {total_stats['unchanged_documents']}")

    if total_stats["failed_repositories"]:
        print("\nFailed repositories:")
        for failed in total_stats["failed_repositories"]:
            print(f"  - {failed['source']}: {failed['error']}")

    print("=" * 80 + "\n")

    return total_stats


async def main():
    """Main entry point for AWS documentation ingestion."""
    parser = argparse.ArgumentParser(
        description="Ingest AWS documentation from all configured repositories"
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limit documents per repository (for testing)",
    )
    parser.add_argument(
        "--use-api",
        action="store_true",
        help="Use GitHub API instead of git clone (slower but more selective)",
    )
    parser.add_argument(
        "--no-process",
        action="store_true",
        help="Skip processing (chunking, embedding, indexing)",
    )
    parser.add_argument(
        "--no-progress",
        action="store_true",
        help="Disable progress bars (for CI/logging)",
    )

    args = parser.parse_args()

    # Get database session
    async for db in get_db_session():
        try:
            stats = await ingest_all_aws_docs(
                db_session=db,
                limit_per_repo=args.limit,
                use_bulk_clone=not args.use_api,
                process_immediately=not args.no_process,
                no_progress=args.no_progress,
            )

            # Exit code based on success
            if stats["failed"] > 0:
                exit(1)
            else:
                exit(0)

        except Exception as e:
            logger.error(f"Fatal error during ingestion: {str(e)}", exc_info=True)
            exit(1)


if __name__ == "__main__":
    asyncio.run(main())
