"""Compile the pinned client's menu_apply with a simulated surface and window manager.

    python3 android/game/tests/test_menu_target.py path/to/xi-on-anything
"""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apply  # noqa: E402


STUBS = r"""
#include <stdint.h>
#include <stdio.h>
#define FFXI_MOBILE 1
enum { DISP_GFX=1, DISP_SCENE, DISP_MENU_W, DISP_MENU_H, DISP_RT, DISP_DEPTH,
       MGR=128, scene_addr=384, gfx_addr=512 };
static uint32_t mem[1200], g_scratch;
static int g_display_live, alloc_ok=1, draws, released, follows, depth_ok=1;
#define rd16(a) ((uint16_t)mem[a])
#define rd32(a) mem[a]
#define wr16(a,b) (mem[a]=(uint16_t)(b))
#define wr32(a,b) (mem[a]=(b))
static void windows_follow(int w, int h, int mw, int mh) { ++follows; }
static uint32_t gheap_alloc(int size, int align) { return alloc_ok ? 64 : 0; }
static void com_release(uint32_t handle) { if (handle) ++released; }
static uint32_t guest_thiscall(int which, uint32_t gfx, int count, const uint32_t *args) {
    if (which == DISP_RT) { ++draws; return 77; }
    return depth_ok ? 78 : 0;
}
"""

RUN = r"""
int main(int argc, char **argv) {
    int mode = argv[1][0];
    mem[DISP_GFX] = gfx_addr; mem[DISP_SCENE] = scene_addr;
    mem[scene_addr+0x10] = 1280; mem[scene_addr+0x12] = 960;
    mem[scene_addr+0x14] = mem[MGR+0x80] = 800;
    mem[scene_addr+0x16] = mem[MGR+0x82] = 600;
    mem[gfx_addr+0x1e0] = 11;
    mem[gfx_addr+0x1e8] = 12;
    if (mode == 'g' || mode == 'm' || mode == 'z') {
        int missing = mode == 'g' ? DISP_GFX : DISP_SCENE;
        uint32_t real = mem[missing];
        mem[missing] = 0;
        for (int i = 0; i < (mode == 'z' ? 3 : 2); ++i) {
            g_display_live = 0;
            menu_apply(960, 720);
            if (g_display_live != (i < 2) || draws || released || follows) return 70;
        }
        mem[missing] = real;
        g_display_live = 0;
        menu_apply(960, 720);
        if (draws != 1 || released != 2 || g_display_live || mem[DISP_MENU_W] != 960) return 71;
        return 0;
    }
    if (mode == 's') {
        mem[DISP_MENU_W] = 1280;
        mem[DISP_MENU_H] = 960;
    }
    if (mode == 'd') mem[gfx_addr+0x1e8] = 0;
    if (mode == 'r' || mode == 'p' || mode == 'n') {
        mem[gfx_addr+0x1e0] = mem[gfx_addr+0x1e8] = 0;
        depth_ok = 0;
        int attempts = mode == 'p' ? 3 : mode == 'n' ? 2 : 1;
        for (int i = 0; i < attempts; ++i) {
            g_display_live = 0;  /* Present consumed the pending size. */
            menu_apply(800, 600);
            if (g_display_live != (i < 2) || released != i + 1 || draws != i + 1) return 60;
            if (mem[gfx_addr+0x1e0] || mem[gfx_addr+0x1e8]) return 61;
            if (mem[DISP_MENU_W] != 1280 || mem[DISP_MENU_H] != 960) return 62;
        }
        if (mode == 'n') {
            g_display_live = 0;
            menu_apply(960, 720);
            if (!g_display_live) return 63;
        }
        depth_ok = 1;
        g_display_live = 0;
        int w = mode == 'n' ? 960 : 800, h = mode == 'n' ? 720 : 600;
        menu_apply(w, h);
        if (g_display_live || mem[DISP_MENU_W] != w || mem[DISP_MENU_H] != h) return 64;
        if (mem[gfx_addr+0x1e0] != 77 || mem[gfx_addr+0x1e8] != 78) return 65;
        return 0;
    }
    if (mode == 'a' || mode == 'f') {
        mem[gfx_addr+0x1e0] = mem[gfx_addr+0x1e8] = 0;
        alloc_ok = mode != 'a'; depth_ok = mode != 'f';
    }
    if (mode == 'b' || mode == 'o') {
        mem[MGR+0x80] = 1280;
        if (mode == 'o') mem[MGR+0x7c] = 24;
    }
    menu_apply(800, 600);
    if (mode == 's') {
        if (mem[DISP_MENU_W] != 800 || mem[DISP_MENU_H] != 600) return 57;
        return draws || released || follows ? 58 : 0;
    }
    if (mode == 'd') return draws == 1 && released == 1 && mem[gfx_addr+0x1e8] == 78 ? 0 : 51;
    if (mode == 'a') return !draws && mem[DISP_MENU_W] == 1280 && mem[DISP_MENU_H] == 960 ? 0 : 52;
    if (mode == 'f') return draws == 1 && released == 1 && mem[DISP_MENU_W] == 1280 ? 0 : 53;
    if (mode == 'b') {
        if (mem[MGR+0x80] != 800 || mem[DISP_MENU_W] != 800 || follows != 1) return 54;
        menu_apply(800, 600);
        return !draws && !released && follows == 1 ? 0 : 55;
    }
    return draws || released || follows ? 56 : 0;
}
"""


class MenuTarget(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = (root / apply.DISPLAY).read_bytes()
        if apply.blob(data) != apply.BLOBS[apply.DISPLAY]:
            raise ValueError(f"Expected {apply.DISPLAY} at {apply.REVISION}")
        source = apply.display(data.decode("utf-8"))
        start = source.index("static void menu_apply(int mw, int mh)\n{")
        body = source[start:source.index("float modern_addon_scale(", start)]
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        folder = Path(temp.name).resolve()
        (folder / "menu.c").write_text(STUBS + body + RUN, encoding="utf-8")
        cls.exe = folder / ("menu.exe" if os.name == "nt" else "menu")
        if shutil.which("cl"):
            command = ["cl", "/nologo", "/std:c11", "menu.c"]
        else:
            command = [os.environ.get("CC", "cc"), "-std=c11", "menu.c", "-o", str(cls.exe)]
        subprocess.run(command, cwd=folder, check=True)

    def test_menu_resources(self):
        for case in ("depth missing", "allocation failure", "failed depth", "bounds stale", "offset crop",
                     "stale display metrics", "healthy", "retry after one failure",
                     "persistent failure", "new target resets the retry limit",
                     "graphics not ready", "missing scene", "zero scene after retries"):
            with self.subTest(case=case):
                self.assertEqual(subprocess.run([str(self.exe), case]).returncode, 0)


if __name__ == "__main__":
    root = Path(sys.argv.pop(1)).resolve()
    unittest.main()
