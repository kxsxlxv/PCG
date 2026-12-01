"""V3 bounded roof recovery. Existing footer and actual inset roof patch.

No new shared material, shader or ABI. Both alternatives are explicit
design priors, never a reconstructed roof or structural certification.
"""
from collections import Counter
from copy import deepcopy
import math,re
import numpy as np
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

def key(p):return (p.get("stack_id",p["module"]),p["role"],p.get("face",-1))
def roof_colour(source,plan):
    if plan.get("roof_color_srgb") is not None or plan.get("roof_appearance") is not None:
        return None,"existing_appearance"
    if plan["decision"]["actual_roof"]!="flat":return None,"not_flat"
    geo=source.get("geo") or {};obs=geo.get("observations_osm") or {}
    tag=obs.get("roof:colour",obs.get("roof:color"))
    if tag is not None:
        value=str(tag).strip().lower()
        colors={"grey":"808080","gray":"808080","white":"eeeeee","black":"303030","silver":"b0b0b0","brown":"80654f"}
        value=colors.get(value,value.removeprefix("#"))
        if not re.fullmatch(r"[0-9a-f]{6}",value):return None,"unknown_osm_colour"
        return dict(source="OSM",srgb=[int(value[i:i+2],16)/255 for i in (0,2,4)],confidence=.35),"lexical_osm_not_calibrated"
    year=geo.get("construction_year")
    if type(year)!=int or not 1990<=year<=2026:return None,"unknown_age_no_prior"
    # Restrained neutral roof fields; not an observation. Never override
    # a roof material tag that may make this prior inappropriate.
    material=obs.get("roof:material")
    if material and str(material).lower() not in ("concrete","asphalt","bitumen","tar","gravel"):return None,"unhandled_roof_material"
    rgb="a4a5a1" if year>=2015 else "929590" if year>=2005 else "797b79"
    return dict(source="regional_design_prior",srgb=[int(rgb[i:i+2],16)/255 for i in (0,2,4)],confidence=.35),"regional_neutral_not_observed"

def boundary(tris):
    """Directed float32 boundary. Internal edges must pair exactly."""
    edges=Counter();faces=set()
    for tri in np.asarray(tris,dtype="<f4"):
        a,b,c=map(lambda p:tuple(map(float,p)),tri)
        face=tuple(sorted((a,b,c)))
        if face in faces or len(set(face))!=3 or np.linalg.norm(np.cross(tri[1]-tri[0],tri[2]-tri[0]))<1e-8:raise ValueError("degenerate roof patch")
        faces.add(face);edges.update(((a,b),(b,c),(c,a)))
    if any(v!=1 for v in edges.values()):raise ValueError("nonmanifold roof patch")
    return {e for e in edges if e[::-1] not in edges}

def _cap(poly,z):
    return [[(*p,z) for p in list(orient(t,sign=1.).exterior.coords)[:-1]] for t in sorted(constrained_delaunay_triangles(poly).geoms,key=lambda t:tuple(sorted(t.exterior.coords[:-1])))]

def _uv(tris):
    rows=[]
    for tri in np.asarray(tris,float):
        n=np.cross(tri[1]-tri[0],tri[2]-tri[0]);n/=np.linalg.norm(n)
        rows.append((tri[:,:2] if abs(n[2])>.9 else np.column_stack((tri[:,:2]@np.array([-n[1],n[0]]),tri[:,2]))).tolist())
    return rows

def inset(source,recipe,cap,depth=.32,width=.22):
    plan=recipe["plan"];arch=plan["architecture"];top=float(arch["floor_levels"][-1])
    def reject(reason):return deepcopy(recipe),dict(decision=reason)
    if (source.get("roof")!="flat" or plan["decision"]["actual_roof"]!="flat" or
        abs(source["top_m"]-top)>1e-6 or abs(source["eave_m"]-top)>1e-6):
        return reject("unverified_flat_extent")
    if plan.get("roof_access") or any(o.get("access_kind")=="roof" for f in arch["facades"] for o in f["openings"]):
        return reject("roof_access")
    if any(o["z"]+o["height"]>top-depth-.08 for f in arch["facades"] for o in f["openings"]):
        return reject("top_aperture_clearance")
    chosen=[]
    for part in plan["parts"]:
        xyz=np.asarray(part["triangles"],float).reshape(-1,3)
        if not len(xyz):return reject("empty_part")
        if part["role"]=="roof" and part["kind"]=="shell" and part["family"]!="terrace_paving" and np.max(np.abs(xyz[:,2]-top))<1e-6:
            chosen.append(part);continue
        if xyz[:,2].max()>top+1e-6:return reject("existing_above_height")
        if xyz[:,2].max()>top-depth-1e-6 and not (part["role"]=="wall" and part["kind"]=="shell"):
            return reject("upper_geometry_conflict")
    if not chosen or len({key(p) for p in chosen})!=1:return reject("ambiguous_top_cap")
    oldtris=[tri for p in chosen for tri in p["triangles"]]
    if any(np.cross(np.subtract(t[1],t[0]),np.subtract(t[2],t[0]))[2]<=1e-8 for t in oldtris):return reject("top_cap_orientation")
    if any(np.max(np.abs(np.asarray(p["triangles"],float)[:,:,:2]-np.asarray(p["uv"],float)))>1e-5 for p in chosen):
        return reject("unsupported_roof_uv")
    outer=unary_union([Polygon(np.asarray(t)[:,:2]) for t in oldtris])
    if outer.geom_type!="Polygon" or not outer.is_valid or outer.interiors or outer.area<20:return reject("complex_top_polygon")
    if abs(sum(Polygon(np.asarray(t)[:,:2]).area for t in oldtris)-outer.area)>1e-5:return reject("overlapping_top_triangles")
    inner=outer.buffer(-width,join_style=2)
    if inner.geom_type!="Polygon" or inner.is_empty or not inner.is_valid or inner.interiors or inner.area<.70*outer.area:
        return reject("inset_topology")
    ring=outer.difference(inner)
    if ring.geom_type!="Polygon" or len(ring.interiors)!=1 or not ring.is_valid:return reject("ring_topology")
    roof=_cap(inner,top-depth);coping=_cap(ring,top)
    pts=list(orient(inner,sign=1.).exterior.coords)
    for a,b in zip(pts,pts[1:]):
        p,q=(*a,top-depth),(*b,top-depth);P,Q=(*a,top),(*b,top)
        coping.extend([[p,P,Q],[p,Q,q]])
    try:
        if boundary(oldtris)!=boundary(roof+coping):return reject("outer_boundary_changed")
    except ValueError:return reject("invalid_patch_manifold")
    def volume(tris):return sum(float(np.dot(a,np.cross(b,c)))/6 for a,b,c in np.asarray(tris,float))
    delta=volume(oldtris)-volume(roof+coping)
    if not math.isclose(delta,inner.area*depth,rel_tol=1e-5,abs_tol=1e-5):return reject("volume_delta")
    before=sum(len(p["triangles"]) for p in plan["parts"])
    after=before-len(oldtris)+len(roof)+len(coping)
    if after>cap or after-before>48:return reject("budget")
    result=deepcopy(recipe);p=result["plan"]
    oldkey=key(chosen[0]);part=deepcopy(chosen[0]);part.update(triangles=roof,uv=_uv(roof))
    rim=dict(module=plan["id"]+":a01:v3:roof_inset",role="parapet",kind="module",family="concrete",triangles=coping,uv=_uv(coping))
    if key(rim) in {tuple(k) for k in recipe["keys"]}:return reject("rim_key_alias")
    p["parts"]=[q for q in p["parts"] if key(q)!=oldkey]+[part,rim]
    result["keys"]=sorted([tuple(k) for k in recipe["keys"]]+[key(rim)])
    return result,dict(decision="candidate",old_key=list(oldkey),rim_key=list(key(rim)),top_m=top,
                       inset_depth_m=depth,rim_width_m=width,original_roof_area_m2=outer.area,inner_area_m2=inner.area,
                       volume_removed_m3=delta,triangles_before=before,triangles_after=after,
                       added_triangles=after-before,source="procedural_nonaccessible_roof_prior",production_eligible=False)
