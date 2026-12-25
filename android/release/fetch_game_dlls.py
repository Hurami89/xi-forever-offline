"""Fetch the two game programs the Android build is translated from, out of the project's own game-files release.

  python3 android/release/fetch_game_dlls.py --client <XI on Anything checkout> --out <folder>

Writes <folder>/<build>/FFXiMain.dll and FFXi.dll, the layout tools/prebuilt_game.py takes. Nothing else of the
game is fetched: the files are read out of their bundle with range requests, a few megabytes in all.

Both files must be exactly the ones the release lists (gamefiles.json: size and SHA-256) and exactly the build the
client knows how to translate (its recomp/meta/builds.json, by SHA-256). Anything else stops here, before a build
is made from the wrong game. The files are Square Enix's: they stay on the build machine and are never uploaded.
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "game"))
import apply  # noqa: E402

REPO = apply.GAMEFILES
ORIGIN = "https://github.com"
WANTED = ("FFXiMain.dll", "FFXi.dll")
AGENT = "XI-Forever-Offline-Android-build"
BLOCK = 1 << 20


def get(url, start=None, end=None, timeout=120):
    """(status, bytes, total size or None) of one GET, optionally of a byte range (inclusive)."""
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept-Encoding": "identity"})
    if start is not None:
        request.add_header("Range", f"bytes={start}-{end}")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        # a server that ignores the range answers 200 with the whole file: that is not read here
        data = b"" if start is not None and response.status != 206 else response.read()
        total = None
        found = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", ""))
        if found:
            total = int(found.group(3))
        return response.status, data, total


class Remote(io.RawIOBase):
    """A file on a server that answers ranges, read a block at a time. Seekable, so zipfile can use it."""

    def __init__(self, url, fetch=get):
        super().__init__()
        self.url, self.fetch = url, fetch
        self.blocks, self.position, self.requests = {}, 0, 0
        status, data, total = fetch(url, 0, 0)
        self.requests += 1
        if status != 206 or total is None or len(data) != 1:
            raise OSError("The server does not answer ranges.")
        self.size = total

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=os.SEEK_SET):
        base = {os.SEEK_SET: 0, os.SEEK_CUR: self.position, os.SEEK_END: self.size}[whence]
        self.position = max(0, base + offset)
        return self.position

    def block(self, index):
        if index not in self.blocks:
            start = index * BLOCK
            end = min(self.size, start + BLOCK) - 1
            status, data, total = self.fetch(self.url, start, end)
            self.requests += 1
            if status != 206 or total != self.size or len(data) != end - start + 1:
                raise OSError("The server sent another part of the file.")
            self.blocks[index] = data
        return self.blocks[index]

    def readinto(self, buffer):
        count = min(len(buffer), self.size - self.position)
        if count <= 0:
            return 0
        index, offset = divmod(self.position, BLOCK)
        piece = self.block(index)[offset:offset + count]
        buffer[:len(piece)] = piece
        self.position += len(piece)
        return len(piece)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def known_build(client, build):
    """{file name: SHA-256} the client's translator expects for this build."""
    builds = json.loads((Path(client) / "recomp/meta/builds.json").read_text(encoding="utf-8"))["builds"]
    if build not in builds:
        raise ValueError(f"The client does not know the game build {build}.")
    return {name: builds[build][name]["sha256"] for name in WANTED}


def listed(manifest, build):
    """{file name: its entry} from the release's list, which must be for this build."""
    label = "-".join(f"{n:02d}" for n in manifest.get("game_build") or [])
    if manifest.get("format") != 1 or label != build or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", manifest.get("tag", "")):
        raise ValueError(f"The game-files release is for the build {label or 'unknown'}, not {build}.")
    entries = {e["path"]: e for e in manifest["files"]}
    names = {b["name"] for b in manifest["bundles"]}
    out = {}
    for name in WANTED:
        entry = entries.get("ffxi/" + name)
        if not entry or entry["bundle"] not in names or not re.fullmatch(r"[A-Za-z0-9._-]{1,60}\.zip", entry["bundle"]):
            raise ValueError(f"The game-files release does not list {name}.")
        out[name] = entry
    return out


def fetch(client, out, build, origin=ORIGIN, repo=REPO, fetch_url=get, log=print):
    expected = known_build(client, build)
    status, raw, _total = fetch_url(f"{origin}/{repo}/releases/latest/download/gamefiles.json")
    if status != 200:
        raise OSError(f"The game-files list is not available (HTTP {status}).")
    manifest = json.loads(raw.decode("utf-8"))
    entries = listed(manifest, build)
    for name, entry in entries.items():
        if entry["sha256"] != expected[name]:
            raise ValueError(f"{name} in the release {manifest['tag']} is not the {build} build the client translates.")
    folder = Path(out) / build
    folder.mkdir(parents=True, exist_ok=True)
    opened = {}
    for name, entry in entries.items():
        bundle = entry["bundle"]
        if bundle not in opened:
            url = f"{origin}/{repo}/releases/download/{manifest['tag']}/{bundle}"
            try:
                opened[bundle] = zipfile.ZipFile(io.BufferedReader(Remote(url, fetch_url), BLOCK))
            except OSError as problem:
                # no ranges: the whole bundle once (hundreds of megabytes), still nothing but the two files kept
                log(f"{bundle}: {problem} Downloading all of it.")
                status, whole, _total = fetch_url(url, timeout=3600)
                if status != 200:
                    raise OSError(f"{bundle} is not available (HTTP {status}).")
                opened[bundle] = zipfile.ZipFile(io.BytesIO(whole))
        data = opened[bundle].read("ffxi/" + name)
        if len(data) != entry["size"] or sha256(data) != expected[name]:
            raise ValueError(f"{name} from {bundle} is not the listed file.")
        (folder / name).write_bytes(data)
        log(f"{name}: {len(data)} bytes, SHA-256 {expected[name][:16]}..., from {bundle} of {manifest['tag']}")
    return folder


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--client", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--build", default=apply.GAME_BUILD, help="the game build the app carries")
    args = parser.parse_args()
    try:
        folder = fetch(args.client, args.out, args.build)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, urllib.error.URLError) as problem:
        raise SystemExit(f"Not fetched: {problem}")
    print(f"Ready in {folder}")


if __name__ == "__main__":
    sys.exit(main())
