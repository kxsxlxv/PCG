"""Real frozen contours; exact existing PCS1 and PCG2 readback."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from pcg.archetype_lanes.modern_residential.occupied_export import canonical,tier_recipe,encode,TIERS,BUDGETS
from pcg.archetype_lanes.modern_residential.occupied_balconies import recipes
from .test_occupied_pcs1 import audit_lut

class OccupiedBalconies(unittest.TestCase):
    def test_real_cases(self):
        here=Path(__file__).parent
        source=here/"pcs1_reference.py"
        raw=source.read_bytes().replace(b"\r\n",b"\n")
        self.assertEqual(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest(),"cdf2b188659f9ff57975788490048ede3b47368b")
        spec=importlib.util.spec_from_file_location("a01_balcony_pcs1",source)
        compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)
        for s in json.loads((here/"occupied_real_cases.json").read_text()):
            with self.subTest(id=s["building_id"]), tempfile.TemporaryDirectory() as tmp:
                c=canonical(s);result=recipes(s);again=recipes(s)
                self.assertGreater(len(result["Near"]["rows"]),0)
                self.assertTrue({r["id"] for r in result["Lite"]["rows"]}<={r["id"] for r in result["Near"]["rows"]})
                for tier in TIERS:
                    a=result[tier];r=a["recipe"];old=tier_recipe(s,c,tier)
                    self.assertLessEqual(a["audit"]["triangles"],BUDGETS[tier])
                    self.assertEqual(a["blob"],again[tier]["blob"])
                    self.assertEqual(r["plan"]["parts"][:len(old["plan"]["parts"])],old["plan"]["parts"])
                    original={o["id"]:o for f in old["plan"]["architecture"]["facades"] for o in f["openings"]}
                    actual={o["id"]:o for f in r["plan"]["architecture"]["facades"] for o in f["openings"]}
                    self.assertEqual(original.keys(),actual.keys())
                    changed={k for k in original if original[k]!=actual[k]}
                    self.assertEqual(changed,{row["source"] for row in a["rows"]})
                    for row in a["rows"]:
                        o=actual[row["source"]];prev=original[o["id"]]
                        self.assertEqual(o["role"],"balcony_door")
                        self.assertEqual(o["z"],row["Z"])
                        self.assertEqual((o["u"],o["width"],o["floor"]),(prev["u"],prev["width"],prev["floor"]))
                        self.assertAlmostEqual(o["z"]+o["height"],prev["z"]+prev["height"])
                    sem=Path(tmp)/f"{tier}.bin"
                    compiler.compile_case(r["plan"],r,sem);audit=audit_lut(sem,r)
                    self.assertEqual(audit["guard_keys"],(len(c["guards"]) if tier!="Far" else 0)+3*len(a["rows"]))
                    if tier=="Far":
                        self.assertEqual(a["blob"],encode(old)[0])
                        control=Path(tmp)/"control.bin";compiler.compile_case(old["plan"],old,control)
                        self.assertEqual(sem.read_bytes(),control.read_bytes())
                    print("A01_BALCONY_EXPORT",s["building_id"],tier,a["audit"]["triangles"],len(a["rows"]),flush=True)
