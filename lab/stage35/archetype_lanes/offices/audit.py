"""Read-only inventory of office candidates in a local GeoJSON extract.
Usage: PYTHONPATH=src python lab/stage35/archetype_lanes/offices/audit.py INPUT.geojson
No invented OSM IDs, no modification of the source.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from shapely.geometry import shape
from pcg.archetype_lanes.offices.grammar import classify

def inventory(path):
    raw=Path(path).read_bytes()
    data=json.loads(raw)
    if data.get("type")!="FeatureCollection":raise ValueError("expected FeatureCollection")
    seen=set()
    counts=Counter()
    exclusions=Counter()
    roofs=Counter()
    for f in data["features"]:
        props=f.get("properties") or {}
        tags=props.get("tags",props)
        if classify(tags)!="office":continue
        counts["office_candidate"]+=1
        bid=f.get("id") or props.get("@id") or props.get("id")
        if bid is None:
            exclusions["missing_source_id"]+=1;continue
        bid=str(bid)
        if bid in seen:
            exclusions["duplicate_source_id"]+=1;continue
        seen.add(bid)
        try:
            geom=shape(f["geometry"])
            if geom.geom_type=="MultiPolygon" and len(geom.geoms)==1:geom=geom.geoms[0]
            if geom.geom_type!="Polygon" or not geom.is_valid or geom.area<=0:
                exclusions["unsupported_or_invalid_geometry"]+=1;continue
        except (ValueError,TypeError,KeyError,AttributeError):
            exclusions["invalid_geometry"]+=1;continue
        counts["valid_unique_office"]+=1
        counts["with_height_tag"]+=bool(tags.get("height"))
        counts["with_levels_tag"]+=bool(tags.get("building:levels"))
        counts["with_holes"]+=bool(geom.interiors)
        roofs[tags.get("roof:shape") or "unobserved"]+=1
    return dict(sha256=hashlib.sha256(raw).hexdigest(),feature_count=len(data["features"]),
                counts=dict(counts),exclusions=dict(exclusions),roof_tags=dict(roofs),
                attribution="© OpenStreetMap contributors",note="Tag presence is not validated height/level observation; inventory only.")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("input")
    print(json.dumps(inventory(p.parse_args().input),ensure_ascii=False,indent=2,sort_keys=True))
