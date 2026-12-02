"""A02 opaque finish authoring only; no native LUT or shader activation.
Window-system tokens are architectural aperture intent, not optical overrides.
"""
import re
from pcg.material_grammar import SCHEMA,canonicalize,digest
from .design import _stable

# sRGB swatches, not measured reflectances; converted once to linear.
PALETTES={
 "family_inn": ("plaster",("#f0e5d5","#e5d9c8","#f4efe3"),"#bdb3a3"),
 "resort_room_wing": ("plaster",("#f5f0e4","#eae5da","#f4eee3"),"#c4b8a4"),
 "panoramic_hotel": ("stone",("#dedbd1","#e9e5db","#d7d9d7"),"#b4b2a8"),
 "terraced_aparthotel": ("plaster",("#eee7da","#f1eee5","#e7dfd1"),"#b9b1a3"),
 "sanatorium_gallery": ("plaster",("#e7e0d1","#e3ddcf","#eee8db"),"#b6ad98"),
 "urban_boutique_hotel": ("stone",("#e3d8c6","#e9e1d3","#dcd7ca"),"#b3a697"),
}
COLORS={"floralwhite":"#fffaf0","white":"#ffffff","grey":"#808080","gray":"#808080","beige":"#f5f5dc","brown":"#a52a2a","red":"#ff0000","black":"#000000"}
def rgb(value):
    if not isinstance(value,str):return None
    h=COLORS.get(value.strip().lower(),value.strip())
    if not re.fullmatch(r"#[0-9a-fA-F]{6}",h):return None
    channels=[int(h[i:i+2],16)/255 for i in (1,3,5)]
    return [v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in channels]
def build(spec,layout,front):
    name=spec["archetype"]
    family,swatches,accent=PALETTES[name]
    obs=spec.get("geo",{}).get("observations_osm") or {}
    seed=_stable(spec["building_id"],spec["seed"],"opaque hotel v3")
    age=.38 if name=="sanatorium_gallery" else .18
    year=obs.get("start_date")
    if isinstance(year,str) and re.match(r"^\d{4}",year):
        age=max(.08,min(.78,(2026-int(year[:4]))/85))
    def style(family,hexcolor,roughness,metallic=0.,source=None,condition=age):
        return dict(family=family,linear_rgb=rgb(hexcolor),roughness=roughness,metallic=metallic,condition=condition,
                    provenance=dict(kind="observed_osm" if source else "reference_prior",reference=source or "A02 hotel opaque palette V3"))
    body=swatches[seed%len(swatches)]
    observed=obs.get("building:colour")
    body_style=style(family,observed if rgb(observed) else body,.78,source="building:colour="+observed if rgb(observed) else None)
    # OSM colour only establishes hue; finish family/roughness are inferred.
    # Whole-style provenance therefore remains reference_prior.
    if rgb(observed):body_style["provenance"]=dict(kind="reference_prior",reference="OSM building:colour="+observed+"; other fields inferred")
    roofcolor=obs.get("roof:colour")
    flat=spec["roof"]=="flat"
    roof_style=style("membrane" if flat else "clay_tile",roofcolor if rgb(roofcolor) else "#777b7e" if flat else "#a16c4e",.82)
    if rgb(roofcolor):roof_style["provenance"]=dict(kind="reference_prior",reference="OSM roof:colour="+roofcolor+"; other fields inferred")
    styles={"body":body_style,"base":style("stone",accent,.81),"crown":style("plaster",body,.75),"entry":style("stone",swatches[(seed+1)%len(swatches)],.68),"roof":roof_style}
    facades={}
    pitch=layout.floor_levels[1]
    top=layout.floor_levels[-1]
    def assignment(finish,window,guard="none"):return dict(finish=finish,window_system=window,guard=guard)
    for f in layout.facades:
        ri,ei=map(int,f.id.rsplit(":",2)[-2:])
        guest="none" if f.party else "curtain_wall" if name=="panoramic_hotel" else "hotel_guest"
        guard="none" if f.party or f.courtyard or name in ("panoramic_hotel","urban_boutique_hotel") else "straight_metal" if name=="family_inn" else "opaque_panel"
        default=assignment("body",guest,guard)
        zones=[]
        def zone(id,role,u,z,U,Z,a):
            if U-u>1e-6 and Z-z>1e-6:zones.append(dict(id=id,role=role,rect=[u,z,U,Z],assignment=a))
        entry=(ri,ei)==front and not f.party
        zone("base","entrance" if entry else "base",0,0,f.length,pitch,assignment("entry" if entry else "base","storefront" if entry else guest))
        crown=min(.28,(top-pitch)*.1)
        if spec["roof"]=="flat":zone("crown","crown",0,top-crown,f.length,top,assignment("crown",guest,guard))
        facades[f.id]=dict(default=default,zones=zones)
    return canonicalize(dict(schema=SCHEMA,building_id=layout.building_id,footprint_digest=layout.footprint_digest,
        use="hotel",seed=seed,styles=styles,facades=facades,roof_finish="roof"),layout,"hotel")
