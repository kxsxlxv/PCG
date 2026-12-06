import unittest,json
from pathlib import Path
from copy import deepcopy
from pcg.archetype_lanes.modern_residential.composition_v3 import design,elevations
from pcg.archetype_lanes.modern_residential.final_release import build
from pcg.archetype_lanes.modern_residential.guard_compact import compact_guard_cards
from pcg.archetype_lanes.modern_residential.quality_rework import repair_recipes,TIERS
from pcg.archetype_lanes.modern_residential.occupied_export import encode

class CompositionV3(unittest.TestCase):
    def fixture(self):
        def face(id,a,b,n,party=False):
            import math
            return dict(id=id,start=a,end=b,outward=n,length=math.dist(a,b),party=party,courtyard=False,openings=[])
        faces=[face("a",[0,0],[12,0],[0,-1]),face("b",[12,0],[24,0],[0,-1]),
               face("c",[24,0],[24,10],[1,0]),face("d",[24,10],[0,10],[0,1],True)]
        arch=dict(facades=faces,floor_levels=[0,3,6,9,12,15,18],profile=dict(window_width=1.5,spacing=3,margin=.4))
        s=dict(building_id="b",use="apartments",archetype="industrial_grid",floors=6,eave_m=18,seed=8,footprint=dict(exterior=[[0,0],[24,0],[24,10],[0,10]],holes=[]),geo={"construction_year":2017})
        return s,dict(plan=dict(id="b",use="apartments",architecture=arch,parts=[]),keys=[])
    def test_group_and_variants(self):
        s,r=self.fixture();old=deepcopy(r)
        a=design(s,r,0);b=design(s,r,1)
        self.assertEqual(r,old)
        self.assertEqual(a,design(s,r,0))
        self.assertIn(["a","b"],[g["faces"] for g in a["groups"]])
        self.assertEqual(a["intent"]["facades"]["d"]["zones"],[])
        self.assertEqual(a["intent"]["facades"]["d"]["default"]["window_system"],"none")
        self.assertNotEqual(a["audit"]["intent_sha256"],b["audit"]["intent_sha256"])
        q=deepcopy(r);q["plan"]["architecture"]["facades"].reverse()
        self.assertEqual(a,design(s,q,0))
    def test_all_ten_variants(self):
        from pcg.archetype_lanes.modern_residential.grammar import PROFILES
        s,r=self.fixture()
        for profile in PROFILES:
            s["archetype"]=profile
            for v in (0,1):
                a=design(s,r,v)
                self.assertFalse(a["renderer_active"])
                self.assertGreater(a["audit"]["zones"],0)
    def test_actual_occupied(self):
        here=Path(__file__).parent
        for s in json.loads((here/"occupied_real_cases.json").read_text()):
            out,_=build(s);r={t:compact_guard_cards(out[t])["recipe"] for t in TIERS}
            r,_=repair_recipes(s,r);old=deepcopy(r);mesh=encode(r["Near"])[0]
            a=design(s,r["Near"]);self.assertEqual(a,design(s,r["Near"]))
            self.assertEqual(r,old);self.assertEqual(mesh,encode(r["Near"])[0])
            self.assertTrue(all(g["floor_span"][1]<=s["floors"] for g in a["groups"]))
            for f in r["Near"]["plan"]["architecture"]["facades"]:
                lo,hi=f.get("floor_interval",(0,s["floors"]))
                levels=r["Near"]["plan"]["architecture"]["floor_levels"]
                self.assertTrue(all(levels[lo]<=z["rect"][1]<z["rect"][3]<=levels[hi] for z in a["intent"]["facades"][f["id"]]["zones"]))
