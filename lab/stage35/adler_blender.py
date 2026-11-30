"""Cook a batch of Stage 35 Adler plans inside a single Blender process."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import struct
import sys
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_compile import MATERIAL_KEYS, build


def export_native(builder, plan, output, tier):
    """Write PCG2 with semantic triangle IDs and Stage 36 oracle input."""
    uv = builder.bm.loops.layers.uv.active
    parts = {}
    material_rows = defaultdict(list)
    keys = sorted((module,role,-1) for module,role,_,_ in builder.semantic)
    key_id = {key:i for i,key in enumerate(keys)}
    for face in builder.bm.faces:
        module,role,kind,family = builder.semantic[face[builder.layout]]
        key = (module,role,-1)
        points = [tuple(loop.vert.co) for loop in face.loops]
        coords = [tuple(loop[uv].uv) for loop in face.loops]
        normal = tuple(face.normal)
        if len(points)!=3 or face.calc_area()<1e-10:
            raise ValueError(f"Degenerate triangle {key}")
        part = parts.setdefault(key,dict(module=module,role=role,kind=kind,family=family,
                                         triangles=[],uv=[]))
        part["triangles"].append(points)
        part["uv"].append(coords)
        material = MATERIAL_KEYS[face.material_index]
        # Native facade panels use a shared material. Guard cards reuse the
        # existing alpha-test guard. No material is made per building.
        for point,coord in zip(points,coords,strict=True):
            material_rows[material].append((point,normal,coord,(key_id[key],0.)))

    mesh_path = output / f"{tier}.pcgm"
    with mesh_path.open("wb") as out:
        out.write(struct.pack("<4si",b"PCG2",len(material_rows)))
        for material,rows in sorted(material_rows.items()):
            name = material.encode("ascii")
            count = len(rows)
            out.write(struct.pack("<i",len(name)) + name + struct.pack("<ii",count,count))
            for i, width in enumerate((3,3,2,2)):
                out.write(struct.pack(f"<{count*width}f",*(x for row in rows for x in row[i])))
            out.write(struct.pack(f"<{count}i",*range(count)))
    year = plan["geo"].get("construction_year")
    near=tier=="Near"
    recipe = {
        "id":plan["building_id"],
        "use":plan["use"],
        "decision":{"archetype":{"id":plan["archetype"]},"actual_roof":plan["roof_actual"]},
        "architecture":{"facades":plan["facades" if near else "far_facades" if tier=="Far" else "lite_facades"],"profile":plan["profile"],
                        "floor_levels":plan["floor_levels"]},
        "parts":list(parts.values()),
        "roof_appearance":plan.get("roof_appearance"),
        "step_mass":plan.get("step_mass"),
        "house_composition":plan.get("house_composition"),
        "regional_identity":plan.get("regional_identity"),
        "evolution":plan.get("evolution"),
        "annex_mass":plan.get("annex_mass"),
        "building_condition":{"construction_year":year} if year else None,
    }
    filename="semantic-input.json" if near else f"semantic-input-{tier}.json"
    (output/filename).write_text(json.dumps({"plan":recipe,"keys":keys},allow_nan=False),encoding="utf-8")
    return {"triangles":builder.tris,"surfaces":len(material_rows),"semantic_keys":len(keys)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plans",type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    failures = []
    for path in sorted(args.plans.glob("*/plan.json")):
        plan = json.loads(path.read_text(encoding="utf-8"))
        result = {}
        try:
            for tier in ("Near","Lite","Far"):
                builder,components = build(plan,tier)
                try:
                    result[tier] = export_native(builder,plan,path.parent,tier)
                    result[tier].update(components=components, omitted=builder.omitted)
                finally:
                    builder.bm.free()
            (path.parent/"mesh-report.json").write_text(json.dumps(result,indent=1),encoding="utf-8")
            print("ADLER_COOK",path.parent.name,result["Near"]["triangles"],result["Lite"]["triangles"],result["Far"]["triangles"],flush=True)
        except (KeyError,ValueError,RuntimeError):
            traceback.print_exc()
            failures.append(path.parent.name)
    if failures:
        raise RuntimeError(f"Failed geometry for {failures}")


if __name__ == "__main__":
    main()
