"""Stand-in tests for launcher_publish.py: no GitHub, no git pushes. Run: python test_publish.py"""
import os, sys, tempfile, unittest
KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import launcher_publish as lp


class Done:
    def __init__(self, out="", code=0):
        self.stdout, self.returncode, self.stderr = out, code, ""


class PublishTests(unittest.TestCase):
    def test_next_version(self):
        self.assertEqual(lp.next_version("v0.1.9"), "v0.1.10")
        self.assertEqual(lp.next_version(None), "v0.0.1")

    def test_release_is_draft_until_every_file_is_up(self):
        calls = []

        def opener(method, url, token, data=None, body=None, content_type=None, length=None):
            calls.append((method, url.split("/repos/")[1], (data or {}).get("draft")))
            return {"id": 7}
        tmp = tempfile.mkdtemp()
        files = []
        for name in ("XI Forever Offline.zip", "SHA256SUMS.txt"):
            path = os.path.join(tmp, name); open(path, "wb").write(b"x"); files.append(path)
        lp.make_release("me/repo", "v1.0.0", "t", "n", True, files, "tok", log=lambda m: None, opener=opener)
        self.assertEqual(calls[0], ("POST", "me/repo/releases", True))
        self.assertIn("assets?name=XI.Forever.Offline.zip", calls[1][1])      # spaces become dots, like GitHub's own uploads
        self.assertEqual(calls[-1], ("PATCH", "me/repo/releases/7", False))

    def test_release_uploads_each_files_sha256_json(self):
        # (2026-12-19) every file's SHA-256 goes up with each release, when package_*.py made it
        kit = tempfile.mkdtemp()
        dist = os.path.join(kit, "dist")
        os.makedirs(os.path.join(dist, "kit"))
        for folder in (dist, os.path.join(dist, "kit")):
            open(os.path.join(folder, "files-sha256.json"), "w").write("{}")
        sent = {}
        saved = lp.make_release, lp.prune_dist
        lp.make_release = lambda repo, tag, title, notes, pre, files, token, log=None: sent.setdefault(repo, files)
        lp.prune_dist = lambda *a, **k: None
        try:
            lp.publish(kit, kit, "v1.0.0", "n", False, log=lambda m: None, token="tok", steps=["release"])
        finally:
            lp.make_release, lp.prune_dist = saved
        self.assertIn(os.path.join(dist, "files-sha256.json"), sent[lp.SERVER_REPO])
        self.assertIn(os.path.join(dist, "kit", "files-sha256.json"), sent[lp.KIT_REPO])

    def test_token_from_git(self):
        run = lambda cmd, **kw: Done("protocol=https\nhost=github.com\nusername=Hurami89\npassword=gho_abc\n")
        self.assertEqual(lp.github_token(run), "gho_abc")
        with self.assertRaises(RuntimeError):
            lp.github_token(lambda cmd, **kw: Done("", 1))


if __name__ == "__main__":
    unittest.main(verbosity=1)
