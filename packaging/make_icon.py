# SPDX-License-Identifier: AGPL-3.0-or-later
"""Draw the JyotishNet icon: the 27 nakshatras in gold around the Moon's path, on the
night sky, with the bindu at the centre. Writes packaging/jyotishnet.ico (Windows, all
sizes) and web/app/icon.svg (the browser tab). Needs Pillow:  python3 packaging/make_icon.py
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
NIGHT, GOLD, MOON, BINDU = "#1d2140", "#dcb767", "#efe6d4", "#e0674a"
N = 27


def draw(size: int = 1024) -> Image.Image:
    s = size / 32                                  # drawn on the same 32-unit grid as the SVG
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=7 * s, fill=NIGHT)
    c = size / 2
    r_in, r_out, half = 9.9 * s, 13.1 * s, math.pi / N * 0.37   # each nakshatra a short arc of the ring
    for k in range(N):
        a = -math.pi / 2 + 2 * math.pi * k / N
        pts = [(c + r * math.cos(a + h), c + r * math.sin(a + h))
               for r, h in ((r_in, -half), (r_out, -half * r_in / r_out), (r_out, half * r_in / r_out), (r_in, half))]
        d.polygon(pts, fill=GOLD)
    d.ellipse((c - 5 * s, c - 5 * s, c + 5 * s, c + 5 * s), outline=MOON, width=round(1.4 * s))
    d.ellipse((c - 1.8 * s, c - 1.8 * s, c + 1.8 * s, c + 1.8 * s), fill=BINDU)
    return img


def svg() -> str:
    circ = 2 * math.pi * 11.5
    dash = circ / N * 0.37 * 2
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
            f'<rect width="32" height="32" rx="7" fill="{NIGHT}"/>'
            f'<circle cx="16" cy="16" r="11.5" fill="none" stroke="{GOLD}" stroke-width="3.2" '
            f'stroke-dasharray="{dash:.3f} {circ / N - dash:.3f}" stroke-dashoffset="{dash / 2:.3f}" transform="rotate(-90 16 16)"/>'
            f'<circle cx="16" cy="16" r="5" fill="none" stroke="{MOON}" stroke-width="1.4"/>'
            f'<circle cx="16" cy="16" r="1.8" fill="{BINDU}"/></svg>\n')


if __name__ == "__main__":
    big = draw()
    big.save(ROOT / "packaging/jyotishnet.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
    big.resize((256, 256), Image.LANCZOS).save(ROOT / "packaging/jyotishnet-256.png")
    (ROOT / "web/app/icon.svg").write_text(svg())
    print("wrote packaging/jyotishnet.ico, packaging/jyotishnet-256.png, web/app/icon.svg")
