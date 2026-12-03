import pytest
from pcg.archetype_lanes.industrial_power import ComponentSpec,canonical_plan,generate,encode,decode
from pcg.archetype_lanes.industrial_power.compact_far import compact_candidate
from pcg.archetype_lanes.industrial_power.far_stability import stable_frame
from stage35.archetype_lanes.industrial_power.cook import CASES

def test_stable():
    for i,(h,d) in enumerate(CASES["CH03"]):
        p=canonical_plan(ComponentSpec(f"synthetic/CH03/{i}","CH03",h,d,i))
        a=compact_candidate(p);b=stable_frame(p)
        assert b.primitives[:len(a.primitives)]==a.primitives
        assert encode(b)==encode(stable_frame(p))
        assert len(decode(encode(b)))<=5
        assert a.triangles<b.triangles<=416
        assert b.triangles<generate(p,"Far").triangles
        assert abs(b.bounds[0][2])<1e-8 and abs(b.bounds[1][2]-h)<1e-8
        extra=b.primitives[len(a.primitives):]
        assert all(q.name.startswith("stable_brace/") and len(q.triangles)==8 for q in extra)
        assert len(extra)%4==0
        assert max(abs(b.bounds[0][0]),abs(b.bounds[0][1]),abs(b.bounds[1][0]),abs(b.bounds[1][1]))<=d*.505
        print("A07_STABLE",i,a.triangles,b.triangles)

def test_cook(tmp_path):
    import hashlib
    from stage35.archetype_lanes.industrial_power.cook_far_stability import cook
    j=cook(tmp_path);assert len(j["records"])==18
    for row in j["records"]:
        blob=(tmp_path/row["file"]).read_bytes()
        assert hashlib.sha256(blob).hexdigest()==row["sha256"]
        assert sum(len(v["indices"])//3 for v in decode(blob).values())==row["triangles"]
    for i in range(3):
        assert len({r["sha256"] for r in j["records"] if r["family"]=="CH01" and r["index"]==i})==1
