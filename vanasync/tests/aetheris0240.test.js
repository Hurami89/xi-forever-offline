// (0.24.0) J-NULL and NØX's ÆTHERIS — Hymns Before the Sky: an album of its own (A011) with its first hymn, on Radio, tied to
// no game event. The planned hymns are not listed until they are released.
import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import { queueOf, radioEligible, settings } from "../app/core.js";

const here = path => new URL("../" + path, import.meta.url);
const catalog = JSON.parse(readFileSync(here("catalog.json"), "utf8")), pack = JSON.parse(readFileSync(here("battle-pack.json"), "utf8"));
const album = catalog.sets.find(s => s.id === "A011"), [hymn] = album.tracks;
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const library = { sets: catalog.sets.map(({ tracks, ...s }) => s), tracks: Object.fromEntries(catalog.sets.flatMap(s =>
  s.tracks.map(t => [t.id, { ...t, set: s.id, group: s.group, album: s.name, origin: "bundled",
    role: t.role || (s.group === "album" ? "listening" : ""), ...(s.radio === false ? { radio: false } : {}) }]))) };

test("one album, one released hymn, the delivered bytes", () => {
  assert.deepEqual([album.name, album.artist, album.size, album.tracks.length], ["ÆTHERIS — Hymns Before the Sky", "DISSØNANCE", 1, 1]);
  assert.deepEqual([hymn.no, hymn.title, hymn.artist], [1, "Breath | O-ma — ÆTHERIS Hymn I", "DISSØNANCE"]);
  const files = pack.extras.filter(e => e.file.startsWith("AETHERIS "));
  assert.deepEqual(files.map(e => e.sha256.slice(0, 32)), [hymn.id]);
  assert.equal("slot" in files[0], false);
  assert.equal(sha(readFileSync(here("battle-pack/" + files[0].file))), files[0].sha256);
  assert.equal(catalog.sets.flatMap(s => s.tracks).filter(t => t.id === hymn.id).length, 1);
});

test("the album's cover and the hymn's own picture", () => {
  assert.deepEqual(readdirSync(here("app/art/A011")).sort(), [hymn.id + ".webp", "cover.webp"].sort());
});

test("it plays when picked and on Radio, and no game event names it", () => {
  assert.deepEqual(queueOf(settings({ active: "set:A011" }), library), [hymn.id]);
  assert.equal(radioEligible(library.tracks[hymn.id]), true);
  for (const key of ["mode", "slot", "zone", "boss"]) assert.equal(key in hymn, false);
});
