"""Stage24 service fixture placement on verified common parking ceilings.

This is a deterministic architectural prior, not surveyed lamps or an
electrical/traffic design. No optics, shader ABI or geometry changes.
"""
from hashlib import sha256
import math
from shapely.geometry import Polygon, Point, box
from shapely.ops import unary_union
from .parking import mesh

TIERS=("Near","Lite","Far")
PANEL_HALF=(.60,.11)
CLEARANCE=.35
MIN_SEPARATION=4.0

def ceiling_regions(solids):
    """Use actual downward horizontal triangles, not footprint guesses."""
    parts={}
    for role,tri in mesh(solids):
        if role not in ("deck","roof"):continue
        a,b,c=tri
        if max(v[2] for v in tri)-min(v[2] for v in tri)>1e-8 or a[2]<=.5:continue
        cross=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
        if cross>=-1e-10:continue
        p=Polygon([v[:2] for v in tri])
        if p.area>1e-8:parts.setdefault(round(a[2],6),[]).append(p)
    return {z:unary_union(v) for z,v in parts.items()}

def plan_service_lights(bid,tiers,*,panels_per_level=4):
    """Choose one stable set on all LODs, with full ceiling support.

    Exactly four (or requested <=4) compact rectangular fixtures per
    covered level, each completely inside common downward ceiling support
    and clear of structural columns/walls. No added triangles required:
    a future private material can bind explicit positions to ceiling keys.
    Reject insufficient support rather than clipping/inventing fixtures.
    """
    if set(tiers)!=set(TIERS) or type(panels_per_level) is not int or not 1<=panels_per_level<=4:
        raise ValueError("all parking tiers and 1..4 fixtures required")
    regions={t:ceiling_regions(tiers[t]) for t in TIERS}
    zs=sorted(regions["Near"])
    if not zs or any(sorted(regions[t])!=zs for t in TIERS):
        raise ValueError("ceiling LOD identity mismatch")
    result=[]
    for level,z in enumerate(zs):
        host=regions["Near"][z]
        for t in TIERS[1:]:host=host.intersection(regions[t][z])
        blockers=unary_union([s.xy for t in TIERS for s in tiers[t]
            if s.role in ("column","wall","roof_party_wall","roof_guard_pier") and s.low<z+1e-6 and s.high>z-.20])
        # Enforce metre-space clearance to perimeter and obstacles.
        safe=host.buffer(-CLEARANCE).difference(blockers.buffer(CLEARANCE))
        x0,y0,x1,y1=host.bounds
        if (x1-x0)*(y1-y0)>50000:raise ValueError("unbounded service planning domain")
        candidates=[]
        hx,hy=PANEL_HALF
        for ix in range(math.ceil(x0),math.floor(x1)+1):
            for iy in range(math.ceil(y0),math.floor(y1)+1):
                panel=box(ix-hx,iy-hy,ix+hx,iy+hy)
                if safe.covers(panel):
                    rank=sha256(f"{bid}|service|{level}|{ix}|{iy}".encode()).hexdigest()
                    candidates.append((ix,iy,rank))
        if not candidates:raise ValueError("no safe ceiling fixture candidate")
        chosen=[]
        # Deterministic maximin distribution; seed resolves equal distances.
        while len(chosen)<panels_per_level:
            if not chosen:
                center=host.representative_point()
                q=min(candidates,key=lambda v:((v[0]-center.x)**2+(v[1]-center.y)**2,v[2]))
            else:
                q=max(candidates,key=lambda v:(min(math.hypot(v[0]-p[0],v[1]-p[1]) for p in chosen),v[2]))
                if min(math.hypot(q[0]-p[0],q[1]-p[1]) for p in chosen)<MIN_SEPARATION:
                    raise ValueError("insufficient sparse fixture separation")
            chosen.append(q);candidates.remove(q)
            if not candidates and len(chosen)<panels_per_level:raise ValueError("insufficient fixtures")
        for j,(x,y,_) in enumerate(chosen):
            panel=box(x-hx,y-hy,x+hx,y+hy)
            if not all(regions[t][z].buffer(1e-7).covers(panel) for t in TIERS):
                raise ValueError("fixture lost in LOD")
            result.append(dict(id=f"{bid}:service:{level}:{j}",level=level,ceiling_z=z,
                center=[float(x),float(y)],half_extent=list(PANEL_HALF),
                kind="opaque_service_luminaire",night_profile=7,source="inferred ceiling fixture",
                color_linear=[1.,.72,.43],night_emission=1.6))
    return dict(fixtures=result,levels=zs,added_triangles=0,actual_light_sources=False,
        limitation="Ceiling-mounted emissive mask intent only; no photometric illumination or observed fixture claim.")
