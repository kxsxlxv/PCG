# PCG Handoff — Stage 34 (PCG Live Bridge native visual lab)

## State
- Branch: `research/stage34-live-bridge` (base `3f264b40d5d9c6efb8eee7788ed2c495f58bd2e5`).
- Lab left RUNNING: UNIGINE editor PID 19916, world `RealCityPCG.world` saved with
  lab scene (ground 300 m, sun, neighbor at local (25,0,0), sentinel, fixture_a).
  Render preset bound: `stage34/lab.render`. No Windows autostart service added.
- Stop: close the editor normally; or leave it for the next session.

## Reproduce from a fresh session
1. `uv pip install -r PCG/lab/requirements.txt` (workdir uv env, Python 3.13).
2. Copy `PCG/lab/stage34/config.example.json` → `stage34_config.json` (workdir),
   fill `blender_exe`, `unigine_project`, `artifacts_dir`. Or set `PCG_STAGE34_CONFIG`.
3. Editor must be running with MCPBridge at `http://127.0.0.1:8765/mcp`.
4. `uv run python PCG/lab/stage34/lab.py setup` (idempotent).
5. `uv run python PCG/lab/stage34/suite34.py --run-id <id> --stress 100`.
6. Unit: `cd PCG && PYTHONPATH="src;lab" uv run python -m unittest discover -s tests/unit`.

## Key paths (no secrets)
- Repo: `C:\Users\kisel\PycharmProjects\RealCityPCG\PCG`
- Workdir / config: `C:\Users\kisel\PycharmProjects\RealCityPCG`
- UNIGINE project: `C:\Users\kisel\OneDrive\Документы\UNIGINE Projects\RealCityPCG`
- SDK: `C:\Users\kisel\AppData\Local\unigine\browser\sdks\community_windows_2.22.0.2_bin`
- Artifacts: `C:\Users\kisel\PycharmProjects\RealCityPCG\artifacts\stage34`
- Blender: `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe`

## Gates
- T01–T20: PASS (see reports/stage34_live_bridge.md, suite-final/suite_summary.json).
- T17 (historical 16): reproduced in WSL `lab/stage34/repro_stage33_wsl.sh`,
  accepted natively (artifacts/stage34/t17/t17_summary.json). Efficient-grammar
  reproduction Near 16590 tris; native==export verified; not byte-identical to
  expired calibrated CI artifact (17066). Overall ACCEPTED.
- T19 known blocker: test_source_snapshot CRLF (core.autocrlf=true); LF hash matches
  pin; not a regression, not weakened.

## Known defects / limitations
- Close-up balcony "fin" sliver: UNIGINE grazing-angle rendering quirk; exported
  data verified clean (FBX + OBJ). Absent in full A/B views. Follow-up candidate.
- No native Zero-Geometry Facades / interiors / complex glass (Stage 36).
- glass_proxy is a flat diagnostic placeholder, not a realistic facade shader.
- Grammar migration NOT done (Stage 35); 16-building import != migration.

## Next single action
- Stage 35: migrate the architectural grammar to Blender (both Buildings Packs).

## Checkpoint
- artifacts/stage34/<run-id>/state.json + suite_summary.json capture run state.
- WSL chain log: PCG/artifacts/stage33_repro.log (git-ignored artifacts).
