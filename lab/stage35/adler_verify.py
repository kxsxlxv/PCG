"""Verify geometry exported by Blender against the exact GIS cases."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

from shapely.geometry import Polygon, Point
from shapely.ops import unary_union


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def flashing_audit(plan,report,recipe):
    """Report observable terminal gaps and verify retained segment support."""
    audit={}
    for tier,key in (("Near","modules"),("Lite","lite_modules")):
        placed={c["id"] for c in report[tier]["components"]}
        modules=[m for m in plan[key] if m["id"] in placed]
        caps=[m for m in modules if m["kind"]=="flashing"]
        segments=[m for m in caps if m.get("segmented_end")]
        groups={m.get("assembly") for m in modules}
        for m in segments:
            assert set(m["requires_assemblies"])<=groups,(m["id"],"floating end")
            assert m["tris"]==4*len(m["corners"])-4
        if not caps:
            audit[tier]=dict(segmented_pieces=0,paired_cap_ends=0,unresolved=[])
            continue
        union=unary_union([Polygon(m["corners"]) for m in caps])
        radial={}
        for m in modules:
            if m.get("label")!="main_eave":continue
            p=[(*xy,z) for xy,z in zip(m["corners"],m["rim"])]
            for i,j in ((0,3),(1,2)):
                a,b=p[i],p[j]
                match=next((k for k in radial if math.dist(k[0],a)<2e-6 and math.dist(k[1],b)<2e-6),None)
                radial.setdefault(match or (a,b),[]).append(m["id"])
        gaps=[]
        candidates=0
        for (a,b),ids in radial.items():
            if len(ids)!=2 or union.distance(Point(a[:2]))>.06:continue
            candidates+=1
            gap=union.distance(Point(b[:2]))
            if gap>.04:
                gaps.append(dict(inner=a,outer=b,gap_m=gap,aprons=ids))
        audit[tier]=dict(segmented_pieces=len(segments),paired_cap_ends=candidates,
                         unresolved=gaps)
    # Check the final cooked support projection, not just the planner.
    roof=unary_union([Polygon([p[:2] for p in tri]) for part in recipe["parts"]
                     if part["role"] in ("roof","eave_cover")
                     for tri in part["triangles"]])
    for m in plan["modules"]:
        if m.get("segmented_end") and m["id"] in {c["id"] for c in report["Near"]["components"]}:
            assert roof.buffer(2e-5).covers(Polygon(m["corners"])),(m["id"],"unsupported native cap")
    return audit


def verify(folder,case,previous=None):
    plan=read(folder/"plan.json")
    report=read(folder/"mesh-report.json")
    recipe=read(folder/"semantic-input.json")["plan"]
    assert plan["geo"]==case["geo"] and plan["footprint"]==case["footprint"]
    assert plan["floors"]==case["floors"] and plan["top_m"]==case["top_m"]
    faces=recipe["architecture"]["facades"]
    assert all(not f["openings"] for f in faces if f["party"])
    assert report["Near"]["triangles"]<=plan["budget"]
    assert report["Lite"]["triangles"]<=min(plan["lite_budget"],report["Near"]["triangles"])
    if plan["use"]=="house":
        assert report["Near"]["triangles"]<=1500
    far=read(folder/"semantic-input-Far.json")["plan"]
    assert 0<report["Far"]["triangles"]<=min(300,report["Lite"]["triangles"])
    assert report["Far"]["components"]==[]
    assert all(p["kind"]=="shell" for p in far["parts"])
    # Primary shell is identical, including the actual roof profile and
    # concave/stepped volumes. Compare exact canonical triangle sets.
    def shell_faces(recipe):
        return sorted((p["module"],p["role"],tuple(sorted(tuple(sorted(tuple(v) for v in tri)) for tri in p["triangles"]))) for p in recipe["parts"] if p["kind"]=="shell")
    assert shell_faces(far)==shell_faces(recipe)
    assert sum(len(p["triangles"]) for p in far["parts"])==report["Far"]["triangles"]
    shell=[part for part in recipe["parts"] if part["kind"]=="shell"]
    xy=plan["footprint"]
    polygon=Polygon(xy["exterior"],xy["holes"])
    footprint_error={}
    for role in ("base","roof"):
        pieces=[Polygon([point[:2] for point in face]) for part in shell if part["role"]==role
                for face in part["triangles"]]
        combined=unary_union(pieces)
        area=max(1.,polygon.area)
        deviation=combined.symmetric_difference(polygon).area/area
        overlap=(sum(piece.area for piece in pieces)-combined.area)/area
        assert max(deviation,overlap)<1e-5,(case["building_id"],role,"footprint coverage",deviation,overlap)
        footprint_error[role]=[deviation,overlap]
    # Exact wall coverage in the metric U/Z plane, including concave
    # gables. Roof/base XY coverage alone cannot catch a tessellator that
    # bridges a reflex wall corner and paints a triangle on the roof.
    actual_walls={part["module"]:part for part in shell if part["role"]=="wall"}
    facades={fc["id"]:fc for fc in faces}
    max_wall_error=0.
    for face in plan["shell"]["surfaces"]:
        if face["role"]!="wall":continue
        sid=face["id"];prefix,suffix=sid.rsplit(":wall:",1)
        if suffix.endswith(":body"):suffix=suffix[:-5]
        fid=prefix+":facade:"+(suffix if ":" in suffix else "0:"+suffix)
        fc=facades[fid];a,b=fc["start"],fc["end"]
        tx,ty=(b[0]-a[0])/fc["length"],(b[1]-a[1])/fc["length"]
        def project(p):return ((p[0]-a[0])*tx+(p[1]-a[1])*ty,p[2])
        expected=Polygon([project(plan["shell"]["vertices"][i]) for i in face["verts"]])
        pieces=[Polygon([project(p) for p in tri]) for tri in actual_walls[sid]["triangles"]]
        actual=unary_union(pieces)
        error=max(actual.symmetric_difference(expected).area,sum(q.area for q in pieces)-actual.area)/max(1.,expected.area)
        max_wall_error=max(max_wall_error,error)
        assert error<1e-5,(case["building_id"],sid,"wall coverage",error)
    points=[p for part in shell for triangle in part["triangles"] for p in triangle]
    max_z=max(p[2] for p in points)
    if plan["roof_actual"]==plan["roof_requested"]:
        assert math.isclose(max_z,case["top_m"],abs_tol=2e-5),(case["building_id"],max_z,case["top_m"])
    if case["observed_height"]:
        all_z=max(p[2] for part in recipe["parts"] for triangle in part["triangles"] for p in triangle)
        assert all_z<=case["top_m"]+2e-5
    step=plan.get("step_mass")
    terrace_ids=set(step["terrace_access"]) if step else set()
    doors=[(fc,o) for fc in faces for o in fc["openings"] if o["role"]=="balcony_door" or o["id"] in terrace_ids]
    placed={component["id"] for component in report["Near"]["components"]}
    for fc,o in doors:
        if step and o["id"] in step["terrace_access"]:
            upper=Polygon(step["upper_ring"])
            assert abs(o["z"]-step["terrace_z"]-.17)<.02
            assert polygon.covers(upper) and upper.area<polygon.area*.83
            assert any(m["kind"]=="terrace_guard" and m["id"] in placed for m in plan["modules"])
            continue
        assert any(m["id"] in placed and m.get("guard") and m["facade"]==fc["id"]
                   and m["u"]<=o["u"] and m["U"]>=o["u"]+o["width"]
                   and abs(o["z"]-m["Z"])<.04 for m in plan["modules"]),(fc["id"],o["id"])
    if step:
        upper=Polygon(step["upper_ring"]); terrace=polygon.difference(upper)
        for level,expected in ((step["terrace_z"],terrace),(case["top_m"],upper)):
            actual=unary_union([Polygon([p[:2] for p in tri]) for part in shell if part["role"]=="roof" for tri in part["triangles"] if all(abs(p[2]-level)<2e-5 for p in tri)])
            assert actual.symmetric_difference(expected).area/max(1.,polygon.area)<1e-5
        assert step["terrace_access"] and all(any(o["id"]==key for _,o in doors) for key in step["terrace_access"])
    dormer=plan.get("dormer")
    if dormer:
        patch=Polygon(dormer["corners"])
        assert polygon.covers(patch) and dormer["roof_top_m"]<=case["top_m"]+1e-6
        assert any(o["id"]==dormer["window"] for fc in faces for o in fc["openings"])
        actual=unary_union([Polygon([p[:2] for p in tri]) for part in shell
                            if part["role"]=="roof" and ":dormer:roof:" in part["module"]
                            for tri in part["triangles"]])
        assert actual.symmetric_difference(patch).area/max(1.,patch.area)<1e-5
    if step and step.get("cantilever"):
        c=step["cantilever"]
        lower=Polygon(c["lower_ring"]);upper=Polygon(step["upper_ring"])
        assert polygon.buffer(1e-6).covers(lower) and lower.area>=polygon.area*.68
        assert abs(upper.difference(lower).area-c["occupied_cantilever_area_m2"])<1e-6
        assert c["occupied_cantilever_area_m2"]>=2.1
        assert any(part["role"]=="soffit" for part in shell)
    composition=plan.get("house_composition")
    if composition:
        patch=Polygon(composition["corners"])
        actual=unary_union([Polygon([p[:2] for p in tri]) for part in shell
                            if part["role"]=="roof" and ":roof:cross_gable:" in part["module"]
                            for tri in part["triangles"]])
        assert actual.symmetric_difference(patch).area/max(1.,patch.area)<1e-5
        assert patch.area>=5 and composition["crest_m"]<case["top_m"]
        assert any(o["z"]>=case["eave_m"] for fc in faces if fc["id"]==composition["facade"] for o in fc["openings"])
    if step and step.get("wing"):
        wing=Polygon(step["wing"]["ring"])
        assert abs(wing.area-step["wing"]["area_m2"])<1e-6
        assert Polygon(step["upper_ring"]).buffer(1e-6).covers(wing)
        assert polygon.buffer(1e-6).covers(wing)
    annex=plan.get("annex_mass")
    if annex:
        upper=Polygon(annex["upper_ring"]);wing=Polygon(annex["wing_ring"])
        assert wing.area>=10 and abs(wing.area-annex["area_m2"])<1e-5
        assert unary_union([upper,wing]).symmetric_difference(polygon).area<1e-5
        assert upper.intersection(wing).area<1e-5
        actual=unary_union([Polygon([p[:2] for p in tri]) for part in shell if ":roof:annex:" in part["module"] for tri in part["triangles"]])
        assert actual.symmetric_difference(wing).area/max(1.,wing.area)<1e-5
        assert any(o["floor"]==1 for fc in faces if ":upper:facade:" in fc["id"] for o in fc["openings"])
        bay=annex.get("occupied_bay")
        if bay:
            patch=Polygon(bay["ring"]);core=Polygon(bay["core_ring"])
            assert patch.area>=2.1 and abs(patch.area-bay["area_m2"])<1e-6
            assert core.intersection(patch).area<1e-5
            assert unary_union([core,patch]).symmetric_difference(upper).area<1e-5
            actual_bay=unary_union([Polygon([p[:2] for p in tri]) for part in shell if ":roof:occupied_bay:" in part["module"] for tri in part["triangles"]])
            assert actual_bay.symmetric_difference(patch).area/max(1.,patch.area)<1e-5
            assert all(any(o["floor"]==1 for o in facades[fid]["openings"]) for fid in bay["facades"])
        glazed=annex.get("glazed_veranda")
        if glazed:
            fc=facades[glazed["facade"]]
            windows=[o for o in fc["openings"] if o["id"] in glazed["openings"]]
            assert len(windows)>=2 and len(windows)==len(glazed["openings"])
            assert abs(sum(o["width"]*o["height"] for o in windows)-glazed["aperture_area_m2"])<1e-6
            assert all(o["floor"]==0 and o["z"]+o["height"]<=annex["lower_top_m"]-annex["roof_rise_m"]-.10 and o["width"]>=1.20 for o in windows)
            sid=fc["id"].replace(":facade:",":wall:")
            a,b=fc["start"],fc["end"];tx,ty=(b[0]-a[0])/fc["length"],(b[1]-a[1])/fc["length"]
            actual=unary_union([Polygon([((p[0]-a[0])*tx+(p[1]-a[1])*ty,p[2]) for p in tri]) for tri in actual_walls[sid]["triangles"]])
            for o in windows:
                rect=Polygon([(o["u"],o["z"]),(o["u"]+o["width"],o["z"]),(o["u"]+o["width"],o["z"]+o["height"]),(o["u"],o["z"]+o["height"])])
                assert actual.buffer(1e-5).covers(rect)
    panoramic=[o for fc in faces for o in fc["openings"] if o["role"]=="window" and o["width"]>=2.4 and o["height"]>=2.2]
    hashes={tier:digest(folder/f"{tier}.pcgm") for tier in ("Near","Lite","Far")}
    if previous and (previous/folder.name/"Near.pcgm").exists():
        assert all(digest(previous/folder.name/f"{tier}.pcgm")==value for tier,value in hashes.items())
    return dict(case=folder.name,id=case["building_id"],use=plan["use"],archetype=plan["archetype"],
                source=plan["geo"]["selection"],roof_requested=plan["roof_requested"],
                roof_actual=plan["roof_actual"],roof_fallback=plan["fallback_reason"],
                near=report["Near"]["triangles"],lite=report["Lite"]["triangles"],far=report["Far"]["triangles"],far_surfaces=report["Far"]["surfaces"],
                surfaces=report["Near"]["surfaces"],components=dict(Counter(c["type"] for c in report["Near"]["components"])),
                holes=len(xy["holes"]),party_facades=sum(f["party"] for f in faces),
                concave=polygon.area<.97*polygon.convex_hull.area,balcony_doors=len(doors),
                footprint_error=footprint_error,max_wall_error=max_wall_error,evolution=plan.get("evolution"),regional_identity=plan.get("regional_identity"),annex_mass=annex,step_mass=step,dormer=dormer,house_composition=composition,panoramic_windows=len(panoramic),roof_appearance=plan.get("roof_appearance"),flashing_audit=flashing_audit(plan,report,recipe) if plan["use"]=="house" else None,sha256=hashes)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases",type=Path)
    parser.add_argument("cook",type=Path)
    parser.add_argument("report",type=Path)
    parser.add_argument("--previous",type=Path)
    args=parser.parse_args()
    cases={case["building_id"]:case for case in read(args.cases)}
    rows=[verify(path.parent,cases[read(path)["building_id"]],args.previous)
          for path in sorted(args.cook.glob("*/plan.json"))]
    assert len(rows)==len(cases)
    args.report.write_text(json.dumps(rows,indent=1),encoding="utf-8")
    print("GEOMETRY_VERIFIED",len(rows),"examples,",len({row["archetype"] for row in rows}),"archetypes")


if __name__=="__main__":
    main()
