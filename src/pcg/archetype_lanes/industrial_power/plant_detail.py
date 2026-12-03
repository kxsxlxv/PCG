"""E5.3 visual candidates: open fill lattice, frame service deck, Far deck silhouette.
Local metric geometry; not a structural/safety design. Default dispatch untouched.
"""
import math
from .geometry import Mesh,generate,box,beam,shell,polar,radius_slope,TAU
from .compact_far import section
from .solid_far import solid_candidate
from .service_detail import STEEL

def tower_fill(p,tier):
    if p.spec.family!="CT01" or tier not in ("Near","Lite"):raise ValueError("fill family/tier")
    base=generate(p,tier);H=p.spec.height;R=p.spec.diameter/2
    parts=[q for q in base.primitives if not q.name.startswith("fill_slats/")]
    rr=R*.78;z=H*p.intake*.72;depth=min(.38,H*.007)
    count=28 if tier=="Near" else 16
    pitch=2*rr/count;width=pitch*.45
    # Two distinct orthogonal layers in the existing support ring.
    # Gaps remain in both axes; no planar cap or false closed mouth.
    for layer in (0,1):
        for j in range(count):
            u=-rr+pitch*(j+.5)
            half=math.sqrt(max(0.,rr*rr-(abs(u)+width*.5)**2))
            center=(0.,u,z+(-.25 if layer==0 else .25)*depth)
            size=(2*half,width,depth*.42)
            if layer:center=(center[1],center[0],center[2]);size=(size[1],size[0],size[2])
            parts.append(box(f"fill_grid/{layer}/{j}","a07_ind_inner",center,size))
    return Mesh(base.family,tier,tuple(parts))

def frame_service(p,tier):
    if p.spec.family!="CH03" or tier not in ("Near","Lite"):raise ValueError("frame family/tier")
    base=generate(p,tier);H=p.spec.height;R=p.spec.diameter/2
    parts=list(base.primitives);near=tier=="Near"
    z=.90*H;outer=R*.65;inner=R*.48
    # Diamond follows the four load-bearing posts, with a central opening
    # that clears both possible flue layouts. Keep real horizontal deck faces.
    parts.extend(shell("service/frame_deck",STEEL,STEEL,((z-.09,outer,0.),(z,outer,0.)),4,outer-inner,R))
    # Rails on three faces; access on the +X,+Y face. Short posts are on deck.
    railh=min(.95,H*.02);rr=outer*.97
    for j in range(4):
        a,b=TAU*j/4,TAU*(j+1)/4
        parts.append(beam(f"service/frame_post/{j}",STEEL,polar(rr,a,z),polar(rr,a,z+railh),.04,3))
        if j==0:continue
        for k,dz in enumerate((railh,railh*.52) if near else (railh,)):
            parts.append(beam(f"service/frame_rail/{j}/{k}",STEEL,polar(rr,a,z+dz),polar(rr,b,z+dz),.035,3))
    # Repeating ladder on the outside of the access face. Position follows
    # the exact straight profile segments of the frame, with real anchors.
    rt=math.sqrt(.5);start=1.;end=z+railh*.85;width=min(.46,R*.24)
    def pos(t,y):
        r=radius_slope(p,t/H)[0]*.5+.12*rt
        return (r-y*rt,r+y*rt,t)
    spans=sorted({start,end,*(H*t for t,r in p.profile if start<H*t<end)})
    for k,(a,b) in enumerate(zip(spans,spans[1:])):
        count=max(1,math.ceil((b-a)/.35));pitch=(b-a)/count
        # The whole ladder uses an atlas; Near retains solid anchors more often.
        q=section(f"service/frame_ladder/{k}",pos(a,-width*.587),pos(a,width*.587),
                  pos(b,width*.587),pos(b,-width*.587),count)
        parts.append(q)
    count=max(1,math.ceil((end-start)/(3 if near else 6)))
    for i in range(count):
        t=start+(end-start)*(i+.5)/count
        # Two transverse arms connect the ladder to actual adjacent frame posts.
        r=radius_slope(p,t/H)[0]
        for j,y in enumerate((-width/2,width/2)):
            a=polar(r,TAU*j/4,t)
            parts.append(beam(f"service/frame_anchor/{i}/{j}",STEEL,a,pos(t,y),.045,3))
    return Mesh(base.family,tier,tuple(parts))

def far_service(p):
    if p.spec.family not in ("CH01","CH02"):raise ValueError("far service family")
    base=solid_candidate(p);H=p.spec.height;R=p.spec.diameter/2
    parts=list(base.primitives)
    for k,t in enumerate((.68,.93) if p.spec.family=="CH01" else (.93,)):
        r=radius_slope(p,t)[0];z=H*t
        # Preserve the platform silhouette: deck outer and two annular faces.
        # Buried inner wall and subpixel rails intentionally absent at Far.
        parts.extend(q for q in shell(f"service/far_deck/{k}",STEEL,STEEL,
            ((z-.09,r+.65,0.),(z,r+.65,0.)),8,.685,R) if not q.name.endswith("/inner"))
    return Mesh(base.family,"Far",tuple(parts))
