# A01 iteration 02 — first native audit; artistic REWORK

Run [46520705873](https://github.com/kxsxlxv/RealCityPCG_Unigine/actions/runs/46520705873) succeeded, 78 native 1920x1080 Mode55 captures, 66 semantic/mesh validations, 11 exact GIS IDs, 10 profiles. PCG 96fa8aa8fca8b28c18b14cbbc386dd6e5a5bc852, native 7db50d40a9e8ad5a6feeac2c58e38f266ecc2b0c. Actual common lab hashes unchanged, lab_restored=true, disk 190598967296 bytes remaining after copy. Evidence branch evidence/archetypes-modern-residential-46520705873-1. Reviewed all 22 fixed Near A/B, all 22 candidate aerial/roof views and six candidate Lite/Far fixed views (50 actual images). No visual acceptance; subjective ~3/10, not photoreal. Mode55 only, not a Mode57 shader-tier or transition test.

|Profile|Observed defects / next target|
|---|---|
|industrial_grid|2024 case has larger windows and AC boxes but beige old-stock facade; 2013 case has legitimate party walls exposed in isolation. Need clean ceramic/color blocks and designed AC baskets, not arbitrary AC saturation.|
|sectional_entrances|Yellow slab still resembles old stock, one tiny entry. Lite loses complete balcony runs. Need section bases, entries, coordinated vertical zones.|
|staggered_balconies|Two-floor pattern reads, but old curved iron guard mask and generic white plaster fail modern expression.|
|brick_deep_bays|12 piers now retained versus zero in first cook, yet too many rail balconies and weak masonry expression.|
|perimeter_urban|Ordinary detached polygon, not an actual perimeter block in this sample. Need correct real block/hole examples and base material.|
|stacked_frame|12 piers now retained versus one, no stacked volume; random-looking deck omissions.|
|transitional_loggia|Vertical balcony stacks replace long blue bands, but NOT glazed or recessed loggias. Excess weathering.|
|glass_corner_tower|Residential balcony cues improved, but no convincing corner glazing, dark generic cladding.|
|horizontal_terraces|Clear visual regression: baseline continuous horizontal stack replaced by scattered tiny rails; visible front loses galleries completely at Lite.|
|landmark_fins|12 fins vs one prior cook, weak perceptual relief, all design geometry disappears in Far.|
All roofs inspected on candidate: flat broad patched membranes, mostly missing upstands and rooftop plant; occasional generic cube. No actual stepped silhouette under V1.

Actual cooked totals baseline 8056/4912/952 vs candidate 16978/6100/952 Near/Lite/Far. Budgets respected. Roof/finish/mass must be handled through approved contract, not disguised as geometry clutter. Existing guard alpha-cutout is visually ornate and inappropriate for most modern profiles; opaque ribbon guard is a temporary existing-ABI proxy, NOT glass.

Candidate 03 first owned correction: horizontal galleries only with >=2 apertures, longer contiguous spans, explicit principal-facade middle band priority before crown, aligned 3-floor atomic groups; other column/corner decks use aligned 4-floor bands and deterministic facade order. Uses existing opaque guard for ribbons; material still generic and not accepted. Regression added for front-visible Near/Lite ribbon groups. No shared changes, no native claim for V3. Requires common material / mass contract; current Far shell cannot retain rail silhouette without approved semantic representation.
