"""Hotel V3 R2: paired arrival-canopy proportion pilot, explicit opt-in.

Existing 6.5m porte-cochere only. Widen to 8.0m, with original supports,
depth, underside and topology. Hypothesis, not surveyed or structural design.
No shared dispatch, roof/door/room/finish changes or added triangles.
"""
from copy import deepcopy
import numpy as np
from shapely.geometry import Polygon,MultiPoint
from . import gallery_export as gallery
from .hotel_v3 import PAIR,TIERS,axes,local,points,world_box,footer_prior

EPS=1e-5
EXTENSION=.75
GUARD=.05

def _require(ok,why):
    if not ok:raise ValueError(why)

def _legacy(p):
    return p["kind"]=="detail" and p["family"]=="concrete" and "surface_material" not in p and p["role"] in ("porte_cochere","post")

def _validate_component(p):
    _require(_legacy(p) or (p["kind"]=="solid" and p.get("surface_material")=="concrete"),"unsupported original component schema")
    gallery.binary.manifold(p["triangles"])
    gallery.binary.manifold(np.asarray(p["triangles"],dtype="<f4").astype(float).tolist())

def _box(p,a,T,N):
    q=local(points(p),a,T,N);lo,hi=q.min(0),q.max(0)
    _validate_component(p)
    _require(len(p["triangles"])==12,"nonrectangular component")
    _require(all(min(abs(x[j]-lo[j]),abs(x[j]-hi[j]))<EPS for x in q for j in range(3)),"nonrectangular vertices")
    _require(abs(MultiPoint(q[:,:2]).convex_hull.area-(hi[0]-lo[0])*(hi[1]-lo[1]))<EPS,"nonrectangular footprint")
    return lo,hi

def _entry(recipe):
    arch=recipe["plan"]["architecture"]
    pairs=[(f,o) for f in arch["facades"] for o in f["openings"] if o["role"]=="door"]
    _require(len(pairs)==1,"entry identity")
    f,o=pairs[0]
    _require(not f["party"] and not f["courtyard"] and o["floor"]==0 and f["length"]>=30,"unsupported entry facade")
    return f,o

def _tier(spec,recipe):
    f,o=_entry(recipe);a,T,N=axes(f)
    parts=recipe["plan"]["parts"]
    prefix=f["id"]+":a02:"
    can=[p for p in parts if p["module"].startswith(prefix) and p["role"]=="porte_cochere"]
    _require(len(can)==1,"exactly one existing porte-cochere required")
    p=can[0];lo,hi=_box(p,a,T,N)
    _require(abs(lo[1])<EPS and abs(hi[1]-3.6)<EPS
             and abs(hi[0]-lo[0]-6.5)<EPS and abs(hi[2]-lo[2]-.28)<EPS,"unsupported original canopy")
    _require(abs((lo[0]+hi[0])/2-(o["u"]+o["width"]/2))<EPS and lo[2]>=o["z"]+o["height"]+.10,"existing door clearance")
    _require(hi[2]<=recipe["plan"]["architecture"]["floor_levels"][1]-.025+EPS,"floor clearance")
    supports=[q for q in parts if q["module"].startswith(prefix) and q["role"]=="post"]
    _require(len(supports)==2,"exact original supports required")
    ss=sorted([_box(q,a,T,N) for q in supports],key=lambda q:q[0][0])
    for L,H in ss:
        _require(abs(L[2])<EPS and abs(H[2]-lo[2])<EPS and np.allclose((H-L)[:2],[.32,.32],atol=EPS,rtol=0),"post base/contact")
        _require(L[0]>=lo[0]-EPS and H[0]<=hi[0]+EPS and L[1]>=lo[1]-EPS and H[1]<=hi[1]+EPS,"support footprint")
    U,V=lo[0]-EXTENSION,hi[0]+EXTENSION
    _require(U>=.30 and V<=f["length"]-.30,"corner setback")
    _require(ss[0][0][0]-U<=1.0+EPS and V-ss[1][1][0]<=1.0+EPS,"excess outer overhang")
    host=Polygon(spec["footprint"]["exterior"],spec["footprint"].get("holes",()))
    obstacles=[Polygon(q["exterior"],q.get("holes",())) for q in spec["obstacles"]]
    whole=world_box(a,T,N,U,V,lo[1],hi[1])
    _require(host.is_valid and whole.intersection(host).area<EPS and not any(whole.intersection(q).area>EPS for q in obstacles),"host or GIS obstacle")
    # Only new wings: original canopy-to-post contacts remain byte-identical.
    for u,v in ((U,lo[0]),(hi[0],V)):
        wing=world_box(a,T,N,u,v,lo[1],hi[1])
        for op in f["openings"]:
            _require(not (min(v,op["u"]+op["width"]+GUARD)>max(u,op["u"]-GUARD)+EPS
                      and min(hi[2],op["z"]+op["height"]+GUARD)>max(lo[2],op["z"]-GUARD)+EPS),
                     "protected opening clearance")
        for q in parts:
            if q is p or q["kind"]=="shell":continue
            pp=points(q)
            if pp[:,2].max()<=lo[2]+EPS or pp[:,2].min()>=hi[2]-EPS:continue
            _require(MultiPoint(pp[:,:2]).convex_hull.intersection(wing).area<=EPS,"new wing intersects existing part "+q["module"])
    # Preserve world-projected texture scale. Unsupported UV layouts fall back.
    # Explicit world-axis UV contract for both exporters. Do not normalize
    # legacy records to solid or assign an invented surface_material.
    def uv_project(ts):
        result=[]
        for tri in ts:
            n=gallery.binary.normal(tri)
            ax=int(np.argmax(np.abs(n)));ii=[j for j in range(3) if j!=ax]
            result.append([[float(x[j]) for j in ii] for x in tri])
        return result
    _require(uv_project(p["triangles"])==p["uv"],"unsupported original UV/part layout")
    ts=np.asarray(p["triangles"],float).copy()
    q=local(ts.reshape(-1,3),a,T,N).reshape(ts.shape)
    sign=np.where(abs(q[:,:,0]-lo[0])<EPS,-1.,1.)
    ts[:,:,:2]+=sign[:,:,None]*EXTENSION*T
    new=deepcopy(p)
    new["triangles"]=ts.tolist()
    new["uv"]=uv_project(new["triangles"])
    if not _legacy(p):
        _require(new==gallery.make_part(p["module"],p["role"],p["surface_material"],ts.tolist(),p["kind"],p["family"]),"solid exporter parity")
    _validate_component(new)
    nlo,nhi=_box(new,a,T,N)
    _require(np.allclose(nlo,[U,*lo[1:]],atol=EPS,rtol=0) and np.allclose(nhi,[V,*hi[1:]],atol=EPS,rtol=0),"transformed bounds")
    trial=deepcopy(recipe)
    trial["plan"]["parts"][parts.index(p)]=new
    gallery.audit_solid_envelopes(trial["plan"]["parts"])
    # The legacy format does not participate in gallery's solid-only audit.
    # Independently validate widened canopy against all detachable parts
    # (including the old volume); contact at post tops is allowed, overlap not.
    new_poly=world_box(a,T,N,U,V,lo[1],hi[1])
    for q in trial["plan"]["parts"]:
        if q is new or q["kind"]=="shell":continue
        pp=points(q)
        if pp[:,2].max()<=lo[2]+EPS or pp[:,2].min()>=hi[2]-EPS:continue
        _require(MultiPoint(pp[:,:2]).convex_hull.intersection(new_poly).area<=EPS,"whole canopy overlap "+q["module"])
    _require(trial["keys"]==recipe["keys"] and trial["plan"]["architecture"]==recipe["plan"]["architecture"],"protected plan")
    _require(sum(len(q["triangles"]) for q in trial["plan"]["parts"])==sum(len(q["triangles"]) for q in parts),"triangle drift")
    return trial,dict(module=p["module"],facade=f["id"],door=o["id"],before_bounds=[lo.tolist(),hi.tolist()],
        after_bounds=[nlo.tolist(),nhi.tolist()],posts=[x["module"] for x in supports],
        post_bounds=[[L.tolist(),H.tolist()] for L,H in ss],before_width_m=6.5,after_width_m=8.,
        projected_area_before_m2=6.5*3.6,projected_area_after_m2=8.*3.6,triangles=12)

def propose(spec,recipes,enabled=False):
    """No default activation. Case-level Near/Lite atom; caller enforces pair."""
    if not enabled or spec["building_id"] not in PAIR:
        return deepcopy(recipes),dict(status="fallback",reason="disabled or outside paired pilot")
    try:
        footer_prior(spec) # identity only; do not use or mutate footer
        _require(all(recipes[t]["plan"]["id"]==spec["building_id"] and recipes[t]["plan"]["use"]=="hotel" for t in TIERS),"recipe identity")
        n,l,f=(_entry(recipes[t]) for t in TIERS)
        _require(n==l,"Near/Lite entry facade parity")
        _require(n[1]==f[1] and {k:v for k,v in n[0].items() if k!="openings"}==
                 {k:v for k,v in f[0].items() if k!="openings"},"Far ground entry/face parity")
        # A verified existing Far balcony-door->window representation is
        # not a new edit: preserve all original per-tier openings byte-for-byte.
        a0={o["id"]:o for o in n[0]["openings"]};a1={o["id"]:o for o in f[0]["openings"]}
        _require(len(a0)==len(n[0]["openings"])==len(a1)==len(f[0]["openings"]) and set(a0)==set(a1),"Far aperture roster")
        for key,o in a0.items():
            q=a1[key]
            _require(o["floor"]==q["floor"] and (o==q or
                (o["floor"]>0 and o["role"]=="balcony_door" and q["role"]=="window")),"unsupported Far aperture difference")
        out=deepcopy(recipes);rows={}
        for t in ("Near","Lite"):out[t],rows[t]=_tier(spec,recipes[t])
        a,b=rows["Near"],rows["Lite"]
        _require(a["module"]==b["module"] and a["posts"]==b["posts"] and
                 np.allclose(a["before_bounds"],b["before_bounds"],atol=EPS,rtol=0) and
                 np.allclose(a["after_bounds"],b["after_bounds"],atol=EPS,rtol=0) and
                 np.allclose(a["post_bounds"],b["post_bounds"],atol=EPS,rtol=0),"Near/Lite geometry parity")
        _require(out["Far"]==recipes["Far"],"Far drift")
        return out,dict(status="candidate",tiers=rows,far_unchanged=True,activation=False,
            note="Arrival canopy design prior only. Original support contacts retained; no structural or observed access claim.")
    except (ValueError,AssertionError) as ex:
        return deepcopy(recipes),dict(status="fallback",reason=str(ex),activation=False)
