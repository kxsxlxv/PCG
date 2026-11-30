"""Experimental occupied hotel setback shell; not an Adapter V1 callback.

Numerical probe only. No replacement of source GIS, facade records, material
roles or production shell. Coordinates are quantized at 1e-8 m for topology.
"""
import math
from collections import Counter
from shapely import constrained_delaunay_triangles, set_precision
from shapely.geometry import Polygon, LineString, Point
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from pcg.footprint import Footprint

GRID=1e-8

def polygons(g):
    return [g] if g.geom_type=="Polygon" else list(g.geoms)

def candidate(spec):
    if (spec["archetype"] not in ("terraced_aparthotel","resort_room_wing","panoramic_hotel") or spec["roof"]!="flat"
        or spec["floors"]<4 or spec["footprint"]["holes"]):
        return None
    if (spec.get("geo",{}).get("observations_osm") or {}).get("building:part"):
        return None
    fp=Footprint(spec["building_id"],spec["footprint"]["exterior"])
    base=orient(set_precision(fp.polygon(),GRID),1.)
    party=[LineString([fp.exterior[j],fp.exterior[(j+1)%len(fp.exterior)]])
           for ri,j in spec["party_edges"] if ri==0]
    for dep in (2.4,2.,1.65,1.35,1.1):
        if spec["archetype"]=="terraced_aparthotel":
            core=base.buffer(-dep,join_style=2)
            protected=unary_union([p.buffer(dep+1.25,cap_style=3,join_style=2)
                                   for p in party]).intersection(base) if party else Polygon()
            upper=set_precision(core.union(protected).intersection(base),GRID)
        else:
            # At the two-storey podium retain the exact ends of party edges;
            # move other vertices along the bounded inward miter. Unlike
            # buffering a protected line this does not create tiny slivers
            # on nearly collinear original GIS sides.
            ring=list(base.exterior.coords)[:-1]
            normals=[]
            for a,b in zip(ring,ring[1:]+ring[:1]):
                length=math.dist(a,b)
                normals.append((-(b[1]-a[1])/length,(b[0]-a[0])/length))
            moved=[]
            for i,q in enumerate(ring):
                if any(Point(q).distance(edge)<5e-7 for edge in party):
                    moved.append(q);continue
                a,b=normals[i-1],normals[i]
                denom=1+sum(x*y for x,y in zip(a,b))
                if denom<.13:break
                delta=tuple(dep*(a[k]+b[k])/denom for k in range(2))
                if math.hypot(*delta)>dep*4:break
                moved.append(tuple(q[k]+delta[k] for k in range(2)))
            if len(moved)!=len(ring):continue
            raw=Polygon(moved)
            if not raw.is_valid:continue
            upper=set_precision(raw,GRID)
            if not base.covers(upper):continue
        if (upper.geom_type!="Polygon" or upper.interiors or not upper.is_valid
            or not .62<=upper.area/base.area<=.83 or upper.minimum_clearance<.06):
            continue
        if any(p.difference(upper.boundary.buffer(5e-7)).length>1e-6 for p in party):
            continue
        terrace=base.difference(upper)
        if not terrace.is_valid or any(p.geom_type!="Polygon" or p.area<10 for p in polygons(terrace)):
            continue
        return base,orient(upper,1.),terrace,dep
    return None

def mesh(spec):
    result=candidate(spec)
    if result is None:return None
    base,upper,terrace,depth=result
    split=spec["floors"]-2 if spec["archetype"]=="terraced_aparthotel" else 2
    z=spec["eave_m"]*split/spec["floors"];top=spec["top_m"]
    # Node all ring segments consistently at shared terrace boundary vertices.
    regions=[base,upper,*polygons(terrace)]
    def key(p):return tuple(round(float(x),8) for x in p)
    nodes=sorted({key(p) for g in regions for ring in [g.exterior,*g.interiors]
                  for p in list(ring.coords)[:-1]})
    def ring(r):
        src=[key(p) for p in list(r.coords)[:-1]];out=[]
        for a,b in zip(src,src[1:]+src[:1]):
            dx,dy=b[0]-a[0],b[1]-a[1];l2=dx*dx+dy*dy
            values=[(0.,a)]
            for p in nodes:
                if p==a or p==b:continue
                t=((p[0]-a[0])*dx+(p[1]-a[1])*dy)/l2
                if 1e-7<t<1-1e-7 and abs((p[0]-a[0])*dy-(p[1]-a[1])*dx)/math.sqrt(l2)<4e-8:
                    values.append((t,p))
            out.extend(p for _,p in sorted(values))
        return out
    def noded(g):
        return orient(Polygon(ring(g.exterior),[ring(h) for h in g.interiors]),1.)
    base,upper,terraces=noded(base),noded(upper),[noded(g) for g in polygons(terrace)]
    v=[];ids={};tri=[]
    def vertex(p):
        k=key(p)
        if k not in ids:ids[k]=len(v);v.append(k)
        return ids[k]
    def add(role,pts):tri.append((role,tuple(vertex(p) for p in pts)))
    def cap(g,h,role):
        for t in constrained_delaunay_triangles(g).geoms:
            xy=list(orient(t,-1. if role=="base" else 1.).exterior.coords)[:-1]
            add(role,[(x,y,h) for x,y in xy])
    wall_records=[]
    fp=Footprint(spec["building_id"],spec["footprint"]["exterior"])
    observed_edges=[LineString([fp.exterior[j],fp.exterior[(j+1)%len(fp.exterior)]]) for ri,j in spec["party_edges"] if ri==0]
    def walls(g,z0,z1,section,floor_interval):
        for ri,r in enumerate([g.exterior,*g.interiors]):
            xy=[key(p) for p in list(r.coords)[:-1]]
            start=min(range(len(xy)),key=lambda i:xy[i])
            xy=xy[start:]+xy[:start]
            for ei,(a,b) in enumerate(zip(xy,xy[1:]+xy[:1])):
                p=(*a,z0);q=(*b,z0);R=(*b,z1);s=(*a,z1)
                first=len(tri)
                add("wall",(p,q,R));add("wall",(p,R,s))
                L=math.dist(a,b);line=LineString([a,b])
                matches=[i for i,edge in enumerate(observed_edges) if line.intersection(edge.buffer(5e-7,cap_style=2)).length>1e-6]
                # Conservative closed classification for any original party span.
                wall_records.append(dict(id=f'{spec["building_id"]}:probe:{section}:wall:{ri}:{ei}',
                    section=section,ring=ri,start=a,end=b,length=L,
                    outward=((b[1]-a[1])/L,-(b[0]-a[0])/L),z0=z0,z1=z1,
                    floors=floor_interval,party=bool(matches),party_source_indices=matches,
                    triangle_indices=[first,first+1]))
    cap(base,0.,"base")
    walls(base,0.,z,"lower",[0,split])
    walls(upper,z,top,"upper",[split,spec["floors"]])
    for g in terraces:cap(g,z,"terrace")
    cap(upper,top,"roof")
    directed=Counter((a,b) for _,t in tri for a,b in zip(t,t[1:]+t[:1]))
    assert all(n==1 and directed[b,a]==1 for (a,b),n in directed.items()),"nonmanifold edge"
    assert all(len(set(t))==3 for _,t in tri)
    src=Polygon(spec["footprint"]["exterior"])
    assert base.symmetric_difference(src).area<1e-5
    assert abs(sum(g.area for g in terraces)+upper.area-base.area)<1e-5
    # Each original party edge remains fully covered on both occupied bands.
    for section in ("lower","upper"):
        lines=[LineString([r["start"],r["end"]]) for r in wall_records if r["section"]==section and r["party"]]
        covered=unary_union(lines).buffer(5e-7) if lines else Polygon()
        assert all(edge.difference(covered).length<1e-6 for edge in observed_edges)
    sections=[dict(id="lower",floors=[0,split],z=[0.,z],polygon=list(base.exterior.coords)[:-1]),
              dict(id="upper",floors=[split,spec["floors"]],z=[z,top],polygon=list(upper.exterior.coords)[:-1])]
    roof_regions=[dict(section="lower",role="terrace",z=z,exterior=list(g.exterior.coords)[:-1],
                       holes=[list(h.coords)[:-1] for h in g.interiors]) for g in terraces]
    roof_regions.append(dict(section="upper",role="roof",z=top,exterior=list(upper.exterior.coords)[:-1],holes=[]))
    return dict(building_id=spec["building_id"],vertices=v,triangles=tri,depth_m=depth,
                sections=sections,section_walls=wall_records,roof_regions=roof_regions,
                massing_kind="upper_setback" if spec["archetype"]=="terraced_aparthotel" else "two_storey_podium",
                terrace_z=z,top_m=top,base_area=base.area,upper_area=upper.area,
                terrace_area=sum(g.area for g in terraces),party_edges=len(spec["party_edges"]),
                terrace_components=len(terraces),source="inferred experimental massing; not active")
