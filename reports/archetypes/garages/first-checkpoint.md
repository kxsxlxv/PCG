# A05 — first isolated CPU checkpoint (2026-11-30)
Issue: https://github.com/kxsxlxv/RealCityPCG_Unigine/issues/6. Coordination: #1. Not integrated or accepted.
Starting branch pair PCG 33c5db0800a2a192d8833da1e61e87d4274b0e4f / native df71c13bade1748cfc483f5ea907c1d8db17f211; frozen production-tested code b378eef6f252031543142ba905f73e9bdff10945 / 94be4f7b6e13608316bb1f9d08c91191d1c16c5a. Implementation/test head 0754bed08139a98703f779c433a3d7ba2b2d368e; native branch unchanged. No shared or other lane edits, no native request, no production scene modifications.
## Baseline and photo reference matrix
Actual archived 1920x1080 native images inspected: [garage_row-01](https://drive.google.com/file/d/1KP2AyeH1POxwsnKE3boUN68RxL0VIwxX/view), [garage_overbuild-01](https://drive.google.com/file/d/1ReK5NQG378960RZr6ccVIP1i3Qf4kiHu/view). Row: plain oversized rectangular gates, no leaf seam, little roof edge detail. Overbuild: exterior stair obstructs the gates, generic house-like upper windows and repetitive roof. Other archived garage folders exist; only these two images inspected. User Garage co-op [folder](https://drive.google.com/drive/folders/1o00N6pbOVSaS68QKZt6TNYvvWWSCzFBV) metadata resolves but direct list returned zero items. No private reference photos copied to Git.
| Subtype | Reference provenance (view only, no redistribution) | Architectural inference |
|---|---|---|
| single / cooperative row | [MK Latvia photo](https://www.mklat.lv/zhizn/6545-khochu-kupit-garazh-chto-stoit-uchest-pri-pokupke.html), [Cherkasy cooperative auction](https://setam.net.ua/auction/585465), [Commons GSK](https://commons.wikimedia.org/wiki/Category:GSK_opposite_Stroiteley_Street) | 2.1–2.85m gate widths, 3.15m nominal pitch, masonry piers, muted individually painted steel, drainage, flat/shed roof. Dimensions are design priors not measurements from photos. |
| large / overbuild | [Commons garages](https://commons.wikimedia.org/wiki/Category:Garages_built_in_the_Soviet_Union), actual Stage37 baseline | Larger vehicle openings, sparse upper clerestories, no fictitious stair over vehicle access. Overbuild photo coverage inadequate. |
| open multilevel | [Cordeel parking reference photo](https://cdn.cordeel.eu/sites/cordeel_cdn/files/styles/tu_extensive_1920x1920/public/2019-12/cordeel-imec_leuven-5.jpg?itok=3shgvQGN), [Putilkovo construction](https://www.novostroy-m.ru/baza/jk_bolshoe_putilkovo/hod-stroitelstva) | Structural bays, slabs, edge and interior columns, barriers and rails. Ramp only if verified/explicitly modeled; currently absent. |
| screened/closed parking | [Veranda car park](https://www.archdaily.com/29874/veranda-car-park-paul-de-ruiter), [P22a facade](https://www.archdaily.com/928400/parking-garage-facade-p22a-wulf-architekten) | Ventilated screens and contrasting cores; current closed CPU envelope is blank, screen grammar remains open. |
| GIS tags | [OSM garage](https://wiki.openstreetmap.org/wiki/Tag:building=garage), [garages](https://wiki.openstreetmap.org/wiki/Tag:building=garages), [parking](https://wiki.openstreetmap.org/wiki/Tag:building=parking), [multi-storey](https://wiki.openstreetmap.org/wiki/Tag:parking=multi-storey) | Use observed tags, reject surface/underground parking, do not infer open vs enclosed solely from parking tag. |
Images are third-party visual references; individual licenses not established, do not redistribute. OSM attribution © OpenStreetMap contributors.
## Implementation
- Owned design.py: single, dimensional large (>=60m² inferred), row, overbuild (preserve floors), separately parking hall/deck. Gate layout seeded, party wall and obstacle suppression, no overlapping auto-door, upper utility clerestories, paint/condition/material intents (not wired to native), gate panels existing module ABI, optional seams/headers/drain. Roof input preserved when supplied. No shared dispatch yet.
- Owned parking.py: true structural mesh prototype via polygon clipping, slab triangulation, perimeter and interior columns, closed party walls, open top with explicit barrier height, Near rails/posts vs Lite simplified barriers, Far compact envelope. Closed tier Near/Lite still identical. Delaunay fallback rejects unsupported geometry instead of losing area. CPU-only independent solids, not welded, no native mesh or materials ABI. No ground entry, ramps, screening, stairs or interior circulation; not ready visually.
- Owned audit.py: read-only archived case audit, exact source hash, reject incomplete gate arrangements, check bounds and module intersections, stable plans, report addon triangle estimates. Does not export actual shell or Far gates.
## Real GIS initial CPU audit
[Stage37 frozen release-cases.json](https://drive.google.com/file/d/1sZeR64KQqVO9RliV65aGrKpTNlEGp5v/view), SHA256 c689834c53074cf0029ff2c54ed0ec406e07f6d608af8f5c4e286f7054971a99, EPSG:32637. 54 archived cases, 6 garage candidates, 6 passed, 0 rejected; house block_garage_house excluded (other lane). No real parking tags in these six; no claimed real parking coverage. 5 observed OSM level counts, one prior; all six heights are profile priors. Archive is a controlled sample, not the full 2698-garage inventory.
| OSM way | subtype | floors | party edges | gates | Near addon tris | Lite addon tris |
|---|---|---:|---:|---:|---:|---:|
| 54233532 | large | 1 | 0 | 2 | 84 | 24 |
| 209219208 | overbuild | 3 | 0 | 4 | 144 | 48 |
| 209219207 | large | 1 | 0 | 4 | 156 | 48 |
| 1273414886 | single | 1 | 2 | 1 | 48 | 12 |
| 1265660387 | single | 1 inferred | 3 | 1 | 48 | 12 |
| 1264980640 | row | 1 | 3 | 1 | 48 | 12 |
These are 12 tris per box, addons only, not measured compiled total. No claim Near 600 full-shell compliance until compiler. Far gate persistence pending semantic hook.
## Standalone synthetic parking mesh results (actual triangles)
Shapely 2.1.2. 4 floors and 12m top for covered, 1 party edge; 3 shapes × 2 envelope modes × 3 tiers = 18 combinations. Explicit open roof test 0/3/6/9/10.05m (final interval barrier), 3 tiers.
| Fixture | Near | Lite | Far |
|---|---:|---:|---:|
| 35x21 rectangle open | 2652 | 1596 | 12 |
| rectangle closed | 700 | 700 | 12 |
| L open | 3012 | 1764 | 20 |
| L closed | 788 | 788 | 20 |
| courtyard open | 5760 | 3360 | 32 |
| courtyard closed | 1312 | 1312 | 32 |
| rectangle open rooftop | 2544 | 1488 | 12 |
All tested GIS bounds, z heights, no positive-volume solid overlap, finite/nondegenerate triangles, deterministic repetition; actual unit test result 8/8 PASS, 21 synthetic tier combinations. First unconstrained triangulation rejected concave closed wall; fixed using constrained Delaunay when available; repeat passed. Open courtyard Near 5760 is expensive; parking budget requires coordinator approval. No real OSM parking cases verified, Far silhouette only (no facade rhythm), open rooftop Far fills roof guard volume as a box.
## Test environment and reproducibility
Local network git clone unavailable. Manually reconstructed relevant baseline modules: byte-identical Git blobs architecture.py 4e078781640fc8fbcdc5157858e838e537188fc7, footprint.py 8500a006fefc578c0ff9089de4b8debf808f1193, _grammar_bays.py cdcee22556d35f91c937f57326056e261e3cb949; exact extracted number/stable helpers (not whole contracts/archetypes modules). Owned local code blob SHA verified against GitHub: design 3d4e8d53724f890503e4b9cabdf24868aefe5b65, parking 81b9e6a1d3c83098cb0370c19ed029bb060eedcc, audit fd8356a917fdb23571416ceab044557334d9f4fa, test_design 115d313cdc0cb6e8589f44053fcc9f6c9b76b322, test_parking d643cfc0c1ef4a7050c1c65576d03a1087268a97. Local tests passed in this reconstructed dependency environment, not entire checkout. On repository checkout: PYTHONPATH=src:lab python -m unittest discover -s tests/unit/archetype_lanes/garages -v ; PYTHONPATH=src python lab/stage35/archetype_lanes/garages/audit.py /path/to/release-cases.json.
## Blockers / next integration contract
Coordinator shared dispatch approval pending (#1). Need shared roof/accessory/semantic material role and Far gate encoding, open parking mesh import with distinct solid roles, actual ramp/entry/circulation and safe rooftop details, approved multi-storey budget and native harness. Need full frozen OSM extract for >=24–40 unique IDs with observed levels/height and actual parking types, original roof material/weathering, A/B day/aerial/roof/Far and mixed baseline regression. No approved GPU request yet; no native visual result of new code. Service centers deferred pending scope allocation. Status DESIGN with isolated local CPU pass; no production readiness/visual acceptance.
