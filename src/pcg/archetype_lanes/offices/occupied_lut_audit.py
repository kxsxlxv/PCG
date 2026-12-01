"""Independent PCS1 readback for private occupied office shells.

No new record fields, no private markers. The shared compiler is invoked
unchanged. This read-only audit checks emitted records against section-local
metric apertures on global floors and rejects malformed/cross-role pointers.
"""
import hashlib
import math
import struct
import numpy as np
from pcg._grammar_bays import window_offsets

def check_lut(blob,recipe,report):
    if len(blob)<20:raise ValueError("Truncated PCS1")
    magic,w,h,n,k=struct.unpack_from("<4sIIII",blob)
    if magic!=b"PCS1" or w!=256 or not 0<h<=4096 or not 4*k+3<=n<=w*h:
        raise ValueError("Invalid PCS1 dimensions")
    if len(blob)!=20+w*h*16 or k!=len(recipe["keys"]) or k!=report["semantic_keys"]:
        raise ValueError("PCS1 size or key count drift")
    a=np.frombuffer(blob,dtype="<f4",offset=20).reshape(-1,4)
    if not np.isfinite(a).all() or a[n-1].tolist()!=[550055.,1.,1.,0.] or np.any(a[n:]!=0):
        raise ValueError("Invalid footer, padding or nonfinite semantic value")
    floor_levels=recipe["plan"]["architecture"]["floor_levels"]
    nf=len(floor_levels)-1
    faces={f["id"].replace(":facade:",":wall:"):f for f in recipe["plan"]["architecture"]["facades"]}
    def exact(x):
        if float(x)!=int(x):raise ValueError("Noninteger PCS1 pointer/count")
        return int(x)
    def span(ptr,count):
        ptr=exact(ptr)
        if count<0 or not 4*k<=ptr<=n-3-count:raise ValueError("PCS1 pointer escapes payload")
        return ptr
    def close(x,y):
        return math.isclose(float(x),float(y),rel_tol=2e-6,abs_tol=1e-5)
    def opening(at,o):
        role=3 if o["role"]=="door" else 1
        wanted=np.array([o["u"],o["z"],o["u"]+o["width"],o["z"]+o["height"]],dtype="<f4")
        if not np.array_equal(a[at],wanted) or a[at+1,0]!=role:
            raise ValueError("Aperture record drift")
        if exact(a[at+1,1])<=0 or exact(a[at+1,2])<0 or not 0<=exact(a[at+1,3])<=255:
            raise ValueError("Invalid original room/window metadata")
    seen=set();opening_count=0;roof_count=0
    for i,(mid,role,_) in enumerate(recipe["keys"]):
        h0,h1,h2,h3=a[4*i:4*i+4]
        if role=="base":
            if h0[0]!=5.:raise ValueError("Unexpected base role")
            continue
        if role=="roof":
            if h0[0]!=3. or h1[3]<.99999:
                raise ValueError("Expected direct flat roof role")
            # Matrix is orthonormal in XY for a direct metric roof.
            m=np.array([h0[1:3],h1[:2]],dtype=float)
            if not np.allclose(m@m.T,np.eye(2),atol=2e-5,rtol=0):
                raise ValueError("Roof metric mapping drift")
            ptr=exact(h3[3])
            if ptr:
                ptr=span(ptr,3)
                count=exact(a[ptr+2,0])
                if not 0<=count<=32:raise ValueError("Roof composition count")
                span(ptr,3+2*count)
            roof_count+=1
            continue
        if role in ("canopy","piers","parapet","equipment","coping","slab","belt"):
            if h0[0]!=5. or h0[1] not in (1.,2.,3.,4.,5.):raise ValueError("Unexpected opaque detail header")
            if np.any(h1[1:]!=0) or np.any(h2!=0) or np.any(h3!=0):raise ValueError("Unexpected detail pointer")
            continue
        if role!="wall" or mid not in faces or mid in seen:raise ValueError("Wall key coverage")
        seen.add(mid);face=faces[mid]
        if face["party"] or h0[0]!=1.125 or h2[2]!=0.:
            raise ValueError("Unexpected office role or private marker")
        bays,rows,start,door=map(exact,h1)
        if not 0<=bays<=4096 or rows!=nf:raise ValueError("Floor/bay count drift")
        profile=face["profile"]
        centers=window_offsets(face["length"],profile["window_width"],profile["spacing"],profile["margin"])
        if bays!=len(centers) or not close(h2[0],face["length"]) or not close(h0[3],profile["spacing"]):
            raise ValueError("Metric wall layout drift")
        if bays and not close(h0[2],centers[0]):raise ValueError("Bay origin drift")
        f=span(h3[0],nf)
        expected_levels=np.asarray(list(zip(floor_levels,floor_levels[1:])),dtype="<f4")
        if not np.array_equal(a[f:f+nf,:2],expected_levels) or np.any(a[f:f+nf,2:]!=0):
            raise ValueError("Global floor records or reserved fields drift")
        base=span(start,2*bays*nf)
        cells={}
        ground_door=None
        first,last=face["global_floor_interval"]
        for o in face["openings"]:
            if not first<=o["floor"]<last:raise ValueError("Opening outside occupied floors")
            if o["role"]=="door":
                if first!=0 or o["floor"]!=0 or ground_door is not None:raise ValueError("Unsupported access")
                ground_door=o;continue
            if not bays:raise ValueError("Window on empty bay table")
            bay=round((o["u"]+o["width"]*.5-centers[0])/profile["spacing"])
            cell=(o["floor"],bay)
            if not 0<=bay<bays or cell in cells:raise ValueError("Duplicate aperture cell")
            cells[cell]=o
        if bool(door)!=bool(ground_door):raise ValueError("Ground entrance pointer drift")
        if door:opening(span(door,2),ground_door);opening_count+=1
        for floor in range(nf):
            for bay in range(bays):
                at=base+2*(floor*bays+bay)
                o=cells.get((floor,bay))
                if o:opening(at,o);opening_count+=1
                elif np.any(a[at:at+2]!=0):raise ValueError("Unexpected opening in blank/unsupported cell")
    if seen!=set(faces) or report["wall_keys"]!=report["facades"]!=len(seen):
        raise ValueError("Unmapped section walls")
    if report["wall_keys"]!=len(seen) or report["facades"]!=len(seen):
        raise ValueError("Shared semantic wall coverage drift")
    if opening_count!=report["opening_count"] or roof_count!=report["roof_metric_keys"] or report["roof_metric_skipped"]:
        raise ValueError("Shared semantic oracle count drift")
    return dict(semantic_sha256=hashlib.sha256(blob).hexdigest(),texels=n,semantic_keys=k,
                wall_keys=len(seen),roof_keys=roof_count,openings=opening_count,
                oracle_samples=report["oracle_samples"],opening_guard_samples=report["opening_guard_samples"])
