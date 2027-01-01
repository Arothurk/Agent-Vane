// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v2.7 interaction/animation verification harness (host-only). Drives the real app_game_runtime
 * module through the Host renderer and prints machine-readable EV lines.
 *
 * Not part of firmware. Compiled by verify_v27.py against the project sources.
 */
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "app_game_runtime.h"
#include "av_live.h"
#include "av_ui_state.h"
#include "av_voice.h"
#include "raylib_lite_game_module.h"
#include "raylib_lite_host_video.h"
#include "raylib_lite_raylib.h"

#define FW 480
#define FH 480
#define SENTINEL 0xBEEFu

static const raylib_lite_game_module_v1_t *g_mod;
static void *g_state;
static uint16_t g_fb[FW * FH];
static uint16_t g_presented[FW * FH];
static uint32_t g_clock;
static uint32_t g_seq = 1;
static void dump_frame(const char *name);

static bool fb_all(uint16_t v)
{
    for (size_t i = 0; i < (size_t)FW * FH; ++i) {
        if (g_fb[i] != v) {
            return false;
        }
    }
    return true;
}

static void fb_clear(uint16_t *buf, uint16_t v)
{
    for (size_t i = 0; i < (size_t)FW * FH; ++i) {
        buf[i] = v;
    }
}

static bool render_once(void)
{
    fb_clear(g_fb, SENTINEL);
    (void)raylib_lite_host_video_set_target(g_fb, FW, FH, FW);
    (void)g_mod->render(g_state);
    raylib_lite_host_video_clear_target();
    bool drew = !fb_all(SENTINEL);
    if (drew) {
        memcpy(g_presented, g_fb, sizeof(g_presented));
    }
    return drew;
}

static bool step(void)
{
    g_mod->update(g_state);
    g_clock++;
    return render_once();
}

static void step_no_render(void)
{
    g_mod->update(g_state);
    g_clock++;
}

static void shutdown_state(void)
{
    if (g_state && g_mod) {
        g_mod->shutdown(g_state);
        free(g_state);
    }
    g_state = NULL;
    g_mod = NULL;
}

static void fresh_begin(void)
{
    shutdown_state();
    g_mod = app_game_runtime_module();
    g_state = calloc(1u, g_mod->state_size);
    if (!g_state || g_mod->initialize(g_state, "assets/generated") != 0) {
        printf("EV fatal init\n");
        exit(2);
    }
    g_clock = 0;
    g_seq = 1;
    fb_clear(g_presented, 0);
}

/* Boot runs 30 ticks + handoff fade, then settle at clock 36. */
static void fresh_ready(void)
{
    fresh_begin();
    (void)render_once(); /* boot p=0 */
    for (int i = 0; i < 36; ++i) {
        (void)step();
    }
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

static void tap_xy(int x, int y)
{
    pointer(true, x, y);
    (void)step();
    pointer(false, x, y);
    (void)step();
}

static void swipe_down(void)
{
    pointer(true, 240, 170);
    (void)step();
    pointer(true, 240, 250);
    (void)step();
    pointer(true, 240, 330);
    (void)step();
    pointer(false, 240, 340);
    (void)step();
}

static void swipe_right_row(void)
{
    pointer(true, 180, 271);
    (void)step();
    pointer(true, 260, 271);
    (void)step();
    pointer(true, 340, 271);
    (void)step();
    pointer(false, 360, 271);
    (void)step();
}

static void goto_system(void)
{
    swipe_down();
    tap_xy(128, 371);
}

static void goto_manual_lite(void)
{
    goto_system();
    tap_xy(360, 271);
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

static int state_int(const char *key, int def)
{
    char buf[1024];
    char pat[64];
    if (!g_mod->state_json) {
        return def;
    }
    if (g_mod->state_json(g_state, buf, sizeof(buf)) <= 0) {
        return def;
    }
    snprintf(pat, sizeof(pat), "\"%s\":", key);
    char *p = strstr(buf, pat);
    if (!p) {
        return def;
    }
    p += strlen(pat);
    while (*p == ' ') {
        ++p;
    }
    if (strncmp(p, "true", 4) == 0) {
        return 1;
    }
    if (strncmp(p, "false", 5) == 0) {
        return 0;
    }
    return atoi(p);
}

static uint32_t frame_hash(const uint16_t *px)
{
    uint32_t h = 2166136261u;
    const uint8_t *b = (const uint8_t *)px;
    for (size_t i = 0; i < (size_t)FW * FH * 2u; ++i) {
        h ^= (uint32_t)b[i];
        h *= 16777619u;
    }
    return h;
}

static uint32_t region_hash(const uint16_t *px, int x0, int y0, int x1, int y1)
{
    uint32_t h = 2166136261u;
    for (int y = y0; y < y1; ++y) {
        for (int x = x0; x < x1; ++x) {
            uint16_t v = px[y * FW + x];
            h ^= (uint32_t)(v & 0xFFu);
            h *= 16777619u;
            h ^= (uint32_t)(v >> 8);
            h *= 16777619u;
        }
    }
    return h;
}

static uint32_t region_signal(const uint16_t *px, int x0, int y0, int x1, int y1)
{
    uint64_t sum = 0;
    for (int y = y0; y < y1; ++y) {
        for (int x = x0; x < x1; ++x) {
            uint16_t v = px[y * FW + x];
            int r = (v >> 11) & 31;
            int g = (v >> 5) & 63;
            int b = v & 31;
            (void)r;
            if (g > b + 2) {
                sum += (uint64_t)(g - b);
            }
        }
    }
    return (uint32_t)sum;
}

static uint64_t frame_luma(const uint16_t *px)
{
    uint64_t sum = 0;
    for (size_t i = 0; i < (size_t)FW * FH; ++i) {
        uint16_t v = px[i];
        int r = (v >> 11) & 31;
        int g = (v >> 5) & 63;
        int b = v & 31;
        sum += (uint64_t)(r * 8 + g * 4 + b * 8);
    }
    return sum;
}

static int nonblack(const uint16_t *px)
{
    int n = 0;
    for (size_t i = 0; i < (size_t)FW * FH; ++i) {
        if (px[i] != 0u) {
            ++n;
        }
    }
    return n;
}

/* Demo/live packet helper matching tools/standby_harness.c. */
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
    (void)av_live_set_packet(&pkt, sizeof(pkt), g_clock);
}

/* ------------------------------------------------------------------------- */
/* Scenarios                                                                 */
/* ------------------------------------------------------------------------- */

static void scenario_boot_timeline(void)
{
    fresh_begin();
    bool d0 = render_once();
    printf("EV boot clock=%u drew=%d boot=%d screen=%d luma=%llu nonblack=%d hash=%08x\n",
           g_clock, d0 ? 1 : 0, state_int("boot", -1), state_int("screen", -1),
           (unsigned long long)frame_luma(g_presented), nonblack(g_presented),
           frame_hash(g_presented));
    for (int i = 0; i < 44; ++i) {
        bool d = step();
        printf("EV boot clock=%u drew=%d boot=%d screen=%d luma=%llu nonblack=%d hash=%08x\n",
               g_clock, d ? 1 : 0, state_int("boot", -1), state_int("screen", -1),
               (unsigned long long)frame_luma(g_presented), nonblack(g_presented),
               frame_hash(g_presented));
    }
}

static void scenario_boot_skip(void)
{
    fresh_begin();
    (void)render_once();
    for (int i = 0; i < 8; ++i) {
        (void)step();
    }
    pointer(true, 120, 250);
    bool d = step();
    printf("EV bootskip event=press clock=%u drew=%d boot=%d screen=%d luma=%llu nonblack=%d\n",
           g_clock, d ? 1 : 0, state_int("boot", -1), state_int("screen", -1),
           (unsigned long long)frame_luma(g_presented), nonblack(g_presented));
    pointer(false, 120, 250);
    d = step();
    printf("EV bootskip event=release clock=%u drew=%d boot=%d screen=%d pointer_down=%d\n",
           g_clock, d ? 1 : 0, state_int("boot", -1), state_int("screen", -1),
           state_int("pointer_down", -1));
    pointer(true, 240, 240);
    d = step();
    printf("EV bootskip event=next_tap_hold clock=%u drew=%d screen=%d\n",
           g_clock, d ? 1 : 0, state_int("screen", -1));
    pointer(false, 240, 240);
    d = step();
    printf("EV bootskip event=next_tap_release clock=%u drew=%d screen=%d\n",
           g_clock, d ? 1 : 0, state_int("screen", -1));
}

static void scenario_boot_ai_skip(void)
{
    fresh_begin();
    (void)render_once();
    av_voice_test_inject_button(true);
    int skip_at = -1;
    for (int i = 0; i < 8; ++i) {
        bool d = step();
        int boot = state_int("boot", -1);
        if (boot == 0 && skip_at < 0) {
            skip_at = (int)g_clock;
        }
        printf("EV bootai event=hold clock=%u drew=%d boot=%d screen=%d\n",
               g_clock, d ? 1 : 0, boot, state_int("screen", -1));
    }
    av_voice_test_inject_button(false);
    for (int i = 0; i < 5; ++i) {
        (void)step();
    }
    printf("EV bootai event=skip_done skip_clock=%d screen=%d recording=%d\n",
           skip_at, state_int("screen", -1), av_voice_recording() ? 1 : 0);
    /* Fresh short press/release should now open AGENTS (screen 5). */
    av_voice_test_inject_button(true);
    for (int i = 0; i < 4; ++i) {
        (void)step();
    }
    av_voice_test_inject_button(false);
    for (int i = 0; i < 5; ++i) {
        (void)step();
    }
    printf("EV bootai event=next_tap clock=%u screen=%d recording=%d\n",
           g_clock, state_int("screen", -1), av_voice_recording() ? 1 : 0);
}

static void breath_run(const char *name, int samples)
{
    for (int i = 0; i < samples; ++i) {
        bool d = step();
        printf("EV breath name=%s clock=%u drew=%d screen=%d metric=%u topbar=%08x full=%08x\n",
               name, g_clock, d ? 1 : 0, state_int("screen", -1),
               region_signal(g_presented, 300, 15, 450, 70),
               region_hash(g_presented, 300, 15, 450, 70),
               frame_hash(g_presented));
    }
}

static void scenario_breath_main(void)
{
    fresh_ready();
    push_live(AV_PHASE_NORMAL, 68, 41, 52, 20 * 3600 + 25 * 60, 8040, 72, 72);
    for (int i = 0; i < 20; ++i) {
        (void)step();
    }
    printf("EV breath_start name=main clock=%u screen=%d\n", g_clock,
           state_int("screen", -1));
    breath_run("main", 150);
}

static void scenario_breath_hub(void)
{
    fresh_ready();
    swipe_down();
    for (int i = 0; i < 12; ++i) {
        (void)step();
    }
    push_live(AV_PHASE_NORMAL, 68, 41, 52, 20 * 3600 + 25 * 60, 8040, 72, 72);
    for (int i = 0; i < 15; ++i) {
        (void)step();
    }
    printf("EV breath_start name=hub clock=%u screen=%d\n", g_clock,
           state_int("screen", -1));
    breath_run("hub", 150);
}

static void scenario_breath_detail(void)
{
    fresh_ready();
    tap_xy(240, 240);
    for (int i = 0; i < 8; ++i) {
        (void)step();
    }
    push_live(AV_PHASE_NORMAL, 68, 41, 52, 20 * 3600 + 25 * 60, 8040, 72, 72);
    for (int i = 0; i < 15; ++i) {
        (void)step();
    }
    printf("EV breath_start name=detail clock=%u screen=%d\n", g_clock,
           state_int("screen", -1));
    breath_run("detail", 150);
}

static void stuck_run(const char *name, bool second_packet)
{
    fresh_ready();
    push_live(AV_PHASE_NORMAL, 50, 41, 52, 20 * 3600 + 25 * 60, 8040, 72, 72);
    for (int i = 0; i < 25; ++i) {
        (void)step();
    }
    if (second_packet) {
        push_live(AV_PHASE_NORMAL, 80, 41, 52, 20 * 3600 + 25 * 60, 8040, 72, 72);
    }
    bool d = step();
    printf("EV stuck name=%s event=trigger clock=%u drew=%d screen=%d\n",
           name, g_clock, d ? 1 : 0, state_int("screen", -1));
    pointer(true, 240, 300);
    d = step();
    pointer(true, 240, 240);
    d = step();
    pointer(true, 240, 180);
    d = step();
    pointer(false, 240, 180);
    d = step();
    printf("EV stuck name=%s event=arrived clock=%u drew=%d screen=%d\n",
           name, g_clock, d ? 1 : 0, state_int("screen", -1));
    for (int i = 0; i < 90; ++i) {
        d = step();
        printf("EV stuck name=%s i=%d clock=%u drew=%d screen=%d hash=%08x\n",
               name, i, g_clock, d ? 1 : 0, state_int("screen", -1),
               frame_hash(g_presented));
    }
}

static void scenario_stuck_anim(void)
{
    stuck_run("stuck", true);
}

static void scenario_stuck_control(void)
{
    stuck_run("control", false);
}

static void run_hold(int hold_ticks)
{
    fresh_ready();
    swipe_down();
    for (int i = 0; i < 8; ++i) {
        (void)step();
    }
    int scr0 = state_int("screen", -1);
    pointer(true, 128, 150);
    int changed_at = -1;
    for (int i = 1; i <= hold_ticks; ++i) {
        (void)step();
        int sc = state_int("screen", -1);
        if (sc != scr0 && changed_at < 0) {
            changed_at = i;
        }
    }
    int before_release = state_int("screen", -1);
    pointer(false, 128, 150);
    (void)step();
    printf("EV hold N=%d scr0=%d changed_at=%d before_release=%d after_release=%d clock=%u\n",
           hold_ticks, scr0, changed_at, before_release,
           state_int("screen", -1), g_clock);
}

static void scenario_gesture_hold(void)
{
    const int ns[] = { 1, 14, 15, 16, 17, 18 };
    for (size_t i = 0; i < sizeof(ns) / sizeof(ns[0]); ++i) {
        run_hold(ns[i]);
        shutdown_state();
    }
}

static void scenario_preview_threshold(void)
{
    fresh_ready();
    pointer(true, 240, 240);
    (void)step();
    uint32_t hP = frame_hash(g_presented);
    pointer(true, 249, 240);
    (void)step();
    uint32_t h9 = frame_hash(g_presented);
    pointer(true, 250, 240);
    (void)step();
    uint32_t h10 = frame_hash(g_presented);
    printf("EV preview event=threshold clock=%u dx9_same=%d dx10_same=%d\n",
           g_clock, h9 == hP ? 1 : 0, h10 == hP ? 1 : 0);
    pointer(false, 250, 240);
    (void)step();
    printf("EV preview event=after_release clock=%u screen=%d pointer_down=%d\n",
           g_clock, state_int("screen", -1), state_int("pointer_down", -1));
}

static void scenario_preview_long(void)
{
    fresh_ready();
    pointer(true, 240, 240);
    (void)step();
    uint32_t hP = frame_hash(g_presented);
    pointer(true, 258, 240);
    (void)step();
    uint32_t hM = frame_hash(g_presented);
    int lp_clock = -1;
    for (int i = 0; i < 24; ++i) {
        (void)step();
        int sc = state_int("screen", -1);
        if (sc != 0 && lp_clock < 0) {
            lp_clock = (int)g_clock;
        }
    }
    printf("EV preview event=long dx=18 preview_diff=%d lp_clock=%d elapsed=%d screen=%d pointer_down=%d\n",
           hM != hP ? 1 : 0, lp_clock, lp_clock > 0 ? lp_clock - 36 : -1,
           state_int("screen", -1), state_int("pointer_down", -1));
    pointer(false, 258, 240);
    (void)step();
    printf("EV preview event=long_release screen=%d\n", state_int("screen", -1));
}

static void scenario_preview_long24(void)
{
    fresh_ready();
    pointer(true, 240, 240);
    (void)step();
    uint32_t hP = frame_hash(g_presented);
    pointer(true, 264, 240);
    (void)step();
    uint32_t hM = frame_hash(g_presented);
    int lp_clock = -1;
    int seen = 0;
    for (int i = 0; i < 24; ++i) {
        (void)step();
        int sc = state_int("screen", -1);
        if (sc != 0) {
            seen = 1;
            if (lp_clock < 0) {
                lp_clock = (int)g_clock;
            }
        }
    }
    printf("EV preview event=long24 dx=24 preview_diff=%d lp_clock=%d screen_during_hold=%d pointer_down=%d\n",
           hM != hP ? 1 : 0, lp_clock, seen,
           state_int("pointer_down", -1));
    pointer(false, 264, 240);
    (void)step();
    printf("EV preview event=long24_release screen=%d\n", state_int("screen", -1));
}

static void run_drift(int mode)
{
    fresh_ready();
    swipe_down();
    tap_xy(128, 150);
    for (int i = 0; i < 8; ++i) {
        (void)step();
    }
    int b0 = state_int("brightness", -1);
    int scr = state_int("screen", -1);
    pointer(true, 295, 156);
    (void)step();
    if (mode == 1) {
        pointer(true, 305, 156);
        (void)step();
    }
    pointer(false, mode == 1 ? 305 : 295, 156);
    (void)step();
    printf("EV drift mode=%s scr=%d b0=%d b1=%d clock=%u\n",
           mode == 1 ? "drift" : "control", scr, b0,
           state_int("brightness", -1), g_clock);
}

static void scenario_drift_adjust(void)
{
    run_drift(0);
    shutdown_state();
    run_drift(1);
}

static void scenario_frame_main(void)
{
    fresh_ready();
    for (int i = 0; i < 10; ++i) {
        (void)step();
    }
    dump_frame("main");
}

static void scenario_gutter_adjust(void)
{
    fresh_ready();
    swipe_down();
    tap_xy(128, 150);
    for (int i = 0; i < 8; ++i) {
        (void)step();
    }
    int b0 = state_int("brightness", -1);
    pointer(true, 298, 156);
    (void)step();
    pointer(false, 298, 156);
    (void)step();
    int b1 = state_int("brightness", -1);
    pointer(true, 302, 156);
    (void)step();
    pointer(false, 302, 156);
    (void)step();
    int b2 = state_int("brightness", -1);
    printf("EV gutter scr=%d b0=%d b1=%d b2=%d\n",
           state_int("screen", -1), b0, b1, b2);
}

static void scenario_swipe_settle(void)
{
    fresh_ready();
    for (int i = 0; i < 10; ++i) {
        (void)step();
    }
    uint32_t hbase = frame_hash(g_presented);
    printf("EV settle label=base clock=%u hash=%08x luma=%llu\n",
           g_clock, hbase, (unsigned long long)frame_luma(g_presented));
    shutdown_state();

    int dxs[2] = { -47, -48 };
    for (int k = 0; k < 2; ++k) {
        int dx = dxs[k];
        fresh_ready();
        pointer(true, 240, 240);
        bool d = step();
        int c_press = (int)g_clock;
        pointer(true, 240 + dx, 240);
        d = step();
        uint32_t hdrag = frame_hash(g_presented);
        printf("EV settle dx=%d event=drag clock=%u drew=%d dragged_hash_diff=%d\n",
               dx, g_clock, d ? 1 : 0, hdrag != hbase ? 1 : 0);
        pointer(false, 240 + dx, 240);
        d = step();
        printf("EV settle dx=%d event=release clock=%u drew=%d hash=%08x\n",
               dx, g_clock, d ? 1 : 0, frame_hash(g_presented));
        int settle_frames = 0;
        for (int i = 0; i < 7; ++i) {
            d = step();
            if (d) {
                settle_frames++;
            }
            printf("EV settle dx=%d event=post i=%d clock=%u drew=%d screen=%d hash=%08x eq_base=%d\n",
                   dx, i, g_clock, d ? 1 : 0, state_int("screen", -1),
                   frame_hash(g_presented),
                   frame_hash(g_presented) == hbase ? 1 : 0);
        }
        printf("EV settle dx=%d summary press_clock=%d final_clock=%u settle_draws=%d final_eq_base=%d\n",
               dx, c_press, g_clock, settle_frames,
               frame_hash(g_presented) == hbase ? 1 : 0);
        shutdown_state();
    }
}

static const char *g_out_dir;

static void dump_frame(const char *name)
{
    if (g_out_dir == NULL || g_out_dir[0] == '\0') {
        return;
    }
    char path[512];
    snprintf(path, sizeof(path), "%s/%s.rgb", g_out_dir, name);
    FILE *f = fopen(path, "wb");
    if (f) {
        fwrite(g_presented, sizeof(uint16_t), (size_t)FW * FH, f);
        fclose(f);
    }
}

static void scenario_transition_fade(void)
{
    fresh_ready();
    printf("EV fade event=before clock=%u screen=%d luma=%llu\n",
           g_clock, state_int("screen", -1),
           (unsigned long long)frame_luma(g_presented));
    pointer(true, 240, 240);
    (void)step();
    printf("EV fade event=press clock=%u screen=%d luma=%llu\n",
           g_clock, state_int("screen", -1),
           (unsigned long long)frame_luma(g_presented));
    pointer(false, 240, 240);
    (void)step();
    printf("EV fade event=release clock=%u screen=%d luma=%llu\n",
           g_clock, state_int("screen", -1),
           (unsigned long long)frame_luma(g_presented));
    dump_frame("fade_clock38");
    for (int i = 0; i < 8; ++i) {
        bool d = step();
        printf("EV fade event=post i=%d clock=%u drew=%d screen=%d luma=%llu\n",
               i, g_clock, d ? 1 : 0, state_int("screen", -1),
               (unsigned long long)frame_luma(g_presented));
        if (g_clock == 43) {
            dump_frame("fade_clock43");
        }
        if (g_clock == 45) {
            dump_frame("fade_clock45");
        }
    }
}

static void scenario_hub_swipe(void)
{
    fresh_ready();
    swipe_down();
    for (int i = 0; i < 8; ++i) {
        (void)step();
    }
    uint32_t h0 = frame_hash(g_presented);
    pointer(true, 320, 300);
    (void)step();
    pointer(true, 200, 300);
    (void)step();
    uint32_t hdrag = frame_hash(g_presented);
    pointer(false, 200, 300);
    (void)step();
    uint32_t hrel = frame_hash(g_presented);
    bool d2 = step();
    printf("EV hubswipe screen=%d drag_same=%d rel_diff=%d next_drew=%d next_same_rel=%d\n",
           state_int("screen", -1), hdrag == h0 ? 1 : 0, hrel != h0 ? 1 : 0,
           d2 ? 1 : 0, frame_hash(g_presented) == hrel ? 1 : 0);
}

static void scenario_standby_touch_wake(void)
{
    fresh_ready();
    goto_manual_sleep();
    for (int i = 0; i < 4; ++i) {
        (void)step();
    }
    printf("EV wake mode=touch event=asleep clock=%u power=%d screen=%d brightness=%d luma=%llu nonblack=%d\n",
           g_clock, state_int("power", -1), state_int("screen", -1),
           state_int("brightness", -1),
           (unsigned long long)frame_luma(g_presented), nonblack(g_presented));
    pointer(true, 240, 240);
    bool d = step();
    printf("EV wake mode=touch event=press clock=%u drew=%d power=%d screen=%d brightness=%d luma=%llu pointer_down=%d\n",
           g_clock, d ? 1 : 0, state_int("power", -1), state_int("screen", -1),
           state_int("brightness", -1),
           (unsigned long long)frame_luma(g_presented), state_int("pointer_down", -1));
    pointer(false, 240, 240);
    d = step();
    printf("EV wake mode=touch event=release clock=%u drew=%d power=%d screen=%d luma=%llu\n",
           g_clock, d ? 1 : 0, state_int("power", -1), state_int("screen", -1),
           (unsigned long long)frame_luma(g_presented));
    for (int i = 0; i < 6; ++i) {
        d = step();
        printf("EV wake mode=touch event=post i=%d clock=%u drew=%d luma=%llu\n",
               i, g_clock, d ? 1 : 0,
               (unsigned long long)frame_luma(g_presented));
    }
}

static void scenario_standby_ai_wake(void)
{
    fresh_ready();
    goto_manual_sleep();
    for (int i = 0; i < 4; ++i) {
        (void)step();
    }
    printf("EV wake mode=ai event=asleep clock=%u power=%d screen=%d brightness=%d\n",
           g_clock, state_int("power", -1), state_int("screen", -1),
           state_int("brightness", -1));
    av_voice_test_inject_button(true);
    int wake_after = -1;
    for (int i = 1; i <= 8; ++i) {
        bool d = step();
        if (state_int("power", -1) == 0 && wake_after < 0) {
            wake_after = i;
        }
        printf("EV wake mode=ai event=hold i=%d clock=%u drew=%d power=%d screen=%d brightness=%d luma=%llu\n",
               i, g_clock, d ? 1 : 0, state_int("power", -1),
               state_int("screen", -1), state_int("brightness", -1),
               (unsigned long long)frame_luma(g_presented));
        if (wake_after > 0 && i >= wake_after + 1) {
            break;
        }
    }
    av_voice_test_inject_button(false);
    for (int i = 0; i < 4; ++i) {
        (void)step();
    }
    printf("EV wake mode=ai event=release wake_after=%d clock=%u power=%d screen=%d recording=%d\n",
           wake_after, g_clock, state_int("power", -1), state_int("screen", -1),
           av_voice_recording() ? 1 : 0);
}

static void scenario_standby_auto_wake(void)
{
    fresh_ready();
    while (g_clock < 1832u) {
        step_no_render();
    }
    printf("EV wake mode=auto event=asleep clock=%u power=%d screen=%d auto=%d brightness=%d\n",
           g_clock, state_int("power", -1), state_int("screen", -1),
           state_int("standby_auto", -1), state_int("brightness", -1));
    pointer(true, 240, 240);
    bool d = step();
    printf("EV wake mode=auto event=press clock=%u drew=%d power=%d screen=%d brightness=%d pointer_down=%d\n",
           g_clock, d ? 1 : 0, state_int("power", -1), state_int("screen", -1),
           state_int("brightness", -1), state_int("pointer_down", -1));
    pointer(false, 240, 240);
    d = step();
    printf("EV wake mode=auto event=release clock=%u drew=%d power=%d screen=%d\n",
           g_clock, d ? 1 : 0, state_int("power", -1), state_int("screen", -1));
    /* Next fresh tap must work (wake press/release swallowed). */
    pointer(true, 240, 240);
    (void)step();
    pointer(false, 240, 240);
    d = step();
    printf("EV wake mode=auto event=next_tap clock=%u screen=%d\n",
           g_clock, state_int("screen", -1));
}

int main(int argc, char **argv)
{
    if (argc < 2) {
        fprintf(stderr, "usage: v27_harness <scenario> [output_dir]\n");
        return 2;
    }
    const char *s = argv[1];
    if (argc >= 3) {
        g_out_dir = argv[2];
    }
    if (strcmp(s, "boot_timeline") == 0) {
        scenario_boot_timeline();
    } else if (strcmp(s, "boot_skip") == 0) {
        scenario_boot_skip();
    } else if (strcmp(s, "boot_ai_skip") == 0) {
        scenario_boot_ai_skip();
    } else if (strcmp(s, "breath_main") == 0) {
        scenario_breath_main();
    } else if (strcmp(s, "breath_hub") == 0) {
        scenario_breath_hub();
    } else if (strcmp(s, "breath_detail") == 0) {
        scenario_breath_detail();
    } else if (strcmp(s, "stuck_anim") == 0) {
        scenario_stuck_anim();
    } else if (strcmp(s, "stuck_control") == 0) {
        scenario_stuck_control();
    } else if (strcmp(s, "gesture_hold") == 0) {
        scenario_gesture_hold();
    } else if (strcmp(s, "preview_threshold") == 0) {
        scenario_preview_threshold();
    } else if (strcmp(s, "preview_long") == 0) {
        scenario_preview_long();
    } else if (strcmp(s, "preview_long24") == 0) {
        scenario_preview_long24();
    } else if (strcmp(s, "drift_adjust") == 0) {
        scenario_drift_adjust();
    } else if (strcmp(s, "gutter_adjust") == 0) {
        scenario_gutter_adjust();
    } else if (strcmp(s, "frame_main") == 0) {
        scenario_frame_main();
    } else if (strcmp(s, "swipe_settle") == 0) {
        scenario_swipe_settle();
    } else if (strcmp(s, "transition_fade") == 0) {
        scenario_transition_fade();
    } else if (strcmp(s, "hub_swipe") == 0) {
        scenario_hub_swipe();
    } else if (strcmp(s, "standby_touch_wake") == 0) {
        scenario_standby_touch_wake();
    } else if (strcmp(s, "standby_ai_wake") == 0) {
        scenario_standby_ai_wake();
    } else if (strcmp(s, "standby_auto_wake") == 0) {
        scenario_standby_auto_wake();
    } else {
        fprintf(stderr, "unknown scenario: %s\n", s);
        return 2;
    }
    shutdown_state();
    return 0;
}
