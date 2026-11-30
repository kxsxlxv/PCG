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
    return design.attachments(footprint, layout, front, archetype, spec["seed"],
                              actual_roof, spec["eave_m"], spec["observed_height"],
                              obstacles)


# Intentionally omit roof_modules: shared exporter calls eaves and
# roof_accessories exactly once. No alternative shell/material ABI in V1.
