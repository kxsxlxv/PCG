"""A01 opt-in additive Lite continuity candidate, never replaces P1 by default.

Preserve all existing occupied balconies. Promote complete missing Near
stacks only when the exact original assemblies, ordinary Far aperture
fallbacks, non-balcony geometry and hard Lite cap can be proved.
"""
from collections import defaultdict
from copy import deepcopy
from .lite_balcony_rebalance import assemblies, key


def propose(recipes, cap=733):
    if set(recipes) != {"Near", "Lite", "Far"} or not 0 < cap <= 733:
        raise ValueError("invalid tier contract or cap")
    near, lite, far = (recipes[t] for t in ("Near", "Lite", "Far"))
    n, l = assemblies(near), assemblies(lite)
    original = sum(len(p["triangles"]) for p in lite["plan"]["parts"])
    def fallback(reason):
        return deepcopy(lite), dict(decision=reason, triangles_before=original,
                                    triangles_after=original, production_eligible=False)
    if not n or not l or not set(l) <= set(n) or any(n[k] != l[k] for k in l):
        return fallback("unverified_existing_assemblies")
    room = (cap - original) // 18
    if room <= 0:
        return fallback("no_capacity")
    oldkeys = {key(p) for a in l.values() for p in a["parts"]}
    nearparts = defaultdict(list)
    for p in near["plan"]["parts"]:
        nearparts[key(p)].append(p)
    if any(p not in nearparts.get(key(p), []) for p in lite["plan"]["parts"]
           if key(p) not in oldkeys):
        return fallback("unverified_nonbalcony_geometry")
    faces = {f["id"]: f for f in lite["plan"]["architecture"]["facades"]}
    farops = {o["id"]: o for f in far["plan"]["architecture"]["facades"] for o in f["openings"]}
    liteops = {o["id"]: o for f in faces.values() for o in f["openings"]}
    groups = defaultdict(list)
    for mid, a in n.items():
        groups[a["stack"]].append(mid)
    options = []
    for stack, mids in sorted(groups.items()):
        mids = sorted(mids)
        missing = [k for k in mids if k not in l]
        # Never add isolated pieces of an otherwise absent stack.
        floors = sorted(n[k]["opening"]["floor"] for k in mids)
        if not missing or len(missing) > room or len(mids) < 2:
            continue
        if floors != list(range(floors[0], floors[-1]+1)):
            continue
        if len({n[k]["host"] for k in mids}) != 1:
            continue
        if len(mids) != len(set(floors)):
            continue
        ok = True
        for k in missing:
            a = n[k]; o = a["opening"]; f = faces.get(a["host"])
            other = farops.get(o["id"])
            if (not f or f["party"] or f["courtyard"] or not other or
                other["role"] != "window" or other.get("access_kind") == "terrace" or
                other["floor"] != o["floor"] or abs(other["u"]-o["u"]) > 1e-6 or
                abs(other["width"]-o["width"]) > 1e-6 or
                abs(other["z"]+other["height"]-o["z"]-o["height"]) > 1e-6 or
                liteops.get(o["id"]) != other):
                ok = False
                break
        if ok:
            # Complete a partially retained stack before adding a new one;
            # otherwise rank visible continuous span per added assembly.
            retained = len(mids)-len(missing)
            width = sum(n[k]["width"] for k in mids)
            options.append((retained > 0, width/len(missing), len(mids), stack, missing))
    chosen = []
    for _, _, _, _, missing in sorted(options, reverse=True):
        if len(missing) <= room:
            chosen.extend(missing)
            room -= len(missing)
    if not chosen:
        return fallback("no_complete_stack_fits")
    result = deepcopy(lite)
    extra = [deepcopy(p) for k in sorted(chosen) for p in n[k]["parts"]]
    result["plan"]["parts"].extend(extra)
    result["keys"] = sorted([tuple(k) for k in result["keys"]] + [key(p) for p in extra])
    if len(result["keys"]) != len(set(result["keys"])):
        raise ValueError("semantic key collision")
    wanted = {n[k]["opening"]["id"]: n[k]["opening"] for k in chosen}
    for f in result["plan"]["architecture"]["facades"]:
        f["openings"] = [deepcopy(wanted.get(o["id"], o)) for o in f["openings"]]
    actual = assemblies(result)
    total = sum(len(p["triangles"]) for p in result["plan"]["parts"])
    if set(actual) != set(l).union(chosen) or any(actual[k] != l[k] for k in l):
        raise ValueError("existing assembly drift")
    if total != original + 18*len(chosen) or total > cap:
        raise ValueError("triangle budget")
    return result, dict(decision="candidate", triangles_before=original,
                        triangles_after=total, added=sorted(chosen),
                        retained=len(l), changed_openings=sorted(wanted),
                        production_eligible=False)
