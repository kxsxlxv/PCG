"""V6 corner-connected galleries and independently budgeted opaque fallback.

Physical decks preserve source access, all exposed edges have sheet guards.
Fallback ribbons remain nonwalkable; ordinary window intent is retained.
CPU geometry research only; no new material/ABI or production dispatch.
"""
from collections import defaultdict
import math
from shapely import set_precision
from shapely.geometry import Polygon,LineString
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from pcg import adler
from pcg.footprint import Footprint
from . import design,gallery_lod_probe as gallery,lite_gallery_probe as lite
from .occupied_export import prism,manifold,normal
EPS=1e-6

def need(ok,msg):
    if not ok:raise ValueError(msg)

def roof_reserve(baseline):
    """Cost real replacement solids, not a fictional discount on roof boxes."""
    legacy=[m for m in baseline["lite_modules"] if not m.get("guard") and not m.get("secondary")]
    # V4 wing_pier replaces galleries on dropped wings; V6 restores the
    # rhythm itself. These old stand-ins cannot coexist with restored decks.
    obsolete=[m for m in legacy if m["kind"]=="wing_pier"]
    fixed=[m for m in legacy if m["kind"]!="wing_pier"]
    groups=defaultdict(list);other=[]
    for m in fixed:
        if m["kind"]=="parapet" and "corners" in m:
            groups[m["z"],m["Z"]].append(m)
        else:other.append(m)
    result=[];replaced=[];cost=sum(m["tris"] for m in other);saved=0
    for (z,Z),ms in sorted(groups.items()):
        polys=[Polygon(m["corners"]) for m in ms]
        union=unary_union([set_precision(q,1e-8) for q in polys]).simplify(1e-7,preserve_topology=True)
        before=sum(m["tris"] for m in ms)
        merged=[]
        if union.geom_type in ("Polygon","MultiPolygon") and union.is_valid and abs(union.area-sum(q.area for q in polys))<1e-5 and union.symmetric_difference(unary_union(polys)).area<1e-5:
            try:
                for q in ([union] if union.geom_type=="Polygon" else union.geoms):
                    ts=prism(q,z,Z)
                    need(math.isclose(manifold(ts),q.area*(Z-z),rel_tol=1e-8,abs_tol=1e-7),"coping volume")
                    merged.append(dict(z=z,Z=Z,exterior=list(q.exterior.coords)[:-1],holes=[list(h.coords)[:-1] for h in q.interiors],triangles=ts))
            except ValueError:merged=[]
        n=sum(len(q["triangles"]) for q in merged)
        if merged and n<before:
            cost+=n;saved+=before-n;result+=merged;replaced.extend(m["id"] for m in ms)
        else:cost+=before
    return dict(triangles=cost,saved=saved,merged_coping=result,replaced_ids=sorted(replaced),obsolete_ids=sorted(m['id'] for m in obsolete),obsolete_triangles=sum(m['tris'] for m in obsolete))

def build(spec,baseline,max_chain=2,priority=False):
    need(type(max_chain) is int and 2<=max_chain<=6,'chain bound')
    a=gallery.build(spec,baseline);old=lite.build(spec,baseline)
    fp=Footprint(spec["building_id"],spec["footprint"]["exterior"],spec["footprint"].get("holes",()))
    host=fp.polygon()
    layout,front,_=design.plan(fp,adler.BY_ID[spec["archetype"]],spec["floors"],spec["eave_m"],tuple(map(tuple,spec["party_edges"])),spec["seed"])
    faces={f.id:f for f in layout.facades}
    obstacles=[Polygon(o["exterior"],o.get("holes",())) for o in spec["obstacles"]]
    allmods={m["id"]:m for m in a["near_candidate_modules"]}
    def point(f,u,d):return tuple(float(v) for v in f.point(u,0,-d)[:2])
    def rect(f,u,U,d0,d1):return Polygon([point(f,x,d) for x,d in ((u,d0),(U,d0),(U,d1),(u,d1))])
    def shape(m):return Polygon(m["polygon"])
    def overlap(x,y):
        return x["z"]<y["Z"]+y.get("guard_height",0)-EPS and x["Z"]+x.get("guard_height",0)>y["z"]+EPS and shape(x).intersection(shape(y)).area>EPS
    fixed=[]
    for m in allmods.values():
        if m.get("guard"):continue
        f=faces[m["facade"]]
        fixed.append(dict(z=m["z"],Z=m["Z"],polygon=list(rect(f,m["u"],m["U"],m["d0"],m["d1"]).exterior.coords)[:-1]))
    rows=[]
    for m in old["all_merged"]:
        f=faces[m["facade"]]
        rows.append(dict(m,facades=[f.id],polygon=list(rect(f,m["u"],m["U"],0,m["depth"]).exterior.coords)[:-1],
            rear=[point(f,m["u"],0),point(f,m["U"],0)],source_spans=[(f.id,m["u"],m["U"])],doors=[dict(o,facade=f.id) for o in m["doors"]],corner=False))
    def attempt(x,y,others):
        if x["floor"]!=y["floor"] or set(x["facades"])&set(y["facades"]) or len(x["facades"])+len(y["facades"])>max_chain:return None
        a_spans=list(x["source_spans"]);b_spans=list(y["source_spans"])
        f,g=faces[a_spans[-1][0]],faces[b_spans[0][0]]
        if f.end!=g.start or f.party or g.party or f.courtyard or g.courtyard:return None
        if f.length-a_spans[-1][2]>1.25 or b_spans[0][1]>1.25:return None
        if abs(x["z"]-y["z"])>EPS or abs(x["Z"]-y["Z"])>EPS:return None
        d=min(x["depth"],y["depth"]);h=min(x["guard_height"],y["guard_height"])
        if d<.78 or h<.95:return None
        spans=a_spans[:-1]+[(f.id,a_spans[-1][1],f.length),(g.id,0,b_spans[0][2])]+b_spans[1:]
        rear=[point(faces[spans[0][0]],spans[0][1],0)]+[point(faces[fid],U,0) for fid,u,U in spans]
        line=LineString(rear)
        if not line.is_simple or line.is_closed:return None
        outer=line.offset_curve(-d,join_style=2,mitre_limit=2.0)
        if outer.geom_type!="LineString" or outer.is_empty:return None
        outerpts=list(outer.coords)
        if len(outerpts)!=len(rear):return None
        if math.dist(outerpts[0],point(faces[spans[0][0]],spans[0][1],d))>EPS or math.dist(outerpts[-1],point(faces[spans[-1][0]],spans[-1][2],d))>EPS:return None
        poly=orient(Polygon(rear+list(reversed(outerpts))),1.)
        if not poly.is_valid or poly.area<=EPS or poly.intersection(host).area>EPS or any(poly.intersection(o).area>EPS for o in obstacles):return None
        if poly.difference(line.buffer(2*d,join_style=2)).area>EPS:return None
        z,Z=x["z"],x["Z"]
        row=dict(z=z,Z=Z,guard_height=h,polygon=list(poly.exterior.coords)[:-1])
        if any(overlap(row,m) for m in others+fixed):return None
        doors=x["doors"]+y["doors"]
        for o in doors:
            fc=faces[o["facade"]]
            landing=rect(fc,o["u"],o["u"]+o["width"],.01,d-.04)
            if landing.area<.3 or not poly.buffer(EPS).covers(landing):return None
        for fid,u,U in spans:
            fc=faces[fid]
            if any(o.u<U-EPS and o.u+o.width>u+EPS and o.z<Z-EPS and o.z+o.height>z+EPS for o in fc.openings):return None
        try:slab=prism(poly,z,Z)
        except ValueError:return None
        if not math.isclose(manifold(slab),poly.area*(Z-z),rel_tol=1e-8,abs_tol=1e-8):return None
        guards=[];edge_lines=[]
        for a,b in zip(poly.exterior.coords,list(poly.exterior.coords)[1:]):
            edge=LineString([a,b])
            if line.buffer(EPS).covers(edge):continue
            if edge.length<EPS:return None
            edge_lines.append(edge)
            A,B,C,D=(*a,Z),(*b,Z),(*b,Z+h),(*a,Z+h)
            guards.extend([[A,B,C],[A,C,D]])
        if poly.boundary.difference(unary_union([line,*edge_lines]).buffer(EPS)).length>EPS:return None
        for t in guards:normal(t)
        count=len(slab)+len(guards)
        if count>=x["triangles"]+y["triangles"]:return None
        return dict(row,corner=True,facades=[fid for fid,u,U in spans],source_spans=spans,rear=rear,floor=x["floor"],depth=d,
            original_ids=sorted(x["original_ids"]+y["original_ids"]),doors=doors,slab=slab,guards=guards,
            triangles=count,saved=x.get("saved",0)+y.get("saved",0)+x["triangles"]+y["triangles"]-count)
    # First preserve the exact two-edge greedy construction when max_chain=2.
    # Longer chains extend at both ends using actual adjacent host segments.
    used=set();joined=[]
    order=sorted(range(len(rows)),key=lambda i:(rows[i]["floor"],rows[i]["facade"],rows[i]["u"]))
    for i in order:
        if i in used:continue
        group={i};chain=rows[i]
        while len(chain["facades"])<max_chain:
            next_row=None
            for j in order:
                if j in used or j in group:continue
                y=rows[j]
                if chain["floor"]!=y["floor"]:continue
                others=[q for k,q in enumerate(rows) if k not in used and k not in group and k!=j]+joined
                m=attempt(chain,y,others)
                if m is None and max_chain>2:m=attempt(y,chain,others)
                if m is not None:
                    next_row=m;group.add(j);break
            if next_row is None:break
            chain=next_row
        if len(group)>1:
            joined.append(chain);used.update(group)
    physical=[m for i,m in enumerate(rows) if i not in used]+joined
    # Connected components of facade stacks: a corner pair must not be split
    # between physical and nonwalkable representations. Require all floors
    # of each represented facade, even if some individual runs were rejected.
    parent={r["facade"]:r["facade"] for r in a["near_coverage"]}
    def root(k):
        while parent[k]!=k:k=parent[k]
        return k
    for m in joined:
        for g in m["facades"][1:]:parent[root(g)]=root(m["facades"][0])
    components=defaultdict(set)
    for k in parent:components[root(k)].add(k)
    lengths={i:m["U"]-m["u"] for i,m in allmods.items() if m.get("guard")}
    pids=[i for m in physical for i in m["original_ids"]]
    need(len(pids)==len(set(pids)) and set(pids)<=set(lengths),"duplicate physical source")
    def physical_coverage(ms):return sum(lengths[i] for m in ms for i in m["original_ids"])
    def ribbon_coverage(ms):return sum(m["U"]-m["u"] for m in ms)
    def full_stack(ms,kind,fs):
        pairs={(allmods[i]["facade"],m["floor"]) for m in ms for i in m["original_ids"]} if kind=="physical" else {(m["facade"],m["floor"]) for m in ms}
        desired={(r["facade"],r["floor"]) for r in a["near_coverage"] if r["facade"] in fs}
        return pairs==desired
    # Reclaim only triangles actually removed by union of roof coping
    # solids, retaining the exact original XY coverage and height.
    roof=roof_reserve(baseline)
    budget=733-a["far_shell_triangles"]-roof["triangles"]
    need(budget>=0 and roof["triangles"]+roof["saved"]+roof["obsolete_triangles"]==old["fixed_reserve_triangles"],"fixed reserve accounting")
    def safe_ribbon(m):
        f=faces[m["facade"]]
        poly=list(rect(f,m["u"],m["U"],0,m["depth"]).exterior.coords)[:-1]
        z,Z=m["z"],m["Z"]
        # The lower part of a first-floor ribbon can collide with an existing
        # belt. Clip inside the *already validated* opaque interval rather
        # than remove a whole facade stack; preserve the horizontal length.
        for lo,hi in ((z,Z),(max(z,layout.floor_levels[m["floor"]]+.035),Z),
                      (z,min(Z,layout.floor_levels[m["floor"]]-.025))):
            if hi-lo<.15:continue
            q=dict(z=lo,Z=hi,polygon=poly)
            if any(overlap(q,x) for x in fixed):continue
            ts=[[(x,y,lo+(h-z)/(Z-z)*(hi-lo)) for x,y,h in t] for t in m["triangles"]]
            need(math.isclose(manifold(ts),(m["U"]-m["u"])*m["depth"]*(hi-lo)/2,rel_tol=1e-8,abs_tol=1e-8),"clipped ribbon volume")
            return dict(m,z=lo,Z=hi,triangles=ts)
        return None
    allsafe=[q for m in a["all_ribbons"] if (q:=safe_ribbon(m)) is not None]
    # Compare both choices: an entire joined component, or independent
    # unjoined facade stacks. Explore explicit physical/visual tradeoffs,
    # never silently equate opaque strips with protected walkable galleries.
    # Dominant exposed guest facade from actual source gallery length, not
    # a camera-specific or fixture-ID rule.
    by_face=defaultdict(float)
    for r in a["near_coverage"]:by_face[r["facade"]]+=r["length_m"]
    dominant=max(by_face,key=lambda k:(by_face[k],k))
    dominant_near=by_face[dominant]
    def dominant_physical(P):
        return sum(lengths[i] for m in P for i in m["original_ids"] if allmods[i]["facade"]==dominant)
    def optimize(weight,bonus=0.):
        def options(pp,rr,fs):
            out=[(0,0.,[],[])]
            if pp and full_stack(pp,"physical",fs):out.append((sum(m["triangles"] for m in pp),(1.+weight)*physical_coverage(pp)+bonus*dominant_physical(pp),pp,[]))
            if rr and full_stack(rr,"opaque",fs):out.append((sum(len(m["triangles"]) for m in rr),ribbon_coverage(rr),[],rr))
            return out
        def advance(dp,opts):
            nxt={}
            for cost,(score,P,R) in dp.items():
                for n,s,p,r in opts:
                    if cost+n>budget:continue
                    k=cost+n;v=(score+s,P+p,R+r)
                    if k not in nxt or v[0]>nxt[k][0]+1e-8:nxt[k]=v
            return nxt
        dp={0:(0.,[],[])}
        for _,fs in sorted(components.items()):
            pp=[m for m in physical if set(m["facades"])<=fs]
            rr=[m for m in allsafe if m["facade"] in fs]
            opts=options(pp,rr,fs)
            local={0:(0.,[],[])}
            for fid in sorted(fs):
                local=advance(local,options([m for m in rows if m["facade"]==fid],[m for m in rr if m["facade"]==fid],{fid}))
            opts.extend((n,s,p,r) for n,(s,p,r) in local.items())
            dp=advance(dp,opts)
        return dp
    # Weight sweep is a finite candidate search, not proof of global Pareto
    # optimality. Evaluate all surviving cost states, not just each winner.
    candidates=[]
    for bonus in ((0.,1.,4.,12.) if priority else (0.,)):
        for weight in (0.,.2,.5,1.,2.,4.,8.,16.):
            dp=optimize(weight,bonus)
            for cost,(_,P,R) in dp.items():
                pc=physical_coverage(P);rc=ribbon_coverage(R)
                candidates.append((cost,pc,rc,weight,P,R))
    ref=max(candidates,key=lambda x:(x[1]*1.2+x[2],-x[0]))
    threshold=.85*a["near_gallery_length_m"]
    qualifying=[q for q in candidates if q[1]+q[2]>=threshold-1e-6 and q[1]>EPS]
    if qualifying:
        chosen=max(qualifying,key=lambda q:(q[1],q[1]+q[2],-q[0]))
    else:
        chosen=ref
    original_choice=chosen
    # FINAL-1 actual visual audit: the shallow opaque bands on large
    # prominent wings disappear at 100m. Prefer a genuinely protected
    # dominant facade and accept a bounded whole-building rhythm tradeoff.
    # This is not a new global LOD acceptance threshold.
    if priority and chosen[1]<.75*a["near_gallery_length_m"]:
        preferred=[q for q in candidates if q[1]+q[2]>=.72*a["near_gallery_length_m"]-EPS and
                   dominant_physical(q[4])>=.85*dominant_near-EPS and q[1]>=chosen[1]-EPS]
        if preferred:
            chosen=max(preferred,key=lambda q:(dominant_physical(q[4]),q[1],q[1]+q[2],-q[0]))
    cost,_,_,weight,P,R=chosen
    tradeoff=dict(target_fraction=.85,qualifying=len(qualifying),chosen_weight=weight,
        reference_physical_length=ref[1],reference_opaque_length=ref[2],dominant_facade=dominant,dominant_near_length=dominant_near,dominant_physical_length=dominant_physical(P),priority=priority,priority_used=chosen is not original_choice,
        reference_triangles=a["far_shell_triangles"]+roof["triangles"]+ref[0],
        max_candidate_rhythm=max(q[1]+q[2] for q in candidates),
        max_candidate_physical=max(q[1] for q in candidates))
    kept={i for m in P for i in m["original_ids"]}
    pc=physical_coverage(P);rc=ribbon_coverage(R)
    for i,x in enumerate(P):
        need(not any(overlap(x,y) for y in P[:i]),"selected deck collision")
    for m in R:
        f=faces[m["facade"]];x=dict(z=m["z"],Z=m["Z"],polygon=list(rect(f,m["u"],m["U"],0,m["depth"]).exterior.coords)[:-1])
        need(not any(overlap(x,y) for y in P),"opaque/physical collision")
    need(pc+rc<=a["near_gallery_length_m"]+1e-5,"coverage overcount")
    return dict(building_id=spec["building_id"],corner_merges=sum(len(m["facades"])-1 for m in joined),max_joined_chain=max([len(m["facades"]) for m in joined] or [1]),corner_saved_triangles=sum(m["saved"] for m in joined),
        all_physical_triangles=sum(m["triangles"] for m in physical),old_all_physical_triangles=old["all_merged_triangles"],
        lite_triangles=a["far_shell_triangles"]+roof["triangles"]+cost,roof_saved_triangles=roof["saved"],merged_coping=roof["merged_coping"],replaced_coping_ids=roof["replaced_ids"],obsolete_fixed_ids=roof["obsolete_ids"],obsolete_fixed_triangles=roof["obsolete_triangles"],
        near_length=a["near_gallery_length_m"],old_lite_length=old["lite_band_length_m"],physical_original_length=pc,opaque_length=rc,
        retained_rhythm=pc+rc,physical=P,opaque=R,suppressed_original_access_ids=sorted(set(lengths)-kept),
        tradeoff=tradeoff,fixed_reserve=roof["triangles"],shell_triangles=a["far_shell_triangles"],
        status="research only; fixed reserve not emitted; opaque proxies have no elevated access")
