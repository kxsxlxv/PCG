"""A01 private PCS1 opaque transport. CPU-only; coordinator #2 7295346959.

No shared reservation or compiler change. Call only with independently verified
shell-wall semantic-key -> canonical facade mapping. Refuse projection aliases
and any unsupported legacy record. No window/guard optics are serialized.
"""
import math
import struct
from hashlib import sha256
from pcg import material_grammar as mg

MARKER=-9.125
MAGIC=901125.
FAMILY={"ceramic":1,"composite":2,"plaster":3,"brick":4,"stone":5,"concrete":6}
HEADER=struct.Struct("<4sIIII")
ROW=struct.Struct("<4f")


def f32(x):
    return struct.unpack("<f",struct.pack("<f",x))[0]


def integer(x,lo,hi,label):
    if not math.isfinite(x) or x!=int(x) or not lo<=x<=hi or f32(x)!=x:
        raise ValueError(f"{label}: invalid float32 integer")
    return int(x)


def read(blob):
    if len(blob)<HEADER.size:
        raise ValueError("truncated PCS1")
    magic,w,h,n,k=HEADER.unpack_from(blob)
    if magic!=b"PCS1" or w!=256 or not 1<=h<=4096 or not 1<=k or not 4*k+3<=n<=w*h:
        raise ValueError("invalid legacy PCS1 header")
    if h!=(n+w-1)//w or len(blob)!=HEADER.size+16*w*h:
        raise ValueError("invalid legacy PCS1 size")
    rows=list(ROW.iter_unpack(blob[HEADER.size:HEADER.size+16*n]))
    if any(not math.isfinite(v) for row in rows for v in row):
        raise ValueError("nonfinite PCS1")
    if rows[-1]!=(550055.,1.,1.,0.):
        raise ValueError("unsupported singleton footer")
    if any(blob[HEADER.size+16*n:]):
        raise ValueError("nonzero PCS1 padding")
    return rows,k


def append_opaque(blob, layout, intent, bindings):
    """Produce tagged copy and exact diff audit.

    bindings: dict[int, str] verified against actual semantic-input geometry
    by the native caller; exact shell mapping, no aliases. The layout is the
    original canonical pre-LOD architecture (not tier-dependent access).
    This codec alone cannot verify a semantic key's world-space geometry.
    """
    canonical=mg.canonicalize(intent,layout,"apartments")
    rows,k=read(blob)
    footer=len(rows)-3
    facades={f.id:f for f in layout.facades}
    if set(bindings.values())!=set(facades) or len(bindings)!=len(facades):
        raise ValueError("incomplete or aliased canonical facade binding")
    actual_walls={i for i in range(k) if rows[i*4][0]==1.125}
    if set(bindings)!=actual_walls:
        raise ValueError("unsupported non-shell or unmatched wall semantic key")
    levels=tuple(f32(v) for v in layout.floor_levels)
    nf=len(levels)-1
    occupied=[]
    floors={}
    def span(start,end,kind):
        if not 4*k<=start<end<=footer:
            raise ValueError(f"invalid {kind} span")
        if any(start<b and a<end for a,b in occupied):
            raise ValueError(f"overlapping or aliased {kind} span")
        occupied.append((start,end))
    for sid,fid in sorted(bindings.items()):
        f=facades[fid]
        h0,h1,h2,h3=rows[4*sid:4*sid+4]
        if h2[2]!=-2. or h2[0]!=f32(f.length) or h3[1]!=levels[0] or h3[3]!=levels[-1]:
            raise ValueError("wall identity or extent mismatch")
        if h1[1]!=nf or h0[3]<=0:
            raise ValueError("floor count or bay spacing mismatch")
        bays=integer(h1[0],0,4096,"bay count")
        base=integer(h1[2],4*k,footer,"opening base")
        if bays:
            span(base,base+2*bays*nf,"opening")
        door=integer(h1[3],0,footer,"door pointer")
        if door:
            span(door,door+2,"door")
        if f.party and (bays or door):
            raise ValueError("party facade has apertures")
        fb=integer(h3[0],4*k,footer-1,"floor base")
        span(fb,fb+nf,"floor")
        for j in range(nf):
            if rows[fb+j]!=(levels[j],levels[j+1],0.,0.):
                raise ValueError("floor row reserved fields or interval mismatch")
            if blob[HEADER.size+16*(fb+j)+8:HEADER.size+16*(fb+j)+16]!=bytes(8):
                raise ValueError("floor row reserved bytes not zero")
        floors[sid]=fb
    if not any(not f.party for f in facades.values()):
        raise ValueError("no eligible apartment walls")
    out=list(rows[:footer])
    changed=[]
    blocks=[]
    def style(assignment):
        s=canonical["styles"][assignment["finish"]]
        if s["family"] not in FAMILY:
            raise ValueError("unsupported opaque family")
        # No optical parameter is included. Normalized values checked by mg.
        return [tuple(map(f32,(*s["linear_rgb"],s["roughness"]))),
                (float(FAMILY[s["family"]]),f32(s["condition"]),f32(s["metallic"]),0.)]
    for sid,fid in sorted(bindings.items()):
        f=facades[fid]
        if f.party:
            continue
        row=canonical["facades"][fid]
        zones=row["zones"]
        count=len(zones)
        if count>64:
            raise ValueError("zone limit")
        length=f32(f.length)
        pointer=len(out)
        integer(pointer,1,256*4096-1,"opaque pointer")
        block=[(MAGIC,float(count),float(3+3*count),length),*style(row["default"])]
        rects=[]
        for z in zones:
            a,b,c,d=rect=tuple(map(f32,z["rect"]))
            if not (0<=a<c<=length and levels[0]<=b<d<=levels[-1]):
                raise ValueError("quantized rectangle outside facade")
            if any(max(a,x)<min(c,X) and max(b,y)<min(d,Y) for x,y,X,Y in rects):
                raise ValueError("quantized overlapping zones")
            rects.append(rect)
            block.extend([rect,*style(z["assignment"])])
        if len(block)!=3+3*count:
            raise ValueError("block length")
        out.extend(block)
        for j in range(nf):
            i=floors[sid]+j
            out[i]=(*out[i][:2],MARKER,float(pointer))
            changed.append(i)
        blocks.append(dict(facade=fid,key=sid,pointer=pointer,rows=len(block),zones=count))
    end=len(out)
    for b in blocks:
        if not footer<=b["pointer"]<b["pointer"]+b["rows"]<=end:
            raise ValueError("block overlaps condition footer")
    out.extend(rows[footer:])
    n=len(out)
    h=(n+255)//256
    if h>4096:
        raise ValueError("PCS1 texture capacity")
    result=HEADER.pack(b"PCS1",256,h,n,k)+b"".join(ROW.pack(*r) for r in out)+bytes((256*h-n)*16)
    reread,newk=read(result)
    if newk!=k or reread[-3:]!=rows[-3:]:
        raise ValueError("legacy footer or key count changed")
    modified=set(changed)
    for i in range(footer):
        old=blob[HEADER.size+16*i:HEADER.size+16*(i+1)]
        new=result[HEADER.size+16*i:HEADER.size+16*(i+1)]
        if (old[:8]!=new[:8] if i in modified else old!=new):
            raise ValueError("unexpected legacy byte difference")
    if result[HEADER.size+16*(n-3):HEADER.size+16*n]!=blob[HEADER.size+16*footer:HEADER.size+16*(footer+3)]:
        raise ValueError("legacy footer bytes changed")
    return result,dict(schema="a01.private-opaque-audit.v1",intent_sha256=mg.digest(canonical),
        original_sha256=sha256(blob).hexdigest(),tagged_sha256=sha256(result).hexdigest(),
        legacy_rows=footer,changed_floor_rows=changed,blocks=blocks,
        condition_footer=end,party_skipped=sum(f.party for f in facades.values()))
