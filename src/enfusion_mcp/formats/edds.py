"""Enfusion .edds textures.

Ported from tools/zimnitrita/edds.py, checked on 300 base game textures and the Zimnitrita ones:

- a DDS header: 128 bytes, or 148 when the pixel format FourCC is "DX10" (about 80 % of the
  game's textures; the others are DXT1, DXT5 or uncompressed RGB with the 128-byte header);
- a table of one (tag, size) pair per mip level: tag b"COPY" (raw data) or b"LZ4 " (compressed);
- the mip data in table order, SMALLEST MIP FIRST (the reverse of a .dds file).

An "LZ4 " mip is: u32 decompressed size, then blocks of (u24 compressed size, u8 flags, LZ4 block).
The blocks are chained: matches may reach back into the output of the previous blocks.
A flags value with bit 0x80 marks the last block.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

DDS_MAGIC = b"DDS "
DX10 = b"DX10"
HEADER_LEGACY = 128
HEADER_DX10 = 148

# DXGI_FORMAT values met in Enfusion textures (and a few neighbours).
DXGI_NAMES = {
    2: "R32G32B32A32_FLOAT", 10: "R16G16B16A16_FLOAT", 28: "R8G8B8A8_UNORM", 29: "R8G8B8A8_UNORM_SRGB",
    41: "R32_FLOAT", 42: "R32_UINT", 56: "R16_UNORM", 61: "R8_UNORM",
    71: "BC1_UNORM", 72: "BC1_UNORM_SRGB", 74: "BC2_UNORM", 75: "BC2_UNORM_SRGB",
    77: "BC3_UNORM", 78: "BC3_UNORM_SRGB", 80: "BC4_UNORM", 81: "BC4_SNORM", 83: "BC5_UNORM", 84: "BC5_SNORM",
    87: "B8G8R8A8_UNORM", 91: "B8G8R8A8_UNORM_SRGB", 95: "BC6H_UF16", 96: "BC6H_SF16",
    98: "BC7_UNORM", 99: "BC7_UNORM_SRGB",
}


class EddsFormatError(ValueError):
    pass


@dataclass
class Texture:
    width: int
    height: int
    header: bytes  # the DDS header, magic included
    fourcc: str  # pixel format FourCC ("DX10", "DXT1", "" for uncompressed)
    dxgi: int | None  # DXGI_FORMAT when fourcc is DX10
    bit_count: int  # uncompressed formats with the 128-byte header
    table: list[tuple[bytes, int]]  # (tag, stored size), smallest mip first
    data_offset: int

    @property
    def mip_count(self) -> int:
        return len(self.table)

    @property
    def format(self) -> str:
        if self.dxgi is not None:
            return DXGI_NAMES.get(self.dxgi, f"DXGI {self.dxgi}")
        return self.fourcc or f"uncompressed {self.bit_count}-bit"

    def mip_size(self, level: int) -> tuple[int, int]:
        """Width and height of mip `level` (0 = full size)."""
        return max(1, self.width >> level), max(1, self.height >> level)


def parse(data: bytes) -> Texture:
    """Header and mip table, without decompressing anything."""
    if len(data) < HEADER_LEGACY or data[:4] != DDS_MAGIC:
        raise EddsFormatError("Not an .edds texture (no DDS header).")
    height, width = struct.unpack_from("<II", data, 12)
    mips = struct.unpack_from("<I", data, 28)[0] or 1
    raw_fourcc = data[84:88]
    is_dx10 = raw_fourcc == DX10
    hsize = HEADER_DX10 if is_dx10 else HEADER_LEGACY
    dxgi = struct.unpack_from("<I", data, 128)[0] if is_dx10 else None
    end = hsize + 8 * mips
    if len(data) < end:
        raise EddsFormatError("Truncated mip table.")
    table = [(data[hsize + 8 * i:hsize + 8 * i + 4], struct.unpack_from("<I", data, hsize + 8 * i + 4)[0])
             for i in range(mips)]
    for tag, _ in table:
        if tag not in (b"COPY", b"LZ4 "):
            raise EddsFormatError(f"Unknown mip tag {tag!r}.")
    if end + sum(s for _, s in table) != len(data):
        raise EddsFormatError("Mip sizes do not match the file size.")
    return Texture(width, height, bytes(data[:hsize]), raw_fourcc.rstrip(b"\0").decode("ascii", "replace"),
                   dxgi, struct.unpack_from("<I", data, 88)[0], table, end)


def _lz4_block(src: bytes, out: bytearray) -> None:
    p, n = 0, len(src)
    while p < n:
        token = src[p]
        p += 1
        length = token >> 4
        if length == 15:
            while True:
                b = src[p]
                p += 1
                length += b
                if b != 255:
                    break
        out += src[p:p + length]
        p += length
        if p >= n:
            break
        offset = src[p] | src[p + 1] << 8
        p += 2
        match = token & 15
        if match == 15:
            while True:
                b = src[p]
                p += 1
                match += b
                if b != 255:
                    break
        match += 4
        start = len(out) - offset
        if offset <= 0 or start < 0:
            raise EddsFormatError("Bad LZ4 match offset.")
        if offset >= match:
            out += out[start:start + match]
        else:  # overlapping copy: repeats the last `offset` bytes
            chunk = out[start:]
            out += (chunk * (match // offset + 1))[:match]


def _lz4_mip(blob: bytes) -> bytes:
    total = struct.unpack_from("<I", blob, 0)[0]
    q, out = 4, bytearray()
    while len(out) < total:
        if q + 4 > len(blob):
            raise EddsFormatError("Truncated LZ4 mip.")
        size = blob[q] | blob[q + 1] << 8 | blob[q + 2] << 16
        flags = blob[q + 3]
        q += 4
        _lz4_block(blob[q:q + size], out)
        q += size
        if flags & 0x80:
            break
    if len(out) != total:
        raise EddsFormatError(f"LZ4 mip gives {len(out)} bytes instead of {total}.")
    return bytes(out)


def mip(data: bytes, tex: Texture, level: int = 0) -> bytes:
    """Decompressed data of mip `level` (0 = full size)."""
    if not 0 <= level < tex.mip_count:
        raise EddsFormatError(f"Mip {level} out of range (0..{tex.mip_count - 1}).")
    index = tex.mip_count - 1 - level  # table is smallest first
    p = tex.data_offset + sum(s for _, s in tex.table[:index])
    tag, size = tex.table[index]
    blob = data[p:p + size]
    return bytes(blob) if tag == b"COPY" else _lz4_mip(blob)


def mips(data: bytes, tex: Texture) -> list[bytes]:
    """All mips decompressed, in table order (smallest first)."""
    return [mip(data, tex, tex.mip_count - 1 - i) for i in range(tex.mip_count)]


def write_copy(header: bytes, mip_data: list[bytes]) -> bytes:
    """An .edds with uncompressed (COPY) mips, given in table order (smallest first)."""
    out = bytearray(header)
    for m in mip_data:
        out += b"COPY" + struct.pack("<I", len(m))
    for m in mip_data:
        out += m
    return bytes(out)


def to_dds(data: bytes, tex: Texture, level: int = 0) -> bytes:
    """A plain .dds with one mip (`level`), for image decoders."""
    w, h = tex.mip_size(level)
    hdr = bytearray(tex.header)
    struct.pack_into("<II", hdr, 12, h, w)
    struct.pack_into("<I", hdr, 28, 1)  # mip count
    struct.pack_into("<I", hdr, 8, struct.unpack_from("<I", hdr, 8)[0] & ~0x20000)  # DDSD_MIPMAPCOUNT
    return bytes(hdr) + mip(data, tex, level)
