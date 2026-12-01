"""Pilot02: section-aware architecture over exact pilot01 shell.
No aperture deletion, elevated doors, optical patch or new ABI.
Every solid is individually closed, anchored, clearance-tested and bounded.
"""
import copy
import math
import json
from pathlib import Path
from shapely.geometry import Polygon, Point, box
from shapely.ops import unary_union
from pcg.footprint import Footprint
from pcg.massing import _flat
from .occupied_bridge import make_recipe,require_case,part,encode,readback,TIERS
from pcg._grammar_bays import window_offsets

BUDGET={"Near":2200,"Lite":733,"Far":300}
def rect(o):return box(o["u"],o["z"],o["u"]+o["width"],o["z"]+o["height"])

def articulate(recipe):
    fs=recipe["plan"]["architecture"]["facades"]
    levels=recipe["plan"]["architecture"]["floor_levels"]
    for f in fs:
        first,last=f["global_floor_interval"]
        centers=window_offsets(f["length"],f["profile"]["window_width"],f["profile"]["spacing"],f["profile"]["margin"])
        prev=copy.deepcopy(f["openings"])
        for o in f["openings"]:
            if o["role"]!="window":continue
            u=o["u"];z=o["z"];w=o["width"];h=o["height"];floor=o["floor"]
            pitch=levels[floor+1]-levels[floor]
            bay=min(range(len(centers)),key=lambda i:abs(centers[i]-(u+w/2)))
            if first==0:
                # Taller podium glazing, keep exact center and original bay assignment.
                z=max(levels[floor]+.12,z-.16)
                h=min(levels[floor+1]-.36,z+h+.22)-z
            else:
                # Repeated wide opaque axes without deleting an entire bay.
                if (bay+1)%5==0 and 0<bay<len(centers)-1:
                    width=max(.52,w*.70);u+=(w-width)/2;w=width
                if floor==last-1:
                    h=min(h,levels[floor+1]-.40-z)
            q=dict(o,u=u,z=z,width=w,height=h)
            if w<=.45 or h<=.65:continue
            bounds=box(0,levels[floor],f["length"],levels[floor+1])
            if not bounds.buffer(1e-8).covers(rect(q)):continue
            if any(rect(q).intersection(rect(k)).area>1e-8 for k in f["openings"] if k["id"]!=o["id"]):continue
            o.update(q)
        if [o["id"] for o in prev]!=[o["id"] for o in f["openings"]]:raise ValueError("Aperture deletion")

def prism(mid,role,poly,z,Z,family):
    if not poly.is_valid or poly.geom_type!="Polygon" or poly.area<=1e-6 or Z-z<=.025:
        raise ValueError("Invalid architectural solid")
    fp=Footprint(mid,list(poly.exterior.coords)[:-1],[list(h.coords)[:-1] for h in poly.interiors])
    shell=_flat(fp,Z-z)
    verts=[(x,y,z+h) for x,y,h in shell.vertices]
    ts=[tuple(verts[j] for j in ids) for _,ids in shell.triangles()]
    result=part(mid,role,ts)
    result.update(kind="detail",family=family)
    return result

def details(case,recipe,model,release=False):
    sections=model["section_records"];top=case["top_m"];bid=case["building_id"]
    polygons={s["id"]:Polygon(s["exterior"],s["holes"]) for s in sections}
    added=[];solids=[];groups=[]
    obstacles=[Polygon(o["exterior"],o.get("holes",())) for o in case.get("obstacles",())] if release else []
    if any(not q.is_valid for q in obstacles):raise ValueError("Invalid neighboring footprint")
    def overlaps(poly,z,Z):
        return any(min(Z,b)-max(z,a)>1e-5 and poly.intersection(p).area>1e-7 for p,a,b in solids)
    def commit(poly,z,Z,role,family,priority,anchor):
        if z<0 or Z>top or overlaps(poly,z,Z):return False
        if release and any(poly.intersection(q).area>1e-7 for q in obstacles):return False
        mid=f"{bid}:p02:{role}:{len(added)}"
        try:q=prism(mid,role,poly,z,Z,family)
        except ValueError:return False
        added.append(q);solids.append((poly,z,Z));groups.append(dict(module=mid,role=role,priority=priority,
          z=z,Z=Z,anchor=anchor,triangles=len(q["triangles"])))
        return True
    def facade(f,u,U,z,Z,d,role,priority,family="painted_trim"):
        if f["party"] or f["courtyard"] or not .07<=u<U<=f["length"]-.07 or not f["z"]<=z<Z<=f["Z"]:return False
        if any(rect(o).buffer(.035).intersects(box(u,z,U,Z)) for o in f["openings"]):return False
        x,y=f["start"];nx,ny=f["outward"];tx,ty=-ny,nx
        xy=lambda a,b:(x+tx*a+nx*b,y+ty*a+ny*b)
        # 2 cm penetration only for positive attachment; projected exterior
        # must not cross another portion of any occupied section.
        poly=Polygon([xy(u,-.02),xy(U,-.02),xy(U,d),xy(u,d)])
        outside=Polygon([xy(u,.002),xy(U,.002),xy(U,d),xy(u,d)])
        for s in sections:
            if min(Z,s["z_max"])-max(z,s["z_min"])>1e-5 and outside.intersection(polygons[s["id"]]).area>1e-7:return False
        # A horizontal attachment is anchored along its entire host span;
        # entrance piers extend from actual z=0, never unsupported free solids.
        return commit(poly,z,Z,role,family,priority,dict(facade=f["id"],section=f["section"],u=u,U=U,
                                                       embed_m=.02,grounded=z==0.))
    fs=recipe["plan"]["architecture"]["facades"]
    entry=[(f,o) for f in fs for o in f["openings"] if o["role"]=="door"]
    if len(entry)!=1:raise ValueError("Entrance count")
    f,door=entry[0];z=door["z"]+door["height"]+.045
    for extra,depth in ([(.55,1.65),(.32,1.45),(.12,1.25),(0.,.85)] if release else [(x,1.25) for x in (.32,.12,0.)]):
        if facade(f,max(.07,door["u"]-extra),min(f["length"]-.07,door["u"]+door["width"]+extra),
                  z,min(z+(.26 if release else .22),f["Z"]-.04),depth,"canopy",0):break
    else:raise ValueError("No clearance-safe entrance canopy")
    # Ground supported piers fit existing opaque gaps, not forcibly removed panes.
    for u,U in ((door["u"]-.37,door["u"]-.07),(door["u"]+door["width"]+.07,door["u"]+door["width"]+.37)):
        facade(f,u,U,0.,z,.46,"piers",0,"concrete")
    # FINAL-2 horizontal articulation only on long upper ribbon-office faces.
    # Choose the opaque gap from the actual windows, not a guessed facade grid.
    ribbon_faces={v["id"] for v in sorted((v for v in fs if v["global_floor_interval"][0]>0 and v["length"]>=5),key=lambda v:(-v["length"],v["id"]))[:2]}
    levels=recipe["plan"]["architecture"]["floor_levels"]
    for f in sorted(fs,key=lambda f:(f["global_floor_interval"][0]!=0,-f["length"],f["id"])):
        if f["length"]<2.8:continue
        first,last=f["global_floor_interval"];lo,hi=f["z"],f["Z"]
        # Horizontal datum near section top, tested against every opening.
        facade(f,.09,f["length"]-.09,hi-.22,hi-.035,.23 if first==0 else .13,
               "slab" if first==0 else "coping",1 if first==0 else 2,"painted_trim")
        if release==2 and case["archetype"]=="modern_ribbon" and f["id"] in ribbon_faces:
            for floor in range(first,last):
                windows=[o for o in f["openings"] if o["role"]=="window" and o["floor"]==floor]
                if not windows:continue
                bottom=levels[floor]+.09
                end=min(min(o["z"] for o in windows)-.055,bottom+.52,hi-.27)
                if end-bottom>=.25:
                    facade(f,.12,f["length"]-.12,bottom,end,.16,"belt",1,"painted_trim")
        # Actual solid axes derived from intersection of opaque gaps over all
        # floors. Keep few wide axes rather than every tiny window mullion.
        spans=sorted((o["u"]-.045,o["u"]+o["width"]+.045) for o in f["openings"])
        gaps=[];cursor=.09
        for a,b in spans:
            if a>cursor:gaps.append((cursor,a))
            cursor=max(cursor,b)
        if cursor<f["length"]-.09:gaps.append((cursor,f["length"]-.09))
        wide=sorted((v for v in gaps if v[1]-v[0]>=.46),key=lambda q:(-(q[1]-q[0]),q[0]))
        for a,b in wide[:2 if first==0 else 3]:
            width=min(.85 if first==0 else .62,b-a-.04);u=(a+b-width)/2
            facade(f,u,u+width,lo,hi-.27,.30 if first==0 else .18,
                   "piers",1 if first==0 else 2,("painted_trim" if release and first>0 and case["archetype"] in ("glass_grid","modern_ribbon") else "concrete"))
    # Continuous inward coping along the exposed lower roof. No upper-top
    # parapet (would violate total height); no access/guards are implied.
    for i,s in enumerate(sections[:-1]):
        p=polygons[s["id"]];upper=polygons[sections[i+1]["id"]];exposed=p.difference(upper)
        z=s["z_max"];outer=p.buffer(-.075,join_style=2);inner=p.buffer(-.255,join_style=2)
        ring=outer.difference(inner)
        if ring.geom_type=="Polygon" and not ring.is_empty and exposed.covers(ring) and ring.distance(upper)>.08:
            commit(ring,z,z+.38,"parapet","concrete",1,dict(section=s["id"],roof_support=True,nonwalkable=True))
        # Service equipment on lower terrace only, exact support and clearance.
        free=exposed.buffer(-.30)
        for a,b,c in solids:
            if min(z+.9,c)-max(z,b)>1e-5:free=free.difference(a.buffer(.12))
        if release==2 and not free.is_empty:
            # Orient compact service modules parallel to the actual terrace edges.
            # Entire footprint must be supported by exposed roof, with margins to
            # facade, parapet and other equipment. No new roof height envelope.
            coords=list(p.exterior.coords);edges=[]
            for j,(a,b) in enumerate(zip(coords,coords[1:])):
                L=math.dist(a,b)
                if L>=3.0:edges.append((-L,j,a,b))
            count=0;limit=3 if p.area>=650 else 2
            for negL,j,a,b in sorted(edges):
                L=-negL;tx=(b[0]-a[0])/L;ty=(b[1]-a[1])/L
                nx,ny=(-ty,tx) if p.exterior.is_ccw else (ty,-tx)
                for frac in (.25,.50,.75):
                    if count>=limit:break
                    found=False
                    for inset in (.72,.92,1.12,1.32,1.52,1.72):
                        cx=a[0]+tx*L*frac+nx*inset;cy=a[1]+ty*L*frac+ny*inset
                        for length in (2.1,1.35):
                            xy=lambda u,v:(cx+tx*u+nx*v,cy+ty*u+ny*v)
                            plant=Polygon([xy(-length/2,-.30),xy(length/2,-.30),xy(length/2,.30),xy(-length/2,.30)])
                            if free.covers(plant) and plant.distance(upper)>.30 and commit(plant,z,z+.72,"equipment","painted_trim",1 if count==0 else 2,dict(section=s["id"],roof_support=True,nonwalkable=True,edge_aligned=True)):
                                count+=1;free=free.difference(plant.buffer(.35));found=True;break
                        if found:break
                if count>=limit:break
        elif not free.is_empty:
            for scale in (1.,.75,.5):
                point=free.representative_point()
                # axis-aligned only for compact utility box; polygon coverage is strict.
                plant=box(point.x-.65*scale,point.y-.36*scale,point.x+.65*scale,point.y+.36*scale)
                if free.covers(plant) and plant.distance(upper)>.30:
                    if commit(plant,z,z+.80,"equipment","painted_trim",2,
                              dict(section=s["id"],roof_support=True,nonwalkable=True)):break
    if not any(x["role"]=="parapet" for x in groups):raise ValueError("No supported lower coping")
    return added,groups

def build(case,ref,tier,release=False):
    base,expected,n=make_recipe(case,ref,True)
    _,model=require_case(case,ref)
    articulate(base)
    additions,meta=details(case,base,model,release)
    chosen=[];total=n
    limit=BUDGET[tier]
    # Far keeps a real entrance and principal continuous lower coping if
    # budget permits. Drop minor axes/plant, not the occupied shell.
    order=sorted(range(len(meta)),key=lambda i:(meta[i]["priority"],0 if meta[i]["role"]=="parapet" else 1,i))
    for i in order:
        m=meta[i];nt=m["triangles"]
        if tier=="Far" and m["priority"]>1:continue
        if tier=="Lite" and m["priority"]>2:continue
        if release and tier=="Lite" and m["priority"]==2 and m["role"] in ("piers","equipment"):continue
        if total+nt>limit:continue
        chosen.append(i);total+=nt
    if not any(meta[i]["role"]=="canopy" for i in chosen):raise ValueError("Missing Far entrance")
    base["plan"]["parts"]+= [additions[i] for i in chosen]
    base["keys"]=sorted((p["module"],p["role"],-1) for p in base["plan"]["parts"])
    report=readback(encode(base),base,expected,total)
    report.update(shell_triangles=n,detail_triangles=total-n,details=[meta[i] for i in chosen],
                  omitted_details=[meta[i]["module"] for i in order if i not in chosen],
                  aperture_count=sum(len(f["openings"]) for f in base["plan"]["architecture"]["facades"]))
    return base,report

def cook02(case,ref,out):
    out.mkdir(parents=True,exist_ok=False)
    reports={};first=None
    def write(path,obj):path.write_text(json.dumps(obj,indent=2,allow_nan=False),encoding="utf-8")
    for tier in TIERS:
        recipe,report=build(case,ref,tier)
        if first is None:first=recipe
        if first["plan"]["architecture"]!=recipe["plan"]["architecture"]:raise ValueError("LOD aperture drift")
        suffix="" if tier=="Near" else "-"+tier
        (out/(tier+".pcgm")).write_bytes(encode(recipe))
        write(out/("semantic-input"+suffix+".json"),recipe);reports[tier]=report
    plan=dict(case,roof_actual="flat",facades=first["plan"]["architecture"]["facades"],
              floor_levels=first["plan"]["architecture"]["floor_levels"],occupied_research=True,
              comparison_scope="pilot02 section-aware opaque architecture; no optical edits")
    write(out/"plan.json",plan);write(out/"mesh-report.json",reports)
    return reports
