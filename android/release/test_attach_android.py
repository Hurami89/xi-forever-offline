"""Simulate the publisher, including delayed, partial and conflicting releases."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from attach_android import attach
from package_android import PREFIX, SUMS, digest, package
from test_package_android import fixture


class Publisher:
    def __init__(self, root):
        self.tag, self.repo, self.commit = "v0.5.8", "Hurami89/xi-forever-offline", "a" * 40
        self.annotated = True
        package(fixture(root), self.repo, self.commit, root / "android-out")
        self.files = root / "android-out"
        self.env = {"GITHUB_EVENT_NAME": "push", "GITHUB_REF_NAME": self.tag, "GITHUB_SHA": self.commit,
                    "GITHUB_REF": f"refs/tags/{self.tag}", "GITHUB_REPOSITORY": self.repo,
                    "CHECKSUM": digest((self.files / SUMS).read_bytes()), "XIFO_ANDROID_RELEASES": "true"}
        self.names = [f"{PREFIX}-{self.tag}.apk", f"{PREFIX}.apk", SUMS, f"{PREFIX}.json"]
        self.assets = [{"name": "xi-forever-offline-v0.5.8-win64.zip", "state": "uploaded", "size": 500}]
        self.release = {"id": 123, "draft": False, "tag_name": self.tag, "assets": self.assets}
        self.uploads = []
        self.interrupt = None
        self.delay = 0

    def asset(self, name):
        data = (self.files / name).read_bytes()
        return {"name": name, "size": len(data), "state": "uploaded", "digest": "sha256:" + digest(data)}

    def gh(self, *args):
        if args == ("api", f"repos/{self.repo}/releases/tags/{self.tag}"):
            if self.delay:
                self.delay -= 1
                raise subprocess.CalledProcessError(1, "gh")
            return json.dumps(self.release)
        if args == ("api", f"repos/{self.repo}/git/ref/tags/{self.tag}"):
            if self.annotated:
                return json.dumps({"object": {"type": "tag", "sha": "b" * 40}})
            return json.dumps({"object": {"type": "commit", "sha": self.commit}})
        if self.annotated and args == ("api", f"repos/{self.repo}/git/tags/" + "b" * 40):
            return json.dumps({"object": {"type": "commit", "sha": self.commit}})
        if args[:5] == ("release", "download", self.tag, "--repo", self.repo):
            assert args[5:] == ("-p", args[6], "-O", "-")
            return (self.files / args[6]).read_bytes()
        if len(args) != 6 or args[:5] != ("release", "upload", self.tag, "--repo", self.repo):
            raise AssertionError(f"Unexpected GitHub operation {args!r}")
        path = Path(args[-1])
        name, _, label = path.name.partition("#")
        assert path.parent == self.files and name in self.names
        assert not name.endswith(".apk") or "Android TEST" in label
        assert all(a["name"] != name for a in self.assets)
        if name == self.interrupt:
            raise subprocess.CalledProcessError(1, "gh")
        self.uploads.append(name)
        self.assets.append(self.asset(name))

    def run(self, attempts=1, wait=None, **changes):
        attach(self.files, {**self.env, **changes}, run=self.gh, wait=wait, attempts=attempts)


class AttachTest(unittest.TestCase):
    def publisher(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return Publisher(Path(folder.name))

    def test_waits_then_attaches_once(self):
        for annotated in (True, False):
            with self.subTest(annotated=annotated):
                p = self.publisher()
                p.annotated = annotated
                p.delay = 2
                p.release["prerelease"] = True
                waits = []
                p.run(attempts=3, wait=waits.append)
                self.assertEqual(waits, [30, 30])
                self.assertEqual(p.uploads, p.names)
                p.assets[1].pop("digest")
                p.run()
                self.assertEqual(p.uploads, p.names)

    def test_only_enabled_tag_push_may_attach(self):
        p = self.publisher()
        for changes in ({"GITHUB_EVENT_NAME": "workflow_dispatch"}, {"GITHUB_REF": "refs/heads/v0.5.8"},
                        {"GITHUB_REF_NAME": "v0.5.9"}, {"XIFO_ANDROID_RELEASES": "false"},
                        {"XIFO_ANDROID_RELEASES": ""},
                        {"GITHUB_REPOSITORY": "Fork/xi-forever-offline"}, {"CHECKSUM": "0" * 64},
                        {"GITHUB_SHA": "e" * 40}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                p.run(**changes)
        (p.files / p.names[1]).write_bytes(b"a different app")
        with self.assertRaises(ValueError):
            p.run()
        self.assertFalse(p.uploads)

    def test_no_upload_until_the_launcher_release_is_public(self):
        p = self.publisher()
        for field, value in (("draft", True), ("tag_name", "v0.5.7"), ("assets", [])):
            before = p.release[field]
            p.release[field] = value
            with self.assertRaises(TimeoutError):
                p.run()
            p.release[field] = before
        for field, value in (("name", "XIFO.apk"), ("state", "starter"), ("size", 0)):
            before = p.assets[0][field]
            p.assets[0][field] = value
            with self.assertRaises(TimeoutError):
                p.run()
            p.assets[0][field] = before
        p.release["immutable"] = True
        with self.assertRaises(ValueError):
            p.run()
        p.release["immutable"] = False
        p.commit = "c" * 40
        with self.assertRaises(ValueError):
            p.run()
        self.assertFalse(p.uploads)

    def test_check_conflicts_before_uploading(self):
        p = self.publisher()
        p.assets.append(p.asset(p.names[-1]))
        p.assets[-1]["state"] = "starter"
        with self.assertRaises(ValueError):
            p.run()
        p.assets[-1].update(state="uploaded", digest="sha256:wrong")
        with self.assertRaises(ValueError):
            p.run()
        self.assertFalse(p.uploads)

    def test_interruption_and_resume(self):
        p = self.publisher()
        p.interrupt = SUMS
        with self.assertRaises(subprocess.CalledProcessError):
            p.run()
        self.assertEqual(p.uploads, p.names[:2])
        p.interrupt = None
        p.run(XIFO_ANDROID_RELEASES="True")
        self.assertEqual(p.uploads, p.names)

    def test_moved_tag_during_upload_stops_the_manifest(self):
        p = self.publisher()
        original = p.gh

        def change(*args):
            result = original(*args)
            if p.uploads:
                p.commit = "f" * 40
            return result

        p.gh = change
        with self.assertRaises(ValueError):
            p.run()
        self.assertEqual(p.uploads, p.names[:1])


if __name__ == "__main__":
    unittest.main()
