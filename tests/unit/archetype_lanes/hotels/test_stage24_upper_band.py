"""Private upper-band experiment: observed contact, explicitly inferred height."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import pytest
from pcg.archetype_lanes.hotels import stage24_upper_band as upper
from pcg.archetype_lanes.hotels import stage24_facades as base, gallery_export
ROOT=Path(__file__).resolve().parents[4]
DATA=ROOT/"lab/stage35/archetype_lanes/hotels"
sys.path.insert(0,str(ROOT/"lab/stage35"))
from plan_export import export_plan

@pytest.fixture(scope="module")
def inputs():
    spec=next(s for s in json.loads((DATA/"pilot-osm.json").read_text()) if s["building_id"]==upper.HOST)
    ctx=json.loads((DATA/"stage24-context-42.json").read_text())
    family=gallery_export.build(spec,export_plan(spec),max_chain=6,quality=True)
    return spec,{t:r[0] for t,r in family.items()},ctx

def test_upper_band_preserves_original_and_p0(inputs,capsys):
    spec,recipes,ctx=inputs
    snapshot=deepcopy(recipes)
    p0,_=base.repair_recipes(spec,recipes)
    p1,report=upper.repair_upper(spec,recipes,ctx,approval=upper.APPROVAL)
    assert recipes==snapshot
    assert (p1,report)==upper.repair_upper(spec,recipes,ctx,approval=upper.APPROVAL)
    counts={r["edge"]:r["upper_added"] for r in report}
    assert counts[4]>0 and counts[8]>0 and counts[9]>0
    assert all(v==0 for k,v in counts.items() if k not in upper.EDGES)
    ids={i for r in report for i in r["upper_ids"]}
    for t in base.TIERS:
        assert p1[t]["keys"]==p0[t]["keys"]
        assert p1[t]["plan"]["parts"]==p0[t]["plan"]["parts"]
        old={f["id"]:f for f in p0[t]["plan"]["architecture"]["facades"]}
        found=set()
        for f in p1[t]["plan"]["architecture"]["facades"]:
            o=old[f["id"]]
            prev={w["id"]:w for w in o["openings"]}
            cur={w["id"]:w for w in f["openings"]}
            assert all(cur[k]==v for k,v in prev.items())
            new=set(cur)-set(prev)
            if not new:assert f==o
            else:
                assert new<=ids
                assert all(cur[k]["z"]>=14.5 and cur[k]["role"]=="window" for k in new)
            found.update(new)
        assert found==ids
    with capsys.disabled():
        print("A02_UPPER_BAND",json.dumps(counts), "additional",len(ids),flush=True)

@pytest.mark.parametrize("kind",["approval","height","firewall","contact","id"])
def test_fail_closed(inputs,kind):
    spec,recipes,ctx=inputs
    c=deepcopy(ctx);approval=upper.APPROVAL
    if kind=="approval":approval="invalid"
    elif kind=="height":c["neighbors"][0]["matches"][0]["observations"]["height"]="20"
    elif kind=="firewall":c["neighbors"][1]["matches"][0]["observations"]["fire_wall"]="yes"
    elif kind=="contact":c["party_edges"][3]["neighbors"][0]["contact_m"]+=.01
    else:c["neighbors"][0]["matches"][0]["id"]="unknown"
    with pytest.raises(ValueError):
        upper.repair_upper(spec,recipes,c,approval=approval)
