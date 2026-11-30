"""A04 independent lab exporter. No mutation of shared registry or core.
Reads the frozen local Adler GeoJSON; outputs standard Stage35 plans.
Run from PCG root: PYTHONPATH=src:lab python lab/stage35/archetype_lanes/offices/prepare.py INPUT OUT
On Windows use PYTHONPATH=src;lab. Native use requires coordinator review.
"""
from collections import Counter, defaultdict
from dataclasses import asdict
import argparse
import hashlib
import json
import math
from pathlib import Path
from shapely.geometry import Polygon, LineString
from shapely.strtree import STRtree
from shapely.errors import GEOSException
from pcg import massing
from pcg.footprint import Footprint
from pcg.archetypes import stable
from pcg.archetype_lanes.offices import grammar as g
from stage35 import adler_cases
from stage35.adler_plan import profile_roof, triangulate_roof, allocate_modules

def number_tag(tags,name,integer=False):
    if name not in tags or tags[name] in (None,""):
        return None
    if not isinstance(tags[name],str):
        raise ValueError(f"unsupported {name}")
    value=adler_cases.int_tag(tags,name) if integer else adler_cases.metres(tags,name)
    if value is None:raise ValueError(f"unsupported {name}")
    return value

def resolve(poly,tags,bid,geometries,index,seed):
    if not isinstance(bid,str) or not bid:raise ValueError("missing source ID")
    if g.classify(tags)!="office":raise ValueError("not office")
    anchor=poly.centroid
    x,y=anchor.x,anchor.y
    outline=adler_cases.rings(poly,x,y)
    f=Footprint(bid,outline["exterior"],outline["holes"])
    observed_roof=tags.get("roof:shape")
    if observed_roof and observed_roof not in adler_cases.ROOF:raise ValueError("unsupported observed roof")
    roof=adler_cases.ROOF.get(observed_roof)
    h=number_tag(tags,"height")
    observed_levels=number_tag(tags,"building:levels",True)
    rise_tag=number_tag(tags,"roof:height")
    roof_levels=number_tag(tags,"roof:levels",True)
    if roof=="flat" and (rise_tag or roof_levels):raise ValueError("conflicting flat roof tags")
    # Positive observed roof rise/levels imply a non-flat roof; shape remains
    # a prior until explicitly observed.
    if not roof and (rise_tag or roof_levels):roof="hip"
    if tags.get("min_height") or tags.get("building:min_level"):
        raise ValueError("raised building not supported")
    if tags.get("building:part") not in (None,"","no"):
        raise ValueError("part not supported")
    year,year_source=adler_cases.construction_year(tags,None)
    floors=observed_levels
    if floors is None:
        assumed_rise=rise_tag or (roof_levels*2.25 if roof_levels else (2.5 if roof and roof!="flat" else 0.))
        floors=max(1,round((h-assumed_rise)/3.6)) if h else 5
    a=g.select(bid,seed,floors,roof,year=year,region="caucasus")
    if a is None:raise ValueError("no compatible office prior")
    roof=roof or a.roof
    if roof=="flat":
        rise=0.
    else:
        rise=rise_tag or (roof_levels*2.25 if roof_levels else min(4.5,max(.65,adler_cases.dimensions(poly)[0]*.20)))
        if h and not (rise_tag or roof_levels):
            rise=min(rise,max(.1,h-1.8*floors))
    eave=h-rise if h is not None else floors*3.6
    top=h if h is not None else eave+rise
    if eave/floors<1.8:raise ValueError("incompatible observed height/levels")
    obstacles=[q for i in index.query(poly.buffer(3.),predicate="intersects")
               if (q:=geometries[i]).geom_type=="Polygon" and not q.equals(poly)
               and q.intersection(poly).area<poly.area*.35]
    party=[]
    for ri,ring in enumerate((f.exterior,*f.holes)):
        for ei,(p,q) in enumerate(zip(ring,ring[1:]+ring[:1])):
            line=LineString([(p[0]+x,p[1]+y),(q[0]+x,q[1]+y)])
            if any(line.intersection(other.buffer(.10)).length>.45*line.length for other in obstacles):
                party.append((ri,ei))
    return dict(building_id=bid,seed=seed,archetype=a.id,use="office",footprint=outline,
                area_m2=poly.area,floors=floors,eave_m=eave,top_m=top,roof=roof,
                observed_roof=bool(observed_roof),observed_height=h is not None,
                party_edges=party,obstacles=[adler_cases.rings(q,x,y) for q in obstacles],
                geo=dict(horizontal_crs="EPSG:32637",anchor_easting=x,anchor_northing=y,
                         vertical_datum=None,test_ground_m=0.,observations_osm=tags,
                         construction_year=year,year_source=year_source,
                         floor_source="OSM" if observed_levels else "height_prior" if h else "profile prior",
                         roof_source="OSM" if observed_roof else "profile prior",
                         height_source="OSM" if h is not None else "profile prior",
                         selection="weighted office prior on actual outline"))

def compile_plan(spec):
    """Exact common shell + existing native module ABI. No shared dispatch."""
    if spec["use"]!="office":raise ValueError("office lane only")
    f=Footprint(spec["building_id"],spec["footprint"]["exterior"],spec["footprint"].get("holes",()))
    a=g.BY_ID[spec["archetype"]]
    eave,top,floors=spec["eave_m"],spec["top_m"],spec["floors"]
    roof=spec["roof"]
    party=tuple(tuple(x) for x in spec.get("party_edges",()))
    layout,front,overrides=g.plan(f,a,floors,eave,party,spec["seed"])
    if roof in {"gable","shed","mansard"}:
        shell=profile_roof(f,eave,top-eave,roof)
        actual=roof;algorithm="clipped_roof_planes"
    else:
        m=massing.build_massing(f,eave,roof,top-eave)
        if m.actual_roof!=roof:
            # Fail closed instead of silently flattening even an inferred
            # roof in the acceptance set. Record reason in exclusions.
            raise ValueError(f"roof unsupported: {m.fallback_reason}")
        shell=m.shell;actual=m.actual_roof;algorithm="analytical_massing"
    shell=triangulate_roof(shell)
    obstacles=[Polygon(x["exterior"],x.get("holes",())) for x in spec.get("obstacles",())]
    modules=g.attachments(f,layout,front,a,spec["seed"],actual,eave,spec["observed_height"],obstacles)
    modules+=g.roof_modules(f,a,spec["seed"],actual,eave,spec["observed_height"])
    shell_tris=sum(len(s.vertices)-2 for s in shell.surfaces)
    if not 0<shell_tris<=g.FAR_TARGET:
        raise ValueError("Far shell exceeds 300 triangle budget; preserve GIS and report exclusion")
    near,omitted=allocate_modules(modules,shell,g.NEAR_CAP)
    lite,lite_omitted=allocate_modules([m for m in near if not m["secondary"]],shell,g.LITE_CAP)
    lite_omitted += [m["id"] for m in near if m["secondary"]]
    facades=[dict(asdict(fc),profile=asdict(overrides[fc.id])) if fc.id in overrides else asdict(fc) for fc in layout.facades]
    counts=dict(Far=shell_tris,Near=shell_tris+sum(m["tris"] for m in near),Lite=shell_tris+sum(m["tris"] for m in lite))
    if not counts["Far"]<=counts["Lite"]<=counts["Near"]<=g.NEAR_CAP or counts["Lite"]>g.LITE_CAP:
        raise ValueError("LOD plan budget violation")
    return dict(spec,rule=a.id,variant=0,roof_requested=roof,roof_actual=actual,roof_algorithm=algorithm,
                fallback_reason=None,shell=dict(vertices=shell.vertices,
                     surfaces=[dict(id=s.id,role=s.role,verts=s.vertices) for s in shell.surfaces]),
                facades=facades,lite_facades=facades,far_facades=facades,
                profile=asdict(layout.profile),floor_levels=layout.floor_levels,modules=near,lite_modules=lite,
                omitted_near=omitted,omitted_lite=omitted+lite_omitted,
                projections=[],entries=[],roof_cores=[],balconies=[],parapet=None,
                budget=g.NEAR_CAP,lite_budget=g.LITE_CAP,planned_triangles=counts,
                office_appearance_intent=g.appearance_intent(f,a,spec["seed"],spec["geo"].get("construction_year")),
                office_night_intent=g.night_intent(f,layout,spec["seed"]),
                highest_inferred_detail_z=max([top,*[m["Z"] for m in near]]))

def write_json(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False,indent=1),encoding="utf-8")

def run(extract,out,seed,limit,expected_sha):
    if not 1<=limit<=40:raise ValueError("limit must be 1..40")
    if out.exists():raise ValueError("output must be a new directory")
    raw=extract.read_bytes()
    sha=hashlib.sha256(raw).hexdigest()
    if sha!=expected_sha:raise ValueError("GIS input SHA mismatch; no substitution")
    data=json.loads(raw)
    if data.get("type")!="FeatureCollection":raise ValueError("expected FeatureCollection")
    geoms=[];entries=[];exclusions=[];seen=set()
    for feature in data["features"]:
        tags=feature.get("properties") or {}
        bid=feature.get("id")
        office=g.classify(tags)=="office"
        try:
            poly=adler_cases.metric_shape(feature)
            if poly.geom_type!="Polygon" or not poly.is_valid or poly.area<=0:
                raise ValueError("invalid or unsupported polygon")
        except (ValueError,TypeError,KeyError,AttributeError,GEOSException) as exc:
            if office:exclusions.append(dict(id=bid,reason=str(exc)))
            continue
        geoms.append(poly)
        if office:
            if not isinstance(bid,str) or not bid or bid in seen:
                exclusions.append(dict(id=bid,reason="missing/duplicate source id"));continue
            seen.add(bid);entries.append((poly,tags,bid))
    index=STRtree(geoms)
    groups=defaultdict(list)
    for poly,tags,bid in entries:
        try:
            spec=resolve(poly,tags,bid,geoms,index,seed)
        except (ValueError,TypeError,GEOSException) as exc:
            exclusions.append(dict(id=bid,reason=str(exc)));continue
        groups[spec["archetype"]].append(spec)
    # Favor varied footprints and observed tags without forcing archetypes.
    for key,rows in groups.items():
        rows.sort(key=lambda s:(not s["observed_height"],s["geo"]["floor_source"]!="OSM",
                                stable(s["building_id"],seed,"office-fixture")))
    out.mkdir(parents=True)
    accepted=[];attempted=Counter()
    while len(accepted)<limit and any(groups.values()):
        for subtype in sorted(groups):
            if len(accepted)>=limit:break
            while groups[subtype]:
                spec=groups[subtype].pop(0);attempted[subtype]+=1
                try:plan=compile_plan(spec)
                except (ValueError,TypeError,GEOSException) as exc:
                    exclusions.append(dict(id=spec["building_id"],reason=str(exc)));continue
                name=f"{subtype}-{len(accepted)+1:03d}"
                folder=out/name;folder.mkdir()
                write_json(folder/"plan.json",plan);write_json(folder/"case.json",spec)
                accepted.append(dict(case=name,id=spec["building_id"],subtype=subtype,
                                     floors=spec["floors"],area_m2=spec["area_m2"],
                                     planned_triangles=plan["planned_triangles"],
                                     height_source=spec["geo"]["height_source"],floor_source=spec["geo"]["floor_source"]))
                break
    write_json(out/"manifest.json",dict(input_sha256=sha,source_crs="EPSG:4326",projected_crs="EPSG:32637",
        attribution="© OpenStreetMap contributors",seed=seed,total_features=len(data["features"]),
        candidate_ids=len(entries),attempted=dict(attempted),accepted=accepted,exclusions=exclusions,
        remaining_unselected=sum(map(len,groups.values())),requested=limit,
        note="Accepted for plan generation only; no native visual or actual mesh acceptance."))
    if not accepted:raise ValueError("no eligible office cases; inventory manifest retained")
    return accepted

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("extract",type=Path);p.add_argument("out",type=Path)
    p.add_argument("--limit",type=int,default=12);p.add_argument("--seed",type=int,default=3701)
    p.add_argument("--expected-sha",default="106ef6741a40d2831feabf63625b90c65185eb01ca6adf8818dbcfe62648e9db")
    args=p.parse_args()
    print("A04_PLAN_COUNT",len(run(args.extract,args.out,args.seed,args.limit,args.expected_sha)))
