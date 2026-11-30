"""Experimental A05 parking structure; standalone CPU mesh, no native ABI.
Open/closed and deck heights must be supplied explicitly by the caller.
"""
from dataclasses import dataclass
import math
from shapely.geometry import LineString, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import triangulate, unary_union
try:
    from shapely import constrained_delaunay_triangles
except ImportError:
    constrained_delaunay_triangles = None


@dataclass(frozen=True)
class Solid:
    role: str
    xy: Polygon
    low: float
    high: float


def _parts(shape):
    if shape.geom_type == "Polygon" and shape.area > 1e-8:
        yield orient(shape, sign=1.)
    elif hasattr(shape, "geoms"):
        for part in shape.geoms:
            yield from _parts(part)


def _triangles(poly):
    candidates = (constrained_delaunay_triangles(poly).geoms
                  if constrained_delaunay_triangles else triangulate(poly))
    result = [orient(t, sign=1.) for t in candidates if poly.covers(t)]
    result.sort(key=lambda t: tuple(sorted(t.exterior.coords[:-1])))
    if abs(sum(t.area for t in result)-poly.area) > max(1e-7,poly.area*1e-9):
        raise ValueError("unsupported slab triangulation: would lose GIS area")
    return result


def mesh(solids):
    """Independent closed solids; interfaces touch, not a welded union."""
    out = []
    for solid in solids:
        p,z,Z = solid.xy,solid.low,solid.high
        if not (math.isfinite(z) and math.isfinite(Z) and z < Z):
            raise ValueError("invalid solid heights")
        def emit(*points):
            out.append((solid.role,tuple(points)))
        for tri in _triangles(p):
            a,b,c = list(tri.exterior.coords)[:3]
            emit((*a,Z),(*b,Z),(*c,Z))
            emit((*c,z),(*b,z),(*a,z))
        for ring in (p.exterior,*p.interiors):
            for a,b in zip(ring.coords,list(ring.coords)[1:]):
                emit((*a,z),(*b,z),(*b,Z))
                emit((*a,z),(*b,Z),(*a,Z))
    return tuple(out)


def structure(footprint, levels, party=(), *, envelope, tier="Near", roof="covered"):
    """Build slabs, edge columns and parapets inside the exact GIS outline.
    levels are walking-deck elevations plus observed top; roof=covered only.
    Open top geometry is not assumed. No fictitious ramps or interior cars.
    Far returns a compact closed envelope; structural rhythm metadata is a
    separate future shader contract. Near/Lite currently share structure.
    """
    if envelope not in {"open", "closed"} or roof != "covered":
        raise ValueError("explicit supported parking envelope/roof required")
    if tier not in {"Near","Lite","Far"}:
        raise ValueError("unknown tier")
    if len(levels)<3 or levels[0]!=0 or any(not math.isfinite(x) for x in levels):
        raise ValueError("resolved deck elevations required")
    if any(b-a<2.4 for a,b in zip(levels,levels[1:])):
        raise ValueError("insufficient parking storey height")
    p=footprint.polygon(); top=levels[-1]
    rings=(footprint.exterior,*footprint.holes)
    keys={(r,i) for r,ring in enumerate(rings) for i in range(len(ring))}
    party=set(party)
    if not party <= keys:
        raise ValueError("unknown party edge")
    if tier=="Far":
        return (Solid("far_envelope",p,0.,top),)
    walls=[]; columns=[]; guards=[]
    for r,ring in enumerate(rings):
        for i,(a,b) in enumerate(zip(ring,ring[1:]+ring[:1])):
            line=LineString([a,b]); L=line.length
            strip=line.buffer(.22,cap_style=2).intersection(p)
            if envelope=="closed" or (r,i) in party:
                walls.append(strip); continue
            n=max(1,math.ceil(L/7.2))
            for k in range(n+1):
                point=line.interpolate(k/n,normalized=True)
                columns.append(point.buffer(.28,cap_style=3).intersection(p))
            guards.append(line.buffer(.12,cap_style=2).intersection(p))
    wall=unary_union(walls)
    col=unary_union(columns).difference(wall)
    guard=unary_union(guards).difference(unary_union([wall,col]))
    slab=.26
    out=[Solid("deck",p,0.,slab)]
    for floor,(a,b) in enumerate(zip(levels,levels[1:])):
        low=slab if floor==0 else a
        high=b-slab
        for role,shape,Z in (("wall",wall,high),("column",col,high),
                             ("parapet",guard,min(low+.95,high))):
            out.extend(Solid(role,q,low,Z) for q in _parts(shape))
        out.append(Solid("roof" if b==top else "deck",p,high,b))
    return tuple(out)
