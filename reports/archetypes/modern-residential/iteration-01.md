# A01 iteration 01 — composition before ornament (DESIGN / prototype)
Baseline PCG 33c5db0800a2a192d8833da1e61e87d4274b0e4f / native df71c13bade1748cfc483f5ea907c1d8db17f211. Scope modern apartments only. Shared routing and material ABI locked. No production acceptance.

## Reference matrix (design priors, not labels of actual OSM buildings)
User provided ten photo/visualization references: regular industrial slab with color base, two-storey balcony groups, variable-height perimeter block, restrained rectangle, horizontal accent belt, tall/low composition, dark podium-like visual base, early-2000s pastel glazed stacks, multicolor towers, ceramic cladding + AC baskets. Private references retained separately; do not redistribute. Stage37 manifest has 14 apartment cases across all ten profiles; the exact cases are listed below. No new GIS data has been acquired; previous source 36275 total and 1058 apartments is reported by coordination, not measured here.

| Profile | Stage37 OSM IDs | Architectural target |
|---|---|---|
| industrial_grid | way:161855130,210834343,607326159 | low WWR, coherent rectangular finish blocks, AC baskets, several restrained colors, no obligatory balconies |
| sectional_entrances | way:548563846,710568956 | multiple section axes, narrower stairs, differentiated base, full vertical rhythm |
| staggered_balconies | way:126050766 | alternating two-floor groups of external decks, real access, no random isolated attachments |
| brick_deep_bays | way:131319640 | deep masonry piers, slender openings, shadow and consistent window axes |
| perimeter_urban | way:53742403,relation:538588 | frontage vs court, differentiated sections and upper band |
| stacked_frame | way:836715206 | groups of floors, spatial frames, real setbacks only under massing contract |
| transitional_loggia | way:54254054 | 1990s/2000s vertical glazed stack expression, not a recessed loggia |
| glass_corner_tower | way:145032237 | residential rather than office grid; opaque piers, corner glass and spandrel intent |
| horizontal_terraces | way:761519259 | continuous balcony runs and horizontal emphasis; true terrace setbacks need separate massing hook |
| landmark_fins | way:270205134 | strong vertical fins on solid piers, restrained nonrandom accents |

Visually inspected one native Stage37 perspective per profile (10/10). Private montage retained outside public Git. Stage37 rejected by owner; old images are comparison evidence only, not current output.

| Profile | Baseline visual findings |
|---|---|
| industrial_grid | Aged greenish finish; oversized blank surfaces; verify party flags before altering openings. |
| sectional_entrances | Generic yellow slab, weak vertical section and entry articulation. |
| staggered_balconies | Small dark box-like guards, weak relationship between balcony rhythm and facade. |
| brick_deep_bays | Generic grey grid, masonry and deep reveals visually unconvincing. |
| perimeter_urban | Irregular outline retained, but homogeneous tan old-stock appearance. |
| stacked_frame | Rectangular box with weak multi-storey grouping. |
| transitional_loggia | Strong blue horizontal bands instead of a convincing vertical glazed-stack identity. |
| glass_corner_tower | Office-like uniform glazing, little corner hierarchy. |
| horizontal_terraces | Curved/segmented outline, discontinuous short balcony runs, weak horizontal composition. |
| landmark_fins | Uniform pale waffle-like grid; no convincing larger-scale grouping or crown. |

These are appearance diagnoses, not verified GIS attributes. No new native screenshots yet.

## Implementation boundary
Owned grammar module reuses canonical Profile/ArchitecturePlan and bay fitter, keeps exact floor levels, footprint digest, party walls and one centered opening per cell. Distinct physical aperture dimensions, section stair rhythm, short-facet fit, coherent candidate finish rectangles, two-floor external balcony patterns, horizontal runs, obstacle-aware guard envelopes and AC candidates. Open rail alpha-cutout uses existing module schema. No faux enclosed glazing. Roof trim below top, true parapet/roof core and stepped massing not implemented in this slice. Selection is an opt-in prior; it abstains for known pre-1990 and incompatible roof. Existing dispatcher is unchanged, so old stock is unaffected and the new grammar is NOT active in normal export.

Shared hooks requested in coordinator issue #1: dispatch only for modern apartments; optional finish intents across export/semantic compiler, explicit precedence and common Near/Lite/Far. Existing LUT checks bay centers; no change to ABI here. Need approved entrypoint before native request. Actual secondary doors, glazed balcony envelopes, color/material binding and real section massing remain open. No claimed PBR or image improvement until rendered A/B.
 
## Verification
Unit tests supplied for ten profiles, bounds, deterministic plans, grid alignment, guards, obstacle intersection, concavity/courtyard and era/scope. Exact integration tests and triangle budgets NOT RUN at authoring. Full repo test and ownership CI to be recorded separately; no native request, no change to shared code, no production scene. Real acceptance must stratify 24–40 unique IDs after 6–12 targeted cases and use common oracle and native screenshot protocol. A01 status DESIGN, not CPU_PASS or visual acceptance.

## Initial CI and static review
- Prototype commit `b2ea827d6b47570d01cc92b231f9de0ec223a01c`: ownership PASS [46508007486](https://github.com/kxsxlxv/PCG/actions/runs/46508007486). Draft PR [#25](https://github.com/kxsxlxv/PCG/pull/25).
- Visual Lab [46508503665](https://github.com/kxsxlxv/PCG/actions/runs/46508503665): FAIL. 100 discovered tests, 97 pass, three pre-existing test modules fail importing `stage35` with `PYTHONPATH=src`. Lane tests not discovered. Shared CI correction requested in native coordinator issue #1, comment 7291314352. No shared workflow edits by A01.
- Static follow-up: align paired pattern with its two-floor assembly grouping, reject opaque attachment/opening overlap, keep crown below observed top and clear of windows. Added regression assertions. Not yet executed.
- Native capture helper writes into project data; use reviewed isolated native harness only. No execution request until coordinator approval. No CPU_PASS, native PASS or visual acceptance claimed.
