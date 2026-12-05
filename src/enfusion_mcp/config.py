"""Server configuration, read from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_GAME_PATH = r"C:\Program Files (x86)\Steam\steamapps\common\Arma Reforger"


# Wiki and API data are not shipped with the server (BI's content): each user generates them, in
# <ENFUSION_DATA_DIR or %LOCALAPPDATA%/enfusion-py/data>/{api,wiki}, with enfusion-py-api-scrape
# (docs of Arma Reforger Tools + game scripts) and enfusion-py-wiki-convert (a BI wiki export).
API_SCRAPE_HINT = ("generate it with `enfusion-py-api-scrape` (or `python -m enfusion_mcp.api_scrape`): it reads "
                   "the docs of Arma Reforger Tools and the game's scripts, in a few minutes")
WIKI_HINT = ("`enfusion-py-api-scrape` adds the engine docs pages; the BI wiki pages come from a wiki export, "
             "converted with `enfusion-py-wiki-convert <export.xml>`")


def default_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "enfusion-py" / "data"


def game_path() -> Path:
    """Arma Reforger install directory (ENFUSION_GAME_PATH overrides the Steam default)."""
    return Path(os.environ.get("ENFUSION_GAME_PATH", DEFAULT_GAME_PATH))


def net_api() -> tuple[str, int]:
    """Workbench Net API address (ENFUSION_WORKBENCH_HOST / ENFUSION_WORKBENCH_PORT override)."""
    return os.environ.get("ENFUSION_WORKBENCH_HOST", "127.0.0.1"), int(os.environ.get("ENFUSION_WORKBENCH_PORT", "5775"))


def data_dir() -> Path:
    """Generated data directory holding api/ and wiki/ (ENFUSION_DATA_DIR overrides the default)."""
    env = os.environ.get("ENFUSION_DATA_DIR")
    return Path(env) if env else default_data_dir()
