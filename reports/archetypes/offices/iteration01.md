# A04 design / iteration 01 — isolated grammar

Status DESIGN, not integrated and not visually accepted. Starting PCG 33c5db0800a2a192d8833da1e61e87d4274b0e4f; UNIGINE df71c13bade1748cfc483f5ea907c1d8db17f211.

## Reference audit
All 24 supplied files inspected; private Drive folder 1W8uWH6tartOXWjxQtKVGWD6CE1SNqizH. Source/license not independently verified; no image files copied. Photos and architectural visualizations separated where apparent. Height/floors/footprints not surveyed from photos, no numeric OSM claims.

| Reference filename(s) | Visible design cues | Grammar target |
|---|---|---|
| square_320_6888abc26d4863f045159d112ae65aab.jpg, images.jpg, L_height.webp, images (10).jpg | narrow curtain-wall bays, continuous reflective envelope, opaque technical bands, podium and roof plant | glass_grid |
| photo_2_2026-11-30_23-32-33.jpg, L_height (1).webp, images (1).jpg, sberbankcity_1.jpg | grouped occupied floors, dark spandrels, coherent horizontal rows, no random isolated room lights | glass_grid / modern_ribbon |
| L_height (2).webp, L_height (7).webp, photo_1_2026-11-30_23-32-33.jpg | strong horizontal bands, curved/faceted envelope, repeated offices, occasional mechanical floor | modern_ribbon |
| ba744cb8b6e6.jpg, o1cu0hsfu8n4q_c7av4n.jpeg (architectural visualizations), original-1i55.jpg (facade photo) | tall stone piers and modular glazing, dark crown, deep reveals, screened roof cores | office_stone_grid |
| phpDZGEkZ_10.jpg, images (11).jpg | low-rise framed glazed bank, strong entrance surround, low plinth | office_glass_pavilion |
| images (2).jpg | brick reused building and modern glazed upper volume | masonry_office; mixed-volume composition deferred |
| L_height (5).webp, L_height (6).webp, images (9).jpg | civic/bank office stone or panel mass, central entry, glass insert, vertical pilasters | civic_block / office_stone_grid |
| images (6).jpg, images (7).jpg, images (8).jpg | shifted facade bands and curved glass forms, corner returns | glass_grid / modern_ribbon; segmented contours only |
| images (5).jpg (architectural visualization) | low long office/industrial frontage, sun screens | optional later screening grammar |

Do not replicate corporate logos, bridges between separate OSM IDs, signs or invented observed parts. Masonry/civic historic coverage weaker than modern office coverage; obtain additional regional references.

## Code baseline and integration blockers
Current Adler classify returns None for office; case hardcoded default/pitch dictionaries; registry/NEAR_CAP omit office. Legacy four office IDs retained as lane priors, with two additional modern types. Shared coordinator proposal #1 comment 7291145302. Existing semantic compiler has centered regular-cell constraints and existing role IDs only; new spandrel/palette/night metadata is intent and not native implementation. Existing roof accessory helper may place additions above unobserved height; no new rooftop geometry in this prototype. Need approved bounded composition/roof hook for actual massing and roof plant, semantic hook for office curtain wall, tenant-zone occupancy and material palette, plus native harness approval.

## Test status
Synthetic unit tests provided, not executed in this commit by author. Ownership CI is not a geometry or unit-test gate. GIS inventory utility provided, local extract not accessible here. No real cases accepted, no native office A/B, no measured Near/Lite/Far mesh counts. Far target <=300, not guaranteed. Current geometry is canonical shell/opening plan with modules, not finished photorealistic mesh. No modifications to common files or native production scene.

CPU invocation: PYTHONPATH=src python -m unittest discover -s tests/unit/archetype_lanes/offices -v
