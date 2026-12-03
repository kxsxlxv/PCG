import pytest
from pcg.archetype_lanes.industrial_power import ComponentSpec,canonical_plan,generate,encode,decode
from pcg.archetype_lanes.industrial_power.scene_candidate import scene_candidate,alpha_key
from stage35.archetype_lanes.industrial_power.cook import CASES

@pytest.mark.parametrize("f",CASES)
def test_registry(f):
    for i,(h,d) in enumerate(CASES[f]):
        p=canonical_plan(ComponentSpec(f"synthetic/{f}/{i}",f,h,d,i))
        counts=[]
        for tier in ("Near","Lite","Far"):
            m=scene_candidate(p,tier);b=encode(m)
            assert b==encode(scene_candidate(p,tier))
            assert len(decode(b))<=5 and m.triangles<=6000
            counts.append(m.triangles)
            assert bool(alpha_key(f,tier,m))==("a07_ind_cutout" in m.roles)
        assert counts[0]>counts[1]>counts[2]
        if f=="CH03":
            assert encode(scene_candidate(p,"Far"))==encode(generate(p,"Far"))
            assert scene_candidate(p,"Far",compact_ch03=True).triangles<counts[-1]

def test_scene_cook(tmp_path):
    import hashlib
    from stage35.archetype_lanes.industrial_power.cook_scene import cook
    rows=cook(tmp_path)["records"];assert len(rows)==45
    by={(r["family"],r["tier"],r["arm"]):r for r in rows}
    for r in rows:
        blob=(tmp_path/r["file"]).read_bytes()
        assert hashlib.sha256(blob).hexdigest()==r["sha256"]
        assert sum(len(v["indices"])//3 for v in decode(blob).values())==r["triangles"]
        assert r["sha256"]==by[(r["family"],r["tier"],"control")]["sha256"] if r["arm"]=="repeat" else True
    for tier in ("Near","Lite","Far"):
        print("A07_SCENE",tier,[(arm,sum(r["triangles"] for r in rows if r["tier"]==tier and r["arm"]==arm)) for arm in ("control","candidate","repeat")])
