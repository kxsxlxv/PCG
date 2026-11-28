"""Stage35 targeted tests: determinism, footprint/height preservation, budget,
roof normals, detail/window intersection. Runs Blender via subprocess.

Usage: python tests.py --run-id s35
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "stage34"))
sys.path.insert(0, str(HERE.parents[1] / "src"))
import config as config_mod
import plan_export
import generate

BLENDER = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read_bin_normals(path):
    d = Path(path).read_bytes()
    off = 4
    sc = struct.unpack_from("<i", d, off)[0]; off += 4
    roof_nz = []
    for _ in range(sc):
        nl = struct.unpack_from("<i", d, off)[0]; off += 4
        name = d[off:off + nl].decode(); off += nl
        vc, ic = struct.unpack_from("<ii", d, off); off += 8
        off += vc * 12
        nrm = struct.unpack_from(f"<{vc * 3}f", d, off); off += vc * 12
        off += vc * 8 + ic * 4
        if "roof" in name:
            roof_nz.extend(nrm[i * 3 + 2] for i in range(vc))
    return roof_nz


def compile_once(spec, rd, tag, tier="Near"):
    plan = plan_export.export_plan(spec)
    pp = rd / f"test_{tag}_plan.json"
    pp.write_text(json.dumps(plan, ensure_ascii=False))
    fbx = rd / f"test_{tag}.fbx"
    binp = rd / f"test_{tag}.bin"
    cmd = [BLENDER, "-b", "--factory-startup", "-P", str(HERE / "blender_compile.py"), "--",
           "--plan", str(pp), "--out", str(fbx), "--bin", str(binp), "--tier", tier]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    ok = any(l.startswith("COMPILE_OK") for l in p.stdout.splitlines())
    return ok, binp, plan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--run-id", default="s35")
    args = ap.parse_args()
    cfg = config_mod.load(args.config)
    rd = Path(cfg["artifacts_dir"]) / args.run_id
    rd.mkdir(parents=True, exist_ok=True)
    results = []

    def check(name, ok, **ev):
        results.append({"test": name, "pass": bool(ok), **ev})
        print(f"{'PASS' if ok else 'FAIL'} {name} {ev}")

    spec = list(generate.complex_specs())[0]  # concave hip
    spec["building_id"] = "test:det"

    # Determinism: two independent Blender cooks of one complex building.
    ok1, bin1, plan1 = compile_once(spec, rd, "det_a")
    ok2, bin2, plan2 = compile_once(spec, rd, "det_b")
    check("determinism_complex_cook", ok1 and ok2 and sha(bin1) == sha(bin2),
          sha_a=sha(bin1)[:12], sha_b=sha(bin2)[:12])

    # Footprint + height preservation.
    fp = spec["footprint"]["exterior"]
    base = [v for v in plan1["shell"]["vertices"] if abs(v[2]) < 1e-6]
    fp_match = all(any(abs(b[0] - p[0]) < 1e-6 and abs(b[1] - p[1]) < 1e-6 for b in base) for p in fp)
    eave_ok = abs(max(v[2] for v in base) - 0) < 1e-6
    wall_top = max(v[2] for v in plan1["shell"]["vertices"] if v[2] <= spec["eave_m"] + 1e-6)
    check("footprint_preserved", fp_match, points=len(fp))
    check("eave_height_preserved", abs(wall_top - spec["eave_m"]) < 1e-3, eave=spec["eave_m"], got=wall_top)

    # Roof normals point up.
    nz = read_bin_normals(bin1)
    check("roof_normals_up", nz and all(z > 0 for z in nz), min_nz=min(nz) if nz else None)

    # Roof algorithm for concave = straight skeleton.
    check("concave_hip_skeleton", plan1["roof_algorithm"] == "py_straight_skeleton",
          algorithm=plan1["roof_algorithm"])

    # Budget + Lite<=Near across the 18 control buildings.
    res = json.loads((rd / "results.json").read_text())
    budget_ok = True
    lite_ok = True
    maxn = 0
    for r in res:
        n = r["tiers"]["Near"].get("triangles", 0)
        l = r["tiers"]["Lite"].get("triangles", 0)
        maxn = max(maxn, n)
        if not (0 < n <= 1800):
            budget_ok = False
        if not (0 < l <= n):
            lite_ok = False
    check("near_budget_1800", budget_ok, max_near=maxn)
    check("lite_le_near", lite_ok)

    # Courtyard roof uses skeleton too.
    cs = list(generate.complex_specs())[1]
    okc, binc, planc = compile_once(cs, rd, "court")
    check("courtyard_hip_skeleton", okc and planc["roof_algorithm"] == "py_straight_skeleton",
          algorithm=planc["roof_algorithm"])

    # Detail/window intersection: projections must not cover balcony doors (plan enforces).
    # Verify no projection overlaps a balcony_door opening on the same facade.
    overlap = 0
    for fc in planc["facades"]:
        doors = [o for o in fc["openings"] if o["role"] == "balcony_door"]
        for p in [p for p in planc["projections"] if p["facade"] == fc["id"]]:
            for o in doors:
                if min(p["U"], o["u"] + o["width"]) > max(p["u"], o["u"]) and \
                   min(p["Z"], o["z"] + o["height"]) > max(p["z"], o["z"]):
                    overlap += 1
    check("projection_door_no_overlap", overlap == 0, overlaps=overlap)

    n_pass = sum(1 for r in results if r["pass"])
    summary = {"run_id": args.run_id, "passed": n_pass, "total": len(results), "results": results}
    (rd / "test_summary.json").write_text(json.dumps(summary, indent=1))
    print(f"TESTS {n_pass}/{len(results)} passed")


if __name__ == "__main__":
    main()
