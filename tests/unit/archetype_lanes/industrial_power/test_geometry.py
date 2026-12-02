from collections import Counter
import math
import pytest
from pcg.archetype_lanes.industrial_power import ComponentSpec,canonical_plan,generate,encode,decode,TIERS
from pcg.archetype_lanes.industrial_power.geometry import cross,sub,dot,radius_slope

CASES={
    "CT01":((35,35),(65,60),(150,100)),
    "CT02":((28,32),(55,44),(85,55)),
    "CH01":((55,6),(120,9),(210,12)),
    "CH02":((20,2),(50,3),(95,5)),
    "CH03":((30,5),(65,10),(110,18)),
}
def key(p): return tuple(round(v,7) for v in p)

@pytest.mark.parametrize("family",CASES)
def test_all_family_lods_and_roundtrip(family):
    hashes=set()
    for i,(h,d) in enumerate(CASES[family]):
        s=ComponentSpec(f"synthetic/{family}/{i}",family,h,d,i,paint="bands")
        p=canonical_plan(s)
        assert p==canonical_plan(s)
        prev=float("inf")
        for tier in TIERS:
            m=generate(p,tier); wire=encode(m)
            assert wire==encode(generate(canonical_plan(s),tier))
            assert m.triangles<prev,(family,tier,m.triangles,prev)
            prev=m.triangles
            lo,hi=m.bounds
            assert abs(lo[2])<1e-7 and abs(hi[2]-h)<1e-7
            assert all(math.isfinite(x) for x in (*lo,*hi))
            assert max(abs(lo[0]),abs(lo[1]),abs(hi[0]),abs(hi[1]))<=d*.505
            rows=decode(wire)
            assert tuple(rows)==m.roles
            assert sum(len(v["indices"])//3 for v in rows.values())==m.triangles
            # compare exact triangle corner ordering and float32 roundtrip tolerance
            for role,row in rows.items():
                original=[v for part in m.primitives if part.role==role for tri in part.triangles for v in tri]
                for v,j in zip(original,row["indices"],strict=True):
                    for a,b in zip(v.position,row["positions"][j]): assert abs(a-b)<max(1e-5,abs(a)*1e-7)
                    for a,b in zip(v.normal,row["normals"][j]): assert abs(a-b)<1e-7
                    for a,b in zip(v.uv,row["uv"][j]): assert abs(a-b)<max(1e-5,abs(a)*1e-7)
            # closed oriented primitive topology, including seam and split material shell
            groups={}
            for part in m.primitives:
                parent=part.name.rsplit("/",1)[0] if part.name.endswith(("/outer","/inner","/rim")) else part.name
                groups.setdefault(parent,[]).extend(part.triangles)
            for name,tris in groups.items():
                edges=Counter()
                for a,b,c in tris:
                    normal=cross(sub(b.position,a.position),sub(c.position,a.position))
                    assert dot(normal,normal)>1e-16,(family,tier,name)
                    for v in (a,b,c):
                        assert abs(dot(v.normal,v.normal)-1)<1e-8
                        assert dot(normal,v.normal)>0,(family,tier,name)
                    uv0,uv1,uv2=a.uv,b.uv,c.uv
                    area=(uv1[0]-uv0[0])*(uv2[1]-uv0[1])-(uv1[1]-uv0[1])*(uv2[0]-uv0[0])
                    assert abs(area)>1e-12,(family,tier,name)
                    ks=[key(v.position) for v in (a,b,c)]
                    for u,v in zip(ks,ks[1:]+ks[:1]): edges[u,v]+=1
                assert all(n==1 and edges[v,u]==1 for (u,v),n in edges.items()),(family,tier,name)
            hashes.add(wire)
        assert generate(p,"Far",alternate=True).triangles>=generate(p,"Far").triangles
    assert len(hashes)==9

@pytest.mark.parametrize("family",CASES)
def test_open_mouth_and_tier_stable_profile(family):
    h,d=CASES[family][1]
    p=canonical_plan(ComponentSpec("mouth",family,h,d,4))
    for tier in TIERS:
        m=generate(p,tier)
        tops=[part for part in m.primitives if part.name in ("body/rim","cladding/rim","shaft/rim") or (part.name.startswith("flue/") and part.name.endswith("/rim"))]
        assert len(tops)==(p.flues if family=="CH03" else 1)
        for part in tops:
            tris=[tri for tri in part.triangles if all(abs(v.position[2]-h)<1e-7 for v in tri)]
            assert tris
            # Annular upper rim has two boundary radii, no central cap.
            # Center computed from symmetric set of top vertices.
            pts=set(key(v.position) for tri in tris for v in tri)
            center=tuple(sum(v[i] for v in pts)/len(pts) for i in (0,1))
            radii=[math.hypot(v[0]-center[0],v[1]-center[1]) for v in pts]
            assert min(radii)>.02 and max(radii)>min(radii)
            # Inner radius must exceed half of outer radius; prevents tiny dummy holes.
            assert min(radii)/max(radii)>.5
    assert p.profile[-1][0]==1
    if family=="CT01":
        rt,dr=radius_slope(p,p.throat); assert dr==0 and rt==p.profile[1][1]

@pytest.mark.parametrize("kwargs",[{"height":float("nan")},{"diameter":0},{"origin":(0,0,float("inf"))},{"seed":True},{"family":"unknown"},{"provenance":"osm:fake"},{"paint":"unknown"},{"height":200,"diameter":10}])
def test_bad_specs(kwargs):
    args=dict(id="x",family="CT01",height=60,diameter=60);args.update(kwargs)
    with pytest.raises(ValueError): ComponentSpec(**args)

def test_decoder_corruption():
    s=ComponentSpec("corruption","CH01",60,6)
    b=encode(generate(canonical_plan(s),"Far"))
    for data in (b[:5],b[:-1],b+b"x",b"PCG1"+b[4:]):
        with pytest.raises(ValueError): decode(data)
