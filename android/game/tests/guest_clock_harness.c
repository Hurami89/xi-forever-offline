#include <assert.h>

#include "xifo_clock.h"

#define MS UINT64_C(1000000)

struct retail_calibration {
    uint32_t last_tick;
    unsigned last_second;
    unsigned good_samples;
    bool armed;
    double scale;
};

static void sample_retail(struct retail_calibration *calibration, uint64_t guest_ns,
                          uint64_t local_ms)
{
    const uint32_t tick = (uint32_t)(guest_ns / MS);
    const uint32_t elapsed = tick - calibration->last_tick;
    const unsigned second = (unsigned)(local_ms / 1000 % 60);
    if (elapsed <= 4000 || second == calibration->last_second)
        return;
    const unsigned delta_seconds = (second + 60 - calibration->last_second) % 60;
    const int drift = (int)elapsed - (int)(delta_seconds * 1000);
    calibration->last_tick = tick;
    calibration->last_second = second;
    if (drift <= -1500 || drift >= 1500) {
        if (calibration->armed) {
            calibration->scale = (double)elapsed / (delta_seconds * 1000);
            calibration->good_samples = 0;
        }
        calibration->armed = true;
    } else if (calibration->armed && ++calibration->good_samples == 4) {
        calibration->armed = false;
        calibration->good_samples = 0;
        calibration->scale = 1.0;
    }
}

static void check_pacer_pause_sequence(void)
{
    const uint64_t epoch_ms = 500;
    const uint64_t pauses_ms[] = { 95938, 0, 2529, 7660, 0, 0, 0, 0 };
    const double previous_scale[] = { 1.0, 1.0, 4001.0 / 6000, 4001.0 / 12000,
                                      4001.0 / 12000, 4001.0 / 12000, 4001.0 / 12000, 1.0 };
    struct xifo_clock clock = { 0 };
    struct retail_calibration uncorrected = { .scale = 1.0 };
    struct retail_calibration corrected = uncorrected;
    uint64_t host = 0;
    for (unsigned i = 0; i < sizeof pauses_ms / sizeof pauses_ms[0]; ++i) {
        if (pauses_ms[i]) {
            xifo_clock_set_paused(&clock, host, true);
            host += pauses_ms[i] * MS;
            xifo_clock_set_paused(&clock, host, false);
        }
        host += 4001 * MS;
        const uint64_t guest = xifo_clock_read(&clock, host);
        sample_retail(&uncorrected, guest, epoch_ms + host / MS);
        sample_retail(&corrected, guest, xifo_pacer_reference_ms(epoch_ms, guest));
        assert(uncorrected.scale == previous_scale[i]);
        assert(!corrected.armed && corrected.scale == 1.0);
    }

    const uint64_t guest_at_lock = xifo_clock_read(&clock, host);
    xifo_clock_set_paused(&clock, host, true);
    host += 10 * MS;
    const uint64_t suspended_calendar_ms = 8 * 3600 * UINT64_C(1000) + 32000;
    assert(xifo_pacer_reference_ms(epoch_ms, xifo_clock_read(&clock, host)) ==
           epoch_ms + guest_at_lock / MS);
    xifo_clock_set_paused(&clock, host, false);
    host += 4001 * MS;
    const uint64_t guest = xifo_clock_read(&clock, host);
    sample_retail(&uncorrected, guest, epoch_ms + host / MS + suspended_calendar_ms);
    sample_retail(&corrected, guest, xifo_pacer_reference_ms(epoch_ms, guest));
    assert(uncorrected.armed && !corrected.armed);
    assert(corrected.scale == 1.0);
}

int main(void)
{
    const uint64_t pauses_ms[] = { 40000, 140000, 340000, 3600000, 32400000, 604800000,
                                  (UINT64_C(1) << 32) + 5000 };
    struct xifo_clock clock = { 0 };
    uint64_t host = (UINT32_MAX - UINT64_C(10)) * MS;
    uint64_t guest = host;

    assert(xifo_clock_read(&clock, host) == host);
    assert(xifo_clock_set_paused(&clock, host, false) == 0);
    for (unsigned i = 0; i < sizeof pauses_ms / sizeof pauses_ms[0]; ++i) {
        const uint64_t last_packet = guest - 25 * MS;
        const uint64_t timeout = 90000 * MS;

        assert(xifo_clock_set_paused(&clock, host, true) == 0);
        host += pauses_ms[i] * MS / 2;
        assert(xifo_clock_set_paused(&clock, host, true) == 1);
        assert(xifo_clock_read(&clock, host) == guest);
        host += pauses_ms[i] * MS / 2;
        assert(xifo_clock_set_paused(&clock, host, false) == 1);
        assert(xifo_clock_read(&clock, host) == guest);
        assert(xifo_clock_read(&clock, host) - last_packet == 25 * MS);
        assert(xifo_clock_read(&clock, host) - last_packet < timeout);

        host += 40 * MS;
        guest += 40 * MS;
        assert(xifo_clock_set_paused(&clock, host, false) == 0);
        assert(xifo_clock_read(&clock, host) == guest);
        assert((uint32_t)(xifo_clock_read(&clock, host) / MS) -
               (uint32_t)(last_packet / MS) == 65);
    }
    assert(xifo_clock_read(&clock, host + 90000 * MS) - guest == 90000 * MS);
    clock = (struct xifo_clock){ 0 };
    assert(xifo_clock_read(&clock, host) == host);
    check_pacer_pause_sequence();
    return 0;
}
