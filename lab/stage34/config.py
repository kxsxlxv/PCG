"""Stage34 lab configuration. No absolute user paths in committed code.

Resolution order:
  1. --config CLI argument (handled by callers)
  2. PCG_STAGE34_CONFIG environment variable
  3. ./stage34_config.json (cwd)
  4. <repo_parent>/stage34_config.json
Copy config.example.json and fill local paths.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

DEFAULTS = {
    "mcp_url": "http://127.0.0.1:8765/mcp",
    "data_subdir": "stage34",
    "settle_seconds": 0.5,
    "capture_timeout_seconds": 30.0,
    "blender_timeout_seconds": 240.0,
}


def find_config(explicit: str | None = None) -> Path:
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    env = os.environ.get("PCG_STAGE34_CONFIG")
    if env:
        candidates.append(Path(env))
    candidates.append(Path.cwd() / "stage34_config.json")
    candidates.append(REPO_ROOT.parent / "stage34_config.json")
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError(
        "stage34 config not found; copy lab/stage34/config.example.json to "
        "stage34_config.json (workdir) or set PCG_STAGE34_CONFIG. Tried: "
        + ", ".join(str(c) for c in candidates)
    )


def load(explicit: str | None = None) -> dict:
    path = find_config(explicit)
    cfg = dict(DEFAULTS)
    cfg.update(json.loads(path.read_text(encoding="utf-8")))
    cfg["config_path"] = str(path)
    for key in ("blender_exe", "unigine_project", "artifacts_dir"):
        if key not in cfg:
            raise ValueError(f"config missing required key: {key}")
    cfg["blender_exe"] = str(Path(cfg["blender_exe"]))
    cfg["unigine_project"] = str(Path(cfg["unigine_project"]))
    cfg["artifacts_dir"] = str(Path(cfg["artifacts_dir"]))
    cfg["data_dir"] = str(Path(cfg["unigine_project"]) / "data" / cfg["data_subdir"])
    return cfg
