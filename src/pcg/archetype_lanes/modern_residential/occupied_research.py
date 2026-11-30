"""A01 candidate occupied section research — not Adapter V1 activation.

Nested non-overlapping vertical occupancy bands. No new shell, exporter,
semantic or native path is selected here. Await coordinator section contract.
"""
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

ELIGIBLE=frozenset(("stacked_frame","horizontal_terraces","sectional_entrances"))

def propose(footprint, archetype_id, floors, eave, party=(), observations=None):
    """Return explicit inferred sections or abstention, preserving base and top.

    Restrict initial research to simple, supported footprints. Observed parts,
    courtyards or party walls are not guessed away. Every upper plate lies
    wholly on the lower plate and retains sufficient usable depth.
    """
    observations=observations or {}
    if archetype_id not in ELIGIBLE or floors<8 or party or footprint.holes or observations.get("building:part"):
        return None
    if observations.get("roof:shape") not in (None,"flat"):
        return None
    poly=footprint.polygon()
    if not poly.is_valid or poly.area<160 or poly.area/poly.convex_hull.area<.86:
        return None
    pitch=eave/floors
    if not 2.1<=pitch<=4.2:
        return None
    # A setback is actual smaller occupied floor area, not external trim.
    if archetype_id=="horizontal_terraces":
        cuts=[(floors-4,1.35),(floors-2,2.7)]
    else:
        cuts=[(floors-3,1.45 if archetype_id=="stacked_frame" else 1.15)]
    plates=[(0,poly)]
    for floor,inset in cuts:
        p=poly.buffer(-inset,join_style=2)
        if p.geom_type!="Polygon" or not p.is_valid or p.interiors or p.area<poly.area*.48 or p.area>plates[-1][1].area*.90:
            return None
        # A minimum internal 5 m diameter is conservative for an apartment.
        if p.buffer(-2.5).is_empty:
            return None
        if not plates[-1][1].covers(p):
            return None
        plates.append((floor,p))
    sections=[]
    for i,(start,p) in enumerate(plates):
        end=plates[i+1][0] if i+1<len(plates) else floors
        ring=footprint.exterior if i==0 else tuple(orient(p,sign=1.).exterior.coords)[:-1]
        sections.append(dict(id=f"{footprint.building_id}:section:{i}",floor_start=start,
            floor_end=end,z0=eave*start/floors,z1=eave*end/floors,
            exterior=[list(x) for x in ring],holes=[],provenance="inferred_reference_prior"))
    # This plan is intentionally not an agreed shared format or executable shell.
    return dict(schema="a01.occupied-section-research.v1",building_id=footprint.building_id,
                footprint_digest=footprint.digest(),sections=sections,
                max_top=eave,floors=floors)
