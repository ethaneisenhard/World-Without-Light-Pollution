"""Night pass. Build with blender -b -t 6 --python-exit-code 1 -P blender/scene_car.py.
External Python 3 with NumPy and Pillow handles the cached CC0 maps and composite.
"""

from pathlib import Path
import os, sys, json, struct, subprocess, random
from math import cos, exp, hypot, pi, sin, sqrt, tau

ROOT = Path(__file__).resolve().parent
MAP = ROOT / "maps_car"
PUB = ROOT.parent / "public"
GLB = PUB / "models/car.glb"
PNG = ROOT / "render-car.png"
JPG = PUB / "textures/thumb-car.jpg"
assets = dict(
    road="asphalt_02",
    stone="gravel_ground_01",
    oak="rough_wood",
    bark="pine_bark",
    zinc="metal_plate_02",
)


def download():
    # Poly Haven CC0, https://polyhaven.com/license
    from hashlib import md5
    from concurrent.futures import ThreadPoolExecutor
    from io import BytesIO
    from PIL import Image

    MAP.mkdir(exist_ok=True)

    def fetch(url):
        return subprocess.check_output(
            ["curl", "-fsSL", "--max-time", "24", "--retry", "1", url]
        )

    def get(asset):
        try:
            data = json.loads(fetch("https://api.polyhaven.com/files/" + asset))
        except Exception as e:
            print(e)
            return
        for key in ("Diffuse", "nor_gl", "Rough"):
            try:
                dest = MAP / (asset + "_" + key + ".jpg")
                meta = data[key]["1k"]["jpg"]
                raw = dest.read_bytes() if dest.exists() else fetch(meta["url"])
                assert len(raw) == meta["size"] and md5(raw).hexdigest() == meta["md5"]
                img = Image.open(BytesIO(raw))
                assert img.size == (1024, 1024)
                img.verify()
                dest.write_bytes(raw)
                print("Verified", dest.name, flush=True)
            except Exception as e:
                print(asset, key, e, flush=True)

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(get, assets.values()))


def prepare():
    from PIL import Image, ImageDraw, ImageFont
    import numpy as np

    rng = np.random.default_rng(4786)

    def grain(w, h):
        return np.asarray(
            Image.fromarray(rng.normal(size=(h, w)).astype("f")).resize((1024, 1024), 3)
        )

    def byte(a):
        return np.clip(a, 0, 255).astype("uint8")

    def save(a, name, q=84):
        Image.fromarray(byte(a)).save(MAP / (name + ".jpg"), quality=q, optimize=True)

    y, x = np.mgrid[:1024, :1024] / 1024
    for name, asset in assets.items():

        def src(channel):
            return np.asarray(
                Image.open(MAP / (asset + "_" + channel + ".jpg")).convert("RGB"),
                dtype="f",
            )

        col = src("Diffuse")
        nor = src("nor_gl")
        rough = src("Rough")[:, :, 0]
        # Recenter normal channels, including the gamma-encoded gravel scan.
        xy = nor[:, :, :2] - nor[:, :, :2].mean(axis=(0, 1))
        if name == "road":
            track = np.exp(-(((abs(x - 0.5) - 0.24) / 0.066) ** 4))
            damp = np.clip(
                0.69 * track + 0.19 * grain(50, 5) + 0.10 * grain(256, 16), 0, 1
            )
            col *= 0.74 - 0.14 * damp[:, :, None]
            rough = rough * 0.90 - 91 * damp + grain(512, 512) * 7
            xy *= 1.12 - 0.45 * damp[:, :, None]
            wear = grain(400, 400) + grain(90, 90) * 0.7 + grain(12, 12) * 0.55
            for kind, tint in [("edge", [210, 211, 200]), ("yellow", [244, 172, 56])]:
                chip = np.clip((wear + 1.8) * 2, 0, 1)[:, :, None]
                save(
                    (col * 0.52 + np.array(tint) * 0.79) * chip + col * (1 - chip), kind
                )
        if name == "stone":
            col *= 0.72
        if name == "zinc":
            # Remove panel seams, retain fine variations in the steel substrate.
            def detail(a):
                return a - np.asarray(
                    Image.fromarray(a).resize((102, 102), 3).resize((1024, 1024), 3)
                )

            patina = grain(17, 17) * 7 + grain(170, 170) * 8 + grain(670, 670) * 5
            col = [164, 166, 165] + (np.clip(detail(col[:, :, 1]), -6, 6) + patina)[
                :, :, None
            ]
            rough = 106 + np.clip(detail(rough), -18, 18) + patina
            xy = np.stack(np.gradient(patina), 2) * 0.64
        save(col, name)
        vec = np.dstack((xy, np.full_like(rough, 121)))
        save(
            127.5 + 127.5 * vec / np.linalg.norm(vec, axis=2, keepdims=True),
            name + "-n",
            88,
        )
        save(
            np.dstack(
                (rough * 0 + 255, rough, rough * 0 + (199 if name == "zinc" else 0))
            ),
            name + "-mr",
        )
    graincoat = grain(190, 190) + grain(1024, 1024)
    save(np.dstack((x * 0 + 255, 58 + graincoat * 4.6, x * 0 + 182)), "mica-mr")
    plate = Image.new("RGB", (800, 190), "#d2d2ca")
    d = ImageDraw.Draw(plate)
    d.rounded_rectangle((4, 4, 795, 185), 16, "#d4d6ce", "#182331", 7)
    d.rectangle((10, 12, 85, 178), "#113a72")
    d.polygon([(21, 102), (48, 54), (73, 102), (47, 87)], fill="white")
    font = ImageFont.truetype(
        "/System/Library/Fonts/Supplemental/Arial Narrow Bold.ttf", 163
    )
    d.text((433, 86), "LV  47  NGT", font=font, fill="#15202a", anchor="mm")
    plate.save(MAP / "plate.jpg", quality=93)
    # Alpha-tested branch sprays. One transparently padded atlas for both species.
    random.seed(191)
    atlas = Image.new("RGBA", (1024, 512), (34, 55, 35, 0))
    draw = ImageDraw.Draw(atlas)

    def twig(x, y, a, l, n, pine):
        u, v = x + cos(a) * l, y + sin(a) * l
        draw.line((x, y, u, v), (50, 43, 31, 255), max(2, int(l * 0.045)))
        for i in range(1, 10 if n == 0 else 7):
            t = i / (9 if n == 0 else 6)
            for s in (-1, 1):
                b = a + s * random.uniform(0.33, 1.15)
                cx, cy = x + (u - x) * t, y + (v - y) * t
                if n > 0:
                    twig(
                        cx,
                        cy,
                        b,
                        l * random.uniform(0.22, 0.47) * (1.35 - 0.73 * t),
                        n - 1,
                        pine,
                    )
                else:
                    r = random.uniform(10, 27) if pine else random.uniform(10, 23)
                    k = random.uniform(0.58, 1.35) * (1.12 - cy / 1300)
                    rgb = (41, 71, 54) if pine else (76, 88, 42)
                    dx, dy = cos(b) * r, sin(b) * r
                    w = 0.095 if pine else 0.46
                    draw.polygon(
                        [
                            (cx, cy),
                            (cx + 0.5 * dx - w * dy, cy + 0.5 * dy + w * dx),
                            (cx + dx, cy + dy),
                            (cx + 0.5 * dx + w * dy, cy + 0.5 * dy - w * dx),
                        ],
                        tuple(int(c * k) for c in rgb) + (255,),
                    )

    for i in range(2):
        for a in [-0.52, 0, 0.52]:
            twig(256 + 512 * i, 490, -pi / 2 + a, 278 if a else 346, 2, i)
    atlas.save(MAP / "spray.png", optimize=True)


def verify():
    raw = GLB.read_bytes()
    assert struct.unpack_from("<4sII", raw) == (b"glTF", 2, len(raw))
    size = struct.unpack_from("<I", raw, 12)[0]
    g = json.loads(raw[20 : 20 + size])
    nodes = {n["name"]: n for n in g["nodes"]}
    assert all(
        k in nodes
        for k in (
            "View",
            "Touring",
            "FIXTURE_PRIMARY",
            "FIXTURE_ALT",
            "DIFFUSE_COVER",
            "EMISSIVE_SOURCE",
        )
    )
    assert all(nodes[k]["children"] for k in ("FIXTURE_PRIMARY", "FIXTURE_ALT"))
    assert len(g["cameras"]) == 1 and len(nodes["View"]["extras"]["focus"]) == 3
    assert all(
        "TEXCOORD_0" in p["attributes"] for m in g["meshes"] for p in m["primitives"]
    )
    assert all("bufferView" in i for i in g["images"])
    assert any(
        "normalTexture" in m and "metallicRoughnessTexture" in m["pbrMetallicRoughness"]
        for m in g["materials"]
    )
    print(
        "Verified GLB:",
        len(raw),
        "bytes;",
        len(g["meshes"]),
        "meshes;",
        len(g["images"]),
        "images",
    )
    return g


def pack():
    # Keep the full 1K maps for Cycles. Mip down the smaller materials for the viewer.
    from io import BytesIO
    from PIL import Image

    raw = GLB.read_bytes()
    g = verify()
    start = 28 + struct.unpack_from("<I", raw, 12)[0]
    images = {i["bufferView"]: i for i in g["images"]}
    binary = bytearray()
    for index, view in enumerate(g["bufferViews"]):
        old = start + view.get("byteOffset", 0)
        payload = raw[old : old + view["byteLength"]]
        if index in images:
            image = images[index]
            kind = image["name"].split("-")[0]
            side = {
                "edge": 384,
                "yellow": 384,
                "oak": 384,
                "stone": 512,
                "zinc": 384,
                "bark": 512,
                "mica": 512,
            }.get(kind)
            if side:
                buf = BytesIO()
                Image.open(BytesIO(payload)).resize(
                    (side, side), Image.Resampling.LANCZOS
                ).save(buf, "JPEG", quality=85, optimize=True)
                payload = buf.getvalue()
        view["byteOffset"] = len(binary)
        view["byteLength"] = len(payload)
        binary.extend(payload)
        binary.extend(bytes(-len(binary) % 4))
    g["buffers"][0]["byteLength"] = len(binary)
    js = json.dumps(g, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    GLB.write_bytes(
        struct.pack(
            "<4sIIII", b"glTF", 2, 28 + len(js) + len(binary), len(js), 0x4E4F534A
        )
        + js
        + struct.pack("<II", len(binary), 0x004E4942)
        + binary
    )


def poster():
    from PIL import Image, ImageFilter
    import numpy as np

    render = Image.open(PNG).convert("RGBA")
    w, h = render.size
    y, x = np.mgrid[:h, :w] / np.array([h, w])[:, None, None]
    rng = np.random.default_rng(6643)
    dust = np.asarray(
        Image.open(PUB / "textures" / "dust.webp").convert("RGB"), dtype="f"
    )
    alt = 0.36 - y * 0.56
    sky = dust[
        np.clip(((0.84 - alt) * dust.shape[0]).astype(int), 0, dust.shape[0] - 1),
        ((x * 0.66 + 0.103) * dust.shape[1]).astype(int),
    ]
    sky = sky * 1.16 + [5, 10, 29] + np.exp(-abs(alt[:, :, None]) * 6.4) * [69, 87, 105]
    sy = rng.integers(0, h, w * 3)
    sx = rng.integers(0, w, w * 3)
    sky[sy, sx] += rng.uniform(11, 174, (w * 3, 1))

    def rgb(a):
        return Image.fromarray(np.uint8(np.clip(a, 0, 255)))

    shot = np.asarray(render, dtype=float)
    comp = sky * (1 - shot[:, :, 3:] / 255) + shot[:, :, :3] * shot[:, :, 3:] / 255
    bright = rgb((comp - 164) * 1.6)
    for r, k in [(3, 0.46), (10, 0.44), (31, 0.32)]:
        comp += k * np.asarray(bright.filter(ImageFilter.GaussianBlur(r * w / 960)))
    # Scatter from each LED at the camera projection, scaled with the render.
    for cx, cy in np.asarray(sys.argv[2:], float).reshape((-1, 2)):
        dx, dy = x - cx, (y - cy) * h / w
        rad = np.hypot(dx, dy)
        glow = (
            71 * np.exp(-rad * 37)
            + 17 * np.exp(-rad * 10)
            + 32 * np.exp(-abs(dy) * 565 - abs(dx) * 14)
        )
        comp += glow[:, :, None] * [0.66, 0.835, 1]
    rgb(comp).resize((960, 540), Image.Resampling.LANCZOS).save(
        JPG, quality=96, subsampling=0, optimize=True
    )


if "bpy" not in sys.modules:
    if __name__ == "__main__":
        if "maps" in sys.argv:
            if not (MAP / "asphalt_02_Diffuse.jpg").exists():
                download()
            prepare()
        if "pack" in sys.argv:
            pack()
        if "verify" in sys.argv:
            verify()
        if "poster" in sys.argv:
            poster()
    sys.exit()

import bpy, bmesh
from mathutils import Vector as V
from bpy_extras.object_utils import world_to_camera_view


def external(*args):
    subprocess.run(
        [
            os.getenv("CAR_PYTHON", "/usr/bin/python3"),
            str(Path(__file__).resolve()),
            *args,
        ],
        check=True,
    )


if not (MAP / "spray.png").exists():
    external("maps")
bpy.ops.wm.read_factory_settings(use_empty=True)
random.seed(910)
rand = random.uniform
sc = bpy.context.scene
mats = {}


def mat(name, rgb=(1, 1, 1), r=0.42, m=0, tex=None, pbr=False, glow=None, alpha=1):
    material = bpy.data.materials.new(name)
    mats[name] = material
    t = material.node_tree
    shader = t.nodes.get("Principled BSDF")

    def img(file, linear=False):
        n = t.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(str(MAP / file), check_existing=True)
        if linear:
            n.image.colorspace_settings.name = "Non-Color"
        return n.outputs

    def setval(k, val):
        if isinstance(val, bpy.types.NodeSocket):
            t.links.new(val, shader.inputs[k])
        else:
            shader.inputs[k].default_value = val

    setval("Base Color", (*rgb, 1))
    setval("Roughness", r)
    setval("Metallic", m)
    if tex:
        maps = img(tex + ".jpg" if tex != "spray" else "spray.png")
        setval("Base Color", maps[0])
        if tex == "spray":
            test = t.nodes.new("ShaderNodeMath")
            test.operation = "GREATER_THAN"
            test.inputs[1].default_value = 0.5
            t.links.new(maps[1], test.inputs[0])
            setval("Alpha", test.outputs[0])
    if pbr:
        if tex:
            normal = t.nodes.new("ShaderNodeNormalMap")
            normal.inputs[0].default_value = 0.68
            t.links.new(img(tex + "-n.jpg", True)[0], normal.inputs["Color"])
            setval("Normal", normal.outputs[0])
        split = t.nodes.new("ShaderNodeSeparateColor")
        t.links.new(img((tex or "mica") + "-mr.jpg", True)[0], split.inputs[0])
        setval("Roughness", split.outputs[1])
        setval("Metallic", split.outputs[2])
    if alpha < 1:
        material.surface_render_method = "BLENDED"
        setval("Alpha", alpha)
    if name == "Titanium":
        setval("Coat Weight", 0.88)
        setval("Coat Roughness", 0.145)
    if glow:
        setval("Emission Color", (*glow[0], 1))
        setval("Emission Strength", glow[1])
    return material


for name in assets:
    mat(name, tex=name, pbr=True)
for name in ("yellow", "edge", "plate"):
    mat(name, r=0.54, tex=name)
mat("leaf", r=0.87, tex="spray")
mat("Titanium", (0.256, 0.315, 0.373), pbr=True)
mat("glass", (0.004, 0.011, 0.015), 0.046, 0.026, alpha=0.858)
mat("obsidian", (0.005, 0.007, 0.009), 0.19, 0.4)
mat("rubber", (0.011, 0.012, 0.014), 0.58)
mat("felt", (0.004, 0.005, 0.007), 0.87)
mat("graphite", (0.056, 0.063, 0.072), 0.29, 0.68)
mat("alloy", (0.49, 0.51, 0.54), 0.235, 0.86)
mat("mirror", (0.79, 0.82, 0.85), 0.11, 0.96)
mat("rotor", (0.22, 0.205, 0.19), 0.39, 0.86)
mat("vermilion", (0.38, 0.023, 0.008), 0.28, 0.42)
mat("cabin", (0.052, 0.044, 0.041), 0.57)
mat("stop", (0.24, 0.003, 0.002), 0.2, 0.32, glow=((1, 0.01, 0.001), 0.66))
mat("projector", (0.76, 0.85, 0.95), 0.1, 0.09, glow=((0.78, 0.895, 1), 42))
mat("frost", (0.64, 0.76, 0.8), 0.31, 0.02, alpha=0.48)
mat("amber", (0.93, 0.29, 0.016), 0.27, 0.32)
mat("grass", (0.028, 0.046, 0.022), 0.96)
mat("ridge", (0.019, 0.029, 0.042), 1)
mat("distant", (0.9, 0.59, 0.28), glow=((1, 0.57, 0.22), 3))


def obj(name, data=None, parent=None, location=(0, 0, 0)):
    o = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(o)
    o.parent = parent
    o.location = location
    return o


car = obj("Touring")
hi = obj("FIXTURE_PRIMARY", parent=car)
lo = obj("FIXTURE_ALT", parent=car)
batches = {}


def part(k, verts, faces, parent=car, smooth=True, uv=None, label=None, invert=False):
    pts, polys, coords, shading = batches.setdefault(
        (parent, k, label), ([], [], [], [])
    )
    start = len(pts)
    pts.extend(verts)
    for f in faces:
        if invert:
            f = f[::-1]
        polys.append(tuple(start + i for i in f))
        coords.append([uv[i] for i in f] if uv else None)
        shading.append(smooth)


def flush():
    for (parent, k, label), (pts, faces, coords, smooth) in batches.items():
        mesh = bpy.data.meshes.new(label or k)
        mesh.from_pydata(pts, [], faces)
        mesh.update()
        layer = mesh.uv_layers.new()
        for f, uv, s in zip(mesh.polygons, coords, smooth):
            f.use_smooth = s
            if uv is None:
                axis = max(range(3), key=lambda i: abs(f.normal[i]))
                scale = {"road": 3.6, "stone": 2.7, "oak": 1.42, "bark": 1.5}.get(
                    k, 1.26
                )
                uv = [
                    (
                        pts[i][1 if axis == 0 else 0] / scale,
                        pts[i][1 if axis == 2 else 2] / scale,
                    )
                    for i in f.vertices
                ]
            for j, co in zip(f.loop_indices, uv):
                layer.data[j].uv = co
        if k == "Titanium":
            # Weld the mirrored hood and matching fascia/fender control loops.
            bm = bmesh.new()
            bm.from_mesh(mesh)
            bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=0.00015)
            # Regular Catmull-Clark limit stencil. Keep openings fixed and
            # constrain travel near the panel gaps to the clearcoat seam width.
            limits = []
            for point in bm.verts:
                if (
                    point.is_boundary
                    or len(point.link_edges) != 4
                    or len(point.link_faces) != 4
                ):
                    continue
                if any(len(f.verts) != 4 or not f.smooth for f in point.link_faces):
                    continue
                adjacent = sum(
                    (edge.other_vert(point).co for edge in point.link_edges), V()
                )
                corners = sum(
                    (
                        loop.link_loop_next.link_loop_next.vert.co
                        for loop in point.link_loops
                    ),
                    V(),
                )
                delta = (4 * adjacent + corners - 20 * point.co) / 36
                if delta.length > 0.0025:
                    delta.length = 0.0025
                limits.append((point, delta))
            for point, delta in limits:
                point.co += delta
            bm.to_mesh(mesh)
            bm.free()
            mesh.update()
        mesh.materials.append(mats[k])
        obj(label or k, mesh, parent)
    batches.clear()


def patch(k, fn, n, m, parent=car, flip=False, smooth=True, label=None, uv=None):
    indices = [(i, j) for j in range(m + 1) for i in range(n + 1)]
    verts = [fn(i / n, j / m) for i, j in indices]
    faces = [
        (p, p + 1, p + n + 2, p + n + 1)
        for p, (i, j) in enumerate(indices)
        if i < n and j < m
    ]
    part(
        k,
        verts,
        faces,
        parent,
        smooth,
        [uv(i / n, j / m) if uv else (i / n, j / m) for i, j in indices],
        label,
        flip,
    )


def box(k, p, d, b=0, parent=car, theta=0):
    verts = [
        (x * d[0] / 2, y * d[1] / 2, z * d[2] / 2)
        for z in (-1, 1)
        for x, y in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    ]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7)] + [
        (i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)
    ]
    if b:
        bm = bmesh.new()
        for v in verts:
            bm.verts.new(v)
        bm.verts.ensure_lookup_table()
        for f in faces:
            bm.faces.new([bm.verts[i] for i in f])
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=b, segments=3, affect="EDGES")
        bm.verts.index_update()
        verts = [tuple(v.co) for v in bm.verts]
        faces = [tuple(v.index for v in f.verts) for f in bm.faces]
        bm.free()
    part(
        k,
        [
            (
                p[0] + x * cos(theta) - y * sin(theta),
                p[1] + x * sin(theta) + y * cos(theta),
                p[2] + z,
            )
            for x, y, z in verts
        ],
        faces,
        parent,
        False,
    )


def tube(k, points, r, parent=car, n=6, label=None):
    p = list(map(V, points))
    verts = []
    for i, a in enumerate(p):
        d = (p[min(i + 1, len(p) - 1)] - p[max(0, i - 1)]).normalized()
        if not i:
            u = d.orthogonal().normalized()
        v = d.cross(u).normalized()
        u = v.cross(d)
        size = r[i] if isinstance(r, (tuple, list)) else r
        verts.extend(
            a + (u * cos(t * tau / n) + v * sin(t * tau / n)) * size for t in range(n)
        )
    faces = [
        (j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i)
        for j in range(len(p) - 1)
        for i in range(n)
    ]
    part(
        k,
        verts,
        faces,
        parent,
        label=label,
        uv=[(i / n, j * 0.17) for j in range(len(p)) for i in range(n)]
        if k != "bark"
        else None,
    )


def oval(k, p, d, parent=car, n=16, m=8, label=None):
    def point(u, v):
        a, b = tau * u, pi * (v - 0.5) * 0.99999
        return (
            p[0] + d[0] * cos(a) * cos(b),
            p[1] + d[1] * sin(a) * cos(b),
            p[2] + d[2] * sin(b),
        )

    patch(k, point, n, m, parent, label=label)


def mix(a, b, t):
    return a * (1 - t) + b * t


def curve(pts, t):
    # cubic Hermite interpolant with nonuniform station spacing
    j = next((i for i in range(1, len(pts)) if t <= pts[i][0]), len(pts) - 1)
    a, b, c, d = pts[max(j - 2, 0)], pts[j - 1], pts[j], pts[min(j + 1, len(pts) - 1)]
    h = c[0] - b[0]
    u = max(0, min(1, (t - b[0]) / h))
    return mix(b[1], c[1], u * u * (3 - 2 * u)) + u * (1 - u) * h * (
        (1 - u) * (c[1] - a[1]) / (c[0] - a[0]) - u * (d[1] - b[1]) / (d[0] - b[0])
    )


paint = "Titanium"


def width(y):
    return curve(
        [
            (-2.22, 0.921),
            (-2.09, 0.957),
            (-1.55, 0.988),
            (-1, 0.964),
            (-0.24, 0.95),
            (0.66, 0.962),
            (1.46, 0.995),
            (1.9, 0.966),
            (2.18, 0.933),
        ],
        y,
    )


def belt(y):
    return curve(
        [
            (-2.22, 0.766),
            (-1.56, 0.875),
            (-1, 0.901),
            (0.1, 0.944),
            (1.15, 0.987),
            (1.72, 1.013),
            (2.18, 0.991),
        ],
        y,
    )


def face(x):
    return -2.538 + 0.121 * x * x + 0.218 * (abs(x) / 0.94) ** 10


def flank(y, z):
    h = belt(y)
    w = width(y)
    # rocker recess, negative door scallop and crisp shoulder line
    q = curve(
        [
            (0.145, -0.081),
            (0.19, -0.039),
            (0.223, -0.029),
            (0.255, -0.042),
            (0.32, -0.032),
            (0.52, -0.012),
            (h - 0.114, -0.009),
            (h - 0.071, 0.001),
            (h - 0.052, 0),
            (h - 0.025, -0.011),
            (h, -0.045),
        ],
        z,
    )
    a = hypot(abs(y) - 1.43, max(z - 0.357, 0))
    return w + q + 0.022 * exp(-(((a - 0.405) / 0.066) ** 2))


def crown(y, t):
    front = max(0, (-1 - y) / 1.22)
    return (
        belt(y)
        + 0.045 * (1 - t * t)
        - front * 0.104 * (1 - t**5)
        + 0.018 * exp(-(((t - 0.715) / 0.056) ** 2)) * front
        + 0.009 * sin(pi * t)
    )


def bonnet(y, t, s):
    x = t * (width(y) - 0.045)
    wrap = max(0, (-1 - y) / 1.22) ** 3
    back = max(0, (y - 1.73) / 0.45) ** 2
    return (
        s * x,
        y
        + (face(0.94 * t) + 2.22 - (face(0.94) + 2.22) * t**12) * wrap
        + back * 0.196 * (1 - t**4),
        crown(y, t),
    )


layers = [
    0,
    0.06,
    0.115,
    0.155,
    0.22,
    0.41,
    0.62,
    0.79,
    0.87,
    0.91,
    0.934,
    0.956,
    0.985,
    1,
]


def side(s):
    # The arch lip and fender share their boundary vertices.
    samples = [(-2.22 + 0.022 * i, 0.15) for i in range(18)]
    for center in (-1.43, 1.43):
        if center > 0:
            samples.extend([(-0.96 + i * 0.12, 0.15) for i in range(17)])
        arch = (
            [(center - 0.405, 0.15), (center - 0.396, 0.25)]
            + [
                (center - 0.392 * cos(a * pi / 30), 0.357 + 0.392 * sin(a * pi / 30))
                for a in range(31)
            ]
            + [(center + 0.396, 0.25), (center + 0.405, 0.15)]
        )
        samples.extend(arch)

        def opening(u, v):
            y, z = arch[round(u * (len(arch) - 1))]
            return (s * (flank(y, z) - v * 0.235), y, z)

        patch("felt", opening, len(arch) - 1, 1, flip=s > 0)

        def lip(u, v):
            y, z = arch[round(u * (len(arch) - 1))]
            y2 = y + 0.023 * v * (y - center) / 0.392
            z2 = z + 0.023 * v * max(z - 0.357, 0) / 0.392
            return (s * (flank(y2, z2) + 0.002 + 0.003 * sin(pi * v)), y2, z2)

        patch(paint, lip, len(arch) - 1, 3, flip=s < 0)
    samples.extend([(1.91, 0.15), (2.04, 0.15), (2.13, 0.15), (2.18, 0.15)])

    def skin(u, v):
        y, z0 = samples[round(u * (len(samples) - 1))]
        z = mix(z0, belt(y), layers[round(v * (len(layers) - 1))])
        return (s * flank(y, z), y, z)

    patch(
        paint,
        skin,
        len(samples) - 1,
        len(layers) - 1,
        flip=s < 0,
        uv=lambda u, v: (u * 3, v),
    )
    ys = sorted(set(y for y, _ in samples))
    patch(
        paint,
        lambda u, v: bonnet(ys[round(v * (len(ys) - 1))], u, s),
        24,
        len(ys) - 1,
        flip=s < 0,
        uv=lambda u, v: (u, 3 * v),
    )
    tube(
        "obsidian",
        [bonnet(-2.22 + 1.205 * i / 28, 0.615 + 0.235 * i / 28, s) for i in range(29)],
        0.003,
    )
    # Door shut lines follow the recessed side surfaces.
    for a, b in [(-0.957, -0.914), (0.122, 0.237), (0.988, 1.274)]:
        pts = []
        for i in range(19):
            t = i / 18
            y = mix(a, b, t)
            z = mix(0.222, belt(y), t)
            if a > 0.9:
                y = min(y, 1.43 - sqrt(max(0.412**2 - max(z - 0.357, 0) ** 2, 0)))
            pts.append((s * (flank(y, z) + 0.001), y, z))
        tube("obsidian", pts, 0.003)
    tube(
        "graphite",
        [
            (s * (flank(y, 0.194) + 0.002), y, 0.194)
            for y in (-1.026, -0.84, 0, 0.84, 1.026)
        ],
        0.018,
    )
    for y in (-0.034, 0.991):
        z = belt(y) - 0.126
        box("obsidian", (s * (flank(y, z) + 0.004), y, z), (0.019, 0.172, 0.036), 0.009)
        box(
            paint,
            (s * (flank(y, z) + 0.011), y - 0.009, z + 0.003),
            (0.018, 0.144, 0.023),
            0.008,
        )
    tube(
        "obsidian",
        [
            (s * 0.821, -0.77, 0.945),
            (s * 0.921, -0.729, 1.014),
            (s * 1.043, -0.69, 1.047),
        ],
        [0.052, 0.033, 0.024],
    )
    oval("obsidian", (s * 1.043, -0.687, 1.052), (0.148, 0.087, 0.068))
    oval(paint, (s * 1.046, -0.698, 1.074), (0.147, 0.082, 0.055))
    oval("mirror", (s * 1.052, -0.631, 1.058), (0.115, 0.022, 0.048))
    tube(
        "alloy",
        [
            (s * 1.184, -0.711, 1.055),
            (s * 1.14, -0.76, 1.055),
            (s * 1.05, -0.781, 1.055),
        ],
        0.006,
    )


# Continuous, raked greenhouse. Center glass projects beyond the pillars at the cowl.
stations = [
    -1.13,
    -1.075,
    -1.03,
    -0.985,
    -0.925,
    -0.82,
    -0.66,
    -0.5,
    -0.34,
    -0.22,
    -0.16,
    -0.12,
    -0.075,
    0,
    0.115,
    0.206,
    0.306,
    0.42,
    0.56,
    0.71,
    0.81,
    0.89,
    0.99,
    1.1,
    1.23,
    1.39,
    1.54,
    1.65,
    1.71,
    1.74,
    1.82,
    1.93,
    2.01,
]


def roof(y):
    return curve(
        [
            (-1.13, 0.898),
            (-1.01, 0.934),
            (-0.48, 1.255),
            (-0.16, 1.383),
            (0.16, 1.423),
            (0.59, 1.418),
            (0.94, 1.363),
            (1.34, 1.232),
            (1.75, 1.091),
            (2.01, 1.015),
        ],
        y,
    )


def roofw(y):
    return curve(
        [
            (-1.13, 0.847),
            (-0.95, 0.809),
            (-0.21, 0.699),
            (0.38, 0.695),
            (1, 0.717),
            (1.58, 0.766),
            (2.01, 0.82),
        ],
        y,
    )


def canopy(s, y, t):
    mid = max(0, min(1, (roof(y) - belt(y)) / 0.1))
    front = max(0, min(1, -y))
    back = max(0, min(1, y - 1))
    return (
        s * t * roofw(y),
        y + (-0.116 * front + 0.155 * back) * (1 - t * t),
        roof(y) + (0.054 - 0.013 * front) * (1 - t * t) + 0.012 * mid * (1 - t**8),
    )


def window(s, y, v):
    x0 = width(y) - 0.088
    z0 = crown(y, x0 / (width(y) - 0.045)) - 0.009
    return (s * (mix(x0, roofw(y), v) + 0.026 * sin(pi * v)), y, mix(z0, roof(y), v))


def greenhouse(s):
    for a, b, k in [
        (0, 2, "obsidian"),
        (2, 10, "glass"),
        (10, 21, paint),
        (21, 29, "glass"),
        (29, 32, paint),
    ]:
        patch(
            k,
            lambda u, v: canopy(s, stations[a + round(v * (b - a))], u),
            12,
            b - a,
            flip=s < 0,
        )
        if k == "glass":
            for y in (stations[a], stations[b]):
                tube("obsidian", [canopy(s, y, i / 16) for i in range(17)], 0.012)
            tube(paint, [canopy(s, y, 1) for y in stations[a : b + 1]], 0.026)
    for a, b, k in [
        (0, 4, paint),
        (4, 15, "glass"),
        (15, 16, "obsidian"),
        (16, 25, "glass"),
        (25, 32, paint),
    ]:
        patch(
            k,
            lambda u, v: window(s, stations[a + round(u * (b - a))], v),
            b - a,
            5,
            flip=s < 0,
        )
        if k == "glass":
            for y in (stations[a], stations[b]):
                tube("obsidian", [window(s, y, i / 5) for i in range(6)], 0.012)
    for v, r, k in [
        (0.985, 0.018, paint),
        (0.943, 0.009, "obsidian"),
        (0.043, 0.013, "obsidian"),
        (0.026, 0.007, "alloy"),
    ]:
        tube(
            k,
            [
                (x + s * 0.009, y, z)
                for x, y, z in [window(s, y, v) for y in stations[3:27]]
            ],
            r,
        )
    for y in (0.14, 1.078):
        box("cabin", (0.419 * s, y, 1.016), (0.446, 0.166, 0.551), 0.07, theta=0)
        box("cabin", (0.419 * s, y + 0.036, 1.279), (0.249, 0.133, 0.179), 0.061)
    tube(
        "obsidian",
        [
            (s * 0.81, -0.86, 0.983),
            (s * 0.34, -1.014, 0.989),
            (s * 0.032, -1.055, 0.973),
        ],
        0.009,
    )


for s in (-1, 1):
    side(s)
    greenhouse(s)
box("felt", (0, 0.02, 0.423), (1.46, 4.375, 0.52), 0.062)
box("felt", (0, 0.23, 0.865), (1.648, 2.15, 0.12), 0.054)
tube(
    "rubber",
    [
        (
            0.428 + 0.179 * cos(tau * i / 32),
            -0.517 + 0.043 * sin(tau * i / 32),
            1.018 + 0.167 * sin(tau * i / 32),
        )
        for i in range(33)
    ],
    0.02,
)


def nose(x, z):
    return (
        face(x)
        + 0.016
        + 0.026 * exp(-(((z - 0.63) / 0.101) ** 2))
        + 0.064 * exp(-(((z - 0.225) / 0.116) ** 2))
    )


def fascia(s, u, v, rear):
    y = 2.18 if rear else -2.22
    xt, yt, zt = bonnet(y, u, s)
    z = mix(0.15, zt, layers[round(v * (len(layers) - 1))])
    x = flank(y, z) * u
    f = (yt + 0.031 * (1 - v)) if rear else mix(nose(x, z), yt, v**15)
    if v == 1:
        return (xt, yt, zt)
    return (s * x, mix(f, y, u**12), z)


for s in (-1, 1):
    for rear in (True, False):
        patch(
            paint,
            lambda u, v: fascia(s, u, v, rear),
            24,
            len(layers) - 1,
            flip=rear == (s > 0),
        )

    def lamp(u, v, depth=0):
        x = 0.394 + u * 0.469 + 0.042 * (1 - v) * (1 - u)
        z = 0.557 + 0.064 * u**2 + v * (0.131 - 0.037 * u)
        return (s * x, face(x) - 0.016 - depth, z)

    patch("obsidian", lamp, 18, 3, flip=s < 0)
    tube(
        "graphite",
        [lamp(i / 24, 0, 0.003) for i in range(25)]
        + [lamp(1, 1, 0.003)]
        + [lamp(i / 24, 1, 0.003) for i in range(24, -1, -1)]
        + [lamp(0, 0, 0.003)],
        0.009,
    )
    tube(
        "projector",
        [lamp(0.052, 0.28, 0.011), lamp(0.073, 0.14, 0.011)]
        + [lamp(0.099 + i * 0.037, 0.14, 0.011) for i in range(24)],
        0.005,
        label="EMISSIVE_SOURCE",
    )
    for i in range(3):
        u = 0.865 + i * 0.035
        tube("amber", [lamp(u, 0.35, 0.009), lamp(u + 0.011, 0.81, 0.009)], 0.006)

    def lens(u, v):
        x, y, z = lamp(u, v, 0.039)
        return (x, y - 0.002 * sin(2 * pi * u * 29), z)

    patch("frost", lens, 94, 2, flip=s < 0, label="DIFFUSE_COVER")
    for x, rad, zc in [(0.59, 0.052, 0.64), (0.729, 0.044, 0.644)]:
        yc = -2.51 if x == 0.59 else face(x) - 0.029

        def optic(a, r, offset):
            dx = rad * r * cos(a)
            return (
                s * (x + dx),
                yc + dx * (0.165 if x == 0.59 else 0.36) + offset,
                zc + rad * r * sin(a),
            )

        patch(
            "mirror",
            lambda u, v: optic(tau * u, 0.44 + 0.6 * v, 0.013 - 0.027 * v * v),
            28,
            4,
            hi,
            flip=s > 0,
        )
        for parent in (hi, lo):
            tube(
                "alloy",
                [optic(i * tau / 32, 1.02, -0.013) for i in range(33)],
                0.005,
                parent,
            )
        oval(
            "projector",
            (s * x, yc, zc),
            (0.63 * rad, 0.017, 0.63 * rad),
            n=22,
            label="EMISSIVE_SOURCE",
        )
        patch(
            "mirror",
            lambda u, v: optic(pi + pi * u, 0.44 + 0.6 * v, 0.013 - 0.027 * v * v),
            16,
            3,
            lo,
            flip=s > 0,
        )
        patch(
            "graphite",
            lambda u, v: optic(pi * u, 0.001 + 1.02 * v, -0.023),
            20,
            2,
            lo,
            flip=s > 0,
        )
        box(
            "obsidian",
            (s * x, yc - 0.024, zc - 0.001),
            (0.112, 0.046, 0.006),
            0.002,
            lo,
        )

    # Lower intakes with fins set into a scooped polygonal surround
    def duct(u, v):
        x = 0.606 + 0.236 * u + 0.024 * v - 0.025 * v * u
        z = 0.227 + 0.025 * u + (0.235 - 0.027 * u) * v
        return (s * x, nose(x, z) - 0.024, z)

    patch("felt", duct, 9, 6, flip=s < 0)
    tube(
        "graphite",
        [
            duct(u, v)
            for u, v in [
                (0, 0),
                (0.53, 0),
                (1, 0),
                (1, 0.9),
                (0.92, 1),
                (0.5, 1),
                (0, 1),
                (0, 0),
            ]
        ],
        0.014,
    )
    for j in range(3):
        tube(
            "graphite",
            [
                (x, y - 0.016, z)
                for x, y, z in [duct(i / 8, 0.22 + 0.252 * j) for i in range(9)]
            ],
            0.013,
        )

    # Wraparound rear lighting
    def taillight(u, v):
        x = u * 0.895
        return (x * s, 2.405 - 0.188 * u**4, 0.766 + 0.047 * u + 0.102 * v)

    patch("obsidian", taillight, 24, 2, flip=s > 0)
    for v in (0.24, 0.79):
        tube("stop", [taillight(i / 24, v) for i in range(25)], 0.009)
    tube(
        "graphite", [(s * 0.626, 2.206, 0.238), (s * 0.626, 2.426, 0.238)], 0.066, n=24
    )
    tube("alloy", [(s * 0.626, 2.414, 0.238), (s * 0.626, 2.432, 0.238)], 0.068, n=24)


def grille(u, v, off=0):
    x = (2 * u - 1) * curve(
        [(0, 0.462), (0.11, 0.534), (0.63, 0.491), (0.93, 0.409), (1, 0.366)], v
    )
    z = 0.204 + 0.435 * v
    return (x, nose(x, z) - 0.023 - off, z)


patch("felt", grille, 26, 18)
outline = (
    [grille(i / 28, 0) for i in range(29)]
    + [grille(1, i / 16) for i in range(1, 17)]
    + [grille(1 - i / 28, 1) for i in range(1, 29)]
    + [grille(0, 1 - i / 16) for i in range(1, 17)]
)
tube("graphite", outline, 0.021, n=8)
tube("alloy", [(x, y - 0.016, z) for x, y, z in outline], 0.006)
for i in range(1, 14):
    tube("graphite", [grille(j / 16, i / 14, 0.011) for j in range(17)], 0.007, n=5)
for i in range(1, 30):
    tube("obsidian", [grille(i / 30, j / 7, 0.008) for j in range(8)], 0.005, n=4)
tube(
    "graphite",
    [(x, face(x) + 0.020, 0.153) for x in [-0.907 + i * 1.814 / 36 for i in range(37)]],
    0.031,
    n=10,
)
tube(
    "mirror",
    [
        (x, -2.568, z)
        for x, z in [
            (0, 0.607),
            (0.049, 0.576),
            (0, 0.544),
            (-0.049, 0.576),
            (0, 0.607),
        ]
    ],
    0.007,
)
for s, y in [(1, -2.575), (-1, 2.414)]:
    box("graphite", (0, y, 0.399), (0.495, 0.042, 0.129), 0.013)
    patch(
        "plate",
        lambda u, v: ((u - 0.5) * 0.473 * s, y - 0.022 * s, 0.343 + v * 0.112),
        1,
        1,
    )

# A shared wheel mesh is rotated on the far side; the tread is flattened at the contact patch.
wheel = obj("Front alloy", parent=car, location=(0.857, -1.43, 0.352))


def lathe(k, profile, n=48):
    def pos(u, v):
        x, r = profile[round(v * (len(profile) - 1))]
        return (x, r * cos(tau * u), max(-0.352, r * sin(tau * u)))

    patch(k, pos, n, len(profile) - 1, wheel)


lathe(
    "rubber",
    [
        (-0.11, 0.245),
        (-0.124, 0.283),
        (-0.123, 0.324),
        (-0.11, 0.347),
        (-0.089, 0.356),
        (-0.056, 0.358),
        (-0.051, 0.351),
        (-0.046, 0.358),
        (-0.006, 0.358),
        (0, 0.35),
        (0.006, 0.358),
        (0.046, 0.358),
        (0.051, 0.351),
        (0.056, 0.358),
        (0.089, 0.356),
        (0.108, 0.35),
        (0.124, 0.33),
        (0.127, 0.307),
        (0.126, 0.281),
        (0.117, 0.25),
    ],
    56,
)
lathe(
    "alloy",
    [(0.104, 0.259), (0.124, 0.259), (0.125, 0.246), (0.116, 0.242), (0.098, 0.242)],
)
lathe("graphite", [(0.10, 0.242), (-0.076, 0.242), (-0.076, 0.254), (0.104, 0.255)])
lathe("rotor", [(0.061, 0.194), (0.078, 0.194), (0.079, 0.08), (0.083, 0.079)])
lathe("graphite", [(0.08, 0.086), (0.101, 0.083), (0.103, 0.001)], 32)
lathe("graphite", [(0.106, 0.055), (0.124, 0.05), (0.126, 0.001)], 32)
lathe("alloy", [(0.126, 0.03), (0.128, 0.029), (0.128, 0.025), (0.126, 0.024)], 24)
box("vermilion", (0.088, 0.155, 0.036), (0.055, 0.078, 0.176), 0.018, wheel, theta=0)
for i in range(5):
    a = tau * i / 5
    oval(
        "alloy",
        (0.126, 0.04 * cos(a), 0.04 * sin(a)),
        (0.007, 0.008, 0.008),
        wheel,
        8,
        4,
    )
    for s in (-1, 1):

        def spoke(u, v):
            r = 0.047 + 0.2 * u
            ang = a + s * (0.1 + 0.153 * u) + (0.5 - v) * (0.018 + 0.013 * (1 - u)) / r
            return (
                0.127 - 0.017 * sin(pi * u) + 0.005 * sin(pi * v),
                r * cos(ang),
                r * sin(ang),
            )

        patch("alloy", spoke, 6, 3, wheel, flip=True)
        for v in (0, 1):
            patch(
                "graphite",
                lambda u, t: V(spoke(u, v)) - V((0.021 * t, 0, 0)),
                6,
                1,
                wheel,
                flip=v == 1,
            )
for i in range(52):
    a = tau * i / 52
    for s in (-1, 1):

        def tread(u, v):
            t = a + 0.063 * u + 0.019 * v
            r = 0.3585 - 0.014 * u**6
            return (s * (0.057 + 0.056 * u), cos(t) * r, max(-0.352, sin(t) * r))

        patch("felt", tread, 3, 1, wheel, flip=s > 0)
    if i % 2 == 0:
        oval(
            "felt",
            (0.08, 0.172 * cos(a), 0.172 * sin(a)),
            (0.001, 0.005, 0.005),
            wheel,
            6,
            3,
        )
flush()


def instance(source, name, p, rotation, parent=None, scale=(1, 1, 1)):
    root = obj(name, parent=parent, location=p)
    root.rotation_euler.z = rotation
    root.scale = scale
    for o in source.children:
        obj(o.name, o.data, root)
    return root


for x, y in [(0.857, 1.43), (-0.857, 1.43), (-0.857, -1.43)]:
    instance(wheel, "Wheel", (x, y, 0.352), pi if x < 0 else 0, car)

road = obj("County road")


def strip(k, x, w, a, b, z1, z2, scale):
    patch(
        k,
        lambda u, v: (x + w * u, mix(a, b, v), mix(z1, z2, u)),
        1,
        1,
        road,
        flip=w < 0,
        uv=lambda u, v: ((x + 1.8 + w * u) / scale, mix(a, b, v) / scale),
    )


strip("road", -5.74, 7.88, -34, 78, 0, 0, 3.6)
for i in range(-3, 9):
    strip("yellow", -1.862, 0.124, i * 9.6 - 4.4, i * 9.6 - 1.38, 0.003, 0.003, 0.92)
posts = []
for s, x in [(-1, -5.74), (1, 2.14)]:
    strip("edge", x - s * 0.378, s * 0.123, -34, 78, 0.002, 0.002, 0.92)
    strip("stone", x, s * 2.19, -34, 78, 0, -0.091, 2.73)
    strip("grass", x + 2.19 * s, 44 * s, -34, 78, -0.091, -0.55, 3)
    # Rolled lips and twin corrugations of a 310 mm W beam
    rail = x + 1.31 * s
    section = [
        (0.076, 0.469),
        (0.085, 0.481),
        (0.080, 0.492),
        (0.016, 0.534),
        (0, 0.557),
        (0, 0.573),
        (0.013, 0.589),
        (0.076, 0.622),
        (0.076, 0.642),
        (0.013, 0.678),
        (0, 0.692),
        (0, 0.709),
        (0.016, 0.729),
        (0.077, 0.766),
        (0.085, 0.78),
        (0.075, 0.789),
    ]
    patch(
        "zinc",
        lambda u, v: (
            rail + s * section[round(v * 15)][0],
            mix(-34, 78, u),
            section[round(v * 15)][1],
        ),
        1,
        15,
        road,
        flip=s > 0,
        uv=lambda u, v: (u * 68, v * 0.28),
    )
    for i in range(-15, 35):
        y = i * 2.25 + 0.52
        box("oak", (rail + s * 0.236, y, 0.349), (0.178, 0.185, 0.836), parent=road)
        box("oak", (rail + s * 0.111, y, 0.627), (0.071, 0.171, 0.266), parent=road)
        if abs(y) < 20:
            posts.append((s, rail, y, i))
        if i % 3 == 0:
            box(
                "zinc",
                (rail + s * 0.026, y - 0.099, 0.719),
                (0.103, 0.024, 0.117),
                parent=road,
                theta=s * 0.47,
            )
            box(
                "amber" if s < 0 else "edge",
                (rail + s * 0.029, y - 0.114, 0.719),
                (0.077, 0.007, 0.080),
                parent=road,
                theta=s * 0.47,
            )
for s, x, y, i in posts:
    oval("alloy", (x + 0.068 * s, y, 0.63), (0.015, 0.024, 0.024), road, 8, 4)
    if i % 2 == 0:
        for z in (0.56, 0.703):
            for j in (-1, 1):
                oval("alloy", (x, y + 0.082 * j, z), (0.009, 0.016, 0.016), road, 6, 3)
flush()


# Trunks, forks and sprays are linked instances, varied with independent yaw and height.
def tree(pine):
    group = obj("Grove" if pine else "Maple")

    def spray(a, b, w, roll):
        d = (b - a).normalized()
        side = V((-d.y, d.x, 0)).normalized()
        wing = (side * cos(roll) + d.cross(side) * sin(roll)) * w * 0.5
        part(
            "leaf",
            [a - wing, a + wing, b + wing, b - wing],
            [(0, 1, 2, 3)],
            group,
            uv=[(0.5 * pine + u * 0.5, v) for u, v in [(0, 0), (1, 0), (1, 1), (0, 1)]],
        )

    if pine:
        tube(
            "bark",
            [(0, 0, -0.19), (0.03, 0.01, 2), (0.047, 0.024, 5), (0, 0, 8.75)],
            [0.198, 0.128, 0.081, 0.016],
            group,
            9,
        )
        for i in range(22):
            h = 1.55 + i * 0.319
            for j in range(6):
                a = 2.399 * i + j * 1.047 + rand(-0.23, 0.23)
                d = V((cos(a), sin(a), 0))
                p = V((0.023, 0, h + rand(-0.17, 0.17)))
                length = (1 - i / 25) ** 0.79 * rand(1.61, 2.71)
                end = p + length * (
                    d + V((0, 0, rand(-0.47, 0.04) + 0.48 * (i / 22) ** 3))
                )
                if j % 3 == 0:
                    tube("bark", [p, p.lerp(end, 0.74)], [0.037, 0.009], group, 4)
                for roll in [rand(-0.67, 0.67), rand(0.84, 2.21)]:
                    spray(p, end, rand(0.51, 0.79) * length, roll)
        for j in range(4):
            spray(
                V((0, 0, 7.63)), V((0, 0, 8.99)) + V((0.067, 0.015, 0)), 0.51, j * 0.81
            )
    else:
        trunk = [
            V((0, 0, -0.2)),
            V((0.09, 0.03, 1.6)),
            V((-0.09, 0.18, 2.93)),
            V((-0.31, 0.079, 4.4)),
            V((0.14, 0.03, 5.84)),
        ]
        tube("bark", trunk, [0.286, 0.202, 0.158, 0.107, 0.068], group, 10)
        for i in range(15):
            a = i * 2.399
            d = V((cos(a), sin(a), 0))
            side = V((-sin(a), cos(a), 0))
            j = i // 4 + 1
            root = trunk[j].lerp(trunk[min(j + 1, 4)], (i % 4) / 4)
            mid = root + d * rand(0.55, 1.24) + V((0, 0, rand(0.37, 1.19)))
            end = mid + d * rand(0.54, 1.18) + V((0, 0, rand(0.5, 1.08)))
            tube("bark", [root, mid, end], [0.11 - 0.004 * i, 0.049, 0.021], group, 6)
            for k in range(4):
                fork = mid.lerp(end, k / 3)
                tip = (
                    fork
                    + side * rand(-1.02, 1.02)
                    + d * rand(0.07, 0.9)
                    + V((0, 0, rand(0.34, 1.07)))
                )
                tube("bark", [fork, tip], [0.036, 0.009], group, 4)
                for t in range(6):
                    b = t * 2.399
                    spray(
                        fork.lerp(tip, 0.42),
                        tip + V((cos(b) * 0.75, sin(b) * 0.75, rand(-0.46, 0.91))),
                        rand(1, 1.69),
                        rand(-1.57, 1.57),
                    )
    flush()
    return group


trees = [tree(False), tree(True)]
trees[0].location = (-9, 2.2, -0.09)
trees[1].location = (6, 7, -0.09)
for s, x in [(-1, -8.6), (1, 5.24)]:
    for i in range(17):
        y = -8 + i * 2.85 + rand(-1.1, 1.1)
        if -7 < y < 4 and s < 0:
            continue
        if 4 < y < 8 or (s < 0 and 9 < y < 22):
            continue
        pine = random.random() < 0.68
        size = rand(0.64, 1.23)
        instance(
            trees[pine],
            "Grove" if pine else "Maple",
            (x + s * rand(0, 4.1), y, -0.12),
            rand(0, tau),
            scale=(size, size, rand(0.57, 1.41)),
        )
# Low foothills, sporadic farm lights through gaps, embankment vegetation
for i in range(12):
    t = rand(1.81, 2.98)
    r = rand(25, 45)
    if -7 < r * cos(t) < 5:
        continue
    size = rand(0.4, 0.71)
    instance(
        trees[i % 2],
        "Woodland",
        (r * cos(t), r * sin(t), -0.4),
        rand(0, tau),
        scale=(size, size, rand(0.19, 0.45)),
    )
for j in range(2):
    ring = []
    for i in range(241):
        t = tau * i / 240
        r = 54 + 22 * j + rand(-3, 3)
        h = 4 + 3 * j + 1.75 * sin(9 * t + j) + 1.55 * sin(5 * t) + rand(-0.6, 0.6)
        ring.append((r * cos(t), r * sin(t), h))
    patch(
        "ridge",
        lambda u, v: (*ring[round(u * 240)][:2], mix(-3, ring[round(u * 240)][2], v)),
        240,
        1,
        road,
        flip=True,
    )
for i in range(106):
    t = rand(0, pi)
    p = V((43 * cos(t), 43 * sin(t), rand(0.32, 1.96)))
    for j in range(random.randint(1, 3)):
        box(
            "distant",
            p + V((j * 0.46, 0, 0)),
            (rand(0.05, 0.136), 0.094, rand(0.047, 0.126)),
            parent=road,
        )
for x in (-8, 4.43):
    for i in range(112):
        p = V((x + rand(-0.21, 0.22), rand(-11, 22), -0.125))
        for j in range(4):
            d = V((rand(-0.29, 0.29), rand(-0.27, 0.27), rand(0.18, 0.59)))
            part("grass", [p, p + V((0.047, 0.029, 0)), p + d], [(0, 1, 2)], road)
flush()

eye = (4.17, -7.95, 1.875)
target = (-0.374, -1.17, 0.903)
cam = obj("View", bpy.data.cameras.new("Cinema"), location=eye)
sc.camera = cam
cam.data.lens = 41
cam.data.clip_start = 0.012
cam.data.clip_end = 210
cam["focus"] = [target[0], target[2], -target[1]]
cam.rotation_euler = (V(target) - V(eye)).to_track_quat("-Z", "Y").to_euler()
sc.render.resolution_x = 1440
sc.render.resolution_y = 810
sc.render.resolution_percentage = 100
bpy.context.view_layer.update()
if not os.getenv("SKIP_GLB"):
    bpy.ops.export_scene.gltf(
        filepath=str(GLB),
        export_format="GLB",
        export_cameras=True,
        export_extras=True,
        export_yup=True,
        export_image_format="AUTO",
    )
    verify()
    external("pack", "verify")
if os.getenv("SKIP_RENDER"):
    sys.exit()
for o in sc.objects:
    if o.parent == lo or o.name.startswith("DIFFUSE_COVER"):
        o.hide_render = True
sc.world = bpy.data.worlds.new("Starlight")
sc.world.node_tree.nodes.get("Background").inputs[0].default_value = (
    0.058,
    0.091,
    0.19,
    1,
)


def light(name, p, aim, color, power, size, h=None, spot=False):
    data = bpy.data.lights.new(name, "SPOT" if spot else "AREA")
    data.color = color
    data.energy = power
    if spot:
        data.spot_size = 0.685
        data.spot_blend = 0.54
        data.shadow_soft_size = size
    else:
        data.specular_factor = 0.12
        data.shape = "RECTANGLE"
        data.size = size
        data.size_y = h or size
    o = obj(name, data, location=p)
    if name in ("Blue hour", "Last light"):
        o.visible_glossy = False
    o.rotation_euler = (V(aim) - V(p)).to_track_quat("-Z", "Y").to_euler()


light("Blue hour", (-5, 3, 11), (0, 0, 0), (0.36, 0.56, 1), 1830, 9, 2)
light("Sky reflection", (6, 1, 5), (0, 0, 0.9), (0.49, 0.68, 1), 464, 7, 0.61)
light("Horizon", (-3.8, -9, 4.5), (0, 0, 0.8), (0.7, 0.81, 1), 328, 6, 1.4)
light("Treeline", (-11, -3, 7), (-8, 4, 2), (0.28, 0.51, 1), 980, 7)
light("Last light", (1, 8, 1.8), (0, 0, 0.6), (1, 0.58, 0.32), 180, 5, 0.31)
for s in (-1, 1):
    light(
        "LED",
        (s * 0.59, -2.537, 0.64),
        (s * 0.734, -7, 0),
        (0.77, 0.898, 1),
        1370,
        0.021,
        spot=True,
    )
# A short atmospheric path through the two headlight cones. Viewer draws its own mist.
mist = bpy.data.materials.new("Night haze")
t = mist.node_tree
t.nodes.remove(t.nodes.get("Principled BSDF"))
volume = t.nodes.new("ShaderNodeVolumeScatter")
volume.inputs["Density"].default_value = 0.0062
volume.inputs["Anisotropy"].default_value = 0.38
t.links.new(volume.outputs[0], t.nodes.get("Material Output").inputs["Volume"])
mats["mist"] = mist
box("mist", (0, -7.5, 2.5), (11, 10, 5.4), parent=None)
flush()
sc.render.engine = "CYCLES"
sc.cycles.samples = int(os.getenv("SAMPLES", "36"))
sc.cycles.max_bounces = 5
sc.cycles.transparent_max_bounces = 16
sc.cycles.use_denoising = True
sc.render.film_transparent = True
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGBA"
sc.render.filepath = str(PNG)
sc.view_settings.look = "AgX - Medium High Contrast"
if os.getenv("DRAFT"):
    sc.render.resolution_percentage = 67
bpy.ops.render.render(write_still=True)
points = [world_to_camera_view(sc, cam, V((s * 0.59, -2.51, 0.64))) for s in (-1, 1)]
external("poster", *[str(t) for v in points for t in [v.x, 1 - v.y]])
