"""A07 conservative geometric diagnostics, no native raster quality claim."""
from __future__ import annotations
import math
from .geometry import Plan,Mesh,radius_slope,sample_profile

def rotational_error(p:Plan,tier:str,alternate=False):
    """Sample radial meridian chord deviation plus angular sagitta.
    Only analytic circular shell families; CT02/CH03 use a distinct structural
    profile and must be reviewed by projected mesh silhouette in native E4.
    Pixel bound is an approximate small-angle reference, not a raster metric.
    """
    if p.spec.family not in ("CT01","CH01","CH02"): return None
    samples=sample_profile(p,tier,alternate)
    if p.spec.family=="CT01":
        n=({"Near":64,"Lite":32,"Far":24} if alternate else {"Near":48,"Lite":24,"Far":16})[tier]
    else:
        n=({"Near":48,"Lite":24,"Far":16} if alternate else {"Near":32,"Lite":16,"Far":12})[tier]
    maximum=0.
    for (z0,r0,_),(z1,r1,_) in zip(samples,samples[1:]):
        for i in range(65):
            t=i/64; z=z0+(z1-z0)*t
            exact,_=radius_slope(p,z/p.spec.height)
            approx=r0+(r1-r0)*t
            # radial ray midpoint of polygon edge has largest angular deficit
            maximum=max(maximum,abs(approx-exact),abs(approx*math.cos(math.pi/n)-exact))
    return dict(sampled_radial_error_m=maximum,segments=n,
                approximate_px_at_300m=maximum*935/300,
                approximate_px_at_1000m=maximum*935/1000)

def structure_inventory(m:Mesh):
    return dict(parts=len(m.primitives),roles=list(m.roles),
        piers=sum(x.name.startswith("pier/") for x in m.primitives),
        supports=sum(x.name.startswith("support/") for x in m.primitives),
        braces=sum(x.name.startswith(("brace/","cross/")) for x in m.primitives),
        flue_mouths=sum(x.name.startswith("flue/") and x.name.endswith("/rim") for x in m.primitives))
