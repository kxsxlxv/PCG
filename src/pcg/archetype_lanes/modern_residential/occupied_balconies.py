"""A01 V7.2 isolated balcony feasibility and actual existing-ABI emission.

No V7.1 relief stacking, no native activation. Every retained balcony has
one real section-local aperture converted to a door and a three-sided guard.
Geometric cantilever contact is not structural engineering certification.
"""
from collections import defaultdict
from copy import deepcopy
import math
import numpy as np
from shapely.geometry import Polygon
from .occupied_export import canonical,tier_recipe,encode,roundtrip,require,BUDGETS,TIERS
from .occupied_relief_export import solid

COST=18
DEPTH=1.20
GUARD=1.10
EPS=1e-7

def study(spec,c, *, full=False):
    sections={s["id"]:s for s in c["sections"]}
    plates={k:Polygon(s["exterior"],s["holes"]) for k,s in sections.items()}
    lower,upper=c["sections"]
    terrace=plates[lower["id"]].difference(plates[upper["id"]])
    obstacles=[Polygon(o["exterior"],o.get("holes",[])) for o in spec["obstacles"]]
    levels=c["floor_levels"]
    accepted=[];groups={}
    ribbon=spec["archetype"]=="horizontal_terraces"
    for sec in c["sections"]:
        faces=sorted((f for f in c["facades"] if f["section"]==sec["id"]
                      and not f["party"] and not f["courtyard"] and f["length"]>=4.5),
                     key=lambda f:(-f["length"],f["id"]))
        for rank,f in enumerate(faces):
            by_floor=defaultdict(list)
            for o in f["openings"]:
                if o["role"]=="window" and o["floor"]>sec["floor_start"]:
                    by_floor[o["floor"]].append(o)
            for ops in by_floor.values():ops.sort(key=lambda o:o["u"])
            floors=list(range(sec["floor_start"]+1,sec["floor_end"]))
            if not floors or any(not by_floor[k] for k in floors):continue
            columns=min(len(by_floor[k]) for k in floors)
            stride=3 if ribbon else 2
            for col in range(0,columns,stride):
                if ribbon and col+1>=columns:continue
                span=3 if ribbon else 2 if full and spec["archetype"]=="stacked_frame" else 1
                if span>1 and col+1>=columns:continue
                choices={k:by_floor[k][col:min(columns,col+span)] for k in floors}
                u=min(o["u"] for ops in choices.values() for o in ops)-.18
                U=max(o["u"]+o["width"] for ops in choices.values() for o in ops)+.18
                if not (.08<=u<U<=f["length"]-.08):continue
                x,y=f["start"];nx,ny=f["outward"];tx,ty=-ny,nx
                def at(a,d):return (x+tx*a+nx*d,y+ty*a+ny*d)
                poly=Polygon([at(u,0),at(U,0),at(U,DEPTH),at(u,DEPTH)])
                if not poly.is_valid or poly.intersection(plates[sec["id"]]).area>EPS:continue
                if any(poly.intersection(o).area>EPS for o in obstacles):continue
                if sec["id"]==upper["id"] and (not terrace.buffer(EPS).covers(poly) or
                        poly.distance(plates[lower["id"]].boundary)<.10):continue
                runs=[];run=[]
                for k in floors:
                    ops=choices[k];o=ops[len(ops)//2]
                    z=levels[k]+.04;Z=z+GUARD
                    bottom=z-.18;top=o["z"]+o["height"]
                    door=dict(o,role="balcony_door",z=z,height=top-z)
                    valid=(o["width"]>=.78 and top-z>=1.90 and bottom>=sec["z0"] and
                           Z<=levels[k+1]-.12 and top<=levels[k+1] and u+.10<=o["u"] and
                           o["u"]+o["width"]<=U-.10)
                    valid=valid and not any(q["id"]!=o["id"] and
                          min(door["u"]+door["width"],q["u"]+q["width"])-max(door["u"],q["u"])>EPS and
                          min(top,q["z"]+q["height"])-max(z,q["z"])>EPS for q in f["openings"])
                    valid=valid and not any(min(Z,r["guard_top"])-max(bottom,r["z"])>EPS and
                                              poly.intersection(p).area>EPS for r,p in accepted)
                    if not valid:
                        if run:runs.append(run);run=[]
                        continue
                    aid=f'{f["id"]}:balcony:{col}:{k}'
                    run.append(dict(id=aid,facade=f["id"],section=sec["id"],floor=k,
                                    u=u,U=U,z=bottom,Z=z,guard_top=Z,door=door,source=o["id"],
                                    polygon=list(poly.exterior.coords)[:-1]))
                if run:runs.append(run)
                if not runs:continue
                run=max(runs,key=lambda r:(len(r),-r[0]["floor"]))
                if len(run)<2:continue
                key=f'{sec["floor_start"]:03d}:{rank:03d}:{col:03d}'
                groups[key]=run
                accepted.extend((r,poly) for r in run)
                # One coherent column/gallery on each elevation before any
                # second row. Avoid covering every facade with identical decks.
                if not full:break
    return dict(groups=dict(sorted(groups.items())),base={
        "Near":c["audit"]["shell_triangles"]+2*len(c["guards"]),
        "Lite":c["audit"]["shell_triangles"]+2*len(c["guards"]),
        "Far":c["audit"]["shell_triangles"]})

def allocate(s):
    out={};kept=[]
    for tier in ("Lite","Near","Far"):
        keys=list(kept) if tier=="Near" else []
        cost=s["base"][tier]+COST*sum(len(s["groups"][k]) for k in keys)
        if tier!="Far":
            for k,rows in s["groups"].items():
                n=COST*len(rows)
                if k not in keys and cost+n<=BUDGETS[tier]:
                    keys.append(k);cost+=n
        require(cost<=BUDGETS[tier],"balcony budget")
        out[tier]=dict(groups=keys,triangles=cost)
        if tier=="Lite":kept=keys
    return out

def parts(row):
    # Slab and guard use existing material routing. No glass/shader change.
    slab=solid(dict(row,assembly=row["id"]))
    slab.update(role="slab",family="concrete")
    result=[slab]
    p=row["polygon"]
    # Ordered CCW or CW as constructed: [host-left,host-right,outer-right,outer-left].
    for j,(a,b) in enumerate(((p[1],p[2]),(p[2],p[3]),(p[3],p[0]))):
        L=math.dist(a,b);z=row["Z"];Z=row["guard_top"]
        v=np.asarray([(*a,z),(*b,z),(*b,Z),(*a,Z)],dtype="<f4").astype(float).tolist()
        result.append(dict(module=f'{row["id"]}:guard:{j}',role="cutout_balcony",
            kind="balcony_guard_card",family="painted_rail",
            triangles=[[v[0],v[1],v[2]],[v[0],v[2],v[3]]],
            uv=[[(0,0),(L,0),(L,1)],[(0,0),(L,1),(0,1)]]))
    return result

def recipes(spec):
    c=canonical(spec);s=study(spec,c);lod=allocate(s);out={}
    for tier in TIERS:
        r=tier_recipe(spec,c,tier);original=encode(r)[0]
        rows=[row for key in lod[tier]["groups"] for row in s["groups"][key]]
        door={row["source"]:row["door"] for row in rows}
        require(len(door)==len(rows),"duplicate balcony door")
        for f in r["plan"]["architecture"]["facades"]:
            f["openings"]=[deepcopy(door.get(o["id"],o)) for o in f["openings"]]
        extra=[part for row in rows for part in parts(row)]
        r["plan"]["parts"].extend(extra)
        r["keys"]=sorted(tuple(k) for k in r["keys"]+[(p["module"],p["role"],-1) for p in extra])
        require(len(r["keys"])==len(set(r["keys"])),"duplicate balcony key")
        blob,_=encode(r);a=roundtrip(blob,r)
        require(a["triangles"]==lod[tier]["triangles"],"actual balcony triangle cost")
        if tier=="Far":require(blob==original,"Far geometry drift")
        out[tier]=dict(recipe=r,blob=blob,audit=a,rows=rows)
    return out
