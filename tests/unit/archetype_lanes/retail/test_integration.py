"""Exercise the actual common Adapter V1 export, not a local replacement."""
import copy
import math
import unittest
from pcg.archetype_lanes.retail import design, integration
from stage35.adler_plan import export_adler
from pcg.footprint import Footprint
from pcg._grammar_bays import window_offsets

def spec(key=design.G, observed=False):
    return dict(building_id="synthetic:retail-adapter",seed=3701,archetype=key,use="retail",
        footprint=dict(exterior=[[0,0],[36,0],[36,24],[0,24]],holes=[]),
        floors=2,eave_m=9.,top_m=9.,roof="flat",observed_roof=True,observed_height=observed,
        party_edges=[[0,1]],obstacles=[],geo=dict(observations_osm={"building":"retail"}))

def cook(row):
    return export_adler(row,lambda *args: (None,"unused flat roof"))

class AdapterTest(unittest.TestCase):
    def test_all_subtypes_canonical_export(self):
        for key in design.IDS:
            with self.subTest(key=key):
                row=spec(key)
                old=cook(row)
                tagged=dict(row,archetype_lane="retail")
                saved=copy.deepcopy(tagged)
                new=cook(tagged)
                self.assertEqual(new,cook(tagged))
                self.assertEqual(tagged,saved)
                self.assertEqual(new["shell"],old["shell"])
                self.assertEqual(new["footprint"],row["footprint"])
                self.assertEqual(new["geo"],row["geo"])
                self.assertEqual(new["floor_levels"],(0.,4.5,9.))
                self.assertTrue(new["modules"])
                self.assertTrue(all(":retail:" in m["id"] for m in new["modules"]))
                self.assertTrue(all(m["kind"] in integration.ROLES.values() and m["material"]!="guard" for m in new["modules"]))
                self.assertEqual(len(new["modules"]),len({m["id"] for m in new["modules"]}))
                self.assertTrue(set(m["id"] for m in new["lite_modules"])<=set(m["id"] for m in new["modules"]))
                shell_cost=sum(len(s["verts"])-2 for s in new["shell"]["surfaces"])
                self.assertLessEqual(shell_cost+sum(m["tris"] for m in new["modules"]),2200)
                self.assertLessEqual(shell_cost+sum(m["tris"] for m in new["lite_modules"]),733)
                self.assertLessEqual(shell_cost,300)
                for tier in ("facades","lite_facades","far_facades"):
                    for f in new[tier]:
                        self.assertFalse(f["party"] and f["openings"])
                        prof=f.get("profile",new["profile"])
                        centers=window_offsets(f["length"],prof["window_width"],prof["spacing"],prof["margin"])
                        for o in f["openings"]:
                            if o["role"]=="door":continue
                            self.assertTrue(any(math.isclose(c,o["u"]+o["width"]/2,abs_tol=1e-6) for c in centers))
                            self.assertLess(o["width"]+.05,prof["spacing"]+1e-6)
                self.assertEqual(cook(row),old)

    def test_observed_top_and_roof_callback(self):
        row=dict(spec(observed=True),archetype_lane="retail")
        cooked=cook(row)
        self.assertTrue(all(m["Z"]<=row["top_m"] for m in cooked["modules"]))
        self.assertFalse(any("corners" in m for m in cooked["modules"]))

    def test_reject_out_of_scope(self):
        for patch in ({"use":"house"},{"archetype":"villa_loggia"},{"floors":11},
                      {"geo":{"observations_osm":{"building:part":"yes"}}}):
            with self.subTest(patch=patch):
                row=dict(spec(),archetype_lane="retail",**patch) if not set(patch)&set(spec()) else {**spec(),"archetype_lane":"retail",**patch}
                with self.assertRaises(ValueError):
                    cook(row)

if __name__=="__main__":
    unittest.main()
