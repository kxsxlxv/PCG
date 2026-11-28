import json
import unittest
from pathlib import Path

from stage34 import planlib

PLANS = Path(__file__).resolve().parents[2] / "lab" / "stage34" / "plans"


class TestPlanContract(unittest.TestCase):
    def test_fixture_a_valid(self):
        plan = json.loads((PLANS / "fixture_a.json").read_text())
        planlib.validate_plan(plan)
        self.assertGreater(planlib.footprint_area(plan["footprint"]), 0)

    def test_fixture_b_same_footprint_height(self):
        a = json.loads((PLANS / "fixture_a.json").read_text())
        b = json.loads((PLANS / "fixture_b.json").read_text())
        self.assertEqual(a["footprint"], b["footprint"])
        self.assertEqual(a["floors"], b["floors"])
        self.assertEqual(a["floor_height"], b["floor_height"])
        # B differs in balconies / parapet
        self.assertNotEqual(a["balconies"], b["balconies"])
        self.assertNotEqual(a["roof"]["parapet_height"], b["roof"]["parapet_height"])

    def test_cw_footprint_rejected(self):
        plan = json.loads((PLANS / "fixture_a.json").read_text())
        plan["footprint"] = list(reversed(plan["footprint"]))
        with self.assertRaises(ValueError):
            planlib.validate_plan(plan)

    def test_nan_footprint_rejected(self):
        plan = json.loads((PLANS / "fixture_a.json").read_text())
        plan["footprint"][0][0] = float("nan")
        with self.assertRaises(ValueError):
            planlib.validate_plan(plan)

    def test_balcony_envelope_rejected(self):
        plan = json.loads((PLANS / "fixture_a.json").read_text())
        plan["balconies"][0]["depth"] = 5.0
        with self.assertRaises(ValueError):
            planlib.validate_plan(plan)

    def test_outward_normal_ccw(self):
        # CCW square: edge (0,0)->(1,0) outward normal must be (0,-1)
        edges = list(planlib.edge_frames([[0, 0], [1, 0], [1, 1], [0, 1]]))
        p0, p1, t, nrm, length = edges[0]
        self.assertAlmostEqual(nrm[0], 0.0)
        self.assertAlmostEqual(nrm[1], -1.0)
        self.assertAlmostEqual(length, 1.0)

    def test_material_keys_stable(self):
        self.assertEqual(planlib.MATERIAL_KEYS,
                         ("wall", "roof", "concrete", "balcony_slab", "guard", "glass_proxy"))
        self.assertEqual(planlib.NEAR_BUDGET, 1800)


if __name__ == "__main__":
    unittest.main()
