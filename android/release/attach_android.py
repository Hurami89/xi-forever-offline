"""Verify the Android TEST app and attach it to an existing published release.

Run by the release workflow on a pushed version tag, after the build job. It follows the New 3DS attach step
(3ds/release/attach_3ds.py): it waits for the launcher's own release of the same tag, checks every file against
the build's checksums and the tag against the build's commit, never creates a release and never replaces a file.
"""
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

PREFIX = "XIFO-Hub-Android"
SUMS = "SHA256SUMS-Android.txt"
SOURCE = "Hurami89/xi-forever-offline"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def gh(*args):
    return subprocess.check_output(["gh", *args], timeout=600)


def tag_commit(run, repo, tag):
    # Resolve refs/tags explicitly. A branch can have the same short name.
    obj = json.loads(run("api", f"repos/{repo}/git/ref/tags/{tag}"))["object"]
    if obj["type"] == "tag":
        obj = json.loads(run("api", f"repos/{repo}/git/tags/{obj['sha']}"))["object"]
    require(obj["type"] == "commit", "Expected a tag pointing at a commit")
    return obj["sha"]


def attach(root, env, run=gh, wait=time.sleep, attempts=181):
    tag, repo, commit = env["GITHUB_REF_NAME"], env["GITHUB_REPOSITORY"], env["GITHUB_SHA"]
    # Off until someone turns it on: a test app is not put before players by default.
    require(env.get("XIFO_ANDROID_RELEASES", "").lower() == "true", "Android uploads are not enabled")
    require(env["GITHUB_EVENT_NAME"] == "push" and env["GITHUB_REF"] == f"refs/tags/{tag}" and
            re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?", tag) and len(tag) <= 28,
            "Only a pushed version tag may publish")
    require(repo == SOURCE and re.fullmatch("[0-9a-f]{40}", commit), "Unexpected source")
    primary = f"xi-forever-offline-{tag}-win64.zip"
    versioned, alias = f"{PREFIX}-{tag}.apk", f"{PREFIX}.apk"
    manifest = f"{PREFIX}.json"
    names = [versioned, alias, SUMS, manifest]
    hashes = {}
    for name in names:
        f = root / name
        require(f.is_file() and not f.is_symlink(), f"Missing {name}")
        hashes[name] = hashlib.sha256(f.read_bytes()).hexdigest()
    require(hashes[SUMS] == env["CHECKSUM"], "Wrong Actions artifact")
    expected = "".join(f"{hashes[n]}  {n}\n" for n in sorted(set(names) - {SUMS}))
    require(expected.encode("ascii") == (root / SUMS).read_bytes(), "Checksum mismatch")
    info = json.loads((root / manifest).read_bytes())
    require((info["repository"], info["commit"], info["tag"], info["file"], info["product"]) ==
            (repo, commit, tag, versioned, "game"), "Wrong source version")
    require(info.get("hardware_test") is True and info["platform"] == "android" and info.get("hub_only") is True,
            "Expected an Android TEST build")
    require(info["sha256"] == hashes[versioned] == hashes[alias] and
            info["bytes"] == (root / versioned).stat().st_size, "Wrong APK or alias")

    def published():
        release = json.loads(run("api", f"repos/{repo}/releases/tags/{tag}"))
        if release["draft"] is not False or release["tag_name"] != tag:
            return None
        assets = {item["name"]: item for item in release["assets"]}
        marker = assets.get(primary, {})
        if marker.get("state") != "uploaded" or marker.get("size", 0) <= 0:
            return None
        require(not release.get("immutable"), "Published release is locked against new assets")
        return release["id"], assets

    # The launcher publishes a draft after both Windows builds, then makes it public.
    for attempt in range(attempts):
        try:
            current = published()
        except subprocess.CalledProcessError:
            current = None
        if current:
            release_id, assets = current
            break
        if attempt + 1 < attempts:
            wait(30)
    else:
        raise TimeoutError(f"No published {tag} release containing {primary}")

    def verify(name, item):
        require(item["state"] == "uploaded" and item["size"] == (root / name).stat().st_size,
                f"Incomplete or different upload of {name}")
        remote = item.get("digest")
        if not remote:
            data = run("release", "download", tag, "--repo", repo, "-p", name, "-O", "-")
            remote = "sha256:" + hashlib.sha256(data).hexdigest()
        require(remote == "sha256:" + hashes[name], f"Different {name} already published")

    require(tag_commit(run, repo, tag) == commit, "Tag moved since the build")
    for name in names:
        if name in assets:
            verify(name, assets[name])  # Check every conflict before the first upload.

    for name in names:  # The manifest, which says the app is there, is uploaded last.
        if name in assets:
            continue
        file = str(root / name)
        if name.endswith(".apk"):
            file += f"#Android TEST - Hub - {tag}" + (" (same app)" if name == alias else "")
        run("release", "upload", tag, "--repo", repo, file)
        current = published()
        require(current and current[0] == release_id and tag_commit(run, repo, tag) == commit,
                "Release or tag changed during upload")
        assets = current[1]
        require(name in assets, f"Missing upload of {name}")
        for existing in names:
            if existing in assets:
                verify(existing, assets[existing])
        require(all(n in assets for n in names[:names.index(name) + 1]), "Earlier upload disappeared")


if __name__ == "__main__":
    attach(Path("android-out"), os.environ)
    print("Verified Android TEST release assets")
