"""
Configuration management using dynaconf.

This module handles loading settings from YAML/TOML files and environment variables.
"""

from pathlib import Path

import dynaconf

# Get the project root directory
PROJECT_ROOT = Path(__file__).parent.parent.parent

settings = dynaconf.Dynaconf(
    root_path=str(PROJECT_ROOT),
    settings_files=["settings.toml", ".secrets.toml"],
    environments=True,
    merge_enabled=True,
    env_switcher="ENV_FOR_DYNACONF",  # Use ENV_FOR_DYNACONF variable to switch between environments
    load_dotenv=True,  # Load .env file
)

# For backwards compatibility with existing code that uses settings.database, etc.
# You can access settings like: settings.DATABASE_URL, settings.AZURE_OPENAI_KEY, etc.
