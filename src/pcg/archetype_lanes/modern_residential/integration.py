"""A01 opt-in Architecture Adapter V1. No default routing or new ABI."""
from pcg import adler
from . import grammar


def resolve(spec, footprint):
    if spec.get("archetype_lane") != "modern-residential" or spec.get("use") != "apartments":
        raise ValueError("A01 adapter requires explicitly tagged apartment case")
    year = (spec.get("geo") or {}).get("construction_year")
    if year is not None and int(year) < 1990:
        raise ValueError("A01 cannot replace observed old stock")
    a = adler.BY_ID.get(spec.get("archetype"))
    if a is None or a.id not in grammar.PROFILES or a.use != "apartments":
        raise ValueError("Unknown A01 archetype")
    if not a.levels[0] <= spec["floors"] <= a.levels[1] or not adler.compatible_year(a, None if year is None else int(year)):
        raise ValueError("A01 profile conflicts with resolved floor count or construction year")
    if spec["roof"] != "flat":
        raise ValueError("A01 first pilot limited to flat-roof modern residential")
    return a


def plan(spec, footprint, archetype, party):
    return grammar.plan(footprint, archetype, spec["floors"], spec["eave_m"], party,
                        spec["seed"])


def attachments(spec, footprint, layout, front, archetype, actual_roof, obstacles):
    return grammar.attachments(footprint, layout, front, archetype, spec["seed"],
                               actual_roof, spec["eave_m"], spec["observed_height"],
                               obstacles)


def roof_modules(spec, footprint, layout, archetype, shell, actual_roof, obstacles):
    from .roof_design import modules
    return modules(spec,footprint,layout,archetype,shell,actual_roof,obstacles)
