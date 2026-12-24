"""The fetch of the two game programs, against a stand-in release on this machine. No real file is involved."""
import hashlib
import http.server
import io
import json
import re
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

import fetch_game_dlls as fetcher

BUILD = "2026-12-03"
MAIN, SMALL = b"main program " * 40000, b"small program " * 700


class Release:
    """Serves a folder like a release: a redirect to the file, which answers closed ranges unless told not to."""

    def __init__(self, files):
        self.files, self.ranges, self.whole, self.partial = files, True, [], 0
        release = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                name = self.path.rsplit("/", 1)[-1]
                if "/releases/" in self.path:
                    self.send_response(302)
                    self.send_header("Location", "/assets/" + name)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                data = release.files.get(name)
                if data is None:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                wanted = re.fullmatch(r"bytes=(\d+)-(\d+)", self.headers.get("Range", ""))
                if wanted and release.ranges:
                    start, end = int(wanted.group(1)), min(int(wanted.group(2)), len(data) - 1)
                    body = data[start:end + 1]
                    release.partial += 1
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
                else:
                    body = data
                    release.whole.append(name)
                    self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.origin = f"http://127.0.0.1:{self.server.server_address[1]}"


def bundle(entries):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return data.getvalue()


def sha(data):
    return hashlib.sha256(data).hexdigest()


class FetchTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.client = self.root / "client"
        (self.client / "recomp/meta").mkdir(parents=True)
        self.known({"FFXiMain.dll": sha(MAIN), "FFXi.dll": sha(SMALL)})
        filler = {f"ffxi/ROM/0/{n}.DAT": bytes([n]) * 300000 for n in range(12)}
        self.zip = bundle({**filler, "ffxi/FFXiMain.dll": MAIN, "ffxi/FFXi.dll": SMALL})
        self.manifest = {"format": 1, "tag": "game-test", "game_build": [2026, 12, 3],
                         "bundles": [{"name": "gamefiles-01.zip", "size": len(self.zip), "sha256": sha(self.zip)}],
                         "files": [{"path": "ffxi/FFXiMain.dll", "size": len(MAIN), "sha256": sha(MAIN),
                                    "bundle": "gamefiles-01.zip"},
                                   {"path": "ffxi/FFXi.dll", "size": len(SMALL), "sha256": sha(SMALL),
                                    "bundle": "gamefiles-01.zip"}]}
        self.release = Release({"gamefiles-01.zip": self.zip})
        self.addCleanup(self.release.server.server_close)       # (run after shutdown: the last added runs first)
        self.addCleanup(self.release.server.shutdown)
        self.publish()

    def known(self, hashes, build=BUILD):
        (self.client / "recomp/meta/builds.json").write_text(json.dumps(
            {"builds": {build: {name: {"sha256": value} for name, value in hashes.items()}}}))

    def publish(self):
        self.release.files["gamefiles.json"] = json.dumps(self.manifest).encode()

    def fetch(self, build=BUILD):
        return fetcher.fetch(self.client, self.root / "out", build, origin=self.release.origin, log=lambda *_a: None)

    def test_two_files_by_ranges(self):
        folder = self.fetch()
        self.assertEqual(folder, self.root / "out" / BUILD)
        self.assertEqual((folder / "FFXiMain.dll").read_bytes(), MAIN)
        self.assertEqual((folder / "FFXi.dll").read_bytes(), SMALL)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["FFXi.dll", "FFXiMain.dll"])
        self.assertEqual(self.release.whole, ["gamefiles.json"])       # the bundle itself never came down whole
        self.assertLessEqual(self.release.partial, 6)

    def test_a_server_without_ranges(self):
        self.release.ranges = False
        folder = self.fetch()
        self.assertEqual((folder / "FFXiMain.dll").read_bytes(), MAIN)
        self.assertEqual(self.release.whole.count("gamefiles-01.zip"), 2)   # asked once for a range, then whole

    def test_refuses_another_game(self):
        self.known({"FFXiMain.dll": "0" * 64, "FFXi.dll": sha(SMALL)})
        with self.assertRaisesRegex(ValueError, "not the 2026-12-03 build the client translates"):
            self.fetch()
        self.known({"FFXiMain.dll": sha(MAIN), "FFXi.dll": sha(SMALL)})
        with self.assertRaisesRegex(ValueError, "does not know the game build"):
            self.fetch("2027-01-10")
        self.manifest["game_build"] = [2026, 11, 2]
        self.publish()
        with self.assertRaisesRegex(ValueError, "is for the build 2026-11-02"):
            self.fetch()
        self.assertFalse((self.root / "out" / BUILD / "FFXiMain.dll").exists())

    def test_refuses_a_bundle_that_is_not_the_listed_one(self):
        self.release.files["gamefiles-01.zip"] = bundle({"ffxi/FFXiMain.dll": MAIN + b"!", "ffxi/FFXi.dll": SMALL})
        with self.assertRaisesRegex(ValueError, "not the listed file"):
            self.fetch()
        self.assertFalse((self.root / "out" / BUILD / "FFXiMain.dll").exists())

    def test_refuses_a_list_it_cannot_trust(self):
        for change in (dict(format=2), dict(tag="../x"), dict(files=[]),
                       dict(bundles=[{"name": "../gamefiles-01.zip", "size": 1, "sha256": "0" * 64}])):
            with self.subTest(change=change):
                before = dict(self.manifest)
                self.manifest.update(change)
                self.publish()
                with self.assertRaises((ValueError, KeyError)):
                    self.fetch()
                self.manifest = before
                self.publish()


if __name__ == "__main__":
    unittest.main()
