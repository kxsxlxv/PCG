"""Office V3 P4b: diagnostic opening style intent, NOT a compiler or LUT writer.

Input is the audited facade record representation. Output is an opt-in
proposal for a coordinator-owned interface, not runtime material data.
No geometry, room seed, role, occupancy, reflection or facade finish edit.
"""
from collections import Counter
import math

# Existing shader profile codes 11=single cell, 4=equal two cells.
# Material 0=light neutral existing profile, 1=dark neutral existing profile.
# These are visual priors, not observed construction material or fixed sash.
SYSTEMS={
    "glass_grid":("light_panel_grid",0,2.1),
    "modern_ribbon":("light_ribbon_grid",0,1.85),
    "office_glass_pavilion":("light_public_grid",0,2.1),
    "glass_pavilion":("light_public_grid",0,2.1),
    "office_stone_grid":("dark_vertical_grid",1,2.1),
    "stone_grid":("dark_vertical_grid",1,2.1),
}
# Conservative worst-case two edge profiles, including lip/bead/seal.
EDGE=.045+.024+.009+.0035

def propose(audit):
    if audit["use"]!="office":raise ValueError("Office only")
    system=SYSTEMS.get(audit["archetype"])
    seen=set();rows=[];excluded=Counter();before=Counter();after=Counter()
    for f in sorted(audit["facades"],key=lambda f:f["facade"]):
        for o in sorted(f["records"],key=lambda o:(o["opening_id"] or "",o["role"])):
            oid=o["opening_id"];code=o["code"]
            if not isinstance(oid,str) or not oid or oid in seen:raise ValueError("Missing or repeated opening identity")
            seen.add(oid)
            if type(code)!=int or not 0<=code<=255:raise ValueError("Invalid source code")
            if o["role"]!=1:excluded["nonwindow"]+=1;continue
            u,z,U,Z=o["rect"];w,h=U-u,Z-z
            if not all(math.isfinite(x) for x in (u,z,U,Z)) or min(w,h)<=0:raise ValueError("Invalid rectangle")
            top=(code//2)%16;mat=(code//32)%4
            before[(top,mat)]+=1
            reason=None
            if system is None:reason="protected or unsupported type"
            elif f["party"] or f["courtyard"]:reason="protected facade"
            elif code%2 or o.get("stair"):reason="stairwell"
            elif top not in (1,2,3,4,5,6,7,11):reason="unsupported source topology"
            elif w<.88 or h<.85 or h>3.3 or ":stage24:return:" in oid:reason="special compact or return module"
            if reason:
                excluded[reason]+=1;after[(top,mat)]+=1;continue
            name,material,limit=system
            proposed_top=11 if w<=limit else 4
            n=1 if proposed_top==11 else 2
            clear_w=w/n-2*EDGE;clear_h=h-2*EDGE
            # Not a structural glazing specification: conservative screen
            # profile fit only. Oversize unsupported cells keep source.
            if w/n>2.1 or clear_w<.45 or clear_h<.6:
                excluded["cell size"]+=1;after[(top,mat)]+=1;continue
            # Symmetric panes, coherent frame tone and sash-side convention.
            # No encoded integer is emitted or written; coordinator owns compiler.
            after[(proposed_top,material)]+=1
            rows.append(dict(opening_id=oid,facade=f["facade"],floor=o["floor"],rect=list(o["rect"]),
                room_id=o["room_id"],room_seed=o["room_seed"],baseline_code=code,
                style=dict(topology=proposed_top,material=material,mirror=False),
                system=name,min_clear_width_m=clear_w,min_clear_height_m=clear_h,
                differs=(top!=proposed_top or mat!=material or bool(code&128))))
    hist=lambda c:{f"{k[0]}:{k[1]}":v for k,v in sorted(c.items())}
    return dict(schema="A04.office_window_style_intent.v1",activation=False,building_id=audit["plan_id"],archetype=audit["archetype"],
        window_count=sum(before.values()),eligible=len(rows),changed=sum(r["differs"] for r in rows),
        protected=dict(sorted(excluded.items())),baseline_histogram=hist(before),proposed_histogram=hist(after),openings=rows,
        limitations=["diagnostic only","existing profile colors, not measured metals","no reflection, spandrel, occupancy or physical glazing guarantee"])
