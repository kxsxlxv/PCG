"""P20: opt-in ground datum for ordinary modern offices, offline plan candidate.

Reuse the canonical belt module; retain existing doors, glazing, structural
modules, shell, roof and all Far geometry. No default dispatch or new role.
A low projecting sill/plinth is an inferred design prior, not GIS evidence.
"""
from copy import deepcopy
from math import hypot, isfinite
from shapely.geometry import Polygon

FAMILIES = {"office_glass_pavilion", "glass_grid", "modern_ribbon"}
CAPS = {"Near": 2200, "Lite": 733, "Far": 300}
MAX_NEW_TRIANGLES = 96
CLEARANCE = .045


def _frame(f):
    a, b = f["start"], f["end"]
    length = hypot(b[0]-a[0], b[1]-a[1])
    n = f["outward"]
    if not (isfinite(length) and length > 0 and
            abs(length-f["length"]) < 1e-5 and abs(hypot(*n)-1) < 1e-5):
        raise ValueError("invalid facade frame")
    t = ((b[0]-a[0])/length, (b[1]-a[1])/length)
    if abs(t[0]*n[0]+t[1]*n[1]) > 1e-5:
        raise ValueError("nonorthogonal facade frame")
    return a, t, n


def _shape(f, u, U, back, front):
    a, t, n = _frame(f)
    return Polygon([(a[0]+x*t[0]+d*n[0], a[1]+x*t[1]+d*n[1])
                    for x, d in ((u, back), (U, back), (U, front), (u, front))])


def _subtract(spans, lo, hi):
    result = []
    for u, U in spans:
        if hi <= u or lo >= U:
            result.append((u, U))
        else:
            if lo > u:
                result.append((u, lo))
            if hi < U:
                result.append((hi, U))
    return result


def _counts(plan):
    shell = sum(len(s["verts"])-2 for s in plan["shell"]["surfaces"])
    return {"Near": shell+sum(m["tris"] for m in plan["modules"]),
            "Lite": shell+sum(m["tris"] for m in plan["lite_modules"]),
            "Far": shell}


def prepare(plan):
    """Return (candidate, receipt); source and default exporter untouched.

    Whole facade groups survive in both Near and Lite or neither. No existing
    modules are evicted to make room. The conservative collision test treats
    every overlapping-height existing attachment as occupied in XY.
    """
    if plan["use"] != "office":
        raise ValueError("office only")
    out = deepcopy(plan)
    counts = _counts(plan)
    if plan["planned_triangles"] != counts or not all(0 < counts[t] <= CAPS[t] for t in CAPS):
        raise ValueError("source budget drift")
    def skip(reason):
        return out, dict(activation=False, decision=reason, added=[], before=counts,
                         after=counts.copy(), far_unchanged=True)
    if plan["archetype"] not in FAMILIES:
        return skip("protected subtype")
    fs = plan["facades"]
    if fs != plan["lite_facades"] or fs != plan["far_facades"]:
        raise ValueError("aperture tier drift")
    levels = plan["floor_levels"]
    if len(levels) < 2 or not all(isfinite(x) for x in levels) or levels[0] != 0 or any(b <= a for a,b in zip(levels, levels[1:])):
        raise ValueError("invalid floor levels")
    byid = {f["id"]: f for f in fs}
    if len(byid) != len(fs):
        raise ValueError("duplicate facade")
    if any(f["party"] and f["openings"] for f in fs):
        raise ValueError("party opening")
    host = Polygon(plan["footprint"]["exterior"], plan["footprint"].get("holes", []))
    obstacles = [Polygon(x["exterior"], x.get("holes", [])) for x in plan.get("obstacles", [])]
    if not host.is_valid or host.is_empty or any(not p.is_valid for p in obstacles):
        raise ValueError("invalid GIS geometry")
    modules = {}
    for m in plan["modules"] + plan["lite_modules"]:
        if m["id"] in modules and modules[m["id"]] != m:
            raise ValueError("module tier drift")
        modules[m["id"]] = m
    if any(":p20:plinth:" in key for key in modules):
        raise ValueError("already prepared")
    remaining = min(MAX_NEW_TRIANGLES, CAPS["Near"]-counts["Near"], CAPS["Lite"]-counts["Lite"])
    selected = []
    occupied = []
    # Public frontage first, followed by long exposed elevations.
    for f in sorted(fs, key=lambda x: (not any(o["role"]=="door" for o in x["openings"]),
                                       -x["length"], x["id"])):
        if f["party"] or f["courtyard"] or f["length"] < 2:
            continue
        windows = [o for o in f["openings"] if o["floor"]==0 and o["role"]=="window"]
        if not windows:
            continue
        z = .025
        Z = min(.34, min(o["z"] for o in windows)-CLEARANCE, levels[1]-.04)
        if Z-z < .08:
            continue
        depth = .16 if plan["archetype"]=="modern_ribbon" else .13
        spans = [(.08, f["length"]-.08)]
        for o in f["openings"]:
            if o["z"]-CLEARANCE < Z and o["z"]+o["height"]+CLEARANCE > z:
                spans = _subtract(spans, o["u"]-CLEARANCE, o["u"]+o["width"]+CLEARANCE)
        blocked = []
        for m in modules.values():
            if m["z"] >= Z or m["Z"] <= z:
                continue
            if m.get("facade") == f["id"]:
                spans = _subtract(spans, m["u"]-.025, m["U"]+.025)
            if "corners" in m:
                p = Polygon(m["corners"])
            elif m.get("facade") in byid:
                p = _shape(byid[m["facade"]], m["u"], m["U"], m["d0"], m["d1"])
            else:
                raise ValueError("unsupported intersecting module")
            if not p.is_valid:
                raise ValueError("invalid existing module footprint")
            blocked.append(p)
        group = []
        group_shapes = []
        for u, U in spans:
            # Do not emit isolated little blocks or blank-wall ornament.
            if U-u < 1.20 or not any(o["u"] < U and o["u"]+o["width"] > u for o in windows):
                continue
            outer = _shape(f, u, U, 0., depth)
            full = _shape(f, u, U, -.015, depth)
            if (not full.is_valid or host.intersection(outer).area > 1e-7 or
                any(p.intersection(full).area > 1e-7 for p in obstacles+blocked+occupied+group_shapes)):
                continue
            key = f["id"]+":p20:plinth:"
            group.append(dict(id=key+str(len(group)), kind="belt", facade=f["id"],
                              u=u, U=U, z=z, Z=Z, d0=-.015, d1=depth,
                              material="concrete", secondary=False, assembly=key+"group", tris=12))
            group_shapes.append(full)
        if not group or 12*len(group) > remaining:
            continue
        selected.extend(group)
        occupied.extend(group_shapes)
        remaining -= 12*len(group)
    if not selected:
        return skip("no safe complete facade group within budget")
    out["modules"].extend(deepcopy(selected))
    out["lite_modules"].extend(deepcopy(selected))
    after = _counts(out)
    if after["Far"] != counts["Far"] or not all(after[t] <= CAPS[t] for t in CAPS):
        raise ValueError("candidate budget")
    out["planned_triangles"] = after
    return out, dict(activation=False, decision="candidate", added=deepcopy(selected),
                     before=counts, after=after, far_unchanged=True,
                     source="inferred low projecting ground-floor datum")
