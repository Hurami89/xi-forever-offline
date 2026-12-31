"""Draws the 32 px Blitz Recollection icon (an own design: a ball breaking the surface) with Pillow."""
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]


def cartridge():
    im = Image.new("RGBA", (32, 32))
    ink = ImageDraw.Draw(im)
    box = lambda x, y, w, h, c: ink.rectangle((x, y, x + w - 1, y + h - 1), fill=c)
    # the shell: deep blue with bronze shoulders
    for x, y, w, h, c in ((5, 6, 23, 24, "#0c1022"), (6, 4, 21, 26, "#0c1022"), (7, 3, 18, 2, "#0c1022"),
                          (6, 6, 20, 22, "#14306e"), (7, 4, 18, 23, "#2f6fd6"), (7, 4, 17, 1, "#bfe2ff"),
                          (6, 7, 1, 19, "#7db8ff"), (25, 7, 1, 20, "#1a3f94"), (7, 27, 18, 1, "#1d4aa6"),
                          (9, 5, 14, 3, "#12306f"), (10, 5, 12, 2, "#c98a3c"), (10, 7, 12, 1, "#ffdf9a"),
                          (8, 9, 16, 14, "#0a1734"), (8, 23, 16, 3, "#1b479c"), (9, 23, 14, 1, "#86c4ff"),
                          (12, 25, 8, 1, "#ffcf6b"), (14, 26, 4, 1, "#ffcf6b")):
        box(x, y, w, h, c)
    for x in (6, 24):
        for j in range(4):
            box(x, 7 + 2 * j, 2, 1, "#173a86")
            box(x, 8 + 2 * j, 2, 1, "#9ccbff")
    # the label: a ball breaking the surface, water below and spray around it
    box(9, 10, 14, 6, "#2a2f7a")
    box(9, 16, 14, 7, "#0f6fae")
    ink.ellipse((11, 10, 20, 19), fill="#fff6e0", outline="#1a1230")
    ink.line((13, 12, 18, 17), fill="#3a78e0", width=2)
    ink.line((17, 11, 19, 13), fill="#ff6a3a")
    ink.line((12, 16, 14, 18), fill="#ff6a3a")
    for x, y, w, c in ((9, 17, 3, "#7fe9ff"), (12, 18, 2, "#c9f8ff"), (14, 19, 4, "#7fe9ff"), (18, 18, 2, "#c9f8ff"),
                       (20, 17, 3, "#7fe9ff"), (10, 21, 4, "#2fa3dc"), (17, 21, 5, "#2fa3dc")):
        box(x, y, w, 1, c)
    for x, y in ((9, 14), (10, 12), (22, 14), (21, 12)):
        box(x, y, 1, 1, "#c9f8ff")
    return im


if __name__ == "__main__":
    for folder in ("assets/crystalboy", "dev/armory/static/cb"):
        out = ROOT / folder / "cart_blitz.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        cartridge().save(out, optimize=True)
