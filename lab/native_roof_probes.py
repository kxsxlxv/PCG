"""Two additional complex hip-roof shell probes. No accessory placement claim.
Optional py_straight_skeleton 0.1.0; canonical flat wall/base are unchanged.
Roof faces are triangulated by constrained Delaunay and welded to the eave.
"""
from pathlib import Path
import argparse, json, math, sys
import numpy as np
import trimesh
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"src"))
from pcg.footprint import Footprint
from pcg.massing import _flat, _assemble
from py_straight_skeleton import compute_skeleton

def solve(f,eave,rise):
    flat=_flat(f,eave);verts=list(flat.vertices)
    specs=[(s.id.removeprefix(f.building_id+":"),s.role,s.vertices) for s in flat.surfaces if s.role!="roof"]
    sk=compute_skeleton(list(f.exterior),[list(h) for h in f.holes])
    tmax=max(n.time for n in sk.nodes)
    assert tmax>1e-8
    boundary={p:i for i,p in enumerate(verts) if abs(p[2]-eave)<1e-8}
    nodeids=[]
    for n in sk.nodes:
        pos=n.position
        p=(float(pos.x),float(pos.y),float(eave+rise*n.time/tmax))
        matches=[i for i,q in enumerate(verts) if math.dist(p,q)<1e-7]
        assert len(matches)<=1
        if n.time<1e-8:assert matches and verts[matches[0]] in boundary,("unwelded eave",p)
        if matches:i=matches[0]
        else:i=len(verts);verts.append(p)
        nodeids.append(i)
    for face,seq in enumerate(sk.get_faces()):
        ids=[nodeids[i] for i in seq]
        if ids[0]==ids[-1]:ids.pop()
        assert len(ids)>=3 and len(set(ids))==len(ids)
        xy={verts[i][:2]:i for i in ids}
        poly=Polygon(list(xy))
        assert poly.is_valid and poly.area>1e-8
        tris=list(constrained_delaunay_triangles(poly).geoms)
        assert abs(sum(t.area for t in tris)-poly.area)<1e-7
        for j,t in enumerate(tris):
            points=list(t.exterior.coords)[:-1]
            if not t.exterior.is_ccw:points.reverse()
            idx=tuple(xy[p] for p in points)
            specs.append((f"roof:{face}:{j}","roof",idx))
    shell=_assemble(f.building_id,verts,specs,hip=True)
    v=np.asarray(shell.vertices,float)
    faces=[ids for _,ids in shell.triangles()]
    mesh=trimesh.Trimesh(vertices=v,faces=faces,process=False)
    assert mesh.is_watertight and mesh.is_winding_consistent and mesh.volume>0
    assert np.min(mesh.area_faces)>1e-9
    roof=[s for s in shell.surfaces if s.role=="roof"]
    assert roof and abs(v[:,2].max()-(eave+rise))<1e-7
    polys=[Polygon(v[list(s.vertices),:2]) for s in roof]
    union=unary_union(polys);host=f.polygon()
    overlap=sum(p.area for p in polys)-union.area
    delta=host.symmetric_difference(union).area
    assert delta<1e-7 and abs(overlap)<1e-7
    slopes=[]
    for s in roof:
        t=v[list(s.vertices)];n=np.cross(t[1]-t[0],t[2]-t[0]);n/=np.linalg.norm(n)
        assert n[2]>0 and n[2]<1-1e-8
        slopes.append(math.degrees(math.acos(n[2])))
    assert max(slopes)-min(slopes)<1e-4
    for s in flat.surfaces:
        if s.role!="roof":
            assert next(q for q in shell.surfaces if q.id==s.id)==s
    # Eave edges are shared by roof and wall and retain original z.
    eaves=[e for e in shell.edges if e.role=="eave"]
    assert len(eaves)==len(f.exterior)+sum(map(len,f.holes))
    assert all(abs(v[i,2]-eave)<1e-8 for e in eaves for i in e.vertices)
    return shell,dict(triangles=len(faces),roof_triangles=len(roof),vertices=len(verts),eave_edges=len(eaves),
                      footprint_area_m2=host.area,coverage_delta_m2=delta,overlap_m2=overlap,
                      eave_m=eave,top_m=eave+rise,roof_pitch_deg=slopes[0],watertight=True,winding=True)

def run(out):
    out.mkdir(parents=True,exist_ok=False)
    fixtures=[
      ("concave_hip",[(0,0),(18,0),(18,8),(10,8),(10,15),(0,15)],[]),
      ("courtyard_hip",[(0,0),(30,0),(30,24),(0,24)], [[(7,6),(7,17),(21,17),(21,6)]])]
    reports=[]
    for name,outer,holes in fixtures:
        f=Footprint("roof-probe:"+name,outer,holes)
        shell,report=solve(f,9.,3.)
        parts=[]
        for sid,ids in shell.triangles():
            s=next(s for s in shell.surfaces if s.id==sid)
            tri=np.asarray(shell.vertices)[list(ids)]
            n=np.cross(tri[1]-tri[0],tri[2]-tri[0]);n/=np.linalg.norm(n)
            tangent=np.cross([0.,0.,1.],n)
            if np.linalg.norm(tangent)<1e-8:tangent=np.array([1.,0.,0.])
            tangent/=np.linalg.norm(tangent);bitangent=np.cross(n,tangent)
            uv=np.c_[tri@tangent,tri@bitangent]
            parts.append(dict(module=sid,kind="shell",role=s.role,family="roof" if s.role=="roof" else "concrete_panel",
                              primary=True,triangles=[tri.tolist()],uv=[uv.tolist()]))
        data=dict(id=name,near=report["triangles"],lite=report["triangles"],parts=parts,modules=[],
                  pairs={},balcony_stacks=None,architecture={"facades":[]},camera_outward=[0.,-1.])
        (out/(name+".json")).write_text(json.dumps(data,sort_keys=True,allow_nan=False),encoding="utf-8")
        reports.append(dict(id=name,**report))
    (out/"report.json").write_text(json.dumps(dict(schema="pcg.complex-hip-probes.v1",cases=reports,scope="shell only"),indent=2),encoding="utf-8")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);run(p.parse_args().out)
