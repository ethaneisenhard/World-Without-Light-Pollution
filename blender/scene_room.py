"""Run blender -b --python-exit-code 1 -P blender/scene_room.py.
Host Python (ROOM_PYTHON) uses Pillow and NumPy. The processed 1K maps
are kept for offline builds. Missing sets are fetched from Poly Haven (CC0).
"""

import json
import os
import struct
import subprocess
import sys
from math import cos, exp, pi, sin
from pathlib import Path

root = Path(__file__).resolve().parent
maps = root / "maps_room"
public = root.parent / "public"
model = public / "models/room.glb"
render = root / "render-room.png"
thumb = public / "textures/thumb-room.jpg"

assets = {
    "oak": "oak_wood_planks",
    "walnut": "american_walnut_veneer",
    "linen": "rough_linen",
    "wool": "poly_wool_herringbone",
    "plaster": "white_plaster_02",
}


def textures():
    import hashlib
    import io
    from concurrent.futures import ThreadPoolExecutor

    import numpy as np
    from PIL import Image

    maps.mkdir(exist_ok=True)

    def fetch(url):
        return subprocess.check_output(
            ["curl", "-fsSL", "--max-time", "35", "--retry", "2", url]
        )

    def material_maps(kind):
        targets = [maps / f"{kind}-{i}.jpg" for i in ("color", "normal", "arm")]
        if all(p.exists() for p in targets):
            return
        info = json.loads(fetch("https://api.polyhaven.com/files/" + assets[kind]))
        for channel, path in zip(("Diffuse", "nor_gl", "arm"), targets):
            if path.exists():
                continue
            data = info[channel]["1k"]["jpg"]
            file = fetch(data["url"])
            assert (
                len(file) == data["size"]
                and hashlib.md5(file).hexdigest() == data["md5"]
            )
            im = Image.open(io.BytesIO(file)).convert("RGB")
            print(path.name, im.size, flush=True)
            im = im.resize((1024, 1024), Image.Resampling.LANCZOS)
            a = np.array(im, dtype=float)
            if channel == "Diffuse":
                if kind in ("linen", "wool", "plaster"):
                    l = a.mean(axis=2)
                    l = (l - l.mean()) * {"linen": 1.1, "wool": 1.2, "plaster": 0.55}[
                        kind
                    ] + 213
                    a = np.repeat(l[:, :, None], 3, axis=2)
            elif channel == "nor_gl":
                a = (a - 127.5) * {
                    "linen": 0.55,
                    "wool": 0.6,
                    "plaster": 0.32,
                    "oak": 0.85,
                    "walnut": 0.75,
                }[kind]
                a[:, :, 2] = np.sqrt(
                    np.maximum(0, 127.5**2 - (a[:, :, :2] ** 2).sum(axis=2))
                )
                a += 127.5
            else:
                a[:, :, 1] = (a[:, :, 1] - a[:, :, 1].mean()) * 0.63 + {
                    "linen": 211,
                    "wool": 223,
                    "plaster": 197,
                    "oak": 112,
                    "walnut": 105,
                }[kind]
                a[:, :, 0] = 255
                a[:, :, 2] = 0
            Image.fromarray(np.uint8(a.clip(0, 255))).save(
                path, quality=71 if channel == "arm" else 86, optimize=True
            )

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(material_maps, assets))

    # The drum is 25.2 cm tall with a 24 cm UV repeat. Approximate source
    # falloff through the weave in the real-time emissive texture.
    if not (maps / "transmission.jpg").exists():
        linen = np.asarray(
            Image.open(maps / "linen-color.jpg").convert("L").resize((512, 512)),
            dtype=float,
        )
        dz = (np.arange(512)[:, None] / 512 - 0.475) * 0.24
        attenuation = (1 + (dz / 0.173) ** 2) ** -1.5
        Image.fromarray(np.uint8(linen * attenuation)).convert("RGB").save(
            maps / "transmission.jpg", quality=83, optimize=True
        )


if __name__ == "__main__" and sys.argv[1:] == ["--textures"]:
    textures()
    sys.exit()


def landscape():
    """Moonrise over an alpine lake, pigment and grain on matte stock."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(313)
    w, h = 1024, 550
    y, x = np.mgrid[:h, :w]

    def noise(a, b):
        f = Image.fromarray(rng.normal(size=(b, a)).astype("f"))
        return np.asarray(f.resize((w, h), Image.Resampling.BICUBIC))

    mist = sum(0.72**i * noise(5 << i, 16 << i) for i in range(7))
    r = np.hypot(x - 668, y - 162)
    sky = np.clip((y + mist * 10) / 310, 0, 1) ** 1.28
    col = np.array([19, 37, 69]) + sky[:, :, None] * [208, 129, 77]
    col += np.exp(-r[:, :, None] / 110) * [110, 86, 37]
    col[r < 44] = np.array([255, 238, 197]) + mist[r < 44, None] * 4
    for i in range(5):
        ridge = (
            239 + i * 39 + 68 * np.sin(x[0] * 0.008 + i * 1.9) - abs(x[0] - 615) * 0.075
        )
        ridge += sum(24 * 0.57**j * noise(12 << j, 1)[0] for j in range(7))
        if i > 2:
            ridge -= rng.exponential(4, w)
        dz = y - ridge + mist * 3
        fog = np.clip(dz / 145, 0, 1) ** 2 * 0.53
        light = np.maximum(0, np.gradient(ridge)[None, :] * 0.15 + mist * 0.2) * np.exp(
            -abs(dz) / 18
        )
        mountain = (
            np.array([115, 115, 140])
            - np.array([23, 19, 17]) * i
            + (fog * 124 + light * 36)[:, :, None]
        )
        col = np.where((dz > 0)[:, :, None], mountain, col)
    ripples = noise(60, 500)
    reflect = col[np.clip((758 - y + 8 * ripples).astype(int), 0, 549), x]
    lake = (reflect * 0.72 + [9, 14, 22]) + ripples[:, :, None] * 9
    lake += np.maximum(
        0, ripples[:, :, None] * np.exp(-abs(x[:, :, None] - 668) / 43)
    ) * [170, 111, 51]
    col = np.where((y > 379)[:, :, None], lake, col)
    for i in range(2):
        shore = 528 + i * 95 - abs(x[0] - 610) * 0.22 + noise(24, 1)[0] * 7
        for k in range(w):
            n = int(rng.exponential(11))
            for t in range(-3, 4):
                if 0 <= k + t < w:
                    col[int(shore[k] - n * (1 - abs(t) / 4)) :, k + t] = [13, 26, 40]
    col += rng.normal(size=(h, w, 1)) * 5
    Image.fromarray(np.uint8(np.clip(col, 0, 255))).save(
        maps / "nocturne.jpg", quality=91
    )


def composite():
    import numpy as np
    from PIL import Image, ImageFilter

    rng = np.random.default_rng(71)
    shot = Image.open(render).convert("RGBA")
    w, h = shot.size
    y, x = np.mgrid[:h, :w]
    mask = np.asarray(shot)[:, :, 3] < 50
    assert mask.mean() > 0.04
    row, col = np.nonzero(mask)
    u = (x - col.mean()) / (col.max() - col.min())
    v = (y - row.mean()) / (row.max() - row.min())
    dust = np.array(
        Image.open(public / "textures/dust.webp").convert("RGB"), dtype=float
    )
    sky = (
        dust[
            np.clip(
                ((v * 0.49 + 0.514) * dust.shape[0]).astype(int), 0, dust.shape[0] - 1
            ),
            np.clip(
                ((u * 0.39 + 0.422) * dust.shape[1]).astype(int), 0, dust.shape[1] - 1
            ),
        ]
        * 1.27
    )
    sky += [6, 14, 31] + np.exp((v[:, :, None] - 0.5) * 4) * [41, 61, 82]
    for count, size in [(5300, 135), (680, 250)]:
        j, i = rng.integers(h, size=count), rng.integers(w, size=count)
        sky[j, i] += rng.uniform(0, size, (count, 1)) * [0.9, 0.95, 1]

    def rgb(a):
        return Image.fromarray(np.uint8(np.clip(a, 0, 255)))

    out = Image.alpha_composite(rgb(sky).convert("RGBA"), shot).convert("RGB")
    bright = out.point(lambda x: max(x - 184, 0))
    out = rgb(
        np.asarray(out, dtype=float)
        + np.asarray(bright.filter(ImageFilter.GaussianBlur(w / 145))) * 0.44
    )
    out.resize((960, 540), Image.Resampling.LANCZOS).save(
        thumb, quality=96, subsampling=0
    )


if sys.argv[1:] == ["--landscape"]:
    landscape()
    sys.exit()
if sys.argv[1:] == ["--composite"]:
    composite()
    sys.exit()

import itertools

import bmesh
import bpy
from mathutils import Vector as V

host = os.getenv("ROOM_PYTHON", "python3")


def process(mode):
    subprocess.run([host, str(Path(__file__).resolve()), mode], check=True)


process("--textures")
if not (maps / "nocturne.jpg").exists():
    process("--landscape")
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
mats = {}
scale = {}


def mat(name, rgb, kind=None, repeat=1, rough=0.52, metal=0, alpha=1):
    m = bpy.data.materials.new(name)
    mats[name] = m
    scale[name] = repeat
    tree = m.node_tree
    p = tree.nodes.get("Principled BSDF")
    link = tree.links.new

    def tex(file, linear=False):
        n = tree.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(str(maps / (file + ".jpg")), check_existing=True)
        if linear:
            n.image.colorspace_settings.name = "Non-Color"
        return n.outputs[0]

    p.inputs["Base Color"].default_value = (*rgb, 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    p.inputs["Alpha"].default_value = alpha
    if alpha < 1:
        m.surface_render_method = "BLENDED"
    if kind == "print":
        link(tex("nocturne"), p.inputs["Base Color"])
    elif kind:
        tint = tree.nodes.new("ShaderNodeMix")
        tint.data_type = "RGBA"
        tint.blend_type = "MULTIPLY"
        tint.inputs[0].default_value = 1
        tint.inputs[7].default_value = (*rgb, 1)
        link(tex(kind + "-color"), tint.inputs[6])
        link(tint.outputs[2], p.inputs["Base Color"])
        channels = tree.nodes.new("ShaderNodeSeparateColor")
        link(tex(kind + "-arm", True), channels.inputs[0])
        link(channels.outputs[1], p.inputs["Roughness"])
        link(channels.outputs[2], p.inputs["Metallic"])
        normal = tree.nodes.new("ShaderNodeNormalMap")
        link(tex(kind + "-normal", True), normal.inputs["Color"])
        link(normal.outputs[0], p.inputs["Normal"])
    return p


mat("Smoked oak", (1, 0.9, 0.77), "oak", 1.51)
mat("Oiled walnut", (0.99, 0.564, 0.325), "walnut", 0.92)
mat("Mist", (0.50, 0.58, 0.64), "plaster", 2.6)
mat("Chalk", (0.84, 0.79, 0.685), "plaster", 2.2)
mat("Enamel", (0.72, 0.66, 0.55), rough=0.34)
mat("Linen", (0.97, 0.857, 0.691), "linen", 0.32)
mat("Flax", (0.73, 0.58, 0.413), "linen", 0.44)
mat("Porcelain", (0.99, 0.98, 0.92), "linen", 0.33)
mat("Petrol", (0.053, 0.161, 0.17), "wool", 0.49)
mat("Storm", (0.073, 0.155, 0.215), "wool", 0.43)
mat("Clay", (0.59, 0.204, 0.094), "linen", 0.35)
mat("Wheat", (0.79, 0.64, 0.476), "wool", 0.42)
mat("Tobacco", (0.61, 0.362, 0.168), "wool", 0.42)
mat("Nocturne", (1, 1, 1), "print", rough=0.88)
mat("Brass", (0.75, 0.433, 0.141), rough=0.29, metal=0.89)
mat("Ebony", (0.018, 0.014, 0.013), rough=0.45)
mat("Celadon", (0.158, 0.309, 0.26), rough=0.205)
mat("Stoneware", (0.69, 0.59, 0.427), rough=0.194)
mat("Burgundy", (0.205, 0.035, 0.025))
mat("glass", (0.47, 0.62, 0.72), rough=0.127, alpha=0.115)
mat("window", (0.035, 0.071, 0.104), rough=0.17, alpha=0.145)
mat("frost", (0.93, 0.86, 0.765), rough=0.39, alpha=0.75)
filament = mat("Incandescent", (1, 0.673, 0.26))
filament.inputs["Emission Color"].default_value = (1, 0.504, 0.19, 1)
filament.inputs["Emission Strength"].default_value = 55
core = mat("Filament glow", (1, 0.82, 0.56), rough=0.28, alpha=0.72)
core.inputs["Emission Color"].default_value = (1, 0.579, 0.195, 1)
core.inputs["Emission Strength"].default_value = 11
shade_shader = mat("Drum", (0.99, 0.83, 0.56), "linen", 0.24)


def obj(name, data=None, parent=None):
    o = bpy.data.objects.new(name, data)
    sc.collection.objects.link(o)
    o.parent = parent
    return o


def mesh(m, pts, faces, name=None, parent=None, smooth=True, uv=None, bev=0):
    d = bpy.data.meshes.new(name or m)
    d.from_pydata(pts, [], faces)
    if bev:
        bm = bmesh.new()
        bm.from_mesh(d)
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=bev,
            segments=3 if bev > 0.015 else 2,
            affect="EDGES",
        )
        bm.to_mesh(d)
        bm.free()
    d.update()
    layer = d.uv_layers.new()
    for face in d.polygons:
        face.use_smooth = smooth
        axis = max(range(3), key=lambda i: abs(face.normal[i]))
        for j in face.loop_indices:
            k = d.loops[j].vertex_index
            v = d.vertices[k].co / scale[m]
            layer.data[j].uv = (
                uv[k] if uv else (v[1 if axis == 0 else 0], v[1 if axis == 2 else 2])
            )
    d.materials.append(mats[m])
    return obj(name or m, d, parent)


def box(m, pos, size, b=0, parent=None, name=None):
    p = [
        tuple(pos[i] + xyz[i] * size[i] / 2 for i in range(3))
        for z in (-1, 1)
        for xyz in ((-1, -1, z), (1, -1, z), (1, 1, z), (-1, 1, z))
    ]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7)] + [
        (i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)
    ]
    return mesh(m, p, faces, name, parent, False, bev=b)


def grid(m, fn, n, h, w, d, name=None, parent=None):
    pts = [fn(i / n, j / h) for j in range(h + 1) for i in range(n + 1)]
    uv = [
        (i / n * w / scale[m], j / h * d / scale[m])
        for j in range(h + 1)
        for i in range(n + 1)
    ]
    f = [
        (k, k + 1, k + n + 2, k + n + 1)
        for j in range(h)
        for k in range(j * (n + 1), j * (n + 1) + n)
    ]
    return mesh(m, pts, f, name, parent, uv=uv)


def lathe(m, x, y, profile, parent=None, name=None, n=32):
    def point(u, v):
        r, z = profile[round(v * (len(profile) - 1))]
        return (
            x + max(0.00005, r) * cos(2 * pi * u),
            y + max(0.00005, r) * sin(2 * pi * u),
            z,
        )

    return grid(
        m,
        point,
        n,
        len(profile) - 1,
        max(r for r, z in profile) * 2 * pi,
        max(z for r, z in profile) - min(z for r, z in profile),
        name,
        parent,
    )


def tube(m, points, r, parent=None, n=7, name=None):
    path = list(map(V, points))
    length = sum((a - b).length for a, b in itertools.pairwise(path))
    frames = []
    for i in range(len(path)):
        t = (path[min(i + 1, len(path) - 1)] - path[max(0, i - 1)]).normalized()
        a = (
            t.orthogonal().normalized()
            if not frames
            else (frames[-1][0] - t.dot(frames[-1][0]) * t).normalized()
        )
        frames.append((a, t.cross(a)))

    def point(u, v):
        i = round(v * (len(path) - 1))
        a, b = frames[i]
        return path[i] + r * (cos(2 * pi * u) * a + sin(2 * pi * u) * b)

    return grid(m, point, n, len(path) - 1, r * 2 * pi, length, name, parent)


def rod(m, a, b, r, parent=None, n=12):
    return tube(m, [a, b], r, parent, n)


def ring(m, x, y, z, r, t, parent=None, vertical=False, n=28):
    tube(
        m,
        [
            (
                x if vertical else x + r * cos(i * 2 * pi / n),
                y + r * sin(i * 2 * pi / n),
                z + r * cos(i * 2 * pi / n) if vertical else z,
            )
            for i in range(n + 1)
        ],
        t,
        parent,
        6,
    )


def disc(m, x, y, z, r, h, parent=None, n=28):
    return lathe(
        m,
        x,
        y,
        [
            (0, z),
            (r - 0.002, z),
            (r, z + 0.001),
            (r, z + h - 0.001),
            (r - 0.002, z + h),
            (0, z + h),
        ],
        parent,
        n=n,
    )


wood = "Oiled walnut"
oak = "Smoked oak"
trim = "Enamel"
brass = "Brass"
X = 1.39


def architecture():
    # Open at the camera, with inward facing single surfaces for orbiting.
    for m in (oak, "Chalk", "Mist"):
        mats[m].use_backface_culling = True
    grid(oak, lambda u, v: (8 * u - 4, 10 * v - 7.78, 0), 1, 1, 8, 10, "Floor")
    grid("Chalk", lambda u, v: (4 - 8 * u, 10 * v - 7.78, 3.36), 1, 1, 8, 10, "Ceiling")
    c = -1.51
    for s in (-1, 1):
        grid(
            "Mist",
            lambda u, v, s=s: (4 * s, 2.22 - 10 * (u if s > 0 else 1 - u), 3.36 * v),
            1,
            1,
            10,
            3.36,
        )
        edge = c + 1.27 * s
        box("Mist", ((4 * s + edge) / 2, 2.355, 1.68), (abs(4 * s - edge), 0.27, 3.36))
        box(trim, (edge + s * 0.039, 2.195, 1.688), (0.094, 0.05, 2.244), 0.005)
        box(trim, (edge + s * 0.071, 2.164, 1.688), (0.023, 0.019, 2.244), 0.004)
        box(trim, (edge - s * 0.035, 2.345, 1.688), (0.07, 0.25, 2.244), 0.005)
        box(trim, (edge - s * 0.092, 2.409, 1.688), (0.046, 0.09, 2.12), 0.004)
        box(trim, (c + 0.389 * s, 2.402, 1.688), (0.037, 0.094, 2.12), 0.004)
        for dx in (-0.023, 0.023):
            box(trim, (c + 0.389 * s + dx, 2.39, 1.688), (0.011, 0.034, 2.12), 0.003)
    for z, height in [(0.283, 0.566), (3.085, 0.55)]:
        box("Mist", (c, 2.355, z), (2.54, 0.27, height))
    for z, thick, h in [
        (0.075, 0.035, 0.15),
        (0.153, 0.043, 0.018),
        (0.168, 0.025, 0.016),
        (3.311, 0.105, 0.098),
        (3.248, 0.061, 0.028),
        (3.227, 0.032, 0.016),
        (3.343, 0.154, 0.034),
    ]:
        box(trim, (0, 2.22 - thick / 2, z), (8, thick, h), 0.005)
        for s in (-1, 1):
            box(trim, ((4 - thick / 2) * s, -2.78, z), (thick, 10, h), 0.005)
    for z in (0.607, 2.769):
        box(trim, (c, 2.341, z), (2.42, 0.24, 0.082), 0.006)
    box(trim, (c, 2.194, 2.855), (2.714, 0.052, 0.09), 0.005)
    box(trim, (c, 2.161, 2.892), (2.74, 0.019, 0.023), 0.004)
    box(trim, (c, 2.24, 0.56), (2.83, 0.44, 0.055), 0.008)
    box(trim, (c, 2.182, 0.488), (2.66, 0.076, 0.09), 0.005)
    box(trim, (c, 2.386, 1.703), (2.32, 0.116, 0.053), 0.004)
    box(trim, (c, 2.317, 1.716), (2.32, 0.031, 0.017), 0.003)
    grid(
        "window",
        lambda u, v: (c + 2.34 * (u - 0.5), 2.455, 0.64 + 2.1 * v),
        1,
        1,
        1,
        1,
        "Pane",
    )
    rod(brass, (c - 1.714, 1.895, 3.026), (c + 1.714, 1.895, 3.026), 0.016)
    for s in (-1, 1):
        xp = c + s * 1.593
        rod(brass, (xp, 1.895, 3.026), (xp, 2.22, 3.026), 0.012)
        rod(brass, (xp, 2.195, 3.026), (xp, 2.22, 3.026), 0.043)
        rod(brass, (c + s * 1.66, 1.895, 3.026), (c + s * 1.715, 1.895, 3.026), 0.026)

        def curtain(u, v, s=s):
            phase = 2 * pi * 6 * u + (0.58 * sin(u * 10 + 2 * v) + 0.6 * sin(5 * v)) * (
                1 - v
            )
            amp = 0.054 + 0.011 * sin(11 * u + v) + 0.012 * (1 - v)
            return (
                c + s * (0.966 + 0.56 * u + (0.132 * u - 0.108) * (1 - v) ** 2),
                1.895
                + amp * sin(phase)
                + 0.015 * sin(18 * u + 2 * v) * (1 - v)
                + 0.008 * sin(phase * 2),
                0.028
                + 2.951 * v
                + 0.011 * cos(phase) * (1 - v)
                + 0.01 * (cos(phase) - 1) * v**8,
            )

        grid("Flax", curtain, 72, 22, 1.48, 2.95, "Drapery")
        for i in range(7):
            a = curtain(i / 6, 1)
            ring(brass, a[0], 1.895, 3.021, 0.032, 0.004, vertical=True, n=14)
            rod(brass, a, (a[0], 1.895, 2.993), 0.004, n=6)
        for v in (0.017, 0.968):
            tube("Flax", [curtain(i / 72, v) for i in range(73)], 0.002, n=4)
    # Raised lip, oak rails, linen mount and print on a recessed back.
    z = 2.158
    box(trim, (X, 2.203, z), (1.51, 0.034, 0.89), 0.003)
    for s in (-1, 1):
        box(oak, (X, 2.187, z + s * 0.464), (1.59, 0.066, 0.038), 0.004)
        box(oak, (X + s * 0.774, 2.187, z), (0.039, 0.066, 0.89), 0.004)
        box(wood, (X, 2.178, z + s * 0.441), (1.51, 0.027, 0.008), 0.001)
        box(wood, (X + s * 0.75, 2.178, z), (0.01, 0.027, 0.879), 0.001)
    grid(
        "Nocturne",
        lambda u, v: (X + (u - 0.5) * 1.333, 2.184, z + (v - 0.5) * 0.716),
        1,
        1,
        1,
        1,
        "Moonrise",
    )


def furniture():
    # Hand-bound wool rug. Rear legs stand on oak, front legs on the pile.
    box("Wheat", (0.5, -0.565, 0.008), (4.21, 2.87, 0.016), 0.007)
    for s in (-1, 1):
        for inset, t, m in (
            (0.037, 0.018, "Storm"),
            (0.09, 0.049, "Storm"),
            (0.133, 0.007, "Tobacco"),
        ):
            box(
                m,
                (0.5, -0.565 + s * (1.435 - inset), 0.0166),
                (4.21 - inset * 2 + t, t, 0.001),
            )
            box(
                m,
                (0.5 + s * (2.105 - inset), -0.565, 0.0166),
                (t, 2.87 - inset * 2 - t, 0.001),
            )
        for y, h in [(-0.156, 0.016), (1.763, 0)]:
            lathe(
                wood,
                X + 0.898 * s,
                y,
                [(0.038, h), (0.041, h + 0.014), (0.061, 0.198)],
                n=16,
            )
            disc(brass, X + 0.898 * s, y, h, 0.039, 0.01, n=16)
    box(wood, (X, 0.836, 0.263), (2.054, 2.202, 0.15), 0.021)
    box("Petrol", (X, 0.836, 0.363), (2.04, 2.184, 0.114), 0.039)
    box("Porcelain", (X, 0.837, 0.525), (1.994, 2.142, 0.21), 0.076)
    box(wood, (X, 2.026, 0.848), (2.259, 0.133, 1.384), 0.05)
    box("Petrol", (X, 1.934, 1.021), (2.158, 0.081, 0.945), 0.036)
    for i in range(8):
        box(
            "Petrol", (X + (i - 3.5) * 0.267, 1.875, 1.044), (0.266, 0.108, 0.867), 0.05
        )
    x = 3.036
    for s in (-1, 1):
        for j in (-1, 1):
            lathe(
                wood,
                x + 0.283 * s,
                1.54 + 0.243 * j,
                [(0.022, 0), (0.023, 0.021), (0.039, 0.207)],
                n=12,
            )
    box(wood, (x, 1.54, 0.433), (0.72, 0.642, 0.476), 0.012)
    box(wood, (x, 1.54, 0.686), (0.755, 0.692, 0.04), 0.009)
    box("Ebony", (x, 1.211, 0.433), (0.674, 0.02, 0.432))
    for s in (-1, 1):
        box(wood, (x + 0.35 * s, 1.191, 0.433), (0.025, 0.065, 0.47), 0.004)
        z = 0.433 + 0.107 * s
        box(wood, (x, 1.187, z), (0.657, 0.031, 0.205), 0.005)
        for dx in (-0.07, 0.07):
            rod(brass, (x + dx, 1.172, z), (x + dx, 1.138, z), 0.008)
        rod(brass, (x - 0.093, 1.138, z), (x + 0.093, 1.138, z), 0.009)
    for i, m in enumerate(("Burgundy", "Storm", "Tobacco")):
        z = 0.706 + 0.037 * i
        a = x - 0.204 + 0.012 * i
        w = 0.275 - 0.018 * i
        for j in (0, 0.033):
            box(m, (a, 1.364, z + 0.002 + j), (w, 0.184, 0.004), 0.001)
        box(trim, (a, 1.367, z + 0.0185), (w - 0.011, 0.168, 0.029), 0.002)
        box(m, (a, 1.28, z + 0.0185), (w, 0.017, 0.036), 0.005)
        for s in (-1, 1):
            box(
                brass,
                (a + s * (w / 2 - 0.021), 1.271, z + 0.0185),
                (0.004, 0.0015, 0.027),
            )
        for j in range(2):
            box(
                brass,
                (a, 1.271, z + 0.015 + 0.008 * j),
                (0.071 - 0.032 * j, 0.0015, 0.002),
            )
    a, b = 3.234, 1.286
    disc(wood, a, b, 0.706, 0.075, 0.009)
    lathe(
        "Stoneware",
        a,
        b,
        [
            (0, 0.715),
            (0.035, 0.715),
            (0.041, 0.72),
            (0.045, 0.741),
            (0.045, 0.817),
            (0.043, 0.82),
            (0.04, 0.818),
            (0.039, 0.738),
            (0.032, 0.728),
            (0, 0.728),
        ],
    )
    tube(
        "Stoneware",
        [
            (a + 0.04 + 0.032 * sin(i * pi / 14), b, 0.766 + 0.028 * cos(i * pi / 14))
            for i in range(15)
        ],
        0.006,
    )
    disc("Ebony", a, b, 0.793, 0.04, 0.003)


def pillow(x, y, z, w, h, t, lean, m, angle=0):
    # Two filled panels pulled into a shared corded perimeter.
    def point(u, v, side):
        a, b = 2 * u - 1, 2 * v - 1
        xx = 0.5 * w * a * (1 - 0.053 * b * b + 0.017 * sin(9 * b + a))
        zz = 0.5 * h * b * (1 - 0.066 * a * a + 0.021 * sin(9 * a + b))
        q = max(0, (1 - a * a) * (1 - b * b)) ** 0.51
        wrinkle = 0.036 * (
            a**4 * sin(27 * b + 5 * a) + b**4 * sin(32 * a + 6 * b)
        ) + 0.01 * sin(5 * a + 2 * b)
        yy = (
            side * (0.5 * t * q + wrinkle * q**0.45)
            + 0.012 * sin(3 * a + 5 * b) * b * b
        )
        yp = yy * cos(lean) + zz * sin(lean)
        return (
            x + xx * cos(angle) - yp * sin(angle),
            y + yp * cos(angle) + xx * sin(angle),
            max(0.631, z + zz * cos(lean) - yy * sin(lean)),
        )

    for sign in (-1, 1):
        grid(
            m,
            lambda u, v, sign=sign: point(u if sign < 0 else 1 - u, v, sign),
            29,
            19,
            w,
            h,
            "Envelope",
        )
    path = []
    for a, b in (
        ((0, 0), (1, 0)),
        ((1, 0), (1, 1)),
        ((1, 1), (0, 1)),
        ((0, 1), (0, 0)),
    ):
        path.extend(
            point(a[0] + (b[0] - a[0]) * i / 20, a[1] + (b[1] - a[1]) * i / 20, 0)
            for i in range(20)
        )
    tube(m, path + [path[0]], 0.0036, n=5)


def bedding():
    for s in (-1, 1):
        pillow(
            X + 0.494 * s,
            1.649,
            0.906 + 0.011 * s,
            0.965,
            0.62,
            0.272,
            0.54 + 0.044 * s,
            "Porcelain",
            -0.026 * s,
        )
        pillow(
            X + 0.424 * s,
            1.343,
            0.829 + 0.009 * s,
            0.804,
            0.482,
            0.24,
            0.465 - 0.05 * s,
            "Flax",
            0.055 * s,
        )
    pillow(X - 0.027, 1.094, 0.856, 0.62, 0.338, 0.18, 0.314, "Clay", -0.05)
    # The central panel rolls through a quarter-circle into a flared skirt.
    # At the foot, fan out azimuthally around the two mattress corners.
    W = 0.904
    F = -0.139

    def pos(x, y, a, t):
        dx, dy = sin(a), -cos(a)
        q = min(1, t * 2.4) * pi / 2
        fall = max(0, t - 1 / 2.4) * 1.715
        phase = x + 1.37 * y + 0.155 * a
        flute = (
            0.024 * sin(16 * phase + 2 * t)
            + 0.016 * sin(27 * phase + t)
            + 0.009 * cos(44 * phase - 2 * t)
            + 0.013 * sin(7 * phase)
        )
        radius = 0.196 * sin(q) + fall * 0.049 + (0.35 + 0.65 * fall) * sin(q) * flute
        u, v = x + radius * dx, y + radius * dy
        wr = (
            0.012 * cos(12 * u + 8 * v)
            + 0.008 * sin(20 * v + 2 * cos(9 * u))
            + 0.004 * sin(31 * u + 9 * v)
        )
        wr += 0.004 * cos(41 * v + 3 * sin(6 * u + v)) + 0.003 * sin(
            59 * u + 17 * v + sin(18 * v)
        )
        # Local creases radiating from the two side tucks.
        for b, k, c in (
            (-0.67, 0.64, 0.31),
            (0.76, 0.29, -0.43),
            (-0.24, 0.31, -0.13),
            (0.6, 0.913, 0.26),
        ):
            d = v - k - c * (u - b) + 0.25 * (u - b) ** 2
            wr += (
                0.022
                * exp(-(((u - b) / 0.39) ** 2))
                * (exp(-((d / 0.059) ** 2)) - 0.52 * exp(-(((d - 0.047) / 0.029) ** 2)))
            )
        roll = exp(-(((y - 0.876) / 0.089) ** 2)) * 0.054
        z = (
            0.724
            + 0.196 * (cos(q) - 1)
            - fall
            * (
                0.261
                + 0.018 * sin(11 * phase)
                + 0.013 * cos(19 * phase)
                + 0.025 * sin(4 * phase)
            )
        )
        z += (wr + roll) * (0.19 + 0.81 * cos(q))
        v += (0.018 * sin(7 * u) + 0.008 * cos(19 * u)) * (max(0, y) ** 3)
        return V((X + u, v, z))

    nx, ny = 68, 44

    def plane(u, v):
        return pos(W * (2 * u - 1), F + 1.144 * v, 0, 0)

    grid("Linen", plane, nx, ny, 2 * W, 1.144, "Quilt")
    # Use the same sampling along each shared boundary.
    boundary = []
    for i in range(ny):
        boundary.append((-W, 1.005 - i * 1.144 / ny, -pi / 2))
    for i in range(14):
        boundary.append((-W, F, -pi / 2 + pi * i / 28))
    for i in range(nx):
        boundary.append((W * (2 * i / nx - 1), F, 0))
    for i in range(14):
        boundary.append((W, F, pi * i / 28))
    for i in range(ny + 1):
        boundary.append((W, F + 1.144 * i / ny, pi / 2))

    def skirt(u, v):
        return pos(*boundary[round(u * (len(boundary) - 1))], 1 - v)

    drape = grid("Linen", skirt, len(boundary) - 1, 22, 4.84, 0.59, "Waterfall")
    # Each quarter fan converges on a single vertex at the top of the skirt.
    bm = bmesh.new()
    bm.from_mesh(drape.data)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=0.00001)
    bm.to_mesh(drape.data)
    bm.free()
    tube("Linen", [pos(*p, 1) for p in boundary], 0.012, n=8)

    def cross(u, y, amount):
        f = (u - 0.5) * 3.008
        s = 1 if f > 0 else -1
        t = max(0, abs(f) - W) / 0.6
        q = min(1, t * 2.4) * pi / 2
        return pos(s * min(abs(f), W), y, s * pi / 2, t) + amount * V(
            (s * sin(q), 0, cos(q))
        )

    # Folded-back duvet cuff and wool throw follow the offset surface.
    for cuff, depth, begin, offset, m in [
        (True, 0.235, 0.776, 0.032, "Porcelain"),
        (False, 0.467, -0.093, 0.024, "Storm"),
    ]:

        def fold(u, v, extra=0, begin=begin, depth=depth, offset=offset):
            y = begin + depth * v + 0.021 * sin(5 * u + v) + 0.009 * cos(18 * u + v)
            a = (
                offset
                + 0.003 * sin(24 * u + 3 * v)
                + 0.004 * sin(13 * v + 6 * u)
                + 0.009 * sin(pi * v)
            )
            return cross(u, y, a + extra)

        if cuff:
            grid(m, fold, 100, 14, 3.008, depth, "Turnback")
        else:
            # Woven stripes are contiguous sections of the same sheet.
            for a, b, rows, dye in [
                (0, 0.07, 2, m),
                (0.07, 0.106, 1, "Tobacco"),
                (0.106, 0.148, 1, m),
                (0.148, 0.224, 2, "Tobacco"),
                (0.224, 0.27, 1, m),
                (0.27, 0.29, 1, "Tobacco"),
                (0.29, 1, 16, m),
            ]:
                grid(
                    dye,
                    lambda u, v, a=a, b=b: fold(u, a + (b - a) * v),
                    100,
                    rows,
                    3.008,
                    depth * (b - a),
                    "Herringbone",
                )
        for s in (0, 1):
            grid(
                m,
                lambda u, v, s=s, offset=offset: fold(u, s, -v * offset),
                100,
                1,
                3.008,
                offset,
            )
            grid(
                m,
                lambda u, v, s=s, offset=offset: fold(s, u, -v * offset),
                22,
                1,
                depth,
                offset,
            )
            tube(
                m, [fold(i / 100, s) for i in range(101)], 0.018 if cuff else 0.012, n=8
            )
            tube(m, [fold(s, i / 22) for i in range(23)], 0.016 if cuff else 0.012, n=7)


primary = obj("FIXTURE_PRIMARY")
alt = obj("FIXTURE_ALT")


def fixtures():
    x, y = 0.24, 0.26
    disc("Ebony", x, y, 3.313, 0.078, 0.047, primary)
    disc(brass, x, y, 3.305, 0.033, 0.008, primary)
    rod("Ebony", (x, y, 2.278), (x, y, 3.313), 0.005, primary)
    for s in (-1, 1):
        tube(
            "Flax",
            [
                (
                    x + s * 0.0046 * cos(i * 1.30),
                    y + s * 0.0046 * sin(i * 1.30),
                    2.278 + i * 0.00345,
                )
                for i in range(301)
            ],
            0.00085,
            primary,
            n=4,
        )

    def bulb(x, y, z, g, s):
        def profile(m, p, name=None):
            return lathe(m, x, y, [(r, z + s * h) for r, h in p], g, name)

        profile(
            brass,
            [
                (0.014, 0.047),
                (0.021, 0.047),
                (0.023, 0.049),
                (0.023, 0.059),
                (0.021, 0.062),
                (0.021, 0.112),
                (0.018, 0.119),
                (0.008, 0.121),
                (0.008, 0.138),
                (0, 0.138),
            ],
        )
        for h in (0.056, 0.064, 0.101, 0.107):
            ring(brass, x, y, z + s * h, 0.021, 0.0016, g)
        glass = profile(
            "glass",
            [
                (0, -0.031),
                (0.011, -0.029),
                (0.021, -0.023),
                (0.028, -0.014),
                (0.03, -0.006),
                (0.03, 0.003),
                (0.027, 0.014),
                (0.021, 0.024),
                (0.016, 0.035),
                (0.014, 0.048),
            ],
            "A19",
        )
        glass.visible_shadow = False
        # A luminous envelope keeps fine filament detail readable at phone size.
        envelope = profile(
            "Filament glow",
            [
                (0, -0.024),
                (0.013, -0.021),
                (0.021, -0.014),
                (0.024, -0.004),
                (0.022, 0.007),
                (0.017, 0.015),
                (0.011, 0.026),
                (0, 0.028),
            ],
            "EMISSIVE_SOURCE_core",
        )
        envelope.visible_shadow = False
        for j in range(4):
            a = j * pi / 2
            tube(
                "Incandescent",
                [
                    (x + 0.007 * cos(a), y + 0.007 * sin(a), z + s * 0.014),
                    (x + 0.011 * cos(a + 0.3), y + 0.011 * sin(a + 0.3), z - s * 0.011),
                ],
                0.00105,
                g,
                6,
                "EMISSIVE_SOURCE",
            )
        rod("glass", (x, y, z), (x, y, z + s * 0.047), 0.003, g)
        profile(
            "frost",
            [
                (0, -0.067),
                (0.027, -0.062),
                (0.046, -0.048),
                (0.059, -0.032),
                (0.066, -0.011),
                (0.066, 0.011),
                (0.06, 0.028),
                (0.046, 0.044),
                (0.023, 0.055),
            ],
            "DIFFUSE_COVER",
        )

    bulb(x, y, 2.14, primary, 1)
    x, y = 3.126, 1.51
    disc(brass, x, y, 0.706, 0.103, 0.012, alt)
    lathe(
        "Celadon",
        x,
        y,
        [
            (0, 0.718),
            (0.085, 0.718),
            (0.09, 0.726),
            (0.095, 0.756),
            (0.097, 0.793),
            (0.087, 0.833),
            (0.072, 0.856),
            (0.043, 0.88),
            (0.033, 0.906),
            (0.033, 0.929),
            (0, 0.929),
        ],
        alt,
        n=42,
    )
    disc(brass, x, y, 0.928, 0.034, 0.012, alt)
    rod(brass, (x, y, 0.94), (x, y, 1.011), 0.009, alt)
    bulb(x, y, 1.14, alt, -1)
    lathe("Drum", x, y, [(0.182, 1.014), (0.165, 1.266)], alt, "Shade", 56)
    for z, r in ((1.014, 0.182), (1.266, 0.165)):
        ring("Flax", x, y, z, r, 0.004, alt, n=56)
    for i in range(3):
        a = 2 * pi * i / 3
        rod(
            brass,
            (x + 0.021 * cos(a), y + 0.021 * sin(a), 1.054),
            (x + 0.182 * cos(a), y + 0.182 * sin(a), 1.014),
            0.002,
            alt,
        )


def verify():
    data = model.read_bytes()
    magic, version, length, n, typ = struct.unpack_from("<4sIII4s", data)
    assert (magic, version, length, typ) == (b"glTF", 2, len(data), b"JSON")
    doc = json.loads(data[20 : 20 + n])
    nodes = {o["name"]: o for o in doc["nodes"]}
    assert {
        "View",
        "FIXTURE_PRIMARY",
        "FIXTURE_ALT",
        "Shade",
        "Pane",
        "EMISSIVE_SOURCE",
        "DIFFUSE_COVER",
    } <= nodes.keys()
    assert len(doc["cameras"]) == 1 and len(nodes["View"]["extras"]["focus"]) == 3
    assert all(
        "TEXCOORD_0" in p["attributes"] for m in doc["meshes"] for p in m["primitives"]
    )
    assert doc["images"] and all(i.get("bufferView") is not None for i in doc["images"])
    assert any(
        "normalTexture" in m and "metallicRoughnessTexture" in m["pbrMetallicRoughness"]
        for m in doc["materials"]
    )
    assert 1500000 < len(data) < 4500000
    for m in doc["materials"]:
        if "normalTexture" in m:
            pbr = m["pbrMetallicRoughness"]
            assert all(
                k in pbr
                for k in (
                    "baseColorFactor",
                    "baseColorTexture",
                    "metallicRoughnessTexture",
                )
            )
    print(
        "Verified room glTF",
        len(data),
        "bytes",
        len(doc["images"]),
        "images",
        flush=True,
    )


def light(p, watts, c, size, target=None):
    data = bpy.data.lights.new("Light", "AREA" if target else "POINT")
    data.energy = watts
    data.color = c
    o = obj("Practical", data)
    o.location = p
    if target:
        data.shape = "DISK"
        data.size = size
        o.rotation_euler = (V(target) - V(p)).to_track_quat("-Z", "Y").to_euler()
    else:
        data.shadow_soft_size = size


architecture()
furniture()
bedding()
fixtures()
# Batch opaque details by material and fixture to reduce WebGL draw calls.
batches = {}
for o in sc.objects:
    if o.type != "MESH" or o.name.startswith(
        ("Pane", "Shade", "DIFFUSE_COVER", "EMISSIVE_SOURCE", "A19")
    ):
        continue
    # Preserve deep pleat occlusion under the viewer's unshadowed ambient fill.
    # The Cycles material ignores vertex colors and resolves this by path tracing.
    if o.name.startswith(("Drapery", "Envelope")):
        attr = o.data.color_attributes.new(
            name="Occlusion", type="BYTE_COLOR", domain="POINT"
        )
        for vertex in o.data.vertices:
            x, y, z = vertex.co
            if o.name.startswith("Drapery"):
                ao = min(1, max(0.38, 0.81 - 6.7 * (y - 1.895))) * min(
                    1, 0.51 + z * 2.5
                )
            else:
                ao = min(1, 0.4 + max(0, z - 0.63) * 2.5)
            attr.data[vertex.index].color = (ao, ao, ao, 1)
    batches.setdefault(
        (o.parent, o.data.materials[0], bool(o.data.color_attributes)), []
    ).append(o)
for group in batches.values():
    if len(group) > 1:
        with bpy.context.temp_override(
            active_object=group[0], selected_editable_objects=group
        ):
            bpy.ops.object.join()

cam = obj("View", bpy.data.cameras.new("Camera"))
cam.location = (-0.24, -4.91, 1.943)
target = (0.254, 0.69, 1.366)
cam.data.lens = 32.91
cam.data.clip_start = 0.012
cam.rotation_euler = (V(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
cam["focus"] = [target[0], target[2], -target[1]]
sc.camera = cam
sc.render.resolution_x = 1440
sc.render.resolution_y = 810
sc.render.resolution_percentage = int(os.getenv("ROOM_PERCENT", "100"))
sc.world = bpy.data.worlds.new("Night")
sc.world.node_tree.nodes.get("Background").inputs[0].default_value = (
    0.018,
    0.033,
    0.079,
    1,
)
# Three.js changes the emission tint at runtime. Modulate it with linen grain.
tree = mats["Drum"].node_tree
cloth = tree.nodes.new("ShaderNodeTexImage")
cloth.image = bpy.data.images.load(str(maps / "transmission.jpg"))
shade_link = tree.links.new(cloth.outputs[0], shade_shader.inputs["Emission Color"])
shade_shader.inputs["Emission Strength"].default_value = 4.1
bpy.ops.export_scene.gltf(
    filepath=str(model),
    export_format="GLB",
    export_cameras=True,
    export_extras=True,
    export_yup=True,
    export_image_format="JPEG",
    export_jpeg_quality=75,
    export_vertex_color="ACTIVE",
)
verify()
if os.getenv("ROOM_EXPORT_ONLY") == "1":
    sys.exit(0)
tree.links.remove(shade_link)
for o in sc.objects:
    if o.parent == primary or o.name.startswith("DIFFUSE_COVER") or o.name == "Pane":
        o.hide_render = True

# Poster illustrates the shielded setting with the bedside lamp on.
shade_shader.inputs["Emission Color"].default_value = (1, 0.482, 0.162, 1)
shade_shader.inputs["Emission Strength"].default_value = 4.4
bpy.data.objects["Shade"].visible_shadow = False
light((3.126, 1.51, 1.14), 37, (1, 0.462, 0.151), 0.098)
light((3.126, 1.51, 1.24), 12, (1, 0.5, 0.212), 0.263, (3.126, 1.65, 2.4))
light((-1.54, 2.56, 1.9), 124, (0.281, 0.469, 1), 2.03, (1, 0.04, 0.25))
light((-0.54, -2.25, 2.9), 62, (1, 0.676, 0.442), 3.8, (1, 1, 0.34))
sc.render.engine = "CYCLES"
sc.cycles.samples = int(os.getenv("ROOM_SAMPLES", "32"))
sc.cycles.max_bounces = 6
sc.cycles.use_denoising = True
sc.render.film_transparent = True
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGBA"
sc.render.filepath = str(render)
sc.view_settings.exposure = 0.3
sc.view_settings.look = "AgX - Medium High Contrast"
bpy.ops.render.render(write_still=True)
process("--composite")
