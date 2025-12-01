"""
GitHub-based document fetcher for Markdown documentation.

This module provides a document fetcher that retrieves Markdown files from
GitHub repositories using the GitHub API.
"""

from typing import List, Optional, Dict, Any
from pathlib import Path

from github import GithubException

from tools.github_client import GitHubClient
from logic.fetching.base_document_fetcher import (
    BaseDocumentFetcher,
    DocumentFetchResult,
)
from utils.config import settings
import logging

logger = logging.getLogger(__name__)


class GitHubDocumentFetcher(BaseDocumentFetcher):
    """
    Fetches Markdown documentation from GitHub repositories.

    This fetcher is generic and configuration-driven - it can work with any
    GitHub repository by providing owner and repo name.

    Example:
        fetcher = GitHubDocumentFetcher("azure", "MicrosoftDocs", "azure-docs")
        documents = fetcher.fetch_documents(limit=10)
    """

    def __init__(
        self,
        source_name: str,
        owner: str,
        repo_name: str,
        base_path: str = "",
        github_client: Optional[GitHubClient] = None,
    ):
        """
        Initialize GitHub document fetcher.

        Args:
            source_name: Name of the source (e.g., "azure", "aws")
            owner: Repository owner (e.g., "MicrosoftDocs")
            repo_name: Repository name (e.g., "azure-docs")
            base_path: Base path within repo to search (e.g., "articles")
            github_client: Optional GitHub client (creates one if None)
        """
        super().__init__(source_name)
        self.owner = owner
        self.repo_name = repo_name
        self.base_path = base_path

        # Initialize GitHub client
        if github_client:
            self.github_client = github_client
        else:
            rate_limit_delay = settings.github.get("rate_limit_delay", 0.5)
            self.github_client = GitHubClient(rate_limit_delay=rate_limit_delay)

        self.logger.info(
            f"Initialized GitHub fetcher for {owner}/{repo_name} "
            f"(base_path: {base_path or 'root'})"
        )

    def fetch_documents(
        self, limit: Optional[int] = None, recursive: bool = True, **kwargs
    ) -> List[DocumentFetchResult]:
        """
        Fetch Markdown documents from the GitHub repository.

        Args:
            limit: Maximum number of documents to fetch (None for all)
            recursive: If True, search recursively in subdirectories
            **kwargs: Additional parameters (ignored)

        Returns:
            List of DocumentFetchResult objects

        Raises:
            GithubException: If repository access fails
        """
        results = []

        try:
            # Get repository
            repo = self.github_client.get_repository(self.owner, self.repo_name)

            # Get Markdown files
            self.logger.info(
                f"Fetching markdown files from {self.owner}/{self.repo_name}/{self.base_path or 'root'}"
            )
            markdown_files = self.github_client.get_markdown_files(
                repo=repo,
                base_path=self.base_path,
                recursive=recursive,
                limit=limit,
            )

            # Fetch content for each file
            for file in markdown_files:
                try:
                    result = self._fetch_file(file)
                    results.append(result)
                except Exception as e:
                    self.logger.error(f"Error fetching {file.path}: {e}")
                    results.append(
                        DocumentFetchResult(
                            url=file.html_url,
                            title=file.name,
                            content="",
                            success=False,
                            error=str(e),
                        )
                    )

            self.logger.info(
                f"Fetched {len(results)} documents from {self.owner}/{self.repo_name}"
            )
            return results

        except GithubException as e:
            self.logger.error(f"GitHub API error: {e}")
            raise

    def fetch_single_document(self, document_id: str, **kwargs) -> DocumentFetchResult:
        """
        Fetch a single document by its file path.

        Args:
            document_id: File path within the repository (e.g., "articles/compute/vm.md")
            **kwargs: Additional parameters (ignored)

        Returns:
            DocumentFetchResult object

        Raises:
            GithubException: If file not found or access fails
        """
        try:
            # Get repository
            repo = self.github_client.get_repository(self.owner, self.repo_name)

            # Get file content
            file = repo.get_contents(document_id)

            if file.type != "file" or not file.name.endswith(".md"):
                raise ValueError(f"{document_id} is not a Markdown file")

            return self._fetch_file(file)

        except GithubException as e:
            self.logger.error(f"Error fetching {document_id}: {e}")
            return DocumentFetchResult(
                url=f"https://github.com/{self.owner}/{self.repo_name}/blob/main/{document_id}",
                title=Path(document_id).name,
                content="",
                success=False,
                error=str(e),
            )

    def _fetch_file(self, file) -> DocumentFetchResult:
        """
        Fetch content and metadata for a single file.

        Args:
            file: GitHub ContentFile object

        Returns:
            DocumentFetchResult with content and metadata
        """
        try:
            # Get file content
            content = self.github_client.get_file_content(file)

            # Extract title from frontmatter or filename
            title = self._extract_title(content, file.name)

            # Get file metadata
            file_metadata = self.github_client.get_file_metadata(file)

            # Build URL (use html_url from GitHub)
            url = file.html_url

            # Extract additional metadata from frontmatter
            frontmatter_metadata = self._extract_frontmatter(content)

            # Combine metadata
            metadata = {
                **file_metadata,
                **frontmatter_metadata,
                "repository": f"{self.owner}/{self.repo_name}",
                "source": self.source_name,
            }

            return DocumentFetchResult(
                url=url,
                title=title,
                content=content,
                content_type="markdown",
                metadata=metadata,
                git_sha=file.sha,
                success=True,
            )

        except Exception as e:
            self.logger.error(f"Error processing file {file.path}: {e}")
            return DocumentFetchResult(
                url=file.html_url,
                title=file.name,
                content="",
                success=False,
                error=str(e),
            )

    def get_source_info(self) -> Dict[str, Any]:
        """
        Get information about this GitHub source.

        Returns:
            Dictionary with source metadata
        """
        return {
            **super().get_source_info(),
            "repository": f"{self.owner}/{self.repo_name}",
            "base_path": self.base_path,
        }

    def close(self):
        """Close the GitHub client."""
        if self.github_client:
            self.github_client.close()


def get_azure_github_fetcher() -> GitHubDocumentFetcher:
    """
    Factory function to create an Azure docs GitHub fetcher from configuration.

    Returns:
        Configured GitHubDocumentFetcher for Azure docs
    """
    azure_config = settings.github.repos.azure
    return GitHubDocumentFetcher(
        source_name="azure",
        owner=azure_config.owner,
        repo_name=azure_config.name,
        base_path=azure_config.get("base_path", ""),
    )


def get_github_fetcher_for_source(source: str) -> GitHubDocumentFetcher:
    """
    Factory function to create a GitHub fetcher for a given source from configuration.

    Args:
        source: Source name (e.g., "azure", "aws_ec2", "aws_s3")

    Returns:
        Configured GitHubDocumentFetcher

    Raises:
        ValueError: If source not configured
    """
    source_config = getattr(settings.github.repos, source, None)
    if not source_config:
        raise ValueError(f"No GitHub configuration found for source: {source}")

    # Apply AWS defaults if source starts with "aws_"
    if source.startswith("aws_"):
        aws_defaults = getattr(settings.github, "aws_defaults", None)
        if aws_defaults:
            owner = source_config.get("owner", aws_defaults.owner)
            base_path = source_config.get("base_path", aws_defaults.base_path)
        else:
            owner = source_config.owner
            base_path = source_config.get("base_path", "")
    else:
        owner = source_config.owner
        base_path = source_config.get("base_path", "")

    return GitHubDocumentFetcher(
        source_name=source,
        owner=owner,
        repo_name=source_config.name,
        base_path=base_path,
    )
