"""V6 full flat-GIS PCG2 export, independent LOD, no shared dispatch.

The five approved research fixtures only. Do not mix with V5 occupied massing.
Shared PCS1 compiler is a separate native-side preflight.
"""
from collections import defaultdict
from copy import deepcopy
from dataclasses import asdict
import json
import math
from pathlib import Path
import numpy as np
from shapely.geometry import Polygon,LineString
from shapely.ops import unary_union
from pcg import adler
from pcg.footprint import Footprint
from . import design,gallery_lod_probe as gallery,corner_gallery_probe as corner
from . import occupied_export as binary

IDS=frozenset("osm:way:"+x for x in ("207637471","260633950","260633951","207638211","207637857"))
MATS={"wall","roof","concrete","balcony_slab","guard"}
EPS=1e-6
def need(ok,msg):
    if not ok:raise ValueError(msg)
def material_for(p):return p["surface_material"]
def volume(ts):return binary.manifold(ts)
def make_part(mid,role,material,ts,kind="solid",family=None,uv=None):
    need(material in MATS and ts,"part")
    ts=[np.asarray(t,dtype=float).tolist() for t in ts]
    for t in ts:
        need(float(np.dot(binary.normal(t),binary.normal(np.asarray(t,dtype="<f4"))))>.9999,"float32 orientation drift")
    if kind=="solid":volume(ts);volume(np.asarray(ts,dtype="<f4").astype(float).tolist())
    if uv is None:
        uv=[]
        for t in ts:
            n=binary.normal(t);ax=int(np.argmax(np.abs(n)));axes=[i for i in range(3) if i!=ax]
            uv.append([[p[i] for i in axes] for p in t])
    return dict(module=mid,role=role,kind=kind,family=family or material,surface_material=material,triangles=ts,uv=uv)
def roundtrip(blob,recipe):
    return binary.roundtrip(blob,recipe,material_for,MATS,("solid",))
def point(f,u,d):return tuple(float(v) for v in f.point(u,0,-d)[:2])
def rect(f,u,U,d0,d1):return Polygon([point(f,x,d) for x,d in ((u,d0),(U,d0),(U,d1),(u,d1))])

def shell_parts(baseline,faces,host):
    shell=baseline["shell"];verts=shell["vertices"];parts=[];caps=defaultdict(list)
    for s in shell["surfaces"]:
        role=s["role"];mid=s["id"];v=[verts[i] for i in s["verts"]]
        need(role in ("wall","roof","base") and len(v) in (3,4),"unsupported shell face")
        ts=[[v[0],v[i],v[i+1]] for i in range(1,len(v)-1)]
        if role=="wall":
            f=faces[mid.replace(":wall:",":facade:")]
            n=np.asarray(f.outward);t=np.array([-n[1],n[0]])
            need(all(np.dot(binary.normal(q)[:2],n)>.99999 for q in ts),"shell normal")
            uv=[[(float(np.dot(p[:2],t)),p[2]) for p in q] for q in ts]
        else:
            need(all(binary.normal(q)[2]*(1 if role=="roof" else -1)>.99999 for q in ts),"cap normal")
            caps[role].extend(Polygon([p[:2] for p in q]) for q in ts)
            uv=[[p[:2] for p in q] for q in ts]
        parts.append(make_part(mid,role,"concrete" if role=="base" else role,ts,"shell",uv=uv))
    for role,ps in caps.items():
        union=unary_union(ps)
        need(union.symmetric_difference(host).area<1e-5 and abs(sum(p.area for p in ps)-union.area)<1e-5,"cap union")
    need(set(caps)=={"roof","base"},"caps")
    need(math.isclose(volume([t for p in parts for t in p["triangles"]]),host.area*baseline["eave_m"],rel_tol=1e-9,abs_tol=1e-6),"shell volume")
    return parts

def guard_part(mid,ts):
    uv=[]
    for i in range(0,len(ts),2):
        a,b=ts[i:i+2];p,q,r=a;s,t,u=b
        need(np.allclose(p,s) and np.allclose(r,t),"guard quad split")
        span=math.dist(p,q)
        uv.extend([[(0,0),(span,0),(span,1)],[(0,0),(span,1),(0,1)]])
    return make_part(mid,"slab","guard",ts,"guard_sheet",family="balcony_slab",uv=uv)

def make_deck(m,faces,levels):
    f=faces[m["facade"]];u,U,z,Z,d=m["u"],m["U"],m["z"],m["Z"],m["d1"]
    poly=rect(f,u,U,0,d);h=m["guard"]
    fl=min(range(len(levels)),key=lambda i:abs(levels[i]-z))
    choices=[o for o in f.openings if o.role=="window" and o.floor==fl and u+.07<o.u and o.u+o.width<U-.07]
    need(choices and not f.party and not f.courtyard and m["d0"]==0 and h>=.95,"unsupported Near source deck")
    o=min(choices,key=lambda o:abs(o.u+o.width/2-(u+U)/2))
    doorz=levels[fl]+.17;need(abs(doorz-Z)<EPS,"door threshold")
    landing=rect(f,o.u,o.u+o.width,.01,d-.04)
    need(poly.buffer(EPS).covers(landing) and landing.area>=.3,"Near landing")
    def pos(x,y,H):return (*point(f,x,y),H)
    guards=[]
    for (x,y),(X,Y) in (((u,0),(u,d)),((u,d),(U,d)),((U,d),(U,0))):
        A,B,C,D=pos(x,y,Z),pos(X,Y,Z),pos(X,Y,Z+h),pos(x,y,Z+h)
        guards.extend([[A,B,C],[A,C,D]])
    return dict(id=m["id"],facades=[f.id],polygon=list(poly.exterior.coords)[:-1],rear=[point(f,u,0),point(f,U,0)],floor=fl,z=z,Z=Z,
        depth=d,guard_height=h,original_ids=[m["id"]],slab=binary.prism(poly,z,Z),guards=guards,
        doors=[dict(id=o.id,facade=f.id,floor=fl,u=o.u,width=o.width,z=doorz,height=min(2.13,levels[fl+1]-doorz-.09))])

def deck_parts(m,mid,faces,host,obstacles):
    poly=Polygon(m["polygon"]);rear=LineString(m["rear"]);z,Z,h=m["z"],m["Z"],m["guard_height"]
    need(poly.is_valid and poly.intersection(host).area<EPS and all(poly.intersection(o).area<EPS for o in obstacles),"deck support collision")
    need(host.boundary.buffer(EPS).covers(rear) and rear.length>.1 and h>=.95,"unsupported rear")
    edges=[]
    for i in range(0,len(m["guards"]),2):
        a,b=m["guards"][i:i+2]
        need(all(abs(v[2]-Z)<EPS for v in a[:2]) and abs(a[2][2]-Z-h)<EPS and abs(b[2][2]-Z-h)<EPS,"guard height")
        edges.append(LineString([a[0][:2],a[1][:2]]))
    covered=unary_union([rear,*edges])
    need(poly.boundary.difference(covered.buffer(EPS)).length<EPS and covered.difference(poly.boundary.buffer(EPS)).length<EPS,"guard boundary")
    for d in m["doors"]:
        f=faces[d["facade"]];need(not f.party and not f.courtyard and abs(d["z"]-Z)<EPS,"door support")
        land=rect(f,d["u"],d["u"]+d["width"],.01,m["depth"]-.04)
        need(land.area>=.3 and poly.buffer(EPS).covers(land),"door landing")
    need(math.isclose(volume(m["slab"]),poly.area*(Z-z),rel_tol=1e-8,abs_tol=1e-6),"deck solid")
    return [make_part(mid,"slab","balcony_slab",m["slab"]),guard_part(mid+":guard",m["guards"])]

def fixed_part(m,faces,host,obstacles):
    if "corners" in m:
        poly=Polygon(m["corners"])
        need(host.buffer(EPS).covers(poly),"roof detail unsupported")
    else:
        f=faces[m["facade"]];poly=rect(f,m["u"],m["U"],m["d0"],m["d1"])
        need(not f.party and poly.intersection(host).area<EPS and all(poly.intersection(o).area<EPS for o in obstacles),"facade detail collision")
    need(poly.is_valid and poly.area>0 and not m.get("guard") and not m.get("steps"),"unsupported fixed part")
    p=make_part(m["id"],m["kind"],m["material"],binary.prism(poly,m["z"],m["Z"]))
    need(len(p["triangles"])==m.get("tris",12),"fixed count")
    return p

def audit_solid_envelopes(parts):
    # Independently inspect actual emitted parts, including retained V4
    # fixed modules. A roof detail may embed its base in the host roof;
    # but no two detachable components may occupy the same volume.
    solids={p["module"]:p for p in parts if p["kind"]=="solid"}
    guards={p["module"]:p for p in parts if p["kind"]=="guard_sheet"}
    need(len(solids)==sum(p["kind"]=="solid" for p in parts) and len(guards)==sum(p["kind"]=="guard_sheet" for p in parts),"duplicate component")
    need(all(k.endswith(":guard") and k[:-6] in solids and solids[k[:-6]]["role"]=="slab" for k in guards),"orphan guard")
    for quantized in (False,True):
        envelopes=[]
        tol=1e-4 if quantized else 1e-6
        for key,p in solids.items():
            tris=np.asarray(p["triangles"],dtype="<f4" if quantized else float).astype(float)
            polys=[Polygon(t[:,:2]) for t in tris]
            footprint=unary_union([q for q in polys if q.area>1e-10])
            need(footprint.is_valid and footprint.area>0,"solid footprint")
            z,Z=float(tris[:,:,2].min()),float(tris[:,:,2].max())
            g=guards.get(key+":guard")
            if g:
                gt=np.asarray(g["triangles"],dtype="<f4" if quantized else float).astype(float)
                need(abs(float(gt[:,:,2].min())-Z)<tol,"guard base")
                Z=float(gt[:,:,2].max())
            envelopes.append((key,z,Z,footprint))
        for i,(k,z,Z,p) in enumerate(envelopes):
            for l,w,W,q in envelopes[:i]:
                if z<W-tol and w<Z-tol:
                    need(p.intersection(q).area<=tol,"actual detachable component overlap "+k+" / "+l)
    return len(solids),len(guards)


def eligibility(spec,baseline):
    if spec.get("archetype_lane")!="hotels" or spec.get("use")!="hotel":return "not tagged hotel"
    if spec.get("archetype") not in ("resort_room_wing","terraced_aparthotel","sanatorium_gallery"):return "unsupported hotel subtype"
    if spec.get("roof")!="flat" or baseline.get("roof_actual")!="flat":return "non-flat roof"
    if spec.get("area_m2",0)<600 or spec.get("floors",0)<3:return "small/non-gallery hotel"
    if spec.get("geo",{}).get("observations_osm",{}).get("building:part"):return "observed building part needs common reconciliation"
    return None

def try_build(spec,baseline):
    """Reusable opt-in integration adapter: preserve caller's common plan.
    Return explicit fallback on unsupported or geometric validation failure.
    Actual PCS1/native approval is still coordinator's integration gate.
    """
    reason=eligibility(spec,baseline)
    if reason:return dict(status="fallback",reason=reason)
    try:return dict(status="candidate",tiers=build(spec,baseline))
    except ValueError as exc:return dict(status="fallback",reason=str(exc))

def deepen_ribbons(ribbons,decks,fixed,faces,host,obstacles,target):
    """Increase nonwalkable sloped band depth only in actual free volume.
    Test against every original ribbon and already accepted widened band;
    no new triangles, altered aperture, or walkable balcony.
    """
    base=[]
    def envelope(m):
        f=faces[m["facade"]]
        return (rect(f,m["u"],m["U"],0,m["depth"]),m["z"],m["Z"])
    for m in ribbons:base.append(envelope(m))
    constraints=[(Polygon(m["polygon"]),m["z"],m["Z"]+m["guard_height"]) for m in decks]
    for m in fixed:
        poly=Polygon(m["corners"]) if "corners" in m else rect(faces[m["facade"]],m["u"],m["U"],m["d0"],m["d1"])
        constraints.append((poly,m["z"],m["Z"]))
    done=[];out=[]
    for i,m in enumerate(ribbons):
        f=faces[m["facade"]];z,Z=m["z"],m["Z"];d=m["depth"]
        original=base[i]
        chosen=m;chosen_env=original
        for depth in sorted({target,.32,.24,.18,d},reverse=True):
            if depth>target+EPS or depth<=d+EPS:continue
            shape=rect(f,m["u"],m["U"],0,depth)
            if not shape.is_valid or shape.intersection(host).area>EPS or any(shape.intersection(q).area>EPS for q in obstacles):continue
            if any(z<W-EPS and w<Z-EPS and shape.intersection(q).area>EPS for q,w,W in constraints+done+base[i+1:]):continue
            normal=np.asarray(f.outward,dtype=float);start=np.asarray(f.start,dtype=float)
            ts=[]
            for tri in m["triangles"]:
                t=[]
                for x,y,h in tri:
                    xy=np.asarray([x,y],dtype=float);proj=float((xy-start)@normal)
                    need(abs(proj)<EPS or abs(proj-d)<EPS,"ribbon plane")
                    if proj>EPS:xy=xy+normal*(depth-d)
                    t.append([float(xy[0]),float(xy[1]),h])
                ts.append(t)
            need(math.isclose(volume(ts),(m["U"]-m["u"])*depth*(Z-z)/2,rel_tol=1e-8,abs_tol=1e-7),"deeper ribbon solid")
            chosen=dict(m,depth=depth,triangles=ts);chosen_env=(shape,z,Z);break
        out.append(chosen);done.append(chosen_env)
    return out

def build(spec,baseline,max_chain=2,quality=False):
    reason=eligibility(spec,baseline);need(reason is None,reason or "case")
    for k in ("building_id","footprint","geo","floors","top_m","eave_m","seed","party_edges","obstacles"):
        need(spec[k]==baseline[k],"source drift "+k)
    fp=Footprint(spec["building_id"],spec["footprint"]["exterior"],spec["footprint"].get("holes",()))
    host=fp.polygon();obstacles=[Polygon(o["exterior"],o.get("holes",())) for o in spec["obstacles"]]
    layout,front,overrides=design.plan(fp,adler.BY_ID[spec["archetype"]],spec["floors"],spec["eave_m"],tuple(map(tuple,spec["party_edges"])),spec["seed"])
    faces={f.id:f for f in layout.facades};levels=layout.floor_levels
    a=gallery.build(spec,baseline);h=corner.build(spec,baseline,max_chain=max_chain,priority=quality)
    shell=shell_parts(baseline,faces,host)
    shell_n=sum(len(p["triangles"]) for p in shell)
    need(shell_n==h["shell_triangles"]==a["far_shell_triangles"],"shell count")
    # Use original independent full Near deck design, never Lite subset.
    near_decks=[make_deck(m,faces,levels) for m in a["near_candidate_modules"] if m.get("guard")]
    near_fixed=[m for m in a["near_candidate_modules"] if not m.get("guard")]
    near_fixed += [m for m in baseline["modules"] if "corners" in m]
    # Retain required fixed assemblies; if necessary omit only whole optional
    # non-gallery groups. No single gallery can be cut to meet Lite or Near.
    near_fixed.sort(key=lambda m:(bool(m.get("secondary")),m.get("assembly",""),m["id"]))
    selected_fixed=[];n=shell_n+18*len(near_decks)
    groups=defaultdict(list)
    for m in near_fixed:groups[m.get("assembly") or m["id"]].append(m)
    omitted=[]
    for _,ms in sorted(groups.items(),key=lambda kv:(all(m.get("secondary") for m in kv[1]),kv[0])):
        cost=sum(m.get("tris",12) for m in ms)
        if n+cost<=2200:selected_fixed.extend(ms);n+=cost
        else:
            need(all(m.get("secondary") for m in ms),"Near required full geometry exceeds cap")
            omitted.extend(m["id"] for m in ms)
    lite_fixed=[m for m in baseline["lite_modules"] if not m.get("guard") and not m.get("secondary") and m["id"] not in h["replaced_coping_ids"] and m["id"] not in h["obsolete_fixed_ids"]]
    configs={"Near":(near_decks,[],selected_fixed,[]),"Lite":(h["physical"],h["opaque"],lite_fixed,h["merged_coping"]),"Far":([],a["far_ribbons"],[],[])}
    near_source={m["id"] for m in near_decks};near_doors={d["id"]:d for m in near_decks for d in m["doors"]}
    need(len(near_source)==len(near_doors)==len(near_decks),"Near access unique")
    result={}
    for tier,(decks,ribbons,fixed,coping) in configs.items():
        if quality and tier!="Near":ribbons=deepen_ribbons(ribbons,decks,fixed,faces,host,obstacles,.42 if tier=="Lite" else .24)
        parts=deepcopy(shell);doors={};ids=set()
        for i,m in enumerate(decks):
            mid=spec["building_id"]+f":v6:{tier}:deck:{i}"
            parts+=deck_parts(m,mid,faces,host,obstacles)
            for k in m["original_ids"]:
                need(k in near_source and k not in ids,"source deck identity");ids.add(k)
            for d in m["doors"]:
                need(d["id"] in near_doors and d["id"] not in doors,"access identity")
                want=near_doors[d["id"]];need(all(d[k]==want[k] for k in ("facade","floor","u","width","z","height")),"access rectangle drift")
                doors[d["id"]]=d
        for m in ribbons:parts.append(make_part(m["id"],"belt","concrete",m["triangles"]))
        for m in fixed:parts.append(fixed_part(m,faces,host,obstacles))
        for i,m in enumerate(coping):
            poly=Polygon(m["exterior"],m["holes"]);need(host.buffer(EPS).covers(poly),"coping host")
            parts.append(make_part(spec["building_id"]+f":v6:coping:{i}","parapet","concrete",m["triangles"]))
        ff=[]
        for f in layout.facades:
            q=asdict(f);q["openings"]=[asdict(o) for o in f.openings]
            if f.id in overrides:q["profile"]=asdict(overrides[f.id])
            for o in q["openings"]:
                if o["id"] in doors:
                    d=doors[o["id"]];o.update(role="balcony_door",z=d["z"],height=d["height"])
            ff.append(q)
        need({o["id"] for f in ff for o in f["openings"] if o["role"]=="balcony_door"}==set(doors),"false elevated access")
        audit_solid_envelopes(parts)
        keys=sorted((p["module"],p["role"],-1) for p in parts);need(len(keys)==len(set(keys)),"duplicate key")
        year=spec["geo"].get("construction_year")
        plan=dict(id=spec["building_id"],use="hotel",decision={"archetype":{"id":spec["archetype"]},"actual_roof":"flat"},
            architecture=dict(facades=ff,profile=asdict(layout.profile),floor_levels=levels),parts=parts,
            roof_appearance=baseline.get("roof_appearance"),building_condition={"construction_year":year} if year else None)
        recipe=dict(plan=plan,keys=keys);blob,_=binary.encode(recipe,material_for,quantized_normals=True)
        rep=roundtrip(blob,recipe)
        need(rep["triangles"]<=binary.BUDGETS[tier],"complete mesh cap")
        need(rep["triangles"]=={"Near":n,"Lite":h["lite_triangles"],"Far":a["far_total_triangles"]}[tier],"complete mesh vs plan count")
        need(math.isclose(rep["quantized_shell_volume_m3"],host.area*spec["eave_m"],rel_tol=2e-6,abs_tol=1e-4),"quantized shell volume")
        rep.update(access_doors=sorted(doors),suppressed_access=sorted(set(near_doors)-set(doors)),source_deck_ids=sorted(ids),shell_triangles=shell_n,
            physical_decks=len(decks),opaque_bands=len(ribbons),fixed_parts=len(fixed),coping_parts=len(coping),omitted_fixed=omitted if tier=="Near" else h["obsolete_fixed_ids"] if tier=="Lite" else [],
            opening_count=sum(len(f["openings"]) for f in ff),proxy_depths=sorted({m["depth"] for m in ribbons}),
            dominant_physical_length=h["tradeoff"]["dominant_physical_length"] if tier=="Lite" else None,
            physical_original_length=h["physical_original_length"] if tier=="Lite" else None,
            retained_rhythm=h["retained_rhythm"] if tier=="Lite" else None,components=[])
        result[tier]=(recipe,blob,rep)
    need(result["Near"][2]["triangles"]>result["Lite"][2]["triangles"]>result["Far"][2]["triangles"],"independent LOD order")
    return result

def export_case(spec,baseline,dest,max_chain=2,quality=False):
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    data=build(spec,baseline,max_chain=max_chain,quality=quality);report={}
    for tier,(recipe,blob,rep) in data.items():
        suffix="" if tier=="Near" else "-"+tier
        (dest/(tier+".pcgm")).write_bytes(blob)
        (dest/("semantic-input"+suffix+".json")).write_text(json.dumps(recipe,allow_nan=False),encoding="utf-8")
        report[tier]=rep
    meta={k:baseline[k] for k in ("building_id","use","archetype","footprint","geo","floors","top_m","eave_m","seed","roof_actual","party_edges","obstacles","archetype_lane","profile")}
    meta.update(independent_gallery_experiment=True,facades=data["Near"][0]["plan"]["architecture"]["facades"],floor_levels=baseline["floor_levels"])
    (dest/"plan.json").write_text(json.dumps(meta,allow_nan=False),encoding="utf-8")
    (dest/"mesh-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report
