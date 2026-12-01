"""A01 final release candidate, opt-in. No production dispatch or shader patch.

Callback try_recipes returns a reason + None for unsupported inputs.
Canonical GIS IDs, all observed bounds and the tested Far shell are preserved.
The integration owner must use the existing generator as fallback.
"""
from copy import deepcopy
from collections import Counter
import math
from shapely.geometry import Polygon
from .occupied_export import canonical,tier_recipe,encode,roundtrip,require,BUDGETS,TIERS
from .occupied_balconies import study as balcony_study,parts as balcony_parts,COST as BAL_COST
from .occupied_relief import design as relief_study
from .occupied_relief_export import solid

SUPPORTED=frozenset(("stacked_frame","horizontal_terraces","sectional_entrances"))

def eligibility(s):
    if s.get("use")!="apartments" or s.get("archetype") not in SUPPORTED:return "unsupported_profile"
    if s.get("roof")!="flat" or s.get("top_m")!=s.get("eave_m"):return "roof_or_height"
    if s.get("party_edges") or s.get("footprint",{}).get("holes"):return "party_or_holes"
    geo=s.get("geo") or {};obs=geo.get("observations_osm") or {}
    year=geo.get("construction_year")
    if type(year) is not int or not 1990<=year<=2026:return "unverified_modern_year"
    if obs.get("building:part") or obs.get("building:parts") or s.get("building_parts"):return "observed_parts"
    if not isinstance(s.get("obstacles"),list):return "missing_obstacle_context"
    return None

def overlap(a,b):
    return min(a.get("guard_top",a["Z"]),b.get("guard_top",b["Z"]))-max(a["z"],b["z"])>1e-7 and Polygon(a["polygon"]).intersection(Polygon(b["polygon"])).area>1e-7

def build(spec,baseline=None):
    reason=eligibility(spec)
    require(reason is None,reason)
    c=canonical(spec,general=True)
    bs=balcony_study(spec,c,full=True)
    rs=relief_study(spec,c)
    # Complete stacks first. Interleave section/facade before repeat columns.
    bg=sorted(bs["groups"],key=lambda k:(int(k.split(":")[2]),int(k.split(":")[0]),int(k.split(":")[1])))
    out={};keep_b=[];keep_r=[]
    for tier in ("Lite","Near","Far"):
        r=tier_recipe(spec,c,tier,baseline)
        # Native harness copies original observed appearance/condition metadata.
        # No private palette or weathering override. Existing painted_trim
        # and balcony concrete are distinct opaque detail classes.
        original=encode(r)[0]
        cost=sum(len(p["triangles"]) for p in r["plan"]["parts"])
        bk=list(keep_b) if tier=="Near" else []
        rk=list(keep_r) if tier=="Near" else []
        cost+=sum(BAL_COST*len(bs["groups"][k]) for k in bk)+sum(12*len(rs["groups"][k]) for k in rk)
        if tier!="Far":
            # Keep complete column/galley runs. Protect reserved Lite relief
            # from subsequent Near balcony additions, avoiding tier drift.
            for k in bg:
                rows=bs["groups"][k];n=BAL_COST*len(rows)
                if k in bk or cost+n>BUDGETS[tier]:continue
                if any(overlap(a,b) for a in rows for g in rk for b in rs["groups"][g]):continue
                bk.append(k);cost+=n
            balconies=[a for k in bk for a in bs["groups"][k]]
            for k,rows in rs["groups"].items():
                n=12*len(rows)
                if k in rk or cost+n>BUDGETS[tier]:continue
                if k in rs["dependencies"] and rs["dependencies"][k] not in rk:continue
                if any(overlap(a,b) for a in rows for b in balconies):continue
                # Check enlarged door rectangle too, even where slabs do
                # not overlap (e.g. a frame pier next to a wide balcony).
                if any(a["facade"]==b["facade"] and
                       min(a["U"],b["door"]["u"]+b["door"]["width"])-max(a["u"],b["door"]["u"])>1e-7 and
                       min(a["Z"],b["door"]["z"]+b["door"]["height"])-max(a["z"],b["door"]["z"])>1e-7
                       for a in rows for b in balconies):continue
                rk.append(k);cost+=n
        else:balconies=[]
        door={a["source"]:a["door"] for a in balconies}
        require(len(door)==len(balconies),"door alias")
        for f in r["plan"]["architecture"]["facades"]:
            f["openings"]=[deepcopy(door.get(o["id"],o)) for o in f["openings"]]
        extras=[p for a in balconies for p in balcony_parts(a)]
        extras.extend(solid(a) for k in rk for a in rs["groups"][k])
        r["plan"]["parts"].extend(extras)
        r["keys"]=sorted(tuple(k) for k in r["keys"]+[(p["module"],p["role"],-1) for p in extras])
        require(len(r["keys"])==len(set(r["keys"])),"semantic alias")
        blob,_=encode(r);a=roundtrip(blob,r)
        require(a["triangles"]==cost<=BUDGETS[tier],"final mesh cost")
        if tier=="Far":require(blob==original,"Far byte identity")
        out[tier]=dict(recipe=r,blob=blob,audit=a,balconies=balconies,relief=[a for k in rk for a in rs["groups"][k]],
                       balcony_groups=bk,relief_groups=rk)
        if tier=="Lite":keep_b=bk;keep_r=rk
    require(out["Near"]["balconies"] and out["Lite"]["balconies"],"no coherent protected Lite/ Near balcony")
    require(out["Near"]["audit"]["triangles"]>out["Lite"]["audit"]["triangles"]>out["Far"]["audit"]["triangles"],"non-distinct LOD")
    return out,c

def try_recipes(spec,baseline=None):
    reason=eligibility(spec)
    if reason:return None,reason
    try:return build(spec,baseline),None
    except ValueError as exc:return None,"geometry_or_budget:"+str(exc)
