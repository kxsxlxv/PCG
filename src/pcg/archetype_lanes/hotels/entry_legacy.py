"""Exact archived legacy PCG2 replay for the bounded A02 R2 pilot.

Blender face traversal and float32 normals are archived facts, not derivable
from the semantic recipe's per-part grouping. Capture the original ordered
triangle/key/material and normal stream, validate against every recipe
triangle, and reserialize byte-for-byte before allowing a single-key edit.
No conversion of kind, role, material routing, keys or topology.
"""
import hashlib,struct
from collections import defaultdict
import numpy as np
from . import occupied_export as binary

EPS=2e-5

def require(ok,why):
    if not ok:raise ValueError(why)

def decode(blob):
    off=0
    def take(n):
        nonlocal off
        require(n>=0 and off+n<=len(blob),"truncated legacy PCG2")
        data=blob[off:off+n];off+=n;return data
    def unpack(fmt):return struct.unpack(fmt,take(struct.calcsize(fmt)))
    def arr(dtype,n):
        require(0<=n<=100000,"legacy array size")
        return np.frombuffer(take(np.dtype(dtype).itemsize*n),dtype=dtype).copy()
    magic,n=unpack("<4si");require(magic==b"PCG2" and 0<n<=32,"legacy PCG2 header")
    rows=[];names=set()
    for _ in range(n):
        size,=unpack("<i");require(0<size<=32,"material name length")
        name=take(size).decode("ascii");require(name not in names,"duplicate material");names.add(name)
        vc,ic=unpack("<ii");require(0<vc==ic<=6600 and ic%3==0,"legacy unindexed triangle layout")
        p,no,uv,keys=[arr("<f4",vc*d).reshape(vc,d) for d in (3,3,2,2)]
        ix=arr("<i4",ic)
        require(np.array_equal(ix,np.arange(vc)) and np.isfinite(np.c_[p,no,uv,keys]).all(),"legacy finite/index layout")
        require(np.all(keys==np.floor(keys)) and np.all(keys[:,1]==0),"legacy layout ABI")
        rows.append((name,p,no,uv,keys,ix))
    require(off==len(blob) and [r[0] for r in rows]==sorted(names),"legacy trailing bytes or material order")
    return rows

def encode(rows):
    out=bytearray(struct.pack("<4si",b"PCG2",len(rows)))
    for name,p,no,uv,keys,ix in rows:
        s=name.encode("ascii")
        out+=struct.pack("<i",len(s))+s+struct.pack("<ii",len(p),len(ix))
        for a in (p,no,uv,keys):out+=np.asarray(a,dtype="<f4").tobytes()
        out+=np.asarray(ix,dtype="<i4").tobytes()
    return bytes(out)

def _parts(recipe):
    keys=[tuple(k) for k in recipe["keys"]]
    require(len(keys)==len(set(keys)),"duplicate recipe keys")
    parts={}
    for p in recipe["plan"]["parts"]:
        key=(p["module"],p["role"],-1)
        require(key in keys,"unbound recipe part")
        i=keys.index(key);require(i not in parts,"duplicate part")
        require(len(p["triangles"])==len(p["uv"])>0,"invalid part UV roster")
        parts[i]=p
    require(set(parts)==set(range(len(keys))),"incomplete recipe coverage")
    return parts

def audit(blob,recipe):
    rows=decode(blob);parts=_parts(recipe);seen=defaultdict(list);mat_by_key={}
    for material,p,no,uv,keys,ix in rows:
        for j in range(0,len(ix),3):
            key=int(keys[j,0]);require(key in parts and np.all(keys[j:j+3]==[key,0]),"mixed key")
            part=parts[key];at=len(seen[key]);require(at<len(part["triangles"]),"extra triangle")
            require(np.array_equal(p[j:j+3],np.asarray(part["triangles"][at],dtype="<f4")) and
                    np.array_equal(uv[j:j+3],np.asarray(part["uv"][at],dtype="<f4")),"legacy position/UV mismatch")
            n=binary.normal(p[j:j+3])
            require(np.max(np.abs(no[j:j+3]-n))<EPS,"legacy archived normal mismatch")
            require(mat_by_key.setdefault(key,material)==material,"legacy multi-material key")
            seen[key].append((material,j))
    require(set(seen)==set(parts) and all(len(seen[k])==len(parts[k]["triangles"]) for k in parts),"missing legacy recipe triangle")
    # Prove complete stream reconstruction from validated recipe and captured
    # order/normals/material assignments. The original source SHA pins these.
    rebuilt=[]
    for material,p,no,uv,keys,ix in rows:
        pp=np.empty_like(p);uu=np.empty_like(uv)
        for key,slots in seen.items():
            for at,(m,j) in enumerate(slots):
                if m!=material:continue
                pp[j:j+3]=parts[key]["triangles"][at];uu[j:j+3]=parts[key]["uv"][at]
        rebuilt.append((material,pp,no,uu,keys,ix))
    require(encode(rebuilt)==blob,"legacy byte-exact reconstruction failed")
    return rows,parts,seen,mat_by_key

def replay(blob,original,candidate,module):
    rows,parts,seen,materials=audit(blob,original)
    after=_parts(candidate)
    require(original["keys"]==candidate["keys"] and original["plan"]["architecture"]==candidate["plan"]["architecture"],"protected legacy keys/architecture")
    keys=[i for i,p in parts.items() if p["module"]==module and p["role"]=="porte_cochere"]
    require(len(keys)==1,"legacy changed key identity");key=keys[0]
    p,q=parts[key],after[key]
    require(p["kind"]==q["kind"]=="detail" and p["family"]==q["family"]=="concrete" and materials[key]=="concrete" and
            "surface_material" not in p and "surface_material" not in q,"legacy canopy schema/material")
    require(all(parts[i]==after[i] for i in parts if i!=key),"legacy protected part drift")
    require({k:v for k,v in p.items() if k not in ("triangles","uv")}==
            {k:v for k,v in q.items() if k not in ("triangles","uv")} and len(p["triangles"])==len(q["triangles"])==12,
            "legacy role/topology drift")
    for x in (p,q):
        binary.manifold(x["triangles"])
        binary.manifold(np.asarray(x["triangles"],dtype="<f4").astype(float).tolist())
    shell=[tri for p0 in parts.values() if p0["kind"]=="shell" for tri in p0["triangles"]]
    volume=binary.manifold(np.asarray(shell,dtype="<f4").astype(float).tolist())
    out=[]
    for material,pos,no,uv,k,ix in rows:
        pp=pos.copy();uu=uv.copy()
        for at,(m,j) in enumerate(seen[key]):
            if m!=material:continue
            pp[j:j+3]=q["triangles"][at];uu[j:j+3]=q["uv"][at]
            require(np.max(np.abs(no[j:j+3]-binary.normal(pp[j:j+3])))<EPS,"legacy planar normal changed")
        out.append((material,pp,no,uu,k,ix))
    result=encode(out)
    require(len(result)==len(blob) and result!=blob,"legacy no-op or size drift")
    newrows,_,_,newmaterials=audit(result,candidate)
    require(materials==newmaterials,"legacy material reassignment")
    for a,b in zip(rows,newrows,strict=True):
        require(a[0]==b[0] and np.array_equal(a[2],b[2]) and np.array_equal(a[4],b[4]) and np.array_equal(a[5],b[5]),"legacy normal/key/index drift")
        protected=a[4][:,0]!=key
        require(np.array_equal(a[1][protected],b[1][protected]) and np.array_equal(a[3][protected],b[3][protected]),"legacy protected positions/UV drift")
    rr=dict(triangles=sum(len(row[-1])//3 for row in rows),surfaces=len(rows),semantic_keys=len(parts),
        quantized_shell_volume_m3=volume,sha256=hashlib.sha256(result).hexdigest(),
        source_sha256=hashlib.sha256(blob).hexdigest(),changed_key=key,
        exact_archived_reconstruction=True,unchanged_normals=True)
    return result,rr
