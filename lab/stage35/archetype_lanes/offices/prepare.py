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
from pcg.archetype_lanes.offices.opaque_intent import build_intent
from pcg.material_grammar import digest as material_digest
from stage35 import adler_cases
from stage35.adler_plan import export_adler
from stage35.plan_export import skeleton_roof_shell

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
    return dict(building_id=bid,seed=seed,archetype=a.id,use="office",archetype_lane="offices",footprint=outline,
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
    """Use actual common Adapter V1 path, not a second geometry compiler."""
    if spec["use"]!="office":raise ValueError("office lane only")
    spec=dict(spec,archetype_lane="offices")
    plan=export_adler(spec,skeleton_roof_shell)
    if plan["roof_actual"]!=spec["roof"]:
        raise ValueError("unsupported roof, no fallback accepted in pilot")
    shell_tris=sum(len(s["verts"])-2 for s in plan["shell"]["surfaces"])
    counts=dict(Far=shell_tris,Near=shell_tris+sum(m["tris"] for m in plan["modules"]),
                Lite=shell_tris+sum(m["tris"] for m in plan["lite_modules"]))
    if not 0<counts["Far"]<=min(g.FAR_TARGET,counts["Lite"]) or not counts["Lite"]<=min(g.LITE_CAP,counts["Near"]) or counts["Near"]>g.NEAR_CAP:
        raise ValueError("LOD plan budget violation")
    if spec["observed_height"] and any(m["Z"]>spec["top_m"]+1e-6 for m in plan["modules"]):
        raise ValueError("module exceeds observed top")
    f=Footprint(spec["building_id"],spec["footprint"]["exterior"],spec["footprint"].get("holes",()))
    a=g.BY_ID[spec["archetype"]]
    # Appearance metadata remains an offline research sidecar, not native ABI.
    # The archived GIS JSON represents edge pairs as lists. Match the
    # canonical exporter normalization before the grammar builds a set.
    party=tuple(tuple(edge) for edge in spec.get("party_edges",()))
    layout,_,_=g.plan(f,a,spec["floors"],spec["eave_m"],party,spec["seed"])
    opaque=build_intent(spec,layout)
    plan.update(office_opaque_material_intent=opaque,office_opaque_material_digest=material_digest(opaque),planned_triangles=counts,
                office_appearance_intent=g.appearance_intent(f,a,spec["seed"],spec["geo"].get("construction_year")),
                office_night_intent=g.night_intent(f,layout,spec["seed"]),
                highest_inferred_detail_z=max([spec["top_m"],*[m["Z"] for m in plan["modules"]]]))
    return plan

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
    # Retain ALL resolved real GIS cases for independent occupied-shell CPU audit.
    audit_specs=sorted((s for rows in groups.values() for s in rows),key=lambda s:s["building_id"])
    # Favor varied footprints and observed tags without forcing archetypes.
    for key,rows in groups.items():
        rows.sort(key=lambda s:(not s["observed_height"],s["geo"]["floor_source"]!="OSM",
                                stable(s["building_id"],seed,"office-fixture")))
    out.mkdir(parents=True)
    write_json(out/"all-resolved-cases.json",audit_specs)
    accepted=[];cases=[];attempted=Counter()
    while len(accepted)<limit and any(groups.values()):
        for subtype in sorted(groups):
            if len(accepted)>=limit:break
            while groups[subtype]:
                spec=groups[subtype].pop(0);attempted[subtype]+=1
                try:
                    plan=compile_plan(spec)
                    control=compile_plan(dict(spec,office_control=True))
                    if control["shell"]!=plan["shell"]:raise ValueError("A/B shell differs")
                except (ValueError,TypeError,GEOSException) as exc:
                    exclusions.append(dict(id=spec["building_id"],reason=str(exc)));continue
                name=f"{subtype}-{len(accepted)+1:03d}"
                folder=out/name;folder.mkdir()
                write_json(folder/"plan.json",plan);write_json(folder/"case.json",spec)
                cases.append(spec)
                accepted.append(dict(case=name,id=spec["building_id"],subtype=subtype,
                                     floors=spec["floors"],area_m2=spec["area_m2"],
                                     planned_triangles=plan["planned_triangles"],
                                     height_source=spec["geo"]["height_source"],floor_source=spec["geo"]["floor_source"]))
                break
    write_json(out/"cases.json",cases)
    write_json(out/"control-cases.json",[dict(s,office_control=True) for s in cases])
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
