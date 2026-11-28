"""Stage35 driver: reproduce the 16 control buildings (fixtures 0/1) through the
Blender compiler (no EGL/GLSL), collect metrics, and capture native PNGs via the
Stage34 standalone lab. Also generates complex hip roofs over concave/courtyard.

Usage: python generate.py --run-id s35 [--no-capture] [--only N]
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "stage34"))
sys.path.insert(0, str(REPO / "src"))
import config as config_mod
import plan_export
from pcg import reference_grammar as rg

BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
RULE_ORDER = ["walkup_sections", "long_slab", "section_slab", "tower_stacks",
              "tall_bay_tower", "pitched_residential", "office_frame", "service_hall"]
SPEC = [(72., 15., 5, 'flat', 0.), (116., 14., 11, 'flat', 0.), (93., 16., 13, 'flat', 0.),
        (48., 20., 17, 'flat', 0.), (52., 18., 22, 'flat', 0.), (18., 14., 2, 'hip', 2.4),
        (38., 15., 6, 'flat', 0.), (60., 20., 1, 'gable', 2.4)]


def fixtures(variant):
    """Replicates lab/zero_reference_grammar.fixtures input plans (no EGL chain)."""
    for i, (name, (w, d, n, roof, rise)) in enumerate(zip(RULE_ORDER, SPEC)):
        holes = []
        party = ()
        if variant:
            w *= .76 + .08 * (i % 3); d *= 1.10
            n += 1 if i not in (5, 7) else 0
        outer = [(0, 0), (w, 0), (w, d), (0, d)]
        if variant and i == 2:
            outer = [(0, 0), (w, 0), (w, d), (w * .48, d), (w * .48, d * 1.65), (0, d * 1.65)]
        if variant and i == 4:
            outer = [(0, 0), (w * .5, 0), (w * .5, d * .18), (w, d * .18), (w, d), (0, d)]
        if variant and i == 6:
            holes = [[(w * .28, d * .30), (w * .72, d * .30), (w * .72, d * .70), (w * .28, d * .70)]]
        if variant and i == 7:
            roof = 'flat'; rise = 0.
        if variant:
            a = math.radians(17 if i % 2 == 0 else -23)
            R = ((math.cos(a), -math.sin(a)), (math.sin(a), math.cos(a)))
            outer = [(R[0][0] * x + R[0][1] * y, R[1][0] * x + R[1][1] * y) for x, y in outer]
            holes = [[(R[0][0] * x + R[0][1] * y, R[1][0] * x + R[1][1] * y) for x, y in h] for h in holes]
        if variant and i == 0:
            party = ((0, 1),)
        eave = n * rg.RULES[name].pitch
        top = eave + rise
        yield {
            "building_id": f"reference30:{name}:{variant}", "rule": name, "variant": variant,
            "floors": n, "eave_m": eave, "top_m": top, "roof": roof, "roof_rise_m": rise,
            "footprint": {"exterior": [list(p) for p in outer], "holes": [[list(p) for p in h] for h in holes]},
            "party_edges": [list(e) for e in party], "volume": True, "seed": 3500 + i * 10 + variant,
            "geo": {"horizontal_crs": "EPSG:32637", "vertical_datum": "WGS84_Ellipsoid",
                    "anchor_easting": 500000 + (i % 3 - 1) * 142, "anchor_northing": 6100000 + (i // 3 - 1) * 86,
                    "anchor_height": 12},
        }


def complex_specs():
    yield {"building_id": "complex:hip_concave", "rule": "pitched_residential", "variant": 0,
           "floors": 4, "eave_m": 12.2, "top_m": 15.0, "roof": "hip", "roof_rise_m": 2.8,
           "footprint": {"exterior": [[0, 0], [12, 0], [12, 8], [7, 8], [7, 12], [0, 12]], "holes": []},
           "party_edges": [], "volume": False, "seed": 3590}
    yield {"building_id": "complex:hip_courtyard", "rule": "pitched_residential", "variant": 0,
           "floors": 4, "eave_m": 12.2, "top_m": 15.0, "roof": "hip", "roof_rise_m": 2.8,
           "footprint": {"exterior": [[0, 0], [20, 0], [20, 20], [0, 20]], "holes": [[[6, 6], [14, 6], [14, 14], [6, 14]]]},
           "party_edges": [], "volume": False, "seed": 3591}


def compile_spec(spec, rd, cfg, tiers=("Near", "Lite")):
    plan_path = rd / f"{spec['building_id'].replace(':', '_')}_plan.json"
    plan = plan_export.export_plan(spec)
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    out = {"spec": spec, "plan": plan_path.name, "tiers": {}}
    for tier in tiers:
        fbx = rd / f"{plan_path.stem}_{tier}.fbx"
        binp = rd / f"{plan_path.stem}_{tier}.bin"
        cmd = [BLENDER, "-b", "--factory-startup", "-P", str(HERE / "blender_compile.py"), "--",
               "--plan", str(plan_path), "--out", str(fbx), "--bin", str(binp), "--tier", tier]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=cfg["blender_timeout_seconds"])
        line = next((l for l in p.stdout.splitlines() if l.startswith("COMPILE_OK")), None)
        if not line:
            out["tiers"][tier] = {"error": p.stdout[-500:] + p.stderr[-500:]}
            continue
        info = json.loads(line[len("COMPILE_OK "):])
        meta = json.loads(Path(str(fbx) + ".meta.json").read_text(encoding="utf-8"))
        info["meta"] = str(fbx) + ".meta.json"
        info["bin"] = str(binp)
        info["components"] = meta["components"]
        info["budget_omitted"] = meta["budget_omitted"]
        info["component_types"] = sorted({c["type"] for c in meta["components"]})
        out["tiers"][tier] = info
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--run-id", default="s35")
    ap.add_argument("--no-capture", action="store_true")
    ap.add_argument("--only", type=int)
    args = ap.parse_args()
    cfg = config_mod.load(args.config)
    rd = Path(cfg["artifacts_dir"]) / args.run_id
    rd.mkdir(parents=True, exist_ok=True)

    specs = []
    for v in (0, 1):
        specs.extend(fixtures(v))
    specs.extend(complex_specs())

    results = []
    for idx, spec in enumerate(specs):
        if args.only is not None and idx != args.only:
            continue
        t0 = time.monotonic()
        res = compile_spec(spec, rd, cfg)
        res["seconds"] = round(time.monotonic() - t0, 2)
        results.append(res)
        near = res["tiers"].get("Near", {})
        lite = res["tiers"].get("Lite", {})
        print(f"[{idx}] {spec['building_id']}: Near {near.get('triangles')} Lite {lite.get('triangles')} "
              f"roof={near.get('roof')} comps={near.get('components')} omit={len(near.get('budget_omitted', []))}")

    (rd / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    print("GENERATE_DONE", len(results), "buildings ->", rd)


if __name__ == "__main__":
    main()
