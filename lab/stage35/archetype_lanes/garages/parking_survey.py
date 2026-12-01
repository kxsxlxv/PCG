"""A05 read-only survey of the frozen Stage37 source, separate parking shell research.

No parking=multi-storey tag is treated as proof of open construction. Test both
explicit design scenarios on eligible real outlines. No shared adapter activation.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from shapely.geometry import LineString
from shapely.strtree import STRtree
from pcg.footprint import Footprint
from pcg.archetype_lanes.garages.parking import structure, mesh, entry_bay, containment_audit
from pcg.archetype_lanes.garages.parking_far import open_far
from stage35.adler_cases import metric_shape, rings, int_tag, metres

SOURCE_SHA="106ef6741a40d2831feabf63625b90c65185eb01ca6adf8818dbcfe62648e9db"

def audit(path):
    if not path.is_file():
        return dict(status="BLOCKED_SOURCE_MISSING",source=str(path),native_supported=False)
    raw=path.read_bytes()
    digest=hashlib.sha256(raw).hexdigest()
    if digest!=SOURCE_SHA:
        return dict(status="BLOCKED_SOURCE_HASH",actual=digest,expected=SOURCE_SHA,native_supported=False)
    features=json.loads(raw)["features"]
    candidates=[f for f in features if f["properties"].get("building") in {"parking","parking_garage"}
                or f["properties"].get("parking")=="multi-storey"]
    result=dict(status="SURVEY_COMPLETE",sha256=digest,feature_count=len(features),
                parking_tag_count=len(candidates),records=[],skipped=[],native_supported=False,
                attribution="© OpenStreetMap contributors",
                limitations="OSM use tags do not establish open/closed or access. Explicit research scenarios only; no ramp/traffic proof or native compiler activation.")
    if not candidates:return result
    geoms=[metric_shape(f) for f in features]
    index=STRtree(geoms)
    byid={f["id"]:g for f,g in zip(features,geoms,strict=True)}
    for f in sorted(candidates,key=lambda x:x["id"]):
        bid=f["id"];tags=f["properties"];poly=byid[bid]
        row=dict(id=bid,tags=tags,open_status="unverified")
        try:
            if tags.get("building:part") or tags.get("parking") in {"surface","underground","street_side","lane"}:
                raise ValueError("not standalone aboveground parking")
            if poly.geom_type!="Polygon" or not poly.is_valid or poly.area<50:
                raise ValueError("invalid or very small outline")
            floors=int_tag(tags,"building:levels")
            if floors is None or not 2<=floors<=12:
                raise ValueError("observed 2–12 levels required")
            if tags.get("roof:shape") not in (None,"flat") or tags.get("roof:levels") not in (None,"0"):
                raise ValueError("unsupported observed roof")
            height=metres(tags,"height")
            if tags.get("height") and height is None:raise ValueError("unsupported observed height")
            top=height or floors*3.2
            if top/floors<2.65:raise ValueError("insufficient clear ground access height")
            c=poly.centroid;xy=rings(poly,c.x,c.y)
            fp=Footprint(bid,xy["exterior"],xy["holes"])
            obstacles=[geoms[i] for i in index.query(poly.buffer(.15),predicate="intersects")
                       if not geoms[i].equals(poly) and geoms[i].intersection(poly).area<.35*poly.area]
            party=[]
            for ri,ring in enumerate((fp.exterior,*fp.holes)):
                for ei,(a,b) in enumerate(zip(ring,ring[1:]+ring[:1])):
                    line=LineString([(a[0]+c.x,a[1]+c.y),(b[0]+c.x,b[1]+c.y)])
                    if any(line.intersection(g.buffer(.10)).length>.45*line.length for g in obstacles):
                        party.append((ri,ei))
            levels=tuple(top*i/floors for i in range(floors+1))
            complex_shape=bool(fp.holes) or len(fp.exterior)>8 or poly.area<.90*poly.convex_hull.area
            caps=dict(zip(("Near","Lite","Far"),(6000,3600,300) if complex_shape else (3000,1800,300)))
            row.update(footprint=xy,footprint_digest=fp.digest(),area_m2=poly.area,crs="EPSG:32637",
                       anchor=[c.x,c.y],party_edges=party,floors=floors,top_m=top,
                       height_source="OSM" if height else "inferred 3.2m pitch",caps=caps,scenarios={})
            if len(result["records"])>=6:
                row["status"]="not sampled: bounded six-case research"
                result["skipped"].append(row);continue
            for envelope in ("open","closed"):
                scenario=dict(status="CPU_GEOMETRY",counts={},containment={},access=None)
                try:
                    if envelope=="open":scenario["access"]=entry_bay(fp,party)
                    for tier in caps:
                        if envelope=="open" and tier=="Far":
                            solids,scenario["far_geometry"]=open_far(fp,levels,party,cap=caps[tier],access=True)
                        else:
                            solids=structure(fp,levels,party,envelope=envelope,tier=tier,access=envelope=="open")
                        triangles=mesh(solids)
                        scenario["containment"][tier]=containment_audit(fp.polygon(),solids)
                        if abs(max(s.high for s in solids)-top)>1e-8:raise ValueError("height mismatch")
                        scenario["counts"][tier]=len(triangles)
                    scenario["within_budget"]=all(scenario["counts"][t]<=caps[t] for t in caps)
                except ValueError as exc:
                    scenario["status"]="EXCLUDED";scenario["reason"]=str(exc)
                row["scenarios"][envelope]=scenario
            result["records"].append(row)
        except ValueError as exc:
            row["reason"]=str(exc);result["skipped"].append(row)
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path);p.add_argument("report",type=Path)
    a=p.parse_args()
    result=audit(a.source)
    a.report.write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2),encoding="utf-8")
    print("A05_PARKING_SURVEY",result["status"],result.get("parking_tag_count",0),len(result.get("records",[])),flush=True)
