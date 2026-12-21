// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.2 firmware runtime: Raylib Lite Engine adapter, 480x480
 * main-screen renderer (RUNWAY // 01) and touch gesture recognition.
 *
 * The render loop is allocation-free: all state lives in host_state_t and
 * the drawing helpers use only fixed stack buffers and Raylib Lite primitives
 * verified in compat/raylib/include/raylib_lite_raylib.h.
 */
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "include/app_game_runtime.h"
/* Engine Host accepts source lists, not component include paths. Reference only
 * the model's public header so these translation units work on both targets. */
#include "../app_game/include/app_game.h"
#include "private/game_config.h"
#include "raylib_lite_raylib.h"

/* ------------------------------------------------------------------------- */
/* Palette (design/tokens.json)                                              */
/* ------------------------------------------------------------------------- */
static const Color COL_VOID = { 0, 0, 0, 255 };
static const Color COL_CARBON = { 20, 23, 26, 255 };
static const Color COL_BONE = { 240, 238, 228, 255 };
static const Color COL_ASH = { 138, 143, 152, 255 };
static const Color COL_TRACK = { 42, 46, 53, 255 };
static const Color COL_SIGNAL = { 199, 255, 58, 255 };
static const Color COL_CAUTION = { 255, 196, 0, 255 };
static const Color COL_CRITICAL = { 255, 106, 0, 255 };
static const Color COL_OVER = { 255, 46, 76, 255 };
static const Color COL_SYNC = { 77, 232, 255, 255 };
/* tick shades */
static const Color COL_TICK_MINOR = { 69, 76, 86, 255 };    /* #454C56 */
static const Color COL_TICK_MAJOR = { 107, 115, 125, 255 }; /* #6B737D */
static const Color COL_TICK_WARN = { 122, 100, 32, 255 };   /* dim caution */
static const Color COL_TICK_CRIT = { 184, 80, 0, 255 };     /* dim critical */
static const Color COL_TICK_OVER_MINOR = { 60, 26, 33, 255 };
static const Color COL_TICK_OVER_MAJOR = { 122, 30, 43, 255 };
static const Color COL_TICK_DIM_MINOR = { 36, 41, 48, 255 };
static const Color COL_TICK_DIM_MAJOR = { 52, 58, 66, 255 };
/* stale/offline: bone at 55% over black (#84837D) and a dim week segment */
static const Color COL_BONE_DIM = { 132, 131, 125, 255 };
static const Color COL_WEEK_DIM = { 95, 101, 110, 255 };

/* ------------------------------------------------------------------------- */
/* Geometry and typography (480x480, design tokens)                          */
/* ------------------------------------------------------------------------- */
enum {
    SCREEN_W = GAME_WIDTH,
    SCREEN_H = GAME_HEIGHT,
    SAFE_LEFT = 56,
    SAFE_RIGHT = 424,

    RING_CX = 240,
    RING_CY = 212,
    RING_R = 146,
    RING_W = 16,
    ARC_START_DEG = 120, /* 7:30 */
    ARC_SWEEP_DEG = 300, /* clockwise to 4:30 (420 deg), 60 deg bottom gap */
    CAP_RADIUS = 8,
    TICK_R_MINOR = 156,
    TICK_R_MAJOR = 152,
    TICK_R_OUT = 164,

    TOPBAR_PX = 16,
    TOPBAR_Y = 52,
    PROVIDER_PX = 16,
    PROVIDER_Y = 108,
    HERO_PX = 104,
    HERO_Y = 122,
    PCT_PX = 36,
    PCT_Y = HERO_Y + ((HERO_PX - PCT_PX) * 4) / 5, /* shared baseline */
    LEFT_PX = 18,
    LEFT_Y = 212,
    OUT_PX = 22,
    OUT_Y = 232,
    CHIP_PX = 18,
    CHIP_H = 36,
    CHIP_PAD_X = 16,
    CHIP_Y = 258,
    SUB_PX = 14,
    SUB_Y = 300,
    RESET_PX = 22,
    RESET_Y = 352,
    WEEK_PX = 16,
    WEEK_Y = 390,
    WEEK_SEGS = 10,
    WEEK_SEG_W = 14,
    WEEK_SEG_H = 12,
    WEEK_SEG_GAP = 4,
    HINT_PX = 13,
    HINT_Y = 457
};

#ifndef DEG2RAD
#define DEG2RAD 0.017453292519943295f
#endif
#ifndef PI_F
#define PI_F 3.14159265358979323846f
#endif

/* Built-in font has Latin-1 U+00B7 (middle dot); em dash, arrows, approx and
 * filled-circle glyphs are outside its atlas and would render as '?'. */
#define MIDDOT " \xC2\xB7 "

/* ------------------------------------------------------------------------- */
/* Gesture recognition (runtime-owned, small and allocation-free)            */
/* ------------------------------------------------------------------------- */
enum {
    TAP_SLOP_PX = 24,        /* release/movement below this is a tap */
    SWIPE_MIN_PX = 48,       /* minimum horizontal travel to count as swipe */
    TAP_MAX_TICKS = 15       /* ~500 ms at 30 Hz fixed tick */
};

typedef struct {
    app_game_handle_t game;

    /* Monotonic fixed-tick clock used for gesture duration (never wall time). */
    uint32_t clock_ticks;

    /* Single-finger gesture state (track 0 only). */
    bool pointer_down;
    bool gesture_fired;      /* one gesture per press; blocks duplicates */
    bool moved_far;          /* left the 24 px tap slop since press */
    int32_t press_x;
    int32_t press_y;
    int32_t last_x;
    int32_t last_y;
    uint32_t press_tick;
} host_state_t;

static int32_t clamp_coord(int32_t value, int32_t limit)
{
    if (value < 0) {
        return 0;
    }
    if (value >= limit) {
        return limit - 1;
    }
    return value;
}

static void gesture_clear(host_state_t *state)
{
    state->pointer_down = false;
    state->gesture_fired = false;
    state->moved_far = false;
    state->press_x = 0;
    state->press_y = 0;
    state->last_x = 0;
    state->last_y = 0;
    state->press_tick = state->clock_ticks;
}

static void gesture_begin(host_state_t *state, int32_t x, int32_t y)
{
    state->pointer_down = true;
    state->gesture_fired = false;
    state->moved_far = false;
    state->press_x = x;
    state->press_y = y;
    state->last_x = x;
    state->last_y = y;
    state->press_tick = state->clock_ticks;
}

/* Track the latest position while pressed and remember whether the finger
 * ever left the 24 px tap slop. Host event streams send moves as repeated
 * pressed pointer events, and the final release event may carry the last
 * recorded coordinates rather than a new position. */
static void gesture_observe(host_state_t *state, int32_t x, int32_t y)
{
    state->last_x = x;
    state->last_y = y;
    int32_t dx = x - state->press_x;
    int32_t dy = y - state->press_y;
    if (dx * dx + dy * dy >= TAP_SLOP_PX * TAP_SLOP_PX) {
        state->moved_far = true;
    }
}

static void gesture_finish(host_state_t *state, int32_t x, int32_t y)
{
    int32_t end_x = x;
    int32_t end_y = y;
    /* Some Host streams repeat the press coordinates on release; fall back
     * to the last pressed position in that case. */
    if (x == state->press_x && y == state->press_y &&
        (state->last_x != state->press_x || state->last_y != state->press_y)) {
        end_x = state->last_x;
        end_y = state->last_y;
    }
    gesture_observe(state, x, y);
    int32_t dx = end_x - state->press_x;
    int32_t dy = end_y - state->press_y;
    if (dx * dx + dy * dy >= TAP_SLOP_PX * TAP_SLOP_PX) {
        state->moved_far = true;
    }

    if (!state->gesture_fired) {
        int32_t adx = dx < 0 ? -dx : dx;
        int32_t ady = dy < 0 ? -dy : dy;
        uint32_t held = state->clock_ticks - state->press_tick;
        bool horizontal_swipe = adx >= SWIPE_MIN_PX && adx * 2 > ady * 3;

        if (horizontal_swipe) {
            state->gesture_fired = true;
            av_game_next_provider(state->game, dx > 0 ? 1 : -1);
        } else if (!state->moved_far && held <= TAP_MAX_TICKS) {
            state->gesture_fired = true;
            av_game_next_phase(state->game);
        }
    }
    state->pointer_down = false;
}

static int initialize(void *value, const char *asset_root)
{
    (void)asset_root;
    host_state_t *state = value;
    *state = (host_state_t) {
        0
    };
    const app_game_config_t config = {GAME_WIDTH, GAME_HEIGHT};
    if (app_game_create(&config, &state->game) != APP_GAME_OK) {
        return -1;
    }
    InitWindow(GAME_WIDTH, GAME_HEIGHT, GAME_NAME);
    SetTargetFPS(GAME_TICK_HZ);
    return 0;
}

static void shutdown(void *value)
{
    host_state_t *state = value;
    app_game_destroy(&state->game);
}

static void input(void *value, const raylib_lite_game_input_v1_t *event)
{
    host_state_t *state = value;
    if (!event || !state) {
        return;
    }
    if (event->type == RAYLIB_LITE_GAME_INPUT_POINTER && event->track_id == 0) {
        int32_t x = clamp_coord(event->x, GAME_WIDTH);
        int32_t y = clamp_coord(event->y, GAME_HEIGHT);
        bool pressed = event->pressed;
        app_game_set_pointer(state->game, x, y, pressed);
        if (pressed) {
            if (!state->pointer_down) {
                gesture_begin(state, x, y);
            } else {
                gesture_observe(state, x, y);
            }
        } else if (state->pointer_down) {
            gesture_finish(state, x, y);
        }
    } else if (event->type == RAYLIB_LITE_GAME_INPUT_CONTROL) {
        switch (event->code) {
        case RAYLIB_LITE_GAME_CONTROL_PAUSE: app_game_set_paused(state->game, true); break;
        case RAYLIB_LITE_GAME_CONTROL_RESUME: app_game_set_paused(state->game, false); break;
        case RAYLIB_LITE_GAME_CONTROL_RESET:
            app_game_reset(state->game);
            gesture_clear(state);
            break;
        default: break;
        }
    } else if (event->type == RAYLIB_LITE_GAME_INPUT_ACTION && event->pressed) {
        if (event->code == GAME_ACTION_RESET) {
            app_game_reset(state->game);
            gesture_clear(state);
        }
        if (event->code == GAME_ACTION_PAUSE) {
            app_game_set_paused(state->game, !app_game_read(state->game).paused);
        }
    }
}

static void update(void *value)
{
    host_state_t *state = value;
    if (!state) {
        return;
    }
    state->clock_ticks++;
    app_game_update(state->game);
}

/* ------------------------------------------------------------------------- */
/* Rendering helpers                                                         */
/* ------------------------------------------------------------------------- */
typedef enum {
    VIS_NORMAL = 0,
    VIS_PACE,
    VIS_WARN80,
    VIS_CRIT95,
    VIS_OVER,
    VIS_STALE,
    VIS_OFFLINE,
    VIS_UNPAIRED
} visual_state_t;

typedef struct {
    Color arc;
    Color digit;
    Color percent;
    Color eta;
    Color chip;
    Color subtext;
    Color tick_minor;
    Color tick_major;
    Color week_fill;
    Color dashed_ring;
    bool hatch;
    bool signal_cap;
    bool double_ticks;
    bool show_ticks;
    bool dashed_style;
} state_style_t;

static visual_state_t classify_view(const av_game_view_t *view)
{
    switch (view->phase) {
    case AV_PHASE_UNPAIRED: return VIS_UNPAIRED;
    case AV_PHASE_STALE: return VIS_STALE;
    case AV_PHASE_OFFLINE: return VIS_OFFLINE;
    case AV_PHASE_OVER: return VIS_OVER;
    case AV_PHASE_CRIT95: return VIS_CRIT95;
    case AV_PHASE_WARN80: return VIS_WARN80;
    case AV_PHASE_PACE: return VIS_PACE;
    case AV_PHASE_NORMAL:
    case AV_PHASE_DEMO:
    default: return VIS_NORMAL;
    }
}

static state_style_t style_for(visual_state_t state)
{
    switch (state) {
    case VIS_PACE:
        return (state_style_t) {
            .arc = COL_BONE, .digit = COL_BONE, .percent = COL_CAUTION,
            .eta = COL_CAUTION, .chip = COL_CAUTION, .subtext = COL_CAUTION,
            .tick_minor = COL_TICK_MINOR, .tick_major = COL_TICK_MAJOR,
            .week_fill = COL_BONE, .dashed_ring = COL_ASH,
            .signal_cap = true, .show_ticks = true
        };
    case VIS_WARN80:
        return (state_style_t) {
            .arc = COL_CAUTION, .digit = COL_BONE, .percent = COL_CAUTION,
            .eta = COL_CAUTION, .chip = COL_CAUTION, .subtext = COL_CAUTION,
            .tick_minor = COL_TICK_WARN, .tick_major = COL_CAUTION,
            .week_fill = COL_BONE, .dashed_ring = COL_ASH,
            .hatch = true, .signal_cap = true, .show_ticks = true
        };
    case VIS_CRIT95:
        return (state_style_t) {
            .arc = COL_CRITICAL, .digit = COL_BONE, .percent = COL_CRITICAL,
            .eta = COL_CRITICAL, .chip = COL_CRITICAL, .subtext = COL_CRITICAL,
            .tick_minor = COL_TICK_CRIT, .tick_major = COL_CRITICAL,
            .week_fill = COL_BONE, .dashed_ring = COL_ASH,
            .signal_cap = true, .double_ticks = true, .show_ticks = true
        };
    case VIS_OVER:
        return (state_style_t) {
            .arc = COL_OVER, .digit = COL_OVER, .percent = COL_OVER,
            .eta = COL_OVER, .chip = COL_OVER, .subtext = COL_OVER,
            .tick_minor = COL_TICK_OVER_MINOR, .tick_major = COL_TICK_OVER_MAJOR,
            .week_fill = COL_ASH, .dashed_ring = COL_ASH,
            .hatch = true, .show_ticks = true
        };
    case VIS_STALE:
    case VIS_OFFLINE:
        return (state_style_t) {
            .arc = COL_TRACK, .digit = COL_BONE_DIM, .percent = COL_BONE_DIM,
            .eta = COL_ASH, .chip = COL_ASH, .subtext = COL_ASH,
            .tick_minor = COL_TICK_DIM_MINOR, .tick_major = COL_TICK_DIM_MAJOR,
            .week_fill = COL_WEEK_DIM, .dashed_ring = COL_ASH,
            .show_ticks = true, .dashed_style = true
        };
    case VIS_UNPAIRED:
        return (state_style_t) {
            .arc = COL_SYNC, .digit = COL_ASH, .percent = COL_ASH,
            .eta = COL_ASH, .chip = COL_SYNC, .subtext = COL_ASH,
            .tick_minor = COL_TICK_DIM_MINOR, .tick_major = COL_TICK_DIM_MAJOR,
            .week_fill = COL_ASH, .dashed_ring = COL_SYNC,
            .show_ticks = false, .dashed_style = true
        };
    case VIS_NORMAL:
    default:
        return (state_style_t) {
            .arc = COL_BONE, .digit = COL_BONE, .percent = COL_SIGNAL,
            .eta = COL_BONE, .chip = COL_SIGNAL, .subtext = COL_SIGNAL,
            .tick_minor = COL_TICK_MINOR, .tick_major = COL_TICK_MAJOR,
            .week_fill = COL_BONE, .dashed_ring = COL_ASH,
            .signal_cap = true, .show_ticks = true
        };
    }
}

static void clamp_text_x(int *x, int width, int margin)
{
    int min_x = margin;
    int max_x = SCREEN_W - margin - width;
    if (max_x < min_x) {
        max_x = min_x;
    }
    if (*x < min_x) {
        *x = min_x;
    }
    if (*x > max_x) {
        *x = max_x;
    }
}

static void draw_text_center(const char *text, int y, int size, Color color, int cx)
{
    if (!text || !*text) {
        return;
    }
    int width = MeasureText(text, size);
    int x = cx - width / 2;
    clamp_text_x(&x, width, 4);
    if (y < 2) {
        y = 2;
    }
    if (y > SCREEN_H - size - 2) {
        y = SCREEN_H - size - 2;
    }
    DrawText(text, x, y, size, color);
}

/* Copy a bounded ASCII model field, stopping at NUL or max_src characters. */
static void copy_ascii_field(char *dst, size_t cap, const char *src, size_t max_src)
{
    size_t n = 0;
    if (cap == 0) {
        return;
    }
    if (src) {
        while (n < max_src && n + 1 < cap && src[n] != '\0') {
            unsigned char ch = (unsigned char)src[n];
            dst[n] = (ch >= 32 && ch <= 126) ? (char)ch : ' ';
            ++n;
        }
    }
    while (n > 0 && dst[n - 1] == ' ') {
        --n;
    }
    dst[n] = '\0';
}

static Vector2 ring_point(float radius, float degrees)
{
    float a = degrees * DEG2RAD;
    return (Vector2) {
        (float)RING_CX + cosf(a) * radius, (float)RING_CY + sinf(a) * radius
    };
}

/* Draw a circular arc clockwise in screen space using thick line segments. */
static void draw_arc(float start_deg, float end_deg, float radius, float thick, Color color)
{
    float span = end_deg - start_deg;
    if (span <= 0.0f) {
        return;
    }
    int segments = (int)ceilf(span / 2.0f);
    if (segments < 1) {
        segments = 1;
    }
    Vector2 prev = ring_point(radius, start_deg);
    for (int i = 1; i <= segments; ++i) {
        float deg = start_deg + span * (float)i / (float)segments;
        Vector2 next = ring_point(radius, deg);
        DrawLineEx(prev, next, thick, color);
        prev = next;
    }
}

/* 4px dashed arc (10 px dash / 8 px gap along the circumference). */
static void draw_dashed_arc(float start_deg, float end_deg, float radius, float thick, Color color)
{
    const float dash_len = 10.0f;
    const float pitch_len = 18.0f;
    float span_rad = (end_deg - start_deg) * DEG2RAD;
    float arc_len = span_rad * radius;
    for (float s = 0.0f; s < arc_len; s += pitch_len) {
        float s2 = s + dash_len;
        if (s2 > arc_len) {
            s2 = arc_len;
        }
        float a1 = start_deg * DEG2RAD + s / radius;
        float a2 = start_deg * DEG2RAD + s2 / radius;
        Vector2 p1 = {
            (float)RING_CX + cosf(a1) * radius, (float)RING_CY + sinf(a1) * radius
        };
        Vector2 p2 = {
            (float)RING_CX + cosf(a2) * radius, (float)RING_CY + sinf(a2) * radius
        };
        DrawLineEx(p1, p2, thick, color);
    }
}

/* 45-degree void slashes across the ring band, ~8 px pitch along the arc.
 * Endpoints intersect the inner/outer band circle so the cut never reaches
 * the ticks at R156. */
static void draw_arc_hatch(float start_deg, float end_deg, float radius, float thick)
{
    if (end_deg <= start_deg) {
        return;
    }
    const float half = thick * 0.5f;
    const float b = 1.41421356f * radius;
    float r_out = radius + half;
    float r_in = radius - half;
    float disc_out = b * b - 4.0f * (radius * radius - r_out * r_out);
    float disc_in = b * b - 4.0f * (radius * radius - r_in * r_in);
    if (disc_out <= 0.0f || disc_in <= 0.0f) {
        return;
    }
    float s_out = (-b + sqrtf(disc_out)) * 0.5f;
    float s_in = (-b + sqrtf(disc_in)) * 0.5f;
    float pitch_deg = (8.0f / radius) * (180.0f / PI_F);
    for (float deg = start_deg + pitch_deg * 0.5f; deg < end_deg; deg += pitch_deg) {
        float a = deg * DEG2RAD;
        float ux = cosf(a);
        float uy = sinf(a);
        /* radial direction rotated +45 degrees */
        float dx = (ux - uy) * 0.70710678f;
        float dy = (uy + ux) * 0.70710678f;
        float cx = (float)RING_CX + ux * radius;
        float cy = (float)RING_CY + uy * radius;
        Vector2 p0 = { cx + dx * s_in, cy + dy * s_in };
        Vector2 p1 = { cx + dx * s_out, cy + dy * s_out };
        DrawLineEx(p0, p1, 2.0f, COL_VOID);
    }
}

static void draw_radial_tick(float degrees, float r0, float r1, Color color)
{
    DrawLineEx(ring_point(r0, degrees), ring_point(r1, degrees), 2.0f, color);
}

static void draw_ticks(const state_style_t *style, bool double_ticks)
{
    for (int deg = 0; deg < 360; deg += 15) {
        /* bottom 60-degree opening: no ticks; skip 255/285 to clear labels */
        if ((deg >= 60 && deg <= 120) || deg == 255 || deg == 285) {
            continue;
        }
        bool major = (deg == 0 || deg == 90 || deg == 180 || deg == 270);
        float r0 = (float)(major ? TICK_R_MAJOR : TICK_R_MINOR);
        Color color = major ? style->tick_major : style->tick_minor;
        draw_radial_tick((float)deg, r0, (float)TICK_R_OUT, color);
        if (double_ticks) {
            /* parallel twin tick shifted tangentially by 3 px */
            float a = (float)deg * DEG2RAD;
            Vector2 offset = { -sinf(a) * 3.0f, cosf(a) * 3.0f };
            Vector2 p0 = ring_point(r0, (float)deg);
            Vector2 p1 = ring_point((float)TICK_R_OUT, (float)deg);
            Vector2 q0 = { p0.x + offset.x, p0.y + offset.y };
            Vector2 q1 = { p1.x + offset.x, p1.y + offset.y };
            DrawLineEx(q0, q1, 2.0f, COL_CRITICAL);
        }
    }
}

static void draw_ring(const av_game_view_t *view, visual_state_t state, const state_style_t *style)
{
    float active_deg = 0.0f;

    if (state == VIS_UNPAIRED || state == VIS_STALE || state == VIS_OFFLINE) {
        draw_arc((float)ARC_START_DEG, (float)(ARC_START_DEG + ARC_SWEEP_DEG),
                 (float)RING_R, (float)RING_W, COL_TRACK);
        draw_dashed_arc((float)ARC_START_DEG, (float)(ARC_START_DEG + ARC_SWEEP_DEG),
                        (float)RING_R, 4.0f, style->dashed_ring);
    } else {
        int pct = view->hero_left_pct;
        if (state == VIS_OVER) {
            pct = 100;
        }
        if (pct < 0) {
            pct = 0;
        }
        if (pct > 100) {
            pct = 100;
        }
        active_deg = (float)pct * ((float)ARC_SWEEP_DEG / 100.0f);
        float end_deg = (float)ARC_START_DEG + active_deg;
        if (active_deg > 0.01f) {
            draw_arc((float)ARC_START_DEG, end_deg, (float)RING_R, (float)RING_W, style->arc);
        }
        if (active_deg < (float)ARC_SWEEP_DEG - 0.01f) {
            draw_arc(end_deg, (float)(ARC_START_DEG + ARC_SWEEP_DEG),
                     (float)RING_R, (float)RING_W, COL_TRACK);
        }
        if (style->hatch) {
            if (state == VIS_OVER) {
                draw_arc_hatch((float)ARC_START_DEG,
                               (float)(ARC_START_DEG + ARC_SWEEP_DEG),
                               (float)RING_R, (float)RING_W);
            } else {
                draw_arc_hatch((float)ARC_START_DEG, end_deg, (float)RING_R, (float)RING_W);
            }
        }
    }

    if (style->show_ticks) {
        draw_ticks(style, style->double_ticks && state == VIS_CRIT95);
    }

    if (style->signal_cap && active_deg > 0.5f) {
        Vector2 cap = ring_point((float)RING_R, (float)ARC_START_DEG + active_deg);
        DrawCircle((int)lroundf(cap.x), (int)lroundf(cap.y), (float)CAP_RADIUS, COL_SIGNAL);
    }
}

static const char *fallback_phase_chip(av_phase_t phase)
{
    switch (phase) {
    case AV_PHASE_NORMAL: return "CRUISE";
    case AV_PHASE_PACE: return "EASE OFF";
    case AV_PHASE_WARN80: return "EASE OFF";
    case AV_PHASE_CRIT95: return "WRAP UP";
    case AV_PHASE_OVER: return "HOLD";
    case AV_PHASE_STALE: return "STALE";
    case AV_PHASE_OFFLINE: return "OFFLINE";
    case AV_PHASE_UNPAIRED: return "UNPAIRED";
    case AV_PHASE_DEMO: return "CRUISE";
    default: return "CRUISE";
    }
}

static const char *phase_chip_text(av_phase_t phase)
{
    if ((unsigned)phase < (unsigned)AV_PHASE_COUNT) {
        const char *label = av_phase_chip(phase);
        if (label && *label) {
            return label;
        }
    }
    return fallback_phase_chip(phase);
}

static const char *provider_text(av_provider_t provider)
{
    if ((unsigned)provider < (unsigned)AV_PROVIDER_COUNT) {
        const char *label = av_source_label(provider);
        if (label && *label) {
            return label;
        }
    }
    return "SOURCE";
}

static void draw_top_bar(const av_game_view_t *view, visual_state_t state)
{
    const char *prefix = "TOKEN DIAL // ";
    DrawText(prefix, SAFE_LEFT, TOPBAR_Y, TOPBAR_PX, COL_ASH);
    int prefix_w = MeasureText(prefix, TOPBAR_PX);
    DrawText("01", SAFE_LEFT + prefix_w, TOPBAR_Y, TOPBAR_PX, COL_BONE);

    /* Never claim LIVE: this milestone is always DEMO unless unpaired. */
    const char *label = "DEMO";
    Color color = COL_SYNC;
    if (state == VIS_UNPAIRED) {
        label = "UNPAIRED";
        color = COL_SYNC;
    } else if (view->demo) {
        label = "DEMO";
        color = COL_SYNC;
    } else if (state == VIS_OFFLINE) {
        label = "OFFLINE";
        color = COL_ASH;
    } else if (state == VIS_STALE) {
        label = "STALE";
        color = COL_ASH;
    } else {
        label = "SYNC";
        color = COL_SYNC;
    }
    int width = MeasureText(label, TOPBAR_PX);
    int tx = SAFE_RIGHT - width;
    if (tx < 8) {
        tx = 8;
    }
    int dot_x = tx - 10;
    if (dot_x < 8) {
        dot_x = 8;
    }
    DrawCircle(dot_x, TOPBAR_Y + 8, 4.0f, color);
    DrawText(label, tx, TOPBAR_Y, TOPBAR_PX, color);
}

static void draw_provider_row(const av_game_view_t *view)
{
    char text[48];
    snprintf(text, sizeof(text), "%s" MIDDOT "5H", provider_text(view->provider));
    draw_text_center(text, PROVIDER_Y, PROVIDER_PX, COL_ASH, RING_CX);
}

static void draw_hero(const av_game_view_t *view, visual_state_t state, const state_style_t *style)
{
    int pct = view->hero_left_pct;
    if (pct < 0) {
        /* Missing/unpaired: never fake 0% */
        draw_text_center("--", HERO_Y, HERO_PX,
                         state == VIS_UNPAIRED ? COL_ASH : style->digit, RING_CX);
        return;
    }
    if (pct > 100) {
        pct = 100;
    }
    char number[16];
    snprintf(number, sizeof(number), "%d", pct);
    int num_w = MeasureText(number, HERO_PX);
    int pct_w = MeasureText("%", PCT_PX);
    bool dim_state = (state == VIS_STALE || state == VIS_OFFLINE);
    const int gap = 4;
    int tilde_w = dim_state ? (HERO_PX * 30) / 100 : 0;
    int tilde_gap = dim_state ? 8 : 0;
    int total = tilde_w + tilde_gap + num_w + gap + pct_w;
    int x = RING_CX - total / 2;
    clamp_text_x(&x, total, 4);
    if (dim_state) {
        /* The bitmap font's '~' is two separated blocks at 104 px; draw the
         * prefix as a clear wave stroke so the stale/dim marker reads well. */
        int cy = HERO_Y + (HERO_PX * 46) / 100;
        float x0 = (float)x;
        float w = (float)tilde_w;
        float y0 = (float)cy;
        Vector2 wave[5] = {
            { x0, y0 },
            { x0 + w * 0.25f, y0 - 6.0f },
            { x0 + w * 0.50f, y0 },
            { x0 + w * 0.75f, y0 + 6.0f },
            { x0 + w, y0 }
        };
        for (int i = 1; i < 5; ++i) {
            DrawLineEx(wave[i - 1], wave[i], 7.0f, style->digit);
        }
        x += tilde_w + tilde_gap;
    }
    DrawText(number, x, HERO_Y, HERO_PX, style->digit);
    DrawText("%", x + num_w + gap, PCT_Y, PCT_PX, style->percent);
}

static void draw_eta_row(const av_game_view_t *view, visual_state_t state, const state_style_t *style)
{
    char text[40];
    const char *out;
    if (state == VIS_OVER) {
        int over = view->overage_pct;
        if (over < 0) {
            out = "OVER --";
        } else {
            if (over > 999) {
                over = 999;
            }
            snprintf(text, sizeof(text), "OVER +%d%%", over);
            out = text;
        }
    } else if (state == VIS_UNPAIRED || state == VIS_STALE || state == VIS_OFFLINE) {
        out = "OUT --";
    } else if (view->eta_minutes >= 0) {
        int eta = view->eta_minutes;
        if (eta > 9999) {
            eta = 9999;
        }
        snprintf(text, sizeof(text), "OUT ~ %dm", eta);
        out = text;
    } else {
        out = "OUT --";
    }
    draw_text_center(out, OUT_Y, OUT_PX, style->eta, RING_CX);
}

static void draw_chip(const av_game_view_t *view, visual_state_t state, const state_style_t *style)
{
    char label[48];
    const char *text;
    if (state == VIS_STALE || state == VIS_OFFLINE) {
        const char *base = (state == VIS_STALE) ? "STALE" : "OFFLINE";
        int age = view->age_minutes;
        if (age > 0) {
            if (age > 999) {
                age = 999;
            }
            snprintf(label, sizeof(label), "%s" MIDDOT "%dm", base, age);
        } else {
            snprintf(label, sizeof(label), "%s", base);
        }
        text = label;
    } else if (state == VIS_UNPAIRED) {
        text = "UNPAIRED";
    } else {
        text = phase_chip_text(view->phase);
    }

    int text_w = MeasureText(text, CHIP_PX);
    int width = text_w + CHIP_PAD_X * 2;
    if (width < 104) {
        width = 104;
    }
    if (width > SCREEN_W - 2 * SAFE_LEFT) {
        width = SCREEN_W - 2 * SAFE_LEFT;
    }
    int x = RING_CX - width / 2;
    int y = CHIP_Y;
    DrawRectangleRounded((Rectangle) {
        (float)x, (float)y, (float)width, (float)CHIP_H
    }, 0.9f, 8, style->chip);
    DrawRectangleRounded((Rectangle) {
        (float)(x + 2), (float)(y + 2), (float)(width - 4), (float)(CHIP_H - 4)
    }, 0.9f, 8, COL_CARBON);
    int text_x = RING_CX - text_w / 2;
    clamp_text_x(&text_x, text_w, x + 4);
    int text_y = y + (CHIP_H - CHIP_PX) / 2;
    DrawText(text, text_x, text_y, CHIP_PX, style->chip);
}

static void draw_subtext(visual_state_t state, const state_style_t *style)
{
    const char *text = NULL;
    if (state == VIS_WARN80) {
        text = "Keep some in reserve.";
    } else if (state == VIS_CRIT95) {
        text = "Hold the big push.";
    }
    if (text) {
        draw_text_center(text, SUB_Y, SUB_PX, style->subtext, RING_CX);
    }
}

static void draw_reset_row(const av_game_view_t *view, visual_state_t state)
{
    if (state == VIS_UNPAIRED) {
        draw_text_center("PAIR TO START", RESET_Y, RESET_PX, COL_ASH, RING_CX);
        return;
    }

    char clock[12];
    copy_ascii_field(clock, sizeof(clock), view->reset_clock, sizeof(view->reset_clock));

    if (state == VIS_STALE || state == VIS_OFFLINE) {
        char text[64];
        int age = view->age_minutes;
        if (age > 999) {
            age = 999;
        }
        if (age > 0 && clock[0] != '\0') {
            snprintf(text, sizeof(text), "AGE %dm" MIDDOT "RESET %s", age, clock);
        } else if (age > 0) {
            snprintf(text, sizeof(text), "AGE %dm", age);
        } else if (clock[0] != '\0') {
            snprintf(text, sizeof(text), "RESET %s", clock);
        } else {
            snprintf(text, sizeof(text), "AGE --");
        }
        draw_text_center(text, RESET_Y, RESET_PX, COL_ASH, RING_CX);
        return;
    }

    int total = view->reset_seconds;
    if (total < 0) {
        total = 0;
    }
    if (total > 359999) {
        total = 359999; /* 99:59:59 */
    }
    int hh = total / 3600;
    int mm = (total % 3600) / 60;
    int ss = total % 60;
    char text[64];
    if (clock[0] != '\0') {
        snprintf(text, sizeof(text), "RESET %02d:%02d:%02d -> %s", hh, mm, ss, clock);
    } else {
        snprintf(text, sizeof(text), "RESET %02d:%02d:%02d", hh, mm, ss);
    }
    int width = MeasureText(text, RESET_PX);
    int x = RING_CX - width / 2;
    clamp_text_x(&x, width, 4);
    /* Draw once in bone, then overlay the RESET label in ash so spacing stays identical. */
    DrawText(text, x, RESET_Y, RESET_PX, COL_BONE);
    DrawText("RESET", x, RESET_Y, RESET_PX, COL_ASH);
}

static void draw_week_row(const av_game_view_t *view, visual_state_t state, const state_style_t *style)
{
    char week_clock[20];
    copy_ascii_field(week_clock, sizeof(week_clock), view->week_reset_clock,
                     sizeof(view->week_reset_clock));
    const char *clock_text = week_clock[0] != '\0' ? week_clock : "3d04h";

    int pct = view->week_left_pct;
    if (pct < 0) {
        pct = 0;
    }
    if (pct > 100) {
        pct = 100;
    }

    char value[48];
    Color text_color = COL_BONE;
    bool dim_state = (state == VIS_STALE || state == VIS_OFFLINE);
    if (state == VIS_UNPAIRED) {
        snprintf(value, sizeof(value), "--");
        text_color = COL_ASH;
    } else if (dim_state) {
        snprintf(value, sizeof(value), "%d%%" MIDDOT "%s", pct, clock_text);
        text_color = COL_ASH;
    } else {
        snprintf(value, sizeof(value), "%d%%" MIDDOT "%s", pct, clock_text);
        text_color = (state == VIS_OVER) ? COL_ASH : COL_BONE;
    }

    int wk_w = MeasureText("WK", WEEK_PX);
    int val_w = MeasureText(value, WEEK_PX);
    int pitch = WEEK_SEG_W + WEEK_SEG_GAP;
    int bar_w = WEEK_SEGS * WEEK_SEG_W + (WEEK_SEGS - 1) * WEEK_SEG_GAP;
    int gap1 = 10;
    int gap2 = 14;
    int total = wk_w + gap1 + bar_w + gap2 + val_w;
    int x = RING_CX - total / 2;
    if (x < SAFE_LEFT) {
        x = SAFE_LEFT;
    }
    if (x + total > SAFE_RIGHT) {
        x = SAFE_RIGHT - total;
    }
    if (x < 4) {
        x = 4;
    }

    DrawText("WK", x, WEEK_Y, WEEK_PX, COL_ASH);
    int bx = x + wk_w + gap1;
    int by = WEEK_Y + (WEEK_PX - WEEK_SEG_H) / 2;
    for (int i = 0; i < WEEK_SEGS; ++i) {
        DrawRectangle(bx + i * pitch, by, WEEK_SEG_W, WEEK_SEG_H, COL_TRACK);
    }
    if (state != VIS_UNPAIRED) {
        int scaled = pct * WEEK_SEGS; /* 0..1000 */
        int full = scaled / 100;
        int rem = scaled % 100;
        if (full > WEEK_SEGS) {
            full = WEEK_SEGS;
        }
        for (int i = 0; i < full; ++i) {
            DrawRectangle(bx + i * pitch, by, WEEK_SEG_W, WEEK_SEG_H, style->week_fill);
        }
        if (full < WEEK_SEGS && rem > 0) {
            int pw = (WEEK_SEG_W * rem + 50) / 100;
            if (pw < 2) {
                pw = 2;
            }
            if (pw > WEEK_SEG_W) {
                pw = WEEK_SEG_W;
            }
            DrawRectangle(bx + full * pitch, by, pw, WEEK_SEG_H, style->week_fill);
        }
    }
    DrawText(value, bx + bar_w + gap2, WEEK_Y, WEEK_PX, text_color);
}

static void draw_screen(const av_game_view_t *view)
{
    visual_state_t state = classify_view(view);
    state_style_t style = style_for(state);

    draw_top_bar(view, state);
    draw_ring(view, state, &style);
    draw_provider_row(view);
    draw_hero(view, state, &style);
    draw_text_center("LEFT", LEFT_Y, LEFT_PX, COL_ASH, RING_CX);
    draw_eta_row(view, state, &style);
    draw_chip(view, state, &style);
    draw_subtext(state, &style);
    draw_reset_row(view, state);
    draw_week_row(view, state, &style);
    draw_text_center("TAP: STATE" MIDDOT "SWIPE: SOURCE", HINT_Y, HINT_PX, COL_ASH, RING_CX);
}

static int render(void *value)
{
    host_state_t *state = value;
    if (!state || !state->game) {
        return -1;
    }
    BeginDrawing();
    if (!raylib_lite_raylib_frame_available()) {
        EndDrawing();
        return 0;
    }
    ClearBackground(COL_VOID);
    av_game_view_t view = av_game_view(state->game);
    draw_screen(&view);
    EndDrawing();
    return 0;
}

static uint32_t state_hash(const void *value)
{
    const app_game_snapshot_t state = app_game_read(((const host_state_t *)value)->game);
    /* Hash named fields, avoiding platform-dependent struct padding. */
    uint32_t hash = state.tick;
    hash = hash * 31U + (uint32_t)state.pointer_x;
    hash = hash * 31U + (uint32_t)state.pointer_y;
    hash = hash * 31U + state.pointer_down;
    return hash * 31U + state.paused;
}

static int state_json(const void *value, char *output, size_t capacity)
{
    if (!output || !capacity) {
        return -1;
    }
    const app_game_snapshot_t state = app_game_read(((const host_state_t *)value)->game);
    int size = snprintf(output, capacity,
                        "{\"phase\":\"%s\",\"tick\":%lu,\"pointer_x\":%ld,\"pointer_y\":%ld,"
                        "\"pointer_down\":%s,\"state_hash\":\"%08lx\"}",
                        state.paused ? "paused" : "running", (unsigned long)state.tick,
                        (long)state.pointer_x, (long)state.pointer_y,
                        state.pointer_down ? "true" : "false", (unsigned long)state_hash(value));
    return size < 0 || (size_t)size >= capacity ? -1 : size;
}

static const raylib_lite_game_module_v1_t s_module = {
    .descriptor = {
        RAYLIB_LITE_GAME_MODULE_ABI_V1, GAME_NAME, GAME_NAME,
        GAME_WIDTH, GAME_HEIGHT, GAME_TICK_HZ, 1
    },
    .state_size = sizeof(host_state_t),
    .initialize = initialize, .shutdown = shutdown, .input = input,
    .update = update, .render = render,
    .state_hash = state_hash, .state_json = state_json,
};

const raylib_lite_game_module_v1_t *app_game_runtime_module(void)
{
    return &s_module;
}
