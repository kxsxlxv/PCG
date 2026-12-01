"""Optional multi-edge CPU research; does not activate or change FINAL-1."""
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
def test_optional_chain(spec,capsys):
    base=export_plan(spec);before=json.dumps(base,sort_keys=True)
    old=c.build(spec,base);new=c.build(spec,base,max_chain=6)
    assert new["all_physical_triangles"]+new["corner_saved_triangles"]==new["old_all_physical_triangles"]
    result=e.build(spec,base,max_chain=6)
    assert result["Lite"][2]["triangles"]==new["lite_triangles"]<=733
    assert len(result["Lite"][2]["access_doors"])==sum(len(m["doors"]) for m in new["physical"])
    assert json.dumps(base,sort_keys=True)==before
    with capsys.disabled():
        print("A02_FINAL_CHAIN_CPU",spec["building_id"],json.dumps(dict(before={k:old[k] for k in ("corner_merges","corner_saved_triangles","lite_triangles","physical_original_length","retained_rhythm")},after={k:new[k] for k in ("corner_merges","corner_saved_triangles","max_joined_chain","lite_triangles","physical_original_length","retained_rhythm")},access=len(result["Lite"][2]["access_doors"]))),flush=True)
