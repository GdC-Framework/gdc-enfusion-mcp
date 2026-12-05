"""terrain_paint_shape: paint one surface material inside a closed polyline or spline of a layer.

Generalises tools/zimnitrita/paint_circle.py (a disc on one tile) to any closed shape over any
number of tiles. Writes, per touched tile, the surface mask in .EditorData (_layer.dds) and .Data
(_layer.edds, stored uncompressed), and the tile's LRS2 chunk when a material is added to a block.
It does NOT update the tile's TMAT chunk (materials present per block and per-point data derived
from the mask), nor the distant textures (_supertexture): Workbench rebuilds them when it saves the
tile. Only the 5-bit (R32_UINT) mask encoding is written. Workbench must be closed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import numpy as np
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from gdc_enfusion_mcp.backup import backup
from gdc_enfusion_mcp.formats import edds, shape as sh, terrain as tf
from gdc_enfusion_mcp.tools import project
from gdc_enfusion_mcp.tools.terrain import TerrArg, _Terrain
from gdc_enfusion_mcp.workbench import local

WRITES = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False)
TOTAL = 31
MAX_SLOTS = 7


def coverage(poly: list[tuple[float, float]], xs: np.ndarray, zs: np.ndarray) -> np.ndarray:
    """(len(zs), len(xs)) share of each point covered by the polygon: 1 inside, 0 outside, linear
    over the 1 m band centred on the outline."""
    X, Z = np.meshgrid(xs, zs)
    inside = np.zeros(X.shape, bool)
    dist = np.full(X.shape, np.inf)
    for (ax, az), (bx, bz) in zip(poly, poly[1:] + poly[:1]):
        with np.errstate(divide="ignore", invalid="ignore"):
            cross = ((az > Z) != (bz > Z)) & (X < (bx - ax) * (Z - az) / (bz - az) + ax)
        inside ^= cross
        dx, dz = bx - ax, bz - az
        length2 = dx * dx + dz * dz
        t = np.clip(((X - ax) * dx + (Z - az) * dz) / length2, 0, 1) if length2 > 0 else 0.0
        dist = np.minimum(dist, np.hypot(X - ax - t * dx, Z - az - t * dz))
    return np.clip(np.where(inside, dist, -dist) + 0.5, 0, 1)


def _repaint(w: np.ndarray, c: np.ndarray, k: int) -> np.ndarray:
    """Slot weights (…, 7) after painting slot k with coverage c; integers adding up to 31."""
    ww = w * (1 - c)[..., None]
    ww[..., k] += TOTAL * c
    q = np.floor(ww + 0.5).astype(np.int64)
    others = q.sum(-1) - q[..., k]
    q[..., k] = TOTAL - others
    while (q[..., k] < 0).any():  # rounding pushed the others above 31: take from the largest
        neg = q[..., k] < 0
        tmp = q.copy()
        tmp[..., k] = -1
        big = tmp.argmax(-1)
        rows, cols = np.nonzero(neg)
        q[rows, cols, big[rows, cols]] -= 1
        q[rows, cols, k] += 1
    return q


def _material(t: tf.Terrain, material: str) -> int:
    m = material.strip()
    if m.isdigit() and int(m) < len(t.materials):
        return int(m)
    hits = [i for i, full in enumerate(t.materials)
            if t.material_name(i).lower() == m.lower() or full.lower().endswith(m.lower())]
    if len(hits) != 1:
        raise ToolError(f"Material '{material}' {'is ambiguous' if hits else 'is not in this terrain'} "
                        "(see terrain_info for the list).")
    return hits[0]


def paint_shape(proj: str, terrain_path: str, layer: str, name: str, material: str, write: bool = False) -> str:
    tr = _Terrain("project", terrain_path, proj)
    t = tr.t
    root = project.project_dir(proj)
    mat = _material(t, material)
    layer_file = project.inside(root, layer)
    if not layer_file.is_file():
        raise ToolError(f"Layer not found: {layer_file}")
    try:
        s = sh.find(layer_file.read_text(encoding="utf-8-sig", errors="replace"), name)
    except sh.ShapeError as e:
        raise ToolError(str(e)) from e
    if not s.closed:
        raise ToolError(f"'{name}' is not closed (IsClosed): only the inside of a closed shape can be painted.")
    poly = s.outline()
    if len(poly) < 3:
        raise ToolError(f"'{name}' has fewer than 3 points.")
    xs_all, zs_all = [p[0] for p in poly], [p[1] for p in poly]
    if min(xs_all) < 0 or min(zs_all) < 0 or max(xs_all) > t.size_x or max(zs_all) > t.size_z:
        raise ToolError(f"'{name}' is not entirely on the terrain.")
    x0, x1, z0, z1 = min(xs_all) - 1, max(xs_all) + 1, min(zs_all) - 1, max(zs_all) + 1  # soft edge

    folder = Path(terrain_path.replace("\\", "/")).parent.as_posix()
    stem = Path(terrain_path).stem
    report, writes = [], []
    touched: list[tuple[int, int, int, float, float]] = []  # (tile, bx, bz, centre x, centre z)
    painted = skipped = 0
    added: list[str] = []
    for tz in range(max(0, int(z0 // t.tile_size)), min(t.tiles_z - 1, int(z1 // t.tile_size)) + 1):
        for tx in range(max(0, int(x0 // t.tile_size)), min(t.tiles_x - 1, int(x1 // t.tile_size)) + 1):
            n = tz * t.tiles_x + tx
            ttile_p = project.inside(root, t.tile_path(n))
            edds_p = project.inside(root, t.tile_path(n, "_layer.edds"))
            dds_p = project.inside(root, f"{folder}/.EditorData/{stem}_{n}_layer.dds")
            if not edds_p.is_file() or not dds_p.is_file():
                metres = (np.arange(int(t.tile_size)) + 0.5)
                if not coverage(poly, tx * t.tile_size + metres, tz * t.tile_size + metres).any():
                    continue  # in the bounding box only
                raise ToolError(f"Tile {n} has no surface mask yet ({edds_p.name} / {dds_p.name}): "
                                "paint it once in Workbench first.")
            e_raw, d_raw, tt_raw = edds_p.read_bytes(), dds_p.read_bytes(), ttile_p.read_bytes()
            et = edds.parse(e_raw)
            if et.dxgi != 42 or et.mip_count != 1:
                raise ToolError(f"Tile {n}: mask {et.format} with {et.mip_count} mip(s); only R32_UINT with one mip is written.")
            data = edds.mip(e_raw, et)
            if d_raw[:4] != b"DDS " or len(d_raw) < 148 + len(data) or d_raw[148:148 + len(data)] != data:
                raise ToolError(f"Tile {n}: .EditorData and .Data masks differ; open and save the world in Workbench first.")
            mask = tf.read_mask(e_raw)
            res = mask.fields.shape[0]
            step = t.tile_size / res
            centres = (np.arange(res) + 0.5) * step
            cov = coverage(poly, tx * t.tile_size + centres, tz * t.tile_size + centres)
            if not cov.any():
                continue
            w = tf.slot_weights(mask).astype(np.float64)
            fields = mask.fields.copy()
            blocks = tf.block_materials(tt_raw)
            bs = res // t.blocks_per_tile
            tile_painted = tile_skipped = 0
            tile_added = []
            for bz in range(t.blocks_per_tile):
                for bx in range(t.blocks_per_tile):
                    sl = (slice(bz * bs, (bz + 1) * bs), slice(bx * bs, (bx + 1) * bs))
                    c = cov[sl]
                    if not c.any():
                        continue
                    bid = t.block_id(tx, tz, bx, bz)
                    mats = blocks[bid]
                    wb = w[sl]
                    if mat not in mats:
                        if len(mats) >= MAX_SLOTS:
                            tile_skipped += int((c > 0).sum())
                            continue
                        new = tuple(sorted(mats + (mat,)))
                        k = new.index(mat)
                        wb = np.concatenate([wb[..., :k], np.zeros(wb.shape[:2] + (1,)), wb[..., k:MAX_SLOTS - 1]], -1)
                        blocks[bid] = mats = new
                        tile_added.append(f"[{bx}, {bz}]")
                    k = mats.index(mat)
                    q = _repaint(wb, c, k)
                    fields[sl] = q[..., 1:].astype(np.uint8)
                    tile_painted += int((c > 0).sum())
                    touched.append((n, bx, bz, tx * t.tile_size + (bx + 0.5) * t.block_size,
                                    tz * t.tile_size + (bz + 0.5) * t.block_size))
            painted += tile_painted
            skipped += tile_skipped
            added += [f"tile {n} block {b}" for b in tile_added]
            report.append(f"  tile {n} [{tx}, {tz}]: {tile_painted} points painted"
                          + (f", {tile_skipped} skipped (block already has 7 materials)" if tile_skipped else "")
                          + (f", material added to block(s) {', '.join(tile_added)}" if tile_added else ""))
            if not tile_painted:
                continue
            new_data = tf.encode_fields5(fields).astype("<u4").tobytes()
            files = {dds_p: d_raw[:148] + new_data + d_raw[148 + len(new_data):],
                     edds_p: edds.write_copy(et.header, [new_data])}
            if tile_added:
                files[ttile_p] = tf.with_block_materials(tt_raw, blocks)
            writes.append(files)

    head = [f"{s.kind} '{name}' ({len(s.points)} points, outline of {len(poly)}), material {t.material_name(mat)} [{mat}]",
            f"{painted} points painted ({painted * (t.tile_size / res) ** 2:.0f} m²)" + (f", {skipped} skipped" if skipped else "")
            if writes else "Nothing to paint."]
    if not write:
        return "\n".join(["Simulation (nothing written; write=true to apply):"] + head + report)
    if local.running_processes():
        raise ToolError("Workbench is running: close it before painting (it would overwrite or ignore the files).")
    all_files = [p for f in writes for p in f]
    saved = backup(all_files, "terrain_paint_shape")
    for f in writes:
        for p, content in f.items():
            p.write_bytes(content)
    for f in writes:  # read back
        for p, content in f.items():
            if p.read_bytes() != content:
                raise ToolError(f"Read-back check failed for {p}; restore from {saved}.")
    return "\n".join(head + report + [
        f"Written: {len(all_files)} file(s); previous versions saved to {saved}",
        "NOT UPDATED: the tiles' TMAT chunk (surface physics: footstep sounds, particles...). Workbench only rebuilds "
        "it for the blocks painted with its own brush (checked 08/11/2026). Until gdc-enfusion-mcp writes TMAT: in "
        "Workbench, give one small real brush stroke in each block below, then save the world:"]
        + [f"  tile {n} block [{bx}, {bz}]: around x {cx:g}, z {cz:g} ({t.block_size:g} m block)"
           for n, bx, bz, cx, cz in touched])


def register(server: MCPServer) -> None:
    @server.tool(annotations=WRITES)
    def terrain_paint_shape(
        project_ref: Annotated[str, Field(description="Project (mod in development): gproj ID or folder.")],
        terrain: TerrArg,
        layer: Annotated[str, Field(description="Layer file of the shape, relative to the project, e.g. "
                                                "'World/Zimnitrita/Zimnitrita_Layers/X.layer'.")],
        shape_name: Annotated[str, Field(description="Name of a closed PolylineShapeEntity or SplineShapeEntity "
                                                     "at the top level of that layer.")],
        material: Annotated[str, Field(description="Surface material of the terrain: name (e.g. 'Cobblestone_01_Wave') "
                                                   "or number (see terrain_info).")],
        write: Annotated[bool, Field(description="false (default) = simulation, nothing written; true = write, "
                                                 "Workbench closed, files backed up first.")] = False,
    ) -> str:
        """Paint one surface material inside a closed polyline or spline of a layer (1 m soft edge), on a
        terrain of a project. Simulation by default. When writing: Workbench must be closed; the masks
        (and block material lists, when the material is new to a block) are backed up then written.
        LIMITATION: the tiles' TMAT data (surface physics, footstep sounds) is not written; Workbench rebuilds it
        only for blocks painted with its brush, so the answer lists the touched blocks to retouch by hand."""
        return paint_shape(project_ref, terrain, layer, shape_name, material, write)
