import math
import pytest
from pcg.archetype_lanes.industrial_power import ComponentSpec,canonical_plan,generate,encode,decode
from pcg.archetype_lanes.industrial_power.plant_detail import tower_fill,frame_service,far_service
from pcg.archetype_lanes.industrial_power.solid_far import solid_candidate
from stage35.archetype_lanes.industrial_power.cook import CASES

@pytest.mark.parametrize("f",("CT01","CH03","CH01","CH02"))
def test_plant(f):
    for i,(h,d) in enumerate(CASES[f]):
        p=canonical_plan(ComponentSpec(f"synthetic/{f}/{i}",f,h,d,i))
        R=d/2
        if f in ("CT01","CH03"):
            fn=tower_fill if f=="CT01" else frame_service
            for tier in ("Near","Lite"):
                base=generate(p,tier);m=fn(p,tier);rows=decode(encode(m))
                assert encode(m)==encode(fn(p,tier))
                assert len(rows)<=5 and m.triangles<=6000
                assert abs(m.bounds[0][2])<1e-8 and abs(m.bounds[1][2]-h)<1e-8
                if f=="CT01":
                    old=[q for q in base.primitives if not q.name.startswith("fill_slats/")]
                    assert list(m.primitives[:len(old)])==old
                    grid=m.primitives[len(old):];count=28 if tier=="Near" else 16
                    assert len(grid)==2*count and all(len(q.triangles)==12 for q in grid)
                    assert all(math.hypot(*v.position[:2])<=R*.78+1e-8 for q in grid for t in q.triangles for v in t)
                    assert "a07_ind_cutout" not in rows
                    assert m.triangles-base.triangles<=480
                else:
                    assert m.primitives[:len(base.primitives)]==base.primitives
                    assert "a07_ind_cutout" in rows
                    deck=[q for q in m.primitives if q.name.startswith("service/frame_deck/")]
                    # Diamond inner inradius exceeds the outermost flue extent.
                    assert min(math.hypot(*v.position[:2]) for q in deck for t in q.triangles for v in t)>=R*.48-1e-8
                    assert R*.48/math.sqrt(2)>R*(.17+.135)
                    assert m.triangles-base.triangles<=1400
        else:
            base=solid_candidate(p);m=far_service(p)
            assert encode(m)==encode(far_service(p));decode(encode(m))
            assert m.primitives[:len(base.primitives)]==base.primitives
            assert m.triangles==base.triangles+(96 if f=="CH01" else 48)
            assert m.triangles<=400

def test_cook(tmp_path):
    import hashlib
    from stage35.archetype_lanes.industrial_power.cook_plant_detail import cook
    j=cook(tmp_path);assert len(j["records"])==36
    for row in j["records"]:
        blob=(tmp_path/row["file"]).read_bytes()
        assert hashlib.sha256(blob).hexdigest()==row["sha256"]
        assert sum(len(v["indices"])//3 for v in decode(blob).values())==row["triangles"]
