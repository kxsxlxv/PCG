import pytest
from pcg.archetype_lanes.industrial_power import ComponentSpec,canonical_plan,generate,encode,decode
from pcg.archetype_lanes.industrial_power.solid_far import solid_candidate,FAMILIES
from pcg.archetype_lanes.industrial_power.geometry import sample_profile
from stage35.archetype_lanes.industrial_power.cook import CASES

@pytest.mark.parametrize("f",FAMILIES)
def test_solid_far(f):
    for i,(h,d) in enumerate(CASES[f]):
        p=canonical_plan(ComponentSpec(f"synthetic/{f}/{i}",f,h,d,i))
        a=generate(p,"Far");b=solid_candidate(p)
        blob=encode(b);decode(blob)
        assert blob==encode(solid_candidate(p))
        assert set(b.roles)==set(a.roles)
        assert b.triangles<a.triangles
        assert b.triangles<={"CT01":500,"CH01":300,"CH02":400}[f]
        assert abs(b.bounds[0][2])<1e-8 and abs(b.bounds[1][2]-h)<1e-8
        name="body" if f=="CT01" else "shaft"
        parts={q.name:q for q in b.primitives}
        outer=parts[name+"/outer"];inner=parts[name+"/inner"];rim=parts[name+"/rim"]
        n=12 if f=="CT01" else 8
        rs=sample_profile(p,"Far")
        assert len(outer.triangles)==len(inner.triangles)==2*n*(len(rs)-1)
        assert len(rim.triangles)==4*n
        assert {round(v.position[2],8) for t in outer.triangles for v in t}=={round(z,8) for z,r,s in rs}
        assert all((v.position[0]**2+v.position[1]**2)**.5>0 for t in rim.triangles for v in t)
        if f=="CT01":
            old=[q for q in a.primitives if q.name.startswith(("pier/","fill_slats/"))]
            assert all(q in b.primitives for q in old)
        print(f"A07_SOLID_COMPACT {f} {i} {a.triangles} {b.triangles}")

def test_solid_cook(tmp_path):
    import hashlib
    from stage35.archetype_lanes.industrial_power.cook_solid_far import cook
    rows=cook(tmp_path)["records"]
    assert len(rows)==18
    for row in rows:
        blob=(tmp_path/row["file"]).read_bytes()
        assert hashlib.sha256(blob).hexdigest()==row["sha256"]
        assert sum(len(v["indices"])//3 for v in decode(blob).values())==row["triangles"]
