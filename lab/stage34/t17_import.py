"""T17: accept the historical Stage33 16-building control set natively.

The 16 control buildings = 8 grammar rules x 2 variants, packed into
grammar_0/tile_opaque.glb (variant 0, Near) + grammar_1/tile_opaque.glb
(variant 1, Near), with Lite counterparts tile_lite_opaque.glb. Cutout detail
GLBs (antenna/roof_balcony) are imported as alpha-cutout probes.

Each GLB is converted to FBX via Blender (mature UNIGINE import path), imported
natively, rendered-triangle counts measured, hashes + material coverage recorded,
and a contact sheet captured. Proves RECEIVER compatibility, NOT grammar migration.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as config_mod
import lab
from mcp_client import EditorClient

REPO = config_mod.REPO_ROOT
CONVERT_EXPR = """
import bpy, sys
src, dst = sys.argv[-2], sys.argv[-1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
for o in bpy.data.objects:
    if o.type == 'MESH': o.select_set(True)
bpy.ops.export_scene.fbx(filepath=dst, use_selection=True, axis_forward='Y',
    axis_up='Z', use_mesh_modifiers=True, mesh_smooth_type='FACE',
    add_leaf_bones=False, bake_anim=False, path_mode='AUTO')
print('CONVERT_OK')
"""


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def building_ids(src: Path, variant_dir: str):
    p = src / variant_dir / "parameters.json"
    if not p.exists():
        return []
    recs = json.loads(p.read_text())
    return sorted({r["building"] for r in recs})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--source", default=str(REPO / "artifacts" / "zero-efficient-grammar"))
    ap.add_argument("--run-id", default="t17")
    args = ap.parse_args()
    cfg = config_mod.load(args.config)
    c = EditorClient(cfg["mcp_url"])
    rd = Path(cfg["artifacts_dir"]) / args.run_id
    rd.mkdir(parents=True, exist_ok=True)
    src = Path(args.source)
    if not src.exists():
        print(json.dumps({"status": "BLOCKED", "reason": f"missing {src}"}))
        return 2

    data_dir = Path(cfg["data_dir"])
    # hide lab meshes so counts isolate control tiles
    for n in c.call("list_nodes", {"type": "ObjectMeshStatic"}).get("nodes", []):
        c.call("set_node_enabled", {"node": n["node_id"], "enabled": False})

    targets = [
        ("grammar_0", "tile_opaque.glb", "near_v0", [0, 0, 0]),
        ("grammar_1", "tile_opaque.glb", "near_v1", [600, 0, 0]),
        ("grammar_0", "tile_lite_opaque.glb", "lite_v0", [0, 600, 0]),
        ("grammar_1", "tile_lite_opaque.glb", "lite_v1", [600, 600, 0]),
        ("grammar_0", "roof_balcony_cutout.glb", "cutout_v0", [0, -300, 0]),
        ("grammar_1", "antenna_cutout.glb", "cutout_v1", [600, -300, 0]),
    ]
    records = []
    for vdir, glbname, name, pos in targets:
        glb = src / vdir / glbname
        if not glb.exists():
            records.append({"name": name, "status": "MISSING"})
            continue
        fbx = data_dir / f"{name}.fbx"
        proc = subprocess.run([cfg["blender_exe"], "-b", "--factory-startup",
                               "--python-expr", CONVERT_EXPR, "--", str(glb), str(fbx)],
                              capture_output=True, text=True, timeout=cfg["blender_timeout_seconds"])
        if "CONVERT_OK" not in proc.stdout:
            records.append({"name": name, "status": "FAIL", "err": proc.stderr[-300:]})
            continue
        ap = lab.apply(c, cfg, name)
        node = ap["node_name"]
        c.call("transform_node", {"node": node, "position": pos})
        tc = lab.triangle_count(c, node)
        surfs = c.call("node_surface", {"node": node, "action": "list"}).get("surfaces", [])
        records.append({
            "name": name, "glb": f"{vdir}/{glbname}", "glb_sha256": sha(glb),
            "fbx_sha256": sha(fbx), "native_triangles": tc["triangles"],
            "surfaces": len(surfs), "materials": sorted({s["material"] for s in surfs}),
            "buildings": building_ids(src, vdir) if "tile" in glbname else [],
            "node_id": ap["node_id"], "status": "PASS",
        })
        c.call("set_node_enabled", {"node": node, "enabled": False})

    # Near contact sheet: enable both near tiles, wide camera
    for r in records:
        if r["name"].startswith("near") and r.get("node_id"):
            c.call("set_node_enabled", {"node": r["node_id"], "enabled": True})
    c.call("viewport_action", {"action": "set_camera", "position": [300, -500, 400],
                               "direction": [0, 0.6, -0.8], "fov": 55})
    time.sleep(cfg["settle_seconds"])
    sheet = lab.capture(c, cfg, "street_34", 1920, 1080, rd / "contact_sheet_near.png",
                        {"note": "16 control buildings (Near), variants 0+1"})
    for r in records:
        if r.get("node_id"):
            c.call("set_node_enabled", {"node": r["node_id"], "enabled": False})

    near_recs = [r for r in records if r["name"].startswith("near") and r["status"] == "PASS"]
    all_buildings = sorted({b for r in near_recs for b in r.get("buildings", [])})
    near_total = sum(r["native_triangles"] for r in near_recs)
    ok = len(near_recs) == 2 and len(all_buildings) == 16
    summary = {
        "status": "PASS" if ok else "PARTIAL",
        "control_buildings": len(all_buildings), "building_ids": all_buildings,
        "near_native_total_triangles": near_total,
        "historical_near_total_reference": 17066,
        "contact_sheet": sheet["png_path"], "records": records,
    }
    (rd / "t17_summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    for r in records:
        for suf in (".fbx", ".fbx.meta"):
            p = data_dir / f"{r['name']}{suf}"
            if p.exists():
                p.unlink()
    # restore lab fixture
    for n in c.call("list_nodes", {"name_contains": "fixture_a"}).get("nodes", []):
        c.call("set_node_enabled", {"node": n["node_id"], "enabled": True})
    print(json.dumps({k: summary[k] for k in ("status", "control_buildings", "near_native_total_triangles")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
