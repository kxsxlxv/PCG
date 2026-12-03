"""Metric, Z-up reference-derived fixed grammars. No per-instance RNG/text in geometry; frozen layout seed shared with atlas.

Face records are split render vertices; indices and UV0 follow existing PCG2.
Semantic UV1.x is an exact local role index, not a new shared ABI.
"""
from dataclasses import dataclass
import math
import struct
from collections import defaultdict
from .merchandise import layout, PROFILES, WIDTH, HEIGHT

FAMILIES = ("K01", "K02")
TIERS = ("Near", "Lite", "Far")
ROLES = ("base", "body", "panel", "corner", "roof", "fascia", "soffit",
         "frame", "gasket", "glass", "display", "shelf", "hatch", "door",
         "hardware", "shutter", "awning", "lamp", "vent", "sign", "joint")
ROLE_INDEX = {r:i for i,r in enumerate(ROLES)}

@dataclass(frozen=True)
class Spec:
    width: float
    depth: float
    height: float
    roof_width: float
    roof_depth: float
    roof_center_y: float
    sign_z: float
    sign_y: float

SPECS = {
    "K01": Spec(3.40,2.20,2.70,3.94,2.92,-.15,2.84,-1.53),
    "K02": Spec(3.60,2.40,2.86,3.84,2.64,0.,2.57,-1.338),
}

# Material recipes are lane-local only. Values are sRGB, roughness, metalness.
MATERIALS = {
    "k01_casing": ("586973",.47,0.), "k01_apron": ("303d49",.56,0.),
    "k01_frame": ("263136",.39,0.), "k01_wood": ("865b40",.58,0.),
    "k02_panel": ("999b97",.59,0.), "k02_rail": ("41454a",.49,0.),
    "k02_frame": ("c7c7be",.46,0.),"k02_base": ("777b78",.67,0.),
    "rubber": ("252628",.83,0.), "skid": ("353739",.7,0.),
    "roof_membrane": ("494b4b",.80,0.), "silver": ("acb0ad",.42,.56),
    "glass": ("9aa79f",.13,0.), "glass_far": ("46565a",.29,0.), "door_glass": ("46565a",.23,0.),
    "display": ("b6b3a0",.48,0.), "interior": ("55504a",.8,0.),
    "lamp": ("eee7d6",.35,0.), "light_housing": ("807d77",.42,.4),
    "sign": ("f4f2e8",.36,0.),
}
@dataclass(frozen=True)
class Tri:
    material: str
    role: str
    points: tuple
    normal: tuple
    uv: tuple

def sub(a,b): return tuple(x-y for x,y in zip(a,b))
def cross(a,b): return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def unit(a):
    n=math.sqrt(sum(x*x for x in a))
    if n <= 1e-12: raise ValueError("degenerate face")
    return tuple(x/n for x in a)

class Mesh:
    def __init__(self): self.tris=[]
    def triangle(self,p,uv,mat,role):
        self.tris.append(Tri(mat,role,tuple(p),unit(cross(sub(p[1],p[0]),sub(p[2],p[0]))),tuple(uv)))
    def quad(self,p,mat,role,uv=None):
        if uv is None:
            # Metric UV, U along first edge; V along last edge.
            u=math.dist(p[0],p[1]); v=math.dist(p[0],p[3])
            uv=((0,0),(u,0),(u,v),(0,v))
        for inds in ((0,1,2),(0,2,3)):
            self.triangle([p[i] for i in inds],[uv[i] for i in inds],mat,role)
    def box(self,x0,x1,y0,y1,z0,z1,mat,role):
        if not(x0<x1 and y0<y1 and z0<z1): raise ValueError("invalid box")
        a=(x0,y0,z0);b=(x1,y0,z0);c=(x1,y1,z0);d=(x0,y1,z0)
        e=(x0,y0,z1);f=(x1,y0,z1);g=(x1,y1,z1);h=(x0,y1,z1)
        for p in ((a,d,c,b),(e,f,g,h),(a,b,f,e),(b,c,g,f),(c,d,h,g),(d,a,e,h)):
            self.quad(p,mat,role)
    def bevel_box(self,x0,x1,y0,y1,z0,z1,mat,role,r=.004):
        """Closed 6-face/12-edge/8-corner chamfer, outward winding."""
        lo=(x0,y0,z0);hi=(x1,y1,z1);center=tuple((a+b)*.5 for a,b in zip(lo,hi))
        r=min(r,min(b-a for a,b in zip(lo,hi))*.24)
        if r<=0:raise ValueError("invalid bevel")
        def ext(axis,side):return (lo if side==0 else hi)[axis]
        def inner(axis,side):return ext(axis,side)+(r if side==0 else -r)
        def emit(p):
            p=list(p)
            n=cross(sub(p[1],p[0]),sub(p[2],p[0]))
            c=tuple(sum(q[i] for q in p)/len(p) for i in range(3))
            if sum(a*b for a,b in zip(n,sub(c,center)))<0:p.reverse()
            if len(p)==4:self.quad(p,mat,role)
            else:
                u=sub(p[1],p[0]);v=sub(p[2],p[0]);length=math.sqrt(sum(q*q for q in u))
                s=sum(a*b for a,b in zip(u,v))/length
                t=math.sqrt(max(0,sum(q*q for q in v)-s*s))
                self.triangle(p,((0,0),(length,0),(s,t)),mat,role)
        from itertools import product,combinations
        for a in range(3):
            b,c=[i for i in range(3) if i!=a]
            for sa in (0,1):
                p=[]
                for sb,sc in ((0,0),(1,0),(1,1),(0,1)):
                    q=[0.,0.,0.];q[a]=ext(a,sa);q[b]=inner(b,sb);q[c]=inner(c,sc);p.append(q)
                emit(p)
        for a,b in combinations(range(3),2):
            c=3-a-b
            for sa,sb in product((0,1),repeat=2):
                p=[]
                for side,sc in ((0,0),(0,1),(1,1),(1,0)):
                    q=[0.,0.,0.];q[a]=ext(a,sa) if side==0 else inner(a,sa)
                    q[b]=inner(b,sb) if side==0 else ext(b,sb);q[c]=inner(c,sc);p.append(q)
                emit(p)
        for sides in product((0,1),repeat=3):
            p=[]
            for a in range(3):p.append([ext(i,sides[i]) if i==a else inner(i,sides[i]) for i in range(3)])
            emit(p)
    def front(self,x0,x1,y,z0,z1,mat,role,uv=None):
        self.quad(((x0,y,z0),(x1,y,z0),(x1,y,z1),(x0,y,z1)),mat,role,uv)
    def disc_down(self,x,y,z,r,mat,role,n=12):
        pts=[(x+r*math.cos(2*math.pi*i/n),y+r*math.sin(2*math.pi*i/n),z) for i in range(n)]
        for i in range(n):
            self.triangle(((x,y,z),pts[(i+1)%n],pts[i]),((.5,.5),(0,0),(1,0)),mat,role)

def sign(m,s):
    # UV fixed across labels; material layer assigned by instance record.
    # No billboard rectangle in native when alpha-test binding is correctly applied.
    m.front(-1.575,1.575,s.sign_y,s.sign_z-.14,s.sign_z+.14,"sign","sign",
            ((0,0),(1,0),(1,1),(0,1)))

def roof(m,s,mat,z0,z1,role="fascia",inset=0,bevel=False):
    x=s.roof_width/2-inset;y=s.roof_depth/2-inset
    (m.bevel_box if bevel else m.box)(-x,x,s.roof_center_y-y,s.roof_center_y+y,z0,z1,mat,role)

def shell(m,s,mat,front_z,front_top,side_door=True):
    x=s.width/2;y=s.depth/2
    # Thin shell elements meet the casings behind the exterior skin:
    # avoid coincident planes and preserve the staff-door opening to floor.
    m.box(-x+.025,x-.025,-y+.025,y-.025,.09,.13,"interior","body")
    m.box(-x+.025,x-.025,-y+.015,-y+.085,.13,front_z,mat,"body")
    m.box(-x+.025,x-.025,-y+.02,y-.02,front_top,s.height-.20,mat,"body")
    m.box(-x+.08,x-.08,y-.085,y-.015,.13,front_top,mat,"body")
    m.box(-x+.015,-x+.085,-y+.13,y-.13,.13,front_top,mat,"body")
    m.box(x-.085,x-.015,-y+.13,-.42,.13,front_top,mat,"body")
    m.box(x-.085,x-.015,.43,y-.13,.13,front_top,mat,"body")
    if front_top>2.18:
        m.box(x-.085,x-.015,-.42,.43,2.18,front_top,mat,"body")
    jamb=.25 if s.width==3.40 else .22
    for a,b in ((-x+.02,-x+jamb),(x-jamb,x-.02)):
        m.box(a,b,-y+.005,-y+.085,front_z,front_top,mat,"body")

def merchandise_relief(m,bay,x0,x1,y,z0,z1):
    """Visible closed-front products, no unnecessary hidden rear/bottom faces.
    Exact UV crop from the fixed atlas. All depths/layouts independent of sign.
    """
    def pos(px,py,depth):
        return (x0+(x1-x0)*(px-bay*WIDTH/2)/(WIDTH/2), y+depth,
                z0+(z1-z0)*(1-py/HEIGHT))
    def uv(px,py):
        return (px/WIDTH, 1-py/HEIGHT)
    for q in layout():
        if q.bay!=bay:continue
        levels=[]
        for h,w in PROFILES[q.kind]:
            xx=q.x+q.width*.5;half=q.width*.5*w
            py=q.bottom-q.height*h
            l,r=xx-half,xx+half
            # inset half a texel to avoid dark outline bleeding from silhouette.
            u0,u1=l+.8,r-.8;v=py
            levels.append((pos(l,py,q.setback),pos(r,py,q.setback),
                           pos(l,py,q.setback+q.depth),pos(r,py,q.setback+q.depth),
                           uv(u0,v),uv(u1,v)))
        for a,b in zip(levels,levels[1:]):
            fl,fr,bl,br,ul,ur=a;tl,tr,rl,rr,vl,vr=b
            m.quad((fl,fr,tr,tl),"display","display",(ul,ur,vr,vl))
            # UV narrow cropped edge strip; per-face non-degenerate UV.
            dl=max(.001,(ur[0]-ul[0])*.14);dt=max(.001,(vr[0]-vl[0])*.14)
            m.quad((fr,br,rr,tr),"display","display",(ur,(ur[0]-dl,ur[1]),(vr[0]-dt,vr[1]),vr))
            m.quad((bl,fl,tl,rl),"display","display",((ul[0]+dl,ul[1]),ul,vl,(vl[0]+dt,vl[1])))
        fl,fr,bl,br,ul,ur=levels[-1]
        dv=min(.004,q.height/HEIGHT*.08)
        m.quad((fl,fr,br,bl),"display","display",(ul,ur,(ur[0],ur[1]-dv),(ul[0],ul[1]-dv)))

def front_frame(m,x0,x1,y,z0,z1,mat,modern,near):
    mid=.27 if modern else .36
    frame=.05 if modern else .055
    # Physically recessed glazing plane, not glass painted across solid facade.
    left=x0+frame;right=x1-frame
    def bar(a,b,c,d,material=mat,role="frame"):
        (m.bevel_box if near else m.box)(a,b,y-.033,y+.025,c,d,material,role)
    for a,b in ((x0,left),(right,x1)):
        bar(a,b,z0,z1)
    for a,b in ((-mid-frame/2,-mid+frame/2),(mid-frame/2,mid+frame/2)):
        bar(a,b,z0+frame,z1-frame)
    bar(left,right,z0,z0+frame);bar(left,right,z1-frame,z1)
    panes=[(left,-mid-frame/2,z0+frame,z1-frame),
           (mid+frame/2,right,z0+frame,z1-frame)]
    hz=z0+.47 if modern else 1.08
    # Central service hatch + transom. Dark recess behind the fixed open slot.
    bar(-mid+frame/2,mid-frame/2,hz-.045,hz+.02,mat,"hatch")
    bar(-mid+frame/2,mid-frame/2,hz+.42,hz+.475,mat,"hatch")
    panes += [(-mid+frame/2,mid-frame/2,z0+frame,hz-.045),
              (-mid+frame/2,mid-frame/2,hz+.475,z1-frame)]
    m.front(-mid+frame/2,mid-frame/2,y+.17,hz+.02,hz+.42,"interior","hatch")
    if not modern:
        for a,b in ((left,-mid-frame/2),(-mid+frame/2,mid-frame/2),(mid+frame/2,right)):
            bar(a,b,z0+.32,z0+.38)
    for i,(a,b,c,d) in enumerate(panes):
        if near:
            # Pair of unobtrusive rubber gasket returns, actual glass a few mm behind.
            for xx in (a,b-.012):
                m.box(xx,xx+.012,y-.006,y+.01,c,d,"rubber","gasket")
        m.front(a,b,y+.014,c,d,"glass","glass",((0,0),(1,0),(1,1),(0,1)))
        # Generic frozen display texture behind each outer glass pane; center
        # transom has no merchandise. Variable sign never changes display.
        if i<2:
            if near:
                # Real shelf backs, four physical ledges and separate 3D products.
                xa,xb,za,zb=a+.02,b-.02,c+.02,d-.02
                m.front(xa,xb,y+.194,za,zb,"interior","display")
                merchandise_relief(m,i,xa,xb,y,za,zb)
                for row in range(4):
                    z=za+(zb-za)*(1-((row+1)*HEIGHT/4-22)/HEIGHT)
                    m.box(xa,xb,y+.044,y+.195,z-.022,z,"silver","shelf")
                    # Fixed shelf front price strip reuses the same original atlas.
                    top=(row+1)*HEIGHT/4-22+11
                    u0,u1=i/2,(i+1)/2
                    v0,v1=1-(top+9)/HEIGHT,1-top/HEIGHT
                    m.front(xa,xb,y+.043,z-.020,z-.003,"display","shelf",
                            ((u0,v0),(u1,v0),(u1,v1),(u0,v1)))
            else:
                m.front(a+.02,b-.02,y+.19,c+.02,d-.02,"display","display",((i*.5,0),((i+1)*.5,0),((i+1)*.5,1),(i*.5,1)))
    m.box(x0-.025,x1+.025,y-.09,y+.06,z0-.045,z0,mat,"frame")

def far(m,f,s):
    x=s.width/2;y=s.depth/2
    modern=f=="K01";body="k01_apron" if modern else "k02_panel"
    trim="k01_casing" if modern else "k02_rail"
    # Outward face shell, only the frontage differs physically, no hidden full cube.
    m.box(-x,x,-y,y,.04,s.height-.20,body,"body")
    if modern:
        roof(m,s,trim,2.50,2.70)
        m.front(-x+.22,-.30,-y-.002,.92,2.29,"glass_far","glass",((0,0),(.5,0),(.5,1),(0,1)))
        m.front(.30,x-.22,-y-.002,.92,2.29,"glass_far","glass",((.5,0),(1,0),(1,1),(.5,1)))
        m.box(-1.51,1.51,-1.52,-1.485,2.705,2.725,"k01_frame","hardware")
        # Match fixed Near/Lite center rhythm at distance without separate parts.
        m.front(-.30,.30,-y-.004,.92,2.29,"k01_frame","frame")
        for z0,z1,mat in ((.97,1.345,"door_glass"),(1.41,1.81,"interior"),(1.865,2.24,"door_glass")):
            m.front(-.245,.245,-y-.007,z0,z1,mat,"hatch")
        for z0,z1 in ((.92,.97),(2.24,2.29)):
            m.front(-1.48,-.30,-y-.006,z0,z1,"k01_frame","frame")
            m.front(.30,1.48,-y-.006,z0,z1,"k01_frame","frame")
        m.front(-x+.22,x-.22,-y-.004,2.29,2.38,"silver","shutter")
    else:
        roof(m,s,"k02_panel",2.68,2.86,inset=.07)
        for z in (2.35,2.47,2.59):roof(m,s,trim,z,z+.085,"fascia")
        m.box(-1.64,1.64,-y-.42,-y,2.29,2.34,"k02_panel","awning")
        m.front(-1.58,-.37,-y-.002,.25,2.29,"glass_far","glass",((0,0),(.5,0),(.5,1),(0,1)))
        m.front(.37,1.58,-y-.002,.25,2.29,"glass_far","glass",((.5,0),(1,0),(1,1),(.5,1)))
        # The old facade has a framed service hatch, not a white center slab.
        # Explicit non-coplanar panes on the existing pale backing preserve the
        # dark hatch and transom; side and horizontal rails are inexpensive quads.
        m.front(-.37,.37,-y-.004,.25,2.29,"k02_frame","frame")
        for z0,z1,mat in ((.305,.57,"door_glass"),(.63,1.035,"door_glass"),
                          (1.10,1.50,"interior"),(1.555,2.235,"door_glass")):
            m.front(-.325,.325,-y-.008,z0,z1,mat,"hatch")
        for z0,z1 in ((.25,.305),(.57,.63),(2.235,2.29)):
            for a,b in ((-1.58,-.37),(.37,1.58)):
                m.front(a,b,-y-.006,z0,z1,"k02_frame","frame")
        for a,b in ((-1.58,-1.525),(1.525,1.58)):
            m.front(a,b,-y-.008,.305,2.235,"k02_frame","frame")
        for a,b in ((-x,-1.65),(1.65,x)):
            m.front(a,b,-y-.008,.23,2.35,"k02_rail","corner")
    m.box(-x+.035,x-.035,-y+.04,y-.04,0,.04,"skid","base")
    sign(m,s)

def modern(m,s,near):
    x=s.width/2;y=s.depth/2
    shell(m,s,"k01_apron",.92,2.29)
    m.box(-x+.035,x-.035,-y+.04,y-.04,0,.09,"skid","base")
    for xx in (-x,x-.22):
        (m.bevel_box if near else m.box)(xx,xx+.22,-y-.015,-y+.14,.09,2.50,"k01_casing","corner")
        (m.bevel_box if near else m.box)(xx,xx+.22,y-.14,y+.015,.09,2.50,"k01_casing","corner")
    # Opaque cladding reveals at the front and sides.
    m.box(-x+.22,x-.22,-y-.018,-y+.03,.11,.875,"k01_apron","panel")
    m.box(-x+.22,x-.22,-y-.014,-y+.03,2.38,2.50,"k01_casing","panel")
    front_frame(m,-1.45,1.45,-y+.045,.92,2.29,"k01_frame",True,near)
    m.box(-1.45,1.45,-y+.012,-y+.11,2.29,2.38,"silver","shutter")
    # Right staff door: recessed glazing with actual frame; fixed state.
    m.box(x-.075,x-.028,-.40,.41,.13,2.18,"k01_frame","door")
    m.quad(((x-.025,-.34,.31),(x-.025,.34,.31),(x-.025,.34,2.10),(x-.025,-.34,2.10)),
           "door_glass","glass",((0,0),(1,0),(1,1),(0,1)))
    m.box(x-.024,x+.025,.27,.30,.92,1.10,"silver","hardware")
    roof(m,s,"k01_casing",2.50,2.70,bevel=near)
    # Continuous soffit inset under projecting fascia; top membrane seam.
    m.box(-1.86,1.86,-1.52,1.20,2.482,2.50,"k01_wood","soffit")
    roof(m,s,"roof_membrane",2.700,2.708,"roof",.045)
    if near:
        for xx in (-.95,.95):
            m.box(xx-.005,xx+.005,-1.48,1.21,2.708,2.711,"roof_membrane","joint")
        for i in range(4):
            xx=-1.33+i*.887
            m.disc_down(xx,-1.34,2.480,.055,"light_housing","lamp")
            m.disc_down(xx,-1.34,2.478,.041,"lamp","lamp")
        for xx in (-.99,0,.99):
            m.front(xx-.003,xx+.003,-1.611,2.51,2.69,"rubber","joint")
        for y0 in (-.40,.43):
            m.box(x-.014,x+.012,y0-.014,y0+.014,.1,2.38,"k01_casing","joint")
        for xx in (-.56,.56):
            m.quad(((xx+.004,y-.013,.13),(xx-.004,y-.013,.13),(xx-.004,y-.013,2.47),(xx+.004,y-.013,2.47)),"rubber","joint")
        for z in (1.99,2.04,2.09,2.14):
            m.box(-.35,.35,y-.01,y+.025,z,z+.015,"rubber","vent")
    m.box(-1.51,1.51,-1.52,-1.485,2.705,2.725,"k01_frame","hardware")
    sign(m,s)

def older(m,s,near):
    x=s.width/2;y=s.depth/2
    shell(m,s,"k02_panel",.25,2.37)
    m.box(-x+.04,x-.04,-y+.045,y-.045,0,.08,"skid","base")
    m.box(-x,x,-y-.012,y+.012,.08,.23,"k02_base","base")
    for xx in (-x,x-.15):
        (m.bevel_box if near else m.box)(xx,xx+.15,-y-.02,-y+.16,.23,2.41,"k02_rail","corner")
        (m.bevel_box if near else m.box)(xx,xx+.15,y-.15,y+.016,.23,2.41,"k02_rail","corner")
    front_frame(m,-1.58,1.58,-y+.045,.25,2.29,"k02_frame",False,near)
    m.box(-1.6,1.6,-y+.008,-y+.10,2.29,2.37,"k02_frame","shutter")
    # Three recessed fascia slots; fixed shallow canopy at front.
    roof(m,s,"k02_rail",2.35,2.435,bevel=near)
    roof(m,s,"k02_rail",2.47,2.555,bevel=near)
    roof(m,s,"k02_rail",2.59,2.675,bevel=near)
    roof(m,s,"k02_panel",2.675,2.86,inset=.065,bevel=near)
    roof(m,s,"roof_membrane",2.86,2.868,"roof",.10)
    m.box(-1.65,1.65,-y-.42,-y+.02,2.28,2.325,"k02_frame","awning")
    m.box(-1.65,1.65,-y-.427,-y-.41,2.26,2.33,"k02_base","awning")
    # Door on right; steel face, knob and actual threshold.
    m.box(x-.065,x-.018,-.40,.41,.23,2.25,"k02_base","door")
    m.box(x-.017,x+.018,.29,.325,1.02,1.15,"silver","hardware")
    m.box(x-.07,x+.055,-.41,.42,.23,.27,"k02_frame","door")
    if near:
        for xx in (-.90,.90):
            m.box(xx-.005,xx+.005,-1.20,1.20,2.868,2.872,"roof_membrane","joint")
        # Recess seams on fabricated cassettes, not random tiled checkerboards.
        for yy in (-.70,.65):
            m.quad(((x-.013,yy-.004,.24),(x-.013,yy+.004,.24),(x-.013,yy+.004,2.29),(x-.013,yy-.004,2.29)),"k02_rail","joint")
        for xx in (-.60,.60):
            m.quad(((xx+.004,y-.013,.24),(xx-.004,y-.013,.24),(xx-.004,y-.013,2.34),(xx+.004,y-.013,2.34)),"k02_rail","joint")
        for z in (.78,2.09):
            for a,b in ((-y+.15,-.42),(.43,y-.15)):
                m.quad(((x-.012,a,z),(x-.012,b,z),(x-.012,b,z+.008),(x-.012,a,z+.008)),"k02_rail","joint")
            m.quad(((-x+.012,y-.15,z),(-x+.012,-y+.15,z),(-x+.012,-y+.15,z+.008),(-x+.012,y-.15,z+.008)),"k02_rail","joint")
            m.quad(((x-.15,y-.012,z),(-x+.15,y-.012,z),(-x+.15,y-.012,z+.008),(x-.15,y-.012,z+.008)),"k02_rail","joint")
        for z in (1.88,1.93,1.98,2.03):
            m.box(-.30,.30,y-.01,y+.025,z,z+.014,"k02_rail","vent")
        for xx in (-1.45,1.45):
            m.box(xx-.024,xx+.024,-y-.23,-y+.03,2.23,2.28,"silver","hardware")
    sign(m,s)

def build(family,tier):
    if family not in FAMILIES or tier not in TIERS: raise ValueError("unknown family/tier")
    m=Mesh();s=SPECS[family]
    if tier=="Far": far(m,family,s)
    elif family=="K01":modern(m,s,tier=="Near")
    else:older(m,s,tier=="Near")
    return tuple(m.tris)

def encode_pcg2(tris):
    """Exact existing PCG2 layout, sorted material rows, split vertices."""
    groups=defaultdict(list)
    for t in tris:
        for p,uv in zip(t.points,t.uv):
            groups[t.material].append((p,t.normal,uv,(float(ROLE_INDEX[t.role]),0.0)))
    out=bytearray(struct.pack("<4si",b"PCG2",len(groups)))
    for mat,rows in sorted(groups.items()):
        name=mat.encode("ascii");n=len(rows)
        out+=struct.pack("<i",len(name))+name+struct.pack("<ii",n,n)
        for i,w in enumerate((3,3,2,2)):
            out+=struct.pack(f"<{n*w}f",*(x for row in rows for x in row[i]))
        out+=struct.pack(f"<{n}i",*range(n))
    return bytes(out)
