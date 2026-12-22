// SPDX-License-Identifier: Apache-2.0
/* Host-side checks for the pure C Token Dial model.
 * Example: cc -std=c11 -Wall -Wextra -Werror -Icomponents/app_game/include \
 *          components/app_game/app_game.c components/app_game/tests/test_app_game.c
 */
#include <stdio.h>
#include <string.h>
#include "../include/app_game.h"

static int s_checks;

#define CHECK(cond) do { \
        ++s_checks; \
        if (!(cond)) { \
            fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
            return 1; \
        } \
    } while (0)

static int check_demo_burn(const av_game_view_t *view)
{
    static const int16_t history[8] = {76, 92, 104, 112, 120, 128, 136, 142};
    CHECK(view->observed_second_of_day == 73552);
    CHECK(view->burn_pp_per_h_x10 == 142);
    CHECK(view->burn_reliable);
    CHECK(view->eta_estimate_minutes == 23);
    CHECK(view->burn_history_count == 8);
    for (int i = 0; i < 8; ++i) {
        CHECK(view->burn_history_x10[i] == history[i]);
    }
    return 0;
}

static int check_view_common(const av_game_view_t *view, av_provider_t provider, av_phase_t phase)
{
    CHECK(view->provider == provider);
    CHECK(view->phase == phase);
    CHECK(view->demo);
    CHECK(view->battery_soc == 82);
    CHECK(!view->on_battery);
    CHECK(!view->charging);
    CHECK(view->age_seconds == 0);
    CHECK(view->reset_clock[0] != '\0');
    CHECK(view->week_reset_clock[0] != '\0');
    CHECK(memchr(view->reset_clock, '\0', sizeof(view->reset_clock)) != NULL);
    CHECK(memchr(view->week_reset_clock, '\0', sizeof(view->week_reset_clock)) != NULL);
    if (check_demo_burn(view)) {
        return 1;
    }
    return 0;
}

static int check_phase_cycle(app_game_handle_t game, av_provider_t provider)
{
    static const av_phase_t phases[7] = {
        AV_PHASE_NORMAL, AV_PHASE_PACE, AV_PHASE_WARN80, AV_PHASE_CRIT95,
        AV_PHASE_OVER, AV_PHASE_STALE, AV_PHASE_OFFLINE,
    };
    static const int hero[AV_PROVIDER_COUNT][7] = {
        {64, 52, 20, 5, 0, 64, 64},
        {78, 59, 18, 4, 0, 78, 78},
        {62, 45, 16, 4, 0, 62, 62},
    };
    static const int week[AV_PROVIDER_COUNT] = {41, 67, 70};
    static const int eta[AV_PROVIDER_COUNT][7] = {
        {23, 40, 28, 7, -1, 23, 23},
        {35, 45, 30, 10, -1, 35, 35},
        {41, 33, 22, 6, -1, 41, 41},
    };
    static const int over[AV_PROVIDER_COUNT][7] = {
        {0, 0, 0, 0, 4, 0, 0},
        {0, 0, 0, 0, 1, 0, 0},
        {0, 0, 0, 0, 2, 0, 0},
    };
    static const int reset_s[AV_PROVIDER_COUNT][7] = {
        {8048, 11408, 8048, 1088, 8048, 8048, 8048},
        {11528, 13208, 7508, 1328, 908, 11528, 11528},
        {11108, 9608, 11108, 848, 11108, 11108, 11108},
    };
    static const int age[AV_PROVIDER_COUNT][7] = {
        {0, 0, 0, 0, 0, 32, 5},
        {0, 0, 0, 0, 0, 32, 5},
        {0, 0, 0, 0, 0, 32, 5},
    };
    static const char *const clock[AV_PROVIDER_COUNT][7] = {
        {"22:40", "23:36", "22:40", "20:44", "22:40", "22:40", "22:40"},
        {"23:38", "00:06", "22:31", "20:48", "20:41", "23:38", "23:38"},
        {"23:31", "23:06", "23:31", "20:40", "23:31", "23:31", "23:31"},
    };
    int p = (int)provider;

    for (int i = 0; i < 7; ++i) {
        av_game_view_t view = av_game_view(game);
        if (check_view_common(&view, provider, phases[i])) {
            return 1;
        }
        CHECK(view.hero_left_pct == hero[p][i]);
        CHECK(view.week_left_pct == week[p]);
        CHECK(view.eta_minutes == eta[p][i]);
        CHECK(view.overage_pct == over[p][i]);
        CHECK(view.reset_seconds == reset_s[p][i]);
        CHECK(view.age_minutes == age[p][i]);
        CHECK(strcmp(view.reset_clock, clock[p][i]) == 0);
        CHECK(strcmp(view.week_reset_clock, "3d03h") == 0);
        CHECK(view.week_reset_seconds == 270000);
        CHECK(view.extra_left_pct == (p == 0 ? 71 : (p == 1 ? 82 : 76)));
        CHECK(view.extra_reset_seconds == 2332800);
        CHECK(strcmp(av_source_label(provider), av_source_label(view.provider)) == 0);
        CHECK(strcmp(av_phase_chip(phases[i]), av_phase_chip(view.phase)) == 0);
        av_game_next_phase(game);
    }
    CHECK(av_game_view(game).phase == AV_PHASE_NORMAL);
    return 0;
}

int main(void)
{
    static const char *const names[AV_PROVIDER_COUNT] = {"CLAUDE CODE", "CODEX", "OPENCODE"};
    static const char *const chips[AV_PHASE_COUNT] = {
        "CRUISE", "EASE OFF", "EASE OFF", "WRAP UP", "HOLD",
        "STALE", "OFFLINE", "UNPAIRED", "DEMO",
    };
    app_game_handle_t game = NULL;
    app_game_config_t config = {480, 480};

    CHECK(app_game_create(NULL, &game) == APP_GAME_INVALID_ARGUMENT);
    CHECK(game == NULL);
    CHECK(app_game_create(&config, NULL) == APP_GAME_INVALID_ARGUMENT);
    CHECK(app_game_create(&config, &game) == APP_GAME_OK);
    CHECK(game != NULL);

    app_game_snapshot_t snap = app_game_read(game);
    CHECK(snap.tick == 0);
    CHECK(snap.pointer_x == 0 && snap.pointer_y == 0);
    CHECK(!snap.pointer_down && !snap.paused);

    av_game_view_t boot = av_game_view(game);
    if (check_view_common(&boot, AV_PROVIDER_CLAUDE, AV_PHASE_NORMAL)) {
        return 1;
    }
    CHECK(boot.hero_left_pct == 64);
    CHECK(boot.week_left_pct == 41);
    CHECK(boot.eta_minutes == 23);
    CHECK(boot.overage_pct == 0);
    CHECK(boot.reset_seconds == 8048);
    CHECK(boot.age_minutes == 0);
    CHECK(boot.age_seconds == 0);
    CHECK(strcmp(boot.reset_clock, "22:40") == 0);
    CHECK(strcmp(boot.week_reset_clock, "3d03h") == 0);
    CHECK(boot.week_reset_seconds == 270000);
    CHECK(boot.extra_left_pct == 71);
    CHECK(boot.extra_reset_seconds == 2332800);
    if (check_demo_burn(&boot)) {
        return 1;
    }

    for (int i = 0; i < AV_PROVIDER_COUNT; ++i) {
        CHECK(strcmp(av_source_label((av_provider_t)i), names[i]) == 0);
    }
    for (int i = 0; i < AV_PHASE_COUNT; ++i) {
        CHECK(strcmp(av_phase_chip((av_phase_t)i), chips[i]) == 0);
    }
    CHECK(av_source_label((av_provider_t)99) != NULL);
    CHECK(av_phase_chip((av_phase_t)99) != NULL);

    for (int p = 0; p < AV_PROVIDER_COUNT; ++p) {
        if (check_phase_cycle(game, (av_provider_t)p)) {
            return 1;
        }
        CHECK(av_game_view(game).phase == AV_PHASE_NORMAL);
        av_game_next_provider(game, 1);
    }
    CHECK(av_game_view(game).provider == AV_PROVIDER_CLAUDE);

    av_game_next_provider(game, 0);
    CHECK(av_game_view(game).provider == AV_PROVIDER_CLAUDE);
    av_game_next_provider(game, -1);
    CHECK(av_game_view(game).provider == AV_PROVIDER_OPENCODE);
    CHECK(av_game_view(game).hero_left_pct == 62);
    av_game_next_provider(game, -1);
    CHECK(av_game_view(game).provider == AV_PROVIDER_CODEX);
    CHECK(av_game_view(game).week_left_pct == 67);
    av_game_next_provider(game, 1);
    av_game_next_provider(game, 1);
    CHECK(av_game_view(game).provider == AV_PROVIDER_CLAUDE);
    av_game_next_provider(game, 7);
    CHECK(av_game_view(game).provider == AV_PROVIDER_CODEX);

    av_game_next_provider(NULL, 1);
    av_game_next_phase(NULL);
    av_game_view_t empty = av_game_view(NULL);
    CHECK(empty.provider == AV_PROVIDER_CLAUDE);
    CHECK(empty.phase == AV_PHASE_UNPAIRED);
    CHECK(empty.demo);
    CHECK(empty.hero_left_pct == -1);
    CHECK(empty.week_left_pct == 0);
    CHECK(empty.eta_minutes == -1);
    CHECK(empty.overage_pct == 0);
    CHECK(empty.reset_seconds == 0);
    CHECK(empty.age_minutes == 0);
    CHECK(empty.age_seconds == 0);
    CHECK(empty.battery_soc == 82);
    CHECK(!empty.on_battery && !empty.charging);
    CHECK(strcmp(empty.reset_clock, "--:--") == 0);
    CHECK(strcmp(empty.week_reset_clock, "--:--") == 0);
    CHECK(empty.week_reset_seconds == 0);
    CHECK(empty.extra_left_pct == -1);
    CHECK(empty.extra_reset_seconds == 0);
    CHECK(empty.observed_second_of_day == -1);
    CHECK(empty.burn_pp_per_h_x10 == 0);
    CHECK(!empty.burn_reliable);
    CHECK(empty.eta_estimate_minutes == -1);
    CHECK(empty.burn_history_count == 0);
    for (int i = 0; i < 8; ++i) {
        CHECK(empty.burn_history_x10[i] == 0);
    }

    app_game_set_pointer(game, 999, -5, true);
    app_game_update(game);
    app_game_update(game);
    CHECK(app_game_read(game).tick == 2);
    CHECK(app_game_read(game).pointer_x == 479);
    CHECK(app_game_read(game).pointer_y == 0);
    CHECK(app_game_read(game).pointer_down);
    app_game_set_paused(game, true);
    app_game_update(game);
    CHECK(app_game_read(game).tick == 2);
    CHECK(app_game_read(game).paused);
    av_game_next_phase(game);
    app_game_reset(game);
    CHECK(app_game_read(game).tick == 0);
    CHECK(app_game_read(game).pointer_x == 0);
    CHECK(app_game_read(game).pointer_y == 0);
    CHECK(!app_game_read(game).pointer_down);
    CHECK(!app_game_read(game).paused);
    av_game_view_t after_reset = av_game_view(game);
    CHECK(after_reset.provider == AV_PROVIDER_CLAUDE);
    CHECK(after_reset.phase == AV_PHASE_NORMAL);
    CHECK(after_reset.demo);
    app_game_set_pointer(game, 999, 999, true);
    CHECK(app_game_read(game).pointer_x == 479);
    CHECK(app_game_read(game).pointer_y == 479);

    app_game_reset(NULL);
    app_game_set_paused(NULL, true);
    app_game_set_pointer(NULL, 1, 2, true);
    app_game_update(NULL);
    CHECK(app_game_read(NULL).tick == 0);
    app_game_destroy(NULL);
    app_game_destroy(&game);
    CHECK(game == NULL);

    printf("PASS: %d checks\n", s_checks);
    return 0;
}
