"""Opt-in Stage35 experiment dispatch; no default registry changes.

The lane owns integration.py. Missing or incompatible adapters fail closed.
This hook does not enable new material roles, shell replacement or native CI.
"""
from importlib import import_module

LANES = {
    "modern-residential": ("apartments", "modern_residential", 1800),
    "hotels": ("hotel", "hotels", 2200),
    "retail": ("retail", "retail", 2200),
    "offices": ("office", "offices", 2200),
    "garages": ("garage", "garages", 600),
}

def load_lane(spec):
    if "archetype_lane" not in spec:
        return None
    slug = spec["archetype_lane"]
    if not isinstance(slug, str) or slug not in LANES:
        raise ValueError("Unknown experimental architecture lane")
    use, module, _ = LANES[slug]
    if spec.get("use") != use:
        raise ValueError("Architecture lane/use mismatch")
    if slug == "modern-residential":
        year = (spec.get("geo") or {}).get("construction_year")
        if year is not None and int(year) < 1990:
            raise ValueError("Modern residential experiment cannot replace observed old stock")
    try:
        adapter = import_module("pcg.archetype_lanes." + module + ".integration")
    except ModuleNotFoundError as exc:
        raise RuntimeError(f"Lane {slug} adapter/dependency unavailable: {exc}") from exc
    for name in ("resolve", "plan", "attachments"):
        if not callable(getattr(adapter, name, None)):
            raise ValueError(f"Lane {slug}: missing {name} callback")
    return adapter
