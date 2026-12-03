"""A07 mixed-scene candidate registry, not production dispatch."""
from .geometry import generate
from .compact_far import compact_candidate
from .solid_far import solid_candidate
from .service_detail import service_candidate
from .plant_detail import tower_fill,frame_service,far_service

def scene_candidate(p,tier, *, compact_ch03=False):
    f=p.spec.family
    if tier=="Far":
        if f=="CT01":return solid_candidate(p)
        if f=="CT02":return compact_candidate(p,refined=True)
        if f in ("CH01","CH02"):return far_service(p)
        if f=="CH03":return compact_candidate(p) if compact_ch03 else generate(p,tier)
    elif tier in ("Near","Lite"):
        if f=="CT01":return tower_fill(p,tier)
        if f=="CH03":return frame_service(p,tier)
        if f in ("CT02","CH01","CH02"):return service_candidate(p,tier,refined=True)
    raise ValueError("unregistered family/tier")

def alpha_key(f,tier,mesh):
    if "a07_ind_cutout" not in mesh.roles:return ""
    if tier=="Far":
        if f not in ("CT02","CH03"):raise ValueError("unexpected far alpha")
        return "compact_"+f.lower()
    if f not in ("CH01","CH02","CH03"):raise ValueError("unexpected ladder alpha")
    return "ladder"
