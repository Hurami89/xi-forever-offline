"""Updates for players: is there a newer XI: Forever Offline, and install it (no GUI code here).

The kit (launcher, scripts, addons) and the server are released separately on GitHub. Installing a kit update unpacks
the player zip over the kit folder (only files that come in the zip are replaced, so config.json, rates.json, your squad
mates and every other personal file stay). Installing a server update first saves the database, then unpacks the server
zip over the server folder (settings/network.lua and the files the launcher writes are not in it), and then updates the
database the way the server's own tools/dbtool.py does: the game-data tables are imported again, the player tables
(accounts, characters, linkshells, auction house...) never are, and the migrations in tools/migrations run.
"""
import datetime
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import struct
import sys
import time
import zipfile
import zlib
from contextlib import contextmanager

KIT_REPO = "Hurami89/xi-forever-offline"
SERVER_REPO = "Hurami89/xi-forever-offline-server"
# XIFO_TEST_PLATFORM=windows: the stand-in tests check the Windows paths on a Linux machine
IS_WINDOWS = os.name == "nt" or os.environ.get("XIFO_TEST_PLATFORM") == "windows"
NO_WINDOW = 0x08000000 if IS_WINDOWS else 0
# each system takes its own files from the same release
KIT_ASSET = r"^xi-forever-offline-v.+-win64\.zip$" if IS_WINDOWS else r"^xi-forever-offline-v.+-linux-x64\.tar\.gz$"
SERVER_ASSET = (r"^xi-forever-offline-server-v.+-win64\.zip$" if IS_WINDOWS
                else r"^xi-forever-offline-server-v.+-linux-x64\.tar\.gz$")
IS_MAC = sys.platform == "darwin"
if IS_MAC:
    import launcher_macos
    KIT_ASSET, SERVER_ASSET = launcher_macos.KIT, launcher_macos.SERVER

# from the server's tools/dbtool.py (player_data); read again from the server folder when it is there
PLAYER_DATA = ("account_ip_record accounts accounts_banned accounts_files accounts_friends accounts_messages accounts_pol accounts_profile "
               "accounts_totp auction_house_items auction_house audit_bazaar audit_chat audit_craft audit_dbox audit_gm audit_trade audit_vendor "
               "char_blacklist char_chocobos char_effects char_equip char_equip_saved char_exp char_fishing_contest_history char_flags "
               "char_history char_inventory char_jobs char_job_points char_look char_merit char_monstrosity char_pet char_points "
               "char_profile char_skills char_spells char_stats char_storage char_style char_unlocks char_vars char_world_passes chars "
               "chars_pol chocobo_race_quills chocobo_race_results conflict_entries conflict_instances conquest_system delivery_box "
               "fishing_contest fishing_contest_entries help_desk "
               "ip_exceptions linkshell_concierge linkshells server_variables unity_system").split()


def version_key(tag):
    """v0.1.10 -> (0, 1, 10) so versions sort as numbers."""
    return tuple(int(x) for x in re.findall(r"\d+", str(tag or ""))) or (0,)


def installed_version(folder):
    """The version in VERSION.txt (written into both release zips), or None (a self-built copy)."""
    try:
        with open(os.path.join(folder, "VERSION.txt"), encoding="utf-8") as handle:
            found = re.search(r"\bv\d[\w.\-]*", handle.readline())
        return found.group(0) if found else None
    except OSError:
        return None


def newest_release(repo, test_builds, fetch, pattern=None, below=None):
    """The newest published release (pre-releases only when test_builds), or None. With `pattern` (this platform's
    download), the newest release that has that download: (2026-12-03, jaedrix, Dexee, Zariyah) v0.4.9 shipped with
    no Linux files, and Linux players on older versions were told "no download yet" instead of getting v0.4.8. When no
    release has it, the newest one is returned as before (so the message still says why). below: only older ones than
    this version."""
    import launcher_thirdparty as tp
    releases = json.loads(fetch(tp.API + repo + "/releases?per_page=30"))
    usable = [r for r in releases if not r.get("draft") and (test_builds or not r.get("prerelease"))]
    if below:
        usable = [r for r in usable if version_key(r.get("tag_name")) < version_key(below)]
    usable.sort(key=lambda r: version_key(r.get("tag_name")), reverse=True)
    if pattern:
        having = [r for r in usable if any(re.search(pattern, a.get("name", "")) for a in r.get("assets", []) or [])]
        if having:
            return having[0]
    return usable[0] if usable else None


BUILD_HOURS = 6


def _still_building(top, release, now=None):
    """The version of `top` when its files for this system are not up yet but soon will be: it is newer than `release` (the
    newest one that has them) and came out less than BUILD_HOURS ago. Else None (its build failed: nobody waits for it)."""
    if not top or (release and version_key(top.get("tag_name")) <= version_key(release.get("tag_name"))):
        return None
    try:
        out = datetime.datetime.fromisoformat(str(top.get("published_at")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None
    return top.get("tag_name") if (time.time() if now is None else now) - out < BUILD_HOURS * 3600 else None


def check(kit, server, test_builds, fetch):
    """{"kit": {...}, "server": {...}} each with installed, newest (tag), notes, release, and newer (bool); on Linux also
    coming: a version that is out, but whose Linux files are still being built."""
    out = {}
    # (2026-12-27) The Linux launcher of v0.5.9 was up half an hour before the Linux server. The Hub took the launcher
    # alone, did not start with it and took it back. A version whose other half is still being built is not offered yet.
    coming = {}
    if not IS_MAC and not IS_WINDOWS:
        pages, asked = {}, fetch

        def fetch(url, *args, **kwargs):                    # (each list is asked for once)
            if "/releases?" not in url:
                return asked(url, *args, **kwargs)
            if url not in pages:
                pages[url] = asked(url, *args, **kwargs)
            return pages[url]

        for key, repo, pattern in (("kit", KIT_REPO, KIT_ASSET), ("server", SERVER_REPO, SERVER_ASSET)):
            if key == "kit" or server:
                coming[key] = _still_building(newest_release(repo, test_builds, fetch),
                                              newest_release(repo, test_builds, fetch, pattern))
    if IS_MAC:
        import launcher_thirdparty as tp
        releases = json.loads(fetch(tp.API + KIT_REPO + "/releases?per_page=30"))
        pair = launcher_macos.paired_release(releases, test_builds,
                                           [installed_version(p) for p in (kit, server) if p])
    for key, repo, folder in (("kit", KIT_REPO, kit), ("server", SERVER_REPO, server)):
        have = installed_version(folder) if folder else None
        release = pair if IS_MAC else newest_release(repo, test_builds, fetch, KIT_ASSET if key == "kit" else SERVER_ASSET)
        other = coming.get("server" if key == "kit" else "kit")
        if other and release and version_key(release.get("tag_name")) >= version_key(other):
            release = newest_release(repo, test_builds, fetch, KIT_ASSET if key == "kit" else SERVER_ASSET, below=other)
        tag = release.get("tag_name") if release else None
        # (2026-11-23, Ryan: "Launcher: you have ?" after an update stopped halfway, and Update now did nothing) a players'
        # launcher (the built program) with no VERSION.txt is a copy that lost it: the newest one is offered. A copy
        # run from the source (a developer's) still never updates itself.
        lost = key == "kit" and have is None and getattr(sys, "frozen", False) and bool(folder)
        out[key] = {"installed": have, "newest": tag, "notes": (release or {}).get("body", ""), "release": release,
                    "newer": bool(tag and ((have and version_key(tag) > version_key(have)) or lost)),
                    "size": asset_size(release, KIT_ASSET if key == "kit" else SERVER_ASSET),
                    "coming": coming.get(key) or other}
    return out


def asset_size(release, pattern):
    """(2026-11-24, Jaymz: "show the total download size, I have slow internet") the size in bytes of the file an
    update would download, or 0 when the release doesn't say."""
    for asset in (release or {}).get("assets", []) or []:
        if re.search(pattern, asset.get("name", "")):
            try:
                return int(asset.get("size") or 0)
            except (TypeError, ValueError):
                return 0
    return 0


def download_size(info):
    """The total download of the parts that are newer, in bytes."""
    return sum(int(info[k].get("size") or 0) for k in ("kit", "server") if info.get(k, {}).get("newer"))


def size_text(size):
    """'about 410 MB' / 'about 1.2 GB' / '' when unknown."""
    if not size:
        return ""
    mb = size / (1024 * 1024)
    return f"about {mb / 1024:.1f} GB" if mb >= 1024 else f"about {max(1, round(mb))} MB"


def prune_db_backups(kit, keep=3, log=print):
    """(2026-11-24, the user: "are the players' old data being deleted, I don't want them clogged up") every server update
    saves the whole database first (backups/db-before-<version>-<time>.sql, tens of MB each), and they only ever piled
    up. The newest `keep` are kept (enough to go back an update or two); older ones go. Returns the bytes freed."""
    folder = os.path.join(kit, "backups")
    try:
        names = [n for n in os.listdir(folder) if n.startswith("db-before-v") and n.endswith(".sql")]
    except OSError:
        return 0
    paths = sorted((os.path.join(folder, n) for n in names), key=os.path.getmtime, reverse=True)
    freed = 0
    for path in paths[keep:]:
        try:
            size = os.path.getsize(path)
            os.remove(path)
            freed += size
        except OSError:
            pass
    if freed:
        log(f"Removed older database copies from earlier updates ({freed // (1024 * 1024)} MB); the newest {keep} are kept.")
    return freed


def _download(release, pattern, kit, fetch, log, what, progress=None):
    """Report (bytes received, release size or 0) per attempt, then (None, None) when ready to install."""
    assets = {a["name"]: a["browser_download_url"] for a in release.get("assets", [])}
    names = [n for n in assets if re.search(pattern, n)]
    if IS_MAC:
        if not launcher_macos.complete(release):
            raise RuntimeError("The matched Mac launcher and server downloads are not ready.")
        names = [n for n in names if n in launcher_macos.names(release["tag_name"])]
    if not names:
        raise RuntimeError(f"The {what} release {release.get('tag_name')} has no download" +
                           ("." if IS_WINDOWS else " for Linux yet (the Linux files are added a while after the "
                                                    "release: try again later)."))
    name = names[0]
    log(f"Downloading {name}...")
    total = max(0, asset_size(release, "^" + re.escape(name) + "$")) if progress is not None else 0

    def report(received):
        if progress is not None:
            try:
                progress(received, total if received is not None else None)
            except Exception:
                pass  # Display errors must not interrupt an update.

    report(0)
    wanted = None
    sums_name = "SHA256SUMS.txt" if IS_WINDOWS else "SHA256SUMS-linux.txt"
    if IS_MAC:
        sums = fetch(assets[launcher_macos.SUMS]).decode("utf-8", "replace")
        wanted = launcher_macos.checksum(sums, name)
    elif sums_name in assets:
        sums = fetch(assets[sums_name]).decode("utf-8", "replace")
        wanted = next((line.split()[0].lower() for line in sums.splitlines() if line.strip().endswith(name)), None)
    folder = os.path.join(kit, "downloads", "updates")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    import launcher_thirdparty as tp
    if fetch is tp._get:                  # the real thing: a release zip is hundreds of MB, so it goes straight to disk
        options = {"progress": report} if progress is not None else {}
        # (2026-11-30, Unleashable: "HTTP Error 410: jwt:expired" twice, the third try worked) GitHub hands out a signed
        # link that lasts a few minutes; when something holds the download up (a virus scanner, a slow start), the
        # link has expired. Each try asks GitHub for a fresh one.
        for attempt in range(1, DOWNLOAD_TRIES + 1):
            try:
                if attempt > 1:
                    report(0)
                tp.stream_to_file(assets[name], path, wanted, timeout=3600,
                                  mismatch=f"{name} does not match its published checksum: nothing was changed.", **options)
                break
            except Exception as problem:
                if attempt == DOWNLOAD_TRIES or not _worth_retrying(problem):
                    raise
                log(f"The download stopped ({problem}); trying again ({attempt + 1} of {DOWNLOAD_TRIES})...")
                time.sleep(3)
    else:                                 # a stand-in fetch (the tests) hands over the bytes
        data = fetch(assets[name], timeout=3600)
        if progress is not None:
            report(len(data))
        if wanted and hashlib.sha256(data).hexdigest() != wanted:
            raise RuntimeError(f"{name} does not match its published checksum: nothing was changed.")
        with open(path, "wb") as handle:
            handle.write(data)
    prune_updates(kit, keep=(path,), log=log)
    report(None)
    return path


DOWNLOAD_TRIES = 3


def _worth_retrying(problem):
    """A dropped or expired download (worth a fresh try), not a checksum mismatch or a missing file."""
    import urllib.error
    if isinstance(problem, urllib.error.HTTPError):
        return problem.code in (408, 410, 429, 500, 502, 503, 504)
    return isinstance(problem, (urllib.error.URLError, TimeoutError, ConnectionError, OSError)) and \
        not isinstance(problem, FileNotFoundError)


def prune_updates(kit, keep=(), log=print):
    """(2026-11-21, Yumainai) downloads/updates only ever grew: every release zip stayed. An update is unpacked straight
    after its download and never read again, so only the newest launcher and the newest server download are kept
    (plus anything in `keep`). Returns the bytes freed."""
    folder = os.path.join(kit, "downloads", "updates")
    if not os.path.isdir(folder):
        return 0
    files = [os.path.join(folder, n) for n in os.listdir(folder)]
    for staged in [f for f in files if os.path.isdir(f) and os.path.basename(f).startswith("changed-")]:
        if os.path.normcase(os.path.abspath(staged)) not in {os.path.normcase(os.path.abspath(k)) for k in keep}:
            shutil.rmtree(staged, ignore_errors=True)  # (2026-12-19) an update of changed files stopped halfway
    files = [f for f in files if os.path.isfile(f)]
    keep = {os.path.normcase(os.path.abspath(k)) for k in keep}
    newest = {}
    for f in sorted(files, key=os.path.getmtime, reverse=True):
        kind = "server" if "-server-" in os.path.basename(f).lower() else "launcher"
        newest.setdefault(kind, f)
    keep |= {os.path.normcase(os.path.abspath(f)) for f in newest.values()}
    freed = 0
    for f in files:
        if os.path.normcase(os.path.abspath(f)) in keep:
            continue
        try:
            size = os.path.getsize(f)
            os.remove(f)
            freed += size
        except OSError:
            pass
    if freed:
        log(f"Removed old update downloads ({freed // (1024 * 1024)} MB).")
    return freed


def drop_whole_downloads(kit, kind, log=print):
    """(2026-12-19, review) After an update that came as changed files, the whole release download of that kind
    ("server" or "launcher") an earlier update left in downloads/updates is never read again: it goes. Returns the bytes
    freed."""
    folder = os.path.join(kit, "downloads", "updates")
    freed = 0
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    for name in names:
        path = os.path.join(folder, name)
        low = name.lower()
        if not os.path.isfile(path) or not low.endswith((".zip", ".tar.gz")):
            continue
        if ("-server-" in low) != (kind == "server"):
            continue
        try:
            size = os.path.getsize(path)
            os.remove(path)
            freed += size
        except OSError:
            pass
    if freed:
        log(f"Removed an old {kind} update download ({freed // (1024 * 1024)} MB); only the changed files were needed.")
    return freed


@contextmanager
def _defer_version():
    """An interrupted update must remain available in Update, including after a failed migration.
    Keep the release's exact VERSION.txt beside the installed one until all required work succeeds."""
    pending = []
    try:
        yield pending
        if pending:
            target = pending[0]
            if IS_WINDOWS:
                _into_place(target + ".part", target)
            else:
                os.replace(target + ".part", target)
    finally:
        if pending:
            try:
                os.remove(pending[0] + ".part")
            except OSError:
                pass


def _unpack_tar(tar_path, dest, keep=(), log=print, pending=None):
    """Linux: the .tar.gz's single top folder over dest. Each file is written beside its target and renamed into place,
    so even the running launcher can be replaced; programs keep their run permission."""
    import tarfile
    count = 0
    with tarfile.open(tar_path, "r:*") as archive:
        for member in archive:
            if not member.isfile():
                continue
            head, _, rest = member.name.partition("/")
            if not rest:
                continue
            parts = rest.split("/")
            if ".." in parts or rest.startswith("/"):
                raise RuntimeError("refusing a path outside the folder: " + member.name)
            if rest in keep:
                continue
            target = os.path.join(dest, *parts)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with archive.extractfile(member) as src, open(target + ".part", "wb") as out:
                shutil.copyfileobj(src, out)
            os.chmod(target + ".part", 0o755 if member.mode & 0o111 else 0o644)
            if rest == "VERSION.txt" and pending is not None:
                pending.append(target)
            else:
                os.replace(target + ".part", target)
            count += 1
    log(f"{count} files updated.")
    return count


SOUNDS = (".mp3", ".wav", ".ogg")                 # a song the launcher (or a second launcher window) may be playing
REPLACE_TRIES, REPLACE_WAIT = 10, 0.3             # a file held for a moment (a virus scanner, a song just stopped)


def _same(path, info):
    """True when the file on disk already is what the zip holds (size and checksum): nothing to write."""
    try:
        if os.path.getsize(path) != info.file_size:
            return False
        crc = 0
        with open(path, "rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                crc = zlib.crc32(block, crc)
        return (crc & 0xFFFFFFFF) == info.CRC
    except OSError:
        return False


def _into_place(part, target, sleep=time.sleep):
    """Renames the finished .part over its target. Windows refuses while another program has the target open (Hasuko,
    2026-11-22: "Access is denied ... xifo_theme...mp3": the launcher itself was playing that song), or for a moment
    while a virus scanner reads the new file: tried a few times. Returns False for a sound file that stays held (the
    old one is kept, the rest of the update goes on); anything else that stays held stops the update, saying why."""
    for attempt in range(REPLACE_TRIES):
        try:
            os.replace(part, target)
            return True
        except PermissionError:
            if attempt + 1 < REPLACE_TRIES:
                sleep(REPLACE_WAIT)
    try:
        os.remove(part)
    except OSError:
        pass
    if target.lower().endswith(SOUNDS):
        return False
    raise RuntimeError(f"Windows would not let the update replace {target}: another program has it open "
                       "(a second launcher window, the game, an editor). Close it and press Update again.")


def _running_aside(target, running_exe):
    """The running launcher is renamed out of the way before its file is replaced (Windows lets a running program be
    renamed, not replaced)."""
    if running_exe and os.path.normcase(os.path.abspath(target)) == os.path.normcase(os.path.abspath(running_exe)):
        old = target[:-4] + ".old.exe"
        if os.path.exists(old):
            try:
                os.remove(old)
            except OSError:               # still running (an old launcher or one of its helpers): move it aside
                os.replace(old, target[:-4] + f".old-{int(time.time())}.exe")
        os.replace(target, old)
        return old


def _place_ready(rest, target, running_exe, pending):
    """Move a running Windows launcher only after its replacement has been fully written and checked."""
    if rest == "VERSION.txt" and pending is not None:
        pending.append(target)
        return True
    old = _running_aside(target, running_exe)
    try:
        return _into_place(target + ".part", target)
    except BaseException:
        if old and not os.path.exists(target):
            try:
                os.replace(old, target)
            except OSError as problem:
                raise RuntimeError(f"Could not restore the launcher. Your previous copy is at {old}.") from problem
        raise


def _unpack(zip_path, dest, keep=(), log=print, running_exe=None, pending=None):
    """Unpacks the zip's single top folder over dest. A file in keep is never replaced. The running exe is renamed
    out of the way first (Windows lets a running program be renamed, not replaced). A file that already is what the
    zip holds is left alone, so a file some program has open only matters when it really changed."""
    if not zip_path.lower().endswith(".zip"):
        return _unpack_tar(zip_path, dest, keep=keep, log=log, pending=pending)
    count, same, held = 0, 0, []
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            head, _, rest = info.filename.partition("/")
            if not rest or info.is_dir():
                continue
            parts = rest.split("/")
            if ".." in parts or ":" in rest:
                raise RuntimeError("refusing a path outside the folder: " + info.filename)
            if rest in keep:
                continue
            target = os.path.join(dest, *parts)
            if _same(target, info):
                same += 1
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with archive.open(info) as src, open(target + ".part", "wb") as out:
                shutil.copyfileobj(src, out)
            if _place_ready(rest, target, running_exe, pending):
                count += 1
            else:
                held.append(rest)
    log(f"{count} files updated" + (f", {same} already up to date." if same else "."))
    for rest in held:
        log(f"Left as it was (it is being played; it is replaced at the next update): {rest}")
    return count


# ----- only the files that changed (2026-12-19) -----
# The two release zips are about 1 GB together (the server's navigation meshes, the launcher's songs and art), and most
# of it is the same from one version to the next: v0.5.0 to v0.5.1 changed 190 of about 27,000 files, 40 MB. A zip keeps
# its list of files (name, size, checksum, place) at its end. That list is read with a ranged download, compared with
# the files here, and only the changed files are downloaded, each from its own place in the same zip on GitHub. Each is
# checked against the release's files-sha256.json (the SHA-256 of every file in the zip, written by package_kit.py and
# package_server.py), so nothing is taken on a weaker check than the whole zip's SHA256SUMS.txt. Everything is staged
# first; anything that does not work (a release without that list, a site that does not send parts of a file, most of
# the files changed, a failed or wrong download) falls back to the whole zip before a single file was changed.
FILE_SUMS = "files-sha256.json"
CHANGED_MAX_SHARE = 0.6                  # beyond this share of the zip: the whole zip in one go
RANGE_GAP = 1 << 20                      # changed files closer than this in the zip come in one request
RANGE_MAX = 64 << 20                     # and no request asks for more than this (plus one file)
TAIL = 65536 + 22                        # the zip's end record, with room for a comment


class _NoRanges(RuntimeError):
    """The download site sends the whole file, not the part asked for."""


class _Remote:
    """Parts of one release download. `opener(start, end)` (the tests) hands over bytes [start, end) itself."""

    def __init__(self, url, opener=None):
        self.url, self.signed, self.opener = url, None, opener
        self.requests = self.received = 0

    def get(self, start, end):
        data = self.opener(start, end) if self.opener else self._http(start, end)
        self.requests += 1
        self.received += len(data)
        if len(data) != end - start:
            raise RuntimeError(f"a part of the download came short ({len(data)} of {end - start} bytes)")
        return data

    def _http(self, start, end):
        import launcher_thirdparty as tp
        for attempt in range(1, DOWNLOAD_TRIES + 2):
            used = self.signed
            try:
                with tp._open_url(used or self.url, 300, {"Range": f"bytes={start}-{end - 1}"}) as response:
                    if getattr(response, "status", None) != 206:
                        raise _NoRanges("the download site sends whole files only")
                    self.signed = response.geturl()   # GitHub's signed link: reused while it lasts (a few minutes)
                    return response.read()
            except _NoRanges:
                raise
            except Exception as problem:
                import http.client
                self.signed = None
                if used:
                    continue                          # an expired signed link: GitHub hands out a fresh one
                dropped = isinstance(problem, http.client.HTTPException)   # (a connection cut in the middle of an answer)
                if attempt > DOWNLOAD_TRIES or not (dropped or _worth_retrying(problem)):
                    raise
                time.sleep(2)
        raise RuntimeError("the download kept stopping")


class _Pieces(io.RawIOBase):
    """The few parts of a remote zip that zipfile reads to list it (its end record and its list of files)."""

    def __init__(self, size, pieces):
        self.size, self.pieces, self.pos = size, pieces, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = offset if whence == 0 else self.pos + offset if whence == 1 else self.size + offset
        return self.pos

    def readinto(self, buffer):
        done = 0
        while done < len(buffer) and self.pos < self.size:
            for start, data in self.pieces:
                if start <= self.pos < start + len(data):
                    n = min(len(buffer) - done, start + len(data) - self.pos)
                    buffer[done:done + n] = data[self.pos - start:self.pos - start + n]
                    self.pos += n
                    done += n
                    break
            else:
                if done:
                    break
                raise RuntimeError("the zip's list of files is not where its end record says")
        return done


def _remote_index(remote, size):
    """(the zip's list of files, where that list starts) of a remote zip, read with one or two ranged downloads."""
    tail_start = max(0, size - TAIL)
    tail = remote.get(tail_start, size)
    at = tail.rfind(b"PK\x05\x06")
    if at < 0 or at + 22 > len(tail):
        raise RuntimeError("no zip end record")
    entries, cd_size, cd_start = struct.unpack_from("<HII", tail, at + 10)
    if entries == 0xFFFF or cd_size == 0xFFFFFFFF or cd_start == 0xFFFFFFFF:
        raise RuntimeError("a zip too large for this (ZIP64)")
    pieces = [(tail_start, tail)]
    if cd_start < tail_start:
        pieces.insert(0, (cd_start, remote.get(cd_start, tail_start)))
    return zipfile.ZipFile(_Pieces(size, pieces)), cd_start


def _groups(infos, end_of_data):
    """[start, end, infos] of the requests for `infos`: files close together in the zip come in one request."""
    groups = []
    for info in sorted(infos, key=lambda i: i.header_offset):
        start = info.header_offset
        end = min(end_of_data, start + 30 + 1024 + len(info.filename.encode("utf-8")) + info.compress_size)
        if groups and start - groups[-1][1] <= RANGE_GAP and end - groups[-1][0] <= RANGE_MAX:
            groups[-1][1] = max(groups[-1][1], end)
            groups[-1][2].append(info)
        else:
            groups.append([start, end, [info]])
    return groups


def _remote_files(remote, infos, end_of_data):
    """(info, the file's bytes) for each of `infos`. Each file's size and CRC are checked here; the SHA-256 by the
    caller."""
    for start, end, members in _groups(infos, end_of_data):
        data = remote.get(start, end)
        for info in members:
            at = info.header_offset - start
            if data[at:at + 4] != b"PK\x03\x04":
                raise RuntimeError(f"{info.filename} is not where the zip's list says")
            name_len, extra_len = struct.unpack_from("<HH", data, at + 26)
            first = at + 30 + name_len + extra_len
            last = first + info.compress_size
            if last > len(data):                  # a longer local header than allowed for: the rest of the file
                data += remote.get(start + len(data), start + last)
            packed = data[first:last]
            if info.compress_type == zipfile.ZIP_STORED:
                content = packed
            elif info.compress_type == zipfile.ZIP_DEFLATED:
                unpacker = zlib.decompressobj(-15)
                content = unpacker.decompress(packed) + unpacker.flush()
            else:
                raise RuntimeError(f"{info.filename} is packed in a way this does not read")
            if len(content) != info.file_size or (zlib.crc32(content) & 0xFFFFFFFF) != info.CRC:
                raise RuntimeError(f"{info.filename} did not arrive as the zip lists it")
            yield info, content


class _Staged:
    """The changed files of an update, downloaded and checked, waiting in downloads/updates/changed-<version>."""

    def __init__(self, folder, files, names, same):
        self.folder, self.files, self.names, self.same = folder, files, names, same

    def place(self, dest, log=print, running_exe=None, pending=None):
        """Puts the files into dest the way _unpack does (a song being played is left for the next update)."""
        count, held = 0, []
        try:
            for rest, staged in self.files:
                target = os.path.join(dest, *rest.split("/"))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                try:
                    os.replace(staged, target + ".part")   # the same drive: no second copy on disk
                except OSError:
                    shutil.copyfile(staged, target + ".part")
                if _place_ready(rest, target, running_exe, pending):
                    count += 1
                else:
                    held.append(rest)
        finally:
            self.discard()
        log(f"{count} files updated" + (f", {self.same} already up to date." if self.same else "."))
        for rest in held:
            log(f"Left as it was (it is being played; it is replaced at the next update): {rest}")
        return count

    def discard(self):
        shutil.rmtree(self.folder, ignore_errors=True)


def _stage_changed(release, pattern, kit, dest, fetch, keep=(), log=print, progress=None, opener=None):
    """Downloads only the files of the release's zip that differ from the ones in dest, checked, into a staging folder.
    Returns a _Staged, or None: then the whole zip is downloaded as before (nothing has been changed)."""
    if not IS_WINDOWS or IS_MAC:
        return None                               # (a .tar.gz cannot be read in parts)
    assets = {a.get("name"): a for a in release.get("assets", []) or []}
    names = [n for n in assets if n and re.search(pattern, n) and n.lower().endswith(".zip")]
    if not names or FILE_SUMS not in assets or not os.path.isfile(os.path.join(dest, "VERSION.txt")):
        return None                               # an older release, or a first install: the whole zip
    import launcher_thirdparty as tp
    opener = opener or getattr(fetch, "ranges", None)
    if opener is None and fetch is not tp._get:
        return None                               # a stand-in fetch without parts (the tests): the whole zip
    name = names[0]
    size = int(assets[name].get("size") or 0)
    kind = "server" if "-server-" in name else "launcher"
    folder = os.path.join(kit, "downloads", "updates",
                          f"changed-{kind}-" + re.sub(r"[^\w.\-]", "_", str(release.get("tag_name"))))

    def report(received, total):
        if progress is not None:
            try:
                progress(received, total)
            except Exception:
                pass                              # a display problem never stops an update

    try:
        listed = json.loads(fetch(assets[FILE_SUMS]["browser_download_url"]))
        if listed.get("zip") != name or not isinstance(listed.get("files"), dict) or not size:
            log(f"The update's file list is not the one for {name}; downloading the whole update.")
            return None
        sums = listed["files"]
        remote = _Remote(assets[name]["browser_download_url"], opener)
        index, end_of_data = _remote_index(remote, size)
        changed, release_names, same = [], set(), 0
        for info in index.infolist():
            head, _, rest = info.filename.partition("/")
            if not rest or info.is_dir():
                continue
            parts = rest.split("/")
            if ".." in parts or ":" in rest:
                raise RuntimeError("refusing a path outside the folder: " + info.filename)
            release_names.add(rest)
            if rest in keep:
                continue
            if _same(os.path.join(dest, *parts), info):
                same += 1
            else:
                changed.append(info)
        if set(sums) != release_names:
            log("The update's file list and its zip do not agree; downloading the whole update.")
            return None
        # (review) what really comes down: the requests, with the bytes between files that come in one request
        need = sum(end - start for start, end, _ in _groups(changed, end_of_data))
        if need > CHANGED_MAX_SHARE * size:
            log("Most of the update changed; downloading it whole.")
            return None                           # one whole download is quicker
        unlisted = [i.filename for i in changed if i.filename.partition("/")[2] not in sums]
        if unlisted:
            log(f"The update's file list leaves out {unlisted[0]}; downloading the whole update.")
            return None
        log(f"Downloading only what changed: {len(changed)} of {len(release_names)} files, "
            f"{size_text(need) or '0 MB'} instead of {size_text(size)}...")
        updates = os.path.dirname(folder)
        for left in os.listdir(updates) if os.path.isdir(updates) else ():
            if left.startswith(f"changed-{kind}-"):  # this one, or one an update that stopped halfway left
                shutil.rmtree(os.path.join(updates, left), ignore_errors=True)
        report(0, need)
        files, listed_bytes = [], remote.received
        for info, content in _remote_files(remote, changed, end_of_data):
            rest = info.filename.partition("/")[2]
            if hashlib.sha256(content).hexdigest() != str(sums[rest]).lower():
                raise RuntimeError(f"{rest} does not match its published checksum")
            path = os.path.join(folder, *rest.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as handle:
                handle.write(content)
            files.append((rest, path))
            report(min(need, remote.received - listed_bytes), need)
        report(None, None)
        return _Staged(folder, files, release_names, same)
    except Exception as problem:
        shutil.rmtree(folder, ignore_errors=True)
        log(f"Downloading only the changed files did not work ({problem}); downloading the whole update instead.")
        return None


# (2026-11-30, Billy, Kroked: new hardcore and Randomized characters stayed WAR 1) An update only adds and replaces files,
# so a file the server no longer has stays behind. Phoenix replaced five scripts/enum files with generated ones
# (*.codegen.lua) between v0.4.1 and v0.4.3; the old inventory_location.lua still loads after the new one and puts the old
# names back into xi.inv (MOGSATCHEL for MOG_SATCHEL...), which broke the log-in and server-start steps. These are every
# file a server release ever had and later lost; any of them can be on an install that has been updated for a while.
STALE_SERVER_FILES = (
    "scripts/enum/inventory_location.lua",
    "scripts/enum/mount.lua",
    "scripts/enum/target_type.lua",
    "scripts/enum/title.lua",
    "scripts/enum/trait.lua",
    "modules/era/lua/globals/homepoint.lua",
    "modules/custom/lua/crowds_chat_ai.lua",
    "sql/traits.sql",
    # (2026-12-27) v0.5.8's pet and automaton data: Phoenix has it elsewhere now, and the map server stops at start on
    # the old file ("mob_skill_lists.yaml is not valid"), as the folder is still one it reads
    "modules/era/data/wotg/mob_skill_lists.yaml",
    "modules/era/data/wotg/mob_skills.yaml",
)
# folders whose every .lua file the server loads (and whose data .yaml files it merges into its own): one there that the
# release does not have is left from an older one
LOADED_WHOLE = ("scripts/enum/", "scripts/commands/", "modules/era/", "modules/phoenix/")


def _archive_names(path):
    """The files in a release archive, as paths inside its single top folder."""
    names = set()
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as archive:
            items = [i.filename for i in archive.infolist() if not i.is_dir()]
    else:
        import tarfile
        with tarfile.open(path, "r:*") as archive:
            items = [m.name for m in archive if m.isfile()]
    for name in items:
        rest = name.partition("/")[2]
        if rest:
            names.add(rest)
    return names


# (2026-12-27) the pet data of STALE_SERVER_FILES is only left over once the server has the file that took its place
OLD_PET_DATA = {"modules/era/data/wotg/mob_skill_lists.yaml", "modules/era/data/wotg/mob_skills.yaml"}
NEW_PET_DATA = "data/pets.yaml"

# (2026-12-11) server files that updates up to v0.4.21 took for leftovers on Windows (see remove_stale)
WRONGLY_REMOVED = (
    "modules/phoenix/lua/quests/assault_limits.lua",
    "modules/phoenix/lua/quests/hiddenquests/anniversary_ring.lua",
)


def put_back_wrongly_removed(server, log=print):
    """Puts WRONGLY_REMOVED back from backups/removed-files, once: an update runs the launcher of before it, so the one that
    brings this fix still moves them away. A later release that really drops one of them is not undone. Returns the paths."""
    kept = os.path.join(server, "backups", "removed-files")
    done = os.path.join(kept, "put-back-quests.txt")
    if not os.path.isdir(kept) or os.path.exists(done):
        return []
    back = []
    for rel in WRONGLY_REMOVED:
        source, target = (os.path.join(root, *rel.split("/")) for root in (kept, server))
        try:
            if os.path.isfile(source) and not os.path.exists(target):
                os.makedirs(os.path.dirname(target), exist_ok=True)
                os.replace(source, target)
                back.append(rel)
        except OSError as problem:
            log(f"Could not put a server file back ({rel}): {problem}")
            return back                    # (tried again at the next PLAY)
    if back:
        with open(done, "w", encoding="utf-8") as f:
            f.write("\n".join(back) + "\n")
        log(f"Put back {len(back)} server file(s) an update had moved away by mistake: " + ", ".join(back))
    return back


# SHA-256 of modules/custom/late/hardcore.lua (LF) in server tags v0.4.0 through v0.4.20.
# These versions installed a Lua wrapper that refused Silver recruits before BotJoinParty ran.
OLD_SILVER_GUARDS = {
    "a36b88b87258bd4dded79dd554b7164666b8c66f908f5b8f97532b3c2d1703d9",
    "dad057cb676bc8a118d308fc8c9359cd1ddf2f0c6ff93509acad91b37047f2d8",
    "f5c4b2ac69d200e7de7626c0b47bd29ea198117449e3775051de4f0b5e04a560",
    "e26c6a4057b14b603f2580948b749dcd886ded120092b948dc8810783e046089",
    "78852de05ed1be5b39d486b2646377a1004bb4e9d151600147ae04cffaccd69b",
    "59b3a09a2fff01b63bc46a472e0bacb097a5d1f076128e108f898d4894de4ca6",
    "f78794ba367dae89e8e8e9e01345a3624fc8044d0f6ea455f652157204800e76",
    "3d8b0b3cb06b9a1c2b1b990feaa2ca1a6b9ac5258742883dab78559dc56040f0",
    "9ef017c5498ef29f52990ae4a3a80a3c5866f529acc515846462fafb373fcd1e",
    "35440b0605959c854325721f1b69842f44e67c0f4eca25af7f2f55e31a73982e",
}


def _old_silver_guards(server, shipped, log):
    """Only a second, unmodified release copy next to the current module can be moved automatically."""
    root = os.path.join(server, "modules", "custom", "late")
    if os.path.normcase(os.path.realpath(root)) != os.path.normcase(os.path.abspath(root)):
        return
    try:
        with open(os.path.join(server, "modules", "init.txt"), encoding="utf-8", errors="replace") as f:
            if not any(line.strip() == "custom/late" for line in f):
                return
        with open(os.path.join(root, "hardcore.lua"), "rb") as f:
            current = f.read(512 * 1024)
    except OSError:
        return
    module = b"Module:new('hardcore_modes')"
    guard = rb"(?m)^[ \t]*guard\('BotJoinParty', 2\)"
    if module not in current or b"--   guard('BotJoinParty', 2)" not in current or re.search(guard, current):
        return
    # LoadLuaModules visits every nested .lua except module_utils.lua, regardless of name.
    # Restrict the scan to this loaded tree, including on Windows with directory junctions.
    for folder, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if os.path.normcase(os.path.realpath(os.path.join(folder, d)))
                   == os.path.normcase(os.path.abspath(os.path.join(folder, d)))]
        for name in files:
            if not name.endswith(".lua") or name == "module_utils.lua":
                continue
            if folder == root and name.lower() == "hardcore.lua":
                continue
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, server).replace(os.sep, "/")
            if os.path.normcase(rel) in shipped or os.path.islink(path) or not os.path.isfile(path):
                continue
            try:
                with open(path, "rb") as f:
                    text = f.read(512 * 1024 + 1)
                if len(text) > 512 * 1024:
                    continue
                text = text.replace(b"\r\n", b"\n")
            except OSError:
                continue
            if module in text and re.search(guard, text):
                if hashlib.sha256(text).hexdigest() in OLD_SILVER_GUARDS:
                    yield rel
                else:
                    log(f"Check {rel} for a second Hardcore module. It may block Silver recruits. File left in place.")


def remove_stale(server, log=print, release_names=None):
    """Moves files an older server release left behind into server/backups/removed-files (nothing is deleted).
    Always the known ones (STALE_SERVER_FILES); with release_names (the new release's files) also any .lua or .yaml in a
    folder the server loads whole that the release does not have. Returns the paths moved."""
    if not server or not os.path.isdir(os.path.join(server, "scripts")):
        return []
    stale = set(STALE_SERVER_FILES)
    if release_names:
        # (2026-12-11) compared the way the system compares file names: the release has modules/phoenix/lua/Quests and .../quests,
        # which are one folder on Windows, and the two files of the second were taken for leftovers at every update
        release_names = {os.path.normcase(name) for name in release_names}
        for folder in LOADED_WHOLE:
            root = os.path.join(server, *folder.strip("/").split("/"))
            for dirpath, dirs, files in os.walk(root):
                dirs[:] = [d for d in dirs if d not in ("tests", "backups") and not d.startswith(".")]
                for name in files:
                    if name.endswith((".lua", ".yaml")):
                        rel = os.path.relpath(os.path.join(dirpath, name), server).replace(os.sep, "/")
                        if os.path.normcase(rel) not in release_names:
                            stale.add(rel)
    stale.update(_old_silver_guards(server, release_names or set(), log))
    # A release scan of modules/era can add the old pet files back to the
    # candidates. Protect them until the replacement is actually on disk.
    if not os.path.isfile(os.path.join(server, *NEW_PET_DATA.split("/"))):
        keep = {os.path.normcase(path) for path in OLD_PET_DATA}
        stale = {path for path in stale if os.path.normcase(path) not in keep}
    moved = []
    for rel in sorted(stale):
        path = os.path.join(server, *rel.split("/"))
        if not os.path.isfile(path):
            continue
        target = os.path.join(server, "backups", "removed-files", *rel.split("/"))
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            base, index = target, 0
            while os.path.lexists(target):
                index += 1
                target = f"{base}.{index}"
            os.replace(path, target)
            moved.append(rel)
        except OSError as problem:
            log(f"Could not move an old server file out of the way ({rel}): {problem}")
    if moved:
        log(f"Moved {len(moved)} file(s) an older server version left behind to backups\\removed-files: " + ", ".join(moved))
    return moved


def cleanup_old_exes(kit):
    """Deletes the launcher copies an update moved aside (XI Forever Offline.old.exe, .old-<time>.exe). Called when the
    launcher starts (the old one has closed by then) and before an update. One still running is left for next time."""
    running = os.path.normcase(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False) else None
    removed = 0
    try:
        names = os.listdir(kit)
    except OSError:
        return 0
    for name in names:
        low = name.lower()
        if low.endswith(".exe") and (low.endswith(".old.exe") or ".old-" in low):
            path = os.path.join(kit, name)
            if running and os.path.normcase(os.path.abspath(path)) == running:
                continue
            try:
                os.remove(path)
                removed += 1
            except OSError:
                pass
    return removed


def update_kit(kit, release, fetch, log=print, progress=None):
    """Installs a kit release over the kit folder. Returns True: the launcher must restart."""
    cleanup_old_exes(kit)                         # leftovers from an update made while an old copy was still running
    options = {"progress": progress} if progress is not None else {}
    running = sys.executable if getattr(sys, "frozen", False) else None
    staged = _stage_changed(release, KIT_ASSET, kit, kit, fetch, log=log, **options)
    with _defer_version() as pending:
        if staged is not None:                        # (2026-12-19) only the files that changed
            staged.place(kit, log=log, running_exe=running, pending=pending)
            drop_whole_downloads(kit, "launcher", log=log)
        else:
            path = _download(release, KIT_ASSET, kit, fetch, log, "launcher", **options)
            _unpack(path, kit, log=log, running_exe=running, pending=pending)
    return True


# The PS2 door's two tables. Only a world that lets PlayStation 2 consoles in (The Hub) ever puts a row in them.
PS2_DOOR_TABLES = ("accounts_pol", "chars_pol")


def broken_game_table(stderr, server_dir, home=False):
    """The table a failed mariadb-dump names as missing its tablespace (InnoDB error 194 / 1030) or as unknown to the
    engine (1932), when it is game data the server's sql folder makes again (not a player table); else None.
    home: this is a player's own world, where the PS2 door's tables are always empty and count as game data."""
    m = re.search(r"table `([A-Za-z0-9_]+)`.*?(?:Tablespace is missing|error 194\b)", stderr or "", re.S)
    if not m:
        m = re.search(r"Tablespace is missing for table [`'\"]?(?:[A-Za-z0-9_]+[`'\"]?\.[`'\"]?)?([A-Za-z0-9_]+)", stderr or "")
    if not m:
        # (2026-12-31, Mokatu Galaxius) Table 'xiforever.accounts_pol' doesn't exist in engine (1932)
        m = re.search(r"Table '(?:[A-Za-z0-9_]+\.)?([A-Za-z0-9_]+)' doesn't exist in engine", stderr or "")
    if not m:
        return None
    table = m.group(1)
    if (table in player_tables(server_dir) or table in PLAYER_DATA) and not (home and table in PS2_DOOR_TABLES):
        return None
    return table if os.path.isfile(os.path.join(server_dir, "sql", table + ".sql")) else None


def _set_aside_table_file(kit, cfg, table, run, log):
    """A dropped damaged table can leave its data file behind, and the database then refuses to make the table again
    ("Tablespace already exists"). Moves that file to backups/damaged-tables; deletes nothing."""
    import launcher_setup as setup
    try:
        said = setup.sql(cfg["mariadb_dir"], int(cfg.get("db_port", 3306)), cfg["db_user"], cfg["db_pass"],
                         "SELECT @@datadir", database=cfg["db_name"], run=run)
        lines = [line.strip() for line in str(said or "").splitlines() if line.strip()]
        if not lines:
            return
        left = os.path.join(lines[-1], cfg["db_name"], table + ".ibd")
        if not os.path.isfile(left):
            return
        folder = os.path.join(kit, "backups", "damaged-tables")
        os.makedirs(folder, exist_ok=True)
        os.replace(left, os.path.join(folder, f"{table}-{time.strftime('%Y%m%d-%H%M%S')}.ibd"))
    except Exception as problem:
        log(f"The old file of the table {table} could not be moved away ({problem}).")


def player_tables(server_dir):
    """The player tables from the server's own dbtool.py, else the list above."""
    try:
        with open(os.path.join(server_dir, "tools", "dbtool.py"), encoding="utf-8") as handle:
            text = handle.read()
        block = text[text.index("player_data = ["):]
        block = block[:block.index("]")]
        found = re.findall(r'"([a-z_0-9]+)\.sql"', block)
        if found:
            return found
    except (OSError, ValueError):
        pass
    return list(PLAYER_DATA)


def update_database(cfg, server_dir, log=print, run=None, connect=None):
    """Like 'dbtool.py update': import every SQL file again except the player tables that exist, then run the migrations."""
    import subprocess
    import launcher_setup as setup
    run = run or subprocess.run
    mdb, port, pw = cfg["mariadb_dir"], int(cfg.get("db_port", 3306)), cfg["db_pass"]
    existing = set(setup.sql(mdb, port, cfg["db_user"], pw, "SHOW TABLES", database=cfg["db_name"], run=run).split())
    # A partial or older dbtool.py must not let a known player table's DROP TABLE run.
    # Still create missing tables and honour new names added by the installed server.
    players = set(PLAYER_DATA).union(player_tables(server_dir))
    protected = {t + ".sql" for t in players & existing}
    files = [f for f in setup.import_order(server_dir)
             if not (os.path.dirname(f) == os.path.join(server_dir, "sql") and os.path.basename(f) in protected)]
    log(f"Database: importing {len(files)} files (your {len(protected)} player tables are kept)...")
    setup.import_sql(mdb, port, pw, files, log=log, run=run)
    folder = os.path.join(server_dir, "tools", "migrations")
    if not os.path.isdir(folder):
        return
    if connect is None:
        import mariadb
        connect = lambda: mariadb.connect(host="127.0.0.1", port=port, user=cfg["db_user"], password=pw, database=cfg["db_name"])
    db = connect()
    cur = db.cursor()
    ran = 0
    try:
        for name in sorted(n for n in os.listdir(folder) if n.endswith(".py")):
            spec = importlib.util.spec_from_file_location("migration_" + name[:-3], os.path.join(folder, name))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            module.check_preconditions(cur)
            if module.needs_to_run(cur):
                log("Database: " + module.migration_name())
                module.migrate(cur, db)
                ran += 1
        db.commit()
    finally:
        db.close()
    log(f"Database up to date ({ran} migration(s) run).")


def update_server(kit, cfg, release, fetch, log=print, run=None, connect=None, progress=None):
    """Saves the database, installs a server release over the server folder, updates the database."""
    import subprocess
    run = run or subprocess.run
    server = cfg["server_dir"]
    options = {"progress": progress} if progress is not None else {}
    keep = ("settings/network.lua",)
    staged = _stage_changed(release, SERVER_ASSET, kit, server, fetch, keep=keep, log=log, **options)
    path = None if staged is not None else _download(release, SERVER_ASSET, kit, fetch, log, "server", **options)
    try:
        dump = _save_database_first(kit, cfg, server, release, log, run)
    except BaseException:
        if staged is not None:
            staged.discard()
        raise
    with _defer_version() as pending:
        if staged is not None:                        # (2026-12-19) only the files that changed
            staged.place(server, log=log, pending=pending)
            drop_whole_downloads(kit, "server", log=log)
            names = staged.names
        else:
            _unpack(path, server, keep=keep, log=log, pending=pending)
            names = None
        try:                                   # (2026-11-30) files the new release no longer has (see STALE_SERVER_FILES)
            remove_stale(server, log=log, release_names=names if names is not None else _archive_names(path))
        except Exception as problem:
            log(f"Could not check for old server files ({problem}).")
        update_database(cfg, server, log=log, run=run, connect=connect)
    log(f"Server updated to {release.get('tag_name')}. Your database from before is in {dump}.")
    try:
        prune_db_backups(kit, keep=3, log=log)
    except Exception:
        pass


def _save_database_first(kit, cfg, server, release, log, run):
    """The whole database to backups/db-before-<version>-<time>.sql before a server update changes anything. Returns
    that file's path."""
    import launcher_setup as setup
    backups = os.path.join(kit, "backups")
    os.makedirs(backups, exist_ok=True)
    dump = os.path.join(backups, f"db-before-{release.get('tag_name')}-{time.strftime('%Y%m%d-%H%M%S')}.sql")
    log("Saving your database first...")
    import launcher_trove                    # (XITrove M3: one dump function - complete with its manifest, or not there)
    dropped = []
    while True:
        try:
            launcher_trove.dump_database(cfg, dump, reason=f"before-{release.get('tag_name')}", kit=kit, log=log, run=run)
            break
        except (RuntimeError, launcher_trove.TroveRefusal) as e:
            said = str(e)
            broken = None if isinstance(e, launcher_trove.TroveRefusal) else broken_game_table(
                said, server, home=not os.path.isfile(os.path.join(kit, "world.json")))
            if broken is None or broken in dropped or len(dropped) >= 20:
                raise RuntimeError("Could not save the database, so nothing was changed: " + said[-300:])
        # (2026-11-30, Unleashable: "Tablespace is missing for a table" on abilities_charges) a game-data table whose
        # file is gone. It holds no player data and the update imports it again from the server's sql folder below,
        # so it is dropped and the save is tried again. A broken player table still stops the update.
        setup.sql(cfg["mariadb_dir"], int(cfg.get("db_port", 3306)), cfg["db_user"], cfg["db_pass"],
                  f"DROP TABLE IF EXISTS `{broken}`", database=cfg["db_name"], run=run)
        _set_aside_table_file(kit, cfg, broken, run, log)
        dropped.append(broken)
        log(f"The game-data table {broken} was damaged (its file is missing); it is made again from the new version.")
    return dump


# Tools a server release depends on: when the kit pins another version (thirdparty.json "tag"), the installed copy is
# replaced. xiloader has to match the server (Phoenix's server from 2026-11 refuses any xiloader older than 3.0).
PINNED_REFRESH = ("xiloader", "ashita", "proton", "umu")      # (proton and umu: Linux only)


def refresh_pinned(kit, cfg, fetch, log=print, ids=PINNED_REFRESH):
    """Reinstalls pinned tools whose recorded version differs from the pin. Returns the ids reinstalled."""
    import launcher_thirdparty as tp
    state = tp.load_state(kit)
    done = []
    for item in tp.load_manifest(kit):
        source = item.get("source", {})
        tag = source.get("tag") or source.get("ref") or (source.get("version") if source.get("type") == "kit" else None)
        have = (state.get(item["id"]) or {}).get("version")
        # pinned tools always; items marked refresh_if_installed (Nameplate shipped with the kit) only when installed
        wanted = item.get("id") in ids or (item.get("refresh_if_installed") and have)
        if not wanted or not tag or tag == "latest":
            continue
        if have == tag:
            continue
        log(f"{item['name']}: updating {have or 'the installed copy'} to {tag} (this release needs it)...")
        tp.install(item, kit, cfg.get("ashita_dir"), fetch=fetch, log=log, server=cfg.get("server_dir"))
        done.append(item["id"])
    return done + ensure_required(kit, cfg, fetch, log=log, skip=done)


def ensure_required(kit, cfg, fetch, log=print, skip=()):
    """(2026-11-30, the user: "all of those need to be installed, so why is it an option") Every item thirdparty.json
    marks "required" (Ashita, the Visual C++ runtimes, xiloader, the Era-DATs; umu and GE-Proton on Linux) is put back
    when it is missing, at every launcher start. The Downloads page shows them without buttons. The server package has its
    own updater and a self-built (dev) server is never replaced, so it is left out. Era-DATs that had to be fetched again
    are also applied to the game (the originals are kept in dat-backup, as at setup). Returns the ids installed."""
    import launcher_thirdparty as tp
    state = tp.load_state(kit)
    done = []
    for item in tp.load_manifest(kit):
        if not item.get("required") or item["id"] in skip or item.get("into") == "server" or item["id"] == "server":
            continue
        try:
            installed, _version = tp.status(item, kit, cfg.get("ashita_dir"), state, server=cfg.get("server_dir"))
        except Exception:
            continue
        if installed:
            continue
        log(f"{item['name']}: missing, the launcher needs it - installing...")
        try:
            tp.install(item, kit, cfg.get("ashita_dir"), fetch=fetch, log=log, server=cfg.get("server_dir"))
            done.append(item["id"])
        except Exception as error:
            log(f"{item['name']}: could not be installed ({error}). The launcher tries again at its next start.")
            continue
        if item.get("apply") == "era_dats" and cfg.get("ffxi_client_dir"):
            try:
                import launcher_setup
                for line in launcher_setup.install_era_dats(kit, cfg["ffxi_client_dir"], log=log):
                    log(line)
            except Exception as error:
                log(f"Era-DATs: not applied to the game ({error}).")
    return done
