from copy import deepcopy
import pytest
from pcg.archetype_lanes.offices.ordinary_style_v1 import prepare, TIERS, FIELD

def fixtures(archetype="glass_grid"):
    opens = [dict(id="upper",role="window",floor=1,u=0.,z=4.,width=1.5,height=2.),
             dict(id="ground",role="window",floor=0,u=0.,z=0.,width=1.5,height=2.),
             dict(id="door",role="door",floor=0,u=3.,z=0.,width=1.,height=2.),
             dict(id="stair",role="window",floor=1,u=3.,z=4.,width=1.5,height=2.)]
    f = dict(id="front",party=False,courtyard=False,openings=opens)
    court = dict(id="court",party=False,courtyard=True,openings=[dict(opens[0],id="court-window")])
    party = dict(id="party",party=True,courtyard=False,openings=[])
    recipe = dict(keys=[["immutable"]],plan=dict(id="osm:way:1",use="office",parts=[{"roof":1}],
        decision=dict(archetype=dict(id=archetype)),architecture=dict(floor_levels=[0,3,7],facades=[f,court,party])))
    def audited(face):
        records=[]
        for i,o in enumerate(face["openings"]):
            code=71 if o["id"]=="stair" else 70
            records.append(dict(opening_id=o["id"],role=1 if o["role"]=="window" else 3,
                floor=o["floor"],rect=[o["u"],o["z"],o["u"]+o["width"],o["z"]+o["height"]],
                room_id=i,room_seed=7+i,code=code,expected_code=code))
        return dict(facade=face["id"],party=face["party"],courtyard=face["courtyard"],
                    missing_plan_records=0,extra_lut_records=0,records=records)
    audit=dict(plan_id="osm:way:1",use="office",archetype=archetype,floor_levels=[0,3,7],
               unmapped_headers=[],code_mismatches=0,window_count=4,facades=[audited(x) for x in (f,court,party)])
    return ({t:deepcopy(recipe) for t in TIERS},{t:deepcopy(audit) for t in TIERS})

@pytest.mark.parametrize("archetype,material", [("glass_grid",0),("modern_ribbon",0),("office_stone_grid",1),("office_glass_pavilion",0)])
def test_four_families_exact_opt_in(archetype,material):
    r,a=fixtures(archetype); before=deepcopy((r,a))
    result,report=prepare(r,a)
    assert (r,a)==before and report["activation"] is False
    assert report["changed_openings"]==1 and report["ground_floor_excluded"]==1
    assert set(report["desired"])=={"upper"}
    for t in TIERS:
        f=result[t]["plan"]["architecture"]["facades"][0]["openings"][0]
        assert f.pop(FIELD)==dict(topology=11,material=material,mirror=False)
        assert result[t]==r[t]

@pytest.mark.parametrize("archetype", ["civic_block","masonry_office"])
def test_negative_controls(archetype):
    r,a=fixtures(archetype)
    out,report=prepare(r,a)
    assert out==r and report["changed_openings"]==0

@pytest.mark.parametrize("fault", ["tier","role","rect","party","existing","missing","code","floor"])
def test_reject_entire_building(fault):
    r,a=fixtures(); f=r["Far"]["plan"]["architecture"]["facades"][0]; rec=a["Far"]["facades"][0]["records"][0]
    if fault=="tier":rec["room_seed"]+=1
    if fault=="role":rec["role"]=3
    if fault=="rect":rec["rect"][2]+=.01
    if fault=="party":f["party"]=True
    if fault=="existing":f["openings"][0][FIELD]={}
    if fault=="missing":a["Far"]["facades"][0]["records"].pop()
    if fault=="code":rec["expected_code"]+=1
    if fault=="floor":rec["floor"]=0
    before=deepcopy((r,a))
    with pytest.raises(ValueError):prepare(r,a)
    assert (r,a)==before

def test_missing_lod_rejected():
    r,a=fixtures(); del a["Far"]
    with pytest.raises(ValueError):prepare(r,a)
