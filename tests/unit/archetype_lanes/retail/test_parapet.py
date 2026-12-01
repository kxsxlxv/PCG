"""Post-V2 actual image defect: continuous parapet corners."""
import json
from pathlib import Path
import pytest
from shapely.geometry import Polygon
from shapely.ops import unary_union
from pcg.footprint import Footprint
from pcg.archetype_lanes.retail.design import parapet_sections

ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text(encoding="utf-8"))

@pytest.mark.parametrize("row",ROWS,ids=[r["building_id"] for r in ROWS])
def test_mitered_real_roof_edge(row):
    fp=Footprint(row["building_id"],**row["footprint"])
    party=tuple(map(tuple,row["party_edges"]))
    strips=parapet_sections(fp,party)
    assert len(strips)==len(fp.exterior)-sum(r==0 for r,e in party)
    assert strips==parapet_sections(fp,party)
    by_edge={i:q for i,q in strips}
    polys=[Polygon(q) for _,q in strips]
    assert all(fp.polygon().covers(q) for q in polys)
    assert abs(sum(q.area for q in polys)-unary_union(polys).area)<1e-6
    for i,q in strips:
        assert (0,i) not in party
        nxt=(i+1)%len(fp.exterior)
        if nxt in by_edge:
            assert q[1]==by_edge[nxt][0] and q[2]==by_edge[nxt][3]
