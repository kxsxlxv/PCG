"""A01 V7.1 opt-in relief emission; original V7 recipe is not activated here."""
import hashlib
import math
import numpy as np
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from .occupied_export import canonical,tier_recipe,encode,roundtrip,manifold,normal,require,TIERS
from .occupied_relief import design,allocate

def solid(row):
    # A closed prism with metric UVs. CCW base ring is reoriented for outward
    # normals; each face has an independent orthonormal metric UV frame.
    ring=list(orient(Polygon(row["polygon"]),sign=1.).exterior.coords)[:-1]
    require(len(ring)==4,"nonrectangular relief")
    v=np.asarray([(*p,z) for z in (row["z"],row["Z"]) for p in ring],dtype="<f4").astype(float)
    indices=[(0,2,1),(0,3,2),(4,5,6),(4,6,7)]
    for i in range(4):
        j=(i+1)%4
        indices.extend([(i,j,j+4),(i,j+4,i+4)])
    tris=[v[list(ix)] for ix in indices]
    vol=manifold(tris)
    expected=Polygon(ring).area*(row["Z"]-row["z"])
    require(math.isclose(vol,expected,rel_tol=1e-4,abs_tol=1e-6),"float32 relief volume")
    uv=[]
    for tri in tris:
        n=normal(tri)
        if abs(n[2])>.9:tc=tri[:,:2]
        else:
            t=np.array([-n[1],n[0]])
            tc=np.column_stack((tri[:,:2]@t,tri[:,2]))
        uv.append(tc.tolist())
    return dict(module=row["id"],role="trim",kind="opaque_relief_solid",family="painted_trim",
                triangles=[t.tolist() for t in tris],uv=uv,host=row["facade"],
                assembly=row["assembly"])

def recipes(spec,baseline=None):
    c=canonical(spec)
    study=design(spec,c);lod=allocate(study)
    # Generate independent complete candidate meshes. No projection aliases,
    # no change to wall/roof/opening records, no new material or ABI.
    result={}
    for tier in TIERS:
        r=tier_recipe(spec,c,tier,baseline)
        original=encode(r)[0]
        parts=[solid(row) for key in lod[tier]["groups"] for row in study["groups"][key]]
        r["plan"]["parts"].extend(parts)
        r["keys"]=sorted(tuple(k) for k in r["keys"]+[(p["module"],p["role"],-1) for p in parts])
        require(len(r["keys"])==len(set(r["keys"])),"relief key alias")
        blob,_=encode(r);audit=roundtrip(blob,r)
        require(audit["triangles"]==lod[tier]["triangles"],"actual relief cost")
        if tier=="Far":require(blob==original,"Far byte identity")
        result[tier]=dict(recipe=r,blob=blob,audit=audit,allocation=lod[tier],
                          original_sha256=hashlib.sha256(original).hexdigest())
    require(result["Near"]["audit"]["triangles"]>=result["Lite"]["audit"]["triangles"]>result["Far"]["audit"]["triangles"],"LOD ordering")
    return result
