# Material Grammar V2 — CPU authoring contract (initial implementation)
Status: IMPLEMENTED CPU authoring only; not a native ABI and not an artistic pass.
Module: src/pcg/material_grammar.py. Schema pcg.material-grammar.v2.
Strict canonical JSON normalization binds building ID, footprint digest, use, uint64 seed,
style catalog, exact facade ID coverage, default assignment per facade, non-overlapping
half-open metric U/Z overrides, and roof finish. Linear RGB, roughness, metallic, condition,
provenance and allowed window/guard systems are explicit. Commercial glazing never requests
domestic room grammar. Party facades cannot request windows, guards or entry/gate zones.
Opaque garage gates are a material intent, not an actual opening. No actual glazing,
guard geometry, roof texture, or material asset is created by this module.

Use canonicalize(intent, layout, use) once with canonical ArchitecturePlan. Reuse the
normalized plan and digest across Near/Lite/Far. assignment_at is a CPU reference sampler
at valid metric facade points, not a GPU filter. No lane hook or exporter activation yet.
Reject unknown fields rather than silently reinterpret them. Authored styles remain inferred
or reference-based unless backed by an actual observed OSM tag; provenance string is not
independent verification. No per-section facade support yet, no roof sub-zones. Scope intentionally
excludes binary LUT allocation, palette selection and automatic construction of zones.

Next: define a versioned transport from one canonical plan into all three semantic recipes,
then a bounded native record layout with audited relocator and compactor. Old untagged
recipes/PCS1 must retain identical bytes. No private negative marker assigned here.
Do not start a GPU request merely to test this CPU-only module. Synthetic tests only.
