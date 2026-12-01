"""Hotel V3 R1: private, deterministic existing-contract pilots.

No shared dispatch. No arbitrary style reassignment, extra floors or false
access. All values are explicit design hypotheses, not photogrammetry.
"""
from copy import deepcopy
import math
import numpy as np
from shapely.geometry import Polygon, MultiPoint, box
from shapely.ops import unary_union
from . import gallery_export as gallery

TIERS=("Near","Lite","Far")
EPS=1e-5
PAIR=("osm:way:207637526","osm:way:207637471")
BRIDGE="osm:way:207638211"
PILOTS=("osm:way:207637471","osm:way:207637857")

def footer_prior(spec):
    """Separate source-backed experimental footer input from observed facts.

    Grey is a lexical tag: midpoint sRGB .5 and .35 confidence are chosen
    design priors, not measured reflectance. Bridge date is project-level
    published completion, not a surveyed renovation or deterioration score.
    """
    bid=spec["building_id"]
    tags=spec.get("geo",{}).get("observations_osm",{})
    if bid in PAIR:
        if tags.get("roof:colour")!="grey" or tags.get("building:colour")!="floralwhite" or tags.get("building:levels")!="8":
            raise ValueError("paired hotel provenance drift")
        return {"roof_color_srgb":{"srgb":[.5,.5,.5],"confidence":.35}},dict(
            observed_roof_tag="grey",observed_wall_tag="floralwhite",
            normalization="inferred neutral sRGB; not calibrated",complex="E/F")
    if bid==BRIDGE:
        if tags.get("name")!="Bridge Resort Главный корпус" or tags.get("building:levels")!="9":
            raise ValueError("Bridge source identity drift")
        return {"building_condition":{"construction_year":2014,"confidence":.65}},dict(
            project_completion_year=2014,source="https://ardexpert.ru/project/4452",
            observed_building_name=tags["name"],not_surveyed_condition=True)
    return {},{}

def apply_footer(spec,recipes):
    changes,provenance=footer_prior(spec);out=deepcopy(recipes)
    for t in TIERS:
        plan=out[t]["plan"]
        if plan["id"]!=spec["building_id"] or plan["use"]!="hotel":raise ValueError("wrong recipe")
        for k,v in changes.items():
            if plan.get(k) is not None:raise ValueError("existing evidence takes precedence")
            if k=="roof_color_srgb" and plan.get("roof_appearance") is not None:
                raise ValueError("existing roof appearance takes precedence")
            plan[k]=deepcopy(v)
    return out,provenance

def axes(f):
    a=np.asarray(f["start"],float)
    T=(np.asarray(f["end"],float)-a)/f["length"];N=np.asarray(f["outward"],float)
    if abs(T@N)>EPS or abs(np.linalg.norm(T)-1)>EPS or abs(np.linalg.norm(N)-1)>EPS:
        raise ValueError("invalid facade basis")
    return a,T,N

def points(part):
    return np.asarray(part["triangles"],float).reshape(-1,3)

def local(p,a,T,N):
    return np.column_stack(((p[:,:2]-a)@T,(p[:,:2]-a)@N,p[:,2]))

def world_box(a,T,N,u,U,d,D):
    return Polygon([a+T*x+N*y for x,y in ((u,d),(U,d),(U,D),(u,D))])

def stack_for(recipe,f):
    """Recognize only single-edge rectangular V6 physical decks and guards."""
    a,T,N=axes(f);levels=recipe["plan"]["architecture"]["floor_levels"]
    parts=recipe["plan"]["parts"];by={(p["module"],p["role"]):p for p in parts}
    rows=[]
    for p in parts:
        if p.get("surface_material")!="balcony_slab" or p["role"]!="slab" or p["kind"]!="solid":continue
        g=by.get((p["module"]+":guard","slab"))
        if not g or g.get("surface_material")!="guard" or len(p["triangles"])!=12 or len(g["triangles"])!=6:continue
        q=local(points(p),a,T,N);lo,hi=q.min(0),q.max(0)
        if abs(lo[1])>EPS or hi[1]<.78 or lo[0]<-EPS or hi[0]>f["length"]+EPS:continue
        if not all(abs(v[j]-lo[j])<EPS or abs(v[j]-hi[j])<EPS for v in q for j in range(3)):continue
        if abs(MultiPoint(q[:,:2]).convex_hull.area-(hi[0]-lo[0])*hi[1])>EPS:continue
        fl=min(range(1,len(levels)-1),key=lambda j:abs(levels[j]+.17-hi[2]))
        if abs(levels[fl]+.17-hi[2])>EPS or abs(hi[2]-lo[2]-.15)>EPS:continue
        gg=local(points(g),a,T,N)
        if abs(gg[:,2].min()-hi[2])>EPS or gg[:,2].max()-hi[2]<.95:continue
        doors=[o for o in f["openings"] if o["role"]=="balcony_door" and o["floor"]==fl
               and lo[0]+.06<o["u"] and o["u"]+o["width"]<hi[0]-.06 and abs(o["z"]-hi[2])<EPS]
        if not doors:continue
        rows.append(dict(module=p["module"],floor=fl,lo=lo.tolist(),hi=hi.tolist(),
                         doors=sorted(o["id"] for o in doors)))
    return sorted(rows,key=lambda x:(x["floor"],x["lo"][0],x["module"]))

def coverage(rows,floors,length):
    return [float(unary_union([box(r["lo"][0],0,r["hi"][0],1) for r in rows if r["floor"]==fl]).area/length)
            for fl in range(1,floors)]

def macro_stack(spec,recipes):
    """R1b thickens complete existing main-elevation slab bands downward.

    Physical tops, guards, door IDs/rectangles, keys, shell and Far unchanged.
    Use only the same actual complete facade stack in Near and Lite. Reject
    the whole proposal if a member is absent, incomplete, colliding or if
    the lower aperture clearance is insufficient. No added triangles.
    """
    out=deepcopy(recipes);bid=spec["building_id"]
    if bid not in PILOTS:return out,dict(status="fallback",reason="outside bounded pilot")
    # Frozen GIS has requested roof, archived plan has realized roof_actual.
    # An explicit realized non-flat roof takes precedence over a flat prior.
    roof=spec.get("roof_actual",spec.get("roof"))
    realized=[recipes[t]["plan"].get("decision",{}).get("actual_roof") for t in TIERS]
    if spec["floors"]<4 or roof!="flat" or any(x!="flat" for x in realized):
        return out,dict(status="fallback",reason="unsupported or unresolved realized roof")
    fs=recipes["Near"]["plan"]["architecture"]["facades"]
    fronts=[f for f in fs if any(o["role"]=="door" for o in f["openings"])]
    if len(fronts)!=1:return out,dict(status="fallback",reason="entry identity")
    f=fronts[0]
    if f["party"] or f["courtyard"] or f["length"]<20:
        return out,dict(status="fallback",reason="main face unsupported")
    a,T,N=axes(f)
    host=Polygon(spec["footprint"]["exterior"],spec["footprint"].get("holes",()))
    obstacles=[Polygon(p["exterior"],p.get("holes",())) for p in spec["obstacles"]]
    groups={};metrics={}
    for t in ("Near","Lite"):
        rr=recipes[t]
        ff=next(q for q in rr["plan"]["architecture"]["facades"] if q["id"]==f["id"])
        rows=stack_for(rr,ff);groups[t]=(ff,rows)
        cov=coverage(rows,spec["floors"],f["length"])
        metrics[t]=dict(coverage=cov,slabs=len(rows))
    # Compare physical band footprints across tiers per floor. Existing
    # nonwalkable fallback ribbons are not treated as actual access decks.
    def signature(rows):
        return [(r["floor"],tuple(round(x,4) for x in r["lo"]),tuple(round(x,4) for x in r["hi"])) for r in rows]
    if signature(groups["Near"][1])!=signature(groups["Lite"][1]) or any(min(m["coverage"])<.40 for m in metrics.values()):
        return out,dict(status="fallback",reason="no identical complete physical stack",facade=f["id"],metrics=metrics)
    for depth in (.42,.36,.30):
        valid=True;trial=deepcopy(recipes)
        for t,(ff,rows) in groups.items():
            ps=trial[t]["plan"]["parts"];by={p["module"]:p for p in ps}
            for r in rows:
                u,d,z=r["lo"];U,D,Z=r["hi"];bottom=Z-depth
                poly=world_box(a,T,N,u,U,0,D)
                if poly.intersection(host).area>EPS or any(poly.intersection(o).area>EPS for o in obstacles):
                    valid=False;break
                if any(min(U,o["u"]+o["width"])>max(u,o["u"])+EPS and
                       min(Z,o["z"]+o["height"]+.05)>max(bottom,o["z"]-.05)+EPS
                       and o["id"] not in r["doors"] for o in ff["openings"]):
                    valid=False;break
                # Check the added underside volume only. Exact convex
                # projections are conservative for arbitrary existing parts.
                for part in ps:
                    if part["module"]==r["module"]:continue
                    p=points(part)
                    if p[:,2].max()<=bottom+EPS or p[:,2].min()>=z-EPS:continue
                    if MultiPoint(p[:,:2]).convex_hull.intersection(poly).area>EPS:
                        valid=False;break
                if not valid:break
                p=by[r["module"]];ts=np.asarray(p["triangles"],float).copy()
                ts[:,:,2]=np.where(abs(ts[:,:,2]-z)<EPS,bottom,ts[:,:,2])
                new=gallery.make_part(p["module"],p["role"],p["surface_material"],ts.tolist(),p["kind"],p["family"])
                if len(new["triangles"])!=len(p["triangles"]):raise ValueError("triangle drift")
                ps[ps.index(p)]=new
            if not valid:break
            gallery.audit_solid_envelopes(ps)
        if valid:
            for t in TIERS:
                assert trial[t]["keys"]==recipes[t]["keys"]
                assert trial[t]["plan"]["architecture"]==recipes[t]["plan"]["architecture"]
                assert sum(len(p["triangles"]) for p in trial[t]["plan"]["parts"])==sum(len(p["triangles"]) for p in recipes[t]["plan"]["parts"])
            assert trial["Far"]==recipes["Far"]
            return trial,dict(status="candidate",facade=f["id"],original_thickness_m=.15,
                candidate_thickness_m=depth,metrics=metrics,far_unchanged=True,
                changed_modules={t:[r["module"] for r in rows] for t,(ff,rows) in groups.items()})
    return out,dict(status="fallback",reason="no safe underside volume",facade=f["id"],metrics=metrics)
