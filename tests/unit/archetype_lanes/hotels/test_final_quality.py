"""Actual FINAL-1 defect follow-up: protected dominant wing and deeper relief."""
import json
from pathlib import Path
import sys
import pytest
from pcg.archetype_lanes.hotels import gallery_export as e,corner_gallery_probe as c
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/"lab/stage35"))
from plan_export import export_plan
CASES=[s for s in json.loads((ROOT/"lab/stage35/archetype_lanes/hotels/pilot-osm.json").read_text()) if s["building_id"] in e.IDS]
@pytest.mark.parametrize("spec",CASES,ids=lambda s:s["building_id"])
def test_final_quality(spec,capsys):
    base=export_plan(spec);before=json.dumps(base,sort_keys=True)
    old=e.build(spec,base);new=e.build(spec,base,max_chain=6,quality=True)
    assert new["Near"][1]==old["Near"][1] and new["Near"][0]==old["Near"][0]
    assert new["Far"][2]["triangles"]==old["Far"][2]["triangles"] and not new["Far"][2]["access_doors"]
    assert new["Lite"][2]["physical_original_length"]>=old["Lite"][2]["physical_original_length"]-1e-6
    assert max(new["Far"][2]["proxy_depths"])>.09
    assert new["Lite"][2]["triangles"]<=733
    assert json.dumps(base,sort_keys=True)==before
    with capsys.disabled():
        print("A02_FINAL_QUALITY",spec["building_id"],json.dumps({tier:{k:r[k] for k in ("triangles","proxy_depths","physical_original_length","retained_rhythm","dominant_physical_length")} | {"access":len(r["access_doors"])} for tier,(_,_,r) in new.items()}),flush=True)
