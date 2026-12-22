"""blender -b -t 6 --factory-startup -P blender/scene_street.py
Requires python3 (or PYTHON_STREET) with NumPy and Pillow. Bundled maps are
ready to render offline. To refresh, run python3 blender/scene_street.py fetch
and then python3 blender/scene_street.py prep. HERO=1 adds a diagnostic view.
Source material scans are CC0, https://polyhaven.com/a/<asset>.
"""

import hashlib
import json
import math
import os
import random
import struct
import subprocess
import sys
from math import cos, pi, sin, sqrt, tau
from pathlib import Path

root = Path(__file__).resolve().parent
maps = root / "maps_street"
public = root.parent / "public"
model = public / "models/street.glb"
shot = root / "render-street.png"
thumb = public / "textures/thumb-street.jpg"
scans = {
    "brick": "red_brick_03",
    "asphalt": "clean_asphalt",
    "slab": "brushed_concrete",
    "bark": "trident_maple_bark",
    "stucco": "plastered_wall",
}


def fetch(asset):
    def get(url):
        return subprocess.check_output(["curl", "-fsSL", "--max-time", "30", url])

    manifest = json.loads(get("https://api.polyhaven.com/files/" + asset))
    for channel in ("Diffuse", "nor_gl", "Rough"):
        meta = manifest[channel]["1k"]["jpg"]
        path = maps / (asset + "_" + channel + ".jpg")
        data = path.read_bytes() if path.exists() else get(meta["url"])
        assert len(data) == meta["size"] and hashlib.md5(data).hexdigest() == meta["md5"]
        if not path.exists():
            path.write_bytes(data)
        print(path.name, len(data), flush=True)


if __name__ == "__main__" and sys.argv[-1] == "fetch":
    from concurrent.futures import ThreadPoolExecutor

    maps.mkdir(exist_ok=True)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch, scans.values()))
    sys.exit()


def byte(x):
    return np.clip(x, 0, 255).astype("uint8")


def prep():
    rng = np.random.default_rng(71)

    def noise(n):
        a = rng.normal(size=(n, n)).astype("f")
        return np.asarray(
            Image.fromarray(np.pad(a, 1, mode="wrap")).resize(
                (1024, 1024), Image.Resampling.BICUBIC, box=(1, 1, n + 1, n + 1)
            )
        )

    damp = np.clip(0.54 + 0.24 * noise(4) + 0.13 * noise(13) + 0.07 * noise(32), 0, 1)
    for key, asset in scans.items():

        def read(kind, asset=asset):
            return Image.open(maps / (asset + "_" + kind + ".jpg"))

        albedo = np.asarray(read("Diffuse").convert("RGB"), float)
        rough = np.asarray(read("Rough").convert("L"), float)
        if key == "asphalt":
            albedo *= ((0.87 - 0.32 * damp) * 0.92)[:, :, None]
            rough = np.clip(rough * 0.84 - 88 * damp, 48, 202)
        if key == "brick":
            rough = rough * 0.68 + 81
        if key == "slab":
            albedo *= 1.39

        def save(im, channel, q, key=key):
            im.save(maps / (key + channel + ".jpg"), quality=q, optimize=True)

        save(Image.fromarray(byte(albedo)), "D", 84)
        save(read("nor_gl").convert("RGB"), "N", 78)
        save(Image.fromarray(np.repeat(byte(rough)[:, :, None], 3, axis=2)), "R", 72)
    # Shared micrograin for varnish, metals, rubber and paint.
    for key, n in [("finish", 128), ("leaf", 256)]:
        h = rng.normal(size=(n, n))
        for suffix, rgb in [
            ("D", [246 + 4 * h] * 3),
            ("R", [234 + 9 * h] * 3),
            ("N", [128 + 7 * h, 128 + 7 * np.roll(h, 1), 254 + 0 * h]),
        ]:
            Image.fromarray(byte(np.stack(rgb, axis=-1))).save(
                maps / (key + suffix + ".jpg"), quality=87
            )
    # A cutout maple spray with branchlets, lobed leaves, midribs and some backlit tips.
    size = 1024
    crown = Image.new("RGBA", (size, size), (53, 79, 31, 0))
    pen = ImageDraw.Draw(crown)
    rnd = random.Random(654)

    def step(o, a, l):
        return (o[0] + l * sin(a), o[1] - l * cos(a))

    def blade(p, a, r):
        shade = rnd.uniform(0.52, 1.33) * (1.15 - p[1] * 0.00036)
        col = tuple(int(c * shade) for c in (71, 108, 39))
        points = [
            (0, 0),
            (-0.35, 0.21),
            (-0.64, 0.2),
            (-0.48, 0.41),
            (-0.78, 0.73),
            (-0.43, 0.69),
            (-0.37, 0.91),
            (-0.2, 0.77),
            (0, 1.46),
        ]
        points += [(-x, y) for x, y in reversed(points[1:-1])]
        pen.polygon([step(step(p, a, y * r), a + pi / 2, x * r) for x, y in points], fill=col)
        pen.line([p, step(p, a, 1.24 * r)], fill=tuple(int(c * 1.38) for c in col), width=2)

    def twig(p, a, l, d):
        for i in range(1, 6):
            a += rnd.uniform(-0.18, 0.18)
            q = step(p, a, l / 5)
            pen.line([p, q], fill=(79, 66, 37), width=2 + d * 2)
            if d and i > 1:
                twig(q, a + (-1) ** i * rnd.uniform(0.65, 1.4), l * rnd.uniform(0.28, 0.49), d - 1)
            if d < 2:
                blade(q, a + (-1) ** i * rnd.uniform(0.55, 1.55), rnd.uniform(28, 58))
            p = q
        blade(q, a, 57)

    for i in [-1, 0, 1]:
        twig((507, 1016), i * 0.41, 790 - abs(i) * 238, 2)
    crown = crown.resize((512, 512), Image.Resampling.LANCZOS)
    crown.putalpha(crown.getchannel("A").point(lambda p: 255 if p > 83 else 0))
    crown.quantize(128).save(maps / "spray.png", optimize=True)
    # Warm wall beyond sash glazing, dark at jambs with lamp falloff toward the ceiling.
    v, u = np.mgrid[0:1:256j, 0:1:192j]
    wall = (0.28 + 0.68 * np.exp(-((u - 0.31) ** 2 * 4 + (v - 0.71) ** 2 * 3))) * np.clip(
        6 * np.minimum(u, 1 - u) + 0.26, 0.25, 1
    )
    wall *= np.clip(10 * v + 0.07, 0.1, 1)
    Image.fromarray(byte(wall[:, :, None] * [252, 182, 101])).save(maps / "room.jpg", quality=95)


def compose(src, dest):
    rgb = Image.open(src).convert("RGBA")
    w, h = rgb.size
    y, x = np.mgrid[0:h, 0:w]
    a = 0.92 if "hero" in src.name else 36 / 31 * h / w
    pitch = 0.008 if "hero" in src.name else 0.1064
    u = (x - w / 2) * a / h
    v = (h / 2 - y) * a / h
    el = (sin(pitch) + cos(pitch) * v) / np.sqrt(u * u + v * v + 1)
    dust = np.asarray(Image.open(public / "textures/dust.webp").convert("RGB"))
    galaxy = dust[
        np.clip(((0.84 - el) * len(dust)).astype(int), 0, len(dust) - 1),
        ((0.5 + 0.38 * np.sin(np.arctan(u))) * dust.shape[1]).astype(int),
    ]
    sky = [4, 10, 27] + np.exp(-abs(el[:, :, None]) * 5.1) * [57, 79, 115] + galaxy * 0.93
    rng = np.random.default_rng(44)
    sky += rng.uniform(0, 1, (h, w, 1)) ** 550 * 217
    image = Image.alpha_composite(Image.fromarray(byte(sky)).convert("RGBA"), rgb).convert("RGB")
    glow = image.point(lambda x: max(x - 162, 0))
    out = np.asarray(image, float)
    for radius, f in [(4, 0.49), (18, 0.57), (48, 0.36)]:
        out += np.asarray(glow.filter(ImageFilter.GaussianBlur(radius))) * f
    if src == shot:
        # Model the shallow amber scatter around the hot refractor on the poster.
        radius = np.hypot(x / w - 0.637, y / w - 0.079)
        out += np.exp(-radius[:, :, None] * 36) * [63, 40, 18]
    Image.fromarray(byte(out)).resize((960, 540), Image.Resampling.LANCZOS).save(
        dest, quality=96, subsampling=0
    )


if "bpy" not in sys.modules and sys.argv[-1] in ("prep", "poster", "hero"):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter

    if sys.argv[-1] == "prep":
        prep()
    elif sys.argv[-1] == "hero":
        compose(maps / "hero.png", maps / "hero.jpg")
    else:
        compose(shot, thumb)
    sys.exit()

import bpy
from mathutils import Vector as V

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
random.seed(104)
rnd = random.uniform


def python(action):
    subprocess.run(
        [os.environ.get("PYTHON_STREET", "python3"), str(Path(__file__).resolve()), action], check=True
    )


if not (maps / "spray.png").is_file():
    python("prep")


mats = {}
tile = {}
base = {}


def mat(name, key="finish", color=(1, 1, 1), rough=1, metal=0, normal=0.6, emission=None, alpha=1):
    base[name] = [min(1, v) for v in color] + [alpha]
    m = mats[name] = bpy.data.materials.new(name)
    tile[name] = {"asphalt": 2.1, "slab": 2.5, "brick": 1.05, "bark": 1.8, "stucco": 2}.get(key, 1)
    nt = m.node_tree
    p = nt.nodes.get("Principled BSDF")

    def tex(path, linear=False):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(str(maps / path), check_existing=True)
        if linear:
            t.image.colorspace_settings.name = "Non-Color"
        return t.outputs

    def tint(out, c):
        if c == (1, 1, 1):
            return out
        mix = nt.nodes.new("ShaderNodeMixRGB")
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 1
        nt.links.new(out, mix.inputs[1])
        mix.inputs[2].default_value = (*c, 1)
        return mix.outputs[0]

    diffuse = tex("spray.png" if name == "leaf" else key + "D.jpg")
    nt.links.new(tint(diffuse[0], color), p.inputs["Base Color"])
    if name == "leaf":
        nt.links.new(diffuse[1], p.inputs["Alpha"])
        m.surface_render_method = "DITHERED"
    if alpha < 1:
        p.inputs["Alpha"].default_value = alpha
        m.surface_render_method = "BLENDED"
    if emission:
        if name.startswith("room"):
            nt.links.new(tex("room.jpg")[0], p.inputs["Emission Color"])
        else:
            p.inputs["Emission Color"].default_value = (*emission[:3], 1)
        p.inputs["Emission Strength"].default_value = emission[3]
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tex(key + "R.jpg", True)[0], sep.inputs[0])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = rough
    nt.links.new(sep.outputs[1], mul.inputs[0])
    nt.links.new(mul.outputs[0], p.inputs["Roughness"])
    p.inputs["Metallic"].default_value = metal
    n = nt.nodes.new("ShaderNodeNormalMap")
    n.inputs["Strength"].default_value = normal if key != "finish" else 0.085
    nt.links.new(tex(key + "N.jpg", True)[0], n.inputs["Color"])
    nt.links.new(n.outputs[0], p.inputs["Normal"])
    return m


for key in scans:
    mat(key, key, normal=0.44 if key == "asphalt" else 0.8)
mat("leaf", "leaf", normal=0.22)
mat("paint", "slab", (0.89, 0.88, 0.82), normal=0.46)
mat("sandstone", "slab", (1, 0.88, 0.7))
mat("granite", "slab", (0.5, 0.53, 0.56))
mat("earth", "bark", (0.49, 0.47, 0.46))
mat("ochre", "bark", (1, 0.81, 0.34))
mat("sash", color=(0.38, 0.35, 0.29), rough=0.48)
mat("iron", color=(0.053, 0.063, 0.071), rough=0.39, metal=0.7)
mat("zinc", color=(0.32, 0.351, 0.39), rough=0.37, metal=0.74)
mat("bronze", color=(0.44, 0.26, 0.09), rough=0.36, metal=0.76)
mat("enamel", color=(0.027, 0.076, 0.082), rough=0.32)
mat("rubber", color=(0.016, 0.016, 0.018), rough=0.86)
mat("glass", color=(0.008, 0.018, 0.027), rough=0.095, metal=0.39)
mat("window", color=(0.034, 0.078, 0.128), rough=0.15, metal=0.62, alpha=0.24)
mat("roomDim", color=(0.073, 0.043, 0.024), emission=(1, 1, 1, 0.54))
mat("roomLit", color=(0.12, 0.07, 0.04), emission=(1, 1, 1, 2.3))
mat("linen", "stucco", (0.65, 0.43, 0.25), emission=(1, 0.37, 0.12, 0.27))
mat("sconce", color=(0.68, 0.42, 0.2), emission=(1, 0.43, 0.16, 5))
mat("LED", emission=(1, 0.68, 0.37, 48))
mat("frost", rough=0.35)
mat("graphite", color=(0.155, 0.205, 0.259), rough=0.205, metal=0.71)
mat("reflector", color=(0.56, 0.61, 0.64), rough=0.14, metal=0.82)
mat("red", color=(0.4, 0.009, 0.003), rough=0.21, metal=0.38)


def obj(name, parent=None, loc=(0, 0, 0), data=None):
    o = bpy.data.objects.new(name, data)
    sc.collection.objects.link(o)
    o.parent = parent
    o.location = loc
    return o


def clone(o, name, loc, parent=None, rotation=0):
    c = obj(name, parent, loc, o.data)
    c.rotation_euler.z = rotation
    for ch in o.children:
        clone(ch, ch.name, ch.location, c, ch.rotation_euler.z)
    return c


UV = [(0, 0), (1, 0), (1, 1), (0, 1)]


class Batch:
    def __init__(self):
        self.v = []
        self.faces = []
        self.uv = []
        self.slots = {}
        self.mi = []
        self.smooth = []

    def add(self, m, verts, faces, uv=None, smooth=False):
        start = len(self.v)
        self.v.extend(verts)
        mid = self.slots.setdefault(m, len(self.slots))
        for i, f in enumerate(faces):
            self.faces.append(tuple(start + j for j in f))
            self.mi.append(mid)
            self.smooth.append(smooth)
            if uv is not None:
                self.uv.extend(uv[i])
                continue
            a, b, c = (V(verts[j]) for j in f[:3])
            n = (b - a).cross(c - a)
            axis = max(range(3), key=lambda j: abs(n[j]))
            u, v = [(1, 2), (0, 2), (0, 1)][axis]
            side = (-1 if axis == 1 else 1) * (-1 if n[axis] < 0 else 1)
            self.uv.extend((side * verts[j][u] / tile[m], verts[j][v] / tile[m]) for j in f)

    def plane(self, m, verts):
        self.add(m, verts, [(0, 1, 2, 3)], [UV])

    def box(self, m, p, d):
        x, y, z = p
        a, b, c = (i * 0.5 for i in d)
        self.add(
            m,
            [
                (x + s * a, y + t * b, z + q * c)
                for q in (-1, 1)
                for s, t in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
            ],
            [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
        )

    def rings(self, m, rows, wrap=True, flip=False, width=1, length=1):
        n = len(rows[0])
        count = len(rows) - 1
        faces = []
        uv = []
        for j in range(count):
            for i in range(n if wrap else n - 1):
                a = j * n + i
                b = j * n + (i + 1) % n
                face = (a, b, b + n, a + n)
                coords = [((i + u) * width / n, (j + v) * length / count) for u, v in UV]
                faces.append(face[::-1] if flip else face)
                uv.append(coords[::-1] if flip else coords)
        self.add(m, [p for row in rows for p in row], faces, uv, True)

    def tube(self, m, pts, radii, n=10, caps=False):
        pts = list(map(V, pts))
        rows = []
        ref = V((0, 1, 0)) if abs((pts[1] - pts[0]).normalized().y) < 0.92 else V((1, 0, 0))
        for i, (p, r) in enumerate(zip(pts, radii)):
            w = (pts[min(i + 1, len(pts) - 1)] - pts[max(0, i - 1)]).normalized()
            u = ref.cross(w).normalized()
            ref = w.cross(u)
            rows.append([p + r * (cos(tau * j / n) * u + sin(tau * j / n) * ref) for j in range(n)])
        self.rings(m, rows, width=tau * radii[0] / tile[m], length=(pts[-1] - pts[0]).length / tile[m])
        if caps:
            self.add(m, rows[0], [tuple(reversed(range(n)))])
            self.add(m, rows[-1], [tuple(range(n))])

    def rod(self, m, p, q, r, n=8, caps=False):
        self.tube(m, [p, q], [r, r], n, caps)

    def make(self, name, parent=None, loc=(0, 0, 0), bevel=0):
        data = bpy.data.meshes.new(name)
        data.from_pydata(self.v, [], self.faces)
        for m in self.slots:
            data.materials.append(mats[m])
        data.polygons.foreach_set("material_index", self.mi)
        data.polygons.foreach_set("use_smooth", self.smooth)
        data.uv_layers.new(name="UVMap").data.foreach_set("uv", [x for uv in self.uv for x in uv])
        data.update()
        o = obj(name, parent, loc, data)
        if bevel:
            mod = o.modifiers.new("Eased edges", "BEVEL")
            mod.width = bevel
            mod.segments = 2
            mod.harden_normals = True
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.modifier_apply(modifier=mod.name)
        return o


def light(p, power, col, r, target=None):
    data = bpy.data.lights.new("Practical", "AREA" if target else "POINT")
    o = obj("Practical", loc=p, data=data)
    data.energy = power
    data.color = col
    if target:
        data.shape = "DISK"
        data.size = r
        o.rotation_euler = (V(target) - V(p)).to_track_quat("-Z", "Y").to_euler()
    else:
        data.shadow_soft_size = r
    return o


# Pavement, continuous gutter with a cast-iron inlet and true openings.
p = Batch()
p.box("asphalt", (-1.45, 14, -0.09), (8.03, 72, 0.18))
p.box("granite", (2.79, 14, -0.101), (0.45, 72, 0.18))
p.box("granite", (2.79, -12.2, -0.05), (0.45, 19.6, 0.1))
p.box("granite", (2.79, 24.2, -0.05), (0.45, 51.6, 0.1))
p.box("rubber", (2.79, -2, -0.009), (0.45, 0.8, 0.004))
for x in [2.583, 2.79, 2.997]:
    p.box("iron", (x, -2, -0.003), (0.036, 0.8, 0.008))
for i in range(13):
    p.box("iron", (2.79, -2.38 + i * 0.76 / 12, -0.003), (0.45, 0.038, 0.008))
for i in range(-5, 13):
    p.box("paint", (-1.74, i * 4, 0.001), (0.107, 1.96, 0.002))
p.box("earth", (-6.115, 14, -0.055), (1.30, 72, 0.13))
p.box("slab", (-8.39, 14, 0.005), (3.25, 72, 0.218))
p.make("Macadam and drainage")


def repeated(name, material, dimensions, bevel, positions):
    b = Batch()
    b.box(material, (0, 0, 0), dimensions)
    first = b.make(name, loc=positions[0], bevel=bevel)
    for i, pos in enumerate(positions[1:], 1):
        clone(first, name, pos, rotation=pi * (i % 2))


tree_bays = [4, 8, 13, 17, 21, 25]
repeated(
    "Bullnose curb",
    "slab",
    (0.18, 1.495, 0.17),
    0.014,
    [(3.105, 1.5 * i, 0.06) for i in range(-13, 34)] + [(-5.55, 1.5 * i, 0.048) for i in range(-13, 34)],
)
for x, w in [(3.81, 1.224), (5.186, 1.512)]:
    repeated(
        "Paving flag",
        "slab",
        (w, 1.491, 0.138),
        0.008,
        [(x, i * 1.5, 0.051) for i in range(-13, 34) if x > 4 or i not in tree_bays],
    )
p = Batch()
for i in tree_bays:
    p.box("earth", (3.81, i * 1.5, 0.042), (1.227, 1.495, 0.135))
p.box("granite", (5.977, 14, 0.052), (0.07, 72, 0.136))
p.make("Tree wells")
# Curled leaves collect against the gutter and around the ironwork.
litter = Batch()
rng = random.Random(171)
for i in range(186):
    x = 3.0 - rng.expovariate(5.3)
    y = rng.uniform(-6, 16) if i > 58 else rng.gauss(-1.92, 0.58)
    a = rng.uniform(0, tau)
    v = V((cos(a), sin(a), 0)) * rng.uniform(0.022, 0.062)
    w = V((-v.y, v.x, 0)) * 0.54
    foot = V((x, y, 0.003))
    peak = foot + V((0, 0, rng.uniform(0.007, 0.019)))
    litter.add(
        rng.choice(["ochre", "bark", "earth"]),
        [foot - v, foot - w, peak, foot + w, foot + v],
        [(0, 1, 2), (0, 2, 3), (2, 1, 4), (2, 4, 3)],
    )
litter.make("Windfall")


# A modular brick terrace. The inner masonry leaf is set back beyond the reveals.
def sash(lit, blinds):
    b = Batch()
    for s in (-1, 1):
        b.box("sash", (0.078, s * 0.591, 0), (0.081, 0.071, 1.89))
        b.box("sash", (0.078, 0, s * 0.913), (0.088, 1.13, 0.066))
    b.box("sash", (0.06, 0, 0.045), (0.097, 1.16, 0.063))
    b.box("sash", (0.089, 0, 0.473), (0.04, 0.032, 0.814))
    b.box("granite", (-0.029, 0, -0.987), (0.376, 1.52, 0.106))
    b.box("sandstone", (-0.028, 0, 1.041), (0.235, 1.55, 0.183))
    b.box("sandstone", (-0.055, 0, 1.149), (0.275, 1.63, 0.046))

    def pane(m, x, y, w, z, h):
        b.plane(
            m,
            [
                (x, y + w / 2, z - h / 2),
                (x, y - w / 2, z - h / 2),
                (x, y - w / 2, z + h / 2),
                (x, y + w / 2, z + h / 2),
            ],
        )

    pane("window" if lit else "glass", 0.118, 0, 1.21, 0, 1.854)
    if lit:
        pane(lit, 0.41, 0, 1.26, 0, 1.9)
        for s in (-1, 1):
            for i in range(5):
                y = s * (0.32 + i * 0.062)
                b.plane(
                    "linen",
                    [
                        (0.19 + 0.039 * (i % 2), y + 0.034, -0.92),
                        (0.19 + 0.039 * ((i + 1) % 2), y - 0.034, -0.92),
                        (0.2 + 0.039 * ((i + 1) % 2), y - 0.034, 0.92),
                        (0.2 + 0.039 * (i % 2), y + 0.034, 0.92),
                    ],
                )
        if blinds:
            pane("linen", 0.16, 0, 1.17, 0.61, 0.59)
            for j in range(9):
                b.box("sandstone", (0.155, 0, 0.32 + j * 0.066), (0.024, 1.15, 0.009))
        else:
            b.rod("bronze", (0.31, 0.134, -0.92), (0.31, 0.134, -0.47), 0.013)
            b.tube("sconce", [(0.31, 0.134, -0.5), (0.31, 0.134, -0.302)], [0.119, 0.081], 12, True)
    return b.make("Double hung")


windows = [sash(None, False), sash("roomDim", True), sash("roomLit", False)]


def stoop():
    b = Batch()
    for j in range(4):
        left = -1.78 + 0.29 * j
        b.box("granite", ((left + 0.032) / 2, 0, 0.2 + 0.16 * j), (0.032 - left, 1.53, 0.16))
        b.box("sandstone", (left + 0.127, 0, 0.105 + 0.16 * (j + 1)), (0.316, 1.55, 0.035))
    for s in [-1, 1]:
        y = s * 0.704
        for j in range(4):
            x = -1.67 + j * 0.29
            b.rod("iron", (x, y, 0.28 + j * 0.16), (x, y, 1.187 + j * 0.16), 0.025)
        b.tube(
            "iron",
            [(-1.775, y, 1.145), (-1.67, y, 1.19), (-0.80, y, 1.67), (-0.09, y, 1.67)],
            [0.035] * 4,
            10,
            True,
        )
        b.rod("iron", (-0.13, y, 0.76), (-0.13, y, 1.68), 0.03)
        b.box("sandstone", (-0.015, s * 0.615, 1.898), (0.211, 0.15, 2.284))
        b.box("enamel", (0.061, s * 0.515, 1.85), (0.083, 0.091, 2.18))
        for z, h in [(1.291, 0.723), (2.232, 0.901)]:
            b.box("iron", (0.081, s * 0.224, z), (0.036, 0.387, h))
            b.box("enamel", (0.062, s * 0.224, z), (0.019, 0.322, h - 0.081))
    b.box("enamel", (0.15, 0, 1.852), (0.116, 1.15, 2.19))
    b.box("bronze", (0.041, 0, 1.727), (0.035, 0.299, 0.056))
    b.rod("bronze", (0.052, 0.44, 1.78), (-0.037, 0.44, 1.78), 0.038, 10, True)
    b.box("sandstone", (-0.095, 0, 3.085), (0.52, 1.62, 0.151))
    b.box("iron", (-0.11, 0, 3.182), (0.59, 1.68, 0.057))
    b.box("iron", (-0.07, 0.878, 2.368), (0.15, 0.109, 0.324))
    for z, r, m, h in [
        (2.27, 0.093, "iron", 0.047),
        (2.317, 0.082, "sconce", 0.207),
        (2.524, 0.112, "iron", 0.052),
    ]:
        b.rod(m, (-0.164, 0.878, z), (-0.164, 0.878, z + h), r, 8, True)
    return b.make("Portico")


door = stoop()


def shell(wall, h):
    b = Batch()
    b.box("granite", (3, 0, 0.38), (6, 6.5, 0.76))
    b.box(wall, (3.3, 0, (h + 0.76) / 2), (5.4, 6.5, h - 0.76))
    for level, z in enumerate([2.076, 5.20]):
        low = 0.76 if level == 0 else 3.45
        high = h if level else 3.45
        for j, y in enumerate([-2, 0, 2]):
            if j or level:
                b.box(wall, (0.3, y, (low + z - 0.945) / 2), (0.6, 1.25, z - 0.945 - low))
            b.box(wall, (0.3, y, (high + z + 0.945) / 2), (0.6, 1.25, high - z - 0.945))
        for y, w in [(-2.9375, 0.625), (-1, 0.75), (1, 0.75), (2.9375, 0.625)]:
            b.box(wall, (0.3, y, (low + high) / 2), (0.6, w, high - low))
    for z, w, d, m in [
        (0.719, 0.169, 0.085, "sandstone"),
        (3.50, 0.14, 0.095, "sandstone"),
        (h - 0.288, 0.176, 0.127, "sandstone"),
        (h - 0.09, 0.32, 0.226, "granite"),
        (h + 0.054, 0.485, 0.091, "sandstone"),
        (h + 0.129, 0.51, 0.062, "iron"),
    ]:
        b.box(m, (-w * 0.29, 0, z), (w, 6.5, d))
    for i in range(14):
        b.box("granite", (-0.095, -3.036 + i * 0.465, h - 0.402), (0.2, 0.137, 0.159))
    b.tube(
        "iron",
        [
            (-0.215, 3.025, 0.208),
            (-0.083, 3.025, 0.385),
            (-0.083, 3.025, h - 0.39),
            (-0.294, 3.025, h - 0.082),
        ],
        [0.055] * 4,
        9,
    )
    for z in (0.68, 3.42, 5.99):
        b.box("zinc", (-0.078, 3.024, z), (0.14, 0.141, 0.032))
    b.box("brick", (2.1, 2.63, h + 0.423), (0.63, 0.75, 0.95))
    b.box("granite", (2.1, 2.63, h + 0.929), (0.756, 0.859, 0.1))
    return b.make("Party walls")


houses = [shell("brick", 6.98), shell("stucco", 7.42)]


def place(o, group, loc):
    if o.parent:
        return clone(o, o.name, loc, group)
    o.parent = group
    o.location = loc
    return o


for side in [1, -1]:
    for i in range(-2, 8):
        y = -2 + 6.5 * i
        x = 6 if side == 1 else -9.9
        g = obj("Terrace", loc=(x, y, 0))
        if side == -1:
            g.rotation_euler.z = pi
        place(houses[int(i % 3 == 0)], g, (0, 0, 0))
        place(door, g, (0, -2, 0))
        if i == 0 and side == 1:
            light((5.91, 0, 1.88), 8, (1, 0.442, 0.156), 0.28)
        if side == 1 and -1 <= i <= 3:
            light((x - 0.39, y - 1.122, 2.39), 27, (1, 0.49, 0.205), 0.17)
        for j, (dy, z) in enumerate([(0, 2.076), (2, 2.076), (-2, 5.2), (0, 5.2), (2, 5.2)]):
            index = random.choices([0, 1, 2], [0.61, 0.25, 0.14])[0]
            if i == 0 and side == 1:
                index = [2, 1, 0, 1, 0][j]
            if i == -1 and side == 1:
                index = [0, 0, 1, 0, 2][j]
            place(windows[index], g, (0, dy, z))
# A lower cross street terminates the perspective beneath the skyline.
for i in range(-2, 3):
    g = obj("Cross street", loc=(i * 6.5, 47, 0))
    g.rotation_euler.z = pi / 2
    place(houses[i % 2], g, (0, 0, 0))
    place(door, g, (0, -2, 0))
    for y in [-2, 0, 2]:
        for z in [2.076, 5.2]:
            if y != -2 or z > 3:
                place(random.choice(windows), g, (0, y, z))


# One mature maple, rotated and resized around its root collar for each planting.
def maple():
    tree = obj("Maple", loc=(-6.206, 1.23, 0.01))
    b = Batch()
    c = Batch()

    def radial(a):
        return V((cos(a), sin(a), 0))

    up = V((0, 0, 1))

    def trunk(z):
        return V((0.102 * sin(z * 1.4), 0.074 * sin(z * 2.8), z))

    heights = [-0.08, 0.12, 0.44, 1.3, 1.91, 2.39, 2.93, 3.38, 4.07, 4.77, 5.57, 6.16]
    b.tube(
        "bark",
        [trunk(z) for z in heights],
        [0.354, 0.276, 0.213, 0.18, 0.162, 0.147, 0.136, 0.125, 0.099, 0.065, 0.043, 0.009],
        12,
    )
    for i in range(7):
        d = radial(tau * i / 7)
        b.tube(
            "bark",
            [trunk(0.41), d * 0.23 + up * 0.093, d * 0.418 - up * 0.01, d * 0.563 - up * 0.041],
            [0.124, 0.118, 0.069, 0.016],
            7,
        )
    for j in range(18):
        a = 2.399 * j + 0.96
        d = radial(a)
        side = radial(a + pi / 2)
        z = 1.91 + j * 0.215
        start = trunk(z)
        reach = rnd(1.42, 2.22) * (1 - 0.62 * (j / 18) ** 3)
        elbow = start + d * reach * 0.37 + up * rnd(0.35, 0.75)
        bend = elbow + d * reach * 0.34 + side * rnd(-0.27, 0.27) + up * rnd(0.17, 0.7)
        tip = bend + d * reach * 0.29 + up * rnd(0.33, 0.67)
        b.tube(
            "bark", [start, elbow, bend, tip], [0.087 - j * 0.0029, 0.066 - j * 0.002, 0.035, 0.009], 7
        )
        for k in range(5):
            p = [elbow, elbow, bend, bend, tip][k]
            w = radial(a + (-1) ** k * rnd(0.49, 1.42))
            fork = p + w * rnd(0.213, 0.546) + up * rnd(0.18, 0.52)
            end = fork + w * 0.29 + up * rnd(0.12, 0.42)
            b.tube("bark", [p, fork, end], [0.033 if k < 2 else 0.019, 0.014, 0.004], 5)
            for s in [-1, 0, 1]:
                v = radial(a + rnd(-0.5, 0.5) + s * 1.78)
                anchor = end if not s else fork
                shoot = anchor + v * rnd(0.23, 0.47) + up * rnd(0.056, 0.41)
                b.tube("bark", [anchor, shoot], [0.012, 0.003], 4)
                for l in range(5):
                    source = anchor.lerp(shoot, rnd(0.32, 1))
                    az = rnd(0, tau)
                    axis = (radial(az) + up * rnd(-0.47, 1.64)).normalized()
                    across = axis.cross(up + radial(az + 1.57) * rnd(-1, 1)).normalized()
                    r = rnd(0.56, 1.01)
                    t = across * (r * 0.49)
                    dest = source + axis * r
                    c.plane("leaf", [source - t, source + t, dest + t, dest - t])
    b.make("Leader and limbs", tree)
    c.make("Maple sprays", tree)
    return tree


tree = maple()
for i, y in enumerate([-8.3, 10.54, 19.2, 27.21, 36.8, 44.36] + [j * 1.5 for j in tree_bays]):
    left = i < 6
    o = clone(tree, "Grove", (-6.206 if left else 3.81, y, 0.01 if left else 0.108), rotation=2.319 * i)
    o.scale = (
        rnd(0.83, 1.08) if left else 0.57,
        rnd(0.84, 1.08) if left else 0.57,
        rnd(0.83, 1.15) if left else rnd(0.71, 0.88),
    )


# Swappable luminaires. Both sockets sit over the same point in the carriageway.
def fixture(alt):
    g = obj("FIXTURE_ALT" if alt else "FIXTURE_PRIMARY")
    z = 2.99 if alt else 5.18
    p = Batch()
    x = 3.44
    mat = "iron" if alt else "zinc"
    p.tube(
        mat,
        [(x, 0, q) for q in [0.12, 0.158, 0.201, 0.239, 0.49, 0.539, 0.558, z + 0.093, z + 0.108]],
        [0.191, 0.191, 0.147, 0.125, 0.114, 0.09, 0.084, 0.047, 0.044],
        22,
        True,
    )
    for i in range(4):
        a = i * pi / 2 + 0.785
        u = x + 0.157 * cos(a)
        v = 0.157 * sin(a)
        p.rod("iron", (u, v, 0.155), (u, v, 0.184), 0.017, 6, True)
    for h in [0.218, 0.509, z - 0.24, z - 0.137]:
        p.rod(
            "iron",
            (x, 0, h),
            (x, 0, h + 0.024),
            0.132 if h < 0.3 else 0.118 if h < 0.6 else 0.062,
            18,
            True,
        )
    p.box("iron", (x, -0.077, 0.819), (0.085, 0.017, 0.239))
    for h in [0.72, 0.918]:
        p.rod("zinc", (x, -0.08, h), (x, -0.091, h), 0.007, 6, True)
    if not alt:
        p.rod("zinc", (x, 0, z + 0.1), (x, 0, z + 0.129), 0.054, 16, True)
    if alt:
        p.box("iron", (2.892, 0, z + 0.097), (1.132, 0.123, 0.116))
        p.rod("iron", (x, 0, z - 0.26), (2.974, 0, z + 0.079), 0.034, 12)
    else:
        p.tube(
            "zinc",
            [
                (3.44, 0, z - 0.201),
                (3.35, 0, z - 0.122),
                (3.214, 0, z - 0.023),
                (3.03, 0, z + 0.052),
                (2.812, 0, z + 0.105),
                (2.56, 0, z + 0.127),
                (2.286, 0, z + 0.127),
            ],
            [0.052, 0.052, 0.05, 0.046, 0.041, 0.041, 0.041],
            16,
        )
        p.rod("zinc", (3.44, 0, z - 0.08), (2.833, 0, z + 0.098), 0.022, 12)

    def oval(b, m, profile):
        rows = []
        for h, rx, ry, dx in profile:
            rows.append(
                [(2.09 + dx + rx * cos(tau * i / 26), ry * sin(tau * i / 26), z + h) for i in range(26)]
            )
        b.rings(m, rows)
        for row in (rows[-1], rows[0][::-1]):
            b.add(m, row, [tuple(range(len(row)))])

    if alt:
        oval(
            p,
            "iron",
            [
                (0.002, 0.379, 0.19, 0),
                (0.016, 0.392, 0.198, 0),
                (0.143, 0.392, 0.198, 0),
                (0.181, 0.34, 0.166, 0),
                (0.189, 0.308, 0.14, 0),
            ],
        )
        for j in range(7):
            p.box("iron", (2.09 + (j - 3) * 0.054, 0, z + 0.19), (0.017, 0.226, 0.026))
    else:
        oval(
            p,
            "zinc",
            [
                (0.041, 0.311, 0.174, 0),
                (0.061, 0.411, 0.209, 0.079),
                (0.088, 0.448, 0.22, 0.096),
                (0.142, 0.43, 0.213, 0.089),
                (0.195, 0.36, 0.193, 0.055),
                (0.235, 0.252, 0.146, 0.02),
                (0.251, 0.142, 0.091, 0.01),
                (0.255, 0.056, 0.043, 0),
            ],
        )
        oval(p, "iron", [(0.072, 0.449, 0.224, 0.096), (0.086, 0.452, 0.225, 0.096)])
        p.rod("iron", (2.274, 0, z + 0.21), (2.274, 0, z + 0.288), 0.05, 14, True)
    p.make("Cutoff head" if alt else "Cobra casting", g)
    for cover in [False, True]:
        lens = Batch()
        if alt:
            profile = [(-0.009, 0.297, 0.142, 0), (0.008, 0.314, 0.145, 0)]
        else:
            profile = [
                (-0.084, 0.061, 0.043, 0),
                (-0.072, 0.147, 0.093, 0),
                (-0.036, 0.227, 0.128, 0),
                (0.013, 0.254, 0.148, 0),
                (0.051, 0.256, 0.15, 0),
            ]
        if cover:
            profile = [(h - 0.007, u + 0.007, v + 0.007, a) for h, u, v, a in profile]
        oval(lens, "frost" if cover else "LED", profile)
        o = lens.make("DIFFUSE_COVER" if cover else "EMISSIVE_SOURCE", g)
        o.location = (2.09, 0, z)
        for vertex in o.data.vertices:
            vertex.co -= o.location
        o.hide_render = cover
        o.visible_shadow = False
    return g


primary = fixture(False)
alt = fixture(True)


# Touring saloon. Loft the lower shell around four cut-away wheel arches.
def touring():
    car = obj("Touring", loc=(-4.36, 5, 0))
    b = Batch()
    ys = sorted(
        set(
            [
                -2.384,
                -2.37,
                -2.326,
                -2.22,
                -2.061,
                -1.928,
                -0.97,
                -0.62,
                0,
                0.6,
                0.97,
                1.924,
                2.09,
                2.22,
                2.31,
                2.351,
                2.36,
            ]
            + [round(k * 1.43 + 0.393 * sin(j * pi / 20), 5) for k in [-1, 1] for j in range(-10, 11)]
        )
    )

    def width(y):
        return 0.946 - 0.032 * cos(y * 2.23) - 0.139 * (abs(y) / 2.39) ** 13

    def belt(y):
        return 0.892 + 0.045 * y - 0.098 * max(-1.81 - y, 0) ** 2 - 0.092 * max(y - 1.84, 0) ** 2

    rows = []

    def nose(x, y, z):
        return y + max(0, (-y - 1.86) / 0.524) ** 2 * (
            0.255 * (x / 0.865) ** 4 + 0.48 * max(0, z - 0.50) ** 2 + 0.36 * max(0, 0.32 - z) ** 2
        )

    for y in ys:
        w = width(y)
        z = belt(y)
        d = abs(abs(y) - 1.43)
        arch = d <= 0.39301
        h = 0.342 + sqrt(max(0, 0.393**2 - d * d)) if arch else 0.154
        section = [
            (0.698, 0.162),
            (0.698, h),
            ((0.957 if arch else 0.877) * w, h),
            ((0.996 if arch else 0.913) * w, h + 0.019),
            (w, h + 0.05 if arch else h + 0.154),
            (0.988 * w, h + (z - h) * 0.723),
            (w, z - 0.023),
            (0.972 * w, z),
            (0.845 * w, z + 0.04),
            (0.732 * w, z + 0.049),
            (0.667 * w, z + 0.055),
            (0.651 * w, z + 0.049),
            (0.4 * w, z + 0.061),
            (0.16 * w, z + 0.065),
        ]
        rows.append(
            [
                (s * x, nose(x, y, r), r)
                for s in [-1, 1]
                for x, r in (section if s == -1 else section[::-1])
            ]
        )
    # Hermite subdivision between transverse sections with chord-length tangents.
    curves = []
    for i in range(len(rows) - 1):
        curves.append(rows[i])
        mid = []
        for a, c, d, e in zip(
            rows[max(0, i - 1)], rows[i], rows[i + 1], rows[min(i + 2, len(rows) - 1)]
        ):
            a, c, d, e = map(V, (a, c, d, e))
            chord = (d - c).length
            mid.append((c + d) * 0.5 + chord * 0.125 * ((d - a).normalized() - (e - c).normalized()))
        curves.append(mid)
    curves.append(rows[-1])
    b.rings("graphite", curves, length=4.75, width=4.5)
    # Fan the curved bumper skins inward from the boundary of the loft.
    for row, y in [(rows[0], ys[0]), (rows[-1], ys[-1])]:
        cap = []
        for t in [1, 0.93, 0.79, 0.63, 0.47, 0.31, 0.15, 0.02]:
            cap.append(
                [
                    (x * t, nose(x * t, y, 0.458 + (z - 0.458) * t), 0.458 + (z - 0.458) * t)
                    for x, _, z in row
                ]
            )
        b.rings("graphite", cap, flip=y > 0)
        b.add("graphite", cap[-1], [tuple(range(len(row)))])
    b.box("rubber", (0, 0, 0.206), (1.407, 4.53, 0.117))
    for s in [-1, 1]:
        for y in [-1.43, 1.43]:
            pts = [
                (s * (width(q) + 0.002), q, 0.351 + 0.391 * cos(t * pi / 24))
                for t in range(-12, 13)
                for q in [y + 0.391 * sin(t * pi / 24)]
            ]
            b.tube("graphite", pts, [0.016] * 25, 6)
        b.box("iron", (0.891 * s, 0, 0.175), (0.068, 1.998, 0.075))
    # Cambered glazing and pillars, tangent transitions onto the roof.
    outline = [
        (-1.235, 0.822, 0.85),
        (-1.105, 0.981, 0.83),
        (-0.829, 1.181, 0.777),
        (-0.525, 1.376, 0.709),
        (-0.422, 1.42, 0.697),
        (-0.298, 1.437, 0.69),
        (0.108, 1.46, 0.693),
        (0.605, 1.455, 0.707),
        (0.837, 1.431, 0.717),
        (0.949, 1.395, 0.722),
        (1.124, 1.29, 0.746),
        (1.525, 1.048, 0.803),
        (1.643, 0.966, 0.819),
    ]
    roof = []
    for y, z, w in outline:
        roof.append(
            [
                (
                    s * w * x,
                    y - 0.084 * (1 - x * x) * max(0, (-y - 0.28) / 0.95),
                    z + 0.067 * (1 - x * x) - 0.036 * x**12,
                )
                for s in [-1, 1]
                for x in (
                    [1, 0.959, 0.875, 0.72, 0.48, 0.2] if s == -1 else [0.2, 0.48, 0.72, 0.875, 0.959, 1]
                )
            ]
        )
    for start, end, m in [(0, 4, "glass"), (4, 9, "graphite"), (9, 12, "glass")]:
        b.rings(m, roof[start : end + 1], False)
    for s in [-1, 1]:
        side = []
        for i, (y, z, w) in enumerate(outline):
            side.append([(s * 0.873, y, belt(y) + 0.011), (s * w, y, z - 0.036)])
        for j in range(len(side) - 1):
            b.rings("graphite" if j in [9, 10, 11] else "glass", side[j : j + 2], False, flip=s == 1)
        b.tube("reflector", [q[0] for q in side], [0.014] * len(side), 6)
        b.tube("graphite", [q[1] for q in side], [0.043] * len(side), 7)
        b.rod("iron", side[6][0], side[6][1], 0.055, 8)
        for y in [0.065, 1.043]:
            b.box("reflector", (s * width(y), y - 0.164, belt(y) - 0.088), (0.037, 0.17, 0.031))
        b.rod("iron", (s * 0.831, -0.796, 0.937), (s * 1.013, -0.74, 1.01), 0.039)
        b.tube(
            "graphite",
            [(s * 1.007, -0.825, 1.04), (s * 1.007, -0.764, 1.04), (s * 1.007, -0.714, 1.04)],
            [0.041, 0.085, 0.078],
            12,
            True,
        )
    b.make("Coachwork", car)
    fascia = Batch()

    # Pressed metal nose, projector sockets and swept brightwork.
    def front(x, z, offset=0.011):
        return (x, nose(x, -2.384, z) - offset, z)

    def trim(m, points, r, offset=0.015):
        fascia.tube(m, [front(x, z, offset) for x, z in points], [r] * len(points), 7, True)

    def strip(m, coords, offset=0.01):
        fascia.rings(m, [[front(x, l, offset), front(x, h, offset)] for x, l, h in coords], False, True)

    for s in [-1, 1]:
        fascia.box("red", (s * 0.606, 2.36, 0.793), (0.38, 0.039, 0.157))
        lamps = [
            (0.364, 0.611, 0.647),
            (0.415, 0.567, 0.666),
            (0.5, 0.565, 0.674),
            (0.608, 0.572, 0.684),
            (0.69, 0.595, 0.698),
            (0.751, 0.641, 0.693),
            (0.786, 0.676, 0.685),
        ]
        strip("iron", [(s * x, l, h) for x, l, h in lamps], 0.018)
        trim("reflector", [(s * x, l) for x, l, h in lamps], 0.009, 0.026)
        trim("zinc", [(s * x, h) for x, l, h in lamps], 0.008, 0.026)
        intake = [
            (0.473, 0.265, 0.29),
            (0.52, 0.239, 0.348),
            (0.713, 0.259, 0.405),
            (0.766, 0.303, 0.396),
            (0.788, 0.384, 0.392),
        ]
        strip("rubber", [(s * x, l, h) for x, l, h in intake], 0.022)
        trim("iron", [(s * x, l) for x, l, h in intake], 0.016, 0.032)
        for x in [0.485, 0.592, 0.683]:
            z = 0.602 + 0.39 * (x - 0.475) ** 1.55
            r = 0.039 if x < 0.62 else 0.026
            axis = V((s * 1.04 * (x / 0.865) ** 3, -1, 0.09)).normalized()
            pos = V(front(s * x, z, 0.027))
            fascia.rod("reflector", pos - 0.012 * axis, pos + 0.009 * axis, r, 18, True)
            fascia.rod("glass", pos + 0.009 * axis, pos + 0.014 * axis, 0.68 * r, 16, True)
        trim(
            "zinc",
            [(s * 0.416, 0.296), (s * 0.495, 0.207), (s * 0.632, 0.21), (s * 0.753, 0.237)],
            0.009,
            0.019,
        )
    grill = [
        (-0.43, 0.351, 0.452),
        (-0.389, 0.29, 0.539),
        (-0.313, 0.271, 0.606),
        (-0.209, 0.265, 0.61),
        (0, 0.26, 0.615),
        (0.209, 0.265, 0.61),
        (0.313, 0.271, 0.606),
        (0.389, 0.29, 0.539),
        (0.43, 0.351, 0.452),
    ]
    strip("rubber", grill, 0.024)
    trim(
        "zinc",
        [(x, h) for x, l, h in grill]
        + [(x, l) for x, l, h in grill[::-1]]
        + [(grill[0][0], grill[0][2])],
        0.012,
        0.031,
    )
    for j in range(8):
        z = 0.29 + j * 0.04
        w = 0.395 - 0.11 * abs(j - 3.5) / 4
        trim("iron", [(x, z) for x in [-w, 0, w]], 0.009, 0.034)
    trim(
        "rubber",
        [(x, 0.168 + 0.025 * (x / 0.8) ** 4) for x in [-0.716, -0.55, -0.33, 0, 0.33, 0.55, 0.716]],
        0.026,
        0.016,
    )
    fascia.box("sash", (0, -2.441, 0.423), (0.358, 0.028, 0.146))
    for j in range(7):
        x = (j - 3) * 0.041
        fascia.box("iron", (x - 0.01, -2.458, 0.419), (0.009, 0.008, 0.065))
        fascia.box("iron", (x, -2.458, 0.451), (0.027, 0.008, 0.008))
        if j % 2:
            fascia.box("iron", (x + 0.01, -2.458, 0.419), (0.008, 0.008, 0.065))
    fascia.make("Optics and air intake", car)
    wheel = Batch()

    def revolved(m, profile):
        wheel.rings(
            m,
            [
                [(x, r * cos(tau * i / 36), max(-0.349, r * sin(tau * i / 36))) for i in range(36)]
                for x, r in profile
            ],
        )

    profile = [(-0.115, 0.244), (-0.124, 0.284), (-0.118, 0.315), (-0.102, 0.343), (-0.081, 0.351)]
    for x in [-0.051, 0, 0.051]:
        profile.extend([(x - 0.006, 0.352), (x, 0.344), (x + 0.006, 0.352)])
    profile.extend([(0.081, 0.351), (0.102, 0.343), (0.118, 0.315), (0.124, 0.284), (0.115, 0.244)])
    revolved("rubber", profile)
    revolved("reflector", [(-0.114, 0.245), (0.116, 0.245), (0.12, 0.227), (0.106, 0.22)])
    wheel.rod("iron", (-0.103, 0, 0), (0.058, 0, 0), 0.224, 26, True)
    wheel.rod("reflector", (0.057, 0, 0), (0.12, 0, 0), 0.062, 14, True)
    for j in range(10):
        a = tau * j / 10
        wheel.rod(
            "zinc",
            (0.099, 0.039 * cos(a), 0.039 * sin(a)),
            (0.109, 0.23 * cos(a + 0.11), 0.23 * sin(a + 0.11)),
            0.019,
            6,
        )
    w = wheel.make("Tread and turbine alloy", car, (0.866, -1.43, 0.349))
    for side, y in [(1, 1.43), (-1, -1.43), (-1, 1.43)]:
        clone(w, "Alloy", (0.866 * side, y, 0.349), car, pi if side < 0 else 0)


touring()

cam = obj("View", loc=(-2.55, -9.5, 1.56), data=bpy.data.cameras.new("31mm"))
sc.camera = cam
target = V((1.16, 2.78, 2.93))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 31
cam.data.clip_start = 0.025
cam.data.clip_end = 200
cam["focus"] = [target.x, target.z, -target.y]
sc.render.resolution_x = 1536
sc.render.resolution_y = 864
sc.render.resolution_percentage = 100
sc.world = bpy.data.worlds.new("After midnight")
sc.world.node_tree.nodes.get("Background").inputs[0].default_value = (0.043, 0.076, 0.161, 1)
light((-5, 3, 13), 1850, (0.26, 0.51, 1), 9, (0, 0, 0)).visible_glossy = False
light((1, -9, 7), 800, (0.47, 0.66, 1), 6, (0, 2, 1)).visible_glossy = False
light((-4, 20, 11), 980, (0.38, 0.61, 1), 7, (0, 10, 3))
light((2.09, 0, 5.078), 725, (1, 0.636, 0.327), 0.26)
light((2.09, 0, 5.075), 420, (1, 0.69, 0.38), 0.35, (2.09, 0, 0))


def export():
    bpy.ops.export_scene.gltf(
        filepath=str(model),
        export_format="GLB",
        export_cameras=True,
        export_extras=True,
        export_yup=True,
        export_image_format="AUTO",
        export_lights=False,
    )
    raw = model.read_bytes()
    assert struct.unpack_from("<4sII", raw) == (b"glTF", 2, len(raw))
    n = struct.unpack_from("<I", raw, 12)[0]
    data = json.loads(raw[20 : 20 + n])

    assert len(data["cameras"]) == 1
    assert {"View", "FIXTURE_PRIMARY", "FIXTURE_ALT", "EMISSIVE_SOURCE", "DIFFUSE_COVER", "Touring"} <= {
        o["name"] for o in data["nodes"]
    }
    assert all("TEXCOORD_0" in p["attributes"] for m in data["meshes"] for p in m["primitives"])
    assert all(
        "normalTexture" in m and "metallicRoughnessTexture" in m["pbrMetallicRoughness"]
        for m in data["materials"]
    )
    assert all("bufferView" in im for im in data["images"])
    for m in data["materials"]:
        # Blender 5.3 omits constant Multiply tint factors on export.
        m["pbrMetallicRoughness"]["baseColorFactor"] = base[m["name"]]
        if m["name"] == "leaf":
            m.update(alphaMode="MASK", alphaCutoff=0.38, doubleSided=True)
    # Retain the prepared roughness JPEGs. Blender otherwise expands the
    # G channel into a lossless PNG with two unused channels on dielectric surfaces.
    binary = raw[28 + n :]
    packed = bytearray()
    images = {im["bufferView"]: im for im in data["images"]}
    for j, view in enumerate(data["bufferViews"]):
        pos = view.get("byteOffset", 0)
        chunk = binary[pos : pos + view["byteLength"]]
        im = images.get(j)
        if im and im["name"].endswith("R") and im["name"] != "finishR":
            chunk = (maps / (im["name"] + ".jpg")).read_bytes()
            im["mimeType"] = "image/jpeg"
        view.update(byteOffset=len(packed), byteLength=len(chunk))
        packed.extend(chunk)
        packed.extend(b"\0" * (-len(packed) % 4))
    data["buffers"][0]["byteLength"] = len(packed)
    header = json.dumps(data, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    payload = (
        struct.pack("<I4s", len(header), b"JSON")
        + header
        + struct.pack("<I4s", len(packed), b"BIN\0")
        + packed
    )
    model.write_bytes(struct.pack("<4sII", b"glTF", 2, len(payload) + 12) + payload)
    print("Validated street GLB:", model.stat().st_size, "bytes")


export()
for o in alt.children:
    o.hide_render = True
sc.render.engine = "CYCLES"
sc.cycles.samples = int(os.getenv("SAMPLES", "36"))
sc.cycles.max_bounces = 4
sc.cycles.transparent_max_bounces = 18
sc.cycles.use_denoising = True
sc.render.film_transparent = True
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGBA"
if os.getenv("QUICK"):
    sc.render.resolution_percentage = 63
sc.render.filepath = str(shot)
bpy.ops.render.render(write_still=True)
python("poster")
if os.getenv("HERO"):
    cam.location = (-1.05, -7.2, 6.75)
    cam.rotation_euler = (V((-1.1, 5.2, 6.85)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = 36 * 9 / 16 / (2 * math.tan(math.radians(24.5)))
    sc.render.filepath = str(maps / "hero.png")
    bpy.ops.render.render(write_still=True)
    python("hero")
