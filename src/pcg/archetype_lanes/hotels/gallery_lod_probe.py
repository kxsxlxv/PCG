"""V6 independent gallery study: full Near candidates and supported Far ribbons.

Not dispatched, no new material or semantic marker, no shared code. Far ribbons
are non-walkable opaque tapered solid mouldings, never balcony/access geometry.
This study deliberately does not claim to solve physical Lite gallery merging.
"""
from collections import defaultdict
import math
from shapely.geometry import Polygon
from shapely.ops import unary_union
from pcg import adler
from pcg.footprint import Footprint
from . import design
from .occupied_export import manifold,normal

def require(ok,msg):
    if not ok:raise ValueError(msg)

def coverage(modules,faces,levels):
    intervals=defaultdict(list)
    for m in modules:
        if not m.get("guard"):continue
        f=faces[m["facade"]]
        floor=min(range(len(levels)),key=lambda i:abs(levels[i]-m["z"]))
        require(not f.party and not f.courtyard and 0<floor<len(levels)-1,"invalid gallery")
        intervals[f.id,floor].append((m["u"],m["U"]))
    result=[]
    for (fid,fl),spans in sorted(intervals.items()):
        runs=[]
        for a,b in sorted(spans):
            if runs and a<=runs[-1][1]+1e-7:runs[-1][1]=max(b,runs[-1][1])
            else:runs.append([a,b])
        result.append(dict(facade=fid,floor=fl,runs=runs,length_m=sum(b-a for a,b in runs),
                           longest_m=max(b-a for a,b in runs)))
    return result

def build(spec,baseline):
    require(spec["archetype_lane"]=="hotels" and spec["use"]=="hotel" and spec["roof"]=="flat","only tagged flat hotel research")
    f=Footprint(spec["building_id"],spec["footprint"]["exterior"],spec["footprint"].get("holes",()))
    party=tuple(map(tuple,spec["party_edges"]));a=adler.BY_ID[spec["archetype"]]
    layout,front,_=design.plan(f,a,spec["floors"],spec["eave_m"],party,spec["seed"])
    obstacles=[Polygon(o["exterior"],o.get("holes",())) for o in spec["obstacles"]]
    # Explicitly do not use V4's coupled Lite reserve. Near candidates are
    # generated independently, then assessed against its own 2200 cap.
    full=design.attachments(f,layout,front,a,spec["seed"],"flat",spec["eave_m"],spec["observed_height"],obstacles,lite_roof_reserve=None)
    faces={fc.id:fc for fc in layout.facades};levels=layout.floor_levels
    near=coverage(full,faces,levels)
    old=coverage(baseline["modules"],faces,levels)
    shell=sum(len(s["verts"])-2 for s in baseline["shell"]["surfaces"])
    require(shell<=300,"unsupported source shell budget")
    # Retain exact shell and opening layout for Far (including ground door),
    # never the balcony_door conversion. Every ribbon is a closed triangular
    # prism attached along its rectangular back face to a real opaque wall.
    candidates=[];occupied=[];poly=f.polygon()
    for row in near:
        fc=faces[row["facade"]];fl=row["floor"];level=levels[fl]
        for j,(u,U) in enumerate(row["runs"]):
            if U-u<1.6:continue
            u=max(.10,u);U=min(fc.length-.10,U)
            lo=max(level-.20,max((o.z+o.height+.025 for o in fc.openings if o.floor==fl-1 and o.u<U and o.u+o.width>u),default=level-.20))
            hi=min(level+.28,min((o.z-.025 for o in fc.openings if o.floor==fl and o.u<U and o.u+o.width>u),default=level+.28))
            if hi-lo<.15:continue
            if any(u<o.u+o.width+.025 and U>o.u-.025 and lo<o.z+o.height+.025 and hi>o.z-.025 for o in fc.openings):continue
            # depth measured along actual outward normal. The wedge's back
            # plane is on the wall; its projecting XY volume stays outside.
            d=.09
            def pos(v,depth,z):return tuple(float(x) for x in fc.point(v,z,-depth))
            shape=Polygon([pos(v,t,0)[:2] for v,t in ((u,0),(U,0),(U,d),(u,d))])
            if not shape.is_valid or shape.intersection(poly).area>1e-7 or any(shape.intersection(o).area>1e-7 for o in obstacles):continue
            if any(lo<z1-1e-7 and hi>z0+1e-7 and shape.intersection(q).area>1e-7 for q,z0,z1 in occupied):continue
            A,B,C=(pos(u,0,lo),pos(u,d,(lo+hi)/2),pos(u,0,hi))
            D,E,F=(pos(U,0,lo),pos(U,d,(lo+hi)/2),pos(U,0,hi))
            tris=[[A,B,C],[D,F,E],[A,D,E],[A,E,B],[B,E,F],[B,F,C],[C,F,D],[C,D,A]]
            # Orient the closed prism by independent signed volume.
            vol=sum(sum(a*b for a,b in zip(t[0],(t[1][1]*t[2][2]-t[1][2]*t[2][1],t[1][2]*t[2][0]-t[1][0]*t[2][2],t[1][0]*t[2][1]-t[1][1]*t[2][0])))/6 for t in tris)
            if vol<0:tris=[list(reversed(t)) for t in tris]
            require(math.isclose(manifold(tris),(U-u)*d*(hi-lo)/2,rel_tol=1e-8,abs_tol=1e-8),"ribbon volume")
            occupied.append((shape,lo,hi))
            candidates.append(dict(id=f"{fc.id}:far_opaque_band:{fl}:{j}",facade=fc.id,floor=fl,u=u,U=U,z=lo,Z=hi,depth=d,
                triangles=tris,kind="nonwalkable_opaque_band",material="concrete",access=False))
    stacks=defaultdict(list)
    for m in candidates:stacks[m["facade"]].append(m)
    # Choose complete facade stacks by principal first, then covered length per
    # triangle. Never create an alternating-floor motif merely to fit budget.
    selected=[];cost=shell
    main=f"{f.building_id}:facade:{front[0]}:{front[1]}"
    for fid,ms in sorted(stacks.items(),key=lambda x:(x[0]!=main,-sum(m["U"]-m["u"] for m in x[1])/sum(len(m["triangles"]) for m in x[1]),x[0])):
        expected={r["floor"] for r in near if r["facade"]==fid}
        if {m["floor"] for m in ms}!=expected:continue
        count=sum(len(m["triangles"]) for m in ms)
        if cost+count<=300:selected.extend(ms);cost+=count
    total=lambda rows:sum(x["length_m"] for x in rows)
    proxy_m=sum(m["U"]-m["u"] for m in selected)
    return dict(building_id=f.building_id,near_candidate_modules=full,near_coverage=near,v4_coverage=old,far_ribbons=selected,all_ribbons=candidates,
        near_gallery_length_m=total(near),v4_gallery_length_m=total(old),far_opaque_length_m=proxy_m,
        far_shell_triangles=shell,far_total_triangles=cost,
        far_access_openings=0,far_access_policy="unchanged ordinary windows and original ground entry; no elevated access",
        near_estimated_module_triangles=sum(12+6*bool(m.get("guard")) for m in full),
        status="research only; no native output or Lite claim")
