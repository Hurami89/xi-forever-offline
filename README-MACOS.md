# XI Forever Offline on Apple devices

**Experimental Mac preview.** [Download the player build and see the test plan](https://xiforever.com/#mac). The launcher wizard and the offline server passed startup tests on Apple silicon. We need help testing gameplay, themes, add-ons and Hub travel. Use a separate test world and a disposable character.

| Target | What the preview does | What still needs proof |
|---|---|---|
| Apple silicon Mac with Wine | Runs the regular launcher, local world and database natively. Runs the Windows client, Ashita and xiloader inside a private Wine folder. Uses the existing Hub visit and return flow. | Wine compatibility, every Lua add-on and plugin, gameplay, safe return and updates |
| Apple silicon Mac with XI on Anything | Launches a separately installed native client against the local world. Shares the managed Ashita Lua folders. | Sign-in, game version, controllers, graphics, add-on behavior and performance. Visits still use Wine. |
| Standalone iPhone client | Adapts a specific version of XI on Anything to start with the Hub profile, verify the Hub's login public key and find XIFO Lua files in Documents. Runs the client on the phone. | Compiling and signing, a Hub test account, touch controls, provisioning and returning visitors, and add-on compatibility |

An account paired with the companion app cannot sign into the game. A phone running the native client needs its own supported game installation and an internet connection to play in the Hub. There is no released iPhone app or automatic character handoff in this preview.

## First Mac test

Use an Apple silicon Mac running macOS 15 or newer. Leave existing worlds alone. The download has the server, its database and their libraries in it, and Homebrew is not needed. Use a separate, already updated copy of the player's SquareEnix folder with PlayOnlineViewer and FINAL FANTASY XI. The Mac launcher does not supply the game or Wine.

1. On the [Mac download page](https://xiforever.com/#mac), save the Mac preview archive and its SHA-256 checksum in the same folder. GitHub provides the download without signing in.
2. In Terminal, open that folder and run the first command below. Check for `OK` before continuing with the second one, which unpacks it.

~~~sh
shasum -a 256 -c SHA256SUMS-preview.txt
tar -xzf XI-Forever-Offline-*-macos-arm64-preview.tar.gz
~~~

3. Move the unpacked folder where you want to keep the game. Keep the default server directory in the wizard. The matching server is already inside. The launcher keeps its database under the kit's mariadb directory and runs it with the programs in `lib/mariadb-macos`. A world made with an older preview keeps using Homebrew's MariaDB while that is installed, so don't uninstall it for that world. Set `XIFO_MARIADB_PREFIX` only to test another MariaDB.
4. Choose a client below. In setup select **Copy the game**, start a small world and keep the test account details for native sign-in. Avoid administrator privileges. These builds have no Developer ID notarization. Use a local build from reviewed source if macOS blocks downloaded executables.

### vana-client (no Wine)

Finish setup without Wine. On the Downloads page install **vana-client** and turn it on. PLAY then starts the world and that client, which has its own Apple silicon build. Ashita's plugins and some add-ons don't work in it. If it cannot start, the launcher falls back to Ashita, which needs Wine.

### Wine and Ashita

Use a standalone macOS Wine build capable of running 32-bit Windows applications. Install Rosetta when required by that build. Point `XIFO_WINE` to its absolute wine binary if automatic detection fails. Keep its companion wineserver alongside it. Start **Start XI Forever Offline.command** in Finder or use Terminal from the kit folder.

~~~sh
XIFO_WINE="/absolute/path/to/wine" ./XI-Forever-Offline
~~~

The launcher's first setup prepares `prefix/`, its own registry and the 32-bit Visual C++ runtime. Check `logs/proton-setup.log` and `logs/ashita.log` locally. Redact identifying or login information before sharing logs. Test offline Play, zoning, saving, stopping, relaunching, then **CO-OP → The Hub → Visit** and returning home. Verify that the same test character returns exactly once. The offline world must still start after disconnecting from the internet.

### Native Mac client

Use a local [XI on Anything build](https://github.com/ff-on-anything/xi-on-anything) compatible with the test game files. Set the path to its actual host64 executable each time you start the launcher.

~~~sh
XIFO_HOST64="/absolute/path/to/host64" ./XI-Forever-Offline
~~~

Play starts the local world, then host64 with a separate `Native/USER` folder. Sign in to 127.0.0.1 in the client. Credentials are absent from its command line. Add-ons, resources and add-on settings link to this install's Ashita directories. Its boot scripts stay separate. Use `/addon load NAME` for one add-on at a time. Character-card automatic login, multiple windows and Windows DLL plugins are outside this native path. Unset XIFO_HOST64 for standard Ashita startup. A visit always uses Wine so the existing visitor account, fingerprint and return process remain together.

### Mac add-on test

After a test session under Wine, double-click **Check Ashita Add-ons.command** in the extracted Mac preview. Keep the default Ashita location for this shortcut. Use a disposable character. Check the on-screen feature, restart, and verify its settings before recording a pass. Press Return for anything untested. The checker compares managed files against this build, flags possible problems in the last launch log, asks separately about DLL plugins and saves a timestamped JSON file in **Apple tests**. It excludes the log text. Inspect the report before sharing. A matching file or a successful load alone does not establish working gameplay.

For a custom test install, from the kit folder run the following command with a new output name. Leave out the log option if no log was created.

~~~sh
./XI-Forever-Offline --run "$PWD/dev/apple-tests/wine_addons.py" --artifacts "$PWD/Apple tests" --ashita "/path/to/test/Ashita" --log "$PWD/logs/ashita.log" --record --out results.json
~~~

## XI on Anything and the iPhone

Use the **apple-addon-tests** artifact. It includes the add-on report and a developer ZIP. That ZIP contains Lua sources and project resources for the 21 managed add-ons plus the character-card helper, 22 short test scripts, a manifest with SHA-256 hashes and a source patch. It contains no player credentials, commercial game files, ROMs, signed app or Apple keys. Stock libraries, third-party downloads and external programs are separate.

Use a clean standalone [client checkout at the reviewed revision](https://github.com/ff-on-anything/xi-on-anything/tree/2da86cf81f9ae51a4909f313636a15cd1f41974b). The patch belongs to a dedicated iPhone test build. Keep the Mac client checkout separate. In the standalone client checkout run these commands with the extracted patch path.

~~~sh
git apply --check /path/to/standalone-ios.patch
git apply /path/to/standalone-ios.patch
~~~

Follow the upstream [iPhone device guide](https://github.com/ff-on-anything/xi-on-anything/blob/2da86cf81f9ae51a4909f313636a15cd1f41974b/docs/platforms/ios.md) to build and sign on a Mac with Xcode using your own supported installation. Use a unique development bundle identifier. A computer is required for this build and installation path. Gameplay runs on the phone once installed. The standalone adapter ignores run.args and does not support the embedded launcher.

1. Copy your supported game folder into the standalone app's Documents as described upstream. Put the extracted XIFO folder there too. The expected layout is `Documents/XIFO/ashita/addons/<name>/<name>.lua`. Provide the matching Ashita Lua libraries under `addons/libs` and required resources under `ashita/resources` from your own clean test installation. Do not copy boot files or desktop user settings.
2. Confirm the Hub operator has provided a disposable test character. The profile comes from the matching kit's public worlds.json. The adapter checks the public key for TLS login, data and view. Test an incorrect key first and require failure. If the address or key has changed, confirm the new public profile and rebuild. Never disable verification. Confirm login, touch input, movement, zoning, suspend and resume, reconnect and logout.
3. The Hub normally creates a visitor account when a desktop character arrives. The iOS patch supplies no such account. Before enabling normal player access, implement a phone enrollment or explicit one-time handoff and test lock, disconnect, recovery and return against disposable data. Never send a guest key, a desktop boot file or a character passport to a phone.

### Add-on checks

The [upstream Lua API](https://github.com/ff-on-anything/xi-on-anything/blob/2da86cf81f9ae51a4909f313636a15cd1f41974b/docs/addons.md) is under development. Its Lua host cannot load Windows DLL plugins. Test Windows audio calls, Discord presence, launcher file exchanges, Stinkshell, World Monitor and other local services individually. NVIDIA RTX DLSS 5 is unavailable on Apple GPUs. An equivalent graphics feature would require separate implementation. A successful load alone is insufficient for gameplay parity.

To regenerate the adapter from the kit checkout or run the native harness with a local host64, use Python 3.12. Output paths must be new.

~~~sh
python3 dev/apple-tests/audit_addons.py --json inventory.json --markdown inventory.md
python3 dev/apple-tests/xia.py --client /path/to/reviewed-client --out apple-tests.zip
python3 dev/apple-tests/xia.py --host /path/to/host64 --game "/path/to/FINAL FANTASY XI" --ashita /path/to/test/Ashita --out results.json
~~~

The harness starts a fresh client process for each add-on, with temporary data, no login and no game session. It exercises loading, eight frames and unloading. Confirm each feature in the separate device checklist. Keep the JSON inventory as a baseline and rerun the audit with `--baseline inventory.json` on the next checkout.

## Release behavior

The separate Apple workflow follows the existing v* tags. Mac jobs build the launcher and five server programs, check the Ashita inventory, run a fresh database and map startup test, and assemble the single test download. The iPhone job checks the patch against the reviewed upstream revision and rebuilds the add-on test package. Neither Windows nor Linux waits for Apple. Macs can finish even when iPhone work is pending. A tag starts builds together. Completion times can differ.

Use **System → Updates** to check for a newer build. Each version tag starts the Mac jobs alongside Windows and Linux. Once the Mac checks pass and the kit release is published, the workflow attaches the matching launcher and server, the combined preview and checksums. The updater offers a complete pair from one tag and verifies downloaded files. Turn on **Get test builds** to include prereleases. Back up your test world and confirm that the database, player settings, add-on settings and user files survive. See [RELEASING.md](RELEASING.md) for publishing and recovery.

iOS receives an updated developer kit for the tag. Updating the installed client or its add-ons remains a separate device step. No automatic app distribution, live account changes or remote signing are part of this workflow.

### Offline iPhone development

Each iPhone artifact includes `ios-offline.json`, a verified inventory from the server tag. It records server source hashes, mesh revisions, database import order and save tables that an update must preserve. Module SQL needs individual review. The file is metadata only. Standalone offline play still requires on-device world services, persistent storage, migrations, compiled data, map support, and a local client connection that works in airplane mode. Keep local characters separate from the Hub until recovery and return have been tested.
