"""Raw-clock Android background play for the pinned XI on Anything renderer."""

HEADER = """/* GPL-3.0. Modified for XIFO Hub on 2026-12-27. */
#ifndef XIFO_BACKGROUND_H
#define XIFO_BACKGROUND_H

#include <SDL3/SDL_events.h>

#ifdef __cplusplus
extern "C" {
#endif
bool xifo_accepts_input(void);
bool xifo_presentation_visible(void);
Uint32 xifo_input_release_generation(void);
Uint32 xifo_hide_generation(void);
void xifo_input_released(Uint32 generation);
void xifo_touch_release(void);
#ifdef __cplusplus
}
#endif

static inline bool xifo_input_event(Uint32 type)
{
	return (type >= SDL_EVENT_KEY_DOWN && type <= SDL_EVENT_TEXT_INPUT) ||
	       (type >= SDL_EVENT_MOUSE_MOTION && type <= SDL_EVENT_MOUSE_WHEEL) ||
	       (type >= SDL_EVENT_FINGER_DOWN && type <= SDL_EVENT_FINGER_CANCELED) ||
	       (type >= SDL_EVENT_GAMEPAD_AXIS_MOTION && type <= SDL_EVENT_GAMEPAD_BUTTON_UP);
}

#endif
"""


def vulkan(s, replace):
    android_headers = '#if defined(FFXI_ANDROID_VULKAN)\n#include <atomic>\n'
    s = replace(s, android_headers, android_headers + '#include <jni.h>\n#include "../xifo_background.h"\n')
    s = replace(s, "std::atomic<uint64_t> androidGeneration{ 0 };\n", """std::atomic<uint64_t> androidGeneration{ 0 };
std::atomic<bool> xifoVisible{ true };
std::atomic<Uint32> xifoHideGeneration{ 0 };
// Bit 0 is enabled, the remaining bits count focus losses.
std::atomic<Uint32> xifoInputState{ 1 };
std::atomic<Uint32> xifoInputReleased{ 0 };
""")
    s = replace(s, "/* Opaque front end objects own their D3D form and native Vulkan data. */", """#if defined(FFXI_ANDROID_VULKAN)
extern "C" bool xifo_accepts_input(void)
{
	Uint32 state = xifoInputState.load(std::memory_order_acquire);
	return (state & 1) && (state >> 1) == xifoInputReleased.load(std::memory_order_acquire);
}

extern "C" Uint32 xifo_input_release_generation(void)
{
	return xifoInputState.load(std::memory_order_acquire) >> 1;
}

extern "C" Uint32 xifo_hide_generation(void)
{
	return xifoHideGeneration.load(std::memory_order_acquire);
}

extern "C" void xifo_input_released(Uint32 generation)
{
	xifoInputReleased.store(generation, std::memory_order_release);
}

extern "C" bool xifo_presentation_visible(void)
{
	return xifoVisible.load(std::memory_order_acquire);
}

extern "C" JNIEXPORT void JNICALL
Java_org_libsdl_app_SDLActivity_nativeSetXifoPresentationVisible(
	JNIEnv *, jclass, jboolean visible)
{
	// A renderer observing visibility must see the new generation. A
	// renderer observing a hide generation must already see the hide.
	if (visible) {
		androidGeneration.fetch_add(1, std::memory_order_release);
		xifoVisible.store(true, std::memory_order_release);
	} else {
		xifoVisible.store(false, std::memory_order_release);
		xifoHideGeneration.fetch_add(1, std::memory_order_release);
		androidGeneration.fetch_add(1, std::memory_order_release);
	}
}

extern "C" JNIEXPORT void JNICALL
Java_org_libsdl_app_SDLActivity_nativeSetXifoInputEnabled(
	JNIEnv *, jclass, jboolean enabled)
{
	// Only the activity thread writes this state. The guest pump acknowledges the release.
	Uint32 state = xifoInputState.load(std::memory_order_relaxed);
	if (enabled)
		xifoInputState.store(state | 1, std::memory_order_release);
	else if (state & 1)
		xifoInputState.store(state + 1, std::memory_order_release);
}
#endif

/* Opaque front end objects own their D3D form and native Vulkan data. */""")
    s = replace(s, "if (!androidForeground.load(std::memory_order_acquire))",
                "if (!xifo_presentation_visible() || !androidForeground.load(std::memory_order_acquire))")
    s = replace(s, "return native && androidForeground.load", "return native && xifo_presentation_visible() &&\n\t       androidForeground.load")
    return replace(s, "locked && locked == native &&\n", "locked && locked == native && xifo_presentation_visible() &&\n")


def touch(s, replace):
    s = replace(s, '#include "modern.h"\n', '''#include "modern.h"
#if defined(__ANDROID__)
#include "../runtime/portable/xifo_background.h"
#endif
''')
    s = replace(s, "static bool SDLCALL keep_event(void *unused, SDL_Event *e)\n{\n\t(void)unused;\n",
                """static bool SDLCALL keep_event(void *unused, SDL_Event *e)
{
	(void)unused;
#if defined(__ANDROID__)
	if (!xifo_accepts_input() && xifo_input_event(e->type))
		return false;
#endif
""")
    s = replace(s, "} Release;\n", """#if defined(__ANDROID__)
	Uint32 generation;
#endif
} Release;
""")
    s = replace(s, "\tif (!seen(r->frame, r->at))", """#if defined(__ANDROID__)
	if (r->generation != xifo_input_release_generation()) {
		SDL_free(r);
		return 0;
	}
#endif
	if (!seen(r->frame, r->at))""")
    s = replace(s, "\tControl c = r->c;\n\tSDL_free(r);\n\tapply(&c, 0);", """	Control c = r->c;
#if defined(__ANDROID__)
	bool current = r->generation == xifo_input_release_generation();
#endif
	SDL_free(r);
#if defined(__ANDROID__)
	if (current)
#endif
		apply(&c, 0);""")
    s = replace(s, "\t\tSDL_AddTimer(held < HOLD_MS", """#if defined(__ANDROID__)
		later->generation = xifo_input_release_generation();
#endif
		SDL_AddTimer(held < HOLD_MS""")
    return replace(s, "void touch_init(void)\n{", """#if defined(__ANDROID__)
void xifo_touch_release(void)
{
	if (!g_lock)
		return;
	SDL_LockMutex(g_lock);
	memset(g_fingers, 0, sizeof g_fingers);
	sticks();
	pad_release();
	SDL_UnlockMutex(g_lock);
}
#endif

void touch_init(void)
{""")


def input(s, replace):
    s = replace(s, '#include "input.h"\n', '''#include "input.h"
#if defined(__ANDROID__)
#include "../xifo_background.h"
#endif
''')
    s = replace(s, "void input_release_all(void)\n{\n\tlock();\n", """void input_release_all(void)
{
	lock();
#if defined(__ANDROID__)
	static Uint32 released;
	Uint32 generation = xifo_input_release_generation();
	if (released != generation) {
		released = generation;
		g_dx = g_dy = g_dz = 0;
	}
#endif
""")
    s = replace(s, "\tstatic int was;\n\n\tif (!zoom_on())", """	static int was;

#if defined(__ANDROID__)
	static Uint32 released;
	Uint32 generation = xifo_input_release_generation();
	if (released != generation) {
		released = generation;
		last = acc = 0;
		was = g_zstate = Z_IDLE;
		g_ztap_until = 0;
	}
	if (!xifo_accepts_input())
		return;
#endif
	if (!zoom_on())""")
    for function, result in (("Sint16 pad_axis(SDL_Gamepad *p, SDL_GamepadAxis a)", "0"),
                             ("bool pad_button(SDL_Gamepad *p, SDL_GamepadButton b)", "false")):
        anchor = f"static {function}\n{{\n"
        s = replace(s, anchor, anchor + f"""#if defined(__ANDROID__)
	if (!xifo_accepts_input())
		return {result};
#endif
""")
    return s


def user32(s, replace):
    s = replace(s, '#include "input.h"\n', '''#include "input.h"
#if defined(__ANDROID__)
#include "../xifo_background.h"
#endif
''')
    s = replace(s, "static void pump(int force)\n{", """#if defined(__ANDROID__)
static bool SDLCALL discard_old_input(void *unused, SDL_Event *e)
{
	(void)unused;
	return !xifo_input_event(e->type);
}
#endif

static void pump(int force)
{""")
    return replace(s, """		cursor_overlay(user32_overlay_pointer());
	SDL_Event e;
	while (SDL_PollEvent(&e)) {
""", """		cursor_overlay(user32_overlay_pointer());
#if defined(__ANDROID__)
	static Uint32 released;
	Uint32 generation = xifo_input_release_generation();
	if (released != generation) {
		released = generation;
		memset(g_keys, 0, sizeof g_keys);
		g_overlay_buttons = 0;
		g_mouse_held = 0;
		input_release_all();
		xifo_touch_release();
		SDL_FilterEvents(discard_old_input, NULL);
		xifo_input_released(generation);
	}
	/* A hide can be followed by a show before the next guest pump. */
	static Uint32 saved;
	Uint32 hidden = xifo_hide_generation();
	if (saved != hidden && user32_background_hook) {
		saved = hidden;
		user32_background_hook();
	}
#endif
	SDL_Event e;
	while (SDL_PollEvent(&e)) {
#if defined(__ANDROID__)
		if (!xifo_accepts_input() && xifo_input_event(e.type))
			continue;
#endif
""")
