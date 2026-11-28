# Stage 34 — PCG Live Bridge: native UNIGINE visual lab

Status: **ACCEPTED** (all T01–T20 PASS; laboratory accepted, not a final generator).
Branch: `research/stage34-live-bridge`. Base SHA: `3f264b40d5d9c6efb8eee7788ed2c495f58bd2e5`.

## 1. Verdict and what was built

A working, reproducible native visual laboratory: Blender computes parametric
building geometry (bmesh), UNIGINE 2.22 displays it with native PBR/diagnostic
materials, geometry updates appear **without closing or restarting UNIGINE**
(in-place mesh reimport, no world reload in the normal cycle), and PNGs are
captured programmatically for agent review. One automated scenario drives the
full cook → apply → capture cycle.

This accepts the **laboratory**, not a final building generator or photoreal city.

## 2. How to run

Local config (outside git): `stage34_config.json` in the workdir (copy
`lab/stage34/config.example.json`). Env override: `PCG_STAGE34_CONFIG`.

```bash
# one-time scene/material/texture setup (idempotent)
uv run python lab/stage34/lab.py setup
# full cycle: cook plan -> reimport -> capture
uv run python lab/stage34/lab.py cycle --plan lab/stage34/plans/fixture_a.json \
    --asset fixture_a --captures street_34:1920x1080:main
# A/B recook
uv run python lab/stage34/lab.py cycle --plan lab/stage34/plans/fixture_b.json --asset fixture_a ...
# integration suite T01-T20 (+100 stress updates)
uv run python lab/stage34/suite34.py --run-id suite-full --stress 100
# unit tests (Windows path separator)
PYTHONPATH="src;lab" uv run python -m unittest discover -s tests/unit
```

The editor stays running (PID 19916 during this run). Stop the lab: close the
editor normally or `lab.py` leaves it running; no background service was added.

## 3. Integration research and choice

Investigated (local `ai_docs`, SDK samples, MCPBridge tool catalog of 62 tools):

| Candidate | Finding | Decision |
|---|---|---|
| MCPBridge editor `asset_import` / `asset_import_settings` reimport + `viewport_action` screenshot | Native editor import; reimport reloads the `.mesh` runtime in place ("Reloading guid://… mesh"), node identity kept; programmatic PNG with resolution override | **CHOSEN** — least code, native, no restart |
| glTF/GLB import | UNIGINE 2.22 marks glTF "limited experimental support" | rejected for transport (FBX mature); GLB used only for historical control set |
| Direct C++ `ObjectMeshDynamic` / component | editor does not execute user C++; needs build step | rejected (more code, no benefit) |
| UnigineScript console mesh build | limited scope, custom code | rejected |
| World reload per iteration | allowed but unnecessary; reimport is cheaper and preserves camera/light | rejected as primary |

Chosen path: **Blender batch cook (bmesh → FBX, Z-up/+Y-forward) → file in project
`data/stage34/` → MCP `asset_import` (cold) / `asset_import_settings set` (warm
reimport) → node persists → MCP `viewport_action screenshot`**. No custom transport,
no C++ adapter, no world reload in the normal cycle. The editor also auto-imports
files placed in `data/`, but the explicit `set` is the deterministic, measurable trigger.

Material binding: `import_materials_mode=take_by_name_not_create`,
`base_material_mode=inherit_mesh_base`, `import_tangent_space=true`,
`merge_surfaces_by_materials=true`. FBX surface names = native material keys.

## 4. Test matrix T01–T20 (suite-final, 100 stress updates)

| ID | Status | Evidence |
|---|---|---|
| T01 | PASS | UNIGINE 2.22.0.0 Double ver-2.22-580e230, RTX 4060 active, D3D12, Blender 5.2.5 LTS |
| T02 | PASS | world RealCityPCG.world loaded, PID 19916 |
| T03 | PASS | fixture A 416 tris from plan; mesh_sha256 09b4c430…, plan_sha256 recorded |
| T04 | PASS | B 512 tris; footprint & height preserved; mesh changed |
| T05 | PASS | 6 surfaces bound by name; building_id preserved; no missing materials |
| T06 | PASS | asymmetric L-footprint (area>0), axis-aligned hard normals, metric UV |
| T07 | PASS | local round-trip 1e-9 m (<=1 mm), global 0 m (<=1 cm), 25 m distance exact |
| T08 | PASS | native rendered delta 512 == exported 512 (shadows-off method) |
| T09 | PASS | A/B/A, PID stable, camera/light equivalent |
| T10 | PASS | neighbor + sentinel stable, no duplicate nodes |
| T11 | PASS | repeated identical update: node count unchanged |
| T12 | PASS | NaN footprint rejected; valid model preserved |
| T13 | PASS | valid reimport after error, PID stable |
| T14 | PASS | 1920x1080 / 2560x1440 / 3840x2160 actual sizes; 4K 5.6 MB |
| T15 | PASS | clay/PBR/UV/normal/semantic/cutout all captured; keys bound |
| T16 | PASS | 3 separate Blender cooks → identical mesh_sha256 (byte-identical canonical) |
| T17 | PASS | 16 control buildings (8 rules × 2 variants) reproduced in WSL, imported natively; Near export 16590 / Lite 12830 tris; native near_v0 8360 == GLB export; contact sheet (see §8) |
| T18 | PASS | 100 updates, no restart, no duplicates, node_counts=[2], p50 2.50 s / p95 2.75 s; RAM 1274.5→1276.6 MB; static-mesh VRAM 262960→262960 (no leak) |
| T19 | PASS* | 97 unit tests (83 historical + 14 new); 1 pre-existing CRLF blocker classified; ABI checker built+run in WSL |
| T20 | PASS | agent reviewed native PNGs (see §7) |

\* T19: `test_source_snapshot.test_pinned_local_fixture` fails on Windows because
`core.autocrlf=true` converts `tests/fixtures/l5_synthetic.geojson` to CRLF; the
LF-normalized SHA-256 equals the pinned `f7e35426…` exactly. This is a checkout
artifact, not a stage34 regression; the test passes on LF (CI/Linux). Not weakened.

## 5. Performance (monotonic clock, single contour)

- Blender cold cook: ~2.5–2.7 s (process spawn + bmesh + FBX export).
- Warm reimport (apply): ~0.06–0.07 s (in-place mesh reload).
- Settling: 0.5 s fixed (temporal AA disabled: aa_preset=1 Sharp, sraa=0,
  camera_effects_temporal_filtering=0 → no history to settle).
- Capture: 1080p ~0.9 s, 2K ~1.5 s, 4K ~3.2 s.
- Full parameter-change-to-PNG: ~4 s. 100-update stress p50 2.50 s / p95 2.75 s (cook+apply).
- No separate transport stage exists (file + native reimport); not invented.

Speed is sufficient for interactive agent iteration on one building and the
control set; the dominant cost is Blender process startup, not transfer.

## 6. No-restart / equivalence / PNG linkage proofs

- PID 19916 identical at suite start and end (T09/T13/T18); no world reload in
  the normal cycle (reimport only). Render settings persisted as a bound preset
  `stage34/lab.render`; world saved once after setup.
- A/B captured with identical `street_34` camera preset (camera_hash recorded),
  identical settings_hash, same sun/ground. B differs only in parapet height and
  east-facade balconies (expected region).
- Each capture JSON records mesh_sha256 / fbx_sha256 / asset_guid / node_id /
  camera_hash / settings_hash / PNG sha256 / actual width,height / duration.
  Native triangle delta (T08) independently confirms the rendered mesh matches
  the exported revision.

## 7. Visual acceptance (agent-reviewed native PNGs)

Reviewed directly (image tool): A/B street_34 (parapet + east balconies differ,
environment identical), facade_front, top, closeup_balcony, UV checker (metric
0.125 m cells, corner markers), normal probe (embossed "L" readable, not mirrored
→ tangent/normal orientation correct), semantic (6 distinct categories correctly
bound), cutout (real holes between guard bars, top/bottom rails solid), clay, PBR
2K/4K. Paths under `artifacts/stage34/vslice/` and `suite-final/`.

Known visual defect (documented, not a data-loss integration bug): a thin
sliver/"fin" at the left edge of a balcony slab in extreme close-up. Verified the
exported mesh data is clean (all box corners axis-aligned; FBX and direct OBJ both
carry no such vertex), and it persists across import settings and two_sided=0 →
a UNIGINE grazing-angle/backface rendering quirk at close range, absent in full
views used for A/B acceptance. Root cause not fully isolated; logged for follow-up.

Differences vs legacy GLSL due to absent native shader features (NOT geometry
regressions): no zero-geometry windows, no virtual interiors, no complex glass
(glass_proxy is a flat placeholder), no donor atlas PBR. See shader_input_contract.md.

## 8. Historical 16-building control set (T17)

The 16 control buildings are deterministic synthetic fixtures
(`lab/zero_reference_grammar.py`, 8 rules × 2 variants), originally CI artifacts
(expired). All raw inputs are local. The compile chain requires EGL/Linux, so a
bounded faithful reproduction ran in WSL2 (`lab/stage34/repro_stage33_wsl.sh`,
software llvmpipe EGL, g++ ABI decoder; log `artifacts/stage33_repro.log`).

Result (`artifacts/stage34/t17/t17_summary.json`): 16 building IDs accepted
(`reference30:{long_slab,office_frame,pitched_residential,section_slab,service_hall,
tall_bay_tower,tower_stacks,walkup_sections}:{0,1}`). GLB→FBX via Blender, native
import. Export triangle counts (trimesh): Near 16590 (v0 8360 + v1 8230), Lite
12830 (6476 + 6354). Native rendered count for near_v0 = 8360, exactly equal to its
GLB export count → receiver faithful. Contact sheet
`artifacts/stage34/t17/contact_sheet_near.png` shows the control neighborhood
rendered natively.

Honest note: this is the deterministic **efficient-grammar** reproduction (Near
16590), not byte-identical to the expired **calibrated** Stage33 CI artifact
(reference Near 17066 / Lite 13366). The expired zip SHA pins cannot be re-verified.
Receiver compatibility is proven; byte-identity to expired artifacts is not claimed.
This is a one-off historical replay; the normal lab cycle remains Windows-native.
It does NOT prove grammar migration (Stage 35).

## 9. Artifacts / branch / next

- Local artifacts: `artifacts/stage34/<run-id>/` (environment, sidecars, PNG+JSON,
  suite_summary.json, cycle.json). Outside the public repo.
- Reports: `reports/PCG_HANDOFF.md`, `reports/stage34_live_bridge.md`,
  `reports/shader_input_contract.md`.
- Branch `research/stage34-live-bridge`, one final local commit (no push).
- Next: Stage 35 — full architectural grammar migration to Blender.
