"""V3 composition-first, CPU only. See native ARCHITECTURAL_GRAMMAR_V3.md.

No geometry, aperture, optical, shader or PCS1 writes. Grouping GIS facets
is design metadata only; the physical faces and actual bay grid stay exact.
"""
from collections import defaultdict, Counter
from types import SimpleNamespace
import hashlib,json,math
from pcg import material_grammar as mg
from pcg.archetypes import stable
from pcg._grammar_bays import window_offsets
from .grammar import PROFILES,OPAQUE_GUARD_PROFILES
from .finish_design import PALETTES,_style
from .material_lattice import compile_lattice,sample

def require(ok,msg):
    if not ok:raise ValueError(msg)

def dot(a,b):return sum(x*y for x,y in zip(a,b))
def span(f,n):return tuple(f.get("floor_interval",(0,n)))
def unit(a):
    l=math.hypot(*a);require(l>1e-8,"zero axis")
    return tuple(x/l for x in a)
def grid(f,arch):
    p=f.get("profile",arch["profile"]);L=f["length"]
    c=[] if f["party"] else window_offsets(L,p["window_width"],p["spacing"],p["margin"])
    return [0.]+[(a+b)/2 for a,b in zip(c,c[1:])]+[L]

def elevations(arch):
    n=len(arch["floor_levels"])-1;fs={f["id"]:f for f in arch["facades"]}
    require(len(fs)==len(arch["facades"]) and fs,"facade identity")
    parents={k:k for k in fs};members={k:{k} for k in fs}
    endpoints=defaultdict(list)
    normals={k:unit(f["outward"]) for k,f in fs.items()}
    for k,f in sorted(fs.items()):
        require(0<=span(f,n)[0]<span(f,n)[1]<=n and f["length"]>0,"invalid extent")
        # Endpoint identity is a grouping tolerance, not vertex welding.
        for point in (f["start"],f["end"]):
            q=tuple(round(float(v),5) for v in point)
            endpoints[(f.get("section",""),span(f,n),bool(f["party"]),bool(f["courtyard"]),q)].append(k)
    pairs={tuple(sorted((a,b))) for ids in endpoints.values() for a in ids for b in ids if a!=b}
    def root(k):
        while parents[k]!=k:k=parents[k]
        return k
    for a,b in sorted(pairs):
        if dot(normals[a],normals[b])<math.cos(math.radians(15)):continue
        x,y=root(a),root(b)
        if x==y:continue
        if any(dot(normals[i],normals[j])<math.cos(math.radians(20)) for i in members[x] for j in members[y]):continue
        x,y=sorted((x,y));parents[y]=x;members[x]|=members.pop(y)
    result=[]
    for _,ids in sorted(members.items()):
        rows=[fs[k] for k in sorted(ids)]
        f=max(rows,key=lambda a:(a["length"],a["id"]))
        axis=unit(tuple(b-a for a,b in zip(f["start"],f["end"])))
        if axis[0]<-1e-9 or (abs(axis[0])<=1e-9 and axis[1]<0):axis=tuple(-x for x in axis)
        proj=[dot(p,axis) for q in rows for p in (q["start"],q["end"])]
        result.append(dict(id=min(ids),faces=sorted(ids),axis=list(axis),extent=[min(proj),max(proj)],
                           floor_span=list(span(f,n)),length_m=sum(q["length"] for q in rows),
                           party=bool(f["party"]),courtyard=bool(f["courtyard"])))
    require(sorted(k for g in result for k in g["faces"])==sorted(fs),"incomplete group partition")
    return result

def design(source,recipe,variant=None):
    p=recipe["plan"];arch=p["architecture"];levels=arch["floor_levels"];n=len(levels)-1
    profile=source["archetype"];s=PROFILES[profile]
    require(p["id"]==source["building_id"] and p["use"]==source["use"]=="apartments","source identity")
    require(n==source["floors"] and abs(levels[-1]-source["eave_m"])<1e-6 and all(a<b for a,b in zip(levels,levels[1:])),"source extent")
    groups=elevations(arch);fs={f["id"]:f for f in arch["facades"]}
    seed=stable(p["id"],source["seed"],"a01-composition-v3")
    variant=seed%2 if variant is None else variant
    require(type(variant)==int and variant in (0,1),"variant")
    geo=source.get("geo") or {};year=geo.get("construction_year")
    if type(year)!=int or not 1990<=year<=2026:year=None
    age=2026-year if year else 12;condition=min(.34,.045+age*.007)
    # Coupled variants choose compatible pre-authored palette; no per-face lottery.
    palette=PALETTES[profile][variant];ref="A01 V3 reference prior "+profile
    styles={k:_style(family,color,condition,ref) for k,(family,color) in zip(("body","accent","base","crown"),palette)}
    styles["roof"]=_style("membrane","5C6164",min(.40,condition+.04),ref)
    fp=arch.get("footprint_digest") or hashlib.sha256(json.dumps(source["footprint"],sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    faces=[SimpleNamespace(**{**f,"openings":[SimpleNamespace(**o) for o in f["openings"]]}) for f in fs.values()]
    layout=SimpleNamespace(building_id=p["id"],footprint_digest=fp,facades=faces,floor_levels=levels)
    entry=defaultdict(list)
    for f in fs.values():
        for o in f["openings"]:
            if o["role"]=="door" and o["floor"]==0 and o.get("access_kind")!="terrace":entry[f["id"]].append(o["u"]+o["width"]/2)
    for e in (p.get("reference_grammar") or {}).get("entries",[]):
        if e["facade"] in fs:entry[e["facade"]].append((e["rect"][0]+e["rect"][2])/2)
    exposed=[g for g in groups if not g["party"] and not g["courtyard"] and g["floor_span"][0]==0]
    main=max(exposed,key=lambda g:(any(entry[k] for k in g["faces"]),g["length_m"],g["id"]))["id"] if exposed else None
    base=min(s.base_floors,max(1,n//4));crown=n-(1 if n>=6 and profile in ("stacked_frame","transitional_loggia","landmark_fins","glass_corner_tower") else 0)
    if variant==1 and profile=="stacked_frame" and n>=10:crown=n-2
    rows={};area=Counter();fallback=[];transitions=0
    for g in groups:
        axis=g["axis"];a,b=g["extent"];width=max(b-a,1e-8)
        phase=stable(p["id"],seed,g["id"],"composition-side")%2
        group_pitch=max(s.spacing,2.0)
        # One shared metric interval, not a local random phase per polygon edge.
        center=(.33 if phase==0 else .67) if variant==0 else .5
        anchors=[]
        for fid in g["faces"]:
            f=fs[fid];direction=unit(tuple(y-x for x,y in zip(f["start"],f["end"])))
            for u in entry[fid]:anchors.append(dot(f["start"],axis)+u*dot(direction,axis))
        for fid in g["faces"]:
            f=fs[fid];lo,hi=span(f,n);edges=grid(f,arch)
            direction=unit(tuple(y-x for x,y in zip(f["start"],f["end"])))
            coords=[dot(f["start"],axis)+(u+U)/2*dot(direction,axis) for u,U in zip(edges,edges[1:])]
            guard="none" if f["party"] or f["courtyard"] else "opaque_panel" if profile in OPAQUE_GUARD_PROFILES else "straight_metal"
            def assign(style):return dict(finish=style,window_system="none" if f["party"] else "domestic",guard=guard)
            def is_accent(x):
                if f["party"] or f["courtyard"] or width<2.8*group_pitch:return False
                t=(x-a)/width
                if profile=="brick_deep_bays" and variant==0:return False
                if profile=="horizontal_terraces":return False
                if profile=="sectional_entrances" and anchors:
                    return min(abs(x-y) for y in anchors)<=group_pitch*(.65 if variant==0 else 1.15)
                if profile in ("glass_corner_tower","landmark_fins"):
                    return (t<.22 if phase==0 else t>.78) if variant==0 else abs(t-.5)<.15
                if profile=="transitional_loggia" and variant==0:return False
                # Main continuous field is at least two bays and at most
                # ~45% of a broad group. Side groups share the same rule.
                half=min(.23,max(.13,group_pitch/width))
                return abs(t-center)<half
            matrix=[]
            for j in range(lo,hi):
                if f["party"]:vals=["body"]*len(coords)
                elif j<base:vals=["base"]*len(coords)
                elif j>=crown:vals=["crown"]*len(coords)
                elif profile=="horizontal_terraces" and variant==1 and n>=6 and j==n//2:
                    vals=["accent"]*len(coords)
                else:vals=["accent" if is_accent(x) else "body" for x in coords]
                # Resolve any boundary crossed by a physical aperture. Use a
                # union of crossed cells, not iterative per-opening order.
                joins=set()
                for o in f["openings"]:
                    if o["floor"]==j:
                        joins.update(k for k,e in enumerate(edges[1:-1],1) if o["u"]+1e-6<e<o["u"]+o["width"]-1e-6)
                for k in sorted(joins):vals[k]=vals[k-1]
                matrix.append(vals)
            def rectangles(matrix):
                active={};out=[]
                for j,vals in enumerate(matrix,lo):
                    current=set();start=0
                    for k in range(1,len(vals)+1):
                        if k==len(vals) or vals[k]!=vals[start]:
                            v=vals[start]
                            if v!="body":current.add((start,k,v))
                            start=k
                    for key in sorted(set(active)-current):
                        u,U,v=key;out.append((u,U,v,active.pop(key),j))
                    for key in sorted(current):active.setdefault(key,j)
                for (u,U,v),j in sorted(active.items()):out.append((u,U,v,j,hi))
                return sorted(out)
            rects=rectangles(matrix)
            if len(rects)>mg.MAX_ZONES_PER_FACADE:
                fallback.append(fid);matrix=[["body" if v=="accent" else v for v in vals] for vals in matrix];rects=rectangles(matrix)
            zones=[]
            for u,U,v,j,J in rects:
                role=v if v in ("base","crown") else "ribbon" if profile=="horizontal_terraces" else "vertical_block"
                zones.append(dict(id=f"{role}-{len(zones):02d}",role=role,rect=[edges[u],levels[j],edges[U],levels[J]],assignment=assign(v)))
            for j,vals in enumerate(matrix,lo):
                for k,v in enumerate(vals):area[v]+=(edges[k+1]-edges[k])*(levels[j+1]-levels[j])
                transitions+=sum(a!=b for a,b in zip(vals,vals[1:]))
            rows[fid]=dict(default=assign("body"),zones=zones)
    intent=mg.canonicalize(dict(schema=mg.SCHEMA,building_id=p["id"],footprint_digest=fp,use="apartments",seed=seed,styles=styles,facades=rows,roof_finish="roof"),layout,"apartments")
    lattice=compile_lattice(recipe,intent)
    # Independent sampling through existing CPU lattice: no latent zone
    # crossing or silent change by the downstream boundary repair.
    for fid,f in fs.items():
        edges=grid(f,arch);lo,hi=span(f,n)
        for j in range(lo,hi):
            for k,(u,U) in enumerate(zip(edges,edges[1:])):
                got=lattice["palette"][sample(lattice,fid,j,k)]["id"]
                require(got==mg.assignment_at(intent,fid,(u+U)/2,(levels[j]+levels[j+1])/2)["finish"],"lattice projection drift")
    return dict(schema="a01.composition-v3.cpu",id=p["id"],profile=profile,variant=variant,groups=groups,main=main,
                source_year=year,source_geometry_unchanged=True,renderer_active=False,intent=intent,lattice=lattice,
                audit=dict(style_area_m2={k:round(v,5) for k,v in sorted(area.items())},transitions=transitions,
                           groups=len(groups),zones=sum(len(f["zones"]) for f in rows.values()),fallback_facades=fallback,
                           intent_sha256=mg.digest(intent)))
