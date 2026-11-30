"""Research-only actual OSM massing contracts; not native acceptance."""
from copy import deepcopy
import json
from pathlib import Path
import pytest
from pcg.archetype_lanes.retail.occupied_podium import prototype

ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text(encoding="utf-8"))

@pytest.mark.parametrize("bid",["osm:way:53276192","osm:way:98468697"])
def test_real_occupied_podium(bid):
    row=next(r for r in ROWS if r["building_id"]==bid)
    old=deepcopy(row)
    result=prototype(row)
    assert result is not None
    assert row==old and result==prototype(row)
    assert result["lower_floors"]+result["upper_floors"]==row["floors"]
    assert result["top_m"]==row["top_m"]
    assert result["upper_area_m2"]<result["base_area_m2"]*.83
    assert result["terrace_area_m2"]>100.
    assert result["audit"]["manifold"]
    assert 0<result["audit"]["triangles"]<=300
    assert max(result["audit"]["coverage_error_m2"].values())<1e-5
    print(json.dumps({k:v for k,v in result.items() if k not in ("parts","base_rings","upper_rings")},sort_keys=True))

def test_refuse_party_or_observed_pitched_or_parts():
    row=next(r for r in ROWS if r["building_id"]=="osm:way:53276192")
    for patch in ({"party_edges":[[0,0]]},{"roof":"hip"},{"floors":1},
                  {"geo":{"observations_osm":{"building:part":"yes"}}}):
        assert prototype(dict(row,**patch)) is None
