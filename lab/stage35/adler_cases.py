"""Choose regional priors and a labelled validation set from the local OSM extract."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys

from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform
from shapely.strtree import STRtree
from shapely.geometry import LineString

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from pcg import adler
from pcg.archetypes import stable
from pcg.footprint import Footprint


ROOF = {"flat":"flat", "gabled":"gable", "hipped":"hip", "skillion":"shed", "mansard":"mansard"}
PROJECTION = Transformer.from_crs(4326, 32637, always_xy=True)


def classify(tags):
    building = tags.get("building")
    if tags.get("building:part") or building in {"construction","roof","garbage_shed"}:
        return None
    if building in {"hotel","guest_house","motel"} or tags.get("tourism") in {"hotel","guest_house","motel","hostel"}:
        return "hotel"
    if building in {"garage","garages","parking"} or tags.get("parking") == "multi-storey":
        return "garage"
    if building in {"retail","supermarket","mall"} or tags.get("shop") in {"mall","department_store","supermarket"}:
        return "retail"
    if building in {"apartments","dormitory"}:
        return "apartments"
    if building in {"house","detached","semidetached_house","terrace"}:
        return "house"
    if building == "residential":
        return "house" if int_tag(tags,"building:levels") in (1,2,3) else None
    return None


def metres(tags,key):
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:m)?\s*", tags.get(key,""))
    return float(match[1]) if match and float(match[1])>0 else None


def int_tag(tags,key):
    value = tags.get(key,"")
    return int(value) if value.isascii() and value.isdecimal() and 0<int(value)<=200 else None


def metric_shape(feature):
    geom = shape(feature["geometry"])
    if geom.geom_type == "MultiPolygon" and len(geom.geoms)==1:
        geom = geom.geoms[0]
    return transform(PROJECTION.transform, geom)


def rings(poly, x, y):
    def local(ring):
        return [(a-x,b-y) for a,b in list(ring.coords)[:-1]]
    return {"exterior":local(poly.exterior),"holes":[local(r) for r in poly.interiors]}


def dimensions(poly):
    corners = list(poly.minimum_rotated_rectangle.exterior.coords)[:4]
    return sorted(math.dist(a,b) for a,b in zip(corners,corners[1:]+corners[:1]))[::2]


def construction_year(tags,supplemental):
    value=tags.get("start_date","")[:4]
    if value.isascii() and value.isdecimal() and 1000<=int(value)<=2026:
        return int(value),"OSM"
    year=supplemental.get("year") if supplemental else None
    return year,"HOITH" if year else None


def case(entry, archetype, geometries, index, seed, forced, supplemental=None):
    poly,tags,bid = entry
    anchor = poly.centroid
    x,y = anchor.x,anchor.y
    outline = rings(poly,x,y)
    canonical = Footprint(bid,outline["exterior"],outline["holes"])
    observed_roof = tags.get("roof:shape")
    if observed_roof and observed_roof not in ROOF:
        raise ValueError(f"Unsupported observed roof: {observed_roof}")
    roof = ROOF.get(observed_roof,archetype.roof)
    osm_floors = int_tag(tags,"building:levels")
    floors = osm_floors or (supplemental.get("floors") if supplemental else None)
    if tags.get("building:levels") and osm_floors is None:
        raise ValueError("Unsupported observed building:levels")
    if floors and not archetype.levels[0]<=floors<=archetype.levels[1]:
        raise ValueError("Archetype incompatible with observed level count")
    if floors is None:
        default = {"house":2,"apartments":9,"hotel":4,"garage":1,"retail":2}[archetype.use]
        floors = min(max(default,archetype.levels[0]),archetype.levels[1])
    assumed_rise = min(4.2,max(.55,dimensions(poly)[0]*(.32 if archetype.id=="mansard_cottage" else .24)))
    roof_height = metres(tags,"roof:height")
    roof_levels = int_tag(tags,"roof:levels")
    height = metres(tags,"height")
    if tags.get("height") and height is None:
        raise ValueError("Unsupported observed height")
    if roof == "flat":
        if roof_height or roof_levels:
            raise ValueError("Conflicting observed flat roof and positive roof height/levels")
        rise = 0.
    else:
        rise = roof_height or (roof_levels*2.25 if roof_levels else assumed_rise)
        if height and roof_height is None:
            rise = min(rise, max(.1,height-floors*2.2))
    pitch = {"house":2.85,"apartments":3.0,"hotel":3.1,"garage":2.7,"retail":4.5}[archetype.use]
    eave = height-rise if height else pitch*floors
    if eave/floors < 1.8:
        raise ValueError("Incompatible observed height and levels")
    obstacles = [g for i in index.query(poly.buffer(3.0),predicate="intersects")
                 if (g:=geometries[i]).geom_type=="Polygon" and not g.equals(poly)
                 and g.intersection(poly).area<poly.area*.35]
    party = []
    for ri,ring in enumerate((canonical.exterior,*canonical.holes)):
        for ei,(a,b) in enumerate(zip(ring,ring[1:]+ring[:1])):
            line = LineString([(a[0]+x,a[1]+y),(b[0]+x,b[1]+y)])
            if any(line.intersection(other.buffer(.10)).length>.45*line.length for other in obstacles):
                party.append((ri,ei))
    year,year_source=construction_year(tags,supplemental)
    return {
        "building_id":bid, "seed":seed, "archetype":archetype.id, "use":archetype.use,
        "footprint":outline, "area_m2":poly.area, "floors":floors, "eave_m":eave,
        "top_m":height if height else eave+rise, "roof":roof, "observed_roof":bool(observed_roof),
        "observed_height":height is not None, "party_edges":party,
        "obstacles":[rings(g,x,y) for g in obstacles],
        "geo":{"horizontal_crs":"EPSG:32637","anchor_easting":x,"anchor_northing":y,
               "vertical_datum":None,"test_ground_m":0.,"observations_osm":tags,
               "observations_hoith":supplemental,"construction_year":year,"year_source":year_source,
               "floor_source":"OSM" if osm_floors else "HOITH" if supplemental and supplemental.get("floors") else "profile prior",
               "roof_source":"OSM" if observed_roof else "profile prior",
               "height_source":"OSM" if height else "profile prior",
               "selection":"controlled archetype on actual outline" if forced else "weighted prior"},
    }


def evidence_score(entry, archetype, wanted=None, supplemental=None):
    poly,tags,bid = entry
    floors = int_tag(tags,"building:levels")
    tagged = tags.get("roof:shape")
    year,_=construction_year(tags,supplemental)
    if not adler.compatible_year(archetype,year):
        return None
    if floors and not archetype.levels[0] <= floors <= archetype.levels[1]:
        return None
    if tagged and (tagged not in ROOF or ROOF[tagged] != archetype.roof):
        return None
    short,long = dimensions(poly)
    if short < 2.2 or (archetype.use == "house" and not 26 <= poly.area <= 420):
        return None
    ratio = poly.area / poly.convex_hull.area
    if wanted == "courtyard" and not poly.interiors:
        return None
    if wanted == "concave" and ratio > .90:
        return None
    if wanted == "narrow" and long/short < 3.0:
        return None
    if wanted is None and archetype.id == "courtyard_house" and ratio > .94 and not poly.interiors:
        return None
    if archetype.id in {"garage_row","garage_overbuild"} and long < 12 and wanted != "single":
        return None
    if archetype.id in {"mall_service_box","glass_shopping_centre"} and poly.area < (810 if archetype.id=="mall_service_box" else 450):
        return None
    if archetype.id in {"terrace_house","cantilever_villa"} and (poly.area<75 or long<9):
        return None
    if archetype.id in {"sectional_entrances","resort_room_wing"} and long < 32:
        return None
    if wanted == "single" and long > 8:
        return None
    level_mid = sum(archetype.levels)/2
    score = (floors is not None, year is not None if archetype.use=="apartments" else False,
             bool(tagged), -(abs(floors-level_mid) if floors else 0),
             bool(tags.get("height")), ratio if wanted is None else 0., stable(bid,archetype.id))
    return score


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extract",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--seed",default=3701,type=int)
    parser.add_argument("--age-matches",type=Path)
    parser.add_argument("--natural",type=int,default=0,help="Additional cases selected without forcing an archetype")
    args = parser.parse_args()
    supplemental = json.loads(args.age_matches.read_text(encoding="utf-8")) if args.age_matches else {}
    data = json.loads(args.extract.read_text(encoding="utf-8"))["features"]
    geometries = [metric_shape(feature) for feature in data]
    index = STRtree(geometries)
    groups = {}
    for feature,geometry in zip(data,geometries,strict=True):
        if geometry.geom_type != "Polygon" or not geometry.is_valid:
            continue
        tags=feature["properties"]
        use = classify(tags)
        if use:
            groups.setdefault(use,[]).append((geometry,tags,feature["id"]))
    used = set()
    rows = []
    skips = Counter()

    def add(archetype, wanted=None):
        candidates=[]
        for item in groups[archetype.use]:
            if item[2] in used:
                continue
            score = evidence_score(item,archetype,wanted,supplemental.get(item[2]))
            if score is not None:
                candidates.append((score,item))
        for _,item in sorted(candidates,key=lambda row:row[0],reverse=True):
            try:
                row = case(item,archetype,geometries,index,args.seed,True,supplemental.get(item[2]))
            except ValueError as exc:
                skips[str(exc)] += 1
                continue
            rows.append(row)
            used.add(item[2])
            return
        print("NO_ELIGIBLE",archetype.id,wanted)

    for archetype in adler.ARCHETYPES:
        add(archetype)
    for name,wanted in (("plastered_hip","concave"),("gable_cottage","concave"),
                        ("perimeter_urban","courtyard"),("industrial_grid","concave"),
                        ("sanatorium_gallery","concave"),("urban_boutique_hotel","narrow"),
                        ("garage_row","narrow"),("garage_row","single"),
                        ("mall_service_box","concave"),("covered_shopping_gallery","narrow")):
        add(adler.BY_ID[name],wanted)
    if args.natural:
        for use,items in groups.items():
            added=0
            for poly,tags,bid in sorted(items,key=lambda item:stable(item[2],args.seed,"automatic")):
                if bid in used:
                    continue
                age=supplemental.get(bid)
                floors=int_tag(tags,"building:levels") or (age.get("floors") if age else None)
                if floors is None:
                    floors={"house":2,"apartments":9,"hotel":4,"garage":1,"retail":2}[use]
                archetype=adler.select(use,bid,args.seed,floors,ROOF.get(tags.get("roof:shape")),
                                       concave=poly.area<.94*poly.convex_hull.area,courtyard=bool(poly.interiors),
                                       year=construction_year(tags,age)[0])
                if archetype is None:
                    continue
                try:
                    rows.append(case((poly,tags,bid),archetype,geometries,index,args.seed,False,age))
                except ValueError as exc:
                    skips[str(exc)]+=1
                    continue
                used.add(bid)
                added+=1
                if added>=args.natural:
                    break
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(rows,ensure_ascii=False,indent=1),encoding="utf-8")
    print(f"{len(rows)} examples", {use:len(items) for use,items in groups.items()}, dict(skips))


if __name__ == "__main__":
    main()
