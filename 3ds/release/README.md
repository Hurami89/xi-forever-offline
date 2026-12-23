# 3DS TEST downloads for XI Forever Offline and XIFO

These are hardware previews for New Nintendo 3DS and New Nintendo 2DS XL. Each project builds its own 3DS download when it ships a new version. Updating the SD card is a separate step.

| Project | Regular release | Download one ZIP per project | Homebrew Launcher entry |
| --- | --- | --- | --- |
| Hub client | [XI Forever Offline](https://github.com/Hurami89/xi-forever-offline/releases) | `XIFO-Hub-3DS-vX.Y.Z.zip` or `XIFO-Hub-3DS.zip` | `3ds/XIFO-Hub/XIFO-Hub.3dsx` |
| Companion | [XIFO app](https://github.com/Hurami89/xifo-app/releases) | `XIFO-3DS-vX.Y.Z.zip` or `XIFO-3DS.zip` | `3ds/XIFO/XIFO.3dsx` |

Each fixed name gives you the same bytes as the versioned file on that release. Look for **New 3DS TEST** in the release assets. If a new release has no 3DS download yet, wait for its 3DS build or check the workflow log. Existing releases do not gain downloads retroactively.

## Install or update

Close both programs and back up your homebrew SD card. Extract the selected ZIP on your computer. Merge its `3ds` folder into the SD root, preserving other files, settings and journals. Safely eject the card. Open each app separately from Homebrew Launcher.

**Hub client** opens an offline controls tour without data packs. Hold Y during launch to revisit the tour. Online registration, play, visiting, orders and Gambits require a compatible Hub service. Wait for the operator to enable it before attempting live play. This preview includes no game data or local world.

Use the [reviewed Windows data builder](https://github.com/hasanzainul10/xi-on-3dswitch/blob/7ab333dee0f0237de29c8ef7bb45353bb48e1b91/tools/setup_3ds.py) on your own game installation. Prepare the main set with zone packs in a separate folder with offline mode off. Keep the Hub executable and merge the prepared data into `3ds/xizone` and `3ds/xinet`. Preserve existing credentials and player files. A data format change may require fresh packs.

**Companion** runs Weather, Guide, Fishing and Ventures without game packs. Fishing and Ventures are local practice with SD journals. They award no live items or XP. Pairing needs a compatible Armory service. Keep pairing codes and roster snapshots private.

### Optional PC tools

From the XI Forever Offline launcher source checkout, use Python 3.10 or later and replace `E:/` with the absolute path to your mounted SD root. The `3ds` directory must exist. The first command checks five Hub startup files by size only. It cannot verify their contents or every zone.

```powershell
python 3ds/release/check_sd.py --sd E:/
python 3ds/release/refresh_sd.py --sd E:/ --check
python 3ds/release/refresh_sd.py --sd E:/
```

The second command downloads and checks both updates without writing. The third installs each checked executable independently, keeps its replaced copy as `.previous` and restores that copy if readback fails. It leaves the rest of the archive alone. Add `--only game` or `--only companion` to choose one. Each uses its own latest stable parent release, which can replace a branch build. Both 3DS programs remain TEST previews even on a stable parent release.

## For maintainers

Use each project's existing release process. Include `.github/workflows/3ds-release.yml` and `3ds/release/` in each repository, plus `3ds/game/` in the launcher or `3ds/companion/` in XIFO. Keep generated builds, local configuration, player data and all credentials out of Git. Shipping client code does not deploy the Hub service or migrate a database.

- **Launcher** uses **Publish update** as usual. The pushed launcher tag starts the 3DS build alongside Linux and Mac. The publisher creates the Windows release as a draft and uploads the kit before publishing it. The 3DS job waits for the published tag and `xi-forever-offline-<tag>-win64.zip`. A launcher prerelease receives its own TEST assets.
- **XIFO** uses the same `vX.Y.Z` tag as Android, desktop and web. Keep `app.json`, `package.json` and the lockfile in sync. The regular Release workflow publishes after all three builds. The 3DS job waits for `XIFO-<version>.apk` on that release. It starts from the tag push because [events from the regular workflow token do not normally start new workflows](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow).
- **Review builds** run on pushes to `codex/3ds-*` branches and from **Run workflow** once the workflow exists on the default branch. Both paths produce an `sd-kit` Actions artifact only, including manual runs on a tag. Extract the artifact, then use one of the two equivalent ZIPs inside. Test on hardware before relying on a new build.

### Repository variables

Defaults support the public TEST builds. Use **Settings > Secrets and variables > Actions > Variables** for overrides. These client settings are public. Never supply private keys, player codes or passwords.

| Variable | Scope and default |
| --- | --- |
| `XIFO_3DS_RELEASES` | In either repo, set `false` before tagging to pause release uploads. Builds continue. Leave unset or set `true` for automatic TEST attachments. |
| `FOXI_3DS_HOST` and `FOXI_3DS_PIN` | Launcher only. Defaults use the public test Hub IPv4 address and its pinned HTTPS key. Override both together. The pin is `SHA256:` followed by the unpadded base64 SPKI digest. |
| `FOXI_3DS_OLD_HOSTS` | Launcher only. Earlier IPv4 addresses of the same Hub, separated by spaces. Set it when the Hub moves, or every system linked before the move is locked out. |
| `FOXI_3DS_PORT` | Launcher HTTPS service port, default `54100`. |
| `FOXI_3DS_CLIENT` | Launcher login protocol version, default `30261204_0`. |
| `FOXI_3DS_SDK` | Either repo. Use a reviewed `devkitpro/devkitarm@sha256:…` digest. The default digest is pinned in the workflow. |

A changed Hub address or public key requires a new build. A missing half of an address and pin override or malformed value stops the launcher build. The version tag sets `FOXI_3DS_VERSION` for releases.

### Build and recovery

The read-only build runs host tests, then compiles in a devkitARM container with networking disabled. The game applies the overlay to a [pinned upstream checkout](https://github.com/hasanzainul10/xi-on-3dswitch/tree/7ab333dee0f0237de29c8ef7bb45353bb48e1b91) and builds the online zone target with two shaders and no packs. Update the workflow pin, overlay revision, source hashes, packager and tests together when reviewing a new upstream. The companion imports the tagged app checkout and compares its weather and fishing rules to the TypeScript engines. Its camp list is a reviewed snapshot. New desktop features need native implementation.

Only a new version-tag push in the corresponding official repository can run the upload job. It verifies the artifact and manifest, waits up to 90 minutes for the matching release and primary asset, then checks the tag commit. It accepts annotated and lightweight tags. It uploads the two ZIPs, `SHA256SUMS-3DS.txt` and finally the discovery manifest (`XIFO-Hub-3DS.json` or `XIFO-3DS.json`). The manifest records the source, commit, SD path, sizes, digests and TEST status.

The job never creates a release or replaces an existing asset. If the regular build takes longer, rerun the failed upload job on the original tag workflow during artifact retention (14 days). A retry verifies existing files before resuming. A changed tag, conflicting file, incomplete upload or locked release stops attachment. Investigate the conflict before issuing a corrected version. Keep the regular release editable after publication for this workflow.

From either source checkout, run `python -B -m unittest discover -s 3ds/release -p "test_*.py" -v` for offline packaging and release simulations. The launcher checkout also tests SD checks and rollback. These tests simulate GitHub and cannot certify hardware or service readiness.
