"""Deterministic A05 reusable parking generator, explicit eligibility/fallback.
GIS form is supplied by caller; parking tags alone do not prove openness.
No common compiler or runtime material ABI is activated here.
"""
from .parking import structure, mesh, containment_audit, entry_bay
from .parking_far import open_far
from .parking_far_v2 import open_far_v2

def generate_parking(footprint, levels, party=(), *, form, roof="covered",
                     allow_inferred_open=False, caps=None, far_version=2):
    """Return all three validated tiers atomically, or explicit common fallback.

    form: observed_open / inferred_open / observed_closed / unknown.
    Unknown uses common generator, not invented open form.
    Input levels must come from the caller's observed or recorded height prior.
    """
    if form not in ("observed_open","inferred_open","observed_closed","unknown"):
        raise ValueError("unsupported evidence status")
    if form=="unknown" or (form=="inferred_open" and not allow_inferred_open):
        return dict(status="COMMON_FALLBACK",reason="open form not observed or authorized",tiers={})
    if caps is None:
        p=footprint.polygon()
        complex_shape=bool(footprint.holes) or len(footprint.exterior)>8 or p.area<.90*p.convex_hull.area
        caps=dict(zip(("Near","Lite","Far"),(6000,3600,300) if complex_shape else (3000,1800,300)))
    if set(caps)!={"Near","Lite","Far"} or caps["Far"]>300 or any(type(n) is not int or n<1 for n in caps.values()):
        raise ValueError("invalid tier caps")
    envelope="closed" if form=="observed_closed" else "open"
    report=dict(status="OK",form=form,roof=roof,tiers={},far_version=None,
                observed_form=form!="inferred_open",access_validated=False)
    try:
        for tier,cap in caps.items():
            if tier=="Far" and envelope=="open":
                try:
                    if far_version!=2:raise ValueError("V1 selected")
                    solids,far=open_far_v2(footprint,levels,party,roof=roof,cap=cap,access=True)
                    report["far_version"]=2
                except ValueError as exc:
                    report["far_v2_excluded"]=str(exc)
                    solids,far=open_far(footprint,levels,party,roof=roof,cap=cap,access=True)
                    report["far_version"]=1
                report["far_geometry"]=far
            else:
                solids=structure(footprint,levels,party,envelope=envelope,tier=tier,roof=roof,access=envelope=="open")
            triangles=mesh(solids)
            if not 0<len(triangles)<=cap:raise ValueError("tier exceeds budget: "+tier)
            audit=containment_audit(footprint.polygon(),solids)
            report["tiers"][tier]=dict(solids=solids,triangles=triangles,count=len(triangles),containment=audit)
    except ValueError as exc:
        return dict(status="COMMON_FALLBACK",reason=str(exc),form=form,tiers={})
    return report
