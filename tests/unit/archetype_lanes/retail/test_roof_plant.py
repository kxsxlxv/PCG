"""Actual GIS roof plant assembly, support and LOD atomicity."""
import json
from pathlib import Path
from collections import defaultdict
import pytest
from shapely.geometry import Polygon
from pcg import adler
from pcg.footprint import Footprint
from pcg.archetype_lanes.retail import design
ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text())

@pytest.mark.parametrize("row",ROWS,ids=[r["building_id"] for r in ROWS])
def test_roof_plant(row):
    fp=Footprint(row["building_id"],**row["footprint"])
    a=adler.BY_ID[row["archetype"]]
    p,front,_=design.plan(fp,a,row["floors"],row["eave_m"],tuple(map(tuple,row["party_edges"])),row["seed"])
    mods=design.attachments(fp,p,front,a,row["seed"],row["roof"],row["eave_m"],row["observed_height"])
    groups=defaultdict(list)
    for m in mods:
        if ":roof-plant:" in m.get("assembly","") or ":roof-skylight:" in m.get("assembly",""):
            groups[m["assembly"]].append(m)
    if row["observed_height"]:assert not groups
    else:
        assert groups
        for group in groups.values():
            group.sort(key=lambda m:m["z"])
            assert len(group) in (2,3) and len({m["secondary"] for m in group})==1
            assert group[0]["z"]<row["eave_m"]<group[0]["Z"]
            assert all(fp.polygon().buffer(-.35).covers(Polygon(m["corners"])) for m in group)
            for low,high in zip(group,group[1:]):
                assert abs(low["Z"]-high["z"])<1e-8
                a,b=Polygon(low["corners"]),Polygon(high["corners"])
                assert a.intersection(b).area==pytest.approx(min(a.area,b.area))
