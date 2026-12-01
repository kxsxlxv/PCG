from copy import deepcopy
import unittest
from pcg.archetype_lanes.modern_residential.ground_sectional import conflicts,repair

def fixture():
    fid="b:facade:0:1";mid=fid+":sectional:6"
    f=dict(id=fid,start=[0.,0.],end=[8.,0.],length=8.,outward=[0.,-1.],party=False,courtyard=False,openings=[dict(id="w",floor=0,u=1.,z=.8,width=1.2,height=1.2)])
    points=[[.5,.015,.08],[3.,-.045,2.35],[.5,-.045,2.35]]
    p=dict(module=mid,role="sectional",kind="detail",family="painted_trim",triangles=[points]*12)
    return dict(plan=dict(use="apartments",architecture=dict(floor_levels=[0.,3.,6.],facades=[f]),parts=[p]),keys=[[mid,"sectional",-1]])

class GroundSectionalTest(unittest.TestCase):
    def test_exact(self):
        r=fixture();old=deepcopy(r);rows=conflicts(r)
        self.assertEqual(len(rows),1)
        out,report=repair(r,[rows[0]["key"]])
        self.assertEqual(out["plan"]["parts"],[])
        self.assertEqual(out["keys"],[])
        self.assertEqual(r,old)
    def test_nonconflict(self):
        for change in ("party","upper","clear","other"):
            r=fixture();f=r["plan"]["architecture"]["facades"][0]
            if change=="party":f["party"]=True
            if change=="upper":r["plan"]["parts"][0]["triangles"]=[[[x,y,z+3] for x,y,z in tri] for tri in r["plan"]["parts"][0]["triangles"]]
            if change=="clear":f["openings"][0]["u"]=5.
            if change=="other":r["plan"]["parts"][0]["role"]="balcony_guard"
            self.assertEqual(conflicts(r),[])
            with self.assertRaises(ValueError):repair(r,r["keys"])
