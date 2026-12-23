"""The 3DS app's question which release the Hub runs (2026-12-22): answered over TLS without a key, and only by the Hub.
Needs no database, but the openssl program. Run: python test_handheld_version.py"""
import http.client, json, os, shutil, socket, ssl, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import launcher_coop as co


class Gateway:
    """Stands in for the private 3DS service: every other route is its own."""
    def __init__(self):
        self.asked = []

    def handle(self, handler):
        self.asked.append(handler.path)
        handler.rfile.read(int(handler.headers["Content-Length"]))
        handler.send_response(418)
        handler.send_header("Content-Length", "0")
        handler.end_headers()


class Version(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)
        try:
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "30", "-subj", "/CN=xi",
                            "-keyout", os.path.join(self.folder, "login.key"), "-out", os.path.join(self.folder, "login.cert")],
                           check=True, capture_output=True, timeout=120)
        except Exception as e:
            self.skipTest(f"no openssl to make a test certificate ({e})")
        with open(os.path.join(self.folder, "VERSION.txt"), "w", encoding="utf-8") as out:
            out.write("XI Forever Offline v0.5.7\n")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        self.host = co.Host({"server_dir": self.folder}, self.folder,
                            {"open": True, "address": "127.0.0.1", "port": port, "mode": "direct"}, log=lambda _text: None,
                            connect=lambda: None)
        self.host.sweep = lambda: None
        self.host.announcer = object()
        self.host.start()
        self.addCleanup(self.host.stop)
        self.port = port

    def ask(self, path="/3ds/v1/version", body="{}", secure=True):
        if secure:
            plain = ssl.create_default_context()
            plain.check_hostname, plain.verify_mode = False, ssl.CERT_NONE
            wire = http.client.HTTPSConnection("127.0.0.1", self.port, timeout=10, context=plain)
        else:
            wire = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            wire.request("POST", path, body, {"Content-Type": "application/json"})
            answer = wire.getresponse()
            return answer.status, answer.read()
        except ConnectionError:               # refused before the question was read
            return 403, b""
        finally:
            wire.close()

    def test_the_hub_says_its_release(self):
        self.host.handheld = Gateway()
        status, body = self.ask()
        self.assertEqual((status, json.loads(body)), (200, {"ok": True, "kit": "v0.5.7"}))
        self.assertEqual(self.host.handheld.asked, [])

    def test_everything_else_stays_with_the_3ds_service(self):
        self.host.handheld = Gateway()
        for path in ("/3ds/v1/resident/list", "/3ds/v1/versions", "/3ds/v1/version/"):
            self.assertEqual(self.ask(path)[0], 418)
        self.assertEqual(len(self.host.handheld.asked), 3)

    def test_only_the_hub_answers_and_only_over_tls(self):
        self.assertEqual(self.ask()[0], 403)
        self.host.handheld = Gateway()
        self.assertEqual(self.ask(secure=False)[0], 403)
        self.assertEqual(self.ask(body="x" * 65)[0], 403)


if __name__ == "__main__":
    unittest.main()
