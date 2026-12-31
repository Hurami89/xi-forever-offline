"""Which code a phone builds for "My world on this phone": released versions or the newest work.

  python3 android/game/tests/test_phone_setup.py

android/game/xifoserver.py changes UnNamedKiller's phone setup script so that a phone builds released versions,
the ones PC players have, unless its owner asks for the newest work. This runs the changed parts of the script
itself (its own functions, its update check and the commands the pages send) against stand-in git repositories
on this machine. Nothing is fetched from the internet and nothing is written outside a temporary folder: the
script's fixed places (/root, /usr/local) and its GitHub addresses are pointed into that folder first.

Needs bash, git, curl and python3 on PATH.
"""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import xifoserver  # noqa: E402

DAY = 86400
START = 1766000000          # the first stand-in commit's time; every later one is days after it
SERVER = "https://github.com/Hurami89/xi-forever-offline-server"
KIT = "https://github.com/Hurami89/xi-forever-offline"
API = "https://api.github.com/repos/Hurami89/xi-forever-offline-server"


def git(folder, *args, day=None):
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Test",
               GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_NAME="Test",
               GIT_COMMITTER_EMAIL="test@example.invalid")
    if day is not None:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"{START + day * DAY} +0000"
    done = subprocess.run(["git", "-C", str(folder), *args], env=env, capture_output=True, text=True)
    if done.returncode:
        raise AssertionError(f"git {' '.join(args)}: {done.stderr}")
    return done.stdout.strip()


class Phone(unittest.TestCase):
    """A phone's Ubuntu, as far as the setup's choice of code goes, in a temporary folder."""

    def setUp(self):
        self.t = Path(tempfile.mkdtemp(prefix="xifo-phone-")).resolve()
        self.addCleanup(shutil.rmtree, self.t, True)
        for name in ("remote", "bin", "lib", "root", "home", "api/commits"):
            (self.t / name).mkdir(parents=True)
        self.srv = self.t / "root/xi-forever-offline-server"
        self.script(xifoserver.phone_setup())
        # the server's code on GitHub: three releases, some tags that are not releases, then work after them
        self.server = self.t / "work/server"
        self.server.mkdir(parents=True)
        git(self.server, "init", "-q", "-b", "dev")
        self.commit_server("v0.5.6", 0)
        git(self.server, "tag", "-a", "-m", "release", "v0.5.6", day=0)
        self.commit_server("v0.5.9", 1)
        git(self.server, "tag", "-a", "-m", "release", "v0.5.9", day=1)
        self.commit_server("v0.5.10", 2)
        git(self.server, "tag", "v0.5.10")                       # a plain tag is a release too
        for odd in ("v0.5.11-rc1", "nightly", "v1.0", "v0.5", "0.6.0", "v0.5.10a"):
            git(self.server, "tag", odd)
        self.commit_server("work-1", 3)
        git(self.t, "clone", "-q", "--bare", str(self.server), str(self.t / "remote/server.git"))
        # the launcher's files on GitHub: the release's, then newer ones
        self.kit = self.t / "work/kit"
        (self.kit / "travel").mkdir(parents=True)
        git(self.kit, "init", "-q", "-b", "main")
        self.commit_kit("v0.5.10", 2)
        git(self.kit, "tag", "-a", "-m", "release", "v0.5.10", day=2)
        self.commit_kit("newest", 3)
        git(self.t, "clone", "-q", "--bare", str(self.kit), str(self.t / "remote/kit.git"))

    # ----- the stand-ins -----
    def script(self, text):
        """The setup script with its fixed places and addresses pointed into the temporary folder."""
        for old, new in ((API, f"file://{self.t}/api"), (SERVER, f"file://{self.t}/remote/server.git"),
                         (KIT, f"file://{self.t}/remote/kit.git"), ("/root/", f"{self.t}/root/"),
                         ("/usr/local/lib/xifo", f"{self.t}/lib"), ("/usr/local/bin/", f"{self.t}/bin/")):
            self.assertIn(old, text)
            text = text.replace(old, new)
        self.assertNotIn("github.com/Hurami89", text)
        (self.t / "setup.sh").write_text(text, encoding="utf-8")
        # the phone's side of the pages' commands, as install_app_control writes it
        start = text.index(f"    cat > {self.t}/bin/xifo-ctl-inner <<'EOF'\n")
        body = text[text.index("\n", start) + 1:text.index("\nEOF\n", start) + 1]
        (self.t / "bin/xifo-ctl-inner").write_text(body, encoding="utf-8")
        (self.t / "bin/xifo-ctl-inner").chmod(0o755)

    def commit_server(self, version, day):
        (self.server / "VERSION.txt").write_text(version + "\n")
        git(self.server, "add", "-A")
        git(self.server, "commit", "-q", "-m", f"Server: {version}", day=day)
        return git(self.server, "rev-parse", "HEAD")

    def commit_kit(self, version, day):
        for name in ("launcher_core.py", "launcher_settings.py", "launcher_coop.py", "travel/fast_travel.lua",
                     "not_for_the_phone.txt"):
            (self.kit / name).write_text(f"{name} of the kit {version}\n")
        git(self.kit, "add", "-A")
        git(self.kit, "commit", "-q", "-m", f"Kit: {version}", day=day)

    def publish(self, tag=None, kit=True):
        """What was committed (and a release's tag) goes up to GitHub."""
        git(self.server, "push", "-q", str(self.t / "remote/server.git"), "dev")
        if tag:
            git(self.server, "tag", "-a", "-m", "release", tag)
            git(self.server, "push", "-q", str(self.t / "remote/server.git"), tag)
            if kit:
                git(self.kit, "tag", "-a", "-m", "release", tag)
        git(self.kit, "push", "-q", "--tags", str(self.t / "remote/kit.git"), "main")

    def github_says(self, ref, day, message="Squads: a fix"):
        """GitHub's answer about a commit, as the update check asks for it."""
        when = __import__("time").strftime("%Y-%m-%dT%H:%M:%SZ", __import__("time").gmtime(START + day * DAY))
        (self.t / "api/commits" / ref).write_text(json.dumps(
            {"sha": ref, "commit": {"message": message + "\n\nmore", "committer": {"date": when}}}))

    def sh(self, snippet, ok=True):
        """Runs lines of bash with the setup script's own functions and settings loaded, as the setup does."""
        lines = f'''set -euo pipefail
T={self.t}
source "$T/setup.sh"
git() {{ if [ "${{3:-}}" = submodule ]; then echo "$*" >> "$T/submodule-calls"; return 0; fi; command git "$@"; }}
write_common
. "$LIB_DIR/common.sh"
{snippet}
'''
        env = {"PATH": os.environ["PATH"], "HOME": str(self.t / "home"), "GIT_CONFIG_GLOBAL": os.devnull,
               "GIT_CONFIG_NOSYSTEM": "1", "TZ": "Pacific/Honolulu", "LC_ALL": "C"}
        done = subprocess.run(["bash", "--noprofile", "--norc", "-c", lines], env=env, capture_output=True,
                              text=True, cwd=self.t)
        if ok:
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done

    def ctl(self, *args, ok=True):
        """A command from the pages, as Termux hands it on: every word base64 with an x in front."""
        words = ["x" + base64.b64encode(a.encode()).decode() for a in args]
        done = subprocess.run([str(self.t / "bin/xifo-ctl-inner"), *words], capture_output=True, text=True, cwd=self.t,
                              env={"PATH": os.environ["PATH"], "HOME": str(self.t / "home"),
                                   "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                                   "TZ": "Pacific/Honolulu", "LC_ALL": "C"})
        if ok:
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return json.loads(done.stdout.strip().splitlines()[-1])

    def check(self, ok=True, built=True):
        """The update check the pages and the background job ask for (xifo-ctl update-check)."""
        if built:              # (these tests stop after getting the files; the real update builds them and takes its mark away)
            (self.t / "root/.xifo-update-unfinished").unlink(missing_ok=True)
        if not (self.t / "bin/xifo-update-check").exists():
            self.sh("install_ubuntu_helpers")
        return self.ctl("update-check", ok=ok)

    def version(self):
        return (self.srv / "VERSION.txt").read_text().strip()

    def installed(self):
        return self.sh("installed_version").stdout.strip()

    def kit_version(self):
        return (self.t / "root/xifo-kit/launcher_core.py").read_text().strip().split()[-1]

    # ----- the tests -----
    def test_the_newest_release_is_found_by_its_numbers(self):
        self.assertEqual(self.sh("newest_release").stdout, "v0.5.10\n")      # not v0.5.9, and no tag that is no release
        self.assertEqual(self.sh("dev_branch").stdout, "dev\n")
        self.assertEqual(self.sh("update_channel").stdout, "release\n")
        for said, means in (("dev\n", "dev"), ("  dev \n", "dev"), ("release\n", "release"), ("banana\n", "release"),
                            ("", "release"), ("DEV\n", "release")):
            (self.t / "root/.xifo-channel").write_text(said)
            self.assertEqual(self.sh("update_channel").stdout.strip(), means, said)
        # GitHub out of reach: each says nothing (or its fallback) and none of them stops the setup
        (self.t / "remote/server.git").rename(self.t / "remote/gone.git")
        done = self.sh('a=$(newest_release); b=$(dev_branch); c=$(installed_version); echo "[$a][$b][$c]"')
        self.assertEqual(done.stdout, "[][dev][]\n")

    def test_a_new_phone_builds_the_newest_release(self):
        self.sh("first_defaults")
        self.assertEqual((self.t / "root/.xifo-channel").read_text(), "release\n")
        self.assertEqual((self.t / "root/.xifo-ip").read_text(), "127.0.0.1\n")       # Only this phone
        self.assertEqual(self.sh('echo "$(address_mode) $(resolve_address)"').stdout, "fixed 127.0.0.1\n")
        out = self.sh("get_source; get_launcher_kit").stdout
        self.assertIn("Downloading version v0.5.10 of the server", out)
        self.assertEqual(self.version(), "v0.5.10")
        self.assertEqual(self.installed(), "v0.5.10")
        self.assertEqual(git(self.srv, "rev-parse", "--is-shallow-repository"), "true")
        self.assertEqual(git(self.srv, "rev-list", "--count", "HEAD"), "1")            # one commit, not the history
        self.assertIn("submodule update --init --recursive --depth 1 navmeshes ximeshes",
                      (self.t / "submodule-calls").read_text())
        # the launcher's files are the same release's, and only the ones the phone uses
        self.assertEqual(self.kit_version(), "v0.5.10")
        kit = self.t / "root/xifo-kit"
        self.assertTrue((kit / "travel/fast_travel.lua").is_file())
        self.assertFalse((kit / "not_for_the_phone.txt").exists())
        # nothing newer has been released
        self.github_says("v0.5.10", 2)
        said = self.check()
        self.assertEqual({k: said[k] for k in ("ok", "channel", "branch", "current", "latest", "available", "auto",
                                               "autoStart", "running", "message")},
                         {"ok": True, "channel": "release", "branch": "release", "current": "v0.5.10",
                          "latest": "v0.5.10", "available": False, "auto": False, "autoStart": False,
                          "running": False, "message": ""})
        self.assertEqual(said["currentTime"], START + 2 * DAY)
        # work goes on without a release: still nothing for this phone
        self.commit_server("work-2", 4)
        self.publish()
        self.assertFalse(self.check()["available"])
        # a release: offered by its name, and installed by itself only when the owner switched that on
        self.commit_server("v0.6.0", 5)
        self.commit_kit("v0.6.0", 5)
        self.publish("v0.6.0")
        self.github_says("v0.6.0", 5)
        said = self.check()
        self.assertEqual((said["current"], said["latest"], said["available"], said["autoStart"], said["message"]),
                         ("v0.5.10", "v0.6.0", True, False, ""))
        self.assertEqual(said["latestTime"], START + 5 * DAY)        # GitHub's time is UTC, wherever the phone is
        self.assertEqual(self.ctl("update-config", "on"), {"ok": True, "auto": True, "channel": "release"})
        self.assertTrue(self.check()["autoStart"])
        # the update: the same steps again. What the owner changed in the server folder stays
        (self.srv / "settings").mkdir()
        (self.srv / "settings/network.lua").write_text("mine\n")
        (self.t / "root/.xifo-ip").write_text("tailscale\n")
        out = self.sh("first_defaults; get_source; get_launcher_kit").stdout
        self.assertIn("Getting version v0.6.0 of the server", out)
        self.assertEqual((self.version(), self.installed(), self.kit_version()), ("v0.6.0", "v0.6.0", "v0.6.0"))
        self.assertEqual((self.srv / "settings/network.lua").read_text(), "mine\n")
        self.assertEqual((self.t / "root/.xifo-ip").read_text(), "tailscale\n")       # the owner's choice stands
        self.assertEqual((self.t / "root/.xifo-channel").read_text(), "release\n")
        said = self.check()
        self.assertEqual((said["current"], said["latest"], said["available"]), ("v0.6.0", "v0.6.0", False))
        self.assertEqual(self.sh('echo "XIFO_UPDATE_DONE $(installed_version)"').stdout, "XIFO_UPDATE_DONE v0.6.0\n")

    def test_a_server_from_before_keeps_following_the_newest_work(self):
        # a phone that XIFO Server itself set up: the newest work, found on the Wi-Fi each start
        git(self.t, "clone", "-q", "--depth", "1", f"file://{self.t}/remote/server.git", str(self.srv))
        self.assertEqual(self.version(), "work-1")
        self.sh("first_defaults")
        self.assertEqual((self.t / "root/.xifo-channel").read_text(), "dev\n")
        self.assertFalse((self.t / "root/.xifo-ip").exists())
        self.assertEqual(self.sh('echo "$(address_mode)"').stdout, "auto\n")
        self.assertEqual(self.ctl("update-config"), {"ok": True, "auto": False, "channel": "dev"})
        tip = git(self.server, "rev-parse", "HEAD")
        said = self.check()
        self.assertEqual((said["channel"], said["branch"], said["current"], said["latest"], said["available"]),
                         ("dev", "dev", tip[:7], tip[:7], False))
        # new work is offered at once, with what it is about
        new = self.commit_server("work-2", 4)
        self.commit_kit("newer", 4)
        self.publish()
        self.github_says(new, 4, "Squads: a fix")
        said = self.check()
        self.assertEqual((said["current"], said["latest"], said["available"], said["message"], said["latestTime"]),
                         (tip[:7], new[:7], True, "Squads: a fix", START + 4 * DAY))
        out = self.sh("first_defaults; get_source; get_launcher_kit").stdout
        self.assertIn("Pulling the latest server code", out)
        self.assertEqual((self.version(), self.installed(), self.kit_version()), ("work-2", new[:7], "newer"))
        half = self.check(built=False)               # the new files without their programs: still an update to do
        self.assertTrue(half["available"])
        self.assertIn("did not finish", half["message"])
        self.assertFalse(self.check()["available"])

    def test_switching_never_goes_backwards(self):
        git(self.t, "clone", "-q", "--depth", "1", f"file://{self.t}/remote/server.git", str(self.srv))
        self.sh("first_defaults")
        held = git(self.srv, "rev-parse", "--short", "HEAD")
        # the owner asks for released versions while the phone holds work from after the newest release
        self.assertEqual(self.ctl("update-channel", "release"), {"ok": True, "channel": "release"})
        self.assertEqual(self.ctl("update-channel"), {"ok": True, "channel": "release"})
        self.github_says("v0.5.10", 2)
        said = self.check()
        self.assertEqual((said["channel"], said["current"], said["latest"], said["available"]),
                         ("release", held, "v0.5.10", False))
        out = self.sh("get_source; get_launcher_kit").stdout
        self.assertIn("holds newer work than the newest released version (v0.5.10)", out)
        self.assertEqual((self.version(), self.installed(), self.kit_version()), ("work-1", held, "newest"))
        # the next release is newer than what it holds: now it moves, and stays on releases
        self.commit_server("v0.6.0", 5)
        self.commit_kit("v0.6.0", 5)
        self.publish("v0.6.0")
        self.assertFalse(self.check()["available"])        # GitHub has not said when v0.6.0 was made: not offered
        self.github_says("v0.6.0", 5)
        said = self.check()
        self.assertEqual((said["current"], said["latest"], said["available"]), (held, "v0.6.0", True))
        self.sh("get_source; get_launcher_kit")
        self.assertEqual((self.version(), self.installed(), self.kit_version()), ("v0.6.0", "v0.6.0", "v0.6.0"))
        # and back to the newest work, from a folder that sits on a release
        new = self.commit_server("work-3", 6)
        self.publish()
        self.assertEqual(self.ctl("update-channel", "dev"), {"ok": True, "channel": "dev"})
        said = self.check()
        self.assertEqual((said["channel"], said["branch"], said["latest"], said["available"]), ("dev", "dev", new[:7], True))
        self.sh("get_source; get_launcher_kit")
        self.assertEqual((self.version(), self.installed()), ("work-3", new[:7]))
        self.assertFalse(self.check()["available"])
        # only the two words are taken
        self.assertEqual(self.ctl("update-channel", "banana", ok=False), {"ok": False, "error": "release or dev"})
        self.assertEqual(self.ctl("update-channel"), {"ok": True, "channel": "dev"})

    def test_a_release_folder_made_by_a_fresh_setup_switches_too(self):
        self.sh("first_defaults; get_source")                     # a clone that sits on the release itself
        self.assertEqual(git(self.srv, "rev-parse", "--abbrev-ref", "HEAD"), "HEAD")
        self.ctl("update-channel", "dev")
        tip = git(self.server, "rev-parse", "HEAD")
        said = self.check()
        self.assertEqual((said["branch"], said["current"], said["latest"], said["available"]),
                         ("dev", git(self.srv, "rev-parse", "HEAD")[:7], tip[:7], True))
        self.sh("get_source")
        self.assertEqual((self.version(), self.installed()), ("work-1", tip[:7]))

    def test_without_the_internet(self):
        self.sh("first_defaults")
        (self.t / "remote/server.git").rename(self.t / "remote/gone.git")
        done = self.sh("get_source", ok=False)
        self.assertEqual(done.returncode, 1)
        self.assertIn("Couldn't reach GitHub to find the newest released version.", done.stderr)
        self.assertFalse(self.srv.exists())
        # a phone that is set up says so in the pages' words, and the update check changes nothing
        (self.t / "remote/gone.git").rename(self.t / "remote/server.git")
        self.sh("get_source; get_launcher_kit")
        (self.t / "remote/server.git").rename(self.t / "remote/gone.git")
        (self.t / "remote/kit.git").rename(self.t / "remote/gone-kit.git")
        self.assertEqual(self.check(ok=False), {"ok": False, "error": "Could not reach GitHub to check for updates."})
        done = self.sh("get_launcher_kit")
        self.assertIn("keeping the ones from last time", done.stderr)
        self.assertEqual((self.version(), self.kit_version()), ("v0.5.10", "v0.5.10"))

    def test_the_launchers_files_fall_back_to_the_newest(self):
        # a release of the server that the launcher's repository has no tag for
        git(self.t / "remote/kit.git", "tag", "-d", "v0.5.10")
        self.sh("first_defaults; get_source; get_launcher_kit")
        self.assertEqual((self.installed(), self.kit_version()), ("v0.5.10", "newest"))

    def test_pause_lock_blocks_ip_and_coop_changes(self):
        import fcntl
        state = self.t / "root/xifo-state"
        state.mkdir(parents=True, exist_ok=True)
        with (state / "pause.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                for cmd in (("ip", "auto"), ("coop", "set", "hosting", "true")):
                    said = self.ctl(*cmd, ok=False)
                    self.assertFalse(said["ok"], cmd)
                    self.assertIn("Resume the game", said["error"])
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    def test_the_script_xifo_server_carries_is_untouched_by_this(self):
        """The same stand-ins with UnNamedKiller's own script: the newest work, as before."""
        self.script(xifoserver.phone_setup(edited=False))
        self.assertEqual(self.sh('echo "$(address_mode)"').stdout, "auto\n")
        self.sh("get_source; get_launcher_kit")
        self.assertEqual((self.version(), self.kit_version()), ("work-1", "newest"))
        self.assertFalse((self.t / "root/.xifo-channel").exists())
        self.assertEqual(self.ctl("update-config"), {"ok": True, "auto": False})
        self.assertEqual(self.ctl("update-channel", ok=False), {"ok": False, "error": "unknown command"})


if __name__ == "__main__":
    for tool in ("bash", "git", "curl", "python3"):
        if not shutil.which(tool):
            raise SystemExit(f"Needs {tool} on PATH")
    unittest.main()
