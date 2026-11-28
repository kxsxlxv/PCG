"""Stage34 PCG Live Bridge lab orchestrator.

Chosen integration (see reports/stage34_live_bridge.md): Blender batch cook
(bmesh -> FBX) written into the UNIGINE project data dir, native editor
import/reimport via MCPBridge (in-place mesh runtime reload, node identity
kept, no world reload, no app restart), programmatic viewport PNG capture.

CLI:
  lab.py setup
  lab.py cook   --plan <json> --asset <name>
  lab.py apply  --asset <name> [--node <name>]
  lab.py capture --preset <name> --res WxH --tag <tag> [--run-dir <dir>]
  lab.py cycle  --plan <json> --asset <name> --captures preset:WxH:tag,...
  lab.py status
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config as config_mod
import scene
from mcp_client import EditorClient, McpError

IMPORT_PARAMS = {
    "import_materials_mode": "take_by_name_not_create",
    "base_material_mode": "inherit_mesh_base",
    "import_tangent_space": True,
    "import_animations": False,
    "import_cameras": False,
    "import_lights": False,
    "merge_surfaces_by_materials": True,
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cook(cfg: dict, plan_path: Path, asset_name: str, run_dir: Path | None = None) -> dict:
    """Run Blender batch cook; FBX lands in the project data dir."""
    data_dir = Path(cfg["data_dir"])
    data_dir.mkdir(parents=True, exist_ok=True)
    out_fbx = data_dir / f"{asset_name}.fbx"
    script = Path(__file__).resolve().parent / "blender_cook.py"
    cmd = [cfg["blender_exe"], "-b", "--factory-startup", "-P", str(script),
           "--", "--plan", str(plan_path), "--out", str(out_fbx)]
    t0 = time.monotonic()
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          timeout=cfg["blender_timeout_seconds"])
    elapsed = time.monotonic() - t0
    ok_line = next((l for l in proc.stdout.splitlines() if l.startswith("COOK_OK")), None)
    if proc.returncode != 0 or not ok_line:
        raise RuntimeError(f"Blender cook failed rc={proc.returncode}\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}")
    info = json.loads(ok_line[len("COOK_OK "):])
    # move sidecars out of the project data dir into artifacts
    sidecars = {}
    for suffix in (".canonical.json", ".meta.json"):
        src = Path(str(out_fbx) + suffix)
        if src.exists():
            dst_dir = run_dir or Path(cfg["artifacts_dir"]) / "sidecars"
            dst_dir.mkdir(parents=True, exist_ok=True)
            dst = dst_dir / f"{asset_name}{suffix}"
            shutil.move(str(src), str(dst))
            sidecars[suffix] = str(dst)
    meta = json.loads(Path(sidecars[".meta.json"]).read_text(encoding="utf-8")) if ".meta.json" in sidecars else {}
    return {
        "asset_name": asset_name,
        "fbx_path": str(out_fbx),
        "fbx_sha256": sha256_file(out_fbx),
        "cook_seconds": elapsed,
        "triangles": info["triangles"],
        "mesh_sha256": info["mesh_sha256"],
        "sidecars": sidecars,
        "meta": meta,
        "blender_stdout_tail": proc.stdout[-400:],
    }


def wait_idle(c: EditorClient, timeout: float = 60.0) -> None:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        st = c.call("get_status", {})
        if not st.get("assets_processing") and st.get("queued_calls", 0) == 0:
            return
        time.sleep(0.05)
    raise TimeoutError("editor assets still processing")


def apply(c: EditorClient, cfg: dict, asset_name: str, node_name: str | None = None) -> dict:
    """Import (cold) or force reimport (warm) the FBX; keep node identity."""
    asset_path = f"{cfg['data_subdir']}/{asset_name}.fbx"
    node_name = node_name or f"pcg_{asset_name}"
    t0 = time.monotonic()
    ok, r = c.try_call("asset_import", {"asset_path": asset_path})
    mode = "import"
    if not ok:
        mode = "reimport"
        r = c.call("asset_import_settings", {"action": "set", "path": asset_path,
                                             "params": IMPORT_PARAMS})
        if not r.get("reimported"):
            raise RuntimeError(f"reimport not confirmed: {r}")
    else:
        # first import: apply lab import params and reimport once
        r2 = c.call("asset_import_settings", {"action": "set", "path": asset_path,
                                              "params": IMPORT_PARAMS})
        r["engine_log"] = r.get("engine_log", []) + r2.get("engine_log", [])
    wait_idle(c)
    elapsed = time.monotonic() - t0

    def norm(n: dict) -> dict:
        return {"node_id": n.get("node_id"), "name": n.get("name", n.get("node_name")),
                "type": n.get("type", n.get("node_type"))}

    nodes = [norm(n) for n in c.call("list_nodes", {"name_contains": node_name}).get("nodes", [])]
    created = False
    if not nodes:
        cr = c.call("create_node", {"asset": asset_path, "name": node_name,
                                    "parent": "static_content", "position": [0, 0, 0]})
        created = True
        nodes = [norm(cr)] + [norm(ch) for ch in cr.get("children", [])]
    obj = next((n for n in nodes if n["type"] == "ObjectMeshStatic"), None)
    if obj is None:
        # wrapper dummy found; the ObjectMeshStatic child carries the surfaces
        dummy = next((n for n in nodes if n["type"] == "NodeDummy"), None)
        if dummy:
            kids = c.call("describe_node", {"node": dummy["node_id"]}).get("children", [])
            obj = next((norm(n) for n in kids if norm(n)["type"] == "ObjectMeshStatic"), None)
    if obj is None:
        raise RuntimeError(f"no ObjectMeshStatic node after apply: {nodes}")
    return {
        "mode": mode,
        "apply_seconds": elapsed,
        "asset_path": asset_path,
        "asset_guid": r.get("asset_guid"),
        "runtimes": r.get("runtimes", []),
        "node_id": obj["node_id"],
        "node_name": obj["name"],
        "node_created": created,
        "engine_log": [l.get("text", "") for l in r.get("engine_log", [])],
    }


def verify_surfaces(c: EditorClient, node_name: str, meta: dict) -> dict:
    s = c.call("node_surface", {"node": node_name, "action": "list"})
    got = {x["name"]: x["material"] for x in s.get("surfaces", [])}
    expected = {x["material"] for x in meta.get("surfaces", [])}
    missing = expected - set(got)
    return {"surfaces": got, "expected_materials": sorted(expected),
            "missing": sorted(missing), "pass": not missing}


def triangle_count(c: EditorClient, node_name: str) -> dict:
    """Native rendered-triangle delta with shadows off (main pass only).

    content_inspect reports CPU-side residency which streams out; the live
    profiler delta with the node disabled is the actual rendered count.
    """
    def live():
        time.sleep(0.25)
        return c.call("profiler", {"action": "render_stats"})["live"]["triangles"]

    c.call("viewport_action", {"action": "focus_node", "node": node_name})
    # wait for geometry streaming to settle so the full mesh is resident
    deadline = time.monotonic() + 8.0
    while time.monotonic() < deadline:
        st = c.call("get_status", {})
        if st.get("cpu_loading_resources", 0) == 0 and st.get("gpu_loading_resources", 0) == 0:
            break
        time.sleep(0.1)
    time.sleep(0.4)
    shadows = c.call("describe_settings", {"action": "search", "search": "shadows", "limit": 5})
    sv = next((v["value"] for v in shadows.get("variables", []) if v["name"] == "render_shadows"), 1)
    c.call("set_setting", {"category": "render", "name": "shadows", "value": "0"})
    try:
        on = live()
        c.call("set_node_enabled", {"node": node_name, "enabled": False})
        off = live()
        c.call("set_node_enabled", {"node": node_name, "enabled": True})
        live()
    finally:
        c.call("set_setting", {"category": "render", "name": "shadows", "value": str(sv)})
    return {"triangles": on - off, "method": "render_stats delta, shadows off, focus+stream-settle",
            "with_shadows_triangles": None}


def capture(c: EditorClient, cfg: dict, preset: str, width: int, height: int,
            out_png: Path, extra: dict | None = None) -> dict:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    scene.set_camera(c, preset)
    time.sleep(cfg["settle_seconds"])
    t0 = time.monotonic()
    c.call("viewport_action", {"action": "screenshot", "width": width, "height": height,
                               "save_path": str(out_png), "inline": False})
    fetched = None
    deadline = time.monotonic() + cfg["capture_timeout_seconds"]
    while time.monotonic() < deadline:
        ok, f = c.try_call("viewport_action", {"action": "screenshot", "fetch": True, "inline": False})
        if ok and f.get("saved_path"):
            fetched = f
            break
        time.sleep(0.05)
    if fetched is None:
        raise TimeoutError(f"capture timeout for {out_png}")
    elapsed = time.monotonic() - t0
    actual = Path(fetched["saved_path"])
    sh, svalues = scene.settings_hash(c)
    rec = {
        "png_path": str(actual),
        "png_sha256": sha256_file(actual),
        "png_bytes": actual.stat().st_size,
        "width": fetched.get("width"),
        "height": fetched.get("height"),
        "preset": preset,
        "camera_hash": scene.camera_hash(preset),
        "camera": scene.CAMERA_PRESETS[preset],
        "settings_hash": sh,
        "capture_seconds": elapsed,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    if extra:
        rec.update(extra)
    meta_path = actual.with_suffix(".json")
    meta_path.write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8")
    return rec


def find_object_node(c: EditorClient) -> str:
    nodes = c.call("list_nodes", {"type": "ObjectMeshStatic"}).get("nodes", [])
    if not nodes:
        raise RuntimeError("no ObjectMeshStatic node in the world; run apply first")
    return nodes[0]["name"]


def bind_mode(c: EditorClient, node_name: str, mode: str) -> dict:
    """Bind diagnostic material modes across surfaces (native materials only)."""
    s = c.call("node_surface", {"node": node_name, "action": "list"})
    changed = []
    for surf in s.get("surfaces", []):
        key = surf["name"]
        if mode == "pbr":
            mat = key
        elif mode == "clay":
            mat = "clay"
        elif mode == "semantic":
            mat = f"semantic_{key}"
        elif mode == "uv":
            mat = "uv_checker"
        elif mode == "normal":
            mat = "normal_probe_mat"
        elif mode == "cutout" and key == "guard":
            mat = "cutout_guard"
        else:
            mat = key if mode != "cutout" else "guard"
        c.call("node_surface", {"node": node_name, "action": "set", "index": surf["index"],
                                "values": {"material": mat}})
        changed.append({"surface": key, "material": mat})
    return {"mode": mode, "bindings": changed}


def run_dir(cfg: dict, run_id: str) -> Path:
    d = Path(cfg["artifacts_dir"]) / run_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup")
    sub.add_parser("status")
    p = sub.add_parser("cook")
    p.add_argument("--plan", required=True)
    p.add_argument("--asset", required=True)
    p.add_argument("--run-dir")
    p = sub.add_parser("apply")
    p.add_argument("--asset", required=True)
    p.add_argument("--node")
    p = sub.add_parser("capture")
    p.add_argument("--preset", required=True)
    p.add_argument("--res", default="1920x1080")
    p.add_argument("--tag", required=True)
    p.add_argument("--run-dir")
    p.add_argument("--mode", default="pbr")
    p.add_argument("--node")
    p = sub.add_parser("cycle")
    p.add_argument("--plan", required=True)
    p.add_argument("--asset", required=True)
    p.add_argument("--captures", default="street_34:1920x1080:main")
    p.add_argument("--run-dir")
    p.add_argument("--mode", default="pbr")
    args = ap.parse_args()

    cfg = config_mod.load(args.config)
    c = EditorClient(cfg["mcp_url"])

    if args.cmd == "setup":
        import textures
        tpaths = textures.write_all(Path(cfg["data_dir"]) / "textures")
        for name in tpaths:
            vp = f"{cfg['data_subdir']}/textures/{name}"
            ok, r = c.try_call("asset_import", {"asset_path": vp})
            if not ok and "already" not in str(r).lower():
                raise RuntimeError(f"texture import {name}: {r}")
        rep = scene.setup(c, cfg, tpaths)
        print(json.dumps(rep, indent=1, ensure_ascii=False))
        return 0

    if args.cmd == "status":
        st = c.call("get_status", {})
        wi = c.call("world_action", {"action": "info"})
        si = c.call("system_info", {})
        print(json.dumps({"status": st, "world": {k: wi.get(k) for k in ("world_path", "physics_running", "nodes_in_hierarchy")},
                          "pid": si["system"]["process_id"], "engine": si["system"]["engine"]}, indent=1))
        return 0

    if args.cmd == "cook":
        rd = Path(args.run_dir) if args.run_dir else None
        print(json.dumps(cook(cfg, Path(args.plan), args.asset, rd), indent=1, ensure_ascii=False))
        return 0

    if args.cmd == "apply":
        print(json.dumps(apply(c, cfg, args.asset, args.node), indent=1, ensure_ascii=False))
        return 0

    if args.cmd == "capture":
        w, h = (int(x) for x in args.res.split("x"))
        rd = Path(args.run_dir) if args.run_dir else run_dir(cfg, "captures")
        node = args.node or find_object_node(c)
        bind_mode(c, node, args.mode)
        time.sleep(cfg["settle_seconds"])
        rec = capture(c, cfg, args.preset, w, h, rd / f"{args.tag}_{args.mode}_{args.preset}_{w}x{h}.png",
                      {"mode": args.mode, "node": node})
        print(json.dumps(rec, indent=1, ensure_ascii=False))
        return 0

    if args.cmd == "cycle":
        rd = Path(args.run_dir) if args.run_dir else run_dir(cfg, time.strftime("cycle-%Y%m%d-%H%M%S"))
        t_all = time.monotonic()
        ck = cook(cfg, Path(args.plan), args.asset, rd)
        ap = apply(c, cfg, args.asset)
        meta = ck["meta"]
        vs = verify_surfaces(c, ap["node_name"], meta)
        bind_mode(c, ap["node_name"], args.mode)
        time.sleep(cfg["settle_seconds"])
        caps = []
        for spec in args.captures.split(","):
            preset, res, tag = spec.split(":")
            w, h = (int(x) for x in res.split("x"))
            rec = capture(c, cfg, preset, w, h, rd / f"{tag}_{args.mode}_{preset}_{w}x{h}.png",
                          {"mode": args.mode, "mesh_sha256": ck["mesh_sha256"],
                           "fbx_sha256": ck["fbx_sha256"], "asset_guid": ap.get("asset_guid"),
                           "node_id": ap["node_id"], "plan": str(args.plan)})
            caps.append(rec)
        tc = triangle_count(c, ap["node_name"])
        summary = {"run_dir": str(rd), "cook": ck, "apply": ap, "verify": vs,
                   "triangles_native": tc, "captures": caps,
                   "total_seconds": time.monotonic() - t_all}
        (rd / "cycle.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({k: summary[k] for k in ("run_dir", "total_seconds")}, indent=1))
        print("COOK", ck["triangles"], "tris", round(ck["cook_seconds"], 2), "s; APPLY", ap["mode"],
              round(ap["apply_seconds"], 2), "s; NATIVE", tc.get("triangles"), "tris; captures", len(caps))
        return 0 if vs["pass"] else 2

    return 1


if __name__ == "__main__":
    sys.exit(main())
