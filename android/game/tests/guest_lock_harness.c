#include <assert.h>
#include <jni.h>
#include <pthread.h>
#include <stdbool.h>
#include <time.h>

#include "portable/gthread.h"
#include "portable/plat.h"
#include "portable/winapi/kobj.h"

void Java_org_libsdl_app_SDLActivity_nativeSetXifoClockPaused(
    JNIEnv *env, jclass activity, jboolean paused);

static pthread_mutex_t events_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t events = PTHREAD_COND_INITIALIZER;
static unsigned parked, timed_retries;
static bool acquired;
static uint32_t waiting_event;
static uint64_t host_clock_offset;

int __real_pthread_cond_wait(pthread_cond_t *condition, pthread_mutex_t *lock);
void __real_plat_wait32_ms(volatile uint32_t *addr, uint32_t expected, uint32_t ms);
uint64_t __real_rt_monotonic_ns(void);

uint64_t __wrap_rt_monotonic_ns(void)
{
    return __real_rt_monotonic_ns() + host_clock_offset;
}

int __wrap_pthread_cond_wait(pthread_cond_t *condition, pthread_mutex_t *lock)
{
    pthread_mutex_lock(&events_lock);
    parked++;
    pthread_cond_signal(&events);
    pthread_mutex_unlock(&events_lock);
    return __real_pthread_cond_wait(condition, lock);
}

void __wrap_plat_wait32_ms(volatile uint32_t *addr, uint32_t expected, uint32_t ms)
{
    if (waiting_event != 0) {
        if (timed_retries++ == 0) {
            Java_org_libsdl_app_SDLActivity_nativeSetXifoClockPaused(NULL, NULL, JNI_TRUE);
            host_clock_offset += UINT64_C(15) * 60 * 1000000000;
            Java_org_libsdl_app_SDLActivity_nativeSetXifoClockPaused(NULL, NULL, JNI_FALSE);
        } else {
            k_event_set(waiting_event, 1);
        }
        return;
    }
    pthread_mutex_lock(&events_lock);
    timed_retries++;
    pthread_cond_signal(&events);
    pthread_mutex_unlock(&events_lock);
    __real_plat_wait32_ms(addr, expected, ms);
}

uint32_t rt_lock_contended;
void xifo_dsound_set_paused(bool paused) { (void)paused; }
void rt_log(const char *format, ...) { (void)format; }

static void *take_guest_lock(void *unused)
{
    (void)unused;
    gt_lock();
    acquired = true;
    gt_unlock();
    return NULL;
}

static void wait_for_park(unsigned count)
{
    struct timespec deadline;
    assert(clock_gettime(CLOCK_REALTIME, &deadline) == 0);
    deadline.tv_sec += 5;
    pthread_mutex_lock(&events_lock);
    while (parked < count && timed_retries == 0)
        assert(pthread_cond_timedwait(&events, &events_lock, &deadline) == 0);
    assert(parked >= count && timed_retries == 0);
    pthread_mutex_unlock(&events_lock);
}

static void test_pause(void)
{
    pthread_t waiter;
    parked = timed_retries = 0;
    acquired = false;
    gt_lock();
    Java_org_libsdl_app_SDLActivity_nativeSetXifoClockPaused(NULL, NULL, JNI_TRUE);
    assert(pthread_create(&waiter, NULL, take_guest_lock, NULL) == 0);
    wait_for_park(1);

    /* A repeated pause leaves the waiter parked. */
    Java_org_libsdl_app_SDLActivity_nativeSetXifoClockPaused(NULL, NULL, JNI_TRUE);
    gt_unlock();
    Java_org_libsdl_app_SDLActivity_nativeSetXifoClockPaused(NULL, NULL, JNI_FALSE);
    assert(pthread_join(waiter, NULL) == 0);
    assert(acquired);
}

int main(void)
{
    test_pause();
    test_pause();
    timed_retries = 0;
    waiting_event = k_event(1, 0);
    assert(waiting_event != 0);
    assert(k_wait(&waiting_event, 1, 0, 1000) == K_WAIT_OBJECT_0);
    assert(timed_retries == 2);
    k_close(waiting_event);
    return 0;
}
