// SPDX-License-Identifier: Apache-2.0
/* Token Dial v0.3 shared visual tokens (RUNWAY // 余量开环). */
#pragma once

#include "raylib_lite_raylib.h"

/* Palette — must stay aligned with token_dial/design/tokens.json. */
#define AV_COL_VOID        ((Color){ 0, 0, 0, 255 })
#define AV_COL_CARBON      ((Color){ 20, 23, 26, 255 })
#define AV_COL_BONE        ((Color){ 240, 238, 228, 255 })
#define AV_COL_ASH         ((Color){ 138, 143, 152, 255 })
#define AV_COL_TRACK       ((Color){ 42, 46, 53, 255 })
#define AV_COL_SIGNAL      ((Color){ 199, 255, 58, 255 })
#define AV_COL_CAUTION     ((Color){ 255, 196, 0, 255 })
#define AV_COL_CRITICAL    ((Color){ 255, 106, 0, 255 })
#define AV_COL_OVER        ((Color){ 255, 46, 76, 255 })
#define AV_COL_SYNC        ((Color){ 77, 232, 255, 255 })
#define AV_COL_DIM_BONE    ((Color){ 132, 131, 125, 255 })
#define AV_COL_WEEK_DIM    ((Color){ 126, 132, 142, 255 })
#define AV_COL_TICK_MINOR  ((Color){ 69, 76, 86, 255 })
#define AV_COL_TICK_MAJOR  ((Color){ 107, 115, 125, 255 })
#define AV_COL_TICK_WARN   ((Color){ 122, 100, 32, 255 })
#define AV_COL_TICK_CRIT   ((Color){ 184, 80, 0, 255 })
#define AV_COL_TICK_OVER_MINOR ((Color){ 60, 26, 33, 255 })
#define AV_COL_TICK_OVER_MAJOR ((Color){ 122, 30, 43, 255 })
#define AV_COL_TICK_DIM_MINOR  ((Color){ 36, 41, 48, 255 })
#define AV_COL_TICK_DIM_MAJOR  ((Color){ 52, 58, 66, 255 })
#define AV_COL_DIVIDER     ((Color){ 39, 43, 50, 255 })
#define AV_COL_CARD        ((Color){ 15, 17, 20, 255 })

/* v2.3 instrument material tokens (shared cards, chips, wells, hairlines). */
#define AV_COL_SURFACE_TOP     ((Color){ 23, 27, 32, 255 })
#define AV_COL_SURFACE_BOT     ((Color){ 12, 15, 20, 255 })
#define AV_COL_SURFACE_SEL_TOP ((Color){ 28, 34, 39, 255 })
#define AV_COL_SURFACE_SEL_BOT ((Color){ 14, 16, 19, 255 })
#define AV_COL_CHIP_TOP        ((Color){ 27, 31, 37, 255 })
#define AV_COL_CHIP_BOT        ((Color){ 11, 13, 16, 255 })
#define AV_COL_CONTROL_TOP     ((Color){ 34, 39, 46, 255 })
#define AV_COL_CONTROL_BOT     ((Color){ 24, 28, 34, 255 })
#define AV_COL_HAIRLINE_BASE   ((Color){ 150, 164, 184, 255 })
#define AV_COL_WELL_TOP        ((Color){ 40, 45, 52, 255 })
#define AV_COL_WELL_BOT        ((Color){ 28, 32, 38, 255 })
#define AV_COL_BEVEL_LIGHT     ((Color){ 48, 53, 61, 255 })
#define AV_COL_BEVEL_DEEP      ((Color){ 20, 23, 27, 255 })
#define AV_COL_SHEEN           ((Color){ 255, 255, 255, 255 })
#define AV_COL_STROKE_SOFT     ((Color){ 60, 66, 76, 255 })

/* Return `c` with its alpha channel replaced (no new color literal). */
static inline Color av_with_alpha(Color c, unsigned alpha)
{
    if (alpha > 255u) {
        alpha = 255u;
    }
    c.a = (unsigned char)alpha;
    return c;
}

/* v0.9 accent themes (UI selection/emphasis only; LIVE/DEMO semantic dot and
 * status colors stay fixed). theme: 0=SIGNAL 1=CYAN 2=AMBER 3=VIOLET
 * 4=CORAL; any invalid value falls back to 0 (SIGNAL). */
static inline Color av_accent_color(int theme)
{
    switch (theme) {
    case 1:
        return (Color){ 77, 232, 255, 255 };  /* CYAN */
    case 2:
        return (Color){ 255, 196, 0, 255 };   /* AMBER */
    case 3:
        return (Color){ 176, 140, 255, 255 }; /* VIOLET */
    case 4:
        return (Color){ 255, 110, 100, 255 }; /* CORAL */
    case 0:
    default:
        return (Color){ 199, 255, 58, 255 };  /* SIGNAL */
    }
}

/* Geometry (480x480 physical pixels). */
enum {
    AV_SCREEN_W = 480,
    AV_SCREEN_H = 480,
    AV_CX = 240,
    AV_CY = 230,
    AV_RING_R = 150,
    AV_RING_W = 20
};
#define AV_RING_START_DEG 120.0f
#define AV_RING_SWEEP_DEG 300.0f
