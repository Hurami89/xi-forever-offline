import http.client
import io
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import quote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import (Catalog, GameBridge, cover_url, LAUNCHER_DIR, LauncherCollection, MAX_IMPORT, NEW_DAYS, PACK,
                    Releases, launcher_id, load_shared, profile_cover_url, tags, track_cover_url)

# (0.18.0) ROOTS (VANA AFTER HOURS), A007 14: the one track with a picture of its own
ROOTS = "ee1fc0bc282b12c3ab856c543003e59b"

# (2026-11-27) the smallest thing that is really an MP3: one MPEG-1 Layer III frame header (128 kbit/s, 44.1 kHz)
MP3 = b"\xff\xfb\x90\x64" + bytes(412)


def id3(title=None, artist=None, album=None, track=None, version=3):
    """An ID3v2.3/2.4 tag with UTF-8 / UTF-16 text frames, in front of MP3."""
    frames = b""
    for name, value in (("TIT2", title), ("TPE1", artist), ("TALB", album), ("TRCK", track)):
        if value is None:
            continue
        body = (b"\x03" + value.encode("utf-8")) if version == 4 else (b"\x01" + value.encode("utf-16"))
        size = len(body)
        size_bytes = (bytes([(size >> 21) & 127, (size >> 14) & 127, (size >> 7) & 127, size & 127])
                      if version == 4 else size.to_bytes(4, "big"))
        frames += name.encode() + size_bytes + b"\x00\x00" + body
    n = len(frames)
    return (b"ID3" + bytes([version, 0, 0]) + bytes([(n >> 21) & 127, (n >> 14) & 127, (n >> 7) & 127, n & 127])
            + frames + MP3)


class GameBridgeOpenTest(unittest.TestCase):
    # (2026-11-26) "/vanasync open" in game: the add-on's snapshot carries "open": true
    SNAPSHOT = b'{"v":1,"engaged":false,"cutscene":false,"members":1,"alliance":false,"zone":230,"open":true}'

    def test_only_a_real_open_flag_counts_and_the_snapshot_is_unchanged(self):
        self.assertTrue(GameBridge.asks_open(self.SNAPSHOT))
        self.assertFalse(GameBridge.asks_open(self.SNAPSHOT.replace(b',"open":true', b'')))
        self.assertFalse(GameBridge.asks_open(b'{"v":1,"open":"true"}'))
        self.assertFalse(GameBridge.asks_open(b'["open", true]'))
        self.assertFalse(GameBridge.asks_open(b'not json "open"'))
        state = GameBridge.parse(self.SNAPSHOT)
        self.assertEqual(state["zone"], 230)
        self.assertNotIn("open", state)

    def test_taken_once_and_page_age(self):
        bridge = GameBridge(0)
        self.assertFalse(bridge.take_open())
        bridge.open_asked = True
        self.assertTrue(bridge.take_open())
        self.assertFalse(bridge.take_open())
        self.assertIsNone(bridge.page_age())
        bridge.seen_page()
        self.assertLess(bridge.page_age(), 1)


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.data = tempfile.TemporaryDirectory()
        self.addCleanup(self.data.cleanup)
        self.catalog = Catalog(Path(self.data.name))

    def test_identity_survives_rename_and_ambiguous_entries_fail_closed(self):
        track_id, _, _ = self.catalog.add("戦闘・A.Final.MP3", 3, io.BytesIO(b"abc"))
        track = self.catalog.find(track_id)
        track.rename(track.with_name("戦闘・新名.MP3"))
        self.assertEqual(self.catalog.list(), {track_id: "戦闘・新名.MP3"})
        track.write_bytes(b"another file")
        self.assertIsNone(self.catalog.find(track_id))
        track.unlink()
        self.assertEqual(self.catalog.find(track_id).read_bytes(), b"abc")

    def test_invalid_names_sizes_and_partial_data(self):
        for name in ("../a.mp3", "C:\\a.mp3", "NUL.mp3", "CON .mp3", "a.html", "a.mp3."):
            with self.assertRaises(ValueError, msg=name):
                self.catalog.add(name, 1, io.BytesIO(b"x"))
        for size in (0, MAX_IMPORT + 1, 2):
            with self.assertRaises(ValueError):
                self.catalog.add("ok.mp3", size, io.BytesIO(b"x"))
        self.assertEqual(self.catalog.list(), {})
        self.assertEqual(list(self.catalog.tracks.iterdir()), [])

    def test_hardlinked_track_is_not_served(self):
        track_id, _, _ = self.catalog.add("track.mp3", 1, io.BytesIO(b"x"))
        target = self.catalog.find(track_id)
        link = Path(self.data.name) / "elsewhere.mp3"
        link.hardlink_to(target)
        self.assertIsNone(self.catalog.find(track_id))

    @unittest.skipUnless(PACK.is_dir(), "Source-only build")
    def test_bundled_tracks_seed_once_under_stable_ids(self):
        defaults = self.catalog.seed_battle_pack()
        self.assertEqual(set(defaults), {"solo", "party", "alliance", "fishing", "venture", "moghouse", "mount"})
        # (2026-11-26) the extras (Choose to Fight, J's in-game fishing and Ventures tunes) are in the catalog too, under no slot
        listed = self.catalog.list()
        self.assertTrue(set(defaults.values()) <= set(listed))
        extra = sorted(name for track, name in listed.items() if track not in defaults.values())
        # (2026-11-29) the alternative mount theme is an extra without a slot too
        # (0.6.0) and the VSR album's first track, read from the launcher's own file (seeded when the kit has it)
        # (0.9.0) Battle Themes 2 (Alternative 01 per mode) and Resonance of Vana'diel 01-06 + bonus: extras, no slot
        # (0.10.0) Resonance 07 and 08 too
        # (0.13.0) Melodies of Forever Vol. 3-5 and XX, Chains of Creation 02-08 and the Starlight song: extras, no slot
        # (0.19.0) Vol. VI - The Linkshell Calls (3) and Vol. XX's bonus track (1): extras, no slot
        new0130 = [e for e in extra if re.match(r"(Melodies Vol |DISSONANCE 0[2-8] |Launcher Themes - )", e)]
        self.assertEqual(len(new0130), 12 + 7 + 1 + 3 + 1)
        self.assertEqual(sorted(e for e in new0130 if re.match(r"Melodies Vol (VI|XX - Bonus) ", e)),
                         ["Melodies Vol VI - Alliance - When the Third Horn Sounds.mp3",
                          "Melodies Vol VI - Party - Close the Chain.mp3", "Melodies Vol VI - Solo - One Blade Out.mp3",
                          "Melodies Vol XX - Bonus - The First Experiment.mp3"])
        extra = [e for e in extra if e not in new0130]
        # (0.19.0) The Dunes (A008), 01-06: extras, no slot
        dunes = [e for e in extra if e.startswith("THE DUNES ")]
        self.assertEqual(dunes, ["THE DUNES 01 - Party - Do you need it.mp3", "THE DUNES 02 - Back to Camp.mp3",
                                 "THE DUNES 03 - No more MP - call14.mp3",
                                 "THE DUNES 04 - Magicked Skull - Can I have it.mp3", "THE DUNES 05 - Raise - please.mp3",
                                 "THE DUNES 06 - 300 TNL - Just for a short time is fine (Camp Take).mp3"])
        extra = [e for e in extra if e not in dunes]
        # (0.21.0) Boss Chronicles Vol. 01 (A009), 01-04: extras, no slot
        bosses = [e for e in extra if e.startswith("BOSS CHRONICLES 01-")]
        self.assertEqual(bosses, ["BOSS CHRONICLES 01-01 - The Tunnels Have Teeth.mp3", "BOSS CHRONICLES 01-02 - A Throne Built on Sorrow.mp3",
                                  "BOSS CHRONICLES 01-03 - When the Crown Breaks.mp3", "BOSS CHRONICLES 01-04 - VanaSync Boss Victory Fanfare.mp3"])
        extra = [e for e in extra if e not in bosses]
        # (0.22.0) Before the World Awoke (A010), 01-05: extras, no slot
        awoke = [e for e in extra if e.startswith("BEFORE THE WORLD AWOKE ")]
        self.assertEqual(awoke, ["BEFORE THE WORLD AWOKE 01 - The Shore That Waited (Chamber Overture).mp3",
                                 "BEFORE THE WORLD AWOKE 02 - The Sun Goes Down Twice.mp3",
                                 "BEFORE THE WORLD AWOKE 03 - Kaerimichi.mp3",
                                 "BEFORE THE WORLD AWOKE 04 - The Sun Goes Down Twice (Remix).mp3",
                                 "BEFORE THE WORLD AWOKE 05 - The Shore That Waited (Piano Reprise).mp3"])
        # (0.24.0) ÆTHERIS - Hymns Before the Sky (A011), its first hymn: an extra, no slot
        hymns = [e for e in extra if e.startswith("AETHERIS ")]
        self.assertEqual(hymns, ["AETHERIS 01 - Breath (O-ma).mp3"])
        # (0.24.0) Holiday Specials (A006), its second song: an extra, no slot
        holiday = [e for e in extra if e.startswith("Holiday Specials ")]
        self.assertEqual(holiday, ["Holiday Specials 02 - Across the Distance - A Light for Tomorrow (NOX Version).mp3"])
        extra = [e for e in extra if e not in awoke + hymns + holiday]
        # (0.14.0, 0.14.1) Gilded Empire by CANDESCENCE, 01-06 of 12: extras, no slot
        gilded = [e for e in extra if e.startswith("GILDED EMPIRE ")]
        self.assertEqual(gilded, ["GILDED EMPIRE 01 - East of Everything.mp3", "GILDED EMPIRE 02 - Silk and Gold.mp3",
                                  "GILDED EMPIRE 03 - Gilded Empire.mp3", "GILDED EMPIRE 04 - Strings Attached.mp3",
                                  "GILDED EMPIRE 05 - Borrowed Monsters.mp3", "GILDED EMPIRE 06 - Loaded Dice.mp3",
                                  "GILDED EMPIRE 07 - Beneath the Gold.mp3", "GILDED EMPIRE 08 - The City Will Not Fall.mp3",
                                  "GILDED EMPIRE 09 - A Different Tomorrow.mp3", "GILDED EMPIRE 10 - Divine Machinery.mp3",
                                  "GILDED EMPIRE 11 - The Last Wager.mp3", "GILDED EMPIRE 12 - Beyond the Gold.mp3"])
        extra = [e for e in extra if e not in gilded]
        # (0.18.0) Vana After Hours (A007), 01-14: extras, no slot (none of them is a default)
        hours = [e for e in extra if e.startswith("VANA AFTER HOURS ")]
        self.assertEqual(hours, ["VANA AFTER HOURS 01 - Across the Distance.mp3",
                                 "VANA AFTER HOURS 02 - Beyond the Next Hill.mp3",
                                 "VANA AFTER HOURS 03 - Just One More Cast.mp3",
                                 "VANA AFTER HOURS 04 - Plume de Chocobo.mp3", "VANA AFTER HOURS 05 - Dolph-In.mp3",
                                 "VANA AFTER HOURS 06 - HELLO, FOREVER.mp3", "VANA AFTER HOURS 07 - LINK_HEART.mp3",
                                 "VANA AFTER HOURS 08 - The Road We Walked Together.mp3",
                                 "VANA AFTER HOURS 09 - Loaded Dice.mp3", "VANA AFTER HOURS 10 - A Different Tomorrow.mp3",
                                 "VANA AFTER HOURS 11 - Beyond the Gold.mp3", "VANA AFTER HOURS 12 - EMPTY MIRROR.mp3",
                                 "VANA AFTER HOURS 13 - EVERLIGHT.mp3", "VANA AFTER HOURS 14 - ROOTS.mp3"])
        extra = [e for e in extra if e not in hours]
        nox = ["02_Good_Morning_World.mp3", "03 - LINK_HEART.mp3", "04 - The Road We Walked Together.mp3",
               "05 - CHASE THE WIND.mp3", "06 - CRYSTAL LINE.mp3",
               "07 - EMPTY MIRROR.mp3", "08 - EVERLIGHT.mp3"]       # (0.17.0) the last two: the LP is complete
        if (LAUNCHER_DIR / "01_HELLO_FOREVER.mp3").is_file():
            nox.insert(0, "01_HELLO_FOREVER.mp3")
        self.assertEqual([e for e in extra if e in nox], nox)
        extra = [e for e in extra if e not in nox]
        self.assertEqual([e for e in extra if not e.lower().startswith("vsr")],
                         ["Alliance - Alternative 01 - All Banners Rise.mp3",
                          "Choose to Fight (Special Battle Theme XIFO Exclusive).mp3",
                          "DISSONANCE 01 - Faded Memories.mp3",
                          # (0.12.0) the Out of Sync podcast's first episode: an extra without a slot too
                          "Out of Sync - EP 01 - Different Minds, Shared Melodies.mp3",
                          "Party - Alternative 01 - Crossing Blades.mp3",
                          "Plume de Chocobo.mp3", "Resonance 01 - A World Unwritten.mp3",
                          "Resonance 02 - The Weight of a Crown.mp3", "Resonance 03 - Roots.mp3",
                          "Resonance 04 - Built, Not Born.mp3", "Resonance 05 - Against the Grain.mp3",
                          "Resonance 06 - Wonder.mp3", "Resonance 07 - No Wrong Notes.mp3",
                          "Resonance 08 - Somewhere to Belong.mp3",
                          # (0.12.0) the rest of the album
                          "Resonance 09 - The Space Between.mp3", "Resonance 10 - Common Ground.mp3",
                          "Resonance 11 - Resonance.mp3", "Resonance Bonus - XP FARMING (Limit Break).mp3",
                          "Solo - Alternative 01 - One Blade Drawn.mp3"])
        # (2026-11-27) J's activity and Mog House tunes have slots of their own
        self.assertEqual(listed[defaults["fishing"]], "Just One More Cast.mp3")
        self.assertEqual(listed[defaults["venture"]], "Beyond the Next Hill.mp3")
        self.assertEqual(listed[defaults["moghouse"]], "A Place to Call Home (Mog House Theme).mp3")
        original = self.catalog.find(defaults["solo"])
        original.rename(original.with_name("My Solo.mp3"))
        self.assertEqual(self.catalog.seed_battle_pack(), defaults)
        self.assertEqual(self.catalog.find(defaults["solo"]).name, "My Solo.mp3")

    @unittest.skipUnless(PACK.is_dir() and (LAUNCHER_DIR / "01_HELLO_FOREVER.mp3").is_file(), "Needs kit media")
    def test_nox_shares_the_theme_and_does_not_duplicate_it_on_refresh(self):
        import shutil
        press = Path(self.data.name) / "press"
        press.mkdir()
        shutil.copyfile(LAUNCHER_DIR / "01_HELLO_FOREVER.mp3", press / "01_HELLO_FOREVER.mp3")
        shared, sets = load_shared()
        lp, = (s for s in sets if s["id"] == "A005")       # (0.17.1) the LP is A005 (was A006)
        self.assertEqual(lp["name"], "また、ヴァナ・ディールで。｜See You Again in Vana’diel")
        self.assertEqual((lp["artist"], lp["size"], lp["planned"]), ("NØX", 8, []))
        source = launcher_id("01_hello_forever")
        ids = sorted((i for i, t in shared.items() if t["set"] == lp["id"]), key=lambda i: shared[i]["no"])
        for _ in range(2):
            cat = Catalog(Path(self.data.name))
            slots = cat.seed_battle_pack()
            LauncherCollection(cat, press).sync(force=True)
            library = cat.library(shared)
            self.assertEqual(library[source]["replacedBy"], ids[0])
            self.assertTrue(library[source]["unavailable"])
            self.assertNotIn(source, cat.list())
            self.assertTrue(set(ids).issubset(cat.list()))
            self.assertTrue(set(ids).isdisjoint(slots.values()))
            # (0.19.0, J's Title and Artist Consistency handoff) 03, 06 and 07 carry their Japanese titles
            self.assertEqual([(library[i]["no"], library[i]["title"]) for i in ids],
                             [(1, "HELLO, FOREVER!"), (2, "おはよう、世界！ (Good Morning, World!)"),
                              (3, "心をつないで (LINK//HEART)"),
                              (4, "君と歩いた道 (The Road We Walked Together)"), (5, "風を追いかけて (CHASE THE WIND!)"),
                              (6, "クリスタルライン (CRYSTAL LINE)"), (7, "虚ろな鏡 (EMPTY MIRROR)"), (8, "灯火 (EVERLIGHT)")])
            self.assertEqual({library[i]["artist"] for i in ids}, {"NØX"})
            # (0.17.0) every song shows the album's one cover; no song has a picture of its own
            self.assertEqual(lp["art"], "/art/A005/cover.webp")
            self.assertEqual([library[i]["art"] for i in ids], [lp["art"]] * 8)

    def test_every_set_has_one_cover_and_its_tracks_show_it(self):
        """(0.17.0, J's Collection Artwork handoff) gameplay sets, albums and the podcast alike."""
        shared, sets = load_shared()
        by = {s["id"]: s for s in sets}
        for set_id in ("G001", "G002", "G003", "G004", "G005", "G006", "A001", "A002", "A003", "A004", "A005", "A006",
                       "A007", "A008", "A009", "A010", "A011", "P001"):
            self.assertEqual(by[set_id]["art"], "/art/" + set_id + "/cover.webp")
        # (0.18.0) every track shows its set's cover, but for the one track with a picture of its own
        # (0.19.0) and the tracks of the two battle profiles that have a cover of their own: Vol. XX (variant 5, its
        # three themes and its bonus track) and Vol. VI - The Linkshell Calls (variant 6)
        own = {track_id: track["art"] for track_id, track in shared.items() if track["art"] != by[track["set"]]["art"]}
        # (a battle theme carries its "variant"; the bonus track, which has no mode, carries its "volume")
        volume = lambda track: track.get("variant", track.get("volume"))
        profiles = {track_id: "/art/G001/profile-%d.webp" % volume(track) for track_id, track in shared.items()
                    if track["set"] == "G001" and volume(track) in (5, 6)}
        self.assertEqual(sorted(profiles.values()), ["/art/G001/profile-5.webp"] * 4 + ["/art/G001/profile-6.webp"] * 3)
        # (0.22.0) and the five songs of Before the World Awoke (A010), each with a picture of its own
        ep = {track_id: "/art/A010/" + track_id + ".webp" for track_id, track in shared.items() if track["set"] == "A010"}
        self.assertEqual(len(ep), 5)
        # (0.24.0) and the hymn of ÆTHERIS (A011)
        ep.update({track_id: "/art/A011/" + track_id + ".webp" for track_id, track in shared.items() if track["set"] == "A011"})
        self.assertEqual(len(ep), 6)
        self.assertEqual(own, {ROOTS: "/art/A007/" + ROOTS + ".webp", **profiles, **ep})
        # the bonus track is no battle theme: no mode, so no set, default or reset can choose it
        bonus = shared["1142a2df610662628fafe558647c4f4e"]
        self.assertEqual((bonus["set"], bonus["role"], bonus.get("mode"), bonus.get("variant"), bonus["volume"], bonus["bonus"]),
                         ("G001", "battle-bonus", None, None, 5, True))
        self.assertEqual(bonus["album"], "Melodies of Forever: Battle Themes Vol. XX")
        self.assertEqual(profile_cover_url("G001", 5), "/art/G001/profile-5.webp")
        for set_id, variant in (("G001", 0), ("G001", 4), ("G001", 7), ("G002", 5), ("A008", 5), ("G001", "5"),
                                ("G001", True), ("G001", 5.0), ("G001", -5), ("G001", 100), ("../G001", 5), (None, 5),
                                ("G001", None)):
            self.assertEqual(profile_cover_url(set_id, variant), "", (set_id, variant))
        self.assertEqual(cover_url("L001"), "/art/L001/cover.webp")
        for bad in ("A999", "nox", "../A006", "A006/..", "", None, 6):
            self.assertEqual(cover_url(bad), "")

    def test_holiday_specials_holds_the_starlight_song_and_the_albums_run_a001_to_a006(self):
        """(0.17.1, J's Final Album Numbering handoff) Launcher Themes is retired, the ids have no gap."""
        shared, sets = load_shared()
        starlight = "e50fabfc73c43daa5fd49030cb49f165"
        self.assertEqual((shared[starlight]["set"], shared[starlight]["album"], shared[starlight]["no"]),
                         ("A006", "Holiday Specials", 1))
        self.assertEqual(shared[starlight]["art"], "/art/A006/cover.webp")
        self.assertEqual([(s["id"], s["name"]) for s in sets if s["group"] == "album"],
                         # (0.19.0, J's Title and Artist Consistency handoff) the names as J's approved list writes them
                         [("A001", "RESONANCE OF VANA'DIEL"), ("A002", "Straight Outta Vana'diel"),
                          ("A003", "CHAINS OF CREATION"), ("A004", "GILDED EMPIRE"),
                          ("A005", "また、ヴァナ・ディールで。｜See You Again in Vana’diel"), ("A006", "Holiday Specials"),
                          ("A007", "VANA AFTER HOURS"),        # (0.18.0) a new album after them, the next unused id
                          ("A008", "The Dunes"),               # (0.19.0) and the next
                          ("A009", "Melodies of Forever — Boss Chronicles Vol. 01"),       # (0.21.0)
                          ("A010", "Before the World Awoke | 世界が目覚める前に"),      # (0.22.0)
                          ("A011", "ÆTHERIS — Hymns Before the Sky")])      # (0.24.0)
        # (0.21.0) that album says it is never Radio's, for the set and for each of its tracks; no other one does
        self.assertEqual([s["id"] for s in sets if s.get("radio") is False], ["A009"])      # (0.23.0) the EP A010 is on Radio
        self.assertEqual({t["set"] for t in shared.values() if t.get("radio") is False}, {"A009"})
        self.assertEqual(sum("radio" in t for t in shared.values()), 4)
        self.assertFalse(any("splitFrom" in s or s["name"] == "Launcher Themes" for s in sets))
        # (0.19.0) Vana After Hours' recording of Beyond the Gold has the same title now: the album tells them apart
        self.assertEqual({t["set"] for t in shared.values() if t["title"] == "East of Everything"}, {"A004"})
        self.assertEqual(sorted((t["set"], t["album"]) for t in shared.values() if t["title"] == "Beyond the Gold"),
                         [("A004", "GILDED EMPIRE"), ("A007", "VANA AFTER HOURS")])

    def test_a_track_shows_its_own_picture_only_when_its_own_file_is_there(self):
        """(0.18.0, J and NØX's VANA AFTER HOURS handoff) found by the track's id, never by a title or a catalog key."""
        import json
        from unittest import mock
        self.assertEqual(track_cover_url("A007", ROOTS), "/art/A007/" + ROOTS + ".webp")
        for set_id, track_id in (("A006", ROOTS), ("L001", ROOTS), ("A007", "a" * 32), ("A007", ROOTS.upper()),
                                 ("A007", ROOTS + "/.."), ("../A007", ROOTS), ("A007", "cover"), ("A007", ""),
                                 ("A007", None), (None, ROOTS), ("A007", 14)):
            self.assertEqual(track_cover_url(set_id, track_id), "", (set_id, track_id))
        # a catalog that names a picture, or gives another song ROOTS' title, changes nothing: the file decides
        catalog = Path(self.data.name) / "catalog.json"
        catalog.write_text(json.dumps({"sets": [{"id": "A007", "group": "album", "name": "Any name", "tracks": [
            {"no": 1, "id": "b" * 32, "title": "ROOTS (VANA AFTER HOURS)", "art": "/art/A007/" + ROOTS + ".webp"},
            {"no": 2, "id": ROOTS, "title": "Another title", "art": "/art/A001/cover.webp"}]},
            {"id": "A006", "group": "album", "name": "Other", "tracks": [{"no": 1, "id": "c" * 32, "title": "ROOTS"}]}]}),
            encoding="utf-8")
        with mock.patch("server.SHARED", catalog):
            shared, sets = load_shared()
        self.assertEqual(shared["b" * 32]["art"], "/art/A007/cover.webp")
        self.assertEqual(shared[ROOTS]["art"], "/art/A007/" + ROOTS + ".webp")
        self.assertEqual(shared["c" * 32]["art"], "/art/A006/cover.webp")
        self.assertEqual([s["art"] for s in sets], ["/art/A007/cover.webp", "/art/A006/cover.webp"])

    def test_vana_after_hours_is_one_album_of_fourteen_with_three_optional_game_sync_alternatives(self):
        """(0.18.0) A007: the songs in J's order; 02, 03 and 04 are also offered for Ventures, Fishing and Mount Music."""
        import json
        from unittest import mock
        shared, sets = load_shared()
        album, = (s for s in sets if s["id"] == "A007")
        self.assertEqual((album["name"], album["artist"], album["size"], album["planned"], album["group"]),
                         ("VANA AFTER HOURS", "NØX", 14, [], "album"))
        songs = sorted((t for t in shared.values() if t["set"] == "A007"), key=lambda t: t["no"])
        self.assertEqual([t["no"] for t in songs], list(range(1, 15)))
        # (0.19.0, J's Title and Artist Consistency handoff) the album is its own field, not part of a title
        self.assertEqual([t["title"] for t in songs][::13], ["Across the Distance", "ROOTS"])
        self.assertEqual([t["artist"] for t in songs], ["NØX"] * 13 + ["J-NULL × NØX"])
        self.assertTrue(all(t["group"] == "album" and t["role"] == "listening" and t["album"] == "VANA AFTER HOURS"
                            for t in songs))
        self.assertEqual(sorted((t["set"], t["no"], t["alt"]) for t in shared.values() if "alt" in t),
                         [("A007", 2, "venture"), ("A007", 3, "fishing"), ("A007", 4, "mount")])
        # only an album song may be an alternative, and only for one of the three activity slots
        catalog = Path(self.data.name) / "catalog.json"
        catalog.write_text(json.dumps({"sets": [
            {"id": "A001", "group": "album", "name": "Album", "tracks": [
                {"no": 1, "id": "a" * 32, "title": "One", "alt": "mount"}, {"no": 2, "id": "b" * 32, "title": "Two", "alt": "solo"},
                {"no": 3, "id": "c" * 32, "title": "Three", "alt": ["fishing"]}, {"no": 4, "id": "d" * 32, "title": "Four", "alt": "moghouse"}]},
            {"id": "G002", "group": "gameplay", "name": "Fishing", "tracks": [
                {"no": 1, "id": "e" * 32, "title": "Five", "role": "fishing", "alt": "fishing"}]}]}), encoding="utf-8")
        with mock.patch("server.SHARED", catalog):
            odd, _ = load_shared()
        self.assertEqual({track_id[0]: track.get("alt") for track_id, track in odd.items()},
                         {"a": "mount", "b": None, "c": None, "d": None, "e": None})

    @unittest.skipUnless(PACK.is_dir(), "Needs kit media")
    def test_vana_after_hours_is_seeded_once_and_no_default_changes(self):
        """(0.18.0) the 14 files reach the library under their ids; the bundled defaults are the ones they were."""
        shared, _ = load_shared()
        ids = sorted((i for i, t in shared.items() if t["set"] == "A007"), key=lambda i: shared[i]["no"])
        self.assertEqual(len(ids), 14)
        for _ in range(2):          # a second start adds nothing
            cat = Catalog(Path(self.data.name))
            slots = cat.seed_battle_pack()
            self.assertEqual((slots["fishing"], slots["venture"], slots["moghouse"], slots["mount"]),
                             ("637919e33cab000692ebb548c65e41d2", "8996907e7d6ce42800f52a109524551c",
                              "f98c00e87087de1a538dab2f68df7044", "a81fc81a119fc68167cbd5a902bdd059"))
            self.assertTrue(set(ids).isdisjoint(slots.values()))
            listed = cat.list()
            self.assertTrue(set(ids) <= set(listed))
            self.assertEqual(listed[ids[6]], "VANA AFTER HOURS 07 - LINK_HEART.mp3")
            library = cat.library(shared)
            self.assertEqual([(library[i]["no"], library[i]["origin"], library[i]["set"]) for i in ids],
                             [(n, "bundled", "A007") for n in range(1, 15)])
            self.assertEqual(library[ids[6]]["title"], "LINK//HEART")
            self.assertEqual([library[i].get("alt") for i in ids[:5]], [None, "venture", "fishing", "mount", None])
            # the album's cover for 01-13, ROOTS' own picture for 14
            self.assertEqual([library[i]["art"] for i in ids],
                             ["/art/A007/cover.webp"] * 13 + ["/art/A007/" + ROOTS + ".webp"])
            self.assertEqual(sum(1 for t in library.values() if t.get("set") == "A007"), 14)

    def test_an_album_without_a_song_or_an_announced_title_is_not_listed(self):
        import json
        from unittest import mock
        catalog = Path(self.data.name) / "catalog.json"
        catalog.write_text(json.dumps({"sets": [
            {"id": "A001", "group": "album", "name": "Has a song", "tracks": [{"no": 1, "id": "a" * 32, "title": "One"}]},
            {"id": "A002", "group": "album", "name": "Empty", "tracks": []},
            {"id": "A003", "group": "album", "name": "Announced", "tracks": [], "planned": [{"no": 1, "title": "Soon"}]},
            {"id": "G001", "group": "gameplay", "name": "Empty gameplay set", "tracks": []}]}), encoding="utf-8")
        with mock.patch("server.SHARED", catalog):
            shared, sets = load_shared()
        self.assertEqual([s["id"] for s in sets], ["A001", "A003", "G001"])
        self.assertEqual(list(shared), ["a" * 32])

    def test_hidden_import_stays_hidden_when_its_recording_becomes_official(self):
        track, _, _ = self.catalog.add("old.mp3", len(MP3), io.BytesIO(MP3), mp3_only=True)
        self.catalog.set_removed(track, True)
        shared = {track: {"title": "Official song", "group": "album", "role": "listening"}}
        self.assertTrue(self.catalog.library(shared)[track]["removed"])
        self.catalog.set_removed(track, False)
        self.assertNotIn("removed", self.catalog.library(shared)[track])
        self.assertIn(track, self.catalog.list())


class HTTPTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.data.cleanup)
        script = Path(__file__).resolve().parents[1] / "server.py"
        cls.server = subprocess.Popen(
            [sys.executable, str(script), "--port", "0", "--no-open", "--no-bundled",
             "--data", cls.data.name],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        cls.addClassCleanup(cls.shutdown)
        line = cls.server.stdout.readline()
        cls.origin = line.strip().split()[-1]
        cls.port = urlsplit(cls.origin).port

    @classmethod
    def shutdown(cls):
        cls.server.terminate()
        cls.server.communicate(timeout=5)

    def request(self, path, method="GET", headers=None, payload=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            conn.request(method, path, body=payload, headers=headers or {})
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            conn.close()

    def test_origin_rebinding_path_and_content_guards(self):
        self.assertEqual(self.request("/", headers={"Host": "outside.example"})[0], 403)
        self.assertEqual(self.request("/", headers={"Origin": "null"})[0], 403)
        self.assertEqual(self.request("/api/tracks", "POST")[0], 403)
        self.assertEqual(self.request("/media/../../server.py")[0], 404)
        self.assertEqual(self.request("/media/%2e%2e%2fserver.py")[0], 404)
        self.assertEqual(self.request("/server.py")[0], 404)
        status, headers, _ = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Cache-Control"], "no-store")

    def test_packaged_art_only(self):
        self.assertIn("img-src 'self'", self.request("/")[1]["Content-Security-Policy"])
        # (0.17.0) the only pictures served: each set's cover.webp
        for set_id in ("A001", "A004", "A005", "A006", "A007", "A008", "A009", "A010", "A011", "G001", "L001", "P001"):
            status, headers, payload = self.request("/art/" + set_id + "/cover.webp")
            self.assertEqual((status, headers["Content-Type"]), (200, "image/webp"))
            self.assertEqual(payload, (PACK.parent / "app/art" / set_id / "cover.webp").read_bytes())
        # (0.18.0) and the one picture of a single track, at its id: ROOTS (VANA AFTER HOURS)
        roots = "/art/A007/" + ROOTS + ".webp"
        status, headers, payload = self.request(roots)
        self.assertEqual((status, headers["Content-Type"]), (200, "image/webp"))
        self.assertEqual(payload, (PACK.parent / "app" / roots[1:]).read_bytes())
        self.assertNotEqual(payload, (PACK.parent / "app/art/A007/cover.webp").read_bytes())
        # (0.19.0) and the two battle profile covers, at their variant: Vol. XX (5) and Vol. VI (6)
        for variant in (5, 6):
            status, headers, payload = self.request("/art/G001/profile-%d.webp" % variant)
            self.assertEqual((status, headers["Content-Type"]), (200, "image/webp"))
            self.assertEqual(payload, (PACK.parent / "app/art/G001" / ("profile-%d.webp" % variant)).read_bytes())
            self.assertNotEqual(payload, (PACK.parent / "app/art/G001/cover.webp").read_bytes())
        for gone in ("/art/nox/Album_Cover.png", "/art/nox/05_CHASE_THE_WIND.png", "/art/A999/cover.webp", "/art/A012/cover.webp",
                     # (0.19.0) a profile cover only where its own file is, under its one address
                     "/art/G001/profile-0.webp", "/art/G001/profile-4.webp", "/art/G001/profile-7.webp",
                     "/art/G001/profile-05.webp", "/art/G001/profile-5.png", "/art/G001/profile-5.webp/x",
                     "/art/G001/profile-.webp", "/art/G001/profile-555.webp", "/art/G001/profile--5.webp",
                     "/art/G002/profile-5.webp", "/art/A008/profile-5.webp", "/art/g001/profile-5.webp",
                     "/art/G001/../G001/profile-5.webp", "/art/G001/profile-5", "/art/G001/Profile-5.webp",
                     "/art/A008/cover_360.webp", "/art/A008/cover.png",
                     "/art/A006/cover.png", "/art/A006/../../server.py", "/art/nox/../../server.py",
                     "/art/A006/cover.webp/x", "/art/a006/cover.webp",
                     # (0.18.0) a track picture only where its own file is: not under another set, another id, another
                     # spelling or another kind of file, and never a way out of the art folder
                     "/art/A006/" + ROOTS + ".webp", "/art/A007/" + "a" * 32 + ".webp", "/art/A007/" + ROOTS.upper() + ".webp",
                     "/art/A007/" + ROOTS + ".png", "/art/A007/" + ROOTS + ".webp/x", "/art/A007/" + ROOTS,
                     "/art/A007/" + ROOTS[:31] + ".webp", "/art/A007/../A007/" + ROOTS + ".webp",
                     "/art/A007/..%2f..%2fserver.py", "/art/A007/14.webp", "/art/A007/roots.webp"):
            self.assertEqual(self.request(gone)[0], 404, gone)

    def upload(self, name, payload):
        import json
        headers = {"Origin": self.origin, "X-VanaSync": "1", "X-Filename": quote(name),
                   "Content-Type": "application/octet-stream"}
        status, _, body = self.request("/api/tracks", "POST", headers, payload)
        return status, json.loads(body)

    def post(self, path, record):
        import json
        headers = {"Origin": self.origin, "X-VanaSync": "1", "Content-Type": "application/json"}
        status, _, body = self.request(path, "POST", headers, json.dumps(record).encode())
        return status, json.loads(body)

    def test_unicode_upload_and_media_range_requests(self):
        name = "出陣・Battle.Mix.MP3"
        payload = MP3[:4] + b"123456"
        status, record = self.upload(name, payload)
        self.assertEqual(status, 201)
        self.assertEqual(record["filename"], name)
        path = "/media/" + record["id"]
        self.assertEqual(self.request(path, "HEAD")[2], b"")
        status, headers, body = self.request(path, headers={"Range": "bytes=6-7"})
        self.assertEqual((status, headers["Content-Range"], body), (206, "bytes 6-7/10", b"34"))
        self.assertEqual(self.request(path, headers={"Range": "bytes=-2"})[2], b"56")
        self.assertEqual(self.request(path, headers={"Range": "bytes=12-"})[0], 416)

    def test_only_real_mp3s_are_imported(self):
        # (2026-11-27, J's Radio handoff) new imports: MP3 only, checked by content, with a clear answer
        for name, payload, message in (("song.wav", b"RIFF....WAVE", "Only MP3 files can be added"),
                                       ("renamed.mp3", b"RIFF....WAVEfmt " + bytes(64), "Not an MP3 file"),
                                       ("text.mp3", b"invalid audio test bytes", "Not an MP3 file")):
            status, record = self.upload(name, payload)
            self.assertEqual((status, record["error"]), (400, message), name)

    def test_tags_are_read_kept_and_corrected_and_the_same_song_is_one_track(self):
        import json
        song = id3("Sky\u2019s Edge (Live)", "Nox & JØ", "First Light", "3/11")
        status, record = self.upload("sky (1).mp3", song)
        self.assertEqual(status, 201)
        self.assertEqual(record["tags"], {"title": "Sky\u2019s Edge (Live)", "artist": "Nox & JØ",
                                          "album": "First Light", "track": "3/11"})
        self.assertFalse(record["existed"])
        again = self.upload("sky copy.mp3", song)[1]
        self.assertEqual((again["id"], again["existed"]), (record["id"], True))
        library = json.loads(self.request("/api/library")[2])
        entry = library["tracks"][record["id"]]
        self.assertEqual((entry["origin"], entry["title"], entry["artist"], entry["role"]),
                         ("import", "Sky\u2019s Edge (Live)", "Nox & JØ", ""))
        status, _ = self.post("/api/meta", {"id": record["id"], "edit": {"artist": "NOX"}, "listening": True})
        self.assertEqual(status, 200)
        entry = json.loads(self.request("/api/library")[2])["tracks"][record["id"]]
        self.assertEqual((entry["title"], entry["artist"], entry["role"], entry["tagged"]["artist"]),
                         ("Sky\u2019s Edge (Live)", "NOX", "listening", "Nox & JØ"))
        # no tags at all: nothing is made up
        bare = self.upload("bare.mp3", MP3 + b"bare")[1]
        entry = json.loads(self.request("/api/library")[2])["tracks"][bare["id"]]
        self.assertEqual((entry["title"], entry["artist"]), ("", ""))
        self.assertEqual(self.post("/api/meta", {"id": "0" * 32, "listening": True})[0], 400)

    def test_now_playing_file(self):
        status, record = self.post("/api/nowplaying", {"enabled": True, "text": "A Place \u2014 jnull\n\x07"})
        self.assertEqual(status, 200)
        self.assertEqual(Path(record["file"]).read_text(encoding="utf-8"), "A Place \u2014 jnull\n")
        self.post("/api/nowplaying", {"enabled": True, "text": ""})
        self.assertEqual(Path(record["file"]).read_text(encoding="utf-8"), "")


class TagTest(unittest.TestCase):
    def test_versions_and_fallbacks(self):
        self.assertEqual(tags.read_tags(io.BytesIO(id3("T", "A", version=4))),
                         {"title": "T", "artist": "A", "album": "", "track": ""})
        v1 = MP3 + b"TAG" + b"Old Song".ljust(30, b"\0") + b"Someone".ljust(30, b"\0") + bytes(30 + 4 + 28) + b"\0\x07\0"
        self.assertEqual(tags.read_tags(io.BytesIO(v1)),
                         {"title": "Old Song", "artist": "Someone", "album": "", "track": "7"})
        self.assertTrue(tags.is_mp3(io.BytesIO(id3("T"))))
        self.assertFalse(tags.is_mp3(io.BytesIO(b"ID3\x03\0\0\0\0\0\x10" + bytes(16))))   # a tag and nothing after it

    @unittest.skipUnless(PACK.is_dir(), "Source-only build")
    def test_bundled_files_are_mp3s(self):
        for path in PACK.glob("*.mp3"):
            with path.open("rb") as handle:
                self.assertTrue(tags.is_mp3(handle), path.name)


class SharedCatalogTest(unittest.TestCase):
    def test_every_bundled_track_has_one_numbered_set(self):
        import json
        shared, sets = load_shared()
        manifest = json.loads(PACK.with_suffix(".json").read_text(encoding="utf-8"))
        bundled = [manifest[s]["sha256"][:32] for s in ("solo", "party", "alliance")] + \
                  [e["sha256"][:32] for e in manifest["extras"]]
        self.assertEqual(sorted(bundled), sorted(shared))
        # (0.17.1) the albums run A001 to A006: Launcher Themes is retired, Holiday Specials is A006
        self.assertEqual([s["id"] for s in sets], ["G001", "G002", "G003", "G004", "G005", "G006", "A001", "A002", "A003",
                                                   "A004", "A005", "A006", "A007", "A008", "A009", "A010", "A011", "P001"])    # (0.18.0) A007, (0.19.0) A008
        # gameplay sets hold gameplay tracks; (0.6.0) the VSR album (A002) holds listening music only
        # (0.12.0) a podcast series (P###) holds episodes only
        kinds = {"A": "album", "P": "podcast"}
        self.assertTrue(all(t["group"] == kinds.get(t["set"][0], "gameplay") and t["role"] for t in shared.values()))
        self.assertTrue(all((t["role"] == "episode") == (t["group"] == "podcast") for t in shared.values()))
        self.assertTrue(all(t["no"] >= 1 and t["title"] and t["artist"] for t in shared.values()))


if __name__ == "__main__":
    unittest.main()


class ReleasesTest(unittest.TestCase):
    """(0.8.0, J's Growing Album Library handoff) when album songs first became playable here: the NEW badge and the
    one-time notice"""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        self.addCleanup(self.dir.cleanup)

    @staticmethod
    def album(*ids, **extra):
        return {i: {"group": "album", "origin": "bundled", **extra} for i in ids}

    def test_first_run_seeds_existing_songs_quietly(self):
        fresh, pending = Releases(self.root).update(self.album("a" * 32, "b" * 32), now=1000)
        self.assertEqual(pending, [])
        self.assertFalse(any(v["isNew"] for v in fresh.values()))

    def test_a_new_song_is_new_for_seven_days_and_announced_once(self):
        Releases(self.root).update(self.album("a" * 32), now=1000)
        tracks = self.album("a" * 32, "c" * 32)
        fresh, pending = Releases(self.root).update(tracks, now=2000)
        self.assertTrue(fresh["c" * 32]["isNew"])
        self.assertEqual(fresh["c" * 32]["firstAvailable"], 2000)
        self.assertEqual(pending, ["c" * 32])
        Releases(self.root).announced(["c" * 32])
        fresh, pending = Releases(self.root).update(tracks, now=3000)     # a restart: still NEW, never announced again
        self.assertTrue(fresh["c" * 32]["isNew"])
        self.assertEqual(pending, [])
        later = 2000 + NEW_DAYS * 86400
        fresh, _ = Releases(self.root).update(tracks, now=later - 1)
        self.assertTrue(fresh["c" * 32]["isNew"])
        fresh, _ = Releases(self.root).update(tracks, now=later)
        self.assertFalse(fresh["c" * 32]["isNew"])
        fresh, _ = Releases(self.root).update(tracks, now=2500)            # the clock set back: the badge stays gone
        self.assertFalse(fresh["c" * 32]["isNew"])
        self.assertEqual(fresh["c" * 32]["firstAvailable"], 2000, "never reset")

    def test_hidden_launcher_and_gameplay_songs_are_not_releases(self):
        Releases(self.root).update({}, now=1000)
        tracks = {**self.album("d" * 32, removed=True), **self.album("e" * 32, unavailable=True),
                  "f" * 32: {"group": "gameplay", "origin": "bundled"}, "1" * 32: {"group": "album", "origin": "import"}}
        fresh, pending = Releases(self.root).update(tracks, now=2000)
        self.assertEqual((fresh, pending), ({}, []))

    def test_a_song_an_update_brought_is_new_even_on_the_first_start_of_the_record(self):
        releases = Releases(self.root)
        releases.arrived = {"c" * 32}
        fresh, pending = releases.update(self.album("a" * 32, "c" * 32), now=1000)
        self.assertEqual(pending, ["c" * 32])
        self.assertTrue(fresh["c" * 32]["isNew"])
        self.assertFalse(fresh["a" * 32]["isNew"])

    def test_a_damaged_record_starts_over_quietly(self):
        (self.root / "releases.json").write_text("{not json", encoding="utf-8")
        fresh, pending = Releases(self.root).update(self.album("a" * 32), now=1000)
        self.assertEqual(pending, [])
