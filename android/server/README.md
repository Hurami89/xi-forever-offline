# XIFO Server by UnNamedKiller

This folder holds **XIFO Server 1.16**, the Android app UnNamedKiller wrote to run a whole XI: Forever Offline world on a phone. He sent it to be built into the project's Android app, where it is **My world on this phone**. The work in this folder is his.

The files are exactly as he sent them (`XIFO-Server-app-source.zip`, 24 December 2026). Nothing here is edited by hand.

- `app/` is the app: its pages (`src/com/xifo/servercontrol`), the pictures of its four looks and its notification icon (`res`), and the notice for its fonts.
- `server/` is the phone's side: `setup.template.sh` is the setup script that runs in Termux, and the other files are the helpers it writes onto the phone. `make_setup.py` is his packager, which puts the helpers into the template.

Left out on purpose: his build tools, which name his own signing key, his app icon, the font files (the app uses the kit's own Cinzel and Selawik, under `art-src/fonts`), and the copy of the setup script his packager makes.

## How it gets into the app

[`android/game/xifoserver.py`](../game/xifoserver.py) reads these files when the Android app is built, checks each against the SHA-256 it was reviewed with, and applies a short list of edits. Each edit must match exactly once, so a different XIFO Server stops the build until someone has looked. The top of that file lists what is changed and why. In short:

- the pages open from the Hub page, use the app's own fonts and make room for the system's bars;
- **PLAY ON THIS PHONE** starts the game this app carries in the phone's own world (`android/game/java/com/xifo/servercontrol/PlayHere.java`);
- **Only this phone** is one more way to connect, and a new world starts that way;
- a phone builds released versions unless its owner switches to the newest work.

The app's own setup script is made from `server/setup.template.sh` at build time, the same way `make_setup.py` does it, with those changes. `android/game/tests/test_apply.py` checks that the unchanged result is byte for byte the script XIFO Server 1.16 itself carries.

## Taking a newer XIFO Server

1. Unpack the new source into an empty folder somewhere else and read what changed.
2. Replace the files here with the new ones. Do not copy `tools/` or `app/assets/xifo-phone-setup.sh`: git ignores both here.
3. In `android/game/xifoserver.py` set `VERSION`, `CODE` and `SOURCE_ZIP`, put the new SHA-256 of every file into `FILES`, and set `SCRIPT_AS_SENT` to the SHA-256 of the setup script the new app carries. Set `REVISION` back to 1.
4. Run the tests in [`android/game/tests`](../game/tests): `run_tests.py`, `test_phone_setup.py` and `test_apply.py` with a checkout of XI on Anything. An edit that no longer finds its place says which one.

## The two apps on one phone

XIFO Server's own app and this one can both be installed. They drive the same world in Termux.

- The phone tools this app installs call themselves `CODE * 100 + REVISION` (2301 for XIFO Server 1.16, whose own number is 23), so that this app can tell its tools from his.
- XIFO Server's own app only replaces phone tools that have a lower number than its `versionCode`. Once this app has updated the tools, the standalone app keeps using them. To put the standalone app's own tools back, run its setup script in Termux with `--tools`.
- A world that was set up by the standalone app keeps following the newest work and keeps its way of connecting.

## Fonts and pictures

The fonts' notice is `app/assets/fonts/FONTS-LICENSE.txt` (Cinzel and Selawik, SIL Open Font License 1.1). Three of the four background pictures are the XIFO app's wallpapers and the fourth is the Android app's own backdrop.
