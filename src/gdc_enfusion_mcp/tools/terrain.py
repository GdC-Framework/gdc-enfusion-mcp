"""Terrain tools: grid and materials of a terrain, painted surfaces at a point, map of the
dominant surface over an area. Read-only on the terrain; the map is written as a PNG.

Ported from tools/zimnitrita/surfaces.py (see formats/terrain.py for the formats).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Annotated

import numpy as np
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from gdc_enfusion_mcp.backup import backup
from gdc_enfusion_mcp.formats import edds, terrain as tf
from gdc_enfusion_mcp.tools.sources import Files, SourceArg, WhereArg, strip_guid
from gdc_enfusion_mcp.tools.texture import exports_dir

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
WRITES = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
MAX_MAP_PIXELS = 2048

# Distinct colours for the map, most covering material first; grey beyond.
PALETTE = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#bcbd22",
           "#17becf", "#aec7e8", "#ffbb78", "#98df8a", "#ff9896", "#c5b0d5", "#c49c94", "#f7b6d2",
           "#dbdb8d", "#9edae5", "#393b79", "#637939"]


class _Terrain:
    """One terrain of one source, with its tiles read on demand."""

    def __init__(self, source: str, path: str, where: str):
        path = strip_guid(path)
        if not path.lower().endswith(".terr"):
            raise ToolError("Give the path of the terrain's .terr file, e.g. 'worlds/Arland/Terrain/Terrain.terr'.")
        self.files = Files(source, where)
        data = self.files.read(path)
        if data is None:
            raise ToolError(f"Terrain not found: {self.files.where(path)}")
        try:
            self.t = tf.parse_terr(data, path)
        except tf.TerrainFormatError as e:
            raise ToolError(str(e)) from e
        self.label = self.files.where(path)
        self._blocks: dict[int, dict[int, tuple[int, ...]]] = {}
        self._heights: dict[int, np.ndarray] = {}

    def vertex(self, i: int, j: int) -> float:
        """Raw height of grid vertex (i, j) (X, Z)."""
        cpt = self.t.cells_per_tile
        tc, tr = min(i // cpt, self.t.tiles_x - 1), min(j // cpt, self.t.tiles_z - 1)
        n = tr * self.t.tiles_x + tc
        if n not in self._heights:
            data = self.files.read(self.t.tile_path(n))
            if data is None:
                raise ToolError(f"Tile {n} not found: {self.files.where(self.t.tile_path(n))}")
            self._heights[n] = _check(tf.heights, data, cpt + 1)
        return float(self._heights[n][j - tr * cpt, i - tc * cpt])

    def height(self, x: float, z: float) -> tuple[float, int]:
        """(height in metres, tile number) at a world point."""
        n, _, _ = _check(self.t.locate, x, z)
        return tf.height_at(self.t, self.vertex, x, z), n

    def blocks(self, n: int) -> dict[int, tuple[int, ...]]:
        if n not in self._blocks:
            data = self.files.read(self.t.tile_path(n))
            if data is None:
                raise ToolError(f"Tile {n} not found: {self.files.where(self.t.tile_path(n))}")
            self._blocks[n] = tf.block_materials(data)
        return self._blocks[n]

    def mask(self, n: int) -> tf.Mask | None:
        data = self.files.read(self.t.tile_path(n, "_layer.edds"))
        if data is None:
            return None
        try:
            return tf.read_mask(data)
        except (tf.TerrainFormatError, edds.EddsFormatError) as e:
            raise ToolError(f"Tile {n} mask: {e}") from e

    def block_list(self, n: int, tx: int, tz: int, bx: int, bz: int) -> tuple[int, ...]:
        mats = self.blocks(n).get(self.t.block_id(tx, tz, bx, bz))
        if not mats:
            raise ToolError(f"Tile {n} has no material list for block ({bx}, {bz}).")
        return mats

    def dominant(self, n: int, tx: int, tz: int) -> tuple[np.ndarray, int]:
        """(global material index per texel, mask resolution) of a whole tile."""
        bpt = self.t.blocks_per_tile
        mask = self.mask(n)
        if mask is None:  # every block has a single material
            out = np.zeros((bpt, bpt), np.int32)
            for bz in range(bpt):
                for bx in range(bpt):
                    out[bz, bx] = self.block_list(n, tx, tz, bx, bz)[0]
            return out, bpt
        res = mask.fields.shape[0]
        bs = res // bpt
        best = tf.slot_weights(mask).argmax(-1)
        out = np.zeros((res, res), np.int32)
        for bz in range(bpt):
            for bx in range(bpt):
                mats = np.array(self.block_list(n, tx, tz, bx, bz), np.int32)
                sl = (slice(bz * bs, (bz + 1) * bs), slice(bx * bs, (bx + 1) * bs))
                out[sl] = mats[np.minimum(best[sl], len(mats) - 1)]
        return out, res


def _check(fn, *args):
    try:
        return fn(*args)
    except tf.TerrainFormatError as e:
        raise ToolError(str(e)) from e


def info(source: str, path: str, where: str = "") -> str:
    tr = _Terrain(source, path, where)
    t = tr.t
    lines = [tr.label,
             f"Size: {t.size_x:g} x {t.size_z:g} m ({t.verts_x} x {t.verts_z} height points, {t.cell:g} m apart)",
             f"Tiles: {t.tiles_x} x {t.tiles_z} of {t.tile_size:g} m, numbered tz * {t.tiles_x} + tx "
             f"({t.tile_path(0)} ...)",
             f"Blocks: {t.blocks_per_tile} x {t.blocks_per_tile} per tile, {t.block_size:g} m each",
             f"Height = stored value x {t.height_scale:g} + {t.height_offset:g} m"]
    for n in range(t.tiles_x * t.tiles_z):  # the first tile with a mask tells the encoding
        mask = tr.mask(n)
        if mask is not None:
            rows = mask.fields.shape[0]
            lines.append(f"Surface masks: {rows} x {rows} per tile ({t.tile_size / rows:g} m per point), {mask.encoding}")
            break
    lines.append(f"Materials ({len(t.materials)}):")
    lines += [f"  {i}: {t.material_name(i)}  {m}" for i, m in enumerate(t.materials)]
    return "\n".join(lines)


def surface(source: str, path: str, x: float, z: float, where: str = "") -> str:
    tr = _Terrain(source, path, where)
    t = tr.t
    n, tx, tz = _check(t.locate, x, z)
    lx, lz = x - tx * t.tile_size, z - tz * t.tile_size
    bx, bz = int(lx // t.block_size), int(lz // t.block_size)
    mats = tr.block_list(n, tx, tz, bx, bz)
    lines = [tr.label,
             f"Point ({x:g}, {z:g}): tile {n} [{tx}, {tz}], block [{bx}, {bz}] "
             f"(id {t.block_id(tx, tz, bx, bz)}), {len(mats)} material(s) in this block"]
    mask = tr.mask(n)
    if mask is None:
        if len(mats) > 1:
            raise ToolError(f"Tile {n} has no surface mask but block [{bx}, {bz}] lists {len(mats)} materials.")
        mask_total, weights = 1, [1]
        lines.append("(tile without surface mask: one material per block)")
    else:
        rows = mask.fields.shape[0]
        step = t.tile_size / rows
        r, c = int(lz // step), int(lx // step)
        w = tf.slot_weights(mask)[r, c]
        mask_total = mask.total
        weights = [int(v) for v in w[:len(mats)]]
        lines.append(f"Mask point [{c}, {r}] of {rows} x {rows} ({step:g} m), weights out of {mask_total}")
        if w[len(mats):].any():
            lines.append(f"Warning: weights beyond the block's list: {[int(v) for v in w[len(mats):]]}")
    order = sorted(range(len(mats)), key=lambda k: -weights[k] if k < len(weights) else 0)
    for k in order:
        wk = weights[k] if k < len(weights) else 0
        role = " (block base)" if k == 0 else ""
        lines.append(f"  {100 * wk / mask_total:5.1f} %  {t.material_name(mats[k])}  [{mats[k]}]{role}")
    return "\n".join(lines)


def surface_map(source: str, path: str, x0: float, z0: float, x1: float, z1: float, where: str = "",
                output: str = "") -> str:
    from PIL import Image, ImageDraw

    tr = _Terrain(source, path, where)
    t = tr.t
    x0, x1, z0, z1 = min(x0, x1), max(x0, x1), min(z0, z1), max(z0, z1)
    if x1 - x0 <= 0 or z1 - z0 <= 0:
        raise ToolError("The area is empty: give x0 < x1 and z0 < z1.")
    _check(t.locate, x0, z0)
    _check(t.locate, math.nextafter(x1, 0), math.nextafter(z1, 0))

    tiles = [(tz * t.tiles_x + tx, tx, tz)
             for tz in range(int(z0 // t.tile_size), int(math.nextafter(z1, 0) // t.tile_size) + 1)
             for tx in range(int(x0 // t.tile_size), int(math.nextafter(x1, 0) // t.tile_size) + 1)]
    step = None
    for n, _, _ in tiles:
        m = tr.mask(n)
        if m is not None:
            step = t.tile_size / m.fields.shape[0]
            break
    step = step or t.block_size
    span = max(x1 - x0, z1 - z0)
    sampled = span / step > MAX_MAP_PIXELS
    if sampled:  # one mask point every few metres, nearest point
        step *= math.ceil(span / step / MAX_MAP_PIXELS)
    cols, rows = math.ceil((x1 - x0) / step), math.ceil((z1 - z0) / step)

    grid = np.full((rows, cols), -1, np.int32)  # row 0 = z0 (south)
    xs = x0 + (np.arange(cols) + 0.5) * step
    zs = z0 + (np.arange(rows) + 0.5) * step
    for n, tx, tz in tiles:
        dom, res = tr.dominant(n, tx, tz)
        sx = (xs >= tx * t.tile_size) & (xs < (tx + 1) * t.tile_size)
        sz = (zs >= tz * t.tile_size) & (zs < (tz + 1) * t.tile_size)
        if not sx.any() or not sz.any():
            continue
        tstep = t.tile_size / res
        ci = np.minimum(((xs[sx] - tx * t.tile_size) // tstep).astype(int), res - 1)
        ri = np.minimum(((zs[sz] - tz * t.tile_size) // tstep).astype(int), res - 1)
        grid[np.ix_(sz, sx)] = dom[np.ix_(ri, ci)]

    ids, counts = np.unique(grid, return_counts=True)
    order = [int(i) for i, _ in sorted(zip(ids, counts), key=lambda p: -p[1])]
    colours = {m: PALETTE[k] if k < len(PALETTE) else "#808080" for k, m in enumerate(order)}
    rgb = np.zeros((rows, cols, 3), np.uint8)
    for m, col in colours.items():
        rgb[grid == m] = [int(col[i:i + 2], 16) for i in (1, 3, 5)]
    image = Image.fromarray(rgb[::-1])  # north up

    # Legend panel on the right.
    line_h, pad = 14, 6
    shown = order[:len(PALETTE)]
    panel_w = 12 + max(len(t.material_name(m)) for m in shown) * 7 + 60
    canvas = Image.new("RGB", (cols + panel_w, max(rows, pad * 2 + line_h * (len(shown) + 2))), "white")
    canvas.paste(image, (0, 0))
    draw = ImageDraw.Draw(canvas)
    total = grid.size
    pct = dict(zip((int(i) for i in ids), counts))
    for k, m in enumerate(shown):
        y = pad + k * line_h
        draw.rectangle([cols + pad, y + 2, cols + pad + 10, y + 12], fill=colours[m])
        draw.text((cols + pad + 16, y), f"{t.material_name(m)} {100 * pct[m] / total:.0f}%", fill="black")
    draw.text((cols + pad, pad + (len(shown) + 0.5) * line_h), f"{step:g} m/px, north up", fill="black")

    if output:
        target = Path(output)
        if target.suffix.lower() != ".png":
            raise ToolError("output must end with .png")
    else:
        stem = Path(t.path).stem
        target = exports_dir() / f"{stem}_surfaces_{x0:g}_{z0:g}_{x1:g}_{z1:g}.png"
    saved = backup([target], "terrain_surface_map") if output else None
    target.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(target)

    lines = [tr.label,
             f"Dominant surface over x {x0:g}..{x1:g}, z {z0:g}..{z1:g}: {cols} x {rows} px of {step:g} m, north up "
             f"({len(tiles)} tile(s))" + (f"; area larger than {MAX_MAP_PIXELS} points per side: "
                                          "one surface point sampled per pixel" if sampled else ""),
             f"Written: {target}"]
    lines += [f"  {colours[m]}  {100 * pct[m] / total:5.1f} %  {t.material_name(m)}  [{m}]" for m in order]
    if saved:
        lines.append(f"Previous file saved to {saved}")
    return "\n".join(lines)


def height(source: str, path: str, x: float, z: float, where: str = "") -> str:
    tr = _Terrain(source, path, where)
    h, n = tr.height(x, z)
    return f"{tr.label}\nHeight at ({x:g}, {z:g}): {h:.3f} m (tile {n})"


def world_terrain(files, world: str) -> str:
    """The .terr file of a world: the only one under the world's folder."""
    folder = strip_guid(world).replace("\\", "/").rsplit("/", 1)[0]
    found = files.find(folder, ".terr")
    if len(found) != 1:
        raise ToolError(f"{'Several' if found else 'No'} .terr file(s) under {folder}"
                        + (f" ({', '.join(found)})" if found else "") + ": give `terrain`.")
    return found[0]


def link(source: str, world: str, x: float, z: float, where: str = "", terrain: str = "",
               above: float = 40.0, back: float = 30.0) -> str:
    world = strip_guid(world)
    if not world.lower().endswith(".ent"):
        raise ToolError("Give the path of the world's .ent file, e.g. 'worlds/Arland/Arland.ent'.")
    files = Files(source, where)
    if files.read(world) is None:
        raise ToolError(f"World not found: {files.where(world)}")
    tr = _Terrain(source, terrain or world_terrain(files, world), where)
    h, _ = tr.height(x, z)
    pitch = -math.degrees(math.atan2(above, back)) if back > 0 else -90.0
    pid = files.project_id()
    link = (f"enfusion://WorldEditor/{'~' + pid + ':' if pid else ''}{world};"
            f"{x:g},{h + above:.1f},{z - back:g};{pitch:.0f},0,0")
    return (f"{link}\nCamera {above:g} m above the ground ({h:.1f} m) and {back:g} m south of ({x:g}, {z:g}), "
            f"looking north. Needs the enfusion:// protocol registered (Workbench Options > Workbench).")


TerrArg = Annotated[str, Field(description="Path of the terrain's .terr file, e.g. 'worlds/Arland/Terrain/Terrain.terr' "
                                           "or 'World/Zimnitrita/Terrain/Terrain.terr'.")]


def register(server: MCPServer) -> None:
    @server.tool(annotations=READ_ONLY)
    def terrain_info(source: SourceArg, terrain: TerrArg, where: WhereArg = "") -> str:
        """Read a terrain's grid (size, height point spacing, tiles, blocks, surface mask resolution and
        encoding) and its numbered list of surface materials. Changes nothing."""
        return info(source, terrain, where)

    @server.tool(annotations=READ_ONLY)
    def terrain_height(
        source: SourceArg,
        terrain: TerrArg,
        x: Annotated[float, Field(description="World X (m).")],
        z: Annotated[float, Field(description="World Z (m).")],
        where: WhereArg = "",
    ) -> str:
        """Terrain height at one point, as the game computes it (two triangles per cell). Changes nothing."""
        return height(source, terrain, x, z, where)

    @server.tool(annotations=READ_ONLY)
    def world_link(
        source: SourceArg,
        world: Annotated[str, Field(description="Path of the world's .ent file, e.g. 'worlds/Arland/Arland.ent' "
                                                "or 'World/Zimnitrita/Zimnitrita.ent'.")],
        x: Annotated[float, Field(description="World X (m) of the point to look at.")],
        z: Annotated[float, Field(description="World Z (m) of the point to look at.")],
        where: WhereArg = "",
        terrain: Annotated[str, Field(description="The world's .terr file, when its folder holds several.")] = "",
        above: Annotated[float, Field(description="Camera height above the ground (m).")] = 40.0,
        back: Annotated[float, Field(description="Camera distance south of the point (m); 0 = straight down.")] = 30.0,
    ) -> str:
        """An enfusion:// link that opens the World Editor on a world with the camera above a point,
        looking at it from the south. Give it to the user with any world coordinates. Changes nothing."""
        return link(source, world, x, z, where, terrain, above, back)

    @server.tool(annotations=READ_ONLY)
    def terrain_surface(
        source: SourceArg,
        terrain: TerrArg,
        x: Annotated[float, Field(description="World X (m).")],
        z: Annotated[float, Field(description="World Z (m).")],
        where: WhereArg = "",
    ) -> str:
        """Painted surface materials at one point of a terrain: its tile and block, the block's materials
        and their weight (%) at that point. Changes nothing."""
        return surface(source, terrain, x, z, where)

    @server.tool(annotations=WRITES)
    def terrain_surface_map(
        source: SourceArg,
        terrain: TerrArg,
        x0: Annotated[float, Field(description="West edge, world X (m).")],
        z0: Annotated[float, Field(description="South edge, world Z (m).")],
        x1: Annotated[float, Field(description="East edge, world X (m).")],
        z1: Annotated[float, Field(description="North edge, world Z (m).")],
        where: WhereArg = "",
        output: Annotated[str, Field(description="PNG file to write. Default: %LOCALAPPDATA%/gdc-enfusion-mcp/exports/ "
                                                 "(overwritten). An existing file given here is backed up first.")] = "",
    ) -> str:
        """Write a PNG map of the dominant painted surface over an area (one pixel per surface mask point,
        north up, legend on the right) and list each material's colour and share. Areas larger than 2048
        points per side are sampled (one point every few metres), e.g. for a whole map."""
        return surface_map(source, terrain, x0, z0, x1, z1, where, output)
