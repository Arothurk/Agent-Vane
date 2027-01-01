// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v2.5 shared motion tokens and deterministic integer curves.
 *
 * Goal: one restrained "instrument breath" rhythm across MAIN, DETAIL, HUB,
 * AGENTS, PULSE, voice overlay and transition chrome. All helpers are inline
 * integer math (no heap, no floating point, host/device deterministic) so
 * reduce_motion and page-cache key behaviour stay predictable.
 */
#ifndef AV_MOTION_H
#define AV_MOTION_H

#include <stdint.h>

enum {
    AV_MOTION_TICK_HZ = 30,
    /* One shared 2 s breath @30 Hz: 0 at phase start, 256 at the half period. */
    AV_MOTION_BREATH_TICKS = 60,
    AV_MOTION_BREATH_HALF = 30
};

/*
 * Smoothstep-shaped breath over AV_MOTION_BREATH_TICKS, returned in Q8 (0..256).
 * The former triangle wave moved at constant speed with hard direction corners;
 * this eases into/out of each end while keeping the same ticks for min/max.
 */
static inline uint32_t av_motion_breath_q8(uint32_t tick)
{
    uint32_t ph = tick % (uint32_t)AV_MOTION_BREATH_TICKS;
    uint32_t p = (ph < (uint32_t)AV_MOTION_BREATH_HALF)
                     ? ph
                     : ((uint32_t)AV_MOTION_BREATH_TICKS - ph);
    /* p in 0..30 -> tri in 0..512 (rounded). */
    uint32_t tri = (p * 512u + 15u) / 30u;
    if (tri > 512u) {
        tri = 512u;
    }
    /* smoothstep(tri/512) * 256 = tri^2 * (3*512 - 2*tri) / 524288 */
    uint64_t num = (uint64_t)tri * (uint64_t)tri *
                   (uint64_t)(1536u - 2u * tri);
    return (uint32_t)((num + 262144u) / 524288u);
}

/* Linear map of the shared breath into [lo, hi] (inclusive, hi >= lo). */
static inline uint32_t av_motion_breath_span(uint32_t tick, uint32_t lo,
                                             uint32_t hi)
{
    if (hi <= lo) {
        return lo;
    }
    return lo + (((hi - lo) * av_motion_breath_q8(tick)) + 128u) / 256u;
}

/* Cubic ease-out in Q8: t=0 -> 0, t=256 -> 256. */
static inline uint32_t av_motion_ease_out_cubic_q8(uint32_t t)
{
    if (t == 0u) {
        return 0u;
    }
    if (t >= 256u) {
        return 256u;
    }
    uint32_t inv = 256u - t;
    uint32_t cube = inv * inv * inv;
    return 256u - (cube + 32768u) / 65536u;
}

/* Remaining strength Q8 of a fade starting at 1.0 (256) over `duration`
 * ticks using ease-out decay; returns 0 once tick >= duration. */
static inline uint32_t av_motion_fade_remaining_q8(uint32_t tick,
                                                   uint32_t duration)
{
    if (duration == 0u || tick >= duration) {
        return 0u;
    }
    uint32_t t = (tick * 256u + duration / 2u) / duration;
    return 256u - av_motion_ease_out_cubic_q8(t);
}

/* v2.7 shared veil alpha (transition, boot handoff, wake / skip). A nonzero
 * remainder below 12 is quantized away: an RGB565 black veil at alpha 1..2
 * drops dark channels by a full LSB and produces a visible tail bounce, so
 * sub-threshold tails are simply not drawn. */
static inline uint32_t av_motion_veil_alpha(uint32_t tick, uint32_t duration,
                                            uint32_t max_alpha)
{
    if (duration == 0u || tick >= duration || max_alpha == 0u) {
        return 0u;
    }
    uint32_t remain_q8 = av_motion_fade_remaining_q8(tick, duration);
    uint32_t alpha = (max_alpha * remain_q8 + 128u) / 256u;
    if (alpha < 12u) {
        return 0u;
    }
    return alpha > 255u ? 255u : alpha;
}

/* v2.7 swipe settle duration: bounce always 4 ticks; commit scales with
 * distance inside [4, 7] ticks (keeps the release+7-frame replay guarantee). */
static inline uint32_t av_motion_swipe_settle_steps(uint32_t distance_px,
                                                    int commit)
{
    if (!commit) {
        return 4u;
    }
    uint32_t steps = 3u + (distance_px + 79u) / 80u;
    if (steps < 4u) {
        steps = 4u;
    }
    if (steps > 7u) {
        steps = 7u;
    }
    return steps;
}

/* v2.7 swipe settle progress in Q16 (0..65536). Commit uses a cubic Hermite
 * from the release offset to the target with a normalized initial slope
 * m0_q8 (0..384 = 0..1.5 page-widths per settle); bounce uses a 4-tick
 * smoothstep and ignores velocity. */
static inline uint32_t av_motion_swipe_progress_q16(uint32_t elapsed,
                                                    uint32_t steps,
                                                    uint32_t m0_q8,
                                                    int commit)
{
    if (steps < 2u) {
        steps = 2u;
    }
    if (elapsed >= steps) {
        return 65536u;
    }
    if (elapsed == 0u) {
        return 0u;
    }
    uint64_t u = ((uint64_t)elapsed * 65536u) / steps;
    uint64_t u2 = (u * u) >> 16;
    uint64_t u3 = (u2 * u) >> 16;
    int64_t s;
    if (commit) {
        int64_t h01 = 3 * (int64_t)u2 - 2 * (int64_t)u3;
        int64_t h10 = (int64_t)u3 - 2 * (int64_t)u2 + (int64_t)u;
        if (h10 < 0) {
            h10 = 0;
        }
        s = h01 + ((int64_t)m0_q8 * h10) / 256;
    } else {
        uint64_t factor = 3u * 65536u - 2u * u;
        s = (int64_t)((u2 * factor) >> 16);
    }
    if (s < 0) {
        s = 0;
    }
    if (s > 65536) {
        s = 65536;
    }
    return (uint32_t)s;
}

#endif /* AV_MOTION_H */
