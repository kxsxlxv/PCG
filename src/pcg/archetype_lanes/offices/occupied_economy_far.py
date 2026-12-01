"""Research-only economical Far derived strictly from verified Pilot02.
Never changes production allocator or existing Pilot02 Near/Lite. Preserve the
entire occupied shell and exact architecture semantics, keep atomic entrance
group and optionally the complete supported lower coping if within 150 tris.
No new geometry, partial coping, decorative piers or roof equipment.
"""
from copy import deepcopy
from .occupied_pilot02 import build as pilot02_build
from .occupied_bridge import encode,readback

FAR_CAP=150

def build(case,ref,tier,release=False):
    recipe,previous=pilot02_build(case,ref,tier,release=release)
    if tier!="Far":return recipe,previous
    if not previous["manifold"] or previous["triangles"]>300:
        raise ValueError("Invalid reviewed source Far")
    shell=[p for p in recipe["plan"]["parts"] if p["kind"]=="shell"]
    by_module={p["module"]:p for p in recipe["plan"]["parts"] if p["kind"]!="shell"}
    if len(by_module)!=len(previous["details"]) or set(by_module)!={m["module"] for m in previous["details"]}:
        raise ValueError("Source detail mapping mismatch")
    entry=[m for m in previous["details"] if m["priority"]==0]
    canopy=[m for m in entry if m["role"]=="canopy"]
    if len(canopy)!=1 or any(m["role"] not in ("canopy","piers") for m in entry):
        raise ValueError("Expected one original supported entrance assembly")
    if any(m["role"]=="piers" and (m["z"]!=0 or not m["anchor"]["grounded"] or
        m["Z"]!=canopy[0]["z"] or m["anchor"]["facade"]!=canopy[0]["anchor"]["facade"]) for m in entry):
        raise ValueError("Invalid original entrance pier")
    selected=list(entry)
    total=previous["shell_triangles"]+sum(m["triangles"] for m in selected)
    if total>FAR_CAP:raise ValueError("Original shell and atomic entrance exceed economical Far cap")
    # Keep a complete supported coping solid only, never slice ring into
    # dangling pieces. Its absence is explicit in the omission ledger.
    coping=[m for m in previous["details"] if m["role"]=="parapet"]
    for m in coping:
        if not (m["anchor"].get("roof_support") and m["anchor"].get("nonwalkable")):
            raise ValueError("Unexpected original coping semantics")
    if total+sum(m["triangles"] for m in coping)<=FAR_CAP:
        selected+=coping
        total+=sum(m["triangles"] for m in coping)
    retained={m["module"] for m in selected}
    result=deepcopy(recipe)
    result["plan"]["parts"]=[p for p in result["plan"]["parts"] if p["kind"]=="shell" or p["module"] in retained]
    result["keys"]=sorted((p["module"],p["role"],-1) for p in result["plan"]["parts"])
    report=readback(encode(result),result,previous["expected_volume_m3"],total)
    if [p for p in result["plan"]["parts"] if p["kind"]=="shell"]!=shell or result["plan"]["architecture"]!=recipe["plan"]["architecture"]:
        raise ValueError("Original occupied shell or apertures changed")
    report.update(shell_triangles=previous["shell_triangles"],detail_triangles=total-previous["shell_triangles"],
                  details=selected,omitted_details=previous["omitted_details"]+[m["module"] for m in previous["details"] if m["module"] not in retained],
                  source_far_triangles=previous["triangles"],aperture_count=previous["aperture_count"],
                  complete_lower_coping_retained=len(coping)>0 and all(m["module"] in retained for m in coping),
                  research_only=True)
    return result,report
