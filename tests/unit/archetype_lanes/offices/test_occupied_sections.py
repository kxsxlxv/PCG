"""Synthetic research shell tests; never real GIS/native acceptance."""
import unittest
from pcg.archetype_lanes.offices.occupied_sections import build_research, build_validated_shell, choose_sections, Section
from dataclasses import replace

class OccupiedOfficeResearch(unittest.TestCase):
    def spec(self,ring,holes=(),floors=9):
        return dict(building_id="synthetic:office:section",seed=37,use="office",
                    archetype="office_stone_grid",roof="flat",floors=floors,
                    eave_m=floors*3.6,top_m=floors*3.6,observed_height=True,
                    footprint=dict(exterior=ring,holes=holes),party_edges=[],
                    geo=dict(observations_osm={"building":"office","height":str(floors*3.6)}))
    def test_detached_rectangular_and_concave(self):
        for ring in ([(0,0),(35,0),(35,24),(0,24)],
                     [(0,0),(45,0),(45,24),(22,24),(22,17),(0,17)]):
            spec=self.spec(ring)
            r,why=build_research(spec)
            self.assertIsNone(why)
            self.assertEqual(len(r["sections"]),2)
            self.assertLessEqual(r["triangles"],300)
            self.assertGreater(r["terrace_m2"],15.)
            self.assertAlmostEqual(r["volume_m3"],r["expected_volume_m3"],delta=1e-6)
            self.assertAlmostEqual(r["roof_union_error_m2"],0.,delta=1e-7)
            self.assertEqual(r["floor_levels"][-1],spec["top_m"])
            self.assertEqual(r,build_research(spec)[0])
    def test_courtyard_and_party_rejection(self):
        spec=self.spec([(0,0),(50,0),(50,40),(0,40)],
                       [[(19,15),(19,25),(31,25),(31,15)]])
        r,why=build_research(spec)
        self.assertIsNone(why)
        self.assertTrue(any(w["courtyard"] for w in r["walls"]))
        self.assertLessEqual(r["triangles"],300)
        spec["party_edges"]=[(0,0)]
        self.assertIsNone(build_research(spec)[0])
    def test_decimal_height_endpoint(self):
        spec=self.spec([(0,0),(35,0),(35,24),(0,24)],floors=6)
        spec["eave_m"]=spec["top_m"]=21.6
        r,why=build_research(spec)
        self.assertIsNone(why)
        self.assertEqual(r["floor_levels"][-1],21.6)
        self.assertEqual(max(v[2] for v in r["shell"].vertices),21.6)
    def test_adversarial_true_overhang_and_floor_gap(self):
        spec=self.spec([(0,0),(35,0),(35,24),(0,24)],floors=6)
        spec["eave_m"]=spec["top_m"]=21.6
        sections,why=choose_sections(spec)
        self.assertIsNone(why)
        good,_=build_validated_shell(spec,sections)
        self.assertEqual(good["floor_levels"][-1],21.6)
        self.assertEqual(good["section_records"][1]["support_id"],good["section_records"][0]["id"])
        self.assertAlmostEqual(sum(q["area_m2"] for q in good["roof_records"]),840.,delta=1e-7)
        self.assertTrue(all(q["access"]=="unverified_not_walkable" for q in good["roof_records"]))
        for protrusion in (.01,.00001):
            bad=replace(sections[1],exterior=((-protrusion,2),(30,2),(30,22),(-protrusion,22)))
            with self.assertRaisesRegex(ValueError,"escapes podium"):
                build_validated_shell(spec,(sections[0],bad))
        with self.assertRaisesRegex(ValueError,"gap or overlap"):
            build_validated_shell(spec,(sections[0],replace(sections[1],start_floor=2)))
        with self.assertRaisesRegex(ValueError,"ground outline or holes"):
            build_validated_shell(spec,(replace(sections[0],exterior=((0,0),(34,0),(34,24),(0,24))),sections[1]))
    def test_pitched_and_small_rejected(self):
        p=self.spec([(0,0),(10,0),(10,10),(0,10)])
        self.assertIsNone(build_research(p)[0])
        p=self.spec([(0,0),(35,0),(35,24),(0,24)])
        p["roof"]="hip"
        self.assertIsNone(build_research(p)[0])
if __name__=="__main__":unittest.main()
