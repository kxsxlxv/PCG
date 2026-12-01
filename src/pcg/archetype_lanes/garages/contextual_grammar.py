"""A05 Grammar V3 / G1: deterministic, opt-in row finish intent.
Input: audited real row membership + *resolved* per-building baseline recipes.
Output: sidecar architectural intent, not renderer binding or geometry.
No inference of common ownership, legal access, occupancy or actual renovation.
No change to the shared adapter, existing seeds, PCG2, or PCS1 ABI.
"""
from dataclasses import dataclass
import hashlib
import math
from collections import Counter

# Existing V5 palette families. All values are normalized sRGB design priors.
WALL = {
    "brick": ((.67,.43,.32),(.74,.72,.67),(.70,.49,.38),(.67,.61,.53)),
    "concrete": ((.68,.66,.61),(.74,.73,.68),(.62,.64,.61)),
    "metal": ((.66,.67,.64),(.59,.65,.66),(.72,.69,.60)),
}
ROOF = {"flat": ((.43,.44,.42),(.49,.48,.44),(.38,.40,.39),(.53,.50,.46)),
        "profiled": ((.62,.64,.62),(.56,.60,.59),(.58,.58,.54))}
KIND = {"brick":1,"concrete":2,"metal":3}
ROOF_SHAPE = {"flat":"flat","shed":"profiled","gable":"profiled","hip":"profiled",
              "gabled":"profiled","skillion":"profiled","hipped":"profiled"}
SOURCE_SHA = "106ef6741a40d2831feabf63625b90c65185eb01ca6adf8818dbcfe62648e9db"

def check(ok, reason):
    if not ok: raise ValueError(reason)
def ticket(*xs):
    return int.from_bytes(hashlib.sha256("|".join(map(str,xs)).encode()).digest()[:8],"big")
def signature(ids, source_sha=SOURCE_SHA):
    return hashlib.sha256((source_sha+"|"+"|".join(sorted(ids))).encode()).hexdigest()
def rgb_ok(x):
    return isinstance(x,tuple) and len(x)==3 and all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and 0<=v<=1 for v in x)
def linear(x):
    return tuple(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in x)
def mix(a,b,t):
    return tuple((1-t)*x+t*y for x,y in zip(a,b))


@dataclass(frozen=True)
class BaselineFinish:
    building_id:str
    resolved_levels:int
    roof_shape:str
    wall_kind:str
    wall_srgb:tuple
    roof_srgb:tuple
    facade_age:float
    roof_age:float
    observed_roof_color:bool=False
    # True only after caller verifies generic compatible wall geometry.
    wall_family_compatible:bool=False
    # Canonical per-building aperture and geometry identity; never rewritten.
    identity:str=""

def validate(group, baseline):
    check(group["category"] in {"all_observed_one","all_observed_upper"},"unresolved levels: independent fallback")
    ids=tuple(group["ids"])
    check(4<=len(ids)<=12 and len(set(ids))==len(ids),"audited row size/identity")
    check(group["signature"]==signature(ids),"source-bound row signature")
    check(len(group["units"])==len(ids) and {u["id"] for u in group["units"]}==set(ids),"source units")
    # Canonical row order from audited metric centroids, independent of input
    # ordering, reversal, chunking or tile. Farthest-pair ties use stable IDs.
    centers={u["id"]:tuple(u["centroid"]) for u in group["units"]}
    check(all(len(x)==2 and all(isinstance(v,(int,float)) and math.isfinite(v) for v in x) for x in centers.values()),"metric centroids")
    ordered=sorted(ids)
    i,j=max(((i,j) for n,i in enumerate(ordered) for j in ordered[n+1:]),key=lambda ij:(math.dist(centers[ij[0]],centers[ij[1]]),ij))
    a,b=centers[i],centers[j];d=math.dist(a,b)
    check(d>0,"degenerate row axis")
    axis=((b[0]-a[0])/d,(b[1]-a[1])/d)
    ids=tuple(sorted(ids,key=lambda k:((centers[k][0]-a[0])*axis[0]+(centers[k][1]-a[1])*axis[1],k)))
    check(len(baseline)==len(ids) and set(baseline)==set(ids),"baseline membership")
    levels=set()
    for u in group["units"]:
        f=baseline[u["id"]]
        check(isinstance(f,BaselineFinish) and f.building_id==u["id"],"canonical identity")
        check(type(f.resolved_levels) is int and f.resolved_levels==u["observed_levels"] and 1<=f.resolved_levels<=3,"preserve observed levels")
        levels.add(f.resolved_levels)
        check(f.wall_kind in WALL and f.roof_shape in ROOF_SHAPE and rgb_ok(f.wall_srgb) and rgb_ok(f.roof_srgb),"supported finish inputs")
        check(all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) and 0<=x<=1 for x in (f.facade_age,f.roof_age)),"explicit baseline age")
        check(type(f.observed_roof_color) is bool and type(f.wall_family_compatible) is bool and isinstance(f.identity,str) and bool(f.identity),"baseline provenance")
        observed=u.get("material")
        check(observed is None or observed in WALL,"unmapped observed material")
        check(observed is None or observed==f.wall_kind,"observed material disagrees with baseline")
        roof=u.get("roof")
        if roof:
            # Compare actual roof shape, not just flat/profiled class.
            alias={"gabled":"gable","hipped":"hip","skillion":"shed"}
            check(alias.get(roof,roof)==alias.get(f.roof_shape,f.roof_shape),"observed roof mismatch")
    check(len(levels)==1,"mixed resolved level row: fallback")
    check((next(iter(levels))==1)==(group["category"]=="all_observed_one"),"row category")
    return ids

def plan_row(group, baseline, *, seed=3701, variant="cohesive"):
    """Build two controlled composition alternatives for the same row.
    This is not a geometry or material compiler. Preserve all observed
    attributes; material-family change needs explicit compatible geometry.
    No extra keys, pixels, textures, draws or lights are requested.
    """
    check(variant in {"cohesive","local_repair"},"unknown grammar variant")
    check(type(seed) is int,"seed")
    ids=validate(group,baseline)
    row=group["signature"]
    observed={u["material"] for u in group["units"] if u.get("material")}
    check(len(observed)<=1,"conflicting observed material families: independent fallback")
    count=Counter(f.wall_kind for f in baseline.values())
    family=next(iter(observed)) if observed else min(count,key=lambda k:(-count[k],k))
    check(all(f.wall_kind==family or (f.wall_family_compatible and not u.get("material"))
              for u in group["units"] for f in (baseline[u["id"]],)),"family compatibility: independent fallback")
    base=WALL[family][ticket(row,seed,"wall")%len(WALL[family])]
    # One spatially coherent repair event, selected without depending on
    # evaluation order or LOD; do not model an observed renovation date.
    # Choose one unit, or two adjacent units for rows of >=9.
    count_repair=2 if len(ids)>=9 else 1
    start=ticket(row,seed,"repair-location")%(len(ids)-count_repair+1)
    repair_ids=frozenset(ids[start:start+count_repair]) if variant=="local_repair" else frozenset()
    roof_bases={k:v[ticket(row,seed,"roof",k)%len(v)] for k,v in ROOF.items()}
    result={}
    for bid in ids:
        f=baseline[bid];unit=next(u for u in group["units"] if u["id"]==bid)
        # Shared family, restrained local variation with no independent
        # whole-building random material draw. Keep observed base paint.
        # A low-amplitude blend stays within the existing V5 palette hull.
        target=WALL[family][ticket(row,seed,bid,"wall-tone")%len(WALL[family])]
        wall=f.wall_srgb if unit.get("material") else mix(base,target,.16)
        rk=ROOF_SHAPE[f.roof_shape]
        rbase=roof_bases[rk]
        alt=ROOF[rk][ticket(row,seed,bid,"roof-tone")%len(ROOF[rk])]
        repair=bid in repair_ids
        if repair:
            alt=max(ROOF[rk],key=lambda v:sum((x-y)**2 for x,y in zip(v,rbase)))
        roof=f.roof_srgb if f.observed_roof_color else mix(rbase,alt,.72 if repair else .18)
        # Keep actual/procedural baseline ages. Do not equate paint tone with
        # actual condition; no inferred year or fabricated condition.
        result[bid]=dict(building_id=bid,identity=f.identity,
            resolved_levels=f.resolved_levels,roof_shape=f.roof_shape,
            wall_kind=family,wall_srgb=wall,wall405=(*linear(wall),KIND[family]),
            roof_srgb=roof,roof405=(*linear(roof),0 if rk=="flat" else 1),
            facade_age=f.facade_age,roof_age=f.roof_age,
            material_source="observed material / preserved baseline color" if unit.get("material") else "contextual design prior",
            roof_color_source="observed / unchanged" if f.observed_roof_color else "contextual design prior",
            repair_intent=repair and not f.observed_roof_color,
            # Document macrozone hierarchy, but never activate unsupported
            # per-floor paint records. G2 needs a separate shared contract.
            zones=("vehicle_level","existing_upper_volume") if f.resolved_levels>1 else ("vehicle_level",),
            upper_zone_transport="BLOCKED_PENDING_CONTRACT" if f.resolved_levels>1 else "NOT_NEEDED")
    return dict(status="INTENT_ONLY",row_signature=row,variant=variant,seed=seed,
                row_ids=ids,wall_family=family,units=result,
                geometry_delta_requested=0,semantic_key_delta_requested=0,
                extra_draw_groups_requested=0,extra_lights_requested=0,
                runtime_binding_verified=False,artistic_accepted=False)
