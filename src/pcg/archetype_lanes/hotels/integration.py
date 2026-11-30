"""A02 opt-in Architecture Adapter V1. Only tagged hotel cases enter here."""
from pcg import adler
from . import design


def resolve(spec, footprint):
    if spec.get("archetype_lane") != "hotels" or spec.get("use") != "hotel":
        raise ValueError("A02 accepts tagged hotel cases only")
    a = adler.BY_ID.get(spec.get("archetype"))
    if a is None or a.use != "hotel" or a.id not in design.RULES:
        raise ValueError("Unknown A02 subtype")
    if not a.levels[0] <= spec["floors"] <= a.levels[1]:
        raise ValueError("A02 subtype incompatible with observed/inferred floors")
    return a


def plan(spec, footprint, archetype, party):
    return design.plan(footprint, archetype, spec["floors"], spec["eave_m"],
                       party, spec["seed"])


def attachments(spec, footprint, layout, front, archetype, actual_roof, obstacles):
    reserve=None
    if actual_roof=="flat":
        from .roof_design import flat_roof_modules
        reserve=sum(12 for m in flat_roof_modules(spec,footprint) if not m["secondary"])
    return design.attachments(footprint, layout, front, archetype, spec["seed"],
                              actual_roof, spec["eave_m"], spec["observed_height"],
                              obstacles, lite_roof_reserve=reserve)


def roof_modules(spec, footprint, layout, archetype, shell, actual_roof, obstacles):
    # This callback replaces both generic roof functions; pitched roofs
    # retain exactly one call to the original eaves/accessories.
    if actual_roof != "flat":
        from adler_plan import eaves, roof_accessories
        return (eaves(footprint, layout, archetype, shell, actual_roof, spec["eave_m"], obstacles)
                + roof_accessories(footprint, shell, archetype, actual_roof,
                                   spec["eave_m"], spec["observed_height"]))
    from .roof_design import flat_roof_modules
    return flat_roof_modules(spec, footprint)
