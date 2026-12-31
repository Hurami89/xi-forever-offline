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
    s = replace(s, "#include <atomic>\n", '#include <atomic>\n#include <jni.h>\n#include "../xifo_background.h"\n')
    s = replace(s, "std::atomic<uint64_t> androidGeneration{ 0 };\n", """std::atomic<uint64_t> androidGeneration{ 0 };
std::atomic<bool> xifoVisible{ true };
std::atomic<bool> xifoInputEnabled{ true };
std::atomic<Uint32> xifoInputRelease{ 0 };
""")
    s = replace(s, "/* Opaque front end objects own their D3D form and native Vulkan data. */", """#if defined(FFXI_ANDROID_VULKAN)
extern "C" bool xifo_accepts_input(void)
{
	return xifoInputEnabled.load(std::memory_order_acquire);
}

extern "C" Uint32 xifo_input_release_generation(void)
{
	return xifoInputRelease.load(std::memory_order_acquire);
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
		androidGeneration.fetch_add(1, std::memory_order_release);
	}
}

extern "C" JNIEXPORT void JNICALL
Java_org_libsdl_app_SDLActivity_nativeSetXifoInputEnabled(
	JNIEnv *, jclass, jboolean enabled)
{
	// A quick loss and regain of focus can occur between two guest pumps.
	if (xifoInputEnabled.exchange(enabled, std::memory_order_acq_rel) && !enabled)
		xifoInputRelease.fetch_add(1, std::memory_order_release);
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
    return replace(s, "\tif (frames++ % 30 == 0)\n", """#if defined(__ANDROID__)
	static Uint32 released;
	Uint32 generation = xifo_input_release_generation();
	if (released != generation) {
		released = generation;
		memset(g_fingers, 0, sizeof g_fingers);
		sticks();
		pad_release();
	}
#endif
	if (frames++ % 30 == 0)
""")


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
	if (!xifo_accepts_input()) {
		last = acc = 0;
		was = g_zstate = Z_IDLE;
		g_ztap_until = 0;
		return;
	}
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
	}
	static bool was_visible = true;
	bool visible = xifo_presentation_visible();
	if (!visible && was_visible && user32_background_hook)
		user32_background_hook();
	was_visible = visible;
#endif
	SDL_Event e;
	while (SDL_PollEvent(&e)) {
#if defined(__ANDROID__)
		if (!xifo_accepts_input() && xifo_input_event(e.type))
			continue;
#endif
""")
