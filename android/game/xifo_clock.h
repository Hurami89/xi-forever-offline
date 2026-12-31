#pragma once

#include <stdbool.h>
#include <stdint.h>

/* The host clock already excludes kernel sleep. */
struct xifo_clock {
	uint64_t paused_at;
	uint64_t paused_total;
	bool paused;
};

static inline uint64_t xifo_clock_read(const struct xifo_clock *clock,
					   uint64_t now)
{
	return (clock->paused ? clock->paused_at : now) - clock->paused_total;
}

/* The retail pacer's reference clock follows the same elapsed time as
 * its timeGetTime timer, anchored to wall time once at offline startup. */
static inline uint64_t xifo_pacer_reference_ms(uint64_t epoch_ms,
						 uint64_t guest_ns)
{
	return epoch_ms + guest_ns / 1000000u;
}

/* Sets paused, returning the previous state. */
static inline int xifo_clock_set_paused(struct xifo_clock *clock,
					    uint64_t now, bool paused)
{
	int was = clock->paused;

	if (paused == clock->paused)
		return was;
	if (paused)
		clock->paused_at = now;
	else
		clock->paused_total += now - clock->paused_at;
	clock->paused = paused;
	return was;
}
