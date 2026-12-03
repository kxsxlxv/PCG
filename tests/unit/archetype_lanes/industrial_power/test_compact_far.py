import pytest
from pcg.archetype_lanes.industrial_power import ComponentSpec,canonical_plan,generate,encode,decode
from pcg.archetype_lanes.industrial_power.compact_far import compact_candidate,compact_mask
from pcg.archetype_lanes.industrial_power.far_cutout import far_candidate,ROLE,coverage,SIZE
CASES={"CT02":((28,32),(55,44),(85,55)),"CH03":((30,5),(65,10),(110,18))}

@pytest.mark.parametrize("family",CASES)
def test_compact_sections(family):
    for i,(h,d) in enumerate(CASES[family]):
        p=canonical_plan(ComponentSpec(f"synthetic/{family}/{i}",family,h,d,i))
        m=compact_candidate(p); base=generate(p,"Far");hybrid=far_candidate(p).mesh
        data=encode(m);rows=decode(data)
        assert data==encode(compact_candidate(p))
        assert m.triangles<hybrid.triangles<base.triangles
        assert m.triangles<=(820 if family=="CT02" else 300)
        assert len(rows[ROLE]["indices"])==12*p.bays
        assert len(rows)<=5
        lo,hi=m.bounds
        assert abs(lo[2])<1e-7 and abs(hi[2]-h)<1e-7
        assert max(abs(lo[0]),abs(lo[1]),abs(hi[0]),abs(hi[1]))<=d*.505
        by={q.name:q for q in base.primitives}
        for q in m.primitives:
            if q.name.startswith(("cladding/","basin/","support/","shoe/","pedestal/")):
                assert q==by[q.name]
            if q.role==ROLE:
                assert len(q.triangles)==2
                vs={v.uv for t in q.triangles for v in t}
                assert len(vs)==4
                top=max(v for u,v in vs)
                assert top>=1 and top==int(top)
        if family=="CH03":
            assert len([q for q in m.primitives if q.name.startswith("flue/") and q.name.endswith("/rim")])==p.flues
            assert all(len(q.triangles)==24 for q in m.primitives if q.name.startswith("flue/") and q.name.endswith("/rim"))
        print(f"A07_COMPACT {family} {i} {base.triangles} {hybrid.triangles} {m.triangles}")

def test_compact_masks():
    ct,ch=compact_mask("CT02"),compact_mask("CH03")
    assert len(ct)==len(ch)==9 and ct[0]==ch[0]
    assert all(len(a)==(SIZE>>i)**2 for i,a in enumerate(ch))
    assert coverage(ch[6])<coverage(ct[6])

@pytest.mark.parametrize("family",CASES)
def test_refined_candidate(family):
    for i,(h,d) in enumerate(CASES[family]):
        p=canonical_plan(ComponentSpec(f"synthetic/{family}/{i}",family,h,d,i))
        a=compact_candidate(p);b=compact_candidate(p,refined=True)
        data=encode(b);decode(data)
        assert data==encode(compact_candidate(p,refined=True))
        if family=="CH03":
            assert encode(a)==data
        else:
            assert b.primitives[:len(a.primitives)]==a.primitives
            assert b.triangles==a.triangles+2*p.bays<=852
            for q in b.primitives[len(a.primitives):]:
                assert q.name.startswith("intake_belt/")
                assert len(q.triangles)==2
                assert all(abs(v.position[2]-h*p.intake)<d*.01 for tri in q.triangles for v in tri)
    if family=="CH03":
        old=compact_mask(family);new=compact_mask(family,refined=True)
        assert old[:6]==new[:6] and old[7:]==new[7:]
        assert coverage(old[6])<coverage(new[6])<coverage(compact_mask("CT02")[6])
