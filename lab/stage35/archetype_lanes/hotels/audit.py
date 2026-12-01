"""Audit A02 against externally supplied Stage37 release-cases.json.
Run PYTHONPATH=src python lab/stage35/archetype_lanes/hotels/audit.py CASES.json
No mesh or renderer execution; module costs are estimates.
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from shapely.geometry import Polygon
from pcg import adler
from pcg.footprint import Footprint
from pcg._grammar_bays import window_offsets
from pcg.archetype_lanes.hotels import design


def audit(raw):
    rows = []
    for spec in json.loads(raw):
        if spec["use"] != "hotel":
            continue
        f = Footprint(spec["building_id"], spec["footprint"]["exterior"], spec["footprint"].get("holes", ()))
        party = tuple(map(tuple, spec["party_edges"]))
        obstacles = [Polygon(o["exterior"], o.get("holes", ())) for o in spec["obstacles"]]
        a = adler.BY_ID[spec["archetype"]]
        l, front, over = design.plan(f, a, spec["floors"], spec["eave_m"], party, spec["seed"])
        args = (a, spec["seed"], spec["roof"], spec["eave_m"], spec["observed_height"], obstacles)
        mods = design.attachments(f, l, front, *args)
        l2, fr2, over2 = design.plan(f, a, spec["floors"], spec["eave_m"], party, spec["seed"])
        assert l.digest() == l2.digest() and over == over2
        assert mods == design.attachments(f, l2, fr2, *args)
        assert l.footprint_digest == f.digest() and abs(l.floor_levels[-1] - spec["eave_m"]) < 1e-8
        faces = {fc.id: fc for fc in l.facades}
        for fc in l.facades:
            p = over[fc.id]
            cc = window_offsets(fc.length, p.window_width, p.spacing, p.margin)
            if fc.party:
                assert not fc.openings
            seen = set()
            for o in fc.openings:
                assert 0 < o.u and o.u + o.width < fc.length + 1e-8
                assert l.floor_levels[o.floor] - 1e-8 <= o.z < o.z + o.height <= l.floor_levels[o.floor + 1] + 1e-8
                if o.role != "door":
                    assert cc
                    bay = min(range(len(cc)), key=lambda i: abs(cc[i] - (o.u + o.width * .5)))
                    assert abs(cc[bay] - o.u - o.width * .5) < 1e-6
                    assert (o.floor, bay) not in seen
                    seen.add((o.floor, bay))
                for q in fc.openings:
                    if o.id != q.id:
                        assert (min(o.u + o.width, q.u + q.width) - max(o.u, q.u) <= 1e-8 or
                                min(o.z + o.height, q.z + q.height) - max(o.z, q.z) <= 1e-8)
        occupied = []
        for m in mods:
            fc = faces[m["facade"]]
            assert not fc.party and not fc.courtyard
            shape = Polygon([fc.point(x, 0, -d)[:2] for x, d in
                ((m["u"], m["d0"]), (m["U"], m["d0"]), (m["U"], m["d1"]), (m["u"], m["d1"]))])
            assert shape.intersection(f.polygon()).area < 1e-6
            assert all(shape.intersection(o).area < 1e-6 for o in obstacles)
            high = m["Z"] + m.get("guard", 0)
            assert high <= spec["eave_m"] + 1e-8
            for q, z, Z in occupied:
                assert m["z"] >= Z - 1e-7 or high <= z + 1e-7 or shape.intersection(q).area < 1e-6
            occupied.append((shape, m["z"], high))
        rows.append(dict(id=f.building_id, subtype=a.id, floors=spec["floors"],
            observed_height=spec["observed_height"], party=len(party), holes=len(f.holes),
            openings=sum(len(fc.openings) for fc in l.facades), modules=len(mods),
            module_cost=sum(12 + 6 * bool(m.get("guard")) for m in mods),
            module_kinds=dict(Counter(m["kind"] for m in mods)),
            setback=design.setback_candidate(spec) is not None, plan_sha256=l.digest()))
    assert rows, "no hotel cases"
    return dict(source_sha256=hashlib.sha256(raw).hexdigest(), cases=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.cases.read_bytes()), indent=2))
