// (0.15.0) media.js has no imports of its own, so this stays loadable in the browser ("/core.js") and in Node
import { mediaSettings, episodeMarks } from "./media.js";
export const ARRANGEMENTS = ["solo", "party", "alliance"];
export const SLOTS = ["solo", "party", "alliance", "nativeSolo", "nativeParty",
  "nativeAlliance", "exploration", "cutscene", "ambience", "fishing", "venture", "moghouse", "mount"];
// (2026-11-27, J's usability, Mog House and Radio handoffs) what the player listens to:
//   game      Game Sync: the game decides (battle music, fishing, the Ventures window, Mog Houses, else the game's music)
//   playlist  an album or a saved playlist, in order
//   radio     a shuffled mix of the listening albums chosen
//   fishing / venture   that tune, chosen by hand, until something else is chosen
// (2026-11-29, J's Mount Music handoff) mount: Mount Music, chosen by hand, like fishing / venture
export const LISTEN = ["game", "playlist", "radio", "fishing", "venture", "mount", "podcast"];   // (0.12.0) podcast
export const FISHING_HOLD = 20;     // seconds the fishing tune stays after the last fishing state (between casts)
export const MOUNT_HOLD = 8;        // seconds Mount Music stays after the last riding state (zoning while mounted
                                    // shows no status for a moment; a fight or a cutscene ends it at once)
// Mog Houses with a door in a town, by zone (the game's zone ids). The music follows the zone-in's Mog House state, so
// a Mog House in a zone missing here still plays the "All Mog Houses" choice; this list is only for choosing per house.
export const MOG_HOUSES = [
  { zone: 230, name: "Southern San d'Oria", nation: "San d'Oria" },
  { zone: 231, name: "Northern San d'Oria", nation: "San d'Oria" },
  { zone: 232, name: "Port San d'Oria", nation: "San d'Oria" },
  { zone: 234, name: "Bastok Mines", nation: "Bastok" },
  { zone: 235, name: "Bastok Markets", nation: "Bastok" },
  { zone: 236, name: "Port Bastok", nation: "Bastok" },
  { zone: 238, name: "Windurst Waters", nation: "Windurst" },
  { zone: 239, name: "Windurst Walls", nation: "Windurst" },
  { zone: 240, name: "Port Windurst", nation: "Windurst" },
  { zone: 241, name: "Windurst Woods", nation: "Windurst" },
  { zone: 243, name: "Ru'Lude Gardens", nation: "Jeuno" },
  { zone: 244, name: "Upper Jeuno", nation: "Jeuno" },
  { zone: 245, name: "Lower Jeuno", nation: "Jeuno" },
  { zone: 246, name: "Port Jeuno", nation: "Jeuno" },
  { zone: 50, name: "Aht Urhgan Whitegate", nation: "Aht Urhgan" },
  { zone: 48, name: "Al Zahbi", nation: "Aht Urhgan" }
];
// (0.15.0) volUp / volDown / volMute: VanaSync's own volume shortcuts, unassigned until chosen (Settings > Media controls)
export const KEYS = { collapse: "F2", album: "F3", emergency: "F8", volUp: "", volDown: "", volMute: "" };
const idPattern = /^[a-f0-9]{32}$/;
const validId = value => typeof value === "string" && idPattern.test(value);
const listId = /^p[a-z0-9]{1,16}$/;
const setId = /^[GAL]\d{3}$/;   // (0.5.0) L: the Launcher Collection
const text = (value, max = 80) => typeof value === "string"
  ? value.replace(/[\u0000-\u001f\u007f]/g, "").trim().slice(0, max) : "";
const zoneChoice = value => value === "native" || validId(value) ? value : "";
const number = (value, fallback, min, max) => typeof value === "number" && Number.isFinite(value)
  ? Math.max(min, Math.min(max, value)) : fallback;

function windowSizesOf(raw) {
  const out = {};
  if (raw && typeof raw === "object")
    for (const look of ["musicbox", "crystal", "nox", "vsr"]) {
      const v = raw[look];
      if (Array.isArray(v) && v.length === 2 && v.every(n => Number.isFinite(n) && n > 0 && n < 20000))
        out[look] = [Math.round(v[0]), Math.round(v[1])];
    }
  return out;
}

// (0.17.1, J's Final Album Numbering handoff, 24 Dec) The album ids were renumbered once so that they run A001 to A006:
// Launcher Themes (the old A004) is retired, Gilded Empire is A004 (was A005), the NØX LP is A005 (was A006) and
// Holiday Specials is A006 (was A007 in the unreleased 0.17.0). Three ids now name a different album than before, so
// settings saved before that are moved over exactly once. catalogVersion marks settings that use the final ids; settings
// without the mark are read as the old ids, in one pass from the values as they were saved (never one replacement on
// top of another). Songs are not touched: playlists, hidden songs, slots and song choices go by song id.
// A later renumbering needs a higher CATALOG_VERSION and its own map here.
export const CATALOG_VERSION = 2;
const ALBUM_MOVED = { A005: "A004", A006: "A005", A007: "A006" };
// (0.18.0) A007 names a new album now, Vana After Hours. That is safe for this move: only settings without the mark are
// moved, and those were saved before 0.17.1, when the only A007 there ever was is the unreleased 0.17.0's Holiday
// Specials. Settings with the mark keep A007 as it is (tests/afterhours0180.test.js).

// Settings from before the renumbering, with their album ids as the final ones. The four places that name an album:
// Radio's ticked albums, the albums Radio was already offered, the Playlist Mode album, and an album's shuffled order.
// The old A004 held one song, A Starlight to Remember, which lives in Holiday Specials (A006) now: a choice made for
// it follows the song there, unless these settings already knew Holiday Specials (as A007, from 0.17.0, which had
// carried that choice over itself; the newer choice wins).
export function finalAlbums(raw) {
  if (!raw || typeof raw !== "object" || (Number(raw.catalogVersion) || 0) >= CATALOG_VERSION) return raw;
  const list = value => Array.isArray(value) ? value : [];
  const order = raw.albumOrder && typeof raw.albumOrder === "object" && !Array.isArray(raw.albumOrder) ? raw.albumOrder : {};
  const knewHoliday = list(raw.radioKnown).includes("A007") || list(raw.radio).includes("A007") || "A007" in order;
  const move = id => id === "A004" ? (knewHoliday ? null : "A006") : ALBUM_MOVED[id] ?? id;
  const moved = ids => [...new Set(list(ids).map(move).filter(id => id !== null))];
  const albumOrder = {};
  for (const [set, ids] of Object.entries(order)) if (set !== "A004") albumOrder[ALBUM_MOVED[set] ?? set] = ids;
  if ("A004" in order && !("A007" in order)) albumOrder.A006 = order.A004;
  const out = { ...raw, albumOrder, catalogVersion: CATALOG_VERSION };
  if (Array.isArray(raw.radio)) out.radio = moved(raw.radio);
  if (Array.isArray(raw.radioKnown)) out.radioKnown = moved(raw.radioKnown);
  // Playlist Mode: the old Launcher Themes always meant its one song, so it becomes Holiday Specials either way
  if (typeof raw.active === "string" && raw.active.startsWith("set:")) {
    const id = raw.active.slice(4);
    out.active = "set:" + (id === "A004" ? "A006" : ALBUM_MOVED[id] ?? id);
  }
  return out;
}

export function settings(raw = {}) {
  raw = raw && typeof raw === "object" ? raw : {};
  raw = finalAlbums(raw);       // (0.17.1) album ids from before the renumbering, once
  const album = Array.isArray(raw.album) ? raw.album.filter(validId).slice(0, 200) : [];
  // Saved playlists. A player from before 2026-11-27 had one list (album): it becomes the playlist "My album".
  const seen = new Set();
  let playlists = Array.isArray(raw.playlists) ? raw.playlists.filter(p => p && listId.test(p.id) && !seen.has(p.id)
    && seen.add(p.id)).slice(0, 50).map(p => ({ id: p.id, name: text(p.name) || "Playlist",
    tracks: Array.isArray(p.tracks) ? p.tracks.filter(validId).slice(0, 200) : [] })) : null;
  if (!playlists) playlists = album.length ? [{ id: "palbum", name: "My album", tracks: [...album] }] : [];
  const active = typeof raw.active === "string" && (setId.test(raw.active.slice(4)) && raw.active.startsWith("set:")
    || raw.active.startsWith("pl:") && playlists.some(p => "pl:" + p.id === raw.active)) ? raw.active
    : playlists.length ? "pl:" + playlists[0].id : "";
  const listen = LISTEN.includes(raw.listen) ? raw.listen : raw.albumOn === true ? "playlist" : "game";
  const zones = {};
  for (const [key, value] of Object.entries(raw.zones && typeof raw.zones === "object" ? raw.zones : {}))
    if (/^mog(?::\d{1,4})?$/.test(key) && zoneChoice(value)) zones[key] = value;
  const cursor = Math.floor(number(raw.cursor, 0, 0, 199));   // (the queue's length is checked where it is known)
  const usedKeys = new Set();
  const keys = {};
  const slots = {};
  for (const slot of SLOTS) slots[slot] = validId(raw.slots?.[slot]) ? raw.slots[slot] : "";
  for (const action of Object.keys(KEYS)) {
    const value = raw.keys?.[action] ?? KEYS[action];
    if (/^(?:F[2-9]|[A-Z])$/.test(value) && !usedKeys.has(value)) {
      keys[action] = value;
      usedKeys.add(value);
    } else {
      keys[action] = "";
    }
  }
  return {
    // (0.20.0) Boss Encounter Melodies: a part of its own, off unless switched on
    bosses: bossSettings(raw.bosses),
    mode: ["Vanilla", "Resonance", "Off"].includes(raw.mode) ? raw.mode : "Vanilla",
    // (0.10.0, J's Alternate Battle Theme Selection handoff) which VanaSync battle set plays: "main" (VanaSync Battle
    // Themes, everyone's setting so far) or "alt" (VanaSync Battle Themes (Alt)). Kept across restarts.
    // (0.13.0, J's Melodies of Forever Six Battle Profiles handoff) six sets: Vol. 1 ("main"), Vol. 2 ("alt", the
    // value kept from 0.10.0 so an existing pick stays the same music), Vol. 3, 4, 5 and Vol. XX
    // (0.19.0) seven: "v6" is Vol. VI — The Linkshell Calls. Every earlier value means the music it always meant.
    battleSet: BATTLE_SETS.includes(raw.battleSet) ? raw.battleSet : "main",
    override: ARRANGEMENTS.includes(raw.override) ? raw.override : "auto",
    grace: number(raw.grace, 5, 0, 30), fade: number(raw.fade, 0.8, 0, 4),
    sync: raw.sync === true, slots, album, cursor,
    position: number(raw.position, 0, 0, 86400), listen, playlists, active, zones,
    radio: [...new Set(Array.isArray(raw.radio) ? raw.radio.filter(v => setId.test(v) || v === "mine") : [])],
    radioInterrupt: raw.radioInterrupt === true, nowPlaying: raw.nowPlaying === true,
    // (2026-12-02, J's Radio Commercials handoff) station promos on Radio: on for new installs, one after at least
    // promoSongs finished songs AND promoMinutes of Radio music listened to
    promos: raw.promos !== false,
    promoSongs: Math.round(number(raw.promoSongs, PROMO_SONGS, 3, 20)),
    promoMinutes: Math.round(number(raw.promoMinutes, PROMO_MINUTES, 5, 60)),
    paused: raw.paused === true, repeat: raw.repeat === true,
    interrupt: raw.interrupt === true, locked: raw.locked === true,
    collapsed: raw.collapsed === true, transparency: number(raw.transparency, 1, 0.45, 1),
    scale: number(raw.scale, 1, 0.75, 1.4),
    x: number(raw.x, 0, -10000, 10000), y: number(raw.y, 0, -10000, 10000),
    volume: Object.fromEntries(["battle", "exploration", "album", "ambience"]
      .map(key => [key, number(raw.volume?.[key], key === "ambience" ? 0.4 : 0.8, 0, 1)])),
    keys,
    // (0.4.0) the window follows what the player shows
    fitWindow: raw.fitWindow !== false,
    // (0.11.0) the themed window's size, per look: { musicbox: [w, h], ... } (shell.js checks it again before use)
    windowSizes: windowSizesOf(raw.windowSizes),
    // (0.6.0, J's Crystal Resonance handoff) the look: Music Box for fresh installs and for the old default blue
    // (Classic), once; a look chosen on purpose stays. skinVersion makes the migration run once and never again.
    theme: skinOf(raw), skinVersion: SKIN_MIGRATION,
    hud: hudSettings(raw.hud),
    // (0.6.0, J's NOX Has Concerns handoff) sound: a source preference for Game Sync (Forever = everything as before),
    // loudness levelling (off unless chosen), and the zone track picking up where it was after a fight
    profile: PROFILES.includes(raw.profile) ? raw.profile : "forever",
    level: raw.level === true,
    resume: raw.resume !== false,
    // (0.12.0, J's Resume Battle Music handoff) a battle theme continues from where it last stopped instead of
    // starting over at every fight. Off unless chosen (every install keeps the restart it had); the places
    // themselves are kept by the player for one session only.
    battleResume: raw.battleResume === true,
    // (0.12.0, J's Podcasts handoff) Podcasts keeps its own place and pause, apart from Playlist and Radio
    podcast: { set: /^P\d{3}$/.test(raw.podcast?.set) ? raw.podcast.set : "",
      cursor: Math.floor(number(raw.podcast?.cursor, 0, 0, 999)),
      position: number(raw.podcast?.position, 0, 0, 86400), paused: raw.podcast?.paused === true,
      // (0.15.0, J's Windows Media Controls handoff) each episode's own place: { episode id: seconds }
      marks: episodeMarks(raw.podcast?.marks) },
    // (0.15.0) Settings > Media controls: hardware media keys, Windows Now Playing, podcast places, own volume shortcuts
    media: mediaSettings(raw.media),
    // (0.6.0, J's VSR handoff) VSR's street labels and its Radio splash: cosmetic, both off unless chosen
    vsrLabels: raw.vsrLabels === true, vsrSplash: raw.vsrSplash === true,
    jokes: raw.jokes !== false,       // Crayon NOX's one-liners in the in-game icon's hover text (only with NOX)
    // (0.8.0) an album's shuffled order after "Shuffle available tracks" ({ setId: [track ids] })
    albumOrder: Object.fromEntries(Object.entries(raw.albumOrder && typeof raw.albumOrder === "object" ? raw.albumOrder : {})
      .filter(([set, ids]) => setId.test(set) && Array.isArray(ids))
      .map(([set, ids]) => [set, ids.filter(id => typeof id === "string" && /^[a-f0-9]{32}$/.test(id)).slice(0, 200)])),
    // (0.8.0) the one-time "New on VanaSync" notice for a newly released song (on unless switched off)
    releaseNotice: raw.releaseNotice !== false,
    // (0.8.0) the listening albums Radio has already been offered: a new album joins Radio once; a choice made after
    // that (unticking it) stays
    radioKnown: [...new Set(Array.isArray(raw.radioKnown) ? raw.radioKnown.filter(v => setId.test(v)) : [])],
    // (0.17.1) these settings name albums by the final ids (see finalAlbums above)
    catalogVersion: CATALOG_VERSION
  };
}

// (0.6.0) The looks, in the title bar's fixed order: Resonance Music Box, Crystal Resonance, Crayon NOX, VSR. Classic
// (the original blue) is kept only as the fallback a missing look falls back to; it is no longer offered.
export const SKINS = ["musicbox", "crystal", "nox", "vsr"];
export const SKIN_NAMES = { musicbox: "Resonance Music Box", crystal: "Crystal Resonance", nox: "Crayon NOX",
  vsr: "VSR (VanaSync Radio)", classic: "Classic" };
export const SKIN_SWATCH = { musicbox: "#94633E", crystal: "#51C9FF", nox: "#DED2B9", vsr: "#C7F83E" };
export const SKIN_MIGRATION = 1;
function skinOf(raw) {
  const theme = typeof raw.theme === "string" ? raw.theme : "";
  if ((Number(raw.skinVersion) || 0) >= SKIN_MIGRATION) return THEMES.includes(theme) ? theme : "musicbox";
  return SKINS.includes(theme) ? theme : "musicbox";      // fresh, or the old default blue: Music Box (once)
}
// The skin the in-game icon wears: the window's (the usual), or one chosen for it under In-game icon
export function hudSkin(prefs) {
  const own = prefs.hud?.skin;
  if (SKINS.includes(own)) return own;
  return SKINS.includes(prefs.theme) ? prefs.theme : "musicbox";
}

// (0.6.0) Mode colours (the same in the window and the icon): Sync sapphire, Radio amber, Playlist amethyst, Manual
// emerald; paused and not started dim grey, not connected crimson. VSR has its own street palette.
export const MODE_COLOURS = { sync: "#51C9FF", radio: "#EAB64F", playlist: "#B18AFF", manual: "#55DBA1",
  paused: "#A0A8B5", inactive: "#A0A8B5", disconnected: "#EE6868" };
export const VSR_COLOURS = { sync: "#23D5ED", radio: "#C7F83E", playlist: "#C18AFF", manual: "#FF672B",
  paused: "#A0A8B5", inactive: "#A0A8B5", disconnected: "#EE6868" };

// (0.6.0, J's NOX Has Concerns handoff) Sound profiles: which sources Game Sync may play. They are preferences, not
// modes: Playlist, Radio and music chosen by hand keep exactly what was chosen. A slot nobody changed follows the
// profile; a slot you changed yourself (Track assignments, Mount Music, a Mog House's own choice) always wins.
//   forever    Melodies of Forever: every assignment as it is (the behaviour before 0.6.0, and the default)
//   classic    Vanilla: the game's own music in Game Sync
//   hybrid     per slot, the game's own or the VanaSync track, chosen once per zone visit (no rerolls)
//   community  only tracks from a community set; the game's own otherwise (none are in the catalog yet)
//   personal   only your own imports; the game's own otherwise
// Never a random song for a slot: when the profile has nothing for it, the game's own music plays.
export const PROFILES = ["forever", "classic", "hybrid", "community", "personal"];
export const PROFILE_NAMES = { forever: "Forever", classic: "Classic", hybrid: "Hybrid", community: "Community",
  personal: "Personal" };
function flip(text) {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
  return ((h >>> 0) & 1) === 1;
}
// The track a Game Sync slot plays under the profile: the id ("" when the slot is empty, as before), or null for the
// game's own music. ctx: { defaults, library, visit, seed }
export function profileTrack(prefs, slot, ctx = {}, id = prefs.slots[slot]) {
  const profile = PROFILES.includes(prefs.profile) ? prefs.profile : "forever";
  if (profile === "forever") return id || "";
  if (!id) return null;
  if (ctx.defaults && id !== (ctx.defaults[slot] || "")) return id;        // chosen by you: always
  const track = ctx.library?.tracks?.[id];
  if (profile === "hybrid") return flip(slot + "|" + (ctx.zone ?? 0) + "|" + (ctx.visit ?? 0) + "|" + (ctx.seed ?? 0))
    ? id : null;
  if (profile === "community") return track?.community === true ? id : null;
  if (profile === "personal") return track?.origin === "import" ? id : null;
  return null;                                                             // classic
}

// (0.4.0, In-Game Integration phase I) what the in-game icon may do. Position and size live in the add-on (per
// character); the player only keeps the choices. Every field has a safe default, so older settings simply gain them.
export const THEMES = ["musicbox", "crystal", "nox", "vsr", "classic"];
export function hudSettings(raw = {}) {
  raw = raw && typeof raw === "object" ? raw : {};
  return {
    show: raw.show !== false,                     // the icon itself (on when the add-on is there)
    badge: raw.badge !== false,                   // one small context badge in Game Sync
    glow: raw.glow === true,                      // a soft glow while music plays (off)
    toast: raw.toast === true,                    // Now Playing note on a track change (off)
    mini: raw.mini === true,                      // (0.23.0) a small arrow on the icon opens a mini player (off)
    toastSeconds: number(raw.toastSeconds, 4, 2, 10),
    artist: raw.artist !== false,                 // the artist in the note and the tooltip
    quietInCombat: raw.quietInCombat !== false,   // no note during a fight
    hideInCutscene: raw.hideInCutscene !== false, // the icon steps aside in cutscenes
    strictLock: raw.strictLock === true,          // Shift no longer moves or sizes the icon
    autoRecover: raw.autoRecover !== false,       // (0.7.0) the launcher opens the player again after a crash (on)
    skin: ["musicbox", "crystal", "nox", "vsr"].includes(raw.skin) ? raw.skin : "auto",   // (0.6.0) follows the window
    reset: Math.floor(number(raw.reset, 0, 0, 1e6))   // raised by "Reset position and size"
  };
}

export function arrangement(prefs, game) {
  if (prefs.override !== "auto") return prefs.override;
  if (game.alliance || game.members > 6) return "alliance";
  return game.members > 1 ? "party" : "solo";
}

// ---------- (0.20.0, J-NULL and NØX's Boss Chronicles pilot v1.3) Boss Encounter Melodies ----------
// Music for registered boss fights, off unless switched on. Off, or on and outside such a fight, nothing here changes
// what plays. It only ever lays a choice over the ordinary one while the fight lasts: battle sets, slots, playlists and
// Radio are never written to. The add-on (0.8.0, boss.lua) says which fight and which part it is; the player never
// guesses it from a name, a target, an HP figure or the length of a song.
// tracks: the approved VanaSync recording of each part, by its track id; an empty one leaves the game's own music on.
// (To release one: add it to the catalog, put its id here.) (0.21.0) Boss Chronicles Vol. 01, album A009.
export const BOSSES = [
  { key: "shadow_lord", name: "Shadow Lord", place: "Throne Room · nation mission 5-2", zone: 165,
    parts: ["Part I", "Part II"], tracks: ["a8fb0eb71cb8e3d150e5f6e3c315616b", "5f2fa97a978bb7917a386ba7e0e00bd6"] },
  { key: "guivre", name: "Guivre", place: "Kuftal Tunnel", zone: 174, parts: ["The fight"], tracks: ["2b190d9a7646adcb2a7902a1fa92cf22"] }
];
export const BOSS_MODES = ["native", "vanasync", "custom"];
export function bossByKey(key) {
  return BOSSES.find(boss => boss.key === key) ?? null;
}
// { v, on, mode, set: { key: { mode, all, parts: [] } } }. mode "" follows the choice for every boss; all: the track for
// the whole fight; a part: "" follows it, "native" the game's own music, else a track. Kept by boss key and track id.
export function bossSettings(raw = {}) {
  raw = raw && typeof raw === "object" ? raw : {};
  const saved = raw.set && typeof raw.set === "object" ? raw.set : {};
  const set = {};
  for (const boss of BOSSES) {
    const own = saved[boss.key] && typeof saved[boss.key] === "object" ? saved[boss.key] : {};
    set[boss.key] = { mode: BOSS_MODES.includes(own.mode) ? own.mode : "", all: validId(own.all) ? own.all : "",
      parts: boss.parts.map((_, i) => zoneChoice(Array.isArray(own.parts) ? own.parts[i] : "")) };
  }
  return { v: 1, on: raw.on === true, mode: raw.mode === "vanasync" ? "vanasync" : "native", set,
    fanfare: fanfareSettings(raw.fanfare) };
}

// ---------- (0.21.0, J-NULL and NØX's Boss Chronicles Vol. 01, technical handoff v1.4) Boss Victory Fanfare ----------
// One short cue for every registered boss, played once after its last form is really dead. Off unless chosen. source:
// "off", "vanasync" (FAN-001, whole and once) or "custom" (id, from its place "from" for "length" seconds, or to its end
// when that comes first). delay: seconds after the victory. FFXI's own level-up fanfare is not offered: neither the
// player nor the add-on has a way to play a sound of the game's that is known to be safe.
export const FANFARE = "73d37f318716d69c13e26110a5c93d6e";
export const FANFARE_SOURCES = ["off", "vanasync", "custom"];
export const FANFARE_WINDOW = 10;        // seconds after the victory in which it may still start; later it never comes
export function fanfareSettings(raw = {}) {
  raw = raw && typeof raw === "object" ? raw : {};
  return { source: FANFARE_SOURCES.includes(raw.source) ? raw.source : "off", id: validId(raw.id) ? raw.id : "",
    from: number(raw.from, 0, 0, 3600), length: number(raw.length, 6, 2, 15), delay: number(raw.delay, 2.5, 0, 5) };
}
// The victory whose fanfare is still to come or plays: null, or { key, ep, id, due, from, length, wait }. wait: seconds
// until it may start. Ordinary combat, another fight and a zone change end it in CombatState; time ends it here.
export function fanfareNow(prefs, state, now) {
  const won = state.victory, want = prefs.bosses?.fanfare;
  if (!won || prefs.bosses.on !== true || !want || want.source === "off") return null;
  const id = want.source === "vanasync" ? FANFARE : want.id;
  if (!id) return null;
  const age = (now - won.at) / 1000;
  if (!won.started && age > FANFARE_WINDOW) return null;
  const custom = want.source === "custom";
  return { key: won.key, ep: won.ep, id, due: won.started === true || age >= want.delay, wait: Math.max(0, want.delay - age),
    from: custom ? want.from : 0, length: custom ? want.length : 0 };
}
// What a part of a boss fight plays: { id } or { id: "", why } for the game's own music.
export function bossTrack(prefs, key, part) {
  const boss = bossByKey(key);
  const own = prefs.bosses?.set?.[key];
  if (!boss || !own || !boss.parts[part - 1]) return { id: "", why: "" };
  const mode = own.mode || prefs.bosses.mode;
  if (mode === "vanasync") {
    const id = boss.tracks[part - 1];
    return id ? { id, why: "" } : { id: "", why: "soon" };
  }
  if (mode === "custom") {
    const choice = own.parts[part - 1] || own.all;
    return choice === "native" ? { id: "", why: "" } : choice ? { id: choice, why: "" } : { id: "", why: "unset" };
  }
  return { id: "", why: "" };
}
// The boss fight that counts now: null while the feature is off, outside a registered fight, or for a boss (or a part)
// this player does not know. held: between two forms, after the cutscene began, the game keeps its music until the next
// form really stands there.
export function bossNow(prefs, state) {
  const fight = state.game.boss;
  if (prefs.bosses?.on !== true || !fight || !bossByKey(fight.key)?.parts[fight.phase - 1]) return null;
  // (0.21.0) won, with a fanfare to come: the boss's own track makes way for it at once
  const over = fight.state === "won" && state.beaten === fight.ep
    && (prefs.bosses.fanfare.source === "vanasync" || (prefs.bosses.fanfare.source === "custom" && prefs.bosses.fanfare.id));
  const track = state.held || over ? { id: "", why: "" } : bossTrack(prefs, fight.key, fight.phase);
  return { key: fight.key, part: fight.phase, state: fight.state, ep: fight.ep, held: state.held === true, ...track };
}
export function bossLabel(key, part = 0) {
  const boss = bossByKey(key);
  if (!boss) return "";
  return boss.name + (part && boss.parts.length > 1 ? " · " + boss.parts[part - 1] : "");
}

export class CombatState {
  game = { engaged: false, members: 1, alliance: false, zone: 1, cutscene: false,
    fishing: false, venture: false, mog: false, mount: false };
  endedAt = null;
  fishedAt = null;     // when the character was last seen fishing (casts have short gaps between them)
  rodeAt = null;       // (2026-11-29) when the character was last seen riding
  held = false;        // (0.20.0) a boss fight between two forms, once its cutscene has begun
  afterBoss = false;   // (0.20.0) the last fight was a registered boss's (its end is no reason for battle music)
  victory = null;      // (0.21.0) { key, ep, at, started }: a registered boss just beaten, for its fanfare; once per fight
  beaten = null;       // (0.21.0) that fight's number: its own track does not come back after the fanfare
  visit = 0;           // (0.6.0) counts zone changes: a zone visit (Hybrid's choices, the zone track's place)

  update(snapshot, now) {
    // (0.6.0, J's Battle Synchronization fix) add-on 0.6.0 says when a fight really is on ("battle": engaged with a
    // monster fighting you or your party, and while party combat goes on); older add-ons only say "engaged"
    // (the battle field itself is not kept: a later update built from this state says "engaged" again)
    if (typeof snapshot.battle === "boolean") {
      const { battle, ...rest } = snapshot;
      snapshot = { ...rest, drawn: snapshot.engaged === true, engaged: battle };
    }
    // (0.20.0) the boss fight: a repeated or late report never takes a fight back to an earlier part
    const before = this.game.boss ?? null;
    let boss = snapshot.boss ?? null;
    if (boss && before && boss.key === before.key && boss.ep === before.ep
        && (boss.phase < before.phase || (boss.phase === before.phase && before.state === "won"))) boss = before;
    // (0.21.0) beaten: seen going from a fight to won, in one and the same fight (never a report that starts with won)
    if (boss?.state === "won" && before && before.state !== "won" && before.key === boss.key && before.ep === boss.ep) {
      this.victory = { key: boss.key, ep: boss.ep, at: now, started: false };
      this.beaten = boss.ep;
    } else if (this.victory && ((snapshot.zone ?? this.game.zone) !== this.game.zone || (boss && boss.ep !== this.victory.ep)
        || (!boss && snapshot.engaged))) this.victory = null;      // another place, another boss, an ordinary fight
    if (!boss || boss.state !== "gap") this.held = false;
    else if (snapshot.cutscene) this.held = true;
    if (snapshot.engaged) this.afterBoss = false;
    else if (before && !boss) this.afterBoss = true;
    if (boss) snapshot = { ...snapshot, boss };
    else if ("boss" in snapshot) {
      const { boss: none, ...rest } = snapshot;
      snapshot = rest;
    }
    if ((snapshot.zone ?? this.game.zone) !== this.game.zone) this.visit++;
    // (0.10.1, J's Game Sync Verification handoff) the player only passes a snapshot on when it changes, so "the last
    // riding / fishing state" is the moment it stopped, not the last time it was set: a ride or a fishing spell longer
    // than the hold used to end its music at once on dismount (and on every zone line while riding)
    if (this.game.mount && !snapshot.mount) this.rodeAt = now;
    if (this.game.fishing && !snapshot.fishing) this.fishedAt = now;
    if (this.game.engaged && !snapshot.engaged) this.endedAt = now;
    if (snapshot.engaged) this.endedAt = null;
    // a fight, a cutscene or another zone ends the fishing hold (casting again starts it again)
    if (snapshot.engaged || snapshot.cutscene || (snapshot.zone ?? this.game.zone) !== this.game.zone) this.fishedAt = null;
    if (snapshot.fishing) this.fishedAt = now;
    if (snapshot.engaged || snapshot.cutscene) this.rodeAt = null;
    if (snapshot.mount) this.rodeAt = now;
    this.game = { fishing: false, venture: false, mog: false, mount: false, ...snapshot };
  }

  // (0.21.0) the fanfare was heard, was cut short, or must not come any more
  endVictory() {
    this.victory = null;
  }

  // The activity the game shows now: "fishing" (also for FISHING_HOLD seconds after the last fishing state),
  // "venture" (the Ventures window is open), or "". A new zone, combat or a cutscene ends the fishing hold.
  // (2026-11-29) "mount" while riding (also MOUNT_HOLD seconds after the last riding state), after fishing and before
  // the Ventures window.
  activity(now) {
    if (this.game.fishing || (this.fishedAt !== null && now - this.fishedAt < FISHING_HOLD * 1000)) return "fishing";
    if (this.game.mount || (this.rodeAt !== null && now - this.rodeAt < MOUNT_HOLD * 1000)) return "mount";
    return this.game.venture ? "venture" : "";
  }

  forgetFishing() {
    this.fishedAt = null;
    this.rodeAt = null;
  }

  phase(now, grace) {
    if (this.game.engaged) return "combat";
    if (this.endedAt !== null && now - this.endedAt < grace * 1000) return "grace";
    return "exploration";
  }
}

// The music for the Mog House the character is in: that house's own choice, else "All Mog Houses", else the bundled
// Mog House theme. "native" is the game's own music. null outside a Mog House.
export function zoneMusic(prefs, game, ctx = null) {
  if (!game.mog) return null;
  const own = prefs.zones["mog:" + game.zone] || prefs.zones.mog;
  // (0.6.0) the bundled default follows the sound profile; a house's own choice or "All Mog Houses" always wins
  const choice = own || (ctx ? profileTrack(prefs, "moghouse", ctx) ?? "native" : prefs.slots.moghouse);
  return { key: "zone/mog", id: choice === "native" ? "" : choice || "", native: choice === "native" || !choice };
}

// (0.12.0, J's report of 12 Dec) The game has one state for a cutscene and for every NPC conversation, chest, crystal
// and Survival Guide. Only Game Sync gives the music to the game in that state. Music chosen by hand (Playlist, Radio,
// Podcasts, and Fishing / Venture / Mount picked by hand) plays on through it: no pause when you open a chest.
export function handsOver(prefs, game) {
  const listen = prefs.listen || (prefs.albumOn ? "playlist" : "game");
  return game?.cutscene === true && listen === "game";
}

// ctx (2026-11-27): queue: the ids of the album or playlist being played (default: prefs.album, the old single list);
// radio: Radio's state now ({ id, index, position, paused }); no id: nothing to play.
export function select(prefs, state, now, emergency = false, ctx = {}) {
  const listen = prefs.listen || (prefs.albumOn ? "playlist" : "game");
  const queue = ctx.queue ?? prefs.album;
  const boss = bossNow(prefs, state);      // (0.20.0) null unless Boss Encounter Melodies is on and this is such a fight
  const fanfare = fanfareNow(prefs, state, now);      // (0.21.0) null unless a boss was just beaten and one is chosen
  let phase = state.phase(now, prefs.grace);
  // (0.20.0) after a boss's own music there is no ordinary battle theme for the seconds that follow the fight
  if (phase === "grace" && prefs.bosses?.on === true && state.afterBoss) phase = "exploration";
  const battle = phase !== "exploration";
  const kind = arrangement(prefs, state.game);
  const nativeBattle = "native" + kind[0].toUpperCase() + kind.slice(1);
  const native = battle ? nativeBattle : "exploration";
  const stack = [];
  // (0.6.0) what the sound profile needs to know: the bundled defaults, the library, this zone visit
  const sound = { defaults: ctx.defaults, library: ctx.library, zone: state.game.zone, visit: state.visit ?? 0,
    seed: ctx.seed ?? 0 };
  const add = (key, id, channel, ownership, match = null, loop = true, position = 0) => {
    stack.push({ key, id, channel, ownership, match, loop, position });
  };
  if (handsOver(prefs, state.game)) {
    add("cutscene", prefs.slots.cutscene, "exploration", "native");
  } else if (emergency) {
    add(native, prefs.slots[native], battle ? "battle" : "exploration", "native");
  } else if (listen === "fishing" || listen === "venture" || listen === "mount") {
    // chosen by hand: stays through fights and zoning until something else is chosen
    add("activity/" + listen, prefs.slots[listen], "activity", "custom");
    add(native, prefs.slots[native], battle ? "battle" : "exploration", "native");
  } else if (listen === "podcast") {
    // (0.12.0, J's Podcasts handoff) an episode chosen by hand: it stays through fights, mounts, fishing and zoning
    // (nothing of Game Sync takes over) and never has a promo. ctx.podcast: { queue, cursor, position, paused }
    const episodes = ctx.podcast?.queue ?? [];
    if (!ctx.podcast?.paused && episodes.length) {
      const at = Math.min(ctx.podcast.cursor ?? 0, episodes.length - 1);
      add("podcast/" + at, episodes[at], "podcast", "custom", null, false, ctx.podcast.position ?? 0);
      add(native, prefs.slots[native], battle ? "battle" : "exploration", "native");
    } else if (!ctx.podcast?.paused) {
      add("podcast/empty", "", "podcast", "custom", null, false);
      add(native, prefs.slots[native], battle ? "battle" : "exploration", "native");
    }
  } else if (listen === "playlist" && !(battle && prefs.interrupt && !prefs.paused)) {
    if (!prefs.paused && queue.length) {
      add("album/" + prefs.cursor, queue[prefs.cursor], "album", "custom",
        null, false, prefs.position);
      add(native, prefs.slots[native], battle ? "battle" : "exploration", "native");
    } else if (!prefs.paused) {
      add("album/empty", "", "album", "custom", null, false);
      add(native, prefs.slots[native], battle ? "battle" : "exploration", "native");
    }
  } else if (listen === "radio" && !(battle && prefs.radioInterrupt && !ctx.radio?.paused)) {
    // Radio keeps its own place and pause (ctx.radio: { id, index, position, paused })
    if (!ctx.radio?.paused && ctx.radio?.promo) {
      // (2026-12-02) a station promo between two songs: on Radio's channel, under its own key
      add("promo/" + ctx.radio.promo, ctx.radio.promo, "radio", "custom", null, false, 0);
      add(native, prefs.slots[native], battle ? "battle" : "exploration", "native");
    } else if (!ctx.radio?.paused && ctx.radio?.id) {
      add("radio/" + ctx.radio.index, ctx.radio.id, "radio", "custom", null, false, ctx.radio.position ?? 0);
      add(native, prefs.slots[native], battle ? "battle" : "exploration", "native");
    } else if (!ctx.radio?.paused) {
      add("radio/empty", "", "radio", "custom", null, false);
      add(native, prefs.slots[native], battle ? "battle" : "exploration", "native");
    }
  } else if (listen === "game" && fanfare?.due) {
    // (0.21.0) the fanfare after a registered boss's last form fell, once, over whatever Game Sync would play
    add("fanfare/" + fanfare.key + "/" + fanfare.ep, fanfare.id, "battle", "custom", null, false, fanfare.from);
    add(native, prefs.slots[native], battle ? "battle" : "exploration", "native");
  } else if (boss && (battle || listen === "game")) {
    // (0.20.0) a registered boss fight, wherever battle music could play: Game Sync, from the moment the fight is known
    // (nobody has to draw), or a list set to switch to battle music. One key for the whole fight: the same track for
    // both parts plays on, another one changes once.
    if (boss.id) add("boss/" + boss.key + "/" + boss.ep, boss.id, "battle", "custom");
    if (prefs.mode !== "Off" || boss.id) add(native, prefs.slots[native], battle ? "battle" : "exploration", "native");
  } else if (battle || listen !== "game") {
    // a fight (Game Sync, or a playlist / Radio set to switch to battle music)
    if (prefs.mode !== "Off") {
      const match = battle && prefs.sync ? "battle-shared-timeline" : null;
      const id = battle && prefs.mode === "Resonance" ? battleTheme(prefs, kind, sound) : null;
      if (id !== null) add(kind, id, "battle", "custom", match);
      add(native, prefs.slots[native], battle ? "battle" : "exploration", "native", match);
    }
  } else {
    // Game Sync out of a fight: fishing, a mount, the Ventures window, a Mog House, else the game's own music
    const activity = state.activity(now);
    const zone = zoneMusic(prefs, state.game, sound);
    const tune = activity ? profileTrack(prefs, activity, sound) : null;
    if (activity && tune !== null) add("activity/" + activity, tune, "activity", "custom");
    else if (zone && !zone.native) add(zone.key, zone.id, "zone", "custom");
    if (prefs.mode !== "Off" || activity || (zone && !zone.native))
      add(native, prefs.slots[native], "exploration", "native");
  }
  const ambience = !emergency && !handsOver(prefs, state.game) && prefs.slots.ambience
    ? { key: "ambience", id: prefs.slots.ambience, channel: "ambience", loop: true, position: 0 }
    : null;
  return { phase, kind, stack, ambience, listen, ...(boss ? { boss } : {}) };
}

export function nextAlbum(prefs, step, automatic = false, queue = prefs.album) {
  if (!queue.length) return;
  const next = Math.min(prefs.cursor, queue.length - 1) + step;
  if (automatic && next >= queue.length && !prefs.repeat) {
    prefs.paused = true;
    prefs.cursor = 0;
  } else {
    prefs.cursor = (next + queue.length) % queue.length;
  }
  prefs.position = 0;
}

// (2026-11-26, J's Choose to Fight update) the title shown for a file: its name without the extension and without the
// copy numbers a download adds at the very end ("Against the Odds (Solo Battle Theme) (1).mp3", "Track (2) (1).mp3").
// Only whole " (n)" groups at the end go, n from 1 to 99; words in brackets ("(Battle Theme)", "(Remix)", "(Live)") and
// numbers anywhere else stay. Display only: ids, files and assignments are untouched, and two files may show one title.
export function trackTitle(filename) {
  const dot = filename.lastIndexOf(".");
  const name = dot > 0 ? filename.slice(0, dot) : filename;
  const clean = name.replace(/(?:\s+\([1-9]\d?\))+\s*$/, "");
  return clean.trim() ? clean : name;
}

// (2026-11-27) The ordered tracks of what Playlist Mode plays: a saved playlist ("pl:<id>") or a catalog album
// ("set:A001", in its own order). Unknown: [].
export function queueOf(prefs, library) {
  if (prefs.active.startsWith("pl:")) return prefs.playlists.find(p => "pl:" + p.id === prefs.active)?.tracks ?? [];
  const set = prefs.active.slice(4);
  const inOrder = Object.entries(library?.tracks ?? {}).filter(([, t]) => t.set === set)
    .sort((a, b) => a[1].no - b[1].no).map(([id]) => id);
  // (0.8.0) "Shuffle available tracks" keeps a shuffled order for the album; songs that came since go after it
  const shuffled = prefs.albumOrder?.[set];
  if (!Array.isArray(shuffled)) return inOrder;
  const kept = shuffled.filter(id => inOrder.includes(id));
  return [...kept, ...inOrder.filter(id => !kept.includes(id))];
}

export function newPlaylistId(prefs, random = Math.random) {
  for (;;) {
    const id = "p" + Math.floor(random() * 2 ** 40).toString(36);
    if (!prefs.playlists.some(p => p.id === id)) return id;
  }
}

// Radio may only play listening music: tracks of an artist or community album (catalog group "album") and imports the
// player marked as listening music ("mine"). Gameplay tracks (battle, fishing, ventures, zones) and imports nobody
// classified never qualify, whatever playlist they are in.
// (0.21.0, J's Boss Chronicles Vol. 01 handoff) An album the catalog marks "radio": false (track.radio false) is listening
// music too, but never Radio's, whatever the saved settings say: not offered, not listed, not shuffled in.
function listeningTrack(track) {
  return !!track && track.role === "listening" && track.group !== "gameplay" && track.removed !== true
    && track.unavailable !== true;
}
export function radioEligible(track) {
  return listeningTrack(track) && track.radio !== false;
}

// (0.4.0, J's Library handoff) an import taken out of the library (soft removal): it keeps its record and every
// reference to it, but no list, menu, shuffle or queue offers it until it is restored
// (0.9.0, J's Resonance Album Release handoff) a launcher song an album recording replaces (library.tracks[id].replacedBy):
// saved playlists and album orders point at the album track instead (once, no duplicates). Assignments are left as
// they are. Returns true when prefs changed. Never throws.
export function remapReplaced(prefs, library) {
  if (!prefs || !Array.isArray(prefs.playlists)) return false;
  const by = id => library?.tracks?.[id]?.replacedBy;
  let changed = false;
  for (const list of prefs.playlists) {
    if (!Array.isArray(list?.tracks) || !list.tracks.some(by)) continue;
    const seen = new Set();
    list.tracks = list.tracks.map(id => by(id) || id).filter(id => !seen.has(id) && seen.add(id));
    changed = true;
  }
  return changed;
}

// (0.9.0, J's Battle Theme Organization handoff) "Solo — Default — Against the Odds — J-NULL & NOX",
// "Solo — Alternative 01 — One Blade Drawn — J-NULL × NOX"; "" for a track that is not a mode's battle theme
export const BATTLE_MODES = ["Solo", "Party", "Alliance"];
export function battleLabel(track) {
  if (!track || !BATTLE_MODES.includes(track.mode)) return "";
  // (0.13.0) the volume the theme belongs to; (0.19.0) as J's titles have it: "Vol. I" for the defaults, "Vol. II"
  // ... "Vol. VI — The Linkshell Calls", "Vol. XX"
  const role = battleSetShort(battleSetOfVariant(track.variant)) || "Alternative " + String(track.variant).padStart(2, "0");
  // (0.19.1) "Solo — Vol. I — J-NULL × NØX – Against the Odds": the size and the volume lead the line and stand for the
  // collection, so its name is not repeated after the title
  return [track.mode, role, musicLabel({ title: track.song || track.title, artist: track.artist })].join(" — ");
}

// (0.13.0, J's Melodies of Forever Six Battle Profiles handoff) the battle sets in menu order.
// (0.19.0, J and NØX's Vol. VI handoff, 26 Dec) Seven sets. The order of this list is the order of the menus and
// nothing else: a set's tracks are found by its variant in BATTLE_SET_VARIANT. So Vol. VI — The Linkshell Calls
// (key "v6", variant 6) sits between Vol. V and the special Vol. XX, while Vol. XX keeps its key ("vxx"), its variant
// (5) and its catalog roles (they end in "vol6"), and every saved choice means the music it always meant.
// Vol. I = variant 0 (the slots' own defaults), Vol. II = 1 (the 0.10.0 "Alt" set), III = 2, IV = 3, V = 4.
export const BATTLE_SETS = ["main", "alt", "v3", "v4", "v5", "v6", "vxx"];
export const BATTLE_SET_VARIANT = { main: 0, alt: 1, v3: 2, v4: 3, v5: 4, vxx: 5, v6: 6 };
// (0.19.0, J's Title and Artist Consistency handoff, 25 Dec) the collections' approved names
const BATTLE_COLLECTION = "Melodies of Forever: Battle Themes ";
export const BATTLE_SET_NAMES = {
  main: BATTLE_COLLECTION + "Vol. I", alt: BATTLE_COLLECTION + "Vol. II", v3: BATTLE_COLLECTION + "Vol. III",
  v4: BATTLE_COLLECTION + "Vol. IV", v5: BATTLE_COLLECTION + "Vol. V",
  v6: BATTLE_COLLECTION + "Vol. VI — The Linkshell Calls", vxx: BATTLE_COLLECTION + "Vol. XX" };
// the set a catalog variant belongs to ("" for a variant no set has), a set's short name ("Vol. VI — The Linkshell
// Calls"), and a variant's place in the menus (unknown variants after the sets, by number)
export function battleSetOfVariant(variant) {
  const wanted = Number.isInteger(variant) ? variant : 0;
  return BATTLE_SETS.find(set => BATTLE_SET_VARIANT[set] === wanted) ?? "";
}
export function battleSetShort(set) {
  return BATTLE_SET_NAMES[set]?.replace(BATTLE_COLLECTION, "") ?? "";
}
export function battleRank(variant) {
  const at = BATTLE_SETS.indexOf(battleSetOfVariant(variant));
  return at < 0 ? 100 + (Number.isInteger(variant) ? variant : 0) : at;
}
// (0.19.0, J's Vol. XX handoff, 25 Dec) a battle profile's bonus track (The First Experiment): "Bonus Track — Vol. XX
// — The First Experiment (Origin Story) — J-NULL × NØX"; "" for anything else. The words Bonus Track are a badge
// beside the title, never part of it. Such a track has no mode, so no set, default or reset can choose it: it plays
// when the listener picks it, in the library or by assigning it to a slot.
export function battleBonusLabel(track) {
  if (!track || track.mode || track.bonus !== true || !Number.isInteger(track.volume)) return "";
  const volume = battleSetShort(battleSetOfVariant(track.volume));
  if (!volume) return "";
  return ["Bonus Track", volume, musicLabel(track)].filter(Boolean).join(" — ");
}
// (0.19.0, J's Title and Artist Consistency handoff) The quiet line under what plays: an album song's album and
// number ("VANA AFTER HOURS  ·  07 / 14"), and for a battle theme or a battle profile's bonus track its collection
// ("Melodies of Forever: Battle Themes Vol. XX"), which is its album now. "" for anything else, as before.
export function nowLine(id, library) {
  const line = albumLine(id, library);
  if (line) return line;
  const track = library?.tracks?.[id];
  if (!track || track.origin !== "bundled" || track.group !== "gameplay") return "";
  return BATTLE_MODES.includes(track.mode) || battleBonusLabel(track) ? track.album || "" : "";
}
// (0.19.0) The album Windows Now Playing is told: a battle theme's (or a profile's bonus track's) own collection, and
// for every other track the name of the set it is filed in, as before. "" for a track nobody knows.
export function albumOf(id, library) {
  const track = library?.tracks?.[id];
  if (!track) return "";
  return (track.group === "gameplay" ? nowLine(id, library) : "") || (library.sets ?? []).find(s => s.id === track.set)?.name || "";
}
// A set's theme for a group size: that mode's track of the set's variant, or "" when this install has none playable
// for it. (0.10.0's altBattleTrack is the Vol. 2 case.)
export function setBattleTrack(library, kind, set) {
  const variant = Object.hasOwn(BATTLE_SET_VARIANT, set) && BATTLE_SETS.includes(set) ? BATTLE_SET_VARIANT[set] : -1;
  const mode = BATTLE_MODES.find(m => m.toLowerCase() === kind);
  if (!mode || variant < 0) return "";
  const found = Object.entries(library?.tracks ?? {}).filter(([id, t]) => t.mode === mode && t.variant === variant
    && !isRemoved(library, id)).sort(([a], [b]) => a < b ? -1 : 1);
  return found.length ? found[0][0] : "";
}
export function altBattleTrack(library, kind) {
  return setBattleTrack(library, kind, "alt");
}
// the group sizes a chosen set has no theme for: the player says so next to the menu (they play the slot's own
// theme for that size instead, never a guess). Vol. 1 is the slots' own themes, so it has no gaps.
export function altBattleGaps(library, set = "alt") {
  if (set === "main") return [];
  return ARRANGEMENTS.filter(kind => !setBattleTrack(library, kind, set));
}
// The battle theme that plays for a group size: with the Alt set chosen, that size's Alt theme (picking the set is the
// player's own choice, so the sound profile does not skip it); otherwise, or when the Alt set has no theme for that
// size, the slot's own theme exactly as before
export function battleTheme(prefs, kind, ctx = {}) {
  if (prefs.battleSet && prefs.battleSet !== "main") {
    const id = setBattleTrack(ctx.library, kind, prefs.battleSet);
    if (id) return id;
  }
  return profileTrack(prefs, kind, ctx);
}

export function isRemoved(library, id) {
  const track = library?.tracks?.[id];
  return track?.removed === true || track?.unavailable === true;   // (0.5.0) or a launcher song the launcher no longer has
}

// (0.18.0, J and NØX's VANA AFTER HOURS handoff, 25 Dec) The themes of an activity slot, for that slot's menus: the
// bundled default first (recommended), then the slot's other gameplay themes (catalog role "<slot>" or "<slot>-alt"),
// then the album songs the catalog offers as an optional alternative ("alt": "<slot>"), by set and number. ids: the
// playable ids the menu may offer. This only orders a menu: it assigns nothing and changes no default, trigger or
// priority. A slot that is not an activity slot has no themes.
export const THEME_SLOTS = ["fishing", "venture", "mount"];
export function slotThemes(library, slot, ids, recommended = "") {
  if (!THEME_SLOTS.includes(slot) || !Array.isArray(ids)) return [];
  const tracks = library?.tracks ?? {};
  const rank = id => {
    const track = tracks[id];
    if (!track || track.removed === true || track.unavailable === true) return -1;
    if (id === recommended) return 0;
    if (track.group === "gameplay" && (track.role === slot || track.role === slot + "-alt")) return 1;
    return track.alt === slot ? 2 : -1;
  };
  return [...new Set(ids)].filter(id => rank(id) >= 0).sort((a, b) => rank(a) - rank(b)
    || String(tracks[a].set ?? "").localeCompare(String(tracks[b].set ?? ""))
    || (tracks[a].no || 0) - (tracks[b].no || 0) || a.localeCompare(b));
}

// (0.5.0, J's Launcher Collection handoff) a search over the library's titles, artists and albums: every word must match
export function matchesSearch(text, query) {
  const words = String(query ?? "").toLowerCase().split(/\s+/).filter(Boolean);
  const hay = String(text ?? "").toLowerCase();
  return words.every(word => hay.includes(word));
}

export function activeQueue(queue, library) {
  return queue.filter(id => !isRemoved(library, id));
}

// (0.8.0, J's Growing Album Library handoff) released album songs join Radio by themselves: a listening album that has a
// playable song and that Radio has never been offered is ticked once (initial migration included). An album the player
// unticked later stays unticked; a hidden (removed) song never comes back this way. Returns true when prefs changed.
export function offerNewAlbums(prefs, library) {
  // (0.8.1) never throw: the settings may not be loaded yet, and an error here once stopped the whole player
  if (!prefs || !Array.isArray(prefs.radioKnown) || !Array.isArray(prefs.radio)) return false;
  let changed = false;
  for (const set of library?.sets ?? []) {
    if (set.group !== "album" || !/^A\d{3}$/.test(set.id) || prefs.radioKnown.includes(set.id)) continue;
    if (!Object.values(library.tracks ?? {}).some(t => t.set === set.id && radioEligible(t))) continue;
    prefs.radioKnown.push(set.id);
    if (!prefs.radio.includes(set.id)) prefs.radio.push(set.id);
    changed = true;
  }
  return changed;
}

// (0.8.0) an album's songs as the library shows them: the playable ones and the approved titles still to come
export function albumView(set, library) {
  const tracks = Object.entries(library?.tracks ?? {}).filter(([, t]) => t.set === set.id);
  const playable = tracks.filter(([, t]) => !t.removed && !t.unavailable);
  const have = new Set(tracks.map(([, t]) => t.no));
  const upcoming = (set.planned ?? []).filter(p => !have.has(p.no));
  // (0.9.0, J's Resonance Album Release handoff) a bonus track sorts after the main tracks and is never counted in the
  // album's size: "6 of 11 main tracks available + 1 bonus track"
  const main = playable.filter(([, t]) => !t.bonus), bonus = playable.filter(([, t]) => t.bonus);
  const size = Math.max(set.size || 0, main.length + upcoming.length);
  const progress = !size ? "" : bonus.length ? main.length + " of " + size + " main tracks available + " + bonus.length
    + " bonus track" + (bonus.length > 1 ? "s" : "") : main.length + " of " + size + " tracks available";
  return { playable: playable.sort((a, b) => a[1].no - b[1].no).map(([id]) => id),
    main: main.sort((a, b) => a[1].no - b[1].no).map(([id]) => id), bonus: bonus.sort((a, b) => a[1].no - b[1].no)
      .map(([id]) => id),
    missing: tracks.filter(([, t]) => t.removed || t.unavailable).map(([id]) => id), upcoming, size, progress };
}

// (0.8.0) the one-time release notice's text, or "" when there is nothing to say
export function releaseNoticeText(ids, library) {
  const songs = ids.map(id => [id, library?.tracks?.[id]]).filter(([, t]) => t && listeningTrack(t));
  if (!songs.length) return "";
  // (0.9.0) a batch from one album says so: "7 new songs available — Resonance of Vana'diel"
  const albums = new Set(songs.map(([, t]) => t.album || ""));
  if (songs.length > 1 && albums.size === 1 && [...albums][0]) return songs.length + " new songs available — " + [...albums][0];
  if (songs.length > 1) return songs.length + " new songs are available in VanaSync.";
  const [, t] = songs[0];
  return "New on VanaSync: " + musicLabel({ title: t.title || "a new song", artist: t.artist }, t.album)
    + (t.album ? radioEligible(t) ? " (Available in Albums and Radio)" : " (Available in Albums)" : "");
}

export function radioPool(prefs, library) {
  const chosen = new Set(prefs.radio);
  const out = [];
  for (const [id, track] of Object.entries(library?.tracks ?? {})) {
    if (!radioEligible(track)) continue;
    if (track.origin === "import" ? chosen.has("mine") : chosen.has(track.set)) out.push(id);
  }
  return out.sort();
}

// A shuffled round of the pool. No track twice in a round; the first of a new round is not the last of the one before.
export function shuffleRound(pool, last = null, random = Math.random) {
  const order = [...new Set(pool)];
  for (let i = order.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [order[i], order[j]] = [order[j], order[i]];
  }
  if (order.length > 1 && order[0] === last) [order[0], order[1]] = [order[1], order[0]];
  return order;
}

export class Radio {
  round = [];
  index = 0;

  // The pool changed (albums chosen, catalog changed): keep the round if it still fits, otherwise start a new one.
  sync(pool, random = Math.random) {
    // (0.8.0, J: "the radio still plays songs in the same order") with no round yet (a fresh launch), the songs used to
    // be put in one by one after the first, so the round kept the pool's sorted order and every launch began with the
    // same song. A fresh round is a shuffled one.
    if (!this.round.length) {
      this.round = shuffleRound(pool, this.last ?? null, random);
      this.index = 0;
      return;
    }
    const allowed = new Set(pool);
    const current = this.current();
    this.round = this.round.filter(id => allowed.has(id));
    for (const id of pool) if (!this.round.includes(id)) this.round.splice(this.index + 1 + Math.floor(random()
      * (this.round.length - this.index)), 0, id);
    if (!this.round.length) this.index = 0;
    else if (current && this.round.includes(current)) this.index = this.round.indexOf(current);
    else this.index = Math.min(this.index, this.round.length - 1);
  }

  current() {
    return this.round[this.index] ?? null;
  }

  next(pool, random = Math.random) {
    if (!pool.length) return null;
    this.last = this.current();
    if (this.index + 1 < this.round.length) this.index++;
    else {
      this.round = shuffleRound(pool, this.current(), random);
      this.index = 0;
    }
    return this.current();
  }

  start(pool, random = Math.random) {
    this.round = shuffleRound(pool, this.last ?? null, random);
    this.index = 0;
    return this.current();
  }
}

// ---------- (2026-12-02, J's Radio Commercials handoff) station promos ----------
// Four short promos (catalog set "VanaSync Radio — Station Promos", role "commercial") play on Radio only, one at a time,
// between two songs that ended by themselves, once BOTH limits are reached: promoSongs finished songs and promoMinutes of
// Radio music listened to (pauses, promos, skips and other modes do not count). The clock starts when Radio starts and
// again from each promo; missed promos are never saved up. The clips come from a shuffled bag: each once per cycle, never
// the same one twice in a row, and (with three or more) a cycle never in the same order as the one before.
export const PROMO_SONGS = 8;
export const PROMO_MINUTES = 25;

// (0.12.0, J's Podcasts handoff) a podcast episode: played from the Podcasts section only
export function isEpisode(track) {
  return track?.role === "episode";
}

// The podcast series on this PC (in catalog order), and a series' playable episodes in episode order.
export function podcastSets(library) {
  return (library?.sets ?? []).filter(set => set.group === "podcast");
}

export function podcastQueue(library, set = podcastSets(library)[0]?.id) {
  return Object.entries(library?.tracks ?? {}).filter(([, t]) => set && t.set === set && isEpisode(t)
    && t.removed !== true && t.unavailable !== true).sort((a, b) => a[1].no - b[1].no).map(([id]) => id);
}

// What the end of an episode does: the next one in order; after the last one Podcasts stops (paused, back at the
// first episode), never an endless loop. Returns true while there is another episode to play.
export function podcastAdvance(state, count, step = 1) {
  const next = (state.cursor ?? 0) + step;
  state.position = 0;
  if (next < 0) state.cursor = 0;
  else if (next >= count) { state.cursor = 0; state.paused = true; return false; }
  else state.cursor = next;
  return true;
}

export function isCommercial(track) {
  return track?.role === "commercial";
}

// the promos that can play: bundled, in the library and with a file
export function promoPool(library, catalog) {
  return Object.entries(library?.tracks ?? {})
    .filter(([id, track]) => isCommercial(track) && track.removed !== true && track.unavailable !== true && catalog?.[id])
    .map(([id]) => id).sort();
}

export function promoText(prefs) {
  const songs = prefs.promoSongs ?? PROMO_SONGS;
  const minutes = prefs.promoMinutes ?? PROMO_MINUTES;
  return "Play one station promo after at least " + songs + " song" + (songs === 1 ? "" : "s") + " and " + minutes
    + " minute" + (minutes === 1 ? "" : "s") + ".";
}

export class Promos {
  constructor(saved = {}) {
    saved = saved && typeof saved === "object" ? saved : {};
    const ids = list => Array.isArray(list) ? list.filter(v => typeof v === "string" && /^[a-f0-9]{32}$/.test(v)) : [];
    this.bag = ids(saved.bag);              // what is left of this cycle, in order
    this.cycle = ids(saved.cycle);          // the whole order of this cycle (so the next one can differ)
    this.last = ids([saved.last])[0] ?? null;
    this.failed = new Set();                // clips that would not play: out of the rotation this session
    this.reset();
  }

  // a fresh interval: Radio started, promos switched back on, a promo started
  reset() {
    this.songs = 0;
    this.listened = 0;
  }

  // a Radio song that ended by itself (skips, failures and promos never call this)
  song() {
    this.songs++;
  }

  // seconds of Radio music really heard
  listen(seconds) {
    if (Number.isFinite(seconds) && seconds > 0) this.listened += seconds;
  }

  due(prefs) {
    return prefs.promos === true && this.songs >= (prefs.promoSongs ?? PROMO_SONGS)
      && this.listened >= (prefs.promoMinutes ?? PROMO_MINUTES) * 60;
  }

  // the next promo, taken from the bag (a new cycle when it is empty); starting one uses the break up. null: none can play.
  take(pool, random = Math.random) {
    const ids = [...new Set(pool)].filter(id => !this.failed.has(id));
    if (!ids.length) return null;
    this.bag = this.bag.filter(id => ids.includes(id));
    if (!this.bag.length) this.bag = this.newCycle(ids, random);
    const id = this.bag.shift();
    this.last = id;
    this.reset();
    return id;
  }

  newCycle(ids, random) {
    const same = (a, b) => a.length === b.length && a.every((id, i) => id === b[i]);
    const previous = this.cycle.filter(id => ids.includes(id));
    let order = shuffleRound(ids, this.last, random);
    for (let tries = 0; ids.length > 2 && same(order, previous) && tries < 20; tries++)
      order = shuffleRound(ids, this.last, random);
    if (ids.length > 2 && same(order, previous))          // (a random source that keeps repeating itself)
      [order[1], order[2]] = [order[2], order[1]];
    this.cycle = [...order];
    return order;
  }

  saved() {
    return { bag: [...this.bag], cycle: [...this.cycle], last: this.last };
  }
}

// What a track is called: the catalog's approved credit, then the player's own correction or the file's tags, then
// the file name (without its copy numbers). The artist is only ever what someone wrote down: "" when nobody did.
export function credit(id, library, catalog) {
  const track = library?.tracks?.[id];
  const file = catalog?.[id] ?? track?.file ?? "";
  return { title: track?.title || (file ? trackTitle(file) : ""), artist: track?.artist || "" };
}

// (0.19.1, NØX's decision 1, 27 Dec) One line for a piece of music, everywhere one line is shown: "Artist – Title |
// Album" (a true en dash). A part nobody wrote down is left out. Only the line: title, artist and album stay fields of
// their own, and lists are sorted by the title, never by this text.
export function musicLabel(info, album = "") {
  if (!info?.title) return "";
  return (info.artist ? info.artist + " – " : "") + info.title + (album ? " | " + album : "");
}
// a library track's line, with its own album or collection
export function menuLabel(id, library, catalog) {
  return musicLabel(credit(id, library, catalog), library?.tracks?.[id]?.album);
}

// (0.12.0, J's display standard) the quiet second line for an album song: "Straight Outta Vana'diel · 07 / 10"
// (two-digit numbers; a bonus track says "Bonus"). "" for anything that is not a numbered song of a bundled album.
export function albumLine(id, library) {
  const track = library?.tracks?.[id];
  if (!track || track.group !== "album" || track.origin === "launcher" || !(track.no > 0)) return "";
  const set = (library.sets ?? []).find(s => s.id === track.set);
  if (!set?.name) return "";
  if (track.bonus) return set.name + "  ·  Bonus";
  const main = Object.values(library.tracks).filter(t => t.set === track.set && !t.bonus).length;
  const size = Math.max(set.size || 0, main);
  const two = n => String(n).padStart(2, "0");
  return set.name + "  ·  " + two(track.no) + " / " + two(size);
}

// The window title and the Now Playing text: "VanaSync — Artist – Title | Album"; a part nobody knows is left out.
export function windowTitle(playing, paused = false) {
  if (!playing?.title) return "VanaSync";
  return (paused ? "Paused — " : "") + "VanaSync — " + musicLabel(playing, playing.album);
}

export function nowPlayingText(playing, paused = false) {
  if (!playing?.title) return "";
  return (paused ? "(Paused) " : "") + musicLabel(playing, playing.album);
}

// (2026-11-29, J's Playback Clarity handoff) why this music plays, in a few words: what is playing and how it was
// chosen, from the plan the player really follows (never guessed from a track name). key: the playing target's key
// ("" when nothing of VanaSync's plays); live: the game is connected; listName: the playlist's name.
const ACTIVITY_NAMES = { fishing: "Fishing Music", venture: "Venture Music", mount: "Mount Music" };
export function playbackReason(args) {
  const text = reasonText(args);
  // (0.6.0) a sound profile other than Forever says so where it decides (Game Sync), in the same line
  const profile = PROFILE_NAMES[args.profile];
  return text && profile && args.profile !== "forever" && args.listen === "game" && !args.emergency && !args.paused
    ? text + " • " + profile + " profile" : text;
}

function reasonText({ listen, key = "", channel = "", live = false, paused = false, listName = "",
  zoneName = "", bossText = "", enabled = true, emergency = false }) {
  if (!enabled) return "";
  if (emergency) return "The game's own music • You chose Game music only";
  if (paused && listen === "podcast") return "Podcasts • " + (listName || "Podcast") + " • Paused";
  if (paused) return listen === "radio" ? "Radio • Paused" : "Playlist • " + (listName || "Playlist") + " • Paused";
  const auto = live ? "Automatically selected" : "Waiting for the game";
  if (key.startsWith("activity/")) {
    const what = ACTIVITY_NAMES[key.slice(9)] || "Activity Music";
    return what + " • " + (listen === "game" ? auto : "Manual selection");
  }
  if (key === "zone/mog") return "Mog House Music" + (zoneName ? " • " + zoneName : "") + " • " + auto;
  if (channel === "album") return "Playlist • " + (listName || "Playlist") + " • Manual selection";
  if (channel === "radio") return "Radio • Manual selection";
  if (channel === "podcast") return "Podcasts • " + (listName || "Podcast") + " • Manual selection";
  if (key.startsWith("fanfare/")) return "Boss Encounter Melodies • Victory fanfare";
  if (key.startsWith("boss/")) return "Boss Encounter Melodies • " + (bossText || "Boss fight") + " • " + auto;
  if (channel === "battle") return "Battle Music • " + (listen === "game" ? auto : "Your playlist resumes after the fight");
  if (bossText && listen === "game" && live) return "The game's own music • " + bossText + " • Boss Encounter Melodies";
  if (listen === "game") return live ? "The game's own music • Game Sync" : "Game Sync • Waiting for the game";
  return "";
}
