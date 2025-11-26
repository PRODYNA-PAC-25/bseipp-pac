"""
Unit tests for GitHub document fetcher.

Tests the GitHub API integration for fetching Markdown documentation
from GitHub repositories.
"""

import pytest
from unittest.mock import Mock, patch
from github import GithubException

from logic.scraping.github_fetcher import (
    GitHubDocumentFetcher,
    get_azure_github_fetcher,
    get_github_fetcher_for_source,
)
from logic.scraping.base_document_fetcher import DocumentFetchResult
from tools.github_client import GitHubClient


class TestGitHubClient:
    """Test cases for GitHubClient."""

    def test_initialization(self, mock_github_client):
        """Test GitHub client initializes correctly."""
        assert mock_github_client.rate_limit_delay == 0.5
        assert mock_github_client.github is not None

    def test_get_repository_success(self, mock_github_client, mock_repo):
        """Test successful repository retrieval."""
        mock_github_client.github.get_repo.return_value = mock_repo

        repo = mock_github_client.get_repository("MicrosoftDocs", "azure-docs")

        assert repo is not None
        assert repo.full_name == "MicrosoftDocs/azure-docs"
        mock_github_client.github.get_repo.assert_called_once_with(
            "MicrosoftDocs/azure-docs"
        )

    def test_get_repository_not_found(self, mock_github_client):
        """Test repository retrieval with 404."""
        mock_github_client.github.get_repo.side_effect = GithubException(
            404, {"message": "Not Found"}, None
        )

        with pytest.raises(GithubException):
            mock_github_client.get_repository("Invalid", "repo")

    def test_get_rate_limit(self, mock_github_client):
        """Test rate limit information retrieval."""
        mock_rate_limit = Mock()
        mock_rate_limit.core = Mock(limit=5000, remaining=4969, reset=Mock())
        mock_github_client.github.get_rate_limit.return_value = mock_rate_limit

        rate_info = mock_github_client.get_rate_limit()

        assert rate_info["limit"] == 5000
        assert rate_info["remaining"] == 4969
        assert "reset_time" in rate_info


class TestGitHubDocumentFetcher:
    """Test cases for GitHubDocumentFetcher."""

    def test_initialization(self, mock_github_client):
        """Test fetcher initializes correctly."""
        fetcher = GitHubDocumentFetcher(
            source_name="azure",
            owner="MicrosoftDocs",
            repo_name="azure-docs",
            base_path="articles",
            github_client=mock_github_client,
        )

        assert fetcher.source_name == "azure"
        assert fetcher.owner == "MicrosoftDocs"
        assert fetcher.repo_name == "azure-docs"
        assert fetcher.base_path == "articles"

    def test_fetch_single_document_success(
        self, mock_github_fetcher, mock_content_file
    ):
        """Test successful single document fetch."""
        mock_repo = Mock()
        mock_repo.get_contents.return_value = mock_content_file

        # Properly mock the methods
        mock_github_fetcher.github_client.get_repository = Mock(return_value=mock_repo)
        mock_github_fetcher.github_client.get_file_content = Mock(
            return_value="# Test Document\n\nContent here"
        )
        mock_github_fetcher.github_client.get_file_metadata = Mock(
            return_value={
                "path": "articles/test.md",
                "name": "test.md",
                "sha": "abc123def456",
            }
        )

        result = mock_github_fetcher.fetch_single_document("articles/test.md")

        assert result.success is True
        assert result.title == "Test Document"
        assert result.content_type == "markdown"
        assert result.git_sha == "abc123def456"
        assert len(result.content) > 0

    def test_fetch_single_document_not_found(self, mock_github_fetcher):
        """Test single document fetch with 404."""
        mock_repo = Mock()
        mock_repo.get_contents.side_effect = GithubException(
            404, {"message": "Not Found"}, None
        )
        mock_github_fetcher.github_client.get_repository = Mock(return_value=mock_repo)

        result = mock_github_fetcher.fetch_single_document("articles/nonexistent.md")

        assert result.success is False
        assert "404" in result.error or "Not Found" in result.error

    def test_fetch_documents_with_limit(self, mock_github_fetcher, mock_markdown_files):
        """Test fetching multiple documents with limit."""
        mock_repo = Mock()
        mock_github_fetcher.github_client.get_repository = Mock(return_value=mock_repo)
        mock_github_fetcher.github_client.get_markdown_files = Mock(
            return_value=mock_markdown_files[:3]
        )

        # Mock file content for each file
        def mock_fetch_file(file):
            return DocumentFetchResult(
                url=file.html_url,
                title=file.name.replace(".md", "").replace("-", " ").title(),
                content=f"# {file.name}\n\nTest content",
                content_type="markdown",
                metadata={"path": file.path},
                git_sha=file.sha,
                success=True,
            )

        mock_github_fetcher._fetch_file = Mock(side_effect=mock_fetch_file)

        results = mock_github_fetcher.fetch_documents(limit=3)

        assert len(results) == 3
        assert all(r.success for r in results)
        assert all(r.content_type == "markdown" for r in results)

    def test_extract_title_from_frontmatter(self, mock_github_fetcher):
        """Test title extraction from YAML frontmatter."""
        content = """---
title: My Document Title
author: Test Author
---

# Heading

Content here
"""
        title = mock_github_fetcher._extract_title(content, "test.md")
        assert title == "My Document Title"

    def test_extract_title_from_heading(self, mock_github_fetcher):
        """Test title extraction from H1 heading."""
        content = """# My Heading Title

Content here
"""
        title = mock_github_fetcher._extract_title(content, "test.md")
        assert title == "My Heading Title"

    def test_extract_title_from_filename(self, mock_github_fetcher):
        """Test title extraction falls back to filename."""
        content = "Content without title"
        title = mock_github_fetcher._extract_title(content, "my-test-file.md")
        assert title == "My Test File"

    def test_extract_frontmatter(self, mock_github_fetcher):
        """Test YAML frontmatter extraction."""
        content = """---
title: Test Title
category: testing
tags: test,example
---

Content here
"""
        metadata = mock_github_fetcher._extract_frontmatter(content)

        assert metadata["title"] == "Test Title"
        assert metadata["category"] == "testing"
        assert "tags" in metadata


class TestFactoryFunctions:
    """Test factory functions for creating fetchers."""

    @patch("logic.scraping.github_fetcher.settings")
    def test_get_azure_github_fetcher(self, mock_settings):
        """Test Azure fetcher factory function."""
        mock_settings.github.repos.azure.owner = "MicrosoftDocs"
        mock_settings.github.repos.azure.name = "azure-docs"
        mock_settings.github.repos.azure.base_path = "articles"
        mock_settings.github.personal_access_token = "test_token"
        mock_settings.github.rate_limit_delay = 0.5

        fetcher = get_azure_github_fetcher()

        assert fetcher.source_name == "azure"
        assert fetcher.owner == "MicrosoftDocs"
        assert fetcher.repo_name == "azure-docs"

    @patch("logic.scraping.github_fetcher.settings")
    def test_get_github_fetcher_for_source_invalid(self, mock_settings):
        """Test factory function with invalid source."""
        mock_settings.github.repos = Mock(spec=[])

        with pytest.raises(ValueError, match="No GitHub configuration found"):
            get_github_fetcher_for_source("invalid_source")


# ============================================================================
# Fixtures
# ============================================================================


@pytest.fixture
def mock_github_client():
    """Create a mock GitHub client."""
    with patch("tools.github_client.Github") as mock_github:
        client = GitHubClient(personal_access_token="test_token", rate_limit_delay=0.5)
        client.github = mock_github.return_value
        yield client


@pytest.fixture
def mock_repo():
    """Create a mock GitHub repository."""
    repo = Mock()
    repo.full_name = "MicrosoftDocs/azure-docs"
    repo.stargazers_count = 10685
    repo.forks_count = 21844
    return repo


@pytest.fixture
def mock_content_file():
    """Create a mock GitHub ContentFile."""
    file = Mock()
    file.type = "file"
    file.name = "test.md"
    file.path = "articles/test.md"
    file.sha = "abc123def456"
    file.size = 1024
    file.html_url = (
        "https://github.com/MicrosoftDocs/azure-docs/blob/main/articles/test.md"
    )
    file.download_url = "https://raw.githubusercontent.com/MicrosoftDocs/azure-docs/main/articles/test.md"
    file.decoded_content = b"# Test Document\n\nContent here"
    return file


@pytest.fixture
def mock_markdown_files():
    """Create a list of mock Markdown files."""
    files = []
    for i in range(5):
        file = Mock()
        file.type = "file"
        file.name = f"test-file-{i}.md"
        file.path = f"articles/test-file-{i}.md"
        file.sha = f"sha{i}abc123"
        file.size = 1024 + i * 100
        file.html_url = f"https://github.com/MicrosoftDocs/azure-docs/blob/main/articles/test-file-{i}.md"
        file.download_url = f"https://raw.githubusercontent.com/MicrosoftDocs/azure-docs/main/articles/test-file-{i}.md"
        file.decoded_content = f"# Test File {i}\n\nContent here".encode()
        files.append(file)
    return files


@pytest.fixture
def mock_github_fetcher(mock_github_client):
    """Create a mock GitHub document fetcher."""
    fetcher = GitHubDocumentFetcher(
        source_name="azure",
        owner="MicrosoftDocs",
        repo_name="azure-docs",
        base_path="articles",
        github_client=mock_github_client,
    )
    return fetcher
