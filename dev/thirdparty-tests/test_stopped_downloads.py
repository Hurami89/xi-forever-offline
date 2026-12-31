"""A download that stops before the whole file has arrived is a stopped download, not a wrong file
(2026-12-24, Angus C: "mariadb-11.4.14-winx64.zip does not match"). Run python -B dev/thirdparty-tests/test_stopped_downloads.py."""
import hashlib
import http.client
import io
import os
import shutil
import sys
import tarfile
import tempfile
import unittest
import urllib.error
from unittest import mock

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, KIT)
import launcher_thirdparty as tp
import launcher_update as up


class Answer:
    """An open connection: `data` is what arrives, `length` what the server promised (None: it did not say),
    `breaks` an exception raised once the data has been handed over."""
    def __init__(self, data, length="same", status=200, breaks=None):
        self.buf, self.status, self.breaks = io.BytesIO(data), status, breaks
        self.headers = {} if length is None else {"Content-Length": str(len(data) if length == "same" else length)}

    def read(self, size=None):
        data = self.buf.read() if size is None else self.buf.read(size)
        if not data and self.breaks is not None:
            problem, self.breaks = self.breaks, None
            raise problem
        return data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.path = os.path.join(self.folder, "file.zip")
        self.data = os.urandom(10000)
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.lines, self.asked = [], []
        self.answers = []
        real = tp._open_url

        def fake(url, timeout=60, headers=None):
            self.asked.append((headers or {}).get("Range"))
            answer = self.answers.pop(0)
            if isinstance(answer, BaseException):
                raise answer
            return answer
        tp._open_url = fake
        self.addCleanup(setattr, tp, "_open_url", real)
        patcher = mock.patch.object(tp.time, "sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def left(self):
        return sorted(os.listdir(self.folder))

    def rest(self, start, **options):
        answer = Answer(self.data[start:], status=206, **options)
        # Include the server's range even when its body is interrupted in transit.
        answer.headers["Content-Range"] = f"bytes {start}-{len(self.data) - 1}/{len(self.data)}"
        return answer


class StreamToFile(Base):
    def test_a_file_cut_short_is_a_stopped_download_not_a_wrong_file(self):
        self.answers = [Answer(self.data[:2000], length=10000)]
        with self.assertRaises(tp.StoppedEarly) as caught:
            tp.stream_to_file("u", self.path, self.sha, chunk=1000)
        self.assertIsInstance(caught.exception, OSError)
        self.assertIn("stopped early", str(caught.exception))
        self.assertNotIn("checksum", str(caught.exception))
        self.assertEqual(self.left(), [])                        # no file, no part

    def test_a_whole_file_is_checked_as_before(self):
        self.answers = [Answer(self.data)]
        self.assertEqual(tp.stream_to_file("u", self.path, self.sha, chunk=1000), self.sha)
        self.assertEqual(self.left(), ["file.zip"])
        with open(self.path, "rb") as handle:
            self.assertEqual(handle.read(), self.data)

    def test_a_whole_file_with_other_content_still_fails_its_checksum(self):
        self.answers = [Answer(b"x" * 10000)]
        with self.assertRaises(RuntimeError) as caught:
            tp.stream_to_file("u", self.path, self.sha, chunk=1000, mismatch="does not match")
        self.assertNotIsInstance(caught.exception, OSError)
        self.assertEqual(str(caught.exception), "does not match")
        self.assertEqual(self.left(), [])

    def test_a_server_that_gives_no_size_is_taken_as_before(self):
        for answer in (Answer(self.data[:2000], length=None), io.BytesIO(self.data[:2000])):
            with self.subTest(kind=type(answer).__name__):
                self.answers = [answer]
                tp.stream_to_file("u", self.path, chunk=1000)                 # nothing to compare with: accepted
                os.remove(self.path)
                self.answers = [Answer(self.data[:2000], length=None)]
                with self.assertRaises(RuntimeError):                         # and its checksum still guards it
                    tp.stream_to_file("u", self.path, self.sha, chunk=1000)

    def test_progress_still_gets_every_piece(self):
        seen = []
        self.answers = [Answer(self.data)]
        tp.stream_to_file("u", self.path, self.sha, chunk=4000, progress=seen.append)
        self.assertEqual(seen, [4000, 8000, 10000])

    def test_an_update_download_that_stops_early_gets_its_other_tries(self):
        self.assertTrue(up._worth_retrying(tp.StoppedEarly("the download stopped early")))
        self.assertFalse(up._worth_retrying(RuntimeError("does not match its published checksum")))


class DownloadFile(Base):
    def get(self, **options):
        return tp.download_file("u", self.path, log=self.lines.append, sha256=self.sha, chunk=1000, **options)

    def content(self, name="file.zip"):
        with open(os.path.join(self.folder, name), "rb") as handle:
            return handle.read()

    def test_a_download_that_stops_carries_on_from_where_it_was(self):
        self.answers = [Answer(self.data[:3000], length=10000), self.rest(3000)]
        self.assertEqual(self.get(), self.path)
        self.assertEqual(self.asked, [None, "bytes=3000-"])
        self.assertEqual(self.content(), self.data)
        self.assertEqual(self.left(), ["file.zip"])
        self.assertEqual([call.args[0] for call in self.sleep.call_args_list], [tp.RESUME_PAUSE])
        self.assertTrue(any("carrying on from there (2 of 4)" in line for line in self.lines), self.lines)

    def test_a_connection_that_breaks_while_reading_carries_on_too(self):
        for problem in (ConnectionResetError("reset"), TimeoutError("timed out"),
                        http.client.IncompleteRead(b"", 7000)):
            with self.subTest(problem=type(problem).__name__):
                if os.path.exists(self.path):
                    os.remove(self.path)
                self.asked.clear()
                self.answers = [Answer(self.data[:3000], length=10000, breaks=problem), self.rest(3000)]
                self.get()
                self.assertEqual(self.asked, [None, "bytes=3000-"])
                self.assertEqual(self.content(), self.data)

    def test_it_stops_asking_after_four_goes_and_keeps_what_arrived(self):
        self.answers = [Answer(self.data[:1000], length=10000), self.rest(1000, length=9000), self.rest(2000, length=8000),
                        self.rest(3000, length=7000)]
        for answer, upto in zip(self.answers[1:], (2000, 3000, 4000)):
            answer.buf = io.BytesIO(answer.buf.getvalue()[:1000])            # each connection brings 1000 bytes more
        with self.assertRaises(tp.StoppedEarly):
            self.get()
        self.assertEqual(self.asked, [None, "bytes=1000-", "bytes=2000-", "bytes=3000-"])
        self.assertEqual(self.left(), ["file.zip.part"])
        self.assertEqual(self.content("file.zip.part"), self.data[:4000])
        self.assertEqual(self.sleep.call_count, 3)
        self.asked.clear()                                                   # the next press carries on from the part
        self.answers = [self.rest(4000)]
        self.get()
        self.assertEqual(self.asked, ["bytes=4000-"])
        self.assertEqual(self.content(), self.data)

    def test_a_connection_that_brings_nothing_is_not_asked_again_and_again(self):
        empty = self.rest(3000, length=7000)
        empty.buf = io.BytesIO()  # valid range, then no bytes arrive
        self.answers = [Answer(self.data[:3000], length=10000), empty]
        with self.assertRaises(tp.StoppedEarly):
            self.get()
        self.assertEqual(self.asked, [None, "bytes=3000-"])
        self.assertEqual(self.content("file.zip.part"), self.data[:3000])

    def test_a_reader_error_that_is_not_an_os_error_comes_out_as_a_stopped_download(self):
        # (MariaDB's fallback to its archive server, and "by hand", catch OSError)
        self.answers = [Answer(b"", length=10000, breaks=http.client.IncompleteRead(b"", 10000))]
        with self.assertRaises(tp.StoppedEarly) as caught:
            self.get()
        self.assertIsInstance(caught.exception, OSError)
        self.assertIn("IncompleteRead", str(caught.exception))
        self.assertEqual(len(self.asked), 1)

    def test_a_server_that_starts_over_is_followed(self):
        self.answers = [Answer(self.data[:3000], length=10000), Answer(self.data)]      # 200, not 206: the whole file again
        self.get()
        self.assertEqual(self.asked, [None, "bytes=3000-"])
        self.assertEqual(self.content(), self.data)

    def test_a_part_left_by_an_earlier_run_is_carried_on(self):
        with open(self.path + ".part", "wb") as handle:
            handle.write(self.data[:6000])
        self.answers = [self.rest(6000)]
        self.get()
        self.assertEqual(self.asked, ["bytes=6000-"])
        self.assertEqual(self.content(), self.data)
        self.sleep.assert_not_called()

    def test_a_server_that_gives_no_size_is_taken_as_before(self):
        self.answers = [Answer(self.data, length=None)]
        self.get()
        self.assertEqual(self.content(), self.data)
        os.remove(self.path)
        self.answers = [Answer(self.data[:3000], length=None)]               # short, and nothing to tell it by
        with self.assertRaisesRegex(RuntimeError, "does not match its published checksum"):
            self.get()
        self.assertEqual(self.left(), [])

    def test_a_whole_wrong_file_is_still_deleted(self):
        self.answers = [Answer(b"x" * 10000)]
        with self.assertRaisesRegex(RuntimeError, "does not match its published checksum - deleted"):
            self.get()
        self.assertEqual(self.left(), [])
        self.assertEqual(len(self.asked), 1)

    def test_an_answer_from_the_server_and_a_first_request_that_fails_are_raised_at_once(self):
        for problem in (urllib.error.HTTPError("u", 404, "no", {}, None), urllib.error.URLError("no address"),
                        tp.RateLimited("GitHub is limiting this connection")):
            with self.subTest(problem=type(problem).__name__):
                self.asked.clear()
                self.answers = [problem, Answer(self.data)]
                with self.assertRaises(type(problem)):
                    self.get()
                self.assertEqual(len(self.asked), 1)
                self.sleep.assert_not_called()

    def test_a_file_already_there_is_not_asked_for(self):
        with open(self.path, "wb") as handle:
            handle.write(self.data)
        self.get()
        self.assertEqual(self.asked, [])

    def test_a_stand_in_fetch_is_used_as_before(self):
        self.assertEqual(self.get(fetch=lambda url, timeout=0: self.data), self.path)
        self.assertEqual(self.asked, [])
        self.assertEqual(self.content(), self.data)

    def test_progress_lines_count_the_part_that_was_there(self):
        self.answers = [Answer(self.data[:5000], length=10000), self.rest(5000)]
        self.get()
        said = [line.strip() for line in self.lines if "%" in line]
        self.assertEqual(said[0], "file.zip: 10% of 0 MB")
        self.assertEqual(said[-1], "file.zip: 100% of 0 MB")
        self.assertEqual(len(said), 10)                                      # 10% .. 100%, none twice


class ItemDownload(Base):
    """install()'s download of an add-on, a tool or the server files (400 MB)."""

    def setUp(self):
        super().setUp()
        self.item = {"id": "server", "name": "XI: Forever Offline server"}
        self.found = {"url": "u", "name": "server.zip", "sha256": self.sha}

    def get(self, fetch=tp._get):
        return tp._download_with_tries(self.item, self.folder, self.found, fetch, self.lines.append)

    def test_a_download_that_stops_is_started_again(self):
        self.answers = [Answer(self.data[:4000], length=10000), Answer(self.data)]
        path = self.get()
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), self.data)
        self.assertEqual(len(self.asked), 2)
        self.assertEqual(self.found["sha256_actual"], self.sha)
        self.assertEqual(len(self.lines), 1)
        self.assertRegex(self.lines[0], r"^XI: Forever Offline server: the download stopped \(the download stopped early: "
                                        r"0 of 0 MB arrived\); trying again \(2 of 3\)\.\.\.$")
        self.assertEqual(os.listdir(os.path.dirname(path)), ["server.zip"])

    def test_a_connection_that_breaks_is_started_again_without_its_text_in_the_log(self):
        self.answers = [Answer(self.data[:4000], length=10000, breaks=ConnectionResetError("private-host")),
                        Answer(self.data[:4000], length=10000, breaks=http.client.IncompleteRead(b"", 6000)), Answer(self.data)]
        self.get()
        self.assertEqual(len(self.asked), 3)
        self.assertIn("(ConnectionResetError); trying again (2 of 3)", self.lines[0])
        self.assertIn("(IncompleteRead); trying again (3 of 3)", self.lines[1])
        self.assertNotIn("private", " ".join(self.lines))

    def test_three_stopped_downloads_end_it_and_leave_nothing(self):
        self.answers = [Answer(self.data[:4000], length=10000) for _ in range(4)]
        with self.assertRaises(tp.StoppedEarly):
            self.get()
        self.assertEqual(len(self.asked), 3)
        self.assertEqual(os.listdir(os.path.join(self.folder, "downloads", "server")), [])

    def test_a_wrong_file_and_a_server_that_says_no_get_one_try(self):
        for answer, kind in ((Answer(b"x" * 10000), RuntimeError), (urllib.error.HTTPError("u", 404, "no", {}, None), urllib.error.HTTPError),
                             (urllib.error.URLError("no address"), urllib.error.URLError), (tp.RateLimited("limited"), tp.RateLimited)):
            with self.subTest(kind=kind.__name__):
                self.asked.clear()
                self.answers = [answer, Answer(self.data)]
                with self.assertRaises(kind):
                    self.get()
                self.assertEqual(len(self.asked), 1)
                self.sleep.assert_not_called()

    def test_a_stand_in_fetch_gets_one_try(self):
        calls = []

        def fetch(url, timeout=0):
            calls.append(url)
            raise ConnectionResetError("gone")
        with self.assertRaises(ConnectionResetError):
            self.get(fetch)
        self.assertEqual(calls, ["u"])
        self.sleep.assert_not_called()


class LinuxServerSetup(Base):
    def setUp(self):
        super().setUp()
        self.item = next(i for i in tp.load_manifest(KIT, "linux") if i["id"] == "server")
        self.found = {"url": "u", "name": "xi-forever-offline-server-v0.5.10-linux-x64.tar.gz",
                      "sha256": self.sha, "version": "v0.5.10"}

    def get(self):
        return tp._download_with_tries(self.item, self.folder, self.found, log=self.lines.append)

    def test_server_restarts_at_the_last_byte_and_verifies_the_combined_file(self):
        self.answers = [Answer(self.data[:2300], length=10000), self.rest(2300)]
        path = self.get()
        self.assertEqual(self.asked, [None, "bytes=2300-"])
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), self.data)
        self.assertEqual(self.found["sha256_actual"], self.sha)

    def test_three_cutoffs_then_pressing_install_again_resumes_and_extracts(self):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as archive:
            for name in ("xi_map", "sql/example.sql"):
                member = tarfile.TarInfo("server/" + name)
                member.size = len(self.data)
                archive.addfile(member, io.BytesIO(self.data))
        self.data = buf.getvalue()
        self.found["sha256"] = hashlib.sha256(self.data).hexdigest()
        self.answers = [Answer(self.data[:1000], length=len(self.data)), self.rest(1000), self.rest(2000)]
        for reply in self.answers[1:]:
            reply.buf = io.BytesIO(reply.buf.read(1000))
        dest = os.path.join(self.folder, "server")
        with mock.patch.object(tp, "resolve", return_value=self.found):
            with self.assertRaises(tp.StoppedEarly):
                tp.install(self.item, self.folder, None, server=dest, log=self.lines.append)
            self.assertFalse(os.path.exists(os.path.join(dest, "xi_map")))
            self.assertEqual(self.asked, [None, "bytes=1000-", "bytes=2000-"])
            self.answers = [self.rest(3000)]
            self.assertEqual(tp.install(self.item, self.folder, None, server=dest, log=self.lines.append), "v0.5.10")
        self.assertEqual(self.asked[-1], "bytes=3000-")
        self.assertTrue(os.path.isfile(os.path.join(dest, "xi_map")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "sql", "example.sql")))

    def test_invalid_resume_range_cannot_mix_two_downloads(self):
        self.answers = [Answer(self.data[:3000], length=10000), self.rest(2000), self.rest(3000)]
        self.get()
        self.assertEqual(self.asked, [None, "bytes=3000-", "bytes=3000-"])

    def test_a_host_that_ignores_the_range_can_restart_from_zero(self):
        self.answers = [Answer(self.data[:2000], length=10000), Answer(self.data)]
        self.get()
        self.assertEqual(self.asked, [None, "bytes=2000-"])

    def test_a_rejected_saved_offset_starts_a_fresh_verified_copy(self):
        refused = urllib.error.HTTPError("u", 416, "Range not satisfiable", {}, None)
        self.answers = [Answer(self.data[:2000], length=10000), refused, Answer(self.data)]
        self.get()
        self.assertEqual(self.asked, [None, "bytes=2000-", None])

    def test_mismatch_cannot_be_installed_or_reused(self):
        self.answers = [Answer(b"x" * 1000, length=10000), self.rest(1000)]
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.get()
        self.assertFalse(os.path.isfile(os.path.join(self.folder, "downloads", "server", self.found["name"])))
        self.answers = [Answer(self.data)]
        self.get()
        self.assertEqual(self.asked, [None, "bytes=1000-", None])

    def test_a_different_published_digest_never_resumes_the_old_part(self):
        self.answers = [Answer(self.data[:1000], length=10000), ConnectionResetError(), ConnectionResetError()]
        with self.assertRaises(ConnectionResetError):
            self.get()
        self.found["sha256"] = hashlib.sha256(b"replacement").hexdigest()
        self.answers = [Answer(b"replacement")]
        self.get()
        self.assertEqual(self.asked, [None, "bytes=1000-", "bytes=1000-", None])


if __name__ == "__main__":
    unittest.main()
