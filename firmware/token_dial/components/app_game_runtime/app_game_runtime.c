// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.3 firmware runtime: Raylib Lite Engine adapter, screen state
 * machine, touch gesture recognition and derived reset countdown.
 *
 * Rendering lives in av_main_screen.c / av_secondary.c (crisp vector shapes and
 * OFL typography); this file owns ABI glue, input translation, screen routing
 * and per-instance state. The render loop is allocation-free.
 */
#include <stdio.h>
#include "include/app_game_runtime.h"
/* Engine Host accepts source lists, not component include paths. Reference only
 * the model's public header so these translation units work on both targets. */
#include "../app_game/include/app_game.h"
#include "av_main_screen.h"
#include "av_secondary.h"
#include "av_theme.h"
#include "private/game_config.h"
#include "raylib_lite_raylib.h"

/* Screens owned by the runtime state machine. */
typedef enum {
    AV_SCREEN_MAIN = 0,
    AV_SCREEN_PULSE = 1,
    AV_SCREEN_HUB = 2
} av_screen_t;

/* Fixed milestone label shown by the screen modules (always demo data). */
#define AV_MILESTONE_LABEL "DEMO"

/* ------------------------------------------------------------------------- */
/* Gesture recognition (runtime-owned, small and allocation-free)            */
/* ------------------------------------------------------------------------- */
enum {
    TAP_SLOP_PX = 24,        /* release/movement below this is a tap */
    SWIPE_MIN_PX = 48,       /* minimum travel to count as a swipe */
    TAP_MAX_TICKS = 15,      /* ~500 ms at 30 Hz fixed tick */
    LONG_PRESS_TICKS = 18    /* ~600 ms still hold at 30 Hz fixed tick */
};

typedef struct {
    app_game_handle_t game;

    /* Monotonic fixed-tick clock used for gesture duration (never wall time). */
    uint32_t clock_ticks;

    /* Active screen and COMMAND DECK selection. */
    av_screen_t screen;
    int hub_selected_row;

    /* Derived countdown anchor. The model's raw reset_seconds is never mutated;
     * the view copy is decremented once per second while a live phase is shown. */
    int countdown_raw_reset;
    uint32_t countdown_anchor_tick;
    int countdown_last_provider;
    int countdown_last_phase;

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

static void handle_tap(host_state_t *state)
{
    switch (state->screen) {
    case AV_SCREEN_PULSE:
        state->screen = AV_SCREEN_MAIN;
        break;
    case AV_SCREEN_HUB:
        state->hub_selected_row = (state->hub_selected_row + 1) % AV_HUB_ROWS;
        break;
    case AV_SCREEN_MAIN:
    default:
        av_game_next_phase(state->game);
        break;
    }
}

static void handle_long_press(host_state_t *state)
{
    switch (state->screen) {
    case AV_SCREEN_PULSE:
    case AV_SCREEN_HUB:
        state->screen = AV_SCREEN_MAIN;
        break;
    case AV_SCREEN_MAIN:
    default:
        state->screen = AV_SCREEN_PULSE;
        break;
    }
}

static void handle_horizontal_swipe(host_state_t *state, int32_t dx)
{
    av_game_next_provider(state->game, dx > 0 ? 1 : -1);
}

static void handle_vertical_swipe(host_state_t *state, bool downward)
{
    if (downward) {
        /* MAIN/PULSE open the hub and keep the current selection; HUB ignores. */
        if (state->screen == AV_SCREEN_MAIN || state->screen == AV_SCREEN_PULSE) {
            state->screen = AV_SCREEN_HUB;
        }
        return;
    }
    /* Up swipe: MAIN opens PULSE, HUB returns to MAIN, PULSE ignores. */
    if (state->screen == AV_SCREEN_MAIN) {
        state->screen = AV_SCREEN_PULSE;
    } else if (state->screen == AV_SCREEN_HUB) {
        state->screen = AV_SCREEN_MAIN;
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
        bool vertical_swipe = ady >= SWIPE_MIN_PX && ady * 2 > adx * 3;

        if (horizontal_swipe) {
            state->gesture_fired = true;
            handle_horizontal_swipe(state, dx);
        } else if (vertical_swipe) {
            state->gesture_fired = true;
            handle_vertical_swipe(state, dy > 0);
        } else if (!state->moved_far && held <= TAP_MAX_TICKS) {
            state->gesture_fired = true;
            handle_tap(state);
        }
    }
    state->pointer_down = false;
}

/* ------------------------------------------------------------------------- */
/* Session state, countdown and rendering                                    */
/* ------------------------------------------------------------------------- */
static void reset_session_state(host_state_t *state)
{
    state->screen = AV_SCREEN_MAIN;
    state->hub_selected_row = 0;
    state->countdown_raw_reset = -1;
    state->countdown_anchor_tick = state->clock_ticks;
    state->countdown_last_provider = -1;
    state->countdown_last_phase = -1;
    av_main_screen_reset();
}

static bool countdown_phase_active(av_phase_t phase)
{
    switch (phase) {
    case AV_PHASE_NORMAL:
    case AV_PHASE_PACE:
    case AV_PHASE_WARN80:
    case AV_PHASE_CRIT95:
    case AV_PHASE_OVER:
        return true;
    default:
        return false;
    }
}

/* Derive a once-per-second countdown on the view copy. Re-anchor whenever the
 * model's raw reset value, provider or phase changes. STALE/OFFLINE/UNPAIRED/
 * DEMO keep the raw value. */
static void apply_countdown(host_state_t *state, av_game_view_t *view)
{
    const int raw_reset = view->reset_seconds;
    const int provider = (int)view->provider;
    const int phase = (int)view->phase;
    if (raw_reset != state->countdown_raw_reset ||
        provider != state->countdown_last_provider ||
        phase != state->countdown_last_phase) {
        state->countdown_raw_reset = raw_reset;
        state->countdown_anchor_tick = state->clock_ticks;
        state->countdown_last_provider = provider;
        state->countdown_last_phase = phase;
    }
    if (raw_reset <= 0 || !countdown_phase_active(view->phase)) {
        return;
    }
    const uint32_t elapsed_s =
        (state->clock_ticks - state->countdown_anchor_tick) / (uint32_t)GAME_TICK_HZ;
    if (elapsed_s == 0) {
        return;
    }
    const uint32_t raw = (uint32_t)raw_reset;
    view->reset_seconds = elapsed_s < raw ? (int)(raw - elapsed_s) : 0;
}

/* Validate enum labels through the model's total lookup helpers before the
 * screens consume the view. */
static void normalize_view(av_game_view_t *view)
{
    const char *source = av_source_label(view->provider);
    const char *chip = av_phase_chip(view->phase);
    if (!source || !*source) {
        view->provider = AV_PROVIDER_CLAUDE;
    }
    if (!chip || !*chip) {
        view->phase = AV_PHASE_NORMAL;
    }
}

static void DrawCurrentScreen(const host_state_t *state, const av_game_view_t *view)
{
    switch (state->screen) {
    case AV_SCREEN_PULSE:
        av_pulse_draw(view, state->clock_ticks);
        break;
    case AV_SCREEN_HUB:
        av_hub_draw(state->hub_selected_row, state->clock_ticks);
        break;
    case AV_SCREEN_MAIN:
    default:
        av_main_screen_draw(view, state->clock_ticks);
        break;
    }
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
    reset_session_state(state);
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
            reset_session_state(state);
            break;
        default: break;
        }
    } else if (event->type == RAYLIB_LITE_GAME_INPUT_ACTION && event->pressed) {
        if (event->code == GAME_ACTION_RESET) {
            app_game_reset(state->game);
            gesture_clear(state);
            reset_session_state(state);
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

    /* Long press fires once at the threshold while the finger stays inside the
     * tap slop; gesture_fired blocks the release handler afterwards. */
    if (state->pointer_down && !state->gesture_fired && !state->moved_far &&
        state->clock_ticks - state->press_tick >= LONG_PRESS_TICKS) {
        state->gesture_fired = true;
        handle_long_press(state);
    }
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
    av_game_view_t view = av_game_view(state->game);
    normalize_view(&view);
    apply_countdown(state, &view);
    ClearBackground(AV_COL_VOID);
    DrawCurrentScreen(state, &view);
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
