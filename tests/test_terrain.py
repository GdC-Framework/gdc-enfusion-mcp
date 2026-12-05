"""Terrain formats and terrain_* tools, on a synthetic 8 x 8 m terrain of 2 x 2 tiles.

Grid: 9 x 9 height points 1 m apart, blocks of 2 cells (3 vertices), 2 x 2 blocks per tile:
tiles of 4 m, blocks of 2 m, 4 blocks per side (block id = bx + bz * 4).
"""

import struct

import numpy as np
import pytest
from mcp.server.mcpserver.exceptions import ToolError
from PIL import Image

from builders import build_edds, build_iff, build_terr, build_ttile
from gdc_enfusion_mcp.formats import terrain as tf
from gdc_enfusion_mcp.tools import terrain
from gdc_enfusion_mcp.workbench import local

MATS = ["{0000000000000001}T/Grass.emat", "{0000000000000002}T/Dirt.emat",
        "{0000000000000003}T/Asphalt.emat", "{0000000000000004}T/Rock.emat"]
TERR = "World/T/Terrain/Terrain.terr"


def slope(n: int) -> bytes:
    """HGHT of tile n (5 x 5 vertices) for the plane height = x + 2 z (raw 6553 = 204.78125 m = -offset)."""
    tx, tz = n % 2, n // 2
    return b"".join(struct.pack("<H", 6553 + 32 * ((tx * 4 + i) + 2 * (tz * 4 + j))) for j in range(5) for i in range(5))


def r32_mask(values: dict[tuple[int, int], list[int]], res: int = 4) -> bytes:
    """R32_UINT mask: (row, col) -> 5-bit fields."""
    data = bytearray(res * res * 4)
    for (r, c), fields in values.items():
        struct.pack_into("<I", data, (r * res + c) * 4, sum(f << (5 * k) for k, f in enumerate(fields)))
    return build_edds(res, res, [bytes(data)], dxgi=42)


def rgba_mask(values: dict[tuple[int, int], list[int]], res: int = 4) -> bytes:
    """Legacy 32-bit mask: (row, col) -> 8-bit fields, one per byte."""
    data = bytearray(res * res * 4)
    for (r, c), fields in values.items():
        data[(r * res + c) * 4:(r * res + c) * 4 + len(fields)] = bytes(fields)
    return build_edds(res, res, [bytes(data)], fourcc=b"", bit_count=32)


@pytest.fixture
def proj(tmp_path, monkeypatch):
    root = tmp_path / "Map"
    d = root / "World" / "T" / "Terrain" / ".Data"
    d.mkdir(parents=True)
    (root / "addon.gproj").write_text('GameProject {\n ID "Map"\n}\n')
    (d.parent / "Terrain.terr").write_bytes(build_terr(9, 3, 2, 1.0, MATS))
    # Tile 0: block 0 lists Grass (base) and Asphalt; 5-bit mask.
    (d / "Terrain_0.ttile").write_bytes(build_ttile(hght=slope(0), blocks={0: (0, 2), 1: (0,), 4: (0,), 5: (0,)}))
    (d / "Terrain_0_layer.edds").write_bytes(r32_mask({(0, 0): [31], (0, 1): [10]}))
    # Tile 1: one material per block, no mask.
    (d / "Terrain_1.ttile").write_bytes(build_ttile(hght=slope(1), blocks={2: (1,), 3: (1,), 6: (1,), 7: (1,)}))
    # Tile 2: block 8 lists Dirt (base) and Rock; 8-bit mask.
    (d / "Terrain_2.ttile").write_bytes(build_ttile(hght=slope(2), blocks={8: (1, 3), 9: (1,), 12: (1,), 13: (1,)}))
    (d / "Terrain_2_layer.edds").write_bytes(rgba_mask({(0, 0): [200]}))
    (d / "Terrain_3.ttile").write_bytes(build_ttile(hght=slope(3), blocks={10: (0,), 11: (0,), 14: (0,), 15: (0,)}))
    (root / "World" / "T" / "T.ent").write_text("")
    monkeypatch.setattr(local, "recent_projects", lambda: [root / "addon.gproj"])
    monkeypatch.setenv("ENFUSION_EXPORT_DIR", str(tmp_path / "exports"))
    monkeypatch.setenv("ENFUSION_BACKUP_DIR", str(tmp_path / "backups"))
    return root


def test_formats(proj):
    t = tf.parse_terr((proj / TERR).read_bytes(), TERR)
    assert (t.tiles_x, t.tile_size, t.block_size, t.blocks_x, t.size_x) == (2, 4.0, 2.0, 4, 8.0)
    assert t.material_name(2) == "Asphalt" and t.tile_path(3) == "World/T/Terrain/.Data/Terrain_3.ttile"
    assert t.locate(5.0, 1.0) == (1, 1, 0) and t.block_id(1, 1, 0, 0) == 10
    with pytest.raises(tf.TerrainFormatError, match="outside"):
        t.locate(8.0, 0)
    # Odd-sized chunk (GRAS, 3 bytes) is not padded: an IFF reader that pads would lose the next chunk.
    form, chunks = tf.iff(build_iff(b"TEST", [(b"ODD1", b"abc"), (b"NEXT", b"xy")]))
    assert form == b"TEST" and chunks == {b"ODD1": b"abc", b"NEXT": b"xy"}
    assert tf.block_materials((proj / "World/T/Terrain/.Data/Terrain_0.ttile").read_bytes())[0] == (0, 2)

    m = tf.read_mask((proj / "World/T/Terrain/.Data/Terrain_0_layer.edds").read_bytes())
    w = tf.slot_weights(m)
    assert m.total == 31 and list(w[0, 0, :2]) == [0, 31] and list(w[0, 1, :2]) == [21, 10]
    m8 = tf.read_mask((proj / "World/T/Terrain/.Data/Terrain_2_layer.edds").read_bytes())
    assert m8.total == 255 and list(tf.slot_weights(m8)[0, 0, :2]) == [55, 200]
    with pytest.raises(tf.TerrainFormatError, match="Unknown surface mask"):
        tf.read_mask(build_edds(4, 4, [b"\0" * 64], dxgi=28))
    with pytest.raises(tf.TerrainFormatError, match="version"):
        tf.parse_terr(build_iff(b"TERR", [(b"VERS", struct.pack("<I", 5)), (b"HEAD", b"\0" * 32), (b"MATS", b"\0\0")]))


def test_info_and_surface(proj):
    out = terrain.info("project", TERR, "Map")
    assert "Size: 8 x 8 m (9 x 9 height points, 1 m apart)" in out
    assert "Tiles: 2 x 2 of 4 m" in out and "R32_UINT, 6 weights of 5 bits" in out
    assert "  2: Asphalt  {0000000000000003}T/Asphalt.emat" in out

    out = terrain.surface("project", TERR, 0.5, 0.5, "Map")
    assert "tile 0 [0, 0], block [0, 0] (id 0)" in out
    assert out.index("100.0 %  Asphalt") < out.index("0.0 %  Grass  [0] (block base)")
    assert "67.7 %  Grass" in terrain.surface("project", TERR, 1.5, 0.5, "Map")  # 21 / 31
    assert "tile without surface mask" in terrain.surface("project", TERR, 5, 1, "Map")
    out = terrain.surface("project", TERR, 0.5, 4.5, "Map")
    assert "78.4 %  Rock" in out and "weights out of 255" in out
    for args, msg in [((0.5, 9), "outside"), ((-1, 0), "outside")]:
        with pytest.raises(ToolError, match=msg):
            terrain.surface("project", TERR, *args, "Map")
    with pytest.raises(ToolError, match=r"\.terr"):
        terrain.info("project", "World/T/Terrain/x.ent", "Map")


def test_surface_map(proj, tmp_path):
    out = terrain.surface_map("project", TERR, 0, 0, 8, 8, "Map")
    png = tmp_path / "exports" / "Terrain_surfaces_0_0_8_8.png"
    assert f"Written: {png}" in out and "8 x 8 px of 1 m" in out and "4 tile(s)" in out
    lines = {l.split()[-2]: l for l in out.splitlines() if l.startswith("  #")}
    assert set(lines) == {"Grass", "Dirt", "Asphalt", "Rock"}
    assert "1.6 %" in lines["Asphalt"] and "1.6 %" in lines["Rock"]  # one point of 64 each
    img = Image.open(png).convert("RGB")
    colour = lambda name: tuple(int(lines[name].split()[0][i:i + 2], 16) for i in (1, 3, 5))
    assert img.getpixel((0, 7)) == colour("Asphalt")  # x 0, z 0 = bottom left (north up)
    assert img.getpixel((0, 3)) == colour("Rock")  # x 0, z 4
    assert img.getpixel((5, 7)) == colour("Dirt")
    assert img.getpixel((1, 7)) == colour("Grass")

    target = tmp_path / "map.png"
    target.write_bytes(b"old")
    assert "Previous file saved" in terrain.surface_map("project", TERR, 0, 0, 4, 4, "Map", str(target))
    with pytest.raises(ToolError, match="empty"):
        terrain.surface_map("project", TERR, 1, 1, 1, 5, "Map")


def test_sampling(proj, monkeypatch):
    monkeypatch.setattr(terrain, "MAX_MAP_PIXELS", 4)
    out = terrain.surface_map("project", TERR, 0, 0, 8, 8, "Map")
    assert "4 x 4 px of 2 m" in out and "sampled" in out
    assert np.isclose(sum(float(l.split()[1]) for l in out.splitlines() if l.startswith("  #")), 100, atol=0.5)


def test_height_and_link(proj):
    for x, z in [(0, 0), (1.25, 0.5), (3.9, 3.9), (4.0, 2.5), (7.5, 7.75)]:
        assert f"Height at ({x:g}, {z:g}): {x + 2 * z:.3f} m" in terrain.height("project", TERR, x, z, "Map")
    out = terrain.link("project", "World/T/T.ent", 5, 6, "Map", above=10, back=0)
    assert out.startswith("enfusion://WorldEditor/~Map:World/T/T.ent;5,27.0,6;-90,0,0")
    assert ";5,57.0,-24;-53,0,0" in terrain.link("project", "World/T/T.ent", 5, 6, "Map")
    with pytest.raises(ToolError, match="outside"):
        terrain.height("project", TERR, 9, 1, "Map")
    with pytest.raises(ToolError, match="World not found"):
        terrain.link("project", "World/T/Nope.ent", 1, 1, "Map")
    (proj / "World" / "T" / "Other.terr").write_bytes(b"")
    with pytest.raises(ToolError, match="Several"):
        terrain.link("project", "World/T/T.ent", 1, 1, "Map")
