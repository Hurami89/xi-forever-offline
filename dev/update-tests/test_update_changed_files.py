"""Updates that download only the files that changed (launcher_update._stage_changed, 2026-12-19): the release zip's
list of files is read in parts, only the changed files come down, each checked against files-sha256.json, and anything
that does not work falls back to the whole zip before a file was changed. No network.
Run: python dev/update-tests/test_update_changed_files.py"""
import hashlib
import io
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
import zipfile

os.environ.setdefault("XIFO_TEST_PLATFORM", "windows")
KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import launcher_update as up  # noqa: E402

TOP = "XI Forever Offline/"
NAME = "xi-forever-offline-v0.9.1-win64.zip"
NOISE = random.Random(7).randbytes(3 << 20)      # does not compress: the big unchanged part of the zip


def make_zip(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for rel, data in files.items():
            archive.writestr(TOP + rel, data)
    return buffer.getvalue()


def file_sums(files):
    return {rel: hashlib.sha256(data).hexdigest() for rel, data in files.items()}


class ChangedOnly(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.kit = os.path.join(self.tmp, "kit")
        self.old = {"VERSION.txt": b"XI: Forever Offline v0.9.0\n", "same.txt": b"unchanged " * 50,
                    "songs/big.mp3": NOISE, "changed.py": b"print('old')\n", "settings/network.lua": b"old network\n"}
        self.new = dict(self.old, **{"VERSION.txt": b"XI: Forever Offline v0.9.1\n", "changed.py": b"print('new')\n",
                                     "new/folder/added.lua": b"-- new file\n", "settings/network.lua": b"new network\n"})
        for rel, data in self.old.items():
            path = os.path.join(self.kit, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as handle:
                handle.write(data)
        self.use(self.new)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def use(self, files, sums=None, listed=True, name=NAME):
        """The stand-in GitHub release: the zip (in parts) and its files-sha256.json."""
        self.zip = make_zip(files)
        self.asked = []
        self.sums = {"zip": name, "files": sums if sums is not None else file_sums(files)}
        assets = [{"name": name, "browser_download_url": "u/zip", "size": len(self.zip)},
                  {"name": "SHA256SUMS.txt", "browser_download_url": "u/SHA256SUMS.txt"}]
        if listed:
            assets.append({"name": up.FILE_SUMS, "browser_download_url": "u/sums"})
        self.release = {"tag_name": "v0.9.1", "assets": assets}

        def fetch(url, timeout=60):
            if url == "u/sums":
                return json.dumps(self.sums).encode()
            if url == "u/zip":
                self.whole = True
                return self.zip
            if url == "u/SHA256SUMS.txt":
                return f"{hashlib.sha256(self.zip).hexdigest()}  {name}\n".encode()
            raise KeyError(url)

        def ranges(start, end):
            self.asked.append((start, end))
            return self.zip[start:end]

        fetch.ranges = ranges
        self.fetch = fetch
        self.whole = False

    def staging_left(self):
        folder = os.path.join(self.kit, "downloads", "updates")
        return [n for n in os.listdir(folder) if n.startswith("changed-")] if os.path.isdir(folder) else []

    def read(self, rel):
        with open(os.path.join(self.kit, *rel.split("/")), "rb") as handle:
            return handle.read()

    def stage(self, **options):
        lines = []
        staged = up._stage_changed(self.release, up.KIT_ASSET, self.kit, self.kit, self.fetch, log=lines.append, **options)
        return staged, lines

    def test_only_the_changed_files_come_down(self):
        staged, lines = self.stage(keep=("settings/network.lua",))
        self.assertIsNotNone(staged, lines)
        self.assertEqual(sorted(rest for rest, _ in staged.files), ["VERSION.txt", "changed.py", "new/folder/added.lua"])
        self.assertEqual(staged.names, set(self.new))                         # the whole release, for remove_stale
        received = sum(end - start for start, end in self.asked)
        self.assertLess(received, len(NOISE) // 4, "the big unchanged song was downloaded")
        self.assertTrue(any("only what changed: 3 of 6 files" in line for line in lines), lines)
        self.assertEqual(self.read("changed.py"), self.old["changed.py"])     # nothing placed before place()
        placed = []
        staged.place(self.kit, log=placed.append)
        for rel in ("VERSION.txt", "changed.py", "new/folder/added.lua", "same.txt", "songs/big.mp3"):
            self.assertEqual(self.read(rel), self.new[rel], rel)
        self.assertEqual(self.read("settings/network.lua"), self.old["settings/network.lua"])   # kept
        self.assertFalse(os.path.exists(staged.folder))                       # the staging folder is gone
        self.assertTrue(any("3 files updated, 2 already up to date" in line for line in placed), placed)

    def test_a_file_that_does_not_match_the_list_changes_nothing(self):
        bad = file_sums(self.new)
        bad["changed.py"] = "0" * 64
        self.use(self.new, sums=bad)
        staged, lines = self.stage()
        self.assertIsNone(staged)
        self.assertTrue(any("did not work" in line and "changed.py" in line for line in lines), lines)
        self.assertEqual(self.read("changed.py"), self.old["changed.py"])
        self.assertEqual(self.staging_left(), [])

    def test_whole_zip_when_it_cannot_be_done(self):
        self.use(self.new, listed=False)                                      # a release before files-sha256.json
        self.assertIsNone(self.stage()[0])
        self.assertEqual(self.asked, [])
        version = os.path.join(self.kit, "VERSION.txt")
        os.rename(version, version + ".away")                                  # a first install
        self.use(self.new)
        self.assertIsNone(self.stage()[0])
        self.assertEqual(self.asked, [])
        os.rename(version + ".away", version)
        cases = (
            ({rel: data + b"!" for rel, data in self.new.items()}, None, "Most of the update changed"),
            (self.new, {k: v for k, v in file_sums(self.new).items() if k != "changed.py"}, "do not agree"),
            (self.new, dict(file_sums(self.new), **{"extra.txt": "0" * 64}), "do not agree"),
        )
        for files, sums, said in cases:
            with self.subTest(said=said):
                self.use(files, sums=sums)
                staged, lines = self.stage()
                self.assertIsNone(staged)
                self.assertTrue(any(said in line for line in lines), lines)
                self.assertEqual(self.read("changed.py"), self.old["changed.py"])

    def test_a_damaged_part_falls_back_before_anything_changed(self):
        honest = self.fetch.ranges
        info = zipfile.ZipFile(io.BytesIO(self.zip)).getinfo(TOP + "changed.py")
        bad = info.header_offset + 30 + len(info.filename) + 2                 # inside changed.py's packed data

        def damaged(start, end):
            data = bytearray(honest(start, end))
            if start <= bad < end:
                data[bad - start] ^= 0xFF
            return bytes(data)
        self.fetch.ranges = damaged
        staged, lines = self.stage()
        self.assertIsNone(staged)
        self.assertTrue(any("did not work" in line for line in lines), lines)
        self.assertEqual(self.read("changed.py"), self.old["changed.py"])

    def test_a_dropped_connection_is_tried_again(self):
        import http.client
        import launcher_thirdparty as tp
        answers = [http.client.IncompleteRead(b"half"), None]

        class Answer:
            status = 206

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def geturl(self):
                return "signed"

            def read(self):
                return b"0123456789"

        def opened(url, timeout, headers):
            self.assertEqual(headers, {"Range": "bytes=0-9"})
            problem = answers.pop(0)
            if problem:
                raise problem
            return Answer()
        saved, sleep = tp._open_url, up.time.sleep
        tp._open_url, up.time.sleep = opened, lambda s: None
        try:
            self.assertEqual(up._Remote("u/zip").get(0, 10), b"0123456789")
        finally:
            tp._open_url, up.time.sleep = saved, sleep

    def test_staging_folders_left_by_a_stopped_update_go(self):
        updates = os.path.join(self.kit, "downloads", "updates")
        for left in ("changed-launcher-v0.8.0", "changed-server-v0.8.0"):
            os.makedirs(os.path.join(updates, left, "x"))
        staged, lines = self.stage()
        self.assertEqual(os.path.basename(staged.folder), "changed-launcher-v0.9.1")
        self.assertFalse(os.path.exists(os.path.join(updates, "changed-launcher-v0.8.0")))
        self.assertTrue(os.path.exists(os.path.join(updates, "changed-server-v0.8.0")))   # the other kind's own
        up.prune_updates(self.kit, log=lambda _l: None)                        # and a whole download clears the rest
        self.assertFalse(os.path.exists(os.path.join(updates, "changed-server-v0.8.0")))

    def test_a_site_that_sends_whole_files_falls_back(self):
        def whole(start, end):
            raise up._NoRanges("the download site sends whole files only")
        self.fetch.ranges = whole
        staged, lines = self.stage()
        self.assertIsNone(staged)
        self.assertTrue(any("downloading the whole update instead" in line for line in lines), lines)

    def test_a_stand_in_fetch_without_parts_takes_the_whole_zip(self):
        del self.fetch.ranges
        self.assertIsNone(self.stage()[0])

    def test_kit_update_end_to_end(self):
        lines = []
        self.assertTrue(up.update_kit(self.kit, self.release, self.fetch, log=lines.append))
        self.assertFalse(self.whole, "the whole zip was downloaded")
        self.assertEqual(self.read("changed.py"), self.new["changed.py"])
        self.assertEqual(self.read("settings/network.lua"), self.new["settings/network.lua"])   # the kit keeps nothing
        # and without the list, the same update takes the whole zip as before
        self.use(dict(self.new, **{"changed.py": b"print('newer')\n"}), listed=False)
        self.assertTrue(up.update_kit(self.kit, self.release, self.fetch, log=lines.append))
        self.assertTrue(self.whole)
        self.assertEqual(self.read("changed.py"), b"print('newer')\n")

    def test_server_update_saves_the_database_before_placing(self):
        order = []
        server_zip = "xi-forever-offline-server-v0.9.1-win64.zip"
        self.use(self.new, name=server_zip)
        saved = up._save_database_first, up.update_database
        try:
            def save(kit, cfg, server, release, log, run):
                order.append(("save", self.read("changed.py")))
                return "dump.sql"
            up._save_database_first = save
            up.update_database = lambda *a, **k: order.append(("database", self.read("changed.py")))
            lines = []
            up.update_server(self.kit, {"server_dir": self.kit}, self.release, self.fetch, log=lines.append)
            self.assertEqual(order, [("save", self.old["changed.py"]), ("database", self.new["changed.py"])])
            self.assertEqual(self.read("settings/network.lua"), self.old["settings/network.lua"])   # the server keeps it
            self.assertFalse(self.whole)
            # a database that cannot be saved: nothing is changed, the staged files go
            self.use(dict(self.new, **{"changed.py": b"print('newer')\n"}), name=server_zip)

            def refuse(*args):
                raise RuntimeError("Could not save the database, so nothing was changed")
            up._save_database_first = refuse
            with self.assertRaises(RuntimeError):
                up.update_server(self.kit, {"server_dir": self.kit}, self.release, self.fetch, log=lines.append)
            self.assertEqual(self.read("changed.py"), self.new["changed.py"])
            self.assertEqual(self.staging_left(), [])
        finally:
            up._save_database_first, up.update_database = saved

    def test_files_close_together_come_in_one_request(self):
        many = dict(self.old, **{f"scripts/s{i}.lua": b"-- %d\n" % i for i in range(40)})
        for rel, data in many.items():
            path = os.path.join(self.kit, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as handle:
                handle.write(data)
        self.use(dict(many, **{f"scripts/s{i}.lua": b"-- changed %d\n" % i for i in range(40)}))
        staged, lines = self.stage()
        self.assertEqual(len(staged.files), 40)
        self.assertLessEqual(len(self.asked), 4, self.asked)                  # the end record, the list, one for the files
        staged.discard()

    # (review 2026-12-19) the parts the first tests did not reach

    def test_a_long_list_of_files_is_read_in_two_parts(self):
        # the real releases: the zip's list of files does not fit in the part read from its end
        many = dict(self.old, **{f"navmeshes/{'zone_' * 8}{i:04d}.nav": b"mesh %d" % i for i in range(1500)})
        for rel, data in many.items():
            path = os.path.join(self.kit, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as handle:
                handle.write(data)
        self.use(dict(many, **{"changed.py": b"print('new')\n", "VERSION.txt": b"XI: Forever Offline v0.9.1\n"}))
        staged, lines = self.stage()
        self.assertIsNotNone(staged, lines)
        self.assertGreater(self.asked[0][0] - self.asked[1][0], 0, "the list came in a second request")
        self.assertEqual(sorted(rest for rest, _ in staged.files), ["VERSION.txt", "changed.py"])
        staged.discard()

    def test_the_running_launcher_is_kept_when_its_new_file_is_gone(self):
        exe = os.path.join(self.kit, "XI Forever Offline.exe")
        with open(exe, "wb") as handle:
            handle.write(b"old launcher")
        self.use(dict(self.new, **{"XI Forever Offline.exe": b"new launcher"}))
        staged, lines = self.stage()
        staged.place(self.kit, log=lambda _l: None, running_exe=exe)
        self.assertEqual(self.read("XI Forever Offline.exe"), b"new launcher")
        self.assertEqual(self.read("XI Forever Offline.old.exe"), b"old launcher")       # renamed aside, as _unpack does
        # a virus scanner took the staged launcher away: the running one stays where it is
        os.remove(os.path.join(self.kit, "XI Forever Offline.old.exe"))
        with open(exe, "wb") as handle:
            handle.write(b"old launcher")
        self.use(dict(self.new, **{"XI Forever Offline.exe": b"newer launcher"}))
        staged, lines = self.stage()
        for rest, path in staged.files:
            if rest == "XI Forever Offline.exe":
                os.remove(path)
        with self.assertRaises(OSError):
            staged.place(self.kit, log=lambda _l: None, running_exe=exe)
        self.assertEqual(self.read("XI Forever Offline.exe"), b"old launcher")
        self.assertEqual(self.staging_left(), [])

    def test_files_sha256_json_from_the_packaging_scripts(self):
        import package_kit
        import package_server
        zip_path = os.path.join(self.tmp, NAME)
        with open(zip_path, "wb") as handle:
            handle.write(self.zip)
        made = []
        for module in (package_kit, package_server):
            folder = os.path.join(self.tmp, module.__name__)
            os.makedirs(folder)
            with open(module.write_file_sums(zip_path, folder), "rb") as handle:
                made.append(handle.read())
        self.assertEqual(made[0], made[1])
        self.sums = json.loads(made[0])
        staged, lines = self.stage()
        self.assertIsNotNone(staged, lines)
        staged.discard()

    def test_server_update_moves_away_files_the_release_no_longer_has(self):
        server_zip = "xi-forever-offline-server-v0.9.1-win64.zip"
        left = os.path.join(self.kit, "scripts", "enum", "gone.lua")
        os.makedirs(os.path.dirname(left))
        with open(left, "w") as handle:
            handle.write("-- an older release had it")
        self.use(self.new, name=server_zip)
        saved = up._save_database_first, up.update_database
        try:
            up._save_database_first = lambda *a: "dump.sql"
            up.update_database = lambda *a, **k: None
            up.update_server(self.kit, {"server_dir": self.kit}, self.release, self.fetch, log=lambda _l: None)
        finally:
            up._save_database_first, up.update_database = saved
        self.assertFalse(os.path.exists(left))
        self.assertTrue(os.path.exists(os.path.join(self.kit, "backups", "removed-files", "scripts", "enum", "gone.lua")))

    def test_old_whole_downloads_go_after_a_changed_files_update(self):
        updates = os.path.join(self.kit, "downloads", "updates")
        os.makedirs(updates)
        for name in ("xi-forever-offline-v0.9.0-win64.zip", "xi-forever-offline-server-v0.9.0-win64.zip"):
            with open(os.path.join(updates, name), "wb") as handle:
                handle.write(b"x" * 10)
        self.assertTrue(up.update_kit(self.kit, self.release, self.fetch, log=lambda _l: None))
        self.assertEqual(sorted(os.listdir(updates)), ["xi-forever-offline-server-v0.9.0-win64.zip"])   # the server's stays

    def test_an_expired_signed_link_and_a_whole_file_answer(self):
        import urllib.error
        import launcher_thirdparty as tp
        calls = []

        class Answer:
            def __init__(self, status):
                self.status = status

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def geturl(self):
                return "signed"

            def read(self):
                return b"0123456789"

        def opened(url, timeout, headers):
            calls.append(url)
            if url == "signed" and len(calls) == 2:
                raise urllib.error.HTTPError(url, 403, "expired", {}, None)
            return Answer(206)
        saved = tp._open_url
        tp._open_url = opened
        try:
            remote = up._Remote("u/zip")
            remote.get(0, 10)                                     # takes the signed link
            self.assertEqual(remote.get(0, 10), b"0123456789")   # it expired: a fresh one from the release link
            self.assertEqual(calls, ["u/zip", "signed", "u/zip"])
            tp._open_url = lambda url, timeout, headers: Answer(200)
            with self.assertRaises(up._NoRanges):
                up._Remote("u/zip").get(0, 10)
        finally:
            tp._open_url = saved


if __name__ == "__main__":
    unittest.main()
