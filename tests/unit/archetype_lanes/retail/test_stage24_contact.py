"""Read-only contact audit must not turn a geometry interval into permission."""
from copy import deepcopy
from pathlib import Path
import json
import pytest
from pcg.archetype_lanes.retail.stage24_contact import assess
from pcg.archetype_lanes.retail.release import generate

ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text(encoding="utf-8"))

def test_partial_and_courtyard_contacts():
    source=dict(building_id="test:retail",obstacles=[dict(exterior=[[0,-2],[6,-2],[6,0],[0,0]],holes=[])])
    f=dict(id="test:facade:0:0",start=[0,0],end=[10,0],party=True,courtyard=False)
    court=dict(id="test:facade:1:0",start=[0,10],end=[10,10],party=True,courtyard=True)
    recipe=dict(plan=dict(id="test:retail",architecture=dict(floor_levels=[0,4],facades=[f,court])))
    old=deepcopy(recipe)
    rows=assess(source,recipe)["facades"]
    assert rows[0]["contact_length_m"]==pytest.approx(6.10)
    assert rows[0]["max_guarded_clear_m"]==pytest.approx(3.35)
    assert rows[0]["review"]=="partial_contact_or_legacy_party_flag_review"
    assert rows[1]["contact_length_m"]==0 and rows[1]["courtyard"]
    assert all(not x["opening_permission"] for x in rows) and recipe==old

@pytest.mark.parametrize("bid",["osm:way:53276192","osm:way:98468697"])
def test_real_occupied_contacts(bid):
    source=next(r for r in ROWS if r["building_id"]==bid)
    v,reason=generate(source,source,finish_refinement=True);assert reason is None
    recipe=v["Near"]["recipe"];old=deepcopy(recipe)
    a=assess(source,recipe)
    assert a==assess(source,recipe) and recipe==old
    assert len(a["facades"])==len(recipe["plan"]["architecture"]["facades"])
    for f in a["facades"]:
        assert 0<=f["contact_length_m"]<=f["length_m"]+1e-7
        assert not f["opening_permission"]
