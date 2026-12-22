// SPDX-License-Identifier: Apache-2.0
/* Token Dial v0.6 device hardware feedback abstraction (haptics now; host no-op). */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Initialize hardware feedback (device: board haptic capability; host: no-op). */
void av_hw_init(void);
void av_hw_shutdown(void);

/* Advance pulse timeout; call once per 30 Hz tick with the monotonic tick. */
void av_hw_tick(uint32_t tick);

/* Non-blocking haptic pulse. strength_pct 0..100, duration_ms capped <= 600.
 * A later pulse replaces the active one; duration_ms <= 0 stops immediately. */
void av_hw_haptic_pulse(uint8_t strength_pct, uint16_t duration_ms);
void av_hw_haptic_stop(void);
bool av_hw_haptic_available(void);

#ifdef __cplusplus
}
#endif
