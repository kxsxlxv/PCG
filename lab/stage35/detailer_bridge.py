"""Selective bridge to Building Detailer (ThirdParty/building-detailer).

Loads geometry.py as a synthetic package (no GUI/operators) inside Blender and
generates parametric roof components (dormer/chimney/roof_vent/canopy/bay) as
world-space mesh data. Used where it adds variety cheaper than own code; the
caller controls triangle cost and placement. GPL-3.0, Oliver Foerster.
"""
from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import bpy
from mathutils import Vector

THIRD = Path(__file__).resolve().parents[3] / "ThirdParty" / "building-detailer"
_geom = None


def _load():
    global _geom
    if _geom is not None:
        return _geom
    pkg = types.ModuleType("bdetailer")
    pkg.__path__ = [str(THIRD)]
    sys.modules["bdetailer"] = pkg
    for sub in ("catalog", "texture_transfer", "geometry"):
        spec = importlib.util.spec_from_file_location(f"bdetailer.{sub}", THIRD / f"{sub}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"bdetailer.{sub}"] = mod
        spec.loader.exec_module(mod)
        setattr(pkg, sub, mod)
    _geom = sys.modules["bdetailer.geometry"]
    return _geom


def generate(kind: str, params: dict):
    """Return list of (verts, faces) in the component local space (root at origin).

    kind in {dormer, chimney, roof_vent, canopy, bay}. Returns [] on failure.
    """
    try:
        g = _load()
        fn = getattr(g, f"_generate_{kind}", None)
        if fn is None:
            return []
        root = bpy.data.objects.new("bd_root", None)
        bpy.context.collection.objects.link(root)
        fn(root, params)
        bpy.context.view_layer.update()
        out = []
        for child in list(root.children):
            if child.type != "MESH":
                continue
            mw = child.matrix_world
            vs = [tuple(mw @ v.co) for v in child.data.vertices]
            fs = [tuple(p.vertices) for p in child.data.polygons]
            out.append((vs, fs))
        # cleanup temp objects/meshes
        for child in list(root.children):
            md = child.data
            bpy.data.objects.remove(child, do_unlink=True)
            if md and md.users == 0:
                bpy.data.meshes.remove(md)
        bpy.data.objects.remove(root, do_unlink=True)
        return out
    except Exception as exc:
        sys.stderr.write(f"detailer_bridge {kind} failed: {exc}\n")
        return []


def add_to_bmesh(bm, parts, offset, material_index, uv_layer):
    """Append component parts (triangulated) into an existing BMesh at offset."""
    from mathutils import Vector as V
    off = V(offset)
    for vs, fs in parts:
        vids = [bm.verts.new(V(v) + off) for v in vs]
        for face in fs:
            if len(face) < 3:
                continue
            # fan triangulate
            for i in range(1, len(face) - 1):
                try:
                    f = bm.faces.new((vids[face[0]], vids[face[i]], vids[face[i + 1]]))
                except ValueError:
                    continue
                f.smooth = False
                f.material_index = material_index
                n = f.normal.normalized()
                ax = max(range(3), key=lambda k: abs(n[k]))
                axes = [k for k in range(3) if k != ax]
                for lp in f.loops:
                    co = lp.vert.co
                    lp[uv_layer].uv = (co[axes[0]], co[axes[1]])
