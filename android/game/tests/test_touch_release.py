"""Test the pinned SDL filter when a physical controller gives way to a touch.

    python3 android/game/tests/test_touch_release.py path/to/xi-on-anything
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
    data = (root / apply.TOUCH).read_bytes()
    if apply.blob(data) != apply.BLOBS[apply.TOUCH]:
        raise ValueError(f"Expected {apply.TOUCH} at {apply.REVISION}")
    s = data.decode()
    if not os.environ.get("XIFO_TEST_OLD"):
        s = apply.touch(s)
    return r"""
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#define SDLCALL
typedef int SDL_MouseID;
enum { SDL_EVENT_MOUSE_BUTTON_DOWN, SDL_EVENT_MOUSE_BUTTON_UP, SDL_EVENT_MOUSE_MOTION,
       SDL_BUTTON_LEFT, SDL_BUTTON_RIGHT, SDL_TOUCH_MOUSEID, CLICK_MOUSE, POINTER_FINGER, C_TOGGLE, USB };
typedef struct { int type; struct { int which, button; float x, y; } button, motion; } SDL_Event;
static int g_shown, g_hidden, g_pad_used, g_lock;
static float g_scale = 1;
static struct { int ctl; } g_ctl[] = {{C_TOGGLE}};
#define SDL_GetAtomicInt(p) (*(p))
#define SDL_LockMutex(x) ((void)(x))
#define SDL_UnlockMutex(x) ((void)(x))
static int hit(float x, float y) { return x == 0 ? 0 : -1; }
static int finger(int id) { return 0; }
static int pointer(SDL_Event *e) { return e->type == SDL_EVENT_MOUSE_MOTION; }
""" + s[s.index("static bool SDLCALL keep_event("):s.index("static bool SDLCALL touch(")] + r"""
static int held, delivered;
static int send_mouse(int source, int type, int x, int button) {
    SDL_Event e = {type, {source, button, x, 0}, {source, button, x, 0}};
    if (!keep_event(NULL, &e)) return 0;
    if (type != SDL_EVENT_MOUSE_MOTION && button == SDL_BUTTON_LEFT) {
        ++delivered;
        held = type == SDL_EVENT_MOUSE_BUTTON_DOWN;
    }
    return 1;
}
#define down(id, x) send_mouse(id, SDL_EVENT_MOUSE_BUTTON_DOWN, x, SDL_BUTTON_LEFT)
#define up(id, x) send_mouse(id, SDL_EVENT_MOUSE_BUTTON_UP, x, SDL_BUTTON_LEFT)
#define motion(id, x) send_mouse(id, SDL_EVENT_MOUSE_MOTION, x, SDL_BUTTON_LEFT)
int main(void) {
    /* SDL_SendTouch posts a synthetic mouse press before FINGER_DOWN.
       That finger only wakes the controls, so the game gets neither edge. */
    g_shown = 0; g_hidden = 0; g_pad_used = 1;
    int moved = motion(SDL_TOUCH_MOUSEID, 1);
    down(SDL_TOUCH_MOUSEID, 1);
    g_shown = 1; g_pad_used = 0;
    up(SDL_TOUCH_MOUSEID, 1);
    if (held) { puts("Mouse button stayed down after touch woke the controls."); return 1; }
    assert(!delivered && !moved);
    /* A tap on a visible control does not click through, even if the
       controller hides the layout before the finger lifts. */
    assert(!down(SDL_TOUCH_MOUSEID, 1));
    g_shown = 0; g_pad_used = 1;
    assert(!up(SDL_TOUCH_MOUSEID, 1));
    /* Deliberately hidden: raw clicks work and can end over the toggle. */
    g_hidden = 1; g_pad_used = 0;
    assert(motion(SDL_TOUCH_MOUSEID, 1));
    assert(down(SDL_TOUCH_MOUSEID, 1) && held);
    assert(up(SDL_TOUCH_MOUSEID, 0) && !held);
    assert(!down(SDL_TOUCH_MOUSEID, 0));
    assert(!up(SDL_TOUCH_MOUSEID, 1));
    /* A controller can also be active with the touch layout put away. */
    g_pad_used = 1;
    assert(down(SDL_TOUCH_MOUSEID, 1));
    g_shown = 1; g_hidden = 0; g_pad_used = 0;
    assert(up(SDL_TOUCH_MOUSEID, 1) && !held);
    assert(!up(SDL_TOUCH_MOUSEID, 1));
    /* The touch layer's own click, hardware mouse and right button. */
    assert(down(CLICK_MOUSE, 0) && up(CLICK_MOUSE, 0));
    assert(motion(USB, 1) && !down(USB, 1) && !up(USB, 1));
    assert(send_mouse(USB, SDL_EVENT_MOUSE_BUTTON_DOWN, 1, SDL_BUTTON_RIGHT));
    g_shown = 0; g_pad_used = 1;
    assert(down(USB, 1) && up(USB, 1) && !held);
    assert(delivered == 8);
    /* While the controls are hidden a real mouse can click directly.
       Its release still belongs to the game if a finger wakes the layout,
       or the pointer moves over the toggle between the two edges. */
    assert(down(USB, 1) && held);
    g_shown = 1; g_pad_used = 0;
    assert(up(USB, 1) && !held);
    g_shown = 0; g_hidden = 1;
    assert(down(USB, 1) && held);
    assert(up(USB, 0) && !held);
    /* Pressing an on-screen button owns both events, even if the layout
       disappears before release. A synthetic touch owns a separate pair. */
    g_shown = 1; g_hidden = 0;
    assert(!down(USB, 1));
    g_shown = 0; g_hidden = 1;
    assert(!up(USB, 1));
    assert(down(USB, 1));
    assert(down(SDL_TOUCH_MOUSEID, 1));
    g_shown = 1; g_hidden = 0;
    assert(up(USB, 1) && up(SDL_TOUCH_MOUSEID, 1));
    assert(delivered == 16);
    puts("Touch wake, control handoff, hidden layout, toggle, synthetic and hardware mouse passed.");
    return 0;
}
"""


def main(root):
    with tempfile.TemporaryDirectory() as folder:
        exe = Path(folder) / ("touch.exe" if os.name == "nt" else "touch")
        (Path(folder) / "touch.c").write_text(program(root), encoding="utf-8")
        if shutil.which("cl"):
            cmd = ["cl", "/nologo", "/std:c11", "touch.c"]
        else:
            cmd = [os.environ.get("CC", "cc"), "-std=c11", "touch.c", "-o", str(exe)]
        subprocess.run(cmd, cwd=folder, check=True)
        subprocess.run([str(exe)], cwd=folder, check=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
