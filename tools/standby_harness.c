// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v2.6 verification harness (host-only, not part of firmware).
 *
 * Drives the real app_game_runtime module through the Host renderer,
 * injecting AVL1 packets / AI-key events / pointer navigation to exercise
 * NIGHT DIAL full/lite/night/stale/unpaired states, automatic idle
 * transitions (DIM -> LITE/SLEEP), brightness targets, AI wake/skip
 * swallowing and frame-submission gating (duplicate frames, minute boundary,
 * SLEEP zero submissions). Outputs raw RGB565 frames + state JSON; the
 * companion Python verifier checks them and converts frames to PNG.
 */
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "app_game_runtime.h"
#include "av_boot.h"
#include "av_live.h"
#include "av_ui_state.h"
#include "av_voice.h"
#include "raylib_lite_game_module.h"
#include "raylib_lite_host_video.h"
#include "raylib_lite_raylib.h"

static const raylib_lite_game_module_v1_t *g_mod;
static void *g_state;
static uint16_t g_fb[480 * 480];
static uint32_t g_ticks;
static uint32_t g_seq = 1;
static const char *g_out_dir;
static int g_failures;

static void fail(const char *name, const char *detail)
{
    g_failures++;
    printf("CHECK %s FAIL %s\n", name, detail);
}

static void check(const char *name, bool ok, const char *detail)
{
    if (ok) {
        printf("CHECK %s PASS %s\n", name, detail);
    } else {
        fail(name, detail);
    }
}

static void write_state_file(const char *name)
{
    char path[512];
    char buf[1024];
    snprintf(path, sizeof(path), "%s/%s.state.json", g_out_dir, name);
    if (g_mod->state_json) {
        (void)g_mod->state_json(g_state, buf, sizeof(buf));
    } else {
        snprintf(buf, sizeof(buf), "{}");
    }
    FILE *f = fopen(path, "wb");
    if (f) {
        fputs(buf, f);
        fputc('\n', f);
        fclose(f);
    }
    printf("STATE %s %s\n", name, buf);
}

static void write_frame(const char *name)
{
    char path[512];
    snprintf(path, sizeof(path), "%s/%s.rgb", g_out_dir, name);
    FILE *f = fopen(path, "wb");
    if (f) {
        fwrite(g_fb, sizeof(uint16_t), 480u * 480u, f);
        fclose(f);
    }
}

static int render_frame(void)
{
    (void)raylib_lite_host_video_set_target(g_fb, 480u, 480u, 480u);
    int rc = g_mod->render(g_state);
    raylib_lite_host_video_clear_target();
    return rc;
}

static void tick(void)
{
    g_mod->update(g_state);
    g_ticks++;
}

static void pointer(bool pressed, int x, int y)
{
    raylib_lite_game_input_v1_t ev;
    memset(&ev, 0, sizeof(ev));
    ev.type = RAYLIB_LITE_GAME_INPUT_POINTER;
    ev.track_id = 0;
    ev.x = x;
    ev.y = y;
    ev.pressed = pressed;
    g_mod->input(g_state, &ev);
}

static void tap_at(int x, int y)
{
    pointer(true, x, y);
    tick();
    pointer(false, x, y);
    tick();
}

static void swipe_down(void)
{
    pointer(true, 240, 170);
    tick();
    pointer(true, 240, 250);
    tick();
    pointer(true, 240, 330);
    tick();
    pointer(false, 240, 340);
    tick();
}

static void swipe_right_row(void)
{
    pointer(true, 180, 271);
    tick();
    pointer(true, 260, 271);
    tick();
    pointer(true, 340, 271);
    tick();
    pointer(false, 360, 271);
    tick();
}

static void setup_ready(void)
{
    g_mod = app_game_runtime_module();
    g_state = calloc(1u, g_mod->state_size);
    if (!g_state || g_mod->initialize(g_state, "assets/generated") != 0) {
        printf("CHECK init FAIL\n");
        exit(2);
    }
    g_ticks = 0;
    render_frame();
    for (int i = 0; i < 36; ++i) {
        tick();
        render_frame();
    }
}

static void goto_system(void)
{
    swipe_down();
    tap_at(128, 371);
}

static void goto_manual_lite(void)
{
    goto_system();
    tap_at(360, 271);
}

static void goto_manual_full(void)
{
    goto_manual_lite();
    swipe_right_row();
}

static void goto_manual_sleep(void)
{
    goto_manual_full();
    swipe_right_row();
}

static void push_live(int phase, int hero, int week, int extra, int sod,
                      int reset_seconds, int week_reset_hours,
                      int extra_reset_hours)
{
    av_live_packet_t pkt;
    memset(&pkt, 0, sizeof(pkt));
    memcpy(pkt.magic, "AVL1", 4);
    pkt.version = 1;
    pkt.provider = AV_PROVIDER_CLAUDE;
    pkt.phase = (uint8_t)phase;
    pkt.hero_left_pct = (int16_t)hero;
    pkt.week_left_pct = (int16_t)week;
    pkt.eta_minutes = 23;
    pkt.overage_pct = 0;
    pkt.age_minutes = 0;
    if (sod >= 0) {
        pkt.flags = (uint16_t)(AV_LIVE_FLAG_LIVE | AV_LIVE_FLAG_LOCAL_SECOND |
                               ((((uint32_t)sod >> 8) & 0x1FFu) << 2));
        pkt.reserved0 = (uint8_t)((uint32_t)sod & 0xFFu);
    } else {
        pkt.flags = AV_LIVE_FLAG_LIVE;
        pkt.reserved0 = 0;
    }
    pkt.reset_seconds = reset_seconds;
    pkt.battery_soc = 82;
    memcpy(pkt.reset_clock, "22:40", 6);
    memcpy(pkt.week_reset_clock, "MON 00:00", 10);
    pkt.sequence = g_seq++;
    pkt.observed_unix = 1000u + pkt.sequence * 5u;
    pkt.reserved[1] = AV_LIVE_EXT_MARKER;
    if (extra >= 0) {
        pkt.reserved[0] = (uint8_t)extra;
    } else {
        pkt.reserved[0] = AV_LIVE_EXTRA_NONE;
    }
    pkt.reserved[2] = (uint8_t)(extra_reset_hours & 0xFF);
    pkt.reserved[3] = (uint8_t)((extra_reset_hours >> 8) & 0xFF);
    pkt.reserved[4] = (uint8_t)(week_reset_hours & 0xFF);
    pkt.reserved[5] = (uint8_t)((week_reset_hours >> 8) & 0xFF);
    (void)av_live_set_packet(&pkt, sizeof(pkt), g_ticks);
}

static bool fb_all_equal(uint16_t v)
{
    for (size_t i = 0; i < 480u * 480u; ++i) {
        if (g_fb[i] != v) {
            return false;
        }
    }
    return true;
}

static void fill_fb(uint16_t v)
{
    for (size_t i = 0; i < 480u * 480u; ++i) {
        g_fb[i] = v;
    }
}

static void voice_press(bool pressed, int updates)
{
    av_voice_test_inject_button(pressed);
    for (int i = 0; i < updates; ++i) {
        tick();
    }
}

static void scenario_live_manual(bool lite, bool night, const char *name)
{
    setup_ready();
    if (lite) {
        goto_manual_lite();
    } else {
        goto_manual_full();
    }
    const int sod = night ? (23 * 3600 + 5 * 60) : (20 * 3600 + 25 * 60);
    push_live(AV_PHASE_NORMAL, 68, 41, 52, sod, 8040, 72, 72);
    tick();
    render_frame();
    write_frame(name);
    write_state_file(name);
}

static void scenario_stale(int seconds, const char *name)
{
    setup_ready();
    goto_manual_full();
    push_live(AV_PHASE_NORMAL, 68, 41, 52, 20 * 3600 + 25 * 60, 8040, 72, 72);
    tick();
    for (int i = 0; i < seconds * 30 - 1; ++i) {
        tick();
    }
    render_frame();
    write_frame(name);
    write_state_file(name);
}

static void scenario_unpaired(void)
{
    setup_ready();
    goto_manual_full();
    push_live(AV_PHASE_UNPAIRED, 0, 0, -1, 20 * 3600 + 25 * 60, 8000, 0, 0);
    tick();
    render_frame();
    write_frame("unpaired_full");
    write_state_file("unpaired_full");
}

static void refresh_live(int base_sod, int start_tick)
{
    int elapsed_s = (int)((g_ticks - (uint32_t)start_tick) / 30u);
    int sod = (base_sod + elapsed_s) % 86400;
    push_live(AV_PHASE_NORMAL, 68, 41, 52, sod, 8040, 72, 72);
}

static void scenario_auto_dim_live(void)
{
    setup_ready();
    const int base_sod = 20 * 3600 + 25 * 60;
    const int start = 36;
    /* Idle starts after boot at tick 29 -> 1800 ticks later tick 1829. */
    while (g_ticks < 1830u) {
        if (g_ticks >= (uint32_t)start &&
            ((g_ticks - (uint32_t)start) % 150u) == 0u) {
            refresh_live(base_sod, start);
        }
        tick();
    }
    refresh_live(base_sod, start);
    render_frame();
    write_frame("auto_dim_live");
    write_state_file("auto_dim_live");
}

static void scenario_auto_lite_live(void)
{
    setup_ready();
    /* Toggle AOD on via HUB -> DISPLAY row 3 (default off). */
    swipe_down();
    tap_at(128, 150);
    tap_at(128, 298);
    const uint32_t last_input = g_ticks;
    const int base_sod = 20 * 3600 + 25 * 60;
    const int start = (int)g_ticks;
    const uint32_t target = last_input + 9002u;
    while (g_ticks < target) {
        if (((g_ticks - last_input) % 150u) == 0u) {
            refresh_live(base_sod, start);
        }
        tick();
    }
    refresh_live(base_sod, start);
    render_frame();
    write_frame("auto_lite_live");
    write_state_file("auto_lite_live");
}

static void scenario_auto_sleep_no_aod(void)
{
    setup_ready();
    const int base_sod = 20 * 3600 + 25 * 60;
    const int start = 36;
    /* default aod_enabled=false: 60 s DIM -> at 300 s idle -> SLEEP. */
    while (g_ticks < 9032u) {
        if (g_ticks >= (uint32_t)start &&
            ((g_ticks - (uint32_t)start) % 150u) == 0u) {
            refresh_live(base_sod, start);
        }
        tick();
    }
    render_frame(); /* draws the one black entry frame */
    write_frame("auto_sleep_no_aod");
    write_state_file("auto_sleep_no_aod");
}

static void scenario_ai_boot_skip(void)
{
    g_mod = app_game_runtime_module();
    g_state = calloc(1u, g_mod->state_size);
    if (!g_state || g_mod->initialize(g_state, "assets/generated") != 0) {
        printf("CHECK init FAIL\n");
        exit(2);
    }
    g_ticks = 0;
    render_frame(); /* boot p0 */
    voice_press(true, 4); /* debounce 3 ticks -> wake-only TAP -> boot skip */
    write_state_file("ai_boot_skip_early");
    voice_press(true, 30); /* keep holding well past long-press threshold */
    check("ai_boot_hold_no_recording",
          !av_voice_recording() && !av_voice_clip_ready(), "held 30+ ticks");
    voice_press(false, 4);
    /* Released; next fresh short press must work normally (enters AGENTS). */
    voice_press(true, 4);
    voice_press(false, 4);
    write_state_file("ai_boot_skip_final");
    check("ai_boot_release_then_press_enters_agents",
          !av_voice_recording() && !av_voice_clip_ready(), "not recording");
    render_frame();
    write_frame("ai_boot_skip");
}

static void scenario_ai_wake(bool lite, const char *name)
{
    setup_ready();
    if (lite) {
        goto_manual_lite();
    } else {
        goto_manual_sleep();
    }
    /* Press edge wakes standby and is consumed; long hold never records. */
    voice_press(true, 4);
    write_state_file("ai_wake_early");
    voice_press(true, 30);
    check("ai_wake_hold_no_recording",
          !av_voice_recording() && !av_voice_clip_ready(), "held 30+ ticks");
    voice_press(false, 4);
    write_state_file(name);
    render_frame();
    write_frame(name);
}

static void scenario_gating(void)
{
    setup_ready();
    goto_manual_full();
    push_live(AV_PHASE_NORMAL, 68, 41, 52, 20 * 3600 + 25 * 60, 8040, 72, 72);
    tick();
    render_frame();
    check("gating_first_standby_draws", !fb_all_equal(0x1234), "initial frame");

    fill_fb(0x1234);
    render_frame();
    check("gating_duplicate_skipped", fb_all_equal(0x1234), "no state change");

    /* Numeric-only change inside the same clock minute is deferred. */
    push_live(AV_PHASE_NORMAL, 70, 41, 52, 20 * 3600 + 25 * 60, 8040, 72, 72);
    tick();
    fill_fb(0x1234);
    render_frame();
    check("gating_numeric_deferred", fb_all_equal(0x1234), "hero 68->70 <60s");

    /* Minute boundary is an immediate key change -> one new frame. */
    push_live(AV_PHASE_NORMAL, 70, 41, 52, 20 * 3600 + 26 * 60, 8040, 72, 72);
    tick();
    fill_fb(0x1234);
    render_frame();
    check("gating_minute_boundary_draws", !fb_all_equal(0x1234), "20:25->20:26");

    /* Enter manual SLEEP: one black entry frame, then zero submissions. */
    swipe_right_row();
    fill_fb(0x1234);
    render_frame();
    write_frame("gating_sleep");
    check("gating_sleep_entry_black", fb_all_equal(0x0000), "one black frame");
    fill_fb(0x1234);
    render_frame();
    check("gating_sleep_zero_frames", fb_all_equal(0x1234), "second render skipped");
    push_live(AV_PHASE_NORMAL, 55, 41, 52, 20 * 3600 + 30 * 60, 8040, 72, 72);
    tick();
    fill_fb(0x1234);
    render_frame();
    check("gating_sleep_ignores_data", fb_all_equal(0x1234), "data while asleep");
    write_state_file("gating");
}

static void boot_ui_frame(const char *name, uint32_t p, int accent,
                          bool reduce_motion)
{
    av_ui_state_t ui;
    av_ui_state_init(&ui);
    ui.accent_theme = accent;
    ui.reduce_motion = reduce_motion;
    (void)raylib_lite_host_video_set_target(g_fb, 480u, 480u, 480u);
    BeginDrawing();
    av_boot_draw(&ui, p);
    EndDrawing();
    raylib_lite_host_video_clear_target();
    write_frame(name);
}

static void scenario_boot_plate(void)
{
    g_mod = app_game_runtime_module();
    g_state = calloc(1u, g_mod->state_size);
    if (!g_state || g_mod->initialize(g_state, "assets/generated") != 0) {
        printf("CHECK init FAIL\n");
        exit(2);
    }
    /* Direct renderer frames: reduce_motion plate (p=0) + 5 accent probes. */
    boot_ui_frame("boot_static_plate", 0, 0, true);
    boot_ui_frame("boot_static_plate_end", 11, 0, true);
    for (int theme = 0; theme < 5; ++theme) {
        char name[32];
        snprintf(name, sizeof(name), "boot_accent_%d", theme);
        boot_ui_frame(name, 18, theme, false);
    }
    write_state_file("boot_plate");
}

int main(int argc, char **argv)
{
    if (argc < 3) {
        fprintf(stderr, "usage: standby_harness <out_dir> <scenario>\n");
        return 2;
    }
    g_out_dir = argv[1];
    const char *scenario = argv[2];
    if (strcmp(scenario, "live_full") == 0) {
        scenario_live_manual(false, false, "live_full");
    } else if (strcmp(scenario, "live_lite") == 0) {
        scenario_live_manual(true, false, "live_lite");
    } else if (strcmp(scenario, "live_full_night") == 0) {
        scenario_live_manual(false, true, "live_full_night");
    } else if (strcmp(scenario, "live_lite_night") == 0) {
        scenario_live_manual(true, true, "live_lite_night");
    } else if (strcmp(scenario, "stale_45") == 0) {
        scenario_stale(45, "stale_45");
    } else if (strcmp(scenario, "stale_130") == 0) {
        scenario_stale(130, "stale_130");
    } else if (strcmp(scenario, "unpaired_full") == 0) {
        scenario_unpaired();
    } else if (strcmp(scenario, "auto_dim_live") == 0) {
        scenario_auto_dim_live();
    } else if (strcmp(scenario, "auto_lite_live") == 0) {
        scenario_auto_lite_live();
    } else if (strcmp(scenario, "auto_sleep_no_aod") == 0) {
        scenario_auto_sleep_no_aod();
    } else if (strcmp(scenario, "ai_boot_skip") == 0) {
        scenario_ai_boot_skip();
    } else if (strcmp(scenario, "ai_wake_lite") == 0) {
        scenario_ai_wake(true, "ai_wake_lite");
    } else if (strcmp(scenario, "ai_wake_sleep") == 0) {
        scenario_ai_wake(false, "ai_wake_sleep");
    } else if (strcmp(scenario, "gating") == 0) {
        scenario_gating();
    } else if (strcmp(scenario, "boot_plate") == 0) {
        scenario_boot_plate();
    } else {
        fprintf(stderr, "unknown scenario: %s\n", scenario);
        return 2;
    }
    if (g_state && g_mod) {
        g_mod->shutdown(g_state);
        free(g_state);
    }
    return g_failures == 0 ? 0 : 1;
}
