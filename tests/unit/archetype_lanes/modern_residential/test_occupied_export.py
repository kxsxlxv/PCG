import unittest
from pcg.archetype_lanes.modern_residential.occupied_export import canonical,tier_recipe,encode,roundtrip,TIERS,BUDGETS

class OccupiedExport(unittest.TestCase):
    def spec(self):
        return dict(building_id="osm:way:836715206",archetype="stacked_frame",use="apartments",roof="flat",
            floors=18,eave_m=54.,top_m=54.,seed=42,observed_height=False,party_edges=[],geo=dict(observations_osm={}),
            footprint=dict(exterior=[(0,0),(60,0),(60,24),(0,24)],holes=[]))
    def test_roundtrip(self):
        s=self.spec();c=canonical(s)
        self.assertEqual(len(c["accesses"]),1)
        self.assertEqual(len(c["guards"]),4)
        for tier in TIERS:
            r=tier_recipe(s,c,tier);blob,_=encode(r);a=roundtrip(blob,r)
            self.assertLessEqual(a["triangles"],BUDGETS[tier])
            self.assertEqual(sum(o.get("access_kind")=="terrace" for f in r["plan"]["architecture"]["facades"] for o in f["openings"]),int(tier!="Far"))
            self.assertEqual(sum(p["role"]=="cutout_balcony" for p in r["plan"]["parts"]),0 if tier=="Far" else 4)
            self.assertEqual(blob,encode(r)[0])
            with self.assertRaises(ValueError):roundtrip(blob[:-1],r)
    def test_reject_party(self):
        s=self.spec();s["party_edges"]=[(0,0)]
        with self.assertRaises(ValueError):canonical(s)
