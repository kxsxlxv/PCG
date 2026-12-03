"""A03 pilot03 research: aperture-first architecture; no native activation.
No optics, material patch, common exporter or invented observed parts.
"""
from copy import deepcopy
import json
import math
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from .occupied_bridge import make_recipe, encode, readback, TIERS
from .occupied_podium import prototype, face_tris, walls
from . import design
from pcg._grammar_bays import window_offsets

CAP={"Near":2200,"Lite":733,"Far":300}

def rect(face,u,U,d,D):
    a=face["start"];b=face["end"];L=face["length"]
    t=((b[0]-a[0])/L,(b[1]-a[1])/L);n=face["outward"]
    return Polygon([(a[0]+x*t[0]+y*n[0],a[1]+x*t[1]+y*n[1])
                    for x,y in ((u,d),(U,d),(U,D),(u,D))])

def solid(mid,role,shape,z,Z):
    shape=orient(shape,sign=1.)
    ts=face_tris(shape,z,False)+walls(shape,z,Z)+face_tris(shape,Z,True)
    # Concrete detail route uses actual metric planar UVs, no optical material.
    uv=[]
    for tri in ts:
        a,b,c=tri;u=[y-x for x,y in zip(a,b)];v=[y-x for x,y in zip(a,c)]
        n=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
        axes=[i for i in range(3) if i!=max(range(3),key=lambda j:abs(n[j]))]
        uv.append([tuple(p[i] for i in axes) for p in tri])
    return dict(module=mid,role=role,kind="detail",family="concrete",triangles=ts,uv=uv)

def make(case,frozen,tier,*,allow_unlisted=False):
    recipe,expected,shell_n=make_recipe(case,frozen,True,allow_unlisted=allow_unlisted)
    if tier not in CAP:raise ValueError("Invalid tier")
    plan=recipe["plan"];fs=plan["architecture"]["facades"]
    model=prototype(case);top=case["top_m"];split=model["split_m"];pitch=top/case["floors"]
    base=Polygon(model["base_rings"][0],model["base_rings"][1:])
    upper=Polygon(model["upper_rings"][0],model["upper_rings"][1:])
    terrace=base.difference(upper)
    assert terrace.union(upper).symmetric_difference(base).area<1e-6
    front=next(f for f in fs if any(o["role"]=="door" for o in f["openings"]))
    main=next(o for o in front["openings"] if o["role"]=="door")
    center=main["u"]+main["width"]*.5
    L=front["length"];glass=case["archetype"]==design.G
    # Retain all proven shell apertures. Add mall glazing only in legal
    # unoccupied bays on the main podium frontage, not service walls.
    if not glass:
        pr=front["profile"];w=pr["window_width"];spacing=pr["spacing"]
        centers=window_offsets(L,w,spacing,pr["margin"])
        for fl in range(*front["global_floor_interval"]):
            existing=[o for o in front["openings"] if o["floor"]==fl]
            for i,c in enumerate(centers):
                rel=abs(c-center)/max(L,1.)
                if rel>.32 or (.14<rel<.19):continue
                a,b=c-w*.5,c+w*.5
                if any(a<o["u"]+o["width"]+.055 and b>o["u"]-.055 for o in existing):continue
                op=dict(id=f'{front["id"]}:commercial:{fl}:{i}',role="window",floor=fl,
                        u=a,z=fl*pitch+pr["sill"],width=w,height=pr["window_height"],recess=.16)
                front["openings"].append(op);existing.append(op)
    aperture_intent=deepcopy(fs)
    obstacles=[Polygon(o["exterior"],o["holes"]) for o in case["obstacles"]]
    parts=[];records=[];occupied=[]
    def add(role,shape,z,Z,host,*,section,support,limit):
        if not shape.is_valid or shape.area<1e-6 or Z<=z or Z>limit+1e-7:
            return False
        if any(z<hi-1e-7 and Z>lo+1e-7 and shape.intersection(q).area>1e-7 for q,lo,hi in occupied):
            return False
        if host is not None and not host.buffer(1e-8).covers(shape):return False
        mid=f'{case["building_id"]}:detail:{section}:{role}:{len(parts)}'
        p=solid(mid,role,shape,z,Z)
        if shell_n+sum(len(v["triangles"]) for v in parts)+len(p["triangles"])>CAP[tier]:return False
        parts.append(p);occupied.append((shape,z,Z))
        records.append(dict(id=mid,role=role,section=section,support=support,z=z,Z=Z,
                            footprint=list(shape.exterior.coords)[:-1],holes=[list(h.coords)[:-1] for h in shape.interiors],area_m2=shape.area,
                            triangles=len(p["triangles"])))
        return True
    def facade_box(f,role,u,U,z,Z,d,*,support,limit=None):
        if not (.04<=u<U<=f["length"]-.04 and f["z"]<=z<Z<=f["Z"]+1e-8):return False
        if any(u<o["u"]+o["width"]+.025 and U>o["u"]-.025 and z<o["z"]+o["height"]+.025 and Z>o["z"]-.025 for o in f["openings"]):return False
        q=rect(f,u,U,0.,d)
        host=base if f["section"].endswith(":podium") else upper
        if q.intersection(host).area>1e-7 or any(q.intersection(o).area>1e-7 for o in obstacles):return False
        if f["section"].endswith(":upper") and not terrace.buffer(1e-8).covers(q):return False
        return add(role,q,z,Z,None,section=f["section"],support=support,limit=f["Z"] if limit is None else limit)
    # Ground-level opaque gaps, never delete/move/shrink an opening.
    def gaps(f,z,Z,lo,hi):
        blocks=sorted((max(lo,o["u"]-.035),min(hi,o["u"]+o["width"]+.035))
                      for o in f["openings"] if z<o["z"]+o["height"]+.025 and Z>o["z"]-.025
                      and o["u"]<hi and o["u"]+o["width"]>lo)
        pos=lo;out=[]
        for a,b in blocks:
            if a>pos:out.append((pos,a))
            pos=max(pos,b)
        if hi>pos:out.append((pos,hi))
        return [(a,b) for a,b in out if b-a>=.10]
    span=min(L-.24,12.0 if glass else 22.0)
    ground=[o for o in front["openings"] if o["floor"]==0]
    chosen=None
    for width,dep in ((span,1.85 if glass else 2.15),(min(span,10.5 if glass else 19.),1.65 if glass else 1.90),(main["width"]+.64,.85)):
        u=max(.12,center-width*.5);U=min(L-.12,center+width*.5)
        touching=[o for o in ground if o["u"]<U+.025 and o["u"]+o["width"]>u-.025]
        head=max(o["z"]+o["height"] for o in touching)+.075
        if facade_box(front,"canopy",u,U,head,min(head+.38,pitch-.06),dep,
                      support=front["id"]+":continuous_wall_anchor"):
            chosen=(u,U,head,dep);break
    if chosen is None:raise ValueError("No safe primary canopy")
    u,U,head,dep=chosen
    for sign in (-1,1):
        pool=gaps(front,0.,head,u+.04 if sign<0 else center,
                  center if sign<0 else U-.04)
        target=u+.2 if sign<0 else U-.2
        for a,b in sorted(pool,key=lambda ab:(abs(sum(ab)*.5-target),-(ab[1]-ab[0]))):
            c=(a+b)*.5;w=min(.72,b-a)
            if facade_box(front,"piers",c-w*.5,c+w*.5,0.,head,min(dep,.62),
                          support="ground+podium_wall+canopy"):
                break
    # Secondary facade accents fit existing solid gaps. Fewer in Lite.
    for f in fs:
        if f["courtyard"] or f["party"] or f["length"]<9:continue
        if sum(x*y for x,y in zip(f["outward"],front["outward"]))<=.70:continue
        if tier=="Far":continue
        n=min(5,max(1,int(f["length"]/11.))) if tier=="Near" else min(2,max(1,int(f["length"]/22.)))
        for i in range(1,n+1):
            target=f["length"]*i/(n+1)
            pool=gaps(f,f["z"]+.02,f["Z"]-.10,.12,f["length"]-.12)
            for a,b in sorted(pool,key=lambda ab:abs(sum(ab)*.5-target)):
                if b-a<.32:continue
                w=min(.52,b-a);c=min(max(target,a+w*.5),b-w*.5)
                if f is front and c-w*.5<U+.03 and c+w*.5>u-.03:continue
                if facade_box(f,"piers",c-w*.5,c+w*.5,f["z"]+.02,f["Z"]-.10,.24,
                              support=f["id"]+":wall_anchor"):break
    assert fs==aperture_intent,"Accessory placement changed aperture intent"
    # Coping is continuous inward ring, not an array of disconnected boxes.
    # Podium roof is explicitly non-accessible. No upper-level access doors.
    for section,poly,z in (("upper",upper,top),("podium",base,split)):
        if not glass and tier=="Far":
            candidates=[f for f in fs if f["section"].endswith(":"+section) and not f["courtyard"] and f["length"]>1.]
            f=max(candidates,key=lambda f:(sum(x*y for x,y in zip(f["outward"],front["outward"])),f["length"]))
            q=rect(f,.10,f["length"]-.10,-.18,0.)
            host=upper if section=="upper" else terrace
            add("parapet",q,z,z+.28,host,section=section,support="exact_exposed_roof",
                limit=top+.32 if section=="upper" else top)
            continue
        if not glass and tier=="Lite" and section=="podium":continue
        if z==top and case["observed_height"]:continue
        inner=poly.buffer(-.20,join_style=2)
        if inner.geom_type!="Polygon" or not inner.is_valid:continue
        strip=poly.difference(inner)
        if strip.geom_type!="Polygon" or not strip.is_valid:continue
        host=upper if section=="upper" else terrace
        # A low nonwalkable coping; permitted inferred top allowance .32 m.
        add("parapet",strip,z,z+.28,host,section=section,support="exact_exposed_roof",
            limit=top+.32 if section=="upper" else top)
    # Supported opaque roof plant on the upper roof; omit for Far.
    if tier!="Far" and not case["observed_height"]:
        a,b=max(zip(model["upper_rings"][0],model["upper_rings"][0][1:]+model["upper_rings"][0][:1]),key=lambda e:math.dist(*e))
        le=math.dist(a,b);tx,ty=(b[0]-a[0])/le,(b[1]-a[1])/le
        p=upper.representative_point()
        for i,offset in enumerate((-3.,3.) if tier=="Near" else (-3.,)):
            x,y=p.x+tx*offset,p.y+ty*offset
            w,d=(3.6,1.8) if i==0 else (2.1,1.4)
            q=Polygon([(x+tx*u-ty*v,y+ty*u+tx*v) for u,v in
                       ((-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2))])
            if not upper.buffer(-.35).covers(q):continue
            add("equipment",q,top,top+(.95 if i==0 else .70),upper,
                section="upper",support="exact_upper_roof",limit=top+1.115)
    # Aperture proof: no invalid global floors, no overlapped rectangles,
    # no upper access and exactly one original ground door.
    from shapely.geometry import box
    for f in fs:
        apertures=[]
        for o in f["openings"]:
            q=box(o["u"],o["z"],o["u"]+o["width"],o["z"]+o["height"])
            assert box(0,f["z"],f["length"],f["Z"]).buffer(1e-8).covers(q)
            assert f["global_floor_interval"][0]<=o["floor"]<f["global_floor_interval"][1]
            assert o["z"]>=o["floor"]*pitch-1e-8 and o["z"]+o["height"]<=(o["floor"]+1)*pitch+1e-8
            assert not any(q.intersection(p).area>1e-8 for p in apertures)
            apertures.append(q)
    assert [o for f in fs for o in f["openings"] if o["role"]=="door"]==[main]
    plan["parts"]+=parts
    recipe["keys"]=sorted((p["module"],p["role"],-1) for p in plan["parts"])
    n=shell_n+sum(len(p["triangles"]) for p in parts)
    assert n<=CAP[tier]
    return recipe,expected,n,dict(shell_triangles=shell_n,details=records,roof_union_error_m2=0.,
         occupied_top_m=top,accessory_top_m=max([top]+[r["Z"] for r in records]),nonwalkable=True,
         aperture_area_m2=sum(o["width"]*o["height"] for f in fs for o in f["openings"] if o["role"]=="window"),
         section_aperture_area_m2={s:sum(o["width"]*o["height"] for f in fs if f["section"]==s for o in f["openings"] if o["role"]=="window") for s in sorted({f["section"] for f in fs})},
         section_openings={s:sum(len(f["openings"]) for f in fs if f["section"]==s) for s in sorted({f["section"] for f in fs})})

def cook_details(case,frozen,out):
    out.mkdir(parents=True,exist_ok=False)
    report={}
    for tier in TIERS:
        recipe,expected,n,audit=make(case,frozen,tier)
        blob=encode(recipe);row=readback(blob,recipe,expected,n);row.update(audit)
        suffix="" if tier=="Near" else "-"+tier
        (out/(tier+".pcgm")).write_bytes(blob)
        (out/("semantic-input"+suffix+".json")).write_text(json.dumps(recipe,indent=2,allow_nan=False),encoding="utf-8")
        report[tier]=row
        if tier=="Near":
            p=dict(case,archetype_lane="retail",roof_actual="flat",facades=recipe["plan"]["architecture"]["facades"],
                   floor_levels=recipe["plan"]["architecture"]["floor_levels"],occupied_research=True)
            (out/"plan.json").write_text(json.dumps(p,indent=2,allow_nan=False),encoding="utf-8")
    (out/"mesh-report.json").write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
    return report
