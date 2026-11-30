# A02 checkpoint — design-only, 2026-11-30

- PCG design commit: 3a5bbb376ce324ba42a5e2a238adc04f311bee99; design blob 496eb3501eb5657aa66b0123b739f3e6e1e1a9cc.
- Native baseline HEAD remains df71c13bade1 (starting native integration; unchanged).
- Stage37 source: [release-cases.json](https://drive.google.com/file/d/1sZeR64KQqVO9RliV65aGrKJpTNlEGp5v/view), SHA256 c689834c53074cf0029ff2c54ed0ec406e07f6d608af8f5c4e286f7054971a99. 54 total, 10 hotel cases; no new extraction.
- Local tests: 9 passed. The local harness used exact design blob and retrieved common footprint, architecture, contracts, bay code; a minimal excerpt of adler._front_edge and archetype registry, not a full repository checkout. GitHub ownership gate passed for previous revision [46508365655](https://github.com/kxsxlxv/PCG/actions/runs/46508365655); that is NOT CPU or native rendering.
- Local audit: 10/10 real contours passed determinism, source footprint digest, floor bounds, exact semantic bay centers, opening overlap, party/courtyard exclusion, attachment collision and height checks.
- Adaptive deck grouping and whole-stack pruning with entrance/crown priority reduced max candidate attachment estimate from 5952 to 1668 triangles. These estimates omit shell, roof and other modules; they are not final Near/Lite/Far mesh counts.

| OSM id | subtype | floors | openings | modules | estimated module tris |
|---|---|---:|---:|---:|---:|
| way:725235321 | family_inn | 4 | 88 | 20 | 312 |
| way:207637471 | resort_room_wing | 8 | 375 | 97 | 1668 |
| way:207637526 | panoramic_hotel | 8 | 278 | 33 | 396 |
| way:260633950 | terraced_aparthotel | 8 | 247 | 95 | 1602 |
| way:260633951 | sanatorium_gallery | 8 | 239 | 35 | 504 |
| relation:538592 | urban_boutique_hotel | 5 | 339 | 65 | 780 |
| way:207638211 | sanatorium_gallery | 9 | 475 | 59 | 948 |
| way:272265259 | urban_boutique_hotel | 2 | 83 | 51 | 612 |
| way:80186697 | resort_room_wing | 3 | 38 | 41 | 648 |
| way:207637857 | terraced_aparthotel | 8 | 615 | 103 | 1656 |

All ten heights inferred, floors observed. One courtyard. One eligible setback candidate, not emitted. No private reference photos or raw fixtures committed.

Reproduction in full checkout: PYTHONPATH=src python lab/stage35/archetype_lanes/hotels/audit.py /path/to/release-cases.json ; PYTHONPATH=src pytest -q tests/unit/archetype_lanes/hotels. Full checkout not executed in this session.

## Blockers / not accepted
- Shared coordinator-approved dispatch and native entrypoint pending ([coordination proposal](https://github.com/kxsxlxv/RealCityPCG_Unigine/issues/1#issuecomment-7291152861)); lane not routed into production.
- No native run authorized or attempted. Actual mesh budgets, assembly retention across all LODs, material binding, roof silhouette, perspective/aerial/night rendering and visual acceptance remain unverified. Setback and palette are intent metadata only.
- Existing roof accessories and shared material semantics need integration. Test across larger stratified hotel corpus after dispatch.
- No shared files, workflows, native branch, or other agents' work changed.
