"""Nightstand still life. Model dimensions in centimetres, one unit per cm."""

import os
from math import cos, pi, radians, sin
from pathlib import Path

import bpy
from mathutils import Vector

root = Path(__file__).resolve().parent
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.world = bpy.data.worlds.new("Twilight")
scene.world.color = (0.032, 0.048, 0.098)
scene.render.engine = "CYCLES"
draft = "DRAFT" in os.environ
scene.cycles.samples = 6 if draft else 96
scene.cycles.adaptive_threshold = 0.015
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 6
scene.render.resolution_x = 1200
scene.render.resolution_y = 800
scene.render.resolution_percentage = 60 if draft else 100
scene.render.image_settings.file_format = "JPEG"
scene.render.image_settings.quality = 94
scene.render.filepath = str(
    root / "draft.jpg" if draft else root.parent / "public/textures/three-things.jpg"
)
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"


def material(
    name, color, metal=0, rough=0.4, texture=None, scale=(1, 1, 1), grain=0, glow=0
):
    mat = bpy.data.materials.new(name)
    nodes = mat.node_tree.nodes
    link = mat.node_tree.links.new
    surface = nodes.get("Principled BSDF").inputs
    surface["Base Color"].default_value = (*color, 1)
    surface["Metallic"].default_value = metal
    surface["Roughness"].default_value = rough
    surface["Emission Color"].default_value = (*color, 1)
    surface["Emission Strength"].default_value = glow
    coords = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeVectorMath")
    mapping.operation = "MULTIPLY"
    mapping.inputs[1].default_value = scale
    link(coords.outputs["Generated" if glow else "Object"], mapping.inputs[0])

    def image(name, data=False):
        img = nodes.new("ShaderNodeTexImage")
        img.image = bpy.data.images.load(str(root / "maps" / name), check_existing=True)
        if data:
            img.image.colorspace_settings.name = "Non-Color"
        link(mapping.outputs[0], img.inputs["Vector"])
        return img.outputs[0]

    if glow and texture:
        surface["Specular IOR Level"].default_value = (
            0 if name == "Winter stars" else 0.13
        )
        link(image(texture), surface["Emission Color"])
    elif texture:
        tint = nodes.new("ShaderNodeMixRGB")
        tint.blend_type = "MULTIPLY"
        tint.inputs[0].default_value = 1
        tint.inputs[2].default_value = (*color, 1)
        link(image(texture + ".jpg"), tint.inputs[1])
        link(tint.outputs[0], surface["Base Color"])
        link(image(texture + "-r.jpg", True), surface["Roughness"])
        normal = nodes.new("ShaderNodeNormalMap")
        normal.space = "OBJECT"
        link(image(texture + "-n.jpg", True), normal.inputs["Color"])
        link(normal.outputs[0], surface["Normal"])
    if grain:
        noise = nodes.new("ShaderNodeTexNoise")
        link(mapping.outputs[0], noise.inputs[0])
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Distance"].default_value = grain
        if texture:
            link(normal.outputs[0], bump.inputs["Normal"])
        link(noise.outputs[0], bump.inputs["Height"])
        link(bump.outputs[0], surface["Normal"])
        ramp = nodes.new("ShaderNodeMapRange")
        ramp.inputs["To Min"].default_value = rough - 0.14
        ramp.inputs["To Max"].default_value = rough + 0.14
        link(noise.outputs[0], ramp.inputs[0])
        link(ramp.outputs[0], surface["Roughness"])
    return mat


walnut = material(
    "Smoked walnut", (0.41, 0.35, 0.34), texture="oak", scale=(0.009, 0.018, 1)
)
# Fine undulating pores over the larger wood grain.
nodes = walnut.node_tree.nodes
link = walnut.node_tree.links.new
pores = nodes.new("ShaderNodeTexNoise")
pores.inputs["Scale"].default_value = 860
pores.inputs["Distortion"].default_value = 0.26
link(nodes.get("Vector Math").outputs[0], pores.inputs[0])
bump = nodes.new("ShaderNodeBump")
bump.inputs["Distance"].default_value = 0.014
link(nodes.get("Normal Map").outputs[0], bump.inputs["Normal"])
link(pores.outputs[0], bump.inputs["Height"])
link(bump.outputs[0], nodes.get("Principled BSDF").inputs["Normal"])
linen = material(
    "Indigo linen", (0.041, 0.064, 0.098), texture="linen", scale=(0.039, 0.039, 1)
)
bronze = material(
    "Spun bronze", (0.21, 0.096, 0.037), 0.87, 0.32, scale=(0.4, 0.4, 12), grain=0.005
)
gold = material("Polished brass", (0.54, 0.29, 0.105), 0.87, 0.22)
alloy = material("Titanium", (0.23, 0.25, 0.29), 0.89, 0.23)
black = material(
    "Rubber", (0.009, 0.012, 0.015), rough=0.59, grain=0.012, scale=(6, 6, 6)
)
poly = material(
    "Graphite polymer", (0.083, 0.098, 0.102), rough=0.4, grain=0.008, scale=(8, 8, 8)
)
strap = material(
    "Woven elastic", (0.068, 0.091, 0.104), rough=0.76, grain=0.03, scale=(6, 6, 10)
)
glass = material("Sapphire", (0.002, 0.003, 0.006), 0.38, 0.13)
red = material("Red optic", (1, 0.0002, 0.0001), glow=1.65)
amber = material("Opal diffuser", (1, 0.245, 0.021), glow=5.5)
oled = material(
    "Red OLED", (0.004, 0.001, 0.001), rough=0.18, texture="night-mode.png", glow=2.4
)
sky = material("Winter stars", (0, 0, 0), texture="window.jpg", glow=0.78)


def finish(o, mat, bevel=0):
    o.data.materials.append(mat)
    if bevel:
        mod = o.modifiers.new("Soft edge", "BEVEL")
        mod.width = bevel
        mod.segments = 5
        mod.harden_normals = True
        o.modifiers.new("Weighted highlights", "WEIGHTED_NORMAL")
    for face in o.data.polygons:
        face.use_smooth = True
    return o


def mesh(name, points, faces, mat, bevel=0):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    return finish(obj, mat, bevel)


def box(pos, dims, mat, r=0.04):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    o = bpy.context.object
    for v in o.data.vertices:
        v.co = [a * b for a, b in zip(v.co, dims)]
    return finish(o, mat, r)


def cylinder(pos, r, h, mat, b=0.03, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=96, radius=r, depth=h, location=pos, rotation=rot
    )
    return finish(bpy.context.object, mat, b)


def ring(pos, r, w, mat, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_torus_add(
        location=pos,
        major_radius=r,
        minor_radius=w,
        major_segments=112,
        minor_segments=12,
        rotation=rot,
    )
    return finish(bpy.context.object, mat)


def tube(points, r, mat, closed=False):
    data = bpy.data.curves.new("Profile", "CURVE")
    data.dimensions = "3D"
    data.bevel_depth = r
    data.bevel_resolution = 4
    spline = data.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for pt, v in zip(spline.points, points):
        pt.co = (*v, 1)
    spline.use_cyclic_u = closed
    data.materials.append(mat)
    o = bpy.data.objects.new("Trim", data)
    scene.collection.objects.link(o)
    return o


def group(pos, yaw=0):
    bpy.ops.object.empty_add(location=pos, rotation=(0, 0, yaw))
    return bpy.context.object


def attach(parent, o):
    o.parent = parent
    return o


def light(pos, target, power, size, color, angle=None):
    bpy.ops.object.light_add(type="SPOT" if angle else "AREA", location=pos)
    o = bpy.context.object
    o.rotation_euler = (
        (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    )
    o.data.energy = power
    o.data.color = color
    if angle:
        o.data.spot_size = radians(angle)
        o.data.spot_blend = 0.8
        o.data.shadow_soft_size = size
    else:
        o.data.size = size
    return o


# Window, sill and folded cloth
box((0, -12, -1), (94, 52, 2), walnut, 0.18)
box((0, 14, 0.42), (80, 2, 0.84), black, 0.14)
box((0, 13.2, 0.76), (80, 0.46, 0.45), bronze)
for x in [-17, 14]:
    box((x, 14, 15), (1.65, 2, 30), poly, 0.12)
    box((x + 0.74, 13, 15), (0.22, 0.23, 30), alloy)
window = box((0, 17, 3), (63, 30, 0.02), sky, 0)
window.rotation_euler.x = pi / 2
cloth = group((-15, -6, 0), -0.26)
for i in range(2):
    attach(
        cloth,
        box((0, 0, 0.12 + i * 0.19), (24 - i * 0.4, 20 - i * 0.3, 0.23), linen, 0.11),
    )
    attach(
        cloth,
        tube(
            [
                (11.6 - i * 0.18, -9.8, 0.215 + i * 0.19),
                (11.6 - i * 0.18, 9.7, 0.215 + i * 0.19),
            ],
            0.034,
            strap,
        ),
    )

for j in range(114):
    y = -9.55 + j * 0.166
    attach(cloth, tube([(11.5, y, 0.435), (11.5, y + 0.105, 0.435)], 0.016, poly))
for j in range(3):
    attach(
        cloth,
        tube(
            [(11.19 + j * 0.06, -9.7, 0.42), (11.19 + j * 0.06, 9.7, 0.42)],
            0.022,
            strap,
        ),
    )
# Separate rounded-rectangle extrusions preserve the glass corners at sub-mm thickness.
phone = group((-10, -4, 0.46), -0.49)


def slab(z, w, h, t, r, mat, b=0.02):
    rim = []
    for k in range(4):
        for j in range(17):
            a = (k + j / 16) * pi / 2
            rim.append(
                (
                    (w / 2 - r) * (1 if k in (0, 3) else -1) + r * cos(a),
                    (h / 2 - r) * (1 if k < 2 else -1) + r * sin(a),
                )
            )
    n = len(rim)
    points = [(x, y, d) for d in [-t / 2, t / 2] for x, y in rim]
    faces = [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
    faces.extend([tuple(reversed(range(n))), tuple(range(n, n * 2))])
    o = mesh("Handset", points, faces, mat, b)
    o.location.z = z
    return attach(phone, o)


slab(0.42, 7.65, 15.85, 0.82, 1.31, alloy, 0.13)
slab(0.825, 7.56, 15.76, 0.12, 1.28, glass, 0.05)
slab(0.89, 7.18, 15.38, 0.025, 1.09, oled, 0.009)
island = slab(0.91, 2.27, 0.6, 0.028, 0.295, glass, 0.01)
island.location.y = 7.08
attach(phone, cylinder((0.78, 7.08, 0.93), 0.17, 0.015, poly, 0.005))
attach(phone, cylinder((0.78, 7.08, 0.94), 0.13, 0.015, glass, 0.005))
for y in (1.6, 3.2, 4.9):
    attach(phone, box((-3.84, y, 0.45), (0.13, 1.2, 0.25), alloy, 0.055))
for i in range(-6, 7):
    if abs(i) > 2:
        attach(
            phone,
            cylinder(
                (i * 0.4, -7.924, 0.41), 0.085, 0.04, black, 0.007, (pi / 2, 0, 0)
            ),
        )
attach(phone, box((0, -7.927, 0.41), (1.32, 0.035, 0.31), black, 0.016))
for x in (-3.94, 3.94):
    spill = attach(phone, light((x, 0, 0.84), (x, 0, 0), 52, 1, (1, 0.001, 0.0004)))
    spill.data.shape = "RECTANGLE"
    spill.data.size_y = 12

# Turned bronze gooseneck and flared, rolled cutoff hood.
lamp = group((-0.8, 2, 0), -0.32)


def turn(profile, mat):
    steps = 144
    pts = [
        (r * cos(i * 2 * pi / steps), r * sin(i * 2 * pi / steps), z)
        for r, z in profile
        for i in range(steps)
    ]
    faces = [
        (j + i, j + (i + 1) % steps, j + steps + (i + 1) % steps, j + steps + i)
        for j in range(0, len(pts) - steps, steps)
        for i in range(steps)
    ]
    attach(lamp, mesh("Spun shade", pts, faces, mat))


for z, r, h, mat in [
    (0.24, 4.9, 0.47, bronze),
    (0.51, 4.65, 0.1, gold),
    (0.65, 4.59, 0.22, bronze),
    (0.82, 4.15, 0.17, bronze),
]:
    attach(lamp, cylinder((0, 6.65, z), r * 0.83, h, mat, 0.07))
path = [(0, 7, 0.8), (0, 7, 11)] + [
    (0, 3.5 + 3.5 * cos(i * pi / 64), 11 + 3.5 * sin(i * pi / 64)) for i in range(65)
]
attach(lamp, tube(path, 0.42, bronze))
for z, r, h, mat in [
    (1.55, 0.78, 1.4, bronze),
    (2.23, 0.81, 0.15, gold),
    (2.55, 0.54, 0.5, bronze),
]:
    attach(lamp, cylinder((0, 7, z), r, h, mat))
turn(
    [
        (6.3, 7.7),
        (6.31, 7.97),
        (6.23, 8.1),
        (5.9, 8.18),
        (4.7, 8.53),
        (3.7, 8.99),
        (2.98, 9.49),
        (2.48, 10.04),
        (2.24, 10.51),
        (1.97, 10.67),
        (0.4, 10.67),
    ],
    bronze,
)
for z, r, w, mat in [
    (7.76, 6.3, 0.115, gold),
    (8, 6.27, 0.055, bronze),
    (10.59, 2, 0.09, gold),
    (11.64, 1.53, 0.08, gold),
    (11.92, 0.76, 0.07, gold),
]:
    attach(lamp, ring((0, 0, z), r, w, mat))
for z, r, h in [(11.12, 1.6, 1.04), (11.77, 1.4, 0.26), (12.04, 0.71, 0.4)]:
    attach(lamp, cylinder((0, 0, z), r, h, bronze, 0.09))
for i in range(36):
    a = i * pi / 18
    attach(
        lamp, cylinder((1.6 * cos(a), 1.6 * sin(a), 11.14), 0.04, 0.72, bronze, 0.018)
    )
turn(
    [
        (0.001, 3.19),
        (0.68, 3.27),
        (1.38, 3.52),
        (1.92, 3.94),
        (2.22, 4.55),
        (2.27, 5.2),
        (2, 8.2),
    ],
    amber,
)
for z, r in [(3.84, 1.91), (4.98, 2.36), (6.52, 2.37)]:
    attach(lamp, ring((0, 0, z), r, 0.072, bronze))
for i in range(6):
    a = i * pi / 3
    attach(
        lamp,
        tube(
            [
                (r * cos(a), r * sin(a), z)
                for r, z in [(1.85, 3.84), (2.36, 4.98), (2.41, 7.65), (2.41, 8.18)]
            ],
            0.055,
            bronze,
        ),
    )
# 2200 K pool. The diffuser is visible to the camera, the spot handles direct illumination.
for o in lamp.children:
    if o.active_material == amber:
        o.visible_diffuse = o.visible_glossy = False
pool = light((-0.8, 2, 3.14), (-0.8, 2, 0), 1160, 0.72, (1, 1, 1), 165)
pool.data.use_temperature = True
pool.data.temperature = 2200
pool.data.spot_blend = 0.42

# Elastic loop, woven edge tapes and stitched reflective chevrons.
head = group((8, -4, 0.02), -0.36)


def bandpoint(a, z, dr=0):
    return (
        (5.4 + dr) * sin(a),
        6.3 - (5.8 + dr) * cos(a),
        z + 0.14 * sin(a * 3) + 0.23,
    )


for z, h, m in [
    (1.68, 2.96, strap),
    (0.42, 0.11, gold),
    (2.94, 0.11, gold),
    (0.23, 0.14, black),
    (3.12, 0.14, black),
]:
    points = [
        bandpoint(i * pi / 120, v, 0.035 if m != strap else 0)
        for i in range(240)
        for v in [z - h / 2, z + h / 2]
    ]
    loop = attach(
        head,
        mesh(
            "Elastic",
            points,
            [(i, (i + 2) % 480, (i + 3) % 480, i + 1) for i in range(0, 480, 2)],
            m,
        ),
    )
    loop.modifiers.new("Thickness", "SOLIDIFY").thickness = 0.09 if m == strap else 0.16
for z in [0.48, 0.71, 2.71, 2.94]:
    attach(
        head,
        tube(
            [bandpoint(i * pi / 120, z, -0.14) for i in range(240)],
            0.039,
            bronze if z in [0.48, 2.94] else poly,
            True,
        ),
    )
# Raised warp and contrasting stitching on the inside of the band.
for row in range(18):
    z = 0.8 + row * 0.106
    attach(
        head,
        tube(
            [bandpoint(i * pi / 120, z, -0.135) for i in range(240)],
            0.035,
            strap if row % 2 else poly,
            True,
        ),
    )
for i in range(116):
    a = i * pi / 58
    for z in [0.66, 2.7]:
        attach(
            head,
            tube(
                [bandpoint(a, z, -0.16), bandpoint(a + 0.025, z, -0.16)], 0.025, alloy
            ),
        )
    for z in [0.66, 2.7]:
        attach(
            head,
            tube([bandpoint(a, z, 0.08), bandpoint(a + 0.025, z, 0.08)], 0.025, alloy),
        )
for i in range(4):
    a = 1.12 + i * 0.14
    attach(
        head,
        tube(
            [
                bandpoint(a, 0.97, 0.14),
                bandpoint(a + 0.064, 1.68, 0.14),
                bandpoint(a, 2.4, 0.14),
            ],
            0.07,
            alloy,
        ),
    )
attach(head, box((0, 0.35, 1.98), (8.62, 1.16, 3.93), black, 0.45))
for x in [-4.04, 4.04]:
    attach(head, box((x, 0.18, 2.08), (0.51, 1.54, 3.68), poly, 0.19))
    attach(head, cylinder((x, -0.45, 1.67), 0.76, 0.7, bronze, 0.1, (0, pi / 2, 0)))
body = attach(head, group((0, -0.93, 2.18)))
body.rotation_euler.x = radians(11)
for y, w, d, h, m, b in [
    (0, 7.94, 2.66, 3.91, poly, 0.68),
    (-0.92, 7.75, 1.01, 3.7, black, 0.42),
    (-1.33, 7.31, 0.53, 3.31, poly, 0.24),
]:
    attach(body, box((0, y, 0), (w, d, h), m, b))
for x in [-2.93, -2.72, -2.51, -2.30, 2.43, 2.64, 2.85, 3.06]:
    attach(body, box((x, -0.17, 1.95), (0.115, 1.22, 0.1), black, 0.045))
attach(body, box((-0.68, -0.1, 2), (2.41, 1.21, 0.3), black, 0.14))
attach(body, ring((-0.68, -0.1, 2.16), 0.33, 0.035, alloy))
attach(body, box((-0.68, 0.18, 2.17), (0.08, 0.36, 0.074), alloy, 0.02))
front = (pi / 2, 0, 0)
for x, r, m in [(-1.29, 1.52, red), (1.95, 1.03, glass)]:
    for y, f, d, mat in [
        (-1.6, 1, 0.41, black),
        (-1.83, 0.91, 0.19, alloy),
        (-1.94, 0.81, 0.15, glass),
        (-2.03, 0.68, 0.1, m),
    ]:
        attach(body, cylinder((x, y, 0), r * f, d, mat, 0.04, front))
    for i in range(1, 9):
        attach(
            body,
            ring(
                (x, -2.087, 0), r * i * 0.083, 0.018, bronze if i == 8 else glass, front
            ),
        )
    for i in range(32):
        a = i * pi / 16
        attach(
            body,
            cylinder(
                (x + r * 0.972 * cos(a), -1.71, r * 0.972 * sin(a)),
                0.052,
                0.22,
                poly,
                0.015,
                front,
            ),
        )
    if m == red:
        attach(
            body,
            cylinder(
                (x, -2.14, 0),
                0.36,
                0.06,
                material("LED core", (1, 0.016, 0.002), glow=7),
                0.03,
                front,
            ),
        )
    if m == glass:
        attach(body, cylinder((x, -2.09, 0), 0.21, 0.04, gold, 0.01, front))
attach(
    head, light((-1.3, -3.14, 1.67), (-1.3, -7, 0), 260, 0.42, (1, 0.002, 0.0005), 58)
)
# Broad cool window light and warm grazing highlights on the turned metal.
light((-13, 10, 21), (0, 0, 1), 7600, 17, (0.42, 0.65, 1))
light((18, 5, 16), (3, 0, 3), 4600, 10, (0.55, 0.74, 1))
light((-16, -16, 16), (0, 0, 5), 4100, 13, (1, 0.69, 0.43))
bpy.ops.object.camera_add(location=(0, -59, 28))
cam = scene.camera = bpy.context.object
focus = Vector((0, 0, 4.8))
cam.rotation_euler = (focus - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 52
cam.data.dof.use_dof = True
cam.data.dof.focus_distance = (focus - cam.location).length - 1.7
cam.data.dof.aperture_fstop = 0.074
# Optical bloom confined to the three practical lights.
tree = bpy.data.node_groups.new("Lens", "CompositorNodeTree")
scene.compositor_effects.new("Lens").node_group = tree
tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
layers = tree.nodes.new("CompositorNodeRLayers")
glare = tree.nodes.new("CompositorNodeGlare")
glare.inputs["Type"].default_value = "Fog Glow"
glare.inputs["Quality"].default_value = "High"
glare.inputs["Threshold"].default_value = 0.72
glare.inputs["Strength"].default_value = 0.47
glare.inputs["Size"].default_value = 0.45
out = tree.nodes.new("NodeGroupOutput")
tree.links.new(layers.outputs["Image"], glare.inputs["Image"])
tree.links.new(glare.outputs["Image"], out.inputs[0])
bpy.ops.render.render(write_still=True)
