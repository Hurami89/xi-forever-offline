# Android TEST builds of XI Forever Offline

The Android app (**XIFO Hub**, `com.xiforever.game`) is built on GitHub by `.github/workflows/android-release.yml`. Nothing is built on a player's PC and nothing needs Android Studio. The tester's guide is [../README.md](../README.md).

| Run | What comes out |
| --- | --- |
| A push to a branch named `android-test-*`, or **Run workflow** | The `android-app` artifact only (14 days) |
| A new `v*` tag | The same artifact. It is attached to that release as **Android TEST** only when `XIFO_ANDROID_RELEASES` is `true` |

The artifact holds `XIFO-Hub-Android-<version>.apk`, the same bytes as `XIFO-Hub-Android.apk`, `XIFO-Hub-Android.json` (source, commit, client revision, game build, size, digest, TEST status) and `SHA256SUMS-Android.txt`. A review build is named `test-<run number>`. A release build carries the tag, and Android's version code is made from it (`v0.5.8` is 5008), so every release installs over the one before and over any test build.

## What the build does

1. Runs the release tools' tests and the app's own tests ([run_tests.py](../game/tests/run_tests.py): the Hub requests over TLS, backup codes against the New 3DS client's source, the game-files download, the add-ons, and a walk through every Hub page with stand-ins for Android). Then downloads Ashita's archive as a phone would and stops if its files are not the ones the app expects ([check_ashita.py](check_ashita.py)).
2. Checks out [XI on Anything](https://github.com/ff-on-anything/xi-on-anything/tree/600c9d85b3e7a5c07e7c5de888d909f205f2ee1c) at the reviewed commit and applies the overlay ([apply.py](../game/apply.py)). The overlay checks every file it changes against that commit and stops on anything else.
3. Compiles all of the app's Java against the real Android classes, and the app's own pages against Android 10's, so a call that only a newer Android has stops the build.
4. Fetches the game's two programs (`FFXiMain.dll`, `FFXi.dll`) from the project's own game-files release ([fetch_game_dlls.py](fetch_game_dlls.py)), checks them against that release's list and against the client's record of the game build, translates them and builds the app with the Android NDK.
5. Signs the APK, looks inside it ([package_android.py](package_android.py): the pages, the add-ons as they were packed, the game, the licenses, a signature, no game data, no keys) and writes the checksums.

The APK carries program code translated from the game's own two programs. That is the same kind of distribution as the game-files release itself. The game's data is never in the APK or in this repository.

## The signing key

Android takes an update only when the same key signed it. Make the project's key once, keep the file and its password somewhere safe outside the repository, and give GitHub a copy as two **repository secrets** (Settings > Secrets and variables > Actions > Secrets):

| Secret | Value |
| --- | --- |
| `XIFO_ANDROID_KEYSTORE_B64` | The key file (PKCS#12, alias `xi`), base64 on one line |
| `XIFO_ANDROID_KEYSTORE_PASS` | Its password |

The build checks the key in its first minute: a key that does not open with the password, or holds no key named `xi`, stops it there. Without the secrets a build is signed with a throwaway key and says so in a warning: it installs, but the next build will not install over it. A tag build with `XIFO_ANDROID_RELEASES` set to `true` stops instead, so an app that players cannot update is never published. If the key is ever lost, players must remove the app and install again. The key never goes into Git: the allow-list in `.gitignore` keeps `*.p12` and every other key file out.

## Repository variables

| Variable | Use |
| --- | --- |
| `XIFO_ANDROID_RELEASES` | `true` attaches the app to each new release. Unset or anything else: artifact only. Leave it off until the app has been tried on a phone. |
| `FOXI_3DS_HOST`, `FOXI_3DS_PIN`, `FOXI_3DS_PORT`, `FOXI_3DS_OLD_HOSTS` | The Hub's handheld door, shared with the New 3DS build ([3ds/release/README.md](../../3ds/release/README.md)). Unset, the app takes the official Hub from the kit's `worlds.json`. When the Hub moves, list its earlier addresses in `FOXI_3DS_OLD_HOSTS`, or phones linked before the move say their profile cannot be read. |

A changed Hub address or key needs a new build. These settings are public. Never put a private key, a player's code or a password in a variable.

## Publishing

The upload job runs only for a new version tag in the official repository, with `XIFO_ANDROID_RELEASES` on. It checks the artifact against its checksums, waits up to 90 minutes for the published release and its `xi-forever-offline-<tag>-win64.zip`, checks the tag's commit, then uploads the two APKs, the checksums and last the manifest. It never creates a release and never replaces a file. If the regular release takes longer, rerun the failed job on the same workflow run within the artifact's 14 days.

## Add-ons

`apply.py` packs XI: Forever Offline's own add-ons from `addons-src` into the app (`ADDONS_ON` start with the game the first time, `ADDONS_OFF` wait for the player), with a list of every file and its SHA-256 (`assets/xifo/addons/index.json`). The app unpacks them into the game's data folder, laid out as Ashita's install is, and starts the game with XI on Anything's add-on host on (`--android-addons 1`). An add-on that needs the launcher or a PC program beside the game does not belong in those lists.

Ashita's own libraries and add-ons are never in the app or in this repository. The app downloads Ashita's archive from `codeload.github.com` at the commit in `ASHITA`, and uses it only when the files it takes (its `addons` and `config` folders and its licenses, without Windows programs) add up to `ASHITA`'s `digest`: one SHA-256 over each file's path and SHA-256, so it does not matter how GitHub packs the archive. An add-on of Ashita's that has the name of one the app packs is not put on the phone: the app's own stays. To move to another Ashita commit:

```bash
python3 android/release/check_ashita.py --print     # after changing "ref": prints the new digest and size
```

Put the printed `digest` and `bytes` into `ASHITA`. Do that only after the add-ons have been tried against that commit's files: with XI on Anything built for a PC, `tools/addons/addon_survey.py` loads each add-on in its add-on test host.

## A newer client or game

- **A newer XI on Anything**: change `REVISION` and the blob ids in `apply.py`, the `ref` in the workflow and the links in the two guides together, then read every hunk the overlay's checks complain about. `test_apply.py`, `test_login_pin.py` and `test_package_flow.py` take the new checkout as their argument. Its add-on host may have changed too: try the add-ons in it again.
- **A newer game**: the app plays exactly one game build (`GAME_BUILD` in `apply.py`), which must be one the pinned client knows (`recomp/meta/builds.json`) and the one the game-files release holds. `fetch_game_dlls.py` stops when they disagree.

## Tests

Every build runs them first. To run them yourself use Linux or WSL, as the build does, with Python 3.10 or later, a JDK (17 or newer), clang and openssl, from the kit's folder:

```bash
python3 -B -m unittest discover -s android/release -p "test_*.py" -v
python3 android/game/tests/run_tests.py
```

With a clean checkout of the pinned client beside the kit:

```bash
python3 android/game/tests/test_apply.py ../xi-on-anything
CC=clang python3 android/game/tests/test_login_pin.py ../xi-on-anything
```

They stand in for the Hub, GitHub and Android. None of them can say that the app works on a phone: only a phone can.

### A look at the pages without a phone

```bash
python3 android/game/tests/run_tests.py --pictures pages
```

writes every page the walk passes into `pages/` as a web page, with `index.html` listing them: open that in a browser. They are drawn from what each page set (sizes, colours, fonts, pictures) on the stand-ins for Android, with the app's own fonts and pictures beside them in `pages/files`. That is a close sketch for a first look and for review, not the phone's own picture: a phone's bars, keyboard and lettering for what the app's fonts lack are not in it. How the pages look is in one place, `android/game/java/com/xiforever/game/Look.java` (colours, shapes, fonts, pictures); `apply.py` lists the files it needs (`LOOK`), and the build stops when the APK lacks one.
