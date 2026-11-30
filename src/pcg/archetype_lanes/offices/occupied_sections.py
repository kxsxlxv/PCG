"""A04 occupied podium/setback shell research, NOT connected to Adapter V1.

Only detached flat offices; no guessed height, no changed ground polygon.
Returns a separately validated research shell and section metadata, not a
production mesh or new ABI. Party walls and ambiguous building parts fail closed.
"""
from dataclasses import dataclass
import math
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon
from shapely.ops import unary_union
from pcg.footprint import Footprint
from pcg.massing import _assemble
from pcg.archetypes import stable

@dataclass(frozen=True)
class Section:
    start_floor: int
    end_floor: int
    exterior: tuple
    holes: tuple

    def polygon(self):
        return Polygon(self.exterior,self.holes)

def _section(f,start,end):
    return Section(start,end,f.exterior,f.holes)

def _inset(p,dist,minimum_ratio):
    q=p.buffer(-dist,join_style=2,mitre_limit=2)
    if q.geom_type!="Polygon" or q.is_empty or not q.is_valid:
        return None
    if not p.covers(q) or q.area<p.area*minimum_ratio or p.area-q.area<15.:
        return None
    if q.minimum_clearance<.12 or q.minimum_rotated_rectangle.area<60.:
        return None
    return q

def choose_sections(spec):
    """Design prior only. No shell dispatch or observed building-parts inference."""
    if spec.get("use")!="office" or spec.get("roof")!="flat":
        return None,"only flat offices"
    if spec.get("archetype") not in {"glass_grid","modern_ribbon","office_stone_grid"}:
        return None,"no occupied setback prior for this family"
    if spec.get("party_edges"):
        return None,"party continuity requires common section-wall contract"
    tags=(spec.get("geo") or {}).get("observations_osm") or {}
    if tags.get("building:part") not in (None,"","no") or tags.get("min_height") or tags.get("building:min_level"):
        return None,"observed part/raised volume unsupported"
    n=spec["floors"]; h=spec["top_m"]
    if n<4 or not math.isclose(h,spec["eave_m"],abs_tol=1e-8,rel_tol=0.) or h/n<2.1:
        return None,"incompatible observed levels/flat top"
    f=Footprint(spec["building_id"],spec["footprint"]["exterior"],spec["footprint"].get("holes",()))
    p=f.polygon()
    if p.area<180.:
        return None,"small base"
    # Podium is 1–2 occupied floors; all original floors remain, upper
    # volume is inferred, never claimed as surveyed.
    podium=2 if n>=7 else 1
    short=min(math.dist(a,b) for a,b in zip(list(p.minimum_rotated_rectangle.exterior.coords)[:4],
                     list(p.minimum_rotated_rectangle.exterior.coords)[1:5]))
    d=min(3.2,max(1.35,short*.085))
    upper=None
    for v in (d,d*.8,d*.6,1.15):
        upper=_inset(p,v,.55)
        if upper is not None:break
    if upper is None:return None,"no connected inset with adequate occupied area"
    u=Footprint(f.building_id+":upper",list(upper.exterior.coords)[:-1],
                [list(r.coords)[:-1] for r in upper.interiors])
    sections=[_section(f,0,podium),_section(u,podium,n)]
    if n>=10 and stable(f.building_id,spec["seed"],"office-terrace-2")%100<65:
        high=_inset(u.polygon(),min(2.4,d),.67)
        if high is not None:
            v=Footprint(f.building_id+":top",list(high.exterior.coords)[:-1],
                        [list(r.coords)[:-1] for r in high.interiors])
            end=n-2
            sections=[sections[0],_section(u,podium,end),_section(v,end,n)]
    return tuple(sections),None

def build_research(spec):
    sections,reason=choose_sections(spec)
    if sections is None:return None,reason
    original=sections[0].polygon()
    n=spec["floors"];h=spec["top_m"];bid=spec["building_id"]
    # Pin observed endpoints exactly; intermediate floors use interpolation.
    def z(floor):
        if floor==0:return 0.
        if floor==n:return h
        return h*(floor/n)
    vertices=[];lookup={};surfaces=[];wall_meta=[];roof_parts=[]
    def vertex(x,y,Z):
        p=(float(x),float(y),float(Z))
        if p not in lookup:lookup[p]=len(vertices);vertices.append(p)
        return lookup[p]
    def cap(p,Z,name,role,up):
        parts=tuple(constrained_delaunay_triangles(p).geoms)
        if not parts or any(not p.covers(q) for q in parts) or unary_union(parts).symmetric_difference(p).area>1e-7:
            raise ValueError("cap triangulation failed exact coverage")
        if abs(sum(q.area for q in parts)-p.area)>1e-7:
            raise ValueError("cap overlap")
        for j,q in enumerate(parts):
            if q.area<=1e-9:raise ValueError("degenerate cap")
            xy=list(q.exterior.coords)[:-1]
            if q.exterior.is_ccw!=up:xy.reverse()
            surfaces.append((f"{name}:{j}",role,tuple(vertex(x,y,Z) for x,y in xy)))
    cap(original,0.,"base","base",False)
    for i,sec in enumerate(sections):
        lo,hi=z(sec.start_floor),z(sec.end_floor)
        for ri,ring in enumerate((sec.exterior,*sec.holes)):
            for ei,(a,b) in enumerate(zip(ring,ring[1:]+ring[:1])):
                # Both exterior CCW and hole CW rings have the material on
                # their left; this ordering yields outward-oriented walls.
                ids=(vertex(*a,lo),vertex(*b,lo),vertex(*b,hi),vertex(*a,hi))
                name=f"section:{i}:wall:{ri}:{ei}"
                surfaces.append((name,"wall",ids))
                wall_meta.append(dict(surface=bid+":"+name,section=i,ring=ri,edge=ei,
                                      first_floor=sec.start_floor,last_floor_exclusive=sec.end_floor,
                                      start=a,end=b,courtyard=ri>0))
        p=sec.polygon()
        if i+1<len(sections):
            upper=sections[i+1].polygon()
            if not p.covers(upper):raise ValueError("upper section escapes podium")
            terrace=p.difference(upper)
            if terrace.geom_type not in {"Polygon","MultiPolygon"}:
                raise ValueError("invalid terrace partition")
            parts=tuple(terrace.geoms) if terrace.geom_type=="MultiPolygon" else (terrace,)
            for j,q in enumerate(parts):
                cap(q,hi,f"section:{i}:terrace:{j}","roof",True)
                roof_parts.append(q)
        else:
            cap(p,hi,f"section:{i}:roof","roof",True)
            roof_parts.append(p)
    # Existing shared topology validator enforces every edge has two
    # opposite incidences. No internal overlapping slabs.
    shell=_assemble(bid,vertices,surfaces)
    triangles=shell.triangles()
    if len(triangles)>300:return None,"research silhouette exceeds Far 300"
    roof_union=unary_union(roof_parts)
    if roof_union.symmetric_difference(original).area>1e-7 or abs(sum(q.area for q in roof_parts)-original.area)>1e-7:
        raise ValueError("roof projection not exact nonoverlapping ground union")
    # Independent volume check.
    volume=0.
    for _,(ia,ib,ic) in triangles:
        a,b,c=(vertices[j] for j in (ia,ib,ic))
        cross=(b[1]*c[2]-b[2]*c[1],b[2]*c[0]-b[0]*c[2],b[0]*c[1]-b[1]*c[0])
        volume+=sum(x*y for x,y in zip(a,cross))/6
    expected=sum(sec.polygon().area*(z(sec.end_floor)-z(sec.start_floor)) for sec in sections)
    if not math.isclose(volume,expected,rel_tol=1e-9,abs_tol=1e-6) or volume<=0:
        raise ValueError("signed volume mismatch")
    if min(v[2] for v in vertices)!=0. or max(v[2] for v in vertices)!=h:
        raise ValueError("height changed")
    return dict(shell=shell,sections=sections,walls=wall_meta,triangles=len(triangles),
                volume_m3=volume,expected_volume_m3=expected,
                roof_union_error_m2=roof_union.symmetric_difference(original).area,
                terrace_m2=original.area-sections[-1].polygon().area,
                source="inferred occupied section research; not native active",
                footprint_digest=Footprint(bid,spec["footprint"]["exterior"],spec["footprint"].get("holes",())).digest(),
                floor_levels=[z(i) for i in range(n+1)]),None
