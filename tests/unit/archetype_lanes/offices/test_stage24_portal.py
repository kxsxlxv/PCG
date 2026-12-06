from copy import deepcopy
from shapely.geometry import box
from pcg.archetype_lanes.offices.stage24_portal import reprofile,extents
from pcg.archetype_lanes.offices.occupied_pilot02 import prism
from pcg.archetype_lanes.offices.occupied_bridge import volume

def example():
    f=dict(id="f",start=[0,0],end=[8,0],outward=[0,-1],length=8.,z=0.,Z=4.,party=False,courtyard=False,
           openings=[dict(id="entry",role="door",floor=0,u=3.,z=0.,width=2.,height=2.4)])
    canopy=prism("cap","canopy",box(2.8,-1.3,5.2,.02),2.445,2.705,"painted_trim")
    r=dict(keys=[["cap","canopy",-1]],plan=dict(architecture=dict(facades=[f]),parts=[canopy]))
    spec=dict(footprint=dict(exterior=[[0,0],[8,0],[8,5],[0,5]]),obstacles=[])
    return {t:deepcopy(r) for t in ("Near","Lite","Far")},spec,f

def test_taper_keeps_door_key_and_triangle_budget():
    recipes,spec,f=example();before=deepcopy(recipes)
    after,report=reprofile(recipes,spec)
    assert recipes==before and report["decision"]=="reprofiled"
    assert report["depth_after"]>report["depth_before"]
    assert report["fascia_front"]<report["fascia_back"]
    for t in recipes:
        assert after[t]["keys"]==before[t]["keys"]
        assert after[t]["plan"]["architecture"]==before[t]["plan"]["architecture"]
        part=after[t]["plan"]["parts"][0]
        assert len(part["triangles"])==12 and volume(part["triangles"])>0
        q,d=extents(part,f)
        assert abs(q[1]-2.445)<1e-8 and q[3]<=2.705+1e-8
        assert after[t]==after["Near"]
    assert reprofile(recipes,spec)==(after,report)

def test_neighbor_limits_projection():
    recipes,spec,f=example()
    spec["obstacles"]=[dict(exterior=[[2,-3],[6,-3],[6,-1.4],[2,-1.4]])]
    after,report=reprofile(recipes,spec)
    assert report["decision"]=="reprofiled"
    assert report["depth_after"]<=1.4

def test_collision_preserves_source():
    recipes,spec,f=example()
    spec["obstacles"]=[dict(exterior=[[2,-3],[6,-3],[6,-.5],[2,-.5]])]
    after,report=reprofile(recipes,spec)
    assert after==recipes and report["decision"].startswith("skip")
