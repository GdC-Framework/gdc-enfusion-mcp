"""Writers for synthetic .pak, .rdb and .gproj files, used by the tests."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path


def _chunk(tag: bytes, payload: bytes) -> bytes:
    return tag + struct.pack(">I", len(payload)) + payload


def build_pak(files: dict[str, bytes], compress: set[str] = frozenset()) -> bytes:
    """PAC1 archive holding `files` (forward-slash paths); offsets are absolute."""
    head = _chunk(b"HEAD", b"\x00" * 16)
    data_start = 12 + len(head) + 8
    blobs, layout, pos = [], {}, data_start
    for path, content in files.items():
        stored = zlib.compress(content) if path in compress else content
        layout[path] = (pos, len(stored), len(content), path in compress)
        blobs.append(stored)
        pos += len(stored)
    data = _chunk(b"DATA", b"".join(blobs))

    tree: dict = {}
    for path in files:
        node = tree
        *dirs, name = path.split("/")
        for d in dirs:
            node = node.setdefault(d, {})
        node[name] = path

    def entry(name: str, node) -> bytes:
        raw = name.encode()
        if isinstance(node, dict):
            body = b"".join(entry(k, v) for k, v in node.items())
            return bytes([0, len(raw)]) + raw + struct.pack("<I", len(node)) + body
        off, csize, usize, comp = layout[node]
        return bytes([1, len(raw)]) + raw + struct.pack("<IIIIHBBI", off, csize, usize, 0, 0, int(comp), 6, 0)

    body = head + data + _chunk(b"FILE", entry("", tree))
    return b"FORM" + struct.pack(">I", len(body) + 4) + b"PAC1" + body


def build_rdb(entries: list[tuple[str, int, str | None]], strings: list[str] = (), version: int = 7) -> bytes:
    """Version 7 (or 6) resource database; entries are (path, flags, GUID or None)."""

    def s(text: str) -> bytes:
        raw = text.encode() + b"\x00"
        return struct.pack("<I", len(raw)) + raw

    body = struct.pack("<I", len(strings)) + b"".join(s(x) for x in strings)
    body += struct.pack("<I", len(entries))
    for path, flags, guid in entries:
        g = int(guid, 16) if guid else 0
        body += s(path) + bytes([flags]) + b"\x00" * 5 + struct.pack("<II", g & 0xFFFFFFFF, g >> 32)
        if version == 6:
            body += b"\xc2\x40\xd1\x62" + b"\x00" * 4  # always present in version 6
        if flags & 0x02 and (version == 7 or flags & 0x04):
            body += b"\x00" * 8
    total = 24 + len(body)
    head = b"FORM" + struct.pack(">I", total - 8) + b"RDBC" + struct.pack("<III", version, total, 0)
    return head + body


def write_addon(root: Path, folder: str, gproj: str, files: dict[str, bytes],
                guids: dict[str, str] | None = None) -> None:
    d = root / "addons" / folder
    d.mkdir(parents=True)
    (d / f"{folder}.gproj").write_text(gproj, encoding="utf-8")
    (d / "data.pak").write_bytes(build_pak(files))
    if guids is not None:
        (d / "resourceDatabase.rdb").write_bytes(build_rdb([(p, 0x04, g) for p, g in guids.items()]))
