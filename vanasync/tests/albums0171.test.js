// (0.17.1, J's Final Album Numbering handoff, 24 Dec) The album ids run A001 to A006: Launcher Themes (the old A004) is
// retired, Gilded Empire A005 -> A004, the NØX LP A006 -> A005, Holiday Specials A007 -> A006. Three ids now name a
// different album than before, so settings saved before that are moved over once (core.js: finalAlbums, catalogVersion).
import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, existsSync } from "node:fs";
import { CATALOG_VERSION, finalAlbums, offerNewAlbums, queueOf, radioPool, settings } from "../app/core.js";

const catalog = JSON.parse(readFileSync(new URL("../catalog.json", import.meta.url), "utf8"));
const byId = Object.fromEntries(catalog.sets.map(s => [s.id, s]));
const idsOf = set => byId[set].tracks.map(t => t.id);
const GILDED = idsOf("A004"), LP = idsOf("A005"), STARLIGHT = idsOf("A006");
// the library the player builds from the catalog (albums only: enough for Radio and Playlist Mode)
// (0.18.0) These tests are about the renumbering, so their library is the six albums of 0.17.1. Vana After Hours (A007)
// came later and is offered to Radio like any new album: tests/afterhours0180.test.js, with these same settings.
const at0171 = s => s.group === "album" && s.id <= "A006";
const library = { sets: catalog.sets.filter(at0171).map(s => ({ id: s.id, group: "album", name: s.name })),
  tracks: Object.fromEntries(catalog.sets.filter(at0171).flatMap(s => s.tracks.map(t =>
    [t.id, { set: s.id, group: "album", role: "listening", origin: "bundled", no: t.no, title: t.title }]))) };
const sorted = list => [...list].sort();

test("the albums are A001 to A006, each one the album J approved, with nothing left of the old numbering", () => {
  const listed = catalog.sets.filter(s => s.group === "album").map(s => [s.id, s.name, s.tracks.length]);
  assert.deepEqual(listed.slice(0, 6), [
    // (0.19.0, J's Title and Artist Consistency handoff) the names as J's approved list writes them
    ["A001", "RESONANCE OF VANA'DIEL", 12], ["A002", "Straight Outta Vana'diel", 10], ["A003", "CHAINS OF CREATION", 8],
    ["A004", "GILDED EMPIRE", 12], ["A005", "また、ヴァナ・ディールで。｜See You Again in Vana’diel", 8],
    ["A006", "Holiday Specials", 2]]);      // (0.24.0) its second song: Across the Distance — A Light for Tomorrow (NØX Version)
  // (0.18.0) A007 is a new album, Vana After Hours: the next unused id, never the old Holiday Specials or Launcher Themes
  // (0.19.0) and A008, The Dunes, the next one after it
  assert.deepEqual(listed.slice(6), [["A007", "VANA AFTER HOURS", 14], ["A008", "The Dunes", 6],
    ["A009", "Melodies of Forever — Boss Chronicles Vol. 01", 4],      // (0.21.0)
    ["A010", "Before the World Awoke | 世界が目覚める前に", 5],      // (0.22.0)
    ["A011", "ÆTHERIS — Hymns Before the Sky", 1]]);      // (0.24.0)
  assert.equal(catalog.sets.some(s => s.name === "Launcher Themes" || "splitFrom" in s), false);
  assert.equal(catalog.version, 4);
  // the songs are the ones they always were: ids come from the files, the renumbering did not touch them
  assert.equal(GILDED[0], "6f0cfb2c0e08f80f1f42b6d36116a58e");                      // East of Everything
  assert.deepEqual(byId.A004.tracks.map(t => t.no), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]);
  assert.equal(byId.A004.tracks[11].title.startsWith("Beyond the Gold"), true);
  assert.deepEqual(LP.slice(0, 1).concat(LP.slice(6)), ["2a387f0e825feff9fa43374e7c6fa514",
    "c4d64554ffeec24a1e3c85af55a2532f", "433a89f3698067c89bf33972f50b4326"]);          // 01, 07, 08
  assert.deepEqual(STARLIGHT, ["e50fabfc73c43daa5fd49030cb49f165", "849b388316038f2c2331f332345839ea"]);      // (0.24.0) and the New Year song
  // 84, Vana After Hours' 14, and 0.19.0's ten (The Dunes 6, Vol. VI 3, Vol. XX's bonus)
  assert.equal(new Set(catalog.sets.flatMap(s => s.tracks.map(t => t.id))).size, 119);      // (0.22.0) the EP's five, (0.24.0) ÆTHERIS' first hymn and Holiday Specials' New Year song
});

test("each final id shows its own album's cover; Resonance has the new square one", () => {
  const sha = id => createHash("sha256").update(readFileSync(new URL("../app/art/" + id + "/cover.webp", import.meta.url))).digest("hex");
  assert.equal(sha("A001"), "89bbafcabb63f2a96e0a372c8f9a06429e97c5bdc9ab2be8c36fa3a551e825b0");   // J's square Resonance
  assert.equal(sha("A004"), "40cf32c2d89560a946fb029dc088f26f22c7e7897696f8d19a36406f82622af0");   // Gilded Empire's
  assert.equal(sha("A005"), "868862e4dac2178d36a32d7f8bc63b827457b9e2d1e889db96001c2a73bfc0ac");   // the NØX LP's
  assert.equal(sha("A006"), "b333371fc957d73f048810a525aa08dd721e31657a8765c80b9811f10aafb0f2");   // Starlight Celebration Special
  // (0.18.0) app/art/A007 was gone after the renumbering; it is Vana After Hours' folder now (afterhours0180.test.js)
  assert.equal(existsSync(new URL("../app/art/A007/cover.webp", import.meta.url)), true);
  const head = readFileSync(new URL("../app/art/A001/cover.webp", import.meta.url));
  assert.equal(head.length, 581488);
});

// Settings as the released player (0.16.1, kit v0.5.7) saved them: A004 Launcher Themes (Starlight), A005 Gilded Empire,
// A006 the NØX LP. No catalogVersion.
const released = () => ({ listen: "playlist", active: "set:A005",
  radio: ["L001", "A001", "A004", "A005", "A006", "mine"], radioKnown: ["A001", "A002", "A003", "A004", "A005", "A006"],
  albumOrder: { A002: [...idsOf("A002")].reverse(), A004: STARLIGHT, A005: [...GILDED].reverse(), A006: [...LP].reverse() } });

test("settings from the released player: every choice follows its album, not the id", () => {
  const raw = released(), before = JSON.stringify(raw);
  const now = settings(raw);
  assert.equal(JSON.stringify(raw), before);                    // the saved values are only read
  assert.equal(now.catalogVersion, CATALOG_VERSION);
  // Radio: Resonance, Gilded Empire, the LP and the Starlight album were ticked, and still are; A002/A003 were not
  assert.deepEqual(sorted(now.radio), ["A001", "A004", "A005", "A006", "L001", "mine"]);
  assert.deepEqual(sorted(now.radioKnown), ["A001", "A002", "A003", "A004", "A005", "A006"]);
  assert.deepEqual(sorted(radioPool(now, library)), sorted([...idsOf("A001"), ...GILDED, ...LP, ...STARLIGHT]));
  // Playlist Mode was on Gilded Empire, and still is; its shuffled order came with it
  assert.equal(now.active, "set:A004");
  assert.deepEqual(queueOf(now, library), [...GILDED].reverse());
  assert.deepEqual(now.albumOrder, { A002: [...idsOf("A002")].reverse(), A004: [...GILDED].reverse(),
    A005: [...LP].reverse(), A006: STARLIGHT });
  // nothing new is offered: Holiday Specials is the Starlight album these settings already knew
  assert.equal(offerNewAlbums(now, library), false);
});

test("an album that was unticked stays unticked, whichever id it has now", () => {
  // Gilded Empire and Launcher Themes unticked, the LP ticked
  const now = settings({ radio: ["A006"], radioKnown: ["A001", "A002", "A003", "A004", "A005", "A006"] });
  assert.deepEqual(now.radio, ["A005"]);                         // the LP only
  assert.deepEqual(sorted(radioPool(now, library)), sorted(LP));
  assert.equal(offerNewAlbums(now, library), false);
  assert.deepEqual(now.radio, ["A005"]);                         // Gilded Empire (A004) and Holiday Specials (A006) stay out
  // the other way round: only Launcher Themes ticked -> only Holiday Specials
  const only = settings({ radio: ["A004"], radioKnown: ["A004", "A005", "A006"] });
  assert.deepEqual(only.radio, ["A006"]);
  assert.deepEqual(sorted(radioPool(only, library)), sorted(STARLIGHT));
});

test("Playlist Mode: each old album id lands on the same album", () => {
  const land = active => settings({ active }).active;
  assert.equal(land("set:A004"), "set:A006");                    // Launcher Themes -> Holiday Specials (its one song)
  assert.equal(land("set:A005"), "set:A004");                    // Gilded Empire
  assert.equal(land("set:A006"), "set:A005");                    // the NØX LP
  assert.equal(land("set:A007"), "set:A006");                    // Holiday Specials as 0.17.0 named it
  for (const same of ["set:A001", "set:A002", "set:A003", "set:L001", "set:G001"]) assert.equal(land(same), same);
  assert.deepEqual(queueOf(settings({ active: "set:A004" }), library), STARLIGHT);
  assert.deepEqual(queueOf(settings({ active: "set:A006" }), library), LP);
});

// Settings as the unreleased 0.17.0 left them: it added Holiday Specials as A007 and carried the Launcher Themes choice
// over itself; the stale A004 entries are still there.
test("settings from 0.17.0: Holiday Specials' own choice wins over the stale Launcher Themes one", () => {
  const known = ["A001", "A002", "A003", "A004", "A005", "A006", "A007"];
  // the listener unticked Holiday Specials in 0.17.0; the old A004 tick is still in the list
  const off = settings({ radio: ["A004", "A005", "A006"], radioKnown: known, active: "set:A007",
    albumOrder: { A004: ["a".repeat(32)], A007: STARLIGHT } });
  assert.deepEqual(sorted(off.radio), ["A004", "A005"]);           // Gilded Empire and the LP; not Holiday Specials
  assert.deepEqual(sorted(off.radioKnown), ["A001", "A002", "A003", "A004", "A005", "A006"]);
  assert.equal(off.active, "set:A006");
  assert.deepEqual(off.albumOrder, { A006: STARLIGHT });         // 0.17.0's order, not the stale one
  assert.equal(offerNewAlbums(off, library), false);
  assert.equal(off.radio.includes("A006"), false);
  // ticked in 0.17.0, no stale entry: ticked now
  const on = settings({ radio: ["A007"], radioKnown: known });
  assert.deepEqual(on.radio, ["A006"]);
});

test("moved once: saving and loading again, or changing one setting, moves nothing a second time", () => {
  const first = settings(released());
  const again = settings(JSON.parse(JSON.stringify(first)));
  assert.deepEqual(again, first);
  assert.equal(finalAlbums(first), first);                       // already final: handed back as it is
  const changed = settings({ ...first, profile: "forever", fade: 2 });     // how the player applies a changed setting
  assert.deepEqual([changed.active, sorted(changed.radio), changed.albumOrder], [first.active, sorted(first.radio), first.albumOrder]);
  // settings that already carry the mark keep their ids: A004 is Gilded Empire, not the old Launcher Themes
  const today = settings({ radio: ["A004", "A005", "A006"], radioKnown: ["A004", "A005", "A006"], active: "set:A004",
    albumOrder: { A005: LP }, catalogVersion: CATALOG_VERSION });
  assert.deepEqual([today.active, today.radio, today.albumOrder], ["set:A004", ["A004", "A005", "A006"], { A005: LP }]);
  assert.deepEqual(queueOf(today, library), GILDED);
});

test("a fresh install and odd saved values: marked, nothing invented, nothing thrown", () => {
  const fresh = settings({});
  assert.equal(fresh.catalogVersion, CATALOG_VERSION);
  assert.deepEqual([fresh.radio, fresh.radioKnown, fresh.albumOrder], [[], [], {}]);
  for (const odd of [{ radio: "A005", radioKnown: null, albumOrder: [], active: 7 }, { albumOrder: null, active: "set:" },
    { radio: [5, null, "A005", "A005", "nope"], radioKnown: [{}, "A007"], albumOrder: { A005: "x", A006: [LP[0], 3] } }]) {
    const out = settings(odd);
    assert.equal(out.catalogVersion, CATALOG_VERSION);
    assert.ok(out.radio.every(id => /^[GAL]\d{3}$/.test(id) || id === "mine"));
  }
  assert.deepEqual(settings({ radio: [5, null, "A005", "A005", "nope"] }).radio, ["A004"]);
  assert.deepEqual(settings({ albumOrder: { A005: "x", A006: [LP[0], 3] } }).albumOrder, { A005: [LP[0]] });
  // playlists, hidden songs and slots go by song id: a playlist of LP songs is the same playlist after the move
  const lists = settings({ playlists: [{ id: "pfav", name: "Favourites", tracks: [LP[7], GILDED[0], STARLIGHT[0]] }],
    active: "pl:pfav", radio: ["A006"] });
  assert.deepEqual(lists.playlists[0].tracks, [LP[7], GILDED[0], STARLIGHT[0]]);
  assert.equal(lists.active, "pl:pfav");
});

test("a listener who never had Launcher Themes gets Holiday Specials offered once, like any new album", () => {
  const old = settings({ radio: ["A001"], radioKnown: ["A001", "A002", "A003"] });      // from before 0.13.0
  assert.equal(offerNewAlbums(old, library), true);
  assert.deepEqual(sorted(old.radioKnown), ["A001", "A002", "A003", "A004", "A005", "A006"]);
  assert.deepEqual(sorted(old.radio), ["A001", "A004", "A005", "A006"]);
  assert.equal(offerNewAlbums(old, library), false);
});
