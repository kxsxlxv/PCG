"""Stage34 parametric building cook — runs INSIDE Blender (blender -b -P).

Builds a real mesh from a numeric plan via bmesh, exports FBX (Z-up/Y-forward,
1:1 with UNIGINE), a canonical mesh JSON for determinism checks and a semantic
sidecar. No legacy geometry is read; everything is generated from the plan.

Usage:
  blender.exe -b --factory-startup -P blender_cook.py -- --plan plan.json --out out.fbx
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from planlib import MATERIAL_KEYS, NEAR_BUDGET, validate_plan, edge_frames as _edge_frames

import bmesh
import bpy
from mathutils import Vector


def canonical_json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def edge_frames(fp):
    for p0, p1, t, nrm, length in _edge_frames(fp):
        yield (Vector((p0[0], p0[1], 0.0)), Vector((p1[0], p1[1], 0.0)),
               Vector((t[0], t[1], 0.0)), Vector((nrm[0], nrm[1], 0.0)), length)


class MeshBuilder:
    def __init__(self):
        self.bm = bmesh.new()
        self.mat_index = {k: i for i, k in enumerate(MATERIAL_KEYS)}

    def quad(self, a, b, c, d, material, uv_scale=1.0):
        """Add a quad (a,b,c,d CCW seen from outside) with planar metric UVs."""
        verts = [self.bm.verts.new(v) for v in (a, b, c, d)]
        face = self.bm.faces.new(verts)
        face.smooth = False
        face.material_index = self.mat_index[material]
        n = (b - a).cross(d - a)
        an = n.normalized()
        # planar projection on the dominant axis of the face normal
        ax = max(range(3), key=lambda i: abs(an[i]))
        axes = [i for i in range(3) if i != ax]
        uv_layer = self.bm.loops.layers.uv.active
        for loop in face.loops:
            co = loop.vert.co
            loop[uv_layer].uv = (co[axes[0]] / uv_scale, co[axes[1]] / uv_scale)
        return face

    def box(self, center, size, material, uv_scale=1.0):
        """Axis-aligned box; 6 quads, outward winding."""
        cx, cy, cz = center
        sx, sy, sz = (s / 2.0 for s in size)
        p = [Vector((cx + dx * sx, cy + dy * sy, cz + dz * sz))
             for dx in (-1, 1) for dy in (-1, 1) for dz in (-1, 1)]
        # indices: 0(-,-,-) 1(-,-,+) 2(-,+,-) 3(-,+,+) 4(+,-,-) 5(+,-,+) 6(+,+,-) 7(+,+,+)
        faces = [
            (0, 4, 5, 1),  # -Y
            (2, 3, 7, 6),  # +Y
            (0, 1, 3, 2),  # -X
            (4, 6, 7, 5),  # +X
            (0, 2, 6, 4),  # -Z
            (1, 5, 7, 3),  # +Z
        ]
        for f in faces:
            self.quad(p[f[0]], p[f[1]], p[f[2]], p[f[3]], material, uv_scale)

    def wall_quad(self, p0, p1, z0, z1, material, uv_scale=1.0):
        a = Vector((p0.x, p0.y, z0))
        b = Vector((p1.x, p1.y, z0))
        c = Vector((p1.x, p1.y, z1))
        d = Vector((p0.x, p0.y, z1))
        return self.quad(a, b, c, d, material, uv_scale)


def build_building(plan: dict) -> tuple[bpy.types.Object, dict]:
    validate_plan(plan)
    fp = plan["footprint"]
    floors = int(plan["floors"])
    fh = float(plan["floor_height"])
    gf = float(plan.get("ground_floor_height", fh))
    height = gf + (floors - 1) * fh
    mb = MeshBuilder()
    bm = mb.bm
    uv_layer = bm.loops.layers.uv.new("UVMap")

    edges = list(edge_frames(fp))

    # walls: one quad per footprint edge, full height (hard normals per face)
    for p0, p1, t, nrm, length in edges:
        mb.wall_quad(p0, p1, 0.0, height, "wall")

    # floor slab (bottom cap, concrete)
    cap_verts = [bm.verts.new(Vector((x, y, 0.0))) for x, y in fp]
    cap = bm.faces.new(list(reversed(cap_verts)))  # facing down
    cap.smooth = False
    cap.material_index = mb.mat_index["concrete"]
    for loop in cap.loops:
        loop[uv_layer].uv = (loop.vert.co.x, loop.vert.co.y)

    # roof slab + parapet
    roof = plan.get("roof", {"type": "flat"})
    roof_z = height
    slab_t = float(roof.get("slab_thickness", 0.3))
    top_verts = [bm.verts.new(Vector((x, y, roof_z + slab_t))) for x, y in fp]
    top = bm.faces.new(top_verts)  # facing up (CCW footprint)
    top.smooth = False
    top.material_index = mb.mat_index["roof"]
    for loop in top.loops:
        loop[uv_layer].uv = (loop.vert.co.x, loop.vert.co.y)
    # slab sides
    for p0, p1, t, nrm, length in edges:
        a = Vector((p0.x, p0.y, roof_z))
        b = Vector((p1.x, p1.y, roof_z))
        c = Vector((p1.x, p1.y, roof_z + slab_t))
        d = Vector((p0.x, p0.y, roof_z + slab_t))
        mb.quad(a, b, c, d, "concrete")
    parapet_h = float(roof.get("parapet_height", 0.0))
    parapet_t = float(roof.get("parapet_thickness", 0.25))
    if parapet_h > 0:
        for p0, p1, t, nrm, length in edges:
            # parapet as a box along the edge, inset on the roof
            mid = (p0 + p1) / 2.0 - nrm * (parapet_t / 2.0)
            center = Vector((mid.x, mid.y, roof_z + slab_t + parapet_h / 2.0))
            size = (length * abs(t.x) + parapet_t * abs(t.y),
                    length * abs(t.y) + parapet_t * abs(t.x),
                    parapet_h)
            mb.box(center, size, "concrete")

    # balconies (external only, envelope validated)
    balcony_records = []
    for b in sorted(plan.get("balconies", []), key=lambda b: (b["edge"], b["t"], b["floors"][0] if b.get("floors") else 0)):
        p0, p1, t, nrm, length = edges[int(b["edge"])]
        width = float(b["width"])
        depth = float(b["depth"])
        center_t = float(b["t"]) * length
        if center_t - width / 2 < 0 or center_t + width / 2 > length:
            raise ValueError("balcony width exceeds facade edge")
        for fl in b["floors"]:
            z = gf + (int(fl) - 1) * fh if int(fl) >= 1 else 0.0
            slab_z = z + float(b.get("sill_offset", 0.0))
            base = p0 + t * center_t + nrm * (depth / 2.0)
            slab_center = Vector((base.x, base.y, slab_z - 0.075))
            size = (width * abs(t.x) + depth * abs(t.y),
                    width * abs(t.y) + depth * abs(t.x), 0.15)
            mb.box(slab_center, size, "balcony_slab")
            # guard: top rail + two side panels (thin boxes), external side
            guard_h = float(b.get("guard_height", 1.0))
            rail_z = slab_z + guard_h
            outer = p0 + t * center_t + nrm * depth
            rail_center = Vector((outer.x, outer.y, rail_z - 0.04))
            rail_size = (width * abs(t.x) + 0.08 * abs(t.y),
                         width * abs(t.y) + 0.08 * abs(t.x), 0.08)
            mb.box(rail_center, rail_size, "guard")
            for side in (-1, 1):
                sp = p0 + t * (center_t + side * (width / 2.0 - 0.04)) + nrm * (depth / 2.0)
                side_center = Vector((sp.x, sp.y, slab_z + guard_h / 2.0))
                side_size = (0.08 * abs(t.x) + depth * abs(t.y),
                             0.08 * abs(t.y) + depth * abs(t.x), guard_h)
                mb.box(side_center, side_size, "guard")
            balcony_records.append({
                "edge": int(b["edge"]), "floor": int(fl), "t": float(b["t"]),
                "width": width, "depth": depth,
                "center_local": [base.x, base.y, slab_z],
            })

    # entrance with glass proxy panel
    ent = plan.get("entrance")
    if ent:
        p0, p1, t, nrm, length = edges[int(ent["edge"])]
        w = float(ent["width"])
        h = float(ent["height"])
        ct = float(ent["t"]) * length
        base = p0 + t * ct + nrm * 0.06
        frame_center = Vector((base.x, base.y, h / 2.0))
        frame_size = ((w + 0.2) * abs(t.x) + 0.12 * abs(t.y),
                      (w + 0.2) * abs(t.y) + 0.12 * abs(t.x), h + 0.1)
        mb.box(frame_center, frame_size, "concrete")
        glass = p0 + t * ct + nrm * 0.13
        gc = Vector((glass.x, glass.y, h / 2.0))
        gs = (w * abs(t.x) + 0.02 * abs(t.y),
              w * abs(t.y) + 0.02 * abs(t.x), h)
        mb.box(gc, gs, "glass_proxy")

    # semantic window zones: rectangles per facade, NO per-window geometry
    wz = plan.get("window_zones")
    window_records = []
    if wz:
        sill = float(wz.get("sill", 0.9))
        wh = float(wz.get("height", 1.5))
        ww = float(wz.get("width", 1.2))
        spacing = float(wz.get("spacing", 2.4))
        for ei, (p0, p1, t, nrm, length) in enumerate(edges):
            count = max(0, int((length - 1.0) // spacing))
            start = (length - (count - 1) * spacing) / 2.0 if count else 0.0
            for fl in range(floors):
                z0 = sill + (gf + (fl - 1) * fh if fl > 0 else 0.0)
                for k in range(count):
                    ct = start + k * spacing
                    c = p0 + t * ct
                    window_records.append({
                        "facade_id": f"{plan['building_id']}:F{ei}",
                        "edge": ei, "floor": fl,
                        "center_local": [c.x, c.y, z0 + wh / 2.0],
                        "width": ww, "height": wh,
                        "outward_normal": [nrm.x, nrm.y, 0.0],
                        "role": "window",
                    })

    # triangulate and finalize
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.normal_update()
    tri_count = len(bm.faces)
    if tri_count > NEAR_BUDGET:
        raise ValueError(f"triangle budget exceeded: {tri_count} > {NEAR_BUDGET}")

    mesh = bpy.data.meshes.new(f"mesh_{plan['building_id']}")
    bm.to_mesh(mesh)
    bm.free()
    mesh.calc_loop_triangles()

    for key in MATERIAL_KEYS:
        mat = bpy.data.materials.new(key)
        mat.use_nodes = False
        mat.diffuse_color = {
            "wall": (0.82, 0.78, 0.70, 1.0),
            "roof": (0.45, 0.42, 0.40, 1.0),
            "concrete": (0.62, 0.62, 0.60, 1.0),
            "balcony_slab": (0.70, 0.68, 0.64, 1.0),
            "guard": (0.35, 0.38, 0.42, 1.0),
            "glass_proxy": (0.45, 0.62, 0.70, 1.0),
        }[key]
        mesh.materials.append(mat)

    obj = bpy.data.objects.new(f"Building_{plan['building_id']}", mesh)
    bpy.context.collection.objects.link(obj)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    # canonical mesh dump (deterministic comparison surface)
    surfaces = {}
    for poly in mesh.polygons:
        surfaces.setdefault(poly.material_index, []).append(list(poly.vertices))
    canonical = {
        "building_id": plan["building_id"],
        "vertices": [[round(c, 6) for c in v.co] for v in mesh.vertices],
        "normals": [[round(c, 6) for c in v.normal] for v in mesh.vertices],
        "triangles_by_surface": {str(k): v for k, v in sorted(surfaces.items())},
        "materials": [m.name for m in mesh.materials],
        "triangle_count": tri_count,
    }
    # per-corner UV and face normals in loop order
    canonical["corner_uv"] = [[round(c, 6) for c in mesh.uv_layers.active.data[i].uv]
                              for i in range(len(mesh.loops))]
    canonical["face_normals"] = [[round(c, 6) for c in p.normal] for p in mesh.polygons]

    meta = {
        "schema_version": 1,
        "building_id": plan["building_id"],
        "variant": plan.get("variant", "A"),
        "generator": f"blender-{bpy.app.version_string}/bmesh",
        "plan_sha256": sha256_text(canonical_json(plan)),
        "mesh_sha256": sha256_text(canonical_json(canonical)),
        "triangle_count": tri_count,
        "vertex_count": len(mesh.vertices),
        "budget": NEAR_BUDGET,
        "lod": "Near",
        "surfaces": [{"material": MATERIAL_KEYS[k], "triangles": len(v)}
                     for k, v in sorted(surfaces.items())],
        "height_m": height + float(plan.get("roof", {}).get("slab_thickness", 0.3)),
        "floors": floors,
        "footprint": fp,
        "balconies": balcony_records,
        "window_zones": window_records,
        "geo": plan.get("geo"),
        "local_origin": [0.0, 0.0, 0.0],
        "axes": "right-handed Z-up, +Y forward, meters",
    }
    return obj, {"canonical": canonical, "meta": meta}


def write_pcgm_binary(mesh, path: str) -> None:
    """Per-corner PCGM binary preserving Blender UVs and corner normals.

    Each triangle contributes 3 independent corners (pos, normal, uv), so UV
    seams and hard/custom normals are kept exactly. Indices are sequential.
    """
    import struct
    mesh.calc_loop_triangles()
    uv_data = mesh.uv_layers.active.data
    corner_normals = mesh.corner_normals
    groups = {}
    for lt in mesh.loop_triangles:
        groups.setdefault(lt.material_index, []).append(lt)
    with open(path, "wb") as fh:
        fh.write(b"PCGM")
        fh.write(struct.pack("<i", len(groups)))
        for mi in sorted(groups):
            name = mesh.materials[mi].name.encode("utf-8")
            corners_pos = []
            corners_nrm = []
            corners_uv = []
            for lt in groups[mi]:
                for li in lt.loops:
                    vi = mesh.loops[li].vertex_index
                    co = mesh.vertices[vi].co
                    cn = corner_normals[li].vector
                    uv = uv_data[li].uv
                    corners_pos.extend((co.x, co.y, co.z))
                    corners_nrm.extend((cn.x, cn.y, cn.z))
                    corners_uv.extend((uv.x, uv.y))
            cc = len(corners_pos) // 3
            fh.write(struct.pack("<i", len(name))); fh.write(name)
            fh.write(struct.pack("<ii", cc, cc))
            fh.write(struct.pack(f"<{len(corners_pos)}f", *corners_pos))
            fh.write(struct.pack(f"<{len(corners_nrm)}f", *corners_nrm))
            fh.write(struct.pack(f"<{len(corners_uv)}f", *corners_uv))
            fh.write(struct.pack(f"<{cc}i", *range(cc)))


def main() -> int:
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--format", choices=("fbx", "obj"), default="fbx")
    ap.add_argument("--bin", help="write per-corner PCGM binary (preserves Blender UVs + corner normals)")
    args = ap.parse_args(argv)

    with open(args.plan, encoding="utf-8") as f:
        plan = json.load(f)

    # clean scene (factory startup, but be explicit)
    bpy.ops.wm.read_factory_settings(use_empty=True)

    obj, dumps = build_building(plan)

    out = args.out
    if args.format == "obj":
        bpy.ops.wm.obj_export(
            filepath=out,
            export_selected_objects=True,
            forward_axis="Y",
            up_axis="Z",
            export_materials=True,
            export_triangulated_mesh=True,
            export_normals=True,
            export_uv=True,
            apply_modifiers=True,
        )
    else:
        bpy.ops.export_scene.fbx(
            filepath=out,
            use_selection=True,
            axis_forward="Y",
            axis_up="Z",
            apply_unit_scale=True,
            apply_scale_options="FBX_SCALE_NONE",
            use_mesh_modifiers=True,
            mesh_smooth_type="FACE",
            use_tspace=True,
            add_leaf_bones=False,
            bake_anim=False,
            path_mode="AUTO",
        )
    with open(out + ".canonical.json", "w", encoding="utf-8") as f:
        f.write(canonical_json(dumps["canonical"]))
    with open(out + ".meta.json", "w", encoding="utf-8") as f:
        json.dump(dumps["meta"], f, ensure_ascii=False, indent=1)

    if args.bin:
        write_pcgm_binary(obj.data, args.bin)

    # free temporary data
    mesh = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.meshes.remove(mesh)
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)

    print("COOK_OK", json.dumps({
        "triangles": dumps["meta"]["triangle_count"],
        "mesh_sha256": dumps["meta"]["mesh_sha256"],
        "fbx": out,
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
