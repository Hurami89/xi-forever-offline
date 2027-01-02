// (0.13.0) J's Melodies of Forever Six Battle Profiles, Chains of Creation Complete and Starlight Launcher handoffs (2026-12-14)
// (0.19.0, J's handoffs of 25 and 26 Dec) Seven profiles: Vol. VI — The Linkshell Calls sits between Vol. V and Vol. XX
// (its own tests are in dunes0190.test.js). The titles, credits and collection names are J's approved ones: "Name (Solo
// Battle)", J-NULL × NØX, "Melodies of Forever: Battle Themes Vol. I"; Chains of Creation's titles are in capitals.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { createHash } from "node:crypto";
import { settings, battleTheme, setBattleTrack, altBattleGaps, battleLabel, BATTLE_SETS, BATTLE_SET_NAMES } from "../app/core.js";

const read = p => JSON.parse(readFileSync(new URL(p, import.meta.url), "utf8"));
const catalog = read("../catalog.json");
const pack = read("../battle-pack.json");
const sets = Object.fromEntries(catalog.sets.map(s => [s.id, s]));
const g = sets.G001.tracks;
const library = { tracks: Object.fromEntries(g.map(t => [t.id, { title: t.title, mode: t.mode, variant: t.variant ?? 0 }])) };
const slots = Object.fromEntries(["solo", "party", "alliance"].map(k =>
  [k, g.find(t => t.mode?.toLowerCase() === k && t.variant === 0).id]));

const ORDER = [
  ["Against the Odds", "Beyond the Veil", "The March of Many"],
  ["One Blade Drawn", "Crossing Blades", "All Banners Rise"],
  ["Unbroken Resolve", "Bound by Valor", "When Legends Collide"],
  ["Paradigm of Heroes", "Silver Horizon", "Beyond the Firmament"],
  ["Right on Cue", "In Perfect Sync", "The Final Gambit"],
  ["One Blade Out", "Close the Chain", "When the Third Horn Sounds"],       // (0.19.0) Vol. VI — The Linkshell Calls
  ["The Second Experiment", "The Third Experiment", "The Fourth Experiment"],
];

test("seven profiles in order (six until 0.19.0), each with Solo, Party and Alliance", () => {
  assert.deepEqual(BATTLE_SETS, ["main", "alt", "v3", "v4", "v5", "v6", "vxx"]);
  assert.equal(BATTLE_SET_NAMES.vxx, "Melodies of Forever: Battle Themes Vol. XX");
  BATTLE_SETS.forEach((set, i) => {
    ["solo", "party", "alliance"].forEach((kind, k) => {
      const prefs = settings({ mode: "Resonance", battleSet: set, slots });
      const id = battleTheme(prefs, kind, { library });
      const role = kind[0].toUpperCase() + kind.slice(1);
      // Vol. VI's titles are the bare song names (J's Vol. VI handoff); the others read "Name (Solo Battle)"
      assert.equal(library.tracks[id].title, set === "v6" ? ORDER[i][k] : ORDER[i][k] + " (" + role + " Battle)", set + " " + kind);
    });
    assert.deepEqual(altBattleGaps(library, set), [], set + " has every size");
  });
});

test("an earlier pick keeps its music; a set survives a restart; nonsense falls back to Vol. 1", () => {
  assert.equal(settings({ battleSet: "alt" }).battleSet, "alt");
  assert.equal(settings(JSON.parse(JSON.stringify(settings({ battleSet: "vxx" })))).battleSet, "vxx");
  assert.equal(settings({ battleSet: "v9" }).battleSet, "main");
  assert.equal(setBattleTrack(library, "party", "alt"), g.find(t => t.song === "Crossing Blades").id);
});

test("titles: Name (Role Battle), J-NULL × NØX, the older names stay findable, the label names the volume", () => {
  for (const t of g.filter(t => t.mode)) {
    if (t.variant === 6) assert.equal(t.title, t.song);                       // Vol. VI: the bare song name
    else assert.equal(t.title, t.song + " (" + t.mode + " Battle)");
    assert.equal(t.artist, "J-NULL × NØX");
    // the 0.13.0 title and credit are still found by a search
    if (t.variant !== 6) assert.ok(t.aliases.includes(t.song + " (" + t.mode + ")") && t.aliases.includes("J-NULL × NOX"), t.title);
  }
  const odds = g.find(t => t.song === "Against the Odds");
  assert.ok(odds.aliases.includes("Against the Odds (Solo Battle Theme)"));
  assert.equal(battleLabel({ ...library.tracks[g.find(t => t.song === "The Third Experiment").id], song: "The Third Experiment" }),
    "Party — Vol. XX — The Third Experiment");
  assert.equal(new Set(g.map(t => t.id)).size, g.length, "no track twice");
});

test("Chains of Creation is complete: 8 of 8, DISSØNANCE, 06 is V3, nothing left Upcoming", () => {
  const a = sets.A003;
  assert.deepEqual(a.tracks.map(t => [t.no, t.title]), [[1, "FADED MEMORIES"], [2, "THE LOST CITY"], [3, "EMPTY SALVATION"],
    [4, "DIVINE ERROR"], [5, "THREE PATHS"], [6, "THE LAST VERSE"], [7, "CHAINS OF CREATION"], [8, "SILENCE"]]);
  assert.equal(a.name, "CHAINS OF CREATION");
  assert.ok(a.tracks.every(t => t.artist === "DISSØNANCE" && t.aliases.includes("jnull")));
  assert.equal(a.tracks[5].version, "V3");
  assert.ok(!a.planned?.length);
});

// (0.17.0) the song moved from Launcher Themes to Holiday Specials: same id, same file. (0.17.1) Launcher Themes is
// retired and Holiday Specials is A006 (A004 is Gilded Empire now).
test("Starlight: one record in Holiday Specials, and it replaces the launcher's copy", () => {
  const a = sets.A006;
  assert.equal(Object.values(sets).some(s => s.name === "Launcher Themes"), false);
  assert.equal(sets.A004.name, "GILDED EMPIRE");
  assert.equal(a.name, "Holiday Specials");
  assert.equal(a.tracks.filter(t => t.title === "A Starlight to Remember").length, 1);      // (0.24.0) the album has a second song
  assert.equal(a.tracks[0].title, "A Starlight to Remember");
  assert.ok(catalog.replacements.some(r => r.launcher === "starlight_a_starlight_to_remember" && r.by === a.tracks[0].id));
});

test("every bundled file is there once, and matches its checksum", () => {
  const files = [pack.solo, pack.party, pack.alliance, ...pack.extras];
  assert.equal(new Set(files.map(f => f.sha256)).size, files.length, "no recording twice");
  for (const f of files.filter(f => f.from !== "launcher")) {
    const url = new URL("../battle-pack/" + f.file, import.meta.url);
    assert.ok(existsSync(url), f.file);
    if (/Melodies|DISSONANCE|Launcher Themes/.test(f.file)) {
      assert.equal(createHash("sha256").update(readFileSync(url)).digest("hex"), f.sha256, f.file);
    }
  }
  const ids = new Set(files.map(f => f.sha256.slice(0, 32)));
  // (0.17.1) the launcher song of this handoff (A Starlight to Remember) is in Holiday Specials, A006
  for (const t of [...g, ...sets.A003.tracks, ...sets.A006.tracks]) assert.ok(ids.has(t.id), "bundled: " + t.title);
});
