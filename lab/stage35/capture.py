"""Stage35 visualization via the Stage34 standalone UNIGINE lab (no editor).

Copies each compiled Near PCGM binary into the lab, drives the running Release
app via sl_cmd.txt, auto-framing per building, validates PNGs, and builds a
contact sheet. Captures perspective views for the 16 control buildings plus
technical top/front views of the complex roofs.

Usage: python capture.py --run-id s35 [--launch]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "stage34"))
import config as config_mod


def validate(png):
    from PIL import Image
    import numpy as np
    if not png.exists():
        return False, "missing"
    im = Image.open(png).convert("RGB")
    a = np.asarray(im, dtype=np.float32)
    if a.std() < 8.0:
        return False, f"monochrome {a.std():.1f}"
    return True, f"{im.size[0]}x{im.size[1]} std={a.std():.1f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--run-id", default="s35")
    ap.add_argument("--launch", action="store_true")
    args = ap.parse_args()
    cfg = config_mod.load(args.config)
    proj = Path(cfg["unigine_project"])
    dd = Path(cfg["data_dir"])
    rd = Path(cfg["artifacts_dir"]) / args.run_id
    shots = rd / "shots"
    shots.mkdir(parents=True, exist_ok=True)
    results = json.loads((rd / "results.json").read_text(encoding="utf-8"))

    proc = None
    if args.launch:
        for n in ("sl_cmd.txt", "sl_status.txt"):
            (dd / n).unlink(missing_ok=True)
        exe = str(proj / "bin" / "RealCityPCG_x64.exe")
        cmd = [exe, "-video_app", "dx12", "-video_refresh", "0", "-main_window_size", "1920", "1080",
               "-render_vsync", "0", "-sound_app", "null", "-data_path", "../data/",
               "-console_command", "config_autosave 0 && world_load RealCityPCG"]
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
        proc = subprocess.Popen(cmd, cwd=str(proj / "bin"), creationflags=flags)
        time.sleep(7.0)

    def capture(bin_path, png, preset, rev):
        shutil.copy(bin_path, dd / "sl_mesh.bin")
        (dd / "sl_status.txt").unlink(missing_ok=True)
        (dd / "sl_cmd.txt").write_text(f"{rev} {png} {preset} 1.25\n")
        t0 = time.monotonic()
        while time.monotonic() - t0 < 60:
            p = dd / "sl_status.txt"
            if p.exists() and p.read_text().split()[0] == str(rev):
                break
            time.sleep(0.15)
        time.sleep(0.4)
        ok, why = validate(png)
        return ok, why

    records = []
    rev = 0
    control = [r for r in results if r["spec"]["building_id"].startswith("reference30")]
    complex_ = [r for r in results if r["spec"]["building_id"].startswith("complex")]

    for r in control:
        near = r["tiers"]["Near"]
        bid = r["spec"]["building_id"].replace(":", "_")
        png = shots / f"{bid}.png"
        rev += 1
        ok, why = capture(near["bin"], png, 0, rev)
        records.append({"building_id": r["spec"]["building_id"], "png": str(png), "valid": ok, "check": why})
        print(f"{r['spec']['building_id']}: {ok} {why}")

    # technical views of complex roofs (top + front)
    for r in complex_:
        near = r["tiers"]["Near"]
        bid = r["spec"]["building_id"].replace(":", "_")
        for preset, tag in ((3, "top"), (1, "front")):
            png = shots / f"{bid}_{tag}.png"
            rev += 1
            ok, why = capture(near["bin"], png, preset, rev)
            records.append({"building_id": r["spec"]["building_id"], "view": tag, "png": str(png), "valid": ok, "check": why})
            print(f"{bid}/{tag}: {ok} {why}")

    # contact sheet of the 16 control perspective PNGs
    from PIL import Image
    cols, rows = 4, 4
    tw, th = 480, 270
    sheet = Image.new("RGB", (cols * tw, rows * th), (30, 30, 30))
    for i, r in enumerate(control):
        png = shots / f"{r['spec']['building_id'].replace(':', '_')}.png"
        if png.exists():
            im = Image.open(png).convert("RGB").resize((tw, th))
            sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    sheet_path = rd / "contact_sheet.png"
    sheet.save(sheet_path)
    (rd / "capture_records.json").write_text(json.dumps(records, indent=1, ensure_ascii=False))
    nvalid = sum(1 for r in records if r["valid"])
    print(f"CAPTURE_DONE {nvalid}/{len(records)} valid; sheet {sheet_path}; app_left_open={proc is not None}")


if __name__ == "__main__":
    main()
