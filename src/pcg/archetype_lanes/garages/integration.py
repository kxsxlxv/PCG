"""A05 opt-in Architecture Adapter V1. Only closed low-rise garages.

The case's original archetype ID, roof and resolved dimensions remain unchanged
for matched baseline captures. A05 subtype is a procedural design, not an OSM
observation. Open/closed parking decks require a different shell ABI.
"""
from pcg.adler import AdlerArchetype, BY_ID
from . import design
from shapely.geometry import Polygon
import math
from dataclasses import replace


def _design(spec, footprint):
    if spec.get("use") != "garage":
        raise ValueError("A05 pilot accepts garage use only")
    if spec["floors"] > 3:
        raise ValueError("A05 closed garage pilot limited to three resolved levels")
    geo=spec.get("geo") or {}
    tags=geo.get("observations_osm") or {}
    if tags.get("building:part"):
        raise ValueError("building part requires an explicit parent contract")
    d=design.select(footprint,tags,spec["seed"],spec["floors"],
                    geo.get("construction_year"),spec["roof"])
    if d.subtype.startswith("parking_"):
        raise ValueError("Parking requires a dedicated shell/material ABI")
    return d


# Private, coordinator-approved experiment. No default dispatch, no GIS tag
# mutation. Restrict exact two audited footprint/party/height/edge contracts.
_PAIR_FRONT = {
    "osm:way:1264980545": ("54bfb22af45ab136f25aeb9e570f525cd0526bda6836876f699441a35f34e697", (0,1), ((0,0),(0,3))),
    "osm:way:1264980546": ("ca7e7d0c6c734b3e5f8f0f35aea15b3caffccefcdafe714c48e4bbb95f1eb0cf", (0,3), ((0,0),(0,1))),
}
def _paired_front(spec, footprint):
    if "a05_paired_front_v1" not in spec:
        return None
    pin=_PAIR_FRONT.get(spec["building_id"])
    if pin is None:
        raise ValueError("A05 paired front outside approved scope")
    digest,edge,party=pin
    if (spec["a05_paired_front_v1"] != {"audit":46839178896,"edge":list(edge)}
        or footprint.digest()!=digest or spec.get("use")!="garage"
        or spec.get("floors")!=1 or spec.get("roof")!="flat"
        or spec.get("eave_m")!=2.7 or spec.get("top_m")!=2.7
        or tuple(sorted(map(tuple,spec.get("party_edges",()))))!=party
        or (spec.get("geo") or {}).get("observations_osm")!={"building":"garages","building:levels":"1"}):
        raise ValueError("A05 paired front exact audited input mismatch")
    return edge

def resolve(spec, footprint):
    d=_design(spec,footprint)
    a=BY_ID.get(spec["archetype"])
    if a is None or a.use!="garage" or not a.levels[0]<=spec["floors"]<=a.levels[1]:
        raise ValueError("A05 pilot requires the original compatible baseline archetype")
    return AdlerArchetype(a.id,a.use,a.levels,spec["roof"],a.facade,(),a.weight)


def plan(spec, footprint, archetype, party):
    d=_design(spec,footprint)
    layout,front,overrides=design.plan(footprint,d,spec["floors"],spec["eave_m"],party,spec["seed"])
    selected=_paired_front(spec,footprint)
    if selected is not None:
        if any(fc.openings for fc in layout.facades):
            raise ValueError("A05 paired front must preserve blank shell")
        front=selected
    return layout,front,overrides


def gate_bundle(spec, footprint, layout, front, archetype, actual_roof, obstacles):
    d=_design(spec,footprint)
    year=(spec.get("geo") or {}).get("construction_year")
    selected=_paired_front(spec,footprint)
    if selected is not None:
        if front!=selected:
            raise ValueError("A05 paired front mismatch")
        d=replace(d,subtype="garage_single")
    gates=design.gates(footprint,layout,front,d,spec["seed"],year)
    modules=design.attachments(footprint,layout,front,d,spec["seed"],actual_roof,
                               spec["eave_m"],spec["observed_height"],obstacles,year)
    # A fully blocked or incomplete arrangement is an explicit excluded case,
    # not a silently accepted blank garage facade.
    if not gates or sum(m["kind"]=="garage_row" for m in modules)!=len(gates):
        raise ValueError("No complete unobstructed A05 gate arrangement")
    if "a05_gate_lintel_v1" in spec:
        from . import gate_lintel
        return gate_lintel.apply(spec, footprint, layout, front, d, actual_roof, gates, modules)
    return gates, modules


def attachments(spec, footprint, layout, front, archetype, actual_roof, obstacles):
    return gate_bundle(spec, footprint, layout, front, archetype, actual_roof, obstacles)[1]


def roof_modules(spec, footprint, layout, archetype, shell, actual_roof, obstacles):
    """Thin fascia below resolved roof edge; only real horizontal eaves."""
    roof_vertices=[shell.vertices[i] for s in shell.surfaces if s.role=="roof" for i in s.vertices]
    eave=spec["eave_m"]
    out=[]
    for fc in layout.facades:
        if fc.party or fc.courtyard or fc.length<.5:
            continue
        if actual_roof!="flat":
            # Only actual horizontal eaves, not gable-end edges. No raised roof.
            if not all(any(math.dist(v[:2],p)<1e-5 and abs(v[2]-eave)<1e-5
                           for v in roof_vertices) for p in (fc.start,fc.end)):
                continue
        u,U=.035,fc.length-.035
        d0,d1=0.,.10
        q=Polygon([fc.point(x,0,-y)[:2] for x,y in ((u,d0),(U,d0),(U,d1),(u,d1))])
        if q.intersection(footprint.polygon()).area>1e-6 or any(q.intersection(o).area>1e-6 for o in obstacles):
            continue
        out.append(dict(id=fc.id+":a05:fascia",kind="gate_lintel",facade=fc.id,
                        u=u,U=U,z=eave-.15,Z=eave,d0=d0,d1=d1,
                        material="concrete",secondary=False))
    return out
