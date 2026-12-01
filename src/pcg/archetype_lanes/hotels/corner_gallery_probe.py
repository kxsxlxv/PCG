"""V6 corner-connected galleries and independently budgeted opaque fallback.

Physical decks preserve source access, all exposed edges have sheet guards.
Fallback ribbons remain nonwalkable; ordinary window intent is retained.
CPU geometry research only; no new material/ABI or production dispatch.
"""
from collections import defaultdict
import math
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

def build(spec,baseline):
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
            rear=[point(f,m["u"],0),point(f,m["U"],0)],doors=[dict(o,facade=f.id) for o in m["doors"]],corner=False))
    def attempt(x,y,others):
        if x["corner"] or y["corner"] or x["floor"]!=y["floor"]:return None
        f,g=faces[x["facade"]],faces[y["facade"]]
        if f.id==g.id or f.end!=g.start or f.party or g.party or f.courtyard or g.courtyard:return None
        if f.length-x["U"]>1.25 or y["u"]>1.25:return None
        if abs(x["z"]-y["z"])>EPS or abs(x["Z"]-y["Z"])>EPS:return None
        d=min(x["depth"],y["depth"]);h=min(x["guard_height"],y["guard_height"])
        if d<.78 or h<.95:return None
        rear=[point(f,x["u"],0),tuple(f.end),point(g,y["U"],0)]
        line=LineString(rear)
        outer=line.offset_curve(-d,join_style=2,mitre_limit=2.0)
        if outer.geom_type!="LineString" or outer.is_empty:return None
        outerpts=list(outer.coords)
        if len(outerpts)!=3:return None
        if math.dist(outerpts[0],point(f,x["u"],d))>EPS or math.dist(outerpts[-1],point(g,y["U"],d))>EPS:return None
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
        for fc,u,U in ((f,x["u"],f.length),(g,0,y["U"])):
            if any(o.u<U-EPS and o.u+o.width>u+EPS and o.z<Z-EPS and o.z+o.height>z+EPS for o in fc.openings):return None
        try:slab=prism(poly,z,Z)
        except ValueError:return None
        if not math.isclose(manifold(slab),poly.area*(Z-z),rel_tol=1e-8,abs_tol=1e-8):return None
        guards=[];edge_lines=[]
        # Every non-host edge gets a full-height physical guard. Rear edges
        # are exactly on the two original facade planes, never a chord.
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
        return dict(row,corner=True,facades=[f.id,g.id],rear=rear,floor=x["floor"],depth=d,
            original_ids=sorted(x["original_ids"]+y["original_ids"]),doors=doors,slab=slab,guards=guards,
            triangles=count,saved=x["triangles"]+y["triangles"]-count)
    # Pair only at actual shared corners. Greedy deterministic, no inferred
    # edge between separated source footprints. Test candidates against every
    # other physical run and all fixed original geometry.
    used=set();joined=[]
    order=sorted(range(len(rows)),key=lambda i:(rows[i]["floor"],rows[i]["facade"],rows[i]["u"]))
    for i in order:
        if i in used:continue
        for j in order:
            if i==j or j in used:continue
            x,y=rows[i],rows[j]
            if faces[x["facade"]].end!=faces[y["facade"]].start or x["floor"]!=y["floor"]:continue
            m=attempt(x,y,[q for k,q in enumerate(rows) if k not in used and k not in (i,j)]+joined)
            if m:
                joined.append(m);used.update((i,j));break
    physical=[m for i,m in enumerate(rows) if i not in used]+joined
    # Connected components of facade stacks: a corner pair must not be split
    # between physical and nonwalkable representations. Require all floors
    # of each represented facade, even if some individual runs were rejected.
    parent={r["facade"]:r["facade"] for r in a["near_coverage"]}
    def root(k):
        while parent[k]!=k:k=parent[k]
        return k
    for m in joined:
        f,g=m["facades"];parent[root(g)]=root(f)
    components=defaultdict(set)
    for k in parent:components[root(k)].add(k)
    lengths={i:m["U"]-m["u"] for i,m in allmods.items() if m.get("guard")}
    need(all(sum(len(m["original_ids"]) for m in physical if i in m["original_ids"])>=0 for i in lengths),"source")
    pids=[i for m in physical for i in m["original_ids"]]
    need(len(pids)==len(set(pids)) and set(pids)<=set(lengths),"duplicate physical source")
    def physical_coverage(ms):return sum(lengths[i] for m in ms for i in m["original_ids"])
    def ribbon_coverage(ms):return sum(m["U"]-m["u"] for m in ms)
    def full_stack(ms,kind,fs):
        pairs={(allmods[i]["facade"],m["floor"]) for m in ms for i in m["original_ids"]} if kind=="physical" else {(m["facade"],m["floor"]) for m in ms}
        desired={(r["facade"],r["floor"]) for r in a["near_coverage"] if r["facade"] in fs}
        return pairs==desired
    # Keep the existing fixed reserve unchanged. Multiple-choice knapsack:
    # maximize retained original facade rhythm plus 20% for real access.
    # No cost-free unsupported proxy. Entire connected component chooses
    # physical, opaque or absent; no isolated alternating floors.
    budget=733-a["far_shell_triangles"]-old["fixed_reserve_triangles"]
    need(budget>=0,"fixed reserve exceeds budget")
    dp={0:(0.,[],[])}
    for _,fs in sorted(components.items()):
        pp=[m for m in physical if set(m["facades"])<=fs]
        rr=[m for m in a["all_ribbons"] if m["facade"] in fs]
        # Fixed geometry retained in Lite must not collide with a proxy.
        safe=[]
        for m in rr:
            f=faces[m["facade"]]
            p=dict(z=m["z"],Z=m["Z"],polygon=list(rect(f,m["u"],m["U"],0,m["depth"]).exterior.coords)[:-1])
            if not any(overlap(p,x) for x in fixed):safe.append(m)
        rr=safe
        opts=[(0,0.,[],[])]
        if pp and full_stack(pp,"physical",fs):opts.append((sum(m["triangles"] for m in pp),1.20*physical_coverage(pp),pp,[]))
        if rr and full_stack(rr,"opaque",fs):opts.append((sum(len(m["triangles"]) for m in rr),ribbon_coverage(rr),[],rr))
        nxt={}
        for cost,(score,P,R) in dp.items():
            for n,s,p,r in opts:
                if cost+n>budget:continue
                k=cost+n;v=(score+s,P+p,R+r)
                if k not in nxt or v[0]>nxt[k][0]+1e-8:nxt[k]=v
        dp=nxt
    cost,(score,P,R)=max(dp.items(),key=lambda x:(x[1][0],-x[0]))
    kept={i for m in P for i in m["original_ids"]}
    pc=physical_coverage(P);rc=ribbon_coverage(R)
    for i,x in enumerate(P):
        need(not any(overlap(x,y) for y in P[:i]),"selected deck collision")
    for m in R:
        f=faces[m["facade"]];x=dict(z=m["z"],Z=m["Z"],polygon=list(rect(f,m["u"],m["U"],0,m["depth"]).exterior.coords)[:-1])
        need(not any(overlap(x,y) for y in P),"opaque/physical collision")
    need(pc+rc<=a["near_gallery_length_m"]+1e-5,"coverage overcount")
    return dict(building_id=spec["building_id"],corner_merges=len(joined),corner_saved_triangles=sum(m["saved"] for m in joined),
        all_physical_triangles=sum(m["triangles"] for m in physical),old_all_physical_triangles=old["all_merged_triangles"],
        lite_triangles=a["far_shell_triangles"]+old["fixed_reserve_triangles"]+cost,
        near_length=a["near_gallery_length_m"],old_lite_length=old["lite_band_length_m"],physical_original_length=pc,opaque_length=rc,
        retained_rhythm=pc+rc,physical=P,opaque=R,suppressed_original_access_ids=sorted(set(lengths)-kept),
        fixed_reserve=old["fixed_reserve_triangles"],shell_triangles=a["far_shell_triangles"],
        status="research only; fixed reserve not emitted; opaque proxies have no elevated access")
