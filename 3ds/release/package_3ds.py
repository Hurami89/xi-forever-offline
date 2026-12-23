"""Make and check an SD card update from one compiled 3DS client.

Run from the game or app checkout. Only fixed input paths enter the ZIP.
"""
import argparse
import hashlib
import json
import re
import struct
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

UPSTREAM = "hasanzainul10/xi-on-3dswitch"
PIN = "7ab333dee0f0237de29c8ef7bb45353bb48e1b91"
NAMES = {"game": "XIFO-Hub", "companion": "XIFO"}
SUMS = "SHA256SUMS-3DS.txt"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def version(root, product, tag):
    if product == "companion":
        app = json.loads((root / "app.json").read_text("utf-8-sig"))["expo"]["version"]
        package = json.loads((root / "package.json").read_text("utf-8-sig"))["version"]
        tag = tag or f"v{app}"
        require(app == package and tag == f"v{app}", "Tag, Expo and package versions must match")
    else:
        tag = tag or "v0.0.0-preview"
    return checked_tag(tag)


def checked_tag(tag):
    require(isinstance(tag, str) and len(tag) <= 28 and
            re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?", tag),
            "Expected a version like v1.2.3")
    return tag


def check_binary(data):
    # devkitPro 3dsxtool, including its SMDH and optional RomFS extension.
    require(68 <= len(data) <= 32 * 1024**2, "Unexpected executable length")
    magic, header, reloc = struct.unpack_from("<4sHH", data)
    require((magic, header, reloc) == (b"3DSX", 44, 8), "Expected an extended 3DSX header")
    code, ro, rw, bss, icon, size, romfs = struct.unpack_from("<7I", data, 16)
    records = sum(struct.unpack_from("<6I", data, header))
    end = header + 3 * reloc + code + ro + rw - bss + 4 * records
    require(code > 0 and rw >= bss and end == icon, "Invalid segments or relocations")
    require(icon + size <= len(data) and size >= 4 and data[icon:icon+4] == b"SMDH",
            "Missing or incomplete launcher icon")
    require(not romfs or icon + size <= romfs < len(data), "Invalid RomFS offset")


def launcher_art(product):
    """Draw an XIFO emblem in 48-unit coordinates at double resolution."""
    require(product in NAMES, "Unknown launcher icon")
    hub = product == "game"
    pixels = []
    for j in range(96):
        row = []
        y = (j + 0.5) / 2
        for i in range(96):
            x = (i + 0.5) / 2
            glow = max(0, 900 - (x - 24)**2 - (y - 21)**2)
            row.append((12 + int(glow / 36), 10 + int(glow / 12), 38 + int(glow / 7)))
        pixels.append(row)

    def polygon(rgb, *points):
        color = bytes.fromhex(rgb)
        edges = list(zip(points, points[1:] + points[:1]))
        for j, row in enumerate(pixels):
            y = (j + 0.5) / 2
            cuts = sorted(round(2 * (a + (y - b) * (c - a) / (d - b)))
                          for (a, b), (c, d) in edges if (b <= y < d) or (d <= y < b))
            for left, right in zip(cuts[::2], cuts[1::2]):
                row[left:right] = [color] * (right - left)

    def spark(x, y, r):
        s = r / 4
        polygon("fffbd0", (x, y-r), (x+s, y-s), (x+r, y), (x+s, y+s),
                (x, y+r), (x-s, y+s), (x-r, y), (x-s, y-s))

    def crystal(x, y, w, h):
        # Glacial crown and sapphire facets, lit from the upper left.
        top, bottom = (x, y-h), (x, y+h)
        l, r = (x-w, y-1), (x+w, y-1)
        a, b, c = (x-w*.48, y+1), (x+w*.35, y+2), (x-w*.09, y-h*.4)
        polygon("bcffff", top, l, bottom, r)
        polygon("45ddff", top, c, r)
        polygon("2792eb", c, b, r)
        polygon("1f46c9", r, b, bottom)
        polygon("65ffff", c, a, b)
        polygon("00c6fe", a, b, bottom)
        polygon("167ce5", l, a, bottom)
        polygon("ffffff", top, c, l)
        polygon("26f6ed", (x-w*.92, y), a, (x, y+h*.91))
        polygon("d6ffff", a, (x-w*.28, y+1), (x, y+h*.91))
        polygon("98fff8", r, (x+w*.82, y), bottom)
        polygon("e0fffd", r, top, (x+w*.86, y-2))

    for x, y in ((4, 6), (18, 4), (30, 5), (44, 5), (41, 13), (8, 20),
                 (3, 24), (13, 40), (6, 43), (32, 42), (40, 39), (44, 32)):
        polygon("91d6ff", (x, y), (x+1, y), (x+1, y+1), (x, y+1))
    spark(37, 9, 4)
    if hub:
        def orbit(front):
            for j, row in enumerate(pixels):
                y = (j + 0.5) / 2 - 25
                for i in range(len(row)):
                    x = (i + 0.5) / 2 - 24
                    # A tilted ellipse passes in front of the lower facets.
                    u, v = (12*x - 5*y) / 13, (5*x + 12*y) / 13
                    radius = (u/22)**2 + (v/7)**2
                    # Scale the stroke to keep the narrower ends finely drawn.
                    width = .088 + .23 * min(abs(v)/7, 1)
                    if (v >= 0) == front and 1 - width < radius < 1 + width:
                        row[i] = ((79, 41, 65) if radius > 1 + .68*width else
                                  (255, 149, 29) if radius > 1 + .19*width else
                                  (255, 252, 170) if radius > 1 - .65*width else (250, 159, 31))
        for j, row in enumerate(pixels):
            y = (j + 0.5) / 2
            for i in range(len(row)):
                x = (i + 0.5) / 2
                if (x-10)**2 + (y-11)**2 < 31 < (x-13)**2 + (y-9)**2:
                    row[i] = (255, 255 - int((y-5)*5), 182 - int((y-5)*10))
        orbit(False)
        crystal(24, 24, 13, 21)
        orbit(True)
        spark(11, 35, 5)
        spark(37, 34, 4)
        spark(30, 15, 4)
    else:
        # Amber binding, gilded paper edges, writing and a silk marker.
        for side in (-1, 1):
            def page(rgb, *shape):
                polygon(rgb, *((24 + side*x, y) for x, y in shape))
            page("5d292d", (0, 23), (20, 16), (22, 17), (22, 38), (8, 40), (0, 45))
            page("e67821", (0, 23), (21, 16), (21, 37), (7, 39), (0, 43))
            page("ffbf30", (0, 24), (20, 16), (20, 36), (8, 37), (0, 42))
            page("94422e", (0, 24), (18, 17), (18, 35), (7, 37), (0, 41))
            page("feaf3f", (0, 24), (17, 15), (17, 34), (6, 36), (0, 40))
            page("fff6bd", (0, 23), (8, 17), (17, 15), (17, 32), (7, 34), (0, 39))
            page("ffc85a", (0, 23), (8, 17), (2, 27), (0, 39))
            page("ffc85a", (16, 16), (17, 15), (17, 32), (7, 34), (16, 31))
            for line in (22, 26, 30):
                page("c57b38", (5, line+2), (14, line), (14, line+1.5), (5, line+3.5))
        polygon("ad1843", (34, 34), (39, 33), (39, 44), (36.5, 42), (34, 45))
        polygon("fc5252", (34, 34), (37, 33.5), (37, 42), (34, 45))
        polygon("d68132", (23, 26), (25, 26), (24, 40))
        polygon("392645", (24, 2), (34, 14), (24, 29), (14, 14))
        crystal(24, 15, 8, 11.5)
        spark(10, 10, 4)
    return pixels


def smdh_texture(pixels, size):
    """Average samples into little-endian RGB565 in 8x8 Morton-order tiles."""
    step = len(pixels) // size
    texture = bytearray(2 * size * size)
    order = (0, 1, 4, 5, 16, 17, 20, 21)
    for y in range(size):
        rows = pixels[y*step:(y+1)*step]
        for x in range(size):
            samples = [p for row in rows for p in row[x*step:(x+1)*step]]
            r, g, b = (sum(values) // len(samples) for values in zip(*samples))
            tile = (y // 8) * (size // 8) + x // 8
            index = 64 * tile + order[x % 8] + 2 * order[y % 8]
            struct.pack_into("<H", texture, 2*index, (r >> 3) << 11 | (g >> 2) << 5 | b >> 3)
    return texture


def with_launcher_icon(data, product):
    """Preserve the executable, title, flags, publisher and RomFS verbatim."""
    check_binary(data)
    smdh, size = struct.unpack_from("<II", data, 32)
    require(size == 0x36C0, "Expected a complete SMDH with both launcher icon sizes")
    pixels = launcher_art(product)
    icons = smdh_texture(pixels, 24) + smdh_texture(pixels, 48)
    require(len(icons) == size - 0x2040, "Invalid launcher icon lengths")
    result = data[:smdh + 0x2040] + icons + data[smdh + size:]
    check_binary(result)
    return result


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inputs(root, product):
    files = {"LICENSE.txt": root / "LICENSE"}
    if product == "game":
        client = root / "xi3ds"
        binary = client / "build/3ds/xizone.3dsx"
        # The online target needs two shaders. Reject builds using any optional asset packs.
        romfs = binary.parent / "romfs-zone"
        require({p.name for p in romfs.iterdir()} == {"zone.shbin", "chars.shbin"} and
                all(p.is_file() and not p.is_symlink() and p.stat().st_size for p in romfs.iterdir()),
                "Only the two client shaders may be embedded")
        files["LICENSE-XI-on-Anything.txt"] = client / "LICENSE"
        for name in ("quirc", "qrcodegen", "mbedtls"):
            files[f"LICENSE-{name}.txt"] = client / "third_party" / name / "LICENSE"
    else:
        binary = root / "3ds/companion/XIFO.3dsx"
        romfs = binary.parent / "build/romfs"
        ca = romfs / "ca.pem"
        require(list(romfs.iterdir()) == [ca] and ca.is_file() and not ca.is_symlink() and
                b"-----BEGIN CERTIFICATE-----" in ca.read_bytes() and b"PRIVATE KEY" not in ca.read_bytes(),
                "Expected only the public CA bundle in companion RomFS")
        for name in ("curl", "mbedtls", "zlib"):
            files[f"LICENSE-{name}.txt"] = root / "3ds-notices" / f"{name}.txt"
    return binary, files


def package(root, product, tag, repository, commit):
    require(re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", repository), "Bad repository")
    require(re.fullmatch(r"[0-9a-f]{40}", commit), "Expected full Git commit")
    tag = version(root, product, tag)
    name = NAMES[product]
    prefix = f"{name}-3DS"
    directory = f"3ds/{name}"
    sd_path = f"{directory}/{name}.3dsx"
    binary, notices = inputs(root, product)
    require(all(not p.is_symlink() and p.is_file() and p.stat().st_size
                for p in [binary, *notices.values()]), "Missing or linked package input")
    data = with_launcher_icon(binary.read_bytes(), product)
    archive = f"{prefix}-{tag}.zip"
    source = f"https://github.com/{repository}/tree/{commit}"
    info = {"schema": 1, "product": product, "platform": "3ds", "tag": tag,
            "hardware_test": True, "repository": repository, "commit": commit, "file": archive,
            "sd_path": sd_path, "binary_bytes": len(data), "binary_sha256": digest(data)}
    about = (f"{name} {tag} - hardware TEST preview\n"
             "New Nintendo 3DS, New Nintendo 3DS XL and New Nintendo 2DS XL\n\n")
    if product == "game":
        info.update(hub_only=True, upstream=UPSTREAM, upstream_commit=PIN)
        about += ("Try the offline controls tour without game data. Hold Y at launch to revisit it.\n"
                  "Sign-up on The Hub is open for testing and needs Wi-Fi. Use a new or spare Normal\n"
                  "character for now. No offline world is included.\n\n"
                  "For the full launcher, prepare the main data set from your own game installation\n"
                  "on a computer. Keep the 3ds/xinet and 3ds/xizone data folders on the SD card.\n"
                  "This ZIP contains no game data or server. Setup tool\n"
                  f"https://github.com/{UPSTREAM}/blob/{PIN}/tools/setup_3ds.py\n\n")
    else:
        about += ("Try Weather and the field guide offline. Fishing and Ventures are practice only.\n"
                  "Your journals stay on this SD card. There are no live rewards, items or XP.\n\n")
    about += ("Installation\n"
              "1. Back up your homebrew SD card. Extract this ZIP on a computer.\n"
              "2. Merge the 3ds folder into the root of the card. Keep existing saves and settings.\n"
              f"   On updates, replace {sd_path}.\n"
              f"3. Start {name} from the Homebrew Launcher. Press START to exit.\n\n"
              f"Source and build instructions\n{source}/3ds\n"
              "Built with devkitPro and libctru. See the accompanying license files.\n")
    if product == "game":
        about += ("Based on Inhae's 3DS work and XI on Anything. Uses citro2d and citro3d.\n"
                  f"https://github.com/{UPSTREAM}/tree/{PIN}\n")

    out = root / "3ds-out"
    out.mkdir()  # Never mix outputs from different runs.
    entries = {sd_path: data, f"{directory}/README.txt": about.encode("utf-8")}
    entries.update({f"{directory}/licenses/{n}": p.read_bytes() for n, p in notices.items()})
    with ZipFile(out / archive, "x") as bundle:
        for path, contents in entries.items():
            bundle.writestr(ZipInfo(path), contents, compress_type=ZIP_DEFLATED)
    with ZipFile(out / archive) as bundle:
        require(bundle.namelist() == list(entries) and
                all(bundle.read(p) == b for p, b in entries.items()), "ZIP verification failed")
    zipped = (out / archive).read_bytes()
    info.update(sha256=digest(zipped), bytes=len(zipped))
    manifest = f"{prefix}.json"
    (out / manifest).write_bytes((json.dumps(info, indent=2, sort_keys=True) + "\n").encode())
    (out / f"{prefix}.zip").write_bytes(zipped)
    lines = [f"{digest(p.read_bytes())}  {p.name}\n" for p in sorted(out.iterdir())]
    (out / SUMS).write_bytes("".join(lines).encode("ascii"))
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["version", "package"])
    parser.add_argument("product", choices=NAMES)
    parser.add_argument("--tag", default="")
    parser.add_argument("--repository", default="")
    parser.add_argument("--commit", default="")
    args = parser.parse_args()
    if args.action == "version":
        print(version(Path.cwd(), args.product, args.tag))
    else:
        print(package(Path.cwd(), args.product, args.tag, args.repository, args.commit))
