"""Textures (.edds): header information, and export of one mip to PNG.

A texture is read from the base game, a mod in development (project) or a downloaded mod.
The PNG goes to %LOCALAPPDATA%/enfusion-py/exports/ unless another path is given.
"""

from __future__ import annotations

import io
import os
import posixpath
import struct
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from enfusion_mcp.backup import backup
from enfusion_mcp.formats import edds, pak
from enfusion_mcp.tools import addon, project
from enfusion_mcp.tools.game import _game

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
WRITES = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)

Source = Literal["game", "project", "addon"]

# Formats Pillow refuses whose bits are identical to an accepted one (sRGB only changes the meaning).
_SAME_BITS = {72: 71, 75: 74, 78: 77}
_BGRA = {87, 91}


def exports_dir() -> Path:
    env = os.environ.get("ENFUSION_EXPORT_DIR")
    if env:
        return Path(env)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "enfusion-py" / "exports"


def load(source: str, path: str, where: str = "") -> tuple[bytes, str]:
    """(file content, description of where it was found)."""
    path = path.strip()
    if path.startswith("{") and "}" in path:
        path = path[path.index("}") + 1:]
    if not path.lower().endswith(".edds"):
        raise ToolError("Give the path of an .edds texture.")
    if source == "game":
        g = _game()
        v = g.version(path)
        if v is None:
            raise ToolError(f"Texture not found in the game data: {path}")
        return pak.read_file(v.entry), f"{v.entry.path} (game, addon {v.addon})"
    if not where:
        raise ToolError(f"source='{source}' needs `where`: the {'project' if source == 'project' else 'mod'}.")
    if source == "project":
        root = project.project_dir(where)
        target = project.inside(root, path)
        if not target.is_file():
            raise ToolError(f"File not found: {target}")
        return target.read_bytes(), str(target)
    mod, _ = addon.find_mod(addon.all_mods(), where)
    entry = addon.files_of(mod).files.get(addon.normalize(path))
    if entry is None:
        raise ToolError(f"Texture not found in {mod.label}: {path}")
    return pak.read_file(entry), f"{entry.path} (mod {mod.label}, {mod.guid})"


def _parse(data: bytes) -> edds.Texture:
    try:
        return edds.parse(data)
    except edds.EddsFormatError as e:
        raise ToolError(str(e)) from e


def info(source: str, path: str, where: str = "") -> str:
    data, label = load(source, path, where)
    t = _parse(data)
    stored = {b"COPY": 0, b"LZ4 ": 0}
    for tag, _ in t.table:
        stored[tag] += 1
    lines = [label,
             f"Size: {t.width} x {t.height}",
             f"Format: {t.format}" + ("" if t.fourcc == "DX10" else " (128-byte DDS header)"),
             f"Mips: {t.mip_count} ({t.mip_size(t.mip_count - 1)[0]} x {t.mip_size(t.mip_count - 1)[1]} smallest); "
             f"stored {stored[b'LZ4 ']} LZ4-compressed, {stored[b'COPY']} raw",
             f"File: {len(data)} bytes"]
    return "\n".join(lines)


def to_image(data: bytes, t: edds.Texture, level: int):
    from PIL import Image

    try:
        if t.dxgi in _BGRA:
            w, h = t.mip_size(level)
            return Image.frombytes("RGBA", (w, h), edds.mip(data, t, level), "raw", "BGRA")
        dds = bytearray(edds.to_dds(data, t, level))
        if t.dxgi in _SAME_BITS:
            struct.pack_into("<I", dds, 128, _SAME_BITS[t.dxgi])
        im = Image.open(io.BytesIO(bytes(dds)))
        im.load()
        return im
    except edds.EddsFormatError as e:
        raise ToolError(str(e)) from e
    except (NotImplementedError, OSError, ValueError) as e:
        raise ToolError(f"Format {t.format} cannot be exported to PNG ({e}).") from e


def export(source: str, path: str, where: str = "", mip: int = 0, output: str = "") -> str:
    data, label = load(source, path, where)
    t = _parse(data)
    if not 0 <= mip < t.mip_count:
        raise ToolError(f"mip {mip} out of range: this texture has mips 0..{t.mip_count - 1}.")
    im = to_image(data, t, mip)
    if output:
        target = Path(output)
        if target.suffix.lower() != ".png":
            raise ToolError("output must end with .png")
    else:
        stem = posixpath.basename(path.replace("\\", "/")).rsplit(".", 1)[0]
        target = exports_dir() / f"{stem}{f'_mip{mip}' if mip else ''}.png"
    saved = backup([target], "texture_export") if output else None
    target.parent.mkdir(parents=True, exist_ok=True)
    im.save(target)
    w, h = im.size
    return (f"{label}\nMip {mip}: {w} x {h}, {t.format} → {im.mode} PNG\nWritten: {target}"
            + (f"\nPrevious file saved to {saved}" if saved else ""))


SourceArg = Annotated[Source, Field(description="game = base game data; project = a mod in development "
                                                "(where = gproj ID or folder); addon = a downloaded mod (where = its GUID or name).")]
PathArg = Annotated[str, Field(description="Texture path, e.g. 'Assets/Props/X/Data/X_BCR.edds'. A leading {GUID} is ignored.")]
WhereArg = Annotated[str, Field(description="Project or downloaded mod, for source='project' or 'addon'.")]


def register(server: MCPServer) -> None:
    @server.tool(annotations=READ_ONLY)
    def texture_info(source: SourceArg, path: PathArg, where: WhereArg = "") -> str:
        """Read the header of one .edds texture: size, pixel format (BC7, BC1…), mip count and
        how the mips are stored. Changes nothing."""
        return info(source, path, where)

    @server.tool(annotations=WRITES)
    def texture_export(
        source: SourceArg,
        path: PathArg,
        where: WhereArg = "",
        mip: Annotated[int, Field(ge=0, description="Mip level: 0 = full size, 1 = half size, …")] = 0,
        output: Annotated[str, Field(description="PNG file to write. Default: %LOCALAPPDATA%/enfusion-py/exports/<name>.png "
                                                 "(overwritten). An existing file given here is backed up first.")] = "",
    ) -> str:
        """Decode one mip of an .edds texture and write it as a PNG image (to look at it).
        Colour formats, normal maps (BC5: X in red, Y in green) and single-channel maps are exported;
        integer data such as terrain paint masks (R32_UINT) are refused. The alpha channel is kept as is:
        in _BCR textures it holds roughness, not transparency."""
        return export(source, path, where, mip, output)
