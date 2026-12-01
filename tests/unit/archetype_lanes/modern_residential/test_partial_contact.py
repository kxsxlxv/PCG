"""Stage24 partial-contact option: synthetic only, no GIS approval implied."""
import unittest
from copy import deepcopy
from pcg.archetype_lanes.modern_residential.partial_contact import assess,apply
from pcg.archetype_lanes.modern_residential.quality_rework import TIERS

class PartialContact(unittest.TestCase):
    def fixture(self):
        src=dict(building_id="synthetic:party",use="apartments",floors=3,eave_m=9.,
                 obstacles=[dict(exterior=[[0,-3],[18,-3],[18,0],[0,0]],holes=[])])
        f=dict(id="synthetic:party:facade:0:0",start=[0.,0.],end=[32.,0.],length=32.,outward=[0.,-1.],party=True,courtyard=False,openings=[])
        profile=dict(id="apartments",window_width=1.5,window_height=1.6,sill=.7,spacing=3.,margin=.4,door_width=1.35,door_height=2.2,recess=.15)
        plan=dict(id=src["building_id"],use="apartments",architecture=dict(profile=profile,floor_levels=[0.,3.,6.,9.],facades=[f]),parts=[])
        return src,{t:dict(plan=deepcopy(plan),keys=[]) for t in TIERS}
    def test_explicit_partial_only(self):
        s,r=self.fixture();old=deepcopy(r)
        a=assess(s,r)[0]
        self.assertGreater(a["union_xy_contact_fraction"],.45)
        self.assertEqual(a["decision"],"partial_contact_candidate")
        self.assertEqual(apply(s,r,{}),(r,[]))
        with self.assertRaises(ValueError):apply(s,r,{a["facade"]:"wrong"})
        fixed,report=apply(s,r,{a["facade"]:a["contact_fingerprint"]})
        self.assertEqual(r,old)
        self.assertGreater(report[0]["new_windows"],0)
        for t in TIERS:
            f=fixed[t]["plan"]["architecture"]["facades"][0]
            self.assertFalse(f["party"])
            self.assertTrue(f["stage24_partial_contact"]["source_party"])
            self.assertTrue(all(o["u"]>=18.75-1e-6 and o["role"]=="window" for o in f["openings"]))
            self.assertEqual(f["openings"],fixed["Near"]["plan"]["architecture"]["facades"][0]["openings"])
        self.assertEqual(fixed,apply(s,r,{a["facade"]:a["contact_fingerprint"]})[0])
    def test_complete_contact_and_unknown_context_rejected(self):
        s,r=self.fixture();s["obstacles"][0]["exterior"]=[[0,-3],[32,-3],[32,0],[0,0]]
        a=assess(s,r)[0]
        self.assertEqual(a["decision"],"retain_whole_wall")
        with self.assertRaises(ValueError):apply(s,r,{a["facade"]:a["contact_fingerprint"]})
        del s["obstacles"]
        with self.assertRaises(ValueError):assess(s,r)
