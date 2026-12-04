"""Real parking CPU transport, stable fixture identity and negative cases."""
import unittest
import numpy as np
from pcg.footprint import Footprint
from pcg.archetype_lanes.garages.parking import mesh
from pcg.archetype_lanes.garages.parking_release import generate_parking
from pcg.archetype_lanes.garages.stage24_service import plan_service_lights
from pcg.archetype_lanes.garages.stage24_service_binding import bind_service_ceiling
from test_parking_real import RING

ROLES={"column":1,"wall":1,"deck":2,"roof":3,"parapet":4,"rail":5,"rail_post":5}
def arrays(solids,tier):
    tris=mesh(solids);roles=sorted({r for r,_ in tris})
    keys={r:i for i,r in enumerate(roles)}
    p=[];n=[];uv=[];l=[]
    for role,points in tris:
        a=np.array(points);normal=np.cross(a[1]-a[0],a[2]-a[0]);normal/=np.linalg.norm(normal)
        p.extend(a);n.extend([normal]*3);uv.extend(a[:,[i for i in range(3) if i!=np.argmax(abs(normal))]])
        l.extend([[keys[role],0]]*3)
    p,n,uv,l=map(lambda a:np.asarray(a,dtype="<f4"),(p,n,uv,l))
    rows=[]
    for role in roles:
        rows.extend([[5,1,1,17],[1,ROLES[role],tier,505],[0]*4,[0]*4])
    rows.extend([[-1,-1,-1,0],[0]*4,[550055,1,1,0]])
    return p,n,uv,l,np.arange(len(p),dtype="<i4"),np.asarray(rows,dtype="<f4"),len(keys)

class ServiceBinding(unittest.TestCase):
    def test_exact_case(self):
        bid="osm:way:1010954712";f=Footprint(bid,RING)
        data=generate_parking(f,(0,3.2000000000000006,6.400000000000001,9.600000000000001),form="inferred_open",allow_inferred_open=True)
        self.assertEqual(data["status"],"OK")
        tiers={t:v["solids"] for t,v in data["tiers"].items()}
        plan=plan_service_lights(bid,tiers)
        signatures=[]
        for i,t in enumerate(("Near","Lite","Far")):
            args=arrays(tiers[t],i);old=[a.copy() for a in args[:-1]]
            l,tab,report=bind_service_ceiling(*args,plan,i)
            self.assertEqual(report["keys_after"]-args[-1],3)
            self.assertEqual(report["triangles"],[3320,1868,296][i])
            self.assertEqual(report["fixture_count"],12)
            self.assertEqual(report["added_triangles"],0)
            self.assertEqual(report["rekeyed_triangles"],21)
            for a,b in zip(args[:-1],old):np.testing.assert_array_equal(a,b)
            np.testing.assert_array_equal(tab[:args[-1]*4],args[-2][:-3])
            np.testing.assert_array_equal(tab[-3:],args[-2][-3:])
            self.assertTrue(np.all(args[1][l[:,0]>=args[-1],2]<-.999))
            signatures.append([(c["fixtures"],c["centers"]) for c in report["ceilings"]])
            bad=list(args);bad[2]=args[2].copy();bad[2][:]+=1
            with self.assertRaises(ValueError):bind_service_ceiling(*bad,plan,i)
        self.assertEqual(signatures[0],signatures[1]);self.assertEqual(signatures[0],signatures[2])
if __name__=="__main__":unittest.main()
