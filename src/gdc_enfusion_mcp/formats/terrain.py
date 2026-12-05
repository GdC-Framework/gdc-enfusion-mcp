"""Enfusion terrain: Terrain.terr (grid and materials), tiles (.ttile) and painted surfaces.

Ported from tools/zimnitrita/surfaces.py and checked on Zimnitrita (VERS 9) and Arland (base game):

- .terr and .ttile are IFF files: "FORM", u32 BE size, form type "TERR", then chunks
  (4-byte tag, u32 BE size, data) with NO padding after odd-sized chunks.
- Terrain.terr HEAD: u32 vertices along X, u32 vertices along Z, u32 vertices per block side (33),
  u32 blocks per tile side (4), f32 cell size (m), f32 height scale, f32 height offset, u32.
  A tile is (33 - 1) * 4 = 128 cells; tiles are numbered tz * tiles_x + tx.
- Terrain.terr MATS: u16 version, then (u32 length including the final NUL, name, NUL) up to the end:
  the global material list, in index order.
- Tile <dir>/.Data/<terr name>_<n>.ttile, chunk LRS2: per block, u16 block id (bx + bz * blocks_x over the
  whole terrain), u16 0, u16 count, count x u16 global material index (sorted by index).
- Tile mask <dir>/.Data/<terr name>_<n>_layer.edds (absent when every block has one material),
  rows = Z ascending, columns = X ascending. The first material of a block's list is the implicit base
  (its weight is what the other fields leave); field k is list[k + 1]. Two encodings:
    * DXGI R32_UINT: 6 fields of 5 bits (total 31), up to 7 materials per block (Workbench 1.9, Zimnitrita);
    * uncompressed 32-bit (legacy header): 4 fields of 8 bits, one per byte (total 255), up to 5 materials
      per block (Arland).
"""

from __future__ import annotations

import posixpath
import struct
from dataclasses import dataclass

import numpy as np

from gdc_enfusion_mcp.formats import edds


class TerrainFormatError(ValueError):
    pass


def iff(data: bytes) -> tuple[bytes, dict[bytes, bytes]]:
    """(form type, {chunk tag: data}) of an Enfusion IFF file."""
    if data[:4] != b"FORM" or len(data) < 12:
        raise TerrainFormatError("Not an Enfusion IFF file (no FORM header).")
    chunks: dict[bytes, bytes] = {}
    p = 12
    while p < len(data):
        if p + 8 > len(data):
            raise TerrainFormatError("Truncated chunk header.")
        tag = data[p:p + 4]
        size = struct.unpack_from(">I", data, p + 4)[0]
        if p + 8 + size > len(data):
            raise TerrainFormatError(f"Chunk {tag!r} runs past the end of the file.")
        chunks[tag] = data[p + 8:p + 8 + size]
        p += 8 + size
    return data[8:12], chunks


@dataclass
class Terrain:
    path: str  # the .terr path, as given
    verts_x: int
    verts_z: int
    block_verts: int
    blocks_per_tile: int
    cell: float
    height_scale: float
    height_offset: float
    materials: list[str]  # resource names, "{GUID}path.emat"

    @property
    def cells_per_tile(self) -> int:
        return (self.block_verts - 1) * self.blocks_per_tile

    @property
    def tiles_x(self) -> int:
        return (self.verts_x - 1) // self.cells_per_tile

    @property
    def tiles_z(self) -> int:
        return (self.verts_z - 1) // self.cells_per_tile

    @property
    def tile_size(self) -> float:
        return self.cells_per_tile * self.cell

    @property
    def block_size(self) -> float:
        return (self.block_verts - 1) * self.cell

    @property
    def blocks_x(self) -> int:
        return self.tiles_x * self.blocks_per_tile

    @property
    def size_x(self) -> float:
        return (self.verts_x - 1) * self.cell

    @property
    def size_z(self) -> float:
        return (self.verts_z - 1) * self.cell

    def material_name(self, index: int) -> str:
        """Short name of a global material: the .emat file name without extension."""
        if not 0 <= index < len(self.materials):
            return f"#{index}"
        return posixpath.basename(self.materials[index]).rsplit(".", 1)[0]

    def tile_path(self, n: int, suffix: str = ".ttile") -> str:
        folder, name = posixpath.split(self.path.replace("\\", "/"))
        stem = name.rsplit(".", 1)[0]
        return posixpath.join(folder, ".Data", f"{stem}_{n}{suffix}")

    def locate(self, x: float, z: float) -> tuple[int, int, int]:
        """(tile number, tx, tz) of a world point."""
        if not (0 <= x < self.size_x and 0 <= z < self.size_z):
            raise TerrainFormatError(f"Point ({x}, {z}) is outside the terrain (0..{self.size_x:g}, 0..{self.size_z:g}).")
        tx, tz = int(x // self.tile_size), int(z // self.tile_size)
        return tz * self.tiles_x + tx, tx, tz

    def block_id(self, tx: int, tz: int, bx: int, bz: int) -> int:
        return (tx * self.blocks_per_tile + bx) + (tz * self.blocks_per_tile + bz) * self.blocks_x


def parse_terr(data: bytes, path: str = "") -> Terrain:
    form, chunks = iff(data)
    if form != b"TERR" or b"HEAD" not in chunks or b"MATS" not in chunks:
        raise TerrainFormatError("Not a Terrain.terr file (no TERR form, HEAD or MATS).")
    version = struct.unpack("<I", chunks[b"VERS"])[0] if b"VERS" in chunks else None
    if version != 9:
        raise TerrainFormatError(f"Terrain format version {version} is not supported (known: 9).")
    vx, vz, bv, bpt = struct.unpack_from("<IIII", chunks[b"HEAD"], 0)
    cell, scale, offset = struct.unpack_from("<fff", chunks[b"HEAD"], 16)
    mats = chunks[b"MATS"]
    p, names = 2, []
    while p < len(mats):
        n = struct.unpack_from("<I", mats, p)[0]
        if n < 1 or p + 4 + n > len(mats) or mats[p + 3 + n] != 0:
            raise TerrainFormatError("Bad MATS entry.")
        names.append(mats[p + 4:p + 3 + n].decode("utf-8", "replace"))
        p += 4 + n
    return Terrain(path, vx, vz, bv, bpt, cell, scale, offset, names)


def heights(ttile: bytes, side: int) -> np.ndarray:
    """(side, side) raw u16 heights of one tile (HGHT chunk), rows = Z ascending; edges shared with neighbours.
    Height in metres = raw * height_scale + height_offset."""
    form, chunks = iff(ttile)
    data = chunks.get(b"HGHT")
    if form != b"TERR" or data is None or len(data) != side * side * 2:
        raise TerrainFormatError(f"Not a terrain tile with {side} x {side} heights (HGHT chunk).")
    return np.frombuffer(data, "<u2").reshape(side, side)


def height_at(t: Terrain, vertex, x: float, z: float) -> float:
    """Terrain height at (x, z) as the game computes it: each cell is split into two triangles along
    its (i+1, j)-(i, j+1) diagonal (checked to the millimetre on points snapped by the editor, see
    tools/zimnitrita/terrain_ttile.py). `vertex(i, j)` returns the raw height of grid vertex (i, j)."""
    fx, fz = x / t.cell, z / t.cell
    i, j = min(int(fx), t.verts_x - 2), min(int(fz), t.verts_z - 2)
    dx, dz = fx - i, fz - j
    a, b, c, d = vertex(i, j), vertex(i + 1, j), vertex(i, j + 1), vertex(i + 1, j + 1)
    raw = a + (b - a) * dx + (c - a) * dz if dx + dz <= 1 else d + (c - d) * (1 - dx) + (b - d) * (1 - dz)
    return raw * t.height_scale + t.height_offset


def block_materials(ttile: bytes) -> dict[int, tuple[int, ...]]:
    """{block id: global material indices} of one tile (LRS2 chunk)."""
    form, chunks = iff(ttile)
    if form != b"TERR" or b"LRS2" not in chunks:
        raise TerrainFormatError("Not a terrain tile (no TERR form or LRS2 chunk).")
    data, out, p = chunks[b"LRS2"], {}, 0
    while p < len(data):
        bid, _, count = struct.unpack_from("<HHH", data, p)
        out[bid] = struct.unpack_from(f"<{count}H", data, p + 6)
        p += 6 + 2 * count
    return out


@dataclass
class Mask:
    fields: np.ndarray  # (rows, cols, k) uint8: field j = weight of list[j + 1]
    total: int  # weights of a point add up to this (31 or 255)
    encoding: str


def read_mask(data: bytes) -> Mask:
    t = edds.parse(data)
    raw = edds.mip(data, t, 0)
    if t.dxgi == 42:  # R32_UINT
        v = np.frombuffer(raw, "<u4").reshape(t.height, t.width)
        fields = np.stack([(v >> (5 * k)) & 31 for k in range(6)], -1).astype(np.uint8)
        return Mask(fields, 31, "R32_UINT, 6 weights of 5 bits")
    if t.dxgi is None and not t.fourcc and t.bit_count == 32:
        return Mask(np.frombuffer(raw, np.uint8).reshape(t.height, t.width, 4).copy(), 255,
                    "32-bit, 4 weights of 8 bits")
    raise TerrainFormatError(f"Unknown surface mask format: {t.format}.")


def build_iff(form: bytes, chunks: dict[bytes, bytes]) -> bytes:
    """Inverse of iff(): chunks in the given order, no padding."""
    body = form + b"".join(tag + struct.pack(">I", len(data)) + data for tag, data in chunks.items())
    return b"FORM" + struct.pack(">I", len(body)) + body


def with_block_materials(ttile: bytes, blocks: dict[int, tuple[int, ...]]) -> bytes:
    """The tile with its LRS2 chunk rewritten from `blocks` (same block order, other chunks untouched)."""
    form, chunks = iff(ttile)
    old = block_materials(ttile)
    if set(old) != set(blocks):
        raise TerrainFormatError("The new block lists do not cover the same blocks.")
    lrs2 = b"".join(struct.pack("<HHH", bid, 0, len(blocks[bid])) + struct.pack(f"<{len(blocks[bid])}H", *blocks[bid])
                    for bid in old)
    chunks[b"LRS2"] = lrs2
    return build_iff(form, chunks)


def encode_fields5(fields: np.ndarray) -> np.ndarray:
    """(rows, cols, 6) weights 0..31 -> R32_UINT values."""
    v = np.zeros(fields.shape[:2], np.uint32)
    for k in range(6):
        v |= (fields[..., k].astype(np.uint32) & 31) << (5 * k)
    return v


def slot_weights(mask: Mask) -> np.ndarray:
    """(rows, cols, k + 1) int weights: slot 0 = the block's base material, slot j + 1 = field j."""
    f = mask.fields.astype(np.int32)
    base = np.clip(mask.total - f.sum(-1), 0, mask.total)
    return np.concatenate([base[..., None], f], -1)
