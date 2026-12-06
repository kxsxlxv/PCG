"""Synthetic geometry regression; archived real cases are verified separately."""
import copy
from pcg.archetype_lanes.offices.stage24_facades import repair_recipes, TIERS

def case(party=False, blocker=False, length=2.2):
    fid="test:section:1:facade:0:0"
    f=dict(id=fid,start=[0,0],end=[length,0],outward=[0,-1],length=length,
           party=party,courtyard=False,z=3.,Z=9.,openings=[])
    tri=[[[0,0,3],[length,0,3],[length,0,9]],[[0,0,3],[length,0,9],[0,0,9]]]
    parts=[dict(module=fid.replace(":facade:",":wall:"),role="wall",kind="shell",triangles=tri)]
    r=dict(keys=[[parts[0]["module"],"wall",-1]],plan=dict(id="test",use="office",parts=parts,
           architecture=dict(facades=[f],floor_levels=[0,3,6,9],
                             profile=dict(window_width=2.5,spacing=3.0,margin=.45))))
    rr={t:copy.deepcopy(r) for t in TIERS}
    if blocker:
        rr["Near"]["plan"]["parts"].append(dict(module="block",role="piers",kind="detail",
             triangles=[[[0,-.2,3],[length,-.2,3],[length,-.2,9]],
                        [[0,-.2,3],[length,-.2,9],[0,-.2,9]]]))
    return rr

def test_exposed_return_uses_global_floor_ids_and_preserves_geometry():
    rr=case();old=copy.deepcopy(rr);out,report=repair_recipes(rr)
    assert rr==old
    fs=out["Near"]["plan"]["architecture"]["facades"][0]
    assert [o["floor"] for o in fs["openings"]]==[1,2]
    assert report[0]["added"]==2
    for t in TIERS:
        assert out[t]["plan"]["architecture"]==out["Near"]["plan"]["architecture"]
        assert out[t]["plan"]["parts"]==old[t]["plan"]["parts"]
        assert out[t]["keys"]==old[t]["keys"]
    assert repair_recipes(rr)==(out,report)

def test_party_never_opened():
    rr=case(party=True);out,report=repair_recipes(rr)
    assert out==rr and report[0]["added"]==0

def test_single_tier_blocker_prevents_opening_in_all_tiers():
    rr=case(blocker=True);out,report=repair_recipes(rr)
    assert out==rr and report[0]["added"]==0

def test_obstacle_clearance():
    rr=case();out,report=repair_recipes(rr,[dict(exterior=[[0,-1],[2.2,-1],[2.2,-.1],[0,-.1]])])
    assert out==rr and report[0]["added"]==0

def test_short_return_unchanged():
    rr=case(length=1.1);out,report=repair_recipes(rr)
    assert out==rr and report[0]["added"]==0

def test_zero_fit_adapts_centered_grid_without_removing_piers():
    rr=case()
    for lo,hi in ((.05,.55),(1.65,2.15)):
        rr["Near"]["plan"]["parts"].append(dict(module=f"pier-{lo}",role="piers",kind="detail",
             triangles=[[[lo,-.2,3],[hi,-.2,3],[hi,-.2,9]],
                        [[lo,-.2,3],[hi,-.2,9],[lo,-.2,9]]]))
    old=copy.deepcopy(rr);out,report=repair_recipes(rr)
    assert rr==old and report[0]["added"]==2
    assert "adapted narrow module" in report[0]["reason"]
    assert report[0]["fit_audit"]["original_rejections"]["detail"]==2
    fs=out["Near"]["plan"]["architecture"]["facades"][0]
    assert all(o["u"]>.575 and o["u"]+o["width"]<1.625 for o in fs["openings"])
    for t in TIERS:
        assert out[t]["plan"]["architecture"]==out["Near"]["plan"]["architecture"]
        assert out[t]["plan"]["parts"]==old[t]["plan"]["parts"]
        assert out[t]["keys"]==old[t]["keys"]
