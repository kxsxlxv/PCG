"""Build a manifest of stage34 artifacts: relative paths, sizes, SHA-256,
and linkage to the tested source tree (git HEAD + working-tree diff hash).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as config_mod


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args, cwd):
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd).stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--run-id", required=True)
    args = ap.parse_args()
    cfg = config_mod.load(args.config)
    repo = config_mod.REPO_ROOT
    rd = Path(cfg["artifacts_dir"]) / args.run_id
    entries = []
    for p in sorted(rd.rglob("*")):
        if p.is_file() and p.name != "manifest.json":
            entries.append({"path": str(p.relative_to(rd)), "bytes": p.stat().st_size,
                            "sha256": sha(p)})
    head = git("rev-parse", "HEAD", cwd=repo)
    diff = git("diff", "HEAD", cwd=repo)
    tree_hash = hashlib.sha256((head + diff).encode()).hexdigest()
    manifest = {
        "run_id": args.run_id,
        "git_head": head,
        "git_branch": git("rev-parse", "--abbrev-ref", "HEAD", cwd=repo),
        "tested_tree_hash": tree_hash,
        "working_tree_dirty": bool(diff),
        "file_count": len(entries),
        "files": entries,
    }
    (rd / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
    print(json.dumps({k: manifest[k] for k in ("run_id", "git_head", "tested_tree_hash", "file_count")}))


if __name__ == "__main__":
    main()
