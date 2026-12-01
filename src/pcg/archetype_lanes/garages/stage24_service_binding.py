"""Private A05 Stage24 class5 service ceiling record transport.

Consumes existing local PCG2 arrays and pointer-free parking PCS1 rows.
Preserves positions, normals, metric UVs, indices, prior keys and footer.
No change to the shared compiler/renderer ABI. Caller owns repacking.
"""
import hashlib
import numpy as np
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

def bind_service_ceiling(p,n,uv,layout,ind,table,k,plan,tier):
    if tier not in (0,1,2):raise ValueError("invalid tier")
    p,n,uv,layout,ind,table=map(np.asarray,(p,n,uv,layout,ind,table))
    if (p.ndim!=2 or p.shape[1]!=3 or n.shape!=p.shape or
        uv.shape!=(len(p),2) or layout.shape!=uv.shape or ind.ndim!=1 or
        ind.dtype.kind not in "iu" or len(ind)%3 or len(ind)==0 or
        ind.min()<0 or ind.max()>=len(p) or table.shape!=(4*k+3,4) or k<1):
        raise ValueError("invalid local parking mesh/table")
    if not all(np.isfinite(a).all() for a in (p,n,uv,layout,table)):
        raise ValueError("nonfinite data")
    if (not np.all(layout==np.floor(layout)) or np.any(layout[:,0]<0)
        or np.any(layout[:,0]>=k) or np.any(layout[:,1]!=0)
        or not np.array_equal(table[-3:],[[-1,-1,-1,0],[0,0,0,0],[550055,1,1,0]])
        or not np.all(table[:4*k:4,0]==5.) or not np.all(table[1:4*k:4,3]==505.)
        or not np.all(table[1:4*k:4,2]==tier)):
        raise ValueError("not selected parking class5 ABI")
    if np.any((table[1:4*k:4,1]<1)|(table[1:4*k:4,1]>5)):
        raise ValueError("unexpected base role")
    if len(set(plan["levels"]))!=len(plan["levels"]) or not plan["levels"]:
        raise ValueError("invalid levels")
    tri=ind.reshape(-1,3);l=layout.copy()
    # Existing selected parking uses independent triangle vertices. Explicitly
    # reject sharing between different semantic faces rather than mutate UVs.
    if len(np.unique(ind))!=len(ind):raise ValueError("shared indices require explicit split")
    keys=layout[tri,0].astype(int)
    if np.any(keys!=keys[:,:1]):raise ValueError("mixed semantic triangle")
    selected=set();new=[];report=[]
    for level,z in enumerate(plan["levels"]):
        fixtures=[f for f in plan["fixtures"] if f["level"]==level]
        if len(fixtures)!=4 or len({f["id"] for f in fixtures})!=4 or any(
            f["ceiling_z"]!=z or f["kind"]!="opaque_service_luminaire" or f["night_profile"]!=7
            or f["half_extent"]!=[.60,.11] for f in fixtures):
            raise ValueError("invalid service fixture records")
        ceiling=(np.abs(p[tri,2]-z)<2e-6).all(axis=1)&(n[tri,2]<-.999).all(axis=1)
        roles=table[4*keys[:,0]+1,1]
        ids=np.flatnonzero(ceiling&np.isin(roles,[2.,3.]))
        if not len(ids) or set(ids)&selected:raise ValueError("missing/aliased ceiling")
        ii=tri[ids]
        if not np.allclose(uv[ii],p[ii,:2],atol=2e-6,rtol=0):
            raise ValueError("fixture requires local metric XY UV")
        support=unary_union([Polygon(p[t,:2]) for t in ii])
        for f in fixtures:
            x,y=f["center"];hx,hy=f["half_extent"]
            if not support.buffer(1e-6).covers(box(x-hx,y-hy,x+hx,y+hy)):
                raise ValueError("fixture unsupported on serialized ceiling")
        centers=np.asarray([f["center"] for f in fixtures],dtype="<f4")
        seed=int.from_bytes(hashlib.sha256(fixtures[0]["id"].encode()).digest()[:4],"little")%4093
        # Separate ceiling role, no ordinary glass or pointers. The four
        # center pairs are inline fixed data, invariant under LUT relocation.
        header=np.asarray([[5.,1.,seed,table[4*keys[ids[0],0],3]],
             [1.,6.,tier,505.],centers[:2].reshape(4),centers[2:].reshape(4)],dtype="<f4")
        sid=k+len(new);new.append(header);l[ii.ravel(),0]=sid;selected.update(map(int,ids))
        report.append(dict(level=level,ceiling_z=z,key=sid,triangles=len(ids),
                           fixtures=[f["id"] for f in fixtures],centers=centers.tolist()))
    if len(plan["fixtures"])!=4*len(report) or len({f["id"] for f in plan["fixtures"]})!=len(plan["fixtures"]):
        raise ValueError("fixture count or identity mismatch")
    result=np.concatenate((table[:4*k],*new,table[-3:])).astype("<f4")
    mask=np.zeros(len(p),dtype=bool)
    mask[tri[sorted(selected)].ravel()]=True
    if not np.array_equal(l[~mask],layout[~mask]) or not np.array_equal(l[:,1],layout[:,1]):
        raise ValueError("unrelated layout changed")
    return l,result,dict(keys_before=k,keys_after=k+len(new),triangles=len(tri),
        rekeyed_triangles=len(selected),fixture_count=len(plan["fixtures"]),ceilings=report,
        added_triangles=0,actual_light_sources=False,profile=7)
