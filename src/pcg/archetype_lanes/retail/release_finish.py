"""Final release candidate: physical painted fascia on aperture-free facade bands.

Uses the existing concrete surface, belt role and painted_trim family
(PCS1 class 5 kind 2). No private tags, optical changes or shader patch.
"""
import math
from copy import deepcopy
from shapely.geometry import Polygon
from .release_roof import make as roof_make,polygon
from .occupied_aperture_first import rect,solid,CAP
from .occupied_podium import prototype

def complement(lo,hi,blocked):
    pos=lo;out=[]
    for a,b in sorted((max(lo,a),min(hi,b)) for a,b in blocked if b>lo and a<hi):
        if b<=a:continue
        if a>pos:out.append((pos,a))
        pos=max(pos,b)
    if pos<hi:out.append((pos,hi))
    return out

def make(case,frozen,tier,*,allow_unlisted=False):
    recipe,expected,n,audit=roof_make(case,frozen,tier,allow_unlisted=allow_unlisted)
    plan=recipe["plan"];fs=plan["architecture"]["facades"]
    model=prototype(case)
    base=Polygon(model["base_rings"][0],model["base_rings"][1:])
    upper=Polygon(model["upper_rings"][0],model["upper_rings"][1:])
    terrace=base.difference(upper)
    glass=case["archetype"]=="glass_shopping_centre"
    details=deepcopy(audit["details"])
    # Glass Lite: retire small secondary piers to fund readable macro finish.
    if tier=="Lite" and glass:
        drop={d["id"] for d in details if d["role"]=="piers" and d["support"].endswith(":wall_anchor")}
        plan["parts"]=[p for p in plan["parts"] if p["module"] not in drop]
        details=[d for d in details if d["id"] not in drop]
    obstacles=[Polygon(o["exterior"],o["holes"]) for o in case["obstacles"]]
    front=next(f for f in fs if any(o["role"]=="door" for o in f["openings"]))
    upper_front=max((f for f in fs if f["section"].endswith(":upper") and not f["courtyard"] and f["length"]>2.),
        key=lambda f:(sum(a*b for a,b in zip(f["outward"],front["outward"])),f["length"]))
    faces=[front,upper_front]
    if tier=="Near":
        # One additional exposed lateral face per section if broad enough.
        for anchor in (front,upper_front):
            candidates=[f for f in fs if f["section"]==anchor["section"] and f is not anchor and not f["courtyard"]
                and not f["party"] and f["length"]>=8 and abs(sum(a*b for a,b in zip(f["outward"],anchor["outward"])))<.35]
            if candidates:faces.append(max(candidates,key=lambda f:(f["length"],f["id"])))
    count=0;area=0.;coverage={}
    for f in faces:
        L=f["length"]
        if f["party"] or f["courtyard"] or L<3.:continue
        # A continuous opaque Z interval across this real facade, with metric
        # clearance from every original window and door on every floor.
        vertical=complement(f["z"]+.10,f["Z"]-.10,
                    [(o["z"]-.075,o["z"]+o["height"]+.075) for o in f["openings"]])
        vertical=[(a,b) for a,b in vertical if b-a>=.24]
        if not vertical:continue
        # Crown/spandrel first for glass, broad lower upper-storey fascia
        # for the mall. All tiers select the same first band per public face.
        ranked=sorted(enumerate(vertical),key=lambda ib:
            (-(ib[1][1]) if glass or f is front else -(ib[1][1]-ib[1][0]),ib[0]))
        allowed=5 if tier=="Near" else (2 if tier=="Lite" and not glass else 1)
        added_on_face=0
        for band_index,(z,Z) in ranked:
            height=min(Z-z,.70 if glass else 1.10)
            if glass or f is front:z=Z-height
            else:z=z+(Z-z-height)*.5;Z=z+height
            if glass or f is front:Z=z+height
            depth=.075
            full=rect(f,.09,L-.09,0.,depth)
            a=f["start"];b=f["end"];t=((b[0]-a[0])/L,(b[1]-a[1])/L)
            blocked=[]
            def block(poly):
                hit=poly.intersection(full)
                if hit.area<=1e-8:return
                from shapely import get_coordinates
                uv=[(x-a[0])*t[0]+(y-a[1])*t[1] for x,y in get_coordinates(hit)]
                if uv:blocked.append((min(uv)-.055,max(uv)+.055))
            for d in details:
                if z<d["Z"]-1e-7 and Z>d["z"]+1e-7:block(polygon(d))
            for q in obstacles:block(q)
            spans=complement(.09,L-.09,blocked)
            spans=sorted([(u,U) for u,U in spans if U-u>=2.0],key=lambda x:(-(x[1]-x[0]),x[0]))
            for segment,(u,U) in enumerate(spans[:(2 if tier=="Near" else 1)]):
                q=rect(f,u,U,0.,depth)
                host=upper if f["section"].endswith(":upper") else base
                if q.intersection(host).area>1e-7:continue
                if host is upper and not terrace.buffer(1e-8).covers(q):continue
                if any(q.intersection(x).area>1e-7 for x in obstacles):continue
                if any(z<d["Z"]-1e-7 and Z>d["z"]+1e-7 and q.intersection(polygon(d)).area>1e-7 for d in details):continue
                if any(u<o["u"]+o["width"]+.025 and U>o["u"]-.025 and z<o["z"]+o["height"]+.025 and Z>o["z"]-.025 for o in f["openings"]):
                    raise ValueError("Opaque fascia intersects canonical aperture")
                mid=f'{f["id"]}:belt:release:{band_index}:{segment}'
                p=solid(mid,"belt",q,z,Z);p["family"]="painted_trim"
                cap=min(CAP[tier],260 if tier=="Far" else CAP[tier])
                if sum(len(x["triangles"]) for x in plan["parts"])+len(p["triangles"])>cap:continue
                plan["parts"].append(p)
                details.append(dict(id=mid,role="belt",family="painted_trim",section=f["section"],
                    support=f["id"]+":continuous_wall_anchor",facade=f["id"],u=u,U=U,z=z,Z=Z,
                    footprint=list(q.exterior.coords)[:-1],holes=[],area_m2=q.area,triangles=len(p["triangles"])))
                count+=1;added_on_face+=1;area+=(U-u)*(Z-z)
                coverage[f["section"]]=coverage.get(f["section"],0)+(U-u)*(Z-z)
            if added_on_face>=allowed:break
    if not all(coverage.get(f["section"],0)>0 for f in (front,upper_front)):
        raise ValueError("No safe macro fascia for both occupied sections")
    plan["parts"]=list(plan["parts"])
    recipe["keys"]=sorted((p["module"],p["role"],-1) for p in plan["parts"])
    n=sum(len(p["triangles"]) for p in plan["parts"])
    assert n<=CAP[tier] and len(recipe["keys"])==len(set(recipe["keys"]))
    audit.update(details=details,opaque_fascia_count=count,opaque_fascia_area_m2=area,
        opaque_fascia_section_area_m2=coverage,
        accessory_top_m=max([case["top_m"]]+[d["Z"] for d in details]))
    return recipe,expected,n,audit
