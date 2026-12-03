"""Export A08 six base PCG2 payloads and 24 sign binding records. No SDK."""
from pathlib import Path
import argparse
import hashlib
import json
import struct
from collections import Counter
from pcg.archetype_lanes.kiosks.geometry import build, encode_pcg2, FAMILIES, TIERS, SPECS, MATERIALS
from pcg.archetype_lanes.kiosks.codec import decode
from pcg.archetype_lanes.kiosks.signs import SIGNS, mip_chain, sign_mask, SIZE
from pcg.archetype_lanes.kiosks.textures import wood, display, paint, far_glass

def sha(data):return hashlib.sha256(data).hexdigest()
def dds_rgba(mips):
    """Legacy uncompressed BGRA DDS, explicit mip chain; no compression artifacts."""
    mips=list(mips);w,h=mips[0].size
    header=[124,0x0002100f,h,w,w*4,0,len(mips)]+[0]*11
    header += [32,0x41,0,32,0x00ff0000,0x0000ff00,0x000000ff,0xff000000]
    header += [0x00401008,0,0,0,0]
    return b"DDS "+struct.pack("<31I",*header)+b"".join(im.tobytes("raw","BGRA") for im in mips)

def cook(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    sign_records=[]
    for i,text in enumerate(SIGNS):
        layers=list(mip_chain(text));file=f"sign-{i}.dds";data=dds_rgba(layers)
        (out/file).write_bytes(data);layers[0].save(out/f"sign-{i}.png")
        sign_records.append(dict(id=i,text=text,file=file,sha256=sha(data),width=SIZE[0],height=SIZE[1],mips=len(layers),bytes=len(data),bbox=sign_mask(text).getbbox()))
    materials={}
    for key,(color,rough,metal) in MATERIALS.items():
        row=dict(color=color,roughness=rough,metalness=metal)
        if key in ("k01_wood","display","glass_far") or key.startswith(("k01_","k02_")):
            im=wood() if key=="k01_wood" else display() if key=="display" else far_glass() if key=="glass_far" else paint(key)
            name=f"{key}.png";im.save(out/name)
            row.update(texture=name,texture_sha256=sha((out/name).read_bytes()))
        materials[key]=row
    base=[];records=[]
    for family in FAMILIES:
        for tier in TIERS:
            tris=build(family,tier);data=encode_pcg2(tris)
            file=f"{family}-{tier}.pcgm";(out/file).write_bytes(data)
            groups=decode((out/file).read_bytes())
            points=[p for v in groups.values() for p in v["positions"]]
            entry=dict(family=family,tier=tier,file=file,mesh_sha256=sha(data),triangles=len(tris),
                       vertices=len(points),surfaces=len(groups),bytes=len(data),
                       role_triangles=dict(sorted(Counter(t.role for t in tris).items())),
                       materials=sorted(groups),bounds=[[min(p[i] for p in points) for i in range(3)],
                                                        [max(p[i] for p in points) for i in range(3)]],
                       source="synthetic/reference-derived",seed=80211 if family=="K01" else 80212)
            assert sum(len(g["indices"])//3 for g in groups.values())==len(tris)
            base.append(entry)
            for s in sign_records:records.append(dict(entry,sign_id=s["id"],sign=s["text"],sign_sha256=s["sha256"]))
    result=dict(schema="A08-kiosks-lane-v1",binary="PCG2",scope="lane local; no PCS1 shared semantic dispatch",base=base,records=records,
                sign_textures=sign_records,materials=materials,
                sign_binding="fixed surface sign; UV unchanged; 4 shared bounded textures/materials, not per-instance",
                texture_color_space="albedo sRGB; sign alpha linear coverage",glyph_source="Liberation Sans Bold (OFL 1.1), original TTF not distributed")
    (out/"manifest.json").write_text(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2),encoding="utf8")
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("output",type=Path)
    r=cook(p.parse_args().output)
    print("A08_CPU_EXPORT",len(r["base"]),len(r["records"]))
    for q in r["base"]:print(q["family"],q["tier"],q["triangles"],q["surfaces"],q["mesh_sha256"])
