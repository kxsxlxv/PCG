import unittest
from pcg.archetype_lanes.modern_residential.facade_relief_v3 import pair_candidates,support

class ReliefV3(unittest.TestCase):
    def fixture(self):
        f=dict(id="b:facade:0:0",start=[0,0],end=[15,0],length=15.,outward=[0,-1],party=False,courtyard=False)
        arch=dict(profile=dict(window_width=1.5,spacing=3.,margin=.5),floor_levels=[0,3,6,9,12,15,18])
        # Five centers 1.5,4.5,7.5,10.5,13.5; interior boundaries3,6,9,12.
        zones=[dict(id="v",role="vertical_block",rect=[3,3,9,18],assignment=dict(finish="accent"))]
        ops=[dict(u=u-.75,width=1.5,z=j*3+.6,height=1.6) for u in (1.5,4.5,7.5,10.5,13.5) for j in range(6)]
        return f,arch,zones,ops
    def test_pair(self):
        f,a,z,o=self.fixture();q=pair_candidates(f,a,z,o)
        self.assertEqual(len(q),1);self.assertEqual(q[0]["width"],.48)
        self.assertEqual(q[0]["field_width"],6)
    def test_blocked_aperture(self):
        f,a,z,o=self.fixture();o.append(dict(u=2.8,width=.4,z=9,height=1))
        self.assertEqual(pair_candidates(f,a,z,o),[])
        f["party"]=True
        self.assertEqual(pair_candidates(f,a,z,[]),[])
    def test_support(self):
        f,a,z,o=self.fixture()
        tris=[[[0,0,0],[15,0,0],[15,0,18]],[[0,0,0],[15,0,18],[0,0,18]]]
        plan=dict(parts=[dict(module="b:wall:0:0",role="wall",kind="shell",triangles=tris)])
        self.assertAlmostEqual(support(f,plan).area,270.)
