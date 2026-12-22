"""Six glTF dioramas with shared authored geometry and matched Cycles cameras."""

import bpy, bmesh, random, sys, os
from math import sin, cos, pi, sqrt
from mathutils import Vector
from pathlib import Path

root = Path(__file__).resolve().parent
out = root.parent / "public" / "models"
V = Vector
rand = random.uniform


def material(
    name,
    color=(0.14, 0.17, 0.21),
    metal=0,
    rough=0.48,
    texture=None,
    emit=None,
    power=1,
):
    m = bpy.data.materials.new(name)
    tree = m.node_tree
    p = tree.nodes.get("Principled BSDF")

    def link(a, b):
        tree.links.new(a, b)

    def tex(file, linear=False):
        t = tree.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(
            str(root / "maps" / (file + ".jpg")), check_existing=True
        )
        if linear:
            t.image.colorspace_settings.name = "Non-Color"
        return t.outputs[0]

    for key, value in [
        ("Base Color", (*color, 1)),
        ("Metallic", metal),
        ("Roughness", rough),
    ]:
        p.inputs[key].default_value = value
    if texture:
        link(tex(texture), p.inputs["Base Color"])
        if texture not in ("film", "plate"):
            normal = tree.nodes.new("ShaderNodeNormalMap")
            normal.inputs[0].default_value = 0.65
            link(tex(texture + "-n", True), normal.inputs["Color"])
            link(normal.outputs[0], p.inputs["Normal"])
            link(tex(texture + "-r", True), p.inputs["Roughness"])
    if emit:
        if isinstance(emit, str):
            link(tex(emit), p.inputs["Emission Color"])
        else:
            p.inputs["Emission Color"].default_value = (*emit, 1)
        p.inputs["Emission Strength"].default_value = power
    mats[name] = m


def materials():
    for t in ["road", "stone", "brick", "linen", "bark", "leaf", "oak", "film"]:
        material(t, texture=t)
    material("plate", texture="plate")
    material("iron", (0.056, 0.067, 0.078), 0.6, 0.28)
    material("silver", (0.6, 0.64, 0.69), 0.77, 0.21)
    material("brass", (0.64, 0.36, 0.13), 0.68, 0.26)
    material("black", (0.009, 0.012, 0.015), 0.1, 0.42)
    material("paint", (0.15, 0.26, 0.37), 0.52, 0.22)
    material("glass", (0.018, 0.042, 0.070), 0.34, 0.18)
    material("tail", (0.4, 0.02, 0.01), emit=(1, 0.025, 0.005), power=0.6)
    material("plaster", (0.4, 0.43, 0.44))
    material("trim", (0.72, 0.68, 0.55))
    material("ochre", (0.74, 0.33, 0.092))
    material("wine", (0.36, 0.045, 0.04))
    material("velvet", (0.06, 0.14, 0.16))
    material("window", emit=(1, 0.48, 0.15), power=1.55)
    material("frost", (0.8, 0.86, 0.93))
    material("bulb", emit=(1, 0.82, 0.56), power=28)
    for name in ("oled", "film", "sign0", "sign1", "sign2", "sign3"):
        material(
            "lit-" + name,
            (0.001,) * 3,
            emit=name,
            power=1.65 if name == "oled" else 3.2,
        )


def obj(name, data=None, parent=None):
    o = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(o)
    o.parent = parent
    return o


def mesh(mat, pts, faces, group=None, smooth=False, bev=0, name=None, uv=None):
    m = bpy.data.meshes.new(mat)
    m.from_pydata(pts, [], faces)
    if bev:
        bm = bmesh.new()
        bm.from_mesh(m)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bev, segments=3, affect="EDGES")
        bm.to_mesh(m)
        bm.free()
    m.update()
    uvs = m.uv_layers.new()
    scale = {"brick": 1.32, "oak": 1.65, "road": 3.2, "linen": 0.51, "leaf": 0.67}.get(
        mat, 2
    )
    for f in m.polygons:
        f.use_smooth = smooth
        axis = max(range(3), key=lambda i: abs(f.normal[i]))
        for j in f.loop_indices:
            k = m.loops[j].vertex_index
            v = m.vertices[k].co / scale
            uvs.data[j].uv = (
                uv[k] if uv else (v[1 if axis == 0 else 0], v[1 if axis == 2 else 2])
            )
    m.materials.append(mats[mat])
    return obj(name or mat, m, group)


def box(mat, pos, d, b=0, g=None, angle=0, name=None):
    points = [
        (x * d[0] / 2, y * d[1] / 2, z * d[2] / 2)
        for z in (-1, 1)
        for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))
    ]
    o = mesh(
        mat,
        points,
        [(3, 2, 1, 0), (4, 5, 6, 7)]
        + [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)],
        g,
        False,
        b,
        name,
    )
    o.location = pos
    o.rotation_euler.x = angle
    return o


def grid(mat, fn, n, m, g=None, wrap=False, name=None):
    width = n if wrap else n + 1
    pts = [fn(i / n, j / m) for j in range(m + 1) for i in range(width)]
    faces = [
        (a + i, a + (i + 1) % width, a + (i + 1) % width + width, a + i + width)
        for a in range(0, m * width, width)
        for i in range(n)
    ]
    return mesh(mat, pts, faces, g, True, name=name)


def ball(mat, pos, r, g=None, name=None, n=20, wave=0):
    def surface(u, v):
        a = 2 * pi * u
        t = pi * (v - 0.5)
        k = 1 + wave * sin(5 * a + 4 * t) * cos(7 * t)
        return (
            k * r[0] * cos(a) * cos(t),
            k * r[1] * sin(a) * cos(t),
            k * r[2] * sin(t),
        )

    o = grid(mat, surface, n, n // 2, g, True, name)
    o.location = pos
    return o


def rod(mat, a, b, r, g=None, r2=None, n=16):
    delta = V(b) - V(a)
    pts = [
        (rad * cos(2 * pi * i / n), rad * sin(2 * pi * i / n), z)
        for rad, z in [(r, 0), (r if r2 is None else r2, delta.length)]
        for i in range(n)
    ]
    o = mesh(
        mat,
        pts,
        [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
        + [tuple(reversed(range(n))), tuple(range(n, 2 * n))],
        g,
        True,
    )
    o.location = a
    o.rotation_euler = delta.to_track_quat("Z", "Y").to_euler()
    return o


def screen(mat, pos, w, h, g=None, name="EMISSIVE_SOURCE", radius=0.001):
    pts = [(0, 0, 0)]
    for i, (u, v) in enumerate([(1, 1), (-1, 1), (-1, -1), (1, -1)]):
        for j in range(9):
            a = (i + j / 8) * pi / 2
            pts.append(
                (
                    u * (w / 2 - radius) + radius * cos(a),
                    0,
                    v * (h / 2 - radius) + radius * sin(a),
                )
            )
    o = mesh(
        mat,
        pts,
        [(0, i + 1, (i + 1) % 36 + 1) for i in range(36)],
        g,
        name=name,
        uv=[(0.5 + x / w, 0.5 + z / h) for x, y, z in pts],
    )
    o.location = pos
    return o


def light(pos, energy, color, size=1, target=None):
    l = bpy.data.lights.new("studio", "AREA" if target else "POINT")
    l.energy = energy
    l.color = color
    o = obj("studio", l)
    o.location = pos
    if target:
        l.shape = "DISK"
        l.size = size
        o.rotation_euler = (V(target) - V(pos)).to_track_quat("-Z", "Y").to_euler()
    else:
        l.shadow_soft_size = size


def glow(p, r, g):
    ball("bulb", p, r, g, "EMISSIVE_SOURCE")
    ball("frost", p, [k * 1.22 for k in r], g, "DIFFUSE_COVER")


def auto(x, y, live):
    # Shell loft with a wheel opening cut into the lower side rail.
    g = obj("Touring")
    g.location = (x, y, 0)

    def shell(u, v):
        t = 2 * u - 1
        ay = abs(t)
        w = 0.95 - 0.18 * ay**6
        top = 0.96 - 0.24 * ay**3 + 0.03 * t
        arch = (
            0.225
            + sqrt(max(0, 0.415**2 - (abs(t * 2.34) - 1.43) ** 2))
            + 0.13 * max(0, 1 - ((abs(t * 2.34) - 1.43) / 0.46) ** 8)
        )
        section = [
            (-0.87, arch),
            (-0.975, arch + 0.04),
            (-1, top - 0.15),
            (-0.985, top - 0.064),
            (-0.94, top),
            (-0.80, top + 0.02),
            (0, top + 0.04),
            (0.80, top + 0.02),
            (0.94, top),
            (0.985, top - 0.064),
            (1, top - 0.15),
            (0.975, arch + 0.04),
            (0.87, arch),
        ]
        a, z = section[round(v * 12)]
        return (a * w, t * 2.34, z)

    grid("paint", lambda u, v: shell(u, 1 - v), 64, 12, g)
    box("black", (0, 0, 0.39), (1.51, 4.45, 0.31), 0.12, g)
    for s in (-1, 1):
        box("paint", (0, 2.243 * s, 0.455), (1.59, 0.23, 0.54), 0.108, g)
        box("iron", (0, 2.31 * s, 0.274), (1.58, 0.14, 0.095), 0.04, g)
        box("trim", (0, 2.407 * s, 0.417), (0.46, 0.018, 0.112), 0.008, g)
        screen("plate", (0, 2.419 * s, 0.417), 0.45, 0.105, g, "Registration")
        box("tail", (0.57 * s, 2.355, 0.64), (0.38, 0.038, 0.09), 0.018, g)
        for ty in (-1.43, 1.43):

            def tire(u, v):
                a = 2 * pi * u
                b = 2 * pi * v
                r = 0.291 + 0.074 * cos(b)
                return (s * 0.864 + 0.115 * sin(b), ty + r * cos(a), 0.367 + r * sin(a))

            grid("black", tire, 36, 12, g, True)
            rod("iron", (s * 0.94, ty, 0.367), (s * 0.962, ty, 0.367), 0.25, g, n=36)
            for i in range(10):
                a = pi * i / 5
                rod(
                    "silver",
                    (s * 0.978, ty, 0.367),
                    (s * 0.97, ty + 0.246 * cos(a), 0.367 + 0.246 * sin(a)),
                    0.024,
                    g,
                    0.012,
                    6,
                )
            rod("silver", (s * 0.96, ty, 0.367), (s * 0.997, ty, 0.367), 0.063, g)
        box("iron", (s * 0.926, 0.04, 0.255), (0.067, 1.98, 0.082), 0.023, g)
        for dy in (-0.11, 0.77):
            box("silver", (s * 0.946, dy, 0.79), (0.026, 0.183, 0.038), 0.01, g)
        rod("iron", (s * 0.805, -0.765, 1), (s * 1.025, -0.79, 1.08), 0.031, g)
        ball("paint", (s * 1.043, -0.8, 1.098), (0.156, 0.089, 0.071), g)
        box("glass", (s * 0.59, -2.347, 0.65), (0.466, 0.091, 0.144), 0.044, g)
        for off in (-0.085, 0.085):
            xx = s * (0.59 + off)
            rod("silver", (xx, -2.393, 0.65), (xx, -2.406, 0.65), 0.062, g)
            if live:
                glow(
                    (x + xx, y - 2.413, 0.65),
                    (0.052, 0.018, 0.047),
                    primary if off > 0 else alt,
                )
        if live:
            light(
                (x + s * 0.59, y - 2.55, 0.64),
                95,
                (0.72, 0.86, 1),
                0.15,
                (x + s * 0.59, y - 6, 0),
            )
    box("black", (0, -2.371, 0.535), (0.76, 0.053, 0.255), 0.025, g)
    for side in (-1, 1):
        box("iron", (side * 0.601, -2.368, 0.357), (0.311, 0.05, 0.139), 0.023, g)
        box("silver", (side * 0.601, -2.398, 0.349), (0.241, 0.012, 0.018), 0.005, g)
        for i in range(3):
            box(
                "iron",
                (side * 0.601, -2.401, 0.364 + i * 0.018),
                (0.234, 0.009, 0.01),
                0,
                g,
            )
        rod(
            "silver",
            (side * 0.398, -2.397, 0.714),
            (side * 0.783, -2.397, 0.716),
            0.011,
            g,
        )
    ball("paint", (0, -2.298, 0.49), (0.883, 0.08, 0.261), g, n=32)
    for side in (-1, 1):
        for z in (0.59, 0.71):
            rod(
                "silver",
                (side * 0.392, -2.401, z),
                (side * 0.753, -2.401, z + 0.006),
                0.008,
                g,
                n=8,
            )
        for j in range(5):
            rod(
                "silver",
                (side * (0.41 + j * 0.014), -2.402, 0.61),
                (side * (0.41 + j * 0.014), -2.402, 0.685),
                0.003,
                g,
                n=6,
            )
        # Sculpted fender trim, rocker and door seams
        for axle in (-1.43, 1.43):
            for i in range(14):

                def arch(a):
                    yy = axle + 0.414 * cos(a)
                    return (
                        side * (0.956 - 0.18 * (yy / 2.34) ** 6),
                        yy,
                        0.343 + 0.42 * sin(a),
                    )

                rod("paint", arch(i * pi / 14), arch((i + 1) * pi / 14), 0.017, g, n=6)
        for yy in [-0.937, 0.126, 0.945]:
            rod(
                "iron",
                (side * 0.946, yy, 0.272),
                (side * 0.951, yy, 0.825),
                0.005,
                g,
                n=5,
            )
        rod(
            "silver",
            (side * 0.949, -1.05, 0.276),
            (side * 0.949, 1.05, 0.276),
            0.009,
            g,
            n=6,
        )
        rod(
            "silver",
            (side * 0.865, -1.063, 0.91),
            (side * 0.865, 1.37, 0.91),
            0.012,
            g,
            n=6,
        )
        for j in range(8):
            rod(
                "iron",
                (side * (0.032 + j * 0.044), -2.392, 0.445),
                (side * (0.032 + j * 0.044), -2.392, 0.707),
                0.006,
                g,
                n=5,
            )
    for k in range(7):
        box("iron", (0, -2.369, 0.522 + k * 0.035), (0.69, 0.073, 0.016), 0.008, g)

    # Sloped glasshouse, roof rails and pillars
    def cabin(u, v):
        a = 2 * v - 1
        t = 2 * u - 1
        h = 1 - abs(t) ** 3
        return (
            a * (0.865 - 0.15 * h),
            0.19 + t * 1.49,
            0.91 + 0.58 * h + 0.06 * (1 - a * a) - 0.07 * abs(t),
        )

    grid("glass", lambda u, v: cabin(u, 1 - v), 32, 12, g)
    grid(
        "paint",
        lambda u, v: V(cabin(0.296 + 0.416 * u, 1 - v)) + V((0, 0, 0.018)),
        16,
        12,
        g,
    )
    for s in (0, 1):
        edge = lambda u: V(cabin(u, s))
        grid(
            "glass",
            lambda u, v: edge(u).lerp(
                V(((s * 2 - 1) * 0.859, 0.19 + (2 * u - 1) * 1.49, 0.899)),
                v if s else 1 - v,
            ),
            28,
            3,
            g,
        )
        for i in range(16):
            rod("silver", edge(i / 16), edge((i + 1) / 16), 0.019, g, n=6)
        for u in (0.08, 0.48, 0.90):
            rod("iron", edge(u), ((s * 2 - 1) * 0.857, edge(u).y, 0.91), 0.038, g, n=8)


def tree(p, seed):
    g = obj("Maple")
    g.location = p
    rod("bark", (0, 0, 0), (0.12, 0, 3.45), 0.19, g, 0.062)
    leaves = []
    faces = []
    for j in range(15):
        a = j * 2.4
        r = rand(0.87, 1.97) * (1 - j / 24)
        tip = V((cos(a) * r, sin(a) * r, 2.43 + j * 0.189))
        fork = tip * 0.67 + V((0, 0, 0.46))
        rod("bark", (0.075, 0, 1.24 + j * 0.157), fork, 0.064, g, 0.038, 7)
        rod("bark", fork, tip, 0.038, g, 0.009, 6)
        ball("leaf", tip, (0.696, 0.725, 0.737), g, n=14, wave=0.31)
        for off in range(4):
            angle = off * pi / 2 + j
            end = tip + V((0.57 * cos(angle), 0.58 * sin(angle), 0.4))
            rod("bark", fork, end, 0.019, g, 0.004, 5)
        for _ in range(239):
            a = rand(0, 2 * pi)
            z = rand(-1, 1)
            t = sqrt(1 - z * z)
            c = tip + V((cos(a) * t, sin(a) * t, z)) * rand(0.57, 1.06)
            u = V((rand(-0.144, 0.144), rand(-0.144, 0.144), rand(-0.13, 0.12)))
            v = V((-u.y, u.x, rand(-0.18, 0.18))) * 0.65
            i = len(leaves)
            leaves.extend((c - u, c + v, c + u, c - v))
            faces.append((i, i + 1, i + 2, i + 3))
    mesh("leaf", leaves, faces, g)
    return g


def lamp(x, y, z, g, shade=False):
    rod("iron", (x, y, 0), (x, y, z), 0.099, g, 0.056)
    for h, r in [(0.48, 0.155), (0.12, 0.22), (0.53, 0.123)]:
        rod("iron", (x, y, 0), (x, y, h), r, g)
    for i in range(9):

        def pt(t):
            return (x - t * 1.29, y, z - 0.48 * (1 - t) ** 3)

        rod("iron", pt(i / 9), pt((i + 1) / 9), 0.053, g)
        ball("iron", pt(i / 9), (0.054,) * 3, g, n=10)
    c = x - 1.35
    ball("iron", (c, y, z), (0.45, 0.218, 0.097), g)
    if shade:
        box("iron", (c, y, z - 0.08), (0.88, 0.48, 0.17), 0.052, g)
    glow(
        (c, y, z - (0.165 if shade else 0.098)),
        (0.255, 0.147, 0.025 if shade else 0.124),
        g,
    )


def shop(x, i):
    h = 4.7 + 0.41 * (i % 2)
    box("brick" if i % 2 else "stone", (x, 8, h / 2), (6.98, 6, h))
    for z in (0.27, 3.245, h):
        box("trim", (x, 5, z), (7, 0.33, 0.139))
    box("iron", (x + 1, 6, h + 0.46), (1.83, 1.3, 0.9), 0.04)
    for j in range(8):
        box("silver", (x + 1, 5.34, h + 0.12 + j * 0.092), (1.64, 0.03, 0.034))
    for j in range(5):
        xx = x + (j - 2) * 1.19
        box("iron", (xx, 4.94, 1.57), (1.19, 0.13, 2.82))
        box("glass", (xx, 4.85, 1.57), (1.108, 0.055, 2.69))
        box("silver", (xx, 4.8, 2.41), (1.16, 0.045, 0.043))
        for k in range(4):
            box("oak", (xx, 4.79, 0.41 + k * 0.251), (1.06, 0.052, 0.037))
            for b in range(4):
                box(
                    ["wine", "ochre", "velvet", "trim"][(j + k + b) % 4],
                    (xx - 0.39 + b * 0.255, 4.793, 0.51 + k * 0.251),
                    (0.144, 0.04, rand(0.101, 0.187)),
                )
        if j == 2:
            rod("silver", (xx + 0.35, 4.78, 1), (xx + 0.35, 4.78, 1.6), 0.024)
    for j in range(22):
        xx = x + (j - 10.5) * 0.285
        mat = "wine" if j % 2 else "trim"
        box(mat, (xx, 4.39, 2.98), (0.285, 1.2, 0.052), angle=0.38)
        box(mat, (xx, 3.84, 2.64), (0.285, 0.044, 0.24))
    for version in (i, 3):
        z = 4 if version != 3 else h + 0.66
        if version == 3 and i != 1:
            continue
        box("iron", (x, 4.85, z), (4.68, 0.3, 1.16), 0.062, primary)
        screen("lit-sign" + str(version), (x, 4.68, z), 4.5, 1.055, primary)
        light(
            (x, 4.1, z),
            385,
            [(0.05, 0.74, 1), (1, 0.077, 0.085), (1, 0.38, 0.07), (1, 0.06, 0.36)][
                version
            ],
            1.25,
        )
    for s in (-1, 1):
        box("iron", (x + 2.97 * s, 4.7, 3.72), (0.39, 0.34, 0.22), 0.033, primary)
        glow((x + 2.97 * s, 4.54, 3.66), (0.159, 0.054, 0.069), primary)


def home(x, y, h, i):
    box("brick" if i % 2 else "stone", (x + 3, y, h / 2), (6, 6.42, h))
    for z in [0.37, 3.55, h, h + 0.27]:
        box("trim", (x, y, z), (0.49, 6.52, 0.14))
    box("iron", (x, y, h + 0.157), (0.72, 6.57, 0.16))
    rod("iron", (x - 0.175, y - 3, 0), (x - 0.175, y - 3, h), 0.055)
    for k in range(3):
        box(
            "stone",
            (x - 0.95 + 0.26 * k, y - 1.91, 0.099 * (k + 1)),
            (1.46 - 0.26 * k, 1.39, 0.198 * (k + 1)),
        )
    box("velvet", (x - 0.074, y - 1.91, 1.72), (0.2, 1.18, 2.32))
    for z in [1.11, 2.13]:
        box("iron", (x - 0.19, y - 1.91, z), (0.05, 0.81, 0.74))
    box("iron", (x - 0.4, y - 1.91, 3), (0.99, 1.94, 0.149))
    ball("window", (x - 0.21, y - 1.08, 2.24), (0.095, 0.115, 0.154))
    light((x - 0.53, y - 1.08, 2.24), 48, (1, 0.43, 0.15), 0.2)
    for j in range(3):
        for k in range(2):
            if not k and not j:
                continue
            yy = y + (j - 1) * 1.92
            z = 1.93 + 3.17 * k
            box("iron", (x - 0.05, yy, z), (0.15, 1.47, 2.06))
            box(
                "window" if rand(0, 1) < 0.43 else "glass",
                (x - 0.133, yy, z),
                (0.045, 1.29, 1.81),
            )
            for s in (-1, 0, 1):
                box("trim", (x - 0.183, yy + s * 0.653, z), (0.09, 0.054, 1.88))
                box(
                    "trim",
                    (x - 0.19, yy, z + s * 0.924),
                    (0.32 if s else 0.082, 1.5, 0.09),
                )


def exterior(scene):
    car = scene == "car"
    shops = scene == "clutter"
    box("road", (0, 9, -0.062), (90, 110, 0.12))
    for i in range(-5, 14):
        if shops:
            box("trim", (i * 2.75, -0.27, 0.001), (0.073, 4.2, 0.005))
        else:
            box("ochre" if car else "trim", (-1.74, 4 * i, 0.002), (0.094, 2, 0.006))
    if not car:
        for i in range(-6, 19):
            pos = (i * 1.64, 3.6, 0.05) if shops else (4.57, i * 1.64, 0.05)
            box("stone", pos, (1.63, 3, 0.126) if shops else (3, 1.63, 0.126), 0.016)
            box(
                "trim",
                (pos[0], 2.12, 0.08) if shops else (3.103, pos[1], 0.08),
                (1.63, 0.165, 0.155) if shops else (0.165, 1.63, 0.155),
            )
    if shops:
        for i in range(3):
            shop((i - 1) * 7, i)
        lamp(1, 2.47, 3.67, alt, True)
    elif car:
        auto(0, 0, True)
        for s in (-1, 1):
            x = s * 4.7 - 1.5
            box("stone", (x + s * 2, 12, -0.049), (4, 63, 0.1))
            box("trim", (x - s * 0.26, 12, 0.003), (0.096, 63, 0.008))
            box("iron", (x, 12, 0.65), (0.145, 48, 0.19))
            for i in range(-4, 13):
                box("oak", (x, i * 3, 0.43), (0.158, 0.164, 0.86))
                box("window", (x, i * 3 - 0.092, 0.74), (0.068, 0.013, 0.075))
    else:
        for i in range(5):
            home(6, -2 + 6.5 * i, rand(6.41, 7.7), i)
        auto(-4.36, 5, False)
        lamp(3.44, 0, 5.48, primary)
        lamp(3.44, 0, 3.23, alt, True)
        light((2.09, 0, 5.19), 1650, (1, 0.68, 0.38), 0.35)
        box("iron", (2.78, -2, 0.006), (0.45, 0.78, 0.012))
        for i in range(9):
            box("black", (2.78, -2.31 + 0.078 * i, 0.015), (0.37, 0.041, 0.009))
    if car:
        # Evergreen silhouettes built from drooping boughs in layered whorls.
        pine = obj("Spruce")
        pine.location = (-8, 14, 0)
        rod("bark", (0, 0, 0), (0, 0, 6.2), 0.129, pine, 0.015)
        needles = []
        faces = []
        for tier in range(17):
            h = 1.27 + 0.29 * tier
            r = 1.45 * (1 - tier / 18)
            for j in range(15):
                a = 2 * pi * j / 15 + tier * 2.39
                d = V((cos(a), sin(a), 0))
                side = V((-sin(a), cos(a), 0))
                tip = d * r * rand(0.77, 1.07) + V((0, 0, h + rand(-0.3, 0.04)))
                start = V((0, 0, h + 0.63))
                k = len(needles)
                needles.extend(
                    [start, tip + side * 0.26, tip + V((0, 0, 0.16)), tip - side * 0.26]
                )
                faces.extend([(k, k + 1, k + 2), (k, k + 2, k + 3)])
        mesh("leaf", needles, faces, pine)
        for i in range(17):
            g = obj("Pine")
            g.location = ((5 if i % 2 else -9) + rand(-0.7, 0.71), i * 1.77 + 4, 0)
            g.scale = (1, 1, rand(0.64, 1.56))
            for child in pine.children:
                o = child.copy()
                bpy.context.collection.objects.link(o)
                o.parent = g
    if not shops:
        first = tree((4.4, 5, 0) if car else (3.82, 7, 0), 1)
        for i in range(10):
            g = obj("Grove")
            g.location = (
                (-8 if car else -6) if i % 2 else (5 if car else 4),
                i * 4.23 - 3,
                0,
            )
            if i in (0, 2):
                continue
            g.rotation_euler.z = i * 1.9
            g.scale = (rand(0.9, 1.23), 1, rand(0.77, 1.74))
            for child in first.children:
                o = child.copy()
                bpy.context.collection.objects.link(o)
                o.parent = g
    for i in range(36):
        h = rand(1.5, 5)
        box("iron", ((i - 18) * 2.5, rand(39, 46), h / 2), (2.49, 3, h))
        for j in range(3):
            box("window", ((i - 18) * 2.5, 37, rand(1, h)), (0.28, 0.12, 0.18))
    light((-6, 4, 10), 3200, (0.27, 0.52, 1), 8, (0, 0, 0))
    light((4, -6, 6), 1200, (0.56, 0.71, 1), 5, (0, 0, 0))


def pillow(pos, w, h, mat="linen", tilt=-0.48):
    def deform(u, v):
        a = 2 * pi * u
        t = pi * (v - 0.5)

        def soft(n):
            return (1 if n >= 0 else -1) * abs(n) ** 0.5

        p = soft(cos(a) * cos(t))
        q = soft(sin(a) * cos(t))
        fold = 0.031 * sin(21 * p + 4 * q) * q**6 + 0.018 * cos(29 * q) * p**6
        return (w * p / 2, 0.153 * soft(sin(t)) + fold, h * q / 2)

    o = grid(mat, deform, 40, 18, wrap=True)
    o.location = pos
    o.rotation_euler.x = tilt


def books(x, y, z):
    for i, m in enumerate(["wine", "velvet", "ochre"]):
        box(m, (x + 0.03 * i, y, z + 0.045 * i), (0.32, 0.21, 0.044), 0.006)
        box("trim", (x + 0.03 * i, y - 0.105, z + 0.045 * i), (0.293, 0.006, 0.031))


def room(scene):
    phone = scene == "phone"
    tv = scene == "tv"
    box("plaster", (0, -0.7, 3.55), (8, 7, 0.12))
    box("oak", (0, -0.7, -0.065), (8, 7, 0.13))
    center = 1.42 if phone else -1.43
    for s in [-1, 1]:
        edge = center + s * 1.23
        box("plaster", ((edge + 4 * s) / 2, 2.34, 1.75), (abs(4 * s - edge), 0.24, 3.5))
        box("plaster", (4 * s, -0.7, 1.75), (0.17, 6.32, 3.5))
        box("trim", (edge, 2.18, 1.77), (0.105, 0.31, 2.37), 0.014)

        # Gathered curtain panels
        def curtain(u, v):
            return (
                edge + s * (u - 0.35) * (0.64 + 0.18 * v),
                1.97 + 0.068 * sin(42 * u + v) + 0.035 * sin(13 * u),
                0.16 + 2.94 * v + 0.045 * cos(16 * u) * (1 - v),
            )

        grid("linen", curtain, 64, 12)
    for z in (0.32, 3.18):
        box("plaster", (center, 2.34, z), (2.46, 0.24, 0.64))
    for z in (0.08, 3.37, 3.45):
        box("trim", (0, 2.18, z), (8, 0.139, 0.125), 0.014)
    for z in (0.641, 1.818, 2.879):
        box("trim", (center, 2.15, z), (2.61, 0.36 if z < 1 else 0.138, 0.084), 0.009)
    for i in [-1, 1]:
        box("trim", (center + i * 0.43, 2.19, 1.76), (0.049, 0.127, 2.29))
    rod("brass", (center - 1.7, 1.91, 3.08), (center + 1.7, 1.91, 3.08), 0.02)
    screen("glass", (center, 2.205, 1.75), 2.44, 2.2, name="Pane").hide_render = True
    box("linen", (0.18, -0.42, 0.012), (4.44, 2.88, 0.019))
    for s in (-1, 1):
        for n in [0, 0.08]:
            box("velvet", (0.18, -0.42 + s * (1.29 + n), 0.023), (4.32, 0.03, 0.004))
    if tv:
        box("oak", (1.245, 1.78, 0.338), (2.91, 0.61, 0.58), 0.028)
        for i in range(55):
            box("oak", (-0.18 + i * 0.0528, 1.466, 0.338), (0.034, 0.041, 0.508), 0.006)
        box("black", (1.24, 1.69, 0.682), (1.36, 0.13, 0.092), 0.029)
        books(2.33, 1.72, 0.662)
        box("black", (1.24, 2.136, 1.58), (2.356, 0.069, 1.35), 0.019)
        for g in (primary, alt):
            screen("lit-film", (1.24, 2.097, 1.58), 2.31, 1.298, g)
            screen("frost", (1.24, 2.092, 1.58), 2.31, 1.298, g, "DIFFUSE_COVER")
        light((1.24, 1.93, 1.55), 130, (0.52, 0.69, 1), 1.7, (0, -1, 0.31))
        box("velvet", (0.31, -1.54, 0.4), (3.42, 1.21, 0.56), 0.134)
        for i in range(3):
            box(
                "velvet",
                (0.31 + (i - 1) * 1.09, -1.89, 0.59),
                (1.078, 0.38, 0.65),
                0.153,
            )
            pillow(
                (0.31 + (i - 1) * 1.09, -1.98, 0.815), 1.076, 0.63, "velvet", tilt=0.19
            )
        rod("oak", (0.2, -0.36, 0.36), (0.2, -0.36, 0.425), 0.568, n=48)
        for i in range(3):
            a = 2 * pi * i / 3
            rod(
                "iron",
                (0.2 + 0.39 * cos(a), -0.36 + 0.39 * sin(a), 0),
                (0.2 + 0.32 * cos(a), -0.36 + 0.32 * sin(a), 0.37),
                0.027,
            )
        books(0.23, -0.42, 0.46)
    else:
        x = -1.12 if phone else 1.39
        box("velvet", (x, 0.92, 0.34), (2.34, 2.31, 0.42), 0.096)
        box("linen", (x, 0.92, 0.638), (2.29, 2.26, 0.32), 0.11)
        box("velvet", (x, 1.92, 0.90), (2.43, 0.16, 1.38), 0.073)
        for i in range(10):
            box(
                "velvet",
                (x + (i - 4.5) * 0.226, 1.82, 1.08),
                (0.214, 0.114, 0.91),
                0.054,
            )
        for s in (-1, 1):
            pillow((x + s * 0.53, 1.52, 1.054), 1.056, 0.674, tilt=-0.33)
            pillow((x + s * 0.56, 1.24, 0.938), 0.83, 0.49, "velvet", -0.57)

        def duvet(u, v):
            a = 2 * u - 1
            b = v + 0.025 * sin(9 * u)
            z = (
                0.886
                + 0.042 * sin(a * 13 + b * 7)
                + 0.023 * sin(31 * a - 5 * b)
                + 0.024 * cos(19 * b + sin(9 * a))
                + 0.011 * sin(a * 53 + 8 * b)
            )
            z -= 0.59 * abs(a) ** 16 + 0.56 * (1 - v) ** 14
            return (x + 1.263 * a, -0.366 + 1.54 * b, z)

        grid("linen", duvet, 72, 54)
        grid(
            "velvet",
            lambda u, v: V(duvet(u, 0.19 + 0.27 * v)) + V((0, 0, 0.025)),
            72,
            16,
        )
        nx = x + 1.62
        box("oak", (nx, 1.48, 0.424), (0.794, 0.71, 0.819), 0.031)
        for i in range(3):
            box("oak", (nx, 1.106, 0.212 + i * 0.239), (0.73, 0.067, 0.215), 0.019)
            box("brass", (nx, 1.05, 0.221 + i * 0.239), (0.206, 0.061, 0.023), 0.008)
        books(nx - 0.18, 1.28, 0.862)
        box("oak", (x, 2.161, 2.339), (1.32, 0.068, 0.827), 0.013)
        screen("film", (x, 2.122, 2.339), 1.197, 0.702, name="Art")
        if phone:
            g = obj("Titanium")
            g.location = (-0.467, 0.47, 1.041)
            g.rotation_euler = (-0.33, 0.17, -0.27)
            # Close-up portrait, rounded rails and recessed black glass
            for mat, y, w, h, d, r in [
                ("silver", 0, 0.177, 0.351, 0.024, 0.024),
                ("black", -0.014, 0.173, 0.348, 0.006, 0.023),
            ]:
                screen(mat, (0, y - d / 2, 0), w, h, g, mat, r)
                screen(mat, (0, y + d / 2, 0), w, h, g, mat, r)
                box(mat, (0, y, 0), (w - 0.007, d, h - 0.012), d * 0.45, g)
            box("iron", (0.039, 0.016, 0.127), (0.073, 0.02, 0.068), 0.008, g)
            for dz in (0.114, 0.141):
                rod("black", (0.037, 0.024, dz), (0.037, 0.031, dz), 0.013, g)
            for dz in (0.071, 0.114):
                box("silver", (-0.087, 0, dz), (0.006, 0.01, 0.032), 0.002, g)
            screen("lit-oled", (0, -0.018, 0), 0.161, 0.333, g, radius=0.019)
            screen("frost", (0, -0.0185, 0), 0.161, 0.333, g, "DIFFUSE_COVER", 0.019)
            light((-0.477, 0.32, 1.03), 4, (0.72, 0.84, 1), 0.17)
        else:
            rod("iron", (0.24, 0.26, 2.435), (0.24, 0.26, 3.55), 0.014, primary)
            rod("brass", (0.24, 0.26, 2.417), (0.24, 0.26, 2.59), 0.068, primary)
            glow((0.24, 0.26, 2.31), (0.132, 0.132, 0.15), primary)
            rod(
                "brass", (nx + 0.116, 1.51, 0.838), (nx + 0.116, 1.51, 1.42), 0.029, alt
            )
            rod("brass", (nx + 0.116, 1.51, 0.84), (nx + 0.116, 1.51, 0.89), 0.156, alt)

            def shade(u, v):
                r = (0.277 - 0.099 * v) + 0.004 * cos(2 * pi * u * 40)
                return (
                    nx + 0.116 + r * cos(u * 2 * pi),
                    1.51 + r * sin(u * 2 * pi),
                    1.233 + 0.337 * v,
                )

            grid("linen", shade, 80, 2, alt, True, "Shade")
            glow((nx + 0.116, 1.51, 1.226), (0.121, 0.121, 0.063), alt)
            light((0.24, 0.26, 2.23), 248, (1, 0.55, 0.24), 0.2)
    light((center, 2.41, 1.94), 196, (0.19, 0.41, 1), 2, (0, 0.12, 0.43))
    light((-1, -2.6, 2.8), 57, (0.34, 0.49, 1), 3, (0, 1, 1))


cameras = {
    "car": ((3.86, -6.66, 1.355), (-0.25, -0.5, 1.08), 38),
    "street": ((-2.55, -9.5, 1.56), (1.16, 2.78, 2.93), 31),
    "room": ((-1.43, -4.55, 1.56), (0.19, 0.68, 1.46), 31),
    "phone": ((-0.34, -0.304, 1.178), (-0.289, 0.47, 1.069), 29),
    "tv": ((-1.41, -4.45, 1.804), (0.15, 1.12, 1.34), 32),
    "clutter": ((5.9, -13.76, 1.49), (0, 3, 2.55), 31),
}
for scene, (eye, target, lens) in cameras.items():
    if os.getenv("ONLY") and scene not in os.environ["ONLY"].split(","):
        continue
    bpy.ops.wm.read_factory_settings(use_empty=True)
    random.seed(6149)
    mats = {}
    materials()
    primary = obj("FIXTURE_PRIMARY")
    alt = obj("FIXTURE_ALT")
    if scene in ("street", "car", "clutter"):
        exterior(scene)
    else:
        room(scene)
    if scene == "phone":
        # This lesson has one fixed in-hand fixture.
        bpy.data.objects["Titanium"].parent = primary
    sc = bpy.context.scene
    cam = obj("View", bpy.data.cameras.new("Lens"))
    sc.camera = cam
    cam.location = eye
    cam.data.lens = lens
    cam.data.clip_start = 0.009
    cam.rotation_euler = (V(target) - V(eye)).to_track_quat("-Z", "Y").to_euler()
    cam["focus"] = [target[0], target[2], -target[1]]
    sc.world = bpy.data.worlds.new("Night")
    sc.world.node_tree.nodes.get("Background").inputs[0].default_value = (
        0.039,
        0.063,
        0.124,
        1,
    )
    bpy.ops.export_scene.gltf(
        filepath=str(out / (scene + ".glb")),
        export_format="GLB",
        export_cameras=True,
        export_extras=True,
        export_yup=True,
        export_image_format="JPEG",
        export_jpeg_quality=85,
    )
    for o in sc.objects:
        if o.parent == alt or o.name.startswith("DIFFUSE_COVER"):
            o.hide_render = True
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 10
    sc.cycles.max_bounces = 4
    sc.cycles.use_denoising = True
    sc.render.film_transparent = True
    sc.render.resolution_x = 1152
    sc.render.resolution_y = 648
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.filepath = str(root / f"render-{scene}.png")
    bpy.ops.render.render(write_still=True)
