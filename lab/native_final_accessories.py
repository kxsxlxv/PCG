"""Stage35 full external accessory lane, after immutable Stage33 and stack checks.
Add supported facade equipment only to free facade piers. No shell, window,
balcony or pre-existing module changes. All dimensions in metres.
"""
from collections import Counter
import hashlib
import numpy as np
from shapely.geometry import Polygon,Point,LineString
from unified_detail import wall_box,roof_planes,height_at
from native_geometry_helpers import quad,TYPES
from native_refinement import recipe

EPS=1e-6
def seed(*x):
    return int.from_bytes(hashlib.sha256("|".join(map(str,x)).encode()).digest()[:8],"little")

def extend(record,v,ref,parts,modules,emit):
    before=(sum(len(p["triangles"]) for p in parts if p.get("near",True)),sum(len(p["triangles"]) for p in parts if p["primary"]))
    near,lite=before
    bid=record["footprint"]["building_id"];host=v.mass.shell
    from pcg.footprint import Footprint
    polygon=Footprint(**record["footprint"]).polygon()
    cap=min(1800,v.max_triangles);accepted=[];rejected=Counter();checks=0
    # Use both LODs' union of envelopes, so a placement is valid in either.
    grouped={}
    for p in parts:
        if p["kind"]!="shell":grouped.setdefault(p["module"],[]).append(np.asarray(p["triangles"]).reshape(-1,3))
    obstacles=[np.concatenate(t) for t in grouped.values()]
    walls=[w for w in v.plan.facades if not w.party and not w.courtyard]
    openings={}
    for w in walls:
        rr=[]
        for o in w.openings:
            pair=record["pairs"].get(o.id)
            rr.extend([pair["door"],pair["window"]] if pair else [(o.u,o.z,o.u+o.width,o.z+o.height)])
        rr.extend(e.rect for e in ref.entries if e.facade==w.id)
        openings[w.id]=rr
    def axes(w):
        return (np.asarray(w.end)-w.start)/w.length,np.asarray(w.outward)
    def local(w,t):
        T,N=axes(w);p=t[...,:2]-w.start
        return np.stack((p@T,p@N,t[...,2]),axis=-1)
    def world(w,u,d,z):return np.asarray(w.point(u,z,-d),float)
    def overlap(a,b,c,d):
        return np.all(np.minimum(b,d)-np.maximum(a,c)>EPS)
    def try_add(w,o,kind,u,z,variant):
        nonlocal near,lite,checks
        key=bid+":final:"+kind+":"+o.id
        # Plan both LODs before testing. A dish card is inclined away from
        # the wall; its textured left-edge bracket meets a solid mount.
        if kind=="facade_dish":
            k=4+variant%4;_,W,H=TYPES[k]
            T,N=axes(w);direction=np.r_[T*.8+N*.6,0.]
            a=world(w,u,.16,z);V,UV,F=quad(a,direction,k)
            # Original atlas bracket touches left card edge at 0.36H.
            zz=z+H*.36
            geom=[("facade_dish_mount","painted_rail",wall_box(w,u-.05,u+.05,0,.19,zz-.045,zz+.045),None),
                  ("cutout_antenna","painted_rail",V[F],UV[F])]
            high=low=geom
        elif kind=="facade_ac":
            W,D,H=.76,.34,.50
            # Reuse the original Stage29 bracket recipes; orient them in
            # facade basis, flipping triangles when the basis is left-handed.
            T,N=axes(w);B=np.column_stack((np.r_[T,0.],np.r_[N,0.],[0,0,1.]))
            origin=world(w,u-W/2,0,z)
            def lane(simple):
                out=[]
                for role,tag,t in recipe("ac",variant%2,(W,D,H),simple,flush_ac=bool(record.get("editor_recovery"))):
                    t=t@B.T+origin
                    if np.linalg.det(B)<0:t=t[:,::-1]
                    out.append(("facade_"+role+"_"+tag,"painted_trim",t,None))
                return out
            high=lane(False);low=high if record.get('editor_recovery') else lane(True)
        else:
            raise ValueError(kind)
        points=np.concatenate([t.reshape(-1,3) for _,_,t,_ in high+low])
        q=local(w,points);lo,hi=q.min(0),q.max(0)
        if not (.09<=lo[0]<hi[0]<=w.length-.09 and lo[2]>=.2 and hi[2]<=v.eave_m-.10 and lo[1]>=-EPS):
            rejected["bounds"]+=1;return False
        # Every mounting envelope must touch the actual wall.
        assert abs(lo[1])<EPS and hi[1]>.10
        rect=[lo[0],lo[2],hi[0],hi[2]]
        for x,y,X,Y in openings[w.id]:
            checks+=1
            if min(rect[2],X+.045)>max(rect[0],x-.045) and min(rect[3],Y+.045)>max(rect[1],y-.045):
                rejected["opening"]+=1;return False
        footprint=Polygon([world(w,x,d,0)[:2] for x,d in ((lo[0],0),(hi[0],0),(hi[0],hi[1]),(lo[0],hi[1]))])
        if footprint.intersection(polygon).area>EPS:
            rejected["host"]+=1;return False
        for obs in obstacles:
            t=local(w,obs);a,b=t.min(0),t.max(0);checks+=1
            # Conservative AABB including all pre-existing components.
            if overlap(lo,hi,a-.025,b+.025):
                rejected["component"]+=1;return False
        N=sum(len(t) for _,_,t,_ in high);L=sum(len(t) for _,_,t,_ in low)
        if near+N>cap or lite+L>cap:
            rejected["budget"]+=1;return False
        for role,family,t,uv in high:
            emit(key,kind,role,family,t,high is low,uv)
        if high is not low:
            for role,family,t,uv in low:
                emit(key,kind,role,family,t,True,uv);parts[-1]["near"]=False
        modules.append(dict(id=key,kind=kind,anchor=None,primary=True,triangles=N,lite_triangles=L,host_opening=o.id))
        obstacles.append(points);near+=N;lite+=L
        accepted.append(dict(id=key,kind=kind,facade=w.id,opening=o.id,variant=variant,local_bounds=[lo.tolist(),hi.tolist()],near=N,lite=L))
        return True
    use=v.archetype.use
    if use in ("apartments","house"):
        # Authored density caps; not an inference about actual building age.
        # Full retrofit archetypes receive more dish variation than other types.
        retrofit=v.archetype.id=="panel_slab"
        for kind in ("facade_dish","facade_ac"):
            limit=(3 if retrofit else 2) if kind=="facade_dish" else (5 if use=="apartments" else 1)
            candidates=[(w,o) for w in walls for o in w.openings if o.role=="window" and (o.floor>0 or use=="house")]
            candidates.sort(key=lambda t:(seed(bid,kind,t[1].id),t[1].id))
            count=0;perwall=Counter()
            for w,o in candidates:
                if count>=limit:break
                if perwall[w.id]>=2:continue
                k=seed(bid,kind,o.id)
                if kind=="facade_ac":
                    attempts=[(o.u+o.width*.5,o.z-.59),(o.u-.47,o.z+.04),(o.u+o.width+.47,o.z+.04)]
                else:
                    W=TYPES[4+k%4][1]*.8
                    attempts=[(o.u-W-.13,o.z+.04),(o.u+o.width+.13,o.z+.04),(o.u+o.width*.5-W*.5,o.z-.99)]
                for u,z in attempts:
                    if try_add(w,o,kind,u,z,int(k%4)):
                        count+=1;perwall[w.id]+=1;break
    # Recover the four original rooftop antenna atlas variants. Keep the
    # Stage33 antenna unchanged; fill only supported, unobstructed roof slots.
    # Per-triangle obstacle bounds avoid treating an entire parapet ring as
    # a solid rectangle across the roof.
    if use in ("apartments","house"):
        planes=roof_planes(v.mass)
        roof_parts=[p for p in parts if p["kind"]!="shell" and p.get("near",True)]
        tri_obstacles=np.concatenate([np.asarray(p["triangles"]) for p in roof_parts],axis=0)
        obs_lo=tri_obstacles.min(1);obs_hi=tri_obstacles.max(1)
        old_cards=[p for p in roof_parts if p["kind"]=="antenna" and p["role"]=="cutout_antenna"]
        existing=set()
        for p in old_cards:
            uv=np.asarray(p["uv"])
            col=int(np.floor(uv[...,0].mean()*4))
            row=int(np.floor((1-uv[...,1].mean())*4))
            existing.add(row*4+col)
        xmin,ymin,xmax,ymax=polygon.bounds
        centers=[(xmin+(xmax-xmin)*x,ymin+(ymax-ymin)*y) for x in (.20,.35,.50,.65,.80) for y in (.22,.40,.60,.78)]
        roof_rows=[]
        for k in range(4):
            if k in existing or near+2>cap:continue
            for x,y in sorted(centers,key=lambda q:seed(bid,"roof-antenna",k,*q)):
                center=Point(x,y)
                if not polygon.buffer(-.30).covers(center):continue
                choices=[A for P,A in planes if P.buffer(1e-7).covers(center)]
                if not choices:continue
                A=choices[0];g=A[:2];ng=np.linalg.norm(g)
                if ng>1e-8:direction=np.r_[[-g[1]/ng,g[0]/ng],0.]
                else:
                    angle=(.23+.67*k)
                    direction=np.array([np.cos(angle),np.sin(angle),0.])
                W,H=TYPES[k][1:]
                ends=np.array([x,y])+np.array([[-W/2],[W/2]])*direction[:2]
                line=LineString(ends)
                if not polygon.buffer(-.25).covers(line):continue
                z=height_at(planes,x,y)
                # The full horizontal foot of a vertical antenna card must
                # lie on the same roof height, including across facet seams.
                samples=np.linspace(ends[0],ends[1],9)
                if max(abs(height_at(planes,*q)-z) for q in samples)>.002:continue
                V,UV,F=quad((x,y,z-.012),direction,k)
                lo,hi=V.min(0),V.max(0)
                checks+=len(obs_lo)
                if np.any(np.all(np.minimum(hi+.035,obs_hi+.035)-np.maximum(lo-.035,obs_lo-.035)>EPS,axis=1)):
                    continue
                key=bid+":final:roof_antenna:"+str(k)
                emit(key,"roof_antenna","cutout_antenna","painted_rail",V[F],True,UV[F])
                modules.append(dict(id=key,kind="roof_antenna",anchor=None,primary=True,triangles=2,lite_triangles=2))
                near+=2;lite+=2
                accepted.append(dict(id=key,kind="roof_antenna",variant=k,anchor=[x,y,z],direction=direction.tolist(),near=2,lite=2))
                obs_lo=np.concatenate([obs_lo,V[F].min(1)]);obs_hi=np.concatenate([obs_hi,V[F].max(1)])
                existing.add(k);break
    assert 0<lite<=near<=cap
    assert near==sum(len(p["triangles"]) for p in parts if p.get("near",True))
    assert lite==sum(len(p["triangles"]) for p in parts if p["primary"])
    return near,lite,dict(added=accepted,rejected=dict(rejected),checks=checks,near_added=near-before[0],lite_added=lite-before[1])
