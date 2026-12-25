"""A download request that does not get through waits and tries again (2026-12-24, Scarlet's Steam Deck).
Run python -B dev/game-tests/test_download_patience.py."""
import hashlib
import io
import socket
import ssl
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import launcher_game as lg
import launcher_gamefiles as gf


class Response(io.BytesIO):
    def __init__(self, data, length=None, content_range=None):
        super().__init__(data)
        self.status, self.headers = 200, {}
        if length is not None:
            self.headers["Content-Length"] = str(length)
        if content_range:
            self.status = 206
            self.headers["Content-Range"] = content_range


def no_address():
    return urllib.error.URLError(socket.gaierror(-2, "Name or service not known"))


class OpenPatiently(unittest.TestCase):
    def setUp(self):
        self.lines, self.slept = [], []
        patcher = mock.patch("urllib.request.urlopen")
        self.http = patcher.start()
        self.addCleanup(patcher.stop)
        self.request = urllib.request.Request("https://example.invalid/file.zip?sig=private-signature")

    def open(self, **options):
        return lg.open_patiently(self.request, log=self.lines.append, sleep=self.slept.append, **options)

    def test_a_request_that_gets_through_is_not_slowed_down(self):
        answer = Response(b"data")
        self.http.side_effect = [answer]
        self.assertIs(self.open(), answer)
        self.assertEqual((self.http.call_count, self.slept, self.lines), (1, [], []))

    def test_an_address_that_cannot_be_looked_up_is_tried_again(self):
        answer = Response(b"data")
        self.http.side_effect = [no_address(), no_address(), answer]
        self.assertIs(self.open(), answer)
        self.assertEqual(self.http.call_count, 3)
        self.assertEqual(self.slept, [3, 10])
        self.assertEqual(self.lines, [
            "   No connection (the address could not be looked up). Trying again in 3 seconds (1 of 4)...",
            "   No connection (the address could not be looked up). Trying again in 10 seconds (2 of 4)..."])

    def test_it_gives_up_after_the_last_wait_with_the_problem_as_it_came(self):
        problems = [no_address() for _ in range(5)]
        self.http.side_effect = problems
        with self.assertRaises(urllib.error.URLError) as caught:
            self.open()
        self.assertIs(caught.exception, problems[-1])
        self.assertEqual(self.http.call_count, 5)
        self.assertEqual(self.slept, [3, 10, 20, 30])
        self.assertEqual(len(self.lines), 4)

    def test_dropped_refused_and_silent_connections_are_tried_again(self):
        for problem, words in ((ConnectionResetError("reset by private-host"), "the connection was refused or dropped"),
                               (urllib.error.URLError(ConnectionRefusedError(111, "refused")), "the connection was refused or dropped"),
                               (TimeoutError("timed out"), "no answer in time"),
                               (urllib.error.URLError(socket.timeout("timed out")), "no answer in time"),
                               (urllib.error.URLError(ssl.SSLError("EOF occurred in violation of protocol")), "SSLError"),
                               (urllib.error.URLError("unknown url type: private"), "no connection")):
            with self.subTest(problem=repr(problem)):
                self.lines.clear()
                self.slept.clear()
                self.http.reset_mock()
                answer = Response(b"data")
                self.http.side_effect = [problem, answer]
                self.assertIs(self.open(), answer)
                self.assertEqual(self.slept, [3])
                self.assertIn(f"No connection ({words}).", self.lines[0])

    def test_an_answer_from_the_server_is_final_at_once(self):
        for code in (404, 416, 403, 500):
            with self.subTest(code=code):
                self.http.reset_mock()
                problem = urllib.error.HTTPError("https://example.invalid", code, "no", {}, None)
                self.http.side_effect = [problem, Response(b"never asked")]
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    self.open()
                self.assertIs(caught.exception, problem)
                self.assertEqual((self.http.call_count, self.slept, self.lines), (1, [], []))

    def test_a_refused_certificate_is_not_a_dropped_connection(self):
        problem = urllib.error.URLError(ssl.SSLCertVerificationError("certificate verify failed"))
        self.http.side_effect = [problem, Response(b"never asked")]
        with self.assertRaises(urllib.error.URLError) as caught:
            self.open()
        self.assertIs(caught.exception, problem)
        self.assertEqual((self.http.call_count, self.slept), (1, []))

    def test_other_problems_are_not_swallowed(self):
        for problem in (ValueError("bad"), AssertionError("Unexpected HTTP request"), KeyboardInterrupt()):
            with self.subTest(problem=type(problem).__name__):
                self.http.reset_mock()
                self.http.side_effect = [problem, Response(b"never asked")]
                with self.assertRaises(type(problem)):
                    self.open()
                self.assertEqual((self.http.call_count, self.slept), (1, []))

    def test_the_log_never_shows_the_address_or_the_errors_own_text(self):
        self.http.side_effect = [urllib.error.URLError(socket.gaierror(-2, "private-host not known")),
                                 ConnectionResetError("https://example.invalid/file.zip?sig=private-signature"),
                                 TimeoutError("private URL"), Response(b"data")]
        self.open()
        said = " ".join(self.lines)
        for secret in ("private", "example.invalid", "sig="):
            self.assertNotIn(secret, said)

    def test_the_waits_can_be_set_and_none_means_one_try(self):
        self.http.side_effect = [no_address(), no_address(), Response(b"data")]
        self.open(waits=(1, 2))
        self.assertEqual(self.slept, [1, 2])
        self.http.reset_mock()
        self.http.side_effect = [no_address(), Response(b"never asked")]
        with self.assertRaises(urllib.error.URLError):
            self.open(waits=())
        self.assertEqual(self.http.call_count, 1)

    def test_the_timeout_and_the_certificates_go_to_every_try(self):
        context = object()
        self.http.side_effect = [no_address(), Response(b"data")]
        lg.open_patiently(self.request, context=context, log=self.lines.append, sleep=self.slept.append, timeout=7)
        for call in self.http.call_args_list:
            self.assertIs(call.args[0], self.request)
            self.assertEqual(call.kwargs, {"timeout": 7, "context": context})


class UpdateThroughADroppedConnection(unittest.TestCase):
    """The report: the transfer stops, the request for the rest fails at once because the connection is still down."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.kit = folder.name
        self.ffxi = Path(self.kit) / "ffxi"
        self.ffxi.mkdir()
        self.main = self.ffxi / "FFXiMain.dll"
        self.main.write_bytes(b"old")
        self.lines = []
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("ffxi/FFXiMain.dll", b"new")
        self.body = data.getvalue()
        self.size = len(self.body)
        self.bundle = dict(name="gamefiles-01.zip", size=self.size, sha256=hashlib.sha256(self.body).hexdigest())
        entry = dict(path="ffxi/FFXiMain.dll", size=3, sha256=hashlib.sha256(b"new").hexdigest(), bundle=self.bundle["name"])
        self.manifest = dict(format=1, tag="game-test", bundles=[self.bundle], files=[entry])
        self.part = Path(self.kit) / "downloads/gamefiles/game-test/gamefiles-01.zip.part"
        for target, name in ((urllib.request, "urlopen"), (lg.time, "sleep")):
            patcher = mock.patch.object(target, name)
            setattr(self, "http" if name == "urlopen" else "sleep", patcher.start())
            self.addCleanup(patcher.stop)

    def update(self):
        return gf.update(self.kit, str(self.ffxi), None, log=self.lines.append, free=lambda _: 10**12, manifest=self.manifest)

    def stops_after(self, count):
        response = Response(b"", self.size)
        response.read = mock.Mock(side_effect=[self.body[:count], TimeoutError("private URL")])
        return response

    def rest_from(self, count):
        return Response(self.body[count:], self.size - count, f"bytes {count}-{self.size - 1}/{self.size}")

    def ranges(self):
        return [call.args[0].get_header("Range") for call in self.http.call_args_list]

    def test_the_update_carries_on_when_the_connection_comes_back(self):
        self.http.side_effect = [self.stops_after(31), no_address(), no_address(), self.rest_from(31)]
        self.assertEqual(self.update(), 1)
        self.assertEqual(self.main.read_bytes(), b"new")
        self.assertEqual(self.ranges(), [None, "bytes=31-", "bytes=31-", "bytes=31-"])
        self.assertEqual([call.args[0] for call in self.sleep.call_args_list], [3, 10])
        said = " ".join(self.lines)
        self.assertIn("No connection (the address could not be looked up). Trying again in 3 seconds (1 of 4)", said)
        self.assertNotIn("private", said)

    def test_the_first_request_of_a_bundle_waits_too(self):
        self.http.side_effect = [no_address(), Response(self.body, self.size)]
        self.assertEqual(self.update(), 1)
        self.assertEqual(self.ranges(), [None, None])
        self.assertEqual(self.main.read_bytes(), b"new")

    def test_a_connection_that_stays_down_keeps_what_was_downloaded(self):
        self.http.side_effect = [self.stops_after(31)] + [no_address() for _ in range(5)]
        with self.assertRaises(urllib.error.URLError):
            self.update()
        self.assertEqual(self.http.call_count, 6)
        self.assertEqual(self.part.read_bytes(), self.body[:31])          # PLAY again carries on from here
        self.assertEqual(self.main.read_bytes(), b"old")
        self.http.reset_mock()
        self.http.side_effect = [self.rest_from(31)]
        self.assertEqual(self.update(), 1)
        self.assertEqual(self.ranges(), ["bytes=31-"])
        self.assertEqual(self.main.read_bytes(), b"new")


if __name__ == "__main__":
    unittest.main()
