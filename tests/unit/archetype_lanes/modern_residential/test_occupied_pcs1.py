"""Test-only snapshot of current native compiler, NOT a PCG runtime dependency.
Source: RealCityPCG_Unigine 2560eda31ccaa667b6e677e467093ac93eb3cc70, automation/stage36_semantic.py blob cdf2b188659f9ff57975788490048ede3b47368b.
Remove snapshot at shared integration; Windows preflight uses original compiler.
"""
from collections import Counter
import hashlib,json,struct
from pathlib import Path
import tempfile
import unittest
import numpy as np
from pcg.archetype_lanes.modern_residential.occupied_export import export_case,TIERS
import importlib.util
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
ROLE={"window":1,"balcony_door":2,"door":3}
def check(ok,msg):
    if not ok:raise ValueError(msg)

def audit_lut(path,recipe):
    raw=path.read_bytes()
    magic,w,h,count,keys=struct.unpack_from("<4sIIII",raw)
    check(magic==b"PCS1" and w==256 and h>0 and len(raw)==20+w*h*16 and 4*keys<count<=w*h,"PCS1 header")
    a=np.frombuffer(raw,dtype="<f4",offset=20).reshape(-1,4)[:count]
    check(np.isfinite(a).all() and keys==len(recipe["keys"]) and tuple(a[-1])==(550055.,1.,1.,0.),"PCS1 footer/key count")
    faces={f["id"]:f for f in recipe["plan"]["architecture"]["facades"]}
    levels=np.asarray(recipe["plan"]["architecture"]["floor_levels"],dtype="<f4")
    def rect(o):return tuple(float(v) for v in np.asarray([o["u"],o["z"],o["u"]+o["width"],o["z"]+o["height"]],dtype="<f4"))
    def validspan(i,n):return 4*keys<=i and i+n<=count-3
    mapped=set();total=0;outside=0;roof=0;paving=0;guards=0
    for i,(mid,role,_) in enumerate(recipe["keys"]):
        h0,h1,h2,h3=a[4*i:4*i+4]
        if role=="roof":
            check(h0[0] in (3.,5.),"missing actual roof semantic")
            if h0[0]==5.:
                check(h0[1]==11.,"wrong paving class");paving+=1
            else:roof+=1
        if role=="cutout_balcony":
            check(np.all(a[4*i:4*i+4]==0.),"unexpected private guard tags");guards+=1
        if role!="wall":continue
        fid=mid.replace(":wall:",":facade:")
        f=faces[fid]
        check(fid not in mapped and h0[0]==1.125 and h2[2]==-2.,"wall identity/class")
        mapped.add(fid)
        t=(np.asarray(f["end"])-f["start"])/f["length"]
        check(abs(float(h0[1])-float(np.dot(f["start"],t)))<2e-5 and abs(float(h2[0])-f["length"])<2e-5,"actual metric UV origin")
        bays,nf,ptr,door=map(int,h1)
        check(nf==len(levels)-1 and bays>=0 and validspan(ptr,2*bays*nf),"invalid cell span")
        floorptr=int(h3[0])
        check(validspan(floorptr,nf) and np.array_equal(a[floorptr:floorptr+nf,0],levels[:-1]) and np.array_equal(a[floorptr:floorptr+nf,1],levels[1:]) and np.all(a[floorptr:floorptr+nf,2:]==0.),"actual global floor rows or unexpected marker")
        expected=Counter((rect(o),ROLE[o["role"]]) for o in f["openings"])
        actual=Counter()
        lo,hi=f["floor_interval"]
        for fl in range(nf):
            for bay in range(bays):
                off=ptr+2*(fl*bays+bay);rr,meta=a[off:off+2]
                if not lo<=fl<hi:
                    check(np.all(a[off:off+2]==0.),"out-of-section opening");outside+=1
                if meta[0]>0:actual[(tuple(rr),int(meta[0]))]+=1
        if door:
            check(validspan(door,2) and a[door+1,0]==3.,"door span/class")
            actual[(tuple(a[door]),3)]+=1
        check(actual==expected,"encoded aperture membership differs from section plan")
        total+=sum(actual.values())
    check(mapped==set(faces),"incomplete section wall mapping")
    return dict(wall_keys=len(mapped),opening_count=total,empty_outside_section_cells=outside,
                roof_keys=roof,paving_keys=paving,guard_keys=guards,semantic_keys=keys,sha256=digest(path))


class ActualPCS1(unittest.TestCase):
    def test_native_compiler_snapshot_real_cases(self):
        here=Path(__file__).parent
        source=here/"pcs1_reference.py"
        # Verify the canonical LF Git blob; Windows checkout may use CRLF.
        raw=source.read_bytes().replace(b"\r\n",b"\n")
        self.assertEqual(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest(),"cdf2b188659f9ff57975788490048ede3b47368b")
        spec=importlib.util.spec_from_file_location("a01_pcs1_reference",source)
        compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)
        cases=json.loads((here/"occupied_real_cases.json").read_text())
        for s in cases:
            with self.subTest(case=s["building_id"]), tempfile.TemporaryDirectory() as tmp:
                folder=Path(tmp)/"candidate"
                report=export_case(s,dict(s),folder)
                for tier in TIERS:
                    suffix="" if tier=="Near" else "-"+tier
                    recipe=json.loads((folder/f"semantic-input{suffix}.json").read_text())
                    sem=folder/f"semantic{suffix}.bin"
                    a=compiler.compile_case(recipe["plan"],recipe,sem)
                    b=audit_lut(sem,recipe)
                    self.assertEqual(a["opening_count"],b["opening_count"])
                    self.assertEqual(a["wall_keys"],b["wall_keys"])
                    self.assertEqual(b["guard_keys"],report[tier]["guard_triangles"]//2)
                    self.assertEqual(b["paving_keys"],int(tier!="Far"))
                    self.assertEqual(b["roof_keys"],1+int(tier=="Far"))
                    print("A01_REAL_ROUNDTRIP",s["building_id"],tier,report[tier]["triangles"],b,flush=True)
