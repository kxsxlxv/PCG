"""Actual float32 PCG2 and existing PCS1 compiler; no native activation."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import numpy as np
from pcg.archetype_lanes.modern_residential.occupied_export import canonical,tier_recipe,encode,TIERS
from pcg.archetype_lanes.modern_residential.occupied_relief_export import recipes
from .test_occupied_pcs1 import audit_lut

class ReliefExport(unittest.TestCase):
    def test_existing_compiler_real_cases(self):
        here=Path(__file__).parent
        source=here/"pcs1_reference.py"
        raw=source.read_bytes().replace(b"\r\n",b"\n")
        self.assertEqual(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest(),"cdf2b188659f9ff57975788490048ede3b47368b")
        spec=importlib.util.spec_from_file_location("a01_relief_pcs1",source)
        compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)
        for s in json.loads((here/"occupied_real_cases.json").read_text()):
            with self.subTest(id=s["building_id"]), tempfile.TemporaryDirectory() as tmp:
                c=canonical(s);a=recipes(s);b=recipes(s)
                for tier in TIERS:
                    r=a[tier]["recipe"];old=tier_recipe(s,c,tier)
                    self.assertEqual(r["plan"]["architecture"],old["plan"]["architecture"])
                    self.assertEqual(r["plan"]["parts"][:len(old["plan"]["parts"])],old["plan"]["parts"])
                    self.assertEqual(a[tier]["blob"],b[tier]["blob"])
                    if tier=="Far":self.assertEqual(a[tier]["blob"],encode(old)[0])
                    sem=Path(tmp)/f"{tier}.bin"
                    compiler.compile_case(r["plan"],r,sem)
                    audit=audit_lut(sem,r)
                    lut=np.frombuffer(sem.read_bytes(),dtype="<f4",offset=20).reshape(-1,4)
                    keys=[i for i,k in enumerate(r["keys"]) if k[1]=="trim"]
                    self.assertEqual(len(keys),a[tier]["allocation"]["parts"])
                    for i in keys:self.assertEqual(tuple(lut[4*i,:2]),(5.,2.))
                    control=Path(tmp)/f"{tier}-old.bin"
                    compiler.compile_case(old["plan"],old,control)
                    if tier=="Far":self.assertEqual(sem.read_bytes(),control.read_bytes())
                    print("A01_RELIEF_EXPORT",s["building_id"],tier,a[tier]["audit"]["triangles"],len(keys),audit["opening_count"],flush=True)
