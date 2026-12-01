"""Frozen-source and deterministic partial-contact regression."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import pytest
from pcg.archetype_lanes.hotels import stage24_facades as repair
from pcg.archetype_lanes.hotels import gallery_export
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/"lab/stage35"))
from plan_export import export_plan
CASES=json.loads((ROOT/"lab/stage35/archetype_lanes/hotels/pilot-osm.json").read_text())

@pytest.mark.parametrize("spec",CASES,ids=lambda s:s["building_id"])
def test_frozen_contact_provenance(spec):
    rows=repair.adjacency_report(spec)
    assert len(rows)==len(spec["party_edges"])
    assert all(r["blocked_m"]>0 for r in rows)
    partial=[r for r in rows if r["classification"]=="partial_contact"]
    if spec["building_id"]=="osm:way:207638211":
        assert len(partial)==1
        p=partial[0]
        assert p["edge"]==4 and 83<p["length_m"]<84
        assert .45<p["blocked_m"]/p["length_m"]<.49
        assert 43<p["exposed_m"]<46
    else:
        assert not partial

def test_real_sanatorium_repair_preserves_mesh_and_openings(capsys):
    spec=next(s for s in CASES if s["building_id"]=="osm:way:207638211")
    old=gallery_export.build(spec,export_plan(spec),max_chain=6,quality=True)
    recipes={tier:row[0] for tier,row in old.items()}
    snapshot=deepcopy(recipes)
    fixed,report=repair.repair_recipes(spec,recipes)
    again,again_report=repair.repair_recipes(spec,recipes)
    assert fixed==again and report==again_report and recipes==snapshot
    changed=[r for r in report if r["added"]]
    assert len(changed)==1 and changed[0]["edge"]==4
    ids=set(changed[0]["added_ids"])
    assert len(ids)>=40
    for tier in repair.TIERS:
        before=recipes[tier];after=fixed[tier]
        assert before["keys"]==after["keys"]
        assert before["plan"]["parts"]==after["plan"]["parts"]
        oldfaces={f["id"]:f for f in before["plan"]["architecture"]["facades"]}
        for f in after["plan"]["architecture"]["facades"]:
            o=oldfaces[f["id"]]
            if f["id"]!=changed[0]["facade"]:
                assert f==o
            else:
                assert o["party"] and not o["openings"] and not f["party"]
                assert {x["id"] for x in f["openings"]}==ids
                assert all(x["role"]=="window" and x["floor"]>0 for x in f["openings"])
                for x in f["openings"]:
                    assert all(min(x["u"]+x["width"]+.25,b)-max(x["u"]-.25,a)<=1e-8
                               for a,b in changed[0]["blocked_intervals_m"])
    with capsys.disabled():
        print("A02_STAGE24_PARTIAL_CONTACT",json.dumps(changed,sort_keys=True),flush=True)

def test_full_contacts_not_opened_and_missing_context_fail_closed():
    spec=next(s for s in CASES if s["building_id"]=="osm:way:207637471")
    old=gallery_export.build(spec,export_plan(spec),max_chain=6,quality=True)
    recipes={tier:row[0] for tier,row in old.items()}
    fixed,report=repair.repair_recipes(spec,recipes)
    assert fixed==recipes and all(not row["added"] for row in report)
    bad=deepcopy(spec);del bad["obstacles"]
    with pytest.raises(ValueError,match="provenance"):
        repair.repair_recipes(bad,recipes)
    with pytest.raises(ValueError,match="three-tier"):
        repair.repair_recipes(spec,{"Near":recipes["Near"]})
