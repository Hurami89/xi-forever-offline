"""Pause-aware clock hooks for the pinned Android guest."""

FILES = (
    "runtime/portable/plat.h",
    "runtime/portable/gthread.c",
    "runtime/portable/gamecore/gamecore_files.c",
    "runtime/portable/winapi/k32.c",
    "runtime/portable/winapi/k32_io.c",
    "runtime/portable/winapi/dsound.c",
    "tools/build_android.py",
    "runtime/portable/winapi/kobj.c",
    "runtime/portable/winapi/ws2.c",
)
PACER_RETURNS = {"2026-12-03": "0x10012ceau"}


def user32(s, replace):
    s = replace(s, """static void sh_timeGetTime(Guest *g)
{
	RET((uint32_t)(rt_monotonic_ns() / 1000000u), 0);
""", """static void sh_timeGetTime(Guest *g)
{
	RET((uint32_t)(xifo_guest_monotonic_ns() / 1000000u), 0);
""")
    # WinMM callbacks and guest message deadlines must not age while SDL is parked.
    s = replace(s, "ms == 0xFFFFFFFFu ? ~0ull : rt_monotonic_ns() / 1000000u + ms;",
                "ms == 0xFFFFFFFFu ? ~0ull : xifo_guest_monotonic_ns() / 1000000u + ms;")
    s = replace(s, "uint64_t now = rt_monotonic_ns() / 1000000u;\n\t\tuint32_t slice",
                "uint64_t now = xifo_guest_monotonic_ns() / 1000000u;\n\t\tuint32_t slice")
    return replace(s, """	uint64_t next = rt_monotonic_ns() / 1000000u + t->delay;
	while (t->live) {
		uint64_t now = rt_monotonic_ns() / 1000000u;""",
                   """	uint64_t next = xifo_guest_monotonic_ns() / 1000000u + t->delay;
	while (t->live) {
		uint64_t now = xifo_guest_monotonic_ns() / 1000000u;""")


def guest_waits(out, replace):
    kobj = FILES[7]
    source = out[kobj].decode("utf-8")
    source = replace(source, "ms == ~0u ? ~0ull : rt_monotonic_ns() + (uint64_t)ms * 1000000u;",
                     "ms == ~0u ? ~0ull : xifo_guest_monotonic_ns() + (uint64_t)ms * 1000000u;")
    source = replace(source, "uint64_t now = rt_monotonic_ns();",
                     "uint64_t now = xifo_guest_monotonic_ns();")
    out[kobj] = source.encode("utf-8")

    ws2 = FILES[8]
    source = out[ws2].decode("utf-8")
    source = replace(source, """static int host_select(int nfds, fd_set *rd, fd_set *wr, fd_set *ex,
		       struct timeval *t)
{
	fd_set in_rd, in_wr, in_ex;""", """static int select_with_clock(int nfds, fd_set *rd, fd_set *wr, fd_set *ex,
			     struct timeval *t, uint64_t (*clock_ns)(void))
{
	fd_set in_rd, in_wr, in_ex;""")
    source = replace(source, "end = rt_monotonic_ns() + dur;", "end = clock_ns() + dur;")
    source = replace(source, "uint64_t now = rt_monotonic_ns();", "uint64_t now = clock_ns();")
    source = replace(source, """		if (r >= 0 || errno != EINTR)
			return r;
		if (t && rt_monotonic_ns() >= end) {""", """		if (r > 0 || (r < 0 && errno != EINTR))
			return r;
		if (r == 0 && clock_ns == rt_monotonic_ns)
			return 0;
		/* A host timeout may have elapsed during a cooperative pause. */
		if (t && clock_ns() >= end) {""")
    source = replace(source, """}
#else
#define host_select select
#endif""", """}

static int host_select(int nfds, fd_set *rd, fd_set *wr, fd_set *ex,
		       struct timeval *t)
{
	return select_with_clock(nfds, rd, wr, ex, t, rt_monotonic_ns);
}
#else
#define host_select select
#endif

#if defined(__ANDROID__)
static int guest_select(int nfds, fd_set *rd, fd_set *wr, fd_set *ex,
			struct timeval *t)
{
	return select_with_clock(nfds, rd, wr, ex, t, xifo_guest_monotonic_ns);
}
#else
#define guest_select host_select
#endif""")
    source = replace(source, "r = host_select((int)maxfd + 1, &hs[0], &hs[1], &hs[2],",
                     "r = guest_select((int)maxfd + 1, &hs[0], &hs[1], &hs[2],")
    out[ws2] = source.encode("utf-8")


def stage(out, replace, here, build):
    if build not in PACER_RETURNS:
        raise ValueError("Verify the retail frame pacer's GetLocalTime call for this build")

    def edit(index, old, new):
        path = FILES[index]
        out[path] = replace(out[path].decode("utf-8"), old, new).encode("utf-8")

    edit(0, "uint64_t plat_wall_ms(void); /* milliseconds since 1970 */\n",
         """uint64_t plat_wall_ms(void); /* milliseconds since 1970 */
#if defined(__ANDROID__)
int xifo_guest_wait_while_paused(void);
uint64_t xifo_guest_monotonic_ns(void);
uint64_t xifo_guest_local_time_ms(uint32_t return_address, uint32_t relocation);
#else
#define xifo_guest_monotonic_ns rt_monotonic_ns
#endif
""")
    edit(1, "\t\telse\n\t\t\tplat_wait32_ms(&g_seq, seq, 1);",
         """		else {
#if defined(__ANDROID__)
			if (xifo_guest_wait_while_paused())
				continue;
#endif
			plat_wait32_ms(&g_seq, seq, 1);
		}""")
    edit(2, "static uint64_t now_ms(void)\n{\n\treturn rt_monotonic_ns() / 1000000u;\n}",
         "static uint64_t now_ms(void)\n{\n\treturn xifo_guest_monotonic_ns() / 1000000u;\n}")
    edit(3, "rt_monotonic_ns() / 1000000u), 0);", "xifo_guest_monotonic_ns() / 1000000u), 0);")
    edit(3, "wr64(ARG(0), rt_monotonic_ns() / 100u);", "wr64(ARG(0), xifo_guest_monotonic_ns() / 100u);")
    edit(4, "\tplat_split_time(plat_wall_ms(), 1, &t);", """#if defined(__ANDROID__)
	plat_split_time(xifo_guest_local_time_ms(rd32(g->esp), RD), 1, &t);
#else
	plat_split_time(plat_wall_ms(), 1, &t);
#endif""")
    # The audio callback never takes this mutex. Serialize device creation
    # with pause so a stream opened on the transition cannot start playing.
    edit(5, "static SDL_AudioStream *g_stream;", """static SDL_AudioStream *g_stream;
#if defined(__ANDROID__)
#include <pthread.h>
static pthread_mutex_t xifo_audio_lock = PTHREAD_MUTEX_INITIALIZER;
static bool xifo_audio_paused;

void xifo_dsound_set_paused(bool paused)
{
	pthread_mutex_lock(&xifo_audio_lock);
	xifo_audio_paused = paused;
	if (g_stream) {
		if (paused)
			SDL_PauseAudioStreamDevice(g_stream);
		else
			SDL_ResumeAudioStreamDevice(g_stream);
	}
	pthread_mutex_unlock(&xifo_audio_lock);
}
#endif""")
    edit(5, "static int audio_open(void)\n", "static int audio_open_locked(void)\n")
    edit(5, "\tSDL_ResumeAudioStreamDevice(g_stream);\n\treturn 1;\n}",
         """#if defined(__ANDROID__)
	if (!xifo_audio_paused)
#endif
		SDL_ResumeAudioStreamDevice(g_stream);
	return 1;
}

static int audio_open(void)
{
#if defined(__ANDROID__)
	pthread_mutex_lock(&xifo_audio_lock);
#endif
	int opened = audio_open_locked();
#if defined(__ANDROID__)
	pthread_mutex_unlock(&xifo_audio_lock);
#endif
	return opened;
}""")
    edit(6, "'platforms/android/android_overlay.c', 'host/touch.c'",
         "'platforms/android/android_overlay.c', 'runtime/portable/xifo_clock.c', 'host/touch.c'")
    guest_waits(out, replace)
    for name in ("xifo_clock.c", "xifo_clock.h"):
        data = (here / name).read_bytes().replace(b"\r\n", b"\n")
        if name.endswith(".c"):
            data = data.replace(b'#include "xifo_clock.h"\n',
                                f'#include "xifo_clock.h"\n\n#define XIFO_PACER_RETURN {PACER_RETURNS[build]}\n'.encode())
        out["runtime/portable/" + name] = data
