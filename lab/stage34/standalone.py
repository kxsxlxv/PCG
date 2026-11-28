"""Stage34 standalone Release lab driver (no editor / MCPBridge).

Cooks fixture A/B with the existing Blender cook (per-corner binary preserving
UVs + corner normals), drives the compiled RealCityPCG_x64.exe via command
files, auto-framing handled natively in the app. Collects Full HD PNGs +
metrics, rejects empty/monochrome images, and LEAVES THE APP OPEN for inspection.

Usage: python lab/stage34/standalone.py --run-id sl1 [--launch] [--exe PATH]
"""
from __future__ import annotations

import argparse
import json
import struct
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as config_mod

PLANS = Path(__file__).resolve().parent / "plans"
COOK = Path(__file__).resolve().parent / "blender_cook.py"
PRESET_NAMES = {0: "34", 1: "front", 2: "side", 3: "top"}


def cook_bin(cfg, plan: Path, rd: Path, data_dir: Path):
    out_fbx = rd / "fixture.fbx"
    bin_path = data_dir / "sl_mesh.bin"
    cmd = [cfg["blender_exe"], "-b", "--factory-startup", "-P", str(COOK), "--",
           "--plan", str(plan), "--out", str(out_fbx), "--bin", str(bin_path)]
    t0 = time.monotonic()
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=cfg["blender_timeout_seconds"])
    elapsed = time.monotonic() - t0
    line = next((l for l in proc.stdout.splitlines() if l.startswith("COOK_OK")), None)
    if proc.returncode != 0 or not line:
        raise RuntimeError(f"cook failed: {proc.stdout[-800:]} {proc.stderr[-800:]}")
    info = json.loads(line[len("COOK_OK "):])
    return elapsed, info["mesh_sha256"], info["triangles"]


def wait_status(data_dir: Path, rev: int, timeout: float = 90.0):
    p = data_dir / "sl_status.txt"
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        if p.exists():
            parts = p.read_text().split()
            if parts and int(parts[0]) == rev:
                return {"rev": int(parts[0]), "triangles": int(parts[1]), "frame": int(parts[2])}
        time.sleep(0.1)
    raise TimeoutError(f"status rev {rev} not reached")


def validate_png(png: Path):
    from PIL import Image
    import numpy as np
    if not png.exists():
        return False, "missing"
    im = Image.open(png).convert("RGB")
    w, h = im.size
    if w < 1280 or h < 720:
        return False, f"too small {w}x{h}"
    a = np.asarray(im, dtype=np.float32)
    std = float(a.std())
    if std < 8.0:
        return False, f"monochrome std={std:.2f}"
    return True, f"{w}x{h} std={std:.1f}"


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

    # remove stale command/status so a fresh run cannot read old state
    for n in ("sl_cmd.txt", "sl_status.txt"):
        p = data_dir / n
        if p.exists():
            p.unlink()

    proc = None
    if args.launch:
        cmd = [exe, "-video_app", "dx12", "-video_refresh", "0", "-video_debug", "0",
               "-main_window_size", "1920", "1080", "-main_window_resizable", "0",
               "-main_window_fullscreen", "0", "-render_vsync", "0", "-sound_app", "null",
               "-data_path", "../data/", "-microprofile_enabled", "0",
               "-console_command", 'config_autosave 0 && world_load "RealCityPCG"']
        flags = 0
        if sys.platform == "win32":
            flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        proc = subprocess.Popen(cmd, cwd=str(proj / "bin"), creationflags=flags)
        time.sleep(6.0)

    records = []
    rev = 0

    def capture(variant, preset, plan):
        nonlocal rev
        cook_s, mesh_sha, exp_tris = cook_bin(cfg, plan, rd, data_dir)
        rev += 1
        png = rd / f"standalone_{variant}_{PRESET_NAMES[preset]}_{rev}.png"
        (data_dir / "sl_cmd.txt").write_text(f"{rev} {png} {preset} 1.2\n")
        t1 = time.monotonic()
        st = wait_status(data_dir, rev)
        update_s = time.monotonic() - t1
        time.sleep(0.3)
        ok, why = validate_png(png)
        rec = {"variant": variant, "preset": PRESET_NAMES[preset], "rev": rev,
               "cook_s": round(cook_s, 3), "update_s": round(update_s, 3),
               "native_triangles": st["triangles"], "export_triangles": exp_tris,
               "mesh_sha256": mesh_sha, "png": str(png),
               "png_bytes": png.stat().st_size if png.exists() else 0,
               "valid": ok, "check": why}
        records.append(rec)
        print(f"{variant}/{PRESET_NAMES[preset]} rev{rev}: cook {cook_s:.2f}s update {update_s:.2f}s "
              f"native {st['triangles']} tris valid={ok} ({why})")
        return ok

    try:
        all_ok = True
        all_ok &= capture("A", 0, PLANS / "fixture_a.json")
        all_ok &= capture("B", 0, PLANS / "fixture_b.json")
        all_ok &= capture("A", 0, PLANS / "fixture_a.json")
        # diagnostic angles on the final A geometry
        for p in (1, 2, 3):
            all_ok &= capture("A", p, PLANS / "fixture_a.json")
    finally:
        summary = {"run_id": args.run_id, "exe": exe, "records": records,
                   "all_valid": bool(all_ok), "app_left_open": proc is not None}
        (rd / "standalone_summary.json").write_text(json.dumps(summary, indent=1))
        # NOTE: the app is intentionally LEFT OPEN for visual inspection.
    print("DONE all_valid=", all_ok, "app_left_open=", proc is not None)


if __name__ == "__main__":
    main()
