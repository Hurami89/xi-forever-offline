"""Run with a clean XI on Anything checkout at the kit's pinned revision.

    python3 android/game/tests/test_settings_relogin.py path/to/xi-on-anything

Compile the actual sign-in path selection, display editor, gamepad editor,
and registry writer. Each simulated relaunch is a fresh process.
"""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import test_keyboard_roundtrip as keys

ROOT = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else None


def program(root):
    # The existing keyboard fixture checks the input blobs against the pinned client.
    base = keys.program(root).split("#define FFXI_MOBILE 1")[0]
    host = keys.apply.keyboard((root / keys.apply.HOST).read_bytes().decode())
    display = keys.apply.display((root / keys.apply.DISPLAY).read_bytes().decode())
    registry = (root / keys.apply.REGISTRY).read_bytes().decode()

    def excerpt(src, start, end):
        a = src.index(start)
        return src[a:src.index(end, a)]

    # Inject a truncated write and the matching stream failure. Cover the
    # buffered case where C notices the write failure only during close.
    base = base.replace('static void save(void)\n{', r"""
static int fault;
static int test_close(FILE *stream) {
    int result = fclose(stream);
    return fault == 2 ? EOF : result;
}
#define fclose test_close
#define ferror(f) (fault == 1)
static void save(void)
{""", 1)
    base = base.replace('save_key(f, &g_roots[r], ROOT_NAMES[r]);',
                        'if (!fault) save_key(f, &g_roots[r], ROOT_NAMES[r]);', 1)
    base = base.replace('int reg_get_string(', '#undef fclose\n#undef ferror\nint reg_get_string(', 1)
    start = host.index("g_signin_window = sr.window;")
    sign_in = excerpt(host[start:], "\t\t\tif (!nfinals", "\t\t\t/*")
    return "#define FFXI_MOBILE 1\n#define __ANDROID__ 1\n#include <errno.h>\n" + base + registry[registry.index("int reg_get_dword"):] + r"""
#ifdef _WIN32
#define SDL_strncasecmp _strnicmp
#else
#include <strings.h>
#define SDL_strncasecmp strncasecmp
#endif
static int SDL_RenamePath(const char *from, const char *to) { plat_rename(from, to); return 1; }
static int g_win_w=1280, g_win_h=720, g_menu_w=1024, g_menu_h=576, g_mode, g_bg=4096;
static char g_settings_reg[1100];
""" + excerpt(display, "static int xifo_game_section(", "static void save(void)\n{") + \
        excerpt(display, "static int settings_dword(", "static void res_add(") + r"""
#define reg_load_final(path) load(path)
#define reg_init(files, count, path) do { strcpy(g_overlay, path); load(path); } while (0)
static void boot(int signin, int explicit_file) {
    const char *overlay = "./settings.reg", *data_dir = ".";
    const char plat_path_sep = '/';
    const char *finals[8];
    unsigned nfinals = 0;
    if (explicit_file) finals[nfinals++] = "./override.reg";
    if (signin) {
        struct { const char *settings_reg; } sr = {"./settings.reg"};
""" + sign_in + r"""
    }
    reg_set_string(PAD_KEY, "padsin000", PAD_DEFAULT);
    reg_set_dword(PAD_KEY, "0034", 3);
""" + excerpt(host, "\tstatic char display_reg[1100];", "#ifdef FFXI_WII") + r"""
    if (nfinals) strcpy(g_settings_reg, finals[nfinals-1]);
    soft_keyboard_off();
    g_mode = settings_dword("0034", 1);
}
int main(int argc, char **argv) {
    int action = atoi(argv[1]);
    boot(action == 1 || action == 5 || action == 6, action == 5);
    if (action == 1 || action == 0) {
        g_mode = 1;
        save_display();
        pad_set(25, 10); /* saving a keyboard edit flushes the entire registry */
        pad_set(7, 6);
    } else if (action == 2 || action == 6) {
        if (g_mode != 1) return 71;
        if (pad_get(25) != 10 || pad_get(7) != 6) return 72;
    } else if (action == 3 || action == 4) {
        fault = action - 2;
        reg_flush();
    } else if (action == 5 && (g_mode != 0 || strcmp(g_settings_reg, "./override.reg"))) return 73;
    return 0;
}
"""


class Relogin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build = tempfile.TemporaryDirectory()
        cls.addClassCleanup(build.cleanup)
        (Path(build.name) / "relogin.c").write_text(program(ROOT), encoding="utf-8")
        cls.exe = Path(build.name) / ("relogin.exe" if os.name == "nt" else "relogin")
        if shutil.which("cl"):
            cmd = ["cl", "/nologo", "/std:c11", "/D_CRT_SECURE_NO_WARNINGS", "relogin.c"]
        else:
            cmd = [os.environ.get("CC", "cc"), "-std=gnu11", "relogin.c", "-o", str(cls.exe), "-lm"]
        subprocess.run(cmd, cwd=build.name, check=True)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.settings = self.folder / "settings.reg"

    def run_steps(self, *actions):
        for step in actions:
            result = subprocess.run([str(self.exe), str(step)], cwd=self.folder, capture_output=True)
            self.assertEqual(result.returncode, 0, (step, result.stderr))

    def test_other_world_then_login(self):
        self.run_steps(1, 6, 2)

    def test_direct_then_other_world(self):
        self.run_steps(0, 2, 6)

    def test_explicit_settings_still_win(self):
        self.run_steps(0)
        (self.folder / "override.reg").write_text(
            "REGEDIT4\n" + r"[HKEY_LOCAL_MACHINE\SOFTWARE\PlayOnlineUS\SquareEnix\FinalFantasyXI]"
            + '\n"0034"=dword:00000000\n', encoding="ascii")
        self.run_steps(5, 2)

    def check_error(self, action):
        self.run_steps(0)
        good = self.settings.read_bytes()
        self.run_steps(action)
        self.assertEqual(self.settings.read_bytes(), good)
        self.assertFalse((self.folder / "settings.reg.tmp").exists())
        self.run_steps(2)

    def test_stream_error(self):
        self.check_error(3)

    def test_close_error(self):
        self.check_error(4)


if __name__ == "__main__":
    if ROOT is None:
        raise SystemExit(__doc__)
    unittest.main()
