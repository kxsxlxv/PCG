from copy import deepcopy
from pcg.archetype_lanes.offices.composition_v3 import compose,groups,TIERS
from pcg._grammar_bays import window_offsets

def example(aid="modern_ribbon",party=False):
    L=35.04;w=2.65;spacing=2.92;levels=[0.,3.6,7.2,10.8]
    fid="test:facade:0:0";profile=dict(window_width=w,spacing=spacing,margin=.3)
    openings=[]
    for floor in (1,2):
        for i,c in enumerate(window_offsets(L,w,spacing,.3)):
            openings.append(dict(id=f"w:{floor}:{i}",role="window",floor=floor,u=c-w/2,z=levels[floor]+.72,width=w,height=2.412))
    f=dict(id=fid,start=[0.,0.],end=[L,0.],outward=[0.,-1.],length=L,party=party,courtyard=False,z=0.,Z=10.8,openings=openings)
    wall=dict(module=fid.replace(":facade:",":wall:"),role="wall",kind="shell",triangles=[[[0,0,0],[L,0,0],[L,0,10.8]],[[0,0,0],[L,0,10.8],[0,0,10.8]]])
    r=dict(keys=[[wall["module"],"wall",-1]],plan=dict(id="test",use="office",decision=dict(archetype=dict(id=aid)),parts=[wall],architecture=dict(facades=[f],floor_levels=levels,profile=profile)))
    return {t:deepcopy(r) for t in TIERS}

def test_balanced_grouping_no_residual_single():
    for n in range(1,80):
        a=groups(n,5);assert sum(a)==n and max(a)-min(a)<=1
        if n>1:assert min(a)>=2

def test_horizontal_groups_repeat_in_all_floors_and_tiers():
    rr=example();before=deepcopy(rr);out,report=compose(rr)
    assert rr==before and report[0]["changed_ids"]
    assert report[0]["after"]["max_gap_m"]>report[0]["before"]["max_gap_m"]
    for t in TIERS:
        assert out[t]==out["Near"]
        assert out[t]["keys"]==rr[t]["keys"] and out[t]["plan"]["parts"]==rr[t]["plan"]["parts"]
    a=rr["Near"]["plan"]["architecture"]["facades"][0]["openings"]
    b=out["Near"]["plan"]["architecture"]["facades"][0]["openings"]
    for x,y in zip(a,b):
        assert x["id"]==y["id"] and abs(x["u"]+x["width"]/2-y["u"]-y["width"]/2)<1e-8
    for x,y in zip([o for o in b if o["floor"]==1],[o for o in b if o["floor"]==2]):
        assert x["width"]==y["width"]
    assert compose(rr)==(out,report)

def test_civic_and_party_protected():
    for rr in (example("civic_block"),example(party=True),example("masonry_office")):
        out,r=compose(rr);assert out==rr and not r[0]["changed_ids"]

def test_all_tier_obstruction_rejects_entire_upper_composition():
    rr=example()
    rr["Near"]["plan"]["parts"].append(dict(module="opaque",role="pier",kind="detail",triangles=[[[0,-.2,0],[35.04,-.2,0],[35.04,-.2,10.8]],[[0,-.2,0],[35.04,-.2,10.8],[0,-.2,10.8]]]))
    out,r=compose(rr);assert out==rr and r[0]["rejected_groups"]
