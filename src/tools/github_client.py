"""
GitHub API client for fetching documentation from GitHub repositories.

This module provides a wrapper around PyGithub for fetching Markdown files
and their metadata from GitHub repositories.
"""

import time
from typing import Optional, List, Dict, Any

from github import Github, Auth, Repository, ContentFile, GithubException

from utils.config import settings
import logging

logger = logging.getLogger(__name__)


class GitHubClient:
    """
    Client for interacting with GitHub API to fetch documentation files.

    Handles authentication, rate limiting, and provides convenient methods
    for fetching repository contents.
    """

    def __init__(
        self, personal_access_token: Optional[str] = None, rate_limit_delay: float = 0.5
    ):
        """
        Initialize GitHub client with authentication.

        Args:
            personal_access_token: GitHub PAT. If None, reads from settings.
            rate_limit_delay: Delay between API requests in seconds.
        """
        token = personal_access_token or settings.github.personal_access_token
        self.github = Github(auth=Auth.Token(token))
        self.rate_limit_delay = rate_limit_delay
        logger.info("GitHub client initialized")

    def get_repository(self, owner: str, repo_name: str) -> Repository.Repository:
        """
        Get a GitHub repository object.

        Args:
            owner: Repository owner (e.g., "MicrosoftDocs")
            repo_name: Repository name (e.g., "azure-docs")

        Returns:
            Repository object

        Raises:
            GithubException: If repository not found or access denied
        """
        try:
            repo = self.github.get_repo(f"{owner}/{repo_name}")
            logger.info(f"Retrieved repository: {owner}/{repo_name}")
            return repo
        except GithubException as e:
            logger.error(f"Failed to get repository {owner}/{repo_name}: {e}")
            raise

    def get_markdown_files(
        self,
        repo: Repository.Repository,
        base_path: str = "",
        recursive: bool = True,
        limit: Optional[int] = None,
    ) -> List[ContentFile.ContentFile]:
        """
        Get all Markdown files from a repository path.

        Args:
            repo: Repository object
            base_path: Base path within repository (e.g., "articles")
            recursive: If True, search recursively in subdirectories
            limit: Maximum number of files to return (None for unlimited)

        Returns:
            List of ContentFile objects for .md files
        """
        markdown_files = []

        try:
            contents = repo.get_contents(base_path)

            while contents:
                file_content = contents.pop(0)

                # Rate limiting
                time.sleep(self.rate_limit_delay)

                if file_content.type == "dir" and recursive:
                    # Add directory contents to queue
                    try:
                        dir_contents = repo.get_contents(file_content.path)
                        contents.extend(dir_contents)
                    except GithubException as e:
                        logger.warning(
                            f"Could not access directory {file_content.path}: {e}"
                        )
                        continue

                elif file_content.type == "file" and file_content.name.endswith(".md"):
                    markdown_files.append(file_content)
                    logger.debug(f"Found markdown file: {file_content.path}")

                    # Check limit
                    if limit and len(markdown_files) >= limit:
                        logger.info(f"Reached limit of {limit} files")
                        break

            logger.info(
                f"Found {len(markdown_files)} markdown files in {repo.full_name}/{base_path}"
            )
            return markdown_files

        except GithubException as e:
            logger.error(f"Error fetching markdown files from {base_path}: {e}")
            raise

    def get_file_content(self, file: ContentFile.ContentFile) -> str:
        """
        Get decoded content of a file.

        Args:
            file: ContentFile object

        Returns:
            Decoded file content as string (sanitized to remove null bytes)

        Raises:
            GithubException: If content cannot be fetched
        """
        try:
            # Rate limiting
            time.sleep(self.rate_limit_delay)

            raw_content = file.decoded_content

            # Try to detect encoding from BOM
            if raw_content.startswith(b"\xff\xfe"):  # UTF-16 LE BOM
                content = raw_content.decode("utf-16-le")
                logger.debug(f"Decoded {file.path} as UTF-16 LE")
            elif raw_content.startswith(b"\xfe\xff"):  # UTF-16 BE BOM
                content = raw_content.decode("utf-16-be")
                logger.debug(f"Decoded {file.path} as UTF-16 BE")
            elif raw_content.startswith(b"\xef\xbb\xbf"):  # UTF-8 BOM
                content = raw_content[3:].decode("utf-8")
                logger.debug(f"Decoded {file.path} as UTF-8 with BOM")
            else:
                # Try UTF-8 first (most common)
                try:
                    content = raw_content.decode("utf-8")
                    logger.debug(f"Decoded {file.path} as UTF-8")
                except UnicodeDecodeError:
                    # Fallback to latin-1
                    logger.warning(
                        f"Could not decode {file.path} as UTF-8, trying latin-1"
                    )
                    content = raw_content.decode("latin-1")
                    logger.debug(f"Decoded {file.path} as latin-1")

            # Sanitize: remove null bytes that PostgreSQL can't handle
            if "\x00" in content:
                logger.warning(
                    f"Removing {content.count(chr(0))} null bytes from {file.path}"
                )
                content = content.replace("\x00", "")

            logger.debug(f"Retrieved content for {file.path} ({len(content)} bytes)")
            return content

        except GithubException as e:
            logger.error(f"Error fetching content for {file.path}: {e}")
            raise

    def get_file_metadata(self, file: ContentFile.ContentFile) -> Dict[str, Any]:
        """
        Extract metadata from a GitHub ContentFile.

        Args:
            file: ContentFile object

        Returns:
            Dictionary with file metadata
        """
        return {
            "path": file.path,
            "name": file.name,
            "size": file.size,
            "sha": file.sha,
            "download_url": file.download_url,
            "html_url": file.html_url,
        }

    def get_rate_limit(self) -> Dict[str, Any]:
        """
        Get current API rate limit status.

        Returns:
            Dictionary with rate limit information
        """
        rate_limit = self.github.get_rate_limit()

        # PyGithub 2.x returns resources dict, not attributes
        if hasattr(rate_limit, "core"):
            core = rate_limit.core
            return {
                "limit": core.limit,
                "remaining": core.remaining,
                "reset_time": core.reset,
            }
        else:
            # Fallback for different PyGithub versions
            return {
                "limit": rate_limit.rate.limit,
                "remaining": rate_limit.rate.remaining,
                "reset_time": rate_limit.rate.reset,
            }

    def check_and_wait_for_rate_limit(self):
        """
        Check rate limit and wait if necessary.

        Raises:
            RateLimitExceededException: If rate limit exceeded and reset time is far
        """
        rate_info = self.get_rate_limit()

        if rate_info["remaining"] < 10:
            reset_time = rate_info["reset_time"]
            wait_seconds = (reset_time - time.time()).total_seconds()

            if wait_seconds > 0:
                logger.warning(
                    f"Rate limit low ({rate_info['remaining']} remaining). Waiting {wait_seconds}s"
                )
                time.sleep(wait_seconds + 1)
            else:
                logger.info(
                    f"Rate limit: {rate_info['remaining']}/{rate_info['limit']} remaining"
                )

    def close(self):
        """Close the GitHub client connection."""
        # PyGithub doesn't require explicit closing, but we provide this for consistency
        logger.info("GitHub client closed")
