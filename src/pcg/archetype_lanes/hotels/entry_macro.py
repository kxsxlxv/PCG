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

def _box(p,a,T,N):
    q=local(points(p),a,T,N);lo,hi=q.min(0),q.max(0)
    _require(len(p["triangles"])==12 and p["kind"]=="solid","nonrectangular component")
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
    _require(p["surface_material"]=="concrete" and abs(lo[1])<EPS and abs(hi[1]-3.6)<EPS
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
    old=gallery.make_part(p["module"],p["role"],p["surface_material"],p["triangles"],p["kind"],p["family"])
    _require(old==p,"unsupported original UV/part layout")
    ts=np.asarray(p["triangles"],float).copy()
    q=local(ts.reshape(-1,3),a,T,N).reshape(ts.shape)
    sign=np.where(abs(q[:,:,0]-lo[0])<EPS,-1.,1.)
    ts[:,:,:2]+=sign[:,:,None]*EXTENSION*T
    new=gallery.make_part(p["module"],p["role"],p["surface_material"],ts.tolist(),p["kind"],p["family"])
    nlo,nhi=_box(new,a,T,N)
    _require(np.allclose(nlo,[U,*lo[1:]],atol=EPS,rtol=0) and np.allclose(nhi,[V,*hi[1:]],atol=EPS,rtol=0),"transformed bounds")
    trial=deepcopy(recipe)
    trial["plan"]["parts"][parts.index(p)]=new
    gallery.audit_solid_envelopes(trial["plan"]["parts"])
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
        _require(_entry(recipes["Near"])==_entry(recipes["Lite"])==_entry(recipes["Far"]),"entry parity")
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
