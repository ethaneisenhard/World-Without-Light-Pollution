"""Deterministic dust, sky and material maps, Cycles poster composites and icons."""

from pathlib import Path
import json, math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

base = Path(__file__).resolve().parent
public = base.parent / "public"
assets = public / "textures"
rng = np.random.default_rng(43291)


def fbm(w, h, falloff=0.71):
    out = np.zeros((h, w), np.float32)
    for i in range(10):
        n = 2 ** (i + 2)
        values = rng.standard_normal((n, n)).astype(np.float32)
        out += (
            np.asarray(Image.fromarray(values).resize((w, h), Image.Resampling.BICUBIC))
            * falloff**i
        )
    return (out - out.mean()) / out.std()


def byte(data):
    return np.uint8(np.clip(data, 0, 255))


w, h = 3072, 1536
x, y = np.meshgrid(
    np.linspace(-1, 1, w, dtype="f"), np.linspace(0.84, -0.16, h, dtype="f")
)
dust = fbm(w, h, 0.85)
cloud = fbm(w, h, 0.88)
lane = y - 0.21 - 0.59 * x
bulge = np.exp(-((x + 0.22) ** 2 + (y - 0.24) ** 2) * 12)
gas = (
    np.exp(-abs(lane + cloud * 0.019) * (13 - 5 * bulge))
    * (0.32 + 0.78 * bulge)
    * np.exp(0.44 * cloud)
)
obscure = np.exp(-abs(lane + 0.034 + 0.026 * dust) * 38) * np.clip(
    0.88 + dust * 0.23, 0, 1
)
light = np.maximum(gas * (1 - 0.95 * obscure) + 0.12 * bulge, 0)
pix = np.stack(
    [light * (69 + 54 * bulge), light * (91 + 14 * bulge), light * (138 - 42 * bulge)],
    axis=2,
)
pix *= np.clip(0.96 + rng.standard_normal((h, w, 1)) * 0.26, 0, 3)
for count, intensity in [(380000, 12), (59000, 50), (13000, 98)]:
    i = rng.integers(h, size=count)
    j = rng.integers(w, size=count)
    pix[i, j] += ((0.2 + light[i, j] ** 0.54) * rng.random(count) * intensity)[
        :, None
    ] * np.array([0.93, 0.94, 1])
galaxy = Image.fromarray(byte(pix))
galaxy.save(assets / "dust.webp", quality=96)
for item in json.loads((base / "catalog.json").read_text()):
    shot = Image.open(base / ("render-" + item["id"] + ".png")).convert("RGBA")
    W, H = shot.size
    xx, yy = np.meshgrid(np.linspace(-0.818, 0.818, W), np.linspace(0.46, -0.46, H))
    angle = 0.11
    d = np.sqrt(xx**2 + yy**2 + 1)
    u = xx / d
    v = (math.sin(angle) + math.cos(angle) * yy) / d
    sky = pix[
        np.clip(((0.84 - v) * h).astype(int), 0, h - 1), ((u + 1) * w * 0.5).astype(int)
    ]
    sky += (
        np.array([7, 17, 39])
        + np.exp(-abs(v[:, :, None]) * 4.3) * [53, 89, 115]
        + np.exp(-abs(v[:, :, None]) * 13) * [100, 32, 6]
    )
    for count, b in [(3400, 130), (450, 220)]:
        i = rng.integers(H, size=count)
        j = rng.integers(W, size=count)
        sky[i, j] += rng.uniform(0, b, (count, 1))
    poster = Image.alpha_composite(
        Image.fromarray(byte(sky)).convert("RGBA"), shot
    ).convert("RGB")
    highlights = poster.point(lambda x: max(0, x - 140))
    poster = Image.fromarray(
        byte(
            np.asarray(poster, dtype=float)
            + np.asarray(highlights.filter(ImageFilter.GaussianBlur(6))) * 0.81
        )
    )
    poster.resize((960, 540), Image.Resampling.LANCZOS).save(
        assets / ("thumb-" + item["id"] + ".jpg"), quality=94
    )
    if item["id"] == "street":
        hero = poster.resize((1200, 675)).crop((0, 0, 1200, 630))


def star(draw, x, y, r):
    draw.polygon(
        [
            (
                x + math.cos(i * math.pi / 4) * r * (0.29 if i % 2 else 1),
                y + math.sin(i * math.pi / 4) * r * (0.29 if i % 2 else 1),
            )
            for i in range(8)
        ],
        fill="#f6f4eb",
    )


logo = Image.new("RGB", (480, 480), "#192f2a")
d = ImageDraw.Draw(logo)
d.polygon([(30, 375), (173, 185), (252, 289), (313, 216), (450, 375)], fill="#f6f4eb")
d.polygon([(132, 290), (173, 233), (212, 290), (168, 268)], fill="#192f2a")
star(d, 273, 135, 87)
star(d, 120, 126, 34)
for size, out in [(32, "favicon-32"), (180, "apple-touch-icon")]:
    logo.resize((size, size), Image.Resampling.LANCZOS).save(public / (out + ".png"))
shade = np.linspace(0.53, 1, 1200, dtype="f")[None, :, None]
hero = Image.fromarray(byte(np.asarray(hero) * shade))
hero.paste(logo.resize((78, 78)), (65, 54))
d = ImageDraw.Draw(hero)
d.multiline_text(
    (65, 298),
    "World Without\nLight Pollution",
    font=ImageFont.truetype("/System/Library/Fonts/Supplemental/Georgia.ttf", 86),
    fill="#f6f4eb",
    spacing=0,
)
hero.save(public / "og.png")
