# XIFO Server by UnNamedKiller

This folder holds **XIFO Server 1.28**, the Android app UnNamedKiller wrote to run a whole XI: Forever Offline world on a phone. He sent it to be built into the project's Android app, where it is **My world on this phone**. The work in this folder is his.

The files are exactly as he sent them (`XIFO-Server-app-source.zip` inside `XIFO-Server-1.28-handover.zip`, 29 December 2026; 1.18 came on 25 December, 1.16 on 24 December). Nothing here is edited by hand.

What the versions since 1.16 changed (his notes):

- 1.19 to 1.27: **character saves** (Players > Characters). Save now, Restore, a save folder on the phone, a save at every log off and at Stop, and an optional copy in a Google Drive folder picked with Android's own folder picker. The files are the PC launcher's own `.xichar` files (SAVE FOR ANOTHER PC).
- 1.28: the **auction house** (Rules): Off, Stock only, or Stock and buy.

- 1.17: the phone's world is always level 75 and stops at Treasures of Aht Urhgan. The level cap and the later expansions are gone from the Rules tab and kept at those values on every save, preset and load (the PC launcher hides the same rules from players).
- 1.18: a rate saved on the Config tab (for example "From monsters") is set on the Rules tab too; a value the Rules tab does not allow stays Config-only. The Rules tab already updated the Config tab.

- `app/` is the app: its pages (`src/com/xifo/servercontrol`), the pictures of its four looks and its notification icon (`res`), and the notice for its fonts.
- `server/` is the phone's side: `setup.template.sh` is the setup script that runs in Termux, and the other files are the helpers it writes onto the phone. `make_setup.py` is his packager, which puts the helpers into the template.

Left out on purpose: his build tools, which name his own signing key, his app icon, the font files (the app uses the kit's own Cinzel and Selawik, under `art-src/fonts`), and the copy of the setup script his packager makes.

## How it gets into the app

[`android/game/xifoserver.py`](../game/xifoserver.py) reads these files when the Android app is built, checks each against the SHA-256 it was reviewed with, and applies a short list of edits. Each edit must match exactly once, so a different XIFO Server stops the build until someone has looked. The top of that file lists what is changed and why. In short:

- the pages open from the Hub page, use the app's own fonts and make room for the system's bars;
- **PLAY ON THIS PHONE** starts the game this app carries in the phone's own world (`android/game/java/com/xifo/servercontrol/PlayHere.java`);
- **Only this phone** is one more way to connect, and a new world starts that way;
- a phone builds released versions unless its owner switches to the newest work;
- the auction house runs the launcher's own `ah_sim.py` and prices, of the version the phone runs ([`phone_ah.py`](../game/phone_ah.py)). The copy in this folder also needs `server_spells.py`, which a phone does not get, so as sent it stops at once.

The app's own setup script is made from `server/setup.template.sh` at build time, the same way `make_setup.py` does it, with those changes. `android/game/tests/test_apply.py` checks that the unchanged result is byte for byte the script XIFO Server 1.28 itself carries.

## Taking a newer XIFO Server

1. Unpack the new source into an empty folder somewhere else and read what changed.
2. Replace the files here with the new ones. Do not copy `tools/` or `app/assets/xifo-phone-setup.sh`: git ignores both here.
3. In `android/game/xifoserver.py` set `VERSION`, `CODE` and `SOURCE_ZIP`, put the new SHA-256 of every file into `FILES`, and set `SCRIPT_AS_SENT` to the SHA-256 of the setup script the new app carries. Set `REVISION` back to 1.
4. Run the tests in [`android/game/tests`](../game/tests): `run_tests.py`, `test_phone_setup.py` and `test_apply.py` with a checkout of XI on Anything. An edit that no longer finds its place says which one.

## The two apps on one phone

XIFO Server's own app and this one can both be installed. They drive the same world in Termux.

- The phone tools this app installs call themselves `CODE * 100 + REVISION` (3501 for XIFO Server 1.28, whose own number is 35; 25xx for 1.18), so that this app can tell its tools from his.
- Since 1.28 XIFO Server's own app offers its own tools whenever the numbers differ, so it may offer to replace this app's. This app only offers its tools over older ones.
- A world that was set up by the standalone app keeps following the newest work and keeps its way of connecting.

## Fonts and pictures

The fonts' notice is `app/assets/fonts/FONTS-LICENSE.txt` (Cinzel and Selawik, SIL Open Font License 1.1). Three of the four background pictures are the XIFO app's wallpapers and the fourth is the Android app's own backdrop.
