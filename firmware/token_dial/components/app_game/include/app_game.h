// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/** Opaque model owned by one loop; no concurrent or ISR access.
 * Lifecycle and timing contracts: ../README.md. */
typedef struct app_game *app_game_handle_t;

typedef enum {
    APP_GAME_OK = 0,
    APP_GAME_INVALID_ARGUMENT,
    APP_GAME_NO_MEMORY,
} app_game_err_t;

typedef struct {
    uint16_t width;    /**< Viewport width in pixels, 1..65535. */
    uint16_t height;   /**< Viewport height in pixels, 1..65535. */
} app_game_config_t;

typedef struct {
    uint32_t tick;       /**< Update count, wraps modulo 2^32; not milliseconds. */
    int32_t pointer_x;   /**< Pixels from left edge, 0..width-1. */
    int32_t pointer_y;   /**< Pixels from top edge, 0..height-1. */
    bool pointer_down;
    bool paused;
} app_game_snapshot_t;

/** Provider presets in swipe order. */
typedef enum {
    AV_PROVIDER_CLAUDE = 0, AV_PROVIDER_CODEX = 1, AV_PROVIDER_OPENCODE = 2, AV_PROVIDER_COUNT = 3
} av_provider_t;

/** Demo phases; UNPAIRED and DEMO are outside the touch cycle. */
typedef enum {
    AV_PHASE_NORMAL = 0, AV_PHASE_PACE, AV_PHASE_WARN80, AV_PHASE_CRIT95, AV_PHASE_OVER,
    AV_PHASE_STALE, AV_PHASE_OFFLINE, AV_PHASE_UNPAIRED, AV_PHASE_DEMO, AV_PHASE_COUNT
} av_phase_t;

/** Render-ready snapshot of the fixed demo sample table. */
typedef struct {
    av_provider_t provider;
    av_phase_t phase;
    bool demo;                 /* always true in this firmware milestone */
    int hero_left_pct;         /* 0..100; -1 = show -- (unpaired) */
    int week_left_pct;         /* 0..100 */
    int eta_minutes;           /* >=0, or -1 = show -- */
    int overage_pct;           /* >=0 when over (e.g. 4 for OVER +4%) */
    int reset_seconds;         /* 5H reset countdown, >=0 */
    int age_minutes;           /* stale/offline age; 0 otherwise */
    int age_seconds;           /* live snapshot freshness age in seconds; 0 in demo */
    int battery_soc;           /* 0..100 */
    bool on_battery;           /* false; USB powered */
    bool charging;             /* false */
    char reset_clock[8];       /* "22:40" / "23:31" / "20:44" etc (ASCII, null-terminated) */
    char week_reset_clock[16]; /* "MON 00:00" (ASCII) */
    int week_reset_seconds;    /* weekly (WK) reset countdown seconds, >= 0; 0 = unknown */
    int extra_left_pct;        /* 30D/extra remaining 0..100; -1 = unavailable */
    int extra_reset_seconds;   /* 30D/extra reset countdown seconds, >= 0; 0 = unknown */
    int observed_second_of_day; /* 0..86399 local time-of-day from AVL1 meta, -1 unavailable; DEMO=20:25:52(73552) */
    int burn_pp_per_h_x10;     /* signed tenths of used-pp per hour; 0 = unknown */
    bool burn_reliable;        /* true after >=2 valid sample deltas (LIVE) or in DEMO sample */
    int eta_estimate_minutes;  /* >=0 estimated from burn & hero remaining; -1 unknown; DEMO=23 */
    int16_t burn_history_x10[8]; /* recent burn samples for sparkline */
    uint8_t burn_history_count; /* 0..8 */
} av_game_view_t;

/** Copy config and create a caller-owned model; arguments must be non-NULL.
 * Width/height must be positive; clears *out_handle on failure.
 * Returns APP_GAME_OK, APP_GAME_INVALID_ARGUMENT or APP_GAME_NO_MEMORY. */
app_game_err_t app_game_create(const app_game_config_t *config, app_game_handle_t *out_handle);

/** Free the model and clear the handle; borrowed copies become invalid.
 * NULL pointer/handle is a no-op. */
void app_game_destroy(app_game_handle_t *handle);

/** Reset input, tick, pause state, provider and phase to defaults; keep viewport.
 * Defaults are CLAUDE CODE / NORMAL / demo=true. NULL is a no-op. */
void app_game_reset(app_game_handle_t handle);
/** Change pause state. NULL is a no-op. Pausing stops ticks, not input recording. */
void app_game_set_paused(app_game_handle_t handle, bool paused);
/** Set pointer coordinates in pixels (clamped to viewport) and button state.
 * NULL handle is a no-op. */
void app_game_set_pointer(app_game_handle_t handle, int32_t x, int32_t y, bool pressed);
/** Advance one fixed tick unless paused; the caller supplies cadence (default 30 Hz).
 * NULL handle is a no-op; no rendering or hardware access. */
void app_game_update(app_game_handle_t handle);
/** Return a value snapshot on the owning loop; NULL returns all zeros. */
app_game_snapshot_t app_game_read(app_game_handle_t handle);

/** Cycle demo phase: NORMAL -> PACE -> WARN80 -> CRIT95 -> OVER -> STALE -> OFFLINE -> NORMAL.
 * UNPAIRED/DEMO are excluded; NULL handle is a no-op. */
void av_game_next_phase(app_game_handle_t game);
/** Cycle provider: dir > 0 next, dir < 0 previous, dir == 0 ignored; wraps 3 presets.
 * NULL handle is a no-op. */
void av_game_next_provider(app_game_handle_t game, int dir);
/** Current view snapshot; NULL returns safe unpaired defaults
 * (CLAUDE, UNPAIRED, demo=true, hero=-1, eta=-1). */
av_game_view_t av_game_view(app_game_handle_t game);
/** ASCII provider labels; never NULL: "CLAUDE CODE", "CODEX", "OPENCODE".
 * Invalid values return "CLAUDE CODE". */
const char *av_source_label(av_provider_t provider);
/** Short ASCII phase chip; never NULL. Invalid values return "CRUISE". */
const char *av_phase_chip(av_phase_t phase);

#ifdef __cplusplus
}
#endif
