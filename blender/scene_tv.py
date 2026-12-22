"""Blender 5.3: blender -b -t 6 --python-exit-code 1 -P blender/scene_tv.py

The supplied maps are offline-ready. To recreate them use python3 scene_tv.py
--maps with NumPy and Pillow. Source photography and scans are Poly Haven CC0
(https://polyhaven.com/a/<asset>), including Greg Zaal's The Sky Is On Fire.
"""

import json
import os
import random
import struct
import subprocess
import sys
from math import cos, pi, sin
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MAPS = ROOT / "maps_tv"
PUBLIC = ROOT.parent / "public"
MODEL = PUBLIC / "models/tv.glb"
SHOT = ROOT / "render-tv.png"
THUMB = PUBLIC / "textures/thumb-tv.jpg"
PYTHON = os.getenv("TV_PYTHON", "/usr/bin/python3")

# Asset, sRGB dye target, albedo contrast, mean roughness, normal relief.
SCANS = {
    "Oak": ("wood_floor", (144, 103, 73), 0.92, 0.43, 0.91),
    "Walnut": ("american_walnut_veneer", (133, 80, 47), 1.65, 0.39, 0.80),
    "Slate": ("poly_wool_herringbone", (73, 79, 84), 0.94, 0.89, 0.79),
    "Flax": ("rough_linen", (186, 171, 146), 0.72, 0.83, 0.72),
    "Boucle": ("wool_boucle", (162, 145, 121), 0.42, 0.92, 0.82),
    "Lime": ("white_plaster_02", (157, 153, 146), 0.28, 0.90, 0.31),
}


def make_maps():
    import hashlib
    import io

    import numpy as np
    from PIL import Image

    def get(url):
        return subprocess.check_output(["curl", "-fsSL", "--retry", "2", url])

    def records(asset):
        return json.loads(get("https://api.polyhaven.com/files/" + asset))

    def read(asset, entry):
        path = MAPS / asset
        raw = path.read_bytes() if path.exists() else get(entry["url"])
        if len(raw) != entry["size"] or hashlib.md5(raw).hexdigest() != entry["md5"]:
            raise ValueError("Corrupt download " + asset)
        return np.asarray(Image.open(io.BytesIO(raw)), dtype="f")

    def save(asset, arr, quality):
        Image.fromarray(np.clip(arr + 0.5, 0, 255).astype("uint8")).save(
            MAPS / (asset + ".jpg"), quality=quality, subsampling=0, optimize=True
        )

    MAPS.mkdir(exist_ok=True)
    for name, (asset, color, contrast, rough, strength) in SCANS.items():
        info = records(asset)

        def channel(key, asset=asset, info=info):
            return read(asset + "_" + key + ".jpg", info[key]["1k"]["jpg"])

        albedo = channel("Diffuse")
        diff = albedo - albedo.mean((0, 1))
        if name == "Boucle":
            diff = diff.mean(2, keepdims=True)
        save(name, color + contrast * diff, 75)
        normal = channel("nor_gl") / 127.5 - 1
        normal[:, :, :2] *= strength
        normal /= np.maximum(0.01, np.linalg.norm(normal, axis=2, keepdims=True))
        save(name + "-n", 127.5 * (1 + normal), 77)
        roughness = channel("Rough")
        r = rough * 255 + 0.48 * (roughness - roughness.mean())
        save(name + "-r", r, 64)
    name = "the_sky_is_on_fire"
    sky = read(name + ".jpg", records(name)["tonemapped"])
    # Rectilinear projection through a 74 degree virtual lens. The horizon
    # stays straight, with golden highlights above cool blue-black surf.
    x, y = np.meshgrid(np.linspace(-0.76, 0.76, 1280), np.linspace(-0.544, 0.311, 720))
    theta = np.arctan(x)
    phi = np.arctan2(y, np.sqrt(1 + x * x))
    u = ((0.621 + theta / (2 * pi)) * sky.shape[1]).astype(int)
    v = ((0.5 + phi / pi) * sky.shape[0]).astype(int)
    frame = sky[v, u] / 255
    luma = frame.mean(2, keepdims=True)
    frame = (frame - luma) * 1.24 + luma
    frame = (frame - 0.41) * 1.24 + 0.34
    frame += np.array([-0.074, 0.015, 0.074]) * (1 - luma) ** 1.3
    frame *= (1 - 0.23 * (x * x + y * y))[:, :, None]
    save("Atlantic", frame * 255, 89)
    # Light spill and penumbrae for the raster viewer. Cycles traces its own.
    y, x = np.mgrid[-1:1:256j, -1:1:384j]
    for name, sx, sy, feather in [
        ("Bounce", 0.74, 0.62, 3.4),
        ("Shade", 0.63, 0.34, 2.86),
        ("Foot", 0.09, 0.09, 1.06),
    ]:
        d = np.hypot(np.maximum(0, abs(x) - sx), np.maximum(0, abs(y) - sy))
        mask = 255 * np.maximum(0, 1 - d * feather) ** 2
        if name == "Bounce":
            mask *= 0.039
        rgba = np.zeros((256, 384, 4), dtype="uint8")
        rgba[:, :, 3] = np.minimum(mask, 179)
        Image.fromarray(rgba).save(MAPS / (name + ".png"))


def poster():
    import numpy as np
    from PIL import Image, ImageFilter

    image = Image.open(SHOT).convert("RGBA")
    w, h = image.size
    assert image.getchannel("A").getextrema()[0] < 50
    dust = np.array(Image.open(PUBLIC / "textures/dust.webp").convert("RGB"))
    x, y = np.meshgrid(np.linspace(-1, 1, w), np.linspace(1, -1, h))
    altitude = 0.155 + y * 0.34
    lon = 0.5 + 0.34 * x
    sky = (
        dust[
            np.clip(((0.84 - altitude) * len(dust)).astype(int), 0, len(dust) - 1),
            (lon * dust.shape[1]).astype(int),
        ]
        * 1.06
    )
    sky += [5, 12, 30] + np.exp(-abs(altitude[:, :, None]) * 6) * [34, 51, 72]
    rng = np.random.default_rng(43)
    for count, power in [(7800, 89), (1320, 210), (164, 256)]:
        j, i = rng.integers(0, h, count), rng.integers(0, w, count)
        sky[j, i] += rng.uniform(0.2, 1, (count, 1)) * power * np.array([0.88, 0.94, 1])

    def byte(arr):
        return np.clip(arr, 0, 255).astype("uint8")

    sky = Image.fromarray(byte(sky)).convert("RGBA")
    frame = Image.alpha_composite(sky, image).convert("RGB")
    bloom = frame.point(lambda value: max(0, value - 162))
    out = np.asarray(frame, dtype="f")
    for radius, gain in [(5, 0.19), (28, 0.29)]:
        out += gain * np.array(bloom.filter(ImageFilter.GaussianBlur(radius)))
    out *= (1 - 0.12 * (x * x + y * y))[:, :, None]
    Image.fromarray(byte(out)).resize((960, 540), Image.Resampling.LANCZOS).save(
        THUMB, quality=96, subsampling=0, optimize=True
    )


def verify():
    data = MODEL.read_bytes()
    magic, version, length, size, tag = struct.unpack_from("<4sIII4s", data)
    assert (magic, version, length, tag) == (b"glTF", 2, len(data), b"JSON")
    gltf = json.loads(data[20 : 20 + size])
    nodes = {o["name"]: o for o in gltf["nodes"]}
    assert {
        "View",
        "Pane",
        "FIXTURE_PRIMARY",
        "FIXTURE_ALT",
        "EMISSIVE_SOURCE",
        "DIFFUSE_COVER",
    } <= nodes.keys()
    assert len(gltf["cameras"]) == 1 and len(nodes["View"]["extras"]["focus"]) == 3
    assert all("TEXCOORD_0" in p["attributes"] for m in gltf["meshes"] for p in m["primitives"])
    assert all("bufferView" in i for i in gltf["images"])
    assert any("emissiveTexture" in m for m in gltf["materials"])
    assert (
        sum(
            "normalTexture" in m and "metallicRoughnessTexture" in m["pbrMetallicRoughness"]
            for m in gltf["materials"]
        )
        >= 6
    )
    assert 1_500_000 <= len(data) <= 4_500_000
    print("Verified TV:", len(data), "bytes,", len(nodes), "nodes,", len(gltf["images"]), "images")


if "--maps" in sys.argv:
    make_maps()
    sys.exit()
if "--poster" in sys.argv:
    poster()
    sys.exit()
if "--verify" in sys.argv:
    verify()
    sys.exit()

import bmesh
import bpy
from mathutils import Matrix
from mathutils import Vector as V

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
materials = {}
tile = {
    "Oak": 1.7,
    "Walnut": 1.36,
    "Flax": 0.42,
    "Slate": 0.39,
    "Boucle": 0.79,
    "Lime": 2.9,
    "Speaker": 0.17,
}


def material(name, color=(0.01, 0.012, 0.014), rough=0.55, metal=0, scan=None, emission=None, power=1):
    m = bpy.data.materials.new(name)
    tree = m.node_tree
    bsdf = tree.nodes.get("Principled BSDF")
    link = tree.links.new
    inputs = bsdf.inputs
    inputs["Base Color"].default_value = (*color, 1)
    inputs["Roughness"].default_value = rough
    inputs["Metallic"].default_value = metal

    def tex(asset, linear=False):
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(str(MAPS / (asset + ".jpg")), check_existing=True)
        if linear:
            node.image.colorspace_settings.name = "Non-Color"
        return node.outputs[0]

    if scan:
        link(tex(scan), inputs["Base Color"])
        normal = tree.nodes.new("ShaderNodeNormalMap")
        link(tex(scan + "-n", True), normal.inputs["Color"])
        link(normal.outputs[0], inputs["Normal"])
        link(tex(scan + "-r", True), inputs["Roughness"])
    if name in ("Speaker", "Slate", "Flax", "Boucle", "Piping", "Sienna"):
        inputs["Specular IOR Level"].default_value = 0.17
    if name == "Speaker":
        normal = tree.nodes.new("ShaderNodeNormalMap")
        link(tex("Flax-n", True), normal.inputs["Color"])
        link(normal.outputs[0], inputs["Normal"])
    if name in ("OLED", "Walnut"):
        inputs["Specular IOR Level"].default_value = 0.07 if name == "OLED" else 0.27
    if name in ("Bounce", "Shade", "Foot"):
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(str(MAPS / (name + ".png")))
        link(node.outputs["Alpha"], inputs["Alpha"])
        m.surface_render_method = "BLENDED"
        inputs["Specular IOR Level"].default_value = 0
    if emission:
        if isinstance(emission, str):
            link(tex(emission), inputs["Emission Color"])
        else:
            inputs["Emission Color"].default_value = (*emission, 1)
        inputs["Emission Strength"].default_value = power
    materials[name] = m


for s in SCANS:
    material(s, scan=s)
material("Bronze", (0.52, 0.273, 0.106), 0.32, 0.76)
material("Iron", (0.031, 0.035, 0.038), 0.37, 0.67)
material("Anodized", (0.07, 0.075, 0.084), 0.31, 0.83)
material("Shadow", (0.009, 0.0065, 0.004), 0.77)
material("Speaker", (0.013, 0.014, 0.015), 0.88)
material("glass", (0.012, 0.025, 0.048), 0.16, 0.3)
material("frost", (0.61, 0.63, 0.65), 0.69)
material("OLED", (0.001, 0.001, 0.001), 0.245, 0.08, emission="Atlantic", power=1.72)
material("Bias", (0.035,) * 3, 0.43, emission=(0.32, 0.52, 1), power=2.6)
material("Casing", (0.33, 0.284, 0.22), 0.53)
material("Sienna", (0.32, 0.085, 0.032), 0.93)
material("Piping", (0.051, 0.056, 0.059), 0.91)
material("Pages", (0.59, 0.51, 0.415), 0.87)
material("Indigo", (0.023, 0.047, 0.072), 0.75)
material("Clay", (0.43, 0.205, 0.123), 0.55)
material("Porcelain", (0.65, 0.53, 0.38), 0.34)
material("Celadon", (0.051, 0.127, 0.141), 0.26)
material("Bounce", (0, 0, 0), 1, emission=(0.4, 0.6, 1))
material("Shade", (0, 0, 0), 1)
material("Foot", (0, 0, 0), 1)
material("Bark", (0.086, 0.046, 0.019), 0.87)
material("Olive", (0.051, 0.089, 0.027), 0.55)
material("Sage", (0.103, 0.166, 0.084), 0.64)


def obj(name, data=None, parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    return ob


def mesh(
    mat,
    verts,
    faces,
    *,
    name=None,
    parent=None,
    uv=None,
    smooth=False,
    bevel=0,
    vertical=False,
    segments=2,
):
    data = bpy.data.meshes.new(name or mat)
    data.from_pydata(verts, [], faces)
    if bevel:
        bm = bmesh.new()
        bm.from_mesh(data)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segments, affect="EDGES")
        bm.to_mesh(data)
        bm.free()
    data.update()
    layer = data.uv_layers.new()
    for f in data.polygons:
        f.use_smooth = smooth
        axis = max(range(3), key=lambda i: abs(f.normal[i]))
        for idx in f.loop_indices:
            k = data.loops[idx].vertex_index
            p = data.vertices[k].co / tile.get(mat, 1)
            u, v = p[axis == 0], p[1 if axis == 2 else 2]
            layer.data[idx].uv = uv[k] if uv else ((v, -u) if vertical else (u, v))
    data.materials.append(materials[mat])
    return obj(name or mat, data, parent)


def box(mat, pos, size, b=0, **kw):
    pts = [
        (pos[0] + x * size[0] / 2, pos[1] + y * size[1] / 2, pos[2] + z * size[2] / 2)
        for z in (-1, 1)
        for x, y in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    ]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7)] + [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)]
    return mesh(mat, pts, faces, bevel=b, **kw)


def panel(mat, name, x, y, z, w, h, parent=None):
    uv = [(0, 0), (1, 0), (1, 1), (0, 1)]
    return mesh(
        mat,
        [(x + (u - 0.5) * w, y, z + (v - 0.5) * h) for u, v in uv],
        [(0, 1, 2, 3)],
        uv=uv,
        name=name,
        parent=parent,
    )


def lattice(n, m):
    return [
        (k, k + 1, k + n + 2, k + n + 1) for j in range(m) for k in range(j * (n + 1), j * (n + 1) + n)
    ]


def path(mat, points, radii, n=8, closed=False, name=None):
    points = list(map(V, points))
    verts, faces = [], []
    end = len(points)
    for i, p in enumerate(points):
        low = points[i - 1] if i or closed else p
        high = points[(i + 1) % end] if i + 1 < end or closed else p
        t = (high - low).normalized()
        if i == 0:
            ref = V((0, 0, 1)) if abs(t.z) < 0.96 else V((1, 0, 0))
        ref = (ref - t * ref.dot(t)).normalized()
        side = t.cross(ref)
        for j in range(n):
            a = 2 * pi * j / n
            verts.append(p + radii[i] * (ref * cos(a) + side * sin(a)))
            if closed or i < end - 1:
                k, l = i * n + j, i * n + (j + 1) % n
                faces.append((k, l, (l + n) % (end * n), (k + n) % (end * n)))
    if not closed:
        faces += [tuple(reversed(range(n))), tuple(range((end - 1) * n, end * n))]
    return mesh(mat, verts, faces, smooth=True, name=name)


def rod(mat, start, end, r, r2=None, n=10):
    return path(mat, [start, end], [r, r2 or r], n)


def turn(mat, pos, profile, n=40, name=None):
    # Profile runs from the base up the outside and down the inside.
    verts = [
        V(pos) + V((r * cos(2 * pi * i / n), r * sin(2 * pi * i / n), z))
        for r, z in profile
        for i in range(n)
    ]
    faces = []
    for j in range(len(profile) - 1):
        for i in range(n):
            a = j * n + i
            b = j * n + (i + 1) % n
            faces.append((a, b, b + n, a + n))
    faces += [tuple(reversed(range(n))), tuple(range(len(verts) - n, len(verts)))]
    ob = mesh(mat, verts, faces, smooth=True, name=name)
    for f in ob.data.polygons:
        if abs(f.normal.z) > 0.999:
            f.use_smooth = False
    return ob


# Plaster returns, inset walnut casing, continuous sill and divided lights.
cx, wall = -1.82, 2.002
box("Oak", (0, -3, -0.065), (14, 10.5, 0.13), name="Oiled oak floorboards", vertical=True)
box("Lime", (0, -3, 3.39), (14, 10.5, 0.18))
for s in (-1, 1):
    edge = cx + 1.15 * s
    box("Lime", ((edge + 7 * s) / 2, wall + 0.13, 1.65), (abs(7 * s - edge), 0.26, 3.30))
    box("Walnut", (edge, 2.051, 1.58), (0.087, 0.228, 2.34), 0.005, vertical=True)
    box("Walnut", (edge - s * 0.048, 2.071, 1.58), (0.026, 0.086, 2.25), 0.004, vertical=True)
    box("Walnut", (cx + s * 0.405, 2.068, 1.58), (0.045, 0.092, 2.26), 0.004, vertical=True)
    box("Walnut", (cx + s * 0.405, 2.018, 1.58), (0.027, 0.012, 2.26), 0.002, vertical=True)
box("Lime", (cx, wall + 0.13, 0.21), (2.30, 0.26, 0.42))
box("Lime", (cx, wall + 0.13, 3.02), (2.30, 0.26, 0.56))
box("Walnut", (cx, 2.01, 0.427), (2.46, 0.33, 0.059), 0.008)
box("Walnut", (cx, 2.04, 2.735), (2.38, 0.21, 0.065), 0.005)
for a, b in [(-1.089, -0.4275), (-0.3825, 0.3825), (0.4275, 1.089)]:
    box("Walnut", (cx + (a + b) / 2, 2.068, 2.062), (b - a, 0.092, 0.05), 0.004)
pane = panel("glass", "Pane", cx, 2.118, 1.58, 2.26, 2.29)
pane.hide_render = True
for z, h, d in [(0.063, 0.126, 0.038), (0.129, 0.012, 0.031), (3.25, 0.10, 0.043)]:
    box("Casing", (0, wall - d / 2, z), (14, d, h), 0.003)
rod("Iron", (cx - 1.645, 1.732, 2.952), (cx + 1.645, 1.732, 2.952), 0.017, n=16)
for side in (-1, 1):
    x = cx + side * 1.566
    rod("Bronze", (x, 1.735, 2.952), (x, 2.006, 2.952), 0.013)
    rod("Bronze", (x, 1.974, 2.952), (x, 2.002, 2.952), 0.042, n=16)
    rod("Bronze", (x + 0.06 * side, 1.732, 2.952), (x + 0.096 * side, 1.732, 2.952), 0.026, n=16)
    verts, uv = [], []
    n, m = 60, 13
    for j in range(m + 1):
        for i in range(n + 1):
            u, v = i / n, j / m
            phase = 12 * pi * u + 0.34 * (1 - v) * sin(9 * u + 3 * v)
            px = cx + side * (1.225 + 0.025 * sin(pi * v)) + (u - 0.5) * (0.631 - 0.116 * v)
            py = (
                1.732
                + (0.055 + 0.014 * (1 - v)) * sin(phase)
                + 0.009 * sin(phase * 2 + 0.4)
                + 0.01 * (1 - v) * cos(9 * u)
            )
            verts.append((px, py, 0.042 + v * 2.866 + 0.014 * cos(phase + 0.8) * (1 - v)))
            uv.append((2.47 * u, v * 6.84))
    curtain = mesh("Flax", verts, lattice(n, m), smooth=True, uv=uv, name="Ripple-fold linen")
    # Broad occlusion in each pleat for the unshadowed hemisphere lighting.
    ao = curtain.data.color_attributes.new(name="Fold", type="BYTE_COLOR", domain="POINT")
    for i, pt in enumerate(verts):
        value = 0.69 - 0.28 * sin((pt[1] - 1.732) * 22)
        ao.data[i].color = (value, value, value, 1)
    for j in range(7):
        x = cx + side * 1.225 + (j / 6 - 0.5) * 0.515
        loop = [(x, 1.732 + 0.026 * cos(a * pi / 6), 2.942 + 0.033 * sin(a * pi / 6)) for a in range(12)]
        path("Bronze", loop, [0.0038] * 12, 5, True)
        box("Bronze", (x, 1.732, 2.911), (0.012, 0.009, 0.019))

# Common OLED + two rear hardware profiles. The screen sits right on the
# viewer's light origin. No shadow-casting glass in front of the emitter.
X = 1.24
primary, cinema = obj("FIXTURE_PRIMARY"), obj("FIXTURE_ALT")
box("Iron", (X, 1.986, 1.58), (0.778, 0.032, 0.43), 0.008, name="VESA rail")
box("Shadow", (X, 1.963, 1.58), (1.49, 0.014, 0.72), 0.011)
box("Anodized", (X, 1.937, 1.58), (2.354, 0.022, 1.334), 0.005, name="OLED perimeter")
box("Shadow", (X, 1.924, 1.58), (2.347, 0.002, 1.326), 0.0008)
panel("OLED", "EMISSIVE_SOURCE", X, 1.92, 1.58, 2.32, 1.305)
panel("frost", "DIFFUSE_COVER", X, 1.916, 1.58, 2.32, 1.305).hide_render = True
for mat, parent in [("Bias", primary), ("Shadow", cinema)]:
    box(
        mat,
        (X, 1.953, 1.58),
        (2.316, 0.01, 1.295),
        0.004,
        parent=parent,
        name="EMISSIVE_SOURCE_Bias" if parent == primary else "Cinema baffle",
    )
box("Iron", (X, 1.931, 0.908), (0.083, 0.018, 0.013), 0.002)

panel("Bounce", "EMISSIVE_SOURCE_Halo", X, 1.997, 1.58, 3.08, 2.02, primary).hide_render = True


def contact(x, y, z, w, d, mat="Shade"):
    uv = [(0, 0), (1, 0), (1, 1), (0, 1)]
    mesh(
        mat,
        [(x + (u - 0.5) * w, y + (v - 0.5) * d, z) for u, v in uv],
        [(0, 1, 2, 3)],
        uv=uv,
        name="Penumbra",
    ).hide_render = True


contact(X, 1.68, 0.003, 3.57, 1.46)
contact(X, 1.63, 0.634, 1.67, 0.41)
contact(2.35, 1.665, 0.634, 0.45, 0.54)
contact(0.305, -0.314, 0.429, 0.45, 0.52)
contact(1.01, -1.664, 0.024, 3.32, 2.1)

# Four tambour doors and a shadow reveal behind the individual staves.
box("Walnut", (X, 1.708, 0.611), (2.92, 0.526, 0.042), 0.008)
box("Walnut", (X, 1.708, 0.171), (2.92, 0.526, 0.042), 0.008)
box("Shadow", (X, 1.734, 0.391), (2.872, 0.424, 0.398), 0.004)
for s in (-1, 1):
    box("Walnut", (X + s * 1.441, 1.708, 0.391), (0.038, 0.517, 0.398), 0.004, vertical=True)
    for y in [1.544, 1.896]:
        foot = (X + s * 1.32, y, 0.009)
        rod("Iron", foot, (X + s * 1.27, y, 0.15), 0.014, 0.025)
        rod("Bronze", (foot[0], y, 0), (foot[0], y, 0.021), 0.016)
for j in range(4):
    for i in range(16):
        x = X + (j - 1.5) * 0.711 + (i - 7.5) * 0.0436
        box("Walnut", (x, 1.488, 0.39), (0.034, 0.068, 0.383), 0.0038, vertical=True, segments=1)
box("Iron", (X, 1.631, 0.638), (1.214, 0.096, 0.012), 0.005)
box("Speaker", (X, 1.631, 0.687), (1.39, 0.147, 0.086), 0.025, segments=5, name="Acoustic grille")
box("Bronze", (X, 1.5566, 0.684), (0.044, 0.002, 0.009))
for i in range(4):
    box("Iron", (X - 0.045 + 0.03 * i, 1.627, 0.7306), (0.013, 0.012, 0.0015))


def books(x, y, z, count):
    for i, (cover, w, d, h, angle) in enumerate(
        [
            ("Indigo", 0.36, 0.26, 0.047, 0.08),
            ("Clay", 0.314, 0.24, 0.038, -0.09),
            ("Pages", 0.332, 0.211, 0.032, 0.017),
        ][:count]
    ):
        group = obj("Linen-bound monograph")
        group.location = (x + i * 0.006, y, z)
        group.rotation_euler.z = angle
        box("Pages", (0, 0.002, h / 2), (w - 0.012, d - 0.011, h - 0.008), 0.002, parent=group)
        for k in (0.002, h - 0.002):
            box(cover, (0, 0, k), (w, d, 0.004), 0.001, parent=group)
        box(cover, (0, -d / 2 + 0.003, h / 2), (w, 0.006, h - 0.002), 0.002, parent=group)
        for a in [-0.41, -0.37, 0.405]:
            box("Bronze", (a * w, -d / 2 - 0.00025, h / 2), (0.003, 0.0006, h * 0.7), parent=group)
        z += h


books(2.354, 1.665, 0.632, 3)
turn(
    "Porcelain",
    (-0.023, 1.717, 0.632),
    [
        (0.073, 0),
        (0.081, 0.009),
        (0.112, 0.074),
        (0.116, 0.127),
        (0.103, 0.169),
        (0.082, 0.196),
        (0.043, 0.226),
        (0.038, 0.23),
        (0.038, 0.251),
        (0.031, 0.251),
        (0.03, 0.237),
        (0.074, 0.188),
        (0.101, 0.12),
        (0.067, 0.02),
    ],
)
turn(
    "Celadon",
    (0.196, 1.588, 0.632),
    [
        (0.046, 0),
        (0.047, 0.01),
        (0.068, 0.021),
        (0.097, 0.058),
        (0.102, 0.081),
        (0.095, 0.081),
        (0.087, 0.057),
        (0.063, 0.032),
        (0.038, 0.022),
    ],
)

# Loop-pile rug, bound edge and inlaid double stripe.
box("Boucle", (0.48, -0.645, 0.011), (4.23, 3.51, 0.022), 0.009)
for s in (-1, 1):
    for inset, w in [(0.026, 0.017), (0.098, 0.029), (0.15, 0.009)]:
        box("Piping", (0.48, -0.645 + s * (1.755 - inset), 0.0224), (4.23 - inset * 2, w, 0.001))
        box("Piping", (0.48 + s * (2.115 - inset), -0.645, 0.0224), (w, 3.51 - inset * 2, 0.001))
for i in range(3):
    a = 2 * pi * i / 3
    rod(
        "Iron",
        (0.19 + 0.4 * cos(a), -0.38 + 0.4 * sin(a), 0.022),
        (0.19 + 0.3 * cos(a), -0.38 + 0.3 * sin(a), 0.384),
        0.017,
        0.031,
    )
turn(
    "Walnut",
    (0.19, -0.38, 0.377),
    [(0.47, 0), (0.538, 0.022), (0.54, 0.028), (0.54, 0.044), (0.535, 0.05)],
    64,
)
books(0.305, -0.314, 0.427, 2)
turn(
    "Clay",
    (-0.158, -0.408, 0.427),
    [(0.04, 0), (0.049, 0.009), (0.054, 0.092), (0.049, 0.093), (0.045, 0.02)],
)
turn("Shadow", (-0.158, -0.408, 0.5), [(0.049, 0), (0.049, 0.002)])


# Upholstery cut as rounded foam cores with gently crowned panels. Piping
# follows the same deformation as the cloth, including its small puckers.
def pad(pos, size, r, mat="Slate", tilt=0, turn_z=0, crown=0.019, seams=True, seat=False):
    half = V(size) / 2
    if seat:
        half.y, half.z = half.z, half.y
    rotation = Matrix.Rotation(turn_z, 3, "Z") @ Matrix.Rotation(tilt + pi / 2 * seat, 3, "X")

    def point(p):
        inner = V([max(-h + r, min(h - r, q)) for h, q in zip(half, p)])
        normal = (V(p) - inner).normalized()
        x, y, z = (p[i] / half[i] for i in range(3))
        a, b, c = 1 - x * x, 1 - y * y, 1 - z * z
        pillow = normal.y**2 * a * c + normal.x**2 * b * c + normal.z**2 * a * b
        tuck = 0.0027 * sin(x * 19 + pos[0] * 33 + z * 2) * cos(16 * z + 4 * y) * abs(x * z) ** 2
        return V(pos) + rotation @ (inner + normal * (r + crown * pillow + tuck))

    verts, faces, lookup = [], [], {}
    cuts = []
    for h, n in zip(half, (11, 4, 8)):
        cuts.append(
            [-h, -h + r * 0.43] + [(2 * i / n - 1) * (h - r) for i in range(n + 1)] + [h - r * 0.43, h]
        )
    for axis in range(3):
        a, b = (axis + 1) % 3, (axis + 2) % 3
        for sign in [-1, 1]:
            indices = []
            for v in cuts[b]:
                for u in cuts[a]:
                    p = [0, 0, 0]
                    p[axis], p[a], p[b] = half[axis] * sign, u, v
                    key = tuple(p)
                    if key not in lookup:
                        lookup[key] = len(verts)
                        verts.append(point(p))
                    indices.append(lookup[key])
            for f in lattice(len(cuts[a]) - 1, len(cuts[b]) - 1):
                faces.append(tuple(indices[i] for i in (f if sign == 1 else f[::-1])))
    mesh(mat, verts, faces, smooth=True, name="Fitted upholstery")
    if seams:
        for sign in (-1, 1):
            line = []
            for side in range(4):
                h, k = half.x, half.z
                for t in range(14):
                    a = t / 14 * 2 - 1
                    x, z = [(a * h, -k), (h, a * k), (-a * h, k), (-h, -a * k)][side]
                    line.append(point((x, sign * (half.y - 0.67 * r), z)))
            path("Piping" if mat == "Slate" else mat, line, [0.0038] * len(line), 5, True)


for side in (-1, 1):
    for y in [-2.05, -1.31]:
        rod("Iron", (1.01 + side * 1.305, y, 0.022), (1.01 + side * 1.305, y, 0.135), 0.024, 0.03)
box("Slate", (1.01, -1.69, 0.213), (2.908, 1.024, 0.161), 0.046, segments=4)
pad((1.01, -2.115, 0.479), (2.604, 0.177, 0.506), 0.04, crown=0.004, seams=False)
for side in (-1, 1):
    pad((1.01 + side * 1.371, -1.704, 0.474), (0.18, 1.011, 0.406), 0.039, crown=0.006, seams=False)
    pad((1.01 + side * 0.639, -1.606, 0.378), (1.263, 0.845, 0.176), 0.046, crown=0.011, seat=True)
    pad((1.01 + side * 0.639, -1.945, 0.702), (1.261, 0.223, 0.554), 0.058, tilt=0.137, crown=0.026)
pad((0.012, -1.679, 0.632), (0.466, 0.154, 0.449), 0.073, "Sienna", tilt=0.28, turn_z=-0.43, crown=0.047)
pad((1.98, -1.681, 0.633), (0.46, 0.152, 0.431), 0.065, "Flax", tilt=0.245, turn_z=0.52, crown=0.034)

# A potted olive with alternating sprays and curved, folded blades.
rng = random.Random(74)
plant = V((3.315, 1.36, 0))
turn(
    "Casing",
    plant,
    [
        (0.172, 0),
        (0.18, 0.013),
        (0.23, 0.419),
        (0.229, 0.437),
        (0.205, 0.437),
        (0.199, 0.415),
        (0.194, 0.352),
    ],
)
turn("Shadow", plant, [(0.195, 0.38), (0.195, 0.393)])
contact(plant.x, plant.y, 0.003, 0.95, 0.95, "Foot")
leaves = {color: ([], []) for color in ("Olive", "Sage")}
for branch in range(7):
    az = branch * 2.4
    tip = plant + V((0.42 * cos(az), 0.32 * sin(az), rng.uniform(1.47, 2.13)))
    start = plant + V((0.052 * cos(az), 0.052 * sin(az), 0.351))
    spine = [
        start,
        start.lerp(tip, 0.31) + V((-0.057, -0.012, 0.09)),
        start.lerp(tip, 0.63) + V((0.053, 0.036, 0.06)),
        tip,
    ]
    path("Bark", spine, [0.022, 0.016, 0.009, 0.002], 6)
    for j in range(5):
        base = spine[1 + j // 3].lerp(spine[2 + j // 3], 0.14 + 0.31 * (j % 3))
        a = az + j * 2.41
        limb = V((0.29 * cos(a), 0.241 * sin(a), rng.uniform(0.19, 0.36)))
        end = base + limb
        mid = base + 0.5 * limb + V((0, 0, -0.057))
        path("Bark", [base, mid, end], [0.006, 0.004, 0.0014], 5)
        for k in range(12):
            p = mid.lerp(end, k / 11)
            a = a + 2.41
            direction = V((cos(a), sin(a), rng.uniform(-0.64, 1.1))).normalized()
            tangent = V((-sin(a), cos(a), rng.uniform(-0.65, 0.65))).normalized()
            length = rng.uniform(0.102, 0.204)
            width = rng.uniform(0.019, 0.036)
            verts, faces = leaves[rng.choice(["Olive", "Sage", "Olive"])]
            first = len(verts)
            for t in [0, 0.38, 0.69, 1]:
                for edge in (-1, 0, 1):
                    arch = sin(t * pi)
                    fold = 0.027 * arch + 0.011 * abs(edge) * arch - 0.037 * t * t
                    verts.append(
                        p
                        + direction * t * length
                        + tangent * edge * width * (0.03 + arch)
                        + V((0, 0, fold))
                    )
            faces.extend(tuple(first + i for i in face) for face in lattice(2, 3))
for mat, (verts, faces) in leaves.items():
    mesh(mat, verts, faces, smooth=True, name="Leaf spray")

cam = obj("View", bpy.data.cameras.new("Living room"))
scene.camera = cam
cam.location = (-1.58, -4.16, 1.84)
target = (0.257, 1.21, 1.165)
cam.data.lens = 33
cam.data.clip_start = 0.012
cam.rotation_euler = (V(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
cam["focus"] = [target[0], target[2], -target[1]]
scene.world = bpy.data.worlds.new("Night")
scene.world.node_tree.nodes.get("Background").inputs[0].default_value = (0.021, 0.034, 0.068, 1)
# Group immutable geometry into material batches for the mobile renderer.
# Keep cutout planes, animated groups and semantic nodes individually addressable.
scene.view_layers[0].update()
batches = {}
for ob in scene.objects:
    if (
        ob.type != "MESH"
        or ob.parent in (primary, cinema)
        or ob.hide_render
        or ob.name.startswith("EMISSIVE_SOURCE")
    ):
        continue
    key = (ob.data.materials[0].name, bool(ob.data.color_attributes))
    batches.setdefault(key, []).append(ob)
for (name, _), batch in batches.items():
    if len(batch) < 2:
        continue
    with bpy.context.temp_override(active_object=batch[0], selected_editable_objects=batch):
        bpy.ops.object.join()
    batch[0].name = name + " details"
for ob in list(scene.objects):
    if ob.type == "EMPTY" and not ob.children:
        bpy.data.objects.remove(ob, do_unlink=True)
for key in ("Shade", "Foot"):
    # scene-viewer excludes 'window' and 'leaf' from shadow casters.
    materials[key].name = "window" if key == "Shade" else "leaf"
bpy.ops.export_scene.gltf(
    filepath=str(MODEL),
    export_format="GLB",
    export_cameras=True,
    export_extras=True,
    export_yup=True,
    export_vertex_color="ACTIVE",
    export_image_format="JPEG",
    export_jpeg_quality=74,
)
verify()


def area(pos, target, watts, rgb, width, height):
    data = bpy.data.lights.new("Bounce", "AREA")
    data.shape = "RECTANGLE"
    data.size = width
    data.size_y = height
    data.energy = watts
    data.color = rgb
    light = obj("Softbox", data)
    light.location = pos
    light.rotation_euler = (V(target) - V(pos)).to_track_quat("-Z", "Y").to_euler()


# Thin reflection of the interior over a transparent exterior in the RGBA render.
pane.hide_render = False
glass = materials["glass"].node_tree
transparent = glass.nodes.new("ShaderNodeBsdfTransparent")
mix = glass.nodes.new("ShaderNodeMixShader")
mix.inputs[0].default_value = 0.048
glass.links.new(transparent.outputs[0], mix.inputs[1])
glass.links.new(glass.nodes.get("Principled BSDF").outputs[0], mix.inputs[2])
glass.links.new(mix.outputs[0], glass.nodes.get("Material Output").inputs[0])
for ob in scene.objects:
    if ob.parent == cinema:
        ob.hide_render = True
area((cx, 2.46, 1.714), (0, -1, 0.54), 151, (0.28, 0.50, 1), 2.15, 1.92)
area((X, 1.91, 1.58), (1.16, -0.5, 1.23), 83, (1, 0.49, 0.31), 2.23, 1.26)
area((X, 1.962, 1.58), (X, 2.2, 1.58), 31, (0.49, 0.68, 1), 2.33, 1.32)
area((-1.53, -2.67, 2.95), (0.12, 1.7, 1.09), 67, (0.56, 0.69, 1), 3.6, 1.46)
area((3.71, -0.45, 2.53), (1.05, 1.42, 1.13), 24, (1, 0.61, 0.38), 1.22, 1.21)
scene.render.engine = "CYCLES"
scene.cycles.samples = int(os.getenv("TV_SAMPLES", "32"))
scene.cycles.max_bounces = 5
scene.cycles.use_denoising = True
scene.render.film_transparent = True
scene.render.resolution_x = 1440
scene.render.resolution_y = 810
scene.render.resolution_percentage = int(os.getenv("TV_SIZE", "100"))
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.filepath = str(SHOT)
scene.view_settings.look = "AgX - Medium High Contrast"
bpy.ops.render.render(write_still=True)
subprocess.run([PYTHON, __file__, "--poster"], check=True)
