"""Stage24 office repair: opt-in, immutable archived mesh and semantic keys.
Only blank exposed wall portions; no new entrances or changes to party walls.
All new apertures must fit actual wall polygons and opaque detail envelopes
in every LOD. Existing IDs and optical inputs remain untouched.
"""
from copy import deepcopy
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
from pcg._grammar_bays import window_offsets

TIERS=("Near","Lite","Far")

def rect(o):
    return box(o["u"],o["z"],o["u"]+o["width"],o["z"]+o["height"])

def frame(f):
    a=f["start"]; L=float(f["length"])
    return a, [(b-x)/L for x,b in zip(a,f["end"])], f["outward"]

def projected(f,tri):
    a,t,n=frame(f)
    uv=[]; d=[]
    for x,y,z in tri:
        dx=x-a[0];dy=y-a[1]
        uv.append((dx*t[0]+dy*t[1],z))
        d.append(dx*n[0]+dy*n[1])
    return Polygon(uv),d

def wall_and_blockers(f,recipe):
    walls=[]; blockers=[]
    ids={f["id"],f["id"].replace(":facade:",":wall:")}
    for p in recipe["plan"]["parts"]:
        for tri in p["triangles"]:
            q,d=projected(f,tri)
            if q.area<1e-8:continue
            if p["role"]=="wall" and p["module"] in ids and max(map(abs,d))<1e-4:
                walls.append(q)
            elif p.get("kind")!="shell" and p["role"] not in ("wall","roof","base"):
                if min(d)<=.50 and max(d)>=-.12:
                    blockers.append(q.envelope)
    return unary_union(walls),unary_union(blockers)

def clear(f,obstacles,u,U,depth=.65):
    a,t,n=frame(f)
    q=Polygon([(a[0]+t[0]*x+n[0]*d,a[1]+t[1]*x+n[1]*d)
               for x,d in ((u,.03),(U,.03),(U,depth),(u,depth))])
    return q.is_valid and not any(q.intersection(p).area>1e-7 for p in obstacles)

def repair_recipes(recipes,obstacles=()):
    if set(recipes)!=set(TIERS):raise ValueError("Complete tier set required")
    old=recipes["Near"]["plan"];arch=old["architecture"]
    if old.get("use")!="office":raise ValueError("Office only")
    if any(recipes[t]["plan"]["architecture"]!=arch or recipes[t]["plan"]["id"]!=old["id"] for t in TIERS):
        raise ValueError("Baseline tier identity differs")
    obs=[Polygon(o["exterior"],o.get("holes",[])) if isinstance(o,dict) else o for o in obstacles]
    if any(not p.is_valid for p in obs):raise ValueError("Invalid obstacle")
    out=deepcopy(recipes);faces=deepcopy(arch["facades"]);levels=arch["floor_levels"]
    matrix=[]
    for f in faces:
        L=float(f["length"]);z=float(f.get("z",levels[0]));Z=float(f.get("Z",levels[-1]))
        original=deepcopy(f["openings"]);added=[];fit_audit=None
        if f["party"]:reason="party: preserve, contact evidence required"
        elif f["courtyard"]:reason="courtyard: preserve"
        elif original:reason="existing aperture identity preserved"
        elif L<1.35:reason="short structural return"
        elif not clear(f,obs,.15,L-.15):reason="obstructed exterior"
        else:
            reason="blank exposed return: compact inferred office module"
            profile=deepcopy(f.get("profile",arch["profile"]))
            width=min(float(profile["window_width"]),L-.64)
            if width>=.70:
                coverage=[wall_and_blockers(f,recipes[t]) for t in TIERS]
                def attempt(w,short=False):
                    pr=deepcopy(profile)
                    spacing=max(w+.22,min(float(pr["spacing"]),w+.65))
                    pr.update(window_width=w,spacing=spacing,margin=.30)
                    centers=window_offsets(L,w,spacing,.30)
                    proposal=[]
                    rejected=dict(wall=0,detail=0,obstacle=0)
                    for floor,(lo,hi) in enumerate(zip(levels,levels[1:])):
                        if lo<z-1e-6 or hi>Z+1e-6:continue
                        pitch=hi-lo
                        sill=max(.65,pitch*.23)
                        h=min(pitch-sill-.36,pitch*(.40 if short else .57))
                        if h<.65:continue
                        for bay,c in enumerate(centers):
                            o=dict(id=f"{f['id']}:stage24:return:{floor}:{bay}",role="window",
                                   floor=floor,u=c-w/2,z=lo+sill,width=w,height=h,recess=.12)
                            guard=rect(o).buffer(.025,join_style=2)
                            if not clear(f,obs,o["u"],o["u"]+w):
                                rejected["obstacle"]+=1;continue
                            if not all(wall.buffer(1e-5).covers(guard) for wall,_ in coverage):
                                rejected["wall"]+=1;continue
                            if any(block.intersection(guard).area>=1e-8 for _,block in coverage):
                                rejected["detail"]+=1;continue
                            proposal.append(o)
                    return pr,proposal,rejected
                selected,added,rejected=attempt(width)
                # Retain exact P0 results if any fitted openings existed.
                # For zero-fit returns only, test a compact centered grid.
                # Never remove structure or exceed the original floor envelope.
                alternatives=[]
                if not added:
                    widths=sorted({max(.70,width*x) for x in (.85,.70,.55)},reverse=True)
                    for w in widths:
                        for short in (False,True):
                            pr,proposal,why=attempt(w,short)
                            alternatives.append((pr,proposal,why,w,short))
                    if alternatives:
                        best=max(alternatives,key=lambda a:(len(a[1]),sum(o["width"]*o["height"] for o in a[1]),a[3],not a[4]))
                        if best[1]:
                            selected,added=best[:2]
                            reason+="; adapted narrow module"
                if added:
                    f["profile"]=selected
                    f["openings"]=added
                fit_audit=dict(original_width=width,original_rejections=rejected,
                    alternatives=[dict(width=a[3],short=a[4],count=len(a[1]),rejected=a[2]) for a in alternatives])
            if not added:reason+="; no all-tier fit"
        matrix.append(dict(facade=f["id"],length_m=L,z=z,Z=Z,party=f["party"],
                           before=len(original),after=len(f["openings"]),added=len(added),reason=reason,fit_audit=fit_audit))
    for t in TIERS:
        out[t]["plan"]["architecture"]["facades"]=deepcopy(faces)
        assert out[t]["keys"]==recipes[t]["keys"] and out[t]["plan"]["parts"]==recipes[t]["plan"]["parts"]
    return out,matrix
