"""Shape reading and terrain_paint_shape, on the synthetic 8 x 8 m terrain of test_terrain."""

import math
import struct

import numpy as np
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from builders import build_edds, build_terr, build_ttile
from gdc_enfusion_mcp.formats import edds, shape as sh, terrain as tf
from gdc_enfusion_mcp.tools import terrain_paint as tp
from gdc_enfusion_mcp.workbench import local
from test_terrain import MATS, TERR, r32_mask, rgba_mask

D = "World/T/Terrain"


def layer(name="Area", points=((0, 0), (2, 0), (2, 2), (0, 2)), coords=(0.0, 0.0), closed=1, extra="",
          kind="PolylineShapeEntity"):
    pts = "\n".join(f'  ShapePoint "{{{i:016X}}}" {{\n   Position {x} 0 {z}\n  }}' for i, (x, z) in enumerate(points))
    return f"{kind} {name} {{\n coords {coords[0]} 0 {coords[1]}\n{extra} Points {{\n{pts}\n }}\n IsClosed {closed}\n}}\n"


def editor_dds(edds_bytes: bytes) -> bytes:
    t = edds.parse(edds_bytes)
    return t.header + edds.mip(edds_bytes, t)


@pytest.fixture
def proj(tmp_path, monkeypatch):
    root = tmp_path / "Map"
    (root / D / ".Data").mkdir(parents=True)
    (root / D / ".EditorData").mkdir()
    (root / "addon.gproj").write_text('GameProject {\n ID "Map"\n}\n')
    (root / TERR).write_bytes(build_terr(9, 3, 2, 1.0, MATS))
    lists = {0: {0: (0, 2), 1: (0,), 4: (0,), 5: (0, 1, 2, 3)},
             1: {2: (1,), 3: (1,), 6: (1,), 7: (1,)},
             2: {8: (1,), 9: (1,), 12: (1,), 13: (1,)},
             3: {10: (0,), 11: (0,), 14: (0,), 15: (0,)}}
    for n, blocks in lists.items():
        (root / D / ".Data" / f"Terrain_{n}.ttile").write_bytes(build_ttile(blocks))
        mask = r32_mask({(0, 0): [31]} if n == 0 else {})
        (root / D / ".Data" / f"Terrain_{n}_layer.edds").write_bytes(mask)
        (root / D / ".EditorData" / f"Terrain_{n}_layer.dds").write_bytes(editor_dds(mask))
    monkeypatch.setattr(local, "recent_projects", lambda: [root / "addon.gproj"])
    monkeypatch.setattr(local, "running_processes", lambda: [])
    monkeypatch.setenv("ENFUSION_BACKUP_DIR", str(tmp_path / "backups"))
    return root


def mask_of(root, n):
    return tf.slot_weights(tf.read_mask((root / D / ".Data" / f"Terrain_{n}_layer.edds").read_bytes()))


def test_shape_reading():
    s = sh.find(layer(coords=(10, 20), extra=" angles 0 90 0\n"), "Area")
    assert s.closed and s.kind == "PolylineShapeEntity"
    x, z = s.world((1, 0, 0))  # local +X with yaw 90 -> (cos 90, -sin 90) = (0, -1)
    assert math.isclose(x, 10, abs_tol=1e-9) and math.isclose(z, 19)
    spline = sh.find(layer(kind="SplineShapeEntity", points=((0, 0), (4, 0), (4, 4), (0, 4))), "Area").outline()
    assert len(spline) == 4 * sh.SEGMENT_STEPS and spline[0] == (0.0, 0.0) and spline[sh.SEGMENT_STEPS] == (4.0, 0.0)
    for text, msg in [(layer(), "No polyline"), (layer(extra=" angles 10 0 0\n"), "tilted"),
                      ("GenericEntity P {\n coords 0 0 0\n {\n" + layer() + " }\n}\n", "child of another")]:
        with pytest.raises(sh.ShapeError, match=msg):
            sh.find(text, "Area" if msg != "No polyline" else "Nope")


def test_coverage():
    sq = [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)]
    c = tp.coverage(sq, np.arange(-1.5, 6), np.array([2.0]))[0]
    assert list(c) == [0, 0, 1, 1, 1, 1, 0, 0]  # centres -1.5 .. 5.5: edge band 1 m centred on x = 0 and 4
    assert tp.coverage(sq, np.array([0.25]), np.array([2.0]))[0, 0] == 0.75


def test_paint_simulation_then_write(proj, tmp_path):
    (proj / "L.layer").write_text(layer(points=((0.5, 0.5), (7.5, 0.5), (7.5, 7.5), (0.5, 7.5))))
    before = {p: p.read_bytes() for p in proj.rglob("*") if p.is_file()}
    out = tp.paint_shape("Map", TERR, "L.layer", "Area", "Rock")
    assert out.startswith("Simulation") and all(p.read_bytes() == b for p, b in before.items())
    assert "material added to block(s) [0, 0], [1, 0], [0, 1]" in out  # tile 0; block [1, 1] already lists Rock

    out = tp.paint_shape("Map", TERR, "L.layer", "Area", "3", write=True)
    assert "previous versions saved to" in out and "TMAT" in out and "tile 0 block [0, 0]: around x 1, z 1" in out
    w = mask_of(proj, 0)
    blocks = tf.block_materials((proj / D / ".Data" / "Terrain_0.ttile").read_bytes())
    assert blocks[0] == (0, 2, 3) and blocks[5] == (0, 1, 2, 3)
    # Inner point fully Rock (1 m from the outline).
    k = blocks[0].index(3)
    assert w[1, 1, k] == 31 and w[1, 1].sum() == 31
    dds = (proj / D / ".EditorData" / "Terrain_0_layer.dds").read_bytes()
    e = (proj / D / ".Data" / "Terrain_0_layer.edds").read_bytes()
    assert dds[148:] == edds.mip(e, edds.parse(e))


def test_insert_new_base(proj):
    (proj / "L.layer").write_text(layer(points=((4.5, 0.5), (7.5, 0.5), (7.5, 3.5), (4.5, 3.5))))  # tile 1: lists (1,)
    tp.paint_shape("Map", TERR, "L.layer", "Area", "Grass", write=True)
    blocks = tf.block_materials((proj / D / ".Data" / "Terrain_1.ttile").read_bytes())
    assert blocks[2] == (0, 1)  # Grass (0) sorts first: it becomes the implicit base
    w = mask_of(proj, 1)
    assert list(w[1, 1, :2]) == [31, 0]  # inner point: all Grass
    assert list(w[0, 0, :2]) == [15, 16]  # corner of the outline (x 4.5, z 0.5): coverage 0.5
    assert list(w[3, 3, :2]) == [15, 16]  # opposite corner


def test_refusals(proj, monkeypatch):
    (proj / "L.layer").write_text(layer(points=((0.5, 0.5), (1.5, 0.5), (1.5, 1.5))) + layer("Open", closed=0))
    for args, msg in [(("Open", "Rock"), "not closed"), (("Area", "Lava"), "not in this terrain"),
                      (("Nope", "Rock"), "No polyline")]:
        with pytest.raises(ToolError, match=msg):
            tp.paint_shape("Map", TERR, "L.layer", *args)
    # Block [1, 1] of tile 0 lists 4 materials, the full list is 7: fill it, then paint something new.
    blocks = tf.block_materials((proj / D / ".Data" / "Terrain_0.ttile").read_bytes())
    blocks[0] = (0, 1, 2, 3, 4, 5, 6)
    (proj / D / ".Data" / "Terrain_0.ttile").write_bytes(build_ttile(blocks))
    terr = build_terr(9, 3, 2, 1.0, MATS + ["{0000000000000005}T/A.emat", "{0000000000000006}T/B.emat",
                                            "{0000000000000007}T/C.emat", "{0000000000000008}T/D.emat"])
    (proj / TERR).write_bytes(terr)
    out = tp.paint_shape("Map", TERR, "L.layer", "Area", "D")
    assert "0 points painted" in out and "skipped (block already has 7 materials)" in out

    monkeypatch.setattr(local, "running_processes", lambda: [("ArmaReforgerWorkbenchSteamDiag.exe", 1)])
    with pytest.raises(ToolError, match="Workbench is running"):
        tp.paint_shape("Map", TERR, "L.layer", "Area", "Rock", write=True)
    monkeypatch.setattr(local, "running_processes", lambda: [])
    (proj / D / ".EditorData" / "Terrain_0_layer.dds").write_bytes(editor_dds(r32_mask({(2, 2): [5]})))
    with pytest.raises(ToolError, match="masks differ"):
        tp.paint_shape("Map", TERR, "L.layer", "Area", "Rock")
    m8 = rgba_mask({})
    (proj / D / ".Data" / "Terrain_0_layer.edds").write_bytes(m8)
    with pytest.raises(ToolError, match="only R32_UINT"):
        tp.paint_shape("Map", TERR, "L.layer", "Area", "Rock")
