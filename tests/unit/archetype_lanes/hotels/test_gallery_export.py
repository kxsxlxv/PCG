"""Actual frozen five-case full PCG2 export and independent serialized readback."""
import json
from pathlib import Path
import sys
import pytest
from pcg.archetype_lanes.hotels import gallery_export as e
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/"lab/stage35"))
from plan_export import export_plan
CASES=[s for s in json.loads((ROOT/"lab/stage35/archetype_lanes/hotels/pilot-osm.json").read_text()) if s["building_id"] in e.IDS]
@pytest.mark.parametrize("spec",CASES,ids=lambda s:s["building_id"])
def test_full_independent_gallery_export(spec,tmp_path,capsys):
    baseline=export_plan(spec);before=json.dumps(baseline,sort_keys=True)
    dest=tmp_path/"case";rep=e.export_case(spec,baseline,dest)
    assert rep["Near"]["physical_decks"]>rep["Lite"]["physical_decks"]>0
    assert rep["Far"]["physical_decks"]==0 and rep["Far"]["opaque_bands"]>0
    assert set(rep["Lite"]["access_doors"])|set(rep["Lite"]["suppressed_access"])==set(rep["Near"]["access_doors"])
    assert rep["Far"]["suppressed_access"]==rep["Near"]["access_doors"]
    assert len({r["shell_triangles"] for r in rep.values()})==1
    repeat=e.build(spec,baseline)
    for tier,r in rep.items():
        suffix="" if tier=="Near" else "-"+tier
        recipe=json.loads((dest/("semantic-input"+suffix+".json")).read_text())
        blob=(dest/(tier+".pcgm")).read_bytes()
        assert e.roundtrip(blob,recipe)["sha256"]==r["sha256"]
        assert repeat[tier][1]==blob
        with pytest.raises(ValueError):e.roundtrip(blob[:-1],recipe)
    assert json.dumps(export_plan(spec),sort_keys=True)==before
    with capsys.disabled():
        print("A02_V6_FULL_EXPORT",spec["building_id"],json.dumps({tier:{k:r[k] for k in ("triangles","semantic_keys","physical_decks","opaque_bands","opening_count","fixed_parts","coping_parts")} | {"access_doors":len(r["access_doors"]),"suppressed_access":len(r["suppressed_access"]),"omitted_fixed":len(r["omitted_fixed"])} for tier,r in rep.items()}),flush=True)

def test_eligibility_and_non_fixture_id():
    from copy import deepcopy
    spec=deepcopy(CASES[0]);spec["building_id"]="osm:way:999999999999"
    base=export_plan(spec);before=json.dumps(base,sort_keys=True)
    r=e.try_build(spec,base)
    assert r["status"]=="candidate",r.get("reason")
    assert all(v[0]["plan"]["id"]==spec["building_id"] for v in r["tiers"].values())
    assert json.dumps(base,sort_keys=True)==before
    bad=deepcopy(spec);bad["roof"]="hip"
    assert e.try_build(bad,base)=={"status":"fallback","reason":"non-flat roof"}
