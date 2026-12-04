"""Synthetic tests of occupied bridge metadata, not GIS or GPU proof."""
import unittest
from pcg.archetype_lanes.modern_residential.occupied_pilot import audit_case

class OccupiedPilotTest(unittest.TestCase):
    def test_exact_id_and_mapping(self):
        spec=dict(building_id="osm:way:836715206",archetype="stacked_frame",
            use="apartments",roof="flat",floors=18,eave_m=54.,seed=42,
            observed_height=False,party_edges=[],geo=dict(observations_osm={}),
            footprint=dict(exterior=[(0,0),(60,0),(60,24),(0,24)],holes=[]))
        a=audit_case(spec)
        self.assertEqual(a["floors"],18)
        self.assertEqual(a["roof_union_error_m2"],0.)
        self.assertLessEqual(a["shell_triangles"],300)
        self.assertEqual(len(a["section_layouts"]),2)
        self.assertTrue(all(x["openings"] for x in a["section_layouts"]))
        self.assertEqual(a["terraces"][0]["access"],"not_claimed")
        with self.assertRaises(ValueError):
            audit_case(dict(spec,building_id="unfrozen"))
        with self.assertRaises(ValueError):
            audit_case(dict(spec,party_edges=[(0,0)]))

if __name__=="__main__":
    unittest.main()
