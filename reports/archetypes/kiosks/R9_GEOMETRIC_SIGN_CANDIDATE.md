# A08 R9 — actual extruded reusable Cyrillic signs and localized emission

Owner authorized true letters instead of product volume, localized emission and low illumination native review. R8 exact native pass fallback: PCG e4feaca4948fd5f081cbb75af922a21aa73b3fcd / native 98902e2693e2efd8784e6dd6c1b27f201fb6ef6a / run 47164834918. Plan in issue #23 comment 7387853248.

Re-reviewed private references 1–20. #2 twilight bright modern sign and display; #3/#5 warm inset spots, #1/#6 actual sign extrusion above canopy; #10/#13 gray older sign/frontage. No source pixels or marks redistributed. Warm lamp lenses, sign white faces and lighted retail display only; gray sides/body do not emit. R8 original printed atlas preserved, now on recessed pane, no volume packages. Four DDS payloads and Far geometry exactly R8.

Six shared fixed body meshes (Near/Lite no letter plane; Far retains the fixed alpha plane), four shared procedural text mesh assets at local origin; fixed family placement. Runtime assembler chooses shared text, never mutates body. 28 mm extrusion, .8 mm front bevel, separate white cap and dark gray body including backs, original Cyrillic font contours pinned to existing OFL SHA, 33 glyphs with holes and connected-component triangulation validated. Authoring-only fontTools + Blender tessellate_polygon, no runtime dependencies beyond existing Python/Pillow, no source TTF redistributed; reproducible optional bake script and OFL notice retained. Collinear scanfill edges split to match cap boundary; all 33 glyphs and four strings are watertight (each undirected edge degree 2). Native label pose fixed; actual letters shape only part allowed to vary.

| Family | Near body | Lite body | Far incl alpha |
|---|---:|---:|---:|
| K01 | 1126 | 412 | 72 |
| K02 | 1306 | 482 | 120 |

Letters meshes 686/372/1252/1612 triangles for PRESS/BREAD/ICE CREAM/FRUIT+VEGETABLES, all combined 3000 cap, max K02 2918. Near K01 1498–2738, K02 1678–2918; Lite K01 784–2024, K02 854–2094. 6 bodies + 4 sign meshes, 24 records, 4 unchanged Far DDS. Actual GPU group 16 logical kiosks / 32 mesh objects, not production batching; no shared ABI or new global reuse mechanism.

Local 8/8 tests (fixed body/atlas, exact 24 records and four sign mesh hashes, extrusion closure/scale/normal/LOD, signs original DDS); standalone C++14 independent reader 10/10 pass. Native 55 captures = unchanged 43 baseline + K01/K02 oblique sign geometry and five low-light checks per family; same matched frontal on/off sun/ambient/camera plus pixel luma gate, day and dusk receipts. Day emissions restrained; twilight sun 4.5%, env ambient 7.5%, reflections 12%, sky 18% of authored fixture; fixed exposure 2.0, bloom dusk only. Local ULON emission output and readback only, no real dynamic illumination claim. Sign both shadow flags off to protect sign-only mask. Keep exact previous tolerances, actual FHD review and GPU A/B/A. Registered serialized storage only. No production/main/GIS/shared edits.
