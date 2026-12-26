// SPDX-License-Identifier: Apache-2.0
/* Token Dial v2.6 ZERO SWEEP boot wake sequence: pure timing + draw entry.
 *
 * Boot is a post-first-present instrument wake sequence, never a loading or
 * self-test screen. Normal mode runs 30 ticks (1000 ms) and hands off to MAIN
 * with a 4-tick fade; reduce_motion shows a static plate for 12 ticks (400 ms)
 * and hard-cuts to MAIN. No data, status, clock, sound, haptics, NVS writes or
 * panel brightness commands belong to this module.
 */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "av_ui_state.h"

#define AV_BOOT_TICKS_NORMAL 30u
#define AV_BOOT_TICKS_REDUCE 12u
#define AV_BOOT_FADE_TICKS 4u
#define AV_BOOT_FADE_ALPHA 100u
#define AV_BOOT_START_DEG 420.0f
#define AV_BOOT_ZERO_DEG 120.0f

static inline float av_boot_clamp01(float v)
{
    if (v < 0.0f) {
        return 0.0f;
    }
    if (v > 1.0f) {
        return 1.0f;
    }
    return v;
}

static inline float av_boot_ease_out_cubic(float t)
{
    t = av_boot_clamp01(t);
    float inv = 1.0f - t;
    return 1.0f - inv * inv * inv;
}

static inline float av_boot_ease_in_out_cubic(float t)
{
    t = av_boot_clamp01(t);
    if (t < 0.5f) {
        return 4.0f * t * t * t;
    }
    float u = -2.0f * t + 2.0f;
    return 1.0f - (u * u * u) * 0.5f;
}

static inline uint32_t av_boot_duration_ticks(bool reduce_motion)
{
    return reduce_motion ? AV_BOOT_TICKS_REDUCE : AV_BOOT_TICKS_NORMAL;
}

/* Track sweep p=0..9 (ease-out cubic to 300 degrees). */
static inline float av_boot_track_sweep_deg(uint32_t p)
{
    return 300.0f * av_boot_ease_out_cubic((float)p / 9.0f);
}

/* Tick wipe front angle p=2..12 (relative degrees 0..300). */
static inline float av_boot_tick_wipe_deg(uint32_t p)
{
    if (p <= 2u) {
        return 0.0f;
    }
    return 300.0f * av_boot_ease_out_cubic((float)(p - 2u) / 10.0f);
}

/* Probe angle: 420 deg full-scale -> 120 deg zero over p=8..26. */
static inline float av_boot_probe_angle_deg(uint32_t p)
{
    if (p <= 8u) {
        return AV_BOOT_START_DEG;
    }
    if (p >= 26u) {
        return AV_BOOT_ZERO_DEG;
    }
    float t = (float)(p - 8u) / 18.0f;
    return AV_BOOT_START_DEG -
           (AV_BOOT_START_DEG - AV_BOOT_ZERO_DEG) *
               av_boot_ease_in_out_cubic(t);
}

/* Probe trail length behind the cap: 0 at placement, ramps to 18 deg,
 * stays 18 through the sweep, then collapses 18 -> 0 over p=26..30. */
static inline float av_boot_trail_deg(uint32_t p)
{
    if (p <= 8u || p >= 30u) {
        return 0.0f;
    }
    if (p < 10u) {
        return 18.0f * (float)(p - 8u) * 0.5f;
    }
    if (p <= 26u) {
        return 18.0f;
    }
    return 18.0f * (float)(30u - p) * 0.25f;
}

/* Probe alpha: fade in p=6..8, hold, fade out p=27..30. */
static inline unsigned av_boot_probe_alpha(uint32_t p)
{
    if (p < 6u) {
        return 0u;
    }
    if (p < 8u) {
        float t = (float)(p - 6u) * 0.5f;
        return (unsigned)(255.0f * av_boot_ease_out_cubic(t) + 0.5f);
    }
    if (p <= 27u) {
        return 255u;
    }
    if (p >= 30u) {
        return 0u;
    }
    return (255u * (30u - p)) / 3u;
}

/* Center nameplate alpha: main p=5..10, subtitle p=7..12; both fade p=27..30. */
static inline unsigned av_boot_name_alpha(uint32_t p, bool subtitle)
{
    const uint32_t start = subtitle ? 7u : 5u;
    const uint32_t dur = 5u;
    if (p < start) {
        return 0u;
    }
    unsigned a;
    if (p < start + dur) {
        float t = (float)(p - start) / (float)dur;
        a = (unsigned)(255.0f * av_boot_ease_out_cubic(t) + 0.5f);
    } else {
        a = 255u;
    }
    if (p > 27u) {
        if (p >= 30u) {
            return 0u;
        }
        unsigned out = (255u * (30u - p)) / 3u;
        if (out < a) {
            a = out;
        }
    }
    return a;
}

/* Main nameplate slides down from +6 px to rest over p=5..10. */
static inline int av_boot_name_dy(uint32_t p)
{
    if (p <= 5u) {
        return 6;
    }
    if (p >= 10u) {
        return 0;
    }
    float t = (float)(p - 5u) / 5.0f;
    float dy = 6.0f * (1.0f - av_boot_ease_out_cubic(t));
    return (int)(dy + 0.5f);
}

/* Render the boot frame for elapsed tick p (0..29 normal, 0..11 plate).
 * Uses only ui->accent_theme and ui->reduce_motion; independent of view data. */
void av_boot_draw(const av_ui_state_t *ui, uint32_t p);
