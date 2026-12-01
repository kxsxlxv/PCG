"""A03 opt-in Architecture Adapter V1. Only canonical existing module roles."""
from pcg import adler
from . import design

# Existing compiler detail roles only; the stable module ID still records
# the precise retail intent. Opaque fascia and spandrel must not use a
# balcony guard material, which has a different visual interpretation.
ROLES = {
    "retail_canopy": "canopy",
    "retail_coping": "crown",
    "retail_fascia": "belt",
    "retail_spandrel": "belt",
    "retail_portal_pier": "piers",
    "retail_panel_joint": "piers",
    "retail_skylight": "skylight",
    "retail_hvac": "equipment",
    "retail_plant_plinth": "equipment",
    "retail_plant_cap": "equipment",
    "retail_skylight_curb": "equipment",
    "retail_bracket": "post",
    "retail_parapet": "parapet",
    "retail_entry_screen": "piers",
    "retail_atrium_pier": "piers",
    "retail_atrium_crown": "belt",
    "retail_upper_band": "belt",
}

def resolve(spec, footprint):
    if spec.get("archetype_lane") != "retail" or spec.get("use") != "retail":
        raise ValueError("A03 accepts only explicitly tagged retail cases")
    if footprint.building_id != spec["building_id"]:
        raise ValueError("building identity mismatch")
    if spec["archetype"] not in design.IDS:
        raise ValueError("Unknown retail archetype")
    archetype = adler.BY_ID[spec["archetype"]]
    if not archetype.levels[0] <= spec["floors"] <= archetype.levels[1]:
        raise ValueError("Retail floor count incompatible with archetype")
    if spec.get("geo", {}).get("observations_osm", {}).get("building:part"):
        raise ValueError("Retail V1 does not infer a building-part shell")
    return archetype

def plan(spec, footprint, archetype, party):
    return design.plan(footprint, archetype, spec["floors"], spec["eave_m"],
                       party, spec["seed"])

def _modules(spec, footprint, layout, front, archetype, roof, obstacles):
    for module in design.attachments(footprint, layout, front, archetype,
            spec["seed"], roof, spec["eave_m"], spec["observed_height"], obstacles):
        # No new native role/material IDs or semantic layouts in V1.
        yield dict(module, kind=ROLES[module["kind"]],
                   material="concrete" if module["material"]=="guard" else module["material"])

def attachments(spec, footprint, layout, front, archetype, actual_roof, obstacles):
    return [m for m in _modules(spec, footprint, layout, front, archetype,
                              actual_roof, obstacles) if "corners" not in m]

def roof_modules(spec, footprint, layout, archetype, shell, actual_roof, obstacles):
    # Replaces generic eaves and accessories. The shell remains canonical,
    # including observed pitched roofs; V1 adds no pitched-roof furniture.
    party=tuple(map(tuple,spec.get("party_edges",())))
    front=adler._front_edge(footprint,party,None)
    return [m for m in _modules(spec, footprint, layout, front, archetype,
                              actual_roof, obstacles) if "corners" in m]
