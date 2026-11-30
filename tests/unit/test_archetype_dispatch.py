import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pcg import adler
from stage35 import adler_plan
from stage35.archetype_dispatch import load_lane

class LaneDispatchTest(unittest.TestCase):
    def test_legacy_and_invalid_routes(self):
        self.assertIsNone(load_lane({"use":"house"}))
        for spec in ({"archetype_lane":"foreign","use":"house"},
                     {"archetype_lane":"hotels","use":"house"},
                     {"archetype_lane":"modern-residential","use":"apartments","geo":{"construction_year":1980}}):
            with self.assertRaises(ValueError):
                load_lane(spec)
    def test_mock_hotel_adapter_runs_through_shared_planner(self):
        spec=dict(building_id="fixture",archetype="panoramic_hotel",use="hotel",
                  footprint={"exterior":[(0,0),(24,0),(24,18),(0,18)],"holes":[]},
                  floors=4,eave_m=12.4,top_m=12.4,roof="flat",seed=37,
                  party_edges=[(0,0)],observed_roof=True,observed_height=True,
                  geo={"observations_osm":{}})
        def unexpected(*args):
            raise AssertionError("flat roof must not call skeleton")
        baseline=adler_plan.export_adler(spec,unexpected)
        def resolve(s,f):
            return adler.BY_ID[s["archetype"]]
        def plan(s,f,a,party):
            return adler.plan(f,a,s["floors"],s["eave_m"],party,s["seed"])
        def attach(s,f,layout,front,a,roof,obstacles):
            return adler.attachments(f,layout,front,a,s["seed"],roof,s["eave_m"],s["observed_height"],obstacles)
        adapter=SimpleNamespace(resolve=resolve,plan=plan,attachments=attach)
        with patch("stage35.adler_plan.load_lane",return_value=adapter):
            candidate=adler_plan.export_adler(dict(spec,archetype_lane="hotels"),unexpected)
        self.assertEqual(candidate.pop("archetype_lane"),"hotels")
        self.assertEqual(candidate,baseline)

if __name__=="__main__":
    unittest.main()
