"""Server configuration, read from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_GAME_PATH = r"C:\Program Files (x86)\Steam\steamapps\common\Arma Reforger"


# Wiki and API data are not shipped with the server (BI's content): each user generates them, in
# <ENFUSION_DATA_DIR or %LOCALAPPDATA%/gdc-enfusion-mcp/data>/{api,wiki}, with gdc-enfusion-mcp-api-scrape
# (docs of Arma Reforger Tools + game scripts) and gdc-enfusion-mcp-wiki-convert (a BI wiki export).
API_SCRAPE_HINT = ("generate it with `gdc-enfusion-mcp-api-scrape` (or `python -m gdc_enfusion_mcp.api_scrape`): it reads "
                   "the docs of Arma Reforger Tools and the game's scripts, in a few minutes")
WIKI_HINT = ("`gdc-enfusion-mcp-api-scrape` adds the engine docs pages; the BI wiki pages come from a wiki export, "
             "converted with `gdc-enfusion-mcp-wiki-convert <export.xml>`")


def default_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "gdc-enfusion-mcp" / "data"


def game_path() -> Path:
    """Arma Reforger install directory (ENFUSION_GAME_PATH overrides the Steam default)."""
    return Path(os.environ.get("ENFUSION_GAME_PATH", DEFAULT_GAME_PATH))


def net_api() -> tuple[str, int]:
    """Workbench Net API address (ENFUSION_WORKBENCH_HOST / ENFUSION_WORKBENCH_PORT override)."""
    return os.environ.get("ENFUSION_WORKBENCH_HOST", "127.0.0.1"), int(os.environ.get("ENFUSION_WORKBENCH_PORT", "5775"))


def project_parent_dirs() -> list[Path]:
    """Folders of local projects, like the game's -addonsDir: each subfolder holding a .gproj is a project
    (ENFUSION_PROJECT_DIRS, folders separated by os.pathsep; none by default)."""
    return [Path(p.strip()) for p in os.environ.get("ENFUSION_PROJECT_DIRS", "").split(os.pathsep) if p.strip()]


def snapshot_dir() -> Path:
    """Kept copies of downloaded mods (addon_snapshot), outside the mods (ENFUSION_SNAPSHOT_DIR overrides)."""
    env = os.environ.get("ENFUSION_SNAPSHOT_DIR")
    if env:
        return Path(env)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "gdc-enfusion-mcp" / "snapshots"


def data_dir() -> Path:
    """Generated data directory holding api/ and wiki/ (ENFUSION_DATA_DIR overrides the default)."""
    env = os.environ.get("ENFUSION_DATA_DIR")
    return Path(env) if env else default_data_dir()
