"""Server configuration, read from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_GAME_PATH = r"C:\Program Files (x86)\Steam\steamapps\common\Arma Reforger"


# Wiki and API data, kept in this repository (data/wiki, data/api): produced by
# `python -m enfusion_mcp.wiki_convert` and `python -m enfusion_mcp.api_scrape`.
DEFAULT_DATA_DIR = str(Path(__file__).resolve().parents[2] / "data")


def game_path() -> Path:
    """Arma Reforger install directory (ENFUSION_GAME_PATH overrides the Steam default)."""
    return Path(os.environ.get("ENFUSION_GAME_PATH", DEFAULT_GAME_PATH))


def net_api() -> tuple[str, int]:
    """Workbench Net API address (ENFUSION_WORKBENCH_HOST / ENFUSION_WORKBENCH_PORT override)."""
    return os.environ.get("ENFUSION_WORKBENCH_HOST", "127.0.0.1"), int(os.environ.get("ENFUSION_WORKBENCH_PORT", "5775"))


def data_dir() -> Path:
    """Scraped data directory holding wiki/ and api/ (ENFUSION_DATA_DIR overrides)."""
    return Path(os.environ.get("ENFUSION_DATA_DIR", DEFAULT_DATA_DIR))
