"""A01 opaque architectural finish authoring, no native activation.

The coordinator's Material Grammar V2 validator is the sole canonicalizer.
No optical/frame/interior parameters, shader code or private binary IDs.
"""
from pcg import material_grammar as mg
from pcg.archetypes import stable
from .grammar import PROFILES, OPAQUE_GUARD_PROFILES

# sRGB swatches are reference priors, converted to linear once.
# Body, accent, base, crown. Select one coordinated palette per building.
PALETTES = {
    "industrial_grid": (
        (("ceramic","E6E1D8"),("brick","995E45"),("brick","64554D"),("ceramic","CCC7BD")),
        (("ceramic","E5E8E5"),("ceramic","626F75"),("stone","555B5D"),("ceramic","B8C2C2")),
        (("ceramic","D9D4C8"),("ceramic","A88357"),("brick","68594F"),("ceramic","E6E1D8"))),
    "sectional_entrances": (
        (("plaster","E0DDD3"),("brick","AC785E"),("stone","77726B"),("plaster","D0CBC0")),
        (("ceramic","DDE2DF"),("ceramic","8D9A96"),("stone","59605E"),("ceramic","C4CBC7"))),
    "staggered_balconies": (
        (("ceramic","E8E6DF"),("ceramic","B36C4B"),("stone","64666A"),("ceramic","D4D3CD")),
        (("plaster","D9DBD7"),("composite","8F9DA0"),("stone","686E70"),("plaster","E8E6DF"))),
    "brick_deep_bays": (
        (("brick","A8755B"),("brick","775344"),("brick","67584E"),("brick","B99477")),
        (("brick","C0AB91"),("brick","987E67"),("stone","6F665C"),("brick","C0AB91"))),
    "perimeter_urban": (
        (("brick","B18969"),("plaster","DCD6C9"),("stone","8A8173"),("brick","B18969")),
        (("brick","C7B6A1"),("brick","9A755F"),("stone","777066"),("brick","C7B6A1"))),
    "stacked_frame": (
        (("ceramic","E4E2DB"),("composite","62676B"),("stone","64676A"),("composite","8D989B")),
        (("plaster","E3DCCD"),("brick","9B6F55"),("stone","72695E"),("ceramic","C4B6A3"))),
    "transitional_loggia": (
        (("plaster","D8C8B2"),("plaster","B39B80"),("stone","8E8171"),("plaster","C7B89F")),
        (("plaster","DDD8CB"),("plaster","A7B3AC"),("stone","7A807B"),("plaster","D4D0C3"))),
    "glass_corner_tower": (
        (("composite","C8CFD1"),("composite","656F76"),("stone","687176"),("composite","ADB7BC")),
        (("ceramic","E2DFD7"),("composite","68757C"),("stone","737878"),("composite","AAB4BA"))),
    "horizontal_terraces": (
        (("plaster","E8E5DC"),("composite","B5ACA1"),("stone","7B7770"),("plaster","E8E5DC")),
        (("ceramic","E2E5E2"),("composite","9AA9AD"),("stone","687579"),("ceramic","E2E5E2"))),
    "landmark_fins": (
        (("composite","DBDEDA"),("composite","7A858A"),("stone","606C72"),("composite","A2ADAF")),
        (("ceramic","E5DED0"),("composite","A58E73"),("stone","746C61"),("ceramic","CAC2B4"))),
}
ROUGH = {"ceramic":.48,"brick":.79,"stone":.72,"plaster":.81,
         "composite":.43,"membrane":.88}

def _linear(h):
    def channel(x):
        x=int(x,16)/255
        return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4
    return [channel(h[i:i+2]) for i in (0,2,4)]

def _style(family, hexrgb, condition, reference):
    return dict(family=family,linear_rgb=_linear(hexrgb),roughness=ROUGH[family],
                metallic=0.,condition=condition,
                provenance=dict(kind="reference_prior",reference=reference))

def author(layout, archetype_id, seed, construction_year=None, reference_year=2026, *,
           palette_index=None, macro_phase=None):
    """Return canonical bounded intent + stable identity, independent of LOD.

    Construction year conditions an inferred prior, not measured degradation.
    Zone boundaries are snapped to floor levels and actual bay midpoints.
    No window optics or glazing material is authored.
    Explicit palette_index and macro_phase are Showcase-only finish choices;
    they leave the input layout, seed and all existing default calls unchanged.
    """
    s=PROFILES[archetype_id]
    if construction_year is not None and not 1990<=int(construction_year)<=reference_year:
        raise ValueError("A01 incompatible construction year")
    age=reference_year-int(construction_year) if construction_year is not None else 12
    condition=min(.34,.045+age*.007)
    palettes=PALETTES[archetype_id]
    if palette_index is None:
        palette_index=stable(layout.building_id,seed,"a01-opaque-palette")%len(palettes)
    if type(palette_index) is not int or not 0<=palette_index<len(palettes):
        raise ValueError("A01 incompatible palette index")
    palette=palettes[palette_index]
    ref="A01 modern residential photo reference prior: "+archetype_id
    styles={key:_style(family,color,condition,ref)
            for key,(family,color) in zip(("body","accent","base","crown"),palette)}
    styles["roof"]=_style("membrane","5C6164",min(.40,condition+.04),ref)
    levels=layout.floor_levels
    nf=len(levels)-1
    base=min(s.base_floors,max(1,nf//4))
    crown=nf-1 if archetype_id in ("stacked_frame","transitional_loggia","landmark_fins") and nf>=6 else nf
    # GIS curves and segmented facades frequently have fewer than four
    # bays on each tiny edge. Group these edges by a building-wide metric
    # axis, rather than restart the palette at each polygon vertex.
    from shapely.geometry import MultiPoint
    points=[p for f in layout.facades if not f.courtyard for p in (f.start,f.end)]
    ring=list(MultiPoint(points).minimum_rotated_rectangle.exterior.coords)
    import math
    q0,q1=max(zip(ring,ring[1:]),key=lambda q:math.dist(*q))
    norm=math.dist(q0,q1)
    axis=((q1[0]-q0[0])/norm,(q1[1]-q0[1])/norm)
    if axis[0]<0 or (axis[0]==0 and axis[1]<0):
        axis=(-axis[0],-axis[1])
    def projection(p):return p[0]*axis[0]+p[1]*axis[1]
    lo,hi=min(map(projection,points)),max(map(projection,points))
    if macro_phase is None:
        macro_phase=stable(layout.building_id,seed,"a01-macro-field")%2
    if type(macro_phase) is not int or macro_phase not in (0,1):
        raise ValueError("A01 incompatible macro phase")
    block_phase=macro_phase
    low,high=(.14,.42) if block_phase==0 else (.58,.86)
    rows={}
    for f in layout.facades:
        default="body"
        system="none" if f.party else ("curtain_wall" if archetype_id=="glass_corner_tower" else "domestic")
        guard="none" if f.party or f.courtyard else ("opaque_panel" if archetype_id in OPAQUE_GUARD_PROFILES else "straight_metal")
        def assignment(finish):
            return dict(finish=finish,window_system=system,guard=guard)
        zones=[]
        def zone(role,u0,z0,u1,z1,finish):
            if u1-u0>.01 and z1-z0>.01:
                zones.append(dict(id=f"{role}-{len(zones):02d}",role=role,
                                  rect=[u0,z0,u1,z1],assignment=assignment(finish)))
        if not f.party:
            zone("base",0.,levels[0],f.length,levels[base],"base")
            zone("crown",0.,levels[crown],f.length,levels[-1],"crown")
            # Large color fields, not independent window-by-window random colors.
            cols=sorted(o.u+o.width/2 for o in f.openings if o.floor==1 and o.role=="window")
            if len(cols)<4 and archetype_id in ("industrial_grid","sectional_entrances","stacked_frame","landmark_fins"):
                center=(projection(f.start)+projection(f.end))*.5
                t=(center-lo)/max(hi-lo,1e-8)
                if low<=t<high:
                    default="accent"
            if len(cols)>=4 and archetype_id not in ("horizontal_terraces","brick_deep_bays"):
                step=max(2,s.group)
                phase=stable(layout.building_id,seed,f.id,"a01-color-band")%2
                for i in range(0,len(cols),step):
                    if (i//step+phase)%2:
                        continue
                    u0=0. if i==0 else (cols[i-1]+cols[i])/2
                    j=min(i+step,len(cols))
                    u1=f.length if j==len(cols) else (cols[j-1]+cols[j])/2
                    if u1-u0>=3.:
                        zone("vertical_block",u0,levels[base],u1,levels[crown],"accent")
                    if len(zones)>=48:
                        break
            if archetype_id=="horizontal_terraces" and nf>=6:
                # Broad continuous band, not simulated railing silhouettes.
                mid=max(base+1,nf//2)
                if mid+1<crown:
                    zone("ribbon",0.,levels[mid],f.length,levels[mid+1],"accent")
        rows[f.id]=dict(default=assignment(default),zones=zones)
    intent=dict(schema=mg.SCHEMA,building_id=layout.building_id,
                footprint_digest=layout.footprint_digest,use="apartments",
                seed=seed,styles=styles,facades=rows,roof_finish="roof")
    return mg.canonicalize(intent,layout,"apartments")
