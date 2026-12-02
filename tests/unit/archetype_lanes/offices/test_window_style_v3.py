from copy import deepcopy
import pytest
from pcg.archetype_lanes.offices.window_style_v3 import propose

def example(aid="glass_grid"):
    def op(i,width=1.48,height=2.95,code=70,role=1):
        return dict(opening_id=i,code=code,role=role,rect=[0,0,width,height],floor=0,room_id=1,room_seed=7)
    return dict(plan_id="osm:way:1",use="office",archetype=aid,facades=[
        dict(facade="exposed",party=False,courtyard=False,records=[op("w"),op("wide",2.65),op("stairs",code=71),op("door",role=3),op("small",.75),op("f:stage24:return:0:1"),op("huge",5),op("tall",1.48,3.8)]),
        dict(facade="party",party=True,courtyard=False,records=[op("protected")]),
        dict(facade="court",party=False,courtyard=True,records=[op("court")])])

def test_style_is_intent_only_with_stable_identity():
    a=example();before=deepcopy(a);x=propose(a)
    assert a==before and x["activation"] is False
    assert x["eligible"]==2 and x["changed"]==2 and x["window_count"]==9
    assert {r["opening_id"]:r["style"] for r in x["openings"]}=={"w":dict(topology=11,material=0,mirror=False),"wide":dict(topology=4,material=0,mirror=False)}
    assert all(r["room_seed"]==7 and r["room_id"]==1 for r in x["openings"])
    assert sum(x["baseline_histogram"].values())==sum(x["proposed_histogram"].values())==9

def test_type_policy_and_protected_controls():
    assert not propose(example("civic_block"))["openings"]
    assert not propose(example("masonry_office"))["openings"]
    assert all(r["style"]["material"]==1 for r in propose(example("office_stone_grid"))["openings"])
    assert all(r["style"]["material"]==0 for r in propose(example("modern_ribbon"))["openings"])

def test_order_independent_and_reject_duplicate():
    a=example();b=deepcopy(a);b["facades"].reverse()
    for f in b["facades"]:f["records"].reverse()
    assert propose(a)==propose(b)
    b["facades"][0]["records"].append(deepcopy(b["facades"][0]["records"][0]))
    with pytest.raises(ValueError):propose(b)

def test_invalid_source_fails_closed():
    a=example();a["facades"][0]["records"][0]["code"]=256
    with pytest.raises(ValueError):propose(a)
    a=example();a["use"]="retail"
    with pytest.raises(ValueError):propose(a)
