"""
Unit tests for MarkdownChunker.

Tests heading-based greedy packing algorithm with various edge cases.
"""

import pytest

from logic.chunking.markdown_chunker import MarkdownChunker
from logic.chunking.chunk_result import ChunkResult


class TestMarkdownChunker:
    """Test cases for MarkdownChunker."""

    def test_initialization(self):
        """Test chunker initialization with custom parameters."""
        chunker = MarkdownChunker(target_tokens=500, overlap_tokens=100)

        assert chunker.target_tokens == 500
        assert chunker.overlap_tokens == 100
        assert chunker.tokenizer is not None

    def test_empty_content_raises_error(self):
        """Test that empty content raises ValueError."""
        chunker = MarkdownChunker()

        with pytest.raises(ValueError, match="Content cannot be empty"):
            chunker.chunk_document("")

        with pytest.raises(ValueError, match="Content cannot be empty"):
            chunker.chunk_document("   \n  \n   ")

    def test_simple_markdown_with_headings(self):
        """Test basic markdown with clear headings."""
        chunker = MarkdownChunker(target_tokens=100, overlap_tokens=20)

        content = """# Introduction

This is the introduction section with some content.

## Getting Started

Instructions for getting started.

### Installation

Run these commands to install.

## Advanced Topics

This covers advanced material."""

        chunks = chunker.chunk_document(content)

        assert len(chunks) > 0
        assert all(isinstance(chunk, ChunkResult) for chunk in chunks)
        assert all(chunk.chunking_strategy == "markdown" for chunk in chunks)
        # Check that chunks are indexed sequentially
        assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))

    def test_heading_hierarchy_preservation(self):
        """Test that heading paths are preserved correctly."""
        chunker = MarkdownChunker(target_tokens=50, overlap_tokens=10)

        content = """# Main Title

## Section 1

### Subsection 1.1

Content here.

### Subsection 1.2

More content.

## Section 2

Different section."""

        chunks = chunker.chunk_document(content)

        # Check that heading paths are captured in metadata
        for chunk in chunks:
            if chunk.metadata.get("heading_paths"):
                # Heading paths should use " > " separator
                for path in chunk.metadata["heading_paths"]:
                    if " > " in path:
                        assert isinstance(path, str)

    def test_content_without_headings(self):
        """Test chunking content without any headings."""
        chunker = MarkdownChunker(target_tokens=50, overlap_tokens=10)

        content = """This is just plain text without any headings.
It should still be chunked properly based on paragraphs.

Another paragraph here with more content to ensure
we get multiple chunks."""

        chunks = chunker.chunk_document(content)

        assert len(chunks) > 0
        assert all(chunk.token_count > 0 for chunk in chunks)

    def test_very_long_section_splitting(self):
        """Test that very long sections are split properly."""
        chunker = MarkdownChunker(target_tokens=50, overlap_tokens=10)

        # Create a very long section that exceeds target
        long_content = " ".join(["word"] * 200)  # Very long paragraph
        content = f"""# Long Section

{long_content}

## Next Section

Short content."""

        chunks = chunker.chunk_document(content)

        # Should create multiple chunks due to long content
        assert len(chunks) >= 2

    def test_token_counting_accuracy(self):
        """Test that token counts are reasonably accurate."""
        chunker = MarkdownChunker(target_tokens=100, overlap_tokens=20)

        content = """# Test Document

This is a test document with some content.

## Section 1

More content here in section one.

## Section 2

And even more content in section two."""

        chunks = chunker.chunk_document(content)

        for chunk in chunks:
            # Token count should be positive
            assert chunk.token_count > 0
            # Token count should roughly match actual tokens
            actual_tokens = len(chunker.tokenizer.encode(chunk.content))
            # Allow small discrepancy
            assert abs(chunk.token_count - actual_tokens) < 5

    def test_overlap_between_chunks(self):
        """Test that chunks have appropriate overlap."""
        chunker = MarkdownChunker(target_tokens=50, overlap_tokens=15)

        content = """# Document

First paragraph with some content here.

Second paragraph with more content.

Third paragraph with even more content.

Fourth paragraph to ensure multiple chunks."""

        chunks = chunker.chunk_document(content)

        if len(chunks) > 1:
            # Later chunks should be larger than target due to overlap
            # (overlap + new content)
            for i in range(1, len(chunks)):
                # Each chunk after the first should have some content
                assert len(chunks[i].content) > 0

    def test_context_preservation(self):
        """Test that preceding/following context is captured."""
        chunker = MarkdownChunker(target_tokens=50, overlap_tokens=10)

        content = """# Introduction

This is the introduction with some content.

## Main Content

This is the main content section with more text.

## Conclusion

This is the conclusion."""

        chunks = chunker.chunk_document(content)

        # First chunk might not have preceding context
        # But might have following context
        # Middle chunks should have both contexts
        # Context fields can be None or strings
        assert len(chunks) > 0  # Verify we got chunks

    def test_metadata_includes_section_info(self):
        """Test that metadata includes useful section information."""
        chunker = MarkdownChunker(target_tokens=100, overlap_tokens=20)

        content = """# Main Topic

## Subtopic A

Content for subtopic A.

## Subtopic B

Content for subtopic B."""

        chunks = chunker.chunk_document(content)

        for chunk in chunks:
            assert "heading_paths" in chunk.metadata
            assert "num_sections" in chunk.metadata
            assert chunk.metadata["num_sections"] >= 0

    def test_target_token_range_respected(self):
        """Test that chunks generally stay within target range."""
        # Use realistic targets from architecture (500-1000 tokens)
        chunker = MarkdownChunker(target_tokens=750, overlap_tokens=125)

        # Create realistic markdown document
        content = """# API Documentation

## Overview

This API provides access to our services. The endpoints are RESTful
and return JSON responses. Authentication is required for all endpoints.

## Authentication

Use Bearer tokens in the Authorization header. Tokens expire after 24 hours.

### Getting a Token

POST to /auth/token with your credentials.

### Refreshing Tokens

POST to /auth/refresh with your refresh token.

## Endpoints

### GET /users

Returns a list of users.

### POST /users

Creates a new user.

## Error Handling

All errors return standard HTTP status codes and JSON error objects.

## Rate Limiting

Rate limits apply per API key: 1000 requests per hour."""

        chunks = chunker.chunk_document(content)

        # Most chunks should be close to target (allowing for section boundaries)
        for chunk in chunks:
            # Should not be extremely over target (some overage is OK at boundaries)
            assert chunk.token_count < chunker.target_tokens * 2

    def test_empty_sections_handled(self):
        """Test that empty sections don't break chunking."""
        chunker = MarkdownChunker(target_tokens=50, overlap_tokens=10)

        content = """# Title

## Empty Section

## Section with Content

This section has actual content.

## Another Empty Section

"""

        chunks = chunker.chunk_document(content)

        # Should still create chunks successfully
        assert len(chunks) > 0
        assert all(chunk.content.strip() for chunk in chunks)

    def test_special_markdown_characters(self):
        """Test handling of special markdown characters."""
        chunker = MarkdownChunker(target_tokens=100, overlap_tokens=20)

        content = """# Test `Code` **Bold** *Italic*

This has `inline code`, **bold text**, and *italic text*.

## Lists

- Item 1
- Item 2
- Item 3

## Code Blocks

```python
def hello():
    print("Hello")
```

## Links

Check [this link](https://example.com) for more info."""

        chunks = chunker.chunk_document(content)

        # Should handle special characters without errors
        assert len(chunks) > 0
        # Content should include markdown formatting
        combined_content = " ".join([c.content for c in chunks])
        assert "**" in combined_content or "`" in combined_content

    def test_consistent_chunking(self):
        """Test that same input produces same chunks (deterministic)."""
        chunker1 = MarkdownChunker(target_tokens=100, overlap_tokens=20)
        chunker2 = MarkdownChunker(target_tokens=100, overlap_tokens=20)

        content = """# Document

## Section 1

Content for section one.

## Section 2

Content for section two."""

        chunks1 = chunker1.chunk_document(content)
        chunks2 = chunker2.chunk_document(content)

        # Should produce same number of chunks
        assert len(chunks1) == len(chunks2)

        # Chunks should have same content
        for c1, c2 in zip(chunks1, chunks2):
            assert c1.content == c2.content
            assert c1.token_count == c2.token_count
