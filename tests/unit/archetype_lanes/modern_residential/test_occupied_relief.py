"""Offline research; no change to the pinned V7 pilot."""
import json
from pathlib import Path
import unittest
from shapely.geometry import Polygon
from pcg.archetype_lanes.modern_residential.occupied_export import canonical,BUDGETS
from pcg.archetype_lanes.modern_residential.occupied_relief import design,allocate

class OccupiedRelief(unittest.TestCase):
    def test_real_cases(self):
        for s in json.loads(Path(__file__).with_name("occupied_real_cases.json").read_text()):
            with self.subTest(id=s["building_id"]):
                c=canonical(s)
                original=json.dumps(c,sort_keys=True)
                study=design(s,c)
                result=allocate(study)
                self.assertEqual(original,json.dumps(c,sort_keys=True))
                self.assertEqual(study,design(s,c))
                self.assertEqual(result,allocate(study))
                self.assertTrue(study["groups"])
                self.assertGreater(result["Near"]["parts"],0)
                self.assertTrue(set(result["Lite"]["groups"])<=set(result["Near"]["groups"]))
                self.assertEqual(result["Far"]["parts"],0)
                faces={f["id"]:f for f in c["facades"]}
                sections={x["id"]:x for x in c["sections"]}
                rows=[r for group in study["groups"].values() for r in group]
                self.assertEqual(len({r["id"] for r in rows}),len(rows))
                for i,r in enumerate(rows):
                    f=faces[r["facade"]];sec=sections[r["section"]]
                    self.assertGreaterEqual(r["z"],sec["z0"])
                    self.assertLessEqual(r["Z"],sec["z1"])
                    self.assertLessEqual(r["U"],f["length"])
                    p=Polygon(r["polygon"])
                    self.assertAlmostEqual(p.area,(r["U"]-r["u"])*r["depth"],places=6)
                    self.assertLess(p.intersection(Polygon(sec["exterior"],sec["holes"])).area,1e-7)
                    for o in f["openings"]:
                        self.assertTrue(r["U"]<=o["u"] or o["u"]+o["width"]<=r["u"] or
                                        r["Z"]<=o["z"] or o["z"]+o["height"]<=r["z"])
                    for q in rows[:i]:
                        if min(r["Z"],q["Z"])-max(r["z"],q["z"])>1e-7:
                            self.assertLess(p.intersection(Polygon(q["polygon"])).area,1e-7)
                for tier,r in result.items():
                    self.assertLessEqual(r["triangles"],BUDGETS[tier])
                    self.assertEqual(r["triangles"],study["base_cost"][tier]+12*r["parts"])
                print("A01_RELIEF_RESEARCH",s["building_id"],len(study["groups"]),result,flush=True)
