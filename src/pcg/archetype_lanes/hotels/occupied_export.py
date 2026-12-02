"""A02 approved isolated occupied-section PCG2/semantic recipe export.

Exact four real source IDs only. No Blender, shared exporter or ABI changes.
All tiers retain one canonical occupied shell. Physical opaque terrace guards
are retained if affordable; otherwise Far represents a nonaccessible roof
and omits the corresponding door rectangles (never a floating access).
"""
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import struct
import numpy as np
from shapely import constrained_delaunay_triangles, set_precision
from shapely.geometry import Polygon, LineString
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from pcg.footprint import Footprint
from . import massing_probe, section_architecture

IDS=frozenset("osm:way:"+x for x in ("260633950","207637857","207637471","207637526"))
TIERS=("Near","Lite","Far")
BUDGETS={"Near":2200,"Lite":733,"Far":300}
EPS=5e-7
FLOAT_EPS=2e-5
AREA_EPS=1e-5
GUARD_WIDTH=.16
GUARD_HEIGHT=1.10
MAT={"base":"concrete","wall":"wall","roof":"roof","parapet":"concrete"}

def require(ok,msg):
    if not ok:raise ValueError(msg)

def polys(g):
    if g.geom_type=="Polygon":return [g]
    require(g.geom_type=="MultiPolygon","nonpolygonal geometry")
    return list(g.geoms)

def vertices(tris):
    return np.asarray(tris,dtype=np.float64).reshape(-1,3)

def normal(tri):
    q=np.asarray(tri,float);n=np.cross(q[1]-q[0],q[2]-q[0]);l=np.linalg.norm(n)
    require(np.isfinite(q).all() and l>1e-9,"degenerate triangle")
    return n/l

def manifold(tris):
    # Independent welded directed incidence, no duplicate/opposed caps.
    def k(p):return tuple(float(x) for x in p)
    edges=Counter();faces=set();vol=0.
    for tri in tris:
        normal(tri);a,b,c=map(k,tri);face=tuple(sorted((a,b,c)))
        require(face not in faces,"duplicate triangle");faces.add(face)
        edges.update(((a,b),(b,c),(c,a)))
        vol+=float(np.dot(a,np.cross(b,c)))/6
    require(all(v==1 and edges[b,a]==1 for (a,b),v in edges.items()),"nonmanifold directed incidence")
    require(vol>0,"nonpositive signed volume")
    return vol

def _party(spec):
    fp=Footprint(spec["building_id"],spec["footprint"]["exterior"])
    require(all(r==0 and 0<=i<len(fp.exterior) for r,i in spec["party_edges"]),"invalid source party index")
    return [LineString([fp.exterior[i],fp.exterior[(i+1)%len(fp.exterior)]]) for _,i in spec["party_edges"]]

def validate(spec,m,a):
    require(spec["building_id"] in IDS and spec.get("archetype_lane")=="hotels" and spec["use"]=="hotel","unauthorized case")
    require(not spec["footprint"]["holes"] and spec["roof"]=="flat" and not (spec.get("geo",{}).get("observations_osm") or {}).get("building:part"),"unsupported original GIS")
    require(m["building_id"]==a["building_id"]==spec["building_id"],"identity mismatch")
    lo,hi=m["sections"];base,upper=Polygon(lo["polygon"]),Polygon(hi["polygon"])
    source=Polygon(spec["footprint"]["exterior"])
    require(base.is_valid and upper.is_valid and base.symmetric_difference(source).area<AREA_EPS,"ground projection")
    require(upper.difference(base).area<1e-9 and base.buffer(EPS).covers(upper),"unsupported upper overhang")
    require(lo["floors"][0]==0 and lo["floors"][1]==hi["floors"][0] and hi["floors"][1]==spec["floors"],"floor intervals")
    require(lo["z"][0]==0 and lo["z"][1]==hi["z"][0] and hi["z"][1]==spec["top_m"],"vertical interval")
    require(a["sections"]==m["sections"] and len(a["floor_levels"])==spec["floors"]+1 and abs(a["floor_levels"][-1]-spec["top_m"])<EPS,"canonical sections/levels")
    require(all(y>x for x,y in zip(a["floor_levels"],a["floor_levels"][1:])),"nonmonotonic floors")
    v=np.asarray(m["vertices"],float)
    require(v.ndim==2 and v.shape[1]==3 and np.isfinite(v).all(),"invalid vertices")
    require(all(len(t)==3 and all(type(i) is int and 0<=i<len(v) for i in t) for _,t in m["triangles"]),"invalid indices")
    tri=[v[list(t)].tolist() for _,t in m["triangles"]]
    volume=manifold(tri)
    expected=base.area*lo["z"][1]+upper.area*(hi["z"][1]-hi["z"][0])
    require(math.isclose(volume,expected,rel_tol=1e-9,abs_tol=1e-6),"signed volume differs from occupied regions")
    for role,expected_poly in (("base",base),("roof",base)):
        tt=[t for (r,_),t in zip(m["triangles"],tri) if r==role or (role=="roof" and r=="terrace")]
        shapes=[Polygon([p[:2] for p in t]) for t in tt]
        require(shapes and all(q.is_valid and q.area>0 for q in shapes),"invalid cap")
        union=unary_union(shapes)
        require(abs(sum(q.area for q in shapes)-union.area)<AREA_EPS and union.symmetric_difference(expected_poly).area<AREA_EPS,"cap union or duplicate")
        require(all(normal(t)[2]<-.99999 if role=="base" else normal(t)[2]>.99999 for t in tt),"cap orientation")
    regions=[Polygon(r["exterior"],r["holes"]) for r in m["roof_regions"]]
    require(abs(sum(q.area for q in regions)-unary_union(regions).area)<AREA_EPS and unary_union(regions).symmetric_difference(base).area<AREA_EPS,"roof region union")
    walls={w["id"]:w for w in m["section_walls"]}
    require(len(walls)==len(m["section_walls"])==len(a["facades"]),"wall count")
    require(len({f["id"] for f in a["facades"]})==len(walls) and {f["shell_wall_id"] for f in a["facades"]}==set(walls),"nonbijective facade mapping")
    all_indices=[];party=_party(spec)
    for f in a["facades"]:
        w=walls[f["shell_wall_id"]];ids=f["triangle_indices"];all_indices+=ids
        require(f["id"]==w["id"].replace(":wall:",":facade:") and ids==w["triangle_indices"],"unstable semantic wall identity")
        require(tuple(f["start"])==tuple(w["start"]) and tuple(f["end"])==tuple(w["end"]) and f["party"]==w["party"],"wall metric/party mapping")
        require(f["floor_interval"]==w["floors"] and f["z_interval"]==[w["z0"],w["z1"]],"wall interval")
        line=LineString([f["start"],f["end"]])
        actual_party=any(line.intersection(q.buffer(EPS,cap_style=2)).length>1e-6 for q in party)
        require(f["party"]==actual_party and (not f["party"] or not f["openings"]),"party aperture or false party mapping")
        for i in ids:
            q=np.asarray(tri[i]);n=np.asarray(f["outward"]);t=np.array([-n[1],n[0]])
            u=(q[:,:2]-f["start"])@t
            require(m["triangles"][i][0]=="wall" and np.max(np.abs((q[:,:2]-f["start"])@n))<EPS and u.min()>=-EPS and u.max()<=f["length"]+EPS and abs(q[:,2].min()-w["z0"])<EPS and abs(q[:,2].max()-w["z1"])<EPS and np.dot(normal(q)[:2],n)>.99999,"wall geometry or orientation")
        for i,o in enumerate(f["openings"]):
            fl=o["floor"];z=o["z"];h=o["height"];u=o["u"];width=o["width"]
            require(f["floor_interval"][0]<=fl<f["floor_interval"][1] and u>=0 and width>0 and h>0 and u+width<=f["length"]+EPS and a["floor_levels"][fl]-EPS<=z and z+h<=a["floor_levels"][fl+1]+EPS,"opening bounds")
            require(all(u+width<=q["u"]+EPS or q["u"]+q["width"]<=u+EPS or z+h<=q["z"]+EPS or q["z"]+q["height"]<=z+EPS for q in f["openings"][:i]),"opening overlap")
    require(sorted(all_indices)==[i for i,(r,_) in enumerate(m["triangles"]) if r=="wall"],"wall triangle ownership")
    for sec in ("lower","upper"):
        covered=unary_union([LineString([f["start"],f["end"]]) for f in a["facades"] if f["section"]==sec and f["party"]])
        require(all(q.difference(covered.buffer(EPS)).length<1e-6 for q in party),"party coverage")
    return tri,volume

def prism(poly,z,Z):
    """Closed solid with metric XY caps and non-overlapping side triangles."""
    poly=orient(poly,1.)
    result=[]
    for t in constrained_delaunay_triangles(poly).geoms:
        for h,sign in ((z,-1.),(Z,1.)):
            pts=list(orient(t,sign).exterior.coords)[:-1]
            result.append([(*p,h) for p in pts])
    for ring in [poly.exterior,*poly.interiors]:
        points=list(ring.coords)
        for a,b in zip(points,points[1:]):
            result.extend([[(*a,z),(*b,z),(*b,Z)],[(*a,z),(*b,Z),(*a,Z)]])
    manifold(result)
    return result

def guard_parts(spec,m,a):
    regions=[r for r in m["roof_regions"] if r["role"]=="terrace"]
    require(len(regions)==len(a["terraces"]),"terrace regions mismatch")
    byid={f["id"]:f for f in a["facades"]}
    party=_party(spec);out=[];records=[]
    for t,r in zip(a["terraces"],regions,strict=True):
        poly=Polygon(r["exterior"],r["holes"])
        edges=[LineString([q["start"],q["end"]]) for q in t["guards"]]
        z=r["z"];landing=Polygon(t["landing"])
        require(t["z"]==z and edges and poly.buffer(EPS).covers(landing),"landing outside terrace")
        upper=Polygon(m["sections"][1]["polygon"])
        expected=poly.boundary.difference(upper.boundary.buffer(EPS))
        edge_union=unary_union(edges)
        require(expected.difference(edge_union.buffer(EPS)).length<1e-5 and edge_union.difference(poly.boundary.buffer(EPS)).length<1e-5,"incomplete exposed guard edges")
        require(all(q.difference(upper.boundary.buffer(EPS)).length>EPS for q in edges),"guard crosses upper wall")
        # Inward closed parapet footprint, one continuous union per terrace.
        # Mitre joins and clipped ends cover the true fall edge, not fictitious
        # rectangular decks. No external projection or double side faces.
        solid=poly.intersection(edge_union.buffer(GUARD_WIDTH,cap_style=2,join_style=2))
        solid=set_precision(solid,1e-8).simplify(2e-7,preserve_topology=True)
        require(not solid.is_empty and solid.is_valid and poly.buffer(EPS).covers(solid),"guard outside supporting roof")
        require(expected.difference(solid.buffer(EPS)).length<1e-5,"physical guard gap")
        require(solid.distance(landing)>.025,"guard blocks landing")
        require(all(solid.intersection(q).length<1e-5 for q in party),"guard overlaps party edge")
        f=byid[t["access_facade"]]
        doors=[o for o in f["openings"] if o["id"]==t["access_opening"]]
        require(f["section"]=="upper" and not f["party"] and len(doors)==1 and doors[0]["role"]=="door" and doors[0].get("access_kind")=="terrace" and abs(doors[0]["z"]-z-.08)<EPS,"unsupported terrace door")
        count=0
        for i,g in enumerate(polys(solid)):
            tri=prism(g,z,z+GUARD_HEIGHT);count+=len(tri)
            out.append(dict(module=t["id"]+f":physical_guard:{i}",role="parapet",kind="terrace_guard",family="concrete",triangles=tri,
                            uv=[[(p[0],p[2]) if abs(normal(q)[0])<abs(normal(q)[1]) else (p[1],p[2]) for p in q] for q in tri]))
        records.append(dict(id=t["id"],door=t["access_opening"],facade=f["id"],guard_triangles=count,guard_length_m=t["guard_length_m"],guard_height_m=GUARD_HEIGHT,landing_area_m2=landing.area))
    return out,records

def canonical(spec):
    require(spec["building_id"] in IDS and spec.get("archetype_lane")=="hotels","unapproved occupied case")
    m=massing_probe.mesh(spec);a=section_architecture.build(spec)
    require(m is not None and a is not None,"ineligible occupied case")
    tris,vol=validate(spec,m,a)
    mapping={i:f for f in a["facades"] for i in f["triangle_indices"]}
    parts={}
    for i,((r,_),q) in enumerate(zip(m["triangles"],tris)):
        if r=="wall":
            f=mapping[i];mid=f["shell_wall_id"];role="wall";family="wall"
            n=f["outward"];t=np.array([-n[1],n[0]])
            uv=[(float(np.dot(p[:2],t)),p[2]) for p in q]
        else:
            role="base" if r=="base" else "roof"
            mid=spec["building_id"]+":probe:"+r
            if r=="terrace":
                pt=Polygon([p[:2] for p in q]);rs=[j for j,x in enumerate(m["roof_regions"]) if x["role"]=="terrace" and Polygon(x["exterior"],x["holes"]).buffer(EPS).covers(pt)]
                require(len(rs)==1,"terrace roof triangle mapping");mid+=f":{rs[0]}"
            family="concrete" if r=="base" else "terrace_paving" if r=="terrace" else "roof"
            uv=[p[:2] for p in q]
        part=parts.setdefault((mid,role),dict(module=mid,role=role,kind="shell",family=family,triangles=[],uv=[]))
        part["triangles"].append(q);part["uv"].append(uv)
    guards,records=guard_parts(spec,m,a)
    return dict(shell=m,architecture=a,parts=list(parts.values()),guards=guards,guard_records=records,volume_m3=vol)

def tier_recipe(spec,plan,baseline,tier):
    require(tier in TIERS,"invalid tier")
    shell=deepcopy(plan["parts"]);guards=deepcopy(plan["guards"]);faces=deepcopy(plan["architecture"]["facades"])
    total=sum(len(p["triangles"]) for p in shell+guards)
    accessible=total<=BUDGETS[tier]
    require(accessible or tier=="Far","protected occupied roof exceeds Near/Lite cap")
    if not accessible:
        guards=[]
        for f in faces:f["openings"]=[o for o in f["openings"] if o.get("access_kind")!="terrace"]
        # Exposed lower roof is not represented as a walkable terrace here.
        for p in shell:
            if p["family"]=="terrace_paving":p["family"]="roof"
    parts=shell+guards
    keys=sorted((p["module"],p["role"],-1) for p in parts)
    require(len(keys)==len(set(keys)),"duplicate semantic keys")
    year=spec["geo"].get("construction_year")
    recipe=dict(id=spec["building_id"],use="hotel",
        decision={"archetype":{"id":spec["archetype"]},"actual_roof":"flat"},
        architecture=dict(facades=faces,profile=baseline["profile"],floor_levels=plan["architecture"]["floor_levels"]),
        parts=parts,roof_appearance=baseline.get("roof_appearance"),
        building_condition={"construction_year":year} if year else None)
    count=sum(len(p["triangles"]) for p in parts)
    require(0<count<=BUDGETS[tier],"tier triangle cap")
    return dict(plan=recipe,keys=keys),dict(triangles=count,semantic_keys=len(keys),
        accessible_terraces=accessible,guard_triangles=sum(len(p["triangles"]) for p in guards),
        shell_triangles=sum(len(p["triangles"]) for p in shell),suppressed_access=[] if accessible else [t["door"] for t in plan["guard_records"]])

def surface_material(part):
    # Exact existing Blender shell terrace role routing: roof union stays
    # semantic roof, but class 5/11 paving is rendered through concrete.
    return "concrete" if part["role"]=="roof" and part["family"]=="terrace_paving" else MAT[part["role"]]

def encode(recipe,material_for=surface_material,quantized_normals=False):
    keys={tuple(k):i for i,k in enumerate(recipe["keys"])};rows=defaultdict(list)
    for part in recipe["plan"]["parts"]:
        idx=keys[(part["module"],part["role"],-1)]
        for tri,uv in zip(part["triangles"],part["uv"],strict=True):
            n=normal(np.asarray(tri,dtype='<f4')) if quantized_normals else normal(tri)
            for p,tc in zip(tri,uv,strict=True):rows[material_for(part)].append((p,n,tc,(idx,0)))
    blob=bytearray(struct.pack("<4si",b"PCG2",len(rows)))
    for mat,rr in sorted(rows.items()):
        s=mat.encode("ascii");n=len(rr)
        blob+=struct.pack("<i",len(s))+s+struct.pack("<ii",n,n)
        for i,w in enumerate((3,3,2,2)):blob+=np.asarray([row[i] for row in rr],dtype="<f4").reshape(n,w).tobytes()
        blob+=np.arange(n,dtype="<i4").tobytes()
    return bytes(blob),len(rows)

def roundtrip(blob,recipe,material_for=surface_material,allowed_materials=None,solid_kinds=("terrace_guard",)):
    """Independent PCG2 decoder, verify every float32 triangle, UV and key."""
    off=0
    def unpack(fmt):
        nonlocal off
        require(off+struct.calcsize(fmt)<=len(blob),"truncated PCG2")
        a=struct.unpack_from(fmt,blob,off);off+=struct.calcsize(fmt);return a
    def arr(dtype,n):
        nonlocal off
        d=np.dtype(dtype);require(0<=n<=100000 and off+n*d.itemsize<=len(blob),"bad PCG2 array")
        a=np.frombuffer(blob,dtype=d,count=n,offset=off);off+=a.nbytes;return a
    allowed=set(MAT.values()) if allowed_materials is None else set(allowed_materials)
    magic,n=unpack("<4si");require(magic==b"PCG2" and 0<n<=len(allowed),"PCG2 header")
    expected={}
    for part in recipe["plan"]["parts"]:
        idx=[tuple(k) for k in recipe["keys"]].index((part["module"],part["role"],-1))
        expected[idx]=(part,material_for(part))
    seen=defaultdict(list);mats=set()
    for _ in range(n):
        size,=unpack("<i");require(0<size<=32 and off+size<=len(blob),"material name")
        mat=blob[off:off+size].decode("ascii");off+=size
        require(mat in allowed and mat not in mats,"unexpected material");mats.add(mat)
        vc,ic=unpack("<ii");require(0<vc==ic<=6600 and ic%3==0,"index count")
        p,no,uv,layout=[arr("<f4",vc*d).reshape(vc,d) for d in (3,3,2,2)]
        ix=arr("<i4",ic)
        require(np.array_equal(ix,np.arange(vc)) and np.isfinite(np.c_[p,no,uv,layout]).all(),"mesh index or finite field")
        for j in range(0,vc,3):
            k=int(layout[j,0]);require(k in expected and np.all(layout[j:j+3]==[k,0]),"semantic key mismatch")
            part,material=expected[k];require(mat==material,"wrong material role")
            at=len(seen[k]);require(at<len(part["triangles"]),"extra triangle")
            require(np.array_equal(p[j:j+3],np.asarray(part["triangles"][at],dtype="<f4")) and np.array_equal(uv[j:j+3],np.asarray(part["uv"][at],dtype="<f4")),"vertex or UV mismatch")
            require(np.max(np.abs(no[j:j+3]-normal(p[j:j+3])))<FLOAT_EPS,"native normal mismatch")
            seen[k].append(p[j:j+3].astype(float).tolist())
    require(off==len(blob) and set(seen)==set(expected),"unmapped native key")
    require(all(len(seen[k])==len(expected[k][0]["triangles"]) for k in seen),"missing triangle")
    shell=[t for k,ts in seen.items() if expected[k][0]["kind"]=="shell" for t in ts]
    vol=manifold(shell)
    for k,ts in seen.items():
        if expected[k][0]["kind"] in solid_kinds:manifold(ts)
    return dict(triangles=sum(map(len,seen.values())),semantic_keys=len(seen),surfaces=n,quantized_shell_volume_m3=vol,sha256=hashlib.sha256(blob).hexdigest())

def export_case(spec,baseline,dest):
    # Caller supplies reviewed baseline plan for roof/profile metadata only.
    for key in ("building_id","footprint","geo","floors","top_m","eave_m","seed","party_edges","obstacles"):
        require(baseline[key]==spec[key],f"baseline source mismatch: {key}")
    require(baseline.get("archetype_lane")=="hotels" and baseline["roof_actual"]=="flat","not reviewed hotel baseline")
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    plan=canonical(spec);report={}
    for tier in TIERS:
        recipe,meta=tier_recipe(spec,plan,baseline,tier)
        blob,surfaces=encode(recipe);decoded=roundtrip(blob,recipe)
        require(decoded["triangles"]==meta["triangles"] and decoded["semantic_keys"]==meta["semantic_keys"] and decoded["surfaces"]==surfaces,"roundtrip counts")
        require(math.isclose(decoded["quantized_shell_volume_m3"],plan["volume_m3"],rel_tol=2e-6,abs_tol=1e-4),"float32 shell volume drift")
        suffix="" if tier=="Near" else "-"+tier
        (dest/(tier+".pcgm")).write_bytes(blob)
        (dest/("semantic-input"+suffix+".json")).write_text(json.dumps(recipe,allow_nan=False),encoding="utf-8")
        report[tier]=dict(meta,**decoded,components=[])
    # Metadata separate from shared production plan; no shared dispatch.
    # Do not publish the old extrusion as if it were the occupied shell.
    metadata={k:baseline[k] for k in ("building_id","use","archetype","footprint","geo","floors","top_m","eave_m","seed","roof_actual","party_edges","obstacles","archetype_lane","profile")}
    metadata.update(occupied_section_experiment=True,occupied_sections=plan["architecture"]["sections"],
                    occupied_terraces=plan["guard_records"],facades=plan["architecture"]["facades"],floor_levels=plan["architecture"]["floor_levels"])
    (dest/"plan.json").write_text(json.dumps(metadata,allow_nan=False),encoding="utf-8")
    (dest/"occupied-plan.json").write_text(json.dumps(plan,allow_nan=False),encoding="utf-8")
    (dest/"mesh-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report
