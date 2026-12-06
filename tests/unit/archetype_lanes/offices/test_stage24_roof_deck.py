from copy import deepcopy
from shapely.geometry import box
from pcg.archetype_lanes.offices.stage24_roof_deck import apply,edges,tops,roof_deck
from pcg.archetype_lanes.offices.occupied_bridge import part,volume,TIERS
from pcg.archetype_lanes.offices.occupied_pilot02 import prism

def example():
    roof=part("roof","roof",tops(box(0,0,20,10),10.))
    r=dict(keys=[["roof","roof",-1]],plan=dict(architecture=dict(facades=[dict(openings=[dict(z=7.,height=2.4)])]),parts=[roof]))
    return {t:deepcopy(r) for t in TIERS}

def test_recess_keeps_boundary_top_keys_and_far():
    rr=example();before=deepcopy(rr);out,report=apply(rr)
    assert rr==before and report["decision"]=="recessed"
    assert out["Far"]==rr["Far"] and out["Near"]==out["Lite"]
    old=rr["Near"]["plan"]["parts"][0];new=out["Near"]["plan"]["parts"][0]
    assert edges(new["triangles"])==edges(old["triangles"])
    assert max(v[2] for t in new["triangles"] for v in t)==10.
    assert abs(volume(old["triangles"])-volume(new["triangles"])-report["removed_volume_m3"])<1e-6
    assert out["Near"]["keys"]==rr["Near"]["keys"]
    assert out["Near"]["plan"]["architecture"]==rr["Near"]["plan"]["architecture"]
    assert 0<report["delta_triangles"]<=72
    assert apply(rr)==(out,report)

def test_occupied_roof_skip():
    rr=example()
    eq=prism("equipment","equipment",box(8,4,12,6),10.,10.5,"painted_trim")
    for t in TIERS:rr[t]["plan"]["parts"].append(deepcopy(eq))
    out,report=apply(rr)
    assert out==rr and report["decision"].startswith("skip")

def test_insufficient_headroom_skip():
    rr=example()
    for t in TIERS:rr[t]["plan"]["architecture"]["facades"][0]["openings"][0]["height"]=2.95
    out,report=apply(rr)
    assert out==rr and report["decision"].startswith("skip")
