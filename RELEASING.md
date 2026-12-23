# Making a release

Players only get what you publish. Your own changes and the Phoenix updates you pull reach them when you publish a new
version; their launcher then offers it (SYSTEM > Updates, a line on the Play page, and a question when it starts). Test builds (pre-releases)
only reach players who switched on "Get test builds".

## The easy way: the launcher
Commit and push your work (kit and server), rebuild the server if C++ changed (`Rebuild server.bat`), close the game,
then SYSTEM > Team > **Publish update...**. It shows the next version, release notes from your commit messages and anything
not ready yet, and after you confirm it:
1. builds `XI Forever Offline.exe` (`build_release.ps1`, in its own Python environment),
2. makes `dist\xi-forever-offline-server-<v>-win64.zip` (`package_server.py`) and `dist\kit\xi-forever-offline-<v>-win64.zip` (`package_kit.py`), each with a SHA256SUMS.txt,
3. tags both repos `<v>` and pushes the tags and the server's `release` branch,
4. creates both GitHub releases as drafts, uploads the files, then publishes them (using the GitHub sign-in Git keeps on this PC).

## Include the XIFO companion app

For a full release, clear **Test build**. **Include XIFO app** defaults on when the sibling
`xifo-app` checkout exists or `XIFO_APP_DIR` is set. Clear it to publish only the kit and server.
Test builds always leave XIFO alone. Use the source launcher on the developer PC and keep it open until it finishes.

Commit and push app changes to `Hurami89/xifo-app` on `main` and fetch the existing tags first.
The local preview shows the app's own next patch version, Android code and source commit. Check it with
`python launcher_xifo_publish.py` without pushing. An unchanged tree skips the app. For a manual major or minor
bump, use the existing app release process separately and leave this option off.

After confirmation the launcher checks the app checkout, GitHub workflow and previous release before building.
Once both kit and server releases succeed, it rechecks the app and requests one atomic push of the three-file version
commit to app main and the matching tag. If the push fails, inspect both refs. A failure cannot undo a
published kit or server. The launcher fast-forwards the local app branch if it is still clean and unchanged.

Follow [XIFO Release](https://github.com/Hurami89/xifo-app/actions/workflows/release.yml) for the actual result.
The web and PC changes appear when the hub picks up a successful app release, normally on its next ten-minute
check. Android users install the signed APK update. If the tag exists, inspect that run and retry failed jobs
as needed. Never republish the kit to retry XIFO. If the tag is absent, check both remote refs and the original
approved source SHA before using the developer-only app recovery option described by
`python launcher_xifo_publish.py --help`.

## Your team's pull requests: what one needs
**Add to my build** takes every open pull request that is not a draft. A pull request can say what it needs in a section of
its description; the section is shown in the output, and its `Needs:` line is checked:

```
## Merge requirements
- Needs: Hurami89/xi-forever-offline-server#140
- Server rebuild: yes (C++)
- Merge it before the next release: without it ...
```

- `Needs:` names pull requests (`#12` in the same repo, or `owner/repo#12`). When one is neither merged nor part of the
  same run (still a draft, closed), this one is left out, with the reason; the others go in.
- Two that must arrive together (a server half and a launcher half) name each other.
- Every other line is for the person, or the Claude, who merges. Without the section nothing changes.

## By hand
```powershell
cd C:\FFXISOLO
.\build_release.ps1
python package_server.py v0.1.1
python package_kit.py v0.1.1
cd C:\ffxi-local\server
git tag -a v0.1.1 -m "XI: Forever Offline v0.1.1"
git push xiforever HEAD:refs/heads/release
git push xiforever v0.1.1
cd C:\FFXISOLO
git tag -a v0.1.1 -m "XI: Forever Offline v0.1.1"
git push origin v0.1.1
```
Then on GitHub: **Save draft first, upload the files, then Publish** (uploading on an unsaved form makes a separate draft).
Server release: the server zip + `dist\SHA256SUMS.txt` + `dist\files-sha256.json`. Launcher release: `dist\kit\` zip + `dist\kit\SHA256SUMS.txt` + `dist\kit\files-sha256.json`. (The two `files-sha256.json` let players' launchers download only the files that changed; without them a player downloads the whole zip, as before.)

## What players download
`xi-forever-offline-<v>-win64.zip`: unzip anywhere, run `XI Forever Offline.exe`. The first-run setup downloads the
server and everything else.

While the repos are private, players cannot download anything.

## Linux / Steam Deck files (automatic)
Nothing to do on the dev PC: pushing the version tag starts a GitHub workflow in each repo, and each one adds its Linux
files to the same release once the release is published (about 30-60 minutes after the Publish button, see the Actions
tab of each repo):
- kit repo, `.github/workflows/linux-release.yml`: builds the Linux launcher (`build_release.sh`), packs
  `xi-forever-offline-<v>-linux-x64.tar.gz` + `SHA256SUMS-linux.txt` (`package_kit.py --platform linux`), and for a full
  release also `XI-Forever-Offline-Linux.tar.gz` (the fixed one-click link
  `https://github.com/Hurami89/xi-forever-offline/releases/latest/download/XI-Forever-Offline-Linux.tar.gz`).
  It also checks MariaDB's Linux package on Arch Linux (SteamOS) with the launcher's setup code.
- server repo, `.github/workflows/xiforever-linux.yml`: builds the five server programs for Linux, packs
  `xi-forever-offline-server-<v>-linux-x64.tar.gz` + `SHA256SUMS-linux.txt` (`package_server.py --platform linux
  --bundle-libs`), runs it (database, five servers, map server ready) and checks for missing libraries on Arch Linux.
If a workflow fails, its Linux files are missing from that release: Linux players' update check then says the Linux
files aren't there yet, and Windows players are not affected. Run it again by hand: Actions > the workflow > Run workflow
(type the tag).

## Experimental Mac builds

Use **Publish update** as usual. The version tag starts **Apple preview** on GitHub Actions.
The workflow builds the Apple silicon launcher and server from the paired tags and puts the database and the
Homebrew libraries they need inside (`macos_bundle.py`). It then unpacks the finished download on a Mac with Homebrew
moved away and starts the database and all five servers. After these tests pass and the kit release is published, it attaches the two updater packages, a combined player download, its
checksum and finally `SHA256SUMS-macos.txt`. Players with an older Mac preview can then accept the update.
Test releases require **Get test builds**. The [Mac download page](https://xiforever.com/#mac) follows
completed full releases and keeps a working preview available during a build.

If upload fails, rerun the failed job so it can compare and reuse the same artifacts. A different build of
the same version can produce different checksums. The workflow never overwrites files. Set the repository
variable `XIFO_MAC_RELEASES=false` before tagging to pause Mac uploads. Manual and branch runs only produce
Actions artifacts. The iPhone job produces developer materials only. See the [testing guide](README-MACOS.md).
