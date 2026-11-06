"""Server configuration, read from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_GAME_PATH = r"C:\Program Files (x86)\Steam\steamapps\common\Arma Reforger"


# Scraped data (wiki, API) is still produced by the TS server's scraper.
DEFAULT_DATA_DIR = r"C:\Dev\Enfusion\enfusion-mcp\data"


def game_path() -> Path:
    """Arma Reforger install directory (ENFUSION_GAME_PATH overrides the Steam default)."""
    return Path(os.environ.get("ENFUSION_GAME_PATH", DEFAULT_GAME_PATH))


def data_dir() -> Path:
    """Scraped data directory holding wiki/ and api/ (ENFUSION_DATA_DIR overrides)."""
    return Path(os.environ.get("ENFUSION_DATA_DIR", DEFAULT_DATA_DIR))
