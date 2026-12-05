"""Reader for Enfusion PAC1 archives (.pak).

Layout (see docs/formats.md, ".pak archives"):

    "FORM"  u32BE size  "PAC1"
    then chunks, each: 4-byte tag, u32BE payload size, payload
      HEAD  (skipped)
      DATA  file contents
      FILE  entry tree

FILE tree entry:
    u8 kind (0 = directory, 1 = file), u8 name length, name (UTF-8)
    directory: u32LE child count, then the children
    file:      <IIIIHBBI = offset, compressed size, size, unknown, unknown,
               compression flag, compression level, timestamp

The file offset is ABSOLUTE within the .pak (not relative to DATA).
Compressed files use zlib. Archives contain no .meta files.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

_FILE_STRUCT = struct.Struct("<IIIIHBBI")


class PakFormatError(ValueError):
    """The file is not a valid PAC1 archive."""


@dataclass(frozen=True, slots=True)
class PakFile:
    pak_path: Path
    path: str  # forward slashes, relative to the archive root
    offset: int  # absolute within the .pak
    compressed_size: int
    size: int
    compressed: bool


def _read_chunks(f) -> dict[str, tuple[int, int]]:
    """Return {tag: (payload offset, payload size)} for every chunk."""
    header = f.read(12)
    if len(header) < 12 or header[:4] != b"FORM" or header[8:12] != b"PAC1":
        raise PakFormatError("missing FORM/PAC1 header")
    chunks: dict[str, tuple[int, int]] = {}
    while True:
        h = f.read(8)
        if len(h) < 8:
            break
        tag = h[:4].decode("latin-1")
        (size,) = struct.unpack(">I", h[4:])
        chunks[tag] = (f.tell(), size)
        f.seek(size, 1)
    return chunks


def read_index(pak_path: str | Path) -> list[PakFile]:
    """List every file entry of a .pak archive (no file data is read)."""
    pak_path = Path(pak_path)
    with open(pak_path, "rb") as f:
        chunks = _read_chunks(f)
        if "FILE" not in chunks:
            raise PakFormatError("missing FILE chunk")
        offset, size = chunks["FILE"]
        f.seek(offset)
        buf = f.read(size)
    if len(buf) < size:
        raise PakFormatError("truncated FILE chunk")

    files: list[PakFile] = []
    pos = 0
    # Explicit stack of (directory prefix, remaining children) to avoid recursion.
    stack: list[list] = [["", 1]]
    while stack:
        top = stack[-1]
        if top[1] == 0:
            stack.pop()
            continue
        top[1] -= 1
        kind = buf[pos]
        name_len = buf[pos + 1]
        name = buf[pos + 2 : pos + 2 + name_len].decode("utf-8", "replace")
        pos += 2 + name_len
        if kind == 0:
            (count,) = struct.unpack_from("<I", buf, pos)
            pos += 4
            prefix = f"{top[0]}{name}/" if name else top[0]
            stack.append([prefix, count])
        else:
            off, csize, usize, _u1, _u2, comp, _lvl, _ts = _FILE_STRUCT.unpack_from(buf, pos)
            pos += _FILE_STRUCT.size
            files.append(PakFile(pak_path, top[0] + name, off, csize, usize, comp != 0))
    return files


def read_file(entry: PakFile) -> bytes:
    """Read (and decompress if needed) one file's bytes."""
    length = entry.compressed_size if entry.compressed else entry.size
    with open(entry.pak_path, "rb") as f:
        f.seek(entry.offset)
        data = f.read(length)
    if len(data) < length:
        raise PakFormatError(f"truncated data for {entry.path}")
    return zlib.decompress(data) if entry.compressed else data
