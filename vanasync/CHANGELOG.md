# Changelog

## 0.24.0 — ÆTHERIS (2027-01-01)

- **New album: ÆTHERIS — Hymns Before the Sky (A011)** by DISSØNANCE, with its first hymn: Breath | O-ma, sung by NØX.
  The album grows as further hymns are released. Its words are ÆTHERIS, J-NULL and NØX's own invented language.
- **The hymn and the album have a picture each.**
- **It is on Radio**, like the other listening albums. No game music changes.
- **Holiday Specials has a second song:** Across the Distance — A Light for Tomorrow (NØX Version), J-NULL × NØX's New Year
  2027 special, sung by NØX, with its spoken dedication to the end. It is a recording of its own: Across the Distance in
  VANA AFTER HOURS stays as it is. A listening song only (Playlist Mode, and Radio when Holiday Specials is ticked); no
  game event or date starts it. It shows the album's cover until its own picture arrives.

## 0.23.0 — Battle music at the right moment, a watched window, and one row of controls (2026-12-30)

From NØX's two reports of J-NULL's playtest and their Signature UX proposal. Add-on 0.9.0.

- **Battle music starts with a real fight.** Drawing on a monster starts it at once, before the first hit; so does the first
  hostile action by or against you, your party or a pet: a hit, a shot, a finished spell or ability, or a monster attacking
  one of you. A target, a monster nearby or an attack you only asked for starts nothing. What was wrong: a monster that had
  gone out of view still counted as fighting you, so the battle music could stay on until (and before) the next fight; and
  the add-on looked for the monster you fight in the wrong place, so drawing alone never started the music.
  `/vanasync battle` says what started the last fight; `/vanasync battle aggro` switches to "only when I draw".
- **Two games on one PC:** the player follows the game whose window is in front. Before, a fight of the other character
  switched this one's music.
- **The window is watched again when a VanaSync browser was still open.** Edge can keep running on the player's own profile
  after its window closed, and then takes the next window over. The launcher now finds that browser by the profile it runs on
  and watches it as its own. Browsers on any other profile are never touched. A window it cannot find is never closed.
- **Sound that stands still** while the page runs is started again at the same place (three times in five minutes at most).
  Export diagnostics now tells a stuck sound, a page that stood still and a silent game apart.
- **Choose the browser** (More settings > Window and look): Automatic, an installed Edge, Chrome, Brave or Vivaldi, or
  Windows' default browser. A default browser that cannot open a window of its own opens a tab; the note there says what
  that means.
- **One row of controls** under the track: Previous, Play or Pause, Next, Mute and the volume that sounds now. What means
  nothing right now is faint and says why.
- **The player has its own icon** on the taskbar, J-NULL and NØX's Crystal Signal. The launcher keeps its own.
- **Mini player in the game** (More settings > In-game icon, off): an arrow on the icon opens the track, the same controls
  and the volume beside it. It is closed at login and closes by itself in a fight, a cutscene, while you type and between
  areas. Mouse only.
- **Before the World Awoke is on Radio.** Untick it there if you want it only when you pick it.

## 0.22.0 — Before the World Awoke (2026-12-30)

J-NULL and NØX's five-track EP, Beta Testers' Edition.

- **New album: Before the World Awoke | 世界が目覚める前に (A010):** The Shore That Waited — 帰る場所 (Chamber Overture), The Sun
  Goes Down Twice, 帰り道, The Sun Goes Down Twice (Remix) and The Shore That Waited — 帰る場所 (Piano Reprise). Search also
  finds the songs under their earlier names.
- **A picture for every song** while it plays; the album shows its cover.
- **It plays when you pick it.** It was not on Radio in this version, and no game music changes.

## 0.21.0 — Boss Chronicles Vol. 01 and the Boss Victory Fanfare (2026-12-27)

J-NULL and NØX's four recordings for Boss Encounter Melodies, and the victory fanfare of their technical handoff v1.4.
**Boss Encounter Melodies is still off until you switch it on, and the fanfare is off until you choose one.**

- **New album: Melodies of Forever — Boss Chronicles Vol. 01 (A009):** The Tunnels Have Teeth (Guivre), A Throne Built on
  Sorrow and When the Crown Breaks (the Shadow Lord's two parts), and the VanaSync Boss Victory Fanfare. "VanaSync version"
  plays them in their fights, and the album plays in Playlist Mode when you pick it.
- **Never on Radio:** the album is not offered to Radio, not listed there and never shuffled in, whatever is saved.
- **Boss Victory Fanfare** (Game Sync > Boss Encounter Melodies): one short cue after any registered boss is really beaten.
  Off, J-NULL × NØX's fanfare, or a track of your own with its start and length; the wait after the victory is 0 to 5
  seconds. It never plays over a cutscene, into a new fight, in another area, or later than ten seconds after the victory.
- **The skull is Boss Chronicles' own mark now**, in all four looks.
- The add-on is 0.8.1: a victory is told for one second at least, also when nobody has a weapon drawn.
- Not offered: the game's own level-up fanfare. VanaSync has no way to play it that is known to be safe.

## 0.20.0 — Boss Encounter Melodies, the pilot (2026-12-27)

J-NULL and NØX's Boss Chronicles pilot v1.3, the two pilot bosses. **Off until you switch it on**; off, everything plays
exactly as in 0.19.1. No recordings are in it yet: they come after J's approval.

- **Game Sync > Boss Encounter Melodies.** For the Shadow Lord (nation mission 5-2) and Guivre you choose what plays: the
  game's own music, the VanaSync version (once it is out), or a track from your own library, for the whole fight or for
  each of the Shadow Lord's two forms. Listen plays a track from the menu before you choose it.
- **The music starts with the fight, not with your target.** The Shadow Lord's starts as you enter the battlefield, before
  anyone draws. His second form changes it once, after the cutscene. Guivre's starts when your party really fights him.
- **A skull on the in-game icon** during such a fight; its hover card names the boss, the part and its HP.
- Your battle music, slots, playlists and Radio are never changed by it. A missing track gives the game's own music.
- The add-on is 0.8.0 (boss.lua, read only). `/vanasync boss` says what it sees; `/vanasync debug` writes each change.

## 0.19.1 — NØX's editorial decisions (2026-12-27)

NØX answered the eight questions of the 0.19.0 report. 0.19.0 was never published, so players go from 0.18.0 to this.

- **One line for a song, everywhere one line is shown: "Artist – Title | Album".** The Library, playlists, every menu,
  the window's title, the Now Playing text file for streaming software and the in-game note. Battle themes keep their
  size and volume in front ("Solo — Vol. I — J-NULL × NØX – Against the Odds"). Lists are still sorted by title.
- **The older duo spellings are gone:** J-NULL & NOX and J-NULL × NOX are J-NULL × NØX (Choose to Fight, XP FARMING, the
  fishing, venture, Mog House and mount themes, the station promos, the footer). A Starlight to Remember is credited
  DISSØNANCE. The older credits still find the songs. The launcher's own song list follows.
- **The game's own music is the first choice of the Battle music menu.** Only the row moved: every
  saved choice, and what a new player starts with, are as they were.
- Unchanged by decision: the NØX LP's two-language name, Resonance's track list, and how the Vol. XX bonus is picked.

## 0.19.0 — The Dunes, Battle Themes Vol. VI, a bonus track for Vol. XX, J's approved titles (2026-12-26)

J and NØX's four handoffs of 25 and 26 December: The Dunes; Melodies of Forever: Battle Themes Vol. VI — The Linkshell
Calls; Vol. XX (titles, cover and a bonus track); Title and Artist Consistency. Report: `handoff/REPORT-0.19.0.md`.

- **New album: The Dunes (A008), six songs, complete,** credited J-NULL × NØX. It is in the Library, in Playlist Mode
  and in Radio like every album; Radio is offered it once, ticked, and unticking it stays. The braces, the question
  marks and `<call14>` are part of its titles.
- **A seventh battle set: Vol. VI — The Linkshell Calls** (One Blade Out, Close the Chain, When the Third Horn
  Sounds). The Battle music menu lists it between Vol. V and Vol. XX. Nothing changes until you pick it.
- **Vol. XX has a bonus track, The First Experiment (Origin Story).** No battle set, default or reset plays it. It
  plays when you choose it: assign it to a battle slot under More settings > Track assignments, where it is listed
  with the battle themes as "Bonus Track — Vol. XX — ...", or add it to a playlist of your own. A slot's own
  assignment is what plays while Battle music is on Vol. I; another volume plays its own three themes, as before.
- **Vol. XX and Vol. VI each show a cover of their own** while one of their tracks plays, in Now Playing and in
  Windows Now Playing. The other volumes and the Battle Themes set show the cover they had.
- **Titles, artists and album names follow J's approved list** (his YouTube titles). 70 songs read differently: a
  battle theme is "Against the Odds (Solo Battle)" by J-NULL × NØX; the Vana After Hours songs no longer end in
  "(VANA AFTER HOURS)"; J-NULL × NOX is spelled J-NULL × NØX; three songs of See You Again in Vana’diel carry their
  Japanese titles; Gilded Empire 04-06 are called by their song titles alone. Four albums are written in capitals:
  RESONANCE OF VANA'DIEL, CHAINS OF CREATION, GILDED EMPIRE, VANA AFTER HOURS. Every older title and credit is still
  found by the Library's search, which now searches by album too.
- **A battle theme names its volume as its album** ("Melodies of Forever: Battle Themes Vol. III"): under the title
  in Now Playing, and in Windows Now Playing. The Battle music menu reads "Battle Themes Vol. I" to "Vol. VI — The
  Linkshell Calls" and "Vol. XX" under the heading Melodies of Forever.
- **Menus that mix albums say which album a song is from** ("HELLO, FOREVER! — NØX | VANA AFTER HOURS"): two albums
  may now hold a song of the same name.
- No song, file, id, order, default or saved setting is changed. Every saved Battle music choice means the music it
  meant: Vol. XX keeps its key and its three themes.
- For whoever changes the catalog later: a battle set's place in the menus is `BATTLE_SETS` in `app/core.js`, not its
  variant number (Vol. VI is variant 6, Vol. XX stays 5). A battle theme may carry `"profile"`, the name of its
  collection. A gameplay track with a variant and no mode is a profile's extra track: it shows that profile's cover
  and no set ever chooses it. A profile's cover is the file `app/art/<set id>/profile-<variant>.webp`.
- `tests/browser-check-0190.mjs` runs the real page in headless Chrome against the real host (48 checks).

## 0.18.0 — Vana After Hours (2026-12-25)

J and NØX's VANA AFTER HOURS final album handoff (25 Dec). Report: `handoff/REPORT-0.18.0.md`.

- **New album: Vana After Hours (A007), 14 songs, complete.** 01-13 by NØX, 14 ROOTS by JØ × NØX. It is in the
  Library, in Playlist Mode and in Radio like every album, and its songs are marked NEW on a PC that already has
  VanaSync. Radio is offered the album once, ticked; unticking it stays.
- **Three of its songs are also optional Game Sync themes:** Beyond the Next Hill (VANA AFTER HOURS) for Ventures,
  Just One More Cast (VANA AFTER HOURS) for Fishing and Plume de Chocobo (VANA AFTER HOURS) for Mount Music. Nothing
  changes until you pick one. The bundled themes stay the defaults, and what starts each of them, their order and
  their timers are as they were.
- **The menus where you pick a theme list that slot's themes first.** Mount Music (on the Game Sync panel) shows the
  recommended theme, the game's own mount music, the other mount themes, then the rest of the library. Fishing,
  Ventures and Mount Music under More settings > Track assignments start with a group of that slot's themes. Every
  track those menus offered before is still offered, once.
- **ROOTS shows its own picture while it plays,** in Now Playing and in Windows Now Playing, from the album and from
  Radio. The Library, the album and the other 13 songs show the album's cover. The picture is found by the song's
  id (`app/art/A007/<id>.webp`), never by its title.
- No earlier album, song, file, default or saved setting is changed. A007 is the next unused album id.
- For whoever changes the catalog later: a track may carry `"alt": "fishing"`, `"venture"` or `"mount"` (an optional
  theme for that Game Sync slot), and a track with a file `app/art/<set id>/<track id>.webp` shows that picture
  while it plays. Both are described in `catalog.json`.

## 0.17.1 — Albums A001 to A006, square Resonance cover (2026-12-24)

J and NØX's response to the 0.17.0 report (revision 1.2: final album numbering). Report: `handoff/REPORT-0.17.1.md`.
0.17.0 was never published, so players go from 0.16.1 straight to this.

- **The album ids run A001 to A006 without a gap.** Launcher Themes is retired: its one song, A Starlight to Remember,
  is in Holiday Specials. Gilded Empire is A004 (was A005), the NØX LP is A005 (was A006) and Holiday Specials is A006
  (A007 in 0.17.0). Ordinary launcher songs are the Launcher Collection's (L001), as before.
- **Nothing changes for the listener.** Songs keep their ids and files, so playlists, hidden songs and song choices are
  untouched. The settings that name an album (Radio's ticked albums, the Playlist Mode album, an album's shuffled
  order) are moved to the new ids once, the first time the player opens. A choice made for Launcher Themes follows
  A Starlight to Remember to Holiday Specials.
- The settings from before the move are kept once: in the window's storage as `vanasync.settings.v1.before-0.17.1`
  and beside `prefs.json` as `prefs.before-0.17.1.json`. Going back to an older VanaSync means putting those copies
  back, because the older player reads the album ids the old way.
- **Resonance of Vana'diel has J's new square cover.** Every other cover is the one its album had; it moved with the
  album to the new id.
- For whoever changes the catalog later: an album id is never reused or renumbered without raising `CATALOG_VERSION`
  in `app/core.js` and adding the map there (see `finalAlbums`).

## 0.17.0 — The LP is complete; one cover for every collection (2026-12-23)

J and NØX's Final Tracks 07-08 handoff and Collection Artwork handoff (both 23 Dec). Report: `handoff/REPORT-0.17.0.md`.

- **See You Again in Vana’diel is complete.** New: 07 EMPTY MIRROR and 08 灯火 (EVERLIGHT), the closing track (the
  3:04 recording). Both are in the album, in Radio and marked NEW. 01-06 are unchanged.
- **Every collection has one square cover**, and every one of its tracks shows it: in the Library, in Now Playing and
  in Windows Now Playing. This covers the albums, the Launcher Collection, the gameplay sets (Battle Themes, Fishing,
  Ventures, Mog Houses, Mounts, Station Promos) and the Out of Sync podcast. Before, only the NØX album had pictures.
- No song has a picture of its own any more. The four NØX song pictures and the old album picture are no longer used
  (`app/art/nox` is removed from the download).
- **Holiday Specials (A007)** is a new album for seasonal launcher songs. A Starlight to Remember moved there from
  Launcher Themes with the same id and file, so playlists, Radio choices and the launcher's Starlight theme are as they
  were. Launcher Themes (A004) is for ordinary launcher songs; it has none right now, so it is not listed.
- Game Sync, shuffle, commercials and listener settings are unchanged. Artwork does not put a track in Radio.

## 0.16.1 — See You Again in Vana’diel, tracks 04-06 (2026-12-22)

- Three more songs on the solo LP (A006): 04 君と歩いた道 (The Road We Walked Together), 05 風を追いかけて (CHASE THE WIND!)
  and 06 CRYSTAL LINE (the full 4:39 version). All three are in Radio and marked NEW. 05 and 06 show their own artwork.
- From 05 on the artist is spelled NØX. NOX is the same artist: one album, now named
  また、ヴァナ・ディールで。｜See You Again in Vana’diel, artist NØX. 01-04 keep their NOX credit, files and artwork.
- Game Sync, launcher themes, commercials, other albums and listener settings are unchanged.

## 0.16.0 — See You Again in Vana’diel (2026-12-21)

- NOX and J-NULL shared the first three songs from the new NOX album. Find A006 in Playlists and Radio.
  The library shows the LP cover. Now Playing uses each song’s illustration when available.
- HELLO, FOREVER! doubles as a selectable launcher theme. Its playlist and Radio entries share one recording.
  The existing commercial rotation, Game Sync assignments and launcher selections stay in place.
- Songs hidden before an official release stay in Removed tracks until the listener restores them.

## 0.15.1 · Gilded Empire complete (2026-12-19)

J's final CANDESCENCE handoff (Gilded Empire 01-12).

- **All 12 songs of Gilded Empire are out.** New: 07 Beneath the Gold, 08 The City Will Not Fall, 09 A Different
  Tomorrow (Act III, The Reckoning) and 10 Divine Machinery, 11 The Last Wager, 12 Beyond the Gold (Act IV, The True
  Treasure). Nothing on the album is Upcoming any more, and all twelve are in Radio.
- 01-06 are unchanged: the files already installed are byte for byte the ones in the final handoff.

## 0.15.0 · Media keys, Windows Now Playing, podcast places (2026-12-17)

J's Windows Media Controls handoff (revision 3). Report: `handoff/REPORT-0.15.0.md`.

- **Media keys and headset buttons.** Play, Pause, Stop, Next and Previous on keyboards, headsets and other devices
  work in **Playlist, Podcasts and Radio**, also while the game has the focus. They press the player's own buttons, so
  shuffle, repeat, hidden tracks and Upcoming songs are treated as always. Next and Previous move one item per press
  and are only offered when there is somewhere to go. Radio's Previous goes back through what was heard.
- **Game Sync is never touched.** Zone, battle, Fishing, Venture and Mount music ignore every one of those keys. A press
  made for another mode is thrown away, also after that mode comes back.
- **Windows Now Playing.** While Playlist, Podcasts or Radio plays, Windows' media panel shows the song, artist and
  album, and whether it is paused. Nothing is shown of Game Sync's music.
- **Podcasts remember each episode's place.** An unfinished episode goes on from where it was left; **Start over** plays
  it from its beginning. An episode heard to its end starts fresh. Opening the player never starts a podcast by itself.
- **Settings > Media controls**, four switches: Enable hardware media controls (on), Windows Now Playing integration
  (on), Remember podcast position (on), Control VanaSync volume independently (off). With the last one on, three
  shortcuts you choose (unassigned at first) change only the player's own volume, in Playlist, Podcasts and Radio.
  Windows' volume and mute keys always stay Windows'.
- How it is done: the browser's Media Session (the player's window is Microsoft Edge or Edge WebView2, which hands it
  to Windows). No helper program and no key hook. New file `app/media.js` holds the rules.
- Limits: Stop pauses (the player has no Stop of its own). No artwork is published (the player has none). The volume
  shortcuts work while the player's window has the focus. While Game Sync makes sound Windows may still list the player
  by name; keys sent to it there do nothing.

## 0.14.1 · Gilded Empire: 6 of 12, Acts I and II complete (2026-12-17)

J's CANDESCENCE Gilded Empire 01-06 handoff, which takes the place of the four-track one.

- **Two more Gilded Empire songs:** 05 Borrowed Monsters — Blue Mage and 06 Loaded Dice — Corsair. The album reads
  "6 of 12 tracks available"; 07-12 stay Upcoming and are never queued, shuffled or sent to Radio.
- Both join the album and Radio by themselves, once each, as CANDESCENCE (searching "jnull" finds them too).
- 01-04 are the files 0.14.0 already bundled (same SHA-256 as J's list), so only the two new files were added.

## 0.14.0 · Gilded Empire by CANDESCENCE: 4 of 12 (2026-12-17)

J's CANDESCENCE Gilded Empire 01-04 handoff.

- **New album: Gilded Empire** by CANDESCENCE, inspired by Treasures of Aht Urhgan. Twelve titles in four acts; the
  first four are out: 01 East of Everything, 02 Silk & Gold, 03 Gilded Empire and 04 Strings Attached — Puppetmaster.
  05-12 show as Upcoming and are never queued, shuffled or sent to Radio until their audio arrives.
- The album reads "4 of 12 tracks available" and joins Radio by itself (unless you untick it). Artist and album artist
  CANDESCENCE; searching "jnull" finds the songs too.
- The four files are bundled and checked against J's SHA-256 list (01-03 are the recordings of the earlier 01-02 and
  01-03 handoffs, which had not been bundled yet).
- Not in this version: act headings in the album list (the acts are kept in the catalog's notes), and the Windows media
  keys handoff.

## 0.13.0 · Six Melodies of Forever battle sets, Chains of Creation complete, A Starlight to Remember (2026-12-14)

J's Melodies of Forever Six Battle Profiles, Chains of Creation 01-08 Complete and Starlight Launcher handoffs.

- **Six battle sets.** The Battle music menu offers Melodies of Forever Battle Themes Vol. 1, 2, 3, 4, 5 and Vol. XX,
  each with its own Solo, Party and Alliance theme. Vol. 1 is the set everyone had, Vol. 2 is the former "Alt" set (a
  player who had picked Alt keeps exactly that music); Vol. 3, 4, 5 and XX are new (12 tracks). Titles read
  "Name (Role)" with J-NULL × NOX as the artist; the older titles still find the songs in a search. Combat detection,
  party sizes, the post-fight wait, crossfades and Resume battle music are unchanged.
- **Chains of Creation is complete: 8 of 8** by DISSØNANCE. 02 The Lost City, 03 Empty Salvation, 04 Divine Error,
  05 Three Paths, 06 The Last Verse (V3), 07 Chains of Creation and 08 Silence join 01 Faded Memories (reused, same
  recording). Artist and album artist DISSØNANCE; searching "jnull" still finds them. The album joins Radio by itself
  (unless you unticked it).
- **A Starlight to Remember** (J-NULL × NOX, 3:40) is the song of the launcher's Starlight Celebration theme, and in
  VanaSync all year as a new album, **Launcher Themes**: once, never twice (the launcher's own copy is replaced by it in
  the player, as Roots was). It joins Radio by itself.
- Every new file is bundled and checked against J's SHA-256 list.

## 0.12.0 · Resume battle music, Podcasts, and the complete Straight Outta Vana'diel (2026-12-12)

J's Resume Battle Music, Podcasts / Out of Sync Launch and Straight Outta Vana'diel Complete Album handoffs.

- **Resume battle music** (Game Sync, under Battle music; off unless you switch it on). On: each battle theme continues
  from where it last stopped, so a run of short fights moves through the song instead of hearing its opening again and
  again. Every theme keeps its own place: Solo, Party, Alliance, the Alt set, your own picks. The usual rules still
  choose the theme; only where it starts changes. Going back into a fight during the wait after one leaves the theme
  playing as before. Places are kept until the player closes (a restart begins fresh; the switch itself is saved), and
  switching it off lets them go. A place a file will not take is dropped and the theme plays from its start.
- **Podcasts.** A seventh Listen-to choice. The first series is **Out of Sync podcast** with its Episode 01, "OUT OF
  SYNC — EP. 01: Different Minds, Shared Melodies (v2.0 — Between the Notes)" by jnull. Episodes play in order and
  Podcasts stops after the last one (no loop). No station promos, ever; Radio's promo setting is not touched. Nothing
  of Game Sync takes over while Podcasts is chosen: fights, mounts, fishing, Mog Houses and zoning leave the episode
  playing, and so do cutscenes and conversations (see the next point). Play / Pause,
  Previous, Next, and the progress line moves through an episode (click it, or focus it and use the arrow keys).
  Episodes are never in Radio, a playlist menu, an assignment menu or the new-song notice.
- **No more pause when you talk to an NPC or open a chest** (J's report). The game has one state for cutscenes and
  for every NPC conversation, chest, crystal and Survival Guide; VanaSync used to stop its music in that state and start
  again after. Music you chose by hand (Playlist, Radio, Podcasts, and Fishing / Venture / Mount picked by hand) now
  plays on through it. Game Sync is unchanged: it still gives the music to the game there, so story cutscenes keep
  their own music.
- **Straight Outta Vana'diel is complete: 10 of 10.** 03 No Gil, No Problem, 04 Moogle Frequency, 05 Aggro Magnet,
  06 Home Point Hijack, 07 Too Cool to Warp, 08 Linkshell After Dark, 09 Ballista Bounce and 10 Don't Touch That Dial
  are bundled; no Upcoming titles are left. 01 and 02 were already here and are reused (the package's 01, tagged
  "Straight Outta Jeuno", is the same audio as the installed one: only its tags differ), so nothing is listed twice.
  Searching the library for "Jeuno" finds track 01. The eight join Radio by themselves (unless you unticked the album).
- **Resonance of Vana'diel is complete: 11 of 11 + the bonus.** 09 The Space Between, 10 Common Ground and 11 Resonance
  are bundled (J's Complete Album handoff of 8 Dec). 01-08 and the bonus in that package are the installed files, byte
  for byte, so nothing changed there and nothing is listed twice.
- **Station promos Vol. 2.** A Skill Issue, Identity Crisis, The Bastokan Economy and Offline, Together. join the four
  promos in the same rotation (eight now). Same switch, same limits, never two in a row.
- **Display standard, first part.** Album rows count with two digits (07, so 10 follows 09), and a playing album song
  shows a quiet second line: "Straight Outta Vana'diel  ·  07 / 10" (a bonus track says "Bonus").
- Host: catalog group "podcast" (set ids P###, role "episode"), track "aliases" for search. The add-on is unchanged
  (0.7.1). Tests: Node 108, Python 90; a headless Chrome run of the real page, 39 checks (tests/browser-check-0120.mjs).
  Backups `.before-vanasync0120`.

## 0.11.0 · The themed window: the Music Box on your desktop (2026-12-09)

JØ's Theme-Shaped Window handoff.

- **Settings > Window and look > Window: Standard or Themed.** Standard is the usual window (the default). Themed opens
  the player in a see-through, frameless window (Microsoft Edge WebView2, packaged in the launcher, Windows only) where
  the player is drawn as an object: the Music Box, with its lid open, brass corners, a crank and feet, and nothing
  around it but your desktop. The other three looks use a rounded panel in their own colours for now.
- **Its own window controls.** Drag it by the lid or the player's header; Minimize, Standard window and Close sit on the
  lid; the brass grip in the bottom-right corner resizes it (or focus the grip and use the arrow keys). Every one of
  them is a real button with a name, reachable with Tab.
- **Size per look,** remembered and checked against a minimum (the controls stay usable) and the screen. "Reset size and
  position" puts the look's usual size back in the middle of the screen. Where the window was is kept too, and a
  window whose monitor is gone comes back to the main screen.
- **Settings shared between the two windows.** Each kind of window keeps its own browser storage, so the host now keeps
  a copy of the settings and playlists (prefs.json in the VanaSync data folder); the newer copy wins. Switching
  windows keeps your look, mode, playlists and playlist position.
- **When the themed window can't start** (no WebView2, or the launcher was built without it), the standard window opens
  instead for that session; the setting stays as you chose it.
- Not changed: playback, Game Sync, Radio, the battle sets, the add-on (0.7.1). No animations were added.

## 0.10.1 · Game Sync holds and the launcher's WAV songs (2026-12-08)

J's Post-Patch Diagnostics and Game Sync Verification handoffs.

- **Mount Music no longer cuts out on dismount or at zone lines.** Mount Music is meant to stay 8 seconds after the
  last riding state (so a zone line while riding, where the game briefly says "not riding", keeps it). The player
  only takes a game state in when it changes, so "the last riding state" was really the moment you got on: after a
  ride longer than 8 seconds the music stopped the instant you dismounted, and at every zone line. The hold now starts
  when riding stops. Fishing Music had the same flaw with its 20-second hold between casts; fixed the same way.
- **The launcher's songs shipped twice (MP3 and WAV).** The launcher now keeps a WAV copy beside each MP3. Both counted
  as the same song, so every check of the launcher folder swapped each Launcher Collection entry between the two files
  and copied all 26 again (on Windows a song in use cannot be swapped, which repeats the check every 5 seconds). The
  WAV twin of an MP3 is now left out; a song shipped only as WAV still counts and keeps its MP3 credit. A profile the
  WAV build already churned settles on the MP3 at the next check.
- Nothing else changed: battle detection, the battle sets, the add-on (0.7.1) and every setting are as in 0.10.0.

## 0.10.0 · Resonance 07-08, Alternate battle set, layout pass (2026-12-06)

J's three handoffs: Resonance of Vana'diel (Updated Songs 7 and 8), Add Alternate Battle Theme Selection, Player Layout
& Usability Review.

- **Resonance of Vana'diel 07 and 08:** 07 No Wrong Notes and 08 Somewhere to Belong are released (08 is the Track 08
  Quality Update recording). 01-06 and the bonus in J's zip are byte-identical to the shipped files and were kept, so
  no duplicates. The album shows "8 of 11 main tracks available + 1 bonus track"; 09-11 stay Upcoming. On an existing
  install the two songs get NEW badges, join Radio (unless the album is unticked) and one notice says "2 new songs
  available — Resonance of Vana'diel".
- **Battle music menu: VanaSync Battle Themes or VanaSync Battle Themes (Alt).** Alt plays One Blade Drawn (Solo),
  Crossing Blades (Party) and All Banners Rise (Alliance) in Battle Sync. Saved across restarts; everyone keeps what
  they had (the main set). Same triggers, slot keys, grace timer and crossfade as before; the game's own music stays
  the fallback. Should an install lack an Alt theme for a size, a line under the menu says which, and that size plays
  its own theme. Track assignments still decide the main set's themes.
- **Layout:** in a narrow window the six Listen-to choices sit in two rows of three (no lone "Mount"); tick boxes no
  longer take a button's height, so option lists are tighter; Mog House menus and buttons stay inside the panel (the
  page no longer scrolls sideways with sections open); each album's progress line sits above its Play and Shuffle
  buttons; "Another VanaSync window is playing" is said once; the footer shows the real version (it said 0.6.0).

## 0.9.0 · Battle Themes 2 and Resonance of Vana'diel (2026-12-05)

J's Battle Theme Organization and Resonance Album Release handoffs (on top of the 0.8.1 recovery).

- **Battle themes by mode.** The Solo, Party and Alliance menus list the battle themes as "Mode — Default or
  Alternative NN — Song — Artist": Solo, then Party, then Alliance, each mode's default first, then its alternatives;
  Choose to Fight after them, everything else under "Other music". The library's Battle Themes list uses the same order.
  "Default" always names VanaSync's own theme for that mode; the menu's selection shows what you picked.
- **Battle Themes 2 (Alternative 01):** One Blade Drawn (Solo), Crossing Blades (Party), All Banners Rise (Alliance) by
  J-NULL × NOX. Bundled and in the library; nobody's choice changes, so they play only when picked. Not in Radio.
- **Resonance of Vana'diel:** 01-06 and the bonus track 12 · Bonus · XP FARMING (Limit Break) are released, 07-11 stay
  Upcoming. The album shows "6 of 11 main tracks available + 1 bonus track"; the bonus sorts after 11 and "Play
  available tracks" plays 01-06, then the bonus. The songs join Radio by themselves (unless you unticked the album)
  with NEW badges and one notice ("7 new songs available — Resonance of Vana'diel").
- **Album recording over launcher version (Roots).** "Roots (Launcher Version)" leaves the player: hidden from the
  library, never queued; a playlist that had it now has the album's Roots. The launcher's own Roots file and its
  Chronicle theme stay as they are. Rule kept in catalog.json "replacements". No other launcher song matched
  (Wonder is not the Windurst theme; instrumentals untouched).
- Host: catalog `bonus`, battle `mode`/`song`/`variant`, launcher `replacements`. Tests: Node 73, Python 76 (two stale
  0.8.0 expectations updated). Backups `.before-vanasync090`.

## 0.8.1 · Post-patch recovery: the player starts again (2026-12-05)

J's Post-Patch Recovery handoff. After the 0.8.0 update the player opened but did nothing: no Game Sync, no music, and
the Radio and mode buttons did not respond.

- **Cause (reproduced in a real browser).** 0.8.0's start-up loaded the music library before it read the saved
  settings, and the new album code read the settings during that load (`prefs.radioKnown` while `prefs` was still
  empty). That threw, and the player's start-up script stopped right there, before any button, audio or game
  connection was set up. Behind it sat a second start-up error of the same kind (the release-notice timer was used
  before its line). Every install was hit, fresh or upgraded. The unit tests passed because they call the album code
  directly, and the browser check had not been run for 0.8.0.
- **Fix.** The album offer waits until the settings are read and can no longer stop the player if it fails; the timer
  is declared with the rest of the start-up state. Nothing else changed: settings, playlists, Radio choices, NEW
  badges and release history are kept as they were.
- **Checked:** headless Chrome through the launcher's own address, on a fresh install and on an upgrade from 0.7.1
  data: no start-up errors, every Listen-to button switches, Radio plays one moving audio stream, Pause stops it. The
  same check on 0.8.0 as shipped shows all three of J's symptoms. New `tests/startup.test.js` (fails on 0.8.0).

## 0.8.0 · Albums that grow, Radio that really shuffles (2026-12-04)

J's Growing Album Library and Radio handoff (revision 3, approved 2026-12-03).

- **Radio shuffles on every launch.** A fresh start used to fill Radio's round one song at a time behind the first, so it
  kept the albums' sorted order and every launch began with the same song. Each start is now a new shuffled round; every
  song plays once before the next round, and a new round never begins with the song that just played. Pausing keeps
  the song and its place. A song that arrives while Radio plays joins the rest of the round without stopping the music.
- **Three albums by J-NULL × NOX, 29 locked titles:** Resonance of Vana'diel (11), Straight Outta Vana'diel (10) and
  Chains of Creation by DISSØNANCE (8, new set A003). Music library shows each album's progress ("1 of 8 tracks
  available"), Play available tracks, Shuffle available tracks, and the titles still to come as Upcoming: listed, never
  played. A song taken out of the library stays out.
- **New song: Faded Memories** (Chains of Creation, track 01), bundled and approved for albums and Radio.
- **NEW badge:** a song that became playable on this PC in the last 7 days. The time is kept by the host
  (releases.json in VanaSync's data folder) by the song's stable id; restarts, reimports and later updates never reset
  it, and a clock set back never brings an expired badge back. The first start of 0.8.0 counts the songs already here as
  existing (no badge), except those the update itself brought. It is never written into titles or files.
- **Released album songs join Radio by themselves:** an album Radio was never offered is ticked once when it has a
  playable song. Untick it and it stays unticked.
- **One-time "New on VanaSync" notice** in the player window for a newly released song (several at once: one grouped
  notice). Only the window that plays shows it, only while it can be seen; the host records it, so a restart or a
  second window never shows it again. More settings > "Tell me when a new song arrives" switches it off.
- **Windurst Theme credit:** the launcher's Windurst theme song is by Kaza, not J-NULL × NOX (the launcher's
  music.json; VanaSync's Launcher Collection reads it from there).

## 0.7.1 · Station promos on Radio, battle music on the draw, one window (2026-12-02)

J's Radio Commercials handoff, and two fixes from Discord.

- **Station promos** (Radio > Station promos, on for new installs): four short VanaSync Radio promos by J-NULL & NOX
  (You're Tuned In, One More Song, Made by Adventurers, NOX Has the Next Track; 12 to 15 seconds each, the files
  unchanged). One plays between two Radio songs once both limits are reached: the songs that played to the end (3 to
  20, 8 by default) and the minutes of Radio music listened to (5 to 60, 25 by default); pauses, promos, skips and other
  modes do not count. Radio only: never in Game Sync, a playlist, Fishing, Venture or Mount, never two in a row, never
  right when Radio starts or is switched back on, and missed ones are not saved up. The next song stays queued while a
  promo plays. Next skips a promo; pausing, leaving Radio, switching promos off or a fight that takes over (with battle
  music on Radio) lets it go for good. The clips come from a shuffled bag: each once per cycle, not the same one twice
  in a row, never in file order or a repeat of the last cycle; the rotation is kept between sessions. A clip that will
  not play is left out (no retry). They are their own set, G006 VanaSync Radio — Station Promos (role commercial),
  shown in Music library, and never offered in Radio's albums, playlists or track assignments.
- **Battle music on the draw** (add-on 0.7.1, Zaltyz525): since 0.6.0 a fight you started waited for your first hit
  (a monster is only claimed then) while the game's own battle theme started at once. The monster you draw on now
  counts right away.
- **One player window** (launcher, Ricc: "opening 4 times"; J's Single Player Window hotfix): when Edge was already
  running, the new window was handed to it and the launch ended at once; the launcher took that for a crash and opened
  the window three more times. A launch that ends while its page goes on asking is now left alone, and a VanaSync
  window that is already open is used instead of opening another.

## 0.7.0 · One player at a time, notes after zoning, a watch over the window (2026-12-01)

J's two handoffs of 1 and 2 December: Single Playback & In-Game Notifications; Long-Session Stability & Automatic
Recovery. Full report: `handoff/REPORT-0.7.0.md`.

- **One player plays at a time.** Every player page (the launcher's window, a browser tab, another window) checks with the
  host every second; the first one plays, any other stays silent with "Another VanaSync window is playing. **Play
  here**". Play here moves the music: the old window goes quiet first, then the new one starts (no overlap). Only the
  window that plays may fade the game's own music, receive the in-game icon's requests, report to the icon or write the
  Now Playing file. A window that closes lets go at once; one that crashed or froze lets go after 30 seconds (the
  launcher closes a frozen window of its own before that). A second VanaSync host cannot start beside the first (the
  port is taken), so this covers every window of every installed copy. Pages from 0.6.0 and older are not covered.
- **Now Playing note** (In-game icon > Now Playing note; still off unless switched on, 2 to 10 seconds, 4 by default,
  your saved choice kept): now also after you change areas, and when what plays changes (Zone, Battle, Mount, Fishing,
  Venture, Radio or Playlist), with the mode taken from what really plays (a playlist you ride or fight through stays
  "Playlist"). It waits a moment for the music to settle, so zoning into a new song gives one note; a new note replaces
  the old one; nothing while paused, stopped or loading. Same look and place as before.
- **The game connection no longer stops for good.** On Windows, a reply to an add-on that had just gone (an add-on
  reload, the game restarting) made the host's next receive fail, which ended its listener: the player said "not
  connected", the game's own music came back, and only starting the world again helped. It now carries on, and the
  launcher starts the listener again should it ever stop.
- **The launcher watches the player window** (In-game icon > "Open the player again by itself", on): a window that ends
  without closing on purpose, or whose page stops answering for 25 seconds, is closed and opened again after 2, 10, then
  30 seconds; the music picks up where it was (Game Sync asks the game afresh). After three tries in five minutes it stops,
  the game's music comes back, and the game's chat log says so once with what to do (the icon or `/vanasync open`).
  Closing the window yourself never brings it back. Add-on 0.7.0 prints "opened again" once when it worked.

## 0.6.0 · Four looks, sound profiles, battle timing, VSR (2026-11-30)

J's five handoffs of 30 November, applied in his order: The NOX Has Concerns Update; Crystal Resonance; Battle
Synchronization Fix; VSR: Straight Outta Vana'diel; VSR launcher release. Full report: `handoff/REPORT-0.6.0.md`.

- **Four looks, one click** (the squares in the title bar, always in this order and these colours): Resonance Music Box,
  **Crystal Resonance** (midnight navy, silver, crystal), **Crayon NOX** (NOX's notebook: lined paper, graphite, crayon,
  NOX himself, sleepy before music starts, arms folded when paused, confused when the game is not connected) and
  **VSR (VanaSync Radio)** (acid lime and spray orange street radio, the Crystal Beat logo: the crystal V in headphones on a
  record that turns while music plays, an equalizer in Radio). Changing the look never touches the music. Fresh installs and
  the old default blue now open in Music Box (once; a look chosen on purpose stays). The Look list in Window and look is
  gone: the squares replace it.
- **A faceted crystal V** is the logo of every look, its gem in the mode's colour: Sync sapphire, Radio amber, Playlist
  amethyst, Manual emerald; paused and not started grey, not connected crimson. The badge says the mode and the status in
  words too. A progress line shows how far a playlist or Radio song is.
- **Sound** (More settings): **Sound profile** for Game Sync: Forever (Melodies of Forever, as before and the default),
  Classic (the game's own), Hybrid (some of each, chosen once per zone visit), Community, Personal (your imports). What you
  chose yourself always plays; Playlist, Radio and music chosen by hand are never changed; nothing random ever fills a slot.
  **Even out loudness** (off unless chosen): loud tracks play a little quieter, toward -16 LUFS; measured once per track,
  never louder than the file, files never changed. **Zone music picks up where it was after a fight** (on). **Reset sound
  settings**. The crossfade that was already there stays (0.8 s; 0 = off).
- **Smoother changes**: a crossfade cut short by another (quick zoning, a mode change) fades the first song out instead of
  stopping it dead; the next song (the battle theme in Game Sync, the next playlist or Radio song) loads in advance.
- **Battle music on time** (add-on 0.6.0): a fight starts when you are engaged and a monster is fighting you or your party
  (a party member's pull too), not merely when your weapon is drawn; it stays through target swaps and while your party
  fights on after you disengage, ends a second after the last monster, and ends at once on death, zoning or logging out.
  The game's own battle intro is quieted the moment the fight starts when VanaSync's battle music will play.
  `/vanasync battle` shows the state; `/vanasync battle aggro` also starts it on aggro before you draw (off: not yet checked
  against the game's own music).
- **In-game icon**: wears the player's look (or its own, In-game icon > Icon look); a hover card in the look's colours
  (VANASYNC · MODE in the mode colour, track, artist, a click hint) after a short pause, kept on screen, never taking a
  click; while not connected it names the last mode. NOX may add a remark after the facts (optional).
- **VSR**: optional street labels (The Crates, On Air, Drop a Track, Sound Check) and an optional Radio splash, both off.
- **Straight Outta Vana'diel** (J-NULL × NOX), track 01 of the VSR album: its own album (A002), never part of Melodies of
  Forever or any other album, and "Straight Outta Vana'diel (Launcher Version)" in the Launcher Collection. One file (the
  launcher's), two places. Track 02, **Chocobo Drift**, is on the album too.
- **Chocobo Drift (Instrumental Remix)**, J-NULL × NOX's own remix: the song of the launcher's VSR Remix theme,
  in the Launcher Collection as "(Launcher Version)"; not part of the VSR album.

## 0.5.0 · The Launcher Collection (2026-11-29)

J's Launcher Collection Integration handoff. Full report: `handoff/REPORT-0.5.0.md`.

- **L001 · FFXI Forever Offline — Launcher Collection**: every song the launcher plays (its opening themes in
  `assets\press`, credited by the launcher's own `music.json`) as one official album in Playlist mode, and as a
  Radio choice that is off until you tick it. Each song is labelled **Launcher** and titled "Title (Launcher Version)"
  once; artists come from the launcher and nothing is invented (a song the launcher names nobody for has no artist).
- A song VanaSync already had stays exactly as it is. The launcher entry has its own id (from the launcher's file
  name, never the title) and its own managed copy. The same recording shipped under two names is one entry; two
  different recordings under one name stay two.
- **Arrives by itself**: VanaSync reconciles at start, then looks at the launcher folder every few seconds while the
  player is open, so a song a launcher update adds plays without an import. A changed song updates only its launcher
  copy. Music library > **Check the launcher's songs** does it at once.
- Safe: a damaged or half-written file keeps the last good copy (and is reported); a copy that fails is retried; a
  failed check keeps the last collection. A song that leaves the launcher is kept and shown "no longer in the
  launcher" (not played, nothing deleted) and comes back if the song returns. Only the launcher's own folder is
  read. No zone, Mount, Radio album or mode is changed, and nothing playing is interrupted.
- **Search** in the Music library (title, artist, album; every word must match).

## 0.4.0 · Library removal, a window that follows the player, the Resonance Music Box, the in-game icon (2026-11-29)

J's two handoffs of 30 November: Library Management, Adaptive Window & Music Box Skin; In-Game Integration Phase I.
Full report: `handoff/REPORT-0.4.0.md`.

- **Remove from VanaSync** (Music library > My imports > More): takes a song you imported out of every list, menu,
  playlist queue and Radio, after a confirmation that says your own MP3 is not deleted. It is a soft removal: the
  record, VanaSync's copy and every reference (playlist places, zone and Mount Music choices) are kept, so
  **Removed tracks** > **Restore** brings it back where it was. Importing the same file again restores it too (same
  content, same id; never a duplicate). Bundled tracks cannot be removed. A removed song that was playing is replaced
  by the next one that may play; a playlist shows it greyed where it was; a zone or Mount Music choice says "Removed
  from your library (choice kept)" and the usual fallback plays.
- **The window follows the player** (More settings > Window and look, on by default): the launcher's VanaSync window
  grows and shrinks in height with what is open and collapsed, never runs off the screen (the player scrolls inside
  it then), keeps a size you set yourself until the next section change, and has no resize loop. Dragging the header
  moves the window itself. A normal browser tab cannot be resized by a page: there the setting says so and the page
  scrolls.
- **Resonance Music Box** (More settings > Window and look > Look): an optional skin. Walnut casing, brass trim,
  parchment for what plays, crystal-blue highlights; collapsed, the box is closed; open, the brass cylinder in the
  emblem turns while music plays (no motion when the system asks for less). Classic stays the default and the
  fallback; the choice is kept.
- **In-game icon** (add-on 0.4.0): one small icon in the game shows what VanaSync plays: a blue crystal for Game Sync,
  a brass gramophone for Radio, a musical parchment for Playlist, a wooden music box for music chosen by hand, a
  dormant crystal before music starts, a note for anything unknown; paused keeps the picture with a pause mark; no
  connection shows a small amber warning. In Game Sync one badge shows what the game says it is doing (battle,
  fishing, mount, ventures, Mog House). Click: show or hide this player (hiding only minimises it: the music goes on).
  Right-click: mode, Play/Pause, Previous/Next where they mean something, volume, open the player, hide the icon.
  Shift + drag moves it, Shift + wheel sizes it (50-200 %), kept per character. Hover: mode, track, artist, album,
  context, paused or not connected. An optional Now Playing note (off by default, quiet during fights). Settings:
  More settings > In-game icon. `/vanasync hud` shows or hides it, `/vanasync hud reset` puts it back.
- **Tidier player.** More settings now holds the sound settings; Window and look, Keyboard shortcuts and In-game icon
  fold away below them. The doubled Mount Music "?" is gone. `/vanasync open`, the icon and its menu all use one
  path: the window that is there comes back in front (it used to be closed and opened again).

## 0.3.0 · Mount Music, Melodies of Forever, why this music plays (2026-11-29)

J's four handoffs of 28 November: Mount Music & Catalog; Playback Clarity; Priority Mount Theme; Final Chocobo
Default (authoritative).

- **Mount Music.** Game Sync plays the chosen Mount Music while the character rides a chocobo or another mount (add-on
  0.3.0 reports riding from the character's status: 5 chocobo, 85 mount, read on every snapshot, so riding when the
  player connects or after zoning is seen at once). It stays 8 s after the last riding state (zoning while mounted
  shows nothing for a moment); a fight or a cutscene ends it. Dismounting returns to whatever Game Sync plays there
  (fishing, the Ventures window, a Mog House, the game's own music). Playlist and Radio keep playing as before (Mount
  Music only belongs to Game Sync), unless Mount is chosen by hand under **Listen to**.
- **Mount Music selector** in Game Sync: the recommended theme, any other track in the library, or the game's own mount
  music. Kept in this PC's settings. "Riding a mount" shows Automatic (add-on 0.3.0, connected) or Manual only.
- **Two mount themes, bundled** (set G005 Mounts): *Plume de Chocobo (Les Ailes de l'Envol) (Mount Theme)*, the
  authoritative final and the default (battle-pack.json gives it slot `mount`; the track that was briefly called
  *Ailes du vol* is this one, one id, no third version), and the original *Plume de Chocobo (Mount Theme)* as an
  alternative. The default is fixed by the track id in the manifest, never by which package was read last. A player
  with a saved Mount Music choice keeps it.
- **Melodies of Forever.** The bundled gameplay sets (battle, fishing, ventures, Mog Houses, mounts) carry the
  soundtrack name *Melodies of Forever* and the credit **J-NULL & NOX**; titles read "Title (where it plays)", e.g.
  *Just One More Cast (Fishing Theme)*. Now Playing, the window title and the Now Playing file all show
  "Title (Use) — J-NULL & NOX". Resonance of Vana'diel stays its own listening album.
- **Why this music plays.** A line under the credit: "Mount Music • Automatically selected", "Playlist • My album •
  Manual selection", "Battle Music • Automatically selected", "Game Sync • Waiting for the game" when the game is not
  connected, "... • Paused" when paused. Select it to jump to the setting behind it (mouse, keyboard or touch).
- Not done yet (J's future list): Battle / City / Wilderness Radio stations, Hide from Radio, a Test Music preview,
  backup and restore of preferences.

## 0.2.0 · Listen to, Mog Houses, Radio (2026-11-27)

J's three handoffs of 27 November: Usability, Activity Modes & Playlists; Mog Houses Zone Music; Radio, Catalog
Organization & Album Sets. Full report: `handoff/REPORT-0.2.0.md`.

- **Simpler player.** One **Start music** button (only while music is not allowed to play), a plain connection line
  ("Connected to the game" / "Not connected ... music you choose here still plays") and one **Listen to** choice:
  Game Sync, Playlist, Radio, Fishing, Venture. **Return to Game Sync** whenever something else was chosen. The
  simulator is folded away (hidden while the game is connected); settings and track assignments are under More
  settings. Empty and error states say what to do (empty playlist, missing track, music blocked by the browser,
  nothing to play on Radio, playlist deleted with **Undo**, settings that could not be saved).
- **Help in place**: "?" buttons explain each choice on hover, keyboard focus and tap; Escape closes them.
- **Fishing and Venture.** Game Sync plays *Just One More Cast* while the character is fishing (it stays 20 s between
  casts; a fight, cutscene or new zone ends that) and *Beyond the Next Hill* while the Ventures window is open. Both can
  also be chosen by hand; they then stay through fights and zoning. Needs add-on 0.2.0 for the automatic part; the
  player shows "Automatic" or "Manual only".
- **Mog House music.** *A Place to Call Home (Mog House Theme)* (bundled, slot `moghouse`) plays inside every Mog House,
  told by the zone-in packet's Mog House state (add-on 0.2.0). Music library > Zone Music: a choice for All Mog Houses
  and one per house (16 houses in 5 groups), each a track, the game's own music, or "same as All Mog Houses"; one
  button clears every house's own choice.
- **Playlists.** Playlist Mode plays an album of the catalog (in its order) or a saved playlist: New, name, add tracks
  from the library, import songs, reorder, remove, delete with Undo. Saved in the player's browser profile on this PC.
  The old single album list is kept as the playlist "My album". **Switch to battle music during combat** (off for new
  profiles; an existing choice is kept): on, a fight plays battle music and the playlist resumes on the same track and
  second afterwards.
- **Radio.** A shuffled mix of the listening albums ticked (catalog albums, and the player's own imports marked as
  listening music). Never a battle, fishing, venture or zone track, and never an import nobody classified. No track
  twice in a round, no repeat across a round's edge. Its own pause and place; battle switch off by default.
- **Catalog sets** (`catalog.json`): numbered gameplay sets (G001 Battle Themes, G002 Fishing, G003 Ventures, G004 Mog
  Houses) and albums (A001 Resonance of Vana'diel, no files yet). `GET /api/library` gives every track's set, number,
  role and credit. New sets need no player change.
- **MP3 only for new imports**, checked by content (a renamed WAV is refused with a reason). The file's ID3 tags
  (Title, Artist, Album, Track; ID3v2.2-2.4 and ID3v1) are read and shown for checking; the player may correct them or
  remove the song again. Missing artist: shown as not provided, never made up. Importing the same song twice gives one
  catalog entry (the id comes from the file's content). Older imports in other formats keep working.
- **Window title** follows what really plays: "VanaSync — Title — Artist" (no artist part when unknown),
  "Paused — ..." when a playlist or Radio is paused, "VanaSync" when nothing plays.
- **Now Playing file** for streaming (More settings): "Title — Artist" in `%LOCALAPPDATA%\VanaSync\NowPlaying.txt`,
  written in one step on every change, "(Paused) ..." when paused, empty when stopped or switched off.
- Add-on 0.2.0: snapshots carry `fishing`, `venture` (the venture add-on's `venture.open` mark for this character and
  this game) and `mog` (zone-in packet 0x00A, login state 1 or 5; the Feretory excluded), and the add-on's version.
- Tests: Node 23, host 22, add-on and launcher 23, browser test 8 sections (Chrome; `VANASYNC_EDGE` can name it).

## 0.1.2 (2026-11-26)

- New bundled track from J: "Choose to Fight (Special Battle Theme XIFO Exclusive)". It is an extra (battle-pack.json
  "extras"): seeded into the library, assigned to no slot, so Solo / Party / Alliance stay as they were.
- Titles no longer show the copy numbers a download adds at the end of a file name (" (1)", " (2) (1)"). Display only:
  files, ids and assignments are untouched. Words in brackets and numbers elsewhere in a name stay.
- Two more extras from J, his in-game versions of the app's tunes: "Just One More Cast" (fishing) and "Beyond the Next
  Hill" (Ventures). In the library only: nothing starts them by itself yet (the add-on does not report fishing).
- Add-on 0.1.2: the game's own battle theme no longer plays underneath (Zaltyz525, JØ). The game starts a new track at
  its own volume when a fight begins or ends, after the add-on's one request to fade; the request is now repeated
  once a second while VanaSync plays (four times a second for two seconds around a combat change), and full volume is
  asked for a few more times after the music is handed back. Not yet confirmed in the real game.
- `/vanasync open` (or `/vsync open`) in game brings the player window back after it was closed (Hexblood). The
  add-on's next three snapshots carry `"open": true`; the host keeps the request (`GameBridge.take_open()`, one window
  per ten seconds) and the launcher, which owns the window, opens it again within its five-second check. An app window
  that is still there is closed first, so two players never play at once. Not yet tried on Windows.

## 0.1.1 · Live in XI: Forever Offline (2026-11-25)

- Live game bridge: the XI: Forever Offline add-on `vanasync` sends combat, group size, alliance, zone and cutscene
  state over loopback UDP 8766 (`--game-port`, 0 turns it off). `GET /api/game` gives the player the latest state;
  the simulator inputs are locked while the game is live.
- Ownership handshake: the player posts `POST /api/owner` while it really plays one of its own tracks; each UDP reply
  tells the add-on, which fades the game's music out with the client's music-volume command (0x060) only then. Silence
  for 2 s (window closed, crash) gives the music back to the game.
- Live mode (`/?live=1`) plays only VanaSync's own tracks: the game itself plays the "native" music. A fresh profile
  starts in Resonance, and audio is enabled at start because the launcher opens the window with autoplay allowed.
- Tests: `tests/test_bridge.py`.

## 0.1.0 · Battle Resonance

- Added the midnight-blue and antique-gold local player and persistent layout controls.
- Added battle selection and overrides, five-second grace, soundtrack modes, crossfade, optional shared position and fallback.
- Added stable filename-driven catalog with rename tracking.
- Added a separate album queue with transport, checkpoints and optional battle interruption. Simulator cutscenes have priority.
- Included the three supplied battle mixes with SHA-256 verification and first-run assignments.
- Added the Windows launcher, test suite and native integration handoff.
