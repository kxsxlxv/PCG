"""Research authoring for actual occupied hotel sections, NOT Adapter V1.

Uses canonical metric facade planning, maps each wall to its actual shell
triangles, and records terrace access plus required physical guard boundaries.
No shared compiler, PCS1, runtime material, or glazing changes.
"""
from dataclasses import asdict,replace
import math
from shapely.geometry import Polygon,LineString
from shapely.ops import unary_union
from pcg import adler
from pcg.footprint import Footprint
from . import design,massing_probe

EPS=5e-7

def build(spec):
    probe=massing_probe.mesh(spec)
    if probe is None:return None
    level_count=spec["floors"];pitch=spec["eave_m"]/level_count
    levels=[pitch*i for i in range(level_count+1)]
    walls=probe["section_walls"]
    by_edge={(w["section"],tuple(w["start"]),tuple(w["end"])):w for w in walls}
    records=[];mapped=set()
    for section in probe["sections"]:
        name=section["id"];lo,hi=section["floors"];z,Z=section["z"]
        fp=Footprint(spec["building_id"]+":probe:"+name,section["polygon"])
        keys=[(0,i) for i in range(len(fp.exterior))]
        faces=[by_edge[name,a,b] for a,b in zip(fp.exterior,fp.exterior[1:]+fp.exterior[:1])]
        party=tuple(k for k,w in zip(keys,faces) if w["party"])
        local,front,overrides=design.plan(fp,adler.BY_ID[spec["archetype"]],hi-lo,Z-z,party,spec["seed"])
        for f,w in zip(local.facades,faces,strict=True):
            assert f.start==w["start"] and f.end==w["end"] and f.party==w["party"]
            assert math.isclose(f.length,w["length"],abs_tol=1e-8)
            row=asdict(f);row["section"]=name;row["shell_wall_id"]=w["id"]
            row["triangle_indices"]=w["triangle_indices"];row["floor_interval"]=[lo,hi]
            row["z_interval"]=[z,Z];row["profile"]=asdict(overrides[f.id])
            ops=[]
            for o in f.openings:
                # The upper block has no street-level entrance. Terrace
                # access is created below only where a real landing exists.
                if name=="upper" and o.role=="door":continue
                ops.append(asdict(replace(o,floor=o.floor+lo,z=o.z+z)))
            row["openings"]=ops
            records.append(row);mapped.add(w["id"])
    assert mapped=={w["id"] for w in walls}
    low,high=probe["sections"]
    base,upper=Polygon(low["polygon"]),Polygon(high["polygon"])
    split=high["floors"][0];z=high["z"][0]
    terraces=[Polygon(r["exterior"],r["holes"]) for r in probe["roof_regions"] if r["role"]=="terrace"]
    out=[]
    for index,g in enumerate(terraces):
        # Every exposed lower roof edge is protected, including concave
        # corners. The actual upper wall substitutes for a guard on its side.
        guards=[];wall_boundary=[]
        for ring in [g.exterior,*g.interiors]:
            pts=list(ring.coords)
            for a,b in zip(pts,pts[1:]):
                line=LineString([a,b])
                if line.length<=EPS:raise ValueError("Degenerate terrace edge")
                if upper.boundary.buffer(EPS).covers(line):
                    wall_boundary.append(line);continue
                if not base.boundary.buffer(EPS).covers(line):
                    raise ValueError("Unclassified terrace boundary")
                guards.append(dict(id=f'{spec["building_id"]}:probe:terrace:{index}:guard:{len(guards)}',
                    start=a,end=b,z=z,height=1.10,required=True,representation="guard boundary intent"))
        if not guards:raise ValueError("Terrace without exposed edge")
        covered=unary_union([*wall_boundary,*[LineString([q["start"],q["end"]]) for q in guards]])
        assert g.boundary.difference(covered.buffer(EPS)).length<1e-5
        choices=[]
        for f in records:
            if f["section"]!="upper" or f["party"]:continue
            if not g.boundary.buffer(EPS).covers(LineString([f["start"],f["end"]])):continue
            a=f["start"];b=f["end"];L=f["length"];nx,ny=f["outward"];tx,ty=(b[0]-a[0])/L,(b[1]-a[1])/L
            def pos(u,d):return (a[0]+u*tx+d*nx,a[1]+u*ty+d*ny)
            for o in f["openings"]:
                if o["floor"]!=split or o["role"]!="window" or o["width"]<.90:continue
                c=o["u"]+o["width"]*.5
                width=min(1.45,o["width"])
                half=max(.65,width*.5+.10)
                if c-half<.03 or c+half>L-.03:continue
                landing=Polygon([pos(u,d) for u,d in ((c-half,.015),(c+half,.015),(c+half,1.15),(c-half,1.15))])
                if not g.buffer(EPS).covers(landing):continue
                if any(LineString([q["start"],q["end"]]).distance(landing)<.10 for q in guards):continue
                choices.append((-landing.area,-L,f["id"],o["id"],f,o,width,landing))
        if not choices:raise ValueError("No accessible terrace landing")
        _,_,_,_,f,o,width,landing=min(choices,key=lambda x:x[:4])
        # An actual door in the first upper level, not a floating balcony
        # opening. Preserve the canonical bay center and source aperture ID.
        center=o["u"]+o["width"]*.5
        o.update(role="door",u=center-width*.5,z=z+.08,width=width,height=min(2.24,pitch-.20),access_kind="terrace")
        out.append(dict(id=f'{spec["building_id"]}:probe:terrace:{index}',region=index,
            area_m2=g.area,z=z,access_facade=f["id"],access_opening=o["id"],
            landing=list(landing.exterior.coords)[:-1],guards=guards,
            guard_length_m=sum(math.dist(q["start"],q["end"]) for q in guards),
            shell_wall_boundary_m=sum(line.length for line in wall_boundary)))
    # Assert absolute Z intervals and closed party faces, not just local floors.
    for f in records:
        if f["party"]:assert not f["openings"]
        for i,o in enumerate(f["openings"]):
            assert f["floor_interval"][0]<=o["floor"]<f["floor_interval"][1]
            assert 0<o["u"] and o["u"]+o["width"]<f["length"]
            assert levels[o["floor"]]-EPS<=o["z"]<o["z"]+o["height"]<levels[o["floor"]+1]+EPS
            for q in f["openings"][:i]:
                assert o["u"]+o["width"]<=q["u"]+EPS or q["u"]+q["width"]<=o["u"]+EPS or o["z"]+o["height"]<=q["z"]+EPS or q["z"]+q["height"]<=o["z"]+EPS
    return dict(building_id=spec["building_id"],floor_levels=levels,
                sections=probe["sections"],facades=records,terraces=out,
                shell_triangles=len(probe["triangles"]),source="occupied section architecture research; not active")
