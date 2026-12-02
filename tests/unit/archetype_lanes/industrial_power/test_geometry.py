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

def test_ct01_support_contact_and_lod_error():
    from pcg.archetype_lanes.industrial_power.audit import rotational_error
    for i,(h,d) in enumerate(CASES["CT01"]):
        p=canonical_plan(ComponentSpec(f"synthetic/contact/{i}","CT01",h,d,i))
        R=p.profile[0][1]; inner=R-p.thickness; top=h*p.intake
        prev=0.
        for tier in TIERS:
            m=generate(p,tier)
            # every pier reaches the body lip and spans its radial centerline.
            for part in m.primitives:
                if not part.name.startswith("pier/"): continue
                pts={key(v.position) for tri in part.triangles for v in tri if abs(v.position[2]-top)<1e-7}
                assert len(pts)>=3
                r=math.hypot(sum(x[0] for x in pts)/len(pts),sum(x[1] for x in pts)/len(pts))
                assert inner < r < R
                assert min(math.hypot(x[0],x[1]) for x in pts)<R
                assert max(math.hypot(x[0],x[1]) for x in pts)>inner
            e=rotational_error(p,tier)["sampled_radial_error_m"]
            assert e>=prev
            prev=e
            assert rotational_error(p,tier,True)["sampled_radial_error_m"]<=e+1e-9

@pytest.mark.parametrize("family",CASES)
def test_alternate_mesh_is_distinct(family):
    h,d=CASES[family][1]
    p=canonical_plan(ComponentSpec("alternate",family,h,d,4))
    m=generate(p,"Far"); a=generate(p,"Far",alternate=True)
    assert encode(m)!=encode(a)
    assert a.triangles>m.triangles

def test_top_apertures_not_filled():
    for family,ds in CASES.items():
        h,d=ds[1]; p=canonical_plan(ComponentSpec("aperture",family,h,d,5))
        for tier in TIERS:
            m=generate(p,tier)
            for part in m.primitives:
                if not (part.name in ("body/rim","cladding/rim","shaft/rim") or
                       (part.name.startswith("flue/") and part.name.endswith("/rim"))): continue
                tris=[tri for tri in part.triangles if all(abs(v.position[2]-h)<1e-7 for v in tri)]
                pts=set(key(v.position) for tri in tris for v in tri)
                center=tuple(sum(v[i] for v in pts)/len(pts) for i in (0,1))
                def side(a,b):
                    return (b[0]-a[0])*(center[1]-a[1])-(b[1]-a[1])*(center[0]-a[0])
                for tri in tris:
                    a,b,c=(v.position for v in tri)
                    ds=[side(a,b),side(b,c),side(c,a)]
                    assert min(ds)<0<max(ds),(family,tier,part.name)

def test_structural_anchor_merging():
    from pcg.archetype_lanes.industrial_power.geometry import structural_levels
    for a,b,n,anchors in ((.1,1.,3,(.4,)),(.16,1.,4,(.4,)),(0.,.9,6,(.3,)),(0.,.9,5,(.2,))):
        ts=structural_levels(a,b,n,anchors)
        assert ts[0]==a and ts[-1]==b
        assert all(x in ts for x in anchors)
        assert min(v-u for u,v in zip(ts,ts[1:]))>1e-10
    assert structural_levels(.1,1.,3,(.4,))==[.1,.4,.7,1.] or len(structural_levels(.1,1.,3,(.4,)))==4

def test_full_cook_matrix(tmp_path,capsys):
    import json
    from pathlib import Path
    from collections import defaultdict
    from stage35.archetype_lanes.industrial_power.cook import cook
    receipt=cook(tmp_path)
    rows=receipt["records"]
    assert len(rows)==90 and len({r["file"] for r in rows})==90
    assert all(r["spec"]["provenance"]=="synthetic" for r in rows)
    # Independent decode every actual file, including alternate tiers.
    import hashlib
    for r in rows:
        blob=(tmp_path/r["file"]).read_bytes()
        assert hashlib.sha256(blob).hexdigest()==r["sha256"]
        decoded=decode(blob)
        assert sum(len(v["indices"])//3 for v in decoded.values())==r["triangles"]
        assert sum(len(v["positions"]) for v in decoded.values())==r["vertices"]
    groups=defaultdict(list)
    for r in rows:
        groups[(r["spec"]["family"],r["tier"],r["alternate"])].append(r)
    metrics=[dict(family=f,tier=t,alternate=a,triangles=[r["triangles"] for r in rr],
                  vertices=[r["vertices"] for r in rr],bytes=[r["bytes"] for r in rr],
                  surfaces=[r["surfaces"] for r in rr],sampled_error_m=[r["profile_error"]["sampled_radial_error_m"] if r["profile_error"] else None for r in rr])
             for (f,t,a),rr in sorted(groups.items())]
    with capsys.disabled():
        print("\nA07_CPU_RECEIPT "+json.dumps(dict(cases=15,files=len(rows),unique_wire_hashes=len({r["sha256"] for r in rows}),metrics=metrics),sort_keys=True))

def test_reference_structure_bays_and_crowns():
    from pcg.archetype_lanes.industrial_power.geometry import panel_levels
    for a in (.12,.16,.19):
        for count in (3,4,5,6):
            ts=panel_levels(a,.4,1.,count)
            assert len(ts)==count+1 and .4 in ts and ts[0]==a and ts[-1]==1.
            assert min(v-u for u,v in zip(ts,ts[1:]))>.07
    for family in CASES:
        h,d=CASES[family][1]
        p=canonical_plan(ComponentSpec("reference-upgrade",family,h,d,5))
        for tier in TIERS:
            m=generate(p,tier)
            names={part.name for part in m.primitives}
            if family!="CH03":
                assert {"crown/outer","crown/inner","crown/rim"}<=names
            if family.startswith("CH") and family!="CH03":
                assert {"footing/outer","footing/inner","footing/rim"}<=names
            if family=="CH03":
                assert sum(n.startswith("pedestal/") for n in names)==4
            # Keep fixture guard rather than growing the native triangle limit.
            assert m.triangles<=6000

def test_crown_contact_at_top():
    for family in ("CT01","CT02","CH01","CH02"):
        for i,(h,d) in enumerate(CASES[family]):
            p=canonical_plan(ComponentSpec(f"crown/{i}",family,h,d,i))
            for tier in TIERS:
                m=generate(p,tier)
                body_name="body" if family=="CT01" else "cladding" if family=="CT02" else "shaft"
                def radii(name):
                    top=h-.015 if name=="crown" else h
                    return [math.hypot(*v.position[:2]) for part in m.primitives if part.name==name+"/rim" for tri in part.triangles for v in tri if abs(v.position[2]-top)<1e-7]
                shell_r,collar_r=radii(body_name),radii("crown")
                assert min(shell_r)<min(collar_r)<max(shell_r)<max(collar_r)

@pytest.mark.parametrize("family",("CT01","CT02"))
def test_fill_deck_porosity_and_clear_mouth(family):
    for i,(h,d) in enumerate(CASES[family]):
        p=canonical_plan(ComponentSpec(f"fill/{i}",family,h,d,i))
        for tier,count in zip(TIERS,(16,10,5)):
            m=generate(p,tier)
            slats=[q for q in m.primitives if q.name.startswith("fill_slats/")]
            assert len(slats)==count
            intervals=[]
            for q in slats:
                pts=[v.position for tri in q.triangles for v in tri]
                assert max(z for x,y,z in pts)<h*p.intake
                assert max(math.hypot(x,y) for x,y,z in pts)<=d*.39+1e-8
                intervals.append((min(y for x,y,z in pts),max(y for x,y,z in pts)))
            assert all(b<c for (a,b),(c,d) in zip(intervals,intervals[1:]))
            assert sum(b-a for a,b in intervals)/(p.spec.diameter*.78)==pytest.approx(.76)

def test_centered_lattice_pedestals():
    for i,(h,d) in enumerate(CASES["CH03"]):
        p=canonical_plan(ComponentSpec(f"pads/{i}","CH03",h,d,i))
        for tier in TIERS:
            m=generate(p,tier)
            for j in range(4):
                def center(name):
                    pts=[v.position for q in m.primitives if q.name==name for tri in q.triangles for v in tri]
                    z0=min(x[2] for x in pts)
                    cap={x for x in pts if abs(x[2]-z0)<1e-8}
                    return tuple(sum(x[k] for x in cap)/len(cap) for k in (0,1))
                assert center(f"pedestal/{j}")==pytest.approx(center(f"shoe/{j}"),abs=1e-8)
