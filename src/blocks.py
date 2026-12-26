"""Renders the sculpture's blocks once, so the bot never needs Blender:

  blender -b --python src/blocks.py -- <folder>        (normally src/blocks)

The camera has no perspective, so one picture of a block is right for every position.
"""
import sys, json
from math import radians, tan
from pathlib import Path
import bpy, bmesh
from mathutils import Matrix, Vector

OUT = Path(sys.argv[sys.argv.index("--") + 1]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
COLOURS = dict(red="#ff4320", blue="#2433ff", yellow="#ffd60a", green="#00c48c", pink="#ffb3cd", lilac="#b8a6ff")
PX, HIGH = 108, 8                                   # pixels per block edge, and the tallest shape
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
def link(o): sc.collection.objects.link(o); return o
def srgb(c): return [(v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4) for v in (int(c[i:i+2], 16)/255 for i in (1, 3, 5))]

bm = bmesh.new(); bmesh.ops.create_cube(bm, size=.985); bmesh.ops.bevel(bm, geom=bm.edges[:], offset=.055, segments=4, profile=.5, affect="EDGES")
me = bpy.data.meshes.new("b"); bm.to_mesh(me); bm.free(); me.shade_smooth(); me.set_sharp_from_angle(angle=radians(35))
m = bpy.data.materials.new("m"); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
b.inputs["Roughness"].default_value = .5; b.inputs["Coat Weight"].default_value = .16; b.inputs["Coat Roughness"].default_value = .34; me.materials.append(m)
cube = link(bpy.data.objects.new("b", me))
fl = bpy.data.meshes.new("f"); fl.from_pydata([(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [], [(0, 1, 2, 3)]); floor = link(bpy.data.objects.new("f", fl)); floor.is_shadow_catcher = True

R = Matrix.Rotation(radians(-32), 4, "Z") @ Matrix.Rotation(radians(64), 4, "X")
cam = link(bpy.data.objects.new("c", bpy.data.cameras.new("c"))); cam.data.type = "ORTHO"; sc.camera = cam; cam.data.clip_end = 200
def frame(w, h, look):
    sc.render.resolution_x, sc.render.resolution_y = w, h; cam.data.ortho_scale = max(w, h)/PX
    cam.matrix_world = Matrix.Translation(Vector(look) + R @ Vector((0, 0, 60))) @ R
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs["Color"].default_value = (1, 1, 1, 1); w.node_tree.nodes["Background"].inputs["Strength"].default_value = .42
def area(at, size, power):
    d = bpy.data.lights.new("a", "AREA"); d.energy = power; d.size = size; o = link(bpy.data.objects.new("a", d)); o.location = at; o.rotation_euler = (-Vector(at)).to_track_quat("-Z", "Y").to_euler()
area((8, -9, 22), 8, 3600); area((14, -16, 6), 7, 900)

sc.render.engine = "CYCLES"
c = sc.cycles; c.samples = 160; c.use_denoising = True; c.denoiser = "OPENIMAGEDENOISE"
sc.render.film_transparent = True; sc.view_settings.view_transform = "Khronos PBR Neutral"; sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
def shot(name): sc.render.filepath = str(OUT/name); bpy.ops.render.render(write_still=True)

floor.hide_render = True; size = 220; frame(size, size, (0, 0, 0))
for name, colour in COLOURS.items(): b.inputs["Base Color"].default_value = (*srgb(colour), 1); shot(f"{name}.png")
# the shadow each height throws on the ground, at half size
floor.hide_render = False; cube.visible_camera = False; sw, sh = 1400, 900; frame(sw, sh, (0, 0, 0)); c.samples = 64; sc.render.resolution_percentage = 50
for z in range(HIGH): cube.location.z = z + .5; shot(f"shadow{z}.png")
I = R.inverted().to_3x3(); step = [[round(v, 4) for v in ((I @ Vector(e)).x*PX, -(I @ Vector(e)).y*PX)] for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
(OUT/"blocks.json").write_text(json.dumps({"step": step}))
print("DONE", step)
