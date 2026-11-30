"""Audit supplementary sources and match HOITH ages by unambiguous polygon overlap."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import sqlite3

from pyproj import Transformer
from shapely import from_wkb
from shapely.geometry import shape
from shapely.ops import transform
from shapely.strtree import STRtree

from adler_extract import BBOX


def gpkg_geometry(blob):
    if blob[:2]!=b"GP":
        raise ValueError("Invalid GeoPackage geometry header")
    envelope=(blob[3] >> 1) & 7
    return from_wkb(blob[8+(0,32,48,48,64)[envelope]:])


def hoith(path,features):
    project=Transformer.from_crs(4326,3857,always_xy=True)
    x0,y0=project.transform(*BBOX[:2])
    x1,y1=project.transform(*BBOX[2:])
    with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True) as db:
        rows=db.execute("""
            select a.fid,a.geom,a.r_year_int,a.r_floors,a.r_style,a.r_adress
            from all_cities_181123 as a join rtree_all_cities_181123_geom as r on r.id=a.fid
            where r.maxx>=? and r.minx<=? and r.maxy>=? and r.miny<=?
        """,(x0,x1,y0,y1)).fetchall()
    audit=dict(bbox_rows=len(rows),year=sum(row[2] is not None for row in rows),
               floors=sum(row[3] is not None for row in rows),style=sum(bool(row[4]) for row in rows),
               address=sum(bool(row[5]) for row in rows))
    source=[]
    for fid,blob,year,floors,style,address in rows:
        if not blob or all(value is None for value in (year,floors,style,address)):
            continue
        geom=gpkg_geometry(blob)
        if not geom.is_valid or geom.area<=0:
            continue
        year=int(year) if year and float(year).is_integer() and 1000<=year<=2026 else None
        floors=int(floors) if floors and float(floors).is_integer() and 1<=floors<=200 else None
        source.append((geom,dict(id=f"hoith:{fid}",year=year,floors=floors,style=style,address=address)))
    geometries=[row[0] for row in source]
    index=STRtree(geometries)
    matches={}
    ambiguous=0
    for feature in features:
        polygon=transform(project.transform,shape(feature["geometry"]))
        candidates=[]
        for i in index.query(polygon,predicate="intersects"):
            geom,observation=source[i]
            shared=geom.intersection(polygon).area
            score=shared/(polygon.area+geom.area-shared)
            if score>=.75:
                candidates.append((score,observation))
        candidates.sort(key=lambda row:row[0],reverse=True)
        if not candidates or candidates[0][0]<.90:
            continue
        best,attributes=candidates[0]
        if len(candidates)>1 and candidates[1][0]>best-.08:
            ambiguous+=1
            continue
        matches[feature["id"]]={**attributes,"iou":round(best,5)}
    audit.update(matches=len(matches),ambiguous=ambiguous,
                 matched_year=sum(row["year"] is not None for row in matches.values()),
                 matched_floors=sum(row["floors"] is not None for row in matches.values()),
                 matched_style=sum(bool(row["style"]) for row in matches.values()))
    return matches,audit


def gisgkh(path):
    west,south,east,north=BBOX
    counts=Counter()
    with path.open(encoding="utf-8-sig",newline="") as source:
        for row in csv.DictReader(source,delimiter=";"):
            try:
                lon,lat=float(row["longitude"]),float(row["latitude"])
            except (TypeError,ValueError):
                continue
            if not (west<=lon<=east and south<=lat<=north):
                continue
            counts["bbox_rows"]+=1
            for field in ("building_year","comissioning_year","internal_walls_type","condition",
                          "deterioration","reconstruction_year","cadastral_number","fias_id"):
                counts[field]+=bool(row[field] and row[field]!="NA")
    return dict(counts)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("osm",type=Path)
    parser.add_argument("gpkg",type=Path)
    parser.add_argument("csv",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    features=json.loads(args.osm.read_text(encoding="utf-8"))["features"]
    matches,summary=hoith(args.gpkg.resolve(),features)
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/"age-matches.json").write_text(json.dumps(matches,ensure_ascii=False),encoding="utf-8")
    audit={"HOITH":summary,"GISGKH":gisgkh(args.csv)}
    (args.out/"supplemental-audit.json").write_text(json.dumps(audit,indent=2),encoding="utf-8")
    print(json.dumps(audit))


if __name__=="__main__":
    main()
