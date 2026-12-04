"""A01 bounded occupied pilot. Source-pinned research only, not shared dispatch."""
import hashlib
import json
from pathlib import Path
from dataclasses import replace
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from pcg.footprint import Footprint
from pcg.adler import BY_ID
from .grammar import plan
from .occupied_research import propose,compile_research_shell

ARCHIVE="c689834c53074cf0029ff2c54ed0ec406e07f6d608af8f5c4e286f7054971a99"
IDS={"osm:way:836715206":"stacked_frame","osm:way:761519259":"horizontal_terraces"}


def compact_proposal(fp,spec, *, general=False):
    source=propose(fp,spec["archetype"],spec["floors"],spec["eave_m"],
                   spec["party_edges"],spec["geo"]["observations_osm"])
    if source is None:
        return None
    if compile_research_shell(source) is not None and (not general or len(source["sections"])==2):
        return source,"unmodified_inferred_sections"
    # No change to measured base. The 53-edge curved horizontal case has
    # too little Far budget for two exact full-detail inferred upper rings.
    # Choose one safe setback, fixed across all three tiers; never change
    # the actual mass between LODs, or silently simplify observed parts.
    if spec["archetype"]!="horizontal_terraces" or len(source["sections"])!=3:
        return None
    p=fp.polygon()
    for inset in (1.8,2.2,2.7):
        raw=p.buffer(-inset,join_style=2)
        for tol in (.25,.5,.75,1.,1.25,1.5,1.8,2.):
            upper=raw.simplify(tol,preserve_topology=True)
            if (upper.geom_type!="Polygon" or not upper.is_valid or upper.interiors
                or not p.covers(upper) or p.boundary.distance(upper.boundary)<.9
                or not .48<=upper.area/p.area<=.90 or upper.buffer(-2.5).is_empty):
                continue
            row0=dict(source["sections"][0])
            first=row0["floor_end"]
            row1=dict(source["sections"][1],floor_end=spec["floors"],
                      z1=spec["eave_m"],
                      exterior=[list(x) for x in orient(upper,sign=1.).exterior.coords[:-1]])
            if row1["floor_start"]!=first:
                raise ValueError("floor continuity")
            candidate=dict(source,sections=[row0,row1])
            if compile_research_shell(candidate) is not None:
                return candidate,f"inferred_single_setback_inset={inset}_simplify={tol}"
    return None


def audit_case(spec, *, general=False):
    bid=spec["building_id"]
    if (not general and IDS.get(bid)!=spec["archetype"]) or spec["use"]!="apartments" or spec["roof"]!="flat":
        raise ValueError("not a frozen A01 occupied candidate")
    fp=Footprint(bid,spec["footprint"]["exterior"],spec["footprint"]["holes"])
    result=compact_proposal(fp,spec,general=general)
    if result is None:
        raise ValueError(f"{bid}: no safe <=300 shell")
    proposal,policy=result
    shell=compile_research_shell(proposal)
    if shell is None or shell["triangle_count"]>300:
        raise ValueError("invalid bounded closed shell")
    # Independent section footprint and roof union oracle, without buffer
    # forgiveness. The measured base is exact, higher footprints inferred.
    plates=[Polygon(s["exterior"],s["holes"]) for s in proposal["sections"]]
    if not plates[0].equals_exact(fp.polygon(),0):
        raise ValueError("changed base footprint")
    floors=spec["floors"];eave=spec["eave_m"]
    if proposal["max_top"]!=eave or proposal["floors"]!=floors:
        raise ValueError("top/floor change")
    walls=[];roof=[];terraces=[];layouts=[]
    for i,(section,p) in enumerate(zip(proposal["sections"],plates)):
        start,end=section["floor_start"],section["floor_end"]
        z0,z1=section["z0"],section["z1"]
        if z0!=eave*start/floors or z1!=eave*end/floors:
            raise ValueError("not on canonical floors")
        if i and (not plates[i-1].covers(p) or plates[i-1].boundary.distance(p.boundary)<.09):
            raise ValueError("unsupported section")
        section_fp=fp if i==0 else Footprint(section["id"],section["exterior"],section["holes"])
        a=BY_ID[spec["archetype"]]
        local,front,overrides=plan(section_fp,a,end-start,z1-z0,(),spec["seed"])
        # Independent local window planning: no reuse/stretching old full
        # elevation. Upper section door removed until terrace access/guard
        # policy is approved. Every aperture remains in global floor space.
        faces=[]
        for fc in local.facades:
            ops=tuple(replace(o,floor=o.floor+start,z=o.z+z0) for o in fc.openings
                      if i==0 or o.role!="door")
            for o in ops:
                if not (start<=o.floor<end and z0<=o.z and o.z+o.height<=z1+1e-8):
                    raise ValueError("aperture beyond occupied section")
            faces.append(replace(fc,openings=ops))
            walls.append(dict(section=section["id"],facade=fc.id,
                    wall_id=fc.id.replace(":facade:",":wall:"),
                    start=list(fc.start),end=list(fc.end),length=fc.length,
                    outward=list(fc.outward),z=[z0,z1],floor_range=[start,end],
                    openings=len(ops)))
        layouts.append(dict(section=section["id"],facades=len(faces),
                            openings=sum(len(f.openings) for f in faces)))
        exposed=p.difference(plates[i+1]) if i+1<len(plates) else p
        roof.append(exposed)
        if i+1<len(plates):
            # Candidate protected perimeter metadata. It is not a guard
            # mesh, no claim of walkable access or actual native integration.
            terraces.append(dict(section=section["id"],z=z1,area_m2=exposed.area,
                perimeter=list(p.exterior.coords)[:-1],guard_height_m=1.05,
                access="not_claimed",far="opaque_nonwalkable"))
    if unary_union(roof).symmetric_difference(fp.polygon()).area>1e-7:
        raise ValueError("roof projection union mismatch")
    if len({w["wall_id"] for w in walls})!=len(walls):
        raise ValueError("wall identity alias")
    return dict(id=bid,archetype=spec["archetype"],policy=policy,
        observed_height=spec["observed_height"],footprint_digest=fp.digest(),
        floors=floors,eave_m=eave,sections=proposal["sections"],
        shell_triangles=shell["triangle_count"],volume_m3=shell["volume_m3"],
        terrace_area_m2=shell["terrace_area_m2"],walls=walls,section_layouts=layouts,
        terraces=terraces,roof_union_error_m2=unary_union(roof).symmetric_difference(fp.polygon()).area,
        scope="CPU research only; actual PCG2/PCS1 roundtrip and guards not yet implemented")


def audit_archive(path):
    raw=Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=ARCHIVE:
        raise ValueError("incorrect Stage37 source bytes")
    all_rows=json.loads(raw)
    rows=[r for r in all_rows if r["building_id"] in IDS]
    if len(rows)!=len(IDS) or {r["building_id"] for r in rows}!=set(IDS):
        raise ValueError("missing exact occupied IDs")
    return dict(source_sha256=ARCHIVE,rows=[audit_case(s) for s in rows])


if __name__=="__main__":
    import sys
    p=audit_archive(sys.argv[1])
    Path(sys.argv[2]).write_text(json.dumps(p,indent=2,allow_nan=False),encoding="utf-8")
    print("A01_OCCUPIED_RESEARCH",[(r["id"],r["shell_triangles"]) for r in p["rows"]])
