// SPDX-License-Identifier: Apache-2.0
#include <stdlib.h>
#include <string.h>
#include "include/app_game.h"

/*
 * Fixed demo sample table (3 providers x 9 phases). Reset countdowns and
 * clocks share the prototype baseline 20:25:52 local; every countdown's
 * seconds field ends at :08 so reset_clock lands exactly on :00 (02:14:08 ->
 * 22:40, etc).
 *
 * CLAUDE CODE (WK 41% left, MON 00:00):
 *   NORMAL  L64 eta23 r 8048  -> 22:40    PACE   L52 eta40 r11408 -> 23:36
 *   WARN80  L20 eta28 r 8048  -> 22:40    CRIT95 L 5 eta 7 r 1088 -> 20:44
 *   OVER    L 0 eta-- o+4% r 8048 -> 22:40
 *   STALE   L64 eta23 age32 r 8048 -> 22:40
 *   OFFLINE L64 eta23 age 5 r 8048 -> 22:40
 * CODEX (WK 67% left, MON 00:00):
 *   NORMAL  L78 eta35 r11528  -> 23:38    PACE   L59 eta45 r13208 -> 00:06
 *   WARN80  L18 eta30 r 7508  -> 22:31    CRIT95 L 4 eta10 r 1328 -> 20:48
 *   OVER    L 0 eta-- o+1% r  908 -> 20:41
 *   STALE   L78 eta35 age32 r11528 -> 23:38
 *   OFFLINE L78 eta35 age 5 r11528 -> 23:38
 * OPENCODE (WK 70% left, MON 00:00):
 *   NORMAL  L62 eta41 r11108  -> 23:31    PACE   L45 eta33 r 9608 -> 23:06
 *   WARN80  L16 eta22 r11108  -> 23:31    CRIT95 L 4 eta 6 r  848 -> 20:40
 *   OVER    L 0 eta-- o+2% r11108 -> 23:31
 *   STALE   L62 eta41 age32 r11108 -> 23:31
 *   OFFLINE L62 eta41 age 5 r11108 -> 23:31
 * UNPAIRED has hero/eta -1 and "--:--" clocks; DEMO reuses NORMAL.
 * 30D/extra is available for the three paired providers (Claude 71%, Codex
 * 82%, OpenCode 76% left) with a shared 27d reset; UNPAIRED has no extra.
 * Every paired sample shares week_reset_seconds 270000 and extra reset
 * 2332800; every non-UNPAIRED sample also carries the v1.0 demo metadata:
 * observed_second_of_day 73552 (20:25:52 local), burn_pp_per_h_x10 142,
 * burn_reliable=true, eta_estimate_minutes 23 and the 8-point burn history
 * {76,92,104,112,120,128,136,142}. UNPAIRED/NULL keeps observed=-1, burn=0,
 * burn_reliable=false, eta_estimate_minutes=-1 and burn_history_count=0.
 * Every sample uses 82% battery, USB powered (on_battery=false,
 * charging=false). Demo views always report age_seconds=0 (freshness age is
 * only populated by live host snapshots).
 */
typedef struct {
    int hero_left_pct;
    int week_left_pct;
    int eta_minutes;
    int overage_pct;
    int reset_seconds;
    int age_minutes;
    int battery_soc;
    bool on_battery;
    bool charging;
    char reset_clock[8];
    char week_reset_clock[16];
    int week_reset_seconds;
    int extra_left_pct;
    int extra_reset_seconds;
    int observed_second_of_day;
    int burn_pp_per_h_x10;
    bool burn_reliable;
    int eta_estimate_minutes;
} av_sample_t;

/* Paired demo samples share the prototype baseline: 20:25:52 local
 * (73552 = 0x11F50), a 14.2 pp/h burn trend and a 23-minute estimate. */
#define AV_DEMO_OBSERVED_SECOND 73552
#define AV_DEMO_BURN_X10 142
#define AV_DEMO_ETA_ESTIMATE 23

static const int16_t s_demo_burn_history[8] = {
    76, 92, 104, 112, 120, 128, 136, 142
};

#define AV_SAMPLE(hero, wk, eta, over, reset_s, age, clock, extra) \
    { hero, wk, eta, over, reset_s, age, 82, false, false, clock, "3d03h", \
      270000, extra, 2332800, AV_DEMO_OBSERVED_SECOND, AV_DEMO_BURN_X10, \
      true, AV_DEMO_ETA_ESTIMATE }
#define AV_SAMPLE_UNPAIRED \
    { -1, 0, -1, 0, 0, 0, 82, false, false, "--:--", "--:--", 0, -1, 0, \
      -1, 0, false, -1 }

static const av_sample_t s_samples[AV_PROVIDER_COUNT][AV_PHASE_COUNT] = {
    [AV_PROVIDER_CLAUDE] = {
        [AV_PHASE_NORMAL] = AV_SAMPLE(64, 41, 23, 0, 8048, 0, "22:40", 71),
        [AV_PHASE_PACE] = AV_SAMPLE(52, 41, 40, 0, 11408, 0, "23:36", 71),
        [AV_PHASE_WARN80] = AV_SAMPLE(20, 41, 28, 0, 8048, 0, "22:40", 71),
        [AV_PHASE_CRIT95] = AV_SAMPLE(5, 41, 7, 0, 1088, 0, "20:44", 71),
        [AV_PHASE_OVER] = AV_SAMPLE(0, 41, -1, 4, 8048, 0, "22:40", 71),
        [AV_PHASE_STALE] = AV_SAMPLE(64, 41, 23, 0, 8048, 32, "22:40", 71),
        [AV_PHASE_OFFLINE] = AV_SAMPLE(64, 41, 23, 0, 8048, 5, "22:40", 71),
        [AV_PHASE_UNPAIRED] = AV_SAMPLE_UNPAIRED,
        [AV_PHASE_DEMO] = AV_SAMPLE(64, 41, 23, 0, 8048, 0, "22:40", 71),
    },
    [AV_PROVIDER_CODEX] = {
        [AV_PHASE_NORMAL] = AV_SAMPLE(78, 67, 35, 0, 11528, 0, "23:38", 82),
        [AV_PHASE_PACE] = AV_SAMPLE(59, 67, 45, 0, 13208, 0, "00:06", 82),
        [AV_PHASE_WARN80] = AV_SAMPLE(18, 67, 30, 0, 7508, 0, "22:31", 82),
        [AV_PHASE_CRIT95] = AV_SAMPLE(4, 67, 10, 0, 1328, 0, "20:48", 82),
        [AV_PHASE_OVER] = AV_SAMPLE(0, 67, -1, 1, 908, 0, "20:41", 82),
        [AV_PHASE_STALE] = AV_SAMPLE(78, 67, 35, 0, 11528, 32, "23:38", 82),
        [AV_PHASE_OFFLINE] = AV_SAMPLE(78, 67, 35, 0, 11528, 5, "23:38", 82),
        [AV_PHASE_UNPAIRED] = AV_SAMPLE_UNPAIRED,
        [AV_PHASE_DEMO] = AV_SAMPLE(78, 67, 35, 0, 11528, 0, "23:38", 82),
    },
    [AV_PROVIDER_OPENCODE] = {
        [AV_PHASE_NORMAL] = AV_SAMPLE(62, 70, 41, 0, 11108, 0, "23:31", 76),
        [AV_PHASE_PACE] = AV_SAMPLE(45, 70, 33, 0, 9608, 0, "23:06", 76),
        [AV_PHASE_WARN80] = AV_SAMPLE(16, 70, 22, 0, 11108, 0, "23:31", 76),
        [AV_PHASE_CRIT95] = AV_SAMPLE(4, 70, 6, 0, 848, 0, "20:40", 76),
        [AV_PHASE_OVER] = AV_SAMPLE(0, 70, -1, 2, 11108, 0, "23:31", 76),
        [AV_PHASE_STALE] = AV_SAMPLE(62, 70, 41, 0, 11108, 32, "23:31", 76),
        [AV_PHASE_OFFLINE] = AV_SAMPLE(62, 70, 41, 0, 11108, 5, "23:31", 76),
        [AV_PHASE_UNPAIRED] = AV_SAMPLE_UNPAIRED,
        [AV_PHASE_DEMO] = AV_SAMPLE(62, 70, 41, 0, 11108, 0, "23:31", 76),
    },
};

#undef AV_SAMPLE
#undef AV_SAMPLE_UNPAIRED

struct app_game {
    app_game_config_t config;
    app_game_snapshot_t state;
    av_provider_t provider;
    av_phase_t phase;
    bool demo;
};

static void reset_demo_state(app_game_handle_t game)
{
    game->state = (app_game_snapshot_t) {
        0
    };
    game->provider = AV_PROVIDER_CLAUDE;
    game->phase = AV_PHASE_NORMAL;
    game->demo = true;
}

static av_phase_t next_demo_phase(av_phase_t phase)
{
    switch (phase) {
    case AV_PHASE_NORMAL: return AV_PHASE_PACE;
    case AV_PHASE_PACE: return AV_PHASE_WARN80;
    case AV_PHASE_WARN80: return AV_PHASE_CRIT95;
    case AV_PHASE_CRIT95: return AV_PHASE_OVER;
    case AV_PHASE_OVER: return AV_PHASE_STALE;
    case AV_PHASE_STALE: return AV_PHASE_OFFLINE;
    case AV_PHASE_OFFLINE:
    default: return AV_PHASE_NORMAL;
    }
}

static av_game_view_t view_from_sample(av_provider_t provider, av_phase_t phase)
{
    const av_sample_t *sample = &s_samples[provider][phase];
    av_game_view_t view = {0};
    view.provider = provider;
    view.phase = phase;
    view.demo = true;
    view.hero_left_pct = sample->hero_left_pct;
    view.week_left_pct = sample->week_left_pct;
    view.eta_minutes = sample->eta_minutes;
    view.overage_pct = sample->overage_pct;
    view.reset_seconds = sample->reset_seconds;
    view.age_minutes = sample->age_minutes;
    view.age_seconds = 0;
    view.battery_soc = sample->battery_soc;
    view.on_battery = sample->on_battery;
    view.charging = sample->charging;
    memcpy(view.reset_clock, sample->reset_clock, sizeof(view.reset_clock));
    memcpy(view.week_reset_clock, sample->week_reset_clock, sizeof(view.week_reset_clock));
    view.week_reset_seconds = sample->week_reset_seconds;
    view.extra_left_pct = sample->extra_left_pct;
    view.extra_reset_seconds = sample->extra_reset_seconds;
    view.observed_second_of_day = sample->observed_second_of_day;
    view.burn_pp_per_h_x10 = sample->burn_pp_per_h_x10;
    view.burn_reliable = sample->burn_reliable;
    view.eta_estimate_minutes = sample->eta_estimate_minutes;
    if (sample->burn_reliable) {
        memcpy(view.burn_history_x10, s_demo_burn_history,
               sizeof(view.burn_history_x10));
        view.burn_history_count = (uint8_t)(sizeof(s_demo_burn_history) /
                                            sizeof(s_demo_burn_history[0]));
    }
    return view;
}

app_game_err_t app_game_create(const app_game_config_t *config, app_game_handle_t *ret_handle)
{
    if (!ret_handle) {
        return APP_GAME_INVALID_ARGUMENT;
    }
    *ret_handle = NULL;
    if (!config || !config->width || !config->height) {
        return APP_GAME_INVALID_ARGUMENT;
    }
    app_game_handle_t game = calloc(1, sizeof(*game));
    if (!game) {
        return APP_GAME_NO_MEMORY;
    }
    game->config = *config;
    reset_demo_state(game);
    *ret_handle = game;
    return APP_GAME_OK;
}

void app_game_destroy(app_game_handle_t *handle)
{
    if (handle) {
        free(*handle);
        *handle = NULL;
    }
}

void app_game_reset(app_game_handle_t game)
{
    if (game) {
        reset_demo_state(game);
    }
}

void app_game_set_paused(app_game_handle_t game, bool paused)
{
    if (game) {
        game->state.paused = paused;
    }
}

void app_game_set_pointer(app_game_handle_t game, int32_t x, int32_t y, bool pressed)
{
    if (!game) {
        return;
    }
    game->state.pointer_x = x < 0 ? 0 : (x >= game->config.width ? game->config.width - 1 : x);
    game->state.pointer_y = y < 0 ? 0 : (y >= game->config.height ? game->config.height - 1 : y);
    game->state.pointer_down = pressed;
    /* Add touch-driven game logic here. */
}

void app_game_update(app_game_handle_t game)
{
    if (!game || game->state.paused) {
        return;
    }
    ++game->state.tick;
    /* Add fixed-step game logic here. */
}

app_game_snapshot_t app_game_read(app_game_handle_t game)
{
    return game ? game->state : (app_game_snapshot_t) {
        0
    };
}

void av_game_next_phase(app_game_handle_t game)
{
    if (game) {
        game->phase = next_demo_phase(game->phase);
    }
}

void av_game_next_provider(app_game_handle_t game, int dir)
{
    if (!game || dir == 0) {
        return;
    }
    int provider = (int)game->provider;
    if (provider < 0 || provider >= (int)AV_PROVIDER_COUNT) {
        provider = (int)AV_PROVIDER_CLAUDE;
    }
    if (dir > 0) {
        provider = (provider + 1) % (int)AV_PROVIDER_COUNT;
    } else {
        provider = (provider + (int)AV_PROVIDER_COUNT - 1) % (int)AV_PROVIDER_COUNT;
    }
    game->provider = (av_provider_t)provider;
}

av_game_view_t av_game_view(app_game_handle_t game)
{
    if (!game) {
        return view_from_sample(AV_PROVIDER_CLAUDE, AV_PHASE_UNPAIRED);
    }
    av_provider_t provider = game->provider;
    if ((unsigned)provider >= (unsigned)AV_PROVIDER_COUNT) {
        provider = AV_PROVIDER_CLAUDE;
    }
    av_phase_t phase = game->phase;
    if ((unsigned)phase >= (unsigned)AV_PHASE_COUNT) {
        phase = AV_PHASE_UNPAIRED;
    }
    return view_from_sample(provider, phase);
}

const char *av_source_label(av_provider_t provider)
{
    switch (provider) {
    case AV_PROVIDER_CLAUDE: return "CLAUDE CODE";
    case AV_PROVIDER_CODEX: return "CODEX";
    case AV_PROVIDER_OPENCODE: return "OPENCODE";
    default: return "CLAUDE CODE";
    }
}

const char *av_phase_chip(av_phase_t phase)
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
    case AV_PHASE_DEMO: return "DEMO";
    default: return "CRUISE";
    }
}
