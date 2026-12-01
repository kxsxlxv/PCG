"""A03 optional final roof composition and Lite economy, CPU research.
Does not replace verified P03 until a native final candidate is selected.
Far is byte-identical P03. No optics or new material roles.
"""
from copy import deepcopy
import math
from shapely.geometry import Polygon
from .occupied_aperture_first import make as p03,solid,CAP
from .occupied_podium import prototype

def polygon(p):return Polygon(p["footprint"],p["holes"])

def make(case,frozen,tier,*,allow_unlisted=False):
    recipe,expected,n,audit=p03(case,frozen,tier,allow_unlisted=allow_unlisted)
    if tier=="Far":return recipe,expected,n,audit
    model=prototype(case)
    upper=Polygon(model["upper_rings"][0],model["upper_rings"][1:])
    lower=Polygon(model["base_rings"][0],model["base_rings"][1:])
    roof=lower.difference(upper)
    top=case["top_m"];glass=case["archetype"]=="glass_shopping_centre"
    details=deepcopy(audit["details"])
    parts=recipe["plan"]["parts"]
    source={p["module"]:p for p in parts}
    kept=[];new=[]
    def record(mid,role,q,z,Z,section,support):
        p=solid(mid,role,q,z,Z)
        return p,dict(id=mid,role=role,section=section,support=support,z=z,Z=Z,
            footprint=list(q.exterior.coords)[:-1],holes=[list(h.coords)[:-1] for h in q.interiors],
            area_m2=q.area,triangles=len(p["triangles"]))
    def add(mid,q,z,Z,support):
        if not q.is_valid or q.is_empty or q.geom_type!="Polygon" or not upper.buffer(1e-8).covers(q):
            return False
        if not z<Z<=top+1.115+1e-8:return False
        if any(z<r["Z"]-1e-7 and Z>r["z"]+1e-7 and polygon(r).intersection(q).area>1e-7 for r in kept):
            return False
        p,r=record(mid,"equipment",q,z,Z,"upper",support)
        if audit["shell_triangles"]+sum(x["triangles"] for x in kept)+r["triangles"]>CAP[tier]:return False
        new.append(p);kept.append(r);return True
    original_plant=[p for p in details if p["role"]=="equipment"]
    counts={}
    for d in details:
        if d["role"]=="equipment":continue
        if tier=="Lite":
            if d["role"]=="piers" and d["support"]!="ground+podium_wall+canopy":
                k=d["section"];counts[k]=counts.get(k,0)+1
                if counts[k]>1:continue
            if not glass and d["role"]=="parapet":continue
        new.append(source[d["id"]]);kept.append(d)
    if tier=="Lite" and not glass:
        far=p03(case,frozen,"Far",allow_unlisted=allow_unlisted)
        fm={p["module"]:p for p in far[0]["plan"]["parts"]}
        for d in far[3]["details"]:
            if d["role"]=="parapet":
                new.append(fm[d["id"]]);kept.append(deepcopy(d))
    # Split opaque HVAC housings into a broad ground-supported curb,
    # an inset casing and overhanging top cap; independent closed solids.
    # Preserve the original equipment identity on the curb and child IDs.
    if not case["observed_height"]:
        def cluster(mid,q,height):
            body=q.buffer(-.12,join_style=2)
            cap=q.buffer(-.035,join_style=2)
            if body.is_empty or cap.is_empty or body.geom_type!="Polygon" or cap.geom_type!="Polygon":return False
            if any(polygon(x).intersection(q).area>1e-7 and top<x["Z"]-1e-7 for x in kept):return False
            before=len(kept);n0=len(new)
            z=top+.16
            steps=[(mid,q,top,z,"exact_upper_roof"),
                   (mid+":body",body,z,top+height-(.10 if tier=="Near" else 0.),mid)]
            if tier=="Near":
                steps.append((mid+":cap",cap,top+height-.10,top+height,mid+":body"))
            if not all(add(*step) for step in steps):
                del kept[before:];del new[n0:];return False
            return True
        for d in original_plant:
            if not cluster(d["id"],polygon(d),d["Z"]-top):
                new.append(source[d["id"]]);kept.append(d)
        # Additional compact plant groups only at Near and on larger roof
        # regions. Deterministic aligned service spacing, no invented access.
        if tier=="Near" and upper.area>=450:
            ring=model["upper_rings"][0]
            a,b=max(zip(ring,ring[1:]+ring[:1]),key=lambda e:math.dist(*e))
            le=math.dist(a,b);tx,ty=(b[0]-a[0])/le,(b[1]-a[1])/le
            c=upper.representative_point()
            limit=2 if upper.area>=1100 else 1
            added=0
            for u,v in ((-8.,3.),(8.,3.),(-8.,-3.),(8.,-3.),(-12.,0.),(12.,0.)):
                x,y=c.x+tx*u-ty*v,c.y+ty*u+tx*v
                q=Polygon([(x+tx*i-ty*j,y+ty*i+tx*j) for i,j in
                           ((-1.6,-.85),(1.6,-.85),(1.6,.85),(-1.6,.85))])
                if not upper.buffer(-.45).covers(q):continue
                mid=f'{case["building_id"]}:detail:upper:equipment:release:{added}'
                if cluster(mid,q,.88):
                    added+=1
                    if added>=limit:break
    else:
        for d in original_plant:
            new.append(source[d["id"]]);kept.append(d)
    # Independent support/clearance check for the composed plant and coping.
    byid={d["id"]:d for d in kept}
    assert len(byid)==len(kept)
    for i,d in enumerate(kept):
        q=polygon(d)
        assert q.is_valid
        if d["role"]=="parapet":
            assert (upper if d["section"]=="upper" else roof).buffer(1e-8).covers(q)
        if d["role"]=="equipment":
            if d["support"]=="exact_upper_roof":
                assert d["z"]==top and upper.buffer(1e-8).covers(q)
            else:
                host=byid[d["support"]]
                assert abs(host["Z"]-d["z"])<1e-8 and polygon(host).intersection(q).area>=min(q.area,polygon(host).area)*.999
        for other in kept[:i]:
            if d["z"]<other["Z"]-1e-7 and d["Z"]>other["z"]+1e-7:
                assert q.intersection(polygon(other)).area<1e-7
    shell=[p for p in parts if p["kind"]=="shell"]
    recipe["plan"]["parts"]=shell+new
    recipe["keys"]=sorted((p["module"],p["role"],-1) for p in recipe["plan"]["parts"])
    n=sum(len(p["triangles"]) for p in recipe["plan"]["parts"])
    if n>CAP[tier]:raise ValueError("Roof refinement cap")
    audit.update(details=kept,accessory_top_m=max([top]+[r["Z"] for r in kept]))
    return recipe,expected,n,audit
