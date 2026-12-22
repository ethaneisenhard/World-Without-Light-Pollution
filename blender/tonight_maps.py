"""Lock screen artwork and a window crop of the site's Milky Way panorama."""

import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

root = Path(__file__).resolve().parent
maps = root / "maps"
rng = random.Random(416)
sky = Image.open(root.parent / "public/textures/dust.webp").convert("RGB")
sky = sky.resize((2400, 1200)).crop((200, 300, 2200, 1100))
sky = ImageChops.add(sky, Image.new("RGB", sky.size, (10, 23, 49)))
draw = ImageDraw.Draw(sky)
for _ in range(5300):
    x, y = rng.randrange(2000), rng.randrange(800)
    r = rng.random() ** 8 * 2.3
    b = rng.randint(90, 255)
    draw.ellipse((x - r, y - r, x + r, y + r), (b, b, 255))
sky.save(maps / "window.jpg", quality=97)

screen = Image.new("RGB", (720, 1536))
d = ImageDraw.Draw(screen)
for y in range(1536):
    d.line((0, y, 720, y), fill=(int(65 + 106 * (y / 1536) ** 1.8), 1, 4))
for _ in range(320):
    x, y = rng.randrange(720), rng.randrange(1100)
    r = rng.uniform(0.5, 2.5)
    d.ellipse((x - r, y - r, x + r, y + r), (203, 16, 9))
red = (255, 46, 21)


def label(y, text, size):
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", size)
    d.text((360, y), text, red, font=font, anchor="mm")


label(176, "Tuesday, December 22", 39)
label(352, "10:42", 242)
d.ellipse((250, 615, 470, 835), red)
d.ellipse((317, 580, 507, 770), (85, 1, 4))
for i in range(4):
    d.rounded_rectangle((538 + 13 * i, 64 - i * 6, 546 + 13 * i, 72), 3, red)
d.rounded_rectangle((607, 45, 659, 72), 6, outline=red, width=4)
d.rectangle((614, 52, 642, 65), red)
for k in range(4):
    y = 1090 + k * 85
    peak = y
    points = [(0, 1536), (0, y)]
    for x in range(0, 721, 6):
        peak += rng.uniform(-10, 10) + (y - peak) * 0.05
        points.append((x, peak))
    d.polygon(points + [(720, 1536)], (93 - 25 * k, 0, 2))
for x in [102, 618]:
    d.ellipse((x - 53, 1337, x + 53, 1443), (65, 0, 2))
d.polygon(
    [(84, 1370), (120, 1370), (110, 1393), (110, 1413), (94, 1413), (94, 1393)], red
)
d.rounded_rectangle((589, 1370, 647, 1410), 7, red)
d.ellipse((603, 1375, 633, 1405), (71, 0, 3))
d.rounded_rectangle((237, 1490, 483, 1500), 5, red)
screen.save(maps / "night-mode.png")
