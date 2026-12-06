"""Opaque material and architectural aperture intent, CPU only, A06 owns optics."""
from pcg import material_grammar as mg
from pcg.archetypes import stable

def build_intent(spec,layout):
    a=spec["archetype"]
    year=(spec.get("geo") or {}).get("construction_year")
    modern=a in {"modern_ribbon","office_stone_grid","glass_grid","office_glass_pavilion"}
    t=(stable(spec["building_id"],spec["seed"],"opaque-palette")%1000)/1000.
    age=.30 if year is None else min(.75,max(.08,(2026-year)/110.))
    if modern:age*=.55
    def style(family,rgb,rough,metal,condition=age):
        return dict(family=family,linear_rgb=list(rgb),roughness=rough,metallic=metal,condition=condition,
                    provenance=dict(kind="reference_prior",reference="A04 opaque facade architecture; inferred finish"))
    def blend(lo,hi):return tuple(x+(y-x)*t for x,y in zip(lo,hi))
    body="brick" if a=="masonry_office" else "stone" if a in {"civic_block","office_stone_grid"} else "composite"
    styles={
        "body":style(body,blend((.49,.47,.42),(.76,.73,.68)) if body!="brick" else blend((.36,.18,.11),(.54,.32,.22)),.68 if body!="composite" else .46,.0 if body!="composite" else .12),
        "plinth":style("stone",blend((.25,.25,.24),(.48,.46,.41)),.78,0.),
        "crown":style("painted_metal" if modern else "stone",blend((.32,.34,.34),(.57,.56,.52)),.55,.14 if modern else 0.),
        "roof":style("membrane" if spec["roof"]=="flat" else "clay_tile",
                     blend((.16,.17,.17),(.29,.29,.26)) if spec["roof"]=="flat" else blend((.24,.12,.08),(.44,.25,.15)),.81,0.)
    }
    out={}
    h=layout.floor_levels[-1]
    for f in layout.facades:
        system="none" if f.party else "curtain_wall" if a in {"glass_grid","office_glass_pavilion","modern_ribbon"} else "office_punched"
        def assign(finish):return dict(finish=finish,window_system=system,guard="none")
        zones=[]
        for id,role,z0,z1,finish in [("base","base",0.,min(.48,h*.12),"plinth"),
                                     ("crown","crown",max(h-.45,h*.88),h,"crown")]:
            if z1>z0:zones.append(dict(id=id,role=role,rect=[0.,z0,f.length,z1],assignment=assign(finish)))
        out[f.id]=dict(default=assign("body"),zones=zones)
    return mg.canonicalize(dict(schema=mg.SCHEMA,building_id=layout.building_id,footprint_digest=layout.footprint_digest,
         use="office",seed=spec["seed"],styles=styles,facades=out,roof_finish="roof"),layout,"office")
