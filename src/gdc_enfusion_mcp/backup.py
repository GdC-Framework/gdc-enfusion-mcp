"""Backups taken by every tool before it writes or deletes files.

Backups go outside the mod (so they are never packed or compiled with it):
<ENFUSION_BACKUP_DIR or %LOCALAPPDATA%/gdc-enfusion-mcp/backups>/<timestamp>_<label>/<drive>/<path>.
"""

from __future__ import annotations

import os
import shutil
from datetime import datetime
from pathlib import Path


def backup_root() -> Path:
    env = os.environ.get("ENFUSION_BACKUP_DIR")
    if env:
        return Path(env)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "gdc-enfusion-mcp" / "backups"


def backup(paths: list[Path], label: str) -> Path | None:
    """Copy the existing files/directories among `paths`; return the backup folder (None if nothing existed)."""
    existing = [Path(p).resolve() for p in paths if Path(p).exists()]
    if not existing:
        return None
    dest_root = backup_root() / f"{datetime.now():%Y%m%d-%H%M%S-%f}_{label}"
    for src in existing:
        rel = Path(src.drive.rstrip(":") or "root", *src.parts[1:])
        dest = dest_root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dest)
        else:
            shutil.copy2(src, dest)
    return dest_root
