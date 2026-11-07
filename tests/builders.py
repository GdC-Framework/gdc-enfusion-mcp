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


def lz4_literals(data: bytes) -> bytes:
    """One LZ4 block holding `data` as literals only."""
    n, out = len(data), bytearray()
    if n < 15:
        out.append(n << 4)
    else:
        out.append(0xF0)
        rest = n - 15
        while rest >= 255:
            out.append(255)
            rest -= 255
        out.append(rest)
    return bytes(out) + data


def build_edds(width: int, height: int, mips: list, dxgi: int | None = 28, fourcc: bytes = b"DX10",
               bit_count: int = 0) -> bytes:
    """An .edds; `mips` largest first, each item raw bytes (stored COPY) or ("LZ4", total, [blocks])
    with blocks as (flags, block bytes). Stored smallest first, as Enfusion does."""
    header = bytearray(124)
    struct.pack_into("<IIIIII", header, 0, 124, 0x1007 | 0x20000, height, width, 0, 0)
    struct.pack_into("<I", header, 24, len(mips))
    struct.pack_into("<I", header, 72, 32)  # pixel format size
    if fourcc:
        struct.pack_into("<I", header, 76, 0x4)  # DDPF_FOURCC
        header[80:84] = fourcc
    else:
        struct.pack_into("<IIIIII", header, 76, 0x41, 0, bit_count, 0xFF0000, 0xFF00, 0xFF)
        struct.pack_into("<I", header, 100, 0xFF000000)
    out = b"DDS " + bytes(header)
    if fourcc == b"DX10":
        out += struct.pack("<IIIII", dxgi, 3, 0, 1, 0)
    stored = []
    for m in reversed(mips):
        if isinstance(m, tuple):
            _, total, blocks = m
            blob = struct.pack("<I", total) + b"".join(
                struct.pack("<I", len(b) | flags << 24) + b for flags, b in blocks)
            stored.append((b"LZ4 ", blob))
        else:
            stored.append((b"COPY", m))
    out += b"".join(tag + struct.pack("<I", len(b)) for tag, b in stored)
    return out + b"".join(b for _, b in stored)


def build_iff(form: bytes, chunks: list[tuple[bytes, bytes]]) -> bytes:
    """Enfusion IFF: no padding after odd-sized chunks."""
    body = form + b"".join(tag + struct.pack(">I", len(data)) + data for tag, data in chunks)
    return b"FORM" + struct.pack(">I", len(body)) + body


def build_terr(verts: int, block_verts: int, blocks_per_tile: int, cell: float, materials: list[str]) -> bytes:
    head = struct.pack("<IIIIfffI", verts, verts, block_verts, blocks_per_tile, cell, 1 / 32, -204.78125, 9)
    mats = struct.pack("<H", 5) + b"".join(struct.pack("<I", len(m) + 1) + m.encode() + b"\0" for m in materials)
    return build_iff(b"TERR", [(b"VERS", struct.pack("<I", 9)), (b"HEAD", head), (b"TEXS", b"\0\2\0\2\0\2"),
                               (b"MATS", mats), (b"GRAS", b"\1\2\3")])


def build_ttile(blocks: dict[int, tuple[int, ...]], hght: bytes = b"\0" * 3) -> bytes:
    lrs2 = b"".join(struct.pack("<HHH", bid, 0, len(m)) + struct.pack(f"<{len(m)}H", *m) for bid, m in blocks.items())
    return build_iff(b"TERR", [(b"VERS", struct.pack("<I", 9)), (b"HGHT", hght), (b"LRS2", lrs2)])
