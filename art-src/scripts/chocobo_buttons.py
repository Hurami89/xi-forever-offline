"""The launcher's buttons in the Plume de Chocobo look (a chocobo stable's tack room), for the Plume theme
(assets\\press\\plume.json). Second version, 2026-11-29: its own look, nothing from the Vows buttons.

Usage:  python chocobo_buttons.py [OUTDIR] [--sheet FILE] [--only name,name]
        OUTDIR defaults to  ..\\..\\assets\\press\\plume-ui  (the folder plume.json names as its "art").

Every button is a plate of saddle leather with cream saddle-stitching round the edge and brass rivets in the corners. On
the left a round brass stall window with a mount looking out of it (official FFXI art and in-game pictures, see
chocobo_lib.MOUNTS: PLAY has the chocobo); on the right the label stamped in chocobo yellow. Hover: the leather warms,
the stitching turns yellow, the window's rim glows and feathers drift down. Off: everything fades to grey. Buttons
that stop or leave something are dark leather with the mount faded in its window. Labels and the list of buttons come
from chron_buttons.BUTTONS, like every theme."""
import os
import sys

from PIL import Image, ImageDraw

import chron_buttons as CB
import chocobo_lib as L

KIT = L.KIT
S = 4
size_of = CB.size_of
seed_of = CB.seed_of
off_of = CB.off_of

# name: the mount in its window (chocobo_lib.MOUNTS). Buttons not listed take one from POOL.
MOUNT = {
    'play': 'chocobo_art', 'coop_play': 'chocobo_art', 'dualbox': 'chocobo', 'dualbox_small': 'chocobo',
    'hardcore': 'bomb', 'squad': 'raptor', 'world': 'crawler', 'rules': 'wivre', 'options': 'chocobo',
    'system': 'wivre', 'exit': 'chocobo', 'stop': 'raptor', 'addons': 'bomb', 'settings': 'wivre', 'tools': 'raptor',
    'config': 'crawler', 'update': 'chocobo', 'logs': 'raptor', 'coop': 'crawler', 'coop_visit': 'crawler',
    'coop_host': 'chocobo', 'n3ds': 'chocobo',
}
POOL = ['chocobo', 'raptor', 'wivre', 'bomb', 'crawler', 'chocobo_art']
CARDS = {'iron': 'wivre', 'steel': 'raptor', 'silver': 'crawler', 'random': 'bomb'}   # the HARDCORE menu cards
CARD_LINES = {   # the HARDCORE cards in this theme: a line each (the title stays the mode's name)
    'iron': 'Steady on the trail',
    'steel': 'Through storm and sand',
    'silver': 'One last ride',
    'random': 'Wherever the road turns',
}
BADGES = {                                           # name: colour of the enamel (labels from chron_buttons.BADGES)
    'home': (72, 138, 70), 'visiting': (52, 112, 176), 'packed': (196, 132, 40), 'unreachable': (176, 64, 44),
    'playing': (72, 138, 70), 'resting': (110, 84, 150), 'leaving': (196, 132, 40), 'open': (72, 138, 70),
    'closed': (120, 112, 104), 'experimental': (176, 64, 44),
}


def mount_for(name):
    return MOUNT.get(name) or POOL[seed_of(name) % len(POOL)]


# ------------------------------------------------------------------ the plate
def plate(W, H, name, hover=False, stopping=False, r=None, rivets=True):
    """Saddle leather, stitched round the edge, a brass rivet in each corner. Returns (img, inset, radius, mask)."""
    r = r if r is not None else int(H * 0.2)
    m = L.rounded((W, H), r)
    colour = L.LEATHER_DARK if stopping else (L.LEATHER_LIT if hover else L.LEATHER)
    img = L.masked(L.leather(W, H, colour, lit=1.0 if hover else 0.0, seed=seed_of(name)), m)
    # a dark rolled edge
    edge = Image.new('RGBA', (W, H), (30, 14, 4, 0))
    edge.putalpha(L.ring_mask((W, H), r, 0, max(S, H * 0.035)).point(lambda v: int(v * 0.8)))
    img.alpha_composite(edge)
    inset = max(S * 2.2, min(W, H) * 0.1)
    st = L.stitches((W, H), r, inset, max(S * 3, H * 0.075), max(S * 0.9, H * 0.022), L.STITCH_LIT if hover else L.STITCH)
    img.alpha_composite(st)
    if rivets and H >= 40 * S:
        rv = L.rivet(max(S * 2.5, H * 0.07), hover)
        k = inset * 0.5
        for x, y in ((k, k), (W - k, k), (k, H - k), (W - k, H - k)):
            if x < r or x > W - r:
                xx, yy = (x + (r * 0.3 if x < W / 2 else -r * 0.3)), y
            else:
                xx, yy = x, y
            img.alpha_composite(rv, (int(xx - rv.width / 2), int(yy - rv.height / 2)))
    return img, inset, r, m


def make_button(name, size=None, hover=False):
    text = CB.BUTTONS[name][0]
    w, h = size or size_of(name)
    W, H = w * S, h * S
    big = h >= 72
    stopping = name in CB.STOPPING
    img, inset, r, m = plate(W, H, name, hover, stopping)
    if hover:
        img.alpha_composite(L.feathers((W, H), 9 if big else 5, seed_of(name), m, S * 1.4, S * (3.6 if big else 2.4)))
    narrow = w / h < 3.2
    d = int(H * (0.8 if big else 0.7 if narrow else 0.78))
    win = L.window(d, mount_for(name), lit=hover, dull=stopping)
    wx = int(inset + H * (0.02 if narrow else 0.05)) - (win.width - d) // 2
    img.alpha_composite(win, (wx, (H - win.height) // 2))
    x0 = wx + win.width - (win.width - d) // 2 + H * (0.04 if narrow else 0.08)
    x1 = W - inset - r * 0.3
    cap = H * (0.4 if big else 0.46)
    colour = L.STITCH if stopping else L.YELLOW
    lab = L.fit(lambda z: L.stamped(text, z, colour, lit=hover, tracking=z * (0.02 if narrow else 0.07)),
                int(x1 - x0), int((H - inset * 2) * (0.6 if big else 0.84)), cap)
    lx = int(x0 + (x1 - x0 - lab.width) / 2)
    ly = int((H - lab.height) / 2)
    img.alpha_composite(lab, (lx, ly))
    return img.resize((w, h), Image.LANCZOS)


# ------------------------------------------------------------------ home, headers, badges, cards
def make_home(size=None, hover=False, tile=False):
    w, h = size or size_of('logo_tile' if tile else 'home')
    W, H = w * S, h * S
    r = int(min(W, H) * (0.1 if tile else 0.2))
    m = L.rounded((W, H), r)
    if tile:
        img = L.masked(L.sky(W, H, seed=5), m)
        img.alpha_composite(L.feathers((W, H), 14, 5, m, S * 2, S * 4.5, alpha=200))
        st = L.stitches((W, H), r, max(S * 3, H * 0.05), S * 5, S * 1.2, L.STITCH)
        img.alpha_composite(st)
    else:
        img, _inset, r, m = plate(W, H, 'home', hover, rivets=False)
        if hover:
            img.alpha_composite(L.feathers((W, H), 5, 9, m, S * 1.2, S * 2.4))
    xi = L.stamped('XI', H * (0.42 if tile else 0.56), L.YELLOW, lit=hover or tile, tracking=H * 0.04)
    sub = tile or H > 60 * S
    if sub:
        tag = L.stamped('Forever Offline', H * 0.16, L.STITCH, lit=False, tracking=H * 0.01)
        if tag.width > W * 0.86:
            tag = L.fit_w(tag, int(W * 0.86))
        total = xi.height + tag.height + H * 0.02
        y = (H - total) / 2
        img.alpha_composite(L.shadow_of(xi, H * 0.02, 170), (int((W - xi.width) / 2 + S), int(y + S * 2)))
        img.alpha_composite(xi, (int((W - xi.width) / 2), int(y)))
        img.alpha_composite(tag, (int((W - tag.width) / 2), int(y + xi.height + H * 0.02)))
    else:
        if xi.height > H * 0.7:
            xi = L.fit_h(xi, int(H * 0.7))
        img.alpha_composite(xi, ((W - xi.width) // 2, (H - xi.height) // 2))
    return img.resize((w, h), Image.LANCZOS)


def make_header(name):
    """A leather strap across the CO-OP page: stitched along both edges, a brass buckle at each end, the title stamped."""
    w, h = size_of(name, (452, 44))
    W, H = w * S, h * S
    img, _inset, _r, _m = plate(W, H, name, rivets=False, r=int(H * 0.12))
    for x in (H * 0.25, W - H * 0.25 - H * 0.5):
        b = Image.new('RGBA', (int(H * 0.5), int(H * 0.8)), (0, 0, 0, 0))
        bm = Image.new('L', b.size, 0)
        ImageDraw.Draw(bm).rounded_rectangle((0, 0, b.width - 1, b.height - 1), radius=int(H * 0.08), outline=255,
                                             width=max(2, int(H * 0.1)))
        b.alpha_composite(L.masked(L.brass(b.width, b.height), bm))
        img.alpha_composite(b, (int(x), int(H * 0.1)))
    t = L.stamped(CB.HEADERS[name], H * 0.5, L.YELLOW, tracking=H * 0.06)
    if t.width > W * 0.72:
        t = L.fit_w(t, int(W * 0.72))
    img.alpha_composite(t, ((W - t.width) // 2, (H - t.height) // 2))
    return img.resize((w, h), Image.LANCZOS)


def make_badge(name):
    text = CB.BADGES[name][0]
    colour = BADGES[name]
    w, h = size_of('coop_badge_' + name, (96, 22))
    W, H = w * S, h * S
    m = L.rounded((W, H), H // 2)
    img = L.masked(L.leather(W, H, colour, lit=0.6, seed=seed_of(name)), m)
    img.alpha_composite(L.masked(L.brass(W, H), L.ring_mask((W, H), H // 2, 0, S * 1.4)))
    t = L.text_layer(text, L.font(L.F_DISPLAY, H * 0.6), (255, 246, 222, 255), tracking=H * 0.04)
    limit = W - S * 10
    if t.width > limit:
        t = t.resize((limit, int(t.height * max(0.8, limit / t.width))), Image.LANCZOS)
    img.alpha_composite(L.shadow_of(t, S, 200, (20, 10, 4)), ((W - t.width) // 2 + S // 2, (H - t.height) // 2 + S // 2))
    img.alpha_composite(t, ((W - t.width) // 2, (H - t.height) // 2))
    return img.resize((w, h), Image.LANCZOS)


def make_card(key, hover=False):
    """A HARDCORE menu card as a stable tag: leather, a brass grommet at the top, a big window with the mode's mount, the
    mode's name stamped in yellow and a line under it."""
    title = CB.CARDS[key][0]
    w, h = CB.CARD
    W, H = w * S, h * S
    stopping = key == 'silver'
    img, inset, r, m = plate(W, H, 'card' + key, hover, stopping, r=int(W * 0.1))
    if hover:
        img.alpha_composite(L.feathers((W, H), 16, seed_of(key), m, S * 2, S * 5))
    g = int(W * 0.12)
    gm = Image.new('L', (g, g), 0)
    ImageDraw.Draw(gm).ellipse((0, 0, g - 1, g - 1), outline=255, width=max(2, int(g * 0.22)))
    hole = Image.new('RGBA', (g, g), (0, 0, 0, 0))
    ImageDraw.Draw(hole).ellipse((g * 0.2, g * 0.2, g * 0.8, g * 0.8), fill=(16, 8, 2, 255))
    hole.alpha_composite(L.masked(L.brass(g, g, hover), gm))
    img.alpha_composite(hole, ((W - g) // 2, int(H * 0.04)))
    d = int(W * 0.66)
    win = L.window(d, CARDS[key], lit=hover, dull=stopping and not hover)
    img.alpha_composite(win, ((W - win.width) // 2, int(H * 0.38 - win.height / 2)))
    t = L.fit(lambda z: L.stamped(title, z, L.YELLOW, lit=hover, tracking=z * 0.14), W - 2 * inset - S * 8, H * 0.12, H * 0.1)
    ty = int(H * 0.68)
    img.alpha_composite(t, ((W - t.width) // 2, ty))
    room = W - 2 * inset - S * 10
    s = L.fit(lambda z: L.text_layer(CARD_LINES[key], L.font(L.F_DISPLAY, z), L.STITCH + (255,)), room, H * 0.07, H * 0.055)
    img.alpha_composite(L.shadow_of(s, S, 200, (20, 10, 4)), ((W - s.width) // 2 + S // 2, int(H * 0.83) + S // 2))
    img.alpha_composite(s, ((W - s.width) // 2, int(H * 0.83)))
    return img.resize((w, h), Image.LANCZOS)


def build_all(out, only=None):
    os.makedirs(out, exist_ok=True)
    for name in CB.BUTTONS:
        if only and name not in only:
            continue
        if size_of(name) is None:
            continue
        normal = make_button(name)
        normal.save(os.path.join(out, name + '.png'))
        make_button(name, hover=True).save(os.path.join(out, name + '_hover.png'))
        off_of(normal).save(os.path.join(out, name + '_off.png'))
    if only:
        return
    home = make_home()
    home.save(os.path.join(out, 'home.png'))
    make_home(hover=True).save(os.path.join(out, 'home_hover.png'))
    off_of(home).save(os.path.join(out, 'home_off.png'))
    make_home(tile=True).save(os.path.join(out, 'logo_tile.png'))
    for name in CB.HEADERS:
        make_header(name).save(os.path.join(out, name + '.png'))
    for name in CB.BADGES:
        make_badge(name).save(os.path.join(out, 'coop_badge_' + name + '.png'))
    for key in CB.CARDS:
        card = make_card(key)
        card.save(os.path.join(out, 'hc_card_' + key + '.png'))
        make_card(key, hover=True).save(os.path.join(out, 'hc_card_' + key + '_hover.png'))
        off_of(card).save(os.path.join(out, 'hc_card_' + key + '_off.png'))


if __name__ == '__main__':
    args = list(sys.argv[1:])
    sheet_path = None
    if '--sheet' in args:
        i = args.index('--sheet')
        sheet_path = args[i + 1]
        del args[i:i + 2]
    only = None
    if '--only' in args:
        i = args.index('--only')
        only = set(args[i + 1].split(','))
        del args[i:i + 2]
    out_dir = args[0] if args else os.path.join(KIT, 'assets', 'press', 'plume-ui')
    build_all(out_dir, only)
    if sheet_path:
        CB.contact_sheet(out_dir, sheet_path, bg=(18, 42, 66))
    print('ok:', len(os.listdir(out_dir)), 'pictures in', out_dir)
