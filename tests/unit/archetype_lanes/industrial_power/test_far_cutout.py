import hashlib,math,struct,json
import pytest
from pcg.archetype_lanes.industrial_power import ComponentSpec,canonical_plan,generate,encode,decode
from pcg.archetype_lanes.industrial_power.far_cutout import far_candidate,mask_base,mip_chain,coverage,dds,ROLE,MODES,SIZE,mask_at
CASES={"CT02":((28,32),(55,44),(85,55)),"CH03":((30,5),(65,10),(110,18))}

@pytest.mark.parametrize("family",CASES)
def test_cutout_geometry(family,capsys):
    for i,(h,d) in enumerate(CASES[family]):
        p=canonical_plan(ComponentSpec(f"synthetic/{family}/{i}",family,h,d,i))
        base=generate(p,"Far")
        for mode in MODES:
            r=far_candidate(p,mode)
            blob=encode(r.mesh); decoded=decode(blob)
            assert blob==encode(far_candidate(p,mode).mesh)
            assert r.mesh.triangles<base.triangles
            assert r.mesh.triangles==base.triangles-r.removed_triangles+2*r.cards
            assert len(decoded[ROLE]["indices"])==6*r.cards
            assert set(r.mesh.roles)==set(base.roles)|{ROLE}
            lo,hi=r.mesh.bounds
            assert abs(lo[2])<1e-7 and abs(hi[2]-h)<1e-7
            assert max(abs(lo[0]),abs(lo[1]),abs(hi[0]),abs(hi[1]))<=d*.505
            original={q.name:q for q in base.primitives}
            assert all(q==original[q.name] for q in r.mesh.primitives if q.role!=ROLE)
            for q in r.mesh.primitives:
                if q.role!=ROLE:continue
                a,b,c=q.triangles[0]; aa,cc,dd=q.triangles[1]
                assert a==aa and c==cc
                assert (a.uv,b.uv,c.uv,dd.uv)==((0.,0.),(1.,0.),(1.,1.),(0.,1.))
            with capsys.disabled():
                print("\nA07_CUTOUT_RECEIPT "+json.dumps(dict(family=family,case=i,mode=mode,baseline=base.triangles,candidate=r.mesh.triangles,cards=r.cards,removed=r.removed_triangles,bytes=len(blob),baseline_bytes=len(encode(base)),sha256=hashlib.sha256(blob).hexdigest())))

@pytest.mark.parametrize("mode",MODES)
def test_shared_mask_and_dds(mode,capsys):
    base=mask_base(mode); levels=mip_chain(base,SIZE,mode=mode)
    target=coverage(base)
    assert .04<target<.20
    assert mask_at(.5,.5,mode) and not mask_at(.6,.2,mode)
    for i,level in enumerate(levels):
        n=SIZE>>i
        assert len(level)==n*n
        if n>=32: assert abs(coverage(level)-target)<.035
    blob=dds(levels,SIZE)
    assert blob[:4]==b"DDS "
    h=struct.unpack_from("<31I",blob,4)
    assert h[0]==124 and h[2]==SIZE and h[3]==SIZE and h[6]==len(levels)
    offset=128
    for i,level in enumerate(levels):
        n=SIZE>>i; size=4*n*n
        actual=blob[offset:offset+size][3::4]
        assert actual==level
        offset+=size
    assert offset==len(blob)
    with capsys.disabled():
        print("\nA07_MASK_RECEIPT "+json.dumps(dict(mode=mode,coverage=[coverage(x) for x in levels],sha256=hashlib.sha256(blob).hexdigest(),bytes=len(blob))))

def test_cutout_cook_actual_files(tmp_path):
    from stage35.archetype_lanes.industrial_power.cook_cutout import cook
    receipt=cook(tmp_path)
    assert len(receipt["records"])==24 and len(receipt["masks"])==4
    for row in receipt["records"]:
        data=(tmp_path/row["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest()==row["sha256"]
        assert sum(len(v["indices"])//3 for v in decode(data).values())==row["triangles"]
    for row in receipt["masks"].values():
        assert hashlib.sha256((tmp_path/row["file"]).read_bytes()).hexdigest()==row["sha256"]

@pytest.mark.parametrize("mode",MODES)
def test_native_v2_coarse_centerlines(mode):
    levels=mip_chain(mask_base(mode),SIZE,mode=mode)
    for i,level in enumerate(levels):
        n=SIZE>>i
        if 4<=n<=16:
            assert all(level[j*n+j]==255 for j in range(n))
            assert all(level[(n-1)*n+j]==255 for j in range(n))
            for j in range(n-1):
                assert sum(level[y*n+x] for y in (j,j+1) for x in (j,j+1))/4>=160
            if mode=="panel":
                assert all(level[j*n]==level[j*n+n-1]==255 for j in range(n))
            assert coverage(level)<1.0
    assert levels[0][(SIZE-1)*SIZE+SIZE//2]>=128
    assert levels[0][SIZE//2]<128
