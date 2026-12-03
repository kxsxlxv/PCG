"""Post-native-review geometry regression: enlarged retail entrance and roof edge."""
import pytest
from pcg import adler
from pcg.footprint import Footprint
from pcg.archetype_lanes.retail import design
from shapely.geometry import Polygon

@pytest.mark.parametrize("key",design.IDS)
def test_readable_entry_and_roof_edge(key):
    fp=Footprint("synthetic:retail-v2",[(0,0),(44,0),(44,24),(0,24)])
    a=adler.BY_ID[key]
    p,front,_=design.plan(fp,a,2,9.,(),3701)
    mods=design.attachments(fp,p,front,a,3701,"flat",9.,False)
    fid=f"{fp.building_id}:facade:{front[0]}:{front[1]}"
    f=next(fc for fc in p.facades if fc.id==fid)
    door=next(o for o in f.openings if o.role=="door")
    canopy=next(m for m in mods if m["kind"]=="retail_canopy" and m["facade"]==fid)
    assert canopy["U"]-canopy["u"]>=door.width+1.
    assert canopy["d1"]>=.9
    assert canopy["z"]>door.z+door.height
    assert any(m["kind"]=="retail_parapet" and m["Z"]>9. for m in mods)
    assert all(m["Z"]<=9.38 for m in mods if m["kind"]=="retail_parapet")
    observed=design.attachments(fp,p,front,a,3701,"flat",9.,True)
    assert all(m["Z"]<=9. for m in observed)
    assert all("corners" not in m for m in observed)
    assert any(m["kind"]=="retail_coping" for m in observed)
    if key==design.M:
        assert any(o.floor>0 for o in f.openings)
        assert any(m["kind"]=="retail_atrium_pier" for m in mods)
        assert not any(m["kind"]=="retail_entry_screen" for m in mods)
        assert any(m["kind"]=="retail_panel_joint" and m["U"]-m["u"]>=.5 for m in mods)
    if key==design.C:
        assert canopy["U"]-canopy["u"]>=10.
    assert len(mods)==len({m["id"] for m in mods})
