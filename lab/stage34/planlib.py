"""Pure-python plan contract shared by the Blender cook and unit tests.

No bpy/bmesh imports here so it runs in the plain test environment.
"""
from __future__ import annotations

import math

MATERIAL_KEYS = ("wall", "roof", "concrete", "balcony_slab", "guard", "glass_proxy")
NEAR_BUDGET = 1800


def validate_plan(plan: dict) -> None:
    fp = plan["footprint"]
    if len(fp) < 3:
        raise ValueError("footprint needs >= 3 points")
    area2 = 0.0
    for i in range(len(fp)):
        x0, y0 = fp[i]
        x1, y1 = fp[(i + 1) % len(fp)]
        if not (math.isfinite(x0) and math.isfinite(y0)):
            raise ValueError("non-finite footprint coordinate")
        area2 += x0 * y1 - x1 * y0
    if area2 <= 0:
        raise ValueError("footprint must be CCW with positive area")
    if plan["floors"] < 1 or plan["floor_height"] <= 0:
        raise ValueError("floors/floor_height invalid")
    for b in plan.get("balconies", []):
        if b["depth"] > plan.get("balcony_envelope", 1.2):
            raise ValueError("balcony depth exceeds allowed footprint envelope projection")
        if not (0.0 <= b["t"] <= 1.0):
            raise ValueError("balcony t outside edge")


def footprint_area(fp) -> float:
    a = 0.0
    for i in range(len(fp)):
        x0, y0 = fp[i]
        x1, y1 = fp[(i + 1) % len(fp)]
        a += x0 * y1 - x1 * y0
    return a / 2.0


def edge_frames(fp):
    n = len(fp)
    for i in range(n):
        x0, y0 = fp[i]
        x1, y1 = fp[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        if length < 1e-9:
            raise ValueError("degenerate footprint edge")
        tx, ty = dx / length, dy / length
        yield ((x0, y0), (x1, y1), (tx, ty), (ty, -tx), length)
