"""Checks that Ashita's own archive is still what the app expects.

  python3 android/release/check_ashita.py [--print] [--archive ashita.zip]

The app does not carry Ashita's libraries and add-ons, which every add-on needs: it downloads Ashita's archive
from Ashita's own page at one commit, and uses it only when the files it takes from it add up to the number in
android/game/apply.py (ASHITA: ashita_digest). This fetches the same archive from the same address (or reads
--archive) and compares, so a build stops here, and not on every player's phone, when the two no longer agree.
--print says what the archive adds up to, for whoever moves ASHITA to another commit: do that only after XI:
Forever Offline's add-ons have been tried against that commit's files.
"""
import argparse
import json
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "game"))
import apply  # noqa: E402

MOST = 64 * 1024**2       # what the app itself takes at most (Addons.java: ARCHIVE_MOST)


def address(pin):
    """Where the app downloads the archive from (Addons.java: archiveUrl)."""
    return f'{pin["origin"]}/{pin["repo"]}/zip/{pin["ref"]}'


def fetch(url, tries=4, pause=5.0):
    """The archive's bytes. A try that fails is made again a little later, a few times."""
    problem = None
    for attempt in range(tries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "XI-Forever-Offline-Android-build"})
            with urllib.request.urlopen(request, timeout=90) as reply:
                data = reply.read(MOST + 1)
            if not data or len(data) > MOST:
                raise ValueError("it is empty, or larger than the app takes")
            return data
        except (OSError, ValueError) as failed:
            problem = failed
            if attempt + 1 < tries:
                time.sleep(pause * (attempt + 1))
    raise ValueError(f"Ashita's archive could not be fetched from {url}: {problem}")


def check(pin, archive=None, pause=5.0):
    """(what the archive's files add up to, how many they are, its size). Raises ValueError when they are not
    what pin says, or the archive cannot be had."""
    if archive is None:
        with tempfile.TemporaryDirectory(prefix="xifo-ashita-") as folder:
            archive = Path(folder) / "ashita.zip"
            archive.write_bytes(fetch(address(pin), pause=pause))
            return check(pin, archive)
    try:
        digest, count = apply.ashita_digest(archive)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as problem:
        raise ValueError(f"Ashita's archive cannot be read: {problem}")
    size = Path(archive).stat().st_size
    if digest != pin["digest"]:
        raise ValueError(f'the files the app takes from Ashita at {pin["ref"]} add up to {digest}, and the app '
                         f'expects {pin["digest"]}. Phones would refuse them. Find out what changed, try the '
                         f'add-ons against it, then set ASHITA in android/game/apply.py.')
    return digest, count, size


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--archive", type=Path, help="an archive already downloaded, in place of fetching it")
    parser.add_argument("--print", action="store_true", dest="say",
                        help="say what the archive adds up to, whatever the app expects")
    args = parser.parse_args()
    pin = dict(apply.ASHITA)
    try:
        if args.say:
            if args.archive is None:
                with tempfile.TemporaryDirectory(prefix="xifo-ashita-") as folder:
                    path = Path(folder) / "ashita.zip"
                    path.write_bytes(fetch(address(pin)))
                    digest, count = apply.ashita_digest(path)
                    size = path.stat().st_size
            else:
                digest, count = apply.ashita_digest(args.archive)
                size = args.archive.stat().st_size
            print(json.dumps({"ref": pin["ref"], "digest": digest, "files": count, "bytes": size}))
            return 0
        digest, count, size = check(pin, args.archive)
    except (OSError, ValueError, zipfile.BadZipFile) as problem:
        raise SystemExit(f"Not as expected: {problem}")
    print(f'Ashita at {pin["ref"][:12]}: the {count} files the app takes add up to what it expects '
          f'({size / 1e6:.1f} MB to download).')
    return 0


if __name__ == "__main__":
    sys.exit(main())
