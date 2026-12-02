"""Local PCG2 encoder + independently structured strict wire reader.
The UV1 key is local surface index, not a PCS1 claim. No global ABI changes.
"""
import math
import struct
from .geometry import Mesh

def encode(mesh:Mesh)->bytes:
    chunks=[struct.pack("<4si",b"PCG2",len(mesh.roles))]
    for key,role in enumerate(mesh.roles):
        vertices=[]; indices=[]; lookup={}
        for p in mesh.primitives:
            if p.role!=role: continue
            for tri in p.triangles:
                for v in tri:
                    # deduplicate exact *wire* vertices (float32)
                    data=struct.pack("<10f",*v.position,*v.normal,*v.uv,float(key),0.)
                    if data not in lookup:
                        lookup[data]=len(vertices)
                        vertices.append(struct.unpack("<10f",data))
                    indices.append(lookup[data])
        name=role.encode("ascii")
        chunks.append(struct.pack("<i",len(name))+name+struct.pack("<ii",len(vertices),len(indices)))
        for offset,width in ((0,3),(3,3),(6,2),(8,2)):
            chunks.append(struct.pack("<%df"%(width*len(vertices)),*(x for v in vertices for x in v[offset:offset+width])))
        chunks.append(struct.pack("<%di"%len(indices),*indices))
    return b"".join(chunks)

def decode(data:bytes):
    # Independent cursor parser: fixed-size sections, no reuse of encoder vertex layout.
    cursor=0
    def take(fmt):
        nonlocal cursor
        size=struct.calcsize(fmt)
        if cursor+size>len(data): raise ValueError("truncated")
        r=struct.unpack_from(fmt,data,cursor); cursor+=size
        return r
    magic,count=take("<4si")
    if magic!=b"PCG2" or not 1<=count<=64: raise ValueError("header")
    rows={}
    for key in range(count):
        length,=take("<i")
        if not 1<=length<=255 or cursor+length>len(data): raise ValueError("name length")
        name=data[cursor:cursor+length].decode("ascii");cursor+=length
        if name in rows or not name.startswith("a07_ind_"): raise ValueError("role")
        vc,ic=take("<ii")
        if not 3<=vc<=1_000_000 or not 3<=ic<=3_000_000 or ic%3: raise ValueError("counts")
        pos=[take("<fff") for _ in range(vc)]
        normals=[take("<fff") for _ in range(vc)]
        uv=[take("<ff") for _ in range(vc)]
        layout=[take("<ff") for _ in range(vc)]
        inds=take("<%di"%ic)
        if any(not math.isfinite(x) for seq in (pos,normals,uv,layout) for v in seq for x in v): raise ValueError("nonfinite")
        if any(abs(sum(x*x for x in v)-1)>2e-5 for v in normals): raise ValueError("normal")
        if any(v!=(float(key),0.) for v in layout): raise ValueError("local layout key")
        if any(i<0 or i>=vc for i in inds): raise ValueError("index")
        for a,b,c in zip(inds[::3],inds[1::3],inds[2::3]):
            if len({a,b,c})!=3: raise ValueError("degenerate index")
            A,B,C=pos[a],pos[b],pos[c]
            u=tuple(B[j]-A[j] for j in range(3)); v=tuple(C[j]-A[j] for j in range(3))
            normal=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
            if sum(x*x for x in normal)<=1e-16: raise ValueError("degenerate wire triangle")
            if any(sum(x*y for x,y in zip(normal,normals[k]))<=0 for k in (a,b,c)):
                raise ValueError("wire normal orientation")
            a0,b0,c0=uv[a],uv[b],uv[c]
            area=(b0[0]-a0[0])*(c0[1]-a0[1])-(b0[1]-a0[1])*(c0[0]-a0[0])
            if abs(area)<=1e-12: raise ValueError("degenerate wire UV")
        rows[name]={"positions":pos,"normals":normals,"uv":uv,"layout":layout,"indices":inds}
    if cursor!=len(data): raise ValueError("trailing bytes")
    return rows
