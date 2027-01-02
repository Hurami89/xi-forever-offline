// (0.19.0) J and NØX's four handoffs of 25 and 26 Dec 2026:
//   The Dunes: album A008, six songs, in Playlist Mode and Radio like every album.
//   Melodies of Forever: Battle Themes Vol. VI — The Linkshell Calls: a seventh battle set, listed between Vol. V and
//     Vol. XX. Vol. XX keeps its key (vxx), its variant (5) and its music.
//   Vol. XX: a bonus track, The First Experiment (Origin Story), that only plays when the listener picks it, and a
//     cover for that one profile. G001's own cover is the file it was.
//   Title and Artist Consistency: display titles, credits and album names as J's approved list has them. Ids, files,
//     order and saved choices are unchanged, and what a track was called before is still found by a search.
import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync, existsSync } from "node:fs";
import * as core from "../app/core.js";
import { ARRANGEMENTS, BATTLE_SETS, albumOf, BATTLE_SET_NAMES, BATTLE_SET_VARIANT, CATALOG_VERSION, PROFILES, THEME_SLOTS, albumLine,
  albumView, altBattleGaps, battleBonusLabel, battleLabel, battleRank, battleSetOfVariant, battleSetShort, battleTheme,
  matchesSearch, menuLabel, nowLine, offerNewAlbums, queueOf, radioEligible, radioPool, releaseNoticeText, setBattleTrack,
  settings, slotThemes } from "../app/core.js";
import { mediaPlan } from "../app/media.js";

const here = name => new URL("../" + name, import.meta.url);
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const catalog = JSON.parse(readFileSync(here("catalog.json"), "utf8"));
const pack = JSON.parse(readFileSync(here("battle-pack.json"), "utf8"));
const sets = Object.fromEntries(catalog.sets.map(s => [s.id, s]));
const g = sets.G001.tracks;
const sorted = list => [...list].sort();
const isWebp = bytes => bytes.subarray(0, 4).toString("latin1") + bytes.subarray(8, 12).toString("latin1") === "RIFFWEBP";

// The library as the player gets it from server.py (load_shared): a track's album (a battle theme's own collection),
// its picture (its own file, else its battle profile's cover, else its set's cover), its mode and variant, or, for a
// profile's track that is no battle theme, its volume.
function library() {
  const group = s => s.group === "album" || s.group === "podcast" ? s.group : "gameplay";
  const file = rel => existsSync(here("app/" + rel)) ? "/" + rel : "";
  const tracks = {};
  for (const s of catalog.sets) for (const t of s.tracks) {
    const kind = group(s);
    const volume = kind === "gameplay" && Number.isInteger(t.variant) ? t.variant : null;
    const track = tracks[t.id] = { set: s.id, group: kind, no: t.no, title: t.title, artist: t.artist, origin: "bundled",
      album: kind === "gameplay" ? t.profile || s.album || "" : s.name,
      art: file("art/" + s.id + "/" + t.id + ".webp") || (volume === null ? "" : file("art/" + s.id + "/profile-" + volume + ".webp"))
        || file("art/" + s.id + "/cover.webp"),
      role: t.role || (kind === "album" ? "listening" : kind === "podcast" ? "episode" : "") };
    if (t.bonus === true) track.bonus = true;
    if (t.aliases?.length) track.aliases = t.aliases;
    if (t.mode) Object.assign(track, { mode: t.mode, song: t.song, variant: Number.isInteger(t.variant) ? t.variant : 0 });
    else if (volume !== null) track.volume = volume;
    if (kind === "album" && THEME_SLOTS.includes(t.alt)) track.alt = t.alt;
  }
  return { tracks, sets: catalog.sets.map(s => ({ id: s.id, group: group(s), name: s.name, size: s.size || 0,
    planned: s.planned || [], art: "/art/" + s.id + "/cover.webp" })) };
}
// what the bundled files give the slots (battle-pack.json), as before this round
const DEFAULTS = { solo: "78d5829eb5edc85aaea418f897e9e4bc", party: "371d6059e3fd4ac4601d02feede4d9c2",
  alliance: "2b914a51e1d9fdf0cc804fe65ac950c7", fishing: "637919e33cab000692ebb548c65e41d2",
  venture: "8996907e7d6ce42800f52a109524551c", moghouse: "f98c00e87087de1a538dab2f68df7044",
  mount: "a81fc81a119fc68167cbd5a902bdd059" };
// one entry in battle-pack.json's extras for this recording: a plain file of the kit, no slot, the handoff's bytes
function bundledOnce(digest, pattern, label) {
  const entries = pack.extras.filter(e => e.sha256 === digest);
  assert.equal(entries.length, 1, label);
  assert.deepEqual(Object.keys(entries[0]).sort(), ["file", "sha256"], label);       // no "slot" (not a default), no "from"
  assert.match(entries[0].file, pattern, label);
  assert.equal(/[<>:"/\\|?*{}]/.test(entries[0].file), false, label);                // a name every Windows folder takes
  assert.equal(sha(readFileSync(here("battle-pack/" + entries[0].file))), digest, entries[0].file);
}

// ---------- The Dunes (A008) ----------
// J's manifest: number, display title, sha256 of the MP3
const DUNES = [
  [1, "{Party} {Do you need it?}", "6d316b90f3f40ebd07b41d7d24f18d02c51189f26a5d6d0606d3978655a3f315"],
  [2, "Back to {Camp}", "fbb28aeb7562ef03734a42838fd4c78b2a8c86f4546a5351cdc67d8d96302807"],
  [3, "{No more MP!} <call14>", "98e8e0492ec3c488ba42eab403249726ba87616a99ab5a256e20a1338a4cc6bf"],
  [4, "{Magicked Skull} {Can I have it?}", "0c4cf770397420412be886c8865e339d583669a8b88d66df168f1d5714c06008"],
  [5, "{Raise} {please}", "92f0771382432e3234864646a1ad7b9894acc66606911412d414419ad840ba32"],
  [6, "300 TNL {Just for a short time is fine.} (Camp Take)", "80dbb921fdea685c4632e40deebdfa07d9553d1aff54f111e875f16d5ad7c49d"]];
const dunes = sets.A008;
const dunesIds = DUNES.map(row => row[2].slice(0, 32));

test("The Dunes: one album, A008, six songs in J's order with his titles, credited J-NULL × NØX", () => {
  assert.equal(catalog.sets.filter(s => s.id === "A008" || /dunes/i.test(s.name || "")).length, 1);
  assert.deepEqual([dunes.group, dunes.name, dunes.artist, dunes.size, dunes.planned ?? []], ["album", "The Dunes", "J-NULL × NØX", 6, []]);
  assert.deepEqual(dunes.tracks.map(t => [t.no, t.title, t.artist]), DUNES.map(([no, title]) => [no, title, "J-NULL × NØX"]));
  assert.deepEqual(dunes.tracks.map(t => t.id), dunesIds);                      // the id is the audio, as for every bundled song
  // the next unused id: it follows A007, before the podcast
  assert.deepEqual(catalog.sets.map(s => s.id).slice(-6), ["A007", "A008", "A009", "A010", "A011", "P001"]);
  // the braces, the question marks and <call14> are the titles: nothing trimmed them
  assert.equal(dunes.tracks.filter(t => /[{}]/.test(t.title)).length, 6);
  assert.equal(dunes.tracks[2].title.endsWith("<call14>"), true);
  // plain album songs: none is a Game Sync alternative, a bonus, or names a picture
  for (const t of dunes.tracks) assert.deepEqual(Object.keys(t).sort(), ["artist", "id", "no", "title"], t.title);
  DUNES.forEach(([no, title, digest]) => bundledOnce(digest, new RegExp("^THE DUNES 0" + no + " - [ -~]+\\.mp3$"), title));
  assert.equal(pack.extras.filter(e => e.file.startsWith("THE DUNES ")).length, 6);
});

test("The Dunes: Playlist Mode plays 6 of 6 in order, Radio offers the album once, and an untick stays", () => {
  const lib = library();
  const view = albumView(lib.sets.find(s => s.id === "A008"), lib);
  assert.deepEqual([view.main, view.playable, view.bonus, view.upcoming, view.missing], [dunesIds, dunesIds, [], [], []]);
  assert.equal(view.progress, "6 of 6 tracks available");
  assert.deepEqual(queueOf(settings({ active: "set:A008", catalogVersion: CATALOG_VERSION }), lib), dunesIds);
  assert.equal(settings({ active: "set:A008" }).active, "set:A008");          // no older numbering ever used A008
  assert.equal(albumLine(dunesIds[0], lib), "The Dunes  ·  01 / 06");
  assert.equal(albumLine(dunesIds[5], lib), "The Dunes  ·  06 / 06");
  for (const id of dunesIds) assert.equal(radioEligible(lib.tracks[id]), true, lib.tracks[id].title);
  const fresh = settings({});
  assert.equal(offerNewAlbums(fresh, lib), true);
  assert.equal(fresh.radio.includes("A008"), true);
  const pool = radioPool(fresh, lib);
  assert.equal(new Set(pool).size, pool.length);
  assert.deepEqual(pool.filter(id => dunesIds.includes(id)), sorted(dunesIds));
  assert.equal(releaseNoticeText(dunesIds, lib), "6 new songs available — The Dunes");
  fresh.radio = fresh.radio.filter(id => id !== "A008");
  const again = settings(JSON.parse(JSON.stringify(fresh)));
  assert.equal(offerNewAlbums(again, lib), false);
  assert.equal(radioPool(again, lib).some(id => dunesIds.includes(id)), false);
  // no Game Sync slot lists a Dunes song as a theme, and none is a default
  for (const slot of [...THEME_SLOTS, "solo", "party", "alliance", "moghouse"])
    assert.equal(slotThemes(lib, slot, Object.keys(lib.tracks), DEFAULTS[slot]).some(id => dunesIds.includes(id)), false, slot);
  assert.equal(Object.values(DEFAULTS).some(id => dunesIds.includes(id)), false);
});

test("The Dunes: one cover, J's file, for the album and all six songs", () => {
  assert.deepEqual(readdirSync(here("app/art/A008")), ["cover.webp"]);
  const bytes = readFileSync(here("app/art/A008/cover.webp"));
  assert.equal(isWebp(bytes), true);
  assert.equal(sha(bytes), "663424c2073157a29e490378fee6c8fee78ac370f4dadb55cf4776a26b932fec");
  const lib = library();
  assert.equal(lib.sets.find(s => s.id === "A008").art, "/art/A008/cover.webp");
  assert.deepEqual(dunesIds.map(id => lib.tracks[id].art), Array(6).fill("/art/A008/cover.webp"));
  const told = mediaPlan({ enabled: true, listen: "playlist", keys: true, session: true,
    track: { ...lib.tracks[dunesIds[2]] } }).metadata;
  assert.deepEqual([told.title, told.artist, told.album, told.artwork[0].src],
    ["{No more MP!} <call14>", "J-NULL × NØX", "The Dunes", "/art/A008/cover.webp"]);
});

// ---------- Vol. VI — The Linkshell Calls ----------
const VOL6 = [
  ["Solo", "One Blade Out", "2c61edc3579de86bc1c2fac46c852337de67fa1c5e088f3cf105b0926dcd65ab"],
  ["Party", "Close the Chain", "0733747fb0dfcc5660e0e290df3248f2a058ee1fcf967381cb2203f8cd59987a"],
  ["Alliance", "When the Third Horn Sounds", "a3c76d99ec204d8805fde04fe87ad0688b10d87fced7dd1d6d19d5346bc1034b"]];
const vol6Ids = VOL6.map(row => row[2].slice(0, 32));
// every set's three themes as they were before this round (Solo, Party, Alliance): no saved choice may mean other music
const BEFORE = {
  main: ["78d5829eb5edc85aaea418f897e9e4bc", "371d6059e3fd4ac4601d02feede4d9c2", "2b914a51e1d9fdf0cc804fe65ac950c7"],
  alt: ["27adee817a1e00eba5b248e5a1c6242b", "b6e9cf99832a513f32ff353a5d7e14a7", "06f2995e3808ac30cbbc46757c9d9bec"],
  v3: ["a3697f7726a0919474469e73a9426d5e", "a79ec70674c12e87d24499518b48975d", "6aa26e5855351065c078e6670451d907"],
  v4: ["c94e4b1bd4dd711d8e9f0dba5a767e92", "b0116d1e6e030ea54c16dd37ebe1312c", "945a76782a8cef38a3a4c6ddb9073d16"],
  v5: ["8814366efabd74286d13a6acd454d5aa", "fd8bf63f04afcf0de1d227414d39930c", "70398fae1f1d0d8f1b8b028140676a57"],
  vxx: ["274a2e6c19d187180d1f90d1bcac8906", "10646fb0b84a20ff58bb82a69c3f74b2", "725d73fa95b2a5cd9445c26376556032"] };

test("Vol. VI — The Linkshell Calls: three new battle themes of their own, with the bare titles J asked for", () => {
  const six = g.filter(t => t.variant === 6);
  assert.deepEqual(six.map(t => [t.no, t.mode, t.title, t.song, t.artist, t.role, t.id]), VOL6.map(([mode, title, digest], i) =>
    [21 + i, mode, title, title, "J-NULL × NØX", "battle-" + mode.toLowerCase() + "-vi", digest.slice(0, 32)]));
  for (const t of six) {
    assert.equal(t.profile, "Melodies of Forever: Battle Themes Vol. VI — The Linkshell Calls");
    assert.equal(/\((Solo|Party|Alliance)/.test(t.title), false, t.title);    // no "(Solo Battle)" on these
    assert.equal("bonus" in t || "alt" in t, false);
  }
  VOL6.forEach(([mode, title, digest]) => bundledOnce(digest, new RegExp("^Melodies Vol VI - " + mode + " - [ -~]+\\.mp3$"), title));
  // no recording twice: ids are unique in the whole catalog, and these three are only here
  const every = catalog.sets.flatMap(s => s.tracks.map(t => t.id));
  assert.equal(new Set(every).size, every.length);
  assert.equal(every.length, 119);      // (0.21.0) Boss Chronicles 4, (0.22.0) the EP 5, (0.24.0) ÆTHERIS 1 and Holiday Specials' New Year song 1
  // the bundled defaults are the ones they were: nothing of Vol. VI is a default
  assert.deepEqual([pack.solo, pack.party, pack.alliance].map(e => e.sha256.slice(0, 32)), [DEFAULTS.solo, DEFAULTS.party, DEFAULTS.alliance]);
  assert.deepEqual(Object.fromEntries(pack.extras.filter(e => e.slot).map(e => [e.slot, e.sha256.slice(0, 32)])),
    { fishing: DEFAULTS.fishing, venture: DEFAULTS.venture, moghouse: DEFAULTS.moghouse, mount: DEFAULTS.mount });
});

test("Vol. VI is listed between Vol. V and Vol. XX, and plays its own Solo, Party and Alliance themes", () => {
  const lib = library();
  assert.deepEqual(BATTLE_SETS, ["main", "alt", "v3", "v4", "v5", "v6", "vxx"]);
  assert.deepEqual(BATTLE_SETS.map(battleSetShort), ["Vol. I", "Vol. II", "Vol. III", "Vol. IV", "Vol. V",
    "Vol. VI — The Linkshell Calls", "Vol. XX"]);
  assert.equal(BATTLE_SET_NAMES.v6, "Melodies of Forever: Battle Themes Vol. VI — The Linkshell Calls");
  ARRANGEMENTS.forEach((kind, i) => {
    assert.equal(setBattleTrack(lib, kind, "v6"), vol6Ids[i], kind);
    const prefs = settings({ mode: "Resonance", battleSet: "v6", slots: { ...DEFAULTS } });
    assert.equal(battleTheme(prefs, kind, { library: lib, defaults: DEFAULTS }), vol6Ids[i], kind);
    // and after a restart
    assert.equal(battleTheme(settings(JSON.parse(JSON.stringify(prefs))), kind, { library: lib, defaults: DEFAULTS }), vol6Ids[i]);
  });
  assert.deepEqual(altBattleGaps(lib, "v6"), []);
  assert.equal(settings({ battleSet: "v6" }).battleSet, "v6");
  assert.equal(battleLabel(lib.tracks[vol6Ids[0]]), "Solo — Vol. VI — The Linkshell Calls — J-NULL × NØX – One Blade Out");
  assert.equal(battleLabel(lib.tracks[vol6Ids[2]]), "Alliance — Vol. VI — The Linkshell Calls — J-NULL × NØX – When the Third Horn Sounds");
  // gameplay music: never in Radio, whatever is ticked
  const fresh = settings({});
  offerNewAlbums(fresh, lib);
  for (const id of vol6Ids) {
    assert.equal(radioEligible(lib.tracks[id]), false);
    assert.equal(radioPool(fresh, lib).includes(id), false);
    assert.equal(lib.tracks[id].album, "Melodies of Forever: Battle Themes Vol. VI — The Linkshell Calls");
  }
});

test("every older battle set means the music it always meant: Vol. XX keeps its key, its variant and its three themes", () => {
  const lib = library();
  assert.deepEqual(BATTLE_SET_VARIANT, { main: 0, alt: 1, v3: 2, v4: 3, v5: 4, vxx: 5, v6: 6 });
  for (const [set, ids] of Object.entries(BEFORE)) ARRANGEMENTS.forEach((kind, i) => {
    const id = setBattleTrack(lib, kind, set);
    assert.equal(id, ids[i], set + " " + kind);
    // a player who saved this set before the update hears the same theme after it
    const saved = settings({ mode: "Resonance", battleSet: set, slots: { ...DEFAULTS } });
    assert.equal(saved.battleSet, set);
    assert.equal(battleTheme(saved, kind, { library: lib, defaults: DEFAULTS }), id);
  });
  // Vol. XX's catalog records are the ones they were: numbers 17-19, variant 5, roles ending in vol6
  assert.deepEqual(g.filter(t => t.variant === 5 && t.mode).map(t => [t.no, t.id, t.mode, t.role]), [
    [17, BEFORE.vxx[0], "Solo", "battle-solo-vol6"], [18, BEFORE.vxx[1], "Party", "battle-party-vol6"],
    [19, BEFORE.vxx[2], "Alliance", "battle-alliance-vol6"]]);
  // the menus go by the sets' order, not by the variant number: VI (variant 6) before XX (variant 5)
  assert.deepEqual([0, 1, 2, 3, 4, 6, 5].map(battleRank), [0, 1, 2, 3, 4, 5, 6]);
  assert.deepEqual([battleSetOfVariant(6), battleSetOfVariant(5), battleSetOfVariant(0), battleSetOfVariant(undefined)], ["v6", "vxx", "main", "main"]);
  assert.equal(battleRank(9) > battleRank(5), true);                           // a variant no set has: after the sets
  assert.equal(battleSetOfVariant(9), "");
  // a set name that is no set: the slots' own themes, never a guess and never a crash
  for (const odd of ["v7", "v9", "", "constructor", "__proto__", "toString", "V6", null, 6])
    assert.equal(settings({ battleSet: odd }).battleSet, "main", String(odd));
  for (const odd of ["v7", "constructor", "__proto__", "hasOwnProperty", null, undefined, 6])
    assert.equal(setBattleTrack(lib, "solo", odd), "", String(odd));
});

// ---------- Vol. XX: the bonus track and the profile covers ----------
const BONUS = "1142a2df610662628fafe558647c4f4e";

test("Vol. XX has four entries: its three themes and The First Experiment (Origin Story), a bonus track", () => {
  const twenty = g.filter(t => t.variant === 5);
  assert.deepEqual(twenty.map(t => [t.no, t.title]), [[17, "The Second Experiment (Solo Battle)"],
    [18, "The Third Experiment (Party Battle)"], [19, "The Fourth Experiment (Alliance Battle)"],
    [20, "The First Experiment (Origin Story)"]]);
  assert.equal(twenty.every(t => t.artist === "J-NULL × NØX" && t.profile === "Melodies of Forever: Battle Themes Vol. XX"), true);
  const bonus = twenty[3];
  assert.deepEqual([bonus.id, bonus.role, bonus.bonus, "mode" in bonus, "song" in bonus], [BONUS, "battle-bonus", true, false, false]);
  assert.deepEqual(bonus.aliases, ["The First Experiment"]);                    // the first handoff's title is still found
  assert.equal(/bonus/i.test(bonus.title), false);                              // the badge is not part of the title
  bundledOnce("1142a2df610662628fafe558647c4f4e01997b5f0544cb5737919165062563dd",
    /^Melodies Vol XX - Bonus - The First Experiment\.mp3$/, bonus.title);
  assert.equal(catalog.sets.flatMap(s => s.tracks).filter(t => t.id === BONUS).length, 1);
});

test("the bonus track is never chosen for the listener: no set, default, reset, theme list or Radio picks it", () => {
  const lib = library();
  const track = lib.tracks[BONUS];
  assert.deepEqual([track.set, track.group, track.role, track.mode, track.variant, track.volume, track.bonus],
    ["G001", "gameplay", "battle-bonus", undefined, undefined, 5, true]);
  for (const set of BATTLE_SETS) for (const kind of ARRANGEMENTS) {
    assert.notEqual(setBattleTrack(lib, kind, set), BONUS, set + " " + kind);
    const prefs = settings({ mode: "Resonance", battleSet: set, slots: { ...DEFAULTS } });
    for (const profile of PROFILES)
      assert.notEqual(battleTheme({ ...prefs, profile }, kind, { library: lib, defaults: DEFAULTS }), BONUS, set + " " + kind + " " + profile);
  }
  assert.deepEqual(altBattleGaps(lib, "vxx"), []);                             // Vol. XX is complete without it
  assert.equal(battleLabel(track), "");                                         // it is no mode's battle theme
  assert.equal(Object.values(DEFAULTS).includes(BONUS), false);
  assert.equal(Object.values(settings({}).slots).includes(BONUS), false);       // a fresh player
  assert.equal(pack.extras.some(e => e.sha256.startsWith(BONUS) && "slot" in e), false);
  for (const slot of [...THEME_SLOTS, ...ARRANGEMENTS, "moghouse"])
    assert.equal(slotThemes(lib, slot, Object.keys(lib.tracks), DEFAULTS[slot]).includes(BONUS), false, slot);
  const fresh = settings({});
  offerNewAlbums(fresh, lib);
  fresh.radio = [...new Set([...fresh.radio, "G001", "mine"])];
  assert.equal(radioEligible(track), false);
  assert.equal(radioPool(fresh, lib).includes(BONUS), false);
});

test("the bonus track plays when the listener assigns it, and says what it is", () => {
  const lib = library();
  // assigned to a battle slot by hand (Track assignments), with Battle music on Vol. I (the slots' own themes)
  for (const kind of ARRANGEMENTS) {
    const prefs = settings({ mode: "Resonance", battleSet: "main", slots: { ...DEFAULTS, [kind]: BONUS } });
    for (const profile of PROFILES)
      assert.equal(battleTheme({ ...prefs, profile }, kind, { library: lib, defaults: DEFAULTS }), BONUS, kind + " " + profile);
    // the other two sizes keep their own themes, and the choice survives a restart
    for (const other of ARRANGEMENTS.filter(k => k !== kind))
      assert.equal(battleTheme(prefs, other, { library: lib, defaults: DEFAULTS }), DEFAULTS[other]);
    assert.equal(settings(JSON.parse(JSON.stringify(prefs))).slots[kind], BONUS);
  }
  // with another volume chosen as Battle music, that volume's theme plays, as for every hand-assigned track
  const onTwenty = settings({ mode: "Resonance", battleSet: "vxx", slots: { ...DEFAULTS, solo: BONUS } });
  assert.equal(battleTheme(onTwenty, "solo", { library: lib, defaults: DEFAULTS }), BEFORE.vxx[0]);
  assert.equal(onTwenty.slots.solo, BONUS);                                     // and the assignment is kept
  // it may sit in the listener's own playlist
  const mine = settings({ active: "pl:p1", playlists: [{ id: "p1", name: "Mine", tracks: [BONUS, vol6Ids[0]] }] });
  assert.deepEqual(queueOf(mine, lib), [BONUS, vol6Ids[0]]);
  // its line: the volume it belongs to; "Bonus Track" leads the menu line and is a badge of its own in the library
  assert.equal(battleBonusLabel(lib.tracks[BONUS]), "Bonus Track — Vol. XX — J-NULL × NØX – The First Experiment (Origin Story)");
  assert.equal(menuLabel(BONUS, lib, {}), "J-NULL × NØX – The First Experiment (Origin Story) | Melodies of Forever: Battle Themes Vol. XX");
  for (const other of [lib.tracks[BEFORE.vxx[0]], lib.tracks[dunesIds[0]], { bonus: true }, { bonus: true, volume: 9 },
    { bonus: true, volume: 5, mode: "Solo" }, { volume: 5 }, null, undefined])
    assert.equal(battleBonusLabel(other), "");
  assert.equal(battleBonusLabel({ bonus: true, volume: 6, title: "A title" }), "Bonus Track — Vol. VI — The Linkshell Calls — A title");
});

test("profile covers: Vol. XX and Vol. VI each show their own, the other volumes and the set show G001's, unchanged", () => {
  assert.deepEqual(readdirSync(here("app/art/G001")).sort(), ["cover.webp", "profile-5.webp", "profile-6.webp"]);
  const digests = { "cover.webp": "0177cddbe8808797699ff3591893b2a737504167dfd6b8e3214528cf5495e51c",        // as released
    "profile-5.webp": "1aebfef7918f9db665ff24224b1bace65ac2667199108d65731fecf7a1863f28",   // J's PNG as lossless WebP
    "profile-6.webp": "80fa9d9626d2c9295f066c97a6b9a6a4c0e9ba6708a7012f552db84a9bdd4a2a" }; // J's file
  for (const [name, digest] of Object.entries(digests)) {
    const bytes = readFileSync(here("app/art/G001/" + name));
    assert.equal(isWebp(bytes), true, name);
    assert.ok(bytes.length < 600000, name + " is " + bytes.length + " bytes");
    assert.equal(sha(bytes), digest, name);
  }
  const lib = library();
  assert.equal(lib.sets.find(s => s.id === "G001").art, "/art/G001/cover.webp");            // the set's tile
  const art = variant => [...new Set(Object.values(lib.tracks).filter(t => t.set === "G001" && (t.variant ?? t.volume) === variant)
    .map(t => t.art))];
  for (const variant of [0, 1, 2, 3, 4]) assert.deepEqual(art(variant), ["/art/G001/cover.webp"], "variant " + variant);
  assert.deepEqual(art(5), ["/art/G001/profile-5.webp"]);
  assert.deepEqual(art(6), ["/art/G001/profile-6.webp"]);
  assert.equal(Object.values(lib.tracks).filter(t => t.art === "/art/G001/profile-5.webp").length, 4);   // II, III, IV and the bonus
  assert.equal(Object.values(lib.tracks).filter(t => t.art === "/art/G001/profile-6.webp").length, 3);
  assert.equal(lib.tracks["9c66b7937662c2ab3decdd756805756d"].art, "/art/G001/cover.webp");  // Choose to Fight: no profile
  // no other set gained a profile cover or a track picture
  for (const folder of readdirSync(here("app/art")).filter(name => !["G001", "A007", "A010", "A011"].includes(name)))
    assert.deepEqual(readdirSync(here("app/art/" + folder)), ["cover.webp"], folder);
  // Windows Now Playing is told the profile's picture and collection, and the picture changes back with the music
  const told = id => mediaPlan({ enabled: true, listen: "playlist", keys: true, session: true, track: { ...lib.tracks[id] } }).metadata;
  assert.deepEqual([BONUS, BEFORE.vxx[2], DEFAULTS.solo, vol6Ids[1], dunesIds[0], BONUS].map(id => told(id).artwork[0].src),
    ["/art/G001/profile-5.webp", "/art/G001/profile-5.webp", "/art/G001/cover.webp", "/art/G001/profile-6.webp",
      "/art/A008/cover.webp", "/art/G001/profile-5.webp"]);
  assert.deepEqual([told(BEFORE.vxx[2]).title, told(BEFORE.vxx[2]).artist, told(BEFORE.vxx[2]).album],
    ["The Fourth Experiment (Alliance Battle)", "J-NULL × NØX", "Melodies of Forever: Battle Themes Vol. XX"]);
});

// ---------- Title and Artist Consistency ----------
// What every track that was renamed or re-credited was called in the released player (0.18.0): set, number, id, the
// older title (null: the title did not change) and the older artist (null: the artist did not change).
const CHANGED = [
  ["G001", 1, "78d5829eb5edc85aaea418f897e9e4bc", "Against the Odds (Solo)", "J-NULL × NOX"],
  ["G001", 2, "371d6059e3fd4ac4601d02feede4d9c2", "Beyond the Veil (Party)", "J-NULL × NOX"],
  ["G001", 3, "2b914a51e1d9fdf0cc804fe65ac950c7", "The March of Many (Alliance)", "J-NULL × NOX"],
  ["G001", 5, "27adee817a1e00eba5b248e5a1c6242b", "One Blade Drawn (Solo)", "J-NULL × NOX"],
  ["G001", 6, "b6e9cf99832a513f32ff353a5d7e14a7", "Crossing Blades (Party)", "J-NULL × NOX"],
  ["G001", 7, "06f2995e3808ac30cbbc46757c9d9bec", "All Banners Rise (Alliance)", "J-NULL × NOX"],
  ["G001", 8, "a3697f7726a0919474469e73a9426d5e", "Unbroken Resolve (Solo)", "J-NULL × NOX"],
  ["G001", 9, "a79ec70674c12e87d24499518b48975d", "Bound by Valor (Party)", "J-NULL × NOX"],
  ["G001", 10, "6aa26e5855351065c078e6670451d907", "When Legends Collide (Alliance)", "J-NULL × NOX"],
  ["G001", 11, "c94e4b1bd4dd711d8e9f0dba5a767e92", "Paradigm of Heroes (Solo)", "J-NULL × NOX"],
  ["G001", 12, "b0116d1e6e030ea54c16dd37ebe1312c", "Silver Horizon (Party)", "J-NULL × NOX"],
  ["G001", 13, "945a76782a8cef38a3a4c6ddb9073d16", "Beyond the Firmament (Alliance)", "J-NULL × NOX"],
  ["G001", 14, "8814366efabd74286d13a6acd454d5aa", "Right on Cue (Solo)", "J-NULL × NOX"],
  ["G001", 15, "fd8bf63f04afcf0de1d227414d39930c", "In Perfect Sync (Party)", "J-NULL × NOX"],
  ["G001", 16, "70398fae1f1d0d8f1b8b028140676a57", "The Final Gambit (Alliance)", "J-NULL × NOX"],
  ["G001", 17, "274a2e6c19d187180d1f90d1bcac8906", "The Second Experiment (Solo)", "J-NULL × NOX"],
  ["G001", 18, "10646fb0b84a20ff58bb82a69c3f74b2", "The Third Experiment (Party)", "J-NULL × NOX"],
  ["G001", 19, "725d73fa95b2a5cd9445c26376556032", "The Fourth Experiment (Alliance)", "J-NULL × NOX"],
  ["A001", 1, "08956e3bb33d4af5fd4d0236f78c1e17", null, "J-NULL × NOX"], ["A001", 2, "90eea983b5b6b3c81e45f8f3feaecbbe", null, "J-NULL × NOX"],
  ["A001", 3, "a886a5ff25343d26d5e4e796f178e4bd", null, "J-NULL × NOX"], ["A001", 4, "2b269486c1328a47e83306854a7ff6b8", null, "J-NULL × NOX"],
  ["A001", 5, "d6f1012736fa06a0bb8f204895cb08c5", null, "J-NULL × NOX"], ["A001", 6, "0b39106d316bd6123a50c7a1ab24f145", null, "J-NULL × NOX"],
  ["A001", 7, "896acc942bdd10bcc1691a20fa00be33", null, "J-NULL × NOX"], ["A001", 8, "e0d96a3544715624f957c245a4affa47", null, "J-NULL × NOX"],
  ["A001", 9, "6b8bd45b4a179140f20acfd831befc31", null, "J-NULL × NOX"], ["A001", 10, "ca1d11bb977d26c7451608f5378ffc0f", null, "J-NULL × NOX"],
  ["A001", 11, "3e5a50fbcdc43bf56f3f156e77cbc804", null, "J-NULL × NOX"],
  ["A002", 1, "e3f3d0941f526aa4f133afc727cfa922", "Straight Outta Vana’diel", "J-NULL × NOX"],
  ["A002", 2, "b91dacdbc75a9f1bad2a27d13496cd3f", null, "J-NULL × NOX"], ["A002", 3, "d10454e0e2f66709be062f0f9c1d3b29", null, "J-NULL × NOX"],
  ["A002", 4, "fb45d47172ab876e610aa839d0f628ed", null, "J-NULL × NOX"], ["A002", 5, "349459b1f54437b3e0f546a90719754b", null, "J-NULL × NOX"],
  ["A002", 6, "4c93cd96b4d0baa71999a507eabd9223", null, "J-NULL × NOX"], ["A002", 7, "001cc7d9978f887fb7dee0e661c7ad97", null, "J-NULL × NOX"],
  ["A002", 8, "6756633a8ac9a8fda508c239bc138051", null, "J-NULL × NOX"], ["A002", 9, "a8130989cb4589d05919881431e6e69f", null, "J-NULL × NOX"],
  ["A002", 10, "b2928dd2e0b17496035607263da8b194", "Don’t Touch That Dial", "J-NULL × NOX"],
  ["A003", 1, "ce91505732fbf4e4c694b5f4c819bf4a", "Faded Memories", null], ["A003", 2, "4f0939643d9fb0c260b532e9368d8a11", "The Lost City", null],
  ["A003", 3, "13ad01fb1d0e715b38087a0e9c0082d2", "Empty Salvation", null], ["A003", 4, "ea48d61fb8a15629c695c37bc0a01b97", "Divine Error", null],
  ["A003", 5, "06d015e5f0e58235469b6de7bae246a1", "Three Paths", null], ["A003", 6, "a31904785b4cc15c482a952a531f5cb9", "The Last Verse", null],
  ["A003", 7, "b353edb0e1785ea3fa37d93a0d9087dd", "Chains of Creation", null], ["A003", 8, "ff4de6d86ed973212cdcde11951107a2", "Silence", null],
  ["A004", 4, "4496bd9e2dd6e5d0ed8210e37ff5f835", "Strings Attached — Puppetmaster", null],
  ["A004", 5, "6c6d653cc754bd05f61802db893c4e7d", "Borrowed Monsters — Blue Mage", null],
  ["A004", 6, "a7f1a83c57dbe52f1d33fdd0b4cc238f", "Loaded Dice — Corsair", null], ["A005", 1, "2a387f0e825feff9fa43374e7c6fa514", null, "NOX"],
  ["A005", 2, "c38a4ec23c0965419e338d2236a95521", null, "NOX"], ["A005", 3, "9167618fa4e4e8b21f7402c52dc4785d", "LINK//HEART", "NOX"],
  ["A005", 4, "bc73b7568819cd4a5724d552c0a8d8ce", null, "NOX"], ["A005", 6, "e7120f7cf29ab3810cfafacf41eaf9a3", "CRYSTAL LINE", null],
  ["A005", 7, "c4d64554ffeec24a1e3c85af55a2532f", "EMPTY MIRROR", null],
  ["A007", 1, "4a21965dcf1ca239ad77fda25ee0e964", "Across the Distance (VANA AFTER HOURS)", null],
  ["A007", 2, "94a5cbc975a77dfde2a15f8d9230583b", "Beyond the Next Hill (VANA AFTER HOURS)", null],
  ["A007", 3, "a6f8ad4b70a8d02188ab5bdf00df7d68", "Just One More Cast (VANA AFTER HOURS)", null],
  ["A007", 4, "b4af954373a9a81048d13cb0d5d88f30", "Plume de Chocobo (VANA AFTER HOURS)", null],
  ["A007", 5, "a1c6be6c1e8b720c329f7fbf458e5dfa", "Dolph-In (VANA AFTER HOURS)", null],
  ["A007", 6, "9044990c521c8423cbde91f6bd154bc6", "HELLO, FOREVER! (VANA AFTER HOURS)", null],
  ["A007", 7, "ceaa3fc96a9aad3f7b99913d3b962466", "LINK//HEART (VANA AFTER HOURS)", null],
  ["A007", 8, "8b4cdeeef286fa93b1afa09bf6ee9e96", "君と歩いた道 (The Road We Walked Together) (VANA AFTER HOURS)", null],
  ["A007", 9, "502a6075734ffb2a05b0c08958812702", "Loaded Dice (VANA AFTER HOURS)", null],
  ["A007", 10, "9dc2bb19be0b35d7d1bd7f200412247b", "A Different Tomorrow (VANA AFTER HOURS)", null],
  ["A007", 11, "4feac13299337b562038de54ba97f811", "Beyond the Gold (VANA AFTER HOURS)", null],
  ["A007", 12, "4245628ed3ddbdfe670c42cc2dc61e64", "EMPTY MIRROR (VANA AFTER HOURS)", null],
  ["A007", 13, "8d7c039b92a4ec98e78d50bd92cc908d", "灯火 (EVERLIGHT) (VANA AFTER HOURS)", null],
  ["A007", 14, "ee1fc0bc282b12c3ab856c543003e59b", "ROOTS (VANA AFTER HOURS)", "JØ × NØX"]];
// The bundled tracks this round did not touch: set, number, id, title, artist as they were and are.
const UNCHANGED = [
  ["G001", 4, "9c66b7937662c2ab3decdd756805756d", "Choose to Fight (Special Battle Theme XIFO Exclusive)", "J-NULL & NOX"],
  ["G002", 1, "637919e33cab000692ebb548c65e41d2", "Just One More Cast (Fishing Theme)", "J-NULL & NOX"],
  ["G003", 1, "8996907e7d6ce42800f52a109524551c", "Beyond the Next Hill (Venture Theme)", "J-NULL & NOX"],
  ["G004", 1, "f98c00e87087de1a538dab2f68df7044", "A Place to Call Home (Mog House Theme)", "J-NULL & NOX"],
  ["G005", 1, "a81fc81a119fc68167cbd5a902bdd059", "Plume de Chocobo (Les Ailes de l’Envol) (Mount Theme)", "J-NULL & NOX"],
  ["G005", 2, "f6cd2a40ef24480b49617cb31cdc9cef", "Plume de Chocobo (Mount Theme)", "J-NULL & NOX"],
  ["G006", 1, "7018a3e69443833d7d4d323be14dc344", "VanaSync Radio — You’re Tuned In (Commercial)", "J-NULL & NOX"],
  ["G006", 2, "54f7972642ff2f8a700cabd659e6a9b9", "VanaSync Radio — One More Song (Commercial)", "J-NULL & NOX"],
  ["G006", 3, "c9698e48f7bf78ef8f6cb63e15c9d438", "VanaSync Radio — Made by Adventurers (Commercial)", "J-NULL & NOX"],
  ["G006", 4, "405b2d54e8bb280296731017390aadb7", "VanaSync Radio — NOX Has the Next Track (Commercial)", "J-NULL & NOX"],
  ["G006", 5, "731832b1ce4618b2292e8dbe06b823c6", "VanaSync Radio — A Skill Issue (Commercial)", "J-NULL & NOX"],
  ["G006", 6, "6cd14eab6913abdef7fdf212859a4862", "VanaSync Radio — Identity Crisis (Commercial)", "J-NULL & NOX"],
  ["G006", 7, "4b5cc36b4db93039b791180db39c84bf", "VanaSync Radio — The Bastokan Economy (Commercial)", "J-NULL & NOX"],
  ["G006", 8, "13039e243a8c1b334edc083bfe2859ba", "VanaSync Radio — Offline, Together. (Commercial)", "J-NULL & NOX"],
  ["A001", 12, "95633ad87e248fb2128eb0aea21cd6bb", "XP FARMING (Limit Break)", "J-NULL × NOX"],
  ["A004", 1, "6f0cfb2c0e08f80f1f42b6d36116a58e", "East of Everything", "CANDESCENCE"],
  ["A004", 2, "1201d77537cbbe4f7d8f2416960709fc", "Silk & Gold", "CANDESCENCE"],
  ["A004", 3, "bcce68ccea4f8a340e4e252b3948be4f", "Gilded Empire", "CANDESCENCE"],
  ["A004", 7, "4ef9e09af4de44f8ea9788f2ee81094e", "Beneath the Gold", "CANDESCENCE"],
  ["A004", 8, "7a703db1ad663a2514ace6f6afb2e681", "The City Will Not Fall", "CANDESCENCE"],
  ["A004", 9, "76340fcbc1d655831583905bfbfa891e", "A Different Tomorrow", "CANDESCENCE"],
  ["A004", 10, "90df56d475338d86ca653dbf36317cca", "Divine Machinery", "CANDESCENCE"],
  ["A004", 11, "a38cb324aaf6fbd5121949b772ed2533", "The Last Wager", "CANDESCENCE"],
  ["A004", 12, "ef1e978e6cb0dcd0aed7a247ea9c719b", "Beyond the Gold", "CANDESCENCE"],
  ["A005", 5, "3b50b306462fdf3ce701f9d8dc874a49", "風を追いかけて (CHASE THE WIND!)", "NØX"],
  ["A005", 8, "433a89f3698067c89bf33972f50b4326", "灯火 (EVERLIGHT)", "NØX"],
  ["A006", 1, "e50fabfc73c43daa5fd49030cb49f165", "A Starlight to Remember", "J-NULL × NOX"],
  ["P001", 1, "e76ddb1ca5853b7706ed640cdac7eb7d", "OUT OF SYNC — EP. 01: Different Minds, Shared Melodies (v2.0 — Between the Notes)", "jnull"]];

test("consistency: every older track is where it was, under the id and number it had; 70 were renamed or re-credited", () => {
  assert.deepEqual([CHANGED.length, UNCHANGED.length], [70, 28]);
  const where = Object.fromEntries(catalog.sets.flatMap(s => s.tracks.map(t => [t.id, [s.id, t.no]])));
  for (const [set, no, id] of [...CHANGED, ...UNCHANGED]) assert.deepEqual(where[id], [set, no], id);
  // with this round's ten new records that is the whole catalog, and every set still lists its tracks by number
  const added = Object.keys(where).filter(id => ![...CHANGED, ...UNCHANGED].some(row => row[2] === id));
  assert.deepEqual(sorted(added), sorted([...dunesIds, ...vol6Ids, BONUS,
    ...sets.A009.tracks.map(t => t.id), ...sets.A010.tracks.map(t => t.id),
    ...sets.A011.tracks.map(t => t.id), "849b388316038f2c2331f332345839ea"]));        // (0.21.0) Boss Chronicles Vol. 01, (0.22.0) the EP, (0.24.0) ÆTHERIS and Holiday Specials' second song
  for (const s of catalog.sets) assert.deepEqual(s.tracks.map(t => t.no), sorted(s.tracks.map(t => t.no)).sort((a, b) => a - b), s.id);
  assert.equal(catalog.version, 4);                    // no id was reused or renumbered: the catalog's revision stays
  assert.equal(CATALOG_VERSION, 2);
});

test("consistency: an untouched track reads exactly as before (J's preserve list, and the tracks his list does not name)", () => {
  const byId = Object.fromEntries(catalog.sets.flatMap(s => s.tracks.map(t => [t.id, t])));
  for (const [, , id, title, artist] of UNCHANGED) {
    // (0.19.1, NØX's decision 3) the duo's older spelling is settled since: the title stays, the older credit is an alias
    const now = id === "e50fabfc73c43daa5fd49030cb49f165" ? "DISSØNANCE" : /^J-NULL [×&] NOX$/.test(artist) ? "J-NULL × NØX" : artist;
    assert.deepEqual([byId[id].title, byId[id].artist], [title, now], id);
    if (now !== artist) assert.ok(byId[id].aliases.includes(artist), id);
  }
  // the preserve list's songs that are in the player are among them
  for (const title of ["Choose to Fight (Special Battle Theme XIFO Exclusive)", "Just One More Cast (Fishing Theme)",
    "A Place to Call Home (Mog House Theme)", "Plume de Chocobo (Les Ailes de l’Envol) (Mount Theme)",
    "Plume de Chocobo (Mount Theme)", "XP FARMING (Limit Break)", "A Starlight to Remember"])
    assert.equal(UNCHANGED.filter(row => row[3] === title).length, 1, title);
  // the station promos and the podcast are not songs of J's list
  assert.equal(UNCHANGED.filter(row => row[0] === "G006" || row[0] === "P001").length, 9);
});

test("consistency: what a track was called or credited before is still found by a search, and is never shown as its title", () => {
  const lib = library();
  // the library's search text of a row, as app.js builds it: the line, the track's album, its aliases
  const text = id => { const t = lib.tracks[id];
    return [t.title + " — " + t.artist, t.album, ...(t.aliases ?? [])].join(" "); };
  for (const [, , id, title, artist] of CHANGED) {
    const track = lib.tracks[id], aliases = track.aliases ?? [];
    // the search does not mind capitals, so a title that only changed its capitals (FADED MEMORIES) needs no alias
    const same = (a, b) => a.toLowerCase() === b.toLowerCase();
    if (title !== null) {
      assert.notEqual(track.title, title, id);
      assert.ok(aliases.includes(title) || same(title, track.title), id + ": " + title);
      assert.equal(matchesSearch(text(id), title), true, title);
    }
    if (artist !== null) {
      assert.notEqual(track.artist, artist, id);
      assert.ok(aliases.includes(artist), id + ": " + artist);
      assert.equal(matchesSearch(text(id), artist), true, artist);
    }
    assert.equal(matchesSearch(text(id), track.title), true, track.title);
    assert.ok(aliases.length <= 8, id);
    assert.equal(aliases.includes(track.title), false, id);                     // an alias is an older name, not the title again
    assert.equal(new Set(aliases).size, aliases.length, id);
  }
  // found by the album too, now that a title no longer carries it
  const hours = sets.A007.tracks.map(t => t.id);
  assert.equal(hours.every(id => matchesSearch(text(id), "vana after hours")), true);
  assert.equal(matchesSearch(text(BEFORE.vxx[1]), "battle themes vol. xx"), true);
  assert.equal(matchesSearch(text(BONUS), "the first experiment"), true);
});

test("consistency: the approved titles, credits and collection names, spot-checked against J's list", () => {
  const title = (set, no) => { const t = sets[set].tracks.find(t => t.no === no); return [t.title, t.artist]; };
  assert.deepEqual(title("G001", 1), ["Against the Odds (Solo Battle)", "J-NULL × NØX"]);
  assert.deepEqual(title("G001", 19), ["The Fourth Experiment (Alliance Battle)", "J-NULL × NØX"]);
  assert.deepEqual(title("A001", 3), ["Roots", "J-NULL × NØX"]);
  assert.deepEqual(title("A002", 1), ["Straight Outta Vana'diel", "J-NULL × NØX"]);
  assert.deepEqual(title("A003", 4), ["DIVINE ERROR", "DISSØNANCE"]);
  assert.deepEqual(title("A004", 6), ["Loaded Dice", "CANDESCENCE"]);
  assert.deepEqual(title("A005", 3), ["心をつないで (LINK//HEART)", "NØX"]);
  assert.deepEqual(title("A007", 7), ["LINK//HEART", "NØX"]);
  assert.deepEqual(title("A007", 14), ["ROOTS", "J-NULL × NØX"]);
  // no title carries its artist, its album or a marketing suffix any more
  for (const [, , id] of CHANGED) {
    const t = catalog.sets.flatMap(s => s.tracks).find(t => t.id === id);
    assert.equal(/VANA AFTER HOURS|Official Audio|J-NULL|NØX|NOX|\|/.test(t.title), false, t.title);
  }
  // album and collection names
  assert.deepEqual(catalog.sets.filter(s => s.group === "album").map(s => [s.id, s.name, s.artist]), [
    ["A001", "RESONANCE OF VANA'DIEL", "J-NULL × NØX"], ["A002", "Straight Outta Vana'diel", "J-NULL × NØX"],
    ["A003", "CHAINS OF CREATION", "DISSØNANCE"], ["A004", "GILDED EMPIRE", "CANDESCENCE"],
    ["A005", "また、ヴァナ・ディールで。｜See You Again in Vana’diel", "NØX"], ["A006", "Holiday Specials", sets.A006.artist],
    ["A007", "VANA AFTER HOURS", "NØX"], ["A008", "The Dunes", "J-NULL × NØX"],
    ["A009", "Melodies of Forever — Boss Chronicles Vol. 01", "J-NULL × NØX"],
    ["A010", "Before the World Awoke | 世界が目覚める前に", "J-NULL × NØX"],
    ["A011", "ÆTHERIS — Hymns Before the Sky", "DISSØNANCE"]]);
  assert.deepEqual([...new Set(g.filter(t => t.mode).map(t => t.profile))], BATTLE_SETS.map(set => BATTLE_SET_NAMES[set])
    .sort((a, b) => g.findIndex(t => t.profile === a) - g.findIndex(t => t.profile === b)));
  // the two recordings that share a title now are told apart by their album, never merged
  const lib = library();
  const gold = Object.entries(lib.tracks).filter(([, t]) => t.title === "Beyond the Gold").map(([id]) => menuLabel(id, lib, {}));
  assert.deepEqual(sorted(gold), ["CANDESCENCE – Beyond the Gold | GILDED EMPIRE", "NØX – Beyond the Gold | VANA AFTER HOURS"]);
});

test("menuLabel: Artist – Title | Album, a part nobody knows left out", () => {
  const lib = library();
  assert.equal(menuLabel(sets.A007.tracks[5].id, lib, {}), "NØX – HELLO, FOREVER! | VANA AFTER HOURS");
  assert.equal(menuLabel(sets.A005.tracks[0].id, lib, {}), "NØX – HELLO, FOREVER! | また、ヴァナ・ディールで。｜See You Again in Vana’diel");
  assert.equal(menuLabel(dunesIds[1], lib, {}), "J-NULL × NØX – Back to {Camp} | The Dunes");
  assert.equal(menuLabel(DEFAULTS.fishing, lib, {}), "J-NULL × NØX – Just One More Cast (Fishing Theme) | Melodies of Forever");
  assert.equal(menuLabel(vol6Ids[0], lib, {}), "J-NULL × NØX – One Blade Out | Melodies of Forever: Battle Themes Vol. VI — The Linkshell Calls");
  // an import, a launcher song and a track nobody credited: as before, no album
  const own = { tracks: { a: { title: "Mine", artist: "Me", group: "album", origin: "import", set: "A001" },
    b: { title: "Theme", artist: "", group: "album", origin: "launcher", set: "A001" }, c: {} },
    sets: [{ id: "A001", name: "An album" }] };
  assert.equal(menuLabel("a", own, {}), "Me – Mine");
  assert.equal(menuLabel("b", own, {}), "Theme");
  assert.equal(menuLabel("c", own, { c: "03 - A File Name.mp3" }), core.credit("c", own, { c: "03 - A File Name.mp3" }).title);
  assert.equal(menuLabel("nope", own, {}), "");
  assert.equal(menuLabel("a", { tracks: own.tracks }, {}), "Me – Mine");                 // no album known
  assert.equal(menuLabel("x", { tracks: { x: { title: "T", artist: "A", group: "album", origin: "bundled", set: "A999" } }, sets: [] }, {}), "A – T");
});

test("nowLine: under what plays, an album song shows its album and number and a battle theme its collection", () => {
  const lib = library();
  assert.equal(nowLine(dunesIds[2], lib), "The Dunes  ·  03 / 06");
  assert.equal(nowLine(sets.A007.tracks[6].id, lib), "VANA AFTER HOURS  ·  07 / 14");
  assert.equal(nowLine(DEFAULTS.solo, lib), "Melodies of Forever: Battle Themes Vol. I");
  assert.equal(nowLine(vol6Ids[1], lib), "Melodies of Forever: Battle Themes Vol. VI — The Linkshell Calls");
  assert.equal(nowLine(BEFORE.vxx[2], lib), "Melodies of Forever: Battle Themes Vol. XX");
  assert.equal(nowLine(BONUS, lib), "Melodies of Forever: Battle Themes Vol. XX");
  // nothing new for the tracks that showed no line before: the other gameplay music, promos, the podcast, imports
  for (const id of [DEFAULTS.fishing, DEFAULTS.venture, DEFAULTS.moghouse, DEFAULTS.mount, "9c66b7937662c2ab3decdd756805756d",
    sets.G006.tracks[0].id, sets.P001.tracks[0].id, "nope"]) assert.equal(nowLine(id, lib), "", id);
  assert.equal(nowLine("a", { tracks: { a: { title: "Mine", mode: "Solo", album: "Anything", group: "gameplay", origin: "import" } } }), "");
  assert.equal(nowLine("a", { tracks: { a: { mode: "Solo", group: "gameplay", origin: "bundled" } } }), "");
  assert.equal(nowLine("a", null), "");
});

test("albumOf: Windows Now Playing is told a battle theme's collection, and every other track's set as before", () => {
  const lib = library();
  assert.equal(albumOf(BONUS, lib), "Melodies of Forever: Battle Themes Vol. XX");
  assert.equal(albumOf(vol6Ids[0], lib), "Melodies of Forever: Battle Themes Vol. VI — The Linkshell Calls");
  assert.equal(albumOf(DEFAULTS.party, lib), "Melodies of Forever: Battle Themes Vol. I");
  assert.equal(albumOf(dunesIds[0], lib), "The Dunes");
  assert.equal(albumOf(sets.A007.tracks[13].id, lib), "VANA AFTER HOURS");
  // unchanged for the rest: the name of the set the track is filed in
  assert.equal(albumOf(DEFAULTS.fishing, lib), sets.G002.name);
  assert.equal(albumOf("9c66b7937662c2ab3decdd756805756d", lib), sets.G001.name);
  assert.equal(albumOf(sets.P001.tracks[0].id, lib), sets.P001.name);
  assert.equal(albumOf("a", { tracks: { a: { set: "A001", group: "album", origin: "import" } }, sets: [{ id: "A001", name: "An album" }] }), "An album");
  assert.equal(albumOf("a", { tracks: { a: {} } }), "");
  assert.equal(albumOf("nope", lib), "");
  assert.equal(albumOf("a", null), "");
});

// ---------- the page's own menu code (app/app.js), run here on stand-ins for the page ----------
// As in afterhours0180.test.js: the menu functions are taken from app.js as they are; core.js is the real code.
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
    + ["option", "keptChoice", "titleOf", "trackOptions", "battleOptions", "themeGroups", "renderAssignments"]
      .map(fn).join("\n") + "\nreturn { renderAssignments, trackOptions };";
  const names = Object.keys(stand).filter(name => /^[A-Za-z_$][\w$]*$/.test(name));
  return { ...new Function(...names, code)(...names.map(name => stand[name])), fields };
}
const rows = list => list.map(e => e.tag === "optgroup" ? ["# " + e.label, rows(e.children)] : [e.label, e.value]);
const values = list => list.flatMap(e => e.tag === "optgroup" ? values(e.children) : [e.value]);

test("the page: the battle menus list each size's themes Vol. I to VI and then XX, and offer the bonus track marked as one", () => {
  const lib = library();
  const state = { library: lib, catalog: Object.fromEntries(Object.keys(lib.tracks).map(id => [id, id + ".mp3"])),
    defaults: { ...DEFAULTS }, prefs: settings({ slots: { ...DEFAULTS } }) };
  const { renderAssignments, trackOptions, fields } = pageMenus(state);
  renderAssignments();
  const offered = Object.keys(lib.tracks).filter(id => !["commercial", "episode"].includes(lib.tracks[id].role)).sort();
  for (const slot of ARRANGEMENTS) {
    const menu = rows(fields["slot-" + slot].children);
    assert.deepEqual(menu.map(r => r[0]), ["Unassigned", "# Battle themes (Melodies of Forever)", "# Other music"], slot);
    const themes = menu[1][1];
    // 21 themes: Solo, Party, Alliance, and within each the seven sets in menu order
    assert.deepEqual(themes.slice(0, 21).map(r => r[1]), ARRANGEMENTS.flatMap((kind, i) =>
      [BEFORE.main[i], BEFORE.alt[i], BEFORE.v3[i], BEFORE.v4[i], BEFORE.v5[i], vol6Ids[i], BEFORE.vxx[i]]), slot);
    assert.deepEqual(themes.slice(0, 7).map(r => r[0].split(" — ").slice(0, 2).join(" — ")), ["Solo — Vol. I", "Solo — Vol. II",
      "Solo — Vol. III", "Solo — Vol. IV", "Solo — Vol. V", "Solo — Vol. VI", "Solo — Vol. XX"]);
    assert.equal(themes[5][0], "Solo — Vol. VI — The Linkshell Calls — J-NULL × NØX – One Blade Out");
    assert.equal(themes[6][0], "Solo — Vol. XX — J-NULL × NØX – The Second Experiment");
    // after them the set's two tracks that are no mode's theme: Choose to Fight, and the bonus with its badge words
    assert.deepEqual(themes.slice(21), [
      ["J-NULL × NØX – Choose to Fight (Special Battle Theme XIFO Exclusive) | Melodies of Forever", "9c66b7937662c2ab3decdd756805756d"],
      ["Bonus Track — Vol. XX — J-NULL × NØX – The First Experiment (Origin Story)", BONUS]]);
    // every track once, and the menu shows the slot's own default as chosen: nothing was assigned by the update
    assert.deepEqual(values(fields["slot-" + slot].children).slice(1).sort(), offered, slot);
    assert.equal(fields["slot-" + slot].value, DEFAULTS[slot], slot);
  }
  // the other menus offer the bonus under its plain title, and the six Dunes songs with their album
  const plain = Object.fromEntries(trackOptions().map(o => [o.value, o.label]));
  assert.equal(plain[BONUS], "J-NULL × NØX – The First Experiment (Origin Story) | Melodies of Forever: Battle Themes Vol. XX");
  assert.equal(plain[dunesIds[5]], "J-NULL × NØX – 300 TNL {Just for a short time is fine.} (Camp Take) | The Dunes");
  assert.equal(new Set(Object.values(plain)).size, Object.values(plain).length);       // no two lines read the same
});

test("the release: the version is the same everywhere it is written", () => {
  const pkg = JSON.parse(readFileSync(here("package.json"), "utf8"));
  assert.equal(pkg.version, "0.24.0");
  assert.match(readFileSync(here("app/index.html"), "utf8"), /<footer>VanaSync · 0\.24\.0 <span>/);
  assert.match(readFileSync(here("CHANGELOG.md"), "utf8"), /^## 0\.24\.0\b/m);
});

// ---------- (0.19.1) NØX's editorial decisions of 27 Dec ----------
test("NØX's decisions: settled credits, the LP's name, no Resonance import, one label form, the native choice first", () => {
  const all = catalog.sets.flatMap(s => s.tracks);
  assert.deepEqual(all.filter(t => /NOX|Nox/.test(t.artist)).map(t => t.title), []);
  assert.deepEqual(catalog.sets.filter(s => /NOX/.test(s.artist || "")), []);
  assert.equal(sets.G006.tracks.every(t => t.artist === "J-NULL × NØX"), true);
  assert.deepEqual([sets.A006.artist, sets.A006.tracks[0].artist], ["DISSØNANCE", "DISSØNANCE"]);
  assert.equal(sets.A005.name, "また、ヴァナ・ディールで。｜See You Again in Vana’diel");
  assert.equal(matchesSearch(sets.A005.name, "See You Again in Vana’diel"), true);
  assert.equal(sets.A001.tracks.length === 12 && !sets.A001.tracks.some(t => /Dolph-In|Plume/.test(t.title)), true);
  // the label: every part, then with a part missing
  assert.equal(core.musicLabel({ title: "T", artist: "A" }, "B"), "A – T | B");
  assert.equal(core.musicLabel({ title: "T", artist: "" }, "B"), "T | B");
  assert.equal(core.musicLabel({ title: "T", artist: "A" }), "A – T");
  assert.equal(core.musicLabel({ title: "", artist: "A" }, "B"), "");
  const named = { title: "ROOTS", artist: "J-NULL × NØX", album: "VANA AFTER HOURS" };
  assert.equal(core.windowTitle(named, true), "Paused — VanaSync — J-NULL × NØX – ROOTS | VANA AFTER HOURS");
  assert.equal(core.nowPlayingText(named), "J-NULL × NØX – ROOTS | VANA AFTER HOURS");
  // the first row of the Battle music menu is not a new default: a fresh player starts where 0.18.0 did, a saved choice stays
  assert.deepEqual([settings({}).mode, settings({}).battleSet], ["Vanilla", "main"]);
  assert.deepEqual([settings({ mode: "Vanilla" }).mode, settings({ mode: "Resonance", battleSet: "vxx" }).battleSet], ["Vanilla", "vxx"]);
});
