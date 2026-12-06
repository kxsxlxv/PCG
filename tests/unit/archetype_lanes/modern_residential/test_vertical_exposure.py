"""Synthetic geometry with exact approved case IDs, not real neighbor survey."""
import unittest
from copy import deepcopy
from pcg.archetype_lanes.modern_residential.vertical_exposure import upper_band,HOST,NEIGHBOR,TIERS
class VerticalExposure(unittest.TestCase):
    def fixture(self):
        src=dict(building_id=HOST,use="apartments",floors=7,eave_m=21.,obstacles=[dict(exterior=[[0,-3],[20,-3],[20,0],[0,0]],holes=[])])
        f=dict(id=HOST+":facade:0:1",start=[0.,0.],end=[20.,0.],length=20.,outward=[0.,-1.],party=True,courtyard=False,openings=[])
        profile=dict(id="apartments",window_width=1.5,window_height=1.6,sill=.7,spacing=3.,margin=.4,door_width=1.35,door_height=2.2,recess=.15)
        plan=dict(id=HOST,use="apartments",architecture=dict(profile=profile,floor_levels=[i*3. for i in range(8)],facades=[f]),parts=[])
        r={t:dict(plan=deepcopy(plan),keys=[]) for t in TIERS}
        m=dict(id=NEIGHBOR,is_part=False,overlap_host_m2=0.,observations_osm={"building:levels":"1","roof:shape":"flat"})
        receipt=dict(id=HOST,host_observations={"building:levels":"7"},party_facades=[dict(facade=f["id"],contacts=[dict(match_status="unique",index=0,fraction=1.,exact_matches=[m])])])
        return src,r,receipt
    def test_preserve_lower_contact(self):
        s,r,c=self.fixture();base=deepcopy(r);a,q=upper_band(s,r,c)
        self.assertEqual(r,base)
        self.assertEqual(q["first_exposed_floor"],2)
        self.assertGreater(q["new_window_count"],0)
        self.assertFalse(q["metadata"]["production_eligible"])
        for t in TIERS:
            fs=a[t]["plan"]["architecture"]["facades"][0]
            self.assertTrue(all(o["floor"]>=2 and o["z"]>=6 for o in fs["openings"]))
            self.assertEqual(a[t],a["Near"])
    def test_unknown_or_explicit_firewall_rejected(self):
        s,r,c=self.fixture()
        c["party_facades"][0]["contacts"][0]["exact_matches"][0]["observations_osm"]["firewall"]="yes"
        with self.assertRaises(ValueError):upper_band(s,r,c)
        s,r,c=self.fixture();c["party_facades"][0]["contacts"][0]["match_status"]="ambiguous"
        with self.assertRaises(ValueError):upper_band(s,r,c)
