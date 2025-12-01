"""
Unit tests for Git repository-based document fetcher.

Tests the git clone-based bulk ingestion for fetching documentation
from GitHub repositories.
"""

import pytest
from unittest.mock import Mock, patch
from pathlib import Path
import shutil

from logic.fetching.git_repo_fetcher import (
    GitRepoFetcher,
    get_azure_git_fetcher,
    get_git_fetcher_for_source,
)
from logic.fetching.base_document_fetcher import DocumentFetchResult


class TestGitRepoFetcher:
    """Test cases for GitRepoFetcher."""

    def test_initialization(self):
        """Test fetcher initializes correctly."""
        fetcher = GitRepoFetcher(
            source_name="azure",
            repo_url="https://github.com/MicrosoftDocs/azure-docs.git",
            base_path="articles",
            branch="main",
        )

        assert fetcher.source_name == "azure"
        assert fetcher.repo_url == "https://github.com/MicrosoftDocs/azure-docs.git"
        assert fetcher.base_path == "articles"
        assert fetcher.branch == "main"
        assert fetcher.shallow_clone is True

    @patch("logic.fetching.git_repo_fetcher.subprocess.run")
    def test_clone_repository_success(self, mock_run):
        """Test successful repository cloning."""
        mock_run.return_value = Mock(returncode=0, stdout="", stderr="")

        fetcher = GitRepoFetcher(
            source_name="test",
            repo_url="https://github.com/test/repo.git",
            base_path="docs",
        )

        fetcher._clone_repository()

        # Verify git clone was called with correct arguments
        mock_run.assert_called_once()
        args = mock_run.call_args[0][0]
        assert "git" in args
        assert "clone" in args
        assert "--depth" in args
        assert "--branch" in args
        assert "https://github.com/test/repo.git" in args

        # Verify repo_path is set
        assert fetcher.repo_path is not None
        assert fetcher.repo_path.exists()

        # Cleanup
        if fetcher.repo_path:
            shutil.rmtree(fetcher.repo_path, ignore_errors=True)

    @patch("logic.fetching.git_repo_fetcher.subprocess.run")
    def test_clone_repository_failure(self, mock_run):
        """Test repository cloning failure."""
        mock_run.return_value = Mock(
            returncode=1, stdout="", stderr="fatal: repository not found"
        )

        fetcher = GitRepoFetcher(
            source_name="test",
            repo_url="https://github.com/invalid/repo.git",
            base_path="docs",
        )

        with pytest.raises(RuntimeError, match="Git clone failed"):
            fetcher._clone_repository()

    def test_find_markdown_files(self, temp_repo_with_markdown):
        """Test finding markdown files in repository."""
        fetcher = GitRepoFetcher(
            source_name="test",
            repo_url="https://github.com/test/repo.git",
            base_path="",
        )
        fetcher.repo_path = temp_repo_with_markdown

        # Find all markdown files
        markdown_files = fetcher._find_markdown_files()

        # Should find: README.md, docs/guide.md, docs/tutorial.md, articles/article.md
        assert len(markdown_files) == 4
        assert all(f.suffix == ".md" for f in markdown_files)

    def test_find_markdown_files_with_base_path(self, temp_repo_with_markdown):
        """Test finding markdown files with base_path filter."""
        fetcher = GitRepoFetcher(
            source_name="test",
            repo_url="https://github.com/test/repo.git",
            base_path="docs",
        )
        fetcher.repo_path = temp_repo_with_markdown

        # Find markdown files in docs subdirectory
        markdown_files = fetcher._find_markdown_files()

        assert len(markdown_files) == 2
        assert all("docs" in str(f) for f in markdown_files)

    @patch("logic.fetching.git_repo_fetcher.subprocess.run")
    def test_get_git_sha(self, mock_run, temp_repo_with_markdown):
        """Test getting git SHA for a file."""
        mock_run.return_value = Mock(returncode=0, stdout="abc123def456\n", stderr="")

        fetcher = GitRepoFetcher(
            source_name="test",
            repo_url="https://github.com/test/repo.git",
            base_path="",
        )
        fetcher.repo_path = temp_repo_with_markdown

        sha = fetcher._get_git_sha(Path("README.md"))

        assert sha == "abc123def456"
        mock_run.assert_called_once()

    def test_get_github_url(self):
        """Test GitHub URL construction."""
        fetcher = GitRepoFetcher(
            source_name="test",
            repo_url="https://github.com/MicrosoftDocs/azure-docs.git",
            base_path="articles",
            branch="main",
        )

        url = fetcher._get_github_url(Path("articles/vm.md"))

        assert (
            url
            == "https://github.com/MicrosoftDocs/azure-docs/blob/main/articles/vm.md"
        )

    def test_fetch_file(self, temp_repo_with_markdown):
        """Test fetching a single file."""
        fetcher = GitRepoFetcher(
            source_name="test",
            repo_url="https://github.com/test/repo.git",
            base_path="",
        )
        fetcher.repo_path = temp_repo_with_markdown

        # Mock _get_git_sha to avoid subprocess call
        fetcher._get_git_sha = Mock(return_value="abc123")

        file_path = temp_repo_with_markdown / "README.md"
        result = fetcher._fetch_file(file_path)

        assert result.success is True
        assert result.title == "Test Document"
        assert result.content_type == "markdown"
        assert result.git_sha == "abc123"
        assert len(result.content) > 0

    @patch.object(GitRepoFetcher, "_clone_repository")
    @patch.object(GitRepoFetcher, "_find_markdown_files")
    @patch.object(GitRepoFetcher, "_fetch_file")
    @patch.object(GitRepoFetcher, "_cleanup")
    def test_fetch_documents_with_limit(
        self, mock_cleanup, mock_fetch_file, mock_find_files, mock_clone
    ):
        """Test fetching documents with a limit."""
        # Mock file list
        mock_files = [Path(f"/tmp/test/file{i}.md") for i in range(10)]
        mock_find_files.return_value = mock_files

        # Mock fetch results
        mock_fetch_file.return_value = DocumentFetchResult(
            url="https://github.com/test/repo/blob/main/file.md",
            title="Test",
            content="# Test\n\nContent",
            content_type="markdown",
            metadata={"path": "file.md", "source": "test"},
            git_sha="abc123",
            success=True,
        )

        fetcher = GitRepoFetcher(
            source_name="test",
            repo_url="https://github.com/test/repo.git",
            base_path="",
        )

        results = fetcher.fetch_documents(limit=5)

        # Should only fetch 5 files
        assert len(results) == 5
        assert mock_fetch_file.call_count == 5
        mock_cleanup.assert_called_once()


class TestFactoryFunctions:
    """Test factory functions for creating fetchers."""

    @patch("logic.fetching.git_repo_fetcher.settings")
    def test_get_azure_git_fetcher(self, mock_settings):
        """Test Azure Git fetcher factory function."""
        mock_settings.github.repos.azure.owner = "MicrosoftDocs"
        mock_settings.github.repos.azure.name = "azure-docs"
        mock_settings.github.repos.azure.base_path = "articles"
        mock_settings.github.repos.azure.branch = "main"
        mock_settings.github.default_branch = "main"
        mock_settings.github.temp_clone_dir = "/tmp/clones"
        mock_settings.github.shallow_clone = True

        fetcher = get_azure_git_fetcher()

        assert fetcher.source_name == "azure"
        assert "MicrosoftDocs" in fetcher.repo_url
        assert "azure-docs" in fetcher.repo_url
        assert fetcher.base_path == "articles"

    @patch("logic.fetching.git_repo_fetcher.settings")
    def test_get_git_fetcher_for_source_invalid(self, mock_settings):
        """Test factory function with invalid source."""
        # Configure mock to raise AttributeError for invalid_source
        # which causes getattr() to return None
        mock_repos = Mock(spec=[])  # Empty spec means no attributes
        mock_settings.github.repos = mock_repos

        with pytest.raises(ValueError, match="No Git fetcher configuration found"):
            get_git_fetcher_for_source("invalid_source")


# ============================================================================
# Fixtures
# ============================================================================


@pytest.fixture
def temp_repo_with_markdown(tmp_path):
    """Create a temporary directory structure with markdown files."""
    # Create directory structure
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()

    articles_dir = tmp_path / "articles"
    articles_dir.mkdir()

    # Create markdown files
    (tmp_path / "README.md").write_text("# Test Document\n\nRoot readme content")
    (docs_dir / "guide.md").write_text(
        "---\ntitle: Guide\n---\n\n# Guide\n\nGuide content"
    )
    (docs_dir / "tutorial.md").write_text("# Tutorial\n\nTutorial content")
    (articles_dir / "article.md").write_text("# Article\n\nArticle content")

    # Create a non-markdown file (should be ignored)
    (tmp_path / "data.json").write_text('{"test": true}')

    # Create hidden directory (should be ignored)
    hidden_dir = tmp_path / ".git"
    hidden_dir.mkdir()
    (hidden_dir / "config").write_text("git config")

    return tmp_path
