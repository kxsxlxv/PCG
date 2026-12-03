"""A07 experimental hollow solid Far geometry. No default generator change.
Retain vertical profile anchors, open bores and primary supports.
"""
from .geometry import Mesh,generate,shell,sample_profile,radius_slope

FAMILIES=("CT01","CH01","CH02")

def solid_candidate(p):
    f=p.spec.family
    if f not in FAMILIES:raise ValueError("solid far family")
    base=generate(p,"Far"); H=p.spec.height;R=p.spec.diameter/2
    n=12 if f=="CT01" else 8
    concrete="a07_ind_concrete";steel="a07_ind_steel";inner="a07_ind_inner"
    role=steel if f=="CH02" else concrete
    rs=sample_profile(p,"Far")
    prim=list(shell("body" if f=="CT01" else "shaft",role,inner,rs,n,p.thickness,R))
    def ring(name,role,z0,z1,r,thick,occluded_inner=False):
        pieces=shell(name,role,role,((z0,r,0.),(z1,r,0.)),n,thick,R)
        prim.extend(q for q in pieces if not(occluded_inner and q.name.endswith("/inner")))
    if f=="CT01":
        ring("basin",concrete,0.,H*p.intake*.25,R,max(.18,R*.055))
        # Main hollow shell retains its real rim; drop only raised decorative flashing.
        # Preserve every main pier and all five spaced fill slats, not a closed cap.
        prim.extend(q for q in base.primitives if q.name.startswith(("pier/","fill_slats/")))
    else:
        ring("footing",concrete,0.,min(.65,H*.012),R*1.008,max(.08,R*.12))
        lip_h=min(.35,H*.007); lip_r=rs[-1][1]; lip_offset=min(.10,R*.035)
        ring("crown",role,H-lip_h,H-.015,lip_r+lip_offset,lip_offset+p.thickness*.65)
        if f=="CH02":
            for k in (0,p.levels-1):
                t=.28+.64*(k+1)/(p.levels+1);r,_=radius_slope(p,t)
                h=min(.10,H*.0015)
                # Full visible collar faces, omit only the buried inner wall.
                ring(f"flange/{k}",steel,H*t-h/2,H*t+h/2,r*1.035,r*.055,True)
    return Mesh(f,"Far",tuple(prim))
