"""Native UNIGINE lab scene: material library, ground, sun, fixed render
settings, camera presets. Everything via MCPBridge editor tools; idempotent.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from mcp_client import EditorClient, McpError

MATERIAL_KEYS = ("wall", "roof", "concrete", "balcony_slab", "guard", "glass_proxy")

# native PBR library: name -> (albedo rgba, roughness, metalness)
PBR_LIBRARY = {
    "wall": ((0.82, 0.78, 0.70, 1.0), 0.85, 0.0),
    "roof": ((0.45, 0.42, 0.40, 1.0), 0.90, 0.0),
    "concrete": ((0.62, 0.62, 0.60, 1.0), 0.95, 0.0),
    "balcony_slab": ((0.70, 0.68, 0.64, 1.0), 0.90, 0.0),
    "guard": ((0.35, 0.38, 0.42, 1.0), 0.40, 0.6),
    # diagnostic placeholder, NOT a realistic facade glass shader
    "glass_proxy": ((0.45, 0.62, 0.70, 1.0), 0.15, 0.0),
    "ground": ((0.55, 0.55, 0.54, 1.0), 0.95, 0.0),
    "clay": ((0.75, 0.73, 0.70, 1.0), 0.90, 0.0),
}

SEMANTIC_COLORS = {
    "semantic_wall": (0.95, 0.85, 0.20, 1.0),
    "semantic_roof": (0.90, 0.25, 0.20, 1.0),
    "semantic_concrete": (0.55, 0.55, 0.55, 1.0),
    "semantic_balcony_slab": (0.20, 0.85, 0.90, 1.0),
    "semantic_guard": (0.90, 0.30, 0.85, 1.0),
    "semantic_glass_proxy": (0.25, 0.45, 0.95, 1.0),
}

# fixed render settings for comparable captures (name -> value); discovered
# names are verified against describe_settings before applying
FIXED_SETTINGS = [
    ("render", "camera_mode", "0"),          # static exposure, no physical camera
    ("render", "exposure", "1.0"),
    ("render", "motion_blur", "false"),
    ("render", "shadows", "true"),
    ("render", "aa_preset", "1"),            # Sharp: spatial AA, no temporal history
    ("render", "sraa", "0"),
    ("render", "sraa_temporal", "0"),
    ("render", "camera_effects_temporal_filtering", "0"),
    ("render", "bloom", "false"),
    ("render", "chromatic_aberration", "false"),
    ("render", "vignette_mask", "0"),
]

CAMERA_PRESETS = {
    "facade_front": {"position": [6, -32, 8], "direction": [0, 1, -0.06], "fov": 50},
    "street_34": {"position": [26, -24, 9], "direction": [-0.62, 0.57, -0.25], "fov": 60},
    "top": {"position": [6, 6.001, 65], "direction": [0, 0.001, -1], "fov": 50},
    "side": {"position": [-32, 6, 8], "direction": [1, 0, -0.06], "fov": 50},
    "closeup_balcony": {"position": [3, -7, 8.2], "direction": [0, 1, -0.12], "fov": 40},
}


def settings_hash(c: EditorClient) -> tuple[str, dict]:
    values = {}
    for cat, name, _ in FIXED_SETTINGS:
        ok, r = c.try_call("describe_settings", {"action": "search", "search": name, "limit": 8})
        if not ok:
            continue
        for s in r.get("variables", []):
            if s.get("name") in (name, f"{cat}_{name}"):
                values[s["name"]] = s.get("value")
    payload = json.dumps(values, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:16], values


def apply_fixed_settings(c: EditorClient) -> dict:
    applied, missing = {}, []
    for cat, name, value in FIXED_SETTINGS:
        ok, r = c.try_call("set_setting", {"category": cat, "name": name, "value": value})
        if ok and r.get("success"):
            applied[name] = r.get("new_value", value)
        else:
            missing.append(name)
    return {"applied": applied, "missing": missing}


def ensure_material(c: EditorClient, name: str, save_dir: str,
                    albedo, roughness: float, metalness: float,
                    textures: dict | None = None, states: dict | None = None,
                    options: dict | None = None) -> dict:
    save_path = f"{save_dir}/materials/{name}.mat"
    ok, existing = c.try_call("describe_material", {"material_name": name})
    if not ok:
        c.call("create_material", {"material_name": "mesh_base", "save_path": save_path})
    values = {
        "parameters": {
            "albedo_color": " ".join(str(v) for v in albedo),
            "roughness": str(roughness),
            "metalness": str(metalness),
        },
    }
    if textures:
        values["textures"] = textures
    if states:
        values["states"] = states
    if options:
        values["options"] = options
    r = c.call("update_material", {"material_name": name, **values})
    if r.get("warnings"):
        raise McpError(f"material {name} warnings: {r['warnings']}")
    return {"name": name, "save_path": save_path}


def ensure_materials(c: EditorClient, data_subdir: str, textures_dir: str) -> list:
    made = []
    for name, (albedo, rough, metal) in PBR_LIBRARY.items():
        made.append(ensure_material(c, name, data_subdir, albedo, rough, metal))
    for name, color in SEMANTIC_COLORS.items():
        made.append(ensure_material(c, name, data_subdir, color, 1.0, 0.0))
    made.append(ensure_material(
        c, "uv_checker", data_subdir, (1, 1, 1, 1), 0.9, 0.0,
        textures={"albedo": f"{textures_dir}/checker_1m.png"}))
    made.append(ensure_material(
        c, "normal_probe_mat", data_subdir, (0.8, 0.8, 0.8, 1), 0.6, 0.0,
        textures={"normal": f"{textures_dir}/normal_probe.png"},
        states={"normal_map": 1}))
    made.append(ensure_material(
        c, "cutout_guard", data_subdir, (1, 1, 1, 1), 0.6, 0.3,
        textures={"albedo": f"{textures_dir}/cutout_rails.png"},
        options={"transparent": 1, "two_sided": 1, "cast_world_shadow": 1}))
    return made


def ensure_ground(c: EditorClient, data_subdir: str) -> dict:
    nodes = c.call("list_nodes", {"name_contains": "ground_plane"}).get("nodes", [])
    if nodes:
        ground = nodes[0]
        # template plane base is 1x1 m; scale to 300 m and center under the lab
        c.call("transform_node", {"node": ground["node_id"],
                                  "scale": [300, 300, 1], "position": [0, 0, -0.02]})
    else:
        ground = c.call("create_primitive", {
            "type": "plane", "name": "ground_plane", "size": [300, 300, 1],
            "position": [0, 0, -0.02], "parent": "static_content"})
    c.call("node_surface", {"node": "ground_plane", "action": "set", "index": 0,
                            "values": {"material": "ground"}})
    return {"ground": ground.get("node_name", "ground_plane")}


def ensure_sun(c: EditorClient) -> dict:
    nodes = c.call("list_nodes", {"name_contains": "sun"}).get("nodes", [])
    if not nodes:
        c.call("create_node", {"type": "light_world", "name": "sun", "parent": "lighting"})
    c.call("transform_node", {"node": "sun", "rotation": [-50, 0, 135]})
    return {"sun_rotation": [-50, 0, 135]}


def set_camera(c: EditorClient, preset: str) -> dict:
    p = CAMERA_PRESETS[preset]
    r = c.call("viewport_action", {"action": "set_camera", **p})
    return r


def camera_hash(preset: str) -> str:
    payload = json.dumps(CAMERA_PRESETS[preset], sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def setup(c: EditorClient, cfg: dict, texture_paths: dict) -> dict:
    data_subdir = cfg["data_subdir"]
    textures_dir = f"{data_subdir}/textures"
    report = {}
    report["settings"] = apply_fixed_settings(c)
    report["materials"] = ensure_materials(c, data_subdir, textures_dir)
    report.update(ensure_ground(c, data_subdir))
    report.update(ensure_sun(c))
    h, values = settings_hash(c)
    report["settings_hash"] = h
    report["settings_values"] = values
    return report
