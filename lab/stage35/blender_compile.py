"""Stage35 Blender geometry compiler — runs INSIDE Blender.

Builds the architectural mesh from a compile_plan.json (produced by plan_export
from the frozen PCG core) via BMesh. Details are built in the local basis of each
facade (no axis-aligned bounding-box shortcut). Windows stay semantic (Zero-
Geometry Facades); guards use alpha-test. Exports PCGM per-corner binary + FBX +
semantic sidecar. Near/Lite tiers remove secondary modules whole.

Usage: blender -b --factory-startup -P blender_compile.py -- --plan plan.json --out out.fbx --tier Near
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmesh
import bpy
from mathutils import Vector

MATERIAL_KEYS = ("wall", "roof", "concrete", "balcony_slab", "guard", "glass_proxy", "pcg_cutout_balcony")
ROLE_MAT = {"base": "concrete", "wall": "wall", "roof": "roof", "ground_pad": "concrete", "soffit": "concrete"}
BUDGET = 1800


def canonical_json(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha_text(t):
    return hashlib.sha256(t.encode()).hexdigest()


class Builder:
    def __init__(self):
        self.bm = bmesh.new()
        self.bm.loops.layers.uv.new("UVMap")
        self.layout = self.bm.faces.layers.int.new("PCGLayout")
        self.semantic = []
        self.semantic_id = 0
        self.mat = {k: i for i, k in enumerate(MATERIAL_KEYS)}
        self.tris = 0

    def _quad(self, a, b, c, d, material):
        vs = [self.bm.verts.new(v) for v in (a, b, c, d)]
        f = self.bm.faces.new(vs)
        f.smooth = False
        f.material_index = self.mat[material]
        f[self.layout] = self.semantic_id
        n = (b - a).cross(d - a).normalized()
        ax = max(range(3), key=lambda i: abs(n[i]))
        axes = [i for i in range(3) if i != ax]
        uv = self.bm.loops.layers.uv.active
        for lp in f.loops:
            co = lp.vert.co
            lp[uv].uv = (co[axes[0]], co[axes[1]])
        return f

    def _triangle(self,a,b,c,material):
        f=self.bm.faces.new([self.bm.verts.new(v) for v in (a,b,c)])
        f.smooth=False
        f.material_index=self.mat[material]
        f[self.layout]=self.semantic_id
        n=(b-a).cross(c-a).normalized()
        ax=max(range(3),key=lambda i:abs(n[i]))
        axes=[i for i in range(3) if i!=ax]
        uv=self.bm.loops.layers.uv.active
        for loop in f.loops:
            co=loop.vert.co;loop[uv].uv=(co[axes[0]],co[axes[1]])
        return f

    def box(self, center, size, material):
        cx, cy, cz = center
        sx, sy, sz = (s / 2 for s in size)
        p = [Vector((cx + dx * sx, cy + dy * sy, cz + dz * sz))
             for dx in (-1, 1) for dy in (-1, 1) for dz in (-1, 1)]
        for f in ((0, 4, 5, 1), (2, 3, 7, 6), (0, 1, 3, 2), (4, 6, 7, 5), (0, 2, 6, 4), (1, 5, 7, 3)):
            self._quad(p[f[0]], p[f[1]], p[f[2]], p[f[3]], material)

    def _frame(self, fc):
        s = Vector((fc["start"][0], fc["start"][1], 0))
        e = Vector((fc["end"][0], fc["end"][1], 0))
        t = (e - s).normalized()
        o = Vector((fc["outward"][0], fc["outward"][1], 0))
        return s, t, o

    def facade_quad(self, fc, u0, u1, z0, z1, d, material):
        s, t, o = self._frame(fc)

        def pt(u, z):
            return s + t * u + o * d + Vector((0, 0, z))
        return self._quad(pt(u0, z0), pt(u1, z0), pt(u1, z1), pt(u0, z1), material)

    def facade_box(self, fc, u0, u1, z0, z1, d0, d1, material):
        """Box in the facade local basis: u along tangent, d along outward."""
        s, t, o = self._frame(fc)

        def pt(u, z, d):
            return s + t * u + o * d + Vector((0, 0, z))
        # 8 corners: (u0/u1, z0/z1, d0/d1)
        c = {(u, z, d): pt(u, z, d) for u in (u0, u1) for z in (z0, z1) for d in (d0, d1)}
        A = c[(u0, z0, d0)]; B = c[(u1, z0, d0)]; C = c[(u1, z1, d0)]; D = c[(u0, z1, d0)]
        E = c[(u0, z0, d1)]; F = c[(u1, z0, d1)]; G = c[(u1, z1, d1)]; H = c[(u0, z1, d1)]
        self._quad(A, D, C, B, material)  # inner (d0)
        self._quad(E, F, G, H, material)  # outer (d1)
        self._quad(A, B, F, E, material)  # bottom
        self._quad(D, H, G, C, material)  # top
        self._quad(A, E, H, D, material)  # u0 side
        self._quad(B, C, G, F, material)  # u1 side

    def shell(self, shell, centroid=None, facades=None):
        vids = [self.bm.verts.new(Vector(v)) for v in shell["vertices"]]
        uv = self.bm.loops.layers.uv.active
        if centroid is None:
            base = [v.co for v in vids if abs(v.co.z) < 1e-6]
            if base:
                centroid = sum(base, Vector((0, 0, 0))) / len(base)
            else:
                centroid = Vector((0, 0, 0))
        flip = []
        for s in shell["surfaces"]:
            # Occupied setback terrace remains a roof shell for GIS union
            # verification, but receives the shared paving material class.
            terrace=facades is not None and s["role"]=="roof" and ":terrace:" in s["id"]
            mat = "concrete" if terrace else ROLE_MAT.get(s["role"], "wall")
            vs = [vids[i] for i in s["verts"]]
            if len(vs) < 3:
                continue
            f = self.bm.faces.new(vs)
            f.smooth = False
            f.material_index = self.mat[mat]
            if facades is not None:
                self.mark(s["id"], s["role"], "shell", "terrace_paving" if terrace else mat)
                f[self.layout] = self.semantic_id
            a, b, c = vs[0].co, vs[1].co, vs[2].co
            n = (b - a).cross(c - a)
            if s["role"] == "roof":
                # Roof faces point up; the slope direction follows the geometry
                # (courtyard faces legitimately tilt toward the hole).
                if n.z < 0:
                    flip.append(f)
                    n = -n
            elif s["role"] == "base" and n.z > 0:
                flip.append(f)
                n = -n
            n = n.normalized()
            ax = max(range(3), key=lambda i: abs(n[i]))
            axes = [0,1] if facades is not None and s["role"]=="roof" else [i for i in range(3) if i != ax]
            for lp in f.loops:
                co = lp.vert.co
                lp[uv].uv = (co[axes[0]], co[axes[1]])
                if facades is not None and s["role"] == "wall":
                    prefix,suffix = s["id"].rsplit(":wall:",1)
                    if suffix.endswith(":body"):suffix=suffix[:-5]
                    key = prefix + ":facade:" + (suffix if ":" in suffix else "0:"+suffix)
                    outward = facades[key]["outward"]
                    lp[uv].uv = (-outward[1]*co.x + outward[0]*co.y, co.z)
        if flip:
            bmesh.ops.reverse_faces(self.bm, faces=flip)

    def finalize(self):
        bmesh.ops.triangulate(self.bm, faces=self.bm.faces[:])
        self.bm.normal_update()
        self.tris = len(self.bm.faces)

    def mark(self, module, role, kind, family):
        self.semantic_id = len(self.semantic)
        self.semantic.append((module, role, kind, family))

    def roof_apron(self, module):
        # The shared roof cover has metric XY UV; trim/soffit never sample roof tiles.
        p=[Vector((x,y,z)) for (x,y),z in zip(module["corners"],module["rim"])]
        q=[v-Vector((0,0,module["thickness"])) for v in p]
        self.mark(module["id"]+":cover","eave_cover","detail","roof")
        if module.get("top_split"):
            # Planner and cap geometry must share the exact same diagonal.
            tops=[self._triangle(*(p[i] for i in reversed(idx)),"roof") for idx in module["top_split"]]
        else:
            tops=[self._quad(*p[::-1],"roof")]
        uv=self.bm.loops.layers.uv.active
        for top in tops:
            for loop in top.loops:
                co=loop.vert.co;loop[uv].uv=(co.x,co.y)
        self.mark(module["id"]+":trim","eave_fascia","detail","painted_trim")
        self._quad(*q,"concrete")
        for i in range(4):
            j=(i+1)%4
            self._quad(p[i],p[j],q[j],q[i],"concrete")

    def stair_guard(self,fc,module):
        s,t,o=self._frame(fc)
        u,U,z,Z,d0,d1=(module[k] for k in ("u","U","z","Z","d0","d1"))
        h=Vector((0,0,module["guard"]))
        self.mark(module["id"],"cutout_balcony","detail","painted_rail")
        uv=self.bm.loops.layers.uv.active
        for d in (d0,d1):
            p=s+t*u+o*d+Vector((0,0,z))
            q=s+t*U+o*d+Vector((0,0,Z))
            face=self._quad(p,q,q+h,p+h,"pcg_cutout_balcony")
            for loop,co in zip(face.loops,((0,0),(U-u,0),(U-u,1),(0,1))):
                loop[uv].uv=co

    def roof_box(self, module):
        def ring(heights):
            return [Vector((x,y,z)) for (x,y),z in zip(module["corners"],heights)]
        z, top = module["z"], module["Z"]
        heights = module.get("rim",[top]*4)
        if module["kind"]=="flashing" and len(module["corners"])==3:
            p=ring(heights);q=ring([h-(top-z) for h in heights])
            material=module["material"]
            self._triangle(*q,material)
            self._triangle(*p[::-1],material)
            for i in range(3):
                j=(i+1)%3
                self._quad(q[j],q[i],p[i],p[j],material)
            return
        a,b,c,d = ring([height-(top-z) for height in heights])
        e,f,g,h = ring(heights)
        material = module["material"]
        # Eave corners run in the opposite direction to interior roof furniture.
        reverse = "rim" in module
        faces = ((d,c,b,a),(a,b,f,e),(b,c,g,f),(c,d,h,g),(d,a,e,h))
        for face in faces:
            if reverse:
                face=face[::-1]
            self._quad(*face,material)
        if module["kind"] == "dormer":
            p = (e+h)/2 + Vector((0,0,.38))
            q = (f+g)/2 + Vector((0,0,.38))
            self._quad(e,f,q,p,"roof")
            self._quad(p,q,g,h,"roof")
            for i, j, k in ((h,e,p),(f,g,q)):
                verts = [self.bm.verts.new(v) for v in (i,j,k)]
                face = self.bm.faces.new(verts)
                face.material_index = self.mat[material]
                face[self.layout] = self.semantic_id
                for loop,t in zip(face.loops,((0,0),(1,0),(.5,1))):
                    loop[self.bm.loops.layers.uv.active].uv = t
        else:
            self._quad(*(h,g,f,e) if reverse else (e,f,g,h),material)


def build_adler(plan, tier):
    b = Builder()
    near=tier=="Near"
    facades = {fc["id"]:fc for fc in plan["facades" if near else "far_facades" if tier=="Far" else "lite_facades"]}
    b.shell(plan["shell"], facades=facades)
    if tier=="Far":
        # Rebuild from the primary architectural shell, not decimated
        # detail geometry. Keep GIS outline, roof silhouette and massing.
        # All detachable elements, including aprons, flashings, balconies,
        # stairs, antennas and AC units, are omitted.
        b.finalize()
        if b.tris>300:
            raise ValueError(f"Far shell exceeds 300 triangle budget: {b.tris}")
        b.omitted=[m["id"] for m in plan["modules"]]
        return b,[]
    budget = plan["budget" if near else "lite_budget"]
    used = sum(len(face.verts)-2 for face in b.bm.faces)
    components = []
    for module in plan["modules" if near else "lite_modules"]:
        kind = module["kind"]
        stages = module.get("steps",0)
        guard = module.get("guard",0)
        cost = module["tris"]
        family = "painted_trim" if kind in ("garage","garage_row","sectional") else module["material"]
        if kind=="roof_apron":
            b.roof_apron(module)
        elif kind=="stair_guard":
            b.stair_guard(facades[module["facade"]],module)
        elif kind=="terrace_guard":
            fc=facades[module["facade"]]
            b.mark(module["id"],"cutout_balcony","detail","painted_rail")
            face=b.facade_quad(fc,module["u"],module["U"],module["z"],module["Z"],module["d0"],"pcg_cutout_balcony")
            # facade_quad emits one quad; override metric repeat UV.
            uv=b.bm.loops.layers.uv.active
            for loop,co in zip(face.loops,((0,0),(fc["length"],0),(fc["length"],1),(0,1))):loop[uv].uv=co
        elif "corners" in module:
            b.mark(module["id"],kind,"detail",family)
            b.roof_box(module)
        else:
            if kind in {"sill","lintel","gate_jamb","gate_lintel","gate_seam","porch_post","attic_frame","attic_mullion"}:family="painted_trim"
            b.mark(module["id"], "slab" if guard else kind, "detail", family)
            fc = facades[module["facade"]]
            u,end,z,top,d0,d1 = (module[key] for key in ("u","U","z","Z","d0","d1"))
            material = module["material"]
            if stages:
                width = (end-u)/stages
                for i in range(stages):
                    level=stages-i if module.get("reverse_steps") else i+1
                    tread_top=z+(top-z)*level/stages
                    # Cantilevered reinforced concrete stair flight: each tread
                    # has a continuous sloped waist, not a retaining wall to grade.
                    tread_bottom=max(z,tread_top-.30-(top-z)/stages)
                    b.facade_box(fc,u+i*width,u+(i+1)*width,tread_bottom,tread_top,d0,d1,material) if plan["use"]=="house" else b.facade_box(fc,u+i*width,u+(i+1)*width,z,tread_top,d0,d1,material)
            else:
                b.facade_box(fc,u,end,z,top,d0,d1,material)
            if guard:
                # Three sheet surfaces. The existing shared alpha-test guard
                # material provides pickets without adding per-picket geometry.
                s,t,o = b._frame(fc)
                uv = b.bm.loops.layers.uv.active
                for (a,da),(c,dc) in (((u,d1),(end,d1)),((end,d1),(end,0)),((u,0),(u,d1))):
                    p = s+t*a+o*da+Vector((0,0,top))
                    q = s+t*c+o*dc+Vector((0,0,top))
                    h = Vector((0,0,guard))
                    if module.get("open_guard") and (a,da)==(u,d1):
                        b.mark(module["id"]+":guard","cutout_balcony","detail","painted_rail")
                    face = b._quad(p,q,q+h,p+h,"pcg_cutout_balcony" if module.get("open_guard") else "guard")
                    span = (q-p).length
                    for loop,coords in zip(face.loops,((0,0),(span,0),(span,1),(0,1))):
                        loop[uv].uv = coords
        used += cost
        components.append({"type":kind,"id":module["id"],"tris":cost})
    b.finalize()
    if b.tris != used or b.tris > budget:
        raise ValueError(f"geometry budget/count mismatch {b.tris}, planned {used}, cap {budget}")
    b.omitted = plan["omitted_near" if near else "omitted_lite"]
    return b,components


def build(plan: dict, tier: str):
    """Budget-aware assembly: primary modules first, secondary whole modules
    dropped to keep actual exported triangles <= BUDGET. Near keeps secondary;
    Lite drops it. Balconies are added as whole modules within the remaining cap."""
    if "modules" in plan:
        return build_adler(plan,tier)
    b = Builder()
    b.shell(plan["shell"])
    shell_tris = sum(len(s["verts"]) - 2 for s in plan["shell"]["surfaces"])
    facades = {fc["id"]: fc for fc in plan["facades"]}
    near = tier == "Near"
    components = []
    used = shell_tris
    omitted = []

    def add(cost, fn, comp):
        nonlocal used
        if used + cost > BUDGET:
            omitted.append(comp.get("id", comp["type"]))
            return False
        fn()
        used += cost
        components.append(comp)
        return True

    # Projections (эркеры) — primary.
    for p in plan["projections"]:
        fc = facades.get(p["facade"])
        if not fc:
            continue
        add(12, lambda fc=fc, p=p: b.facade_box(fc, p["u"], p["U"], p["z"], p["Z"], 0.0, p["depth"], "wall"),
            {"type": "projection", "id": p["id"], "tris": 12})

    # Entry doors — primary; canopies secondary.
    for en in plan["entries"]:
        fc = facades.get(en["facade"])
        if not fc:
            continue
        u, z, U, Z = en["rect"]
        add(12, lambda fc=fc, u=u, z=z, U=U, Z=Z: b.facade_box(fc, u - 0.1, U + 0.1, z, Z + 0.1, -0.12, 0.02, "concrete"),
            {"type": "entry", "id": en["id"], "tris": 12})
        if near:
            add(12, lambda fc=fc, u=u, U=U, Z=Z: b.facade_box(fc, u - 0.3, U + 0.3, Z + 0.1, Z + 0.22, 0.0, 0.9, "concrete"),
                {"type": "canopy", "id": en["id"], "tris": 12})

    # Balconies — primary architectural; guard alpha-test (no individual bars).
    for bal in plan["balconies"]:
        fc = facades.get(bal["facade"])
        if not fc:
            continue
        w = bal["width"] + 0.4
        depth = 1.2
        z = bal["z"]; u = bal["u"]
        glazed = bal.get("glazed")
        cost = 30 if glazed else 28

        def make(fc=fc, w=w, depth=depth, z=z, u=u, glazed=glazed):
            b.facade_box(fc, u - w / 2, u + w / 2, z - 0.15, z, 0.0, depth, "balcony_slab")
            b.facade_box(fc, u - w / 2, u + w / 2, z, z + 1.0, depth - 0.06, depth, "guard")
            b.facade_quad(fc, u - w / 2, u - w / 2 + 0.06, z, z + 1.0, depth - 0.03, "guard")
            b.facade_quad(fc, u + w / 2 - 0.06, u + w / 2, z, z + 1.0, depth - 0.03, "guard")
            if glazed:
                b.facade_quad(fc, u - w / 2 + 0.06, u + w / 2 - 0.06, z + 0.1, z + 0.95, depth - 0.02, "glass_proxy")
        add(cost, make, {"type": "balcony", "id": f"{bal['facade']}:{bal['floor']}", "tris": cost})

    # Roof cores — secondary.
    if near:
        for c in plan["roof_cores"]:
            fc = facades.get(c["facade"])
            if not fc:
                continue
            w = c.get("width", 3.0); ln = c.get("length", 2.2); h = c.get("height", 2.0)
            eave = plan["eave_m"]; u = c["u"]
            add(12, lambda fc=fc, w=w, ln=ln, h=h, eave=eave, u=u, c=c:
                b.facade_box(fc, u - w / 2, u + w / 2, eave, eave + h, -c["depth"], -c["depth"] + ln, "concrete"),
                {"type": "roof_core", "id": c["id"], "tris": 12})

    # Parapet ring on flat roofs — secondary (whole module).
    if near and plan.get("parapet"):
        ph = plan["parapet"]["height"]; pt = plan["parapet"]["thickness"]; eave = plan["eave_m"]
        ring = [fc for fc in plan["facades"] if not fc["courtyard"]]
        cost = 12 * len(ring)

        def parapet():
            for fc in ring:
                b.facade_box(fc, 0, fc["length"], eave, eave + ph, -pt, 0.0, "concrete")
        add(cost, parapet, {"type": "parapet", "tris": cost})

    # Building Detailer roof components (dormers/chimney/vent) on pitched roofs.
    if near and plan["roof_actual"] in ("gable", "hip"):
        import detailer_bridge as db
        rise = plan["top_m"] - plan["eave_m"]
        front = max((f for f in plan["facades"] if not f["courtyard"]),
                    key=lambda f: f["length"], default=None)
        if front and rise > 0.3:
            s, t, o = b._frame(front)
            L = front["length"]
            uv = b.bm.loops.layers.uv.active

            def cost(parts):
                return sum(sum(len(f) - 2 for f in fs) for vs, fs in parts)

            def place(parts, base, mat, comp):
                nonlocal used
                c = cost(parts)
                if used + c > BUDGET or not parts:
                    omitted.append(comp.get("id", comp["type"]))
                    return
                db.add_to_bmesh(b.bm, parts, base, b.mat[mat], uv)
                used += c
                comp["tris"] = c
                components.append(comp)

            base_ch = s + t * (L * 0.5) + o * (-1.0) + Vector((0, 0, plan["top_m"] - 0.2))
            place(db.generate("chimney", {"width": 0.6, "depth": 0.6, "height": 1.2,
                                          "style": "TAPERED", "slab_thickness": 0.1}),
                  base_ch, "concrete", {"type": "chimney", "id": plan["building_id"] + ":chimney"})
            styles = ["GABLE", "TRAPEZOID", "SHED"]
            for k, sty in enumerate(styles[:2]):
                base_do = s + t * (L * (0.3 + 0.4 * k)) + o * 0.4 + Vector((0, 0, plan["eave_m"] + rise * 0.25))
                place(db.generate("dormer", {"width": 1.0, "depth": 1.0, "height": 1.0,
                                             "style": sty, "overhang": 0.1, "roof_height": 0.4}),
                      base_do, "wall", {"type": "dormer", "id": plan["building_id"] + f":dormer:{k}", "style": sty})
            base_ve = s + t * (L * 0.75) + o * (-0.5) + Vector((0, 0, plan["top_m"] - 0.3))
            place(db.generate("roof_vent", {"width": 0.4, "depth": 0.4, "height": 0.5, "style": "RIDGE"}),
                  base_ve, "concrete", {"type": "roof_vent", "id": plan["building_id"] + ":vent"})

    b.finalize()
    b.omitted = omitted
    return b, components


def write_pcgm(mesh, path):
    mesh.calc_loop_triangles()
    uv_data = mesh.uv_layers.active.data
    cn = mesh.corner_normals
    groups = {}
    for lt in mesh.loop_triangles:
        groups.setdefault(lt.material_index, []).append(lt)
    with open(path, "wb") as fh:
        fh.write(b"PCGM")
        fh.write(struct.pack("<i", len(groups)))
        for mi in sorted(groups):
            name = mesh.materials[mi].name.encode()
            pos = []; nrm = []; uvs = []
            for lt in groups[mi]:
                for li in lt.loops:
                    vi = mesh.loops[li].vertex_index
                    co = mesh.vertices[vi].co
                    nn = cn[li].vector
                    uv = uv_data[li].uv
                    pos.extend((co.x, co.y, co.z)); nrm.extend((nn.x, nn.y, nn.z)); uvs.extend((uv.x, uv.y))
            cc = len(pos) // 3
            fh.write(struct.pack("<i", len(name))); fh.write(name)
            fh.write(struct.pack("<ii", cc, cc))
            fh.write(struct.pack(f"<{len(pos)}f", *pos))
            fh.write(struct.pack(f"<{len(nrm)}f", *nrm))
            fh.write(struct.pack(f"<{len(uvs)}f", *uvs))
            fh.write(struct.pack(f"<{cc}i", *range(cc)))


def main():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--bin")
    ap.add_argument("--tier", default="Near", choices=("Near", "Lite"))
    args = ap.parse_args(argv)
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))

    bpy.ops.wm.read_factory_settings(use_empty=True)
    b, components = build(plan, args.tier)
    if b.tris > BUDGET:
        raise ValueError(f"budget exceeded: {b.tris} > {BUDGET}")
    mesh = bpy.data.meshes.new("mesh_" + plan["building_id"])
    b.bm.to_mesh(mesh)
    b.bm.free()
    for key in MATERIAL_KEYS:
        m = bpy.data.materials.new(key)
        m.use_nodes = False
        mesh.materials.append(m)
    obj = bpy.data.objects.new("Building_" + plan["building_id"], mesh)
    bpy.context.collection.objects.link(obj)
    obj.select_set(True)

    # semantic sidecar: windows/doors stay Zero-Geometry, linked to facades
    windows = []
    for fc in plan["facades"]:
        for o in fc["openings"]:
            windows.append({"facade_id": fc["id"], "opening_id": o["id"], "role": o["role"],
                            "floor": o["floor"], "u": o["u"], "z": o["z"],
                            "width": o["width"], "height": o["height"]})
    meta = {
        "schema_version": 1, "building_id": plan["building_id"], "rule": plan["rule"],
        "archetype": plan["archetype"], "variant": plan["variant"], "tier": args.tier,
        "generator": f"blender-{bpy.app.version_string}/stage35",
        "plan_sha256": sha_text(canonical_json(plan)),
        "triangle_count": b.tris, "budget": BUDGET,
        "roof_requested": plan["roof_requested"], "roof_actual": plan["roof_actual"],
        "roof_algorithm": plan["roof_algorithm"], "fallback_reason": plan["fallback_reason"],
        "floors": plan["floors"], "eave_m": plan["eave_m"],
        "footprint": plan["footprint"], "components": components,
        "component_count": len(components),
        "budget_omitted": getattr(b, "omitted", []),
        "openings": windows, "opening_count": len(windows),
        "balcony_count": len(plan["balconies"]), "projection_count": len(plan["projections"]),
        "geo": plan.get("geo"), "seed": plan.get("seed", 0),
        "axes": "right-handed Z-up, +Y forward, meters",
    }
    bpy.ops.export_scene.fbx(filepath=args.out, use_selection=True, axis_forward="Y",
                             axis_up="Z", use_mesh_modifiers=True, mesh_smooth_type="FACE",
                             use_tspace=True, add_leaf_bones=False, bake_anim=False, path_mode="AUTO")
    if args.bin:
        write_pcgm(mesh, args.bin)
    Path(args.out + ".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    md = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.meshes.remove(md)
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)
    print("COMPILE_OK", json.dumps({"building_id": plan["building_id"], "tier": args.tier,
                                    "triangles": b.tris, "components": len(components),
                                    "openings": len(windows), "roof": plan["roof_algorithm"]}))


if __name__ == "__main__":
    main()
