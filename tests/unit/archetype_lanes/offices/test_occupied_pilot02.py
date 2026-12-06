import json
import tempfile
import unittest
from pathlib import Path
import test_occupied_bridge as fixture_module
from pcg.archetype_lanes.offices.occupied_bridge import make_recipe,encode
from pcg.archetype_lanes.offices.occupied_pilot02 import build,cook02,BUDGET
from pcg.archetype_lanes.offices.occupied_lut_audit import check_lut

class Pilot02(unittest.TestCase):
    def test_all_real_sections(self):
        src=Path(__file__).with_name("stage36_semantic_reference.py.txt").read_bytes()
        ns={"__name__":"pinned","__file__":"stage36_semantic_reference.py.txt"};exec(compile(src,"ref","exec"),ns)
        for case,ref in fixture_module.OccupiedBridge().cases():
            old,_,_=make_recipe(case,ref,True)
            with self.subTest(id=case["building_id"]),tempfile.TemporaryDirectory() as d:
                reports=cook02(case,ref,Path(d)/"cook")
                for tier,cap in BUDGET.items():
                    recipe,r=build(case,ref,tier)
                    self.assertEqual(r,reports[tier])
                    self.assertLessEqual(r["triangles"],cap)
                    self.assertEqual(r["shell_triangles"],ref["triangles"])
                    self.assertEqual([p for p in recipe["plan"]["parts"] if p["kind"]=="shell"],old["plan"]["parts"])
                    self.assertEqual([[o["id"] for o in f["openings"]] for f in recipe["plan"]["architecture"]["facades"]],
                        [[o["id"] for o in f["openings"]] for f in old["plan"]["architecture"]["facades"]])
                    self.assertTrue(any(x["role"]=="canopy" for x in r["details"]))
                    self.assertTrue(all(x["Z"]<=case["top_m"] for x in r["details"]))
                    path=Path(d)/"semantic.bin";result=ns["compile_case"](recipe["plan"],recipe,path)
                    check_lut(path.read_bytes(),recipe,result)
                    self.assertEqual(encode(recipe),encode(build(case,ref,tier)[0]))
if __name__=="__main__":unittest.main()
