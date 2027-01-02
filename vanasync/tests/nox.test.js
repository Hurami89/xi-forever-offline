import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { activeQueue, albumLine, albumView, offerNewAlbums, queueOf, radioPool, remapReplaced,
  settings, shuffleRound } from "../app/core.js";

const catalog = JSON.parse(readFileSync(new URL("../catalog.json", import.meta.url), "utf8"));
// (0.17.1) the LP's id is A005 since the albums were renumbered (it was A006)
const albums = catalog.sets.filter(s => s.id === "A005");
const album = albums[0];
const ids = album.tracks.map(t => t.id);
const theme = catalog.replacements.find(r => r.launcher === "01_hello_forever");
const legacy = "a".repeat(32);

function fixture() {
  const tracks = { [legacy]: { set: "L001", role: "listening", group: "album", origin: "launcher",
    unavailable: true, replacedBy: theme.by } };
  for (const t of [...album.tracks].reverse())
    tracks[t.id] = { ...t, origin: "bundled", group: album.group, set: album.id, role: "listening" };
  return { tracks, sets: albums };
}

test("NØX has one album and all eight tracks in numeric order, with no empty rows", () => {
  const lib = fixture();
  assert.equal(albums.length, 1);
  assert.equal(theme.by, ids[0]);
  assert.equal(new Set(ids).size, 8);
  assert.deepEqual(albumView(album, lib).main, ids);
  assert.deepEqual(albumView(album, lib).upcoming, []);
  assert.equal(albumView(album, lib).progress, "8 of 8 tracks available");
  assert.deepEqual(queueOf({ active: "set:A005" }, lib), ids);
  assert.ok(albumLine(ids[2], lib).startsWith(album.name));
  // (0.19.0, J's Title and Artist Consistency handoff, 25 Dec) 03, 06 and 07 carry their Japanese titles, and all
  // eight are credited NØX; the older titles and NOX stay search aliases
  assert.equal(album.tracks[2].title, "心をつないで (LINK//HEART)");
  assert.ok(album.tracks[2].aliases.includes("LINK//HEART"));
  // (0.16.1) 04-06; it stays one album with one name; NOX and NØX are the same artist
  assert.deepEqual(album.tracks.map(t => t.no), [1, 2, 3, 4, 5, 6, 7, 8]);
  assert.deepEqual(album.tracks.slice(3).map(t => t.title),
    ["君と歩いた道 (The Road We Walked Together)", "風を追いかけて (CHASE THE WIND!)", "クリスタルライン (CRYSTAL LINE)",
      "虚ろな鏡 (EMPTY MIRROR)", "灯火 (EVERLIGHT)"]);       // (0.17.0) 07-08: the LP is complete
  assert.deepEqual(album.tracks.map(t => t.artist), Array(8).fill("NØX"));
  assert.ok(album.tracks.every(t => t.aliases.includes("NOX")));
  assert.ok(album.tracks[5].aliases.includes("CRYSTAL LINE") && album.tracks[6].aliases.includes("EMPTY MIRROR"));
  assert.deepEqual(album.planned, []);
  assert.equal(album.size, 8);
  assert.equal(album.artist, "NØX");
  assert.equal(album.name, "また、ヴァナ・ディールで。｜See You Again in Vana’diel");
  assert.equal(catalog.sets.filter(s => (s.name || "").includes("See You Again")).length, 1);
});

test("NOX joins Radio once, respects opt-outs across a reload and uses normal shuffle", () => {
  const lib = fixture();
  // settings of today (catalogVersion) that already know Gilded Empire (A004); the LP is new to them
  const prefs = settings({ radio: ["L001"], radioKnown: ["A004"], catalogVersion: 2 });
  const mode = prefs.listen;
  assert.ok(offerNewAlbums(prefs, lib));
  assert.equal(prefs.listen, mode);
  assert.deepEqual(radioPool(prefs, lib), [...ids].sort());
  const round = shuffleRound(radioPool(prefs, lib), ids[0], () => 0.95);
  assert.notEqual(round[0], ids[0]);
  assert.deepEqual(round.sort(), [...ids].sort());
  lib.tracks[ids[1]].removed = true;
  assert.deepEqual(radioPool(prefs, lib), ids.filter(i => i !== ids[1]).sort());
  assert.deepEqual(activeQueue(ids, lib), ids.filter(i => i !== ids[1]));
  prefs.radio = ["L001"];
  const again = settings(JSON.parse(JSON.stringify(prefs)));
  assert.equal(offerNewAlbums(again, lib), false);
  assert.deepEqual(radioPool(again, lib), []);
});

test("HELLO, FOREVER! has one playlist entry even with a legacy launcher reference", () => {
  const prefs = { playlists: [{ tracks: [legacy, ids[0], ids[2]] }] };
  assert.equal(remapReplaced(prefs, fixture()), true);
  assert.equal(remapReplaced(prefs, fixture()), false);
  assert.deepEqual(prefs.playlists[0].tracks, [ids[0], ids[2]]);
});

// (0.17.0, J's Collection Artwork handoff) one cover per set, never a picture of a single song
test("no set and no track in the catalog names a picture of its own", () => {
  for (const set of catalog.sets) {
    assert.equal("art" in set, false, set.id);
    for (const track of set.tracks) assert.equal("art" in track, false, set.id + " " + track.no);
  }
});

test("every set has its cover file, and nothing else is left in the art folder's set folders", () => {
  for (const id of [...catalog.sets.map(s => s.id), "L001"]) {
    const bytes = readFileSync(new URL("../app/art/" + id + "/cover.webp", import.meta.url));
    assert.equal(bytes.subarray(0, 4).toString("latin1"), "RIFF", id);
    assert.equal(bytes.subarray(8, 12).toString("latin1"), "WEBP", id);
    assert.ok(bytes.length < 600000, id + " is " + bytes.length + " bytes");
  }
});

test("A Starlight to Remember is in Holiday Specials, once, with the id it always had", () => {
  const starlight = "e50fabfc73c43daa5fd49030cb49f165";
  const homes = catalog.sets.filter(s => s.tracks.some(t => t.id === starlight)).map(s => s.id);
  assert.deepEqual(homes, ["A006"]);       // (0.17.1) Holiday Specials is A006
  const holiday = catalog.sets.find(s => s.id === "A006");
  assert.equal(holiday.group, "album");
  assert.equal(holiday.name, "Holiday Specials");
  assert.deepEqual(holiday.tracks.map(t => [t.no, t.title, t.artist]), [[1, "A Starlight to Remember", "DISSØNANCE"],
    [2, "Across the Distance — A Light for Tomorrow (NØX Version)", "NØX"]]);      // (0.24.0) the New Year song, a recording of its own
  // (0.17.1) the old Launcher Themes album is retired: no set of that name. (0.18.0) A007 is a new album, Vana After Hours
  assert.equal(catalog.sets.some(s => s.name === "Launcher Themes" || "splitFrom" in s), false);
  assert.deepEqual(catalog.sets.filter(s => s.id === "A007").map(s => s.name), ["VANA AFTER HOURS"]);
  // the launcher's copy is still replaced by this record, so the song is listed once
  assert.equal(catalog.replacements.find(r => r.launcher === "starlight_a_starlight_to_remember").by, starlight);
});
