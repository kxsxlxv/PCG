"""A03 pilot02: section-aware opaque architecture on the proven occupied shell.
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

def make(case,frozen,tier):
    recipe,expected,shell_n=make_recipe(case,frozen,True)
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
                            footprint=list(shape.exterior.coords)[:-1],area_m2=shape.area,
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
    # Primary entrance composition: reserve two opaque structural bays beside
    # the door. Their geometry stays separate from every retained aperture.
    # Wider podium retail frontage, less repetitive upper office-like rhythm.
    span=min(L-.24,10.5 if glass else 19.0)
    u=max(.12,center-span*.5);U=min(L-.12,center+span*.5)
    ground=[o for o in front["openings"] if o["floor"]==0]
    touching=[o for o in ground if o["u"]<U+.025 and o["u"]+o["width"]>u-.025]
    head=max(o["z"]+o["height"] for o in touching)+.075
    depth=1.65 if glass else 1.90
    # Cantilever attached along its full rear edge, no free-floating canopy.
    # Only existing concrete canopy role, no transparent proxy.
    if not facade_box(front,"canopy",u,U,head,min(head+.30,pitch-.06),depth,
                      support=front["id"]+":continuous_wall_anchor"):
        u=max(.12,main["u"]-.32);U=min(L-.12,main["u"]+main["width"]+.32)
        touching=[o for o in ground if o["u"]<U+.025 and o["u"]+o["width"]>u-.025]
        head=max(o["z"]+o["height"] for o in touching)+.075
        if not facade_box(front,"canopy",u,U,head,min(head+.22,pitch-.06),.85,
                          support=front["id"]+":continuous_wall_anchor"):
            raise ValueError("No safe primary canopy")
    # Full-height opaque portal pylons are made possible by grouping the
    # window layout around the entry. Remove only intersecting windows;
    # the existing door and all floor/storey constraints are preserved.
    for sign in (-1,1):
        a,b=(u+.08,u+.70) if sign<0 else (U-.70,U-.08)
        old=front["openings"]
        front["openings"]=[o for o in old if o["role"]=="door" or not
            (o["u"]<b+.025 and o["u"]+o["width"]>a-.025)]
        if not facade_box(front,"pilaster",a,b,0.,head,.48,support="ground+podium_wall"):
            front["openings"]=old
    # Large scale vertical bays on long public walls. Keep all tiers' primary
    # architectural rhythm; secondary pilasters may disappear in Far.
    for f in fs:
        if f["courtyard"] or f["party"] or f["length"]<9:continue
        is_upper=f["section"].endswith(":upper")
        facing=sum(x*y for x,y in zip(f["outward"],front["outward"]))>.70
        if not facing:continue
        # Deliberately grouped upper glazing on the glass centre, broader
        # clerestory bays separated by opaque piers on the long mall.
        if is_upper:
            pr=dict(f["profile"]);w=3.0 if glass else 2.85
            spacing=3.55 if glass else 4.65
            sill=.38 if glass else pitch*.55
            h=pitch-1.10 if glass else pitch*.28
            from pcg._grammar_bays import window_offsets
            pr.update(window_width=w,spacing=spacing,margin=.55,sill=sill,window_height=h)
            f["profile"]=pr
            f["openings"]=[dict(id=f'{f["id"]}:group:{fl}:{i}',role="window",floor=fl,
              u=c-w*.5,z=fl*pitch+sill,width=w,height=h,recess=.16)
              for fl in range(*f["global_floor_interval"])
              for i,c in enumerate(window_offsets(f["length"],w,spacing,.55))
              if i%4!=3]
        if tier=="Far":continue
        n=min(5,max(1,int(f["length"]/11.)))
        for i in range(1,n+1):
            c=f["length"]*i/(n+1);a,b=c-.24,c+.24
            if f is front and a<U+.03 and b>u-.03:continue
            old=f["openings"]
            f["openings"]=[o for o in old if o["role"]=="door" or not
                (o["u"]<b+.025 and o["u"]+o["width"]>a-.025)]
            if not facade_box(f,"pilaster",a,b,f["z"]+.02,f["Z"]-.10,.24,
                              support=f["id"]+":wall_anchor"):
                f["openings"]=old
    # Coping is continuous inward ring, not an array of disconnected boxes.
    # Podium roof is explicitly non-accessible. No upper-level access doors.
    for section,poly,z in (("upper",upper,top),("podium",base,split)):
        if tier=="Far" and not glass:continue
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
        for i,offset in enumerate((-3.,3.)):
            x,y=p.x+tx*offset,p.y+ty*offset
            w,d=(3.6,1.8) if i==0 else (2.1,1.4)
            q=Polygon([(x+tx*u-ty*v,y+ty*u+tx*v) for u,v in
                       ((-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2))])
            if not upper.buffer(-.35).covers(q):continue
            add("vent_metal",q,top,top+(.95 if i==0 else .70),upper,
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
