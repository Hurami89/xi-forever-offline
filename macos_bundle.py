"""Puts the Homebrew programs and libraries the Mac build needs inside the download, so Mac players need no Homebrew.
Used on a Mac by the Apple preview workflow. Nothing in Homebrew's own folders is changed: every file is a copy.

    python macos_bundle.py mariadb /opt/homebrew/opt/mariadb lib/mariadb-macos
        the database programs a player's launcher runs, their data files and their libraries
    package_server.py --platform macos calls server() for the five server programs and their libraries

A Mac program names each library it loads by its full path. In the copies those paths start at the program itself
(@loader_path), and each changed file is signed again (ad hoc), because an Apple silicon Mac refuses to run a file whose
signature no longer fits. No Apple account is involved, and it is not a notarization.
"""
import os
import shutil
import subprocess
import sys

SYSTEM = ("/usr/lib/", "/System/")
# what launcher_setup.py runs, and the three helpers mariadb-install-db itself needs
DATABASE = ("mariadbd", "mariadb", "mariadb-admin", "mariadb-dump", "mariadb-install-db", "my_print_defaults", "resolveip")
LICENSES = ("license", "licence", "copying", "copyright", "notice")
MACHO = (bytes.fromhex("cffaedfe"), bytes.fromhex("cafebabe"), bytes.fromhex("cafebabf"))


def _run(*command):
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"{command[0]} failed: {(done.stderr or done.stdout).strip()[-400:]}")
    return done.stdout


def is_macho(path):
    with open(path, "rb") as handle:
        return handle.read(4) in MACHO


def needed(path):
    """The library names written in a Mac program or library, without its own name and without macOS's libraries."""
    own = {line.strip() for line in _run("otool", "-D", path).splitlines()[1:]}
    names = [line.split(" (compatibility")[0].strip() for line in _run("otool", "-L", path).splitlines()[1:]]
    return [n for n in dict.fromkeys(names) if n and n not in own and not n.startswith(SYSTEM)]


def rpaths(path):
    found, lines = [], [line.strip() for line in _run("otool", "-l", path).splitlines()]
    for at, line in enumerate(lines):
        if line == "cmd LC_RPATH":
            found += [x[5:].split(" (offset")[0] for x in lines[at + 1:at + 4] if x.startswith("path ")]
    return found


def locate(name, source):
    """Where the library `name`, asked for by the original file `source`, is on this Mac."""
    folder = os.path.dirname(os.path.realpath(source))

    def full(text):
        for mark in ("@loader_path", "@executable_path"):
            if text.startswith(mark):
                return folder + text[len(mark):]
        return text

    tries = [os.path.join(full(r), name[len("@rpath/"):]) for r in rpaths(source)] if name.startswith("@rpath/") else [full(name)]
    for path in tries:
        if os.path.isabs(path) and os.path.isfile(path):
            return os.path.realpath(path)
    raise RuntimeError(f"{os.path.basename(source)} needs {name}, which isn't installed here.")


def copy(source, target):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.copyfile(source, target)              # the file itself, never a link
    os.chmod(target, 0o755)


def copy_licenses(source, into):
    """The license files of the Homebrew package that a file came from (<package>/<version>/LICENSE...)."""
    folder = os.path.dirname(os.path.realpath(source))
    for _ in range(4):
        names = [n for n in sorted(os.listdir(folder)) if n.lower().startswith(LICENSES) and os.path.isfile(os.path.join(folder, n))]
        if names:
            package = os.path.basename(os.path.dirname(folder))
            os.makedirs(os.path.join(into, package), exist_ok=True)
            for n in names:
                shutil.copyfile(os.path.join(folder, n), os.path.join(into, package, n))
            return True
        folder = os.path.dirname(folder)
    return False


def bundle(programs, lib, licenses):
    """programs: {original: copy to make}. Copies them and every library they need, however deep, into `lib`, points
    all of them at the copies, signs them, and checks that nothing outside macOS is still asked for.
    Returns the libraries' file names."""
    libraries, copies, todo, unlicensed = {}, {}, [], []
    for source, target in programs.items():
        copy(source, target)
        if is_macho(target):                     # (mariadb-install-db is a shell script)
            copies[target] = os.path.realpath(source)
            todo.append(target)
    links = {}
    while todo:
        target = todo.pop()
        for name in needed(target):
            found, file = locate(name, copies[target]), os.path.basename(name)
            if libraries.setdefault(file, found) != found:
                raise RuntimeError(f"Two different libraries are called {file}: {libraries[file]} and {found}")
            links.setdefault(target, {})[name] = file
            into = os.path.join(lib, file)
            if into not in copies:
                copy(found, into)
                copies[into] = found
                todo.append(into)
                if not copy_licenses(found, licenses):
                    unlicensed.append(file)
    for target in sorted(copies):
        changes = []
        for name, file in links.get(target, {}).items():
            near = os.path.relpath(os.path.join(lib, file), os.path.dirname(target))
            changes += ["-change", name, "@loader_path/" + near]
        if os.path.dirname(target) == os.path.abspath(lib) or os.path.dirname(target) == lib:
            changes += ["-id", "@loader_path/" + os.path.basename(target)]
        if changes:
            _run("install_name_tool", *changes, target)
            _run("codesign", "--force", "--sign", "-", target)
        left = [n for n in needed(target) if not n.startswith("@loader_path/")]
        if left:
            raise RuntimeError(f"{os.path.basename(target)} still needs {', '.join(left)}")
    for file in unlicensed:
        print(f"WARNING: no license file found for {file}.")
    return sorted(libraries)


def server(folder, names, out):
    """The five server programs, each looking for its libraries in lib/ beside it. The server folder isn't changed."""
    return bundle({os.path.join(folder, n): os.path.join(out, n) for n in names},
                  os.path.join(out, "lib"), os.path.join(out, "licenses"))


def mariadb(prefix, out):
    """The database: the programs the launcher runs, their messages and system tables, and their libraries."""
    prefix = os.path.realpath(prefix)
    if os.path.exists(out) and os.listdir(out):
        raise RuntimeError(f"{out} is not empty: remove it first.")
    missing = [n for n in DATABASE if not os.path.isfile(os.path.join(prefix, "bin", n))]
    if missing:
        raise RuntimeError(f"No {', '.join(missing)} in {os.path.join(prefix, 'bin')}.")
    libs = bundle({os.path.join(prefix, "bin", n): os.path.join(out, "bin", n) for n in DATABASE},
                  os.path.join(out, "lib"), os.path.join(out, "licenses"))
    shares = 0
    for name in ("mysql", "mariadb"):            # errmsg.sys in every language, the character sets, the system tables
        source = os.path.join(prefix, "share", name)
        if not os.path.isdir(source):
            continue
        for root, _dirs, files in os.walk(source):
            for file in files:
                path = os.path.join(root, file)
                target = os.path.join(out, "share", name, os.path.relpath(path, source))
                if os.path.isfile(path):
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    shutil.copyfile(path, target)
                    shares += 1
    if not shares:
        raise RuntimeError(f"No database data files in {os.path.join(prefix, 'share')}.")
    if not copy_licenses(os.path.join(prefix, "bin", "mariadbd"), os.path.join(out, "licenses")):
        raise RuntimeError("MariaDB's license file was not found.")
    return libs


def main(argv):
    if len(argv) != 3 or argv[0] != "mariadb":
        print(__doc__)
        return 2
    libs = mariadb(argv[1], os.path.abspath(argv[2]))
    print(f"Database put in {argv[2]}, with {len(libs)} libraries: " + ", ".join(libs))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
