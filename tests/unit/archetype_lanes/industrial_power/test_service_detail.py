import pytest
from pcg.archetype_lanes.industrial_power import ComponentSpec,canonical_plan,generate,encode,decode
from pcg.archetype_lanes.industrial_power.service_detail import service_candidate,ladder_mask,FAMILIES
from pcg.archetype_lanes.industrial_power.far_cutout import ROLE,coverage,SIZE
from stage35.archetype_lanes.industrial_power.cook import CASES

@pytest.mark.parametrize("f",FAMILIES)
def test_details(f):
    for i,(h,d) in enumerate(CASES[f]):
        p=canonical_plan(ComponentSpec(f"synthetic/{f}/{i}",f,h,d,i))
        a,b=[service_candidate(p,t) for t in ("Near","Lite")]
        for m,t in ((a,"Near"),(b,"Lite")):
            base=generate(p,t)
            assert m.primitives[:len(base.primitives)]==base.primitives
            assert encode(m)==encode(service_candidate(p,t))
            rows=decode(encode(m));assert len(rows)<=5
            assert m.bounds[0][2]>=-1e-8 and abs(m.bounds[1][2]-h)<1e-8
            assert max(abs(m.bounds[0][0]),abs(m.bounds[0][1]),abs(m.bounds[1][0]),abs(m.bounds[1][1]))<=d*.505+.85
            assert (ROLE in rows)==(f!="CT02" and t=="Lite")
            assert m.triangles<= (8500 if t=="Near" else 4200 if f=="CT02" else 3500)
            if i==1:assert m.triangles<=6000
            extras=m.primitives[len(base.primitives):]
            assert extras and all(q.name.startswith("service/") and q.role in ("a07_ind_service",ROLE) for q in extras)
            if f=="CT02":
                assert len(extras)==p.bays*(12 if t=="Near" else 6)
                assert all(len(q.triangles)==2 for q in extras)
                assert m.triangles-base.triangles==2*p.bays*(12 if t=="Near" else 6)
                assert m.triangles-base.triangles<=(384 if t=="Near" else 192)
            else:
                assert any(q.name.startswith("service/platform/") for q in extras)
                assert any(q.name.startswith("service/rung/" if t=="Near" else "service/ladder_card/") for q in extras)
        assert a.triangles>b.triangles
        print(f"A07_SERVICE {f} {i} {a.triangles} {b.triangles}")

def test_mask():
    levels=ladder_mask()
    assert len(levels)==9 and all(len(v)==(SIZE>>i)**2 for i,v in enumerate(levels))
    assert .15<coverage(levels[0])<.35

def test_service_cook(tmp_path):
    import hashlib
    from stage35.archetype_lanes.industrial_power.cook_service import cook
    result=cook(tmp_path)
    assert len(result["records"])==45
    for row in result["records"]:
        blob=(tmp_path/row["file"]).read_bytes()
        assert hashlib.sha256(blob).hexdigest()==row["sha256"]
        assert sum(len(v["indices"])//3 for v in decode(blob).values())==row["triangles"]
        print("A07_SERVICE_RECEIPT",row["family"],row["index"],row["mode"],row["triangles"])
    for row in result["masks"].values():
        assert hashlib.sha256((tmp_path/row["file"]).read_bytes()).hexdigest()==row["sha256"]

@pytest.mark.parametrize("f",FAMILIES)
def test_refined_service(f):
    import math
    for i,(h,d) in enumerate(CASES[f]):
        p=canonical_plan(ComponentSpec(f"synthetic/{f}/{i}",f,h,d,i))
        for tier in ("Near","Lite"):
            old=service_candidate(p,tier);new=service_candidate(p,tier,refined=True)
            blob=encode(new);rows=decode(blob)
            assert blob==encode(service_candidate(p,tier,refined=True))
            assert len(rows)<=5 and new.triangles<=6000
            assert new.primitives[:len(generate(p,tier).primitives)]==generate(p,tier).primitives
            if f=="CT02":
                assert encode(old)==blob
                continue
            assert ROLE in rows
            if tier=="Near":
                assert new.triangles<old.triangles
                assert any(q.name.startswith("service/rung/") for q in new.primitives)
                # Retain geometry in the first 12 m and around platforms.
                for q in new.primitives:
                    if q.name.startswith("service/rung/"):
                        z=sum(v.position[2] for v in q.triangles[0])/3
                        assert z<=12.1 or any(abs(z-h*t)<=3.1 for t in ((.68,.93) if f=="CH01" else (.93,)))
            for q in new.primitives:
                if q.role==ROLE:
                    uv={v.uv for tri in q.triangles for v in tri}
                    n=max(v for u,v in uv)
                    lo,hi=min(v.position[2] for tri in q.triangles for v in tri),max(v.position[2] for tri in q.triangles for v in tri)
                    assert n>=1 and .18<=(hi-lo)/n<=.53
            for k,t in enumerate((.68,.93) if f=="CH01" else (.93,)):
                posts=[q for q in new.primitives if q.name.startswith(f"service/post/{k}/")]
                assert len(posts)>=6
                # Recover the centre of each triangular lower cap.
                def center(q):
                    pts={v.position for tri in q.triangles for v in tri}
                    low=sorted(pts,key=lambda v:v[2])[:3]
                    return tuple(sum(v[j] for v in low)/3 for j in range(3))
                a,b=center(posts[0]),center(posts[-1])
                assert abs(math.dist(a,b)-.62)<1e-6
            print(f"A07_SERVICE_V2 {f} {i} {tier} {old.triangles} {new.triangles}")
