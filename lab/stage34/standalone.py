"""Stage34 standalone Release lab driver (no editor / MCPBridge).

Cooks fixture A/B with the existing Blender cook, converts the canonical mesh
to a flat binary, drives the compiled RealCityPCG_x64.exe via command files,
and collects native Full HD PNGs + metrics. One process, A -> B -> A updates.

Usage: python lab/stage34/standalone.py --run-id sl1 [--launch] [--exe PATH]
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as config_mod
import lab

PLANS = Path(__file__).resolve().parent / "plans"


def camera_quat(position, direction):
    import numpy as np
    f = np.array(direction, float); f /= np.linalg.norm(f)
    up = np.array([0, 0, 1.0])
    r = np.cross(f, up); r /= np.linalg.norm(r)
    u = np.cross(r, f)
    # player local -Z = forward => local Z = -f; columns X=r, Y=u, Z=-f
    R = np.column_stack([r, u, -f])
    tr = R[0, 0] + R[1, 1] + R[2, 2]
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        w = 0.25 * s; x = (R[2, 1] - R[1, 2]) / s; y = (R[0, 2] - R[2, 0]) / s; z = (R[1, 0] - R[0, 1]) / s
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = math.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2
        w = (R[2, 1] - R[1, 2]) / s; x = 0.25 * s; y = (R[0, 1] + R[1, 0]) / s; z = (R[0, 2] + R[2, 0]) / s
    elif R[1, 1] > R[2, 2]:
        s = math.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2
        w = (R[0, 2] - R[2, 0]) / s; x = (R[0, 1] + R[1, 0]) / s; y = 0.25 * s; z = (R[1, 2] + R[2, 1]) / s
    else:
        s = math.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2
        w = (R[1, 0] - R[0, 1]) / s; x = (R[0, 2] + R[2, 0]) / s; y = (R[1, 2] + R[2, 1]) / s; z = 0.25 * s
    q = np.array([x, y, z, w]); q /= np.linalg.norm(q)
    return [float(v) for v in q]


def canonical_to_binary(canonical: dict, out: Path):
    verts = canonical["vertices"]
    norms = canonical["face_normals"]  # per polygon; need per-vertex -> use vertex normals
    vnorm = canonical.get("normals", [[0, 0, 1]] * len(verts))
    uv = canonical["corner_uv"]  # per loop
    mats = canonical["materials"]
    # loop order: polygons in order, 3 loops each (triangulated). Build per-surface.
    # corner_uv is per mesh loop; triangles_by_surface gives vertex-index triples.
    # We reconstruct per-surface vertices with averaged vertex normals and loop UVs.
    surfaces = canonical["triangles_by_surface"]
    # map global loop index: polygons ordered by material? Not guaranteed. Instead
    # build per-surface from triangles and assign UV from corner_uv by loop order
    # of polygons grouped in mesh order. Simpler: recompute planar UV per vertex.
    blobs = []
    for si, tris in sorted(surfaces.items(), key=lambda kv: int(kv[0])):
        # collect unique verts in this surface
        remap = {}
        local_pos = []
        local_idx = []
        for tri in tris:
            for vi in tri:
                if vi not in remap:
                    remap[vi] = len(local_pos)
                    local_pos.append(verts[vi])
                local_idx.append(remap[vi])
        vc = len(local_pos)
        pos = [c for p in local_pos for c in p]
        nrm = [c for vi in remap for c in vnorm[vi]]
        # planar metric UV per vertex (dominant axis of average normal)
        uvs = []
        for vi, p in zip(remap, local_pos):
            n = vnorm[vi]
            ax = max(range(3), key=lambda i: abs(n[i]))
            axes = [i for i in range(3) if i != ax]
            uvs.extend([p[axes[0]], p[axes[1]]])
        name = mats[int(si)].encode()
        blobs.append((name, vc, len(local_idx), pos, nrm, uvs, local_idx))
    with open(out, "wb") as fh:
        fh.write(b"PCGM")
        fh.write(struct.pack("<i", len(blobs)))
        for name, vc, ic, pos, nrm, uvs, idx in blobs:
            fh.write(struct.pack("<i", len(name))); fh.write(name)
            fh.write(struct.pack("<ii", vc, ic))
            fh.write(struct.pack(f"<{len(pos)}f", *pos))
            fh.write(struct.pack(f"<{len(nrm)}f", *nrm))
            fh.write(struct.pack(f"<{len(uvs)}f", *uvs))
            fh.write(struct.pack(f"<{len(idx)}i", *idx))
    return sum(b[2] for b in blobs) // 3


def wait_status(data_dir: Path, rev: int, timeout: float = 60.0):
    p = data_dir / "sl_status.txt"
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        if p.exists():
            parts = p.read_text().split()
            if parts and int(parts[0]) == rev:
                return {"rev": int(parts[0]), "triangles": int(parts[1]), "frame": int(parts[2])}
        time.sleep(0.1)
    raise TimeoutError(f"status rev {rev} not reached")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--run-id", default="sl1")
    ap.add_argument("--launch", action="store_true")
    ap.add_argument("--exe")
    args = ap.parse_args()
    cfg = config_mod.load(args.config)
    proj = Path(cfg["unigine_project"])
    data_dir = Path(cfg["data_dir"])
    rd = Path(cfg["artifacts_dir"]) / args.run_id
    rd.mkdir(parents=True, exist_ok=True)
    exe = args.exe or str(proj / "bin" / "RealCityPCG_x64.exe")

    proc = None
    if args.launch:
        cmd = [exe, "-video_app", "dx12", "-video_refresh", "0", "-video_debug", "0",
               "-main_window_size", "1920", "1080", "-main_window_resizable", "0",
               "-main_window_fullscreen", "0", "-render_vsync", "0", "-sound_app", "null",
               "-data_path", "../data/", "-microprofile_enabled", "0",
               "-console_command", 'config_autosave 0 && world_load "RealCityPCG"']
        proc = subprocess.Popen(cmd, cwd=str(proj / "bin"))
        time.sleep(6.0)  # engine init + world load

    preset = {"position": [26, -24, 9], "direction": [-0.62, 0.57, -0.25], "fov": 60}
    quat = camera_quat(preset["position"], preset["direction"])
    records = []
    rev = 0
    try:
        for variant in ("A", "B", "A"):
            plan = PLANS / ("fixture_a.json" if variant == "A" else "fixture_b.json")
            t0 = time.monotonic()
            ck = lab.cook(cfg, plan, "fixture_a", rd)
            cook_s = time.monotonic() - t0
            canon = json.loads(Path(ck["sidecars"][".canonical.json"]).read_text())
            tris = canonical_to_binary(canon, data_dir / "sl_mesh.bin")
            rev += 1
            png = rd / f"standalone_{variant}_{rev}.png"
            cmd = f"{rev} {png} " + " ".join(str(x) for x in preset["position"]) + " " + \
                  " ".join(f"{x:.6f}" for x in quat) + f" {preset['fov']}\n"
            (data_dir / "sl_cmd.txt").write_text(cmd)
            t1 = time.monotonic()
            st = wait_status(data_dir, rev)
            update_s = time.monotonic() - t1
            time.sleep(0.3)
            records.append({"variant": variant, "rev": rev, "cook_s": round(cook_s, 3),
                            "update_s": round(update_s, 3), "native_triangles": st["triangles"],
                            "export_triangles": tris, "mesh_sha256": ck["mesh_sha256"],
                            "png": str(png), "png_bytes": png.stat().st_size if png.exists() else 0})
            print(f"{variant} rev{rev}: cook {cook_s:.2f}s update {update_s:.2f}s "
                  f"native {st['triangles']} tris png {png.stat().st_size if png.exists() else 0}B")
    finally:
        summary = {"run_id": args.run_id, "exe": exe, "records": records,
                   "camera": preset, "camera_quat": quat}
        (rd / "standalone_summary.json").write_text(json.dumps(summary, indent=1))
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
    print("DONE", json.dumps([{k: r[k] for k in ('variant', 'native_triangles', 'cook_s', 'update_s')} for r in records]))


if __name__ == "__main__":
    main()
