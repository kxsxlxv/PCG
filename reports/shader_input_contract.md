# Shader Input Contract — Stage 34 inventory (data preservation, NOT a GLSL port)

Scope: inventory of the legacy `lab/material_lab/photoreal27.glsl` facade inputs and
the PCGF/GLB semantic contract, mapped to the data that survives the chosen
Stage 34 integration (Blender bmesh → FBX → UNIGINE native reimport + JSON sidecar).
This is **not** a port of GLSL to UUSL and does not run the legacy renderer.

## 1. Chosen integration and what it carries

Transport: Blender batch cook writes an FBX (Z-up / +Y-forward, 1:1 with UNIGINE)
into the project `data/stage34/`; the editor reimports the mesh runtime in place
via MCPBridge `asset_import_settings`. Per-building semantics travel in a sidecar
`<asset>.meta.json` + canonical mesh `<asset>.canonical.json` (kept in artifacts,
outside the project). Native material binding is by surface name
(`import_materials_mode = take_by_name_not_create`).

Carried natively in the FBX/.mesh:
- triangle indices / positions (float32 local), hard face normals, UV0 (metric, 1 UV = 1 m),
  tangent space (`import_tangent_space = true`), per-surface material keys
  (`wall, roof, concrete, balcony_slab, guard, glass_proxy`), object local transform.

Carried in the sidecar (available to future native shaders, not consumed by PBR yet):
- `building_id`, `variant`, `seed`, `plan_sha256`, `mesh_sha256`, `generator`,
- `footprint` (original CCW polygon, metres), `floors`, `height_m`, `lod`,
- `balconies[]` (edge, floor, t, width, depth, center_local),
- `window_zones[]` (facade_id, edge, floor, center_local, width, height,
  outward_normal, role="window"),
- `geo` (horizontal_crs EPSG:32637, vertical_datum WGS84_Ellipsoid,
  anchor_easting/northing/height double, axis_order east_north_up, lonlat_order lon,lat),
- `surfaces[]` (material, triangles), `budget`=1800.

## 2. Legacy GLSL resource arrays → Stage 34 availability

`photoreal27.glsl` reads two resource tables (bound from `gpu_metadata.npz` /
`facade_params.bin` / `facade_cells.bin` in Stage 32/33):

| GLSL input | Meaning | Stage 34 equivalent | Status |
|---|---|---|---|
| `M(id,k)` metadata vec4 | per-facade seeds, quality, layout, typology | `building_id`, `seed`, `plan_sha256` in sidecar; per-facade seeds NOT regenerated | partial (identity preserved, per-facade stochastic seeds out of scope) |
| `O(slot,0..2)` opening rects | window/door rectangles (xy..zw), room rect, sill | `window_zones[]` center_local/width/height/outward_normal/role | preserved as semantic rectangles (no per-window geometry) |
| `role` (1 window,2 door,3 entrance,4/6 entry) | opening role | `window_zones[].role`, entrance via `entrance` plan + glass_proxy surface | preserved (roles reduced to window/entrance in fixture) |
| `facade id`, `bays`, `floors`, `floorId` | facade addressing | `window_zones[].facade_id` = `<building_id>:F<edge>`, `edge`, `floor` | preserved |
| `roomRect`, `roomSill`, interior | virtual interior parallax | NOT carried | intentionally absent (Zero-Geometry Facades = Stage 36) |
| donor albedo/normal/ORM textures | shared atlas PBR | native lab uses synthetic checker/normal/cutout + flat PBR keys | donor atlas not ported (Stage 37) |
| `q33Enabled`, calibrated donor overlay | Stage 33 measured overlay | not applicable to Stage 34 fixtures | out of scope |

## 3. PCGF binary contract (reference, unchanged)

`lab/compile_zero_tiles.py`: magic `PCGF`, header `<4sIII`, record `<12I16f` (112 B).
- U_FIELDS: index, material_layer, role_flags, cell_offset, floor_count, bay_count,
  surface_seed_lo/hi, building_seed_lo/hi, reserved0/1.
- F_FIELDS: length, height, floor_h, first_center, spacing, window_width,
  window_height, sill, door_height, balcony_threshold, door_u/z/w/h, repeat_m, wear.
- ROLE: wall=0, roof=1, base=2.

Stage 34 does not write PCGF; the sidecar `window_zones`/`surfaces`/`geo` preserve the
subset needed to reconstruct facade addressing and opening rectangles. The full PCGF
ABI remains validated by `lab/zero_tile_abi_check.cpp` (see T19).

## 4. Honest limitations

- Native default `mesh_base` PBR materials do **not** reproduce zero-geometry windows,
  virtual interiors, or complex glass. `glass_proxy` is a flat diagnostic placeholder,
  explicitly not a realistic facade shader.
- The legacy GLSL is preserved unchanged as a research reference; it is not run for
  Stage 34 visual acceptance and is not claimed as a native UNIGINE shader.
- Per-facade stochastic seeds and donor atlas transfer are deferred (Stages 36/37).
- Geo anchors stay double precision in the sidecar; local mesh vertices are float32.
  Round-trip tolerances verified in T07 (local <= 1 mm, global <= 1 cm).
