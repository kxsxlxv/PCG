"""Independent strict reader for the established PCG2 wire contract."""
import math
import struct

def decode(data):
    cursor=0
    def read(fmt):
        nonlocal cursor
        n=struct.calcsize(fmt)
        if cursor+n>len(data): raise ValueError("truncated PCG2")
        value=struct.unpack_from(fmt,data,cursor);cursor+=n
        return value
    magic,n=read("<4si")
    if magic!=b"PCG2" or not 0<n<=64:raise ValueError("PCG2 header")
    groups={}
    for _ in range(n):
        length,=read("<i")
        if not 0<length<=64:raise ValueError("material name length")
        mat=read(f"<{length}s")[0].decode("ascii")
        if mat in groups:raise ValueError("duplicate surface")
        nv,ni=read("<ii")
        if not 0<nv<=100000 or not 0<ni<=300000 or ni%3:raise ValueError("invalid counts")
        arrays=[read(f"<{nv*w}f") for w in (3,3,2,2)]
        if not all(math.isfinite(x) for a in arrays for x in a):raise ValueError("nonfinite")
        indices=read(f"<{ni}i")
        if min(indices)<0 or max(indices)>=nv:raise ValueError("invalid index")
        names=("positions","normals","uv0","uv1")
        rows={name:[tuple(a[i:i+w]) for i in range(0,len(a),w)] for name,a,w in zip(names,arrays,(3,3,2,2))}
        rows["indices"]=indices
        for k in range(0,ni,3):
            a,b,c=(rows["positions"][j] for j in indices[k:k+3])
            ab=tuple(y-x for x,y in zip(a,b));ac=tuple(y-x for x,y in zip(a,c))
            cross=(ab[1]*ac[2]-ab[2]*ac[1],ab[2]*ac[0]-ab[0]*ac[2],ab[0]*ac[1]-ab[1]*ac[0])
            norm=math.sqrt(sum(x*x for x in cross))
            if norm<1e-9:raise ValueError("degenerate triangle")
            for idx in indices[k:k+3]:
                normal=rows["normals"][idx]
                if abs(sum(x*x for x in normal)-1)>1e-5 or sum(x*y for x,y in zip(cross,normal))/norm<.999:raise ValueError("wrong normal")
        groups[mat]=rows
    if cursor!=len(data):raise ValueError("trailing PCG2")
    return groups
