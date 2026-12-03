import hashlib
import math
import struct
from pathlib import Path
from collections import Counter
import tempfile
import unittest
from PIL import Image, ImageStat
from pcg.archetype_lanes.kiosks.roof_finish import bake, SIZE as ROOF_SIZE
from pcg.archetype_lanes.kiosks.geometry import FAMILIES, TIERS, build, encode_pcg2, ROLE_INDEX, SPECS, MATERIALS, Mesh
from pcg.archetype_lanes.kiosks.codec import decode
from pcg.archetype_lanes.kiosks.signs import SIGNS, sign_mask, sign_rgba, mip_chain, canonical_text, SIZE, PADDING
from stage35.archetype_lanes.kiosks.cook import cook, dds_rgba
from pcg.archetype_lanes.kiosks.textures import display, far_glass
from pcg.archetype_lanes.kiosks.sign_mesh import mesh as letters, vectors, DEPTH
from pcg.archetype_lanes.kiosks.merchandise import layout, WIDTH, HEIGHT, PROFILES

class Grammar(unittest.TestCase):
    def test_geometry_and_uv(self):
        hashes=set()
        for family in FAMILIES:
            counts=[]
            for tier in TIERS:
                t=build(family,tier);data=encode_pcg2(t)
                faces=[tuple(sorted(tuple(round(c,7) for c in p) for p in q.points)) for q in t]
                self.assertEqual(len(faces),len(set(faces)))
                h=hashlib.sha256(data).hexdigest();hashes.add(h);counts.append(len(t))
                self.assertEqual(data,encode_pcg2(build(family,tier)))
                groups=decode(data);self.assertEqual(set(groups),set(x.material for x in t))
                self.assertTrue(set(groups)<=set(MATERIALS))
                for g in groups.values():
                    self.assertTrue(all(row[0] in ROLE_INDEX.values() and row[1]==0 for row in g["uv1"]))
                    self.assertTrue(all(math.isfinite(x) for row in g["positions"] for x in row))
                    for i in range(0,len(g["indices"]),3):
                        a,b,c=[g["uv0"][j] for j in g["indices"][i:i+3]]
                        self.assertGreater(abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])),1e-12)
                if tier=="Far":
                    sign=groups["sign"]
                    self.assertEqual(len(sign["indices"]),6)
                    self.assertEqual(set(sign["uv0"]),{(0.,0.),(1.,0.),(1.,1.),(0.,1.)})
                else:self.assertNotIn("sign",groups)
                pts=[p for g in groups.values() for p in g["positions"]]
                self.assertEqual(min(p[2] for p in pts),0)
                self.assertAlmostEqual(max(p[0] for p in pts)-min(p[0] for p in pts),SPECS[family].roof_width,places=5)
            self.assertGreater(counts[0],counts[1]);self.assertGreater(counts[1],counts[2])
            self.assertLessEqual(counts[2],150)
        self.assertEqual(len(hashes),6)

    def test_fixed_roof_uv_and_maps(self):
        for f in FAMILIES:
            for tier in TIERS:
                t=[q for q in build(f,tier) if q.material==f.lower()+"_roof"]
                self.assertEqual(len(t),2)
                self.assertTrue(all(q.normal[2]>.99 for q in t))
                self.assertEqual(set(uv for q in t for uv in q.uv),{(0,0),(1,0),(0,1),(1,1)})
            a,n=bake(f,(128,96));aa,nn=bake(f,(128,96))
            self.assertEqual(a.tobytes(),aa.tobytes());self.assertEqual(n.tobytes(),nn.tobytes())
            self.assertEqual(n.mode,"RGBA")
            self.assertGreater(ImageStat.Stat(n).stddev[3],4)
        self.assertNotEqual(bake("K01",(64,48))[0].tobytes(),bake("K02",(64,48))[0].tobytes())

    def test_frozen_near_product_relief(self):
        items=layout()
        self.assertEqual(items,layout())
        self.assertEqual(len(items),96)
        for bay in range(2):
            for row in range(4):
                group=[i for i in items if i.bay==bay and i.row==row]
                self.assertEqual(len(group),12)
                self.assertTrue(all(bay*WIDTH/2<i.x<i.x+i.width<(bay+1)*WIDTH/2 for i in group))
                self.assertTrue(all(i.bottom-i.height>=row*HEIGHT/4 and i.setback>=.05 and i.setback+i.depth<.194 for i in group))
                self.assertTrue(all(a.x+a.width<b.x for a,b in zip(group,group[1:])))
        self.assertEqual(set(i.kind for i in items),set(PROFILES))
        for family in FAMILIES:
            for tier in ("Near","Lite"):
                goods=[q for q in build(family,tier) if q.role=="display" and q.material=="display"]
                self.assertEqual(len(goods),4)
                self.assertTrue(all(q.normal[1]<-.99 for q in goods))

    def test_extrusion_closed_and_bounded(self):
        for text in (*vectors()["glyphs"],*SIGNS,"ЁЖ И ЙОД"):
            t=letters(text);groups=decode(encode_pcg2(t))
            self.assertEqual(set(groups),{"sign_face","sign_body"})
            self.assertTrue(all(q.normal[1]<-.999 for q in t if q.material=="sign_face"))
            e=Counter(tuple(sorted((a,b))) for q in t for a,b in zip(q.points,q.points[1:]+q.points[:1]))
            self.assertEqual(set(e.values()),{2},text)
            p=[p for q in t for p in q.points]
            self.assertAlmostEqual(max(q[1] for q in p)-min(q[1] for q in p),DEPTH)
            self.assertTrue(all(abs(q[0])<1.575 and abs(q[2])<.14 for q in p))
            self.assertEqual(encode_pcg2(t),encode_pcg2(letters(text)))
            if text in SIGNS:
                for f in FAMILIES:self.assertLessEqual(len(build(f,"Near"))+len(t),3000)

    def test_far_facade_rhythm(self):
        # Keep the dark center openings and visible frames of the reference
        # instead of replacing the entire kiosk center with a light solid bar.
        for family in FAMILIES:
            faces=build(family,"Far")
            hatch=[q for q in faces if q.role=="hatch"]
            self.assertEqual(sum(q.material=="interior" for q in hatch),2)
            self.assertEqual(sum(q.material=="door_glass" for q in hatch),4 if family=="K01" else 6)
            self.assertTrue(all(q.normal[1]<-.99 for q in hatch))
            self.assertTrue(all(abs(p[0])<=.325 for q in hatch for p in q.points))
            self.assertLessEqual(len(faces),150)

    def test_chamfer_closed(self):
        mesh=Mesh();mesh.bevel_box(-1,1,-2,2,0,3,"k01_casing","body",.01)
        edges=Counter(tuple(sorted((tuple(a),tuple(b)))) for tri in mesh.tris for a,b in zip(tri.points,tri.points[1:]+tri.points[:1]))
        self.assertEqual(set(edges.values()),{2})

    def test_wire_fail_closed(self):
        data=encode_pcg2(build("K01","Far"))
        for bad in (b"BAD!"+data[4:],data[:-1],data+b"x",data[:8]):
            with self.assertRaises(ValueError):decode(bad)

    def test_text_masks(self):
        prev=set()
        for sign in SIGNS+("ЁЖ И ЙОД","  хлеб  ","ЦВЕТЫ"):
            mask=sign_mask(sign);self.assertEqual(mask.size,SIZE)
            x0,y0,x1,y1=mask.getbbox()
            self.assertGreaterEqual(x0,PADDING[0]);self.assertGreaterEqual(y0,PADDING[1])
            self.assertLessEqual(x1,SIZE[0]-PADDING[0]);self.assertLessEqual(y1,SIZE[1]-PADDING[1])
            self.assertLessEqual(abs(x0+x1-SIZE[0]),3)
            self.assertLessEqual(abs(y0+y1-SIZE[1]),3)
            self.assertEqual(mask.tobytes(),sign_mask(sign).tobytes())
            if sign in SIGNS:prev.add(hashlib.sha256(mask.tobytes()).hexdigest())
            self.assertEqual(sign_rgba(sign).getpixel((0,0)),(244,242,232,0))
            mips=list(mip_chain(sign));self.assertEqual(mips[-1].size,(1,1))
            for i,(a,b) in enumerate(zip(mips,mips[1:])):
                self.assertEqual(b.size,tuple(max(1,x//2) for x in a.size))
                self.assertEqual(b.getpixel((0,0))[:3],(244,242,232))
        self.assertEqual(len(prev),4)
        self.assertEqual(canonical_text("  хлеб  "),"ХЛЕБ")
        self.assertNotEqual(sign_mask("Ё").tobytes(),sign_mask("Е").tobytes())
        self.assertNotEqual(sign_mask("Й").tobytes(),sign_mask("И").tobytes())
        for bad in ("","   ","LATIN","ХЛЕБ🙂","ХЛЕБ\nХЛЕБ","П"*25,"Щ"*24,None):
            with self.assertRaises(ValueError):sign_mask(bad)

    def test_export_readback_and_invariants(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);r=cook(p)
            self.assertEqual(len(r["records"]),24);self.assertEqual(len(r["base"]),6)
            self.assertEqual(len(list(p.glob("*.pcgm"))),10)
            for b in r["base"]:
                q=[x for x in r["records"] if x["family"]==b["family"] and x["tier"]==b["tier"]]
                self.assertEqual({x["sign"] for x in q},set(SIGNS))
                for row in q:
                    self.assertEqual({k:v for k,v in row.items() if k not in ("sign_id","sign","sign_sha256","sign_mesh_sha256","sign_translation","combined_triangles")},b)
                    self.assertEqual(row["sign_mesh_sha256"],None if b["tier"]=="Far" else r["sign_meshes"][row["sign_id"]]["mesh_sha256"])
                    self.assertLessEqual(row["combined_triangles"],3000)
            for g in r["sign_meshes"]:
                data=(p/g["file"]).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(),g["mesh_sha256"])
                self.assertEqual(sum(len(v["indices"])//3 for v in decode(data).values()),g["triangles"])
            self.assertEqual({k for k,v in r["materials"].items() if v["emission_dusk"]>0},{"lamp","display","glass_far","sign_face","sign"})
            for b in r["base"]:
                data=(p/b["file"]).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(),b["mesh_sha256"])
                self.assertEqual(sum(len(v["indices"])//3 for v in decode(data).values()),b["triangles"])
            # Same whole shared atlas for every text and deterministic independent generation.
            for key,generate in (("display",display),("glass_far",far_glass)):
                row=r["materials"][key];path=p/row["texture"]
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),row["texture_sha256"])
                with Image.open(path) as im:
                    self.assertEqual(im.size,(1024,512))
                    self.assertEqual(im.convert("RGB").tobytes(),generate().tobytes())
            for key in ("k01_roof","k02_roof"):
                row=r["materials"][key]
                for typ,mode in (("texture","RGB"),("surface","RGBA")):
                    path=p/row[typ]
                    self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),row[typ+"_sha256"])
                    with Image.open(path) as im:
                        self.assertEqual(im.size,ROOF_SIZE);self.assertEqual(im.mode,mode)
                        if typ=="surface":
                            st=ImageStat.Stat(im);self.assertGreater(st.stddev[0],3);self.assertGreater(st.stddev[1],3)
                            self.assertGreater(st.stddev[3],4)
                            for rgb in list(im.getdata())[::311]:
                                self.assertAlmostEqual(sum((v/127.5-1)**2 for v in rgb[:3]),1,delta=.016)
            for t in r["sign_textures"]:
                data=(p/t["file"]).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(),t["sha256"])
                self.assertEqual(data[:4],b"DDS ")
                header=struct.unpack_from("<31I",data,4)
                self.assertEqual((header[3],header[2]),SIZE)
                self.assertEqual(header[6],t["mips"])
                self.assertEqual(len(data),128+sum(im.width*im.height*4 for im in mip_chain(t["text"])))
                with Image.open(p/t["file"]) as im:
                    self.assertEqual(im.convert("RGBA").tobytes(),sign_rgba(t["text"]).tobytes())

if __name__=="__main__":unittest.main()

