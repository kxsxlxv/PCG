# Stage 35 — used dependencies (manifest)

Actually used by the Blender geometry compiler:

| Dependency | Version | Source | Use |
|---|---|---|---|
| Blender | 5.2.5 LTS | `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe` | sole geometry backend (BMesh) |
| PCG core (frozen) | repo `src/pcg` | `reference_grammar`, `architecture`, `massing`, `footprint`, `geometry` | architectural planning (reused, unchanged) |
| py_straight_skeleton | 0.1.0 | uv env (`compute_skeleton(exterior, holes)`) | hip roofs over concave/courtyard footprints |
| Building Detailer | 0.9.51 (GPL-3.0, Oliver Foerster) | `ThirdParty/building-detailer/geometry.py` | dormer/chimney/roof_vent components via `detailer_bridge.py` |
| shapely / numpy | per `lab/requirements.txt` | uv env | PCG core planning |
| UNIGINE Standalone Lab | stage34 `RealCityPCG_x64.exe` | existing project | native visualization (no editor) |

Studied but NOT integrated (documented reason):
- bpypolyskel (`ThirdParty/bpypolyskel`): alternative `polygonize()`; py_straight_skeleton
  chosen as primary (simpler API, installed in uv env). Not needed additionally.
- Blosm roof forms (`ThirdParty/blosm`): hip/gable already covered by analytical massing +
  straight skeleton; full GIS importer not wired (out of scope). Mansard/skillion/pyramidal
  deferred — not required by the 16 control fixtures.
- Building Tools / Procedural Building Grammar: PCG core provides equivalent planning; no gap.
- Open City / BlenderGIS / Auto-Bake / Mat-Baker: explicitly out of scope.

Notes:
- `--factory-startup` headless Blender does not auto-load addons; Building Detailer is loaded
  directly as a synthetic package (no GUI/operators) by `detailer_bridge.py`.
- Building Detailer `roof_vent` MUSHROOM style costs ~530 tris; RIDGE style (~32) used to stay
  within budget.
- Frozen research GLSL backend unchanged; legacy GLB not used as compiler output.
