"""Combine the two checked Mac release packages into a single unpack-and-test archive.

The release packages stay unchanged. The wizard discovers its matching server in
<kit>/server. New kits carry the checker. Older kits can use --extras to add it.
"""
import argparse
import hashlib
import io
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import launcher_macos as mac
from package_kit import CHECKER, MAC_CHECKER, MAC_REPORTS, MAC_TEST_FILES

EXTRAS = (*MAC_REPORTS, "XI-Apple-Tests.zip")
PROGRAMS = ("xi_connect", "xi_world", "xi_search", "xi_profile", "xi_map")
START = "Start XI Forever Offline.command"


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def file_info(root, relative, size, executable, seen):
    # A fresh TarInfo keeps the old PAX "path" field from overriding the new path.
    if "\\" in relative or ":" in relative or {"", ".", ".."}.intersection(relative.split("/")):
        raise ValueError(f"Unsafe archive entry {relative!r}")
    key = unicodedata.normalize("NFD", relative).casefold()
    if key in seen:
        raise ValueError(f"Duplicate entry on Mac {relative!r}")
    seen.add(key)
    entry = tarfile.TarInfo(f"{root}/{relative}")
    entry.mode = 0o755 if executable else 0o644
    entry.size = size
    return entry


def append_package(dest, root, path, tag, server, seen):
    prefix = f"xi-forever-offline-server-{tag}/" if server else "XI Forever Offline/"
    required = set(PROGRAMS if server else ("XI-Forever-Offline", START))
    found_version = found_sql = False
    reports = set()
    with tarfile.open(path, "r|gz") as source:
        for member in source:
            if not member.isfile() or not member.name.startswith(prefix):
                raise ValueError(f"Unexpected archive entry {member.name!r} in {path.name}")
            name = member.name[len(prefix):]
            first = name.split("/")[0].casefold()
            if first in ("config.json", "login.key", "login.cert", "profile.key", "profile.cert",
                         "mariadb", "prefix", "server"):
                raise ValueError(f"Unexpected install data {name!r}")
            if first in ("apple tests", MAC_CHECKER.casefold()):
                if server or name not in MAC_TEST_FILES:
                    raise ValueError(f"Unexpected install data {name!r}")
                if not member.size or bool(member.mode & 0o111) != (name == MAC_CHECKER):
                    raise ValueError(f"Invalid Mac add-on report or checker {name!r}")
                reports.add(name)
            dest_name = ("server/" if server else "") + name
            info = file_info(root, dest_name, member.size, member.mode & 0o111, seen)
            if name in required and info.mode == 0o755:
                required.remove(name)
            found_sql |= name.startswith("sql/") and name.endswith(".sql")
            with source.extractfile(member) as src:
                if name == MAC_CHECKER:
                    if member.size != len(CHECKER) or src.read() != CHECKER:
                        raise ValueError("Unexpected Mac add-on checker")
                    dest.addfile(info, io.BytesIO(CHECKER))
                elif name == "VERSION.txt":
                    expected = "XI: Forever Offline " + ("server " if server else "") + tag
                    data = src.read(4097)
                    if len(data) > 4096 or data.split(b"\n", 1)[0].rstrip(b"\r") != expected.encode("ascii"):
                        raise ValueError(f"Incorrect version in {path.name}")
                    found_version = True
                    dest.addfile(info, io.BytesIO(data))
                else:
                    dest.addfile(info, src)
    if not found_version or required or (server and not found_sql):
        raise ValueError(f"Incomplete {path.name}. Check VERSION.txt, SQL and executable permissions for {sorted(required)}.")
    if reports and reports != MAC_TEST_FILES:
        raise ValueError("Incomplete Mac add-on reports")
    return bool(reports)


def assemble(tag, dist, out, extras=None):
    names = mac.names(tag)
    checks = (dist / mac.SUMS).read_text(encoding="utf-8")
    for name in names:
        path = dist / name
        if path.is_symlink() or not path.is_file() or sha256(path) != mac.checksum(checks, name):
            raise ValueError(f"Missing or damaged {name}")
    result = out / f"XI-Forever-Offline-{tag}-macos-arm64-preview.tar.gz"
    sums = out / "SHA256SUMS-preview.txt"
    if os.path.lexists(result) or os.path.lexists(sums):
        raise FileExistsError("Use a fresh preview output directory.")
    root = f"XI Forever Offline Mac Preview {tag}"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as temp:
        temp_archive = Path(temp) / result.name
        seen = set()
        with tarfile.open(temp_archive, "w:gz", compresslevel=3) as dest:
            embedded = append_package(dest, root, dist / names[0], tag, False, seen)
            append_package(dest, root, dist / names[1], tag, True, seen)
            # The kit wins. Never mix a new kit's hashes with a previous --extras directory.
            if extras is not None and not embedded:
                if extras.is_symlink() or not extras.is_dir():
                    raise ValueError(f"Missing add-on reports directory {extras}")
                if (extras / "Apple-Addons.json").is_file() and any(
                        (extras / n).is_file() for n in ("mac-manifest.json", "XI-Apple-Tests.zip")):
                    info = file_info(root, MAC_CHECKER, len(CHECKER), True, seen)
                    dest.addfile(info, io.BytesIO(CHECKER))
                for name in EXTRAS:
                    path = extras / name
                    if path.is_symlink():
                        raise ValueError(f"Unexpected link for {name}")
                    if path.is_file():
                        info = file_info(root, "Apple tests/" + name, path.stat().st_size, False, seen)
                        with path.open("rb") as src:
                            dest.addfile(info, src)
        digest = sha256(temp_archive)
        temp_archive.rename(result)
    sums.write_text(f"{digest}  {result.name}\n", encoding="ascii", newline="\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--dist", type=Path, default=Path("dist"))
    parser.add_argument("--out", type=Path, default=Path("dist/preview"))
    parser.add_argument("--extras", type=Path, help="Directory with optional Apple add-on reports and test kit")
    args = parser.parse_args()
    print("Created", assemble(args.tag, args.dist, args.out, args.extras))


if __name__ == "__main__":
    main()
