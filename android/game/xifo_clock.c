#include <jni.h>
#include <pthread.h>
#include <stdatomic.h>

#include "runtime.h"
#include "plat.h"
#include "xifo_clock.h"

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t resumed = PTHREAD_COND_INITIALIZER;
static struct xifo_clock clock_state;
static _Atomic uint64_t pacer_epoch_ms;

void xifo_dsound_set_paused(bool paused);

int xifo_guest_wait_while_paused(void)
{
	if (!atomic_load_explicit(&pacer_epoch_ms, memory_order_acquire))
		return 0;
	pthread_mutex_lock(&lock);
	bool waited = clock_state.paused;
	while (clock_state.paused)
		pthread_cond_wait(&resumed, &lock);
	pthread_mutex_unlock(&lock);
	return waited;
}

uint64_t xifo_guest_monotonic_ns(void)
{
	if (!atomic_load_explicit(&pacer_epoch_ms, memory_order_acquire))
		return rt_monotonic_ns();
	pthread_mutex_lock(&lock);
	while (clock_state.paused)
		pthread_cond_wait(&resumed, &lock);
	uint64_t now = xifo_clock_read(&clock_state, rt_monotonic_ns());
	pthread_mutex_unlock(&lock);
	return now;
}

uint64_t xifo_guest_local_time_ms(uint32_t return_address, uint32_t relocation)
{
	uint64_t epoch = atomic_load_explicit(&pacer_epoch_ms, memory_order_acquire);
	if (!epoch || return_address != XIFO_PACER_RETURN + relocation)
		return plat_wall_ms();
	return xifo_pacer_reference_ms(epoch, xifo_guest_monotonic_ns());
}

JNIEXPORT void JNICALL
Java_org_libsdl_app_SDLActivity_nativeSetXifoClockPaused(
	JNIEnv *env, jclass activity, jboolean paused)
{
	(void)env;
	(void)activity;

	pthread_mutex_lock(&lock);
	uint64_t now = rt_monotonic_ns();
	if (paused && !atomic_load_explicit(&pacer_epoch_ms, memory_order_relaxed))
		atomic_store_explicit(&pacer_epoch_ms, plat_wall_ms() - now / 1000000u,
				      memory_order_release);
	bool changed = xifo_clock_set_paused(&clock_state, now, paused) != paused;
	if (!paused)
		pthread_cond_broadcast(&resumed);
	pthread_mutex_unlock(&lock);
	if (changed)
		xifo_dsound_set_paused(paused);
}
