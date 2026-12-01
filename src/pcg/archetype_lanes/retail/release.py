"""A03 deterministic opt-in release adapter. No shared production routing.

Caller supplies authoritative canonical GIS case and frozen reference from
the same upstream snapshot. Unsupported cases return a reason, never a
partial LOD set; the coordinator must invoke the last valid common generator.
"""
from copy import deepcopy
import struct
from shapely.errors import ShapelyError
from .occupied_bridge import TIERS,encode,readback,require_case
from .occupied_aperture_first import make,CAP

def generate(case,frozen,*,roof_refinement=False,finish_refinement=False):
    if case.get("use")!="retail":return None,"not_retail"
    if case.get("archetype") not in ("glass_shopping_centre","mall_service_box"):
        return None,"unsupported_occupied_subtype"
    if case.get("party_edges"):return None,"party_wall"
    if case.get("geo",{}).get("observations_osm",{}).get("building:part"):
        return None,"observed_part"
    if case.get("roof")!="flat":return None,"nonflat_roof"
    if not isinstance(case.get("floors"),int) or case["floors"]<2:
        return None,"insufficient_floors"
    if case.get("obstacles")!=frozen.get("obstacles"):return None,"obstacle_snapshot_drift"
    try:
        builder=make
        if finish_refinement:
            from .release_finish import make as builder
        elif roof_refinement:
            from .release_roof import make as builder
        require_case(case,frozen,allow_unlisted=True)
        variants={};intent=None
        for tier in TIERS:
            recipe,expected,n,audit=builder(case,frozen,tier,allow_unlisted=True)
            blob=encode(recipe);report=readback(blob,recipe,expected,n)
            if n>CAP[tier]:return None,"triangle_cap"
            fs=recipe["plan"]["architecture"]["facades"]
            if intent is None:intent=deepcopy(fs)
            if fs!=intent:return None,"lod_aperture_drift"
            piers=[p for p in audit["details"] if p["support"]=="ground+podium_wall+canopy"]
            if len(piers)!=2 or not any(p["role"]=="canopy" for p in audit["details"]):
                return None,"no_supported_primary_entry"
            if audit["accessory_top_m"]>case["top_m"]+(0. if case["observed_height"] else 1.115):
                return None,"height_cap"
            variants[tier]=dict(mesh=blob,recipe=recipe,report=dict(report,**audit))
        counts=[variants[t]["report"]["triangles"] for t in TIERS]
        if not counts[0]>counts[1]>counts[2] or counts[2]>300:
            return None,"lod_budget"
        return variants,None
    except (ValueError,AssertionError,KeyError,StopIteration,TypeError,ArithmeticError,struct.error,ShapelyError) as e:
        return None,"occupied_contract_rejected:"+str(e)
