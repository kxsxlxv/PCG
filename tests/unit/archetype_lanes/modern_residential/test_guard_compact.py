"""Prove actual per-surface triangle/UV/normal identity; common PCS1 unchanged outside guards."""
import hashlib,importlib.util,json,tempfile,unittest,warnings
from collections import Counter
from pathlib import Path
import numpy as np
from pcg.archetype_lanes.modern_residential.final_release import build
from pcg.archetype_lanes.modern_residential.guard_compact import compact_guard_cards
from pcg.archetype_lanes.modern_residential.occupied_export import TIERS,normal,surface_material
from .test_occupied_pcs1 import audit_lut

class GuardCompact(unittest.TestCase):
    def test_existing_abi(self):
        here=Path(__file__).parent;source=here/"pcs1_reference.py"
        raw=source.read_bytes().replace(b"\r\n",b"\n")
        self.assertEqual(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest(),"cdf2b188659f9ff57975788490048ede3b47368b")
        spec=importlib.util.spec_from_file_location("a01_compact_compiler",source)
        compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)
        def triangles(r):
            return Counter((surface_material(p),tuple(np.asarray(t,dtype="<f4").ravel()),tuple(np.asarray(uv,dtype="<f4").ravel()),tuple(np.asarray(normal(t),dtype="<f4"))) for p in r["plan"]["parts"] for t,uv in zip(p["triangles"],p["uv"],strict=True))
        for s in json.loads((here/"occupied_real_cases.json").read_text()):
            out,c=build(s)
            for tier in TIERS:
                with self.subTest(id=s["building_id"],tier=tier),tempfile.TemporaryDirectory() as tmp:
                    old=out[tier];new=compact_guard_cards(old);r=new["recipe"]
                    self.assertEqual(triangles(old["recipe"]),triangles(r))
                    self.assertEqual(old["recipe"]["plan"]["architecture"],r["plan"]["architecture"])
                    self.assertEqual(new["blob"],compact_guard_cards(old)["blob"])
                    a,b=Path(tmp)/"old.bin",Path(tmp)/"new.bin"
                    compiler.compile_case(old["recipe"]["plan"],old["recipe"],a)
                    compiler.compile_case(r["plan"],r,b)
                    aa,bb=audit_lut(a,old["recipe"]),audit_lut(b,r)
                    n=len(old["balconies"])
                    self.assertEqual(bb["guard_keys"],aa["guard_keys"]-2*n)
                    self.assertEqual(aa["opening_count"],bb["opening_count"])
                    if tier=="Far":self.assertEqual(a.read_bytes(),b.read_bytes())
                    warnings.warn(f'A01_GUARD_ECONOMY {s["building_id"]} {tier} keys {aa["semantic_keys"]}->{bb["semantic_keys"]} bytes {a.stat().st_size}->{b.stat().st_size}',UserWarning)
