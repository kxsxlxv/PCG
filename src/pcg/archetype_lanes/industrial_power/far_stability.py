"""E5.4: CH03 Far solid diagonal anchors with matching alpha bays.
No camera-dependent geometry; no changes to default dispatch.
"""
from .geometry import Mesh,beam,polar,radius_slope,structural_levels,TAU
from .compact_far import compact_candidate,bounded
from .far_cutout import ROLE

def stable_frame(p):
    if p.spec.family!="CH03":raise ValueError("CH03 only")
    base=compact_candidate(p);H=p.spec.height;R=p.spec.diameter/2
    w=R*.075;ts=structural_levels(0.,.90,p.levels,(.20,))
    parts=list(base.primitives)
    def node(t,j):return polar(radius_slope(p,t)[0],TAU*(j%4)/4,H*t)
    # Match the actual repeated UV bays of Compact, rather than a second
    # independently placed truss. Retain one real diagonal every second bay.
    for j in range(4):
        for k,(a,b) in enumerate(((0.,.20),(.20,.90))):
            count=sum(a-1e-10<=t<b-1e-10 for t in ts)
            lo=node(a,j);right=node(a,j+1);hi=node(b,j);hi_right=node(b,j+1)
            if k==0:
                shoe=min(H*ts[1]*.25,w)
                lo=(lo[0],lo[1],shoe+w);right=(right[0],right[1],shoe+w)
            def lerp(x,y,t):return tuple(u+(v-u)*t for u,v in zip(x,y))
            for i in range(0,count,2):
                start=lerp(lo,hi,i/count)
                end=lerp(right,hi_right,(i+1)/count)
                # Full closed triangular prism, slightly thicker than Near
                # diagonal to compensate subpixel projection in Far only.
                q=beam(f"stable_brace/{j}/{k}/{i}","a07_ind_steel",start,end,w*.85,3)
                parts.append(bounded(q,H))
    return Mesh(base.family,"Far",tuple(parts))
