"""Hub characters on this PC (launcher_hubchar.py, launcher_hubchar_gui.py): the backup code, what is said to The Hub
and what is believed of its answers, the game's sign-in file for a Hub character, and a character's move home with
everything that can go wrong on the way.

The Hub's own side is not part of this kit, so a stand-in answers here (FakeHub): it knows one profile and hands out a
real character file made from a scratch database. Nothing opens a socket.

  python test_hubchar.py                                              the kit's config.json (as the other co-op tests)
  COOP_TEST_DB=socket:/run/mysqld/mysqld.sock:xi python test_hubchar.py

Without a database the tests that load a character are skipped; the others run anywhere.
"""
import ast
import base64
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import cooptest
import launcher_coop as co
import launcher_hubchar as hub
import launcher_passport as pp

KIT = Path(cooptest.KIT)
HUB_DB, HOME_DB = "hubchar_test_hub", "hubchar_test_home"
SITE = {"address": "203.0.113.7", "port": 54100, "pin": "SHA256:" + "A" * 43, "world": "The Hub", "open": True}
TOKEN = "0123456789abcdef" * 4
# What the New 3DS client's own code (3ds/game/fox_core.c fox_backup) makes for these keys.
CODES = (("00" * 32, "0000-0000-0000-0000-0000-0000-0000-0000-0000-0000-0000-0000-0007-FE2G"),
         ("ff" * 32, "ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZZZJ-HEFH"),
         ("0123456789abcdef" * 4, "04HM-ASW9-NF6Y-Y093-8NKR-KAYD-XW0J-6HB7-H6NW-VVR1-4D2P-F2DB-SQQR-WBWX"),
         ("abcdef0123456789" * 4, "NF6Y-Y093-8NKR-KAYD-XW0J-6HB7-H6NW-VVR1-4D2P-F2DB-SQQG-28T5-CY4V-4FZZ"))

try:
    cooptest.connect().close()
    DATABASE = True
except Exception as problem:
    DATABASE = False
    print("no database for scratch worlds (the tests that load a character are skipped):", problem)


def make_kit(folder):
    with open(os.path.join(folder, "worlds.json"), "w", encoding="utf-8") as handle:
        json.dump({"worlds": [{"official": True, "name": "The Hub",
                               "link": co.make_link(SITE["address"], SITE["port"], SITE["pin"], "The Hub")}]}, handle)
    return folder


class Refuse(Exception):
    def __init__(self, code, status=409):
        self.code, self.status = code, status


class FakeHub:
    """The Hub as the launcher sees it. With connect (a scratch database) it packs real character files."""
    PART = 700                                   # small parts, so that a file comes in several

    def __init__(self, connect=None, characters=()):
        self.connect, self.requests, self.down, self.fail = connect, [], False, {}
        self.rows = [dict(charid=cid, name=name, mode=0, job=1, race=1, face=0, size=0, nation=0, perma=False, plus=False,
                          dead=False) for cid, name in characters]
        self.left = dict(auctions=0, delivery=0, own_trove=0, bags=0, trove=0, last=False)
        self.schema, self.moves, self.online = None, {}, False

    def post(self, site, path, raw, token, timeout, limit):
        route = path[len(hub.BASE):]
        self.requests.append(route)
        if self.down:
            raise OSError("no route to the Hub")
        if route in self.fail:                   # this request is lost on the way, once
            self.fail.pop(route)()
        assert (site["address"], site["port"], site["pin"]) == (SITE["address"], SITE["port"], SITE["pin"])
        if token != TOKEN:
            return 401, b'{"ok":false,"code":"invalid_device"}'
        try:
            reply = getattr(self, route.replace("resident/", "").replace("/", "_"))(json.loads(raw))
        except Refuse as no:
            return no.status, json.dumps({"ok": False, "code": no.code}).encode()
        return 200, json.dumps(dict(reply, ok=True)).encode()

    def row(self, charid):
        found = next((r for r in self.rows if r["charid"] == charid), None)
        if not found or any(m["charid"] == charid and m["state"] == "offered" for m in self.moves.values()):
            raise Refuse("character_unavailable", 403)
        return found

    def open_move(self):
        return next((m for m in self.moves.values() if m["state"] == "offered"), None)

    def describe(self, move):
        return {key: move[key] for key in ("moveId", "charid", "name", "size", "parts", "sha256")}

    def list(self, body):
        aside = {m["charid"] for m in self.moves.values() if m["state"] in ("offered", "done")}
        return {"slots": 16, "characters": [r for r in self.rows if r["charid"] not in aside]}

    def play(self, body):
        if self.row(body["charid"])["dead"]:
            raise Refuse("character_unavailable", 403)
        return {"game": {"address": SITE["address"], "login": "ds" + "ab" * 7, "password": "Abcdefgh12345678",
                         "fingerprint": SITE["pin"]}}

    def move_status(self, body):
        move = self.open_move()
        return {"pending": self.describe(move) if move else None}

    def created(self, charid):
        with closing(self.connect()) as conn:
            return str(cooptest.run(conn, "SELECT timecreated FROM chars WHERE charid = ?", (charid,))[0][0])[:19]

    def move_check(self, body):
        row = self.row(body["charid"])
        if self.online:
            raise Refuse("account_online")
        with closing(self.connect()) as conn:
            schema = self.schema or pp.schema_signature(conn)
        return {"name": row["name"], "created": self.created(row["charid"]), "schema": schema, "left": self.left}

    def move_offer(self, body):
        move = self.open_move()
        if move:
            if move["charid"] != body["charid"]:
                raise Refuse("move_pending")
            return {"move": self.describe(move)}
        row = self.row(body["charid"])
        with closing(self.connect()) as conn:
            if body["schema"] != (self.schema or pp.schema_signature(conn)):
                raise Refuse("version")
            if not body["leave"] and any(self.left[key] for key in ("auctions", "delivery", "own_trove", "bags")):
                raise Refuse("holdings")
            blob = pp.save_carry(conn, row["charid"])
        move = {"moveId": "%032x" % (len(self.moves) + 1), "charid": row["charid"], "name": row["name"], "size": len(blob),
                "parts": -(-len(blob) // self.PART), "sha256": hashlib.sha256(blob).hexdigest(), "state": "offered", "blob": blob}
        self.moves[move["moveId"]] = move
        return {"move": self.describe(move)}

    def known(self, body):
        move = self.moves.get(body["moveId"])
        if not move:
            raise Refuse("unknown_move", 404)
        return move

    def move_part(self, body):
        move = self.known(body)
        if move["state"] != "offered":
            raise Refuse("unknown_move", 404)
        piece = move["blob"][body["part"] * self.PART:(body["part"] + 1) * self.PART]
        if not piece:
            raise Refuse("bad_part", 400)
        return {"part": body["part"], "data": base64.b64encode(piece).decode()}

    def move_done(self, body):
        move = self.known(body)
        if move["state"] == "cancelled":
            raise Refuse("move_cancelled")
        if body["sha256"] != move["sha256"]:
            raise Refuse("bad_checksum")
        move["state"] = "done"
        return {"state": "done"}

    def move_cancel(self, body):
        move = self.known(body)
        if move["state"] == "done":
            raise Refuse("move_done")
        move["state"] = "cancelled"
        return {"state": "cancelled"}


class Base(unittest.TestCase):
    def setUp(self):
        self.kit = make_kit(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.kit, True)
        self.site = hub.hub_site(self.kit)

    @contextmanager
    def refuses(self, code):
        with self.assertRaises(hub.HubError) as caught:
            yield
        self.assertEqual(caught.exception.code, code)
        self.assertNotIn(TOKEN, str(caught.exception))


class CodeTests(Base):
    def test_codes_as_the_handhelds_make_them(self):
        for token, code in CODES:
            self.assertEqual(hub.show_code(token), code)
            self.assertEqual(hub.read_code(code), token)
            self.assertEqual(hub.read_code(code.lower().replace("-", " ")), token)            # typed by hand
            self.assertEqual(hub.read_code("  " + hub.CODE_PREFIX + code.replace("-", "") + "\n"), token)     # the QR text
            self.assertEqual(hub.read_code("xifohub:" + code), token)
            self.assertEqual(hub.read_code(code.replace("0", "o").replace("1", "l")), token)  # O for 0, l for 1
        rng = random.Random(20261224)
        for _ in range(300):
            token = "%064x" % rng.getrandbits(256)
            code = hub.show_code(token)
            self.assertRegex(code, r"^([0-9A-HJKMNP-TV-Z]{4}-){13}[0-9A-HJKMNP-TV-Z]{4}$")
            self.assertEqual(hub.read_code(code), token)

    def test_a_typing_mistake_is_noticed(self):
        plain = CODES[2][1].replace("-", "")
        for at, char in enumerate(plain):                    # any one wrong character
            for other in hub.CODE_ALPHABET:
                if other != char:
                    self.assertIsNone(hub.read_code(plain[:at] + other + plain[at + 1:]))
        for at in range(len(plain) - 1):                     # any two neighbours swapped
            if plain[at] != plain[at + 1]:
                self.assertIsNone(hub.read_code(plain[:at] + plain[at + 1] + plain[at] + plain[at + 2:]))
        for text in (plain + "0", plain[:-1], "", "   ", None, 5, "U" * 56, plain.replace("0", "!")):
            self.assertIsNone(hub.read_code(text))
        for token in ("xyz", "AB" * 32, "0" * 63, None):
            self.assertIsNone(hub.show_code(token))


class TalkTests(Base):
    def test_only_the_kits_own_hub(self):
        self.assertEqual((self.site["address"], self.site["port"], self.site["pin"]), (SITE["address"], 54100, SITE["pin"]))
        os.remove(os.path.join(self.kit, "worlds.json"))
        with self.refuses("no_hub"):
            hub.hub_site(self.kit)
        # the kit as it ships names The Hub
        self.assertTrue(hub.hub_site(str(KIT))["pin"].startswith("SHA256:"))

    def test_answers_and_refusals(self):
        sent = []

        def answer(status, data):
            def post(site, path, raw, token, timeout, limit):
                sent.append((path, json.loads(raw), token))
                return status, data
            return post

        self.assertEqual(hub.ask(self.site, "resident/list", TOKEN, post=answer(200, b'{"ok":true,"n":1}'))["n"], 1)
        self.assertEqual(sent[-1], ("/3ds/v1/resident/list", {}, TOKEN))
        for status, data, code in ((200, b'{"ok":false}', "reply"), (200, b"[1]", "reply"), (200, b"not json", "reply"),
                                   (200, b'{"ok":true}' + b" " * hub.REPLY_MAX, "reply"),
                                   (409, b'{"ok":false,"code":"account_online"}', "account_online"),
                                   (401, b'{"ok":false,"code":"invalid_device"}', "invalid_device"),
                                   (404, b'{"ok":false,"code":"unknown_route"}', "unknown_route"),
                                   (403, b"", "off"), (500, b"<html>", "http"), (503, b'{"ok":false,"code":"Bad Code!"}', "http")):
            with self.refuses(code):
                hub.ask(self.site, "resident/list", TOKEN, post=answer(status, data))

        def broken(kind):
            def post(*args):
                raise kind
            return post
        for kind, code in ((OSError("down"), "unreachable"), (TimeoutError(), "timeout"), (ConnectionResetError(), "unreachable"),
                           (hub.HubError("pin"), "pin")):
            with self.refuses(code):
                hub.ask(self.site, "resident/list", TOKEN, post=broken(kind))
        before = len(sent)
        for token, body in (("short", None), (TOKEN.upper(), None), (TOKEN, {"pad": "x" * hub.REQUEST_MAX})):
            with self.refuses("request"):                    # never sent at all
                hub.ask(self.site, "resident/list", token, body, post=answer(200, b'{"ok":true}'))
        self.assertEqual(len(sent), before)
        # every refusal has words a player can read, and none of them holds the code
        for code in ("account_online", "invalid_device", "version", "holdings", "move_pending", "unknown_route", "pin", "off"):
            self.assertNotIn("_", str(hub.HubError(code)))
        self.assertEqual(str(hub.HubError("some_new_word")), "The Hub said: some new word.")
        self.assertIn("502", str(hub.HubError("http", 502)))

    def test_roster_and_ticket_are_checked(self):
        fake = FakeHub(characters=[(12, "Fiore"), (13, "Tirob")])
        fake.rows[1].update(mode=4, perma=True, dead=True, job=6)
        found = hub.roster(self.site, TOKEN, post=fake.post)
        self.assertEqual([(r["name"], r["kind"], r["dead"], hub.job_name(r["job"])) for r in found["characters"]],
                         [("Fiore", "", False, "WAR"), ("Tirob", "Randomized, Perma", True, "THF")])
        with self.refuses("invalid_device"):
            hub.roster(self.site, "f" * 64, post=fake.post)
        for change in (dict(name="Bad Name"), dict(charid=0), dict(charid=True), dict(mode=5), dict(mode=True), dict(job=0),
                       dict(name=None)):
            bad = FakeHub(characters=[(12, "Fiore")])
            bad.rows[0].update(change)
            with self.refuses("reply"):
                hub.roster(self.site, TOKEN, post=bad.post)
        bad = FakeHub(characters=[(i, "Name" + chr(97 + i)) for i in range(1, 18)])
        with self.refuses("reply"):
            hub.roster(self.site, TOKEN, post=bad.post)
        # a sign-in is only taken when it is for The Hub itself and looks like one
        game = hub.ticket(self.site, TOKEN, 12, post=fake.post)
        self.assertEqual(game, {"address": SITE["address"], "login": "ds" + "ab" * 7, "password": "Abcdefgh12345678",
                                "fingerprint": SITE["pin"]})
        for change in (dict(address="198.51.100.9"), dict(fingerprint="SHA256:" + "B" * 43), dict(login="admin"),
                       dict(password="short"), dict(password="has space 1234567"), dict(login=None)):
            with mock.patch.object(FakeHub, "play", lambda self_, body: {"game": dict(game, **change)}):
                with self.refuses("reply"):
                    hub.ticket(self.site, TOKEN, 12, post=fake.post)
        with self.refuses("character_unavailable"):
            hub.ticket(self.site, TOKEN, 13, post=fake.post)
        with self.refuses("request"):
            hub.ticket(self.site, TOKEN, 0, post=fake.post)

    def test_the_games_sign_in_file(self):
        """PLAY starts the game with a boot file of its own (launcher_coop.write_visit_boot): for a Hub character it
        holds The Hub's one-time sign-in; a friend's world still gets the visitor's own."""
        ashita = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ashita, True)
        os.makedirs(os.path.join(ashita, "config", "boot"))
        with open(os.path.join(ashita, "config", "boot", "xiforever.ini"), "w") as handle:
            handle.write("[ashita.boot]\ncommand = --server 127.0.0.1 --user me --pass mine\nscript = xiforever.txt\n")
        fake = FakeHub(characters=[(12, "Fiore")])
        visit = hub.visit_row(self.site, "Fiore", hub.ticket(self.site, TOKEN, 12, post=fake.post))
        self.assertEqual((visit["name"], visit["resident"], visit["host"]["world"]["name"]), ("Fiore", True, "The Hub"))
        self.assertEqual(co.write_visit_boot(ashita, "xiforever.ini", visit["host"]), co.VISIT_BOOT)
        with open(os.path.join(ashita, "config", "boot", co.VISIT_BOOT)) as handle:
            text = handle.read()
        self.assertIn(f"command = --server {SITE['address']} --user ds{'ab' * 7} --pass Abcdefgh12345678 --fingerprint {SITE['pin']}", text)
        self.assertIn("script = xiforever.txt", text)
        for change in (dict(ticket="has space"), dict(ticket=""), dict(ticket="Abcdefgh12345678", login="admin"),
                       dict(ticket="Abcdefgh1234567 & calc")):
            with self.assertRaises(co.CoopError):
                co.write_visit_boot(ashita, "xiforever.ini", dict(visit["host"], **change))
        friend = {"address": "10.0.0.2", "login": "vabc", "gkey": "cd" * 32}
        co.write_visit_boot(ashita, "xiforever.ini", friend)
        with open(os.path.join(ashita, "config", "boot", co.VISIT_BOOT)) as handle:
            self.assertIn(f"command = --server 10.0.0.2 --user vabc --pass {co.guest_password('cd' * 32)}", handle.read())

    def test_play_leaves_a_hub_character_on_the_hub(self):
        """launcher_gui.pyw launch_visit: after the game nobody is brought home, and the sign-in file is removed."""
        with open(KIT / "launcher_gui.pyw", encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        visit = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == "launch_visit")
        steps = [ast.unparse(step) for step in visit.body]
        home = next(at for at, step in enumerate(steps) if "home_after_game" in step)
        # a step of its own, before anybody is brought home: a Hub character ends the function there
        stay = next(at for at, step in enumerate(visit.body) if isinstance(step, ast.If)
                    and ast.unparse(step.test) == "visit.get('resident')" and isinstance(step.body[-1], ast.Return))
        self.assertLess(stay, home)
        # and the sign-in file goes when the game has closed, whatever happened (the finally of the start)
        start = next(step for step in visit.body[:stay] if isinstance(step, ast.Try))
        tidy = ast.unparse(ast.Module(body=start.finalbody, type_ignores=[]))
        self.assertIn("visit.get('resident')", tidy)
        self.assertIn("os.remove(os.path.join(self.ashita, 'config', 'boot', boot))", tidy)
        self.assertIn("launcher_hubchar_gui.at_start(self)", ast.unparse(tree))

    def test_what_this_pc_keeps(self):
        self.assertEqual(hub.load_state(self.kit), {"token": "", "move": None})
        hub.save_state(self.kit, {"token": TOKEN, "move": None})
        path = os.path.join(self.kit, "coop", hub.PROFILE_FILE)
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), {"token": TOKEN, "move": None})
        if os.name != "nt":
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        self.assertEqual(hub.load_state(self.kit)["token"], TOKEN)
        move = {"moveId": "a" * 32, "charid": 12, "name": "Fiore", "size": 10, "parts": 1, "sha256": "b" * 64, "state": "offered"}
        hub.save_state(self.kit, {"token": TOKEN, "move": move})
        self.assertEqual(hub.load_state(self.kit)["move"], move)
        with self.assertRaisesRegex(hub.MoveBlocked, "not finished"):
            hub.forget(self.kit)                             # without the key the move could not be ended
        self.assertTrue(os.path.exists(path))
        for damaged in ("not json", '{"token": 5, "move": {"moveId": "x"}}', '{"token": "zz", "move": {"state": "offered"}}', "[]"):
            with open(path, "w") as handle:
                handle.write(damaged)
            self.assertEqual(hub.load_state(self.kit), {"token": "", "move": None})
        hub.forget(self.kit)
        hub.forget(self.kit)
        self.assertFalse(os.path.exists(path))
        # the git allow-list keeps the folder with the key out of every commit
        with open(KIT / ".gitignore", encoding="utf-8") as handle:
            allowed = handle.read()
        self.assertNotIn("!/coop", allowed)
        self.assertNotIn("hub-profile", allowed)

    def test_what_stays_behind_in_words(self):
        self.assertEqual(hub.left_behind(dict(auctions=0, delivery=0, own_trove=0, bags=0, trove=0, last=True)), ([], []))
        lost, kept = hub.left_behind(dict(auctions=1, delivery=2, own_trove=1, bags=3, trove=1, last=False))
        self.assertEqual(lost, ["1 auction house listing that has not sold", "2 items in the delivery box",
                                "1 stack in the character's own Trove", "3 stacks in squad mates' bags"])
        self.assertEqual(kept, ["1 stack in the profile's Trove"])
        self.assertIn("until you make one", hub.left_behind(dict(trove=4, last=True))[1][0])

    def test_the_kit_carries_every_file(self):
        """The release builds see the modules, and git the files, which is what the player zip is made of."""
        with open(KIT / ".gitignore", encoding="utf-8") as handle:
            allowed = handle.read()
        for line in ("!/launcher_hubchar.py", "!/launcher_hubchar_gui.py"):
            self.assertIn(line, allowed)
        for script in ("build_release.ps1", "build_release.sh"):
            with open(KIT / script, encoding="utf-8") as handle:
                text = handle.read()
            self.assertRegex(text, r"launcher_hubchar\b")
            self.assertIn("launcher_hubchar_gui", text)
        with open(KIT / "launcher_pages.py", encoding="utf-8") as handle:
            page = handle.read()
        self.assertIn('"My Hub characters..."', page)
        self.assertIn("launcher_hubchar_gui.open_window(self, self.app, G.HERE)", page)

    def test_the_window_uses_names_that_exist(self):
        """This PC may have no Tk: read the window's code instead of opening it."""
        with open(KIT / "launcher_hubchar_gui.py", encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        used = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id == "hub"}
        self.assertEqual([name for name in used if not hasattr(hub, name)], [])
        made = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
        for name in ("open_window", "at_start", "outcome_text", "open_code", "refresh", "listed", "forget", "play", "start_game",
                     "move", "move_ask", "moved", "finish", "cancel_move", "pump", "job", "fail", "close"):
            self.assertIn(name, made)
        # the window never shows or logs the profile's key or a sign-in
        source = ast.unparse(tree)
        for word in ("show_code", "print(self.token", "say(self.token", "['password']", "['ticket']"):
            self.assertNotIn(word, source.replace("root.say = print", ""))


@unittest.skipUnless(DATABASE, "needs a MariaDB to make scratch databases in")
class MoveTests(Base):
    @classmethod
    def tearDownClass(cls):
        with closing(cooptest.connect()) as admin:
            for name in (HUB_DB, HOME_DB):
                cooptest.run(admin, f"DROP DATABASE IF EXISTS `{name}`")
            admin.commit()

    def setUp(self):
        super().setUp()
        cooptest.make_world(HUB_DB).close()
        cooptest.make_world(HOME_DB).close()
        with closing(cooptest.connect(HUB_DB)) as conn:
            pp.ensure_tables(conn)
            cooptest.make_account(conn, 1000, "ds" + "ab" * 7)
            cooptest.make_character(conn, 1000, 12, "Fiore", level=42, gil=5000, linkshell=False)
            cooptest.make_squad(conn, 12, [(1, "Matea", 3, 30)])
            cooptest.make_character(conn, 1000, 13, "Homer", linkshell=False)
            conn.commit()
        with closing(cooptest.connect(HOME_DB)) as conn:
            pp.ensure_tables(conn)
            cooptest.make_account(conn, 1000, "player")
            cooptest.make_character(conn, 1000, 1, "Homer")
            cooptest.run(conn, "UPDATE chars SET timecreated = '2026-11-01 09:00:00' WHERE charid = 1")
            conn.commit()
        patch = mock.patch.object(pp, "map_server_running", lambda: True)
        patch.start()
        self.addCleanup(patch.stop)
        self.fake = FakeHub(lambda: cooptest.connect(HUB_DB), [(12, "Fiore"), (13, "Homer")])
        hub.save_state(self.kit, {"token": TOKEN, "move": None})
        self.said = []

    def home(self):
        return cooptest.connect(HOME_DB)

    def sql(self, statement, params=()):
        with closing(self.home()) as conn:
            rows = cooptest.run(conn, statement, params)
            conn.commit()
            return rows

    def here(self, name="Fiore"):
        with closing(self.home()) as conn:
            return hub._home_copy(conn, name)

    def move_home(self, charid=12, **more):
        return hub.move_home({}, self.kit, charid, connect=self.home, post=self.fake.post, say=self.said.append, **more)

    def resume(self):
        return hub.resume({}, self.kit, connect=self.home, post=self.fake.post, say=self.said.append)

    def journal(self):
        return hub.load_state(self.kit)["move"]

    def states(self):
        return [m["state"] for m in self.fake.moves.values()]

    def test_move_home(self):
        result = self.move_home()
        self.assertEqual((result["name"], result["outcome"], result["new"], result["notes"]), ("Fiore", "moved", True, []))
        self.assertEqual(self.fake.requests[:3], ["resident/move/check", "resident/move/offer", "resident/move/part"])
        self.assertEqual(self.fake.requests[-1], "resident/move/done")
        self.assertGreater(self.fake.requests.count("resident/move/part"), 2)             # the file came in parts
        self.assertEqual((self.states(), self.journal()), (["done"], None))
        charid, account, created, played = self.here()
        self.assertEqual((account, played, created), (1000, 4321, self.fake.created(12)))
        self.assertEqual(self.sql("SELECT mlvl FROM char_stats WHERE charid = ?", (charid,)), [(42,)])
        self.assertEqual(self.sql("SELECT name FROM squad_mate WHERE charid = ?", (charid,)), [("Matea",)])
        kept = Path(result["file"])
        self.assertEqual((kept.parent, kept.suffix), (Path(self.kit) / "backups", pp.CARRY_EXT))
        self.assertEqual(pp.read_carry(kept.read_bytes())["name"], "Fiore")
        self.assertEqual(self.said, ["The Hub is packing Fiore...", "Fetching Fiore from The Hub...", "Putting Fiore into this world..."])
        for text in self.said + [str(result), str(self.journal())]:
            self.assertNotIn(TOKEN, text)
        self.assertIsNone(self.resume())                                                  # nothing is left to do

    def test_what_stays_behind_needs_a_yes(self):
        self.fake.left.update(auctions=2, trove=5)
        with self.refuses("holdings"):
            self.move_home()
        self.assertNotIn("resident/move/offer", self.fake.requests)                       # not even packed
        self.assertEqual(self.move_home(leave=True)["outcome"], "moved")
        self.fake.left.update(auctions=0)                                                 # the shared trove alone never stops a move
        self.assertEqual(hub.left_behind(self.fake.left), ([], ["5 stacks in the profile's Trove"]))

    def test_home_cannot_take_it(self):
        with self.assertRaisesRegex(hub.MoveBlocked, "already in this PC's world"):
            self.move_home(13)                                                            # home has a Homer of its own
        self.fake.schema = "1" * 24
        with self.assertRaisesRegex(hub.MoveBlocked, "different versions"):
            self.move_home()
        self.fake.schema = None
        import launcher_trove
        with mock.patch.object(launcher_trove, "restore_pending", return_value={"step": "x"}):
            with self.assertRaisesRegex(hub.MoveBlocked, "interrupted"):
                self.move_home()
        with closing(self.home()) as conn:
            for i in range(15):
                cooptest.make_character(conn, 1000, 100 + i, "Filler" + chr(97 + i))
        with self.assertRaisesRegex(hub.MoveBlocked, "16 characters"):
            self.move_home()
        self.fake.online = True
        with self.refuses("account_online"):
            self.move_home()
        hub.save_state(self.kit, {"token": "", "move": None})
        with self.refuses("code"):
            self.move_home()
        self.assertEqual((self.fake.moves, self.journal(), self.here()), ({}, None, None))
        self.assertNotIn("resident/move/offer", self.fake.requests)

    def test_load_fails_and_the_hub_puts_it_back(self):
        with mock.patch.object(pp, "load_carry", side_effect=pp.PassportError("synthetic refusal")):
            with self.assertRaisesRegex(pp.PassportError, "synthetic refusal"):
                self.move_home()
        self.assertEqual((self.states(), self.journal(), self.here()), (["cancelled"], None, None))
        self.assertEqual(self.fake.requests[-1], "resident/move/cancel")
        self.assertEqual(len(list((Path(self.kit) / "backups").glob("Fiore-from-the-hub-*.xichar"))), 1)
        # a file that is not the one The Hub packed never reaches the database
        with mock.patch.object(FakeHub, "move_part", lambda self_, body: {"part": 0, "data": "QUJD"}):
            with mock.patch.object(pp, "load_carry", side_effect=AssertionError("loaded a wrong file")):
                with self.refuses("bad_checksum"):
                    self.move_home()
        self.assertEqual((self.states()[-1], self.journal(), self.here()), ("cancelled", None, None))
        self.assertEqual(self.move_home()["outcome"], "moved")

    def lose(self, route):
        """The connection drops when this request is sent, and stays down."""
        def drop():
            self.fake.down = True
            raise OSError("the connection dropped")
        self.fake.fail[route] = drop

    def test_connection_lost_at_each_step(self):
        # while the file is fetched: nothing is loaded; The Hub is told to put the character back at the next start
        self.lose("resident/move/part")
        with self.refuses("unreachable"):
            self.move_home()
        self.assertEqual((self.journal()["state"], self.states(), self.here()), ("cancel", ["offered"], None))
        with self.refuses("unreachable"):
            self.resume()
        with self.refuses("move_pending"):
            self.move_home()
        self.fake.down = False
        self.assertEqual(self.resume(), {"name": "Fiore", "outcome": "cancelled"})
        self.assertEqual((self.journal(), self.states()), (None, ["cancelled"]))
        # after the load, before The Hub hears of it: the character is home, and the next start tells The Hub
        self.lose("resident/move/done")
        result = self.move_home()
        self.assertEqual((result["outcome"], self.journal()["state"], self.states()[-1]), ("unconfirmed", "loaded", "offered"))
        self.assertIn("could not be reached", result["why"])
        self.assertIsNotNone(self.here())
        with self.assertRaisesRegex(hub.MoveBlocked, "can only be finished"):
            hub.cancel({}, self.kit, post=self.fake.post, connect=self.home)
        self.fake.down = False
        with mock.patch.object(pp, "load_carry", side_effect=AssertionError("loaded twice")):
            self.assertEqual(self.resume()["outcome"], "moved")
        self.assertEqual((self.journal(), self.states()[-1]), (None, "done"))

    def offered(self, charid=12):
        """A move as far as 'The Hub has packed it', written down as the launcher writes it."""
        check = hub.move_check(self.site, TOKEN, charid, post=self.fake.post)
        move = hub.move_offer(self.site, TOKEN, charid, check["schema"], post=self.fake.post)
        hub.save_state(self.kit, {"token": TOKEN, "move": dict(move, state="offered", created=check["created"], at=1)})
        return move

    def test_pc_stopped_in_the_middle(self):
        # right after The Hub packed it: the next start carries on
        self.offered()
        self.assertEqual(self.resume()["outcome"], "moved")
        self.assertEqual((self.journal(), self.states(), self.here()[3]), (None, ["done"], 4321))

    def test_pc_stopped_while_loading(self):
        move = self.offered()
        data = hub.move_fetch(self.site, TOKEN, move, post=self.fake.post)
        state = hub.load_state(self.kit)
        state["move"].update(state="loading", was=-1, file=hub._keep_file(self.kit, "Fiore", data))
        hub.save_state(self.kit, state)
        parts = self.fake.requests.count("resident/move/part")
        # 1. the load had not gone through: it is done now, from the file kept on this PC
        self.assertEqual(self.resume()["outcome"], "moved")
        self.assertEqual((self.fake.requests.count("resident/move/part"), self.here()[3]), (parts, 4321))
        # 2. it had gone through, and the character was played at home since: nothing is put over it
        self.sql("UPDATE chars SET playtime = 9999 WHERE charname = 'Fiore'")
        self.fake.moves[move["moveId"]]["state"] = "offered"
        hub.save_state(self.kit, state)
        with self.assertRaisesRegex(hub.MoveBlocked, "can only be finished"):             # and it cannot be called off
            hub.cancel({}, self.kit, post=self.fake.post, connect=self.home)
        self.assertEqual(self.states(), ["offered"])
        with mock.patch.object(pp, "load_carry", side_effect=AssertionError("put an older copy over a played character")):
            self.assertEqual(self.resume()["outcome"], "moved")
        self.assertEqual(self.here()[3], 9999)
        # 3. an older copy was here before the load began and is still as it was: the load is done again
        self.fake.moves[move["moveId"]]["state"] = "offered"
        state["move"]["was"] = 9999
        hub.save_state(self.kit, state)
        result = self.resume()
        self.assertEqual((result["outcome"], result["new"], self.here()[3]), ("moved", False, 4321))
        self.assertTrue(Path(result["backup"]).is_file())
        # 4. the database does not answer: nothing is decided, nothing is taken back
        self.fake.moves[move["moveId"]]["state"] = "offered"
        hub.save_state(self.kit, state)

        def no_database():
            raise OSError("the database is not up")
        with self.assertRaises(OSError):
            hub.resume({}, self.kit, connect=no_database, post=self.fake.post)
        self.assertEqual((self.journal()["state"], self.states()), ("loading", ["offered"]))

    def test_a_move_this_pc_does_not_know(self):
        move = self.offered()
        hub.save_state(self.kit, {"token": TOKEN, "move": None})                          # the journal was lost
        pending = hub.move_status(self.site, TOKEN, post=self.fake.post)
        self.assertEqual(pending, move)
        self.assertEqual(hub.adopt(self.kit, pending)["state"], "offered")
        self.assertEqual(hub.cancel({}, self.kit, post=self.fake.post, connect=self.home), "Fiore")
        self.assertEqual((self.journal(), self.states(), self.here()), (None, ["cancelled"], None))
        self.assertIsNone(hub.cancel({}, self.kit, post=self.fake.post, connect=self.home))
        self.offered()
        hub.save_state(self.kit, {"token": TOKEN, "move": None})
        hub.adopt(self.kit, hub.move_status(self.site, TOKEN, post=self.fake.post))
        self.assertEqual(self.resume()["outcome"], "moved")
        self.assertIsNotNone(self.here())

    def test_the_hub_gave_up_waiting(self):
        # The Hub put the character back while this PC was away, before anything was loaded here
        move = self.offered()
        self.fake.moves[move["moveId"]]["state"] = "cancelled"
        self.assertEqual(self.resume(), {"name": "Fiore", "outcome": "cancelled"})
        self.assertEqual((self.journal(), self.here()), (None, None))
        # ...and after it was loaded here: said plainly, both places have it
        move = self.offered()
        state = hub.load_state(self.kit)
        state["move"]["state"] = "loaded"
        hub.save_state(self.kit, state)
        self.fake.moves[move["moveId"]]["state"] = "cancelled"
        self.assertEqual((self.resume()["outcome"], self.journal()), ("both", None))


if __name__ == "__main__":
    unittest.main(verbosity=2)
