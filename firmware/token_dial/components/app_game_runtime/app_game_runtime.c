// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.5 firmware runtime: Raylib Lite Engine adapter, screen state
 * machine, touch gesture recognition, derived reset countdown, ABOUT routing,
 * preference persistence hooks and short screen transition fades.
 *
 * Rendering lives in av_main_screen.c / av_detail_screen.c / av_hub_screen.c /
 * av_about_view.c / av_power_view.c (crisp vector shapes and OFL typography);
 * this file owns ABI glue, input translation, screen routing and per-instance
 * state. The render loop is allocation-free.
 */
#include <stdio.h>
#include "include/app_game_runtime.h"
/* Engine Host accepts source lists, not component include paths. Reference only
 * the model's public header so these translation units work on both targets. */
#include "../app_game/include/app_game.h"
#include "av_ui_state.h"
#include "av_prefs.h"
#include "av_live.h"
#include "av_remote.h"
#include "av_agent.h"
#include "av_agent_screen.h"
#include "av_voice.h"
#include "av_hw.h"
#include "av_main_screen.h"
#include "av_detail_screen.h"
#include "av_hub_screen.h"
#include "av_about_view.h"
#include "av_power_view.h"
#include "av_theme.h"
#include "private/game_config.h"
#include "raylib_lite_raylib.h"

/* Fixed milestone label shown by the screen modules (always demo data). */
#define AV_MILESTONE_LABEL "DEMO"

/* v0.6 IMU face-down sleep and face-up wake thresholds (accel z in g). */
#define AV_IMU_FACE_DOWN_Z          (-0.70f)
#define AV_IMU_FACE_DOWN_RELEASE_Z  (-0.55f)
#define AV_IMU_FACE_UP_Z            0.30f

/* ------------------------------------------------------------------------- */
/* Gesture recognition (runtime-owned, small and allocation-free)            */
/* ------------------------------------------------------------------------- */
enum {
    TAP_SLOP_PX = 24,        /* release/movement below this is a tap */
    SWIPE_MIN_PX = 48,       /* minimum travel to count as a swipe */
    DRAG_PREVIEW_MIN_PX = 10,/* start finger-following preview above this travel */
    DRAG_OFFSET_LIMIT_PX = 480,
    IDLE_RENDER_DIV = 3,     /* idle screens redraw at 10 Hz (30 Hz while interacting) */
    TAP_MAX_TICKS = 15,      /* ~500 ms at 30 Hz fixed tick */
    LONG_PRESS_TICKS = 18,   /* ~600 ms still hold at 30 Hz fixed tick */
    FADE_TICKS = 6,          /* ~200 ms transition fade at 30 Hz fixed tick */
    FADE_ALPHA_MAX = 150,    /* first-frame black overlay alpha */
    SWIPE_SETTLE_TICKS = 5,  /* ~167 ms swipe release settle at 30 Hz */
    FACE_DOWN_TICKS = 24,    /* ~0.8 s face-down debounce at 30 Hz */
    FACE_UP_TICKS = 9,       /* ~0.3 s face-up wake debounce at 30 Hz */
    HAPTIC_TAP_LIGHT_PCT = 35,
    HAPTIC_TAP_STANDARD_PCT = 60,
    HAPTIC_TAP_MS = 40,
    HAPTIC_SETTING_PCT = 30,
    HAPTIC_SETTING_MS = 30,
    HAPTIC_SWITCH_PCT = 50,
    HAPTIC_SWITCH_MS = 50,
    HAPTIC_WARN_PCT = 60,
    HAPTIC_WARN_MS = 80,
    HAPTIC_CRIT_PCT = 80,
    HAPTIC_CRIT_MS = 120,
    HAPTIC_OVER_PCT = 100,
    HAPTIC_OVER_MS = 200
};

/* v0.8 direct-touch hit zones (480x480 screen coordinates, inclusive). */
enum {
    BACK_HIT_X0 = 24,
    BACK_HIT_X1 = 84,
    BACK_HIT_Y0 = 26,
    BACK_HIT_Y1 = 68,
    MAIN_PHASE_X1 = 240,
    MAIN_PHASE_Y1 = 68,
    MAIN_PROVIDER_X0 = 100,
    MAIN_PROVIDER_X1 = 380,
    MAIN_PROVIDER_Y0 = 96,
    MAIN_PROVIDER_Y1 = 138,
    MAIN_AI_X0 = 26,
    MAIN_AI_X1 = 92,
    MAIN_AI_Y0 = 430,
    MAIN_AI_Y1 = 468, /* exclusive upper bound: y in [430,468) */
    AGENT_CARD_MAX = 4
};

typedef struct {
    app_game_handle_t game;

    /* Monotonic fixed-tick clock used for gesture duration (never wall time). */
    uint32_t clock_ticks;

    /* v0.4 UI state: screen/tab/hub row/subpage/power preview and settings. */
    av_ui_state_t ui;

    /* Last visible identity (v0.5 transition fade); power preview changes also
     * count as a visible transition. fade_ticks counts down per submitted frame. */
    av_ui_screen_t last_screen;
    av_ui_tab_t last_tab;
    av_ui_subpage_t last_subpage;
    av_ui_power_t last_power;
    uint32_t fade_ticks;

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

    /* v0.6 IMU face-down sleep / face-up wake tracking. */
    uint32_t face_down_since_tick;
    uint32_t face_up_since_tick;
    bool face_down_active;
    bool face_up_active;
    bool face_sleep_latched;  /* sleep came from face-down, not a manual preview */

    /* v1.0 last voice event observed on the main loop (overlay owns visuals). */
    av_voice_event_t last_voice_event;
    /* v2.0 dirty flag: input/events request an immediate redraw; idle frames
     * render at 10 Hz while interaction/animation runs at the full 30 Hz. */
    bool render_dirty;

    /* v2.1 horizontal swipe release settle (fixed-tick, deterministic).
     * swipe_settle_offset* values track the pre-swipe page's x offset; a
     * committed page sits one page width ahead along swipe_settle_dir. */
    bool swipe_settling;
    bool swipe_settle_commit;
    int8_t swipe_settle_dir;
    uint32_t swipe_settle_elapsed;
    int32_t swipe_settle_from;
    int32_t swipe_settle_to;
    av_ui_state_t swipe_settle_prev_ui;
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

static void swipe_settle_clear(host_state_t *state)
{
    state->swipe_settling = false;
    state->swipe_settle_commit = false;
    state->swipe_settle_dir = 1;
    state->swipe_settle_elapsed = 0;
    state->swipe_settle_from = 0;
    state->swipe_settle_to = 0;
}

static void swipe_settle_begin(host_state_t *state, int32_t from_dx,
                               int32_t dir, bool commit, int32_t to_dx)
{
    state->swipe_settling = true;
    state->swipe_settle_commit = commit;
    state->swipe_settle_dir = (int8_t)(dir < 0 ? -1 : 1);
    state->swipe_settle_elapsed = 0;
    state->swipe_settle_from = from_dx;
    state->swipe_settle_to = to_dx;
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
    swipe_settle_clear(state);
}

static void gesture_begin(host_state_t *state, int32_t x, int32_t y)
{
    swipe_settle_clear(state);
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

static bool ui_state_equal(const av_ui_state_t *a, const av_ui_state_t *b)
{
    return a->screen == b->screen && a->tab == b->tab &&
           a->hub_row == b->hub_row && a->subpage == b->subpage &&
           a->sub_row == b->sub_row && a->lang == b->lang &&
           a->power == b->power && a->battery_demo == b->battery_demo &&
           a->large_type == b->large_type &&
           a->reduce_motion == b->reduce_motion &&
           a->aod_enabled == b->aod_enabled &&
           a->brightness == b->brightness &&
           a->sound_on == b->sound_on &&
           a->sound_volume == b->sound_volume &&
           a->sound_tone == b->sound_tone &&
           a->adaptive_chime == b->adaptive_chime &&
           a->haptics_on == b->haptics_on &&
           a->haptics_strength == b->haptics_strength &&
           a->dnd == b->dnd && a->face_dnd == b->face_dnd &&
           a->accent_theme == b->accent_theme &&
           a->show_30d == b->show_30d &&
           a->default_lens == b->default_lens;
}

static int current_extra_left_pct(host_state_t *state);
static bool lens_30d_available(host_state_t *state);
static void clamp_lens_if_unavailable(host_state_t *state);
static void transition_sync(host_state_t *state);

static void face_down_reset(host_state_t *state)
{
    state->face_down_active = false;
    state->face_down_since_tick = 0;
}

static void face_tracking_clear(host_state_t *state)
{
    face_down_reset(state);
    state->face_up_active = false;
    state->face_up_since_tick = 0;
}

static void haptics_pulse(host_state_t *state, uint8_t strength_pct,
                          uint16_t duration_ms)
{
    if (!state->ui.haptics_on) {
        av_hw_haptic_stop();
        return;
    }
    av_hw_haptic_pulse(strength_pct, duration_ms);
}

static uint8_t haptic_tap_strength(const host_state_t *state)
{
    return state->ui.haptics_strength == 0
               ? (uint8_t)HAPTIC_TAP_LIGHT_PCT
               : (uint8_t)HAPTIC_TAP_STANDARD_PCT;
}

static void haptic_tap(host_state_t *state)
{
    haptics_pulse(state, haptic_tap_strength(state), (uint16_t)HAPTIC_TAP_MS);
}

static void haptic_setting_adjust(host_state_t *state)
{
    if (!state->ui.haptics_on) {
        av_hw_haptic_stop();
        return;
    }
    av_hw_haptic_pulse((uint8_t)HAPTIC_SETTING_PCT,
                       (uint16_t)HAPTIC_SETTING_MS);
}

static void haptic_phase_switch(host_state_t *state, av_phase_t phase)
{
    if (!state->ui.haptics_on) {
        av_hw_haptic_stop();
        return;
    }
    switch (phase) {
    case AV_PHASE_WARN80:
        av_hw_haptic_pulse((uint8_t)HAPTIC_WARN_PCT, (uint16_t)HAPTIC_WARN_MS);
        break;
    case AV_PHASE_CRIT95:
        av_hw_haptic_pulse((uint8_t)HAPTIC_CRIT_PCT, (uint16_t)HAPTIC_CRIT_MS);
        break;
    case AV_PHASE_OVER:
        av_hw_haptic_pulse((uint8_t)HAPTIC_OVER_PCT, (uint16_t)HAPTIC_OVER_MS);
        break;
    default:
        av_hw_haptic_pulse((uint8_t)HAPTIC_SWITCH_PCT,
                           (uint16_t)HAPTIC_SWITCH_MS);
        break;
    }
}

static void haptic_provider_switch(host_state_t *state)
{
    haptics_pulse(state, (uint8_t)HAPTIC_SWITCH_PCT,
                  (uint16_t)HAPTIC_SWITCH_MS);
}

/* Adjust the selected setting, then persist only when the state actually
 * changed (read-only rows and clamped limits remain no-ops). Returns true
 * when the setting value changed. */
static bool adjust_setting(host_state_t *state, int direction)
{
    const av_ui_state_t before = state->ui;
    av_ui_setting_adjust(&state->ui, state->ui.subpage, state->ui.sub_row,
                         direction);
    clamp_lens_if_unavailable(state);
    if (!ui_state_equal(&before, &state->ui)) {
        if (before.power != state->ui.power) {
            face_down_reset(state);
        }
        av_prefs_save(&state->ui);
        haptic_setting_adjust(state);
        return true;
    }
    return false;
}

static bool point_in_rect(int32_t x, int32_t y, int x0, int y0, int x1, int y1)
{
    return x >= x0 && x <= x1 && y >= y0 && y <= y1;
}

/* Shared back-chevron hot zone for DETAIL/HUB/SUBPAGE/ABOUT/AGENTS. */
static bool hit_back_zone(int32_t x, int32_t y)
{
    return point_in_rect(x, y, BACK_HIT_X0, BACK_HIT_Y0,
                         BACK_HIT_X1, BACK_HIT_Y1);
}

/* v1.0 MAIN AI capsule hotspot opens the AGENT DECK (x in [26,76],
 * y in [430,468)). */
static bool hit_main_ai_capsule(int32_t x, int32_t y)
{
    return x >= MAIN_AI_X0 && x <= MAIN_AI_X1 &&
           y >= MAIN_AI_Y0 && y < MAIN_AI_Y1;
}

/* Keep the transient ui.agent_selected mirror in sync with av_agent's
 * authoritative selection (clamped on sync/action). */
static void sync_agent_selected(host_state_t *state)
{
    int selected = av_agent_selected();
    if (selected < 0) {
        selected = 0;
    }
    if (selected >= AGENT_CARD_MAX) {
        selected = AGENT_CARD_MAX - 1;
    }
    state->ui.agent_selected = selected;
    const av_agent_snapshot_t *snap = av_agent_snapshot();
    uint8_t count = 0;
    uint8_t running = 0;
    if (snap != NULL) {
        count = snap->count;
        if (count > (uint8_t)AGENT_CARD_MAX) {
            count = (uint8_t)AGENT_CARD_MAX;
        }
        for (uint8_t i = 0; i < count; ++i) {
            if (snap->entries[i].status == (uint8_t)AV_AGENT_STATUS_RUNNING) {
                running++;
            }
        }
    }
    state->ui.agent_count = count;
    state->ui.agent_running = running;
}

static void enter_agents(host_state_t *state)
{
    state->ui.screen = AV_UI_AGENTS;
    sync_agent_selected(state);
}

/* True once the host has supplied live data in this boot (fresh or retained
 * stale). While stale, demo-only phase/provider taps must stay inert so the
 * last real reading cannot be replaced by demo values by accident. */
static bool live_view_fresh(host_state_t *state)
{
    av_game_view_t live;
    return av_live_get_last_view(&live, state->clock_ticks);
}

/* Extra/30D availability of the currently displayed view: live/stale host
 * snapshot wins, otherwise the built-in demo model. */
static int current_extra_left_pct(host_state_t *state)
{
    av_game_view_t live;
    if (av_live_get_last_view(&live, state->clock_ticks)) {
        return live.extra_left_pct;
    }
    return av_game_view(state->game).extra_left_pct;
}

/* 30D is available only when the preference enables it and the displayed
 * view actually carries an extra window. */
static bool lens_30d_available(host_state_t *state)
{
    return state->ui.show_30d && current_extra_left_pct(state) >= 0;
}

/* Keep the transient MAIN lens coherent: invalid lens falls back to 5H, and
 * 30D falls back to 5H when show_30d is off or the extra window is gone. */
static void clamp_lens_if_unavailable(host_state_t *state)
{
    if (state->ui.lens < 0 || state->ui.lens > 2) {
        state->ui.lens = 0;
        return;
    }
    if (state->ui.lens == 2 && !lens_30d_available(state)) {
        state->ui.lens = 0;
    }
}

/* Apply the persisted default window with clamping at boot/reset. */
static void apply_default_lens(host_state_t *state)
{
    int lens = state->ui.default_lens;
    if (lens < 0) {
        lens = 0;
    } else if (lens > 2) {
        lens = 2;
    }
    if (lens == 2 && !lens_30d_available(state)) {
        lens = 0;
    }
    state->ui.lens = lens;
}

/* MAIN horizontal swipe: cycle the window lens 0(5H)->1(WK)->2(30D)->0;
 * without an enabled/available extra window the cycle is 0<->1. */
static void cycle_main_lens(host_state_t *state, int dir)
{
    const bool has_extra = lens_30d_available(state);
    int lens = state->ui.lens;
    if (lens < 0 || lens > 2) {
        lens = 0;
    }
    if (!has_extra && lens == 2) {
        lens = 0;
    }
    const int count = has_extra ? 3 : 2;
    lens = (lens + (dir > 0 ? 1 : -1) + count) % count;
    state->ui.lens = lens;
    haptic_provider_switch(state);
}

/* Single-exit behavior shared by ABOUT tap / long press / vertical swipes. */
static void about_handle_back(host_state_t *state)
{
    if (state->ui.power != AV_POWER_ACTIVE) {
        (void)av_ui_power_wake(&state->ui);
        return;
    }
    state->ui.screen = AV_UI_SUBPAGE;
    state->ui.subpage = AV_SUB_SYSTEM;
    state->ui.sub_row = 4;
}

/* Returns true when the tap should produce the generic tap pulse. Setting
 * adjustments and phase transitions emit their own targeted feedback. */
static bool handle_tap(host_state_t *state, int32_t x, int32_t y)
{
    switch (state->ui.screen) {
    case AV_UI_DETAIL: {
        if (av_detail_hit_back_pill((int)x, (int)y)) {
            state->ui.screen = AV_UI_MAIN;
            return true;
        }
        if (hit_back_zone(x, y)) {
            state->ui.screen = AV_UI_MAIN;
            return true;
        }
        const int tab = av_detail_hit_tab((int)x, (int)y);
        if (tab >= 0 && tab < (int)AV_TAB_COUNT) {
            state->ui.tab = (av_ui_tab_t)tab;
            return true;
        }
        const int window = state->ui.tab == AV_TAB_LOG
                               ? -1
                               : av_detail_hit_window((int)x, (int)y);
        if (window >= 0 && window < 3 &&
            (window != 2 || lens_30d_available(state))) {
            state->ui.lens = window;
            state->ui.screen = AV_UI_MAIN;
            return true;
        }
        return false;
    }
    case AV_UI_HUB: {
        if (hit_back_zone(x, y)) {
            state->ui.screen = AV_UI_MAIN;
            return true;
        }
        const int row = av_hub_hit_row((int)x, (int)y);
        if (row >= 0 && row < (int)AV_SUB_COUNT) {
            state->ui.hub_row = row;
            state->ui.subpage = (av_ui_subpage_t)row;
            state->ui.sub_row = 0;
            state->ui.screen = AV_UI_SUBPAGE;
            return true;
        }
        return false;
    }
    case AV_UI_SUBPAGE: {
        if (hit_back_zone(x, y)) {
            state->ui.screen = AV_UI_HUB;
            return true;
        }
        const av_ui_subpage_t page = state->ui.subpage;
        const int row = av_subpage_hit_row((int)x, (int)y, page);
        const int count = av_ui_setting_count(page);
        if (row < 0 || row >= count) {
            return false;
        }
        const int adjust = av_subpage_hit_adjust((int)x, (int)y, page);
        if (adjust <= -2) {
            return false;
        }
        state->ui.sub_row = row;
        if (page == AV_SUB_SYSTEM && row == 4) {
            state->ui.screen = AV_UI_ABOUT;
            return true;
        }
        if (adjust == 0) {
            return true;
        }
        /* +1/-1 control taps adjust the selected row; setting changes emit
         * their own adjust pulse, unchanged/read-only rows keep the generic
         * tap pulse. */
        return !adjust_setting(state, adjust > 0 ? 1 : -1);
    }
    case AV_UI_AGENTS: {
        if (hit_back_zone(x, y)) {
            state->ui.screen = AV_UI_MAIN;
            return true;
        }
        const int row = av_agent_hit_row((int)x, (int)y);
        if (row >= 0 && row < AGENT_CARD_MAX) {
            state->ui.agent_selected = row;
            av_agent_set_selected(row);
            return true;
        }
        if (av_agent_hit_stop((int)x, (int)y)) {
            (void)av_agent_request_action(1);
            return true;
        }
        return false;
    }
    case AV_UI_ABOUT:
        about_handle_back(state);
        return true;
    case AV_UI_MAIN:
    default: {
        if (hit_main_ai_capsule(x, y)) {
            enter_agents(state);
            return true;
        }
        const bool in_phase_zone =
            point_in_rect(x, y, 0, 0, MAIN_PHASE_X1, MAIN_PHASE_Y1);
        const bool in_provider_zone =
            point_in_rect(x, y, MAIN_PROVIDER_X0, MAIN_PROVIDER_Y0,
                          MAIN_PROVIDER_X1, MAIN_PROVIDER_Y1);
        if (in_phase_zone) {
            if (!live_view_fresh(state)) {
                av_game_next_phase(state->game);
                const av_game_view_t next = av_game_view(state->game);
                haptic_phase_switch(state, next.phase);
            }
            return false;
        }
        if (in_provider_zone) {
            if (!live_view_fresh(state)) {
                av_game_next_provider(state->game, 1);
                haptic_provider_switch(state);
            }
            return false;
        }
        state->ui.screen = AV_UI_DETAIL;
        state->ui.tab = AV_TAB_PULSE;
        return true;
    }
    }
}

static void handle_long_press(host_state_t *state)
{
    switch (state->ui.screen) {
    case AV_UI_DETAIL:
    case AV_UI_HUB:
        state->ui.screen = AV_UI_MAIN;
        break;
    case AV_UI_SUBPAGE:
        state->ui.screen = AV_UI_HUB;
        break;
    case AV_UI_ABOUT:
        about_handle_back(state);
        break;
    case AV_UI_AGENTS:
        state->ui.screen = AV_UI_MAIN;
        break;
    case AV_UI_MAIN:
    default:
        state->ui.screen = AV_UI_DETAIL;
        state->ui.tab = AV_TAB_PULSE;
        break;
    }
}

static void handle_horizontal_swipe(host_state_t *state, int32_t dx)
{
    /* v2.0 direct manipulation: content follows the finger. Swiping left
     * moves to the next item (5H -> WK -> 30D, PULSE -> LEDGER -> LOG);
     * swiping right moves to the previous item. Settings rows keep their
     * right=increase / left=decrease slider convention. */
    int dir = dx > 0 ? 1 : -1;
    int natural_dir = dx < 0 ? 1 : -1;
    switch (state->ui.screen) {
    case AV_UI_DETAIL: {
        int tab = (int)state->ui.tab + natural_dir;
        if (tab < 0) {
            tab += (int)AV_TAB_COUNT;
        } else if (tab >= (int)AV_TAB_COUNT) {
            tab -= (int)AV_TAB_COUNT;
        }
        state->ui.tab = (av_ui_tab_t)tab;
        break;
    }
    case AV_UI_HUB: {
        int row = state->ui.hub_row;
        if (row < 0 || row >= (int)AV_SUB_COUNT) {
            row = 0;
        }
        row = (row + dir + (int)AV_SUB_COUNT) % (int)AV_SUB_COUNT;
        state->ui.hub_row = row;
        break;
    }
    case AV_UI_SUBPAGE:
        (void)adjust_setting(state, dir);
        break;
    case AV_UI_ABOUT:
    case AV_UI_AGENTS:
        /* Horizontal swipes are ignored on ABOUT and AGENTS. */
        break;
    case AV_UI_MAIN:
    default:
        cycle_main_lens(state, natural_dir);
        break;
    }
}

static void handle_vertical_swipe(host_state_t *state, bool downward)
{
    switch (state->ui.screen) {
    case AV_UI_MAIN:
        if (downward) {
            state->ui.screen = AV_UI_HUB;
        } else {
            state->ui.screen = AV_UI_DETAIL;
            state->ui.tab = AV_TAB_PULSE;
        }
        break;
    case AV_UI_DETAIL:
        if (downward) {
            state->ui.screen = AV_UI_MAIN;
        }
        break;
    case AV_UI_HUB:
        state->ui.screen = AV_UI_MAIN;
        break;
    case AV_UI_SUBPAGE: {
        int count = av_ui_setting_count(state->ui.subpage);
        if (count > 0) {
            int row = state->ui.sub_row;
            if (row < 0 || row >= count) {
                row = 0;
            }
            /* Swipe up advances to the next row; swipe down to the previous. */
            int step = downward ? -1 : 1;
            state->ui.sub_row = (row + step + count) % count;
        }
        break;
    }
    case AV_UI_ABOUT:
        about_handle_back(state);
        break;
    case AV_UI_AGENTS:
        break;
    default:
        break;
    }
}

static void gesture_finish(host_state_t *state, int32_t x, int32_t y)
{
    if (state->face_sleep_latched) {
        state->face_sleep_latched = false;
        face_tracking_clear(state);
        (void)av_ui_power_wake(&state->ui);
        state->gesture_fired = true;
        state->pointer_down = false;
        return;
    }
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

    /* While a power preview is visible on the SYSTEM power-mode row, a tap
     * wakes to ACTIVE while horizontal swipes keep cycling preview modes
     * (AOD <-> DIM <-> SLEEP -> ACTIVE) so all demos stay reachable. */
    bool power_row_preview =
        state->ui.power != AV_POWER_ACTIVE &&
        state->ui.screen == AV_UI_SUBPAGE &&
        state->ui.subpage == AV_SUB_SYSTEM &&
        state->ui.sub_row == 2;
    if (power_row_preview) {
        if (!state->gesture_fired) {
            int32_t adx = dx < 0 ? -dx : dx;
            int32_t ady = dy < 0 ? -dy : dy;
            if (adx >= SWIPE_MIN_PX && adx * 5 > ady * 6) {
                (void)adjust_setting(state, dx > 0 ? 1 : -1);
            } else {
                (void)av_ui_power_wake(&state->ui);
                face_down_reset(state);
                haptic_tap(state);
            }
            state->gesture_fired = true;
        }
        state->pointer_down = false;
        return;
    }

    if (!state->gesture_fired) {
        int32_t adx = dx < 0 ? -dx : dx;
        int32_t ady = dy < 0 ? -dy : dy;
        uint32_t held = state->clock_ticks - state->press_tick;
        bool horizontal_swipe = adx >= SWIPE_MIN_PX && adx * 5 > ady * 6;
        bool vertical_swipe = ady >= SWIPE_MIN_PX && ady * 5 > adx * 6;
        bool preview_screen =
            state->ui.power == AV_POWER_ACTIVE &&
            (state->ui.screen == AV_UI_MAIN || state->ui.screen == AV_UI_DETAIL);
        bool preview_active = preview_screen && dx != 0 &&
            adx >= DRAG_PREVIEW_MIN_PX && adx * 5 > ady * 6;
        int32_t drag_dx = dx < 0 ? -DRAG_OFFSET_LIMIT_PX : DRAG_OFFSET_LIMIT_PX;
        if (adx <= DRAG_OFFSET_LIMIT_PX) {
            drag_dx = dx;
        }
        int32_t drag_dir = drag_dx < 0 ? 1 : -1;

        if (preview_active && horizontal_swipe) {
            /* Commit immediately (same haptic/state semantics), then slide
             * the new page in from the residual drag offset. */
            const int32_t to_dx = -drag_dir * (int32_t)GAME_WIDTH;
            state->swipe_settle_prev_ui = state->ui;
            state->gesture_fired = true;
            handle_horizontal_swipe(state, dx);
            /* The slide replaces any tab/power fade; never double-animate. */
            transition_sync(state);
            state->fade_ticks = 0;
            if (!state->ui.reduce_motion && drag_dx != to_dx) {
                swipe_settle_begin(state, drag_dx, drag_dir, true, to_dx);
            }
        } else if (horizontal_swipe) {
            state->gesture_fired = true;
            handle_horizontal_swipe(state, dx);
        } else if (vertical_swipe) {
            state->gesture_fired = true;
            handle_vertical_swipe(state, dy > 0);
        } else if (!state->moved_far && held <= TAP_MAX_TICKS) {
            state->gesture_fired = true;
            if (handle_tap(state, end_x, end_y)) {
                haptic_tap(state);
            }
        } else if (preview_active) {
            /* Below the 48 px swipe threshold: spring back to rest. */
            if (!state->ui.reduce_motion) {
                swipe_settle_begin(state, drag_dx, drag_dir, false, 0);
            }
        }
    }
    state->pointer_down = false;
}

/* ------------------------------------------------------------------------- */
/* Session state, countdown and rendering                                    */
/* ------------------------------------------------------------------------- */
/* Remember the currently visible identity so render can detect transitions. */
static void transition_sync(host_state_t *state)
{
    state->last_screen = state->ui.screen;
    state->last_tab = state->ui.tab;
    state->last_subpage = state->ui.subpage;
    state->last_power = state->ui.power;
}

/* Start a short fade when the visible screen/tab/subpage or power preview
 * changes; reduce_motion turns the transition off completely. */
static void transition_note(host_state_t *state)
{
    bool changed = state->ui.screen != state->last_screen ||
                   state->ui.tab != state->last_tab ||
                   state->ui.subpage != state->last_subpage ||
                   state->ui.power != state->last_power;
    if (!changed) {
        if (state->ui.reduce_motion) {
            state->fade_ticks = 0;
        }
        return;
    }
    transition_sync(state);
    state->fade_ticks =
        state->ui.reduce_motion ? 0U : (uint32_t)FADE_TICKS;
}

static void reset_session_state(host_state_t *state)
{
    av_ui_state_init(&state->ui);
    av_agent_set_selected(0);
    state->ui.screen = AV_UI_MAIN;
    apply_default_lens(state);
    state->countdown_raw_reset = -1;
    state->countdown_anchor_tick = state->clock_ticks;
    state->countdown_last_provider = -1;
    state->countdown_last_phase = -1;
    face_tracking_clear(state);
    state->face_sleep_latched = false;
    gesture_clear(state);
    av_main_screen_reset();
    /* Boot/reset always snaps without a fade. */
    state->fade_ticks = 0;
    state->render_dirty = true;
    transition_sync(state);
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

static bool horizontal_drag_preview(const host_state_t *state, int32_t *dx_out)
{
    if (!state->pointer_down || state->gesture_fired ||
        state->ui.power != AV_POWER_ACTIVE) {
        return false;
    }
    if (state->ui.screen != AV_UI_MAIN && state->ui.screen != AV_UI_DETAIL) {
        return false;
    }
    int32_t dx = state->last_x - state->press_x;
    int32_t dy = state->last_y - state->press_y;
    int32_t adx = dx < 0 ? -dx : dx;
    int32_t ady = dy < 0 ? -dy : dy;
    if (adx < DRAG_PREVIEW_MIN_PX || adx * 5 <= ady * 6) {
        return false;
    }
    if (adx > DRAG_OFFSET_LIMIT_PX) {
        dx = dx < 0 ? -DRAG_OFFSET_LIMIT_PX : DRAG_OFFSET_LIMIT_PX;
    }
    *dx_out = dx;
    return true;
}

static void draw_main_layer_cb(const host_state_t *state,
                               const av_ui_state_t *ui,
                               const av_game_view_t *view,
                               uint32_t tick, bool animate)
{
    (void)state;
    av_main_screen_draw_ui_layer(ui, view, tick, animate);
}

static void draw_detail_layer_cb(const host_state_t *state,
                                 const av_ui_state_t *ui,
                                 const av_game_view_t *view,
                                 uint32_t tick, bool animate)
{
    (void)state;
    (void)animate;
    av_detail_draw_layer(ui, view, tick);
}

/* Draw one translated page only over its visible screen span. The scissor is
 * set in screen coordinates and stays outside the 2D camera transform, so
 * off-screen parts of the 480 px page never write pixels. */
static bool draw_layer_visible(
    void (*draw_fn)(const host_state_t *, const av_ui_state_t *,
                    const av_game_view_t *, uint32_t, bool),
    const host_state_t *state, const av_ui_state_t *ui,
    const av_game_view_t *view, uint32_t tick, int32_t offset_x, bool animate)
{
    const int32_t width = (int32_t)GAME_WIDTH;
    int32_t x0 = offset_x < 0 ? 0 : offset_x;
    int32_t x1 = offset_x + width > width ? width : offset_x + width;
    if (x0 >= x1) {
        return false;
    }
    BeginScissorMode(x0, 0, x1 - x0, GAME_HEIGHT);
    Camera2D camera = (Camera2D){ 0 };
    camera.offset.x = (float)offset_x;
    camera.zoom = 1.0f;
    BeginMode2D(camera);
    draw_fn(state, ui, view, tick, animate);
    EndMode2D();
    EndScissorMode();
    return true;
}

/* Resolve current + adjacent page UI copies for a horizontal swipe.
 * dir=+1 selects the next page (left drag), dir=-1 the previous page. */
static bool swipe_pair_ui(host_state_t *state, int32_t dir,
                          av_ui_state_t *cur_ui, av_ui_state_t *next_ui)
{
    *cur_ui = state->ui;
    *next_ui = state->ui;
    if (state->ui.screen == AV_UI_MAIN) {
        const bool has_extra = lens_30d_available(state);
        const int count = has_extra ? 3 : 2;
        int cur = state->ui.lens;
        if (cur < 0 || cur >= count) {
            cur = 0;
        }
        cur_ui->lens = cur;
        next_ui->lens = (cur + (int)dir + count) % count;
        return true;
    }
    if (state->ui.screen == AV_UI_DETAIL) {
        const int count = (int)AV_TAB_COUNT;
        int cur = (int)state->ui.tab;
        if (cur < 0 || cur >= count) {
            cur = 0;
        }
        cur_ui->tab = (av_ui_tab_t)cur;
        next_ui->tab = (av_ui_tab_t)((cur + (int)dir + count) % count);
        return true;
    }
    return false;
}

static void draw_swipe_pair(host_state_t *state, const av_game_view_t *view,
                            const av_ui_state_t *first_ui, int32_t first_offset,
                            const av_ui_state_t *second_ui, int32_t second_offset)
{
    if (state->ui.screen == AV_UI_MAIN) {
        (void)draw_layer_visible(draw_main_layer_cb, state, first_ui, view,
                                 state->clock_ticks, first_offset, true);
        (void)draw_layer_visible(draw_main_layer_cb, state, second_ui, view,
                                 state->clock_ticks, second_offset, false);
    } else if (state->ui.screen == AV_UI_DETAIL) {
        (void)draw_layer_visible(draw_detail_layer_cb, state, first_ui, view,
                                 state->clock_ticks, first_offset, true);
        (void)draw_layer_visible(draw_detail_layer_cb, state, second_ui, view,
                                 state->clock_ticks, second_offset, false);
    }
}

/* v2.0 direct-manipulation carousel preview. The current page follows the
 * finger; the adjacent page slides in from the natural side. The caller
 * clears the background once; layer entry points do not clear it. */
static void draw_drag_preview(host_state_t *state, const av_game_view_t *view,
                              int32_t dx)
{
    const int32_t width = (int32_t)GAME_WIDTH;
    const int32_t dir = dx < 0 ? 1 : -1;
    av_ui_state_t ui_cur;
    av_ui_state_t ui_next;
    if (!swipe_pair_ui(state, dir, &ui_cur, &ui_next)) {
        return;
    }
    draw_swipe_pair(state, view, &ui_cur, dx, &ui_next,
                    dx + dir * width);
}

/* Cubic ease-out progress offset: 0 at the release offset, target at tick
 * SWIPE_SETTLE_TICKS. Integer math keeps host replays deterministic. */
static int32_t swipe_settle_offset(const host_state_t *state)
{
    if (!state->swipe_settling) {
        return 0;
    }
    if (state->swipe_settle_elapsed >= (uint32_t)SWIPE_SETTLE_TICKS) {
        return state->swipe_settle_to;
    }
    const int32_t n = (int32_t)SWIPE_SETTLE_TICKS;
    const int32_t inv = n - (int32_t)state->swipe_settle_elapsed;
    const int32_t denom = n * n * n;
    const int32_t eased = denom - inv * inv * inv;
    const int32_t delta = state->swipe_settle_to - state->swipe_settle_from;
    return state->swipe_settle_from +
           (int32_t)(((int64_t)delta * (int64_t)eased) / (int64_t)denom);
}

static void draw_swipe_settle(host_state_t *state, const av_game_view_t *view)
{
    const int32_t width = (int32_t)GAME_WIDTH;
    const int32_t offset = swipe_settle_offset(state);
    const int32_t dir = (int32_t)state->swipe_settle_dir;
    if (state->swipe_settle_commit) {
        /* state->ui is already the new page; prev_ui slides out behind it. */
        draw_swipe_pair(state, view, &state->swipe_settle_prev_ui, offset,
                        &state->ui, offset + dir * width);
        return;
    }
    av_ui_state_t ui_cur;
    av_ui_state_t ui_next;
    if (!swipe_pair_ui(state, dir, &ui_cur, &ui_next)) {
        return;
    }
    draw_swipe_pair(state, view, &ui_cur, offset,
                    &ui_next, offset + dir * width);
}

static void DrawCurrentScreen(const host_state_t *state, const av_game_view_t *view)
{
    if (state->ui.power != AV_POWER_ACTIVE) {
        av_power_draw(&state->ui, view, state->clock_ticks);
        return;
    }
    switch (state->ui.screen) {
    case AV_UI_DETAIL:
        av_detail_draw(&state->ui, view, state->clock_ticks);
        break;
    case AV_UI_HUB:
        av_hub_draw_ui(&state->ui, state->clock_ticks);
        break;
    case AV_UI_SUBPAGE:
        av_subpage_draw_ui(&state->ui, state->clock_ticks);
        break;
    case AV_UI_ABOUT:
        av_about_draw(&state->ui, state->clock_ticks);
        break;
    case AV_UI_AGENTS:
        av_agent_screen_draw_ui(&state->ui, state->clock_ticks);
        break;
    case AV_UI_MAIN:
    default:
        av_main_screen_draw_ui(&state->ui, view, state->clock_ticks);
        break;
    }
}

/* Resolve one frame's view. Fresh host data wins; after the freshness
 * timeout the last real packet is retained with phase STALE (never replaced
 * by demo numbers); demo data is used only before any live packet exists. */
static void resolve_view(host_state_t *state, av_game_view_t *view)
{
    *view = av_game_view(state->game);
    normalize_view(view);
    apply_countdown(state, view);

    av_game_view_t live_view;
    if (av_live_get_view(&live_view, state->clock_ticks)) {
        normalize_view(&live_view);
        *view = live_view;
        state->ui.live = true;
        state->ui.stale = false;
    } else if (av_live_get_last_view(&live_view, state->clock_ticks)) {
        normalize_view(&live_view);
        *view = live_view;
        state->ui.live = false;
        state->ui.stale = true;
    } else {
        state->ui.live = false;
        state->ui.stale = false;
    }
}

/* Track face-down (<= -0.70 g for ~0.8 s) and face-up (>= +0.30 g for ~0.3 s)
 * IMU streaks using the fixed-tick clock. A deadband down to -0.55 g keeps an
 * active face-down streak from resetting on small movements. Manual power
 * previews are never overridden; only a latched face-down sleep may be woken
 * by IMU face-up events. */
static void imu_handle(host_state_t *state, float z)
{
    if (state->face_sleep_latched) {
        face_down_reset(state);
        if (z >= AV_IMU_FACE_UP_Z) {
            if (!state->face_up_active) {
                state->face_up_active = true;
                state->face_up_since_tick = state->clock_ticks;
            } else if ((state->clock_ticks - state->face_up_since_tick) >=
                       (uint32_t)FACE_UP_TICKS) {
                state->face_sleep_latched = false;
                face_tracking_clear(state);
                (void)av_ui_power_wake(&state->ui);
            }
        } else {
            state->face_up_active = false;
            state->face_up_since_tick = 0;
        }
        return;
    }

    state->face_up_active = false;
    state->face_up_since_tick = 0;

    if (!state->ui.face_dnd || state->ui.power != AV_POWER_ACTIVE) {
        face_down_reset(state);
        return;
    }

    if (z <= AV_IMU_FACE_DOWN_Z) {
        if (!state->face_down_active) {
            state->face_down_active = true;
            state->face_down_since_tick = state->clock_ticks;
        } else if ((state->clock_ticks - state->face_down_since_tick) >=
                   (uint32_t)FACE_DOWN_TICKS) {
            state->ui.power = AV_POWER_SLEEP;
            state->face_sleep_latched = true;
            face_down_reset(state);
        }
    } else if (z > AV_IMU_FACE_DOWN_RELEASE_Z) {
        face_down_reset(state);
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
    av_live_init();
    av_remote_init();
    av_voice_init();
    av_agent_init();
    av_hw_init();
    reset_session_state(state);
    av_prefs_load(&state->ui);
    apply_default_lens(state);
    sync_agent_selected(state);
    av_remote_publish(&state->ui);
    transition_sync(state);
    state->fade_ticks = 0;
    InitWindow(GAME_WIDTH, GAME_HEIGHT, GAME_NAME);
    SetTargetFPS(GAME_TICK_HZ);
    return 0;
}

static void shutdown(void *value)
{
    host_state_t *state = value;
    if (!state) {
        return;
    }
    av_agent_shutdown();
    av_voice_shutdown();
    av_remote_shutdown();
    av_live_shutdown();
    av_hw_shutdown();
    app_game_destroy(&state->game);
}

static void input(void *value, const raylib_lite_game_input_v1_t *event)
{
    host_state_t *state = value;
    if (!event || !state) {
        return;
    }
    state->render_dirty = true;
    if (event->type == RAYLIB_LITE_GAME_INPUT_POINTER && event->track_id == 0) {
        int32_t x = clamp_coord(event->x, GAME_WIDTH);
        int32_t y = clamp_coord(event->y, GAME_HEIGHT);
        bool pressed = event->pressed;
        app_game_set_pointer(state->game, x, y, pressed);
        if (pressed) {
            if (!state->pointer_down) {
                gesture_begin(state, x, y);
                /* A face-down induced sleep wakes on any pointer press and
                 * swallows the gesture so it cannot leak to the active UI. */
                if (state->face_sleep_latched) {
                    state->face_sleep_latched = false;
                    face_tracking_clear(state);
                    (void)av_ui_power_wake(&state->ui);
                    state->gesture_fired = true;
                } else if (state->ui.power != AV_POWER_ACTIVE) {
                    /* Any pointer press while a power preview is shown wakes
                     * to ACTIVE and is swallowed, except on the SYSTEM
                     * power-mode row where release handling allows cycling
                     * previews or waking. */
                    bool power_row = state->ui.screen == AV_UI_SUBPAGE &&
                                     state->ui.subpage == AV_SUB_SYSTEM &&
                                     state->ui.sub_row == 2;
                    if (!power_row) {
                        (void)av_ui_power_wake(&state->ui);
                        face_down_reset(state);
                        state->gesture_fired = true;
                    }
                }
            } else {
                gesture_observe(state, x, y);
            }
        } else if (state->pointer_down) {
            gesture_finish(state, x, y);
        }
    } else if (event->type == RAYLIB_LITE_GAME_INPUT_IMU) {
        imu_handle(state, event->value_z);
    } else if (event->type == RAYLIB_LITE_GAME_INPUT_CONTROL) {
        switch (event->code) {
        case RAYLIB_LITE_GAME_CONTROL_PAUSE: app_game_set_paused(state->game, true); break;
        case RAYLIB_LITE_GAME_CONTROL_RESUME: app_game_set_paused(state->game, false); break;
        case RAYLIB_LITE_GAME_CONTROL_RESET:
            app_game_reset(state->game);
            reset_session_state(state);
            av_prefs_save(&state->ui);
            break;
        default: break;
        }
    } else if (event->type == RAYLIB_LITE_GAME_INPUT_ACTION && event->pressed) {
        if (event->code == GAME_ACTION_RESET) {
            app_game_reset(state->game);
            reset_session_state(state);
            av_prefs_save(&state->ui);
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
    if (state->swipe_settling) {
        state->swipe_settle_elapsed++;
        state->render_dirty = true;
        if (state->swipe_settle_elapsed >= (uint32_t)SWIPE_SETTLE_TICKS) {
            state->swipe_settling = false;
            state->swipe_settle_commit = false;
        }
    }
    av_live_service(state->clock_ticks);
    app_game_update(state->game);
    av_hw_tick(state->clock_ticks);

    /* Remote configuration/control (RPC staged -> main-loop apply). */
    const uint32_t remote_bits = av_remote_tick(&state->ui);
    if (remote_bits != 0u) {
        state->render_dirty = true;
    }
    if (remote_bits & AV_REMOTE_TICK_CONFIG_CHANGED) {
        clamp_lens_if_unavailable(state);
        av_prefs_save(&state->ui);
    }
    if (remote_bits & AV_REMOTE_TICK_ACTION_APPLIED) {
        clamp_lens_if_unavailable(state);
        state->face_sleep_latched = false;
        face_tracking_clear(state);
        if (state->ui.power != AV_POWER_ACTIVE) {
            (void)av_ui_power_wake(&state->ui);
        }
    }

    /* v1.0 voice/AI-key events: TAP toggles/enters AGENTS and cycles selection
     * there; record events are owned by av_voice's overlay. */
    av_voice_event_t voice_event = av_voice_tick();
    state->last_voice_event = voice_event;
    if (voice_event != AV_VOICE_EVT_NONE) {
        state->render_dirty = true;
    }
    switch (voice_event) {
    case AV_VOICE_EVT_TAP:
        if (state->ui.screen == AV_UI_AGENTS) {
            av_agent_next();
            sync_agent_selected(state);
        } else {
            enter_agents(state);
        }
        break;
    case AV_VOICE_EVT_RECORD_START:
    case AV_VOICE_EVT_RECORD_STOP:
    case AV_VOICE_EVT_CANCEL:
        /* Recording state/overlay handled by av_voice; keep UI state as-is. */
        break;
    case AV_VOICE_EVT_NONE:
    default:
        break;
    }
    const int prev_sel = state->ui.agent_selected;
    const uint8_t prev_count = state->ui.agent_count;
    const uint8_t prev_running = state->ui.agent_running;
    sync_agent_selected(state);
    if (prev_sel != state->ui.agent_selected ||
        prev_count != state->ui.agent_count ||
        prev_running != state->ui.agent_running) {
        state->render_dirty = true;
    }
    if (state->swipe_settling &&
        (state->ui.power != AV_POWER_ACTIVE || state->ui.reduce_motion ||
         (state->ui.screen != AV_UI_MAIN && state->ui.screen != AV_UI_DETAIL))) {
        swipe_settle_clear(state);
        state->render_dirty = true;
    }

    /* Long press fires once at the threshold while the finger stays inside the
     * tap slop; gesture_fired blocks the release handler afterwards. */
    if (state->pointer_down && !state->gesture_fired && !state->moved_far &&
        state->ui.power == AV_POWER_ACTIVE &&
        state->clock_ticks - state->press_tick >= LONG_PRESS_TICKS) {
        state->gesture_fired = true;
        state->render_dirty = true;
        handle_long_press(state);
        haptic_tap(state);
    }
}

static int render(void *value)
{
    host_state_t *state = value;
    if (!state || !state->game) {
        return -1;
    }
    /* v2.0 frame budget: full 30 Hz redraws while touching/dragging, fading,
     * animating the arc, or recording/uploading voice. Idle screens (clock dot
     * and subtle glow only) redraw at 10 Hz; events mark render_dirty. */
    const bool full_rate = state->render_dirty || state->pointer_down ||
                           state->swipe_settling || state->fade_ticks > 0u ||
                           av_main_screen_animating() ||
                           av_voice_recording() || av_voice_clip_ready();
    if (!full_rate &&
        (state->clock_ticks % (uint32_t)IDLE_RENDER_DIV) != 0u) {
        return 0;
    }
    BeginDrawing();
    if (!raylib_lite_raylib_frame_available()) {
        EndDrawing();
        return 0;
    }
    av_game_view_t view;
    resolve_view(state, &view);
    transition_note(state);
    if (state->swipe_settling) {
        /* Layer entry points do not clear; page screens clear themselves. */
        ClearBackground(AV_COL_VOID);
        draw_swipe_settle(state, &view);
    } else {
        int32_t drag_dx = 0;
        if (horizontal_drag_preview(state, &drag_dx)) {
            ClearBackground(AV_COL_VOID);
            draw_drag_preview(state, &view, drag_dx);
        } else {
            DrawCurrentScreen(state, &view);
        }
    }
    av_voice_draw_ui(&state->ui, state->clock_ticks);
    if (state->fade_ticks > 0) {
        unsigned char alpha = (unsigned char)(
            (FADE_ALPHA_MAX * state->fade_ticks) / (uint32_t)FADE_TICKS);
        DrawRectangle(0, 0, GAME_WIDTH, GAME_HEIGHT,
                      (Color){ 0, 0, 0, alpha });
        state->fade_ticks--;
    }
    EndDrawing();
    state->render_dirty = false;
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
