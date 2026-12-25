# VanaSync 0.18.0: Vana After Hours, album A007 (report for J and NØX)

Built 2026-12-25 from the DM handoff "VanaSync — VANA AFTER HOURS final album handoff" of 25 December
(`VanaSync_VANA_AFTER_HOURS_Final_Handoff.zip`: `README_HURAMI.md`, `VANA_AFTER_HOURS_manifest.json`, 14 MP3s, two PNGs).
Both players were changed: the PC player (this folder) and the XIFO app (website and phone).
Automated tests pass on both, and the PC player's server was run against the real files. Nothing was looked at or
listened to on a real PC or phone (see "Not tested").

## What you asked for, in short

| Your section | Result |
|---|---|
| 1. Album and Playlist Mode | One album, **A007 "Vana After Hours"**, 14 songs in your order, on both players |
| 2. Radio | All 14 are ordinary Radio songs on both players; one record per song |
| 3. Game Sync alternatives (PC) | 02, 03 and 04 are listed with the Ventures, Fishing and Mount Music themes; no default changed |
| 4. Artwork | The album's cover everywhere; ROOTS shows its own picture while it plays, on both players |
| 5. Titles and artists | Your table, character for character |

## 1. The album

- **Allocated id: A007**, the next unused album id. A001 to A006 are untouched (ids, names, members, covers), and so
  are L001, P001 and G001 to G006. Nothing was renumbered.
- Name "Vana After Hours". Album artist **NØX** (13 of the 14 songs); ROOTS carries its own credit, JØ × NØX.
  See "Questions" if the album line should read differently.
- The package was checked before anything was copied: all 14 MP3s and both PNGs match the manifest's SHA-256, and
  every MP3 decodes to the end without an error at the manifest's length (48 kHz stereo; 51 min 33.3 s in all).
- The MP3s are copied byte for byte. A song's id is the first 32 hex digits of its file's SHA-256, as for every
  bundled song, so the id is the same on both players.

| # | Id | Title | Artist | PC file in `battle-pack/` |
|---:|---|---|---|---|
| 01 | 4a21965dcf1ca239ad77fda25ee0e964 | Across the Distance (VANA AFTER HOURS) | NØX | VANA AFTER HOURS 01 - Across the Distance.mp3 |
| 02 | 94a5cbc975a77dfde2a15f8d9230583b | Beyond the Next Hill (VANA AFTER HOURS) | NØX | VANA AFTER HOURS 02 - Beyond the Next Hill.mp3 |
| 03 | a6f8ad4b70a8d02188ab5bdf00df7d68 | Just One More Cast (VANA AFTER HOURS) | NØX | VANA AFTER HOURS 03 - Just One More Cast.mp3 |
| 04 | b4af954373a9a81048d13cb0d5d88f30 | Plume de Chocobo (VANA AFTER HOURS) | NØX | VANA AFTER HOURS 04 - Plume de Chocobo.mp3 |
| 05 | a1c6be6c1e8b720c329f7fbf458e5dfa | Dolph-In (VANA AFTER HOURS) | NØX | VANA AFTER HOURS 05 - Dolph-In.mp3 |
| 06 | 9044990c521c8423cbde91f6bd154bc6 | HELLO, FOREVER! (VANA AFTER HOURS) | NØX | VANA AFTER HOURS 06 - HELLO, FOREVER.mp3 |
| 07 | ceaa3fc96a9aad3f7b99913d3b962466 | LINK//HEART (VANA AFTER HOURS) | NØX | VANA AFTER HOURS 07 - LINK_HEART.mp3 |
| 08 | 8b4cdeeef286fa93b1afa09bf6ee9e96 | 君と歩いた道 (The Road We Walked Together) (VANA AFTER HOURS) | NØX | VANA AFTER HOURS 08 - The Road We Walked Together.mp3 |
| 09 | 502a6075734ffb2a05b0c08958812702 | Loaded Dice (VANA AFTER HOURS) | NØX | VANA AFTER HOURS 09 - Loaded Dice.mp3 |
| 10 | 9dc2bb19be0b35d7d1bd7f200412247b | A Different Tomorrow (VANA AFTER HOURS) | NØX | VANA AFTER HOURS 10 - A Different Tomorrow.mp3 |
| 11 | 4feac13299337b562038de54ba97f811 | Beyond the Gold (VANA AFTER HOURS) | NØX | VANA AFTER HOURS 11 - Beyond the Gold.mp3 |
| 12 | 4245628ed3ddbdfe670c42cc2dc61e64 | EMPTY MIRROR (VANA AFTER HOURS) | NØX | VANA AFTER HOURS 12 - EMPTY MIRROR.mp3 |
| 13 | 8d7c039b92a4ec98e78d50bd92cc908d | 灯火 (EVERLIGHT) (VANA AFTER HOURS) | NØX | VANA AFTER HOURS 13 - EVERLIGHT.mp3 |
| 14 | ee1fc0bc282b12c3ab856c543003e59b | ROOTS (VANA AFTER HOURS) | JØ × NØX | VANA AFTER HOURS 14 - ROOTS.mp3 |

- **Titles are never taken from a file name.** The PC file names are plain ASCII (the kit's convention, safe on every
  Windows setup); the titles above come from the catalog. In the app the files are `assets/vanasync/A007/01.mp3` to
  `14.mp3`.
- The files' own tags say artist "jnull", and 14's tag title is "JØ × NØX — Roots (VANA AFTER HOURS) [Duo Voice
  Edit]". Neither is shown. "jnull", "NOX" and that tag title are search aliases, so a search for any of them finds
  the songs.
- The pictures embedded in the MP3s are not used: both players show only their own bundled pictures.
- **No duplicates.** None of the 14 recordings was already in either player (checked by hash), each is registered
  once, and the songs that share a name with an earlier recording (HELLO, FOREVER!, LINK//HEART, Loaded Dice ...) are
  new records beside the old ones. Nothing is replaced.
- Playlist Mode: the album plays 01 to 14 in order and shows "14 of 14 tracks available".
- **About the id A007:** the unreleased 0.17.0 called Holiday Specials A007 for one day. Settings from then are
  moved to A006 the first time they are read, before anything else uses them (the 0.17.1 move), so no saved setting
  can mean the old A007. A test covers both: a 0.17.0 listener who had unticked Holiday Specials keeps it unticked
  and is offered Vana After Hours as the new album it is.

## 2. Radio

- All 14 are ordinary Radio songs on both players: the three Game Sync alternatives and ROOTS included. Radio and
  the album read the same record, so there is one Radio entry per song.
- PC: the album is offered to Radio once and arrives ticked, like every new album; unticking it stays, also after a
  restart. A hidden song stays out. The songs are marked NEW by the existing tracker on a PC that already has
  VanaSync, and the one-time notice reads "14 new songs available — Vana After Hours". (On a fresh install nothing
  is marked NEW; that is how the tracker has always treated a first run.)
- App: the 14 join the Radio pool; a song a listener excludes stays excluded.
- Shuffle, saved playlists, hidden songs, ticked albums and every other saved choice are untouched.

## 3. Game Sync alternatives (PC player)

**Slot identifiers** (the keys the player's settings, `battle-pack.json` and the catalog use): `venture`, `fishing`,
`mount`.

| Slot key | Menu name | Bundled default (unchanged) | Added as an optional theme |
|---|---|---|---|
| `venture` | Ventures | Beyond the Next Hill (Venture Theme), 8996907e... | 02 Beyond the Next Hill (VANA AFTER HOURS), 94a5cbc9... |
| `fishing` | Fishing | Just One More Cast (Fishing Theme), 637919e3... | 03 Just One More Cast (VANA AFTER HOURS), a6f8ad4b... |
| `mount` | Mount Music | Plume de Chocobo (Les Ailes de l’Envol) (Mount Theme), a81fc81a... | 04 Plume de Chocobo (VANA AFTER HOURS), b4af9543... |

- **How it is wired:** the three songs carry `"alt": "<slot key>"` in the catalog. They are the album's own records
  (same id, same file); no MP3 is copied and no new record is made. A slot holds a song id, as it always has, so
  choosing an alternative is the same assignment the player already had.
- **Where a listener picks one:**
  - **Mount Music** on the Game Sync panel: the recommended theme, "The game's own mount music", then a group
    "Mount themes" (the original Plume de Chocobo, which was already an alternative, and the VANA AFTER HOURS one),
    then "Other music".
  - **More settings > Track assignments**: Fishing, Ventures and Mount Music each start with a group of that slot's
    themes ("Fishing themes", "Venture themes", "Mount themes": the bundled theme first, then the alternative), then
    "Other music".
  - Going back is picking the bundled theme again in the same menu (for Mount Music: "(recommended)").
- Before this, those menus were one alphabetical list of the whole library. Every track they offered is still
  offered, exactly once.
- **Not changed:** the defaults (the table above, also on a fresh install), what triggers each activity, their
  order (fishing, then a mount, then the Ventures window; a fight wins over all three), the holds after fishing and
  dismounting, and every existing assignment. No other Vana After Hours song is a Game Sync theme.
- The app has no game triggers, so there the three are songs of the album and nothing more.

## 4. Artwork

| Picture | Your file | Installed as | Size |
|---|---|---|---|
| Album cover | Vana After Hours Album Cover.png, 1024 x 1024, sha256 98433dae...2876 | `A007/cover.webp`, sha256 e7b378a4...ec62 | 288,360 bytes |
| ROOTS | Roots After Hours Song Cover.png, 1254 x 1254, sha256 60f92114...616c | `A007/ee1fc0bc282b12c3ab856c543003e59b.webp`, sha256 8564fe9e...d496 | 528,652 bytes |

- Both players read WebP only, so the PNGs were converted (album quality 95, ROOTS quality 92, both under the
  600 KB the covers keep to). The size in pixels is yours: nothing was scaled, cropped or padded. The same two files
  are in both players (PC: `vanasync/app/art/A007/`, app: `assets/vanasync/A007/`).
- **How the override works:** a song shows its own picture when a file named after its id exists beside the album's
  cover. Nothing looks at a title, and the catalog names no picture. Order: the song's own picture, else its
  album's cover, else no picture (the player's own mark in the app).
  - PC: `server.py` gives each song one picture address. For ROOTS that is `/art/A007/ee1fc0bc...e59b.webp`, for
    01 to 13 `/art/A007/cover.webp`. Now Playing and Windows Now Playing use the playing song's address and are
    told again whenever it changes. Pictures are served with `Cache-Control: no-store`, so nothing stale comes
    from a cache.
  - App: ROOTS' row in `catalog.ts` names the file (`ownArt`). The player's cover is redrawn for every song.
- The album's cover is what the Library, the album chooser, Playlist Mode's album list, the app's shelf and the
  songs 01 to 13 show. ROOTS has no album record or cover record of its own.
- ROOTS' is the only picture of a single song in either player; a test fails if a second one appears.

## 5. Tests

- PC: Node 157/157 (11 new), Python 100 OK (3 new).
  - `tests/afterhours0180.test.js`: the album and your table; each file's hash; one record per song; the defaults;
    Playlist Mode; Radio (offered once, unticked stays, hidden stays out); settings from the released player and
    from 0.17.0; the three alternatives and nothing else; choosing an alternative plays it and choosing the default
    again plays the default, for each slot, with the order of the triggers unchanged; the pictures (13 -> ROOTS ->
    01 -> another album -> ROOTS); and the two menus, built by the page's own code on stand-ins for the browser.
  - Python: the album as the server lists it; the three `alt` marks and that nothing else can carry one; ROOTS'
    picture found by id only (a catalog that names a picture, or gives another song ROOTS' title, changes nothing);
    the picture is served at its address and nowhere else; the 14 files reach the library from the real
    `battle-pack/` and a second start adds nothing.
  - Each new check was shown to fail when the thing it guards is broken on purpose (37 ways on the PC side: the
    override ignored, a second picture, an alternative for the wrong slot, a default changed, a song missing or
    doubled, a menu losing or repeating a track, and so on; 14 ways in the app).
- PC, end to end: the real server was started on the real `battle-pack/`. All 14 songs were fetched and are the
  supplied bytes, each with the right picture address, and both pictures were fetched.
- App: 79/79 (1 new), `tsc --noEmit` clean. The catalog test resolves every packaged file, checks each song's id
  against its file's hash, your table, the folder's exact contents, and that ROOTS plays with its own picture from
  the album and is in the Radio pool with it.

## Your acceptance checklist

- [x] One album on both players; shared art in album-level views (by test; not seen on a screen).
- [x] 14 tracks in sequence, none missing or doubled; all paths resolve. **Not listened to.**
- [x] All 14 in Radio through the existing album tick; Radio and the album use the same records.
- [x] Ventures, Fishing and Mount Music each offer the alternate; selection, playback and return are tested in the
      player's logic and menu code. **Not clicked through in a real window.**
- [x] ROOTS shows its own art from the album and from Radio on both players; 01 to 13 the shared art; the switches
      you listed are tested. **App restart and a real screen: not tested.**
- [x] Existing albums, ids, hidden songs, playlists, defaults and saved settings are as they were.
- [ ] Deployed assets and real URLs in a browser: the PC server's addresses were fetched for real; the app's web
      build has not been made, so its URLs are unverified.
- [x] This report.

## Not tested

- Listening to any of the 14 songs, on either player.
- The two menus, the album and the pictures on a real screen; Windows Now Playing; the app on a phone and in a
  browser, and after an app restart.
- The app has not been built or released with these changes.

## Questions

1. **Album artist.** The album line reads "Vana After Hours — NØX". If it should credit JØ too (ROOTS), say how it
   should read.
2. **A picker for Fishing and Ventures on the Game Sync panel.** Only Mount Music has one there; the other two are
   picked under More settings > Track assignments. A picker for them on the panel would be a new control. Say so if
   you want it.
3. **Cover sizes.** Your other covers are 1400 x 1400; these are 1024 and 1254. They are shown whole and sharp at
   the sizes the players use. If you have 1400 x 1400 masters, they replace the two files with no other change.

## One limit to know

Going back to a VanaSync older than 0.17.1 and then forward again moves album choices a second time (the limit the
0.17.1 report describes). From 0.18.0 on that would also carry a Radio tick or Playlist Mode choice for Vana After
Hours over to Holiday Specials. Only a deliberate downgrade does this.

## Release status

Applied in both repositories' working folders on 2026-12-25; not committed and not published when this was written.
The download grows by about 76 MB on each player (14 MP3s, 75.6 MB, and 0.8 MB of pictures).
