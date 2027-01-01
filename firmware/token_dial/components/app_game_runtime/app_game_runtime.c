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
#include <stdlib.h>
#include <string.h>
#include "include/app_game_runtime.h"
#if defined(ESP_PLATFORM)
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#define AV_PERF_TAG "av_perf"
#endif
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
#include "av_audio.h"
#include "av_hw.h"
#include "av_motion.h"
#include "av_boot.h"
#include "av_standby_model.h"
#include "av_main_screen.h"
#include "av_detail_screen.h"
#include "av_hub_screen.h"
#include "av_about_view.h"
#include "av_power_view.h"
#include "av_theme.h"
#include "private/game_config.h"
#include "raylib_lite_raylib.h"
#include "raylib_lite_raylib_port.h"

/* Fixed milestone label shown by the screen modules (always demo data). */
#define AV_MILESTONE_LABEL "DEMO"

/* v0.6 IMU face-down sleep and face-up wake thresholds (accel z in g). */
#define AV_IMU_FACE_DOWN_Z          (-0.70f)
#define AV_IMU_FACE_DOWN_RELEASE_Z  (-0.55f)
#define AV_IMU_FACE_UP_Z            0.30f

/* ------------------------------------------------------------------------- */
/* Swipe page cache (v2.2): full-page RGB565 snapshots in PSRAM               */
/* ------------------------------------------------------------------------- */
enum {
    AV_PAGE_CACHE_SLOTS = 3, /* MAIN lenses 0..2 / DETAIL tabs 0..2 */
    AV_PAGE_CACHE_STR_CAP = 16
};

/* Immutable render key for one cached page. Every field is explicitly set
 * after memset so padding bytes are deterministic for memcmp. Tick-only
 * animation phases are intentionally excluded: cached pages are a transient
 * swipe preview and are refreshed whenever visible data changes. */
typedef struct {
    int32_t screen, slot, tab, hub_row, subpage, sub_row, lang, power;
    int32_t battery_demo, large_type, reduce_motion, aod_enabled, brightness;
    int32_t sound_on, sound_volume, sound_tone, adaptive_chime, haptics_on;
    int32_t haptics_strength, dnd, face_dnd, accent_theme, show_30d, default_lens;
    int32_t live, stale, lens, agent_selected, agent_count, agent_running;
    int32_t provider, phase, demo, hero_left_pct, week_left_pct, eta_minutes;
    int32_t overage_pct, reset_seconds, age_minutes, age_seconds, battery_soc;
    int32_t on_battery, charging, week_reset_seconds, extra_left_pct;
    int32_t extra_reset_seconds, observed_second_of_day, burn_pp_per_h_x10;
    int32_t burn_reliable, eta_estimate_minutes, burn_history_count;
    int16_t burn_history_x10[8];
    char reset_clock[8];
    char week_reset_clock[16];
} av_page_cache_key_t;

typedef struct {
    bool valid;
    av_page_cache_key_t key;
} av_page_cache_entry_t;

/* v2.3 device render timing instrumentation (ESP_PLATFORM only; compiled out
 * on Host so frame timing, state_hash and replays stay byte-identical). */
enum {
    AV_PERF_NORMAL_WINDOW_TICKS = 150,  /* 5 s at 30 Hz normal-frame summary */
    AV_PERF_GESTURE_FLUSH_FRAMES = 120  /* split long drags every ~4 s */
};

/* Swipe pair presentation mode reported to the device timing counters. */
typedef enum {
    AV_SWIPE_DRAW_FALLBACK = 0, /* vector layers rendered */
    AV_SWIPE_DRAW_CACHED = 1,   /* pure cached composition */
    AV_SWIPE_DRAW_SYNCED = 2    /* cached composition after re-rendering a stale page */
} av_swipe_draw_t;

/* ------------------------------------------------------------------------- */
/* Gesture recognition (runtime-owned, small and allocation-free)            */
/* ------------------------------------------------------------------------- */
enum {
    TAP_SLOP_PX = 16,        /* release/movement below this is a tap */
    SWIPE_MIN_PX = 48,       /* minimum travel to count as a swipe */
    DRAG_PREVIEW_MIN_PX = 10,/* start finger-following preview above this travel */
    DRAG_OFFSET_LIMIT_PX = 480,
    IDLE_RENDER_DIV = 3,     /* idle screens redraw at 10 Hz (30 Hz while interacting) */
    LONG_PRESS_TICKS = 18,   /* ~600 ms still hold at 30 Hz fixed tick */
    FADE_TICKS = 4,          /* ~133 ms transition fade at 30 Hz fixed tick */
    FADE_ALPHA_MAX = 100,    /* first-frame black overlay alpha */
    BOOT_SKIP_FADE_TICKS = 2,
    BOOT_SKIP_FADE_ALPHA = 72,
    WAKE_FADE_TICKS = 2,
    WAKE_FADE_ALPHA = 72,
    STANDBY_VALUE_HOLD_TICKS = 1800, /* 60 s numeric-only coalescing window */
    SWIPE_VEL_WINDOW_TICKS = 3,      /* release velocity is dropped after ~100 ms rest */
    SWIPE_VEL_MAX_Q8 = 48 * 256,     /* clamp tracked finger velocity (px/tick) */
    SWIPE_M0_MAX_Q8 = 384,           /* Hermite initial slope <= 1.5x distance */
    FACE_DOWN_TICKS = 24,    /* ~0.8 s face-down debounce at 30 Hz */
    FACE_UP_TICKS = 9,       /* ~0.3 s face-up wake debounce at 30 Hz */
    HAPTIC_TAP_STANDARD_PCT = 60,
    HAPTIC_TAP_MS = 40,
    HAPTIC_LONG_PCT = 72,
    HAPTIC_LONG_MS = 70,
    HAPTIC_SETTING_PCT = 30,
    HAPTIC_SETTING_MS = 30,
    /* Haptics-page preview pulses (turning haptics on / changing strength):
     * long and strong enough to compare LIGHT vs STANDARD by feel. */
    HAPTIC_PREVIEW_STANDARD_PCT = 80,
    HAPTIC_PREVIEW_MS = 80,
    HAPTIC_SWITCH_PCT = 50,
    HAPTIC_SWITCH_MS = 50,
    HAPTIC_WARN_PCT = 60,
    HAPTIC_WARN_MS = 80,
    HAPTIC_CRIT_PCT = 80,
    HAPTIC_CRIT_MS = 120,
    HAPTIC_OVER_PCT = 100,
    HAPTIC_OVER_MS = 200,
    HAPTIC_LIGHT_SCALE_PCT = 65,
    HAPTIC_LIGHT_MIN_PCT = 15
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
    bool moved_far;          /* left the 16 px tap slop since press */
    bool preview_started;    /* page follow began; release can never become a tap */
    int32_t press_x;
    int32_t press_y;
    int32_t last_x;
    int32_t last_y;
    uint32_t press_tick;
    uint32_t last_move_tick;
    int32_t last_move_x;
    int32_t pointer_vel_q8;  /* smoothed last move velocity, px/tick * 256 */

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

    /* Last brightness percentage applied to the CO5300 panel (-1 forces a
     * fresh apply after state resets). Brightness is only sent after the
     * async display worker has been drained (`port_flush`), otherwise the
     * CO5300 0x51 tx_param races the presenter's queued SPI color transfer
     * and can deadlock the SPI panel IO. */
    int32_t applied_brightness;
    uint32_t brightness_retry_tick;

    /* v2.6 ZERO SWEEP boot wake sequence (RAM only, never persisted). */
    bool boot_active;
    uint32_t boot_start_tick;
    bool pointer_swallowed;    /* consume current press+release (boot/standby) */
    uint8_t boot_fade_left;
    uint8_t boot_fade_total;
    uint8_t boot_fade_max;

    /* v2.6 NIGHT DIAL automatic standby + frame gate (RAM only). */
    bool standby_auto;         /* entered by idle timer, not manual preview */
    uint32_t last_input_tick;  /* touch / AI valid interaction; not snapshots */
    uint32_t standby_imm_key;
    uint32_t standby_val_key;
    uint32_t standby_frame_tick;
    bool standby_frame_valid;
    av_ui_power_t standby_frame_power;

    /* v2.1 horizontal swipe release settle (fixed-tick, deterministic).
     * swipe_settle_offset* values track the pre-swipe page's x offset; a
     * committed page sits one page width ahead along swipe_settle_dir. */
    bool swipe_settling;
    bool swipe_settle_commit;
    int8_t swipe_settle_dir;
    uint32_t swipe_settle_elapsed;
    int32_t swipe_settle_from;
    int32_t swipe_settle_to;
    uint8_t swipe_settle_steps;
    int32_t swipe_settle_m0_q8;
    av_ui_state_t swipe_settle_prev_ui;

    /* v2.7 soft wake veil (RAM only; standby exits only). */
    uint8_t wake_fade_left;
    uint8_t wake_fade_total;
    uint8_t wake_fade_max;

    /* v2.2 swipe page cache: 3 full-screen RGB565 snapshots in PSRAM (or host
     * heap), plus per-slot render keys. NULL when allocation failed; every
     * cache path then falls back to direct vector rendering. */
    uint16_t *page_cache_pixels;
    av_page_cache_entry_t page_cache[AV_PAGE_CACHE_SLOTS];
    uint8_t page_cache_cursor;
    /* v2.3: whole-second bucket of the last full vector render for the
     * cacheable page; cached blits carry the frozen snapshot until the next
     * second boundary (or semantic data change) refreshes countdown/live-dot. */
    uint32_t page_vector_second;

#if defined(ESP_PLATFORM)
    /* v2.3 device timing accumulators (allocation-free; one av_perf summary
     * per gesture and one per 5 s normal-frame window). */
    bool perf_gesture_active;
    uint32_t perf_gesture_frames;
    uint32_t perf_gesture_cached;
    uint32_t perf_gesture_fallback;
    uint64_t perf_gesture_sum_us;
    uint32_t perf_gesture_max_us;
    uint32_t perf_normal_frames;
    uint32_t perf_normal_prewarm;
    uint64_t perf_normal_sum_us;
    uint32_t perf_normal_max_us;
    uint32_t perf_normal_window_tick;
    /* v2.7: boot / standby are measured separately so they never pollute
     * the 5 s ACTIVE normal-frame window. */
    uint32_t perf_boot_frames;
    uint32_t perf_boot_sum_us;
    uint32_t perf_boot_max_us;
    uint32_t perf_standby_frames;
    uint32_t perf_standby_sum_us;
    uint32_t perf_standby_max_us;
#endif
} host_state_t;

#if defined(ESP_PLATFORM)
static void perf_state_reset(host_state_t *state)
{
    state->perf_gesture_active = false;
    state->perf_gesture_frames = 0;
    state->perf_gesture_cached = 0;
    state->perf_gesture_fallback = 0;
    state->perf_gesture_sum_us = 0;
    state->perf_gesture_max_us = 0;
    state->perf_normal_frames = 0;
    state->perf_normal_prewarm = 0;
    state->perf_normal_sum_us = 0;
    state->perf_normal_max_us = 0;
    state->perf_normal_window_tick = state->clock_ticks;
    state->perf_boot_frames = 0;
    state->perf_boot_sum_us = 0;
    state->perf_boot_max_us = 0;
    state->perf_standby_frames = 0;
    state->perf_standby_sum_us = 0;
    state->perf_standby_max_us = 0;
}

static void perf_log_gesture(host_state_t *state)
{
    const uint32_t frames = state->perf_gesture_frames;
    if (frames == 0u) {
        return;
    }
    ESP_LOGI(AV_PERF_TAG,
             "render_perf gesture=drag frames=%u avg_us=%u max_us=%u cached=%u fallback=%u",
             (unsigned)frames,
             (unsigned)(state->perf_gesture_sum_us / frames),
             (unsigned)state->perf_gesture_max_us,
             (unsigned)state->perf_gesture_cached,
             (unsigned)state->perf_gesture_fallback);
    state->perf_gesture_frames = 0;
    state->perf_gesture_cached = 0;
    state->perf_gesture_fallback = 0;
    state->perf_gesture_sum_us = 0;
    state->perf_gesture_max_us = 0;
}

static void perf_note_frame(host_state_t *state, bool gesture, bool pure_cached,
                            bool prewarmed, uint32_t render_us)
{
    if (gesture) {
        state->perf_gesture_frames++;
        if (pure_cached) {
            state->perf_gesture_cached++;
        } else {
            state->perf_gesture_fallback++;
        }
        state->perf_gesture_sum_us += render_us;
        if (render_us > state->perf_gesture_max_us) {
            state->perf_gesture_max_us = render_us;
        }
        if (state->perf_gesture_frames >=
                (uint32_t)AV_PERF_GESTURE_FLUSH_FRAMES) {
            perf_log_gesture(state);
        }
        return;
    }
    state->perf_normal_frames++;
    if (prewarmed) {
        state->perf_normal_prewarm++;
    }
    state->perf_normal_sum_us += render_us;
    if (render_us > state->perf_normal_max_us) {
        state->perf_normal_max_us = render_us;
    }
    if ((uint32_t)(state->clock_ticks - state->perf_normal_window_tick) >=
            (uint32_t)AV_PERF_NORMAL_WINDOW_TICKS) {
        if (state->perf_normal_frames > 0u) {
            ESP_LOGI(AV_PERF_TAG,
                     "render_perf normal frames=%u avg_us=%u max_us=%u prewarm=%u",
                     (unsigned)state->perf_normal_frames,
                     (unsigned)(state->perf_normal_sum_us /
                                state->perf_normal_frames),
                     (unsigned)state->perf_normal_max_us,
                     (unsigned)state->perf_normal_prewarm);
        }
        state->perf_normal_frames = 0;
        state->perf_normal_prewarm = 0;
        state->perf_normal_sum_us = 0;
        state->perf_normal_max_us = 0;
        state->perf_normal_window_tick = state->clock_ticks;
    }
}
#endif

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
    state->swipe_settle_steps = 0;
    state->swipe_settle_m0_q8 = 0;
}

static void swipe_settle_begin(host_state_t *state, int32_t from_dx,
                               int32_t dir, bool commit, int32_t to_dx,
                               int32_t velocity_q8)
{
    const int32_t delta = to_dx - from_dx;
    const int32_t abs_delta = delta < 0 ? -delta : delta;
    const uint32_t steps = av_motion_swipe_settle_steps((uint32_t)abs_delta,
                                                        commit ? 1 : 0);
    int32_t m0_q8 = 0;
    if (commit && abs_delta > 0 && velocity_q8 != 0 &&
        ((delta > 0 && velocity_q8 > 0) || (delta < 0 && velocity_q8 < 0))) {
        const int32_t v = velocity_q8 < 0 ? -velocity_q8 : velocity_q8;
        int64_t m = ((int64_t)v * (int64_t)steps) / (int64_t)abs_delta;
        if (m < 0) {
            m = 0;
        }
        if (m > (int64_t)SWIPE_M0_MAX_Q8) {
            m = (int64_t)SWIPE_M0_MAX_Q8;
        }
        m0_q8 = (int32_t)m;
    }
    state->swipe_settling = true;
    state->swipe_settle_commit = commit;
    state->swipe_settle_dir = (int8_t)(dir < 0 ? -1 : 1);
    state->swipe_settle_elapsed = 0;
    state->swipe_settle_from = from_dx;
    state->swipe_settle_to = to_dx;
    state->swipe_settle_steps = (uint8_t)steps;
    state->swipe_settle_m0_q8 = m0_q8;
}

static void gesture_clear(host_state_t *state)
{
    state->pointer_down = false;
    state->gesture_fired = false;
    state->moved_far = false;
    state->preview_started = false;
    state->press_x = 0;
    state->press_y = 0;
    state->last_x = 0;
    state->last_y = 0;
    state->press_tick = state->clock_ticks;
    state->last_move_tick = state->clock_ticks;
    state->last_move_x = 0;
    state->pointer_vel_q8 = 0;
    swipe_settle_clear(state);
}

static void gesture_begin(host_state_t *state, int32_t x, int32_t y)
{
    swipe_settle_clear(state);
    state->pointer_down = true;
    state->gesture_fired = false;
    state->moved_far = false;
    state->preview_started = false;
    state->press_x = x;
    state->press_y = y;
    state->last_x = x;
    state->last_y = y;
    state->press_tick = state->clock_ticks;
    state->last_move_tick = state->clock_ticks;
    state->last_move_x = x;
    state->pointer_vel_q8 = 0;
}

/* Track the latest position while pressed and remember whether the finger
 * ever left the 16 px tap slop. Host event streams send moves as repeated
 * pressed pointer events, and the final release event may carry the last
 * recorded coordinates rather than a new position. */
static void gesture_observe(host_state_t *state, int32_t x, int32_t y)
{
    if (x != state->last_move_x) {
        uint32_t dt = state->clock_ticks - state->last_move_tick;
        if (dt < 1u) {
            dt = 1u;
        }
        int32_t v = (int32_t)((int64_t)(x - state->last_move_x) * 256 /
                              (int64_t)dt);
        if (v > SWIPE_VEL_MAX_Q8) {
            v = SWIPE_VEL_MAX_Q8;
        } else if (v < -SWIPE_VEL_MAX_Q8) {
            v = -SWIPE_VEL_MAX_Q8;
        }
        state->pointer_vel_q8 = v;
        state->last_move_tick = state->clock_ticks;
        state->last_move_x = x;
    }
    state->last_x = x;
    state->last_y = y;
    int32_t dx = x - state->press_x;
    int32_t dy = y - state->press_y;
    if (dx * dx + dy * dy >= TAP_SLOP_PX * TAP_SLOP_PX) {
        state->moved_far = true;
    }
}

static int32_t gesture_release_velocity(const host_state_t *state)
{
    if (state->pointer_vel_q8 == 0) {
        return 0;
    }
    if ((uint32_t)(state->clock_ticks - state->last_move_tick) >
        (uint32_t)SWIPE_VEL_WINDOW_TICKS) {
        return 0;
    }
    return state->pointer_vel_q8;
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
static bool horizontal_drag_preview(const host_state_t *state, int32_t *dx_out);

#if defined(ESP_PLATFORM)
static const char *power_log_name(av_ui_power_t power)
{
    switch (power) {
    case AV_POWER_AOD:
        return "lite";
    case AV_POWER_DIM:
        return "full";
    case AV_POWER_SLEEP:
        return "sleep";
    case AV_POWER_ACTIVE:
    default:
        return "active";
    }
}
#endif

/* End the boot wake sequence. Natural handoff uses a short 4-tick fade
 * (alpha 100); touch/AI skip uses a lighter 2-tick fade; cancel is instant.
 * reduce_motion never fades (400 ms static plate hard-cut). */
static void boot_finish(host_state_t *state, uint8_t fade_ticks,
                        uint8_t fade_alpha, const char *reason)
{
    if (!state->boot_active) {
        return;
    }
    const uint32_t elapsed = state->clock_ticks - state->boot_start_tick;
    state->boot_active = false;
    if (state->ui.reduce_motion || state->ui.power != AV_POWER_ACTIVE) {
        fade_ticks = 0;
        fade_alpha = 0;
    }
    state->boot_fade_left = fade_ticks;
    state->boot_fade_total = fade_ticks;
    state->boot_fade_max = fade_alpha;
    state->fade_ticks = 0;
    state->render_dirty = true;
#if defined(ESP_PLATFORM)
    ESP_LOGI("av_boot", "handoff tick=%lu elapsed=%lu mode=%s reason=%s",
             (unsigned long)elapsed, (unsigned long)elapsed,
             state->ui.reduce_motion ? "reduce_motion" : "normal",
             reason ? reason : "handoff");
    if (state->perf_boot_frames > 0u) {
        ESP_LOGI("av_boot", "perf frames=%u avg_us=%u max_us=%u",
                 (unsigned)state->perf_boot_frames,
                 (unsigned)(state->perf_boot_sum_us /
                            state->perf_boot_frames),
                 (unsigned)state->perf_boot_max_us);
    }
    state->perf_boot_frames = 0;
    state->perf_boot_sum_us = 0;
    state->perf_boot_max_us = 0;
#else
    (void)elapsed;
    (void)reason;
#endif
}

/* Central power-state transition: enters standby silently (audio + haptics
 * stopped, fade/cache invalidated) or wakes back to ACTIVE. */
static void power_transition(host_state_t *state, av_ui_power_t prev,
                             av_ui_power_t next, bool auto_standby)
{
    if (next != AV_POWER_ACTIVE && state->boot_active) {
        boot_finish(state, 0, 0, "cancel");
    }
    state->ui.power = next;
    state->standby_frame_valid = false;
    state->render_dirty = true;
    state->fade_ticks = 0;
    state->boot_fade_left = 0;
    state->boot_fade_total = 0;
    if (next != AV_POWER_ACTIVE) {
        state->wake_fade_left = 0;
        state->wake_fade_total = 0;
        state->wake_fade_max = 0;
        state->standby_auto = auto_standby;
        state->pointer_swallowed = false;
        if (state->swipe_settling) {
            state->swipe_settling = false;
            state->swipe_settle_commit = false;
        }
        av_audio_stop();
        av_hw_haptic_stop();
#if defined(ESP_PLATFORM)
        ESP_LOGI("av_standby", "enter mode=%s auto=%u tick=%lu",
                 power_log_name(next), auto_standby ? 1u : 0u,
                 (unsigned long)state->clock_ticks);
#endif
    } else {
        state->standby_auto = false;
        if (prev != next) {
            if (state->ui.reduce_motion) {
                state->wake_fade_left = 0;
                state->wake_fade_total = 0;
                state->wake_fade_max = 0;
            } else {
                state->wake_fade_left = (uint8_t)WAKE_FADE_TICKS;
                state->wake_fade_total = (uint8_t)WAKE_FADE_TICKS;
                state->wake_fade_max = (uint8_t)WAKE_FADE_ALPHA;
            }
            state->last_input_tick = state->clock_ticks;
#if defined(ESP_PLATFORM)
            ESP_LOGI("av_standby", "wake tick=%lu",
                     (unsigned long)state->clock_ticks);
#endif
        }
    }
}

static void runtime_power_wake(host_state_t *state)
{
    if (state->ui.power == AV_POWER_ACTIVE) {
        return;
    }
    power_transition(state, state->ui.power, AV_POWER_ACTIVE, false);
}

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

/* v2.4 output gating + v2.6 unified clock: quiet hours [22:00, 08:00) use the
 * same extrapolated local time-of-day as the standby clock. Unknown time (-1)
 * does not mute. */
static int current_observed_second_of_day(const host_state_t *state)
{
    av_game_view_t view;
    if (av_live_get_last_view(&view, state->clock_ticks)) {
        return av_standby_sod_after(view.observed_second_of_day,
                                    view.age_seconds);
    }
    view = av_game_view(state->game);
    return av_standby_sod_after(view.observed_second_of_day, view.age_seconds);
}

/* True only with real, non-demo, non-unpaired data within the 30 min stale
 * limit (automatic standby never shows sample or expired values). */
static bool standby_data_usable_now(const host_state_t *state)
{
    av_game_view_t view;
    if (!av_live_get_last_view(&view, state->clock_ticks)) {
        return false;
    }
    const bool stale =
        view.phase == AV_PHASE_STALE || view.phase == AV_PHASE_OFFLINE;
    const bool unpaired =
        view.phase == AV_PHASE_UNPAIRED || view.hero_left_pct < 0;
    const bool demo = view.demo || view.phase == AV_PHASE_DEMO;
    return av_standby_data_usable(demo, unpaired, view.hero_left_pct, stale,
                                  view.age_seconds);
}

static bool quiet_hours_active(const host_state_t *state)
{
    if (!state->ui.dnd) {
        return false;
    }
    const int sod = current_observed_second_of_day(state);
    if (sod < 0) {
        return false;
    }
    return sod >= 22 * 3600 || sod < 8 * 3600;
}

static bool output_muted(const host_state_t *state)
{
    return state->ui.power != AV_POWER_ACTIVE || quiet_hours_active(state);
}

static uint8_t haptic_scale_strength(const host_state_t *state, uint8_t base_pct)
{
    if (state->ui.haptics_strength != 0) {
        return base_pct;
    }
    uint32_t scaled = ((uint32_t)base_pct * (uint32_t)HAPTIC_LIGHT_SCALE_PCT +
                       50u) / 100u;
    if (scaled < (uint32_t)HAPTIC_LIGHT_MIN_PCT) {
        scaled = (uint32_t)HAPTIC_LIGHT_MIN_PCT;
    }
    return (uint8_t)scaled;
}

static void haptics_pulse(host_state_t *state, uint8_t strength_pct,
                          uint16_t duration_ms)
{
    if (!state->ui.haptics_on || output_muted(state)) {
        av_hw_haptic_stop();
        return;
    }
    av_hw_haptic_pulse(haptic_scale_strength(state, strength_pct),
                       duration_ms);
}

static void sound_play_feedback(host_state_t *state)
{
    if (!state->ui.sound_on) {
        av_audio_stop();
        return;
    }
    if (output_muted(state) || av_voice_recording() || av_voice_clip_ready()) {
        return;
    }
    int vol = state->ui.sound_volume;
    if (vol < 20) {
        vol = 20;
    } else if (vol > 100) {
        vol = 100;
    }
    (void)av_audio_play((uint8_t)(state->ui.sound_tone != 0 ? 1u : 0u),
                        (uint8_t)vol);
}

static void haptic_preview_selected(host_state_t *state)
{
    haptics_pulse(state, (uint8_t)HAPTIC_PREVIEW_STANDARD_PCT,
                  (uint16_t)HAPTIC_PREVIEW_MS);
}

static void haptic_tap(host_state_t *state)
{
    haptics_pulse(state, (uint8_t)HAPTIC_TAP_STANDARD_PCT,
                  (uint16_t)HAPTIC_TAP_MS);
}

static void haptic_long_press(host_state_t *state)
{
    haptics_pulse(state, (uint8_t)HAPTIC_LONG_PCT,
                  (uint16_t)HAPTIC_LONG_MS);
}

static void haptic_setting_adjust(host_state_t *state)
{
    /* v2.4: the HAPTICS page previews the selected strength (LIGHT scales the
     * 80% base to 52%); other settings keep the short confirm pulse. Quiet
     * hours and non-ACTIVE preview states suppress output and stop the motor. */
    if (state->ui.subpage == AV_SUB_HAPTICS) {
        haptic_preview_selected(state);
        return;
    }
    haptics_pulse(state, (uint8_t)HAPTIC_SETTING_PCT,
                  (uint16_t)HAPTIC_SETTING_MS);
}

static void haptic_phase_switch(host_state_t *state, av_phase_t phase)
{
    switch (phase) {
    case AV_PHASE_WARN80:
        haptics_pulse(state, (uint8_t)HAPTIC_WARN_PCT,
                      (uint16_t)HAPTIC_WARN_MS);
        break;
    case AV_PHASE_CRIT95:
        haptics_pulse(state, (uint8_t)HAPTIC_CRIT_PCT,
                      (uint16_t)HAPTIC_CRIT_MS);
        break;
    case AV_PHASE_OVER:
        haptics_pulse(state, (uint8_t)HAPTIC_OVER_PCT,
                      (uint16_t)HAPTIC_OVER_MS);
        break;
    default:
        haptics_pulse(state, (uint8_t)HAPTIC_SWITCH_PCT,
                      (uint16_t)HAPTIC_SWITCH_MS);
        break;
    }
    sound_play_feedback(state);
}

static void haptic_provider_switch(host_state_t *state)
{
    haptics_pulse(state, (uint8_t)HAPTIC_SWITCH_PCT,
                  (uint16_t)HAPTIC_SWITCH_MS);
    sound_play_feedback(state);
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
            power_transition(state, before.power, state->ui.power, false);
        }
        av_prefs_save(&state->ui);
        haptic_setting_adjust(state);
        if (state->ui.subpage == AV_SUB_SOUND) {
            sound_play_feedback(state);
        }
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
        runtime_power_wake(state);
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
        runtime_power_wake(state);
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
    const int32_t fling_vel = gesture_release_velocity(state);
    state->last_x = end_x;
    state->last_y = end_y;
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
                runtime_power_wake(state);
                face_down_reset(state);
            }
            state->gesture_fired = true;
        }
        state->pointer_down = false;
        return;
    }

    if (!state->gesture_fired) {
        int32_t adx = dx < 0 ? -dx : dx;
        int32_t ady = dy < 0 ? -dy : dy;
        bool horizontal_swipe = adx >= SWIPE_MIN_PX && adx >= ady;
        bool vertical_swipe = ady >= SWIPE_MIN_PX && ady > adx;
        bool preview_screen =
            state->ui.power == AV_POWER_ACTIVE &&
            (state->ui.screen == AV_UI_MAIN || state->ui.screen == AV_UI_DETAIL);
        bool preview_now = preview_screen && dx != 0 &&
            adx >= DRAG_PREVIEW_MIN_PX && adx >= ady;
        bool preview_active = preview_screen &&
            (state->preview_started || preview_now);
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
                swipe_settle_begin(state, drag_dx, drag_dir, true, to_dx,
                                   fling_vel);
            }
        } else if (horizontal_swipe) {
            state->gesture_fired = true;
            handle_horizontal_swipe(state, dx);
        } else if (vertical_swipe) {
            state->gesture_fired = true;
            handle_vertical_swipe(state, dy > 0);
        } else if (preview_active) {
            /* Preview began: never reinterpret the release as a tap. Below
             * the 48 px swipe threshold, spring back to rest. */
            if (!state->ui.reduce_motion && drag_dx != 0) {
                swipe_settle_begin(state, drag_dx, drag_dir, false, 0, 0);
            }
        } else if (!state->moved_far) {
            /* Tap anchors to the PRESS position; no duration ceiling beyond
             * the long-press threshold (which fires in update()). */
            state->gesture_fired = true;
            if (handle_tap(state, state->press_x, state->press_y)) {
                haptic_tap(state);
            }
        }
    }
    state->pointer_down = false;
    state->preview_started = false;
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
    /* v2.6: entering standby, switching standby modes and waking back to
     * ACTIVE are instant; no transition veil covers the standby family. */
    if (state->ui.power != AV_POWER_ACTIVE ||
        state->last_power != AV_POWER_ACTIVE) {
        transition_sync(state);
        state->fade_ticks = 0;
        return;
    }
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
    /* Boot/reset always snaps without a fade; reset never replays boot. */
    state->fade_ticks = 0;
    state->boot_active = false;
    state->boot_start_tick = 0;
    state->pointer_swallowed = false;
    state->boot_fade_left = 0;
    state->boot_fade_total = 0;
    state->boot_fade_max = 0;
    state->standby_auto = false;
    state->last_input_tick = state->clock_ticks;
    state->standby_frame_valid = false;
    state->standby_frame_power = AV_POWER_ACTIVE;
    state->standby_imm_key = 0;
    state->standby_val_key = 0;
    state->standby_frame_tick = 0;
    state->render_dirty = true;
#if defined(ESP_PLATFORM)
    perf_state_reset(state);
#endif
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
    if (adx < DRAG_PREVIEW_MIN_PX || adx < ady) {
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

/* v2.7 dynamic overlay for a cached MAIN/DETAIL page at a horizontal offset.
 * Drawn after the static cache blit (pair cache or active cache blit). */
static void draw_live_overlay_at(const av_ui_state_t *ui_slot,
                                 const av_game_view_t *view, uint32_t tick,
                                 int32_t offset_x, bool follow_animation)
{
    if (ui_slot == NULL || ui_slot->power != AV_POWER_ACTIVE) {
        return;
    }
    if (ui_slot->screen != AV_UI_MAIN && ui_slot->screen != AV_UI_DETAIL) {
        return;
    }
    const int32_t width = (int32_t)GAME_WIDTH;
    int32_t x0 = offset_x < 0 ? 0 : offset_x;
    int32_t x1 = offset_x + width > width ? width : offset_x + width;
    if (x0 >= x1) {
        return;
    }
    BeginScissorMode(x0, 0, x1 - x0, GAME_HEIGHT);
    Camera2D camera = (Camera2D){ 0 };
    camera.offset.x = (float)offset_x;
    camera.zoom = 1.0f;
    BeginMode2D(camera);
    if (ui_slot->screen == AV_UI_MAIN) {
        av_main_screen_draw_live_overlay(ui_slot, view, tick,
                                         follow_animation);
    } else {
        av_detail_draw_live_overlay(ui_slot, view, tick);
    }
    EndMode2D();
    EndScissorMode();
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

/* ------------------------------------------------------------------------- */
/* Swipe page cache helpers (v2.2)                                            */
/* ------------------------------------------------------------------------- */

static uint16_t *page_cache_slot_pixels(host_state_t *state, int slot)
{
    if (state->page_cache_pixels == NULL || slot < 0 ||
            slot >= AV_PAGE_CACHE_SLOTS) {
        return NULL;
    }
    return state->page_cache_pixels +
           (size_t)slot * (size_t)GAME_WIDTH * (size_t)GAME_HEIGHT;
}

static void page_cache_key_text(char *dst, size_t cap, const char *src)
{
    size_t i = 0u;
    if (dst == NULL || cap == 0u) {
        return;
    }
    if (src != NULL) {
        while (i + 1u < cap && src[i] != '\0') {
            dst[i] = src[i];
            ++i;
        }
    }
    dst[i] = '\0';
}

/* Build the deterministic render key for one page slot. */
static void page_cache_build_key(const av_ui_state_t *ui,
                                 const av_game_view_t *view, int slot,
                                 av_page_cache_key_t *key)
{
    memset(key, 0, sizeof(*key));
    key->screen = (int32_t)ui->screen;
    key->slot = (int32_t)slot;
    key->tab = (int32_t)ui->tab;
    key->hub_row = (int32_t)ui->hub_row;
    key->subpage = (int32_t)ui->subpage;
    key->sub_row = (int32_t)ui->sub_row;
    key->lang = (int32_t)ui->lang;
    key->power = (int32_t)ui->power;
    key->battery_demo = (int32_t)ui->battery_demo;
    key->large_type = ui->large_type ? 1 : 0;
    key->reduce_motion = ui->reduce_motion ? 1 : 0;
    key->aod_enabled = ui->aod_enabled ? 1 : 0;
    key->brightness = (int32_t)ui->brightness;
    key->sound_on = ui->sound_on ? 1 : 0;
    key->sound_volume = (int32_t)ui->sound_volume;
    key->sound_tone = (int32_t)ui->sound_tone;
    key->adaptive_chime = ui->adaptive_chime ? 1 : 0;
    key->haptics_on = ui->haptics_on ? 1 : 0;
    key->haptics_strength = (int32_t)ui->haptics_strength;
    key->dnd = ui->dnd ? 1 : 0;
    key->face_dnd = ui->face_dnd ? 1 : 0;
    key->accent_theme = (int32_t)ui->accent_theme;
    key->show_30d = ui->show_30d ? 1 : 0;
    key->default_lens = (int32_t)ui->default_lens;
    key->live = ui->live ? 1 : 0;
    key->stale = ui->stale ? 1 : 0;
    key->lens = (int32_t)ui->lens;
    key->agent_selected = (int32_t)ui->agent_selected;
    key->agent_count = (int32_t)ui->agent_count;
    key->agent_running = (int32_t)ui->agent_running;

    key->provider = (int32_t)view->provider;
    key->phase = (int32_t)view->phase;
    key->demo = view->demo ? 1 : 0;
    key->hero_left_pct = (int32_t)view->hero_left_pct;
    key->week_left_pct = (int32_t)view->week_left_pct;
    key->eta_minutes = (int32_t)view->eta_minutes;
    key->overage_pct = (int32_t)view->overage_pct;
    key->reset_seconds = (int32_t)view->reset_seconds;
    key->age_minutes = (int32_t)view->age_minutes;
    key->age_seconds = (int32_t)view->age_seconds;
    key->battery_soc = (int32_t)view->battery_soc;
    key->on_battery = view->on_battery ? 1 : 0;
    key->charging = view->charging ? 1 : 0;
    key->week_reset_seconds = (int32_t)view->week_reset_seconds;
    key->extra_left_pct = (int32_t)view->extra_left_pct;
    key->extra_reset_seconds = (int32_t)view->extra_reset_seconds;
    key->observed_second_of_day = (int32_t)view->observed_second_of_day;
    key->burn_pp_per_h_x10 = (int32_t)view->burn_pp_per_h_x10;
    key->burn_reliable = view->burn_reliable ? 1 : 0;
    key->eta_estimate_minutes = (int32_t)view->eta_estimate_minutes;
    int count = (int)view->burn_history_count;
    if (count < 0) {
        count = 0;
    }
    if (count > 8) {
        count = 8;
    }
    key->burn_history_count = count;
    for (int i = 0; i < count; ++i) {
        key->burn_history_x10[i] = view->burn_history_x10[i];
    }
    page_cache_key_text(key->reset_clock, sizeof(key->reset_clock),
                        view->reset_clock);
    page_cache_key_text(key->week_reset_clock,
                        sizeof(key->week_reset_clock),
                        view->week_reset_clock);
}

/* Compare every visually semantic field, ignoring per-second countdown/age
 * counters that legitimately tick during a finger drag. */
static bool page_cache_key_semantic_equal(const av_page_cache_key_t *a,
                                          const av_page_cache_key_t *b)
{
#define PAGE_KEY_EQ(field) if (a->field != b->field) return false
    PAGE_KEY_EQ(screen);
    PAGE_KEY_EQ(slot);
    PAGE_KEY_EQ(tab);
    PAGE_KEY_EQ(hub_row);
    PAGE_KEY_EQ(subpage);
    PAGE_KEY_EQ(sub_row);
    PAGE_KEY_EQ(lang);
    PAGE_KEY_EQ(power);
    PAGE_KEY_EQ(battery_demo);
    PAGE_KEY_EQ(large_type);
    PAGE_KEY_EQ(reduce_motion);
    PAGE_KEY_EQ(aod_enabled);
    PAGE_KEY_EQ(brightness);
    PAGE_KEY_EQ(sound_on);
    PAGE_KEY_EQ(sound_volume);
    PAGE_KEY_EQ(sound_tone);
    PAGE_KEY_EQ(adaptive_chime);
    PAGE_KEY_EQ(haptics_on);
    PAGE_KEY_EQ(haptics_strength);
    PAGE_KEY_EQ(dnd);
    PAGE_KEY_EQ(face_dnd);
    PAGE_KEY_EQ(accent_theme);
    PAGE_KEY_EQ(show_30d);
    PAGE_KEY_EQ(default_lens);
    PAGE_KEY_EQ(live);
    PAGE_KEY_EQ(stale);
    PAGE_KEY_EQ(lens);
    PAGE_KEY_EQ(agent_selected);
    PAGE_KEY_EQ(agent_count);
    PAGE_KEY_EQ(agent_running);
    PAGE_KEY_EQ(provider);
    PAGE_KEY_EQ(phase);
    PAGE_KEY_EQ(demo);
    PAGE_KEY_EQ(hero_left_pct);
    PAGE_KEY_EQ(week_left_pct);
    PAGE_KEY_EQ(eta_minutes);
    PAGE_KEY_EQ(overage_pct);
    PAGE_KEY_EQ(age_minutes);
    PAGE_KEY_EQ(battery_soc);
    PAGE_KEY_EQ(on_battery);
    PAGE_KEY_EQ(charging);
    PAGE_KEY_EQ(extra_left_pct);
    PAGE_KEY_EQ(burn_pp_per_h_x10);
    PAGE_KEY_EQ(burn_reliable);
    PAGE_KEY_EQ(eta_estimate_minutes);
    PAGE_KEY_EQ(burn_history_count);
#undef PAGE_KEY_EQ
    for (int i = 0; i < 8; ++i) {
        if (a->burn_history_x10[i] != b->burn_history_x10[i]) {
            return false;
        }
    }
    if (memcmp(a->reset_clock, b->reset_clock, sizeof(a->reset_clock)) != 0 ||
            memcmp(a->week_reset_clock, b->week_reset_clock,
                   sizeof(a->week_reset_clock)) != 0) {
        return false;
    }
    return true;
}

static int page_cache_slot_for_ui(const av_ui_state_t *ui)
{
    if (ui->screen == AV_UI_MAIN) {
        int lens = ui->lens;
        if (lens < 0 || lens > 2) {
            lens = 0;
        }
        return lens;
    }
    if (ui->screen == AV_UI_DETAIL) {
        int tab = (int)ui->tab;
        if (tab < 0 || tab >= (int)AV_TAB_COUNT) {
            tab = 0;
        }
        return tab;
    }
    return -1;
}

static bool page_cache_screen_ok(const av_ui_state_t *ui)
{
    return ui->power == AV_POWER_ACTIVE &&
           (ui->screen == AV_UI_MAIN || ui->screen == AV_UI_DETAIL);
}

static void page_cache_snapshot(host_state_t *state, int slot,
                                const uint16_t *fb, size_t stride)
{
    uint16_t *dst = page_cache_slot_pixels(state, slot);
    if (dst == NULL || fb == NULL || stride < (size_t)GAME_WIDTH) {
        return;
    }
    const size_t row = (size_t)GAME_WIDTH;
    const size_t bytes = row * sizeof(uint16_t);
    if (stride == row) {
        /* Contiguous full-width framebuffer (device and Host): one copying
         * call instead of 480 row calls. */
        memcpy(dst, fb, bytes * (size_t)GAME_HEIGHT);
        return;
    }
    for (size_t y = 0; y < (size_t)GAME_HEIGHT; ++y) {
        memcpy(dst + y * row, fb + y * stride, bytes);
    }
}

static void page_cache_restore(const host_state_t *state, int slot,
                               uint16_t *fb, size_t stride)
{
    const uint16_t *src = page_cache_slot_pixels((host_state_t *)state, slot);
    if (src == NULL || fb == NULL || stride < (size_t)GAME_WIDTH) {
        return;
    }
    const size_t row = (size_t)GAME_WIDTH;
    const size_t bytes = row * sizeof(uint16_t);
    if (stride == row) {
        memcpy(fb, src, bytes * (size_t)GAME_HEIGHT);
        return;
    }
    for (size_t y = 0; y < (size_t)GAME_HEIGHT; ++y) {
        memcpy(fb + y * stride, src + y * row, bytes);
    }
}

/* Normal-frame fast path: present the active cached page when it still
 * matches the current semantics and this second's vector snapshot has already
 * been rendered. Avoids ~45 ms vector redraws at idle 10 Hz on device. */
static bool page_cache_try_blit_normal(host_state_t *state,
                                       const av_game_view_t *view,
                                       uint16_t *fb, size_t stride)
{
    if (!page_cache_screen_ok(&state->ui) ||
            (state->ui.screen == AV_UI_MAIN &&
             av_main_screen_animating_at(state->clock_ticks))) {
        return false;
    }
    const int slot = page_cache_slot_for_ui(&state->ui);
    if (slot < 0 || state->page_cache_pixels == NULL) {
        return false;
    }
    const av_page_cache_entry_t *entry = &state->page_cache[slot];
    if (!entry->valid || entry->key.screen != (int32_t)state->ui.screen ||
            entry->key.slot != (int32_t)slot) {
        return false;
    }
    av_page_cache_key_t key;
    page_cache_build_key(&state->ui, view, slot, &key);
    if (!page_cache_key_semantic_equal(&entry->key, &key)) {
        return false;
    }
    const uint32_t second = state->clock_ticks / (uint32_t)GAME_TICK_HZ;
    if (second != state->page_vector_second) {
        return false;
    }
    page_cache_restore(state, slot, fb, stride);
    return true;
}

/* While a finger is down on a cacheable page but the 10 px drag threshold has
 * not been reached yet, present the warm full-page snapshot instead of
 * re-running the vector renderer. Returns false to request the normal path. */
static bool page_cache_blit_active_if_fresh(host_state_t *state,
                                            const av_game_view_t *view,
                                            uint16_t *fb, size_t stride)
{
    if (!page_cache_screen_ok(&state->ui)) {
        return false;
    }
    const int slot = page_cache_slot_for_ui(&state->ui);
    if (slot < 0) {
        return false;
    }
    av_page_cache_key_t key;
    page_cache_build_key(&state->ui, view, slot, &key);
    const av_page_cache_entry_t *entry = &state->page_cache[slot];
    if (!entry->valid || !page_cache_key_semantic_equal(&entry->key, &key)) {
        return false;
    }
    page_cache_restore(state, slot, fb, stride);
    return true;
}

/* Blit one cached page horizontally at offset_x over the visible screen. */
static void page_cache_blit(const uint16_t *src, uint16_t *fb, size_t stride,
                            int32_t offset_x)
{
    if (src == NULL || fb == NULL || stride < (size_t)GAME_WIDTH) {
        return;
    }
    const int32_t width = (int32_t)GAME_WIDTH;
    int32_t dst_x0 = offset_x > 0 ? offset_x : 0;
    int32_t dst_x1 = offset_x + width;
    if (dst_x1 > width) {
        dst_x1 = width;
    }
    if (dst_x0 >= dst_x1) {
        return;
    }
    const size_t src_x0 = (size_t)(dst_x0 - offset_x);
    const size_t dst_x = (size_t)dst_x0;
    const size_t pixels = (size_t)(dst_x1 - dst_x0);
    const size_t row = (size_t)GAME_WIDTH;
    if (dst_x == 0u && pixels == row && stride == row) {
        memcpy(fb, src, row * (size_t)GAME_HEIGHT * sizeof(uint16_t));
        return;
    }
    const size_t bytes = pixels * sizeof(uint16_t);
    for (size_t y = 0; y < (size_t)GAME_HEIGHT; ++y) {
        memcpy(fb + y * stride + dst_x, src + y * row + src_x0, bytes);
    }
}

/* Compose two horizontally offset cached pages in a single pass over the
 * destination rows. Handles 0 / positive / negative / fully off-screen
 * offsets; when only one page is visible it falls back to the single blit
 * (which has a full-width contiguous fast path). */
static void page_cache_blit_pair(const uint16_t *first, int32_t first_offset,
                                 const uint16_t *second, int32_t second_offset,
                                 uint16_t *fb, size_t stride)
{
    if (fb == NULL || stride < (size_t)GAME_WIDTH) {
        return;
    }
    const int32_t width = (int32_t)GAME_WIDTH;
    int32_t a_x0 = first_offset > 0 ? first_offset : 0;
    int32_t a_x1 = first_offset + width;
    if (a_x1 > width) {
        a_x1 = width;
    }
    int32_t b_x0 = second_offset > 0 ? second_offset : 0;
    int32_t b_x1 = second_offset + width;
    if (b_x1 > width) {
        b_x1 = width;
    }
    const bool has_a = first != NULL && a_x0 < a_x1;
    const bool has_b = second != NULL && b_x0 < b_x1;
    if (!has_b) {
        page_cache_blit(first, fb, stride, first_offset);
        return;
    }
    if (!has_a) {
        page_cache_blit(second, fb, stride, second_offset);
        return;
    }
    const size_t row = (size_t)GAME_WIDTH;
    const size_t a_src = (size_t)(a_x0 - first_offset);
    const size_t b_src = (size_t)(b_x0 - second_offset);
    const size_t a_dst = (size_t)a_x0;
    const size_t b_dst = (size_t)b_x0;
    const size_t a_bytes = (size_t)(a_x1 - a_x0) * sizeof(uint16_t);
    const size_t b_bytes = (size_t)(b_x1 - b_x0) * sizeof(uint16_t);
    for (size_t y = 0; y < (size_t)GAME_HEIGHT; ++y) {
        uint16_t *dst = fb + y * stride;
        memcpy(dst + a_dst, first + y * row + a_src, a_bytes);
        memcpy(dst + b_dst, second + y * row + b_src, b_bytes);
    }
}

/* Render one page (no overlay/fade) into the active framebuffer and snapshot
 * it into its slot cache. Runs before the final presented frame is composed;
 * the caller restores/composes the real frame afterwards. */
static bool page_cache_render_page(host_state_t *state,
                                   const av_game_view_t *view,
                                   const av_ui_state_t *ui_slot, int slot,
                                   uint16_t *fb, size_t stride)
{
    if (page_cache_slot_pixels(state, slot) == NULL || fb == NULL ||
            stride < (size_t)GAME_WIDTH) {
        return false;
    }
    if (ui_slot->screen != AV_UI_MAIN && ui_slot->screen != AV_UI_DETAIL) {
        return false;
    }
    ClearBackground(AV_COL_VOID);
    if (ui_slot->screen == AV_UI_MAIN) {
        av_main_screen_draw_ui_layer_base(ui_slot, view, state->clock_ticks,
                                          false);
    } else {
        av_detail_draw_layer_base(ui_slot, view, state->clock_ticks);
    }
    page_cache_snapshot(state, slot, fb, stride);
    av_page_cache_key_t key;
    page_cache_build_key(ui_slot, view, slot, &key);
    state->page_cache[slot].key = key;
    state->page_cache[slot].valid = true;
    return true;
}

/* Refresh the currently displayed page cache if its content key changed (or
 * unconditionally when requested at touch start / first drag frame). The
 * active page has already been painted into the framebuffer at this point. */
static void page_cache_refresh_active(host_state_t *state,
                                      const av_game_view_t *view,
                                      const uint16_t *fb, size_t stride,
                                      bool force)
{
    if (!page_cache_screen_ok(&state->ui)) {
        return;
    }
    /* Never bake an intermediate arc-sweep frame into the static cache; the
     * post-sweep final frame refreshes it with the exact target value. */
    if (state->ui.screen == AV_UI_MAIN &&
        av_main_screen_animating_at(state->clock_ticks)) {
        return;
    }
    const int slot = page_cache_slot_for_ui(&state->ui);
    if (slot < 0) {
        return;
    }
    av_page_cache_key_t key;
    page_cache_build_key(&state->ui, view, slot, &key);
    av_page_cache_entry_t *entry = &state->page_cache[slot];
    if (!force && entry->valid &&
            memcmp(&entry->key, &key, sizeof(key)) == 0) {
        return;
    }
    if (page_cache_slot_pixels(state, slot) == NULL || fb == NULL ||
            stride < (size_t)GAME_WIDTH) {
        return;
    }
    page_cache_snapshot(state, slot, fb, stride);
    entry->key = key;
    entry->valid = true;
}

/* Try to refresh one adjacent page cache during an idle normal frame, then
 * restore the active page so the presented frame stays unchanged. The
 * semantic key comparison ignores per-second countdown/age counters: those
 * are refreshed on demand when a gesture starts (see page_cache_ensure_for_drag)
 * instead of re-rendering both neighbours every idle second. */
static bool page_cache_prewarm_dir(host_state_t *state,
                                   const av_game_view_t *view, int dir,
                                   uint16_t *fb, size_t stride)
{
    av_ui_state_t cur_ui;
    av_ui_state_t next_ui;
    if (!swipe_pair_ui(state, dir, &cur_ui, &next_ui)) {
        return false;
    }
    const int cur_slot = page_cache_slot_for_ui(&cur_ui);
    const int next_slot = page_cache_slot_for_ui(&next_ui);
    if (cur_slot < 0 || next_slot < 0 || next_slot == cur_slot) {
        return false;
    }
    av_page_cache_key_t key;
    page_cache_build_key(&next_ui, view, next_slot, &key);
    av_page_cache_entry_t *entry = &state->page_cache[next_slot];
    if (entry->valid &&
            page_cache_key_semantic_equal(&entry->key, &key)) {
        return false;
    }
    if (!page_cache_render_page(state, view, &next_ui, next_slot, fb,
                                stride)) {
        return false;
    }
    page_cache_restore(state, cur_slot, fb, stride);
    return true;
}

static bool page_cache_prewarm(host_state_t *state,
                               const av_game_view_t *view, uint16_t *fb,
                               size_t stride)
{
    if (!page_cache_screen_ok(&state->ui) || state->pointer_down ||
            state->swipe_settling || state->fade_ticks > 0u) {
        return false;
    }
    const int cur_slot = page_cache_slot_for_ui(&state->ui);
    if (cur_slot < 0 || !state->page_cache[cur_slot].valid) {
        return false;
    }
    const int dir = (state->page_cache_cursor & 1u) != 0u ? -1 : 1;
    state->page_cache_cursor++;
    if (page_cache_prewarm_dir(state, view, dir, fb, stride)) {
        return true;
    }
    return page_cache_prewarm_dir(state, view, -dir, fb, stride);
}

/* Ensure one cached page matches the current view. Semantic equality ignores
 * per-second countdown/age counters so a swipe never pays a vector re-render
 * just because a second ticked while idle; data/state changes still rebuild
 * immediately. The normal post-settle frame repaints fresh live values. */
static bool page_cache_ensure_for_drag(host_state_t *state,
                                       const av_game_view_t *view,
                                       const av_ui_state_t *ui_slot, int slot,
                                       uint16_t *fb, size_t stride,
                                       bool *rendered)
{
    av_page_cache_key_t key;
    page_cache_build_key(ui_slot, view, slot, &key);
    av_page_cache_entry_t *entry = &state->page_cache[slot];
    if (entry->valid &&
            page_cache_key_semantic_equal(&entry->key, &key)) {
        return true;
    }
    if (!page_cache_render_page(state, view, ui_slot, slot, fb, stride)) {
        return false;
    }
    *rendered = true;
    return true;
}

/* Compose a two-page swipe frame from the PSRAM page caches. Returns
 * AV_SWIPE_DRAW_FALLBACK when the cache is unavailable so callers fall back
 * to vector layer draws. */
static av_swipe_draw_t draw_swipe_pair_cached(host_state_t *state,
                                              const av_game_view_t *view,
                                              const av_ui_state_t *first_ui,
                                              int32_t first_offset,
                                              const av_ui_state_t *second_ui,
                                              int32_t second_offset)
{
    if (state->page_cache_pixels == NULL) {
        return AV_SWIPE_DRAW_FALLBACK;
    }
    int width = 0;
    int height = 0;
    size_t stride = 0;
    uint16_t *fb = raylib_lite_raylib_get_framebuffer(&width, &height,
                                                      &stride);
    if (fb == NULL || width != GAME_WIDTH || height != GAME_HEIGHT ||
            stride < (size_t)GAME_WIDTH) {
        return AV_SWIPE_DRAW_FALLBACK;
    }
    const int s1 = page_cache_slot_for_ui(first_ui);
    const int s2 = page_cache_slot_for_ui(second_ui);
    if (s1 < 0 || s2 < 0 || s1 == s2) {
        return AV_SWIPE_DRAW_FALLBACK;
    }
    bool rendered = false;
    if (!page_cache_ensure_for_drag(state, view, first_ui, s1, fb, stride,
                                    &rendered)) {
        return AV_SWIPE_DRAW_FALLBACK;
    }
    if (!page_cache_ensure_for_drag(state, view, second_ui, s2, fb, stride,
                                    &rendered)) {
        return AV_SWIPE_DRAW_FALLBACK;
    }
    page_cache_blit_pair(page_cache_slot_pixels(state, s1), first_offset,
                         page_cache_slot_pixels(state, s2), second_offset,
                         fb, stride);
    /* Both pages are static base snapshots; restore their breathing LIVE
     * layers at the matching translated offsets. */
    draw_live_overlay_at(first_ui, view, state->clock_ticks, first_offset,
                         false);
    draw_live_overlay_at(second_ui, view, state->clock_ticks, second_offset,
                         false);
#if defined(ESP_PLATFORM)
    static bool s_cache_blit_logged;
    if (!s_cache_blit_logged) {
        s_cache_blit_logged = true;
        ESP_LOGI(AV_PERF_TAG, "swipe_cache=blit stride=%u",
                 (unsigned)stride);
    }
#endif
    return rendered ? AV_SWIPE_DRAW_SYNCED : AV_SWIPE_DRAW_CACHED;
}

static uint16_t *page_cache_alloc(void)
{
    const size_t bytes = (size_t)AV_PAGE_CACHE_SLOTS *
                         (size_t)GAME_WIDTH * (size_t)GAME_HEIGHT *
                         sizeof(uint16_t);
#if defined(ESP_PLATFORM)
    return (uint16_t *)heap_caps_malloc(bytes,
                                        MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
#else
    return (uint16_t *)malloc(bytes);
#endif
}

static void page_cache_free(uint16_t *pixels)
{
    if (pixels == NULL) {
        return;
    }
#if defined(ESP_PLATFORM)
    heap_caps_free(pixels);
#else
    free(pixels);
#endif
}

static av_swipe_draw_t draw_swipe_pair(host_state_t *state,
                                       const av_game_view_t *view,
                                       const av_ui_state_t *first_ui,
                                       int32_t first_offset,
                                       const av_ui_state_t *second_ui,
                                       int32_t second_offset)
{
    const av_swipe_draw_t cached =
        draw_swipe_pair_cached(state, view, first_ui, first_offset,
                               second_ui, second_offset);
    if (cached != AV_SWIPE_DRAW_FALLBACK) {
        return cached;
    }
    ClearBackground(AV_COL_VOID);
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
    return AV_SWIPE_DRAW_FALLBACK;
}

/* v2.0 direct-manipulation carousel preview. The current page follows the
 * finger; the adjacent page slides in from the natural side. The caller
 * clears the background once; layer entry points do not clear it. */
static av_swipe_draw_t draw_drag_preview(host_state_t *state,
                                         const av_game_view_t *view,
                                         int32_t dx)
{
    const int32_t width = (int32_t)GAME_WIDTH;
    const int32_t dir = dx < 0 ? 1 : -1;
    av_ui_state_t ui_cur;
    av_ui_state_t ui_next;
    if (!swipe_pair_ui(state, dir, &ui_cur, &ui_next)) {
        return AV_SWIPE_DRAW_FALLBACK;
    }
    return draw_swipe_pair(state, view, &ui_cur, dx, &ui_next,
                           dx + dir * width);
}

/* v2.7 distance-adaptive, velocity-aware swipe settle: 4..7 ticks with a
 * cubic Hermite commit or 4-tick smoothstep bounce. Integer math keeps host
 * replays deterministic. */
static int32_t swipe_settle_offset(const host_state_t *state)
{
    if (!state->swipe_settling) {
        return 0;
    }
    const uint32_t steps = state->swipe_settle_steps > 0u
                               ? (uint32_t)state->swipe_settle_steps
                               : 4u;
    if (state->swipe_settle_elapsed >= steps) {
        return state->swipe_settle_to;
    }
    const uint32_t progress = av_motion_swipe_progress_q16(
        state->swipe_settle_elapsed, steps,
        (uint32_t)state->swipe_settle_m0_q8,
        state->swipe_settle_commit ? 1 : 0);
    const int32_t delta = state->swipe_settle_to - state->swipe_settle_from;
    return state->swipe_settle_from +
           (int32_t)(((int64_t)delta * (int64_t)progress) / 65536);
}

static av_swipe_draw_t draw_swipe_settle(host_state_t *state,
                                         const av_game_view_t *view)
{
    const int32_t width = (int32_t)GAME_WIDTH;
    const int32_t offset = swipe_settle_offset(state);
    const int32_t dir = (int32_t)state->swipe_settle_dir;
    if (state->swipe_settle_commit) {
        /* state->ui is already the new page; prev_ui slides out behind it. */
        return draw_swipe_pair(state, view, &state->swipe_settle_prev_ui,
                               offset, &state->ui, offset + dir * width);
    }
    av_ui_state_t ui_cur;
    av_ui_state_t ui_next;
    if (!swipe_pair_ui(state, dir, &ui_cur, &ui_next)) {
        return AV_SWIPE_DRAW_FALLBACK;
    }
    return draw_swipe_pair(state, view, &ui_cur, offset,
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
                runtime_power_wake(state);
            }
        } else {
            state->face_up_active = false;
            state->face_up_since_tick = 0;
        }
        return;
    }

    state->face_up_active = false;
    state->face_up_since_tick = 0;

    if (!state->ui.face_dnd) {
        face_down_reset(state);
        return;
    }

    if (z <= AV_IMU_FACE_DOWN_Z) {
        if (!state->face_down_active) {
            state->face_down_active = true;
            state->face_down_since_tick = state->clock_ticks;
        } else if ((state->clock_ticks - state->face_down_since_tick) >=
                   (uint32_t)FACE_DOWN_TICKS) {
            /* v2.6: face-down wins over any state (manual preview included)
             * and latches SLEEP so only face-up or touch wake resumes. */
            state->face_sleep_latched = true;
            power_transition(state, state->ui.power, AV_POWER_SLEEP, false);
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
    av_audio_init();
    av_agent_init();
    av_hw_init();
    reset_session_state(state);
    av_prefs_load(&state->ui);
    state->applied_brightness = state->ui.brightness;
    (void)av_hw_brightness_set((uint8_t)state->applied_brightness);
    apply_default_lens(state);
    sync_agent_selected(state);
    av_remote_publish(&state->ui);
    transition_sync(state);
    state->fade_ticks = 0;
    InitWindow(GAME_WIDTH, GAME_HEIGHT, GAME_NAME);
    SetTargetFPS(GAME_TICK_HZ);
    state->page_cache_pixels = page_cache_alloc();
#if defined(ESP_PLATFORM)
    ESP_LOGI(AV_PERF_TAG, "swipe_cache=%s bytes=%u",
             state->page_cache_pixels != NULL ? "ready" : "unavailable",
             (unsigned)((size_t)AV_PAGE_CACHE_SLOTS * (size_t)GAME_WIDTH *
                        (size_t)GAME_HEIGHT * sizeof(uint16_t)));
#endif
    /* v2.6: boot wake sequence starts at tick 0; the Engine's first render()
     * right after initialize() is p=0. No init work moved into boot. */
    state->boot_active = true;
    state->boot_start_tick = state->clock_ticks;
    state->boot_fade_left = 0;
    state->boot_fade_total = 0;
    state->boot_fade_max = 0;
    state->wake_fade_left = 0;
    state->wake_fade_total = 0;
    state->wake_fade_max = 0;
    state->pointer_swallowed = false;
    state->last_input_tick = state->clock_ticks;
#if defined(ESP_PLATFORM)
    ESP_LOGI("av_boot", "start tick=%lu mode=%s",
             (unsigned long)state->clock_ticks,
             state->ui.reduce_motion ? "reduce_motion" : "normal");
#endif
    return 0;
}

static void shutdown(void *value)
{
    host_state_t *state = value;
    if (!state) {
        return;
    }
    page_cache_free(state->page_cache_pixels);
    state->page_cache_pixels = NULL;
    av_agent_shutdown();
    av_audio_shutdown();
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
    if (event->type == RAYLIB_LITE_GAME_INPUT_POINTER && event->track_id == 0) {
        state->render_dirty = true;
        int32_t x = clamp_coord(event->x, GAME_WIDTH);
        int32_t y = clamp_coord(event->y, GAME_HEIGHT);
        bool pressed = event->pressed;
        /* Swallowed press+release: boot skip or automatic-standby wake must
         * never become a MAIN tap/swipe/long-press. */
        if (state->pointer_swallowed) {
            if (!pressed) {
                state->pointer_swallowed = false;
            }
            return;
        }
        if (state->boot_active && state->ui.power != AV_POWER_ACTIVE) {
            boot_finish(state, 0, 0, "cancel");
        }
        if (state->boot_active) {
            if (pressed) {
                boot_finish(state, (uint8_t)BOOT_SKIP_FADE_TICKS,
                            (uint8_t)BOOT_SKIP_FADE_ALPHA, "skip_touch");
                state->pointer_swallowed = true;
                state->last_input_tick = state->clock_ticks;
            }
            return;
        }
        if (pressed && state->ui.power == AV_POWER_SLEEP) {
            /* SLEEP (auto, face-down or manual preview) wakes on the press
             * itself and swallows the whole gesture. AOD/DIM manual preview
             * keeps its power-row release semantics. */
            runtime_power_wake(state);
            state->face_sleep_latched = false;
            face_tracking_clear(state);
            state->last_input_tick = state->clock_ticks;
            state->pointer_swallowed = true;
            return;
        }
        if (pressed && state->ui.power != AV_POWER_ACTIVE &&
            state->standby_auto) {
            /* Auto AOD/DIM standby: any touch wakes and is consumed; the wake
             * frame restores the previous page without a tap or swipe. */
            runtime_power_wake(state);
            state->face_sleep_latched = false;
            face_tracking_clear(state);
            state->last_input_tick = state->clock_ticks;
            state->pointer_swallowed = true;
            return;
        }
        app_game_set_pointer(state->game, x, y, pressed);
        if (pressed) {
            if (!state->pointer_down) {
                gesture_begin(state, x, y);
                state->last_input_tick = state->clock_ticks;
                /* A face-down induced sleep wakes on any pointer press and
                 * swallows the gesture so it cannot leak to the active UI. */
                if (state->face_sleep_latched) {
                    state->face_sleep_latched = false;
                    face_tracking_clear(state);
                    runtime_power_wake(state);
                    state->gesture_fired = true;
                } else if (state->ui.power != AV_POWER_ACTIVE) {
                    /* Manual power preview: any pointer press wakes to ACTIVE
                     * and is swallowed, except on the SYSTEM power-mode row
                     * where release handling allows cycling previews/waking. */
                    bool power_row = state->ui.screen == AV_UI_SUBPAGE &&
                                     state->ui.subpage == AV_SUB_SYSTEM &&
                                     state->ui.sub_row == 2;
                    if (!power_row) {
                        runtime_power_wake(state);
                        face_down_reset(state);
                        state->gesture_fired = true;
                    }
                }
            } else {
                gesture_observe(state, x, y);
                int32_t preview_dx = 0;
                if (horizontal_drag_preview(state, &preview_dx)) {
                    state->preview_started = true;
                }
            }
        } else if (state->pointer_down) {
            gesture_finish(state, x, y);
        }
    } else if (event->type == RAYLIB_LITE_GAME_INPUT_IMU) {
        /* Native board input posts IMU samples every 20 ms; only wake/sleep
         * power changes alter pixels. Do not mark every sample dirty or the
         * idle 10 Hz redraw budget is defeated on device. */
        const av_ui_power_t before_power = state->ui.power;
        const bool before_latched = state->face_sleep_latched;
        imu_handle(state, event->value_z);
        if (state->ui.power != before_power ||
                state->face_sleep_latched != before_latched) {
            state->render_dirty = true;
        }
    } else if (event->type == RAYLIB_LITE_GAME_INPUT_CONTROL) {
        state->render_dirty = true;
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
        state->render_dirty = true;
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
    if (av_main_screen_anim_finish_if_due(state->clock_ticks) &&
        state->ui.screen == AV_UI_MAIN) {
        state->render_dirty = true;
    }
    if (state->swipe_settling) {
        state->swipe_settle_elapsed++;
        state->render_dirty = true;
        const uint32_t steps = state->swipe_settle_steps > 0u
                                   ? (uint32_t)state->swipe_settle_steps
                                   : 4u;
        if (state->swipe_settle_elapsed >= steps) {
            state->swipe_settling = false;
            state->swipe_settle_commit = false;
        }
    }
    av_live_service(state->clock_ticks);
    app_game_update(state->game);
    av_hw_tick(state->clock_ticks);

    /* Remote configuration/control (RPC staged -> main-loop apply). */
    const av_ui_state_t before_remote = state->ui;
    const uint32_t remote_bits = av_remote_tick(&state->ui);
    if (remote_bits != 0u) {
        state->render_dirty = true;
    }
    if (remote_bits & AV_REMOTE_TICK_CONFIG_CHANGED) {
        clamp_lens_if_unavailable(state);
        av_prefs_save(&state->ui);
        const bool haptics_changed =
            before_remote.haptics_on != state->ui.haptics_on ||
            before_remote.haptics_strength != state->ui.haptics_strength;
        const bool sound_changed =
            before_remote.sound_on != state->ui.sound_on ||
            before_remote.sound_volume != state->ui.sound_volume ||
            before_remote.sound_tone != state->ui.sound_tone ||
            before_remote.adaptive_chime != state->ui.adaptive_chime;
        if (!state->boot_active && state->ui.power == AV_POWER_ACTIVE) {
            if (haptics_changed) {
                haptic_preview_selected(state);
            }
            if (sound_changed) {
                sound_play_feedback(state);
            }
        }
    }
    if (remote_bits & AV_REMOTE_TICK_ACTION_APPLIED) {
        clamp_lens_if_unavailable(state);
        state->face_sleep_latched = false;
        face_tracking_clear(state);
        runtime_power_wake(state);
        state->last_input_tick = state->clock_ticks;
    }

    /* v2.6 ZERO SWEEP timing: natural handoff at 30 ticks (12 reduce_motion).
     * Boot frames stay at full 30 Hz; NVS live snapshot loads at tick 1. */
    if (state->boot_active) {
        const uint32_t elapsed = state->clock_ticks - state->boot_start_tick;
        if (state->ui.power != AV_POWER_ACTIVE) {
            boot_finish(state, 0, 0, "cancel");
        } else if (elapsed >=
                   av_boot_duration_ticks(state->ui.reduce_motion)) {
            boot_finish(state, (uint8_t)AV_BOOT_FADE_TICKS,
                        (uint8_t)AV_BOOT_FADE_ALPHA, "handoff");
        } else {
            state->render_dirty = true;
        }
    }
    if (state->boot_active) {
        state->last_input_tick = state->clock_ticks;
    }

    /* v1.0 voice/AI-key events: TAP toggles/enters AGENTS and cycles selection
     * there; record events are owned by av_voice's overlay. v2.6: during boot
     * or standby the AI key only skips/wakes and is consumed (wake-only means
     * a long hold never starts recording there). */
    av_voice_set_button_wake_only(state->boot_active ||
                                  state->ui.power != AV_POWER_ACTIVE);
    av_voice_event_t voice_event = av_voice_tick();
    state->last_voice_event = voice_event;
    if (voice_event != AV_VOICE_EVT_NONE) {
        state->render_dirty = true;
        state->last_input_tick = state->clock_ticks;
        if (state->boot_active) {
            if (voice_event == AV_VOICE_EVT_TAP) {
                boot_finish(state, (uint8_t)BOOT_SKIP_FADE_TICKS,
                            (uint8_t)BOOT_SKIP_FADE_ALPHA, "skip_ai");
                voice_event = AV_VOICE_EVT_NONE; /* swallow skip TAP */
            } else {
                boot_finish(state, 0, 0, "cancel");
            }
        } else if (state->ui.power != AV_POWER_ACTIVE &&
                   voice_event == AV_VOICE_EVT_TAP) {
            runtime_power_wake(state);
            state->last_input_tick = state->clock_ticks;
            voice_event = AV_VOICE_EVT_NONE; /* wake only, consume TAP */
        }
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
    if (av_voice_recording() || av_voice_clip_ready()) {
        if (state->boot_active) {
            boot_finish(state, 0, 0, "cancel");
        }
        av_audio_stop();
    } else {
        av_audio_tick(state->clock_ticks);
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

    /* v2.6 NIGHT DIAL automatic idle:
     * 60 s idle -> FULL (or SLEEP when data is not honestly usable);
     * +240 s -> LITE when aod_enabled, else SLEEP. Manual previews never
     * auto-change. Real playback/gestures pause the countdown. */
    const bool busy = state->pointer_down || state->swipe_settling ||
                      av_voice_recording() || av_voice_clip_ready();
    if (!state->boot_active && busy) {
        state->last_input_tick = state->clock_ticks;
    }
    if (!state->boot_active &&
        (state->ui.power == AV_POWER_ACTIVE || state->standby_auto)) {
        const uint32_t idle_ticks = state->clock_ticks - state->last_input_tick;
        const bool usable = standby_data_usable_now(state);
        const int target = av_standby_auto_target(
            (int)state->ui.power, state->standby_auto, state->ui.aod_enabled,
            usable, state->boot_active, busy, idle_ticks);
        if (target != (int)state->ui.power) {
            power_transition(state, state->ui.power, (av_ui_power_t)target,
                             true);
        }
    }

    /* v2.6 effective CO5300 0x51 brightness = f(power, night, user). Every
     * write drains the async presenter first (flush 250 ms) and retries after
     * 30 ticks on failure; temporary standby dimming never writes prefs. */
    if (!state->boot_active &&
        state->clock_ticks >= state->brightness_retry_tick) {
        av_game_view_t bright_view;
        if (!av_live_get_last_view(&bright_view, state->clock_ticks)) {
            bright_view = av_game_view(state->game);
        }
        const int target =
            av_power_brightness_target(&state->ui, &bright_view);
        if (target != state->applied_brightness) {
            if (raylib_lite_raylib_port_flush(250u) == RAYLIB_LITE_OK) {
                state->applied_brightness = target;
                (void)av_hw_brightness_set((uint8_t)target);
            } else {
                state->brightness_retry_tick = state->clock_ticks + 30u;
            }
        }
    }

    /* Long press fires once at the threshold while the finger stays inside the
     * tap slop and no drag preview has started; gesture_fired blocks the
     * release handler afterwards. */
    if (state->pointer_down && !state->gesture_fired && !state->moved_far &&
        !state->preview_started &&
        state->ui.power == AV_POWER_ACTIVE && !state->boot_active &&
        state->clock_ticks - state->press_tick >= LONG_PRESS_TICKS) {
        state->gesture_fired = true;
        state->render_dirty = true;
        handle_long_press(state);
        haptic_long_press(state);
    }
}

static int render(void *value)
{
    host_state_t *state = value;
    if (!state || !state->game) {
        return -1;
    }
    /* v2.6: defensive boot completion/cancel if update did not run first. */
    if (state->boot_active &&
        (state->ui.power != AV_POWER_ACTIVE || av_voice_recording() ||
         av_voice_clip_ready())) {
        boot_finish(state, 0, 0, "cancel");
    }
    if (state->boot_active) {
        const uint32_t elapsed = state->clock_ticks - state->boot_start_tick;
        if (elapsed >= av_boot_duration_ticks(state->ui.reduce_motion)) {
            boot_finish(state, (uint8_t)AV_BOOT_FADE_TICKS,
                        (uint8_t)AV_BOOT_FADE_ALPHA, "handoff");
        }
    }
    /* v2.6 ZERO SWEEP boot frames: 30 Hz, no view data, no cache, no voice
     * overlay, no transition veil; p=0 is the Engine's first render. */
    if (state->boot_active) {
#if defined(ESP_PLATFORM)
        const int64_t boot_perf_t0 = esp_timer_get_time();
#endif
        BeginDrawing();
        if (!raylib_lite_raylib_frame_available()) {
            EndDrawing();
            return 0;
        }
        av_boot_draw(&state->ui,
                     state->clock_ticks - state->boot_start_tick);
        EndDrawing();
#if defined(ESP_PLATFORM)
        uint32_t boot_us = 0u;
        const int64_t boot_elapsed = esp_timer_get_time() - boot_perf_t0;
        if (boot_elapsed > 0) {
            boot_us = (uint32_t)boot_elapsed;
        }
        state->perf_boot_frames++;
        state->perf_boot_sum_us += boot_us;
        if (boot_us > state->perf_boot_max_us) {
            state->perf_boot_max_us = boot_us;
        }
#endif
        state->render_dirty = false;
        return 0;
    }
    /* v2.6 NIGHT DIAL standby: submit only on entry/state/minute/shift/event
     * changes; SLEEP presents one black frame then zero frames. No voice
     * overlay, no fade and no page-cache traffic while power != ACTIVE. */
    if (state->ui.power != AV_POWER_ACTIVE) {
        /* SLEEP is a one-black-frame state; after that present nothing,
         * regardless of incoming data or clock ticks. */
        if (state->ui.power == AV_POWER_SLEEP &&
            state->standby_frame_valid &&
            state->standby_frame_power == AV_POWER_SLEEP) {
            return 0;
        }
        av_game_view_t standby_view;
        resolve_view(state, &standby_view);
        uint32_t imm_key = 0u;
        uint32_t val_key = 0u;
        av_power_frame_keys(&state->ui, &standby_view, state->clock_ticks,
                            &imm_key, &val_key);
        bool draw = !state->standby_frame_valid ||
                    state->standby_frame_power != state->ui.power;
        if (!draw && state->ui.power != AV_POWER_SLEEP) {
            if (imm_key != state->standby_imm_key) {
                draw = true;
            } else if (val_key != state->standby_val_key &&
                       (uint32_t)(state->clock_ticks -
                                  state->standby_frame_tick) >=
                           (uint32_t)STANDBY_VALUE_HOLD_TICKS) {
                draw = true;
            }
        }
        if (!draw) {
            return 0;
        }
#if defined(ESP_PLATFORM)
        const int64_t standby_perf_t0 = esp_timer_get_time();
#endif
        BeginDrawing();
        if (!raylib_lite_raylib_frame_available()) {
            EndDrawing();
            return 0;
        }
        av_power_draw(&state->ui, &standby_view, state->clock_ticks);
        EndDrawing();
#if defined(ESP_PLATFORM)
        uint32_t standby_us = 0u;
        const int64_t standby_elapsed =
            esp_timer_get_time() - standby_perf_t0;
        if (standby_elapsed > 0) {
            standby_us = (uint32_t)standby_elapsed;
        }
        state->perf_standby_frames++;
        state->perf_standby_sum_us += standby_us;
        if (standby_us > state->perf_standby_max_us) {
            state->perf_standby_max_us = standby_us;
        }
        ESP_LOGI("av_standby", "frame mode=%s tick=%lu us=%u",
                 power_log_name(state->ui.power),
                 (unsigned long)state->clock_ticks, (unsigned)standby_us);
#endif
        state->standby_imm_key = imm_key;
        state->standby_val_key = val_key;
        state->standby_frame_tick = state->clock_ticks;
        state->standby_frame_valid = true;
        state->standby_frame_power = state->ui.power;
        state->render_dirty = false;
        return 0;
    }

    /* ACTIVE: invalidate the standby gate so the next standby entry draws. */
    state->standby_frame_valid = false;

    /* v2.0 frame budget: full 30 Hz redraws while touching/dragging, fading,
     * or recording/uploading voice. Idle screens (clock dot and subtle glow
     * only) redraw at 10 Hz and normally just blit the active page cache; the
     * arc sweep stays on the 10 Hz budget instead of forcing 30 Hz vector
     * storms on device. Events mark render_dirty. */
    /* v2.5 motion polish: the 8-tick (~267 ms) main arc sweep is the only
     * vector animation allowed to run at 30 Hz; idle frames stay at 10 Hz
     * and cached page blits remain untouched the rest of the time. */
    const bool full_rate = state->render_dirty || state->pointer_down ||
                           state->swipe_settling || state->fade_ticks > 0u ||
                           state->boot_fade_left > 0u ||
                           state->wake_fade_left > 0u ||
                           av_voice_recording() || av_voice_clip_ready() ||
                           (state->ui.screen == AV_UI_MAIN &&
                            av_main_screen_animating_at(state->clock_ticks));
    if (!full_rate &&
        (state->clock_ticks % (uint32_t)IDLE_RENDER_DIV) != 0u) {
        return 0;
    }
#if defined(ESP_PLATFORM)
    const bool gesture_frame = state->pointer_down || state->swipe_settling;
    /* Close out the previous gesture before the next normal frame renders. */
    if (!gesture_frame && state->perf_gesture_active) {
        perf_log_gesture(state);
        state->perf_gesture_active = false;
    }
    const int64_t perf_t0 = esp_timer_get_time();
#endif
    BeginDrawing();
    if (!raylib_lite_raylib_frame_available()) {
        EndDrawing();
        return 0;
    }
#if defined(ESP_PLATFORM)
    if (gesture_frame && !state->perf_gesture_active) {
        state->perf_gesture_active = true;
        state->perf_gesture_frames = 0;
        state->perf_gesture_cached = 0;
        state->perf_gesture_fallback = 0;
        state->perf_gesture_sum_us = 0;
        state->perf_gesture_max_us = 0;
    }
#endif
    av_game_view_t view;
    resolve_view(state, &view);
    transition_note(state);
    av_swipe_draw_t swipe_draw = AV_SWIPE_DRAW_FALLBACK;
    bool prewarmed = false;
    bool cached_touch_frame = false;
    bool cached_normal_frame = false;
    bool overlay_needed = false;
    bool overlay_follow_anim = false;
    if (state->swipe_settling) {
        /* Cached composition covers the full surface; vector fallback clears. */
        swipe_draw = draw_swipe_settle(state, &view);
    } else {
        int32_t drag_dx = 0;
        if (horizontal_drag_preview(state, &drag_dx)) {
            swipe_draw = draw_drag_preview(state, &view, drag_dx);
        } else {
            if (state->pointer_down && state->page_cache_pixels != NULL &&
                    page_cache_screen_ok(&state->ui)) {
                int fw = 0;
                int fh = 0;
                size_t fstride = 0;
                uint16_t *fb = raylib_lite_raylib_get_framebuffer(
                    &fw, &fh, &fstride);
                if (fb != NULL && fw == GAME_WIDTH && fh == GAME_HEIGHT &&
                        fstride >= (size_t)GAME_WIDTH) {
                    cached_touch_frame = page_cache_blit_active_if_fresh(
                        state, &view, fb, fstride);
                    if (cached_touch_frame) {
                        overlay_needed = true;
                    }
                }
            }
            if (!cached_touch_frame && !state->pointer_down &&
                    state->page_cache_pixels != NULL &&
                    page_cache_screen_ok(&state->ui)) {
                int fw = 0;
                int fh = 0;
                size_t fstride = 0;
                uint16_t *fb = raylib_lite_raylib_get_framebuffer(
                    &fw, &fh, &fstride);
                if (fb != NULL && fw == GAME_WIDTH && fh == GAME_HEIGHT &&
                        fstride >= (size_t)GAME_WIDTH) {
                    cached_normal_frame = page_cache_try_blit_normal(
                        state, &view, fb, fstride);
                    if (cached_normal_frame) {
                        overlay_needed = true;
                        /* One neighbour per idle frame keeps the opposite
                         * page warm; active page is restored before overlay. */
                        prewarmed = page_cache_prewarm(state, &view, fb,
                                                       fstride);
                    }
                }
            }
            if (!cached_touch_frame && !cached_normal_frame) {
                const bool cacheable =
                    state->page_cache_pixels != NULL &&
                    page_cache_screen_ok(&state->ui);
                if (cacheable) {
                    /* v2.7: draw the static base into the framebuffer so the
                     * PSRAM snapshot never bakes the breathing LIVE layer. */
                    ClearBackground(AV_COL_VOID);
                    if (state->ui.screen == AV_UI_MAIN) {
                        av_main_screen_draw_ui_layer_base(
                            &state->ui, &view, state->clock_ticks, true);
                    } else {
                        av_detail_draw_layer_base(&state->ui, &view,
                                                  state->clock_ticks);
                    }
                    overlay_needed = true;
                    overlay_follow_anim = true;
                    int fw = 0;
                    int fh = 0;
                    size_t fstride = 0;
                    uint16_t *fb = raylib_lite_raylib_get_framebuffer(
                        &fw, &fh, &fstride);
                    if (fb != NULL && fw == GAME_WIDTH &&
                            fh == GAME_HEIGHT &&
                            fstride >= (size_t)GAME_WIDTH) {
                        state->page_vector_second =
                            state->clock_ticks / (uint32_t)GAME_TICK_HZ;
                        page_cache_refresh_active(state, &view, fb, fstride,
                                                  state->pointer_down);
                    }
                } else {
                    DrawCurrentScreen(state, &view);
                }
            }
        }
    }
    if (overlay_needed) {
        draw_live_overlay_at(&state->ui, &view, state->clock_ticks, 0,
                             overlay_follow_anim);
    }
    av_voice_draw_ui(&state->ui, state->clock_ticks);
    if (state->fade_ticks > 0) {
        /* v2.7: shared 4-tick transition veil (alpha 100) with the sub-12
         * quantization cutoff so no RGB565 tail frame bounces. */
        const uint32_t fade_elapsed =
            (uint32_t)FADE_TICKS - state->fade_ticks;
        const uint32_t alpha = av_motion_veil_alpha(
            fade_elapsed, (uint32_t)FADE_TICKS, (uint32_t)FADE_ALPHA_MAX);
        if (alpha > 0u) {
            DrawRectangle(0, 0, GAME_WIDTH, GAME_HEIGHT,
                          (Color){ 0, 0, 0, (unsigned char)alpha });
        }
        state->fade_ticks--;
    }
    if (state->boot_fade_left > 0) {
        /* Boot handoff / skip veil; skipped entirely under reduce_motion. */
        const uint32_t total = state->boot_fade_total > 0
                                   ? (uint32_t)state->boot_fade_total
                                   : 1u;
        const uint32_t elapsed_f =
            total > (uint32_t)state->boot_fade_left
                ? total - (uint32_t)state->boot_fade_left
                : 0u;
        const uint32_t alpha = av_motion_veil_alpha(
            elapsed_f, total, (uint32_t)state->boot_fade_max);
        if (alpha > 0u) {
            DrawRectangle(0, 0, GAME_WIDTH, GAME_HEIGHT,
                          (Color){ 0, 0, 0, (unsigned char)alpha });
        }
        state->boot_fade_left--;
    }
    if (state->wake_fade_left > 0) {
        const uint32_t total = state->wake_fade_total > 0
                                   ? (uint32_t)state->wake_fade_total
                                   : 1u;
        const uint32_t elapsed_f =
            total > (uint32_t)state->wake_fade_left
                ? total - (uint32_t)state->wake_fade_left
                : 0u;
        const uint32_t alpha = av_motion_veil_alpha(
            elapsed_f, total, (uint32_t)state->wake_fade_max);
        if (alpha > 0u) {
            DrawRectangle(0, 0, GAME_WIDTH, GAME_HEIGHT,
                          (Color){ 0, 0, 0, (unsigned char)alpha });
        }
        state->wake_fade_left--;
    }
    EndDrawing();
#if defined(ESP_PLATFORM)
    uint32_t perf_us = 0u;
    const int64_t perf_elapsed = esp_timer_get_time() - perf_t0;
    if (perf_elapsed > 0) {
        perf_us = (uint32_t)perf_elapsed;
    }
    const bool pure_cached = cached_touch_frame || cached_normal_frame ||
                             swipe_draw == AV_SWIPE_DRAW_CACHED;
    perf_note_frame(state, gesture_frame, pure_cached, prewarmed, perf_us);
#else
    (void)swipe_draw;
    (void)prewarmed;
    (void)cached_touch_frame;
#endif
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
    const host_state_t *hs = (const host_state_t *)value;
    const app_game_snapshot_t state = app_game_read(hs->game);
    int size = snprintf(output, capacity,
                        "{\"phase\":\"%s\",\"tick\":%lu,\"pointer_x\":%ld,\"pointer_y\":%ld,"
                        "\"pointer_down\":%s,\"boot\":%s,\"power\":%d,\"screen\":%d,"
                        "\"standby_auto\":%s,\"brightness\":%d,\"state_hash\":\"%08lx\"}",
                        state.paused ? "paused" : "running", (unsigned long)state.tick,
                        (long)state.pointer_x, (long)state.pointer_y,
                        state.pointer_down ? "true" : "false",
                        hs->boot_active ? "true" : "false",
                        (int)hs->ui.power, (int)hs->ui.screen,
                        hs->standby_auto ? "true" : "false",
                        (int)hs->applied_brightness,
                        (unsigned long)state_hash(value));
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
