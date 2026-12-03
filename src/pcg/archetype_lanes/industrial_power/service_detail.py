"""A07 visual service-detail candidates. Local metres, no structural certification.
Keep the surveyed main body; accessories have a separately bounded envelope.
Far and the default generator remain untouched.
"""
import math
from .geometry import (Mesh,Primitive,generate,beam,shell,polar,radius_slope,
                       add,TAU)
from .far_cutout import card,ROLE,SIZE,mip_chain,dds
from .compact_far import section

FAMILIES=("CT02","CH01","CH02")
STEEL="a07_ind_service"

def service_candidate(p,tier, *, refined=False):
    if p.spec.family not in FAMILIES or tier not in ("Near","Lite"):
        raise ValueError("service family/tier")
    base=generate(p,tier);H=p.spec.height;R=p.spec.diameter/2
    near=tier=="Near";parts=list(base.primitives)
    def bar(name,a,b,w):parts.append(beam("service/"+name,STEEL,a,b,w,3))
    if p.spec.family=="CT02":
        # Recessed, angled open intake louvres; never cap the intake or mouth.
        z0=H*p.intake*.29;z1=H*p.intake*.97
        r=R*.94-max(.25,R*.035)
        count=p.bays*(12 if near else 6)
        for j in range(count):
            angle=TAU*(j+.5)/count; half=TAU/count*.30
            a=polar(r,angle-half,z0);b=polar(r-max(.08,R*.006),angle+half,z0)
            q=card(f"service/louvre/{j}",a,b,(b[0],b[1],z1),(a[0],a[1],z1))
            parts.append(Primitive(STEEL,q.name,q.triangles))
    else:
        def radius(z):return radius_slope(p,z/H)[0]
        levels=(.68,.93) if p.spec.family=="CH01" else (.93,)
        platform_n=32 if near else 16
        rail_n=24 if near else 12
        for k,t in enumerate(levels):
            z=H*t;r=radius(z);outer=r+.65;inner=r-.035
            # Annular walk deck, open bore. Ladder is outside deck and uses
            # an opening in the outer rail at the +X access point.
            parts.extend(shell(f"service/platform/{k}",STEEL,STEEL,
                ((z-.09,outer,0.),(z,outer,0.)),platform_n,outer-inner,R))
            rr=outer-.045
            gap=max(1,math.ceil(.27/(rr*TAU/rail_n)))
            if refined:
                # A fixed .62 m chord opening, independent of the rail tessellation.
                alpha=math.asin(min(.95,.31/rr))
                angles=[alpha+(TAU-2*alpha)*j/rail_n for j in range(rail_n+1)]
            else:
                angles=[TAU*j/rail_n for j in range(gap,rail_n-gap+1)]
            for j,a in enumerate(angles):
                # V1 keeps the original parity; V2 always has posts at both ends.
                parity=j if refined else j+gap
                if parity%2==0 or j in (0,len(angles)-1):
                    bar(f"post/{k}/{j if refined else j+gap}",polar(rr,a,z),polar(rr,a,z+.95),.045)
                if j+1<len(angles):
                    b=angles[j+1]
                    for i,dz in enumerate((.95,.49) if near else (.95,)):
                        bar(f"rail/{k}/{j if refined else j+gap}/{i}",polar(rr,a,z+dz),polar(rr,b,z+dz),.035)
            for j in range(8 if near else 4):
                a=TAU*(j+.5)/(8 if near else 4)
                bar(f"bracket/{k}/{j}",polar(radius(z-.65)-.01,a,z-.65),
                    polar(outer-.09,a,z-.08),.065)
        # One continuous external ladder following the piecewise-linear shaft.
        # Near has actual rungs; Lite replaces the repeating assembly by
        # planar alpha sections (one per profile segment).
        start=1.;end=H*levels[-1]+.90
        spans=sorted({start,end,*(H*t for t,r in p.profile if start<H*t<end)})
        width=.46;offset=.73
        def pos(z,y):return (radius(z)+offset,y,z)
        if near and refined:
            # Segment at real profile breaks, then split only on rung-cell
            # boundaries. UV and solid rung centres share the same pitch.
            for k,(a,b) in enumerate(zip(spans,spans[1:])):
                count=max(1,math.ceil((b-a)/.35))
                pitch=(b-a)/count
                def solid_cell(i):
                    z=a+(i+.5)*pitch
                    return z<=12. or any(abs(z-H*t)<=3. for t in levels)
                i=0
                while i<count:
                    solid=solid_cell(i);j=i+1
                    while j<count and solid_cell(j)==solid:j+=1
                    lo,hi=a+i*pitch,a+j*pitch
                    if solid:
                        for side,y in enumerate((-width/2,width/2)):
                            bar(f"ladder_rail/{k}/{i}/{side}",pos(lo,y),pos(hi,y),.045)
                        for q in range(i,j):
                            z=a+(q+.5)*pitch
                            bar(f"rung/{k}/{q}",pos(z,-width/2),pos(z,width/2),.032)
                    else:
                        parts.append(section(f"service/ladder_card/{k}/{i}",pos(lo,-.27),pos(lo,.27),
                            pos(hi,.27),pos(hi,-.27),j-i))
                    i=j
        elif near:
            for k,(a,b) in enumerate(zip(spans,spans[1:])):
                for j,y in enumerate((-width/2,width/2)):
                    bar(f"ladder_rail/{k}/{j}",pos(a,y),pos(b,y),.045)
            count=math.ceil((end-start)/.35)
            for i in range(count):
                z=start+(end-start)*(i+.5)/count
                bar(f"rung/{i}",pos(z,-width/2),pos(z,width/2),.032)
        else:
            for k,(a,b) in enumerate(zip(spans,spans[1:])):
                q=section(f"service/ladder_card/{k}",pos(a,-.27),pos(a,.27),
                          pos(b,.27),pos(b,-.27),max(1,round((b-a)/.35)))
                parts.append(q)
        count=max(1,math.ceil((end-start)/(4 if near else 8)))
        for i in range(count):
            z=start+(end-start)*(i+.5)/count
            for j,y in enumerate((-.23,.23) if near else (0.,)):
                # Shaft anchor lies inside the polygonal wall at the contact.
                x=math.sqrt(max(.01,(radius(z)-.025)**2-y*y))
                bar(f"ladder_anchor/{i}/{j}",(x,y,z),pos(z,y),.045)
    return Mesh(base.family,tier,tuple(parts))

def ladder_mask():
    # 256² tile; repeating rails and one rung per tile in V.
    def hit(u,v):return abs(u-.074)<.043 or abs(u-.926)<.043 or (.074<=u<=.926 and abs(v-.5)<.05)
    base=bytes(round(255*sum(hit((x+(a+.5)/4)/SIZE,(y+(b+.5)/4)/SIZE)
                    for a in range(4) for b in range(4))/16)
               for y in range(SIZE) for x in range(SIZE))
    return mip_chain(base,SIZE)
