"""blender --background --factory-startup --python-exit-code 1 --python blender/scene_phone.py

Recreate maps with /usr/bin/python3 blender/scene_phone.py --maps.
The three photographic sets are Poly Haven CC0 1K JPGs, verified against
api.polyhaven.com/files/{asset} by byte count and MD5. The editorial photo
is a crop of Poly Haven's qwantani_moonrise panorama.
"""

import json
import os
import struct
import subprocess
import sys
from math import copysign, cos, exp, pi, radians, sin
from pathlib import Path

base = Path(__file__).resolve().parent
public = base.parent / "public"
maps = base / "maps_phone"
model = public / "models/phone.glb"
shot = base / "render-phone.png"
thumb = public / "textures/thumb-phone.jpg"
python = os.environ.get("PHONE_PYTHON", "/usr/bin/python3")


def prepare():
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    def save(pixels, name, quality=89):
        Image.fromarray(np.uint8(np.clip(pixels, 0, 255))).save(
            maps / (name + ".jpg"), quality=quality, optimize=True, subsampling=0
        )

    rng = np.random.default_rng(73)
    N = 1024
    for source, out, tone, detail in [
        ("american_walnut_veneer", "nut", (129, 79, 49), 1.32),
        ("cotton_jersey", "cotton", (222, 214, 202), 0.85),
        ("rough_linen", "linen", (191, 188, 184), 0.78),
    ]:

        def load(channel, source=source):
            pic = Image.open(maps / (source + "_" + channel + ".jpg"))
            return np.asarray(pic.convert("RGB").resize((N, N)), dtype="f")

        a = load("Diffuse")
        a = (a - a.mean((0, 1))) * detail + tone
        save(a, out)
        normals = load("nor_gl") - 127.5
        normals[:, :, :2] *= 0.68 if out == "nut" else 0.58
        save(
            127.5 + normals * (127.5 / np.linalg.norm(normals, axis=2, keepdims=True)),
            out + "-n",
            84,
        )
        rough = load("Rough")[:, :, 0]
        r = (rough - rough.mean()) * 0.28 + (94 if out == "nut" else 196)
        save(np.stack((r * 0 + 255, r, r * 0), 2), out + "-mr", 84)
    # Fine longitudinal brush marks with occasional wider burnishing bands.
    lines = sum(
        np.array(Image.fromarray(rng.normal(0, 1, (N, n)).astype("f")).resize((N, N)))
        for n in (3, 22, 145)
    )
    save(lines[:, :, None] * 4 + [187, 180, 169], "titanium")
    save(
        np.stack(
            (
                127.5 + np.gradient(lines, axis=1),
                127.5 + 4 * np.gradient(lines, axis=0),
                254 - abs(lines) * 0.2,
            ),
            2,
        ),
        "titanium-n",
    )
    save(np.stack((lines * 0 + 255, 72 + lines * 6, lines * 0 + 245), 2), "titanium-mr")
    page = Image.new("RGB", (1024, 2160), (237, 233, 224))
    d = ImageDraw.Draw(page)

    def label(x, y, t, size, font="Georgia", anchor="lt", fill="#221f20"):
        f = ImageFont.truetype(
            "/System/Library/Fonts/Supplemental/" + font + ".ttf", size
        )
        d.text((x, y), t, font=f, fill=fill, anchor=anchor)

    ink = "#141313"
    label(112, 42, "11:48", 44, "Arial Bold")
    for i in range(4):
        d.rounded_rectangle((737 + 13 * i, 72 - i * 7, 745 + 13 * i, 81), 3, ink)
    for r in (14, 24, 35):
        d.arc((831 - r, 82 - r, 831 + r, 82 + r), 225, 315, ink, 7)
    d.ellipse((826, 74, 836, 84), ink)
    d.rounded_rectangle((885, 49, 949, 80), 8, outline=ink, width=3)
    d.rounded_rectangle((890, 54, 936, 75), 4, ink)
    d.rounded_rectangle((952, 58, 956, 70), 2, ink)
    d.line([(90, 165), (71, 184), (90, 203)], ink, 6)
    label(512, 160, "N I G H T   J O U R N A L", 38, "Arial Bold", "mt")
    for y in (171, 184, 197):
        d.line((913, y, 953, y), ink, 4)
    d.line((64, 252, 960, 252), ink, 3)
    photo = ImageOps.colorize(
        Image.open(maps / "moonrise.png").convert("L"), "#100f17", "#f6e0c7", "#62545a"
    )
    page.paste(photo.resize((896, 500), Image.Resampling.LANCZOS), (64, 310))
    label(64, 868, "F I E L D   N O T E S     /     0 7", 32, "Arial Bold")
    label(59, 964, "After dark", 168)
    label(67, 1171, "At the edge of the lake", 62, "Georgia Italic")
    d.line((68, 1294, 211, 1294), ink, 5)
    for i, line in enumerate(
        [
            "The last light slips behind",
            "the hills. Across the lake,",
            "a thin line of silver grows",
            "beneath the rising moon.",
            "One by one, the stars",
            "come into view.",
        ]
    ):
        label(66, 1360 + i * 94, line, 68)
    d.rounded_rectangle((336, 2110, 688, 2125), 8, ink)
    page.save(maps / "reader.jpg", quality=96, subsampling=0, optimize=True)


def composite():
    import numpy as np
    from PIL import Image, ImageFilter

    fg = Image.open(shot).convert("RGBA")
    W, H = fg.size
    galaxy = Image.open(public / "textures/dust.webp").convert("RGB")
    sky = np.array(galaxy.crop((850, 300, 2450, 1200)).resize((W, H)), dtype=float)
    sky = (
        1.14 * sky
        + [7, 17, 39]
        + np.linspace(0, 1, H)[:, None, None] ** 1.75 * [54, 86, 115]
    )
    rng = np.random.default_rng(551)
    for n, maxval in [(5200, 143), (780, 245)]:
        sky[rng.integers(H, size=n), rng.integers(W, size=n)] += rng.uniform(
            5, maxval, (n, 1)
        )

    def rgb(array):
        return Image.fromarray(np.uint8(np.clip(array, 0, 255)))

    bg = rgb(sky).filter(ImageFilter.GaussianBlur(0.48))
    bg.paste(fg, mask=fg.getchannel("A"))
    hot = bg.point(lambda v: max(0, v - 170))
    result = rgb(
        np.asarray(bg, dtype=float)
        + 0.27 * np.asarray(hot.filter(ImageFilter.GaussianBlur(W * 0.012)))
    )
    result.resize((960, 540), Image.Resampling.LANCZOS).save(
        thumb, quality=96, subsampling=0, optimize=True
    )
    with Image.open(thumb) as im:
        assert im.size == (960, 540)
        im.verify()


def verify():
    data = model.read_bytes()
    magic, version, length, n, chunk = struct.unpack_from("<4sIII4s", data)
    assert (magic, version, length, chunk) == (b"glTF", 2, len(data), b"JSON")
    g = json.loads(data[20 : 20 + n])
    nodes = {node["name"]: node for node in g["nodes"]}
    assert g["asset"]["version"] == "2.0" and len(g["cameras"]) == 1
    assert nodes["View"]["camera"] == 0 and len(nodes["View"]["extras"]["focus"]) == 3
    assert "mesh" in nodes["Pane"]
    assert 1500000 < len(data) < 4500000
    assert all(
        "baseColorFactor" in m["pbrMetallicRoughness"]
        for m in g["materials"]
        if m["name"] in {"Brick", "Indigo", "Chambray"}
    )

    def family(o):
        return {o["name"]}.union(
            *(family(g["nodes"][i]) for i in o.get("children", []))
        )

    assert {"EMISSIVE_SOURCE", "DIFFUSE_COVER"} <= family(nodes["FIXTURE_PRIMARY"])
    assert all(
        "TEXCOORD_0" in p["attributes"] for m in g["meshes"] for p in m["primitives"]
    )
    assert all(i.get("bufferView") is not None for i in g["images"])
    assert any(
        "normalTexture" in m and "metallicRoughnessTexture" in m["pbrMetallicRoughness"]
        for m in g["materials"]
    )

    def surface(name):
        return g["materials"][
            g["meshes"][nodes[name]["mesh"]]["primitives"][0]["material"]
        ]

    assert (
        "emissiveTexture" in surface("EMISSIVE_SOURCE")
        and surface("DIFFUSE_COVER")["name"] == "frost"
    )
    print(
        "Verified phone GLB",
        len(data),
        "bytes",
        len(g["meshes"]),
        "meshes",
        len(g["images"]),
        "images",
        nodes["View"],
        g["cameras"],
    )


if "--maps" in sys.argv:
    prepare()
elif "--poster" in sys.argv:
    composite()
elif "--verify" in sys.argv:
    verify()
else:
    import bpy
    from mathutils import Vector as V

    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    mats = {}

    def material(
        name, tint, rough=0.5, metal=0.0, tex=None, scale=0.3, normal=0.55, alpha=1
    ):
        m = bpy.data.materials.new(name)
        mats[name] = m, scale
        nodes = m.node_tree.nodes
        link = m.node_tree.links.new
        p = nodes.get("Principled BSDF").inputs
        p["Base Color"].default_value = (*tint, 1)
        p["Roughness"].default_value = rough
        p["Metallic"].default_value = metal
        p["Alpha"].default_value = alpha

        def image(n, raw=False):
            node = nodes.new("ShaderNodeTexImage")
            node.image = bpy.data.images.load(
                str(maps / (n + ".jpg")), check_existing=True
            )
            if raw:
                node.image.colorspace_settings.name = "Non-Color"
            return node.outputs[0]

        if tex:
            mult = nodes.new("ShaderNodeMix")
            mult.data_type = "RGBA"
            mult.blend_type = "MULTIPLY"
            mult.inputs[0].default_value = 1
            mult.inputs[7].default_value = (*tint, 1)
            link(image(tex), mult.inputs[6])
            link(mult.outputs[2], p["Base Color"])
            norm = nodes.new("ShaderNodeNormalMap")
            norm.inputs[0].default_value = normal
            link(image(tex + "-n", True), norm.inputs["Color"])
            link(norm.outputs[0], p["Normal"])
            sep = nodes.new("ShaderNodeSeparateColor")
            link(image(tex + "-mr", True), sep.inputs[0])
            link(sep.outputs[1], p["Roughness"])
            link(sep.outputs[2], p["Metallic"])
        if name == "Reading light":
            link(image("reader"), p["Emission Color"])
            p["Emission Strength"].default_value = 2.85
            p["Specular IOR Level"].default_value = 0
        return m

    material("Walnut", (0.83, 0.83, 0.79), tex="nut", scale=0.49, normal=0.48)
    material("Oiled walnut", (1, 0.96, 0.88), tex="nut", scale=0.28, normal=0.4)
    material("Brushed Ti", (1, 1, 1), tex="titanium", scale=0.058)
    material("Sateen", (0.96, 1, 1), tex="cotton", scale=0.23, normal=0.72)
    material("Chambray", (0.16, 0.32, 0.46), tex="linen", scale=0.27)
    material("Indigo", (0.048, 0.105, 0.165), tex="linen", scale=0.22)
    material("Oat", (0.96, 0.87, 0.68), tex="linen", scale=0.35)
    material("Brick", (0.49, 0.105, 0.047), tex="linen", scale=0.15)
    material("Glaze", (0.41, 0.52, 0.46), 0.19)
    material("Tea", (0.039, 0.012, 0.003), 0.065)
    material("Paper", (0.68, 0.563, 0.42))
    material("Leaf", (0.39, 0.273, 0.145))
    material("Brass", (0.78, 0.44, 0.137), 0.26, 0.88)
    material("Trim", (0.63, 0.60, 0.57), 0.39)
    material("Plaster", (0.22, 0.26, 0.32), 0.85)
    material("Black", (0.004, 0.005, 0.008), 0.39)
    material("Ceramic rim", (0.01, 0.012, 0.015), 0.17, 0.63)
    material("Optical glass", (0.005, 0.007, 0.01), 0.04)
    material("Lens", (0.018, 0.037, 0.071), 0.08, 0.62)
    material("Reading light", (0, 0, 0), 0.04)
    material("frost", (0.58, 0.6, 0.65), 0.41, alpha=0.14)
    material("glass", (0.08, 0.16, 0.32), 0.085, alpha=0.145)

    def obj(name, data=None, parent=None, at=(0, 0, 0)):
        o = bpy.data.objects.new(name, data)
        sc.collection.objects.link(o)
        o.parent = parent
        o.location = at
        return o

    def mesh(
        name, mat, pts, faces, parent=None, at=(0, 0, 0), uv=None, bevel=0, smooth=False
    ):
        m = bpy.data.meshes.new(name)
        m.from_pydata(pts, [], faces)
        m.update()
        material, scale = mats[mat]
        m.materials.append(material)
        layer = m.uv_layers.new()
        for f in m.polygons:
            f.use_smooth = smooth or bool(bevel)
            axis = max(range(3), key=lambda j: abs(f.normal[j]))
            for i in f.loop_indices:
                j = m.loops[i].vertex_index
                if uv is not None:
                    layer.data[i].uv = uv[j]
                else:
                    x, y, z = V(pts[j]) + V(at)
                    layer.data[i].uv = (
                        (x if axis else y) / scale,
                        (y if axis == 2 else z) / scale,
                    )
        o = obj(name, m, parent, at)
        if bevel:
            mod = o.modifiers.new("Edge radius", "BEVEL")
            mod.width = bevel
            mod.segments = 3
            mod.angle_limit = 0.39
            mod.harden_normals = True
            o.modifiers.new("Planar highlights", "WEIGHTED_NORMAL")
        return o

    def box(name, mat, at, size, b=0, g=None):
        a, h, c = [i / 2 for i in size]
        pts = [
            (x, y, z) for z in (-c, c) for x, y in [(-a, -h), (a, -h), (a, h), (-a, h)]
        ]
        return mesh(
            name,
            mat,
            pts,
            [
                (3, 2, 1, 0),
                (4, 5, 6, 7),
                (0, 1, 5, 4),
                (1, 2, 6, 5),
                (2, 3, 7, 6),
                (3, 0, 4, 7),
            ],
            g,
            at,
            bevel=b,
        )

    def grid(name, mat, fn, n, k, g=None, uvfn=None):
        p = []
        uv = []
        faces = []
        for j in range(k + 1):
            for i in range(n + 1):
                u, v = i / n, j / k
                p.append(fn(u, v))
                uv.append(uvfn(u, v) if uvfn else (u, v))
                if i < n and j < k:
                    l = j * (n + 1) + i
                    faces.append((l, l + 1, l + n + 2, l + n + 1))
        return mesh(name, mat, p, faces, g, uv=uv, smooth=True)

    def panel(name, mat, g, at, w, h, r, d=0, b=0, steps=12):
        # CCW face in XZ. Front is -Y in the handset's coordinate system.
        p = []
        for side in range(4):
            for j in range(steps + 1):
                a = (side + j / steps) * pi / 2
                x = (1 if side in [0, 3] else -1) * (w / 2 - r) + r * cos(a)
                z = (1 if side < 2 else -1) * (h / 2 - r) + r * sin(a)
                p.append((x, -d / 2, z))
        n = len(p)
        faces = [tuple(range(n))]
        if d:
            p += [(x, d / 2, z) for x, y, z in p]
            faces.append(tuple(reversed(range(n, n * 2))))
            faces.extend((i, i + n, (i + 1) % n + n, (i + 1) % n) for i in range(n))
        uv = None if d else [(x / w + 0.5, z / h + 0.5) for x, y, z in p]
        return mesh(name, mat, p, faces, g, at, uv, bevel=b)

    # Millimetre-scale reading cradle. Its seat and back faces follow the
    # handset's orthonormal basis, so changing the rake preserves contact.
    tabletop = 0.932
    stand = obj("Reading stand", at=(-0.477, 0.36, tabletop))
    stand.rotation_euler.z = -0.194
    tilt = radians(40)
    s, c = sin(tilt), cos(tilt)

    def yz(y, z):
        return (y * c + z * s, 0.017 - y * s + z * c)

    section = [
        (-0.029, 0),
        (0.088, 0),
        (0.088, 0.017),
        (0.060, 0.017),
        yz(0.004, 0.055),
        yz(0.004, 0),
        yz(-0.00542, 0),
        yz(-0.00542, 0.0045),
        (-0.029, 0.017),
    ]
    n = len(section)
    pts = [(x, y, z) for x in (-0.056, 0.056) for y, z in section]
    faces = [tuple(reversed(range(n))), tuple(range(n, n * 2))]
    faces.extend((i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n))
    mesh("Milled cradle", "Oiled walnut", pts, faces, stand, bevel=0.00068)
    box(
        "Inlay",
        "Brass",
        (0, -0.02904, 0.006),
        (0.106, 0.00008, 0.00078),
        0.000025,
        stand,
    )
    fixture = obj("FIXTURE_PRIMARY", parent=stand, at=(0, *yz(0, 0.083)))
    fixture.rotation_euler.x = -tilt
    panel(
        "Titanium unibody",
        "Brushed Ti",
        fixture,
        (0, 0, 0),
        0.081,
        0.166,
        0.013,
        0.008,
        0.00112,
    )
    panel(
        "Gasket",
        "Ceramic rim",
        fixture,
        (0, -0.00428, 0),
        0.080,
        0.165,
        0.0126,
        0.00056,
        0.00021,
    )
    panel(
        "Cover glass",
        "Optical glass",
        fixture,
        (0, -0.00492, 0),
        0.07945,
        0.16445,
        0.01234,
        0.00072,
        0.00032,
    )
    panel(
        "EMISSIVE_SOURCE",
        "Reading light",
        fixture,
        (0, -0.00531, 0),
        0.0753,
        0.159,
        0.0105,
    )
    panel("DIFFUSE_COVER", "frost", fixture, (0, -0.00538, 0), 0.0753, 0.159, 0.0105)
    panel(
        "Camera island",
        "Black",
        fixture,
        (0, -0.00533, 0.07455),
        0.023,
        0.0059,
        0.00293,
        steps=8,
    )
    panel(
        "Front camera",
        "Lens",
        fixture,
        (0.008, -0.00535, 0.07455),
        0.0032,
        0.0032,
        0.00159,
        steps=5,
    )
    panel(
        "Aperture",
        "Black",
        fixture,
        (0.008, -0.00536, 0.07455),
        0.0018,
        0.0018,
        0.00089,
        steps=4,
    )
    panel(
        "Receiver recess",
        "Black",
        fixture,
        (0, -0.00531, 0.08064),
        0.015,
        0.00093,
        0.00046,
        steps=5,
    )
    for i in range(-11, 12):
        panel(
            "Speaker perforation",
            "Ceramic rim",
            fixture,
            (i * 0.00061, -0.00532, 0.08064),
            0.00036,
            0.00036,
            0.000179,
            steps=2,
        )
    for side, z, h in [
        (-1, 0.047, 0.009),
        (-1, 0.026, 0.014),
        (-1, 0.007, 0.014),
        (1, 0.021, 0.022),
    ]:
        for mat, w, b in [
            ("Black", 0.00345, 0.00025),
            ("Brushed Ti", 0.00295, 0.00068),
        ]:
            o = panel(
                "Side key",
                mat,
                fixture,
                (
                    side * (0.0405 + b / 2 + (0.00025 if mat == "Brushed Ti" else 0)),
                    0,
                    z,
                ),
                w,
                h + w,
                0.49 * w,
                b,
                b * 0.25,
                5,
            )
            o.rotation_euler.z = side * pi / 2
    for x in (-1, 1):
        for z in (-0.062, 0.062):
            box(
                "Antenna break",
                "Ceramic rim",
                (x * 0.04051, 0, z),
                (0.00002, 0.0057, 0.00116),
                g=fixture,
            )
    panel(
        "Back glass",
        "Ceramic rim",
        fixture,
        (0, 0.00413, 0.031),
        0.067,
        0.098,
        0.008,
        0.00026,
        0.0001,
    )
    for x in (-0.019, 0.003):
        panel(
            "Optics",
            "Brushed Ti",
            fixture,
            (x, 0.00565, 0.063),
            0.020,
            0.020,
            0.00999,
            0.00278,
            0.00035,
        )
        panel(
            "Crystal",
            "Lens",
            fixture,
            (x, 0.00713, 0.063),
            0.016,
            0.016,
            0.00799,
            0.00018,
            0.00007,
        )

    # Solid-wood casework. The drawer boxes sit between two side stiles.
    tx = -0.324
    box(
        "Live grain",
        "Walnut",
        (tx, 0.507, tabletop - 0.015),
        (0.45, 0.448, 0.03),
        0.0045,
    )
    for side in [-1, 1]:
        box(
            "Stile",
            "Walnut",
            (tx + side * 0.205, 0.507, 0.451),
            (0.02, 0.42, 0.902),
            0.003,
        )
    box("Recess", "Black", (tx, 0.521, 0.451), (0.39, 0.38, 0.902))
    for i in range(4):
        z = 0.7895 - 0.225 * i
        box("Drawer", "Walnut", (tx, 0.315, z), (0.385, 0.032, 0.219), 0.0027)
        for j in [-1, 1]:
            box(
                "Rosette",
                "Brass",
                (tx + j * 0.041, 0.289, z),
                (0.007, 0.02, 0.007),
                0.0014,
            )
        box("Pull", "Brass", (tx, 0.275, z), (0.112, 0.008, 0.008), 0.002)

    # Cloth-bound hardbacks with boards, end papers, gilded spine and folios.
    top = tabletop
    for i, (x, w, d, h, rot, cloth) in enumerate(
        [
            (-0.256, 0.178, 0.129, 0.026, -0.105, "Brick"),
            (-0.265, 0.174, 0.122, 0.023, 0.048, "Indigo"),
        ]
    ):
        book = obj("Volume", at=(x, 0.556, top))
        book.rotation_euler.z = rot
        for z in (0.0012, h - 0.0012):
            box("Board", cloth, (0, 0, z), (w, d, 0.0024), 0.00083, book)
        box(
            "Book block",
            "Paper",
            (0, 0.0004, h / 2),
            (w - 0.005, d - 0.006, h - 0.0048),
            0.0004,
            book,
        )
        box(
            "Binding",
            cloth,
            (-w / 2 + 0.00125, 0, h / 2),
            (0.0025, d, h - 0.0048),
            0.00115,
            book,
        )
        for j in range(1, 9):
            box(
                "Gathering",
                "Leaf",
                (0, -d / 2 + 0.00257, 0.0024 + (h - 0.0048) * j / 9),
                (w - 0.006, 0.00006, 0.00017),
                g=book,
            )
        for j in (-1, 1):
            box(
                "Gilt band",
                "Brass",
                (-w / 2 - 0.00002, j * (d / 2 - 0.013), h / 2),
                (0.00004, 0.001, h - 0.006),
                g=book,
            )
        if i:

            def ribbon(u, v, d=d):
                return (
                    -0.041 + 0.01 * u - 0.005 * v * v,
                    -d / 2 + 0.0026 - 0.014 * (1 - exp(-v * 6)) - 0.006 * v,
                    0.012 - 0.036 * v * v + 0.004 * u * v**6 + 0.0005 * sin(5 * u) * v,
                )

            grid(
                "Silk bookmark",
                "Brick",
                ribbon,
                8,
                24,
                book,
                lambda u, v: (u * 0.09, v * 0.4),
            )
        top += h

    def lathe(name, mat, g, profile, segments=64):
        return grid(
            name,
            mat,
            lambda u, v: (
                profile[round(v * (len(profile) - 1))][0] * cos(2 * pi * u),
                profile[round(v * (len(profile) - 1))][0] * sin(2 * pi * u),
                profile[round(v * (len(profile) - 1))][1],
            ),
            segments,
            len(profile) - 1,
            g,
        )

    cup = obj("Celadon", at=(-0.272, 0.565, top))
    lathe(
        "Tea bowl",
        "Glaze",
        cup,
        [
            (0, 0.003),
            (0.022, 0.003),
            (0.023, 0),
            (0.026, 0),
            (0.0265, 0.003),
            (0.029, 0.004),
            (0.033, 0.007),
            (0.037, 0.013),
            (0.040, 0.023),
            (0.042, 0.041),
            *(
                (
                    0.042 + 0.0005 * i / 32 + 0.00019 * sin(i * pi / 2),
                    0.041 + 0.018 * i / 32,
                )
                for i in range(1, 33)
            ),
            (0.0425, 0.067),
            (0.0423, 0.068),
            (0.0417, 0.06865),
            (0.0407, 0.0688),
            (0.0398, 0.0685),
            (0.0394, 0.067),
            (0.0386, 0.038),
            (0.037, 0.022),
            (0.032, 0.012),
            (0.025, 0.008),
            (0, 0.008),
        ],
    )
    lathe(
        "Tea",
        "Tea",
        cup,
        [(0.03909, 0.0559), (0.0385, 0.0551), (0.037, 0.055), (0, 0.055)],
    )
    lathe("Fine gold rim", "Brass", cup, [(0.04251, 0.064), (0.04251, 0.065)])
    lathe("Foot glaze", "Brass", cup, [(0.02626, 0.00145), (0.02644, 0.00245)])

    # Quilted upholstery and pillows. A pinched perimeter transitions to
    # an inflated centre. Creases taper inward from the stitched edges.
    bed = -1.381
    box("Bed frame", "Indigo", (bed, -0.264, 0.3575), (1.6, 2.12, 0.715), 0.047)
    box("Mattress", "Sateen", (bed, -0.287, 0.81), (1.60, 2.074, 0.19), 0.058)
    box("Headboard", "Indigo", (bed, 0.839, 0.729), (1.625, 0.086, 1.458), 0.038)
    for i in range(9):
        box(
            "Channel tuft",
            "Indigo",
            (bed + 0.177 * (i - 4), 0.773, 1.181),
            (0.176, 0.046, 0.533),
            0.022,
        )

    def sp(x, p):
        return copysign(abs(x) ** p, x)

    def pillow(name, cloth, center, w, h, t, lean, roll):
        g = obj(name, at=center)
        g.rotation_euler = (-lean, roll, 0)

        def shell(a, b):
            radius = cos(b) / (abs(cos(a)) ** 4.6 + abs(sin(a)) ** 4.6) ** (1 / 4.6)
            x = radius * cos(a)
            z = radius * sin(a)
            crease = 0.0
            for edge, lateral in ((abs(x), z), (abs(z), x)):
                q = 1 - edge
                for pos, slope, weight in [
                    (-0.74, 0.49, 0.011),
                    (-0.58, -0.2, 0.005),
                    (-0.17, 0.49, 0.009),
                    (0.29, -0.49, 0.008),
                    (0.62, -0.4, 0.011),
                    (0.81, 0.32, 0.006),
                ]:
                    dist = (lateral - pos - slope * q) / (0.055 + 0.18 * q)
                    crease += weight * exp(-q * 7 - dist**2) * (1 - exp(-q * 44))
            fine = 0.0028 * sin(12 * x + 3 * z) * sin(7 * z + 2 * x) + 0.0019 * sin(
                19 * z + 7 * x
            )
            y = (
                sp(sin(b), 0.78) * t * (1 - 0.22 * (x * z) ** 2)
                + fine
                - sp(sin(b), 0.4) * crease * 1.55
            )
            return (
                x * w * (0.49 + 0.026 * z * z),
                y,
                z * h * (0.487 + 0.035 * x * x) + 0.002 * sin(13 * x),
            )

        # Form the rolled seam with the very same rings as the cotton shell.
        def seamed(u, v):
            i = round((v - 0.5) * 58)
            a = -u * 2 * pi
            if abs(i) > 4:
                angle = 0.018 + pi * 0.5 * (abs(i) - 4) / 25 * (1 - 0.036 / pi)
                return shell(a, copysign(angle, i))
            x, y, z = shell(a, 0)
            r = 0.0028 * cos(pi * i / 8)
            return (x + r * cos(a), y + t * 0.044 * sin(pi * i / 8), z + r * sin(a))

        surface = grid(name, cloth, seamed, 128, 58, g, lambda u, v: (6 * u, 1.65 * v))
        # Settle the bottom seam against the sheet exactly.
        g.location.z = 0.905 - min(
            (g.rotation_euler.to_matrix() @ p.co).z
            for o in g.children
            for p in o.data.vertices
        )

        return surface

    rear = pillow(
        "Down pillow", "Sateen", (-0.931, 0.6371, 0), 0.682, 0.426, 0.097, 0.248, -0.032
    )
    front = pillow(
        "Lumbar", "Chambray", (-0.846, 0.453, 0), 0.49, 0.251, 0.066, 0.32, 0.058
    )

    from mathutils.bvhtree import BVHTree

    def hull(ob):
        m = ob.data
        return BVHTree.FromPolygons(
            [ob.matrix_world @ p.co for p in m.vertices],
            [tuple(f.vertices) for f in m.polygons],
        )

    # Slide the front cushion towards the supported pillow to first contact.
    bpy.context.view_layer.update()
    back = hull(rear)
    low, high = 0.43, 0.47
    for _ in range(14):
        front.parent.location.y = (low + high) / 2
        bpy.context.view_layer.update()
        if back.overlap(hull(front)):
            high = front.parent.location.y
        else:
            low = front.parent.location.y
    front.parent.location.y = low
    bpy.context.view_layer.update()
    assert not back.overlap(hull(front))

    # The duvet turns over a soft rolled hem and falls past the mattress.
    def quilt(u, v):
        x = -1.54 + 0.898 * u
        a = max(0, (u - 0.925) / 0.075)
        x += 0.084 * sin(a * pi * 0.59)
        z = 0.961 - 0.206 * a**4.4
        y = -1.32 + 1.619 * min(v / 0.84, 1)
        t = max(0, (v - 0.84) / 0.16)
        y += 0.030 * sin(t * pi)
        y += 0.023 * sin(17 * u + 2) + 0.009 * sin(32 * u + 1)
        z += 0.032 * (1 - cos(t * pi))
        z += 0.014 * sin(24 * u + 9 * v + 0.61 * sin(13 * v)) + 0.009 * cos(
            47 * u - 5 * v + 1.2 * sin(17 * v)
        )
        z += 0.004 * sin(37 * v + 18 * u) * sin(34 * u - 11 * v)
        z += 0.016 * exp(-(((u - 0.86 + 0.046 * sin(10 * v)) / 0.039) ** 2))
        return (x, y, z)

    duvet = grid(
        "Eiderdown", "Sateen", quilt, 104, 75, uvfn=lambda u, v: (u * 4, v * 7)
    )

    # Rounded stuffed edge compresses to the sheet beneath the turned hem.
    def hem(u, v):
        x, y, z = quilt(u, 0.84)
        bottom = min(z - 0.002, 0.905)
        return (x, y + 0.007 * sin(pi * v), bottom + (z - bottom) * v)

    grid("Padded hem", "Sateen", hem, 104, 6, uvfn=lambda u, v: (u * 4, v * 0.23))
    grid(
        "Turnback",
        "Sateen",
        lambda u, v: V(quilt(u, 1)) + V((0, -0.089 * v, -0.022 * v * v)),
        104,
        12,
        uvfn=lambda u, v: (u * 4, 7 + 0.36 * v),
    )

    # Rebated painted sash and curtain. One Pane node controls all glass.
    left, right = -0.521, 1.355
    centre = (left + right) / 2
    for start, end in ((-3, left), (right, 3)):
        box("Wall", "Plaster", ((start + end) / 2, 1.082, 1.5), (end - start, 0.14, 3))
    for z, h in ((0.362, 0.724), (2.702, 0.596)):
        box("Wall", "Plaster", (centre, 1.082, z), (right - left, 0.14, h))
    box("Floor", "Walnut", (0, -1, -0.04), (6, 5, 0.08))
    box("Sill", "Trim", (centre, 1.006, 0.743), (1.876, 0.192, 0.038), 0.004)
    for x in (left + 0.032, right - 0.032):
        box("Casing", "Trim", (x, 1.026, 1.58), (0.064, 0.119, 1.636), 0.003)
    for z in (0.79, 2.37):
        box(
            "Rail",
            "Trim",
            (centre, 1.034, z),
            (right - left - 0.128, 0.102, 0.056),
            0.003,
        )
    for x in (left + 0.081, -0.307, 0.121, 0.465, 0.809, right - 0.081):
        box("Muntin", "Trim", (x, 1.025, 1.58), (0.022, 0.052, 1.524), 0.002)
        box("Bead", "Trim", (x, 1.053, 1.58), (0.033, 0.004, 1.524), 0.001)
    panel(
        "Pane",
        "glass",
        None,
        (centre, 1.059, 1.58),
        right - left - 0.128,
        1.524,
        0.001,
        steps=1,
    )

    def drape(u, v):
        phase = (
            2 * pi * (2 * u + 0.038 * sin(11 * u + 4 * v) + 0.082 * sin(6 * v + u * 3))
        )
        return (
            -0.573 + 0.111 * u + 0.016 * sin(5 * v + 2 * u),
            0.910
            + 0.025 * cos(phase)
            + 0.006 * sin(2 * phase + 0.7)
            + 0.011 * sin(11 * u + v),
            0.78 + 1.79 * v + 0.004 * cos(phase),
        )

    grid("Gathered flax", "Oat", drape, 104, 24, uvfn=lambda u, v: (u * 2.1, v * 5))

    eye = (-0.326, 0.06, 1.114)
    focus = (-0.425, 0.412, 1.006)
    cam = obj("View", bpy.data.cameras.new("Bedroom"), at=eye)
    cam.data.clip_start = 0.003
    cam.rotation_euler = (V(focus) - V(eye)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = 31.5
    cam["focus"] = [focus[0], focus[2], -focus[1]]
    sc.camera = cam
    draft = os.getenv("PHONE_DRAFT")
    sc.render.resolution_x, sc.render.resolution_y = (
        (960, 540) if draft else (1920, 1080)
    )
    sc.render.resolution_percentage = 100
    if os.getenv("PHONE_CONTACTS"):
        dg = bpy.context.evaluated_depsgraph_get()
        solids = {}
        for ob in sc.objects:
            if ob.type != "MESH":
                continue
            m = ob.evaluated_get(dg).data
            pts = [ob.matrix_world @ p.co for p in m.vertices]
            limits = [(min(a), max(a)) for a in zip(*pts)]
            if ob.name.startswith(("Down pillow", "Lumbar", "Eiderdown")):
                print(ob.name, limits)
            bvh = BVHTree.FromPolygons(pts, [tuple(f.vertices) for f in m.polygons])
            for other, (bounds, tree) in solids.items():
                if min(
                    min(h, k) - max(l, j) for (l, h), (j, k) in zip(limits, bounds)
                ) > 0.00001 and bvh.overlap(tree):
                    print("Contact or intersection", other, ob.name)
            solids[ob.name] = limits, bvh
    assert not hull(duvet).overlap(hull(front))
    bpy.ops.export_scene.gltf(
        filepath=str(model),
        export_format="GLB",
        export_cameras=True,
        export_extras=True,
        export_yup=True,
        export_apply=True,
        export_image_format="AUTO",
    )
    verify()
    for name in ("Pane", "DIFFUSE_COVER"):
        bpy.data.objects[name].hide_render = True
    sc.world = bpy.data.worlds.new("Twilight")
    sc.world.node_tree.nodes.get("Background").inputs[0].default_value = (
        0.018,
        0.027,
        0.055,
        1,
    )

    def softbox(pos, target, power, size, tint):
        data = bpy.data.lights.new("Area", "AREA")
        data.energy = power
        data.color = tint
        data.size = size
        o = obj("Softbox", data, at=pos)
        o.rotation_euler = (V(target) - V(pos)).to_track_quat("-Z", "Y").to_euler()

    softbox((0.04, 1.184, 1.41), (-0.47, 0.39, 0.98), 18, 0.53, (0.22, 0.43, 1))
    softbox((-0.16, 0.30, 1.34), focus, 0.38, 0.17, (1, 0.62, 0.37))
    softbox((-0.86, -0.06, 1.48), focus, 1.20, 0.68, (0.48, 0.62, 1))
    softbox((-0.46, 0.36, 1.04), (-0.56, 0.26, 0.928), 0.285, 0.109, (0.73, 0.85, 1))
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = (V(eye) - V((-0.46, 0.403, 1.02))).length
    cam.data.dof.aperture_fstop = 30
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 4 if draft else 32
    sc.cycles.adaptive_threshold = 0.02
    sc.cycles.max_bounces = 5
    sc.cycles.use_denoising = True
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.filepath = str(shot)
    bpy.ops.render.render(write_still=True)
    subprocess.run([python, __file__, "--poster"], check=True)
