"""Stage24 A03 retrofit of exact archived ordinary retail facade recipes.

Geometry and UV/semantic keys are immutable here. Public/service classification
is inferred from the existing primary entrance, facet geometry and optional
canonical obstruction polygons, not asserted as surveyed road access.
"""
from copy import deepcopy
import math
from shapely.geometry import Polygon
from pcg._grammar_bays import window_offsets

TIERS=("Near","Lite","Far")
SUBTYPES={"covered_shopping_gallery","glass_shopping_centre","mall_service_box","neighbourhood_retail"}
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def rect_overlap(a,b,eps=.025):
    return a[0]<b[2]+eps and a[2]>b[0]-eps and a[1]<b[3]+eps and a[3]>b[1]-eps
def rectangle(o):return (o["u"],o["z"],o["u"]+o["width"],o["z"]+o["height"])
def wall_frame(f,levels):
    return float(f.get("z",levels[0])),float(f.get("Z",levels[-1]))
def interval(f,levels):
    z,Z=wall_frame(f,levels)
    return [i for i in range(len(levels)-1) if levels[i]>=z-1e-6 and levels[i+1]<=Z+1e-6]

def blocked_rectangles(f,recipes):
    """Conservative projected opaque detail envelopes across *all* tiers.
    Test each triangle, not a huge envelope of an entire multi-part module.
    Existing shell walls/roof are not considered opaque added obstruction.
    """
    st=f["start"];n=f["outward"];L=f["length"];t=[(b-a)/L for a,b in zip(st,f["end"])]
    seen=set()
    for recipe in recipes.values():
        for p in recipe["plan"]["parts"]:
            if p.get("kind")=="shell":continue
            for tri in p["triangles"]:
                uv=[(dot([v[0]-st[0],v[1]-st[1]],t),v[2]) for v in tri]
                d=[dot([v[0]-st[0],v[1]-st[1]],n) for v in tri]
                # Wall-mounted volumes, including opaque fascia, piers and
                # any transparent proxy (avoid duplicating its aperture).
                if min(d)>.40 or max(d)<-.12:continue
                u=min(x[0] for x in uv);U=max(x[0] for x in uv)
                z=min(x[1] for x in uv);Z=max(x[1] for x in uv)
                if U<0 or u>L or U-u<1e-6 or Z-z<1e-6:continue
                seen.add((u,z,U,Z))
    return sorted(seen)

def clearance(f,obstacles,u,U,depth=1.2):
    a=f["start"];n=f["outward"];t=[(b-x)/f["length"] for x,b in zip(a,f["end"])]
    q=Polygon([(a[0]+t[0]*x+n[0]*d,a[1]+t[1]*x+n[1]*d) for x,d in ((u,.03),(U,.03),(U,depth),(u,depth))])
    return q.is_valid and not any(q.intersection(x).area>1e-7 for x in obstacles)

def rework(recipes,obstacles=()):
    if set(recipes)!=set(TIERS):raise ValueError("Complete original LOD set required")
    old=recipes["Near"]["plan"];arch=old["architecture"];levels=arch["floor_levels"]
    subtype=old["decision"]["archetype"]["id"]
    if old.get("use")!="retail" or subtype not in SUBTYPES:raise ValueError("Not a retail rework case")
    if any(recipes[t]["plan"]["architecture"]!=arch for t in TIERS):
        raise ValueError("Original LOD aperture plan differs")
    if any(recipes[t]["plan"]["id"]!=old["id"] for t in TIERS):raise ValueError("Mixed source IDs")
    fs=deepcopy(arch["facades"])
    primary=next((f for f in fs if any(o["role"]=="door" for o in f["openings"]) and not f["party"]),None)
    if primary is None:raise ValueError("No existing primary access anchor")
    obstacles=[Polygon(o["exterior"],o.get("holes",[])) if isinstance(o,dict) else o for o in obstacles]
    # One principal rear loading/service zone for a mall, not every nonfront
    # edge. A shallow gallery's opposite long face is secondary commercial
    # frontage unless adjacent obstruction prevents access.
    rear=[f for f in fs if not f["party"] and not f["courtyard"] and dot(f["outward"],primary["outward"])<-.65]
    service=max(rear,key=lambda f:(f["length"],f["id"])) if rear else None
    matrix=[];newdoors=0
    for f in fs:
        fid=f["id"];L=float(f["length"]);z,Z=wall_frame(f,levels);fls=interval(f,levels)
        before=deepcopy(f["openings"]);base=f.get("profile",arch["profile"])
        ap=sum(o["width"]*o["height"] for o in before)
        ratio=ap/max(1e-8,L*(Z-z))
        front=dot(f["outward"],primary["outward"])
        same=fid==primary["id"]
        clear=clearance(f,obstacles,min(.15,L*.10),max(L-.15,L*.90),.65)
        if f["party"]:kind="party";reason="canonical party edge; no openings"
        elif f["courtyard"]:kind="courtyard_service";reason="internal court access unverified"
        elif L<3.0:kind="short_return";reason="real facet too narrow for commercial bay"
        elif not clear:kind="obstructed";reason="canonical adjoining footprint clearance"
        elif same or front>.70:kind="primary_public";reason="existing entrance or aligned frontage"
        elif subtype=="mall_service_box" and service is not None and (fid==service["id"] or (z>0 and front<-.65 and L>=service["length"]*.75)):
            kind="service";reason="largest rear-facing loading/service candidate, inferred"
        else:kind="secondary_public";reason="exposed return or secondary frontage, inferred"
        blockers=blocked_rectangles(f,recipes)
        # Preserve successful full storefronts and all primary doors. Change
        # only blank/sparse public faces or extend a sparse main mall grid.
        public=kind in ("primary_public","secondary_public")
        chosen=deepcopy(before);added=0;removed=0;door_added=False
        if public and fls and L>=3.0 and ratio<(.18 if subtype=="mall_service_box" else .23):
            existing_doors=[o for o in before if o["role"]=="door"]
            if existing_doors:
                # The exact dedicated entrance and existing bay profile stay.
                pr=deepcopy(base)
                chosen=deepcopy(before)
            else:
                # Replan the sparse clerestory as a coherent commercial bay
                # grid; changed old window IDs explicitly retired, never
                # silently reused for different geometry.
                pitch=min(levels[i+1]-levels[i] for i in fls)
                w=min(3.35 if subtype=="glass_shopping_centre" else 3.05 if subtype!="mall_service_box" else 3.6,L-.70)
                if w<1.0:raise ValueError("Narrow commercial facade")
                pr=deepcopy(base);pr.update(window_width=w,spacing=w+.52,margin=.35)
                chosen=[]
            centers=window_offsets(L,pr["window_width"],pr["spacing"],pr["margin"])
            used={(o["floor"],round((o["u"]+o["width"]*.5-centers[0])/pr["spacing"])) for o in chosen if o["role"]=="window" and centers}
            def legal(o):
                q=rectangle(o)
                return q[0]>=.04 and q[2]<=L-.04 and q[1]>=z-1e-7 and q[3]<=Z+1e-7 and not any(rect_overlap(q,x) for x in blockers) and not any(rect_overlap(q,rectangle(x)) for x in chosen)
            # Secondary public ground-level entrance; avoid invented elevated
            # access and do not represent a loading dock using a glass door.
            if not existing_doors and 0 in fls and L>=8 and newdoors<3:
                for by,c in sorted(enumerate(centers),key=lambda p:(abs(p[1]-L*.5),p[0])):
                    w=min(2.2,pr["window_width"]);h=min(2.65,levels[1]-.25)
                    o=dict(id=f"{fid}:stage24:entry",role="door",floor=0,u=c-w*.5,z=0.,width=w,height=h,recess=.16)
                    if legal(o) and clearance(f,obstacles,o["u"],o["u"]+w):
                        chosen.append(o);newdoors+=1;door_added=True;break
            for fl in fls:
                pitch=levels[fl+1]-levels[fl]
                for by,c in enumerate(centers):
                    if (fl,by) in used:continue
                    # Public shopping windows are wide display/clerestory
                    # groups, not residential punched grids.
                    if subtype=="mall_service_box" and fl>0 and not same:
                        if by%3==2:continue
                        sill=pitch*.52;h=pitch*.32;w=pr["window_width"]*.88
                    elif subtype=="mall_service_box" and kind=="secondary_public":
                        if by%4==3:continue
                        sill=.22;h=min(pitch-.95,2.95);w=pr["window_width"]
                    else:
                        if kind=="secondary_public" and subtype=="neighbourhood_retail" and by%4==3:continue
                        sill=.20 if fl==0 else .30;h=pitch-sill-.88;w=pr["window_width"]
                    if h<.65:continue
                    # Existing compiler requires one uniform bay grid and
                    # width + 2*GUARD <= spacing (0.09m guard total).
                    w=min(w,pr["spacing"]-.18)
                    o=dict(id=f"{fid}:stage24:display:{fl}:{by}",role="window",floor=fl,u=c-w*.5,z=levels[fl]+sill,width=w,height=h,recess=.16)
                    if legal(o):chosen.append(o)
            if sum(o["width"]*o["height"] for o in chosen)>ap+1e-6:
                f["profile"]=pr;f["openings"]=chosen
                before_ids={o["id"] for o in before};after_ids={o["id"] for o in chosen}
                added=len(after_ids-before_ids);removed=len(before_ids-after_ids)
            else:
                if door_added:newdoors-=1;door_added=False
        after=f["openings"];area=sum(o["width"]*o["height"] for o in after)
        if not public and after!=before:raise AssertionError("Nonpublic facade changed")
        if f["party"] and after:raise ValueError("Original party facade carries openings")
        for i,o in enumerate(after):
            q=rectangle(o)
            if o["floor"] not in fls or q[0]<-1e-6 or q[2]>L+1e-6 or q[1]<z-1e-6 or q[3]>Z+1e-6:
                raise ValueError("Aperture escaped wall")
            if any(rect_overlap(q,rectangle(x),eps=-1e-7) for x in after[:i]):raise ValueError("Aperture overlap")
        matrix.append(dict(facade=fid,classification=kind,reason=reason,length_m=L,z=z,Z=Z,
            original_count=len(before),candidate_count=len(after),original_area_m2=ap,candidate_area_m2=area,
            added=added,retired=removed,secondary_entry=door_added,blocking_rectangles=len(blockers),
            residual_blank=public and L>=6 and not after))
    original_ids={o["id"] for f in arch["facades"] for o in f["openings"] if o["role"]=="door"}
    assert original_ids<={o["id"] for f in fs for o in f["openings"] if o["role"]=="door"}
    out=deepcopy(recipes)
    for t in TIERS:
        out[t]["plan"]["architecture"]["facades"]=deepcopy(fs)
        assert out[t]["plan"]["parts"]==recipes[t]["plan"]["parts"] and out[t]["keys"]==recipes[t]["keys"]
    return out,dict(id=old["id"],subtype=subtype,facades=matrix,secondary_entries=newdoors,
        scope="inferred frontage, source recipe-only, no geometry or optics changes; service access not surveyed")
