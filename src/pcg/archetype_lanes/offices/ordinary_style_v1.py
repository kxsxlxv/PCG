"""P18 ordinary office style compatibility; offline, opt-in and fail closed.

A candidate is a copy of the exact archived recipe with only approved
office_window_style_v1 additions. No compilation, geometry or activation.
Require the independent native audit on each archived tier before use.
"""
from copy import deepcopy
from struct import pack, unpack
from .window_style_v3 import propose

TIERS = ("Near", "Lite", "Far")
FIELD = "office_window_style_v1"

def _f32(x):
    return unpack("<f", pack("<f", x))[0]

def _rect(o):
    return tuple(_f32(v) for v in (o["u"], o["z"], o["u"]+o["width"], o["z"]+o["height"]))

def _require(ok, reason):
    if not ok:
        raise ValueError(reason)

def _inspect(recipe, audit):
    plan = recipe["plan"]
    _require(plan["use"] == audit["use"] == "office", "office only")
    _require(plan["id"] == audit["plan_id"], "building identity drift")
    _require(plan["decision"]["archetype"]["id"] == audit["archetype"], "type drift")
    _require(plan["architecture"]["floor_levels"] == audit["floor_levels"], "floor drift")
    _require(not audit["unmapped_headers"] and audit["code_mismatches"] == 0, "source audit failed")
    faces = {f["id"]: f for f in plan["architecture"]["facades"]}
    _require(len(faces) == len(plan["architecture"]["facades"]), "duplicate facade")
    audited = {f["facade"]: f for f in audit["facades"]}
    _require(len(audited) == len(audit["facades"]) and faces.keys() == audited.keys(), "facade coverage")
    all_records = {}
    for fid, f in faces.items():
        a = audited[fid]
        _require(f["party"] == a["party"] and f["courtyard"] == a["courtyard"], "protection drift")
        _require(not a["missing_plan_records"] and not a["extra_lut_records"], "record coverage")
        _require(not f["party"] or not f["openings"], "party opening")
        planned = {o["id"]: o for o in f["openings"]}
        mapped = {o["opening_id"]: o for o in a["records"]}
        _require(len(planned)==len(f["openings"]) and len(mapped)==len(a["records"])
                 and planned.keys()==mapped.keys(), "opening coverage")
        for oid, o in planned.items():
            r = mapped[oid]
            _require(isinstance(oid,str) and bool(oid) and oid not in all_records and FIELD not in o, "identity or preexisting style")
            _require(tuple(r["rect"]) == _rect(o) and r["floor"] == o["floor"], "aperture drift")
            _require((r["role"] == 1) == (o["role"] == "window"), "window role drift")
            _require(type(r["code"]) is int and r["code"] == r["expected_code"], "source code drift")
            all_records[oid] = (fid, tuple(r["rect"]), r["floor"], r["role"], r["room_seed"], r["code"])
    _require(sum(r[3] == 1 for r in all_records.values()) == audit["window_count"], "window count drift")
    return all_records

def prepare(recipes, audits):
    """Return candidate recipes and a report; never mutate source dictionaries.

    Ground floor (including single-storey pavilion) is a negative control.
    Any mismatch between tiers rejects the whole building, not a partial
    per-LOD change. Existing P4b proposal and profile limits are unchanged.
    """
    _require(set(recipes) == set(audits) == set(TIERS), "complete tier set required")
    states = {t: _inspect(recipes[t], audits[t]) for t in TIERS}
    _require(states["Near"] == states["Lite"] == states["Far"], "source tier parity")
    intentions = {t: propose(audits[t]) for t in TIERS}
    _require(intentions["Near"] == intentions["Lite"] == intentions["Far"], "intent tier parity")
    intent = intentions["Near"]
    desired = {r["opening_id"]: r for r in intent["openings"] if r["differs"] and r["floor"] > 0}
    out = deepcopy(recipes)
    for t in TIERS:
        found = set()
        for f in out[t]["plan"]["architecture"]["facades"]:
            for o in f["openings"]:
                if o["id"] not in desired:
                    continue
                d = desired[o["id"]]
                _require(not f["party"] and not f["courtyard"] and f["id"]==d["facade"]
                         and o["role"]=="window" and o["floor"]>0 and not d["baseline_code"]&1,
                         "protected edit")
                o[FIELD] = deepcopy(d["style"])
                found.add(o["id"])
        _require(found == set(desired), "incomplete application")
    return out, dict(activation=False, building_id=intent["building_id"],
                     archetype=intent["archetype"], window_count=intent["window_count"],
                     changed_openings=len(desired),
                     ground_floor_excluded=sum(r["differs"] and r["floor"]==0 for r in intent["openings"]),
                     protected=intent["protected"], desired=desired)
