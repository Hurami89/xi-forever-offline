"""Compile the pinned pad editor, mobile start and registry. Each launch is a fresh process.

    python3 android/game/tests/test_keyboard_roundtrip.py path/to/xi-on-anything
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apply  # noqa: E402


def program(root):
    def read(path, expected):
        data = (root / path).read_bytes()
        if apply.blob(data) != expected:
            raise ValueError(f"Expected {path} at {apply.REVISION}")
        return data.decode("utf-8")

    def part(text, start, end):
        at = text.index(start)
        return text[at:text.index(end, at)]

    editor = read(apply.DISPLAY, apply.BLOBS[apply.DISPLAY])
    host = read(apply.HOST, apply.BLOBS[apply.HOST])
    registry = read(apply.REGISTRY, apply.BLOBS[apply.REGISTRY])
    if not os.environ.get("XIFO_TEST_OLD"):
        editor = apply.display(editor)
        host = apply.keyboard(host)
        registry = apply.registry(registry)
    return r"""
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <assert.h>
#ifdef _WIN32
#define strdup _strdup
#endif
static unsigned char *plat_read_file(const char *path, size_t *n) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    *n = (size_t)ftell(f);
    rewind(f);
    unsigned char *buf = malloc(*n + 1);
    assert(buf && fread(buf, 1, *n, f) == *n);
    fclose(f);
    return buf;
}
static void plat_rename(const char *from, const char *to) {
#ifdef _WIN32
    remove(to);
#endif
    assert(rename(from, to) == 0);
}
static uint32_t d3d8_window(void) { return 0; }
static void user32_post(uint32_t hwnd, int msg, int a, int b) {}
""" + part(registry, "#define ERROR_SUCCESS", "static RegKey *key_of") + \
        part(registry, "int reg_get_string", "int reg_get_dword") + \
        part(editor, "static const char PAD_KEY", "static List g_pad =") + \
        part(editor, "static void pad_read", "static List *list_of") + \
        part(host, "static void soft_keyboard_off(void)", "/* A tap while") + r"""
#define FFXI_MOBILE 1
#define reg_load_final(path) load(path)
static void read_settings(int automatic) {
    static char display_reg[] = "settings.reg";
    const char *overlay = g_overlay;
    const char *finals[] = {automatic ? display_reg : "settings.reg"};
    unsigned nfinals = 1;
""" + part(host, "\tfor (unsigned i = 0; i < nfinals; ++i)", "#ifdef FFXI_WII") + r"""
}
int main(int argc, char **argv) {
    assert(argc == 3 || argc == 4);
    strcpy(g_overlay, "pad.reg");
    reg_set_string(PAD_KEY, "padsin000", PAD_DEFAULT);
    if (argc == 4) {
        /* The editor wrote a full map but did not yet write the marker. */
        reg_set_string(PAD_KEY, "padsin000", argv[3]);
        reg_flush();
    }
    load(g_overlay);
    if (atoi(argv[2]) == -6 || atoi(argv[2]) == -7) {
        read_settings(atoi(argv[2]) == -6);
        char mode[16];
        if (!reg_get_string(PAD_KEY, "Other", mode, sizeof mode) || strcmp(mode, "ok")) return 16;
    }
    int check = atoi(argv[2]);
    if (check == -9 || check == -10 || check == -11) {
        read_settings(check != -10);
        if (pad_get(7) != (check == -10 ? 1 : 6)) return 81;
        char request[8];
        if (check == -11 && reg_get_string(PAD_KEY, "XifoKeyboardRequest", request, sizeof request)
                && !strcmp(request, "1")) return 82;
    }
    int before[PAD_FUNCS], after[PAD_FUNCS];
    pad_read(before);
    soft_keyboard_off();
    pad_read(after);
    int expected = atoi(argv[1]);
    if (pad_get(25) != expected) return 10;
    for (int i=0; i<PAD_FUNCS; ++i)
        if (i != 25 && before[i] != after[i]) return 11;
    int edit = atoi(argv[2]);
    if (edit == -8) pad_set(7, 6);    /* Confirm on RB, without a keyboard edit */
    if (edit == -2) pad_set(28, 11);  /* edit an unrelated row */
    if (edit == -3) pad_set(2, 10);   /* take R3 back from Keyboard */
    if (edit == -4) {
        pad_set(2, 6);  /* RB in the row that formerly used R3 */
        if (pad_get(2) != 6 || pad_get(25) != 10) return 14;
    }
    if (edit == -5 && pad_get(2) != 6) return 15;
    if (edit >= 0) {
        pad_set(25, edit);
        if (pad_get(25) != edit) return 12;
        if (edit == 10 && pad_get(2) != 0) return 13;
    }
    return 0;
}
"""


def main(root):
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        (folder / "pad.c").write_text(program(root), encoding="utf-8")
        exe = folder / ("pad.exe" if os.name == "nt" else "pad")
        if shutil.which("cl"):
            cmd = ["cl", "/nologo", "/std:c11", "/D_CRT_SECURE_NO_WARNINGS", "pad.c"]
        else:
            cmd = [os.environ.get("CC", "cc"), "-std=gnu11", "pad.c", "-o", str(exe)]
        subprocess.run(cmd, cwd=d, check=True)
        for expected, edit in [(0, -2), (0, 10), (10, -1), (10, 0), (0, 6), (6, 10), (10, -3), (0, -1)]:
            subprocess.run([str(exe), str(expected), str(edit)], cwd=d, check=True)
        print("8 launches passed. Defaults, unrelated edit, R3, None, RB and conflict resolution.")
        # The automatically loaded display file may include an old pad map.
        # Keep the player's saved button but still load other values. An
        # explicit final file remains authoritative.
        stale = "8,9,13,12,10,0,1,3,2,15,-1,-1,14,-33,-33,32,32,-36,-36,35,35,6,7,5,4,-1,-1"
        (folder / "settings.reg").write_text(
            "REGEDIT4\n" + r"[HKEY_LOCAL_MACHINE\SOFTWARE\PlayOnlineUS\SquareEnix\FinalFantasyXI]"
            + '\n"Other"="ok"\n"padsin000"="' + stale + '"\n', encoding="ascii")
        for expected, edit in [(0, 10), (10, -6), (0, -7), (10, -6)]:
            subprocess.run([str(exe), str(expected), str(edit)], cwd=d, check=True)
        print("4 display-file launches passed. Explicit final settings retain priority.")
        (folder / "pad.reg").unlink(missing_ok=True)
        for edit in (-8, -9, -10):
            subprocess.run([str(exe), "0", str(edit)], cwd=d, check=True)
        with (folder / "settings.reg").open("a", encoding="ascii") as cfg:
            cfg.write('"XifoKeyboardRequest"="1"\n')
        subprocess.run([str(exe), "0", "-11"], cwd=d, check=True)
        print("4 Confirm launches passed. No keyboard action or zone request was added.")
        old = "8,9,-1,12,10,0,1,3,2,15,-1,-1,14,-33,-33,32,32,-36,-36,35,35,6,7,5,4,13,-1,-1,-1,-1,-1,-1"
        for expected, legacy in [(10, old), (0, old.replace("9,-1,12", "9,13,12")),
                                 (0, old.rsplit(",", 1)[0]), (0, old.replace("9,-1,12", "9,11,12")),
                                 (0, old.replace("4,13,", "4,-1,")), (0, old + ",0")]:
            (folder / "pad.reg").unlink(missing_ok=True)
            subprocess.run([str(exe), str(expected), "-1", legacy], cwd=d, check=True)
            subprocess.run([str(exe), str(expected), "-1"], cwd=d, check=True)
        print("12 upgrade launches passed. Only an unambiguous legacy R3 survives.")
        (folder / "pad.reg").unlink(missing_ok=True)
        subprocess.run([str(exe), "10", "-4", old], cwd=d, check=True)
        subprocess.run([str(exe), "10", "-5"], cwd=d, check=True)
        subprocess.run([str(exe), "10", "-3"], cwd=d, check=True)
        subprocess.run([str(exe), "0", "-1"], cwd=d, check=True)
        print("4 legacy remap launches passed. Reusing the vacated row keeps R3 until reassigned.")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
