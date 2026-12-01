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
        original=deepcopy(f["openings"]);added=[]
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
                spacing=max(width+.22,min(float(profile["spacing"]),width+.65))
                profile.update(window_width=width,spacing=spacing,margin=.30)
                centers=window_offsets(L,width,spacing,.30)
                coverage=[wall_and_blockers(f,recipes[t]) for t in TIERS]
                for floor,(lo,hi) in enumerate(zip(levels,levels[1:])):
                    if lo<z-1e-6 or hi>Z+1e-6:continue
                    pitch=hi-lo
                    sill=max(.65,pitch*.23);h=min(pitch-sill-.36,pitch*.57)
                    if h<.65:continue
                    for bay,c in enumerate(centers):
                        o=dict(id=f"{f['id']}:stage24:return:{floor}:{bay}",role="window",
                               floor=floor,u=c-width/2,z=lo+sill,width=width,height=h,recess=.12)
                        q=rect(o);guard=q.buffer(.025,join_style=2)
                        if not clear(f,obs,o["u"],o["u"]+width):continue
                        if all(w.buffer(1e-5).covers(guard) and b.intersection(guard).area<1e-8 for w,b in coverage):
                            added.append(o)
                if added:
                    f["profile"]=profile
                    f["openings"]=added
            if not added:reason+="; no all-tier fit"
        matrix.append(dict(facade=f["id"],length_m=L,z=z,Z=Z,party=f["party"],
                           before=len(original),after=len(f["openings"]),added=len(added),reason=reason))
    for t in TIERS:
        out[t]["plan"]["architecture"]["facades"]=deepcopy(faces)
        assert out[t]["keys"]==recipes[t]["keys"] and out[t]["plan"]["parts"]==recipes[t]["plan"]["parts"]
    return out,matrix
