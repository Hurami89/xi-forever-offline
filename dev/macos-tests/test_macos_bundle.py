"""Bundling Homebrew's files, with stand-ins for Apple's tools. No Homebrew and no Mac needed."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import macos_bundle as mb

MACHO = bytes.fromhex("cffaedfe") + b"\n"


class Bundle(unittest.TestCase):
    """A stand-in Mach-O file is the magic number, then lines: "id NAME", "rpath PATH" and "needs NAME"."""
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.brew = self.root / "homebrew"
        self.signed = []
        self.enterContext(mock.patch.object(mb, "_run", side_effect=self.tool))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.ssl = self.library("openssl@3", "libssl.3.dylib", needs=[self.library("openssl@3", "libcrypto.3.dylib")])

    def macho(self, path, *lines):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(MACHO + "\n".join(lines).encode())
        return str(path)

    def library(self, package, file, needs=(), rpath=()):
        folder = self.brew / "Cellar" / package / "1.0"
        self.macho(folder / "lib" / file, f"id {self.brew}/opt/{package}/lib/{file}",
                   *(f"rpath {r}" for r in rpath), *(f"needs {n}" for n in needs))
        (folder / "LICENSE").write_text("license of " + package)
        (self.brew / "opt").mkdir(exist_ok=True)
        link = self.brew / "opt" / package
        if not link.is_symlink():
            link.symlink_to(folder, target_is_directory=True)
        return f"{self.brew}/opt/{package}/lib/{file}"

    def tool(self, *command):
        path = Path(command[-1])
        lines = path.read_bytes()[len(MACHO):].decode().splitlines()
        find = lambda word: [line[len(word) + 1:] for line in lines if line.startswith(word + " ")]
        if command[:2] == ("otool", "-D"):
            return "\n".join([f"{path}:"] + find("id"))
        if command[:2] == ("otool", "-L"):
            names = find("id") + ["/usr/lib/libSystem.B.dylib", "/System/Library/Frameworks/X"] + find("needs")
            return "\n".join([f"{path}:"] + [f"\t{n} (compatibility version 1.0.0, current version 1.0.0)" for n in names])
        if command[:2] == ("otool", "-l"):
            return "\n".join(f"      cmd LC_RPATH\n  cmdsize 32\n     path {r} (offset 12)" for r in find("rpath"))
        if command[0] == "install_name_tool":
            args, text = list(command[1:-1]), "\n".join(lines)
            while args:
                if args.pop(0) == "-change":
                    old, new = args.pop(0), args.pop(0)
                    text = text.replace(f"needs {old}", f"needs {new}")
                else:
                    text = text.replace("id " + find("id")[0], "id " + args.pop(0))
            path.write_bytes(MACHO + text.encode())
            return ""
        self.assertEqual(command[:4], ("codesign", "--force", "--sign", "-"))
        self.signed.append(path.name)
        return ""

    def test_server_programs_and_every_library_below_them(self):
        self.library("brotli", "libbrotlicommon.1.dylib")
        enc = self.library("brotli", "libbrotlienc.1.dylib", ["@rpath/libbrotlicommon.1.dylib"], ["@loader_path/../lib"])
        original = self.macho(self.root / "server" / "xi_world", f"needs {self.ssl}", f"needs {enc}")
        before = Path(original).read_bytes()
        out = self.root / "XI out"
        names = mb.server(str(self.root / "server"), ["xi_world"], str(out))
        self.assertEqual(names, ["libbrotlicommon.1.dylib", "libbrotlienc.1.dylib", "libcrypto.3.dylib", "libssl.3.dylib"])
        self.assertEqual(Path(original).read_bytes(), before)
        self.assertEqual(mb.needed(str(out / "xi_world")), ["@loader_path/lib/libssl.3.dylib", "@loader_path/lib/libbrotlienc.1.dylib"])
        self.assertEqual(mb.needed(str(out / "lib" / "libssl.3.dylib")), ["@loader_path/libcrypto.3.dylib"])
        self.assertCountEqual(self.signed, ["xi_world"] + names)
        self.assertEqual((out / "licenses" / "openssl@3" / "LICENSE").read_text(), "license of openssl@3")

    def test_missing_library_and_two_with_one_name(self):
        self.macho(self.root / "server" / "xi_map", "needs /opt/none/libgone.1.dylib")
        with self.assertRaisesRegex(RuntimeError, "xi_map needs /opt/none/libgone.1.dylib"):
            mb.server(str(self.root / "server"), ["xi_map"], str(self.root / "a"))
        other = self.library("other", "libssl.3.dylib")
        self.macho(self.root / "server" / "xi_map", f"needs {self.ssl}", f"needs {other}")
        with self.assertRaisesRegex(RuntimeError, "Two different libraries"):
            mb.server(str(self.root / "server"), ["xi_map"], str(self.root / "b"))

    def test_database_programs_script_data_and_license(self):
        keg = self.brew / "Cellar" / "mariadb" / "12.1.2"
        for name in mb.DATABASE:
            self.macho(keg / "bin" / name, f"needs {self.ssl}")
        (keg / "bin" / "mariadb-install-db").write_bytes(b"#!/bin/sh\n")
        out = self.root / "lib" / "mariadb-macos"
        with self.assertRaisesRegex(RuntimeError, "data files"):
            mb.mariadb(str(keg), str(out))
        with self.assertRaisesRegex(RuntimeError, "not empty"):
            mb.mariadb(str(keg), str(out))
        (keg / "share" / "mysql" / "english").mkdir(parents=True)
        (keg / "share" / "mysql" / "english" / "errmsg.sys").write_bytes(b"messages")
        with self.assertRaisesRegex(RuntimeError, "license"):
            mb.mariadb(str(keg), str(self.root / "second"))
        (keg / "COPYING").write_text("GPL")
        out = self.root / "third"
        self.assertEqual(mb.mariadb(str(keg), str(out)), ["libcrypto.3.dylib", "libssl.3.dylib"])
        self.assertEqual(mb.needed(str(out / "bin" / "mariadbd")), ["@loader_path/../lib/libssl.3.dylib"])
        self.assertEqual((out / "bin" / "mariadb-install-db").read_bytes(), b"#!/bin/sh\n")
        self.assertTrue((out / "share" / "mysql" / "english" / "errmsg.sys").is_file())
        self.assertEqual((out / "licenses" / "mariadb" / "COPYING").read_text(), "GPL")
        (keg / "bin" / "resolveip").unlink()
        with self.assertRaisesRegex(RuntimeError, "resolveip"):
            mb.mariadb(str(keg), str(self.root / "fourth"))


if __name__ == "__main__":
    unittest.main()
