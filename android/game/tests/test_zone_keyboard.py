"""Compile mobile keyboard assignment and the zone callback with a simulated guest.

    python3 android/game/tests/test_zone_keyboard.py path/to/xi-on-anything
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import test_keyboard_roundtrip as keys


def program(root):
    code = keys.program(root).split("#define FFXI_MOBILE 1")[0]
    actual = keys.apply.display((root / keys.apply.DISPLAY).read_bytes().decode())
    first = "/* As in volume_follow, a new character"
    body = actual[actual.index("static void volume_wrap(Guest *g)"):actual.index("static void volume_follow(void)")]
    if first in actual:
        body = "#ifdef FFXI_MOBILE\n" + actual[actual.index(first):actual.index("static void volume_follow(void)")]
        assert "\tvolume_follow();\n#ifdef FFXI_MOBILE\n\txifo_keyboard_follow();" in actual
    else:
        body = "static void xifo_keyboard_follow(void) {}\n" + body
    record = actual[actual.index("void modern_pad_record(int i)"):actual.index("int modern_pad_recording(void)")]
    return "#define FFXI_MOBILE 1\n#define FFXI_WRAP_CONFIG_SET 1\n" + code + r"""
enum { PAD_ROW = 1000, PAD_NROWS = 2, PADMAP_BUTTONS = 40 };
static int GAMEPAD_ROWS[] = { PAD_ROW+25, PAD_ROW+7 };
static int rec_key(int *r) { return *r; }
static int g_pad_listen, connected;
static void padmap_listen(int i) {}
static int padmap_open(void) { return connected; }
static const char *padmap_device(void) { return connected ? "pad" : NULL; }
""" + record + r"""
enum { CONFIG_SET=1, CONFIG_GET=2, VOLUME_IDS=9 };
static int g_volume_setting, g_volume_changed, g_volume[2];
typedef struct { uint32_t id, value, eax; } Guest;
static uint64_t clock_ms, zone;
static uint32_t player, ready, setting, writes, reject;
static uint64_t SDL_GetTicks(void) { return clock_ms; }
static int xi_packet_last(int dir, int type, uint8_t *b, int n, uint64_t *when) {
    assert(dir == 0 && type == 10 && n == 8);
    if (!zone) return 0;
    *when = zone;
    for (int i=0; i<4; ++i) b[i+4] = (uint8_t)(player >> (i*8));
    return 8;
}
#define rt_arg(g,k) ((g)->id)
#define RT_NEXT(key,fn,g) do { if (!reject) setting = (g)->value; } while (0)
static void volume_wrap(Guest *g);
static uint32_t guest_call(int fn, int n, uint32_t *args) {
    assert(args[0] == 60 || args[0] == 201);
    if (fn == CONFIG_GET) return args[0] == 60 ? ready : setting;
    assert(n == 2 && args[0] == 201 && args[1] == 1);
    Guest g = {201, args[1], 0};
    ++writes;
    volume_wrap(&g);
    return 0;
}
""" + body + r"""
static void poll_zone(void) {
    xifo_keyboard_follow();
    clock_ms += 2001;
    xifo_keyboard_follow();
}
int main(int argc, char **argv) {
    int mode = argv[1][0];
    strcpy(g_overlay, "zone.reg");
    reg_set_string(PAD_KEY, "padsin000", PAD_DEFAULT);
    load(g_overlay);
    soft_keyboard_off();
    if (mode == 't') {
        int before[PAD_FUNCS], after[PAD_FUNCS];
        pad_read(before);
        modern_pad_record(1);
        if (pad_get(25)) return 71;
        modern_pad_record(0);
        pad_read(after);
        if (!pad_get(25) || !xifo_requested()) return 72;
        for (int i=0; i<PAD_FUNCS; i++)
            if (i!=25 && before[i]!=after[i]) return 73;
        int old = pad_get(25);
        connected = 1;
        modern_pad_record(0);
        if (g_pad_listen != 25 || pad_get(25) != old) return 74;
        connected = 0; ready = 32; zone = 1; player = 10;
        poll_zone();
        if (writes != 1 || !setting) return 75;
        for (int n=0; n<PAD_NBUTTONS && pad_get(25); ++n) modern_pad_record(0);
        return pad_get(25) || xifo_requested() ? 76 : 0;
    }
    if (mode != 'n' && mode != 'l' && mode != 'r') pad_set(25, 10);
    if (mode == 'p') return 0; /* saved in lobby, quit before zone */
    if (mode == 'l') {
        char map[256];
        assert(reg_get_string(PAD_KEY, "padsin000", map, sizeof map));
        assert(pad_get(25) == 10);
    }
    if (mode == 'u') pad_set(25, 0);
    if (mode == 'c') pad_set(2, 10);
    if (mode == '1' || mode == '2') setting = mode - '0';
    if (mode == 'e' || mode == 'i' || mode == 's') setting = 1;
    if (mode == 'f') reject = 1;
    if (mode == 'o') { Guest g = {201,0,0}; volume_wrap(&g); }
    poll_zone();
    if (writes) return 51;
    zone = 1;
    poll_zone();
    if (writes) return 52;
    player = 0x12345678;
    poll_zone();
    if (writes) return 53;
    ready = 32;
    xifo_keyboard_follow();
    if (mode == 'n' || mode == 'u' || mode == 'c' || mode == 'o' || mode == 'r') return writes || setting ? 54 : 0;
    if (mode == '1' || mode == '2') return writes || setting != mode - '0' ? 55 : 0;
    if (mode == 'e' || mode == 'i' || mode == 's') {
        /* A new binding made while Config was already On. A zone reload may
         * restore an older Off value without invoking CONFIG_SET. */
        if (writes || setting != 1 || pad_get(25) != 10) return 63;
        if (mode == 'i') { Guest g = {201,0,0}; volume_wrap(&g); }
        if (mode == 's') ++player;
        setting = 0;
        ++zone;
        poll_zone();
        if (mode == 'e') return writes == 1 && setting == 1 ? 0 : 64;
        return writes || setting ? 65 : 0;
    }
    if (mode == 'f') {
        for (int i=0;i<10;++i) xifo_keyboard_follow();
        if (writes != 3) return 56;
        ++player; ++zone; reject = 0;
        poll_zone();
        return writes == 3 ? 0 : 62;
    }
    if (writes != 1 || setting != 1 || pad_get(25) != 10) return 57;
    xifo_keyboard_follow();
    if (writes != 1) return 58;
    if (mode == 'd') { Guest g = {201,0,0}; volume_wrap(&g); }
    if (mode == 'a') ++player;
    if (mode == 'b') pad_set(25, 0);
    setting = 0;
    ++zone;
    xifo_keyboard_follow();
    if (writes != 1) return 59;
    clock_ms += 2001;
    xifo_keyboard_follow();
    if (mode == 'd' || mode == 'a' || mode == 'b') return writes != 1 || setting ? 60 : 0;
    return writes == 2 && setting ? 0 : 61;
}
"""


def main(root):
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        (folder / "zone.c").write_text(program(root), encoding="utf-8")
        exe = folder / ("zone.exe" if os.name == "nt" else "zone")
        if shutil.which("cl"):
            cmd = ["cl", "/nologo", "/std:c11", "/D_CRT_SECURE_NO_WARNINGS", "zone.c"]
        else:
            cmd = [os.environ.get("CC", "cc"), "-std=gnu11", "zone.c", "-o", str(exe)]
        subprocess.run(cmd, cwd=d, check=True)
        for case in ("new", "unbind", "conflict", "1", "2", "off", "zone", "different setting",
                     "another character", "button cleared", "failed write", "pending", "login", "restart",
                     "enabled before binding", "intentional off after binding", "switched character after binding",
                     "touch only"):
            if not case.startswith(("login", "restart")):
                (folder / "zone.reg").unlink(missing_ok=True)
            subprocess.run([str(exe), case], cwd=d, check=True)
        print("18 zone keyboard launches passed.")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
