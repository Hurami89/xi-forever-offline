"""The window mode chosen in the game is still there at the next start (apply.py: display).

  python3 android/game/tests/test_display_roundtrip.py <clean XI on Anything checkout at the pinned revision>

It takes the checkout's host/modern.c, adds the overlay's fix, and compiles the client's own code that writes and
reads the display settings for this machine. Only the file swap and the older setting it falls back to are stand-ins.
The checkout is not changed, and no phone or screen is involved. By way of Codex, 27 December 2026.
"""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import apply  # noqa: E402

ROOT = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else None


def compile_program(folder):
    source = (ROOT / "host/modern.c").read_bytes()
    if apply.blob(source) != apply.BLOBS[apply.DISPLAY]:
        raise SystemExit("Expected a clean checkout at the pinned revision")
    source = source.decode("utf-8") if os.environ.get("XIFO_TEST_OLD") else apply.display(source.decode("utf-8"))

    def function(signature, following):
        begin = source.index(signature)
        return source[begin:source.index(following, begin)]

    program = r"""
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <math.h>
#define FFXI_MOBILE 1
#define __ANDROID__ 1
static int g_display_live, g_now_w, g_now_h, g_host_touched;
static float g_ui_aspect, transform;
static void user32_set_ui_aspect(float v) { transform = v; }
typedef struct { int n, w[2], h[2]; float v[2]; } List;
static List g_res, g_scale;
#ifdef _WIN32
#include <windows.h>
#endif
static char g_settings_reg[] = "sample.reg";
#define PAD_KEY "game"
static uint32_t registry[40];
static int flushed, written;
static void reg_set_dword(const char *path, const char *name, uint32_t value) {
    registry[atoi(name)] = value;
    ++written;
}
static void reg_flush(void) { ++flushed; }
static int g_win_w=1280, g_win_h=720, g_menu_w=1024, g_menu_h=576, g_mode, g_bg=4096;
static int fail_replace;
static int reg_get_dword(const char *path, const char *name, uint32_t *value) {
    if (!g_settings_reg[0]) { *value = registry[atoi(name)]; return 1; }
    if (strcmp(name, "0034")) return 0;
    *value = 3;
    return 1;
}
static int SDL_RenamePath(const char *tmp, const char *dst) {
    if (fail_replace) return 0;
#ifdef _WIN32
    return MoveFileExA(tmp, dst, MOVEFILE_REPLACE_EXISTING) != 0;
#else
    return rename(tmp, dst) == 0;
#endif
}
"""
    if "static int xifo_game_section(" in source:
        program += """
#ifdef _WIN32
#define SDL_strncasecmp _strnicmp
#else
#include <strings.h>
#define SDL_strncasecmp strncasecmp
#endif
"""
        program += function("static int xifo_game_section(", "static void save_display(void)\n{")
    program += function("static void save_display(void)\n{", "static void save(void)\n{")
    program += function("static int settings_dword(", "static void res_add(")
    program += r"""
"""
    program += function("static void menu_size(", "static void list_set(")
    program += function("void modern_window_size(", "/*\n * Applies the window")
    # Exercise the actual compositor callback and after-present path, with
    # no device memory. Record only the sizes passed to the two targets.
    program += r"""
#define FFXI_MODERN 1
#define frametrace_presented() ((void)0)
#define d3d8_window() 1u
static int client_w, client_h, window_mode;
static void user32_set_window(uint32_t hwnd, int mode, int w, int h) {
    /* Mode 3 substitutes the physical desktop. Mode 2 uses the requested
       borderless client dimensions. The drawable stays full screen. */
    window_mode = mode;
    client_w = mode == 3 ? 2400 : w;
    client_h = mode == 3 ? 1080 : h;
}
#define rd32(...) 0u
#define rd8(...) 0
#define wr32(...) ((void)0)
#define wr16(...) ((void)0)
#define guest_thiscall(...) ((void)0)
static int back_w, back_h, target_w, target_h, fail_resize, attempts;
static int d3d8_resize(uint32_t w, uint32_t h) {
    ++attempts;
    if (fail_resize) { --fail_resize; return 0; }
    back_w = (int)w; back_h = (int)h; return 1;
}
static void menu_apply(int w, int h) { target_w = w; target_h = h; }
"""
    program += function("static void display_apply(void)\n{", "/*\n * The game's own character shadows")
    program += "static void select_shape(float v) {\n"
    program += function("\t\tg_ui_aspect = v;\n", '\t} else if (!strcmp(r->key, "@renderer"))')
    program += r"""
}
int main(int argc, char **argv) {
    if (argc != 3) return 1;
    if (!strcmp(argv[1], "touch") || !strcmp(argv[1], "saved_touch")) {
        g_mode = atoi(argv[2]);
        if (!strcmp(argv[1], "saved_touch")) {
            g_win_w=2280; g_win_h=1026; g_menu_w=1140; g_menu_h=512;
        }
        modern_window_size(2280, 1026, 1140, 512);
        display_apply();
        if (client_w != 2280 || client_h != 1026 || back_w != client_w || back_h != client_h) return 95;
        if (g_mode != atoi(argv[2]) || window_mode != (g_mode == 3 ? 2 : g_mode)) return 96;
        /* Render to the safe area and invert the mapping at both edges.
           ImGui uses the back buffer divided by the add-on scale. */
        for (int i = 0; i <= 10; ++i) {
            float x = i * 110.0f, tap = 54 + x * 2 * 2300 / back_w;
            float hit = (tap - 54) * client_w / 2300 / 2;
            if (fabsf(hit - x) > 0.01f) return 97;
        }
        modern_window_size(2280, 1026, 1140, 512);
        display_apply();
        if (attempts != 1) return 98;
    } else if (!strcmp(argv[1], "fit_resume")) {
        /* display_fit_frame uses modern_window_size only when the surface
           changes. No compositor callback follows a failed first resize. */
        g_mode = 1;
        fail_resize = atoi(argv[2]);
        modern_window_size(1440, 1080, 960, 720);
        for (int i = 0; i < 8; ++i) display_apply();
        if (attempts != 3 || g_display_live) return 101;
        if (atoi(argv[2]) == 2 && (back_w != 1440 || back_h != 1080 ||
            target_w != 960 || target_h != 720 || window_mode != 1)) return 102;
        if (atoi(argv[2]) > 2 && (back_w || target_w)) return 103;
    } else if (!strcmp(argv[1], "resume")) {
        fail_resize = 1;
        window_resized(1, 1280, 720);
        display_apply();
        if (back_w || target_w || !g_display_live) return 71;
        display_apply();
        if (back_w != 1280 || back_h != 720 || target_w != 1024 || target_h != 576) return 72;
        display_apply();
        if (attempts != 2 || g_display_live) return 73;
    } else if (!strcmp(argv[1], "abandon")) {
        fail_resize = 50;
        window_resized(1, 1280, 720);
        for (int i=0; i<10; ++i) display_apply();
        if (attempts != 3 || g_display_live || target_w) return 74;
        window_resized(1, 1280, 720);
        display_apply();
        window_resized(1, 1920, 1080);
        fail_resize = 0;
        display_apply();
        if (back_w != 1920 || back_h != 1080 || attempts != 5 || g_display_live) return 75;
    } else if (!strcmp(argv[1], "transient")) {
        window_resized(1, 1280, 720);
        window_resized(1, 0, 0);
        window_resized(1, 1024, 0);
        window_resized(2, 1920, 1080);
        display_apply();
        if (back_w != 1280 || back_h != 720 || g_display_live) return 41;
        window_resized(1, 0, 900);
        if (g_display_live) return 42;
        window_resized(1, 1920, 1080);
        display_apply();
        if (back_w != 1920 || back_h != 1080) return 43;
    } else if (!strcmp(argv[1], "compositor")) {
        g_win_w = 1280; g_win_h = 960; g_menu_w = 800; g_menu_h = 600;
        g_scale.n = 2; g_scale.v[0] = 1.5f; g_scale.v[1] = 1.75f;
        g_ui_aspect = 4.0f / 3.0f;
        window_resized(1, 1366, 768);
        display_apply();
        if (target_w != 640 || target_h != 480) return 44;
        if (g_menu_w != 800 || g_menu_h != 600) return 45;
        /* A 1.5x step rounded to even pixels stays exactly 1.5x. */
        g_win_h = 800; g_menu_h = 534; g_ui_aspect = 0;
        window_resized(1, 1920, 1080);
        display_apply();
        if (target_w != 1280 || target_h != 720) return 46;
    } else if (!strcmp(argv[1], "early")) {
        g_scale.n = 0;
        g_win_h = 1080; g_menu_h = 720;
        window_resized(1, 1280, 720);
        display_apply();
        if (target_w != 854 || target_h != 480) return 47;
    } else if (!strcmp(argv[1], "resize")) {
        g_scale.n = 2; g_scale.v[0] = 1.0f; g_scale.v[1] = 1.5f;
        g_win_w = 1920; g_win_h = 1080; g_menu_w = 1280; g_menu_h = 720;
        modern_window_size(1280, 720, 0, 0);
        if (g_menu_w != 854 || g_menu_h != 480 || !g_display_live) return 31;
        modern_window_size(1920, 1080, 0, 0);
        if (g_menu_w != 1280 || g_menu_h != 720) return 32;
        g_display_live = 0;
        modern_window_size(0, 0, 0, 0);
        if (g_win_w != 1920 || g_display_live) return 33;
    } else if (!strcmp(argv[1], "refit")) {
        g_ui_aspect = 4.0f / 3.0f;
        modern_window_size(1920, 1080, 1280, 720);
        if (g_menu_w != 960 || g_menu_h != 720 || !g_display_live) return 34;
        g_display_live = 0;
        modern_window_size(1920, 1080, 1280, 720);
        if (g_display_live) return 35;
        modern_window_size(1920, 1080, 1024, 600);
        if (g_menu_w != 800 || g_menu_h != 600 || !g_display_live) return 36;
    } else if (!strcmp(argv[1], "shape")) {
        g_win_w = 1920; g_win_h = 1080; g_mode = 3;
        g_menu_w = 1280; g_menu_h = 720;
        select_shape(4.0f / 3.0f);
        if (g_menu_w != 960 || g_menu_h != 720 || !g_display_live) return 21;
        if (settings_dword("0037", 0) != 960 || settings_dword("0038", 0) != 720) return 22;
        g_display_live = 0;
        select_shape(0);
        if (g_menu_w != 1280 || g_menu_h != 720 || !g_display_live) return 23;
        if (settings_dword("0037", 0) != 1280 || settings_dword("0034", 0) != 3) return 24;
        if (transform != 0 || g_win_w != 1920 || g_win_h != 1080 || !g_host_touched) return 25;
        /* A 4:3 panel cannot expand to 16:9. Keep a compositor override and
           a fitted size (scale between steps), including when the width matches. */
        g_now_w = 1024; g_win_w = 1280; g_win_h = 960;
        g_menu_h = 600; g_menu_w = 800; g_display_live = 0;
        select_shape(16.0f / 9.0f);
        if (g_menu_w != 800 || g_menu_h != 600 || g_now_w != 1024 || !g_display_live) return 26;
    } else if (!strcmp(argv[1], "overlay")) {
        g_settings_reg[0] = 0;
        registry[34] = 3; registry[3] = 123; registry[4] = 456;
        g_mode = 1;
        save_display();
        if (settings_dword("0034", 3) != 1) return 91;
        if (flushed != 1 || written != 5 || registry[3] != 123 || registry[4] != 456) return 92;
        if (registry[1] != 1280 || registry[2] != 720 || registry[37] != 1024 || registry[38] != 576) return 93;
        g_mode = 0; save_display();
        if (flushed != 2 || settings_dword("0034", 3) != 0) return 94;
    } else if (!strcmp(argv[1], "write")) {
        g_mode = atoi(argv[2]);
        save_display();
    } else if (!strcmp(argv[1], "fail")) {
        fail_replace = 1;
        save_display();
    } else {
        if (settings_dword("0034", 1) != atoi(argv[2])) return 10;
        if (settings_dword("0001", 0)!=1280 || settings_dword("0002", 0)!=720) return 11;
        if (settings_dword("0037", 0)!=1024 || settings_dword("0038", 0)!=576) return 12;
    }
    return 0;
}
"""
    (folder / "test.c").write_text(program, encoding="utf-8")
    exe = folder / ("test.exe" if os.name == "nt" else "test")
    if shutil.which("cl"):
        command = ["cl", "/nologo", "/std:c11", "/D_CRT_SECURE_NO_WARNINGS", "test.c", "/Fe:test.exe"]
    else:
        command = [os.environ.get("CC", "cc"), "-std=c11", "test.c", "-o", str(exe), "-lm"]
    subprocess.run(command, cwd=folder, check=True)
    return exe


class Display(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name).resolve()
        cls.reg = cls.root / "sample.reg"
        cls.exe = compile_program(cls.root)

    def invoke(self, action, mode=1):
        result = subprocess.run([self.exe, action, str(mode)], cwd=self.root, capture_output=True)
        self.assertEqual(result.returncode, 0, (action, mode, result.returncode, result.stderr))

    def test_borderless_touch_tracks_scaled_backbuffer(self):
        for mode in (0, 1, 3):
            with self.subTest(mode=mode):
                self.invoke("touch", mode)

    def test_cached_borderless_size_still_syncs_on_first_fit(self):
        self.invoke("saved_touch", 3)

    def test_fitted_surface_uses_bounded_retries_without_a_resize_callback(self):
        self.invoke("fit_resume", 2)
        self.invoke("fit_resume", 20)

    def test_compositor_resize_can_fail_for_a_frame_on_resume(self):
        self.invoke("resume")

    def test_resize_retries_are_bounded_and_latest_surface_wins(self):
        self.invoke("abandon")

    def test_transient_surface_does_not_replace_pending_resize(self):
        self.invoke("transient")

    def test_compositor_keeps_fitted_scale(self):
        self.invoke("compositor")

    def test_resize_before_scale_list_is_initialized(self):
        self.invoke("early")

    def test_resize_preserves_ui_scale(self):
        self.invoke("resize")

    def test_repeated_fitted_target_avoids_redundant_resize(self):
        self.invoke("refit")

    def test_interface_shape_alone_refits_the_menu_target(self):
        self.reg.unlink(missing_ok=True)
        self.invoke("shape")

    def test_modes_survive_a_new_process(self):
        # Windowed, borderless, full screen, back to windowed. The registry fallback is borderless.
        for eol in (b"\n", b"\r\n"):
            header = b"REGEDIT4" + eol + eol + br"[HKEY_LOCAL_MACHINE\SOFTWARE\PlayOnlineUS\SquareEnix\FinalFantasyXI]" + eol
            dims = b"".join(b'"' + k + b'"=dword:00000001' + eol for k in (b"0001", b"0002", b"0037", b"0038"))
            other = b'"OTHER"=dword:00001234'
            mode = b'"0034"=dword:00000003'
            background = b'"0003"=dword:00000400'
            for tail in (dims + other, other, other + eol, dims + mode, mode + eol + mode, dims + background,
                         dims + b";" * 511 + mode, dims + b";" * 255 + mode, b"", None):
                with self.subTest(eol=eol, ending=tail[-24:] if tail else tail):
                    if tail is None:
                        self.reg.unlink(missing_ok=True)
                    else:
                        self.reg.write_bytes(header + tail if tail else b"")
                    for chosen in (1, 3, 0, 1):
                        self.invoke("write", chosen)
                        self.invoke("read", chosen)
                        data = self.reg.read_bytes()
                        self.assertTrue(data.startswith(b"REGEDIT4"))
                        self.assertEqual(sum(row.startswith(b'"0034"=') for row in data.splitlines()), 1)
                        for expected in (other, background, b";" * 511 + mode, b";" * 255 + mode):
                            if tail and expected in tail.splitlines():
                                self.assertIn(expected, data.splitlines())
                        if tail and eol == b"\r\n":
                            self.assertNotIn(b"\n", data.replace(b"\r\n", b""))

    def test_trailing_section_keeps_its_mode_and_game_has_its_own(self):
        game = br"[HKEY_LOCAL_MACHINE\SOFTWARE\PlayOnlineUS\SquareEnix\FinalFantasyXI]"
        other = b'[HKEY_CURRENT_USER\\Other]\n"0034"=dword:00000003\n"0002"=dword:00000011\n'
        self.reg.write_bytes(b"REGEDIT4\n" + game + b'\n"0001"=dword:00000001\n' + other)
        self.invoke("write", 1)
        text = self.reg.read_bytes()
        self.assertIn(other, text)
        section = None
        values = {}
        for line in text.splitlines():
            if line.startswith(b"["):
                section = line
            elif section == game and b"=" in line:
                key, value = line.split(b"=", 1)
                values[key] = value
        self.assertEqual(values[b'"0034"'], b"dword:00000001")
        self.assertEqual(values[b'"0002"'], b"dword:000002d0")
        self.invoke("read", 1)
        self.invoke("write", 0)
        self.invoke("read", 0)
        self.assertIn(other, self.reg.read_bytes())

    def test_unrelated_later_mode_does_not_override_windowed(self):
        self.reg.unlink(missing_ok=True)
        self.invoke("write", 1)
        self.reg.write_bytes(self.reg.read_bytes() + b'[HKEY_CURRENT_USER\\Other]\n"0034"=dword:00000003\n')
        self.invoke("read", 1)

    def test_overlay_as_settings_has_no_separate_final_path(self):
        self.invoke("overlay")

    def test_failed_replace_preserves_settings_and_cleans_up(self):
        self.reg.write_bytes(b'REGEDIT4\n"0034"=dword:00000003')
        original = self.reg.read_bytes()
        self.invoke("fail")
        self.assertEqual(self.reg.read_bytes(), original)
        self.assertFalse((self.root / "sample.reg.new").exists())


if __name__ == "__main__":
    if ROOT is None:
        raise SystemExit(__doc__)
    unittest.main()
