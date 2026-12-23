"""Check main-set Hub startup files on a mounted SD card using metadata only."""
import argparse
import stat
from pathlib import Path

# Pinned XI on Anything sources in platforms/3ds. Minimum reads, not content validation.
REQUIRED = {
    "3ds/xizone/zone.xz3": 8 + 9 * 4 + 6 * 4,  # zone_main.c, struct pack_head
    "3ds/xinet/compress.dat": 2048,            # net/session.c, net_huffman
    "3ds/xinet/ui.pak": 20 + 96,               # ui.c, read_pak
    "3ds/xinet/tables.bin": 8 + 4 * 9 + 8 * 9 * 6 * 2 * 4,  # gear.c, open_data (8 bodies)
    "3ds/xinet/gear.pak": 16,                  # gear.c, open_data
}


def problem(root, relative, minimum):
    path = root
    try:
        for segment in ("", *relative.split("/")):
            path = path / segment
            meta = path.lstat()
            if stat.S_ISLNK(meta.st_mode) or getattr(meta, "st_file_attributes", 0) & 0x400:
                return "linked path"
            if path != root / relative and not stat.S_ISDIR(meta.st_mode):
                return "expected a directory"
        if not stat.S_ISREG(meta.st_mode):
            return "expected a file"
        if meta.st_size == 0:
            return "empty"
        if meta.st_size < minimum:
            return f"too short (needs at least {minimum} bytes)"
    except FileNotFoundError:
        return "missing"
    except OSError:
        return "cannot inspect"
    return None


def check(root):
    return {path: reason for path, size in REQUIRED.items()
            if (reason := problem(root, path, size))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sd", required=True, type=Path, help="Absolute path to the SD root or staging folder")
    root = parser.parse_args().sd
    if not root.is_absolute():
        parser.error("Use an absolute path, such as E:/")
    problems = check(root)
    if problems:
        for path, reason in problems.items():
            print(f"{path} - {reason}")
        print("Make the data from your own game: Characters > Set up my 3DS in the launcher.")
        return 1
    print("Main-set startup files meet the minimum sizes. Contents and zone coverage were not checked.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
