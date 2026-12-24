"""Self-contained tests: a stand-in for Ashita's archive, served from this machine. Nothing real is contacted."""
import http.server
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

import check_ashita
from check_ashita import apply

REF = "0123456789abcdef0123456789abcdef01234567"
FILES = {"addons/libs/common.lua": b"return {}\n", "addons/fps/fps.lua": b"addon.name = 'fps'\n",
         "config/ashita/ashita.offsets.ini": b"[target.target]\n", "LICENSE.md": b"GPL v3\n",
         "Ashita.dll": b"MZ", "addons/libs/socket/ssl.dll": b"MZ", "plugins/Addons.dll": b"MZ", "README.md": b"Ashita\n"}


def archive(path, files=FILES, top=f"Ashita-v4beta-{REF}/"):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as packed:
        for rel, data in files.items():
            packed.writestr(top + rel, data)
    return path


class Host:
    """Serves what it is given at /<owner>/<repository>/zip/<commit>, the way codeload.github.com does."""

    def __init__(self):
        self.answers, self.asked = [], []
        host = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                host.asked.append((self.path, self.headers.get("User-Agent")))
                status, body = host.answers.pop(0) if len(host.answers) > 1 else host.answers[0]
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.origin = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class CheckTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.host = Host()
        self.addCleanup(self.host.close)
        self.zip = archive(self.root / "ashita.zip")
        self.digest, self.count = apply.ashita_digest(self.zip)
        self.pin = {"origin": self.host.origin, "repo": "AshitaXI/Ashita-v4beta", "ref": REF, "digest": self.digest,
                    "bytes": 1000}

    def test_the_archive_the_app_expects(self):
        self.assertEqual(self.count, 4)                      # no Windows program, plugin or read-me is counted
        self.host.answers = [(200, self.zip.read_bytes())]
        self.assertEqual(check_ashita.check(self.pin), (self.digest, 4, self.zip.stat().st_size))
        self.assertEqual(self.host.asked[0][0], f"/AshitaXI/Ashita-v4beta/zip/{REF}")
        self.assertEqual(check_ashita.address(apply.ASHITA),
                         f'https://codeload.github.com/AshitaXI/Ashita-v4beta/zip/{apply.ASHITA["ref"]}')
        # the same files packed another way add up to the same
        other = self.root / "other.zip"
        with zipfile.ZipFile(other, "w", zipfile.ZIP_STORED) as packed:
            for rel in reversed(list(FILES)):
                packed.writestr("Another-top-folder/" + rel, FILES[rel])
        self.assertEqual(check_ashita.check(self.pin, other)[:2], (self.digest, 4))

    def test_a_line_that_fails_is_tried_again(self):
        self.host.answers = [(503, b""), (200, b""), (200, self.zip.read_bytes())]
        self.assertEqual(check_ashita.check(self.pin, pause=0.01)[0], self.digest)
        self.assertEqual(len(self.host.asked), 3)
        self.host.asked.clear()
        self.host.answers = [(404, b"not found")]
        with self.assertRaisesRegex(ValueError, "could not be fetched"):
            check_ashita.check(self.pin, pause=0.01)
        self.assertEqual(len(self.host.asked), 4)

    def test_other_files_stop_the_build(self):
        for rel, data in (("addons/fps/fps.lua", b"changed"), ("addons/new/new.lua", b"new"), ("LICENSE.md", b"")):
            changed = archive(self.root / "changed.zip", dict(FILES, **{rel: data}))
            with self.subTest(rel=rel), self.assertRaisesRegex(ValueError, "add up to"):
                check_ashita.check(self.pin, changed)
        gone = dict(FILES)
        del gone["config/ashita/ashita.offsets.ini"]
        with self.assertRaisesRegex(ValueError, "add up to"):
            check_ashita.check(self.pin, archive(self.root / "gone.zip", gone))
        # what the app does not take may change freely
        free = dict(FILES, **{"Ashita.dll": b"another build", "plugins/New.dll": b"MZ", "docs/new.md": b"x"})
        self.assertEqual(check_ashita.check(self.pin, archive(self.root / "free.zip", free))[0], self.digest)
        # and something that is no archive is said to be none
        (self.root / "page.zip").write_bytes(b"<html>Not found</html>")
        with self.assertRaisesRegex(ValueError, "cannot be read"):
            check_ashita.check(self.pin, self.root / "page.zip")
        self.host.answers = [(200, b"<html>Not found</html>")]
        with self.assertRaisesRegex(ValueError, "cannot be read"):
            check_ashita.check(self.pin, pause=0.01)

    def test_the_real_pin_is_a_commit_and_a_count(self):
        pin = apply.ASHITA
        self.assertRegex(pin["ref"], "^[0-9a-f]{40}$")
        self.assertRegex(pin["digest"], "^[0-9a-f]{64}$")
        self.assertNotEqual(pin["digest"], "0" * 64)
        self.assertEqual(pin["origin"], "https://codeload.github.com")
        self.assertEqual(apply.settings({})["ashita"], pin)


if __name__ == "__main__":
    unittest.main()
