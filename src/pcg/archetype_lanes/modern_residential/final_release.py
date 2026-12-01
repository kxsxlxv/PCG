"""A01 final release candidate, opt-in. No production dispatch or shader patch.

Callback try_recipes returns a reason + None for unsupported inputs.
Canonical GIS IDs, all observed bounds and the tested Far shell are preserved.
The integration owner must use the existing generator as fallback.
"""
from copy import deepcopy
from collections import Counter
import math
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely import constrained_delaunay_triangles
from shapely.errors import GEOSException
from pcg.adler import BY_ID,compatible_year
from .occupied_export import manifold,normal
import numpy as np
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
    profile=BY_ID[s["archetype"]]
    floors=s.get("floors")
    if type(floors) is not int or not profile.levels[0]<=floors<=profile.levels[1] or not compatible_year(profile,year):return "profile_age_or_levels"
    if obs.get("building:part") or obs.get("building:parts") or s.get("building_parts"):return "observed_parts"
    if not isinstance(s.get("obstacles"),list):return "missing_obstacle_context"
    return None

def overlap(a,b):
    return min(a.get("guard_top",a["Z"]),b.get("guard_top",b["Z"]))-max(a["z"],b["z"])>1e-7 and Polygon(a["polygon"]).intersection(Polygon(b["polygon"])).area>1e-7

def architectural_accents(spec,c):
    """Fixed opaque roof-edge coping and entry canopy; no added roof height."""
    base,upper=c["sections"]
    plates={s["id"]:Polygon(s["exterior"],s["holes"]) for s in c["sections"]}
    obs=[Polygon(o["exterior"],o.get("holes",[])) for o in spec["obstacles"]]
    result=[]
    # One physical entry canopy, above door lintel and below first floor.
    for face in c["facades"]:
        if face["section"]!=base["id"]:continue
        for o in face["openings"]:
            if o["role"]!="door":continue
            u=max(.05,o["u"]-.35);U=min(face["length"]-.05,o["u"]+o["width"]+.35)
            z=o["z"]+o["height"]+.10;Z=z+.16
            if U-u<o["width"] or Z>c["floor_levels"][1]-.025:continue
            if any(min(U,q["u"]+q["width"])>max(u,q["u"]) and min(Z,q["z"]+q["height"])>max(z,q["z"]) for q in face["openings"]):continue
            x,y=face["start"];nx,ny=face["outward"];tx,ty=-ny,nx
            def at(a,d):return (x+tx*a+nx*d,y+ty*a+ny*d)
            poly=Polygon([at(u,0),at(U,0),at(U,1.15),at(u,1.15)])
            if not poly.is_valid or poly.intersection(plates[base["id"]]).area>1e-7 or any(poly.intersection(q).area>1e-7 for q in obs):continue
            row=dict(id=face["id"]+":entry_canopy",facade=face["id"],section=base["id"],u=u,U=U,z=z,Z=Z,
                     polygon=list(poly.exterior.coords)[:-1],assembly="entry")
            result.append(dict(row=row,part=solid(row),priority=0))
    # A closed thin ring around the upper wall, touching the host but
    # never exceeding the canonical maximum height. It is not a guard or
    # an invented roof-access structure. No cap over the actual roof.
    p=plates[upper["id"]];outer=p.buffer(.16,join_style=2)
    if outer.geom_type!="Polygon" or not outer.is_valid:return result
    ring=outer.difference(p)
    z=upper["z1"]-.115;Z=upper["z1"]-.025
    if (ring.geom_type!="Polygon" or len(ring.interiors)!=1 or
        not plates[base["id"]].covers(outer) or any(ring.intersection(q).area>1e-7 for q in obs) or
        any(o["z"]+o["height"]>z-1e-6 for f in c["facades"] if f["section"]==upper["id"] for o in f["openings"])):
        return result
    tris=[]
    for t in sorted(constrained_delaunay_triangles(ring).geoms,key=lambda t:tuple(sorted(t.exterior.coords[:-1]))):
        for zz,sign in ((z,-1.),(Z,1.)):
            tris.append([(*a,zz) for a in list(orient(t,sign=sign).exterior.coords)[:-1]])
    ring=orient(ring,sign=1.)
    for line in (ring.exterior,*ring.interiors):
        pts=list(line.coords)
        for a,b in zip(pts,pts[1:]):
            tris.extend([[(*a,z),(*b,z),(*b,Z)],[(*a,z),(*b,Z),(*a,Z)]])
    tris=np.asarray(tris,dtype="<f4").astype(float)
    vol=manifold(tris)
    require(math.isclose(vol,ring.area*(Z-z),rel_tol=1e-4,abs_tol=1e-6),"roof coping volume")
    uv=[]
    for t in tris:
        n=normal(t);uv.append((t[:,:2] if abs(n[2])>.9 else np.column_stack((t[:,:2]@np.array([-n[1],n[0]]),t[:,2]))).tolist())
    part=dict(module=upper["id"]+":roof_coping",role="trim",kind="opaque_relief_solid",family="painted_trim",
              triangles=tris.tolist(),uv=uv)
    result.append(dict(row=None,part=part,priority=1))
    return result

def build(spec,baseline=None):
    reason=eligibility(spec)
    require(reason is None,reason)
    c=canonical(spec,general=True)
    bs=balcony_study(spec,c,full=True)
    rs=relief_study(spec,c,balcony_compatible=True)
    accents=architectural_accents(spec,c)
    # FINAL-1 visual defect: the old interleave put almost all balconies
    # behind/at the edges of the primary facade. Select the most visible
    # coherent columns first, distributed around the facade centre.
    faces={f["id"]:f for f in c["facades"]}
    lower=c["sections"][0]["id"]
    main=max((f for f in c["facades"] if f["section"]==lower and not f["party"]),
             key=lambda f:(any(o["role"]=="door" for o in f["openings"]),f["length"],f["id"]))
    by_face={}
    for k,rows in bs["groups"].items():by_face.setdefault(rows[0]["facade"],[]).append(k)
    ranked={}
    for fid,keys in by_face.items():
        L=faces[fid]["length"]
        def centre(k):
            a=bs["groups"][k][0];return (a["u"]+a["U"])/2/L
        # first centre, then opposite thirds, then remaining bays.
        rest=set(keys);order=[]
        for target in (.5,.23,.77,.1,.9,.36,.64):
            if not rest:break
            key=min(rest,key=lambda k:(abs(centre(k)-target),k))
            order.append(key);rest.remove(key)
        order.extend(sorted(rest))
        for i,k in enumerate(order):ranked[k]=(fid,i)
    def priority(k,tier):
        fid,i=ranked[k];face=faces[fid]
        if fid==main["id"]:
            return (0 if i<(2 if tier=="Lite" else 3) else 3,i,0.,fid)
        # Keep at least one stack on adjoining broad elevations and upper
        # volume. Small incidental GIS facets follow the broad architecture.
        aligned=sum(a*b for a,b in zip(face["outward"],main["outward"]))
        front_upper=face["section"]!=lower and aligned>.7
        return (1 if front_upper and i==0 else 2 if i==0 else 4,i,-face["length"],fid)
    out={};keep_b=[];keep_r=[];keep_a=[]
    for tier in ("Lite","Near","Far"):
        r=tier_recipe(spec,c,tier,baseline)
        # Native harness copies original observed appearance/condition metadata.
        # No private palette or weathering override. Existing painted_trim
        # and balcony concrete are distinct opaque detail classes.
        original=encode(r)[0]
        cost=sum(len(p["triangles"]) for p in r["plan"]["parts"])
        bk=list(keep_b) if tier=="Near" else []
        rk=list(keep_r) if tier=="Near" else []
        ak=list(keep_a) if tier=="Near" else []
        cost+=sum(len(accents[i]["part"]["triangles"]) for i in ak)
        cost+=sum(BAL_COST*len(bs["groups"][k]) for k in bk)+sum(12*len(rs["groups"][k]) for k in rk)
        if tier!="Far":
            # Reserve entry and one principal structural band assembly.
            # Roof coping is Near-only unless inherited; do not consume Lite
            # gallery budget on a thin feature invisible at flight distance.
            for i,a in enumerate(accents):
                n=len(a["part"]["triangles"])
                if i not in ak and (a["priority"]==0 or tier=="Near") and cost+n<=BUDGETS[tier]-(234 if tier=="Lite" else 360):
                    ak.append(i);cost+=n
            reserve=next((k for k in rs["groups"] if k.endswith(":bands") and k not in rk and 12*len(rs["groups"][k])<= (36 if tier=="Lite" else 180)),None)
            if reserve is not None and cost+12*len(rs["groups"][reserve])<=BUDGETS[tier]-(234 if tier=="Lite" else 360):
                rows=rs["groups"][reserve]
                if not any(overlap(a,b) for a in rows for g in bk for b in bs["groups"][g]):
                    rk.append(reserve);cost+=12*len(rows)
            # Keep complete column/galley runs. Protect reserved Lite relief
            # from subsequent Near balcony additions, avoiding tier drift.
            for k in sorted(bs["groups"],key=lambda k:priority(k,tier)):
                rows=bs["groups"][k];n=BAL_COST*len(rows)
                if k in bk or cost+n>BUDGETS[tier]:continue
                if any(overlap(a,b) for a in rows for g in rk for b in rs["groups"][g]):continue
                if any(overlap(a,accents[i]["row"]) for a in rows for i in ak if accents[i]["row"] is not None):continue
                # Near reserves space for structural articulation, not an
                # indiscriminate wall of balconies.
                if tier=="Near" and cost+n>BUDGETS[tier]-180:continue
                bk.append(k);cost+=n
            balconies=[a for k in bk for a in bs["groups"][k]]
            for k,rows in rs["groups"].items():
                n=12*len(rows)
                if k in rk or cost+n>BUDGETS[tier]:continue
                if k in rs["dependencies"] and rs["dependencies"][k] not in rk:continue
                if any(overlap(a,b) for a in rows for b in balconies):continue
                if any(overlap(a,accents[i]["row"]) for a in rows for i in ak if accents[i]["row"] is not None):continue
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
        extras.extend(accents[i]["part"] for i in ak)
        r["plan"]["parts"].extend(extras)
        r["keys"]=sorted(tuple(k) for k in r["keys"]+[(p["module"],p["role"],-1) for p in extras])
        require(len(r["keys"])==len(set(r["keys"])),"semantic alias")
        blob,_=encode(r);a=roundtrip(blob,r)
        require(a["triangles"]==cost<=BUDGETS[tier],"final mesh cost")
        if tier=="Far":require(blob==original,"Far byte identity")
        out[tier]=dict(recipe=r,blob=blob,audit=a,balconies=balconies,relief=[a for k in rk for a in rs["groups"][k]],
                       balcony_groups=bk,relief_groups=rk,accents=[accents[i]["part"]["module"] for i in ak])
        if tier=="Lite":keep_b=bk;keep_r=rk;keep_a=ak
    require(out["Near"]["balconies"] and out["Lite"]["balconies"],"no coherent protected Lite/ Near balcony")
    require(out["Near"]["audit"]["triangles"]>out["Lite"]["audit"]["triangles"]>out["Far"]["audit"]["triangles"],"non-distinct LOD")
    return out,c

def try_recipes(spec,baseline=None):
    reason=eligibility(spec)
    if reason:return None,reason
    try:return build(spec,baseline),None
    except (ValueError,GEOSException) as exc:return None,"geometry_or_budget:"+str(exc)
