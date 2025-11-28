"""
Markdown chunking strategy using heading-based greedy packing.

Implements heading-aware chunking that preserves document structure
while targeting optimal chunk sizes for RAG.
"""

import re
from typing import List, Dict, Any
import tiktoken

from .base_chunker import BaseChunker
from .chunk_result import ChunkResult
from utils.logging import Logger

logger = Logger.get_logger(suffix="markdown_chunker")


class MarkdownChunker(BaseChunker):
    """
    Markdown chunking strategy using heading-based greedy packing.

    Algorithm:
    1. Parse markdown to extract heading hierarchy (h1, h2, h3, etc.)
    2. Split content at heading boundaries
    3. Greedily pack sections into chunks targeting 750 tokens
    4. Add 125 token overlap from previous chunk
    5. Preserve heading context (full heading path)
    6. Store preceding/following context (100 tokens before/after)
    """

    def __init__(self, target_tokens: int = 750, overlap_tokens: int = 125):
        """
        Initialize markdown chunker.

        Args:
            target_tokens: Target tokens per chunk (default: 750)
            overlap_tokens: Overlap between chunks (default: 125)
        """
        super().__init__(target_tokens, overlap_tokens)

        # Initialize tiktoken encoder for GPT-3.5/4 tokenization
        try:
            self.tokenizer = tiktoken.get_encoding("cl100k_base")
        except Exception as e:
            logger.error(f"Failed to initialize tiktoken: {e}")
            raise

        # Regex pattern for markdown headings (# through ######)
        self.heading_pattern = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)

    def chunk_document(
        self, content: str, metadata: Dict[str, Any] = None
    ) -> List[ChunkResult]:
        """
        Chunk a markdown document using heading-based greedy packing.

        Args:
            content: Markdown content to chunk
            metadata: Optional metadata about the document

        Returns:
            List[ChunkResult]: List of chunks with metadata

        Raises:
            ValueError: If content is empty
        """
        self._validate_content(content)

        if metadata is None:
            metadata = {}

        # Parse markdown into sections
        sections = self._parse_markdown_sections(content)

        if not sections:
            # No headings found - treat entire content as one section
            logger.debug("No headings found, chunking entire content")
            sections = [{"level": 0, "heading": "", "content": content, "start_pos": 0}]

        # Greedily pack sections into chunks
        chunks = self._pack_sections_into_chunks(sections, content)

        logger.debug(
            f"Chunked document into {len(chunks)} chunks "
            f"(target: {self.target_tokens} tokens, overlap: {self.overlap_tokens})"
        )

        return chunks

    def _parse_markdown_sections(self, content: str) -> List[Dict[str, Any]]:
        """
        Parse markdown content into sections based on headings.

        Args:
            content: Markdown content

        Returns:
            List of sections with heading info
        """
        sections = []
        lines = content.split("\n")
        current_section = None
        heading_stack = []  # Stack to track heading hierarchy

        for i, line in enumerate(lines):
            heading_match = self.heading_pattern.match(line)

            if heading_match:
                # Save previous section if it exists
                if current_section is not None:
                    current_section["content"] = "\n".join(
                        current_section["content_lines"]
                    )
                    sections.append(current_section)

                # Extract heading info
                level = len(heading_match.group(1))  # Number of # symbols
                heading_text = heading_match.group(2).strip()

                # Update heading stack to maintain hierarchy
                # Remove headings at same or deeper level
                heading_stack = [h for h in heading_stack if h["level"] < level]
                heading_stack.append({"level": level, "text": heading_text})

                # Create heading path (e.g., "Getting Started > Installation > Prerequisites")
                heading_path = " > ".join([h["text"] for h in heading_stack])

                # Start new section
                current_section = {
                    "level": level,
                    "heading": heading_text,
                    "heading_path": heading_path,
                    "content_lines": [line],
                    "start_line": i,
                }
            elif current_section is not None:
                # Add line to current section
                current_section["content_lines"].append(line)
            else:
                # Content before first heading - create preamble section
                if not sections or sections[0]["heading"] != "":
                    sections.insert(
                        0,
                        {
                            "level": 0,
                            "heading": "",
                            "heading_path": "",
                            "content_lines": [line],
                            "start_line": 0,
                        },
                    )
                else:
                    sections[0]["content_lines"].append(line)

        # Don't forget the last section
        if current_section is not None:
            current_section["content"] = "\n".join(current_section["content_lines"])
            sections.append(current_section)

        # Convert content_lines to content for all sections
        for section in sections:
            if "content" not in section and "content_lines" in section:
                section["content"] = "\n".join(section["content_lines"])

        return sections

    def _pack_sections_into_chunks(
        self, sections: List[Dict[str, Any]], full_content: str
    ) -> List[ChunkResult]:
        """
        Greedily pack sections into chunks targeting optimal size.

        Args:
            sections: List of parsed sections
            full_content: Full document content (for context extraction)

        Returns:
            List of ChunkResult objects
        """
        chunks = []
        current_chunk_sections = []
        current_chunk_tokens = 0
        previous_chunk_content = ""

        for section in sections:
            section_content = section["content"]
            section_tokens = len(self.tokenizer.encode(section_content))

            # Check if adding this section would exceed target
            if (
                current_chunk_sections
                and current_chunk_tokens + section_tokens > self.target_tokens
            ):
                # Create chunk from accumulated sections
                chunk = self._create_chunk(
                    current_chunk_sections,
                    len(chunks),
                    previous_chunk_content,
                    section_content,
                )
                chunks.append(chunk)

                # Prepare for next chunk with overlap
                previous_chunk_content = chunk.content
                overlap_content = self._get_overlap_content(
                    chunk.content, self.overlap_tokens
                )
                overlap_tokens = len(self.tokenizer.encode(overlap_content))

                # Start new chunk with overlap
                current_chunk_sections = []
                current_chunk_tokens = overlap_tokens

                # If section is very large, split it
                if section_tokens > self.target_tokens:
                    # Split large section into multiple chunks
                    split_chunks = self._split_large_section(
                        section, len(chunks), overlap_content
                    )
                    chunks.extend(split_chunks)

                    # Update state for next iteration
                    if split_chunks:
                        previous_chunk_content = split_chunks[-1].content
                        current_chunk_sections = []
                        current_chunk_tokens = 0
                else:
                    # Add overlap and new section
                    if overlap_content:
                        current_chunk_sections.append(
                            {
                                "heading": "",
                                "heading_path": "",
                                "content": overlap_content,
                                "is_overlap": True,
                            }
                        )
                    current_chunk_sections.append(section)
                    current_chunk_tokens += section_tokens
            else:
                # Add section to current chunk
                current_chunk_sections.append(section)
                current_chunk_tokens += section_tokens

        # Don't forget the last chunk
        if current_chunk_sections:
            chunk = self._create_chunk(
                current_chunk_sections,
                len(chunks),
                previous_chunk_content,
                "",  # No following content for last chunk
            )
            chunks.append(chunk)

        return chunks

    def _create_chunk(
        self,
        sections: List[Dict[str, Any]],
        chunk_index: int,
        preceding_content: str,
        following_content: str,
    ) -> ChunkResult:
        """
        Create a ChunkResult from a list of sections.

        Args:
            sections: List of sections to include in chunk
            chunk_index: Index of this chunk
            preceding_content: Content before this chunk (for context)
            following_content: Content after this chunk (for context)

        Returns:
            ChunkResult with metadata
        """
        # Combine section contents
        chunk_content = "\n\n".join(
            [s["content"] for s in sections if not s.get("is_overlap", False)]
        )

        # If we have overlap, prepend it
        overlap_sections = [s for s in sections if s.get("is_overlap", False)]
        if overlap_sections:
            overlap_text = "\n\n".join([s["content"] for s in overlap_sections])
            chunk_content = f"{overlap_text}\n\n{chunk_content}"

        # Count tokens
        token_count = len(self.tokenizer.encode(chunk_content))

        # Extract heading paths (unique)
        heading_paths = list(
            {
                s.get("heading_path", "")
                for s in sections
                if s.get("heading_path") and not s.get("is_overlap", False)
            }
        )

        # Create context snippets (100 tokens before/after)
        preceding_context = self._get_context_snippet(
            preceding_content, 100, from_end=True
        )
        following_context = self._get_context_snippet(
            following_content, 100, from_end=False
        )

        # Build metadata
        metadata = {
            "heading_paths": heading_paths,
            "num_sections": len(
                [s for s in sections if not s.get("is_overlap", False)]
            ),
        }

        return ChunkResult(
            content=chunk_content,
            chunk_index=chunk_index,
            token_count=token_count,
            chunking_strategy="markdown",
            preceding_context=preceding_context,
            following_context=following_context,
            metadata=metadata,
        )

    def _split_large_section(
        self, section: Dict[str, Any], start_index: int, overlap_content: str
    ) -> List[ChunkResult]:
        """
        Split a large section that exceeds target tokens.

        Args:
            section: Section to split
            start_index: Starting chunk index
            overlap_content: Content to prepend as overlap

        Returns:
            List of ChunkResult objects
        """
        chunks = []
        content = section["content"]
        paragraphs = content.split("\n\n")

        current_text = overlap_content if overlap_content else ""
        current_tokens = len(self.tokenizer.encode(current_text))

        for para in paragraphs:
            para_tokens = len(self.tokenizer.encode(para))

            if current_tokens + para_tokens > self.target_tokens and current_text:
                # Create chunk
                token_count = len(self.tokenizer.encode(current_text))
                chunk = ChunkResult(
                    content=current_text,
                    chunk_index=start_index + len(chunks),
                    token_count=token_count,
                    chunking_strategy="markdown",
                    metadata={"heading_path": section.get("heading_path", "")},
                )
                chunks.append(chunk)

                # Start new chunk with overlap
                overlap = self._get_overlap_content(current_text, self.overlap_tokens)
                current_text = f"{overlap}\n\n{para}" if overlap else para
                current_tokens = len(self.tokenizer.encode(current_text))
            else:
                # Add to current chunk
                current_text = f"{current_text}\n\n{para}" if current_text else para
                current_tokens += para_tokens

        # Final chunk
        if current_text:
            token_count = len(self.tokenizer.encode(current_text))
            chunk = ChunkResult(
                content=current_text,
                chunk_index=start_index + len(chunks),
                token_count=token_count,
                chunking_strategy="markdown",
                metadata={"heading_path": section.get("heading_path", "")},
            )
            chunks.append(chunk)

        return chunks

    def _get_overlap_content(self, content: str, target_tokens: int) -> str:
        """
        Get the last N tokens of content for overlap.

        Args:
            content: Content to extract from
            target_tokens: Number of tokens to extract

        Returns:
            Last N tokens of content
        """
        if not content:
            return ""

        tokens = self.tokenizer.encode(content)

        if len(tokens) <= target_tokens:
            return content

        # Get last N tokens
        overlap_tokens = tokens[-target_tokens:]
        return self.tokenizer.decode(overlap_tokens)

    def _get_context_snippet(
        self, content: str, target_tokens: int, from_end: bool = False
    ) -> str:
        """
        Extract a context snippet of approximately N tokens.

        Args:
            content: Content to extract from
            target_tokens: Target number of tokens
            from_end: If True, extract from end; if False, from beginning

        Returns:
            Context snippet
        """
        if not content or not content.strip():
            return None

        tokens = self.tokenizer.encode(content)

        if len(tokens) <= target_tokens:
            return content

        # Extract tokens
        if from_end:
            context_tokens = tokens[-target_tokens:]
        else:
            context_tokens = tokens[:target_tokens]

        return self.tokenizer.decode(context_tokens)
