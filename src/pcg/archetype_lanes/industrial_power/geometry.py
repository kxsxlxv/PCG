"""A07 deterministic local-metric industrial geometry V1 (visual, not engineering).
Each primitive is an oriented closed surface; intentional overlaps at beam joints.
No GIS classification, fake floors, global shader layout or PCS1 record changes.
"""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import math
import random

families = ("CT01", "CT02", "CH01", "CH02", "CH03")
TIERS = ("Near", "Lite", "Far")
TAU = math.tau
V = tuple[float, float, float]


def sub(a, b): return tuple(x-y for x,y in zip(a,b))
def add(a, b): return tuple(x+y for x,y in zip(a,b))
def mul(a, s): return tuple(x*s for x in a)
def dot(a, b): return sum(x*y for x,y in zip(a,b))
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def unit(a):
    n = math.sqrt(dot(a,a))
    if n <= 1e-12: raise ValueError("zero vector")
    return mul(a, 1/n)


@dataclass(frozen=True)
class ComponentSpec:
    id: str
    family: str
    height: float
    diameter: float  # base envelope diameter (circumscribed for lattice/clad)
    seed: int = 0
    age: float = .4
    paint: str = "bare"  # intent only; no material rendering claim
    origin: V = (0.,0.,0.)
    provenance: str = "synthetic"
    schema: int = 1

    def __post_init__(self):
        if not isinstance(self.id,str) or not self.id or len(self.id)>128: raise ValueError("id")
        if self.family not in families or self.schema != 1: raise ValueError("family/schema")
        if type(self.seed) is not int or not -(2**63)<=self.seed<2**63: raise ValueError("seed")
        if self.provenance != "synthetic": raise ValueError("real GIS adapter not yet supported")
        if self.paint not in ("bare","bands","crown","checker"): raise ValueError("paint")
        if type(self.origin) is not tuple or len(self.origin)!=3: raise ValueError("origin")
        vals=(self.height,self.diameter,self.age,*self.origin)
        if any(type(x) not in (int,float) or not math.isfinite(x) for x in vals): raise ValueError("finite dimensions")
        if not 10<=self.height<=250 or not .75<=self.diameter<=150 or not 0<=self.age<=1: raise ValueError("dimensions")
        ratio=self.height/self.diameter
        lo,hi={"CT01":(.8,2.),"CT02":(.7,2.),"CH01":(6.,30.),"CH02":(6.,35.),"CH03":(4.,15.)}[self.family]
        if not lo<=ratio<=hi: raise ValueError("family aspect ratio")


def rng(spec, label):
    raw=f"A07/v1|{spec.id}|{spec.seed}|{label}".encode()
    return random.Random(int.from_bytes(hashlib.sha256(raw).digest()[:8],"big"))


@dataclass(frozen=True)
class Plan:
    spec: ComponentSpec
    # (normalized height, outer radius in meters); analytic CT01 uses throat anchor
    profile: tuple[tuple[float,float], ...]
    throat: float
    intake: float
    thickness: float
    bays: int
    levels: int
    flues: int
    phase: float
    material_intent: tuple[tuple[str,float], ...]


def canonical_plan(s: ComponentSpec) -> Plan:
    g=rng(s,"geometry"); m=rng(s,"material")
    R=s.diameter/2
    if s.family=="CT01":
        intake=g.uniform(.075,.12)
        throat=g.uniform(.70,.88)
        rt=R*g.uniform(.52,.70)
        top=rt*g.uniform(1.015,1.14)
        profile=((intake,R*.985),(throat,rt),(1.,top))
        thick=max(.12,R*.012); bays=g.choice((16,24)); levels=0; flues=0
    elif s.family=="CT02":
        intake=g.uniform(.12,.19); throat=1.
        profile=((intake,R*.94),(.40,R*.73),(1.,R*g.uniform(.51,.68)))
        thick=max(.035,R*.003); bays=g.choice((12,16)); levels=g.choice((4,5,6)); flues=0
    elif s.family=="CH01":
        intake=0.; throat=1.
        top=R*g.uniform(.48,.75)
        profile=((0.,R),(.07,R*.97),(.80,top*1.12),(1.,top))
        thick=max(.08,top*.13); bays=0; levels=0; flues=1
    elif s.family=="CH02":
        intake=0.; throat=1.
        top=R*g.uniform(.58,.88)
        profile=((0.,R),(.17,R),(.22,top),(1.,top))
        thick=max(.025,top*.065); bays=0; levels=g.choice((2,3,4)); flues=1
    else:
        intake=0.; throat=1.
        profile=((0.,R*.95),(.20,R*.85),(.90,R*.65),(1.,R*.65))
        thick=max(.025,R*.008); bays=4; levels=g.choice((5,6,7)); flues=g.choice((1,2))
    intent=(("age",s.age),("seed01",m.random()),("paint_phase",m.random()))
    return Plan(s,profile,throat,intake,thick,bays,levels,flues,0.,intent)


def radius_slope(p, t):
    for (a,ra),(b,rb) in zip(p.profile,p.profile[1:]):
        if t<=b+1e-12:
            if p.spec.family=="CT01":
                rt=p.profile[1][1]; zt=p.throat
                end=ra if t<=zt else rb
                anchor=a if t<=zt else b
                k=(end*end-rt*rt)/(anchor-zt)**2
                r=math.sqrt(rt*rt+k*(t-zt)**2)
                return r,k*(t-zt)/r/p.spec.height
            f=(t-a)/(b-a)
            return ra+(rb-ra)*f,(rb-ra)/(b-a)/p.spec.height
    raise ValueError("profile outside")


@dataclass(frozen=True)
class Vertex:
    position: V
    normal: V
    uv: tuple[float,float]


@dataclass(frozen=True)
class Primitive:
    role: str
    name: str
    triangles: tuple[tuple[Vertex,Vertex,Vertex],...]


@dataclass(frozen=True)
class Mesh:
    family: str
    tier: str
    primitives: tuple[Primitive,...]

    @property
    def triangles(self): return sum(len(x.triangles) for x in self.primitives)
    @property
    def roles(self): return tuple(sorted({x.role for x in self.primitives}))
    @property
    def bounds(self):
        points=[v.position for x in self.primitives for tri in x.triangles for v in tri]
        return tuple(min(q[i] for q in points) for i in range(3)),tuple(max(q[i] for q in points) for i in range(3))


def polar(r, theta, z): return (r*math.cos(theta),r*math.sin(theta),z)


def shell(name, role, inner_role, radii, n, thickness, ref_r):
    """Annular hollow shell; radii=(z,r,dr/dz). All normals explicit.
    Separate inner/outer/rim roles; no triangles bridge the aperture.
    UV circumference reference fixed over LOD. Two seam corners duplicated.
    """
    if n<3 or len(radii)<2: raise ValueError("shell samples")
    out=[]; inside=[]; rim=[]
    def vertex(k,j,inner):
        z,r,d=radii[k]; a=TAU*(j%n)/n
        rr=r-thickness if inner else r
        if rr<=0: raise ValueError("nonpositive bore")
        nn=unit((math.cos(a),math.sin(a),-d))
        return Vertex(polar(rr,a,z),mul(nn,-1) if inner else nn,(TAU*ref_r*j/n,z))
    for k in range(len(radii)-1):
        for j in range(n):
            a,b,c,d=(vertex(k,j,False),vertex(k,j+1,False),vertex(k+1,j+1,False),vertex(k+1,j,False))
            out.extend(((a,b,c),(a,c,d)))
            a,b,c,d=(vertex(k,j,True),vertex(k,j+1,True),vertex(k+1,j+1,True),vertex(k+1,j,True))
            inside.extend(((a,c,b),(a,d,c)))
    for k,top in ((0,False),(len(radii)-1,True)):
        nn=(0.,0.,1. if top else -1.)
        for j in range(n):
            def v(inner,l):
                q=vertex(k,l,inner).position
                return Vertex(q,nn,(q[0],q[1]))
            a,b,c,d=v(False,j),v(False,j+1),v(True,j+1),v(True,j)
            rim.extend(((a,b,c),(a,c,d)) if top else ((a,c,b),(a,d,c)))
    return (Primitive(role,name+"/outer",tuple(out)),Primitive(inner_role,name+"/inner",tuple(inside)),Primitive(role,name+"/rim",tuple(rim)))


def beam(name,role,a,b,width,n=4):
    """Closed straight prism, n=4 square (rotated 45deg) or n=3 triangle."""
    direction=unit(sub(b,a))
    u=unit(cross(direction,(0.,0.,1.) if abs(direction[2])<.9 else (0.,1.,0.)))
    v=cross(direction,u)
    rad=width/math.sqrt(2) if n==4 else width/math.sqrt(3)
    rings=[tuple(add(c,add(mul(u,rad*math.cos(TAU*i/n)),mul(v,rad*math.sin(TAU*i/n)))) for i in range(n)) for c in (a,b)]
    tris=[]
    def face(points):
        # Shared UV basis for both triangles of a quad or a cap fan.
        x,y,z=points[:3]
        nn=unit(cross(sub(y,x),sub(z,x)))
        tangent=unit(sub(y,x)); bitan=cross(nn,tangent)
        verts=[Vertex(q,nn,(dot(sub(q,x),tangent),dot(sub(q,x),bitan))) for q in points]
        return [(verts[0],verts[i],verts[i+1]) for i in range(1,len(verts)-1)]
    for i in range(n):
        j=(i+1)%n
        tris.extend(face((rings[0][i],rings[0][j],rings[1][j],rings[1][i])))
    tris.extend(face(tuple(reversed(rings[0]))))
    tris.extend(face(rings[1]))
    return Primitive(role,name,tuple(tris))


def box(name,role,center,size):
    """Metric rectangular solid, 12 triangles, independent face UV bases."""
    if any(v<=0 for v in size): raise ValueError("box size")
    x,y,z=center; a,b,c=(v/2 for v in size)
    pts=((x-a,y-b,z-c),(x+a,y-b,z-c),(x+a,y+b,z-c),(x-a,y+b,z-c),
         (x-a,y-b,z+c),(x+a,y-b,z+c),(x+a,y+b,z+c),(x-a,y+b,z+c))
    tris=[]
    for ids in ((3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)):
        ps=[pts[i] for i in ids]
        u=unit(sub(ps[1],ps[0])); nn=unit(cross(sub(ps[1],ps[0]),sub(ps[2],ps[0])))
        v=cross(nn,u)
        q=[Vertex(p,nn,(dot(sub(p,ps[0]),u),dot(sub(p,ps[0]),v))) for p in ps]
        tris.extend(((q[0],q[1],q[2]),(q[0],q[2],q[3])))
    return Primitive(role,name,tuple(tris))


def sample_profile(p, tier, alternate=False):
    """Retain every anchor. CT01 split around throat, others keep section breaks."""
    spans=({"Near":(7,4),"Lite":(4,2),"Far":(2,1)} if p.spec.family=="CT01" else {"Near":(1,)*3,"Lite":(1,)*3,"Far":(1,)*3})[tier]
    ts=[]
    for i,((a,_),(b,_)) in enumerate(zip(p.profile,p.profile[1:])):
        k=spans[i]+(1 if alternate and p.spec.family=="CT01" else 0)
        ts.extend(a+(b-a)*j/k for j in range(k))
    ts.append(1.)
    return tuple((t*p.spec.height,*radius_slope(p,t)) for t in ts)


def structural_levels(a,b,count,anchors):
    """Snap numerical duplicates to exact architectural anchors, not beam culling."""
    if not a<b or count<1 or any(not a<=x<=b for x in anchors):
        raise ValueError("structural levels")
    fixed=tuple(sorted(set((a,b,*anchors))))
    if any(v-u<1e-10 for u,v in zip(fixed,fixed[1:])):
        raise ValueError("conflicting mandatory anchors")
    candidates=[a+(b-a)*i/count for i in range(1,count)]
    levels=sorted((*fixed,*(x for x in candidates if all(abs(x-y)>1e-10 for y in fixed))))
    if any(v-u<1e-10 for u,v in zip(levels,levels[1:])):
        raise ValueError("degenerate level interval")
    return levels


def panel_levels(a,kink,b,count):
    """Allocate whole bays to each straight profile section; no extra sliver bay."""
    if not a<kink<b or count<2: raise ValueError("panel levels")
    low=max(1,min(count-1,round(count*(kink-a)/(b-a))))
    high=count-low
    return [a+(kink-a)*i/low for i in range(low)]+[kink+(b-kink)*i/high for i in range(high)]+[b]


def generate(p:Plan,tier:str, *, alternate=False) -> Mesh:
    if tier not in TIERS: raise ValueError("tier")
    if type(alternate) is not bool: raise ValueError("alternate")
    s=p.spec; H=s.height; R=s.diameter/2; idx=TIERS.index(tier)
    n=(48,24,16)[idx] if s.family.startswith("CT") else (32,16,12)[idx]
    if alternate: n=(64,32,24)[idx] if s.family.startswith("CT") else (48,24,16)[idx]
    prim=[]
    concrete="a07_ind_concrete"; steel="a07_ind_steel"; clad="a07_ind_clad"; inner="a07_ind_inner"
    def add_shell(name,role,rs,thick,N=n,ir=inner):
        prim.extend(shell(name,role,ir,rs,N,thick,R))
    def ring(name,role,z0,z1,r,thick,N=n):
        add_shell(name,role,((z0,r,0.),(z1,r,0.)),thick,N,role)
    def bar(name,role,a,b,w,N=None):
        prim.append(beam(name,role,a,b,w,(4 if idx<2 or alternate else 3) if N is None else N))
    def fill_deck(N):
        # Visual fill-pack surrogate, not a structural or thermodynamic model:
        # spaced slats on an annular support inside the intake, never cap the mouth.
        rr=R*.78
        z=H*p.intake*.72
        depth=min(.38,H*.007)
        count=(16,10,5)[idx]
        ring("fill_perimeter",inner,z-depth*.5,z+depth*.5,rr+R*.012,rr*.08,N)
        pitch=2*rr/count
        width=pitch*.76
        for j in range(count):
            y=-rr+pitch*(j+.5)
            half=math.sqrt(max(0.,rr*rr-(abs(y)+width*.5)**2))
            prim.append(box(f"fill_slats/{j}",inner,(0.,y,z),(2*half,width,depth*.72)))
    if s.family=="CT01":
        rs=sample_profile(p,tier,alternate)
        add_shell("body",concrete,rs,p.thickness)
        # collar around basin; open intake between collar and shell
        collar_h=H*p.intake*.25
        ring("basin",concrete,0.,collar_h,R,max(.18,R*.055))
        # Raised external crown band follows the upper silhouette and leaves the bore open.
        crown_h=min(.48,H*.008)
        crown_r=rs[-1][1]
        crown_offset=min(.18,R*.006)
        ring("crown",concrete,H-crown_h,H-.015,crown_r+crown_offset,crown_offset+p.thickness*.65)
        # Keep the inlet rhythm legible from far away without retaining all Near beams.
        count=p.bays if idx<2 else max(12,p.bays//2)
        for j in range(count):
            angle=TAU*j/count
            # Axis-aligned lower face and upper face kept at exact z with vertical piers;
            # staggered V option deferred until tilted end clipping can be audited.
            r=rs[0][1]-p.thickness*.5
            bar(f"pier/{j}",concrete,polar(r,angle,0.),polar(r,angle,H*p.intake),R*.043)
        fill_deck(n)
    elif s.family=="CT02":
        # Cladding is polygonal and coincides with canonical structural bays.
        N=p.bays
        rs=sample_profile(p,tier,alternate)
        add_shell("cladding",clad,rs,p.thickness,N)
        collar_h=H*p.intake*.27
        ring("basin",concrete,0.,collar_h,R,R*.055,N)
        # Crown flashing and base band are polygonal like the actual cladding.
        top_r=rs[-1][1]
        ring("crown",clad,H-min(.35,H*.007),H-.015,top_r+R*.009,R*.009+p.thickness*.65,N)
        level_count=p.levels if idx<2 or alternate else max(3,p.levels-2)
        ts=panel_levels(p.intake,.4,1.,level_count)
        # ring vertices inset from maximum footprint; braces overlap node joints only.
        w=R*.023
        def node(t,j):
            r=R*.96 if t==0. else radius_slope(p,t)[0]+w*.60
            return polar(r,TAU*(j%N)/N,H*t)
        for j in range(N):
            # vertical segment at ground to maintain exact bbox, then structural ribs
            q=node(p.intake,j)
            a=(q[0],q[1],0.)
            bar(f"support/{j}",steel,a,q,w*1.35)
            for k,(t,u) in enumerate(zip(ts,ts[1:])):
                bar(f"rib/{j}/{k}",steel,node(t,j),node(u,j),w)
                bar(f"brace/{j}/{k}",steel,node(t,j),node(u,j+1),w*.60)
                if idx==0 or (alternate and idx==1):
                    bar(f"cross/{j}/{k}",steel,node(t,j+1),node(u,j),w*.60)
            for k,t in enumerate(ts):
                # move top ring/brace centers below height so end cross sections never protrude
                # (final output clips below in bounded helper; centerline envelope preserved).
                if idx==2 and not alternate and k not in (0,len(ts)-1) and k%2: continue
                bar(f"belt/{j}/{k}",steel,node(t,j),node(t,j+1),w*.85)
        fill_deck(N)
    elif s.family in ("CH01","CH02"):
        role=concrete if s.family=="CH01" else steel
        rs=sample_profile(p,tier,alternate)
        add_shell("shaft",role,rs,p.thickness)
        # Real annular lip, inside aligned with body bore; avoid coincident inner wall.
        # Add separate raised collars outside the continuous shaft with a small radial gap
        # only for visual flange geometry. Lip geometry itself is body rim.
        # Low annular plinth stays inside original footprint, with shaft embedded.
        foot_h=min(.65,H*.012)
        ring("footing",concrete,0.,foot_h,R*1.008,max(.08,R*.12),n)
        lip_h=min(.35,H*.007)
        lip_r=rs[-1][1]
        lip_offset=min(.10,R*.035)
        ring("crown",role,H-lip_h,H-.015,lip_r+lip_offset,lip_offset+p.thickness*.65,n)
        if s.family=="CH02":
            for k in range(p.levels):
                if idx==2 and k not in (0,p.levels-1): continue
                t=.28+.64*(k+1)/(p.levels+1)
                r,_=radius_slope(p,t)
                # very shallow solid annular collar intersects shaft deliberately
                h=min(.10,H*.0015)
                ring(f"flange/{k}",steel,H*t-h/2,H*t+h/2,r*1.035,r*.055,n)
    else:
        N=4
        w=R*.075
        top=H*.90
        ts=structural_levels(0.,.90,p.levels,(.20,))
        def node(t,j): return polar(radius_slope(p,t)[0],TAU*(j%N)/N,H*t)
        for j in range(N):
            for k,(a,b) in enumerate(zip(ts,ts[1:])):
                x,y=node(a,j),node(b,j)
                # bottom vertical shoe; tapered structural member begins above ground
                if k==0:
                    z=min(y[2]*.25,w)
                    shoe=(x[0],x[1],z)
                    bar(f"shoe/{j}",steel,x,shoe,w)
                    # Visible pedestal at each leg, contained in the surveyed envelope.
                    pad_h=min(.35,H*.01)
                    sx,sy=(R*.10,R*.15) if j%2==0 else (R*.15,R*.10)
                    prim.append(box(f"pedestal/{j}",concrete,(x[0],x[1],pad_h*.5),(sx,sy,pad_h)))
                    x=shoe
                bar(f"leg/{j}/{k}",steel,x,y,w)
                bar(f"brace/{j}/{k}",steel,(x[0],x[1],x[2]+(w if k==0 else 0.)),node(b,j+1),w*.45)
                if idx==0:
                    q=node(a,j+1)
                    if k==0: q=(q[0],q[1],q[2]+w*1.5)
                    bar(f"cross/{j}/{k}",steel,q,y,w*.45)
            for k,t in enumerate(ts[1:],1):
                bar(f"belt/{j}/{k}",steel,node(t,j),node(t,j+1),w*.60)
        # Flues within smallest square frame inradius. Separate apertures.
        rr=R*(.20 if p.flues==1 else .135)
        offsets=(0.,) if p.flues==1 else (-R*.17,R*.17)
        for j,dx in enumerate(offsets):
            ss=shell(f"flue/{j}",steel,inner,((0.,rr,0.),(H,rr,0.)),n,max(.025,rr*.08),rr)
            for piece in ss:
                moved=tuple(tuple(Vertex(add(v.position,(dx,0.,0.)),v.normal,v.uv) for v in tri) for tri in piece.triangles)
                prim.append(Primitive(piece.role,piece.name,moved))
    # CT02/CH03 beam end caps can extend slightly beyond the canonical height
    # or ground plane. Rebuild only beam primitives with centerline constrained by
    # their full cross section using a uniform affine Z remap of that primitive.
    # Do NOT clamp individual vertices (would collapse faces/normals).
    fixed=[]
    for piece in prim:
        zs=[v.position[2] for tri in piece.triangles for v in tri]
        low,high=min(zs),max(zs)
        if low < -1e-9 or high > H+1e-9:
            a=max(0.,low); b=min(H,high)
            factor=(b-a)/(high-low)
            if factor<=0: raise ValueError("beam outside bounds")
            tris=tuple(tuple(Vertex((v.position[0],v.position[1],a+(v.position[2]-low)*factor),
                             unit((v.normal[0],v.normal[1],v.normal[2]/factor)),v.uv) for v in tri) for tri in piece.triangles)
            fixed.append(Primitive(piece.role,piece.name,tris))
        else: fixed.append(piece)
    return Mesh(s.family,tier,tuple(fixed))
