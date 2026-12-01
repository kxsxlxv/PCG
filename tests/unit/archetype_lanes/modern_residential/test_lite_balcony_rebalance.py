import unittest
from copy import deepcopy
from pcg.archetype_lanes.modern_residential.lite_balcony_rebalance import rebalance,assemblies

class LiteRebalanceTest(unittest.TestCase):
    def test_no_proven_balconies(self):
        r=dict(plan=dict(parts=[],architecture=dict(facades=[])),keys=[])
        old={"Near":deepcopy(r),"Lite":deepcopy(r),"Far":deepcopy(r)}
        new,report=rebalance(old)
        self.assertEqual(new,r)
        self.assertEqual(report["decision"],"no_proven_subset")
        self.assertEqual(old["Lite"],r)
    def test_incomplete_assembly_fails(self):
        r=dict(plan=dict(parts=[dict(module="f:balcony:0:1",role="slab",assembly="f:balcony:0:1",triangles=[])],architecture=dict(facades=[])),keys=[])
        with self.assertRaises(ValueError):assemblies(r)
