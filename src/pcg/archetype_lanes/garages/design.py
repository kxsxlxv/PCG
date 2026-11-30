"""A05 owned prototype. No shared dispatch or native renderer changes.

Geometry uses canonical facade coordinates and existing box ABI for closed
garage gates. Parking decks are structural intent, NOT rendered geometry.
Observed GIS is never changed. Far gate persistence requires semantic review.
"""
from dataclasses import dataclass, replace
import math
from shapely.geometry import Polygon
from pcg.architecture import Profile, plan_facades
from pcg.archetypes import stable


@dataclass(frozen=True)
class Design:
    subtype: str
    shell: str
    roof: str
    source: str


@dataclass(frozen=True)
class Gate:
    facade: str
    u: float
    U: float
    z: float
    Z: float
    finish: str
    color: str
    condition: str


def select(footprint, tags, seed, floors, year=None, roof=None):
    """Distinguish observed use from inference, never create extra storeys."""
    if type(floors) is not int or floors < 1:
        raise ValueError("invalid level count")
    building, parking = tags.get("building"), tags.get("parking")
    if parking in {"surface", "underground", "street_side", "lane"}:
        raise ValueError("not an above-ground garage building")
    if parking == "multi-storey" or building in {"parking", "parking_garage"}:
        if parking == "multi-storey" and floors < 2:
            raise ValueError("multi-storey parking requires at least two resolved levels")
        # No open/closed classification from tag alone.
        return Design("parking_deck" if floors > 1 else "parking_hall",
                      "parking_unresolved", roof or "flat", "OSM parking")
    if building not in {"garage", "garages"} and parking != "garage_boxes":
        raise ValueError("not garage scope")
    subtype = "garage_overbuild" if floors > 1 else (
        "garage_row" if building == "garages" or parking == "garage_boxes" else "garage_single")
    if subtype == "garage_single" and footprint.polygon().area >= 60:
        subtype = "garage_large"  # dimensional inference, not an observed row
    # Regional prior only, never overrides an observed roof.
    if roof is None:
        ticket = stable(footprint.building_id, seed, "a05-roof") % 100
        roof = "flat" if ticket < 75 else "shed" if ticket < 95 else "gable"
    materials = {"brick": "brick", "metal": "metal", "concrete": "concrete"}
    observed = tags.get("building:material")
    if observed in materials:
        shell = materials[observed]
    else:
        ticket = stable(footprint.building_id, seed, "a05-shell") % 100
        brick_cutoff, concrete_cutoff = (25, 85) if year and year >= 2000 else (65, 85)
        shell = "brick" if ticket < brick_cutoff else "concrete" if ticket < concrete_cutoff else "metal"
    return Design(subtype, shell, roof, "OSM garage + inferred subtype/finish")


def front_edge(footprint, party, subtype, direction=None):
    """Prefer a short usable gable for a single box, long front for rows."""
    party = set(party)
    eligible = []
    ring = footprint.exterior
    for i, (a, b) in enumerate(zip(ring, ring[1:] + ring[:1])):
        length = math.dist(a, b)
        if (0, i) in party or length < 2.78:
            continue
        align = 0.0
        if direction is not None:
            norm = math.hypot(*direction)
            if norm:
                align = ((b[1]-a[1])*direction[0]-(b[0]-a[0])*direction[1])/(length*norm)
        score = (1/(1+abs(length-3.4)) if subtype == "garage_single" else length)
        score *= 1 + .35*align
        eligible.append((score, -i))
    return (0, -max(eligible)[1]) if eligible else None


def plan(footprint, design, floors, eave, party, seed, direction=None):
    if design.subtype.startswith("parking_"):
        raise ValueError("parking structural compiler not integrated")
    if type(floors) is not int or floors < 1 or not math.isfinite(eave) or eave/floors < 1.8:
        raise ValueError("insufficient clear height")
    front = front_edge(footprint, party, design.subtype, direction)
    # Canonical wall profiles; no pedestrian door behind vehicle gates.
    overbuild = design.subtype == "garage_overbuild"
    profile = Profile(design.subtype, 1.0, .65 if overbuild else .55,
                      1.35 if overbuild else .8, 3.1, .30, 1.0, 1.6, .10)
    def slot(r,e,f,b,c,L):
        # Utility clerestories, never a residential or parking facade.
        return "window" if overbuild and f>0 and r==0 and b%2==0 else "blank"
    layout = plan_facades(footprint, eave, floors, profile, entrance_edge=front,
                          party_edges=party, slot_policy=slot)
    layout = replace(layout, facades=tuple(replace(fc, openings=tuple(
        o for o in fc.openings if o.role!="door")) for fc in layout.facades))
    return layout, front, {}


def gates(footprint, layout, front, design, seed, year=None):
    """Fixed metric pitches, positive piers, independent muted door paint."""
    if front is None:
        return ()
    fid = f"{footprint.building_id}:facade:{front[0]}:{front[1]}"
    fc = next(f for f in layout.facades if f.id == fid)
    if fc.party or fc.courtyard:
        return ()
    margin = .22
    count = (1 if design.subtype == "garage_single" else
             max(1, int((fc.length-.15)/4.2)) if design.subtype == "garage_large" else
             max(1, int((fc.length-.15)/3.15)))
    # Do not squeeze vehicle gates into narrow residual spans.
    step = (fc.length-2*margin)/count
    width = min(3.35 if design.subtype == "garage_large" else 2.85, step-.24)
    high = min(2.45, layout.floor_levels[1]-.23)
    if width < 2.1 or high < 1.8:
        return ()
    palette = ("grey", "grey", "grey", "blue_grey", "blue_grey", "sage", "sage", "beige", "dark_green", "brown")
    result = []
    for i in range(count):
        mid = margin + (i+.5)*step
        key = stable(footprint.building_id, seed, "a05-gate", i)
        finish = "sectional" if year and year >= 2000 and key%4 else "steel_swing"
        wear = "light" if year and year >= 2010 else ("weathered" if key%4 else "repainted")
        paint_key = stable(footprint.building_id, seed, "a05-gate-paint", i)
        result.append(Gate(fid, mid-width/2, mid+width/2, .055, high,
                           finish, palette[paint_key%len(palette)], wear))
    return tuple(result)


def attachments(footprint, layout, front, design, seed, roof, eave,
                observed_height, obstacles=(), year=None):
    """Existing box ABI. Paint choices are intent only until semantic mapping.
    Atomic panel is primary; trim is optional. No extrusion onto party walls.
    """
    poly = footprint.polygon()
    faces = {f.id: f for f in layout.facades}
    out = []
    def box(fc, kind, u, U, z, Z, d0, d1, material, secondary):
        if fc.party or fc.courtyard or not (0 <= u < U <= fc.length and 0 <= z < Z <= eave):
            return False
        shape = Polygon([fc.point(x, 0, -d)[:2] for x, d in
                         ((u,max(0,d0)),(U,max(0,d0)),(U,d1),(u,d1))])
        if shape.intersection(poly).area > 1e-6 or any(shape.intersection(g).area > 1e-6 for g in obstacles):
            return False
        out.append(dict(id=f"{fc.id}:a05:{kind}:{len(out)}", kind=kind, facade=fc.id,
                        u=u,U=U,z=z,Z=Z,d0=d0,d1=d1,material=material,secondary=secondary))
        return True
    for gate in gates(footprint, layout, front, design, seed, year):
        fc = faces[gate.facade]
        u,U,z,Z = gate.u,gate.U,gate.z,gate.Z
        if not box(fc,"garage_row",u,U,z,Z,0.,.065,"concrete",False):
            continue
        # Jambs abut the leaf rather than intersecting it. Opaque painted trim
        # uses the existing shared ABI; per-leaf colour remains intent.
        for a,b in ((u-.075,u),(U,U+.075)):
            box(fc,"gate_jamb",a,b,z,Z,0.,.095,"concrete",True)
        if gate.finish == "steel_swing":
            mid = (u+U)/2
            box(fc,"gate_seam",mid-.012,mid+.012,z+.025,Z-.025,.065,.080,"concrete",True)
            # Paired latch blocks offset from the seam, no decorative random placement.
            for x in (mid-.13,mid+.13):
                h=min(1.05,Z-.15)
                box(fc,"gate_seam",x-.045,x+.045,h-.035,h+.035,.065,.115,"concrete",True)
            # Two pairs of articulated hinge plates; attached at the gate face.
            for x in (u+.065,U-.065):
                for h in (z+.32,Z-.32):
                    box(fc,"gate_seam",x-.025,x+.025,h-.065,h+.065,.065,.095,"concrete",True)
        else:
            for i in range(1,4):
                h = z+(Z-z)*i/4
                box(fc,"gate_seam",u+.035,U-.035,h-.009,h+.009,.065,.080,"concrete",True)
        box(fc,"gate_lintel",u-.035,U+.035,Z,Z+.075,0.,.065,"concrete",True)
    # Overbuilt garages have a structural slab line above the vehicle level.
    # Keep it in Lite too; do not extend into adjoining parcels or openings.
    if design.subtype == "garage_overbuild":
        level = layout.floor_levels[1]
        for fc in layout.facades:
            if fc.length > .6:
                box(fc,"gate_lintel",.045,fc.length-.045,level-.085,level+.085,
                    0.,.09,"concrete",False)
    # Drainage intent is restricted to unobstructed end piers on flat/shed
    # roofs. No assumed connection through an overhanging pitched roof.
    if roof in {"flat","shed"} and front is not None:
        fc = faces[f"{footprint.building_id}:facade:{front[0]}:{front[1]}"]
        if eave > .5 and fc.length >= 2.8:
            box(fc,"downpipe",.07,.145,.12,eave-.16,0.,.11,"concrete",True)
    return out


def parking_intent(footprint, design, floors, eave, party):
    """Structural bay/deck metadata for coordinator's future open shell ABI.
    Not a mesh; no ramps or invented occupancy. Preserve resolved levels.
    """
    if not design.subtype.startswith("parking_") or floors < 1 or eave/floors < 2.4:
        raise ValueError("unsupported parking height/use")
    party = set(party)
    pitch = eave/floors
    facades = []
    for i,(a,b) in enumerate(zip(footprint.exterior,footprint.exterior[1:]+footprint.exterior[:1])):
        L=math.dist(a,b)
        if (0,i) in party or L < 5.5:
            continue
        count=max(1,round(L/7.2))
        step=L/count
        facades.append(dict(edge=(0,i), length=L, columns=tuple(k*step for k in range(count+1)),
                            bay_width=step, column_width=.45))
    return dict(levels=tuple(i*pitch for i in range(floors+1)), slab_depth=min(.32,pitch*.12),
                parapet_height=min(1.05,pitch*.35), structural_bays=facades,
                envelope="unresolved", ramp=None, native_supported=False)
