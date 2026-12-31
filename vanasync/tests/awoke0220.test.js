// (0.22.0) J-NULL and NØX's EP Before the World Awoke: five songs, their album (A010), their pictures, and (0.23.0) Radio.
import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { offerNewAlbums, queueOf, radioEligible, radioPool, releaseNoticeText, settings, BATTLE_SETS } from "../app/core.js";

const here = path => new URL("../" + path, import.meta.url);
const catalog = JSON.parse(readFileSync(here("catalog.json"), "utf8")), pack = JSON.parse(readFileSync(here("battle-pack.json"), "utf8"));
const album = catalog.sets.find(s => s.id === "A010"), ids = album.tracks.map(t => t.id);
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const library = { sets: catalog.sets.map(({ tracks, ...s }) => s), tracks: Object.fromEntries(catalog.sets.flatMap(s =>
  s.tracks.map(t => [t.id, { ...t, set: s.id, group: s.group, album: s.name, origin: "bundled",
    role: t.role || (s.group === "album" ? "listening" : ""), ...(s.radio === false ? { radio: false } : {}) }]))) };

test("five recordings in J's order, with his titles and the delivered bytes", () => {
  assert.deepEqual([album.name, album.artist, album.size, album.radio ?? true],
    ["Before the World Awoke | 世界が目覚める前に", "J-NULL × NØX", 5, true]);      // (0.23.0) on Radio: J-NULL and Hurami, 30 Dec
  assert.deepEqual(album.tracks.map(t => t.title), ["The Shore That Waited — 帰る場所 (Chamber Overture)", "The Sun Goes Down Twice",
    "帰り道", "The Sun Goes Down Twice (Remix)", "The Shore That Waited — 帰る場所 (Piano Reprise)"]);
  assert.ok(album.tracks[1].aliases.includes("Lost on Purpose") && album.tracks[2].aliases.includes("Kaerimichi"));
  const files = pack.extras.filter(e => e.file.startsWith("BEFORE THE WORLD AWOKE "));
  assert.deepEqual(files.map(e => e.sha256.slice(0, 32)), ids);
  for (const e of files) {
    assert.match(e.file, /^[ -~]+\.mp3$/);
    assert.equal("slot" in e, false);
    assert.equal(sha(readFileSync(here("battle-pack/" + e.file))), e.sha256);
  }
});

test("a picture for each song, and the album's cover", () => {
  assert.deepEqual(readdirSync(here("app/art/A010")).sort(), ["cover.webp", ...ids.map(id => id + ".webp")].sort());
  assert.equal(new Set(readdirSync(here("app/art/A010")).map(f => sha(readFileSync(here("app/art/A010/" + f))))).size, 6);
  for (const id of ids) assert.ok(existsSync(here("app/art/A010/" + id + ".webp")));
});

test("it plays when picked and on Radio (offered once, an untick stays); battle sets and older albums are as they were", () => {
  assert.deepEqual(queueOf(settings({ active: "set:A010" }), library), ids);
  const prefs = settings({});
  offerNewAlbums(prefs, library);
  assert.equal(prefs.radio.includes("A008") && prefs.radio.includes("A010") && prefs.radioKnown.includes("A010") && !prefs.radio.includes("A009"), true);
  prefs.radio = prefs.radio.filter(id => id !== "A010");
  offerNewAlbums(prefs, library);
  assert.equal(prefs.radio.includes("A010"), false);
  assert.equal(ids.every(id => radioEligible(library.tracks[id])), true);
  assert.equal(radioPool(settings({ radio: ["A010"] }), library).length, 5);
  assert.equal(releaseNoticeText(ids, library), "5 new songs available — " + album.name);
  assert.equal(BATTLE_SETS.length, 7);
});
