---
name: terrain-painting
description: Paint a surface material inside a closed polyline or spline of a world layer on an Arma Reforger terrain with terrain_paint_shape, including the manual Workbench brush pass the tool cannot do (TMAT, footstep sounds). Use when the user wants to paint, repaint or check the surfaces of a terrain area.
---

# Painting a terrain surface inside a shape

`terrain_paint_shape` writes the terrain's paint masks directly, with Workbench **closed**. It cannot regenerate the tiles' `TMAT` data (surface physics, footstep sounds): Workbench rebuilds it only for blocks painted with its own brush. A paint is therefore finished only after a brush pass in Workbench.

## Steps

1. **Look at the area**: `terrain_info` (grid, materials), then `terrain_surface_map` on the shape's bounding box to see the current surfaces. `wb_shape_points` (Workbench open) gives the shape's points as the engine computes them.
2. **Simulate**: `terrain_paint_shape` with `write=false` (the default). Show the user the touched tiles and blocks, and check the material reference.
3. **Close Workbench**: it would overwrite or ignore the files. `wb_close` if `wb_launch` started it (say so); otherwise ask the user to close it and save first.
4. **Write**: `terrain_paint_shape` with `write=true`. The masks (and block material lists, when the material is new to a block) are backed up first: give the user the backup folder. The answer lists the blocks to retouch.
5. **Brush pass, by the user**: open the world in Workbench, make one real brush stroke with the same material in **each listed block**, then save. A stroke that changes nothing (same material at 100%) does not allow saving.
6. **Check**: `terrain_surface` at a few points, or `terrain_surface_map` again. Give a `world_link` for the places to look at.

## Limits

- Only terrains whose masks are in `R32_UINT` format (saved with Workbench 1.9). Older masks are refused.
- Ground vegetation follows the mask, so it is right without the brush pass; footstep sounds are not.
