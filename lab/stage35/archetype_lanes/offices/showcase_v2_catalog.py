"""Deterministic CPU showcase catalog, explicit synthetic provenance, never runtime activation.

Run with PYTHONPATH=src:lab python -m stage35.archetype_lanes.offices.showcase_v2_catalog OUT
Writes canonical plans only; coordinator may cook them in new staging with existing Blender.
"""
import argparse, hashlib, json
from pathlib import Path
from collections import Counter
from pcg.archetypes import stable
from pcg.archetype_lanes.offices import grammar as g
from pcg.archetype_lanes.offices.ordinary_plinth_v1 import prepare
from pcg.archetype_lanes.offices.occupied_sections import choose_sections
from stage35.archetype_lanes.offices.prepare import compile_plan

PALETTES=("neutral_silver","muted_blue_gray","warm_gray","muted_green_gray")
ROOFS=("flat","hip","gable","mansard","shed")

def canonical(x):
    return json.dumps(x,sort_keys=True,allow_nan=False,separators=(",",":"))

def seed_for(bid,palette,service):
    for seed in range(100000):
        t=stable(bid,seed,"office-palette")%100
        p=0 if t<55 else 1 if t<83 else 2 if t<96 else 3
        if p==palette and (service is None or stable(bid,seed,"roof-service")%3==service):
            return seed
    raise ValueError("unreachable intent combination")

def specifications():
    for a in g.OFFICES:
        roofs=ROOFS if a.id in {"masonry_office","civic_block"} else ("flat",)
        n=min(a.levels[1],max(a.levels[0],5))
        for roof in roofs:
            for palette in range(4):
                for service in (None,0,1,2) if roof=="flat" else (None,):
                    bid=f"synthetic:showcase:a04:{a.id}:{roof}:p{palette}:s{service}"
                    seed=seed_for(bid,palette,service)
                    eave=n*3.6
                    spec=dict(building_id=bid,seed=seed,archetype=a.id,use="office",
                        footprint=dict(exterior=[(0,0),(32,0),(32,22),(0,22)],holes=[]),
                        floors=n,eave_m=eave,top_m=eave+(0 if roof=="flat" else 3),
                        roof=roof,observed_roof=True,observed_height=service is None,
                        party_edges=[],obstacles=[],geo=dict(construction_year=max(a.min_year,2005)))
                    yield spec,dict(kind="finite_intent",palette=PALETTES[palette],service=service)
        for label,n,pitch,width,depth in (("low",a.levels[0],2.4,12,10),
                        ("high",a.levels[1],4.2,44,32),("mechanical_boundary",min(a.levels[1],max(a.levels[0],14)),3.6,32,22)):
            bid=f"synthetic:showcase:a04:{a.id}:{label}"
            roof=a.roof
            yield dict(building_id=bid,seed=71,archetype=a.id,use="office",
                footprint=dict(exterior=[(0,0),(width,0),(width,depth),(0,depth)],holes=[]),
                floors=n,eave_m=n*pitch,top_m=n*pitch+(0 if roof=="flat" else 3),
                roof=roof,observed_roof=True,observed_height=True,
                party_edges=[],obstacles=[],geo=dict(construction_year=max(a.min_year,2005))),dict(kind="boundary",label=label)

def build_catalog(out=None):
    rows=[]
    for spec,options in specifications():
        row=dict(id=spec["building_id"],provenance="synthetic design sample (not OSM)",
                 family=spec["archetype"],options=options,spec=spec)
        try:
            p=compile_plan(spec)
            assert p["office_appearance_intent"]["glass_palette"]==options.get("palette",p["office_appearance_intent"]["glass_palette"])
            assert all(not f["openings"] for f in p["facades"] if f["party"])
            assert p["planned_triangles"]["Far"]<=p["planned_triangles"]["Lite"]<=p["planned_triangles"]["Near"]
            assert canonical(p)==canonical(compile_plan(spec))
            raw=canonical(p).encode()
            row.update(status="CPU_PLAN",sha256=hashlib.sha256(raw).hexdigest(),
                       triangles=p["planned_triangles"],modules=dict(Counter(m["kind"] for m in p["modules"])),
                       palette_intent=p["office_appearance_intent"],opaque_styles=p["office_opaque_material_intent"]["styles"])
            if out is not None:
                folder=out/f"{len(rows):03d}";folder.mkdir()
                (folder/"plan.json").write_bytes(raw)
                row["plan_path"]=folder.name+"/plan.json"
            if spec["archetype"] in {"glass_grid","modern_ribbon","office_glass_pavilion"}:
                q,r=prepare(p)
                row["P20"]=dict(decision=r["decision"],before=r["before"],after=r["after"],added=len(r["added"]))
                if r["added"] and out is not None:
                    folder=out/f"{len(rows):03d}-p20";folder.mkdir()
                    (folder/"plan.json").write_text(canonical(q),encoding="utf-8")
                    row["P20"]["plan_path"]=folder.name+"/plan.json"
            if spec["archetype"] in {"glass_grid","modern_ribbon","office_stone_grid"}:
                sections,reason=choose_sections(spec)
                row["occupied_intent"]=dict(sections=len(sections) if sections else 0,reason=reason)
        except (ValueError,TypeError,ArithmeticError) as exc:
            row.update(status="BLOCKED",reason=type(exc).__name__+": "+str(exc))
        rows.append(row)
    return dict(schema="A04.showcase.cpu.catalog.v1",activation=False,rows=rows,
                coverage=dict(attempted=len(rows),statuses=dict(Counter(r["status"] for r in rows)),
                    finite=sum(r["options"]["kind"]=="finite_intent" for r in rows),
                    boundary=sum(r["options"]["kind"]=="boundary" for r in rows)))
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("out",type=Path);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    report=build_catalog(a.out)
    (a.out/"catalog.json").write_text(canonical(report),encoding="utf-8")
    print("A04_SHOWCASE_CPU",canonical(report["coverage"]))
if __name__=="__main__":main()
