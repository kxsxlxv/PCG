"""Stage24 owner/volume reconciliation prototype, NOT production GIS dispatch.

Level-based hypotheses only. Cross-sections are unions of active source
volumes; exposed horizontal caps are differences between adjacent bands.
No parent and part duplicate shells; preserve source IDs and all competing
height assumptions. Fail closed if exact welded topology cannot be proved.
"""
from collections import defaultdict
import math
from shapely import constrained_delaunay_triangles, set_precision, union_all
from shapely.geometry import Polygon, Point, LineString
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from .occupied_export import manifold,normal

GRID=1e-6

def polygons(g):
    if g.is_empty:return []
    if g.geom_type=="Polygon":return [g]
    if g.geom_type=="MultiPolygon":return list(g.geoms)
    raise ValueError(f"nonpolygon occupied region {g.geom_type}")

def poly(r):
    p=Polygon(r["exterior"],r.get("holes",[]))
    if not p.is_valid or p.is_empty or p.area<=0:raise ValueError("invalid source polygon")
    q=set_precision(p,GRID)
    if not q.is_valid or q.is_empty or p.hausdorff_distance(q)>2*GRID or p.symmetric_difference(q).area>max(1e-6,2*GRID*p.length):
        raise ValueError("precision changes footprint")
    return q

def line_nodes(g):
    if g.is_empty:return []
    if g.geom_type in ("LineString","LinearRing"):return list(g.coords)
    if hasattr(g,"geoms"):return [v for x in g.geoms for v in line_nodes(x)]
    return []

def ring_with_nodes(ring,nodes):
    pts=list(ring.coords);out=[]
    for a,b in zip(pts,pts[1:]):
        line=LineString((a,b));L=line.length
        if L<=GRID*.5:raise ValueError("degenerate boundary")
        mids=[]
        for v in nodes:
            if v==a or v==b:continue
            q=Point(v)
            if line.distance(q)<=GRID*.05:
                at=line.project(q)
                if GRID*.5<at<L-GRID*.5:mids.append((at,v))
        out.append(a);out.extend(v for _,v in sorted(mids))
    return out+[out[0]]

def densify(g,nodes):
    result=[]
    for p in polygons(g):
        q=Polygon(ring_with_nodes(p.exterior,nodes),[ring_with_nodes(r,nodes) for r in p.interiors])
        if not q.is_valid or p.symmetric_difference(q).area>1e-7:raise ValueError("boundary noding drift")
        result.append(orient(q,sign=1.))
    return result

def reconcile(volumes,pitch=3.,max_triangles=300):
    """Return one verified exterior shell of active volumes.

    volume rows: exact source id, footprint, integer min_level/top_level.
    A top_level is the level-count upper boundary, NOT an additional count
    above min_level. Heights in metres are explicitly an inferred pitch,
    not measured heights. Unknown adjacent obstacles are separate context.
    """
    if not math.isfinite(pitch) or pitch<=0 or not volumes:raise ValueError("hypothesis contract")
    ids=[v["id"] for v in volumes]
    if len(set(ids))!=len(ids):raise ValueError("duplicate volume ID")
    ps={v["id"]:poly(v["footprint"]) for v in volumes}
    if any(type(v[k]) is not int for v in volumes for k in ("min_level","top_level")) or any(v["min_level"]<0 or v["top_level"]<=v["min_level"] for v in volumes):
        raise ValueError("invalid level interval")
    levels=sorted({v[k] for v in volumes for k in ("min_level","top_level")})
    if levels[0]!=0:raise ValueError("no ground occupancy")
    bands=[]
    for a,b in zip(levels,levels[1:]):
        active=[v["id"] for v in volumes if v["min_level"]<=a and v["top_level"]>=b]
        if not active:raise ValueError("vertical occupancy gap")
        q=union_all([ps[i] for i in active],grid_size=GRID)
        if not q.is_valid or q.is_empty:raise ValueError("invalid union")
        if bands and q.intersection(bands[-1]["shape"]).area<=GRID:raise ValueError("unsupported floating volume")
        bands.append(dict(lo=a,hi=b,active=active,shape=q))
    # Node all band boundaries and cap difference boundaries in a common
    # planar arrangement. This handles shared outer edges and setbacks
    # without T-junctions at slab interfaces.
    empty=Polygon();caps=[]
    for i in range(len(bands)+1):
        below=bands[i-1]["shape"] if i else empty
        above=bands[i]["shape"] if i<len(bands) else empty
        z=(bands[i]["lo"] if i<len(bands) else bands[-1]["hi"])*pitch
        for g,up in ((below.difference(above),True),(above.difference(below),False)):
            if not g.is_empty:caps.append((g,z,up))
    nodes=sorted(set(line_nodes(unary_union([b["shape"].boundary for b in bands]+[g.boundary for g,_,_ in caps]))))
    tris=[];roles=[];faces=[]
    def emit(t,role):
        q=[tuple(round(float(v),6) for v in p) for p in t];normal(q);tris.append(q);roles.append(role)
    for band in bands:
        z,Z=band["lo"]*pitch,band["hi"]*pitch
        for p in densify(band["shape"],nodes):
            for r in (p.exterior,*p.interiors):
                for a,b in zip(list(r.coords),list(r.coords)[1:]):
                    emit([(*a,z),(*b,z),(*b,Z)],"wall")
                    emit([(*a,z),(*b,Z),(*a,Z)],"wall")
                    L=math.dist(a,b)
                    faces.append(dict(start=list(a),end=list(b),outward=[(b[1]-a[1])/L,(a[0]-b[0])/L],length=L,level_interval=[band["lo"],band["hi"]],z_interval=[z,Z],active_sources=band["active"]))
    for g,z,up in caps:
        for p in densify(g,nodes):
            ts=constrained_delaunay_triangles(p)
            if not math.isclose(sum(t.area for t in ts.geoms),p.area,rel_tol=1e-9,abs_tol=1e-6):raise ValueError("cap area mismatch")
            for t in sorted(ts.geoms,key=lambda t:tuple(sorted(t.exterior.coords))):
                if not p.covers(t):raise ValueError("cap outside occupied boundary")
                emit([(*v,z) for v in list(orient(t,sign=1. if up else -1.).exterior.coords)[:-1]],"roof" if up else "base")
    expected=sum(b["shape"].area*(b["hi"]-b["lo"])*pitch for b in bands)
    volume=manifold(tris)
    if not math.isclose(volume,expected,rel_tol=2e-6,abs_tol=1e-5):raise ValueError("union volume mismatch")
    if len(tris)>max_triangles:raise ValueError("shell budget exceeded")
    return dict(schema="a01.owner-volume-hypothesis.v1",source_ids=ids,pitch_m_inferred=pitch,observed_absolute_height=False,
        production_eligible=False,triangles=tris,roles=roles,wall_bands=faces,triangle_count=len(tris),
        union_volume_m3=volume,expected_volume_m3=expected,naive_overlap_volume_m3=sum(ps[v["id"]].area*(v["top_level"]-v["min_level"])*pitch for v in volumes)-expected,
        bands=[dict(level_interval=[b["lo"],b["hi"]],active_sources=b["active"],area_m2=b["shape"].area,footprints=[dict(exterior=list(p.exterior.coords)[:-1],holes=[list(r.coords)[:-1] for r in p.interiors]) for p in polygons(b["shape"])]) for b in bands])
