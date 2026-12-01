"""Independent V6 Lite gallery research: actual merged closed decks + guards.

Existing three sheet guard geometry, not an optical or material change.
No shared compiler dispatch. Budget includes original shell and a reserved
entrance/roof allowance; report any unresolved loss instead of reducing Near.
"""
from collections import defaultdict
import math
from shapely.geometry import Polygon,LineString
from shapely.ops import unary_union
from pcg import adler
from pcg.footprint import Footprint
from . import design,gallery_lod_probe as probe
from .occupied_export import prism,manifold,normal
EPS=1e-6
def require(ok,msg):
    if not ok:raise ValueError(msg)

def build(spec,baseline):
    a=probe.build(spec,baseline)
    fp=Footprint(spec["building_id"],spec["footprint"]["exterior"],spec["footprint"].get("holes",()))
    layout,front,_=design.plan(fp,adler.BY_ID[spec["archetype"]],spec["floors"],spec["eave_m"],tuple(map(tuple,spec["party_edges"])),spec["seed"])
    faces={f.id:f for f in layout.facades};levels=layout.floor_levels
    obstacles=[Polygon(o["exterior"],o.get("holes",())) for o in spec["obstacles"]]
    groups=defaultdict(list);occupied=[];host=fp.polygon()
    full=a["near_candidate_modules"]
    def polygon(f,u,U,d0,d1):
        return Polygon([f.point(x,0,-d)[:2] for x,d in ((u,d0),(U,d0),(U,d1),(u,d1))])
    for m in full:
        f=faces[m["facade"]]
        if m.get("guard"):
            groups[(f.id,round(m["z"],6))].append(m)
        else:
            occupied.append((polygon(f,m["u"],m["U"],m["d0"],m["d1"]),m["z"],m["Z"],m["id"]))
    # Keep every other original run as a collision constraint while trying
    # a local bridge; preserve only supported and genuinely guarded access.
    for key,ms in groups.items():
        for m in ms:occupied.append((polygon(faces[key[0]],m["u"],m["U"],0,m["d1"]),m["z"],m["Z"]+m["guard"],m["id"]))
    def attempt(f,ms):
        u=min(m["u"] for m in ms);U=max(m["U"] for m in ms)
        z=ms[0]["z"];Z=ms[0]["Z"];d=min(m["d1"] for m in ms);h=min(m["guard"] for m in ms)
        if d<.78 or h<.95 or U-u<.2:return None
        if any(abs(m["z"]-z)>EPS or abs(m["Z"]-Z)>EPS or m["d0"]!=0 for m in ms):return None
        shape=polygon(f,u,U,0,d)
        if not shape.is_valid or shape.intersection(host).area>EPS or any(shape.intersection(g).area>EPS for g in obstacles):return None
        ids={m["id"] for m in ms}
        if any(i not in ids and z<b-EPS and Z+h>a+EPS and shape.intersection(g).area>EPS for g,a,b,i in occupied):return None
        fl=min(range(len(levels)),key=lambda i:abs(levels[i]-z))
        # One real access per original balcony run, no invented widened bay.
        # All are converted only when the physical Lite deck is selected.
        doors=[]
        for m in ms:
            choices=[o for o in f.openings if o.role=="window" and o.floor==fl and m["u"]+.07<o.u and o.u+o.width<m["U"]-.07]
            if not choices:return None
            o=min(choices,key=lambda o:abs(o.u+o.width/2-(m["u"]+m["U"])/2))
            if o.id in {x["id"] for x in doors}:return None
            doorz=levels[fl]+.17
            if abs(doorz-Z)>EPS or doorz+min(2.13,levels[fl+1]-doorz-.09)>levels[fl+1]:return None
            landing=polygon(f,o.u,o.u+o.width,.01,d-.04)
            if not shape.buffer(EPS).covers(landing) or landing.area<.3:return None
            doors.append(dict(id=o.id,floor=fl,u=o.u,width=o.width,z=doorz,height=min(2.13,levels[fl+1]-doorz-.09),landing_area_m2=landing.area))
        if any(o.u<U-EPS and o.u+o.width>u+EPS and o.z<Z-EPS and o.z+o.height>z+EPS for o in f.openings):return None
        slab=prism(shape,z,Z)
        require(len(slab)==12 and math.isclose(manifold(slab),shape.area*(Z-z),rel_tol=1e-8,abs_tol=1e-8),"closed slab")
        # Actual sheet panels on all exposed fall edges, same opaque guard
        # geometry as Blender path (front and two ends). Host wall is rear.
        # No aperture intersects slab; access cannot cross any exposed edge.
        def pos(x,depth,height):return tuple(float(v) for v in f.point(x,height,-depth))
        lines=[((u,0),(u,d)),((u,d),(U,d)),((U,d),(U,0))]
        guards=[]
        for (x,y),(X,Y) in lines:
            A,B,C,D=pos(x,y,Z),pos(X,Y,Z),pos(X,Y,Z+h),pos(x,y,Z+h)
            guards.extend([[A,B,C],[A,C,D]])
        for t in guards:normal(t)
        boundary=unary_union([LineString([pos(x,y,0)[:2],pos(X,Y,0)[:2]]) for (x,y),(X,Y) in lines])
        rear=LineString([pos(u,0,0)[:2],pos(U,0,0)[:2]])
        require(shape.boundary.difference(unary_union([boundary,rear]).buffer(EPS)).length<EPS,"guard gap")
        return dict(facade=f.id,floor=fl,u=u,U=U,z=z,Z=Z,depth=d,guard_height=h,slab=slab,guards=guards,
                    original_ids=sorted(ids),doors=doors,triangles=len(slab)+len(guards))
    merged=[];rejected=[]
    for (fid,_),ms in sorted(groups.items()):
        f=faces[fid];ms.sort(key=lambda m:(m["u"],m["U"],m["id"]))
        current=[]
        def finish(group):
            if not group:return
            row=attempt(f,group)
            if row:
                merged.append(row)
                # Retain exact merged footprint as constraint on later groups.
                occupied.append((polygon(f,row["u"],row["U"],0,row["depth"]),row["z"],row["Z"]+row["guard_height"],"merged:"+row["original_ids"][0]))
            else:rejected.extend(m["id"] for m in group)
        for m in ms:
            if current and (m["u"]-current[-1]["U"]>1.25 or not attempt(f,current+[m])):
                finish(current);current=[]
            current.append(m)
        finish(current)
    # Reserve actual V4 fixed primary roof/entrance geometry for this study.
    fixed=sum(m["tris"] for m in baseline["lite_modules"] if not m.get("guard") and not m.get("secondary"))
    remaining=733-a["far_shell_triangles"]-fixed
    stacks=defaultdict(list)
    for m in merged:stacks[m["facade"]].append(m)
    selected=[];cost=0
    main=f"{fp.building_id}:facade:{front[0]}:{front[1]}"
    for fid,ms in sorted(stacks.items(),key=lambda x:(x[0]!=main,-sum(m["U"]-m["u"] for m in x[1])/sum(m["triangles"] for m in x[1]),x[0])):
        expected={r["floor"] for r in a["near_coverage"] if r["facade"]==fid}
        if {m["floor"] for m in ms}!=expected:continue
        n=sum(m["triangles"] for m in ms)
        if cost+n<=remaining:selected.extend(ms);cost+=n
    allids={m["id"] for m in full if m.get("guard")}
    kept={i for m in selected for i in m["original_ids"]}
    require(kept<=allids and sum(len(m["original_ids"]) for m in selected)==len(kept),"duplicated deck")
    length=lambda rows:sum(m["U"]-m["u"] for m in rows)
    return dict(building_id=spec["building_id"],near_count=len(allids),merged_count=len(merged),rejected_ids=sorted(rejected),
        all_merged_triangles=sum(m["triangles"] for m in merged),all_merged=merged,selected=selected,lite_retained_original_runs=len(kept),
        lite_total_triangles=a["far_shell_triangles"]+fixed+cost,fixed_reserve_triangles=fixed,
        lite_band_length_m=length(selected),near_band_length_m=a["near_gallery_length_m"],
        missing_original_ids=sorted(allids-kept),status="research only; no native output; fixed reserve not emitted")
