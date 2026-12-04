"""A05 private L1 closed garage attachment variant, exact 16 audited contours.
No shell cut, no ABI change, no default activation. Source: paired intent
46839178896 and pair cook 46841294770; B+R3 baseline unchanged.
"""
from dataclasses import asdict, replace
from itertools import combinations
import json
import math

FLAG = "a05_gate_lintel_v1"
TOKEN = {"audit": 46839178896, "revision": "L1"}
PINS = json.loads(r'''{"osm:way:1264980564":{"digest":"89da6bc5d23f807ffab15b564ac5de8b4c1a5368d12c00de575c971995f42a44","party":[[0,0],[0,2],[0,3]],"tags":{"building":"garages","building:levels":"1"},"shell":"concrete","gate":{"facade":"osm:way:1264980564:facade:0:1","u":0.33999999999999986,"U":3.0586012448023245,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"blue_grey","condition":"weathered"}},"osm:way:1264980560":{"digest":"6f891a2a0f1ed5b70912eab5cd8e47081cc5bec71ff3d876dfbd337ededccdb5","party":[[0,0],[0,2],[0,3]],"tags":{"building":"garages","building:levels":"1"},"shell":"brick","gate":{"facade":"osm:way:1264980560:facade:0:1","u":0.39326755277210523,"U":3.2432675527721053,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"blue_grey","condition":"weathered"}},"osm:way:1264980561":{"digest":"4d4148888940ae7c1e4734920ccfd2f9c6ce61717789117a031d83b083c3e014","party":[[0,0],[0,2],[0,3]],"tags":{"building":"garages","building:levels":"1"},"shell":"brick","gate":{"facade":"osm:way:1264980561:facade:0:1","u":0.436856844015161,"U":3.286856844015161,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"sage","condition":"weathered"}},"osm:way:1264980556":{"digest":"7a927cb004d7e8b0f1451192f4fb397f10676365cbeae85b5a0d107374e53bed","party":[[0,0],[0,2],[0,3]],"tags":{"building":"garages","building:levels":"1"},"shell":"brick","gate":{"facade":"osm:way:1264980556:facade:0:1","u":0.372887416465965,"U":3.222887416465965,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"grey","condition":"weathered"}},"osm:way:1264980554":{"digest":"91fd6de047932a7abfc0c0b318436142e12c3a18e148b65a324f3af5b58338d2","party":[[0,0],[0,2],[0,3]],"tags":{"building":"garages","building:levels":"1"},"shell":"brick","gate":{"facade":"osm:way:1264980554:facade:0:1","u":0.3928586261090443,"U":3.2428586261090446,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"grey","condition":"weathered"}},"osm:way:1264980548":{"digest":"bf4e627f4830da9417be69191844163952a05ff498d35968110ff4b451097dad","party":[[0,0],[0,2],[0,3]],"tags":{"building":"garages","building:levels":"1"},"shell":"brick","gate":{"facade":"osm:way:1264980548:facade:0:1","u":0.3426519165212123,"U":3.1926519165212124,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"dark_green","condition":"weathered"}},"osm:way:1264980545":{"digest":"54bfb22af45ab136f25aeb9e570f525cd0526bda6836876f699441a35f34e697","party":[[0,0],[0,3]],"tags":{"building":"garages","building:levels":"1"},"shell":"brick","gate":{"facade":"osm:way:1264980545:facade:0:1","u":0.33999999999999986,"U":3.176899840369238,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"grey","condition":"weathered"}},"osm:way:1264980565":{"digest":"6c982449d1f8f6e4325450ba2671bb5cc3479e9b76c65de6bf7e415fb9cbe96f","party":[[0,0],[0,1],[0,2]],"tags":{"building":"garages","building:levels":"1"},"shell":"concrete","gate":{"facade":"osm:way:1264980565:facade:0:3","u":0.3400000000000001,"U":3.1410879722850975,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"blue_grey","condition":"weathered"}},"osm:way:1264980563":{"digest":"bdfb1b32b92a428064f3d9d295af6ddcd472d31802752c206449fa017e27a140","party":[[0,0],[0,1],[0,2]],"tags":{"building":"garages","building:levels":"1"},"shell":"brick","gate":{"facade":"osm:way:1264980563:facade:0:3","u":0.4313067854482864,"U":3.2813067854482867,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"grey","condition":"weathered"}},"osm:way:1264980562":{"digest":"4fe08718cc06c736df24bff70004892cb7966f2d8a4c77e45971a56d9d4ce4da","party":[[0,0],[0,1],[0,2]],"tags":{"building":"garages","building:levels":"1"},"shell":"brick","gate":{"facade":"osm:way:1264980562:facade:0:3","u":0.39452175497930875,"U":3.244521754979309,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"sage","condition":"weathered"}},"osm:way:1264980559":{"digest":"9c815b471c9e2839699d1d2c90c48786259162fdaf68dc2b406b54bf5c90458d","party":[[0,0],[0,1],[0,2]],"tags":{"building":"garages","building:levels":"1"},"shell":"brick","gate":{"facade":"osm:way:1264980559:facade:0:3","u":0.33999999999999986,"U":3.092928083971753,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"grey","condition":"weathered"}},"osm:way:1264980558":{"digest":"d07f9b747a801421d445a58e1b445d43b15a00ece566bfc9a63f0f51b0a96b72","party":[[0,0],[0,1],[0,2]],"tags":{"building":"garages","building:levels":"1"},"shell":"brick","gate":{"facade":"osm:way:1264980558:facade:0:3","u":0.3585344056023667,"U":3.208534405602367,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"grey","condition":"weathered"}},"osm:way:1264980555":{"digest":"6586c8f9bfb5ef8b06ac034cdbc756e62bc1117c69bd5eac2edc172317cc3e8c","party":[[0,0],[0,1],[0,2]],"tags":{"building":"garages","building:levels":"1"},"shell":"brick","gate":{"facade":"osm:way:1264980555:facade:0:3","u":0.36542029243675356,"U":3.215420292436754,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"grey","condition":"repainted"}},"osm:way:1264980551":{"digest":"1a7537ef7bb9ba303c4f1563d85c8927f88bd31cc33c8f43ec5742b5a8bb0a6d","party":[[0,0],[0,1],[0,2]],"tags":{"building":"garages","building:levels":"1"},"shell":"concrete","gate":{"facade":"osm:way:1264980551:facade:0:3","u":0.3814116317262928,"U":3.231411631726293,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"brown","condition":"weathered"}},"osm:way:1264980549":{"digest":"cc428a42bc6c3b0829830400f0707e174552902a274c3ac03564a4e1ae106b2e","party":[[0,0],[0,1],[0,2]],"tags":{"building":"garages","building:levels":"1"},"shell":"brick","gate":{"facade":"osm:way:1264980549:facade:0:3","u":0.351664167044085,"U":3.2016641670440853,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"sage","condition":"repainted"}},"osm:way:1264980546":{"digest":"ca7e7d0c6c734b3e5f8f0f35aea15b3caffccefcdafe714c48e4bbb95f1eb0cf","party":[[0,0],[0,1]],"tags":{"building":"garages","building:levels":"1"},"shell":"brick","gate":{"facade":"osm:way:1264980546:facade:0:3","u":0.3400000000000001,"U":3.144635019399943,"z":0.055,"Z":2.45,"finish":"steel_swing","color":"grey","condition":"repainted"}}}''')
KEYS = ("u", "U", "z", "Z", "d0", "d1")


def _require(ok, msg):
    if not ok:
        raise ValueError("A05 L1: " + msg)


def _eq(a, b):
    return math.isfinite(a) and math.isfinite(b) and abs(a-b) < 1e-8


def _overlap(a, b):
    return all(min(a[hi], b[hi])-max(a[lo], b[lo]) > 1e-8
               for lo, hi in (("u","U"), ("z","Z"), ("d0","d1")))


def apply(spec, footprint, layout, front, design, actual_roof, gates, modules):
    """Return candidate gates and box modules, after exact scope checks."""
    bid = spec["building_id"]
    pin = PINS.get(bid)
    _require(spec.get(FLAG) == TOKEN and pin is not None, "outside pinned scope")
    _require(footprint.building_id == bid and footprint.digest() == pin["digest"]
             and spec.get("use") == "garage" and spec.get("floors") == 1
             and spec.get("roof") == actual_roof == "flat"
             and spec.get("eave_m") == spec.get("top_m") == 2.7
             and spec.get("geo", {}).get("observations_osm") == pin["tags"]
             and tuple(sorted(map(tuple,spec.get("party_edges",())))) ==
                 tuple(sorted(map(tuple,pin["party"])))
             and design.shell == pin["shell"], "pinned source mismatch")
    _require(len(gates) == 1 and not any(fc.openings for fc in layout.facades)
             and len(layout.floor_levels) == 2 and _eq(layout.floor_levels[-1], 2.7),
             "closed one-floor shell")
    gate = gates[0]
    _require(all(_eq(v,pin["gate"][k]) if k in ("u","U","z","Z") else
                 v == pin["gate"][k] for k,v in asdict(gate).items()), "original gate mismatch")
    f = next((fc for fc in layout.facades if fc.id == gate.facade), None)
    _require(f is not None and not f.party and not f.courtyard
             and front is not None and gate.facade == f"{bid}:facade:{front[0]}:{front[1]}"
             and tuple(front) not in tuple(map(tuple,pin["party"])), "front/party mismatch")
    a,b,z,Z = gate.u,gate.U,gate.z,gate.Z
    mid = (a+b)/2
    recipe = [
        ("garage_row",a,b,z,Z,0.,.065),
        ("gate_jamb",a-.075,a,z,Z,0.,.095),
        ("gate_jamb",b,b+.075,z,Z,0.,.095),
        ("gate_seam",mid-.012,mid+.012,z+.025,Z-.025,.065,.080),
    ]
    recipe += [("gate_seam",x-.045,x+.045,1.015,1.085,.065,.115) for x in (mid-.13,mid+.13)]
    recipe += [("gate_seam",x-.025,x+.025,h-.065,h+.065,.065,.095)
               for x in (a+.065,b-.065) for h in (z+.32,Z-.32)]
    recipe += [("gate_lintel",a-.035,b+.035,Z,Z+.075,0.,.065),
               ("downpipe",.07,.145,.12,2.54,0.,.11)]
    _require(len(modules) == len(recipe) == 12, "module count")
    for i,(m,r) in enumerate(zip(modules,recipe)):
        _require(m["id"] == f"{gate.facade}:a05:{r[0]}:{i}"
                 and m["kind"] == r[0] and m["facade"] == gate.facade
                 and m["material"] == "concrete" and m["secondary"] == (i != 0)
                 and all(_eq(m[k],v) for k,v in zip(KEYS,r[1:])), "original module recipe")
    delta = {"brick": .15, "concrete": .10}[pin["shell"]]
    result = [dict(m) for m in modules]
    for i in (0,1,2,3):
        result[i]["Z"] -= delta
    for i in (7,9):
        result[i]["z"] -= delta
        result[i]["Z"] -= delta
    result[10]["z"] -= delta
    candidate = replace(gate, Z=gate.Z-delta)
    _require(candidate.Z-candidate.z >= 2.1, "leaf clearance")
    _require(all(0 <= m["u"] < m["U"] <= f.length and
                 0 <= m["z"] < m["Z"] <= 2.55+1e-8 and
                 0 <= m["d0"] < m["d1"] for m in result), "module or fascia bounds")
    _require(all(not _overlap(a,b) for a,b in combinations(result,2)), "module overlap")
    _require(all(m["u"] >= candidate.u and m["U"] <= candidate.U and
                 m["z"] >= candidate.z and m["Z"] <= candidate.Z
                 for m in result[3:10]), "hardware outside leaf")
    _require(all(_eq(result[i]["Z"],candidate.Z) for i in (0,1,2))
             and _eq(result[10]["z"],candidate.Z), "frame continuity")
    # XY footprint and material/depth stay exact, old lintel upper bound stays
    # below the existing roof fascia. The previous GIS attachment clearance
    # is retained; no new horizontal extent is introduced.
    return (candidate,), result
