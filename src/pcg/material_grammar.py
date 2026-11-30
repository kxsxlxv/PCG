"""Material Grammar V2 authoring contract (CPU only; no PCS1/PCF1 activation).

One canonical intent per building, independent of geometry tier. All coordinates
are building-local metric facade U/Z; a zone overrides a facade's default.
No geometry, opening, material resource or native header is created here.
"""
import hashlib
import json
import math

SCHEMA = "pcg.material-grammar.v2"
USES = frozenset(("apartments", "hotel", "retail", "office", "garage"))
FAMILIES = frozenset(("plaster", "brick", "stone", "concrete", "ceramic",
                      "composite", "painted_metal", "profiled_metal",
                      "standing_seam", "membrane", "clay_tile", "fiber_cement",
                      "gravel", "opaque_spandrel"))
WINDOWS = {
    "apartments": {"none", "domestic", "curtain_wall", "storefront"},
    "hotel": {"none", "hotel_guest", "curtain_wall", "storefront"},
    "retail": {"none", "storefront", "curtain_wall"},
    "office": {"none", "office_punched", "curtain_wall", "storefront"},
    "garage": {"none", "service_window", "opaque_gate"},
}
GUARDS = frozenset(("none", "opaque_panel", "straight_metal", "glass"))
PROVENANCE = frozenset(("observed_osm", "inferred", "reference_prior"))
ZONE_ROLES = frozenset(("base", "body", "crown", "vertical_block", "ribbon",
                        "spandrel", "entrance", "gate"))
MAX_ZONES_PER_FACADE = 64
MAX_FACADES = 4096
MAX_STYLES = 256
MAX_TOTAL_ZONES = 16384

def _object(value, keys, label):
    if type(value) is not dict or set(value) != set(keys):
        raise ValueError(f"{label}: expected exactly {sorted(keys)}")
    return value

def _id(value, label):
    if type(value) is not str or not value or len(value) > 256 or value.strip() != value:
        raise ValueError(f"{label}: invalid identifier")
    return value

def _number(value, label, lo, hi):
    if type(value) not in (int, float) or not lo <= value <= hi or not math.isfinite(value):
        raise ValueError(f"{label}: invalid finite number")
    v = float(value)
    return 0.0 if v == 0 else v

def _choice(value, choices, label):
    if type(value) is not str or value not in choices:
        raise ValueError(f"{label}: unknown value {value!r}")
    return value

def _seq(value, label, maximum):
    if not isinstance(value, (tuple, list)) or len(value) > maximum:
        raise ValueError(f"{label}: invalid sequence length")
    return value

def _rgb(value):
    if len(_seq(value, "linear_rgb", 3)) != 3:
        raise ValueError("linear_rgb: exactly three channels")
    return [_number(v, "linear_rgb", 0, 1) for v in value]

def _source(value):
    v = _object(value, ("kind", "reference"), "provenance")
    return {"kind": _choice(v["kind"], PROVENANCE, "provenance.kind"),
            "reference": _id(v["reference"], "provenance.reference")}

def _style(value):
    v = _object(value, ("family", "linear_rgb", "roughness", "metallic",
                        "condition", "provenance"), "style")
    return {"family": _choice(v["family"], FAMILIES, "family"),
            "linear_rgb": _rgb(v["linear_rgb"]),
            "roughness": _number(v["roughness"], "roughness", 0, 1),
            "metallic": _number(v["metallic"], "metallic", 0, 1),
            # 0 = maintained/new, 1 = strong age/weathering; not a measured fact.
            "condition": _number(v["condition"], "condition", 0, 1),
            "provenance": _source(v["provenance"])}

def _assignment(value, use, party, styles):
    v = _object(value, ("finish", "window_system", "guard"), "assignment")
    finish = _id(v["finish"], "finish")
    if finish not in styles:
        raise ValueError("unknown finish")
    window = _choice(v["window_system"], WINDOWS[use], "window_system")
    guard = _choice(v["guard"], GUARDS, "guard")
    if party and (window != "none" or guard != "none"):
        raise ValueError("party facade must remain closed")
    return {"finish": finish, "window_system": window, "guard": guard}

def _rect(value, length, low, high):
    if len(_seq(value, "rect", 4)) != 4:
        raise ValueError("rect: expected [u0,z0,u1,z1]")
    u0, z0, u1, z1 = (_number(v, "rect", lo, hi) for v, lo, hi in
                      zip(value, (0, low, 0, low), (length, high, length, high)))
    if not u0 < u1 or not z0 < z1:
        raise ValueError("rect: empty or reversed")
    return [u0, z0, u1, z1]

def _intersects(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])

def canonicalize(intent, layout, use):
    """Validate against canonical ArchitecturePlan; return independent JSON data.

    Default covers each facade; disjoint half-open rectangles override it.
    Exact shared layout identity is required (no invented facade IDs). No tier
    is accepted: the same normalized object is reused by every tier.
    Roof intent is global in this initial authoring contract; occupied sections
    will need an explicit versioned mapping before activation.
    """
    use = _choice(use, USES, "use")
    v = _object(intent, ("schema", "building_id", "footprint_digest", "use",
                         "seed", "styles", "facades", "roof_finish"), "intent")
    if v["schema"] != SCHEMA or v["building_id"] != layout.building_id or v["footprint_digest"] != layout.footprint_digest or v["use"] != use:
        raise ValueError("material plan identity mismatch")
    if type(v["seed"]) is not int or not 0 <= v["seed"] < 2**64:
        raise ValueError("seed must be uint64")
    if type(v["styles"]) is not dict or not 1 <= len(v["styles"]) <= MAX_STYLES:
        raise ValueError("invalid style count")
    for key in v["styles"]:
        _id(key, "style id")
    styles = {key: _style(v["styles"][key]) for key in sorted(v["styles"])}
    roof = _id(v["roof_finish"], "roof finish")
    if roof not in styles:
        raise ValueError("unknown roof finish")
    geometry = {f.id: f for f in layout.facades}
    if not 1 <= len(geometry) <= MAX_FACADES or len(geometry) != len(layout.facades):
        raise ValueError("invalid geometry facade count or identity")
    if type(v["facades"]) is not dict or set(v["facades"]) != set(geometry):
        raise ValueError("material facades must exactly match canonical geometry")
    low = _number(layout.floor_levels[0], "floor bottom", -1e6, 1e6)
    high = _number(layout.floor_levels[-1], "floor top", low, 1e6)
    if high <= low:
        raise ValueError("empty vertical extent")
    facades = {}
    total = 0
    for fid in sorted(geometry):
        f = geometry[fid]
        length = _number(f.length, "facade length", 0, 1e6)
        if length == 0:
            raise ValueError("zero facade length")
        row = _object(v["facades"][fid], ("default", "zones"), "facade")
        default = _assignment(row["default"], use, f.party, styles)
        zones = []
        seen = set()
        for value in _seq(row["zones"], "zones", MAX_ZONES_PER_FACADE):
            z = _object(value, ("id", "role", "rect", "assignment"), "zone")
            zid = _id(z["id"], "zone id")
            if zid in seen:
                raise ValueError("duplicate zone id")
            seen.add(zid)
            rect = _rect(z["rect"], length, low, high)
            if any(_intersects(rect, x["rect"]) for x in zones):
                raise ValueError("overlapping material zones")
            role = _choice(z["role"], ZONE_ROLES, "zone role")
            assignment = _assignment(z["assignment"], use, f.party, styles)
            if role == "gate" and (use != "garage" or assignment["window_system"] != "opaque_gate"):
                raise ValueError("gate must be opaque garage intent")
            if f.party and role in ("gate", "entrance"):
                raise ValueError("entrance/gate on party facade")
            zones.append({"id": zid, "role": role, "rect": rect,
                          "assignment": assignment})
        total += len(zones)
        if total > MAX_TOTAL_ZONES:
            raise ValueError("building zone limit exceeded")
        facades[fid] = {"default": default, "zones": sorted(zones, key=lambda x: x["id"])}
    return {"schema": SCHEMA, "building_id": layout.building_id,
            "footprint_digest": layout.footprint_digest, "use": use,
            "seed": v["seed"], "styles": styles, "facades": facades,
            "roof_finish": roof}

def digest(canonical):
    """Hash normalized intent, not tier-specific mesh or LUT data."""
    return hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()

def assignment_at(canonical, facade_id, u, z):
    """CPU reference sampler for validated intent, with half-open zone boundaries.

    Call only at points on the facade. GPU filtering/silhouette is not modeled.
    """
    u = _number(u, "u", -1e6, 1e6)
    z = _number(z, "z", -1e6, 1e6)
    facade = canonical["facades"][facade_id]
    for zone in facade["zones"]:
        a, b, c, d = zone["rect"]
        if a <= u < c and b <= z < d:
            return dict(zone["assignment"])
    return dict(facade["default"])
