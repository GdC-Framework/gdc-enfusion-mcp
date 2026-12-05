"""Polyline and spline shapes of a .layer file, as world (x, z) outlines.

A named shape is written "PolylineShapeEntity Name {" or "SplineShapeEntity Name {" (optionally
": "{GUID}prefab.et""), with:
  coords x y z            entity position (world, for a top-level entity of the layer)
  angles pitch yaw roll   optional rotation; only yaw is supported here
  IsClosed 0|1
  Points { ShapePoint "{ID}" { Position x y z  [Data { SplinePointData ... { InTangent .. OutTangent .. } }] } }
Point positions are relative to the entity. Yaw convention (checked in game on Zimnitrita, see
tools/zimnitrita/README.md): local +X goes to (cos a, -sin a) and local +Z to (sin a, cos a) in (X, Z).

Splines: tangents are only stored on points whose tangents were edited. Elsewhere they are
computed as Catmull-Rom tangents (next - previous) / 2: an assumption, to check against the engine
(ShapeEntity.GenerateTesselatedShape).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from gdc_enfusion_mcp.formats import enfusion_text as et

SHAPE_TYPES = ("PolylineShapeEntity", "SplineShapeEntity")
SEGMENT_STEPS = 16  # spline samples per segment


class ShapeError(ValueError):
    pass


@dataclass
class Shape:
    name: str
    kind: str  # PolylineShapeEntity or SplineShapeEntity
    closed: bool
    origin: tuple[float, float, float]
    yaw: float  # degrees
    points: list[tuple[float, float, float]]  # local positions
    in_tangents: list[tuple[float, float, float] | None]
    out_tangents: list[tuple[float, float, float] | None]

    def world(self, p: tuple[float, float, float]) -> tuple[float, float]:
        a = math.radians(self.yaw)
        return (self.origin[0] + p[0] * math.cos(a) + p[2] * math.sin(a),
                self.origin[2] - p[0] * math.sin(a) + p[2] * math.cos(a))

    def outline(self) -> list[tuple[float, float]]:
        """World (x, z) points of the closed outline (the last point is not repeated)."""
        if self.kind == "PolylineShapeEntity":
            return [self.world(p) for p in self.points]
        n = len(self.points)
        pts = self.points

        def vec(a, b, s=1.0):
            return tuple(s * (b[i] - a[i]) for i in range(3))

        out = []
        for i in range(n):
            j = (i + 1) % n
            p0, p1 = pts[i], pts[j]
            m0 = self.out_tangents[i] or vec(pts[i - 1], pts[j], 0.5)
            m1 = self.in_tangents[j] or vec(pts[i], pts[(j + 1) % n], 0.5)
            for s in range(SEGMENT_STEPS):
                t = s / SEGMENT_STEPS
                h00, h10 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t
                h01, h11 = -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
                out.append(self.world(tuple(h00 * p0[k] + h10 * m0[k] + h01 * p1[k] + h11 * m1[k] for k in range(3))))
        return out


def _vec(values: list[str] | None, what: str) -> tuple[float, float, float]:
    if not values or len(values) < 3:
        raise ShapeError(f"Bad {what}.")
    try:
        return float(values[0]), float(values[1]), float(values[2])
    except ValueError as e:
        raise ShapeError(f"Bad {what}: {' '.join(values)}") from e


def _prop(node: et.Node, key: str) -> list[str] | None:
    return next((vals for k, vals in node.properties if k == key), None)


def find(text: str, name: str) -> Shape:
    """The named polyline or spline shape of a layer file."""
    root = et.parse(text, strict=False)
    found: list[tuple[et.Node, int]] = []

    def visit(node: et.Node, depth: int):
        for c in node.children:
            words = [h for h, q in zip(c.header, c.quoted) if not q]
            if c.type in SHAPE_TYPES and len(words) >= 2 and words[1] == name:
                found.append((c, depth))
            visit(c, depth + 1)

    visit(root, 0)
    if not found:
        raise ShapeError(f"No polyline or spline shape named '{name}' in this layer.")
    if len(found) > 1:
        raise ShapeError(f"Several shapes are named '{name}' in this layer.")
    node, depth = found[0]
    if depth > 0:
        raise ShapeError(f"'{name}' is the child of another entity: its position is relative to its parent "
                         "(not supported; move it to the top level of a layer).")
    angles = _prop(node, "angles")
    pitch, yaw, roll = _vec(angles, "angles") if angles else (0.0, 0.0, 0.0)
    if abs(pitch) > 1e-3 or abs(roll) > 1e-3:
        raise ShapeError(f"'{name}' is tilted (angles {pitch} {yaw} {roll}): only a rotation around Y is supported.")
    points_node = node.child("Points")
    if points_node is None:
        raise ShapeError(f"'{name}' has no points.")
    pts, tin, tout = [], [], []
    for sp in points_node.children:
        pts.append(_vec(_prop(sp, "Position"), "point position"))
        data = next((n for n in sp.walk() if n.type == "SplinePointData"), None)
        tin.append(_vec(_prop(data, "InTangent"), "InTangent") if data and _prop(data, "InTangent") else None)
        tout.append(_vec(_prop(data, "OutTangent"), "OutTangent") if data and _prop(data, "OutTangent") else None)
    closed = (node.get("IsClosed") or "0") not in ("0", "")
    return Shape(name, node.type, closed, _vec(_prop(node, "coords") or ["0", "0", "0"], "coords"), yaw, pts, tin, tout)
