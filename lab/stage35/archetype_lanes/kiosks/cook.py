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
from pcg.archetype_lanes.kiosks.sign_mesh import mesh as extruded_sign
from pcg.archetype_lanes.kiosks.textures import wood, display, paint, far_glass
from pcg.archetype_lanes.kiosks.roof_finish import bake as bake_roof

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
    sign_meshes=[]
    for i,text in enumerate(SIGNS):
        tris=extruded_sign(text);data=encode_pcg2(tris);file=f"letters-{i}.pcgm"
        (out/file).write_bytes(data);groups=decode(data)
        points=[p for v in groups.values() for p in v["positions"]]
        sign_meshes.append(dict(id=i,text=text,file=file,mesh_sha256=sha(data),triangles=len(tris),
            vertices=len(points),surfaces=len(groups),bounds=[[min(p[a] for p in points) for a in range(3)],
            [max(p[a] for p in points) for a in range(3)]]))
    materials={}
    for key,(color,rough,metal) in MATERIALS.items():
        row=dict(color=color,roughness=rough,metalness=metal)
        # Linear HDR emissive strengths, controlled by day/dusk in owned native fixture.
        row["emission_day"],row["emission_dusk"]={"lamp":(.18,2.5),"display":(.035,.6),
            "glass_far":(.025,.45),"sign_face":(.06,1.8),"sign":(.06,1.8)}.get(key,(0.,0.))
        if key in ("k01_roof","k02_roof"):
            im,surface=bake_roof(key[:3].upper())
            name=f"{key}.png";im.save(out/name)
            data=f"{key}-surface.png";surface.save(out/data)
            row.update(texture=name,texture_sha256=sha((out/name).read_bytes()),
                       surface=data,surface_sha256=sha((out/data).read_bytes()),
                       surface_encoding="linear RGB signed tangent normal; A linear roughness")
        elif key in ("k01_wood","display","glass_far") or key.startswith(("k01_","k02_")):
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
            for s in sign_records:
                separate=tier!="Far";g=sign_meshes[s["id"]]
                combined=len(tris)+(g["triangles"] if separate else 0)
                assert combined<=3000
                records.append(dict(entry,sign_id=s["id"],sign=s["text"],sign_sha256=s["sha256"],
                    sign_mesh_sha256=g["mesh_sha256"] if separate else None,
                    sign_translation=[0,SPECS[family].sign_y,SPECS[family].sign_z] if separate else None,
                    combined_triangles=combined))
    result=dict(schema="A08-kiosks-lane-v2",binary="PCG2",scope="lane local; no PCS1 shared semantic dispatch",base=base,records=records,
                sign_textures=sign_records,sign_meshes=sign_meshes,materials=materials,
                sign_binding="four shared extruded letter assets Near/Lite; four unchanged alpha DDS Far; fixed family translation, no per-label body change",
                texture_color_space="albedo sRGB; sign alpha linear coverage; roof normal RGB + roughness A all linear",glyph_source="Liberation Sans Bold (OFL 1.1), original TTF not distributed")
    (out/"manifest.json").write_text(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2),encoding="utf8")
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("output",type=Path)
    r=cook(p.parse_args().output)
    print("A08_CPU_EXPORT",len(r["base"]),len(r["records"]))
    for q in r["base"]:print(q["family"],q["tier"],q["triangles"],q["surfaces"],q["mesh_sha256"])

