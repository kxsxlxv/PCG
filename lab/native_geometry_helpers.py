"""Renderer-independent original PCG fixture and geometry functions.
Extracted unchanged from zero_reference_grammar, zero_roof_construction,
zero_alpha_cutout and zero_antenna_cards at 57018dc. No EGL imports.
"""
import math
import numpy as np
import trimesh
from pcg.footprint import Footprint
from pcg.reference_grammar import RULES

PERIOD={"roof":2.4,"balcony":.48,"lattice":.65}
N=256
GRID=4
SIZE=N*GRID
TYPES=(("yagi",1.58,1.85),("mast",.82,2.1),("loop",1.20,1.72),("double_yagi",1.65,2.12),
       ("dish_white",.91,.86),("dish_grey",.82,.81),("dish_aged",.96,.89),("dish_small",.69,.67))

def fixtures(variant):
    # Authored metric inputs informed by donor aspect ratios and periodicities.
    # Not copied donor footprints, heights or identified building series.
    spec=((72.,15.,5,'flat',0.),(116.,14.,11,'flat',0.),(93.,16.,13,'flat',0.),
          (48.,20.,17,'flat',0.),(52.,18.,22,'flat',0.),(18.,14.,2,'hip',2.4),
          (38.,15.,6,'flat',0.),(60.,20.,1,'gable',2.4))
    for i,(name,(w,d,n,roof,rise)) in enumerate(zip(RULES,spec)):
        holes=[];party=()
        if variant:w*=.76+.08*(i%3);d*=1.10;n+=1 if i not in (5,7) else 0
        outer=[(0,0),(w,0),(w,d),(0,d)]
        if variant and i==2:outer=[(0,0),(w,0),(w,d),(w*.48,d),(w*.48,d*1.65),(0,d*1.65)]
        if variant and i==4:outer=[(0,0),(w*.5,0),(w*.5,d*.18),(w,d*.18),(w,d),(0,d)]
        if variant and i==6:
            holes=[[(w*.28,d*.30),(w*.72,d*.30),(w*.72,d*.70),(w*.28,d*.70)]]
        if variant and i==7:roof='flat';rise=0.
        if variant:
            a=math.radians(17 if i%2==0 else -23);R=np.array([[math.cos(a),-math.sin(a)],[math.sin(a),math.cos(a)]])
            outer=(np.asarray(outer)@R.T).tolist();holes=[(np.asarray(h)@R.T).tolist() for h in holes]
        f=Footprint(f'reference30:{name}:{variant}',outer,holes)
        if variant and i==0:party=((0,1),)
        eave=n*RULES[name].pitch;top=eave+rise
        # All geometry and renderer coordinates stay within local float range.
        off=[float((i%3-1)*142),float((i//3-1)*86),0.]
        yield dict(id=f'{name}_{variant}',rule=name,footprint=f,floors=n,eave=eave,top=top,roof=roof,party=party,offset=off)


def solid(v,f):
    m=trimesh.Trimesh(vertices=np.asarray(v,float),faces=np.asarray(f,int),process=False)
    assert m.is_watertight and m.is_winding_consistent and m.volume>1e-10
    assert np.all(m.area_faces>1e-10)
    return m


def require_connected_faces(m):
    """Reuse Trimesh edge-based face adjacency, without optional graph engines.
    For these small solids a direct reachability walk is sufficient.
    """
    neighbors=[[] for _ in m.faces]
    for a,b in m.face_adjacency:
        neighbors[a].append(b);neighbors[b].append(a)
    assert neighbors
    seen={0};todo=[0]
    while todo:
        for b in neighbors[todo.pop()]:
            if b not in seen:
                seen.add(b);todo.append(b)
    assert len(seen)==len(m.faces),(len(seen),len(m.faces))


def swept_pipe(path,radius=.05,n=6):
    """Small explicit convex-section sweep. Existing box recipe cannot form
    a continuous elbow. Ring frames use the bisector of adjacent segments.
    The path is planar YZ and has no reversals. Trimesh validates topology.
    """
    p=np.asarray(path,float);delta=np.diff(p,axis=0)
    lengths=np.linalg.norm(delta,axis=1);assert np.all(lengths>2*radius)
    t=delta/lengths[:,None];assert np.max(np.abs(t[:,0]))<1e-9
    rings=[]
    for i,a in enumerate(p):
        direction=t[0] if i==0 else t[-1] if i==len(p)-1 else t[i-1]+t[i]
        direction/=np.linalg.norm(direction)
        cross=np.cross(direction,[1.,0.,0.])
        miter=1. if i in (0,len(p)-1) else 1./np.dot(direction,t[i-1])
        assert miter<1.5
        rings.extend(a+radius*(np.cos(j*2*np.pi/n)*np.array([1.,0.,0.])+
                    np.sin(j*2*np.pi/n)*miter*cross) for j in range(n))
    faces=[]
    for i in range(len(p)-1):
        for j in range(n):
            a=i*n+j;b=i*n+(j+1)%n
            faces.extend([(a,b,b+n),(a,b+n,a+n)])
    for j in range(1,n-1):
        faces.extend([(0,j+1,j),((len(p)-1)*n,(len(p)-1)*n+j,(len(p)-1)*n+j+1)])
    m=solid(rings,faces)
    # Every sample has the expected cross-section and connected topology.
    require_connected_faces(m)
    return m.vertices[m.faces]


def strip(points,height,period,closed=False):
    p=np.asarray(points,float);assert p.ndim==2 and p.shape[1]==3
    assert np.isfinite(p).all() and height>0 and period>0
    if closed:p=np.concatenate((p,p[:1]))
    lengths=np.linalg.norm(np.diff(p[:,:2],axis=0),axis=1)
    assert np.all(lengths>1e-6)
    d=np.r_[0.,np.cumsum(lengths)]
    # Whole repeat count at closed seam; same phase on adjacent segments.
    actual=d[-1]/max(1,round(d[-1]/period)) if closed else period
    u=d/actual;v=[];uv=[];f=[]
    for i in range(len(lengths)):
        a,b=p[i:i+2];j=len(v)
        v.extend((a,b,b+[0,0,height],a+[0,0,height]))
        uv.extend(((u[i],0),(u[i+1],0),(u[i+1],1),(u[i],1)))
        f.extend(((j,j+1,j+2),(j,j+2,j+3)))
    v=np.asarray(v,np.float32);uv=np.asarray(uv,np.float32);f=np.asarray(f,np.uint32)
    assert np.all(np.linalg.norm(np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]]),axis=1)>1e-8)
    assert len(f)==2*len(lengths)
    for i in range(len(lengths)-1):
        np.testing.assert_array_equal(v[4*i+1],v[4*(i+1)])
        assert uv[4*i+1,0]==uv[4*(i+1),0]
    if closed:
        np.testing.assert_array_equal(v[0],v[-3])
        assert abs(float(uv[-3,0])-round(float(uv[-3,0])))<1e-5
    return v,uv,f,dict(length_m=float(d[-1]),repeat_m=float(actual),segments=len(lengths),closed=closed)


def quad(anchor,direction,k):
    name,w,h=TYPES[k];a=np.asarray(anchor,float);d=np.asarray(direction,float)
    assert abs(np.linalg.norm(d)-1)<1e-6 and abs(d[2])<1e-7
    if k<4:a=a-d*w/2
    v=np.array([a,a+d*w,a+d*w+[0,0,h],a+[0,0,h]],np.float32)
    i,j=divmod(k,GRID)
    u0=(j*N+7.5)/SIZE;u1=(j*N+248.5)/SIZE
    top=(i*N+7.5)/SIZE;bottom=(i*N+248.5)/SIZE
    # Export helper accepts GL convention V up, readback returns image V down.
    uv=np.array([[u0,1-bottom],[u1,1-bottom],[u1,1-top],[u0,1-top]],np.float32)
    f=np.array([[0,1,2],[0,2,3]],np.uint32)
    return v,uv,f
