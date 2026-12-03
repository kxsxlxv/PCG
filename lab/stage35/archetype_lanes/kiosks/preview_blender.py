"""Offline geometry-derived preview, NEVER labelled native UNIGINE evidence.
blender -b -t 4 --python .../preview_blender.py -- cooked output
"""
import sys, json, math, os
from pathlib import Path
import bpy
from mathutils import Vector

COOK,OUT=map(Path,sys.argv[sys.argv.index("--")+1:]);OUT.mkdir(parents=True,exist_ok=True)
src=Path(__file__).resolve().parents[4]/"src";sys.path.insert(0,str(src))
# Import direct codec to avoid Pillow dependency in Blender's bundled Python.
import importlib.util
spec=importlib.util.spec_from_file_location("a08_codec",src/"pcg/archetype_lanes/kiosks/codec.py")
codec=importlib.util.module_from_spec(spec);spec.loader.exec_module(codec)
manifest=json.loads((COOK/"manifest.json").read_text(encoding="utf8"))

def linear(x):
    return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4
def rgb(s):return tuple(linear(int(s[i:i+2],16)/255) for i in (0,2,4))+(1,)
def material(name,row,sign_id=0):
    m=bpy.data.materials.new(name);m.diffuse_color=rgb(row["color"]);m.use_nodes=True
    n=m.node_tree.nodes; l=m.node_tree.links;p=n.get("Principled BSDF")
    p.inputs["Base Color"].default_value=rgb(row["color"]);p.inputs["Roughness"].default_value=row["roughness"]
    p.inputs["Metallic"].default_value=row["metalness"]
    if name=="glass":
        # Thin optical approximation: partially transmissive surface with glossy reflection.
        p.inputs["Base Color"].default_value=(.81,.88,.83,1)
        p.inputs["Roughness"].default_value=.10
        p.inputs["Transmission Weight"].default_value=.93
        p.inputs["IOR"].default_value=1.45
        transparent=n.new("ShaderNodeBsdfTransparent");mix=n.new("ShaderNodeMixShader")
        mix.inputs[0].default_value=.35;l.new(p.outputs[0],mix.inputs[1]);l.new(transparent.outputs[0],mix.inputs[2])
        l.new(mix.outputs[0],n.get("Material Output").inputs[0])
    if row.get("texture") or name=="sign":
        tex=n.new("ShaderNodeTexImage");tex.image=bpy.data.images.load(str(COOK/(f"sign-{sign_id}.png" if name=="sign" else row["texture"])),check_existing=True)
        tex.extension="CLIP" if name=="sign" else "REPEAT"
        l.new(tex.outputs["Color"],p.inputs["Base Color"])
        if name=="sign":l.new(tex.outputs["Alpha"],p.inputs["Alpha"])
    return m
def mesh_from(entry, sign_id):
    groups=codec.decode((COOK/entry["file"]).read_bytes())
    verts=[];faces=[];uvs=[];mats=[];mi=[]
    for mat,g in groups.items():
        offset=len(verts);verts.extend(g["positions"]);mats.append(material(mat,manifest["materials"][mat],sign_id))
        idx=g["indices"]
        for i in range(0,len(idx),3):
            ids=idx[i:i+3];faces.append(tuple(offset+j for j in ids));uvs.append([g["uv0"][j] for j in ids]);mi.append(len(mats)-1)
    me=bpy.data.meshes.new("PCG2_readback");me.from_pydata(verts,[],faces);me.update()
    ob=bpy.data.objects.new(entry["family"]+"_"+entry["tier"],me);bpy.context.collection.objects.link(ob)
    for m in mats:me.materials.append(m)
    uv=me.uv_layers.new(name="UVMap")
    for poly,coords,matidx in zip(me.polygons,uvs,mi):
        poly.material_index=matidx
        for j,coord in zip(poly.loop_indices,coords):uv.data[j].uv=coord
    return ob
def point_at(o,p):o.rotation_euler=(Vector(p)-o.location).to_track_quat("-Z","Y").to_euler()
def setup():
    bpy.ops.object.select_all(action="SELECT");bpy.ops.object.delete(use_global=False)
    sc=bpy.context.scene;sc.render.engine="CYCLES";sc.cycles.samples=32;sc.cycles.use_denoising=False;sc.cycles.max_bounces=5
    sc.render.resolution_x=960;sc.render.resolution_y=640;sc.render.resolution_percentage=100;sc.render.image_settings.file_format="PNG"
    sc.view_settings.view_transform="AgX"
    sc.world.use_nodes=True;nt=sc.world.node_tree;nt.nodes.clear()
    out=nt.nodes.new("ShaderNodeOutputWorld");bg=nt.nodes.new("ShaderNodeBackground");sky=nt.nodes.new("ShaderNodeTexSky");sky.sky_type="NISHITA";sky.sun_elevation=math.radians(36);sky.sun_rotation=math.radians(235);sky.sun_disc=False
    bg.inputs["Strength"].default_value=.48;nt.links.new(sky.outputs["Color"],bg.inputs["Color"]);nt.links.new(bg.outputs[0],out.inputs[0])
    bpy.ops.object.light_add(type="SUN",location=(-4,-7,8));sun=bpy.context.object;sun.data.energy=2.0;sun.data.angle=.08;point_at(sun,(0,0,0))
    bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-.005));ground=bpy.context.object
    mat=bpy.data.materials.new("neutral asphalt");mat.use_nodes=True;p=mat.node_tree.nodes.get("Principled BSDF");p.inputs["Base Color"].default_value=(.16,.155,.14,1);p.inputs["Roughness"].default_value=.84;ground.data.materials.append(mat)
    bpy.ops.object.camera_add(location=(5.4,-7.4,3.9));cam=bpy.context.object;sc.camera=cam;cam.data.lens=44
    return sc,cam
for family in ("K01","K02"):
    sc,cam=setup();entry=next(x for x in manifest["base"] if x["family"]==family and x["tier"]=="Near")
    model=mesh_from(entry,2 if family=="K01" else 3)
    for view,pos,target in (("front34",(4.7,-7.1,3.3),(0,0,1.42)),("backroof",(-4.8,6.4,5.3),(0,0,1.45))):
        cam.location=pos;point_at(cam,target);sc.render.filepath=str(OUT/f"{family}-{view}.png");bpy.ops.render.render(write_still=True)
