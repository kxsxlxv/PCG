"""Extract observed Adler building outlines and tags from a local Geofabrik PBF."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

import osmium
from shapely import from_wkb
from shapely.geometry import box, mapping


# Adler, Sirius, and nearby Sochi neighborhoods. Lon/lat, WGS84.
BBOX = (39.865, 43.378, 40.032, 43.48)
OBSERVATIONS = ("building", "building:part", "building:use", "building:levels",
                "height", "min_height", "building:min_level", "roof:shape",
                "roof:height", "roof:levels", "start_date", "building:material",
                "roof:material", "tourism", "shop", "amenity", "parking")


class Buildings(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.factory = osmium.geom.WKBFactory()
        self.bounds = box(*BBOX)
        self.features = []
        self.rejected = Counter()

    def area(self, area):
        tags = dict(area.tags)
        if not (tags.get("building") not in (None, "no") or tags.get("building:part")):
            return
        # Avoid GEOS and serialization for distant areas.
        rings = list(area.outer_rings())
        for ring in rings:
            coordinates = [(node.lon, node.lat) for node in ring if node.location.valid()]
            if not coordinates:
                continue
            x, y = zip(*coordinates)
            west, south, east, north = BBOX
            if min(x) <= east and max(x) >= west and min(y) <= north and max(y) >= south:
                break
        else:
            return
        bid = f"osm:{'way' if area.from_way() else 'relation'}:{area.orig_id()}"
        try:
            geometry = from_wkb(bytes.fromhex(self.factory.create_multipolygon(area)))
        except (RuntimeError, ValueError):
            self.rejected["unreadable_geometry"] += 1
            return
        if self.bounds.covers(geometry.representative_point()):
            if not geometry.is_valid:
                self.rejected["invalid_geometry"] += 1
                return
            self.features.append({"type": "Feature", "id": bid, "properties": tags,
                                  "geometry": mapping(geometry)})


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("pbf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    handler = Buildings()
    handler.apply_file(str(args.pbf), locations=True, idx="flex_mem")
    features = sorted(handler.features, key=lambda feature: feature["id"])
    counts = {key: dict(Counter(f["properties"][key] for f in features
                               if key in f["properties"])) for key in OBSERVATIONS}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"type": "FeatureCollection", "features": features},
                                      ensure_ascii=False), encoding="utf-8")
    audit = {"source": args.pbf.name, "bbox_wgs84": BBOX, "features": len(features),
             "rejected": handler.rejected, "tag_values": counts}
    args.output.with_suffix(".audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    print(f"Extracted {len(features)} outlines to {args.output}")


if __name__ == "__main__":
    main()
