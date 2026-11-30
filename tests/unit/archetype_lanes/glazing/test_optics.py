import math
import pytest
from pcg.archetype_lanes.glazing.optics import PROFILES,slab_rt,radiance,occupied,room_tier

@pytest.mark.parametrize("p",PROFILES.values())
def test_energy_conservation(p):
    for i in range(101):
        r,t=slab_rt(i/100,p.ior,p.transmission)
        assert 0<=r<=1 and 0<=t<=1 and r+t<=1+1e-12
    assert slab_rt(0,p.ior,p.transmission)==(1.,0.)

def test_clear_slab():
    r,t=slab_rt(1,1.5,1)
    assert r==pytest.approx(2*.04/1.04)
    assert r+t==pytest.approx(1)
    assert slab_rt(.1,1.5,1)[0]>r

@pytest.mark.parametrize("p",PROFILES.values())
def test_brightness_regimes(p):
    r,t=radiance(p,1,1,p.day_room)
    # Bright lobby/storefront exceptions intentionally allowed.
    if p.room not in ("retail","lobby","atrium"): assert r>t
    r,t=radiance(p,1,.001,p.night_room)
    assert t>r
    assert occupied("b","f","r",p)==occupied("b","f","r",p)

def test_profile_coverage_and_no_domestic_commercial():
    assert len(PROFILES)==10
    for name,p in PROFILES.items():
        assert 0<=p.occupancy<=1
        if name.startswith(("retail","office","garage")): assert p.covering!="curtain"

@pytest.mark.parametrize("px",[0,2,3,11,12,10000])
def test_far_never_samples_room(px):
    assert room_tier(px,"Far")=="mean"

def test_lite_never_parallax():
    assert room_tier(500,"Lite")=="filtered"
    assert room_tier(2,"Near")=="mean"
    assert room_tier(12,"Near")=="parallax"

def test_invalid_inputs():
    for args in [(math.nan,1.5,1),(1,1,1),(1,1.5,2)]:
        with pytest.raises(ValueError): slab_rt(*args)
    with pytest.raises(ValueError): radiance(PROFILES["old_residential"],1,-1,1)
