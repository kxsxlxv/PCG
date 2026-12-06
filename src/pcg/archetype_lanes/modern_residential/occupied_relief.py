"""A01 V7.1 research: section-aware opaque relief, not activated in pilot/export.

Continuous assemblies are selected atomically; all coordinates are metres.
Existing apertures and shell are immutable. Cost assumes closed 12-triangle boxes.
"""
from collections import defaultdict
import math
from shapely.geometry import Polygon
from .occupied_export import canonical, BUDGETS, require

EPS=1e-7
COST=12

def design(spec, c=None, *, balcony_compatible=False):
    c=canonical(spec) if c is None else c
    sections={s["id"]:s for s in c["sections"]}
    plates={k:Polygon(s["exterior"],s["holes"]) for k,s in sections.items()}
    obstacles=[Polygon(o["exterior"],o.get("holes",[])) for o in spec["obstacles"]]
    groups=defaultdict(list)
    accepted=[]
    levels=c["floor_levels"]
    base,upper=c["sections"]
    terrace=plates[base["id"]].difference(plates[upper["id"]])
    landings=[Polygon(a["landing"]) for a in c["accesses"]]
    dependencies={}
    def add(f,u,U,z,Z,d,kind,assembly):
        lo,hi=f["z_interval"]
        if not (.045<=u<U<=f["length"]-.045 and U-u>=.09 and
                lo+.05<=z<Z<=hi-.025 and Z-z>=.05 and d>0):
            return False
        if f["section"]==upper["id"] and z<lo+1.25:
            return False
        if any(min(U,o["u"]+o["width"])+.025>max(u,o["u"]) and
               min(Z,o["z"]+o["height"])+.025>max(z,o["z"]) for o in f["openings"]):
            return False
        x,y=f["start"];nx,ny=f["outward"];tx,ty=-ny,nx
        def at(a,b):return (x+tx*a+nx*b,y+ty*a+ny*b)
        shape=Polygon([at(u,0),at(U,0),at(U,d),at(u,d)])
        if not shape.is_valid or shape.intersection(plates[f["section"]]).area>EPS:
            return False
        if any(shape.intersection(o).area>EPS for o in obstacles):
            return False
        if f["section"]==upper["id"] and (not terrace.buffer(EPS).covers(shape) or
                shape.distance(plates[base["id"]].boundary)<.10):
            return False
        if f["section"]==upper["id"] and z<lo+2.25 and any(shape.intersection(p).area>EPS for p in landings):
            return False
        if any(min(Z,r["Z"])-max(z,r["z"])>EPS and shape.intersection(q).area>EPS
               for r,q in accepted):
            return False
        row=dict(id=f'{f["id"]}:{kind}:{len(accepted)}',facade=f["id"],
            section=f["section"],u=u,U=U,z=z,Z=Z,depth=d,kind=kind,
            assembly=assembly,polygon=list(shape.exterior.coords)[:-1],triangles=COST)
        accepted.append((row,shape));groups[assembly].append(row)
        return True
    # Prefer broad elevations of each occupied section; do not generate
    # a belt across an unsupported GIS corner or conceal a window.
    for sec in c["sections"]:
        faces=sorted((f for f in c["facades"] if f["section"]==sec["id"]
                      and not f["party"] and not f["courtyard"] and f["length"]>=4.5),
                     key=lambda f:(-f["length"],f["id"]))
        start,end=sec["floor_start"],sec["floor_end"]
        for rank,f in enumerate(faces):
            # Thin floor-edge ribbons vs larger multi-storey frame bands.
            ribbon=spec["archetype"]=="horizontal_terraces"
            cuts=list(range(start+1,end)) if ribbon else sorted({start+(end-start)//3,start+2*(end-start)//3})
            cuts=[k for k in cuts if start<k<end]
            # One complete vertical series per elevation, selected atomically.
            key=f'10:{sec["floor_start"]:03d}:{rank:03d}:bands'
            checkpoint=len(accepted)
            for k in cuts:
                z=levels[k]-(.34 if balcony_compatible else .115)
                if not add(f,.055,f["length"]-.055,z,z+(.14 if balcony_compatible else .09),(.35 if ribbon else .45) if balcony_compatible else (.28 if ribbon else .38),"band",key):
                    # Never leave random missing intermediate floors in a run.
                    del accepted[checkpoint:];groups.pop(key,None);break
            if ribbon or not cuts or key not in groups:
                continue
            # Vertical frame piers between real opening rectangles, segmented
            # by the horizontal members; all segments of a pier are atomic.
            band_key=key
            windows=[o for o in f["openings"] if o["role"]=="window"]
            starts=sorted({round(o["u"],5) for o in windows})
            for col,u in enumerate(starts[::3][:5]):
                a,b=max(.055,u-.32),u-.095
                if b-a<.09:continue
                breaks=[(levels[k]-(.34 if balcony_compatible else .115),levels[k]-(.20 if balcony_compatible else .025)) for k in cuts]
                cursor=sec["z0"]+(1.30 if sec is upper else .12)
                spans=[]
                for l,h in breaks:
                    if l>cursor+.06:spans.append((cursor,l))
                    cursor=max(cursor,h)
                if sec["z1"]-.08>cursor+.06:spans.append((cursor,sec["z1"]-.08))
                key=f'20:{sec["floor_start"]:03d}:{rank:03d}:pier:{col:03d}'
                checkpoint=len(accepted)
                for lo,hi in spans:
                    if not add(f,a,b,lo,hi,.34,"pier",key):
                        del accepted[checkpoint:];groups.pop(key,None);break
                if key in groups:dependencies[key]=band_key
    return dict(groups=dict(sorted(groups.items())),dependencies=dependencies,base_cost={
        "Near":c["audit"]["shell_triangles"]+2*len(c["guards"]),
        "Lite":c["audit"]["shell_triangles"]+2*len(c["guards"]),
        "Far":c["audit"]["shell_triangles"]})

def allocate(study):
    result={}
    # Reserve the exact same shell and terrace guard at both tiers.
    # Select Lite first so Near is guaranteed to retain its complete groups.
    kept=[]
    for tier in ("Lite","Near","Far"):
        base=study["base_cost"][tier]
        keys=list(kept) if tier=="Near" else []
        cost=base+sum(COST*len(study["groups"][k]) for k in keys)
        if tier!="Far":
            for k,rows in study["groups"].items():
                n=COST*len(rows)
                if k not in keys and cost+n<=BUDGETS[tier] and (k not in study["dependencies"] or study["dependencies"][k] in keys):
                    keys.append(k);cost+=n
        require(cost<=BUDGETS[tier],"relief budget")
        result[tier]=dict(triangles=cost,groups=keys,parts=sum(len(study["groups"][k]) for k in keys))
        if tier=="Lite":kept=keys
    return result
