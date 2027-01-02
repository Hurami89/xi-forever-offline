// (0.18.0, J and NØX's VANA AFTER HOURS final album handoff, 25 Dec) Vana After Hours: album A007, 14 songs.
// One album, in Playlist Mode and Radio like every album. Three of its songs are also optional Game Sync alternatives
// (Ventures 02, Fishing 03, Mount Music 04): never defaults. ROOTS (14) shows its own picture while it plays; every
// list and the other 13 songs show the album's cover.
// (0.19.0, J's Title and Artist Consistency handoff, 25 Dec) The album is VANA AFTER HOURS and its titles no longer end
// in "(VANA AFTER HOURS)": the album is its own field. 13 is EVERLIGHT, ROOTS is credited J-NULL × NØX. Ids, files,
// order, pictures and every behaviour below are as they were; the handoff's titles (OLDER) stay search aliases.
import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { CATALOG_VERSION, CombatState, THEME_SLOTS, albumLine, albumView, offerNewAlbums, profileTrack, queueOf,
  radioEligible, radioPool, releaseNoticeText, select, settings, slotThemes } from "../app/core.js";
import { mediaPlan, planKey } from "../app/media.js";

const here = name => new URL("../" + name, import.meta.url);
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const catalog = JSON.parse(readFileSync(here("catalog.json"), "utf8"));
const pack = JSON.parse(readFileSync(here("battle-pack.json"), "utf8"));
const album = catalog.sets.find(s => s.id === "A007");
const ids = album.tracks.map(t => t.id);
const sorted = list => [...list].sort();

// J's approved titles (approved-title-map.csv, 25 Dec): number, song title, artist; and the manifest's sha256 of each MP3
const TABLE = [
  [1, "Across the Distance", "NØX"], [2, "Beyond the Next Hill", "NØX"],
  [3, "Just One More Cast", "NØX"], [4, "Plume de Chocobo", "NØX"],
  [5, "Dolph-In", "NØX"], [6, "HELLO, FOREVER!", "NØX"],
  [7, "LINK//HEART", "NØX"],
  [8, "君と歩いた道 (The Road We Walked Together)", "NØX"],
  [9, "Loaded Dice", "NØX"], [10, "A Different Tomorrow", "NØX"],
  [11, "Beyond the Gold", "NØX"], [12, "EMPTY MIRROR", "NØX"],
  [13, "EVERLIGHT", "NØX"], [14, "ROOTS", "J-NULL × NØX"]];
// the titles of the album's own handoff (README, section 5): search aliases since 0.19.0
const OLDER = [
  "Across the Distance (VANA AFTER HOURS)", "Beyond the Next Hill (VANA AFTER HOURS)", "Just One More Cast (VANA AFTER HOURS)",
  "Plume de Chocobo (VANA AFTER HOURS)", "Dolph-In (VANA AFTER HOURS)", "HELLO, FOREVER! (VANA AFTER HOURS)",
  "LINK//HEART (VANA AFTER HOURS)", "君と歩いた道 (The Road We Walked Together) (VANA AFTER HOURS)",
  "Loaded Dice (VANA AFTER HOURS)", "A Different Tomorrow (VANA AFTER HOURS)", "Beyond the Gold (VANA AFTER HOURS)",
  "EMPTY MIRROR (VANA AFTER HOURS)", "灯火 (EVERLIGHT) (VANA AFTER HOURS)", "ROOTS (VANA AFTER HOURS)"];
const SHA = [
  "4a21965dcf1ca239ad77fda25ee0e964df40fbca2c4f91e92edc67e6de18d109",
  "94a5cbc975a77dfde2a15f8d9230583b2a7908f411230d44613950ef3e56bf2a",
  "a6f8ad4b70a8d02188ab5bdf00df7d68f5869ae6cb84053bb2f64a61a941e4b5",
  "b4af954373a9a81048d13cb0d5d88f3068daff89669facf02559bd1f98185e9d",
  "a1c6be6c1e8b720c329f7fbf458e5dfaee6644cd3c4b4baa9bc3950ac67f8803",
  "9044990c521c8423cbde91f6bd154bc61f3ccbb4197af451ddc5157568efcdb7",
  "ceaa3fc96a9aad3f7b99913d3b962466edc928590530450b24f8ee40220789a5",
  "8b4cdeeef286fa93b1afa09bf6ee9e96edcd2ced1a98b39d1af9b9c48a783f7a",
  "502a6075734ffb2a05b0c089588127026bd3c58600511e69410351a539b2bd80",
  "9dc2bb19be0b35d7d1bd7f200412247b09895218f8482724834a562806c7128c",
  "4feac13299337b562038de54ba97f8116afc8e11bd56c1014cc72c0095397179",
  "4245628ed3ddbdfe670c42cc2dc61e6406f456ac019e21fe8cccceb99b27c413",
  "8d7c039b92a4ec98e78d50bd92cc908d126a87fcc37fc1e65855e4064b9f9217",
  "ee1fc0bc282b12c3ab856c543003e59be6a9e450286ba0f77a3c471358d02295"];
const ROOTS = SHA[13].slice(0, 32);
// the bundled defaults, as they were before this album (battle-pack.json's slots)
const DEFAULTS = { fishing: "637919e33cab000692ebb548c65e41d2", venture: "8996907e7d6ce42800f52a109524551c",
  moghouse: "f98c00e87087de1a538dab2f68df7044", mount: "a81fc81a119fc68167cbd5a902bdd059" };
const ORIGINAL_PLUME = "f6cd2a40ef24480b49617cb31cdc9cef";       // G005 02, the mount theme that was already an alternative

// The library as the player gets it from server.py (load_shared): every set, a track's role, an album song's "alt",
// and its picture: its own file when app/art/<set>/<id>.webp exists, else the set's cover.
function library() {
  const group = s => s.group === "album" || s.group === "podcast" ? s.group : "gameplay";
  const cover = s => "/art/" + s.id + "/cover.webp";
  const own = (s, t) => existsSync(here("app/art/" + s.id + "/" + t.id + ".webp")) ? "/art/" + s.id + "/" + t.id + ".webp" : "";
  const tracks = {};
  for (const s of catalog.sets) for (const t of s.tracks) {
    tracks[t.id] = { set: s.id, group: group(s), no: t.no, title: t.title, artist: t.artist, origin: "bundled",
      album: group(s) === "gameplay" ? s.album || "" : s.name, art: own(s, t) || cover(s),
      role: t.role || (group(s) === "album" ? "listening" : group(s) === "podcast" ? "episode" : "") };
    if (s.radio === false) tracks[t.id].radio = false;        // (0.21.0) as server.py says it
    if (group(s) === "album" && THEME_SLOTS.includes(t.alt)) tracks[t.id].alt = t.alt;
  }
  return { tracks, sets: catalog.sets.map(s => ({ id: s.id, group: group(s), name: s.name, size: s.size || 0,
    planned: s.planned || [], art: cover(s) })) };
}

test("one album, A007 Vana After Hours: 14 songs in J's order, with his titles and artists", () => {
  assert.equal(catalog.sets.filter(s => s.id === "A007" || /after hours/i.test(s.name || "")).length, 1);
  assert.deepEqual([album.group, album.name, album.artist, album.size, album.planned], ["album", "VANA AFTER HOURS", "NØX", 14, []]);
  assert.deepEqual(album.tracks.map(t => [t.no, t.title, t.artist]), TABLE);
  // (0.19.0) the older titles and ROOTS' first credit are still found by a search
  album.tracks.forEach((t, i) => assert.ok(t.aliases.includes(OLDER[i]), OLDER[i]));
  assert.ok(album.tracks[13].aliases.includes("JØ × NØX"));
  assert.deepEqual(ids, SHA.map(s => s.slice(0, 32)));                       // the id is the audio, as for every bundled song
  // the next unused id then: the albums before it are where they were ((0.19.0) and The Dunes, A008, follows it)
  assert.deepEqual(catalog.sets.filter(s => s.group === "album").map(s => s.id),
    ["A001", "A002", "A003", "A004", "A005", "A006", "A007", "A008", "A009", "A010", "A011"]);     // (0.21.0) Boss Chronicles Vol. 01, (0.22.0) the EP, (0.24.0) ÆTHERIS
  // a display title is never a file name: // stays //, the Japanese titles stay, ROOTS carries no credit in its title
  assert.equal(album.tracks[6].title.includes("__"), false);
  assert.equal(album.tracks[13].title.includes("NØX"), false);
  // nothing here names a picture: a track's own picture is a file found by its id (see the artwork test)
  for (const t of album.tracks) assert.deepEqual(["art", "cover", "picture", "image"].filter(k => k in t), [], t.title);
  assert.deepEqual(["art", "cover", "picture", "image"].filter(k => k in album), []);
});

test("each song is one bundled file with the handoff's bytes, registered once, and none is a default", () => {
  SHA.forEach((digest, i) => {
    const entries = pack.extras.filter(e => e.sha256 === digest);
    assert.equal(entries.length, 1, TABLE[i][1]);
    assert.deepEqual(Object.keys(entries[0]).sort(), ["file", "sha256"]);     // no "slot" (not a default), no "from"
    assert.match(entries[0].file, new RegExp("^VANA AFTER HOURS " + String(i + 1).padStart(2, "0") + " - [ -~]+\\.mp3$"));
    assert.equal(/[<>:"/\\|?*]/.test(entries[0].file), false);
    assert.equal(sha(readFileSync(here("battle-pack/" + entries[0].file))), digest, entries[0].file);
  });
  assert.equal(pack.extras.filter(e => e.file.startsWith("VANA AFTER HOURS ")).length, 14);
  assert.equal(new Set(pack.extras.map(e => e.file.toLowerCase())).size, pack.extras.length);
  // no second record of a song anywhere: every id once in the whole catalog, and these 14 only in this album
  const every = catalog.sets.flatMap(s => s.tracks.map(t => [t.id, s.id]));
  assert.equal(new Set(every.map(([id]) => id)).size, every.length);
  assert.equal(every.length, 119);                    // (0.24.0: Holiday Specials' New Year song 1) (0.24.0: ÆTHERIS 1) (0.22.0: the EP 5) (0.21.0: Boss Chronicles 4) (0.19.0: 98 then, plus The Dunes 6, Vol. VI 3, Vol. XX's bonus 1)
  assert.deepEqual([...new Set(every.filter(([id]) => ids.includes(id)).map(([, set]) => set))], ["A007"]);
  // the bundled defaults are the ones they were
  const slots = Object.fromEntries(pack.extras.filter(e => e.slot).map(e => [e.slot, e.sha256.slice(0, 32)]));
  assert.deepEqual(slots, DEFAULTS);
  assert.deepEqual([pack.solo, pack.party, pack.alliance].map(e => e.sha256.slice(0, 32)),
    ["78d5829eb5edc85aaea418f897e9e4bc", "371d6059e3fd4ac4601d02feede4d9c2", "2b914a51e1d9fdf0cc804fe65ac950c7"]);
});

test("Playlist Mode and the album view: 14 of 14, in order", () => {
  const lib = library();
  const view = albumView(lib.sets.find(s => s.id === "A007"), lib);
  assert.deepEqual([view.main, view.playable, view.bonus, view.upcoming, view.missing], [ids, ids, [], [], []]);
  assert.equal(view.progress, "14 of 14 tracks available");
  // (settings of today: without the mark, "A007" is read as 0.17.0's Holiday Specials and moved to A006, see below)
  assert.deepEqual(queueOf(settings({ active: "set:A007", catalogVersion: CATALOG_VERSION }), lib), ids);
  assert.equal(settings({ active: "set:A007" }).active, "set:A006");
  assert.equal(albumLine(ids[0], lib), "VANA AFTER HOURS  ·  01 / 14");
  assert.equal(albumLine(ROOTS, lib), "VANA AFTER HOURS  ·  14 / 14");
});

test("Radio: all 14 are ordinary Radio songs; the album is offered once and an untick stays", () => {
  const lib = library();
  for (const id of ids) assert.equal(radioEligible(lib.tracks[id]), true, lib.tracks[id].title);
  const fresh = settings({});
  assert.equal(offerNewAlbums(fresh, lib), true);
  assert.equal(fresh.radio.includes("A007"), true);
  const pool = radioPool(fresh, lib);
  assert.equal(new Set(pool).size, pool.length);                              // one Radio entry per song
  assert.deepEqual(pool.filter(id => ids.includes(id)), sorted(ids));         // the three alternatives and ROOTS too
  assert.equal(releaseNoticeText(ids, lib), "14 new songs available — VANA AFTER HOURS");
  // a hidden song stays out
  lib.tracks[ids[4]].removed = true;
  assert.equal(radioPool(fresh, lib).includes(ids[4]), false);
  delete lib.tracks[ids[4]].removed;
  // the listener unticks it: it stays unticked after a restart, and is not offered again
  fresh.radio = fresh.radio.filter(id => id !== "A007");
  const again = settings(JSON.parse(JSON.stringify(fresh)));
  assert.equal(offerNewAlbums(again, lib), false);
  assert.equal(radioPool(again, lib).some(id => ids.includes(id)), false);
});

test("settings from the released player and from 0.17.0: the old choices stay, the albums added since are offered once", () => {
  const lib = library();
  const set = id => catalog.sets.find(s => s.id === id).tracks.map(t => t.id);
  // the released player (0.16.1): A004 Launcher Themes, A005 Gilded Empire, A006 the NØX LP; Gilded Empire unticked
  const released = settings({ listen: "playlist", active: "set:A006", radio: ["A001", "A006", "mine"],
    radioKnown: ["A001", "A002", "A003", "A004", "A005", "A006"],
    playlists: [{ id: "pfav", name: "Favourites", tracks: [set("A005")[7], set("A001")[2]] }] });
  assert.deepEqual([released.active, sorted(released.radio)], ["set:A005", ["A001", "A005", "mine"]]);   // moved over once
  assert.equal(offerNewAlbums(released, lib), true);
  // (0.19.0: The Dunes, A008, is offered the same way)
  assert.deepEqual(sorted(released.radio), ["A001", "A005", "A007", "A008", "A010", "A011", "mine"]);  // Gilded Empire (A004) is still out
  assert.deepEqual(sorted(released.radioKnown), ["A001", "A002", "A003", "A004", "A005", "A006", "A007", "A008", "A010", "A011"]);
  assert.equal(released.active, "set:A005");
  assert.deepEqual(released.playlists[0].tracks, [set("A005")[7], set("A001")[2]]);
  assert.equal(offerNewAlbums(released, lib), false);
  // 0.17.0 (never released) called Holiday Specials A007. The listener unticked it there: Holiday Specials (A006 now)
  // stays unticked, and the A007 of today is a different, new album that is offered like any other.
  const older = settings({ radio: ["A005"], radioKnown: ["A001", "A002", "A003", "A004", "A005", "A006", "A007"],
    active: "set:A007", albumOrder: { A007: set("A006") } });
  assert.deepEqual([older.radio, older.active, older.albumOrder], [["A004"], "set:A006", { A006: set("A006") }]);
  assert.equal(older.radioKnown.includes("A007"), false);
  assert.equal(offerNewAlbums(older, lib), true);
  assert.deepEqual(sorted(older.radio), ["A004", "A007", "A008", "A010", "A011"]);
  // settings of today keep A007 as it is: nothing moves it, and its shuffled order and Playlist Mode choice stay
  const today = settings({ radio: ["A007"], radioKnown: ["A007"], active: "set:A007", albumOrder: { A007: [ids[3], ids[0]] },
    catalogVersion: CATALOG_VERSION });
  assert.deepEqual([today.radio, today.radioKnown, today.active, today.albumOrder],
    [["A007"], ["A007"], "set:A007", { A007: [ids[3], ids[0]] }]);
  assert.deepEqual(queueOf(today, lib).slice(0, 3), [ids[3], ids[0], ids[1]]);
  assert.equal(CATALOG_VERSION, 2);                    // no id was reused or renumbered for this album
});

test("Game Sync: Ventures, Fishing and Mount Music each list one more optional theme, with the slot's own themes", () => {
  const lib = library();
  const all = Object.keys(lib.tracks);
  // the catalog marks exactly these three, in this album
  assert.deepEqual(catalog.sets.flatMap(s => s.tracks.filter(t => "alt" in t).map(t => [s.id, t.no, t.alt])),
    [["A007", 2, "venture"], ["A007", 3, "fishing"], ["A007", 4, "mount"]]);
  assert.deepEqual(THEME_SLOTS, ["fishing", "venture", "mount"]);
  assert.deepEqual(slotThemes(lib, "venture", all, DEFAULTS.venture), [DEFAULTS.venture, ids[1]]);
  assert.deepEqual(slotThemes(lib, "fishing", all, DEFAULTS.fishing), [DEFAULTS.fishing, ids[2]]);
  // Mount Music already had an alternative (the original Plume de Chocobo): it stays, before the new one
  assert.deepEqual(slotThemes(lib, "mount", all, DEFAULTS.mount), [DEFAULTS.mount, ORIGINAL_PLUME, ids[3]]);
  assert.deepEqual(slotThemes(lib, "mount", all).slice(0, 2).sort(), [DEFAULTS.mount, ORIGINAL_PLUME].sort());
  // no other slot gains anything, and no other song of the album is a theme
  for (const slot of ["moghouse", "solo", "party", "alliance", "exploration", "cutscene", "ambience", "", null])
    assert.deepEqual(slotThemes(lib, slot, all, DEFAULTS.moghouse), [], String(slot));
  const themes = THEME_SLOTS.flatMap(slot => slotThemes(lib, slot, all, DEFAULTS[slot]));
  assert.deepEqual(themes.filter(id => ids.includes(id)).sort(), [ids[1], ids[2], ids[3]].sort());
  // only what can be played is listed, once: a hidden song, a song the page cannot play, a repeated id, odd input
  lib.tracks[ids[2]].removed = true;
  assert.deepEqual(slotThemes(lib, "fishing", all, DEFAULTS.fishing), [DEFAULTS.fishing]);
  delete lib.tracks[ids[2]].removed;
  assert.deepEqual(slotThemes(lib, "fishing", all.filter(id => id !== ids[2]), DEFAULTS.fishing), [DEFAULTS.fishing]);
  assert.deepEqual(slotThemes(lib, "fishing", [...all, ids[2], "nope"], DEFAULTS.fishing), [DEFAULTS.fishing, ids[2]]);
  assert.deepEqual([slotThemes(null, "fishing", all), slotThemes(lib, "fishing", null), slotThemes({}, "mount", [ids[3]])], [[], [], []]);
  // they stay ordinary album songs
  for (const id of [ids[1], ids[2], ids[3]])
    assert.deepEqual([lib.tracks[id].group, lib.tracks[id].role, radioEligible(lib.tracks[id])], ["album", "listening", true]);
});

test("Game Sync: choosing an alternative plays it, choosing the default again plays the default, and nothing else changes", () => {
  const lib = library();
  const ctx = { defaults: DEFAULTS, library: lib };
  const NOW = 1000;
  const game = flags => { const state = new CombatState(); state.update({ ...state.game, ...flags }, 0); return state; };
  const heard = (prefs, flags) => { const first = select(prefs, game(flags), NOW, false, ctx).stack[0]; return [first.key, first.id]; };
  // a player as the page sets it up: every activity slot holds its bundled default
  const prefs = settings({ listen: "game", slots: { ...DEFAULTS } });
  assert.deepEqual([prefs.slots.fishing, prefs.slots.venture, prefs.slots.mount], [DEFAULTS.fishing, DEFAULTS.venture, DEFAULTS.mount]);
  const cases = [["fishing", { fishing: true }, ids[2]], ["venture", { venture: true }, ids[1]], ["mount", { mount: true }, ids[3]]];
  for (const [slot, flags, alternative] of cases) {
    assert.deepEqual(heard(prefs, flags), ["activity/" + slot, DEFAULTS[slot]], slot + ": the default, untouched by the update");
    prefs.slots[slot] = alternative;                                           // the listener picks the VANA AFTER HOURS one
    assert.deepEqual(heard(settings(JSON.parse(JSON.stringify(prefs))), flags), ["activity/" + slot, alternative], slot);
    assert.equal(profileTrack(prefs, slot, ctx), alternative);
    // the other two slots are as they were
    for (const [other, otherFlags] of cases) if (other !== slot)
      assert.equal(heard(prefs, otherFlags)[1], prefs.slots[other], other + " while " + slot + " is changed");
    prefs.slots[slot] = DEFAULTS[slot];                                        // and goes back
    assert.deepEqual(heard(prefs, flags), ["activity/" + slot, DEFAULTS[slot]], slot + ": back on the default");
  }
  // the order of the triggers is the one it was: fishing, then a mount, then the Ventures window
  for (const slot of THEME_SLOTS) prefs.slots[slot] = cases.find(c => c[0] === slot)[2];
  assert.equal(heard(prefs, { fishing: true, mount: true, venture: true })[0], "activity/fishing");
  assert.equal(heard(prefs, { mount: true, venture: true })[0], "activity/mount");
  assert.equal(heard(prefs, { venture: true })[0], "activity/venture");
  assert.equal(heard(prefs, { fishing: true, engaged: true })[0].startsWith("activity/"), false);     // a fight still wins
  // chosen by hand (Listen to: Fishing / Venture / Mount) plays the same choice
  for (const slot of THEME_SLOTS)
    assert.deepEqual(heard({ ...prefs, listen: slot }, {}), ["activity/" + slot, prefs.slots[slot]]);
  // and a fresh player has nothing assigned by this album: the slots are empty until the page gives them the defaults
  assert.deepEqual(THEME_SLOTS.map(slot => settings({}).slots[slot]), ["", "", ""]);
});

test("artwork: the album's cover in every list and for 01-13; ROOTS shows its own picture only while it plays", () => {
  const files = readdirSync(here("app/art/A007")).sort();
  assert.deepEqual(files, ["cover.webp", ROOTS + ".webp"].sort());
  for (const [name, digest] of [["cover.webp", "e7b378a463e088b551456995cb04e68259786849aa477109f49de61fff80ec62"],
    [ROOTS + ".webp", "8564fe9e12f54800a477f0f285a23faa02941dbd64a84b537ff252f66d93d496"]]) {
    const bytes = readFileSync(here("app/art/A007/" + name));
    assert.equal(bytes.subarray(0, 4).toString("latin1") + bytes.subarray(8, 12).toString("latin1"), "RIFFWEBP", name);
    assert.ok(bytes.length < 600000, name + " is " + bytes.length + " bytes");
    assert.equal(sha(bytes), digest, name);
  }
  // ROOTS' is the only picture of a single track in the player: every other set folder holds its cover and nothing else
  // ((0.19.0) G001 also holds the covers of two battle profiles, Vol. XX and Vol. VI: a profile's cover, not a track's)
  // ((0.22.0) and Before the World Awoke, A010: a picture for each of its five songs, awoke0220.test.js)
  for (const folder of readdirSync(here("app/art")).filter(name => !["A007", "A010", "A011"].includes(name)))
    assert.deepEqual(readdirSync(here("app/art/" + folder)).sort(),
      folder === "G001" ? ["cover.webp", "profile-5.webp", "profile-6.webp"] : ["cover.webp"], folder);
  assert.equal(readdirSync(here("app/art")).flatMap(f => readdirSync(here("app/art/" + f))).filter(n => /^[a-f0-9]{32}\.webp$/.test(n)).length, 7);
  const lib = library();
  const cover = "/art/A007/cover.webp", roots = "/art/A007/" + ROOTS + ".webp";
  assert.equal(lib.sets.find(s => s.id === "A007").art, cover);               // album cards, the chooser, the library
  assert.deepEqual(ids.map(id => lib.tracks[id].art), [...Array(13).fill(cover), roots]);
  // what Windows Now Playing is given, as the page builds it: the playing track's own picture
  const told = id => mediaPlan({ enabled: true, listen: "playlist", keys: true, session: true, canNext: true, canPrevious: true,
    track: { title: lib.tracks[id].title, artist: lib.tracks[id].artist, album: lib.tracks[id].album, art: lib.tracks[id].art } });
  const picture = id => told(id).metadata.artwork[0].src;
  const gilded = catalog.sets.find(s => s.id === "A004").tracks[0].id;
  // 13 -> ROOTS -> 01 -> another album -> ROOTS: the picture follows the song each time, and Windows is told each time
  assert.deepEqual([ids[12], ROOTS, ids[0], gilded, ROOTS].map(picture),
    [cover, roots, cover, "/art/A004/cover.webp", roots]);
  assert.notEqual(planKey(told(ROOTS)), planKey(told(ids[12])));
  assert.notEqual(planKey(told(ROOTS)), planKey(told(ids[0])));
  // Radio plays the same records, so it shows the same pictures
  assert.equal(mediaPlan({ enabled: true, listen: "radio", keys: true, session: true,
    track: { title: "ROOTS", artist: "J-NULL × NØX", album: "VANA AFTER HOURS", art: lib.tracks[ROOTS].art } })
    .metadata.artwork[0].src, roots);
});

// ---------- the page's own menu code (app/app.js), run here on stand-ins for the page ----------
// app.js needs a browser, so its menu functions are taken from the file as they are and given a stand-in <select>,
// <optgroup> and Option. Everything they call in core.js is the real code.
import * as core from "../app/core.js";

function pageMenus(state) {
  const source = readFileSync(here("app/app.js"), "utf8");
  const fn = name => {
    const start = source.indexOf("\nfunction " + name + "(");
    assert.ok(start >= 0, "app.js: function " + name);
    return source.slice(start + 1, source.indexOf("\n}\n", start) + 2);
  };
  const line = name => {
    const found = source.match(new RegExp("\\nconst " + name + " = [^\\n]+;\\n"));
    assert.ok(found, "app.js: const " + name);
    return found[0];
  };
  const fields = {};
  const stand = {
    Option: function (label, value) { this.label = label; this.value = value; },
    document: { createElement: tag => ({ tag, label: "", children: [], append(...list) { this.children.push(...list); } }) },
    $: id => fields[id] ??= { children: [], value: undefined, replaceChildren(...list) { this.children = list; } },
    state, ...core };
  const code = "let { library, catalog, defaults, prefs } = state;\n" + line("BATTLE_SLOTS") + line("THEME_GROUPS")
    + ["option", "keptChoice", "titleOf", "trackOptions", "battleOptions", "themeGroups", "renderAssignments", "renderMountPick"]
      .map(fn).join("\n") + "\nreturn { renderAssignments, renderMountPick };";
  const names = Object.keys(stand).filter(name => /^[A-Za-z_$][\w$]*$/.test(name));
  const made = new Function(...names, code)(...names.map(name => stand[name]));
  return { ...made, fields };
}
// a menu as plain rows: ["label", value] for an option, ["# group label", [rows]] for a group
const rows = list => list.map(e => e.tag === "optgroup" ? ["# " + e.label, rows(e.children)] : [e.label, e.value]);
const values = list => list.flatMap(e => e.tag === "optgroup" ? values(e.children) : [e.value]);

function page(change = () => {}) {
  const lib = library();
  const catalogOfFiles = Object.fromEntries(Object.keys(lib.tracks).map(id => [id, id + ".mp3"]));
  const defaults = { ...DEFAULTS, solo: "78d5829eb5edc85aaea418f897e9e4bc", party: "371d6059e3fd4ac4601d02feede4d9c2",
    alliance: "2b914a51e1d9fdf0cc804fe65ac950c7" };
  const state = { library: lib, catalog: catalogOfFiles, defaults, prefs: settings({ slots: { ...defaults } }) };
  change(state);
  return { state, ...pageMenus(state) };
}

test("the page: Track assignments lists Fishing, Ventures and Mount Music themes first, and loses or doubles no track", () => {
  const { state, renderAssignments, fields } = page();
  renderAssignments();
  const lib = state.library;
  // (0.19.0) an album song's line names its album after the song: a title alone no longer says which album it is from
  // (0.19.1, NØX) "Artist – Title | Album"
  const label = id => lib.tracks[id].artist + " – " + lib.tracks[id].title + " | " + lib.tracks[id].album;
  // every track the plain list offered: all but station promos and podcast episodes
  const offered = Object.keys(lib.tracks).filter(id => !["commercial", "episode"].includes(lib.tracks[id].role)).sort();
  const expected = { fishing: ["Fishing themes", [DEFAULTS.fishing, ids[2]]], venture: ["Venture themes", [DEFAULTS.venture, ids[1]]],
    mount: ["Mount themes", [DEFAULTS.mount, ORIGINAL_PLUME, ids[3]]] };
  for (const [slot, [name, themes]] of Object.entries(expected)) {
    const menu = rows(fields["slot-" + slot].children);
    assert.deepEqual(menu[0], ["Unassigned", ""], slot);
    assert.deepEqual(menu[1], ["# " + name, themes.map(id => [label(id), id])], slot);
    assert.equal(menu[2][0], "# Other music", slot);
    assert.equal(menu.length, 3, slot);
    const listed = values(fields["slot-" + slot].children).slice(1);
    assert.deepEqual([...listed].sort(), offered, slot + ": every track once");
    assert.equal(fields["slot-" + slot].value, DEFAULTS[slot], slot + ": the choice is shown as it was");
  }
  assert.deepEqual(rows(fields["slot-fishing"].children)[1][1].map(r => r[0]),
    ["J-NULL × NØX – Just One More Cast (Fishing Theme) | Melodies of Forever", "NØX – Just One More Cast | VANA AFTER HOURS"]);
  // the menus that have no themes of their own are the plain list they were; the battle menus keep their own groups
  for (const slot of ["moghouse", "ambience", "exploration", "cutscene"]) {
    const menu = fields["slot-" + slot].children;
    assert.equal(menu.some(e => e.tag === "optgroup"), false, slot);
    assert.deepEqual(values(menu).slice(1).sort(), offered, slot);
  }
  assert.deepEqual(rows(fields["slot-solo"].children).filter(r => r[0].startsWith("# ")).map(r => r[0]),
    ["# Battle themes (Melodies of Forever)", "# Other music"]);
  assert.deepEqual(values(fields["slot-solo"].children).slice(1).sort(), offered);
});

test("the page: Mount Music shows the recommended theme, the game's own, the other mount themes, then the rest", () => {
  const { state, renderMountPick, fields } = page();
  renderMountPick();
  const lib = state.library;
  const menu = rows(fields["mount-pick"].children);
  assert.deepEqual(menu.slice(0, 2), [[lib.tracks[DEFAULTS.mount].title + " (recommended)", "default"],
    ["The game's own mount music", "native"]]);
  assert.deepEqual(menu[2], ["# Mount themes", [["J-NULL × NØX – Plume de Chocobo (Mount Theme) | Melodies of Forever", ORIGINAL_PLUME],
    ["NØX – Plume de Chocobo | VANA AFTER HOURS", ids[3]]]]);
  assert.equal(menu[3][0], "# Other music");
  assert.equal(menu.length, 4);
  // the same choices as the plain list had: the recommended one only as "default", every other track once
  const offered = Object.keys(lib.tracks).filter(id => !["commercial", "episode"].includes(lib.tracks[id].role) && id !== DEFAULTS.mount);
  assert.deepEqual(values(fields["mount-pick"].children).sort(), ["default", "native", ...offered].sort());
  // what the menu shows as chosen: the default, the alternative, the game's own
  assert.equal(fields["mount-pick"].value, "default");
  state.prefs.slots.mount = ids[3];
  renderMountPick();
  assert.equal(fields["mount-pick"].value, ids[3]);
  state.prefs.slots.mount = "";
  renderMountPick();
  assert.equal(fields["mount-pick"].value, "native");
  // a choice that is no longer playable is kept and named, after the groups
  state.prefs.slots.mount = "f".repeat(32);
  renderMountPick();
  assert.deepEqual(rows(fields["mount-pick"].children).at(-1), ["Missing file (choice kept)", "f".repeat(32)]);
});

test("the page: without any other theme for a slot, its menu is the plain list it was before", () => {
  // a library from before this album and without the original Plume de Chocobo: nothing to group
  const { state, renderAssignments, renderMountPick, fields } = page(state => {
    for (const id of [...ids, ORIGINAL_PLUME]) { delete state.library.tracks[id]; delete state.catalog[id]; }
    delete state.defaults.fishing;                    // and a kit that names no fishing default at all
  });
  renderAssignments();
  renderMountPick();
  assert.equal(fields["mount-pick"].children.some(e => e.tag === "optgroup"), false);
  assert.deepEqual(rows(fields["mount-pick"].children).slice(0, 2).map(r => r[1]), ["default", "native"]);
  assert.equal(values(fields["mount-pick"].children).includes(DEFAULTS.mount), false);
  // Ventures still has its one theme, the default: a group of one, then the rest
  assert.deepEqual(rows(fields["slot-venture"].children)[1][1].map(r => r[1]), [DEFAULTS.venture]);
  // Fishing has its bundled tune by its role even when the kit names no default
  assert.deepEqual(rows(fields["slot-fishing"].children)[1][1].map(r => r[1]), [DEFAULTS.fishing]);
  assert.equal(new Set(values(fields["slot-fishing"].children)).size, values(fields["slot-fishing"].children).length);
});
