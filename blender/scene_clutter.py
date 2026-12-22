"""Build the sign-clutter lesson with Blender 5.3.

blender -b --factory-startup --python-exit-code 1 -P blender/scene_clutter.py
System Python with Pillow and NumPy handles the print artwork and sky composite.
Set CLUTTER_PYTHON to override its executable. To regenerate the processed
textures from Poly Haven, use python3 blender/scene_clutter.py maps.
"""

from pathlib import Path
from math import pi, sin, cos, sqrt
import sys
import os
import subprocess
import json
import struct
import random

base = Path(__file__).resolve().parent
maps = base / "maps_clutter"
public = base.parent / "public"
model = public / "models/clutter.glb"
render = base / "render-clutter.png"
thumb = public / "textures/thumb-clutter.jpg"
eye = (5.15, -13.9, 2.15)
focus = (1.04, 4.2, 2.31)
lens = 28.2
sources = dict(
    road="asphalt_02",
    brick="red_brick_03",
    stucco="grey_plaster",
    walk="brushed_concrete",
    duck="denim_fabric",
)


def verify():
    data = model.read_bytes()
    assert struct.unpack_from("<4sII", data) == (b"glTF", 2, len(data))
    size, kind = struct.unpack_from("<I4s", data, 12)
    assert kind == b"JSON"
    doc = json.loads(data[20 : 20 + size])
    nodes = {n["name"]: n for n in doc["nodes"]}
    assert doc["asset"]["version"] == "2.0" and len(doc["cameras"]) == 1
    assert nodes["View"]["camera"] == 0 and nodes["View"]["extras"]["focus"] == [
        focus[0],
        focus[2],
        -focus[1],
    ]
    assert len([n for n in nodes.values() if "camera" in n]) == 1
    assert doc["buffers"][0]["byteLength"] <= len(data) - 28 - size
    assert all(
        v.get("byteOffset", 0) + v["byteLength"] <= doc["buffers"][0]["byteLength"]
        for v in doc["bufferViews"]
    )
    for name in ["FIXTURE_PRIMARY", "FIXTURE_ALT", "EMISSIVE_SOURCE", "DIFFUSE_COVER"]:
        assert name in nodes
    for name in ["FIXTURE_PRIMARY", "FIXTURE_ALT"]:
        children = [doc["nodes"][i] for i in nodes[name]["children"]]
        for prefix in ["DIFFUSE_COVER", "EMISSIVE_SOURCE"]:
            assert any(n["name"].startswith(prefix) and "mesh" in n for n in children)
    assert all(
        "TEXCOORD_0" in p["attributes"] for m in doc["meshes"] for p in m["primitives"]
    )
    assert all("bufferView" in i for i in doc["images"])
    assert sum("emissiveTexture" in m for m in doc["materials"]) == 4
    assert any(
        "normalTexture" in m and "metallicRoughnessTexture" in m["pbrMetallicRoughness"]
        for m in doc["materials"]
    )
    print(
        "Verified GLB",
        len(data),
        "bytes,",
        len(doc["meshes"]),
        "meshes,",
        len(doc["images"]),
        "embedded images",
    )


if (
    __name__ == "__main__"
    and "bpy" not in sys.modules
    and "blender" not in Path(sys.executable).name.lower()
):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont, ImageFilter

    rng = np.random.default_rng(1441)

    def byte(arr):
        return np.clip(arr, 0, 255).astype("uint8")

    def noise(n):
        a = rng.standard_normal((n, n)).astype("f")
        return np.asarray(
            Image.fromarray(np.pad(a, 2, "wrap")).resize(
                (1024, 1024), Image.Resampling.BICUBIC, box=(2, 2, n + 2, n + 2)
            )
        )

    def photo(asset, key):
        import hashlib
        import io

        def fetch(url):
            return subprocess.check_output(
                ["curl", "--retry", "2", "--max-time", "35", "-fsSL", url]
            )

        spec = json.loads(fetch("https://api.polyhaven.com/files/" + asset))[key]["1k"][
            "jpg"
        ]
        buf = fetch(spec["url"])
        assert hashlib.md5(buf).hexdigest() == spec["md5"] and len(buf) == spec["size"]
        image = Image.open(io.BytesIO(buf))
        assert image.size == (1024, 1024)
        return np.asarray(image.convert("RGB"), dtype="f")

    def textures():
        # CC0 photographic surfaces from https://polyhaven.com/a/<asset>.
        # Keep the processed 1K tiles beside the builder for offline rebuilds.
        maps.mkdir(exist_ok=True)

        def save(name, a, n, r, metal=0):
            for k, img, q in [
                ("", a, 79),
                ("-n", n, 80),
                ("-orm", np.stack([r * 0 + 255, r, r * 0 + metal], axis=-1), 77),
            ]:
                Image.fromarray(byte(img)).save(
                    maps / (name + k + ".jpg"), quality=q, optimize=True
                )

        neutral = np.array([128, 128, 255])
        y, x = np.mgrid[:1024, :1024]
        for name, asset in sources.items():
            a, n, r = [photo(asset, k) for k in ("Diffuse", "nor_gl", "Rough")]
            r = r[:, :, 0]
            if name == "road":
                level = sum(noise(4 * 2**i) * 0.69**i for i in range(9))
                wet = np.clip(0.58 + level * 0.68, 0, 1)
                a = a * (0.68 - wet[..., None] * 0.23)
                n = neutral + (n - neutral) * (0.46 - 0.37 * wet[..., None])
                r = 27 + (r * 0.57 - 12) * (1 - wet) + noise(135) * 3
            if name == "brick":
                a *= 0.84
            if name == "stucco":
                a = a * 0.74 + 22
                r = r * 0.36 + 124
            if name == "duck":
                # Isolate plain cotton from the seam, then add selvedge stripes.
                def plain(im):
                    patch = im[:, 0:360]
                    return np.concatenate(
                        [patch, patch[:, ::-1], patch[:, :304]], axis=1
                    )

                a, n, r = map(plain, (a, n, r))
                shade = a.mean(2) / 262 + 0.62 + noise(16) * 0.025
                stripe = np.minimum(x, 1023 - x)
                for k, tint in [
                    ("petrol", [20, 73, 77]),
                    ("oxblood", [126, 27, 28]),
                    ("umber", [122, 69, 28]),
                ]:
                    img = (
                        np.where(
                            ((stripe < 19) | ((stripe > 35) & (stripe < 44)))[
                                ..., None
                            ],
                            [225, 201, 157],
                            tint,
                        )
                        * shade[..., None]
                    )
                    Image.fromarray(byte(img)).save(
                        maps / (k + ".jpg"), quality=74, optimize=True
                    )
                a = shade[..., None] * np.array([217, 203, 171])
                r = r * 0.36 + 140
            save(name, a, n, r)
        grain = np.array(Image.fromarray(noise(1024)).resize((4096, 1024)))[:, :1024]
        mark = grain * 4 + noise(14) * 6 + noise(94) * 2
        n = np.stack(
            [128 + grain * 2, 128 + np.gradient(grain, axis=0) * 12, grain * 0 + 254],
            axis=-1,
        )
        save(
            "satin",
            np.array([125, 129, 130]) + mark[..., None],
            n,
            84 + mark * 1.9,
            224,
        )
        artwork()

    def artwork():
        fonts = Path("/System/Library/Fonts/Supplemental")
        for i, (name, w, h, bg, neon, light) in enumerate(
            [
                ("market", 1024, 232, "#04202a", "#06e1ff", "#a9ffff"),
                ("diner", 1024, 246, "#36060c", "#ff2813", "#ffb496"),
                ("motel", 1024, 254, "#211119", "#ff9011", "#ffda78"),
                ("hours", 1024, 222, "#200920", "#ff187c", "#ff9bbf"),
            ]
        ):
            im = Image.new("RGB", (w, h), bg)
            d = ImageDraw.Draw(im)

            def words(s, box, font, color=light):
                x, y, X, Y = box
                f = ImageFont.truetype(str(fonts / (font + ".ttf")), 230)
                mask = Image.new("L", (4000, 380))
                ImageDraw.Draw(mask).text((0, 0), s, font=f, fill=255, anchor="lt")
                mask = mask.crop(mask.getbbox()).resize(
                    (X - x, Y - y), Image.Resampling.LANCZOS
                )
                im.paste(color, box, mask)

            d.rounded_rectangle((13, 13, w - 14, h - 14), 22, outline=neon, width=7)
            if i == 0:
                d.rounded_rectangle((34, 33, 239, 198), 17, fill=neon)
                words("24", (51, 55, 222, 176), "Arial Black", "#072536")
                words("MARKET", (270, 48, 974, 182), "Arial Black")
            if i == 1:
                for x0, sgn in [(45, 1), (w - 45, -1)]:
                    for j in range(3):
                        d.line(
                            (
                                x0 + sgn * j * 27,
                                94 + j * 26,
                                x0 + sgn * 122,
                                94 + j * 26,
                            ),
                            neon,
                            12,
                        )
                words("DINER", (181, 46, 841, 197), "Arial Bold Italic")
            if i == 2:
                for x0 in (102, 922):
                    d.polygon(
                        [
                            (
                                x0 + cos(j * pi / 4) * (57 if j % 2 == 0 else 14),
                                126 + sin(j * pi / 4) * (82 if j % 2 == 0 else 15),
                            )
                            for j in range(8)
                        ],
                        neon,
                    )
                words("M O T E L", (185, 46, 835, 205), "DIN Condensed Bold")
            if i == 3:
                words("OPEN", (51, 43, 506, 178), "Arial Bold", light)
                d.rounded_rectangle((541, 33, 988, 190), 13, fill=neon)
                words("24 H", (581, 52, 949, 168), "Arial Black", bg)
            yy, xx = np.mgrid[:h, :w]
            edge = np.minimum(np.minimum(xx, w - xx), np.minimum(yy, h - yy))
            tube = (
                0.9
                - 0.07 * np.cos(yy / h * 6 * pi)
                + 0.023 * rng.standard_normal((h, w))
            )
            board = np.array(im, dtype=float)
            bloom = np.asarray(im.filter(ImageFilter.GaussianBlur(9)))
            board = (board + 0.13 * bloom) * (
                tube * np.clip(0.52 + edge * 0.018, 0, 1)
            )[..., None]
            Image.fromarray(byte(board)).save(
                maps / (name + ".jpg"), quality=96, subsampling=0
            )

        # A single atlas of printed door hours, canned-goods aisle headers and a menu.
        signs = Image.new("RGB", (512, 768))
        d = ImageDraw.Draw(signs)
        for j, (head, foot, bg, fg) in enumerate(
            [
                ("MARKET", "OPEN  24  HOURS", "#103334", "#f4f1d8"),
                ("DINER", "PLEASE  COME  IN", "#801912", "#f7d8a7"),
                ("OFFICE", "CHECK-IN  •  LOBBY", "#372627", "#ecc171"),
                ("COFFEE", "FRESHLY  GROUND", "#91431c", "#fff6ce"),
                ("GROCERY", "DAILY  SPECIALS", "#006c77", "#faffff"),
                ("BREAKFAST", "SERVED  ALL  DAY", "#172528", "#fce9c8"),
            ]
        ):
            t = j * 128
            d.rectangle((0, t, 511, t + 127), fill=bg)
            d.rectangle((6, t + 6, 505, t + 121), outline=fg, width=2)
            d.text(
                (256, t + 48),
                head,
                fill=fg,
                font=ImageFont.truetype(str(fonts / "Arial Black.ttf"), 52),
                anchor="mm",
            )
            d.text(
                (256, t + 95),
                foot,
                fill=fg,
                font=ImageFont.truetype(str(fonts / "Arial Bold.ttf"), 23),
                anchor="mm",
            )
        signs.save(maps / "decals.jpg", quality=92, subsampling=0)

    def composite():
        shot = Image.open(render).convert("RGBA")
        w, h = shot.size
        x, y = np.meshgrid(
            np.linspace(-18 / lens, 18 / lens, w),
            np.linspace(10.125 / lens, -10.125 / lens, h),
        )
        az = np.arctan2(focus[0] - eye[0], focus[1] - eye[1])
        el = np.arctan2(
            focus[2] - eye[2], np.hypot(focus[0] - eye[0], focus[1] - eye[1])
        )
        u = np.sin(az + np.arctan2(x, cos(el) - y * sin(el)))
        v = (sin(el) + cos(el) * y) / np.sqrt(1 + x * x + y * y)
        gal = np.asarray(Image.open(public / "textures/dust.webp").convert("RGB"))
        H, W = gal.shape[:2]
        sky = (
            gal[
                np.clip(((0.84 - 0.83 * v) * H).astype(int), 0, H - 1),
                ((0.5 + 0.38 * u) * W).astype(int),
            ]
            * 0.82
        )
        sky += (
            [5, 11, 29]
            + np.exp(-abs(v[..., None]) * 6) * [51, 81, 118]
            + np.exp(-abs(v[..., None]) * 16) * [90, 33, 5]
        )
        j = rng.integers(0, h, 6200)
        k = rng.integers(0, w, 6200)
        sky[j, k] += rng.random((len(j), 1)) ** 4 * 182
        rgb = np.asarray(
            Image.alpha_composite(
                Image.fromarray(byte(sky)).convert("RGBA"), shot
            ).convert("RGB"),
            dtype=float,
        )
        bright = Image.fromarray(byte((rgb - 125).clip(0) * 1.9))
        for radius, gain in [(5, 0.26), (20, 0.38), (52, 0.2)]:
            rgb += np.asarray(bright.filter(ImageFilter.GaussianBlur(radius))) * gain
        Image.fromarray(byte(rgb)).resize((960, 540), Image.Resampling.LANCZOS).save(
            thumb, quality=95, subsampling=0
        )

    if sys.argv[-1] == "print":
        artwork()
    if sys.argv[-1] == "maps":
        textures()
    if sys.argv[-1] == "poster":
        composite()
    if sys.argv[-1] == "check":
        verify()
        with Image.open(thumb) as poster:
            assert poster.size == (960, 540) and poster.format == "JPEG"
            poster.verify()
        with Image.open(render) as shot:
            assert shot.size == (1536, 864) and shot.getchannel("A").getextrema() == (
                0,
                255,
            )
        import io

        data = model.read_bytes()
        size = struct.unpack_from("<I", data, 12)[0]
        doc = json.loads(data[20 : 20 + size])
        for image in doc["images"]:
            view = doc["bufferViews"][image["bufferView"]]
            offset = 28 + size + view.get("byteOffset", 0)
            with Image.open(
                io.BytesIO(data[offset : offset + view["byteLength"]])
            ) as embedded:
                embedded.load()
        print("Checked all embedded images, transparent PNG and JPEG thumbnail")
    sys.exit()

import bpy
import bmesh
from mathutils import Vector as V
from collections import defaultdict

python = os.getenv("CLUTTER_PYTHON", "/usr/bin/python3")
if not (maps / "decals.jpg").exists():
    subprocess.run([python, __file__, "maps"], check=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
random.seed(126)
rand = random.uniform


def node(name, data=None, parent=None):
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.parent = parent
    return obj


primary = node("FIXTURE_PRIMARY")
alt = node("FIXTURE_ALT")
mats = {}
scales = {}


def material(
    name,
    color=(0.02, 0.023, 0.03),
    metal=0,
    rough=0.45,
    tile=None,
    scale=1,
    em=None,
    pow=1,
):
    m = mats[name] = bpy.data.materials.new(name)
    tree = m.node_tree
    bs = tree.nodes["Principled BSDF"].inputs
    link = tree.links.new
    bs["Base Color"].default_value = (*color, 1)
    bs["Metallic"].default_value = metal
    bs["Roughness"].default_value = rough
    scales[name] = scale

    def texture(file, linear=False):
        t = tree.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(str(maps / (file + ".jpg")), check_existing=True)
        if linear:
            t.image.colorspace_settings.name = "Non-Color"
        return t.outputs[0]

    if tile:
        link(texture(tile), bs["Base Color"])
        if tile in ["petrol", "oxblood", "umber"]:
            tile = "duck"
        n = tree.nodes.new("ShaderNodeNormalMap")
        link(texture(tile + "-n", True), n.inputs["Color"])
        n.inputs["Strength"].default_value = 0.76
        link(n.outputs[0], bs["Normal"])
        sep = tree.nodes.new("ShaderNodeSeparateColor")
        link(texture(tile + "-orm", True), sep.inputs[0])
        link(sep.outputs[1], bs["Roughness"])
        link(sep.outputs[2], bs["Metallic"])
    if em:
        if isinstance(em, str):
            link(texture(em), bs["Emission Color"])
        else:
            bs["Emission Color"].default_value = (*em, 1)
        bs["Emission Strength"].default_value = pow
    return bs


for k, s in [
    ("walk", 2.7),
    ("brick", 1.37),
    ("stucco", 3.65),
    ("road", 6.2),
    ("satin", 1.1),
    ("petrol", 0.69),
    ("oxblood", 0.46),
    ("umber", 0.92),
]:
    material(k, tile=k, scale=s)
material("iron", (0.039, 0.046, 0.053), 0.66, 0.32)
material("bronze", (0.063, 0.046, 0.032), 0.73, 0.32)
material("chrome", (0.58, 0.59, 0.61), 0.86, 0.2)
material("tar", (0.009, 0.013, 0.017), 0, 0.7)
material("limestone", (0.48, 0.43, 0.34))
material("stripe", (0.48, 0.44, 0.34), 0, 0.37)
material("seat", (0.27, 0.021, 0.012), 0.04, 0.33)
material("walnut", (0.155, 0.053, 0.019))
material("gold", (0.61, 0.28, 0.049), 0.72, 0.31)
material("leaf", (0.029, 0.108, 0.051))
material("slate", (0.031, 0.044, 0.065))
material("shade", (0.72, 0.57, 0.28), em=(1, 0.39, 0.11), pow=2.4)
material("fluorescent", em=(0.65, 0.92, 1), pow=3.4)
material("bulb", em=(0.91, 0.95, 1), pow=34)
material("frost", (0.62, 0.74, 0.76), 0, 0.23)
material("window", em=(1, 0.58, 0.21), pow=0.39)
material("neon", em=(1, 0.046, 0.008), pow=1.2)
material("glass", (0.018, 0.056, 0.069), 0.32, 0.12)["Alpha"].default_value = 0.235
for k in ["market", "diner", "motel", "hours"]:
    material(k, (0, 0, 0), metal=1, rough=0.88, em=k, pow=3.6)

material("signprint", rough=0.62)
print_tree = mats["signprint"].node_tree
print_map = print_tree.nodes.new("ShaderNodeTexImage")
print_map.image = bpy.data.images.load(str(maps / "decals.jpg"))
print_tree.links.new(
    print_map.outputs[0], print_tree.nodes["Principled BSDF"].inputs["Base Color"]
)


def decal(i, x, y, z, w, h):
    v = 1 - (i + 1) / 6
    mesh(
        "Enamel lettering",
        "signprint",
        [
            (x + a * w / 2, y, z + b * h / 2)
            for a, b in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        ],
        [(0, 1, 2, 3)],
        uv=[
            (0.003, v + 0.003),
            (0.997, v + 0.003),
            (0.997, v + 0.164),
            (0.003, v + 0.164),
        ],
    )


# Batch surfaces by finish to keep browser draw calls independent of detailing.
batches = defaultdict(lambda: ([], []))


def geometry(mat, points, faces, group=None, bev=0):
    vs, fs = batches[mat, group, bev]
    offset = len(vs)
    fs.extend(tuple(i + offset for i in f) for f in faces)
    vs.extend(points)


def box(mat, x, y, z, w, d, h, group=None, bev=0, tilt=0):
    corners = [
        (
            x + i * w / 2,
            y + j * d / 2 * cos(tilt) - k * h / 2 * sin(tilt),
            z + j * d / 2 * sin(tilt) + k * h / 2 * cos(tilt),
        )
        for k in (-1, 1)
        for j in (-1, 1)
        for i in (-1, 1)
    ]
    geometry(
        mat,
        corners,
        [
            (0, 2, 3, 1),
            (4, 5, 7, 6),
            (0, 1, 5, 4),
            (1, 3, 7, 5),
            (3, 2, 6, 7),
            (2, 0, 4, 6),
        ],
        group,
        bev,
    )


def rod(mat, a, b, r, group=None, end=None, n=10):
    a, b = V(a), V(b)
    axis = (b - a).normalized()
    u = axis.orthogonal().normalized()
    v = axis.cross(u)
    ring = [u * cos(2 * pi * i / n) + v * sin(2 * pi * i / n) for i in range(n)]
    points = [a + r * p for p in ring] + [
        b + (r if end is None else end) * p for p in ring
    ]
    sides = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    geometry(
        mat, points, [tuple(reversed(range(n))), tuple(range(n, n * 2)), *sides], group
    )


def post(mat, x, y, z, h, r, *args, **kwargs):
    rod(mat, (x, y, z), (x, y, z + h), r, *args, **kwargs)


def mesh(name, mat, vs, fs, group=None, bevel=0, uv=None):
    data = bpy.data.meshes.new(mat)
    data.from_pydata(vs, [], fs)
    if bevel:
        bm = bmesh.new()
        bm.from_mesh(data)
        bmesh.ops.bevel(
            bm, geom=list(bm.edges), offset=bevel, segments=1, affect="EDGES"
        )
        bm.to_mesh(data)
        bm.free()
    layer = data.uv_layers.new().data
    for p in data.polygons:
        axis = max(range(3), key=lambda i: abs(p.normal[i]))
        for j in p.loop_indices:
            x, y, z = data.vertices[data.loops[j].vertex_index].co
            s, t = [(y, z), (x, z), (x, y)][axis]
            if (p.normal[axis] < 0) != (axis == 1):
                s = -s
            layer[j].uv = uv[j] if uv else (s / scales[mat], t / scales[mat])
    data.materials.append(mats[mat])
    return node(name, data, group)


def face(mat, x, y, z, w, h, group=None):
    geometry(
        mat,
        [
            (x + u * w / 2, y, z + v * h / 2)
            for u, v in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        ],
        [(0, 1, 2, 3)],
        group,
    )


def lamp(p, watts, color, size, target=None):
    data = bpy.data.lights.new("Bounce", "AREA" if target else "POINT")
    ob = node("Bounce", data)
    ob.location = p
    data.energy = watts
    data.color = color
    if target:
        data.size = size
        ob.rotation_euler = (V(target) - V(p)).to_track_quat("-Z", "Y").to_euler()
    else:
        data.shadow_soft_size = size
    return ob


# Two-piece concrete aprons and curb. Wheel stops have sloping shoulders,
# recessed pin heads and amber glass reflectors facing approaching drivers.
box("road", 0, 4, -0.08, 108, 95, 0.16)
for i in range(-8, 8):
    x = i * 1.6 + 0.8
    box("walk", x, 3.76, 0.06, 1.59, 3.14, 0.17, bev=0.013)
    box("walk", x, 2.092, 0.069, 1.595, 0.187, 0.18, bev=0.014)
for i in range(-4, 5):
    x = 2.81 * i
    box("stripe", x - 1.405, -1.08, 0.0015, 0.09, 5.51, 0.003)
    profile = [
        (-0.14, 0),
        (0.14, 0),
        (0.14, 0.054),
        (0.068, 0.14),
        (-0.068, 0.14),
        (-0.14, 0.054),
    ]
    geometry(
        "walk",
        [(x + sx, 1.12 + y, z) for sx in (-0.84, 0.84) for y, z in profile],
        [tuple(reversed(range(6))), tuple(range(6, 12))]
        + [(i, (i + 1) % 6, (i + 1) % 6 + 6, i + 6) for i in range(6)],
    )
    for s in [-1, 1]:
        post("iron", x + s * 0.56, 1.12, 0.14, 0.006, 0.024, n=6)
        box("gold", x + s * 0.62, 0.999, 0.075, 0.25, 0.007, 0.046, tilt=-0.697)
box("stripe", 12.645, -1.08, 0.0015, 0.09, 5.51, 0.003)
for x in (-3.89, 6.59):
    box("iron", x, 1.754, 0.004, 0.582, 0.371, 0.008)
    for i in range(12):
        box("tar", x - 0.245 + i * 0.0445, 1.754, 0.009, 0.027, 0.29, 0.003)
    box("satin", x, 1.754, 0.011, 0.518, 0.014, 0.005)
for x in (-9.65, -4.3, 3.55, 9.93):
    post("satin", x, 2.52, 0.145, 0.87, 0.079, n=16)
    post("iron", x, 2.52, 0.145, 0.08, 0.117, n=16)
    post("gold", x, 2.52, 0.91, 0.065, 0.08, n=16)
    post("iron", x, 2.52, 1.015, 0.026, 0.079, end=0.059, n=16)
for x in (-3.33, 10.13):
    post("tar", x, 3.5, 0.15, 0.83, 0.214, n=18)
    for i in range(16):
        a = 2 * pi * i / 16
        post("iron", x + 0.225 * sin(a), 3.5 + 0.225 * cos(a), 0.19, 0.75, 0.017, n=5)
    for z in (0.19, 0.86, 0.958):
        post("satin", x, 3.5, z, 0.042, 0.252, n=20)
    post("iron", x, 3.5, 1, 0.081, 0.25, end=0.164, n=20)
    post("tar", x, 3.5, 1.081, 0.003, 0.138, n=18)


def awning(x, cloth):
    for i in range(7):
        a = x - 2.9 + i * 5.8 / 6
        rod("satin", (a, 4.98, 2.87), (a, 3.89, 2.495), 0.019, n=6)
        rod("iron", (a, 4.98, 2.34), (a, 3.89, 2.495), 0.014, n=6)
        if i == 6:
            continue
        # Fabric has a small catenary sag between the ribs and a folded drop.
        pts = []
        for j in range(7):
            u = j / 6
            sag = 0.031 * sin(pi * u)
            for y, z in [
                (5, 2.91),
                (4.44, 2.696 - sag),
                (3.88, 2.534 - sag * 0.35),
                (3.88, 2.382 - sag),
            ]:
                pts.append((a + u * 5.8 / 6, y, z))
        geometry(
            cloth, pts, [(k, k + 1, k + 5, k + 4) for k in range(24) if k % 4 != 3]
        )
    rod("iron", (x - 2.91, 3.91, 2.49), (x + 2.91, 3.91, 2.49), 0.021)
    box("limestone", x, 3.871, 2.415, 5.799, 0.012, 0.017)


def hvac(x, h):
    y = 6.89
    box("iron", x, y, h + 0.065, 1.95, 1.21, 0.13)
    box("satin", x, y, h + 0.511, 1.8, 1.14, 0.775, bev=0.025)
    box("iron", x - 0.16, y - 0.577, h + 0.534, 1.32, 0.02, 0.57)
    for i in range(9):
        box(
            "satin",
            x - 0.16,
            y - 0.593,
            h + 0.28 + i * 0.062,
            1.32,
            0.065,
            0.021,
            tilt=0.46,
        )
    box("iron", x + 0.553, y - 0.576, h + 0.5, 0.016, 0.015, 0.71)
    box("chrome", x, y, h + 0.907, 1.838, 1.165, 0.037)
    post("tar", x - 0.23, y, h + 0.93, 0.04, 0.435, n=18)
    for i in range(-4, 5):
        half = sqrt(0.43**2 - (0.09 * i) ** 2)
        box("satin", x - 0.23, y + i * 0.09, h + 0.982, half * 2, 0.014, 0.021)
    post("satin", x + 1.28, y, h, 0.79, 0.148, n=16)
    post("iron", x + 1.28, y, h + 0.75, 0.205, 0.116)
    post("satin", x + 1.28, y, h + 0.955, 0.091, 0.225, end=0.161, n=16)


def sign(i, x, z, w, h, y):
    label = ["market", "diner", "motel", "hours"][i]
    box("iron", x, y + 0.133, z, w + 0.16, 0.27, h + 0.16, primary, 0.038)
    box("satin", x, y - 0.014, z, w + 0.086, 0.042, h + 0.086, primary, 0.016)
    box("tar", x, y - 0.039, z, w + 0.035, 0.02, h + 0.036, primary)
    mesh(
        "EMISSIVE_SOURCE",
        label,
        [
            (x + u * w / 2, y - 0.056, z + v * h / 2)
            for u, v in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        ],
        [(0, 1, 2, 3)],
        primary,
        uv=[(0, 0), (1, 0), (1, 1), (0, 1)],
    )
    for s in (-1, 1):
        for u in (-0.48, 0, 0.48):
            rod(
                "iron",
                (x + u * w, y - 0.038, z + s * (h / 2 + 0.032)),
                (x + u * w, y - 0.047, z + s * (h / 2 + 0.032)),
                0.01,
                primary,
                n=6,
            )
        if i < 3:
            for dz in (-0.27, 0.27):
                box(
                    "iron",
                    x + s * w * 0.36,
                    (y + 0.26 + 5) / 2,
                    z + dz,
                    0.062,
                    5 - y - 0.26,
                    0.061,
                    primary,
                )
            rod(
                "iron",
                (x + s * w * 0.36, y + 0.27, z - 0.27),
                (x + s * w * 0.36, 5, z + 0.27),
                0.028,
                primary,
            )
    tint = [(0.027, 0.72, 1), (1, 0.042, 0.011), (1, 0.376, 0.024), (1, 0.028, 0.23)][i]
    lamp((x, y - 0.27, z), 93 if i < 3 else 78, tint, 1.12)
    if i < 3:
        lamp((x, y - 0.57, z - 0.2), 73, tint, 2.2, (x, 1, 0))
    else:
        for a in (-1.65, 0, 1.65):
            box("iron", a, y + 0.306, 5.147, 0.084, 0.082, 1.12, primary)
            rod("iron", (a, y + 0.27, 5.53), (a, y + 0.74, 4.595), 0.042, primary)
        for z1 in (4.697, 5.29):
            box("iron", 0, y + 0.32, z1, 3.6, 0.063, 0.065, primary)
        for j in range(4):
            a = -1.65 + j * 0.825
            rod(
                "iron",
                (a, y + 0.32, 4.697),
                (a + 0.825, y + 0.32, 5.29),
                0.028,
                primary,
            )


def flood(x):
    box("iron", x, 4.898, 3.196, 0.394, 0.249, 0.298, primary, 0.035)
    box("satin", x, 4.83, 3.306, 0.426, 0.32, 0.093, primary, 0.025)
    box("bulb", x, 4.712, 3.16, 0.34, 0.141, 0.152, primary, 0.028, tilt=-0.24)
    box("frost", x, 4.7, 3.155, 0.355, 0.16, 0.171, primary, 0.03, tilt=-0.24)
    for j in (-1, 1):
        box("iron", x + j * 0.116, 4.61, 3.158, 0.01, 0.016, 0.19, primary, tilt=-0.24)
    lamp((x, 4.537, 3.104), 36, (0.76, 0.88, 1), 0.18)


def storefront(i, x, h):
    wall = "brick" if i == 1 else "stucco"
    box(wall, x, 5.183, (2.71 + h) / 2, 6.998, 0.38, h - 2.71)
    box("slate", x, 11, 1.62, 6.95, 0.22, 3.24)
    box("walk", x, 8.1, 0.04, 6.98, 5.8, 0.21)
    box("slate", x, 8.14, (h + 2.82) / 2, 6.98, 5.8, h - 2.82)
    box("limestone", x, 4.952, 2.925, 7, 0.173, 0.116)
    box("satin", x, 8, h + 0.041, 7.039, 6.2, 0.082)
    box("iron", x, 4.901, h - 0.016, 7.038, 0.06, 0.044)
    for dx in (-2.45, -1.22, 0, 1.22, 2.45):
        box("chrome", x + dx, 4.892, h + 0.042, 0.027, 0.025, 0.094)
    for s in (-1, 1):
        a = x + 3.235 * s
        box(wall, a, 5.114, 1.394, 0.529, 0.42, 2.788)
        box(wall, x + 3.386 * s, 8.185, h * 0.5, 0.221, 5.88, h)
        box("walk", a, 5.02, 0.287, 0.525, 0.348, 0.288)
        box("iron", x + 2.959 * s, 5.032, 1.445, 0.059, 0.143, 2.6)
    hvac(x + [-1.36, 0.91, 0.6][i], h + 0.082)
    awning(x, ["petrol", "oxblood", "umber"][i])
    sign(i, x, 3.55, [4.36, 4.03, 4.1][i], 0.945, 4.164)
    entry = [3, 1, 2][i]
    for j in range(5):
        a = x + (j - 2) * 1.174
        if j:
            box("satin", a - 0.587, 5.05, 1.44, 0.057, 0.113, 2.59)
        door = j == entry
        bottom = 0.145 if door else 0.409
        y = 5.073 if door else 5.039
        face("glass", a, y, 1.375 + bottom / 2, 1.13, 2.75 - bottom)
        box("iron", a, 5.036, 2.334, 1.14, 0.117, 0.059)
        if door:
            decal(i, a, y - 0.009, 1.688, 0.568, 0.163)
            lamp((a, 4.382, 2.228), 4.2, (1, 0.84, 0.69), 0.71, (a, y, 1.35))
            for z in (0.448, 1.243, 2.082):
                post("satin", a - 0.556, 4.98, z, 0.111, 0.018, n=6)
            box("satin", a - 0.344, y - 0.093, 2.247, 0.238, 0.065, 0.057)
            for s in [-1, 1]:
                box("iron", a + 0.536 * s, y - 0.024, 1.237, 0.06, 0.083, 2.183)
            box("satin", a, y - 0.02, 0.293, 1.07, 0.075, 0.296)
            box("satin", a, y - 0.02, 2.27, 1.07, 0.075, 0.082)
            box("satin", a, y - 0.023, 1.089, 1.089, 0.081, 0.11)
            box("chrome", a, y + 0.084, 1.098, 0.968, 0.052, 0.04)
            rod(
                "chrome",
                (a + 0.394, y - 0.145, 0.924),
                (a + 0.394, y - 0.145, 1.54),
                0.021,
            )
            for z in (0.937, 1.523):
                rod(
                    "chrome",
                    (a + 0.394, y - 0.145, z),
                    (a + 0.394, y - 0.048, z),
                    0.018,
                )
            box("satin", a, 5.048, 0.155, 1.147, 0.223, 0.02)
        else:
            box(wall, a, 5.11, 0.257, 1.175, 0.225, 0.296)
            box("satin", a, 5.041, 0.408, 1.172, 0.2, 0.054)
            box("iron", a, 5.039, 0.457, 1.134, 0.077, 0.056)
            if i == 1:
                for z in (1.14, 1.18):
                    box("gold", a, 4.999, z, 1.128, 0.012, 0.015)
    for a in (-2, 0, 2):
        lamp(
            (x + a, 5.425, 2.611),
            [13, 8, 9][i],
            [(0.58, 0.8, 1), (1, 0.461, 0.21), (1, 0.636, 0.32)][i],
            1.19,
            (x + a, 6.65, 0.5),
        )
        lamp(
            (x + a, 6.82, 2.577),
            [51, 31, 26][i],
            [(0.62, 0.84, 1), (1, 0.48, 0.16), (1, 0.61, 0.31)][i],
            1.38,
            (x + a, 7.52, 0.5),
        )


for i, h in enumerate((4.233, 4.512, 4.203)):
    storefront(i, (i - 1) * 7, h)
for x in (-10.21, -3.5, 3.5, 10.21):
    flood(x)
sign(3, 0, 5.487, 4.06, 0.88, 5.058)

# A wall of lit, gasketed refrigerator doors and two end-cap shelves.
for i in range(6):
    a = -9.45 + i * 0.972
    box("iron", a, 8.48, 1.294, 0.964, 0.91, 2.298)
    box("slate", a, 8.013, 1.297, 0.871, 0.035, 1.935)
    box("fluorescent", a - 0.417, 7.712, 1.297, 0.018, 0.028, 1.89)
    box("satin", a + 0.373, 7.63, 1.285, 0.029, 0.13, 0.627)
    face("glass", a, 7.684, 1.297, 0.85, 1.902)
    for side in (-1, 1):
        box("iron", a + side * 0.455, 7.837, 1.297, 0.054, 0.367, 1.956)
    box("iron", a, 7.837, 0.263, 0.963, 0.367, 0.231)
    box("iron", a, 7.837, 2.339, 0.963, 0.367, 0.183)
    for j in range(5):
        z = 0.386 + j * 0.348
        box("chrome", a, 7.881, z, 0.832, 0.254, 0.02)
        for k in range(5):
            m = random.choice(["leaf", "gold", "seat", "walnut", "limestone"])
            post(
                m, a - 0.296 + 0.127 * k, 7.85, z + 0.01, rand(0.123, 0.272), 0.046, n=5
            )
    box("fluorescent", a, 7.633, 2.334, 0.81, 0.099, 0.094)
for a in (-9.09, -7.37):
    box("slate", a, 6.42, 0.91, 0.724, 1.592, 1.53)
    for side in (-1, 1):
        box("satin", a + side * 0.37, 5.53, 0.911, 0.02, 0.23, 1.51)
    box("limestone", a, 5.529, 1.586, 0.778, 0.241, 0.148)
    decal(3 if a < -8 else 4, a, 5.399, 1.586, 0.762, 0.143)
    lamp((a, 5.175, 1.922), 9, (0.66, 0.78, 1), 0.571, (a, 5.58, 0.98))
    box("iron", a, 5.529, 0.231, 0.778, 0.241, 0.186)
    for j in range(4):
        z = 0.332 + j * 0.32
        box("satin", a, 5.529, z, 0.778, 0.241, 0.038)
        for k in range(4):
            b = a - 0.271 + 0.18 * k
            finish = ["gold", "limestone", "seat", "leaf"][j]
            post(finish, b, 5.532, z + 0.02, 0.208, 0.064, n=7)
            post(
                "limestone" if j != 1 else "seat",
                b,
                5.532,
                z + 0.105,
                0.061,
                0.065,
                n=7,
            )
            post("satin", b, 5.532, z + 0.228, 0.024, 0.053, n=7)
for a in (-8.94, -6.95, -5.04):
    box("fluorescent", a, 6.541, 2.743, 0.156, 2.337, 0.053)

# Diner with a back bar, chrome pedestal stools and stitched red banquettes.
box("bronze", 0.034, 4.979, 1.646, 0.718, 0.034, 0.495)
decal(5, 0.034, 4.957, 1.78, 0.663, 0.165)
for j in range(4):
    box("limestone", -0.042, 4.958, 1.632 - j * 0.051, rand(0.33, 0.46), 0.008, 0.012)
    box("limestone", 0.276, 4.958, 1.632 - j * 0.051, 0.067, 0.008, 0.012)
box("walnut", 0, 8.238, 0.652, 5.32, 0.72, 1.01)
box("limestone", 0, 8.167, 1.168, 5.54, 0.999, 0.082, bev=0.024)
for a in (-2.08, -1.24, -0.4, 0.44, 1.28, 2.12):
    post("chrome", a, 7.28, 0.147, 0.675, 0.054)
    post("chrome", a, 7.28, 0.147, 0.127, 0.172, end=0.057)
    post("seat", a, 7.28, 0.789, 0.134, 0.217, n=14)
for a in (-2.407, 0.452, 2.076):
    box("seat", a, 6.019, 0.505, 0.711, 1.29, 0.466, bev=0.066)
    box("seat", a - 0.296, 6.019, 0.959, 0.164, 1.29, 0.61, bev=0.063)
    box("limestone", a - 0.296, 6.019, 1.265, 0.111, 1.236, 0.019)
    if a < 2:
        center = a + (0.607 if a < 0 else 0.84)
        post("chrome", center, 6.07, 0.145, 0.751, 0.051)
        box(
            "limestone",
            center,
            6.07,
            0.907,
            0.478 if a < 0 else 0.651,
            1.04,
            0.048,
            bev=0.014,
        )
        post("seat", center + 0.098, 5.843, 0.931, 0.189, 0.031, end=0.025)
        post("chrome", center - 0.003, 5.843, 0.931, 0.091, 0.024)
for a in (-1.961, -0.49, 1.13, 2.53):
    post("iron", a, 6.213, 2.112, 0.71, 0.008)
    post("shade", a, 6.213, 1.952, 0.222, 0.191, end=0.071, n=16)
    lamp((a, 6.213, 1.913), 9, (1, 0.38, 0.114), 0.157)
for a in (-1.54, 0, 1.54):
    box("tar", a, 9.365, 1.964, 1.38, 0.061, 0.835)
    for j in range(6):
        box(
            "limestone",
            a - 0.107,
            9.32,
            1.673 + 0.107 * j,
            rand(0.52, 0.93),
            0.018,
            0.023,
        )
        box("shade", a + 0.513, 9.32, 1.673 + 0.107 * j, 0.13, 0.018, 0.023)
for z in (1.084, 2.58):
    box("neon", 0, 8.901, z, 5.9, 0.033, 0.022)

# Motel desk, slatted oak facing, brass key cubbies, task lamp and planter.
box("walnut", 7.91, 7.018, 0.675, 3.23, 0.819, 1.06)
for j in range(26):
    box("bronze", 6.415 + 0.119 * j, 6.595, 0.675, 0.023, 0.029, 1.02)
box("limestone", 7.91, 7.018, 1.23, 3.33, 0.929, 0.091, bev=0.024)
box("gold", 7.91, 6.585, 1.152, 3.214, 0.065, 0.025)
box("walnut", 7.92, 8.608, 1.76, 2.52, 0.261, 1.483)
for j in range(5):
    box("gold", 7.92, 8.447, 1.11 + j * 0.303, 2.431, 0.168, 0.029)
for j in range(11):
    box("walnut", 6.712 + j * 0.24, 8.437, 1.714, 0.02, 0.16, 1.229)
for j in range(16):
    a = 6.841 + random.randrange(10) * 0.24
    box("gold", a, 8.361, 1.264 + random.randrange(4) * 0.303, 0.056, 0.018, 0.104)
post("gold", 8.93, 6.852, 1.276, 0.49, 0.023)
post("gold", 8.93, 6.852, 1.276, 0.035, 0.127)
post("shade", 8.93, 6.852, 1.637, 0.332, 0.234, end=0.16, n=16)
lamp((8.93, 6.852, 1.667), 17, (1, 0.421, 0.146), 0.17)
box("tar", 7.32, 6.916, 1.545, 0.562, 0.067, 0.309, tilt=0.179)
box("iron", 7.32, 6.916, 1.372, 0.12, 0.051, 0.197)
for a in (4.726, 9.421):
    post("walnut", a, 5.764, 0.146, 0.445, 0.172, end=0.245, n=16)
    for j in range(22):
        t = rand(0, 2 * pi)
        r = rand(0.15, 0.417)
        geometry(
            "leaf",
            [
                (a, 5.764, 0.57),
                (
                    a + r * cos(t) - 0.066 * sin(t),
                    5.764 + r * sin(t) + 0.066 * cos(t),
                    1.167,
                ),
                (a + r * 1.16 * cos(t), 5.764 + r * 1.16 * sin(t), rand(1.22, 1.911)),
                (
                    a + r * cos(t) + 0.066 * sin(t),
                    5.764 + r * sin(t) - 0.066 * cos(t),
                    1.167,
                ),
            ],
            [(0, 1, 2), (0, 2, 3)],
        )

# Alternate full-cutoff shoebox. Keep the lens above the runtime spotlight.
px = -0.35
post("walk", px, 2.96, 0.145, 0.381, 0.197, alt, n=14)
box("bronze", px, 2.96, 0.552, 0.223, 0.223, 0.062, alt, 0.012)
box("bronze", px, 2.96, 2.042, 0.124, 0.124, 2.967, alt, 0.009)
box("bronze", px, 2.739, 3.499, 0.104, 0.461, 0.079, alt)
box("bronze", px, 2.47, 3.491, 0.418, 0.521, 0.147, alt, 0.029)
box("iron", px, 2.47, 3.419, 0.368, 0.451, 0.031, alt)
box("bulb", px, 2.47, 3.399, 0.304, 0.391, 0.011, alt)
box("frost", px, 2.47, 3.39, 0.312, 0.402, 0.006, alt)
for j in range(6):
    box("bronze", px, 2.295 + 0.065 * j, 3.571, 0.339, 0.02, 0.021, alt)

# A restrained backdrop extends past the viewer's orbit limits.
for s in [-1, 1]:
    for j in range(11):
        a = s * (14 + j * 4.311)
        y = rand(11, 22)
        h = rand(3.373, 8.312)
        box("slate", a, y, h / 2, 4.261, 7, h)
        box("tar", a - 0.786, y - 1, h + 0.351, 1.724, 1.34, 0.731)
        for k in range(6):
            if rand(0, 1) > 0.53:
                face(
                    "window",
                    a - 0.946 + k % 3,
                    y - 3.51,
                    h - 1.279 - k // 3 * 1.519,
                    0.417,
                    0.686,
                )
    for j in range(3):
        a = s * (13 + j * 8.12)
        post("tar", a, 8.936, 0, 6.335, 0.114, end=0.079)
        box("tar", a, 8.936, 5.995, 0.127, 1.24, 0.143)
        if j < 2:
            for y in (8.46, 9.38):
                for k in range(10):

                    def pt(t):
                        return a + s * 8.12 * t, y, 6.09 - 1.61 * t * (1 - t)

                    rod("tar", pt(k / 10), pt((k + 1) / 10), 0.016, n=4)

for (mat, group, bev), (vs, fs) in batches.items():
    name = {"glass": "Pane", "bulb": "EMISSIVE_SOURCE", "frost": "DIFFUSE_COVER"}.get(
        mat, mat
    )
    mesh(name, mat, vs, fs, group, bev)

cam = node("View", bpy.data.cameras.new("35 mm"))
scene.camera = cam
cam.location = eye
cam.rotation_euler = (V(focus) - V(eye)).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = lens
cam.data.clip_start = 0.12
cam.data.clip_end = 175
cam["focus"] = [focus[0], focus[2], -focus[1]]
scene.world = bpy.data.worlds.new("After rain")
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (
    0.024,
    0.047,
    0.106,
    1,
)
lamp((-6, -2, 12), 1380, (0.38, 0.574, 1), 9, (0, 4, 1))
lamp((8, 9, 10), 1260, (0.25, 0.44, 1), 8, (0, 5, 1))
scene.render.resolution_x = 1536
scene.render.resolution_y = 864
scene.render.resolution_percentage = 100
bpy.ops.export_scene.gltf(
    filepath=str(model),
    export_format="GLB",
    export_extras=True,
    export_cameras=True,
    export_yup=True,
    export_image_format="JPEG",
    export_jpeg_quality=79,
    export_lights=False,
)
verify()
for ob in scene.objects:
    if ob.parent == alt or ob.name.startswith("DIFFUSE_COVER"):
        ob.hide_render = True
scene.render.engine = "CYCLES"
scene.cycles.samples = int(os.getenv("CLUTTER_SAMPLES", 32))
scene.cycles.max_bounces = 6
scene.cycles.use_denoising = True
scene.render.film_transparent = True
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.filepath = str(render)
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
bpy.ops.render.render(write_still=True)
subprocess.run([python, __file__, "poster"], check=True)
