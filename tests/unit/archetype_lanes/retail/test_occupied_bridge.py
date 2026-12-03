"""Private A03 two-case shell/PCG2 test; PCS1 shared compiler tested in native preflight."""
import copy
import json
from pathlib import Path
import struct
import pytest
from pcg.archetype_lanes.retail.occupied_bridge import (
    APPROVED,TIERS,make_recipe,encode,readback,cook,require_case)

ROWS=json.loads(Path(__file__).with_name("adler-retail-osm.json").read_text(encoding="utf-8"))

@pytest.mark.parametrize("bid",APPROVED)
def test_shell_only_ab_actual_serialized(bid,tmp_path):
    case=next(r for r in ROWS if r["building_id"]==bid)
    old=copy.deepcopy(case)
    results=[]
    for occupied in (False,True):
        recipe,expected,n=make_recipe(case,old,occupied)
        blob=encode(recipe)
        report=readback(blob,recipe,expected,n)
        assert report["manifold"] and n<=300
        assert recipe["plan"]["architecture"]["floor_levels"][-1]==case["top_m"]
        assert len(recipe["plan"]["architecture"]["floor_levels"])==case["floors"]+1
        assert all(p["role"] in ("base","wall","roof") for p in recipe["plan"]["parts"])
        assert encode(make_recipe(case,old,occupied)[0])==blob
        out=tmp_path/str(occupied)
        assert cook(case,old,out,occupied)==report
        assert all((out/(t+".pcgm")).read_bytes()==blob for t in TIERS)
        assert sum(o["role"]=="door" for f in recipe["plan"]["architecture"]["facades"] for o in f["openings"])==1
        with pytest.raises((ValueError,struct.error)):
            readback(blob[:-4],recipe,expected,n)
        results.append(report)
    assert case==old and results[1]["expected_volume_m3"]<results[0]["expected_volume_m3"]
    assert results[1]["triangles"]=={"osm:way:53276192":28,"osm:way:98468697":140}[bid]

@pytest.mark.parametrize("field,value",[("building_id","osm:way:123"),("floors",1),("top_m",4.5),
    ("party_edges",[[0,0]]),("roof","hip"),("observed_height",True)])
def test_wrong_frozen_input_rejected(field,value):
    row=next(r for r in ROWS if r["building_id"]==APPROVED[0])
    with pytest.raises(ValueError):
        require_case(dict(row,**{field:value}),row)

def test_shifted_footprint_rejected():
    row=next(r for r in ROWS if r["building_id"]==APPROVED[0])
    changed=copy.deepcopy(row)
    changed["footprint"]["exterior"][0][0]+=.01
    with pytest.raises(ValueError,match="footprint"):
        require_case(changed,row)
