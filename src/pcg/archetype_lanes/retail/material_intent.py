"""A03 canonical CPU material intent, no native transport or window shader.

Window-system tokens express architectural aperture use only; A06 resolves
their actual frames, optics, rooms and night response.
"""
from pcg.material_grammar import SCHEMA,canonicalize,digest
from pcg.archetypes import stable
from .design import N,M,G,C,IDS

def material_intent(layout,archetype,seed,roof,year=None):
    if archetype not in IDS:raise ValueError("A03 only")
    if roof not in ("flat","gable","hip","shed","pyramid","gabled","hipped","skillion"):
        raise ValueError("Unsupported roof intent")
    key=stable(layout.building_id,seed,"retail-material-v2")
    # Linear reflectance palette: muted warm/cool neutral finishes; no
    # uniform random saturated colors or independently random facade tint.
    index=key%5
    neutral=((.48,.46,.41),(.56,.57,.53),(.61,.59,.54),(.43,.47,.49),(.68,.65,.59))[index]
    age=.20+.38*((key>>8)%101)/100.
    if year is not None:age=.18 if year>=2015 else .38 if year>=1995 else .58
    base_family,body_family,roof_family={
        N:("stone","brick" if key%4==0 else "plaster","membrane"),
        M:("concrete","profiled_metal" if key%3 else "composite","membrane"),
        G:("stone","composite","membrane"),
        C:("stone","ceramic" if key%3 else "composite","membrane")}[archetype]
    if roof!="flat":roof_family="standing_seam" if key%3 else "clay_tile"
    def style(family,rgb,r,m,condition=age):
        return dict(family=family,linear_rgb=list(rgb),roughness=r,metallic=m,condition=condition,
                    provenance=dict(kind="reference_prior",reference="A03 retail reference matrix; inferred finish"))
    body_rgb=(.23,.29,.32) if archetype==G else neutral
    styles={
        "body":style(body_family,body_rgb,.51 if archetype in (G,M) else .73,.12 if archetype in (G,M) else .0),
        "plinth":style(base_family,(.28,.29,.27),.78,0),
        "fascia":style("painted_metal",(.15,.19,.20) if archetype==G else (.23,.26,.26),.54,.12),
        "roof":style(roof_family,(.19,.20,.19) if roof_family!="clay_tile" else (.32,.15,.10),.84 if roof=="flat" else .62,.0 if roof=="flat" else .12),
    }
    top=layout.floor_levels[-1]
    result={}
    for f in layout.facades:
        # Keep same facade identity and aperture grammar, not a new frame
        # model. Party and blank service walls always request "none".
        window="none" if f.party or not f.openings else "curtain_wall" if archetype==G else "storefront"
        def assignment(finish):
            return dict(finish=finish,window_system=window,guard="none")
        zones=[]
        def zone(role,z,Z,finish):
            if Z-z>.01:
                zones.append(dict(id=role,role=role,rect=[0.,z,f.length,Z],assignment=assignment(finish)))
        # Half-open, disjoint opaque finish intents; actual opening
        # masks remain canonical and will override finish zones.
        zone("base",0.,min(.48,top*.12),"plinth")
        zone("crown",top-min(.55,top*.15),top,"fascia")
        if archetype in (G,C,M):
            for i,z in enumerate(layout.floor_levels[1:-1],1):
                low=max(.48,z-.23);high=min(top-min(.55,top*.15),z+.12)
                if high>low:
                    zones.append(dict(id=f"ribbon:{i}",role="spandrel" if archetype==G else "ribbon",
                                      rect=[0.,low,f.length,high],assignment=assignment("fascia")))
        result[f.id]=dict(default=assignment("body"),zones=zones)
    intent=dict(schema=SCHEMA,building_id=layout.building_id,footprint_digest=layout.footprint_digest,use="retail",
                seed=int(seed),styles=styles,facades=result,roof_finish="roof")
    normalized=canonicalize(intent,layout,"retail")
    return normalized,digest(normalized)
