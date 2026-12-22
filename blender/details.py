"""Periodic material library and emissive artwork. Run outside Blender."""

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import numpy as np

root = Path(__file__).resolve().parent
dst = root / "maps"
dst.mkdir(exist_ok=True)
rng = np.random.default_rng(318)
N = 512
y, x = np.mgrid[:N, :N]


def noise(w, h=None):
    a = rng.normal(size=(h or w, w))
    # periodic bilinear interpolation
    u = x * w / N
    v = y * len(a) / N

    def row(i):
        return a[i % len(a), u.astype(int)] * (1 - u % 1) + a[
            i % len(a), (u.astype(int) + 1) % w
        ] * (u % 1)

    return row(v.astype(int)) * (1 - v % 1) + row(v.astype(int) + 1) * (v % 1)


def img(a):
    return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))


def save(a, name):
    img(a).save(dst / (name + ".jpg"), quality=87)


def pbr(name, base, albedo, height, rough):
    save(np.array(base) + albedo[:, :, None], name)
    dx, dy = [(np.roll(height, 1, i) - np.roll(height, -1, i)) for i in (1, 0)]
    normal = np.stack([dx, -dy, np.ones_like(x)], 2)
    save(
        128 + 127 * normal / np.linalg.norm(normal, axis=2, keepdims=True), name + "-n"
    )
    save(rough, name + "-r")


grain = noise(N)
cloud = sum(noise(i) for i in (4, 8, 16, 32, 64, 128))
wet = np.clip(0.65 + 0.3 * noise(7) + 0.12 * cloud, 0, 1)
pbr(
    "road",
    [49, 50, 53],
    grain * 14 + cloud * 4 - wet * 14,
    grain * 0.13 + cloud * 0.07,
    175 - wet * 115 + grain * 12,
)
pbr(
    "stone",
    [146, 138, 125],
    cloud * 5 + grain * 13,
    grain * 0.09 + cloud * 0.08,
    178 + cloud * 12,
)
mortar = np.minimum(y % 32, (x + 64 * (y // 32 % 2)) % 128) < 3
brick = rng.normal(0, 16, (16, 4))[y // 32, ((x + 64 * (y // 32 % 2)) // 128) % 4]
pbr(
    "brick",
    [142, 74, 50],
    brick + grain * 10 + cloud * 5 + 54 * mortar,
    grain * 0.085 + cloud * 0.07 - mortar * 0.86,
    185 + cloud * 9,
)
grainline = (
    noise(8, 256) + noise(35, 420) * 0.5 + np.cos((y + noise(5) * 3) * np.pi / 4)
)
joint = (y % 64 < 2) | ((x + y // 64 * 174) % 512 < 2)
pbr(
    "oak",
    [147, 94, 55],
    grainline * 11 + grain * 4 + cloud * 3 - joint * 69 + (y // 64 % 3) * 9,
    grainline * 0.045 - joint * 0.72,
    128 + grainline * 13 + cloud * 6,
)
weave = np.cos(y * np.pi / 2) * np.sin(x * np.pi / 4) + np.cos(x * np.pi / 2) * np.sin(
    y * np.pi / 4
)
pbr(
    "linen",
    [205, 191, 172],
    weave * 22 + grain * 7 + cloud * 3,
    weave * 0.24 + grain * 0.04,
    208 + cloud * 7,
)
bark = noise(110, 9) + noise(220, 46)
pbr(
    "bark",
    [83, 67, 48],
    bark * 15 + cloud * 5 + grain * 7,
    bark * 0.35 + cloud * 0.09,
    187 + cloud * 10,
)
pbr(
    "leaf",
    [63, 98, 47],
    cloud * 12 + grain * 9,
    grain * 0.1 + cloud * 0.26,
    144 + cloud * 15,
)


def font(n, f="Arial Bold"):
    return ImageFont.truetype("/System/Library/Fonts/Supplemental/" + f + ".ttf", n)


for i, (name, col) in enumerate(
    [
        ("24   MARKET", "#00f0ff"),
        ("DINER", "#ff543e"),
        ("MOTEL", "#ffa337"),
        ("OPEN  24 H", "#fe45a3"),
    ]
):
    a = Image.new("RGB", (1024, 240), "#190f21")
    d = ImageDraw.Draw(a)
    d.rounded_rectangle((12, 12, 1010, 226), radius=24, outline=col, width=10)
    d.text(
        (512, 115),
        name,
        anchor="mm",
        font=font(135 if i == 0 else 151),
        fill=col,
        stroke_width=2,
        stroke_fill="white",
    )
    a.save(dst / f"sign{i}.jpg", quality=96)
# Layered, misty mountain skyline for the cinema frame and a framed print.
w, h = 1024, 576
scene = img(
    np.broadcast_to(
        np.linspace([30, 52, 107], [255, 197, 136], h)[:, None, :], (h, w, 3)
    )
)
d = ImageDraw.Draw(scene)
d.ellipse((610, 155, 764, 309), fill="#fff8e3")
for i in range(7):
    ridge = np.zeros(w)
    for n in [7, 19, 42, 93, 311]:
        ridge += np.interp(
            np.arange(w), np.linspace(0, w - 1, n), rng.normal(0, 120 / np.sqrt(n), n)
        )
    pts = [
        (j, 242 + i * 45 + ridge[j] + 60 * np.sin(j * 0.006 + i * 0.8))
        for j in range(w)
    ]
    d.polygon(pts + [(w, h), (0, h)], fill=(175 - i * 27, 124 - i * 16, 134 - i * 14))
scene.save(dst / "film.jpg", quality=96)
a = Image.new("RGB", (512, 1024), "#f8f5eb")
d = ImageDraw.Draw(a)
d.text((43, 33), "11:48", fill="black", font=font(19))
d.rounded_rectangle((184, 20, 328, 61), 23, fill="black")
d.text((42, 111), "N I G H T    J O U R N A L", fill="#27314b", font=font(21))
a.paste(scene.resize((430, 245)), (41, 175))
d.text((40, 460), "After sunset", fill="#1d283e", font=font(66, "Georgia"))
d.multiline_text(
    (44, 565),
    "The last light fades beyond\nthe ridge. One by one, stars\nemerge in the darkening sky.\nWe follow a quiet trail under\nthe canopy, listening for the\nfirst call of an owl.",
    fill="#29364b",
    spacing=15,
    font=font(30, "Georgia"),
)
d.rounded_rectangle((142, 988, 370, 996), 4, fill="black")
a.save(dst / "oled.jpg", quality=97)
plate = Image.new("RGB", (512, 124), "#f7f3da")
d = ImageDraw.Draw(plate)
d.rounded_rectangle((4, 4, 508, 120), radius=10, outline="#283445", width=4)
d.text((256, 56), "LUX   203", anchor="mm", fill="#213449", font=font(102))
plate.save(dst / "plate.jpg", quality=95)
