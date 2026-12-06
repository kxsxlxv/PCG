"""Release candidate: opt-in resolved-office callback, shared PCG2/PCS1 only.

No test-ID dependency: exact frozen references are a separate native audit.
All other cases return a reason and require the existing common generator.
No private marker, no change to wall/window ABI, no external assets.
"""
import json
from pathlib import Path
from shapely.errors import GEOSException
from pcg.archetypes import stable
from .occupied_bridge import TIERS,encode
from .occupied_economy_far import build as economy
from .occupied_sections import choose_sections

def roof_prior(case):
    # Existing shared compiler footer consumes normalized sRGB. These are
    # inferred membrane colors, not observed aerial colors. Do not invent
    # a color where explicit roof color/material has been observed.
    tags=case.get("geo",{}).get("observations_osm",{})
    if any(tags.get(k) for k in ("roof:colour","roof:color","roof:material")):return None
    t=stable(case["building_id"],case["seed"],"a04-membrane")%1000/1000.
    a=case["archetype"]
    base=(.42,.43,.43) if a=="office_stone_grid" else (.46,.48,.49)
    return dict(source="regional_design_prior",srgb=[v+.08*t for v in base],confidence=.72)

def generate(case,ref=None,version=2):
    """Return all three validated recipes or reason; never silently change GIS.

    Input is canonical resolved spec from shared adapter/office resolver.
    Caller must use existing common generator for None, preserving source ID.
    No global dispatch registration performed here.
    """
    try:
        sections,reason=choose_sections(case)
        if sections is None:return None,reason
        if not case.get("building_id") or not case.get("geo") or "floor_source" not in case["geo"] or "height_source" not in case["geo"]:
            return None,"missing resolved GIS provenance"
        result={}
        for tier in TIERS:
            recipe,report=economy(case,ref,tier,release=version)
            prior=roof_prior(case)
            if prior:recipe["plan"]["roof_appearance"]=prior
            result[tier]=(recipe,report)
        first=result["Near"][0]["plan"]["architecture"]
        if any(r["plan"]["architecture"]!=first for r,_ in result.values()):
            raise ValueError("LOD aperture drift")
        return result,None
    except (ValueError,TypeError,KeyError,ArithmeticError,GEOSException) as exc:
        return None,str(exc)

def dispatch(case,common_fallback,ref=None):
    result,reason=generate(case,ref)
    return (result,{"source":"A04 occupied release","reason":None}) if result is not None else (common_fallback(case),{"source":"common","reason":reason})

def cook_release(case,ref,out):
    all_tiers,reason=generate(case,ref)
    if all_tiers is None:raise ValueError("Selected release case unsupported: "+reason)
    out.mkdir(parents=True,exist_ok=False)
    reports={};first=all_tiers["Near"][0]
    def write(path,obj):path.write_text(json.dumps(obj,indent=2,allow_nan=False),encoding="utf-8")
    for tier,(recipe,report) in all_tiers.items():
        suffix="" if tier=="Near" else "-"+tier
        (out/(tier+".pcgm")).write_bytes(encode(recipe))
        write(out/("semantic-input"+suffix+".json"),recipe);reports[tier]=report
    plan=dict(case,roof_actual="flat",facades=first["plan"]["architecture"]["facades"],
              floor_levels=first["plan"]["architecture"]["floor_levels"],occupied_research=True,
              comparison_scope="FINAL-2 release candidate, opaque ribbon articulation, supported service units, existing roof prior, economical Far")
    write(out/"plan.json",plan);write(out/"mesh-report.json",reports)
    return reports
