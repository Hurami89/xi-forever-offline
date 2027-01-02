"""Makes the player download: xi-forever-offline-<version>-win64.zip (+ SHA256SUMS.txt) in dist\\kit\\, or on Linux
xi-forever-offline-<version>-linux-x64.tar.gz (+ SHA256SUMS-linux.txt; build_release.sh builds the launcher first).

    python package_kit.py v0.1.1            (build the exe first: .\\build_release.ps1)
    python package_kit.py v0.1.1 --list     only shows what would go in

Inside is one folder, "XI Forever Offline", with every file git tracks in this kit (the launcher's scripts, assets,
addons, data, tests) and XI Forever Offline.exe. A player unzips it anywhere and runs the exe; the first-run setup
does the rest. The Mac release also carries four generated reference reports and the Ashita checker.
Player results, settings, backups, logs and downloads stay out of the kit.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
EXE = "XI Forever Offline.exe"
LINUX_EXE = "XI-Forever-Offline"
TOP = "XI Forever Offline/"
LINUX_ONE_CLICK = "XI-Forever-Offline-Linux.tar.gz"     # same file under a fixed name: .../releases/latest/download/<this>


MAC_REPORTS = ("Apple-Addons.json", "Apple-Addons.md", "mac-manifest.json", "mac-plan.json")
MAC_CHECKER = "Check Ashita Add-ons.command"
MAC_TEST_FILES = {"Apple tests/" + name for name in MAC_REPORTS} | {MAC_CHECKER}
CHECKER = b'''#!/bin/bash
set -e
cd "$(dirname "$0")" || exit 1
if [[ ! -d Ashita/addons ]]; then
  echo "Start XI Forever Offline and finish setup in this test folder first."
  exit 1
fi
args=(--artifacts "$PWD/Apple tests" --ashita "$PWD/Ashita")
if [[ -f logs/ashita.log ]]; then args+=(--log "$PWD/logs/ashita.log"); fi
out="Apple tests/Results-$(date +%Y%m%d-%H%M%S).json"
echo "Use a test character. Skip any feature you have not checked."
./XI-Forever-Offline --run "$PWD/dev/apple-tests/wine_addons.py" "${args[@]}" --record --out "$out"
echo "Saved $out"
'''


def mac_test_files(folder):
    """Refresh only CI reference files. Never archive the directory or a player's Results-*.json."""
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Expected a Mac add-on reports directory.")
    files = {}
    for name in MAC_REPORTS:
        path = folder / name
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing or unsafe Mac add-on report {name}")
        files["Apple tests/" + name] = path.read_bytes()
    plan = json.loads(files["Apple tests/mac-plan.json"])
    if (not isinstance(plan, dict) or plan.get("log_checked") is not False
            or not isinstance(plan.get("plugins"), dict) or not isinstance(plan.get("addons"), dict)
            or any(not isinstance(row, dict) or row.get("present", False) is not None for row in plan["plugins"].values())
            or any(not isinstance(row, dict) or row.get("files") != "unchecked" for row in plan["addons"].values())
            or plan.get("inventory_sha256") != hashlib.sha256(files["Apple tests/Apple-Addons.json"]).hexdigest()
            or plan.get("manifest_sha256") != hashlib.sha256(files["Apple tests/mac-manifest.json"]).hexdigest()):
        raise ValueError("Expected a fresh Mac add-on plan for this inventory and manifest.")
    files[MAC_CHECKER] = CHECKER
    return files


def is_song(rel):
    """The launcher's theme songs (assets/press). They go LAST in the zip, after the exe and VERSION.txt: a launcher up
    to v0.3.1 keeps the song it played open and stops its update at the first file it cannot replace ("Access is
    denied ... .mp3", Hasuko 2026-11-22). With the songs last, such a launcher has everything else by then, and is the
    new version the next time it is opened."""
    return rel.startswith("assets/press/") and rel.lower().endswith((".mp3", ".wav", ".ogg"))


def tracked():
    out = subprocess.run(["git", "-C", HERE, "ls-files", "-z"], capture_output=True, text=True, encoding="utf-8",
                         env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
    if out.returncode != 0:
        raise RuntimeError("git ls-files: " + out.stderr.strip())
    return [f for f in out.stdout.split("\0") if f]


def linux_extras():
    """Linux: lib/mariadb-compat (old libraries for MariaDB's generic package, copied from Ubuntu 22.04 by the release
    workflow; not in git) and optional lib/xifo-vr-keyboard (Steam Frame OpenVR virtual keyboard helper)."""
    compat = os.path.join(HERE, "lib", "mariadb-compat")
    names = sorted(os.listdir(compat)) if os.path.isdir(compat) else []
    if not names:
        print("WARNING: lib/mariadb-compat is empty: MariaDB may miss old libraries on newer Linux (Arch, SteamOS).")
    extras = ["lib/mariadb-compat/" + name for name in names if os.path.isfile(os.path.join(compat, name))]
    kb_bin = os.path.join(HERE, "lib", "xifo-vr-keyboard")
    if os.path.isfile(kb_bin):
        extras.append("lib/xifo-vr-keyboard")
    return extras



def write_file_sums(zip_path, out):
    """(2026-12-19) files-sha256.json beside SHA256SUMS.txt: the SHA-256 of every file in the zip (by its path inside
    the zip's top folder). The launcher then downloads only the files that changed since the player's version, each
    checked against this list (launcher_update._stage_changed). Upload it with the zip and SHA256SUMS.txt."""
    sums = {}
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            rest = info.filename.partition("/")[2]
            if not rest or info.is_dir():
                continue
            digest = hashlib.sha256()
            with archive.open(info) as source:
                for block in iter(lambda: source.read(1 << 20), b""):
                    digest.update(block)
            sums[rest] = digest.hexdigest()
    path = os.path.join(out, "files-sha256.json")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump({"zip": os.path.basename(zip_path), "files": sums}, handle, separators=(",", ":"), sort_keys=True)
    return path

def default_linux_arch():
    import platform
    return "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"


def linux_kit_names(version, arch="x64"):
    """Return (tarball_name, sums_filename) for a Linux kit build."""
    if arch == "arm64":
        return f"xi-forever-offline-{version}-linux-arm64.tar.gz", "SHA256SUMS-linux-arm64.txt"
    return f"xi-forever-offline-{version}-linux-x64.tar.gz", "SHA256SUMS-linux.txt"


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("version")
    parser.add_argument("--out", default=os.path.join(HERE, "dist", "kit"))
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--platform", choices=("windows", "linux", "macos"),
                        default="windows" if os.name == "nt" else "macos" if sys.platform == "darwin" else "linux")
    parser.add_argument("--arch", choices=("x64", "arm64"), default=default_linux_arch())
    parser.add_argument("--mac-reports", type=Path, help="Add the generated Ashita checks to a Mac update kit")
    args = parser.parse_args(argv)
    if args.mac_reports is not None and args.platform != "macos":
        parser.error("--mac-reports requires --platform macos")
    if args.platform == "macos":
        import launcher_macos
        launcher_macos.names(args.version)
    files = [f for f in tracked() if os.path.isfile(os.path.join(HERE, *f.split("/")))]
    if args.platform == "linux":
        files += [f for f in linux_extras() if f not in files]
    exe_name = EXE if args.platform == "windows" else LINUX_EXE
    exe = os.path.join(HERE, exe_name)
    if not os.path.isfile(exe):
        raise SystemExit(f"{exe_name} is missing: run " + (".\\build_release.ps1" if args.platform == "windows"
                                                          else "./build_release.sh") + " first.")
    if args.platform == "macos":
        # A stale Linux binary has the same name.
        subprocess.run(["lipo", exe, "-verify_arch", "arm64"], check=True)
    changed = subprocess.run(["git", "-C", HERE, "status", "--porcelain", "--untracked-files=no"], capture_output=True,
                             text=True, env=dict(os.environ, GIT_OPTIONAL_LOCKS="0")).stdout.splitlines()
    if changed:
        print(f"WARNING: {len(changed)} tracked file(s) are not committed; they are packaged as they are on disk.")
    size = sum(os.path.getsize(os.path.join(HERE, *f.split("/"))) for f in files) + os.path.getsize(exe)
    print(f"{len(files)} kit files + {exe_name}, {size / 1e6:.0f} MB before compression.")
    if args.list:
        return 0
    commit = subprocess.run(["git", "-C", HERE, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    os.makedirs(args.out, exist_ok=True)
    if args.platform != "windows":
        return write_unix(args, files, exe, commit)
    name = f"xi-forever-offline-{args.version}-win64.zip"
    target = os.path.join(args.out, name)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        songs = [rel for rel in files if is_song(rel)]
        for rel in files:
            if rel not in songs:
                archive.write(os.path.join(HERE, *rel.split("/")), TOP + rel)
        archive.write(exe, TOP + EXE)
        archive.writestr(TOP + "VERSION.txt", f"XI: Forever Offline {args.version}\ncommit {commit}\n")
        for rel in songs:                       # last: see is_song
            archive.write(os.path.join(HERE, *rel.split("/")), TOP + rel)
    digest = hashlib.sha256()
    with open(target, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    with open(os.path.join(args.out, "SHA256SUMS.txt"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(f"{digest.hexdigest()}  {name}\n")
    write_file_sums(target, args.out)
    print(f"Wrote {target} ({os.path.getsize(target) / 1e6:.0f} MB), SHA256SUMS.txt and files-sha256.json.")
    return 0


def write_unix(args, files, exe, commit):
    """The Linux or Mac download: a .tar.gz (the launcher and the shell scripts keep their run permission)."""
    mac = args.platform == "macos"
    if mac:
        import launcher_macos
        name = launcher_macos.names(args.version)[0]
        sums = launcher_macos.SUMS
        if any(f.split("/")[0].casefold() in ("apple tests", MAC_CHECKER.casefold()) for f in files):
            raise ValueError("Mac add-on reports and checker must come only from the release build.")
        reports = mac_test_files(args.mac_reports) if args.mac_reports is not None else {}
    else:
        name, sums = linux_kit_names(args.version, args.arch)
    target = os.path.join(args.out, name)

    def clean(info):
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        if info.name.endswith((".sh", "/" + LINUX_EXE)):
            info.mode = 0o755
        return info

    with tarfile.open(target, "w:gz", compresslevel=6) as archive:
        for rel in files:
            archive.add(os.path.join(HERE, *rel.split("/")), TOP + rel, recursive=False, filter=clean)
        archive.add(exe, TOP + LINUX_EXE, recursive=False, filter=clean)
        if mac:
            command = b'#!/bin/sh\ncd "$(dirname "$0")" || exit 1\nexec ./XI-Forever-Offline "$@"\n'
            entry = tarfile.TarInfo(TOP + "Start XI Forever Offline.command")
            entry.size, entry.mode = len(command), 0o755
            archive.addfile(entry, io.BytesIO(command))
            for rel, data in reports.items():
                entry = tarfile.TarInfo(TOP + rel)
                entry.size = len(data)
                entry.mode = 0o755 if rel == MAC_CHECKER else 0o644
                archive.addfile(entry, io.BytesIO(data))
        data = f"XI: Forever Offline {args.version}\ncommit {commit}\n".encode()
        info = tarfile.TarInfo(TOP + "VERSION.txt")
        info.size, info.mtime, info.mode = len(data), int(time.time()), 0o644
        archive.addfile(info, io.BytesIO(data))
    digest = hashlib.sha256()
    with open(target, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    with open(os.path.join(args.out, sums), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(f"{digest.hexdigest()}  {name}\n")
        if not mac and args.arch == "x64":
            handle.write(f"{digest.hexdigest()}  {LINUX_ONE_CLICK}\n")
    print(f"Wrote {target} ({os.path.getsize(target) / 1e6:.0f} MB) and {sums}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
