"""
Git repository-based document fetcher for bulk ingestion.

This fetcher clones entire GitHub repositories to fetch documents efficiently
for initial bulk ingestion. It's much faster than API-based fetching for large
repositories but requires temporary disk storage.

Use this for:
- Initial bulk ingestion of large repositories
- Fetching thousands of documents at once

Use GitHubDocumentFetcher (API-based) for:
- Incremental updates
- Fetching specific documents
- Small batches
"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional

from tqdm import tqdm

from logic.fetching.base_document_fetcher import (
    BaseDocumentFetcher,
    DocumentFetchResult,
)
from utils.config import settings
import logging

logger = logging.getLogger(__name__)


class GitRepoFetcher(BaseDocumentFetcher):
    """
    Document fetcher that clones Git repositories for bulk ingestion.

    This fetcher is optimized for initial bulk ingestion of large repositories.
    It clones the repository to a temporary directory, walks the filesystem
    to find Markdown files, and extracts git metadata.

    Advantages over API fetching:
    - Much faster for bulk operations (minutes vs hours)
    - No API rate limits
    - More efficient for large repositories

    Disadvantages:
    - Requires temporary disk storage
    - Downloads entire repo (not just .md files)
    - More complex cleanup
    """

    def __init__(
        self,
        source_name: str,
        repo_url: str,
        base_path: str = "",
        branch: str = "main",
        temp_dir: Optional[str] = None,
        shallow_clone: bool = True,
    ):
        """
        Initialize Git repository fetcher.

        Args:
            source_name: Name of the source (e.g., "azure", "aws")
            repo_url: Git repository URL (https or ssh)
            base_path: Subdirectory within repo to search (e.g., "articles")
            branch: Branch to clone (default: "main")
            temp_dir: Directory for temporary clone (default: system temp)
            shallow_clone: If True, does shallow clone (faster, no history)
        """
        super().__init__(source_name)
        self.repo_url = repo_url
        self.base_path = base_path
        self.branch = branch
        self.temp_dir = temp_dir or tempfile.gettempdir()
        self.shallow_clone = shallow_clone
        self.repo_path: Optional[Path] = None

    def fetch_documents(
        self, limit: Optional[int] = None, file_pattern: str = "**/*.md,**/*.adoc"
    ) -> List[DocumentFetchResult]:
        """
        Clone repository and fetch all Markdown and AsciiDoc documents.

        Args:
            limit: Maximum number of documents to fetch (for testing)
            file_pattern: Glob pattern for files to fetch (default: "**/*.md,**/*.adoc")
                         Can use multiple patterns separated by comma

        Returns:
            List of DocumentFetchResult objects
        """
        try:
            # Clone repository
            self._clone_repository()

            # Support multiple file patterns (e.g., "**/*.md,**/*.adoc")
            patterns = [p.strip() for p in file_pattern.split(",")]

            # Find all matching files
            all_files = []
            for pattern in patterns:
                files = self._find_markdown_files(pattern)
                all_files.extend(files)

            # Remove duplicates while preserving order
            seen = set()
            markdown_files = []
            for f in all_files:
                if f not in seen:
                    seen.add(f)
                    markdown_files.append(f)

            logger.info(
                f"Found {len(markdown_files)} documentation files in repository"
            )

            # Limit if specified
            if limit:
                markdown_files = markdown_files[:limit]
                logger.info(f"Limited to {limit} files")

            # Fetch documents with progress bar
            results = []
            for file_path in tqdm(
                markdown_files,
                desc="Reading and processing files",
                unit="file",
                leave=False,
                dynamic_ncols=True,
            ):
                try:
                    result = self._fetch_file(file_path)
                    results.append(result)
                except Exception as e:
                    logger.error(f"Failed to fetch {file_path}: {e}")
                    results.append(
                        DocumentFetchResult(
                            url=self._get_github_url(file_path),
                            title=file_path.stem,
                            content="",
                            content_type="markdown",
                            metadata={
                                "path": str(file_path),
                                "source": self.source_name,
                            },
                            success=False,
                            error=str(e),
                        )
                    )

            logger.info(
                f"Successfully fetched {sum(1 for r in results if r.success)}/{len(results)} documents"
            )
            return results

        finally:
            # Always cleanup
            self._cleanup()

    def fetch_single_document(self, document_id: str) -> DocumentFetchResult:
        """
        Fetch a single document by path.

        Args:
            document_id: Relative path to document within repository

        Returns:
            DocumentFetchResult
        """
        try:
            # Clone repository
            self._clone_repository()

            # Build full path
            file_path = self.repo_path / document_id

            if not file_path.exists():
                return DocumentFetchResult(
                    url=self._get_github_url(file_path),
                    title=file_path.stem,
                    content="",
                    content_type="markdown",
                    metadata={"path": document_id, "source": self.source_name},
                    success=False,
                    error=f"File not found: {document_id}",
                )

            return self._fetch_file(file_path)

        finally:
            self._cleanup()

    def _clone_repository(self):
        """Clone the Git repository to a temporary directory."""
        # Create unique temp directory for this clone
        repo_name = self.repo_url.split("/")[-1].replace(".git", "")
        clone_dir = Path(self.temp_dir) / f"pac_clone_{repo_name}_{os.getpid()}"

        if clone_dir.exists():
            logger.warning(f"Clone directory already exists, removing: {clone_dir}")
            shutil.rmtree(clone_dir)

        clone_dir.mkdir(parents=True, exist_ok=True)
        self.repo_path = clone_dir

        logger.info(f"Cloning repository: {self.repo_url}")
        logger.info(f"Clone directory: {clone_dir}")

        # Build git clone command
        cmd = ["git", "clone"]

        if self.shallow_clone:
            cmd.extend(["--depth", "1"])

        cmd.extend(["--branch", self.branch, self.repo_url, str(clone_dir)])

        # Execute clone
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300,  # 5 minute timeout
            )

            if result.returncode != 0:
                raise RuntimeError(f"Git clone failed: {result.stderr}")

            logger.info(f"Successfully cloned repository to {clone_dir}")

        except subprocess.TimeoutExpired:
            raise RuntimeError("Git clone timed out after 5 minutes")
        except Exception as e:
            raise RuntimeError(f"Git clone failed: {e}")

    def _find_markdown_files(self, pattern: str = "**/*.md") -> List[Path]:
        """
        Find all Markdown files in the repository.

        Args:
            pattern: Glob pattern for finding files

        Returns:
            List of Path objects
        """
        if not self.repo_path:
            raise RuntimeError("Repository not cloned")

        # Start from base_path if specified
        search_path = (
            self.repo_path / self.base_path if self.base_path else self.repo_path
        )

        if not search_path.exists():
            logger.warning(f"Base path does not exist: {search_path}")
            return []

        # Find all matching files
        markdown_files = list(search_path.glob(pattern))

        # Filter out hidden directories (like .git)
        markdown_files = [
            f
            for f in markdown_files
            if not any(part.startswith(".") for part in f.parts)
        ]

        return markdown_files

    def _fetch_file(self, file_path: Path) -> DocumentFetchResult:
        """
        Fetch content and metadata for a single file.

        Args:
            file_path: Path to file

        Returns:
            DocumentFetchResult
        """
        # Read file content with proper encoding detection
        raw_content = file_path.read_bytes()

        # Try to detect encoding from BOM
        if raw_content.startswith(b"\xff\xfe"):  # UTF-16 LE BOM
            content = raw_content.decode("utf-16-le")
            logger.debug(f"Decoded {file_path} as UTF-16 LE")
        elif raw_content.startswith(b"\xfe\xff"):  # UTF-16 BE BOM
            content = raw_content.decode("utf-16-be")
            logger.debug(f"Decoded {file_path} as UTF-16 BE")
        elif raw_content.startswith(b"\xef\xbb\xbf"):  # UTF-8 BOM
            content = raw_content[3:].decode("utf-8")
            logger.debug(f"Decoded {file_path} as UTF-8 with BOM")
        else:
            # Try UTF-8 first (most common)
            try:
                content = raw_content.decode("utf-8")
            except UnicodeDecodeError:
                # Fallback to latin-1
                logger.warning(f"UTF-8 decode failed for {file_path}, trying latin-1")
                content = raw_content.decode("latin-1")

        # Sanitize: remove null bytes that PostgreSQL can't handle
        if "\x00" in content:
            logger.warning(
                f"Removing {content.count(chr(0))} null bytes from {file_path}"
            )
            content = content.replace("\x00", "")

        # Get relative path from repo root
        relative_path = file_path.relative_to(self.repo_path)

        # Get git SHA for this file
        git_sha = self._get_git_sha(relative_path)

        # Extract title
        title = self._extract_title(content, file_path.name)

        # Extract frontmatter metadata
        frontmatter = self._extract_frontmatter(content)

        # Build metadata
        metadata = {
            "path": str(relative_path),
            "source": self.source_name,
            "filename": file_path.name,
            **frontmatter,
        }

        # Build GitHub URL
        github_url = self._get_github_url(relative_path)

        return DocumentFetchResult(
            url=github_url,
            title=title,
            content=content,
            content_type="markdown",
            metadata=metadata,
            git_sha=git_sha,
            success=True,
        )

    def _get_git_sha(self, relative_path: Path) -> Optional[str]:
        """
        Get git SHA for a specific file.

        Args:
            relative_path: Path relative to repo root

        Returns:
            Git SHA or None if unavailable
        """
        try:
            result = subprocess.run(
                ["git", "log", "-1", "--format=%H", "--", str(relative_path)],
                cwd=self.repo_path,
                capture_output=True,
                text=True,
                timeout=10,
            )

            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip()

            return None

        except Exception as e:
            logger.warning(f"Failed to get git SHA for {relative_path}: {e}")
            return None

    def _get_github_url(self, relative_path: Path) -> str:
        """
        Construct GitHub web URL for a file.

        Args:
            relative_path: Path relative to repo root

        Returns:
            GitHub web URL
        """
        # Convert git URL to web URL
        # https://github.com/owner/repo.git -> https://github.com/owner/repo
        base_url = self.repo_url.replace(".git", "")

        # Build blob URL
        return f"{base_url}/blob/{self.branch}/{relative_path}"

    def _cleanup(self):
        """Remove temporary clone directory."""
        if self.repo_path and self.repo_path.exists():
            logger.info(f"Cleaning up clone directory: {self.repo_path}")
            try:
                shutil.rmtree(self.repo_path)
            except Exception as e:
                logger.error(f"Failed to cleanup {self.repo_path}: {e}")


def get_azure_git_fetcher() -> GitRepoFetcher:
    """
    Factory function to create Azure Git fetcher from settings.

    Returns:
        GitRepoFetcher configured for Azure docs
    """
    azure_config = settings.github.repos.azure
    github_config = settings.github

    # Build GitHub URL
    repo_url = f"https://github.com/{azure_config.owner}/{azure_config.name}.git"

    return GitRepoFetcher(
        source_name="azure",
        repo_url=repo_url,
        base_path=azure_config.base_path,
        branch=getattr(azure_config, "branch", github_config.default_branch),
        temp_dir=getattr(github_config, "temp_clone_dir", None),
        shallow_clone=getattr(github_config, "shallow_clone", True),
    )


def get_git_fetcher_for_source(source: str) -> GitRepoFetcher:
    """
    Factory function to create Git fetcher for any configured source.

    Args:
        source: Source name (e.g., "azure", "aws_ec2", "aws_s3")

    Returns:
        GitRepoFetcher instance

    Raises:
        ValueError: If source not configured
    """
    github_config = settings.github
    source_config = getattr(github_config.repos, source, None)

    if not source_config:
        raise ValueError(f"No Git fetcher configuration found for source: {source}")

    # Apply AWS defaults if source starts with "aws_"
    if source.startswith("aws_"):
        aws_defaults = getattr(github_config, "aws_defaults", None)
        if aws_defaults:
            owner = source_config.get("owner", aws_defaults.owner)
            base_path = source_config.get("base_path", aws_defaults.base_path)
            branch = source_config.get("branch", aws_defaults.branch)
        else:
            owner = source_config.owner
            base_path = source_config.base_path
            branch = getattr(source_config, "branch", github_config.default_branch)
    else:
        owner = source_config.owner
        base_path = source_config.base_path
        branch = getattr(source_config, "branch", github_config.default_branch)

    # Construct repo URL
    repo_url = f"https://github.com/{owner}/{source_config.name}.git"

    return GitRepoFetcher(
        source_name=source,
        repo_url=repo_url,
        base_path=base_path,
        branch=branch,
        temp_dir=getattr(github_config, "temp_clone_dir", None),
        shallow_clone=getattr(github_config, "shallow_clone", True),
    )
