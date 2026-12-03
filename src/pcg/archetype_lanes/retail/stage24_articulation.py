"""Optional Stage24 physical commercial details after semantic-only preflight.

No new shader roles, no glass proxies or invented traversable doors. Inferred
loading shutters/personnel-door panels are opaque visual cues, not surveyed
functional access or emergency-egress certification. Original Far is exact.
"""
from copy import deepcopy
import math
from collections import Counter
from shapely.geometry import Polygon
from .frontage_rework import TIERS,wall_frame,rectangle,rect_overlap,dot
from .occupied_aperture_first import solid
from .occupied_podium import volume

CAP={"Near":2200,"Lite":733,"Far":300}
EPS=1e-7

def footprint(f,u,U,d0,d1):
    a=f["start"];t=[(b-x)/f["length"] for x,b in zip(a,f["end"])];n=f["outward"]
    return Polygon([(a[0]+t[0]*x+n[0]*d,a[1]+t[1]*x+n[1]*d) for x,d in ((u,d0),(U,d0),(U,d1),(u,d1))])

def local_bounds(f,tri):
    a=f["start"];t=[(b-x)/f["length"] for x,b in zip(a,f["end"])];n=f["outward"]
    coords=[(dot([p[0]-a[0],p[1]-a[1]],t),dot([p[0]-a[0],p[1]-a[1]],n),p[2]) for p in tri]
    return tuple(min(p[i] for p in coords) for i in range(3)),tuple(max(p[i] for p in coords) for i in range(3))

def conflicts(bounds,other):
    a,b=bounds;c,d=other
    return all(a[i]<d[i]-EPS and b[i]>c[i]+EPS for i in range(3))

def closed(ts):
    edges=Counter((tuple(a),tuple(b)) for t in ts for a,b in zip(t,t[1:]+t[:1]))
    return bool(edges) and all(n==1 and edges[(b,a)]==1 for (a,b),n in edges.items())

def add_details(source,recipes,audit):
    if set(recipes)!=set(TIERS) or source.get("use")!="retail" or not isinstance(source.get("obstacles"),list):
        raise ValueError("Source/tier contract")
    out=deepcopy(recipes);plans={t:out[t]["plan"] for t in TIERS}
    arch=plans["Near"]["architecture"];levels=arch["floor_levels"]
    bid=source["building_id"]
    assert audit["id"]==bid and all(p["id"]==bid and p["architecture"]==arch for p in plans.values())
    host=Polygon(source["footprint"]["exterior"],source["footprint"].get("holes",[]))
    obstacles=[Polygon(o["exterior"],o.get("holes",[])) for o in source["obstacles"]]
    if not host.is_valid or any(not o.is_valid for o in obstacles):raise ValueError("Invalid source geometry")
    fs={f["id"]:f for f in arch["facades"]};classification={a["facade"]:a["classification"] for a in audit["facades"]}
    assert set(fs)==set(classification)
    allparts=[p for plan in plans.values() for p in plan["parts"] if p.get("kind")!="shell"]
    counts={t:sum(len(p["triangles"]) for p in plans[t]["parts"]) for t in TIERS}
    report=[]

    def clear(f,u,U,z,Z,d,landing=0.):
        if not (.06<=u<U<=f["length"]-.06 and Z>z>=0 and Z<=wall_frame(f,levels)[1]+EPS):return False
        if any(rect_overlap((u,z,U,Z),rectangle(o),.025) for o in f["openings"]):return False
        q=footprint(f,u,U,0.,d)
        if not q.is_valid or q.intersection(host).area>1e-6 or any(q.intersection(x).area>EPS for x in obstacles):return False
        # The panel/canopy may meet the real wall at depth=0, but not a
        # preexisting exterior detail. Conservative 3D local triangle AABB.
        bounds=((u,0.,z),(U,d,Z))
        for p in allparts:
            if any(conflicts(bounds,local_bounds(f,t)) for t in p["triangles"]):return False
        if landing:
            walk=footprint(f,u,U,.03,landing)
            if walk.intersection(host).area>1e-6 or any(walk.intersection(x).area>EPS for x in obstacles):return False
            if any(conflicts(((u,.03,0.),(U,landing,.20)),local_bounds(f,t)) for p in allparts for t in p["triangles"]):return False
        return True

    def add(f,name,role,u,U,z,Z,d,landing=0.):
        if not clear(f,u,U,z,Z,d,landing):return False
        if any(counts[t]+12>CAP[t] for t in ("Near","Lite")):return False
        mid=f["id"]+":stage24:"+name
        p=solid(mid,role,footprint(f,u,U,0.,d),z,Z);p["family"]="painted_trim"
        assert len(p["triangles"])==12 and closed(p["triangles"])
        assert math.isclose(volume(p["triangles"]),(U-u)*(Z-z)*d,rel_tol=2e-4,abs_tol=1e-5)
        for t in ("Near","Lite"):
            plans[t]["parts"].append(deepcopy(p))
            key=(mid,role,-1);out[t]["keys"]=sorted([tuple(k) for k in out[t]["keys"]]+[key])
            counts[t]+=12
        allparts.append(p)
        report.append(dict(facade=f["id"],module=mid,role=role,decision="added",kind=name,
            rect=[u,z,U,Z],depth=d,triangles=12,support="wall_contact",tiers=["Near","Lite"]))
        return True

    for fid,f in sorted(fs.items()):
        kind=classification[fid]
        if f["party"] or f["courtyard"] or abs(wall_frame(f,levels)[0])>EPS:continue
        L=f["length"];pitch=levels[1]-levels[0]
        if kind in ("primary_public","secondary_public"):
            for o in f["openings"]:
                if o["role"]!="door" or o["floor"]!=0:continue
                u=max(.07,o["u"]-.37);U=min(L-.07,o["u"]+o["width"]+.37)
                z=o["z"]+o["height"]+.085;Z=z+.20
                if U-u<o["width"]+.30 or Z>pitch-.06:
                    report.append(dict(facade=fid,entry=o["id"],decision="insufficient_lintel_or_width"));continue
                if not add(f,"entry_canopy:"+o["id"].rsplit(":",1)[-1],"canopy",u,U,z,Z,1.10,1.20):
                    report.append(dict(facade=fid,entry=o["id"],decision="canopy_existing_blocked_or_budget"))
        if kind=="service" and L>=8 and pitch>=3.3:
            # One closed opaque loading shutter; select a safe structural bay
            # with a 4m unobstructed apron, not an asserted truck route.
            for c in sorted([L*i/12 for i in range(2,11)],key=lambda x:abs(x-L*.5)):
                u,U=c-1.6,c+1.6
                if add(f,"inferred_loading_shutter","belt",u,U,.035,min(2.85,pitch-.45),.085,4.0):
                    break
            else:
                report.append(dict(facade=fid,decision="no_clear_loading_bay_or_budget"))
            # A separate closed personnel access panel. Not a certified
            # emergency exit; do not emit glass or change room occupancy.
            for c in sorted([L*i/12 for i in range(1,12)],key=lambda x:(abs(x-L*.20),x)):
                if add(f,"inferred_service_personnel_panel","belt",c-.52,c+.52,.035,min(2.16,pitch-.45),.07,1.5):break
            else:
                report.append(dict(facade=fid,decision="no_clear_personnel_panel_or_budget"))
        # Low relief horizontal finish on long service or sparsely glazed
        # returns; party walls and upper volumes untouched in this pass.
        if kind=="service" and L>=10:
            z=pitch-.36;Z=pitch-.12
            for i in range(min(4,max(1,int(L//8)))):
                n=min(4,max(1,int(L//8)));u=.16+L*i/n;U=L*(i+1)/n-.16
                add(f,"service_fascia:"+str(i),"belt",u,U,z,Z,.065)
    assert out["Far"]==recipes["Far"]
    for t in TIERS:
        assert plans[t]["architecture"]==recipes[t]["plan"]["architecture"]
        assert plans[t]["parts"][:len(recipes[t]["plan"]["parts"])]==recipes[t]["plan"]["parts"]
    return out,dict(id=bid,details=report,triangles=counts,scope="inferred opaque visual details only; no surveyed access, emergency certification or optical changes")
