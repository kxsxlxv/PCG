"""Coordinator-approved opt-in Adapter V1 for A04. No default routing."""
from pcg import adler
from . import grammar as g

def _descriptor(spec):
    if spec.get("archetype_lane")!="offices" or spec.get("use")!="office":
        raise ValueError("A04 experimental office cases only")
    a=g.BY_ID.get(spec.get("archetype"))
    if a is None:
        raise ValueError("unknown office archetype")
    year=(spec.get("geo") or {}).get("construction_year")
    if g.select(spec["building_id"],spec["seed"],spec["floors"],spec["roof"],
                year=year,override=a.id) is None:
        raise ValueError("incompatible office archetype with floors/roof/year")
    if spec.get("office_control",False) not in (True,False):
        raise ValueError("invalid office control")
    return a

def resolve(spec, footprint):
    a=_descriptor(spec)
    # A/B comparator only: existing generic adler facade grammar, not a
    # historical office baseline (office wasn't in the default registry).
    style={"masonry_office":"paired","civic_block":"paired","modern_ribbon":"wide",
           "glass_grid":"panoramic","office_stone_grid":"wide",
           "office_glass_pavilion":"panoramic"}[a.id]
    modules=("frame","crown","canopy") if spec.get("office_control") else a.modules
    return adler.AdlerArchetype(a.id,"office",a.levels,a.roof,style,modules,a.weight)

def plan(spec,footprint,archetype,party):
    if spec.get("office_control"):
        return adler.plan(footprint,archetype,spec["floors"],spec["eave_m"],party,spec["seed"])
    return g.plan(footprint,archetype,spec["floors"],spec["eave_m"],party,spec["seed"])

def attachments(spec,footprint,layout,front,archetype,actual_roof,obstacles):
    # Both variants share exactly the same shell and observed constraints.
    # Control uses current generic opening planner; avoid unrelated unsafe
    # generic attachments so A/B is not confounded by invalid geometry.
    return g.attachments(footprint,layout,front,archetype,spec["seed"],actual_roof,
                         spec["eave_m"],spec["observed_height"],obstacles)

def roof_modules(spec,footprint,layout,archetype,shell,actual_roof,obstacles):
    # No additions above observed top, no unapproved new material roles.
    return g.roof_modules(footprint,archetype,spec["seed"],actual_roof,
                          spec["eave_m"],spec["observed_height"])
