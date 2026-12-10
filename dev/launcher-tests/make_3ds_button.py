#!/usr/bin/env python3
"""Draws the bottom bar's 3DS button: assets/ui/n3ds.png, n3ds_hover.png and n3ds_off.png.

  python make_3ds_button.py [output folder]

The frame (gold edge, cut corners, the dots top and bottom) is CO-OP's own, from coop.png / coop_hover.png / coop_off.png,
narrowed to fit the shorter word, so the two match in every state. Inside: a light panel fading into crimson like the
other buttons' art fades into their colour, a small handheld drawn in the sketch's brown ink (two screens, a hinge, a pad
and buttons: no maker's logo), and "3DS" in the labels' serif. Off is the grey of the other off pictures.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(os.path.dirname(HERE))
UI = os.path.join(KIT, "assets", "ui")
WIDTH = 112                       # CO-OP is 138; "3DS" is a shorter word
SIDE = 56                         # the part of CO-OP's frame kept at each end (its middle is cut out)
INSIDE = (5, 6, 5, 6)             # the frame's width: left, top, right, bottom
CORNER = 4                        # the cut corners, inside the frame
LIGHT, COLOUR, DEEP = (238, 230, 208), (150, 28, 44), (92, 14, 26)
INK, SCREEN, SCREEN_LIT = (74, 52, 34), (168, 190, 196), (206, 222, 224)
TEXT, SHADOW = (250, 244, 228), (40, 10, 14)


def narrow(frame):
    """CO-OP's frame at WIDTH: its two ends, and the dots of its middle put back in the new middle."""
    w, h = frame.size
    out = Image.new("RGBA", (WIDTH, h), (0, 0, 0, 0))
    out.paste(frame.crop((0, 0, SIDE, h)), (0, 0))
    out.paste(frame.crop((w - (WIDTH - SIDE), 0, w, h)), (SIDE, 0))
    mid, dot = w // 2, 8
    for top, bottom in ((0, 9), (h - 9, h)):
        out.paste(frame.crop((mid - dot, top, mid + dot, bottom)), (WIDTH // 2 - dot, top))
    return out


def inside_mask(size):
    w, h = size
    left, top, right, bottom = INSIDE
    x0, y0, x1, y1 = left, top, w - right - 1, h - bottom - 1
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).polygon([(x0 + CORNER, y0), (x1 - CORNER, y0), (x1, y0 + CORNER), (x1, y1 - CORNER),
                                  (x1 - CORNER, y1), (x0 + CORNER, y1), (x0, y1 - CORNER), (x0, y0 + CORNER)], fill=255)
    return mask


def label_font(size):
    for path in ("C:/Windows/Fonts/georgiab.ttf", "C:/Windows/Fonts/timesbd.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def handheld(draw, x, y):
    """A clamshell handheld, open, about 30 x 38: the lid with its wide screen, the hinge, the base with its screen,
    a pad on the left and four buttons on the right."""
    draw.rounded_rectangle((x, y, x + 30, y + 17), radius=3, fill=(226, 214, 190), outline=INK, width=2)
    draw.rectangle((x + 5, y + 4, x + 25, y + 13), fill=SCREEN, outline=INK)
    draw.line((x + 7, y + 6, x + 12, y + 6), fill=SCREEN_LIT)
    draw.rectangle((x + 2, y + 18, x + 28, y + 20), fill=INK)
    draw.rounded_rectangle((x, y + 21, x + 30, y + 38), radius=3, fill=(226, 214, 190), outline=INK, width=2)
    draw.rectangle((x + 9, y + 24, x + 21, y + 33), fill=SCREEN, outline=INK)
    draw.line((x + 3, y + 29, x + 7, y + 29), fill=INK, width=2)
    draw.line((x + 5, y + 27, x + 5, y + 31), fill=INK, width=2)
    for dx, dy in ((25, 26), (25, 32), (23, 29), (27, 29)):
        draw.ellipse((x + dx - 1, y + dy - 1, x + dx + 1, y + dy + 1), fill=INK)


def inside(size):
    """The picture inside the frame: the fade, the handheld, the word."""
    w, h = size
    art = Image.new("RGBA", size)
    px = art.load()
    fade_from, fade_to = 30, 58            # light until here, then into the colour, as the other buttons' art does
    for x in range(w):
        t = min(max((x - fade_from) / (fade_to - fade_from), 0.0), 1.0)
        top = tuple(int(LIGHT[i] + (COLOUR[i] - LIGHT[i]) * t) for i in range(3))
        for y in range(h):
            v = y / max(h - 1, 1)                # a little darker towards the bottom
            px[x, y] = tuple(int(c * (1 - 0.35 * v * t) + DEEP[i] * 0.35 * v * t) for i, c in enumerate(top)) + (255,)
    draw = ImageDraw.Draw(art)
    handheld(draw, 9, (h - 39) // 2)
    font = label_font(23)
    text = "3DS"
    box = draw.textbbox((0, 0), text, font=font)
    tx = w - 8 - (box[2] - box[0]) - box[0]
    ty = (h - (box[3] - box[1])) // 2 - box[1] - 1
    draw.text((tx + 1, ty + 2), text, font=font, fill=SHADOW)
    draw.text((tx, ty), text, font=font, fill=TEXT)
    return art


def make(state):
    frame = narrow(Image.open(os.path.join(UI, "coop" + state + ".png")).convert("RGBA"))
    art = inside(frame.size)
    if state == "_hover":
        art = ImageEnhance.Brightness(art).enhance(1.18)
    elif state == "_off":
        grey = ImageOps.grayscale(art.convert("RGB"))
        art = ImageEnhance.Brightness(grey).enhance(0.55).convert("RGBA")
    frame.paste(art, (0, 0), inside_mask(frame.size))
    return frame


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else UI
    os.makedirs(out, exist_ok=True)
    for state in ("", "_hover", "_off"):
        path = os.path.join(out, "n3ds" + state + ".png")
        make(state).save(path)
        print(path)


if __name__ == "__main__":
    main()
