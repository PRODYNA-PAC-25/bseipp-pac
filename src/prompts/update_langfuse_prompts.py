#!/usr/bin/env python3
"""
Script to update Langfuse prompts from local markdown files.

This script reads the prompt markdown files from the langfuse/ directory
and updates them in Langfuse using the API.

Usage:
    python prompts/update_langfuse_prompts.py

Environment Variables:
    LANGFUSE_PUBLIC_KEY: Your Langfuse public key
    LANGFUSE_SECRET_KEY: Your Langfuse secret key
    LANGFUSE_HOST: Your Langfuse host URL (optional, defaults to cloud)
"""

import os
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

# Try to import langfuse
try:
    from langfuse import Langfuse
except ImportError:
    print("Error: langfuse package not installed")
    print("Install with: pip install langfuse")
    sys.exit(1)


# Prompt file mappings
PROMPT_FILES = {
    "goal-decomposition": "langfuse/goal-decomposition.md",
    "playbook-generation": "langfuse/playbook-generation.md",
    "playbook-synthesis": "langfuse/playbook-synthesis.md",
    "document-reranking": "langfuse/document-reranking.md",
}


def read_prompt_file(file_path: Path) -> str:
    """Read prompt content from markdown file."""
    if not file_path.exists():
        raise FileNotFoundError(f"Prompt file not found: {file_path}")

    return file_path.read_text()


def extract_version_from_content(content: str) -> str:
    """Extract version number from markdown content."""
    for line in content.split("\n"):
        if line.startswith("**Version**:"):
            return line.split(":", 1)[1].strip()
    return "1.0"  # Default version


def update_langfuse_prompt(
    langfuse: Langfuse, prompt_name: str, content: str, version: str
) -> None:
    """Update or create a prompt in Langfuse."""
    try:
        # Create a new prompt version
        # Use labels=['production'] to mark as active
        langfuse.create_prompt(
            name=prompt_name,
            prompt=content,
            labels=["production"],  # Mark as production version
            config={"version": version},  # Store version in config
            commit_message=f"Updated to version {version}",
        )
        print(f"✓ Updated prompt '{prompt_name}' (version {version})")
    except Exception as e:
        print(f"✗ Failed to update prompt '{prompt_name}': {e}")
        raise


def main():
    """Main function to update all prompts."""
    # Try to get credentials from config first, fallback to environment variables
    try:
        from utils.config import settings

        public_key = settings.langfuse.PUBLIC_KEY
        secret_key = settings.langfuse.SECRET_KEY
        host = settings.langfuse.HOST_URL
    except Exception:
        # Fallback to environment variables
        public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
        secret_key = os.getenv("LANGFUSE_SECRET_KEY")
        host = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

    if not public_key or not secret_key:
        print("Error: LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY must be set")
        print("\nSet them in your environment or settings.toml:")
        print("  export LANGFUSE_PUBLIC_KEY='your-public-key'")
        print("  export LANGFUSE_SECRET_KEY='your-secret-key'")
        sys.exit(1)

    # Initialize Langfuse client
    print(f"Connecting to Langfuse at {host}...")
    langfuse = Langfuse(public_key=public_key, secret_key=secret_key, host=host)

    # Get the prompts directory
    script_dir = Path(__file__).parent

    print(f"\nUpdating prompts from {script_dir}...\n")

    # Update each prompt
    success_count = 0
    fail_count = 0

    for prompt_name, file_path in PROMPT_FILES.items():
        full_path = script_dir / file_path

        try:
            # Read prompt content
            content = read_prompt_file(full_path)

            # Extract version
            version = extract_version_from_content(content)

            # Update in Langfuse
            update_langfuse_prompt(langfuse, prompt_name, content, version)
            success_count += 1

        except Exception as e:
            print(f"✗ Error processing '{prompt_name}': {e}")
            fail_count += 1

    # Summary
    print(f"\n{'=' * 60}")
    print("Update Summary:")
    print(f"  Success: {success_count}")
    print(f"  Failed: {fail_count}")
    print(f"{'=' * 60}")

    if fail_count > 0:
        sys.exit(1)

    print("\n✓ All prompts updated successfully!")
    print("\nNext steps:")
    print("  1. Verify prompts in Langfuse UI")
    print("  2. Run integration tests: pytest tests/integration/applications/rag/ -v")
    print("  3. Check playbook quality with test goals")


if __name__ == "__main__":
    main()
