"""Stage35 architectural planning (uv Python, reuses the frozen PCG core).

Runs reference_grammar.build + massing.build_massing + architecture.plan_facades
for a building spec and exports a flat compile_plan.json consumed by the Blender
compiler. Complex hip roofs over concave/courtyard footprints use
py_straight_skeleton; the analytical massing solver is kept for supported forms.

Usage: python plan_export.py --spec spec.json --out compile_plan.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from pcg.footprint import Footprint
from pcg import reference_grammar as rg
from pcg import massing


def _ring_area(ring):
    a = 0.0
    for i in range(len(ring)):
        x0, y0 = ring[i]
        x1, y1 = ring[(i + 1) % len(ring)]
        a += x0 * y1 - x1 * y0
    return a / 2.0


def _is_convex(ring):
    n = len(ring)
    sign = 0
    for i in range(n):
        ax, ay = ring[i]
        bx, by = ring[(i + 1) % n]
        cx, cy = ring[(i + 2) % n]
        cr = (bx - ax) * (cy - by) - (by - ay) * (cx - bx)
        if abs(cr) > 1e-9:
            s = 1 if cr > 0 else -1
            if sign == 0:
                sign = s
            elif s != sign:
                return False
    return True


def skeleton_roof_shell(f: Footprint, eave: float, rise: float):
    """Hip roof via py_straight_skeleton over arbitrary (concave/holed) polygon.

    Returns (vertices, roof_surfaces, algorithm) or None on failure.
    Boundary nodes sit at eave; interior nodes rise by normalized skeleton time.
    """
    import py_straight_skeleton as pss
    ext = [tuple(p) for p in f.exterior]
    holes = [[tuple(p) for p in h] for h in f.holes]
    try:
        sk = pss.compute_skeleton(ext, holes)
    except Exception as exc:  # diagnosed fallback
        return None, f"straight_skeleton_error:{exc}"
    nodes = sk.nodes
    faces = sk.get_faces()
    if not nodes or not faces:
        return None, "straight_skeleton_empty"
    tmax = max(n.time for n in nodes)
    if tmax <= 1e-9:
        return None, "straight_skeleton_zero_time"
    # base walls + cap from analytical flat massing
    flat = massing.build_massing(f, eave, "flat").shell
    verts = list(flat.vertices)
    surfaces = [s for s in flat.surfaces if s.role != "roof"]
    base_n = len(verts)
    # map skeleton boundary nodes to existing eave vertices where possible
    roof_vids = []
    for nd in nodes:
        x, y = nd.position
        z = eave + rise * (nd.time / tmax)
        roof_vids.append(len(verts))
        verts.append((x, y, z))
    from pcg.geometry import Surface
    for fi, face in enumerate(faces):
        ids = face[:-1] if face and face[0] == face[-1] else face
        if len(ids) < 3:
            continue
        # outward/upward winding: ensure CCW in XY for upward normal
        pts = [verts[roof_vids[i]] for i in ids]
        a = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
                for i in range(len(pts)))
        order = [roof_vids[i] for i in ids]
        if a < 0:
            order = order[::-1]
        surfaces.append(Surface(f"{f.building_id}:roof:{fi}", "roof", tuple(order)))
    from pcg.geometry import Shell
    return Shell(f.building_id, tuple(verts), tuple(surfaces), ()), "py_straight_skeleton"


def export_plan(spec: dict) -> dict:
    if "archetype" in spec:
        from adler_plan import export_adler
        return export_adler(spec, skeleton_roof_shell)
    bid = spec["building_id"]
    ext = [tuple(p) for p in spec["footprint"]["exterior"]]
    holes = [[tuple(p) for p in h] for h in spec["footprint"].get("holes", [])]
    f = Footprint(bid, ext, holes)
    rule_id = spec["rule"]
    floors = int(spec["floors"])
    eave = float(spec["eave_m"])
    top = float(spec.get("top_m", eave))
    roof = spec.get("roof", "flat")
    rise = float(spec.get("roof_rise_m", 0.0))
    party = tuple(tuple(e) for e in spec.get("party_edges", []))
    volume = bool(spec.get("volume", True))

    complex_hip = roof == "hip" and (bool(holes) or not _is_convex(ext))
    # The frozen core rejects concave hip in baseline; plan with flat then extend
    # the roof with the straight skeleton (planning is roof-independent here).
    plan_roof = "flat" if complex_hip else roof
    plan_top = eave if complex_hip else top
    v, section = rg.build(f, rule_id, floors, plan_top, roof=plan_roof, eave=eave,
                          party_edges=party, volume=volume)
    plan = v.plan
    shell = v.mass.shell
    roof_actual = v.mass.actual_roof
    fallback = v.mass.fallback_reason
    algorithm = "analytical_massing"

    if complex_hip:
        sk_shell, reason = skeleton_roof_shell(f, eave, rise if rise > 0 else eave * 0.35)
        if sk_shell is not None:
            shell = sk_shell
            roof_actual = "hip"
            fallback = None
            algorithm = "py_straight_skeleton"
        else:
            fallback = reason
            algorithm = "analytical_massing_fallback"

    facades = []
    balconies = []
    for fc in plan.facades:
        openings = []
        for o in fc.openings:
            openings.append({"id": o.id, "role": o.role, "floor": o.floor,
                             "u": o.u, "z": o.z, "width": o.width, "height": o.height})
            if o.role == "balcony_door":
                balconies.append({"facade": fc.id, "u": o.u + o.width / 2,
                                  "z": o.z, "width": o.width, "floor": o.floor,
                                  "glazed": (hash(o.id) % 2 == 0)})
        facades.append({"id": fc.id, "start": list(fc.start), "end": list(fc.end),
                        "outward": list(fc.outward), "length": fc.length,
                        "courtyard": fc.courtyard, "openings": openings})

    projections = [{"id": p.id, "facade": p.facade, "u": p.u, "U": p.U,
                    "z": p.z, "Z": p.Z, "depth": p.depth} for p in section.projections]
    entries = [{"id": e.id, "facade": e.facade, "rect": list(e.rect)} for e in section.entries]
    cores = []
    for c in section.roof_cores:
        d = {"id": c.id, "facade": c.facade, "u": c.u, "depth": c.depth}
        if hasattr(c, "width_m"):
            d.update({"width": c.width_m, "length": c.length_m, "height": c.height_m})
        cores.append(d)

    parapet = {"height": 0.5, "thickness": 0.25} if roof_actual == "flat" else None

    return {
        "building_id": bid, "rule": rule_id, "archetype": v.archetype.id,
        "variant": spec.get("variant", 0), "floors": floors, "eave_m": eave, "top_m": top,
        "roof_requested": roof, "roof_actual": roof_actual, "roof_algorithm": algorithm,
        "fallback_reason": fallback,
        "footprint": {"exterior": [list(p) for p in ext], "holes": [[list(p) for p in h] for h in holes]},
        "shell": {"vertices": [list(p) for p in shell.vertices],
                  "surfaces": [{"id": s.id, "role": s.role, "verts": list(s.vertices)} for s in shell.surfaces]},
        "facades": facades, "projections": projections, "entries": entries,
        "roof_cores": cores, "balconies": balconies, "parapet": parapet,
        "geo": spec.get("geo"), "budget": 1800,
        "seed": spec.get("seed", 0),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    plan = export_plan(spec)
    Path(args.out).write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    tris = sum(len(s["verts"]) - 2 for s in plan["shell"]["surfaces"])
    print("PLAN_OK", json.dumps({"building_id": plan["building_id"], "roof": plan["roof_actual"],
                                  "algorithm": plan["roof_algorithm"], "shell_tris": tris,
                                  "facades": len(plan["facades"]), "balconies": len(plan["balconies"]),
                                  "projections": len(plan["projections"])}))


if __name__ == "__main__":
    main()
