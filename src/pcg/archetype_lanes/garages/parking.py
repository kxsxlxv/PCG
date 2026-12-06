"""Experimental A05 parking structure; standalone CPU mesh, no native ABI.
Open/closed and deck heights must be supplied explicitly by the caller.
"""
from dataclasses import dataclass
import math
import struct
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


@dataclass(frozen=True)
class RimDeck(Solid):
    """Closed stepped slab: original top elevation inside, raised perimeter."""
    inner: Polygon
    rim_high: float


def _rim_triangles(s):
    out=[]
    p,q,z,Z,H=s.xy,s.inner,s.low,s.high,s.rim_high
    if not (z<Z<H and not p.interiors and not q.interiors and p.contains(q)
            and p.boundary.distance(q.boundary)>1e-6 and q.is_valid):
        raise ValueError("invalid Far rim inset")
    def horizontal(poly,h,up,role):
        for t in _triangles(poly):
            a,b,c=list(t.exterior.coords)[:3]
            out.append((role,((*a,h),(*b,h),(*c,h)) if up else ((*c,h),(*b,h),(*a,h))))
    def sides(ring,lo,hi,role):
        for a,b in zip(ring,list(ring)[1:]):
            out.extend([(role,((*a,lo),(*b,lo),(*b,hi))),
                        (role,((*a,lo),(*b,hi),(*a,hi)))])
    horizontal(p,z,False,"deck")
    horizontal(q,Z,True,"deck")
    horizontal(p.difference(q),H,True,"parapet")
    # Outer wall runs continuously from slab underside to rim top.
    sides(p.exterior.coords,z,H,"parapet")
    sides(list(q.exterior.coords)[::-1],Z,H,"parapet")
    return out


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


def containment_audit(footprint, solids):
    """Robust containment with nanometric tolerance, not relaxed GIS extent.

    GEOS overlay of oblique edges may create floating-point slivers outside
    the exact ring. Require BOTH a bounded positional error and negligible
    summed outside area. Report raw covers failures for audit.
    """
    padded=footprint.buffer(1e-8)
    outside=0.;strict_failures=0
    for s in solids:
        if footprint.covers(s.xy):
            continue
        strict_failures+=1
        outside+=s.xy.difference(footprint).area
        if not padded.covers(s.xy) or outside>1e-7:
            raise ValueError("GIS containment exceeds 1e-8 m / 1e-7 m2")
    return dict(strict_covers_failures=strict_failures,outside_area_m2=outside,
                positional_tolerance_m=1e-8,total_area_tolerance_m2=1e-7)


def _solid_triangles(solid):
    if isinstance(solid,RimDeck):return _rim_triangles(solid)
    p,z,Z=solid.xy,solid.low,solid.high
    out=[]
    def emit(*points):out.append((solid.role,tuple(points)))
    for tri in _triangles(p):
        a,b,c=list(tri.exterior.coords)[:3]
        emit((*a,Z),(*b,Z),(*c,Z))
        emit((*c,z),(*b,z),(*a,z))
    for ring in (p.exterior,*p.interiors):
        for a,b in zip(ring.coords,list(ring.coords)[1:]):
            emit((*a,z),(*b,z),(*b,Z))
            emit((*a,z),(*b,Z),(*a,Z))
    return out


def _valid_triangle(points):
    def area(p):
        a,b,c=p
        u=[b[i]-a[i] for i in range(3)]
        v=[c[i]-a[i] for i in range(3)]
        return math.hypot(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
    rounded=[struct.unpack("<3f",struct.pack("<3f",*p)) for p in points]
    return area(points)>1e-10 and area(rounded)>1e-10


def mesh(solids):
    """Independent closed solids; interfaces touch, not a welded union.

    Preserve exact shell polygons. If a boolean-generated auxiliary solid
    contains a numerical spike/sliver, remove it by a nanometric opening.
    Never silently discard individual triangles (which would break closure).
    Validate both double and PCG2 float32 geometry, bound total area change.
    """
    out=[];repair_area=0.
    for solid in solids:
        p,z,Z=solid.xy,solid.low,solid.high
        if not (math.isfinite(z) and math.isfinite(Z) and z < Z):
            raise ValueError("invalid solid heights")
        triangles=_solid_triangles(solid)
        if not all(_valid_triangle(t) for _,t in triangles):
            if solid.role in {"deck","roof","far_envelope"}:
                raise ValueError("degenerate immutable parking shell")
            clean=p.buffer(-1e-9,join_style=2).buffer(1e-9,join_style=2).simplify(1e-9,preserve_topology=True)
            repair_area+=p.symmetric_difference(clean).area
            if clean.is_empty or repair_area>1e-7 or not p.buffer(1e-8).covers(clean):
                raise ValueError("auxiliary geometry repair exceeds numerical tolerance")
            triangles=[t for q in _parts(clean)
                       for t in _solid_triangles(Solid(solid.role,q,z,Z))]
            if not triangles or not all(_valid_triangle(t) for _,t in triangles):
                raise ValueError("auxiliary geometry still degenerate after bounded repair")
        out.extend(triangles)
    return tuple(out)


def _interior_columns(p):
    """Inferred metric grid aligned to GIS minimum rectangle; no site facts."""
    a,b,c,_=list(p.minimum_rotated_rectangle.exterior.coords)[:4]
    L,W=math.dist(a,b),math.dist(b,c)
    if min(L,W)<7.2:
        return []
    ux,uy=(b[0]-a[0])/L,(b[1]-a[1])/L
    vx,vy=(c[0]-b[0])/W,(c[1]-b[1])/W
    n,m=math.ceil(L/7.2),math.ceil(W/7.2)
    out=[]
    for i in range(1,n):
        for j in range(1,m):
            x=a[0]+ux*i*L/n+vx*j*W/m
            y=a[1]+uy*i*L/n+vy*j*W/m
            q=Polygon([(x+u*ux+v*vx,y+u*uy+v*vy)
                       for u,v in ((-.23,-.23),(.23,-.23),(.23,.23),(-.23,.23))])
            if p.covers(q) and p.boundary.distance(q)>.5:
                out.append(q)
    return out


def entry_bay(footprint, party=()):
    """Inferred vehicle access bay on an exposed exterior edge, not OSM fact.

    Keep structural columns and a 0.65 m setback from their grid centres.
    A site-access/road graph is required to validate the actual approach.
    """
    eligible=[]
    ring=footprint.exterior
    for i,(a,b) in enumerate(zip(ring,ring[1:]+ring[:1])):
        if (0,i) in party:continue
        L=math.dist(a,b);n=max(1,math.ceil(L/7.2));pitch=L/n
        width=min(4.5,pitch-1.30)
        if width<3.2:continue
        j=(n-1)//2
        mid=(j+.5)*pitch
        eligible.append((width,L,-i,mid-width/2,mid+width/2))
    if not eligible:
        raise ValueError("no exposed parking access bay with 3.2 m clearance")
    width,_,i,u,U=max(eligible)
    return dict(edge=(0,-i),u=u,U=U,width=width,source="inferred exposed structural bay")


def structure(footprint, levels, party=(), *, envelope, tier="Near", roof="covered", access=False):
    """Build slabs, edge/interior columns and barriers within the GIS outline.
    Covered: levels contain deck elevations and observed roof top.
    Open top: final span is explicit barrier height, not a fictional storey.
    Near uses concrete barriers and rail/posts; Lite uses simplified barriers.
    Far returns a compact closed envelope, pending facade semantic encoding.
    No inferred ramps, car placement or traffic circulation guarantee.
    """
    if envelope not in {"open", "closed"} or roof not in {"covered","open_top"}:
        raise ValueError("explicit supported parking envelope/roof required")
    if roof=="open_top" and envelope!="open":
        raise ValueError("open roof requires open structural envelope")
    if tier not in {"Near","Lite","Far"}:
        raise ValueError("unknown tier")
    if len(levels)<3 or levels[0]!=0 or any(not math.isfinite(x) for x in levels):
        raise ValueError("resolved deck elevations required")
    spans=tuple(zip(levels,levels[1:]))
    occupied=spans if roof=="covered" else spans[:-1]
    if any(b-a<2.4 for a,b in occupied):
        raise ValueError("insufficient parking storey height")
    if roof=="open_top":
        barrier=levels[-1]-levels[-2]
        # Allow only arithmetic roundoff at the stated design limits.
        # e.g. 2*2.65 + .8 subtracts to .7999999999999998.
        if not ((barrier>=.8 or math.isclose(barrier,.8,rel_tol=0.,abs_tol=1e-12)) and
                (barrier<=1.5 or math.isclose(barrier,1.5,rel_tol=0.,abs_tol=1e-12))):
            raise ValueError("open top requires explicit barrier height of .8–1.5 m")
    p=footprint.polygon(); top=levels[-1]
    rings=(footprint.exterior,*footprint.holes)
    keys={(r,i) for r,ring in enumerate(rings) for i in range(len(ring))}
    party=set(party)
    if not party <= keys:
        raise ValueError("unknown party edge")
    if access and (envelope!="open" or levels[1]<2.65):
        raise ValueError("vehicle opening requires open structure and ground headroom")
    entry=entry_bay(footprint,party) if access else None
    if tier=="Far":
        return (Solid("far_envelope",p,0.,top),)
    walls=[]; columns=[]; guards=[]; posts=[]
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
            for k in range(1,n*2):
                point=line.interpolate(k/(n*2),normalized=True)
                posts.append(point.buffer(.075,cap_style=3).intersection(p))
    wall=unary_union(walls)
    edge_col=unary_union(columns).difference(wall)
    col=unary_union([edge_col,*_interior_columns(p)]).difference(wall)
    guard=unary_union(guards).difference(unary_union([wall,col]))
    post=unary_union(posts).intersection(guard)
    ground_guard,ground_post=guard,post
    if entry:
        i=entry["edge"][1];a,b=footprint.exterior[i],footprint.exterior[(i+1)%len(footprint.exterior)]
        L=math.dist(a,b);t=((b[0]-a[0])/L,(b[1]-a[1])/L)
        # Subtract the un-clipped clearance prism from the already clipped
        # guards. Clipping it first can leave an oblique boundary sliver
        # connected across the whole entrance (GEOS floating intersections).
        q=LineString([(a[0]+u*t[0],a[1]+u*t[1]) for u in (entry["u"],entry["U"])]).buffer(.60,cap_style=2)
        if q.intersection(unary_union([wall,col])).area>1e-7:
            raise ValueError("inferred parking access obstructed by structural support")
        ground_guard=guard.difference(q);ground_post=post.difference(q)
        if ground_guard.intersection(q.buffer(-1e-8)).area>1e-8 or ground_post.intersection(q.buffer(-1e-8)).area>1e-8:
            raise ValueError("ground access guard clearance not achieved")
    slab=.26
    out=[Solid("deck",p,0.,slab)]
    def add(role,shape,low,high):
        if high>low+1e-8:
            out.extend(Solid(role,q,low,high) for q in _parts(shape))
    def barrier(shape,supports,low,high):
        if tier=="Lite":
            add("parapet",shape,low,high)
        else:
            mid=low+(high-low)*.60
            add("parapet",shape,low,mid)
            add("rail_post",supports,mid,high-.075)
            add("rail",shape,high-.075,high)
    for floor,(a,b) in enumerate(occupied):
        low=slab if floor==0 else a
        high=b-slab
        add("wall",wall,low,high)
        add("column",col,low,high)
        barrier(ground_guard if floor==0 else guard,ground_post if floor==0 else post,low,min(low+.95,high))
        out.append(Solid("roof" if roof=="covered" and b==top else "deck",p,high,b))
    if roof=="open_top":
        a,b=spans[-1]
        # Roof guard follows all exposed ring segments; party walls remain solid.
        add("roof_party_wall",wall,a,b)
        add("roof_guard_pier",edge_col,a,b)
        barrier(guard,post,a,b)
    return tuple(out)
