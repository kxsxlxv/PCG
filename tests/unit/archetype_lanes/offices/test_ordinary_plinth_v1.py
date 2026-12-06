"""Synthetic P20 plan contract tests; no real-building or visual claims."""
from copy import deepcopy
import pytest
from pcg.archetype_lanes.offices.ordinary_plinth_v1 import prepare


def fixture():
    f = dict(id="synthetic:facade:0:0", start=[0,0], end=[12,0], outward=[0,-1],
             length=12., party=False, courtyard=False, openings=[
                 dict(id="w1",role="window",floor=0,u=.5,width=3,z=.30,height=2.7),
                 dict(id="d",role="door",floor=0,u=5,width=2,z=0,height=2.6),
                 dict(id="w2",role="window",floor=0,u=8,width=3,z=.30,height=2.7)])
    return dict(use="office", archetype="office_glass_pavilion",
                footprint=dict(exterior=[[0,0],[12,0],[12,8],[0,8]],holes=[]),
                obstacles=[], floor_levels=[0.,3.6], facades=[f], lite_facades=[deepcopy(f)], far_facades=[deepcopy(f)],
                shell=dict(surfaces=[dict(verts=[0,1,2,3]) for _ in range(6)]),
                modules=[], lite_modules=[], planned_triangles=dict(Near=12,Lite=12,Far=12))


def sync(p):
    p["lite_facades"]=deepcopy(p["facades"])
    p["far_facades"]=deepcopy(p["facades"])


def test_two_sides_of_entry_and_source_exact():
    p=fixture()
    old=deepcopy(p)
    q,r=prepare(p)
    assert p==old and prepare(p)==(q,r)
    assert r["decision"]=="candidate" and r["activation"] is False
    assert len(r["added"])==2 and q["modules"]==q["lite_modules"]
    assert q["planned_triangles"]==dict(Near=36,Lite=36,Far=12)
    assert q["modules"][0]["U"]<=5-.045 and q["modules"][1]["u"]>=7+.045
    assert all(m["Z"]<=.30-.045 and m["kind"]=="belt" for m in q["modules"])
    for k in old.keys()-{"modules","lite_modules","planned_triangles"}:
        assert q[k]==old[k]
    with pytest.raises(ValueError,match="already prepared"):
        prepare(q)


@pytest.mark.parametrize("kind",["masonry_office","civic_block","office_stone_grid"])
def test_historical_and_stone_controls(kind):
    p=fixture();p["archetype"]=kind
    q,r=prepare(p)
    assert q==p and r["decision"]=="protected subtype"


@pytest.mark.parametrize("reason",["party","courtyard","low_sill","obstacles"])
def test_protected_geometry(reason):
    p=fixture();f=p["facades"][0]
    if reason=="party":
        f["party"]=True;f["openings"]=[]
    elif reason=="courtyard":
        f["courtyard"]=True
    elif reason=="low_sill":
        f["openings"][0]["z"]=.10
    else:
        p["obstacles"]=[dict(exterior=[[-1,-1],[13,-1],[13,-.03],[-1,-.03]],holes=[])]
    sync(p)
    assert prepare(p)[0]==p


def test_existing_pier_splits_without_eviction():
    p=fixture()
    pier=dict(id="pier",kind="piers",facade=p["facades"][0]["id"],u=1.5,U=2.,
              z=.035,Z=3.4,d0=-.015,d1=.3,material="concrete",secondary=False,tris=12)
    p["modules"]=[pier];p["lite_modules"]=[deepcopy(pier)]
    p["planned_triangles"].update(Near=24,Lite=24)
    q,r=prepare(p)
    assert q["modules"][0]==pier and r["decision"]=="candidate"
    assert all(m["U"]<=1.475 or m["u"]>=2.025 for m in r["added"])


def test_reject_tier_and_budget_drift():
    p=fixture();p["far_facades"][0]["openings"][0]["z"]+=.01
    with pytest.raises(ValueError,match="tier drift"):
        prepare(p)
    p=fixture();p["planned_triangles"]["Lite"]=733
    with pytest.raises(ValueError,match="budget drift"):
        prepare(p)


def test_group_not_partially_allocated():
    p=fixture()
    # Valid count, insufficient capacity for both ground spans (24 tris).
    p["shell"]["surfaces"]=[dict(verts=list(range(4))) for _ in range(359)]
    p["planned_triangles"]=dict(Near=718,Lite=718,Far=718)
    # Far cap independently rejects invalid source instead of hiding it.
    with pytest.raises(ValueError,match="budget drift"):
        prepare(p)
    p=fixture()
    p["modules"]=p["lite_modules"]=[dict(id="existing"+str(i),kind="core",
        corners=[[1,1],[2,1],[2,2],[1,2]],z=3.6,Z=4.2,tris=12) for i in range(59)]
    p["planned_triangles"]=dict(Near=720,Lite=720,Far=12)
    assert prepare(p)[0]==p

@pytest.mark.parametrize("kind,floors", [("office_glass_pavilion",1),("glass_grid",4),("modern_ribbon",4)])
def test_actual_stage35_adapter_plan(kind,floors):
    from stage35.archetype_lanes.offices.prepare import compile_plan
    spec=dict(building_id="synthetic:p20:"+kind, seed=71, archetype=kind, use="office",
              footprint=dict(exterior=[(0,0),(24,0),(24,16),(0,16)],holes=[]),
              floors=floors,eave_m=floors*3.6,top_m=floors*3.6,roof="flat",
              observed_roof=True,observed_height=True,party_edges=[(0,1)],obstacles=[],
              geo=dict(construction_year=2005))
    p=compile_plan(spec)
    old=deepcopy(p)
    assert all("Z" not in f for f in p["facades"])
    q,r=prepare(p)
    assert p==old and r["decision"]=="candidate" and r["added"]
    assert prepare(p)==(q,r)
    for k in old.keys()-{"modules","lite_modules","planned_triangles"}:
        assert q[k]==old[k]
    assert all(m["facade"]!=spec["building_id"]+":facade:0:1" for m in r["added"])
    for k in ("modules","lite_modules"):
        assert q[k][:len(p[k])]==p[k]
        assert q[k][len(p[k]):]==r["added"]
    assert q["planned_triangles"]["Far"]==p["planned_triangles"]["Far"]
