// SPDX-License-Identifier: Apache-2.0
/* Token Dial v0.6 hardware feedback abstraction: non-blocking haptic pulse.
 * Device implementation uses the board haptic capability exposed through
 * examples_common; host simulator builds compile to safe no-ops. */
#include "av_hw.h"

static bool s_available;
static bool s_active;
static uint8_t s_ticks_left;

#if defined(ESP_PLATFORM)
#include "esp_err.h"
#include "raylib_lite_example_board.h"

static void hw_write(uint8_t strength)
{
    (void)raylib_lite_example_board_haptic_set(strength);
}
#else
static void hw_write(uint8_t strength)
{
    (void)strength;
}
#endif

void av_hw_init(void)
{
    s_active = false;
    s_ticks_left = 0;
#if defined(ESP_PLATFORM)
    s_available = (raylib_lite_example_board_haptic_init() == ESP_OK);
#else
    s_available = false;
#endif
    if (s_available) {
        hw_write(0);
    }
}

void av_hw_shutdown(void)
{
    av_hw_haptic_stop();
    s_available = false;
}

void av_hw_tick(uint32_t tick)
{
    (void)tick;
    if (!s_active) {
        return;
    }
    if (s_ticks_left > 0) {
        s_ticks_left--;
    }
    if (s_ticks_left == 0) {
        s_active = false;
        if (s_available) {
            hw_write(0);
        }
    }
}

void av_hw_haptic_pulse(uint8_t strength_pct, uint16_t duration_ms)
{
    if (!s_available || strength_pct == 0 || duration_ms == 0) {
        av_hw_haptic_stop();
        return;
    }
    if (strength_pct > 100) {
        strength_pct = 100;
    }
    if (duration_ms > 600) {
        duration_ms = 600;
    }
    /* Round up to at least one 30 Hz tick. */
    uint32_t ticks = ((uint32_t)duration_ms * 30U + 999U) / 1000U;
    if (ticks > 255U) {
        ticks = 255U;
    }
    if (ticks == 0) {
        ticks = 1;
    }
    s_ticks_left = (uint8_t)ticks;
    s_active = true;
    hw_write(strength_pct);
}

void av_hw_haptic_stop(void)
{
    s_active = false;
    s_ticks_left = 0;
    if (s_available) {
        hw_write(0);
    }
}

bool av_hw_haptic_available(void)
{
    return s_available;
}
