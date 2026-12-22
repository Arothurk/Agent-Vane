// A4 full-frame host harness: renders representative Token Dial v0.4 frames
// through the real Raylib Lite Engine host renderer (RGB565), records pixel
// hash, DrawPixel calls and timing. Frozen screen sources are identical for
// baseline and optimized av_font.c/av_draw.c A/B runs.
#define _CRT_SECURE_NO_WARNINGS
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "raylib_lite_raylib.h"
#include "raylib_lite_host_video.h"
#include "av_theme.h"
#include "av_ui_state.h"
#include "av_main_screen.h"
#include "av_detail_screen.h"
#include "av_hub_screen.h"
#include "av_power_view.h"

extern unsigned long a4_drawpixel_calls;

#define W 480
#define H 480

static uint16_t g_fb[W * H];

extern int QueryPerformanceFrequency(long long *freq);
extern int QueryPerformanceCounter(long long *count);

static double now_ms(void)
{
    static long long freq;
    static int init;
    if (!init) {
        QueryPerformanceFrequency(&freq);
        init = 1;
    }
    long long c = 0;
    QueryPerformanceCounter(&c);
    return (double)c * 1000.0 / (double)freq;
}

static uint64_t fnv1a64(const void *data, size_t n)
{
    const uint8_t *p = (const uint8_t *)data;
    uint64_t h = 1469598103934665603ULL;
    for (size_t i = 0; i < n; ++i) {
        h ^= p[i];
        h *= 1099511628211ULL;
    }
    return h;
}

static av_game_view_t make_view(av_provider_t prov, av_phase_t phase)
{
    av_game_view_t v;
    memset(&v, 0, sizeof(v));
    v.provider = prov;
    v.phase = phase;
    v.demo = true;
    v.battery_soc = 82;
    v.on_battery = false;
    v.charging = false;
    strcpy(v.reset_clock, "22:40");
    strcpy(v.week_reset_clock, "MON 00:00");
    switch (prov) {
    case AV_PROVIDER_CODEX:
        v.hero_left_pct = 78;
        v.week_left_pct = 67;
        v.eta_minutes = 35;
        v.reset_seconds = 11528;
        strcpy(v.reset_clock, "23:38");
        break;
    case AV_PROVIDER_OPENCODE:
        v.hero_left_pct = 62;
        v.week_left_pct = 70;
        v.eta_minutes = 41;
        v.reset_seconds = 11108;
        strcpy(v.reset_clock, "23:31");
        break;
    case AV_PROVIDER_CLAUDE:
    default:
        v.hero_left_pct = 64;
        v.week_left_pct = 41;
        v.eta_minutes = 23;
        v.reset_seconds = 8048;
        strcpy(v.reset_clock, "22:40");
        break;
    }
    switch (phase) {
    case AV_PHASE_PACE:
        v.hero_left_pct = 52;
        v.eta_minutes = 40;
        v.reset_seconds = 11408;
        strcpy(v.reset_clock, "23:36");
        break;
    case AV_PHASE_WARN80:
        v.hero_left_pct = 20;
        v.eta_minutes = 28;
        v.reset_seconds = 8048;
        strcpy(v.reset_clock, "22:40");
        break;
    case AV_PHASE_CRIT95:
        v.hero_left_pct = 5;
        v.eta_minutes = 7;
        v.reset_seconds = 1088;
        strcpy(v.reset_clock, "20:44");
        break;
    case AV_PHASE_OVER:
        v.hero_left_pct = 0;
        v.week_left_pct = 41;
        v.eta_minutes = -1;
        v.overage_pct = 4;
        v.reset_seconds = 8048;
        strcpy(v.reset_clock, "22:40");
        break;
    case AV_PHASE_STALE:
        v.hero_left_pct = 64;
        v.age_minutes = 32;
        break;
    case AV_PHASE_OFFLINE:
        v.hero_left_pct = 64;
        v.age_minutes = 5;
        break;
    case AV_PHASE_UNPAIRED:
        v.hero_left_pct = -1;
        v.week_left_pct = 0;
        v.eta_minutes = -1;
        v.overage_pct = 0;
        v.reset_seconds = 0;
        v.age_minutes = 0;
        strcpy(v.reset_clock, "--:--");
        strcpy(v.week_reset_clock, "--:--");
        break;
    case AV_PHASE_NORMAL:
    case AV_PHASE_DEMO:
    default:
        break;
    }
    return v;
}

typedef enum {
    DRAW_MAIN = 0,
    DRAW_DETAIL,
    DRAW_HUB,
    DRAW_SUBPAGE,
    DRAW_POWER
} draw_kind_t;

typedef struct {
    const char *name;
    draw_kind_t kind;
    av_ui_state_t ui;
    av_game_view_t view;
    uint32_t tick;
    int iters;
} scenario_t;

static void draw_scenario(const scenario_t *s)
{
    switch (s->kind) {
    case DRAW_DETAIL:
        av_detail_draw(&s->ui, &s->view, s->tick);
        break;
    case DRAW_HUB:
        av_hub_draw_ui(&s->ui, s->tick);
        break;
    case DRAW_SUBPAGE:
        av_subpage_draw_ui(&s->ui, s->tick);
        break;
    case DRAW_POWER:
        av_power_draw(&s->ui, &s->view, s->tick);
        break;
    case DRAW_MAIN:
    default:
        av_main_screen_draw_ui(&s->ui, &s->view, s->tick);
        break;
    }
}

static void render_once(const scenario_t *s, int reset_anim)
{
    if (reset_anim) {
        av_main_screen_reset();
    }
    raylib_lite_host_video_set_target(g_fb, W, W, W);
    BeginDrawing();
    ClearBackground(AV_COL_VOID);
    draw_scenario(s);
    EndDrawing();
    raylib_lite_host_video_clear_target();
}

int main(int argc, char **argv)
{
    const char *tag = argc > 1 ? argv[1] : "run";
    const char *json_path = argc > 2 ? argv[2] : NULL;
    const char *raw_path = argc > 3 ? argv[3] : NULL;

    av_ui_state_t ui_en;
    av_ui_state_init(&ui_en);
    av_ui_state_t ui_zh = ui_en;
    ui_zh.lang = AV_LANG_ZH;
    av_ui_state_t ui_large = ui_en;
    ui_large.large_type = true;
    av_ui_state_t ui_lowbatt = ui_en;
    ui_lowbatt.battery_demo = AV_BATT_DEMO_4;

    av_ui_state_t ui_detail = ui_en;
    ui_detail.screen = AV_UI_DETAIL;
    ui_detail.tab = AV_TAB_PULSE;
    av_ui_state_t ui_ledger = ui_detail;
    ui_ledger.tab = AV_TAB_LEDGER;
    av_ui_state_t ui_log_zh = ui_detail;
    ui_log_zh.tab = AV_TAB_LOG;
    ui_log_zh.lang = AV_LANG_ZH;
    av_ui_state_t ui_detail_zh = ui_detail;
    ui_detail_zh.lang = AV_LANG_ZH;

    av_ui_state_t ui_hub = ui_en;
    ui_hub.screen = AV_UI_HUB;
    ui_hub.hub_row = 0;
    av_ui_state_t ui_hub3_zh = ui_hub;
    ui_hub3_zh.hub_row = 3;
    ui_hub3_zh.lang = AV_LANG_ZH;
    av_ui_state_t ui_hub5 = ui_hub;
    ui_hub5.hub_row = 5;

    av_ui_state_t ui_sub_disp = ui_en;
    ui_sub_disp.screen = AV_UI_SUBPAGE;
    ui_sub_disp.subpage = AV_SUB_DISPLAY;
    ui_sub_disp.sub_row = 0;
    av_ui_state_t ui_sub_sound = ui_sub_disp;
    ui_sub_sound.subpage = AV_SUB_SOUND;
    ui_sub_sound.sub_row = 1;
    av_ui_state_t ui_sub_sys_zh = ui_sub_disp;
    ui_sub_sys_zh.subpage = AV_SUB_SYSTEM;
    ui_sub_sys_zh.sub_row = 2;
    ui_sub_sys_zh.lang = AV_LANG_ZH;

    av_ui_state_t ui_aod = ui_en;
    ui_aod.power = AV_POWER_AOD;
    av_ui_state_t ui_dim = ui_en;
    ui_dim.power = AV_POWER_DIM;
    av_ui_state_t ui_sleep = ui_en;
    ui_sleep.power = AV_POWER_SLEEP;

    av_game_view_t v_normal = make_view(AV_PROVIDER_CLAUDE, AV_PHASE_NORMAL);
    av_game_view_t v_warn = make_view(AV_PROVIDER_CLAUDE, AV_PHASE_WARN80);
    av_game_view_t v_crit = make_view(AV_PROVIDER_CLAUDE, AV_PHASE_CRIT95);
    av_game_view_t v_over = make_view(AV_PROVIDER_CLAUDE, AV_PHASE_OVER);
    av_game_view_t v_stale = make_view(AV_PROVIDER_CLAUDE, AV_PHASE_STALE);
    av_game_view_t v_unpaired = make_view(AV_PROVIDER_CLAUDE, AV_PHASE_UNPAIRED);
    av_game_view_t v_codex = make_view(AV_PROVIDER_CODEX, AV_PHASE_NORMAL);

    scenario_t sc[] = {
        { .name = "main_normal_en", .kind = DRAW_MAIN, .ui = ui_en, .view = v_normal, .tick = 30, .iters = 400 },
        { .name = "main_normal_zh", .kind = DRAW_MAIN, .ui = ui_zh, .view = v_normal, .tick = 30, .iters = 400 },
        { .name = "main_large_en", .kind = DRAW_MAIN, .ui = ui_large, .view = v_normal, .tick = 30, .iters = 300 },
        { .name = "main_warn80_en", .kind = DRAW_MAIN, .ui = ui_en, .view = v_warn, .tick = 30, .iters = 300 },
        { .name = "main_crit95_en", .kind = DRAW_MAIN, .ui = ui_en, .view = v_crit, .tick = 30, .iters = 300 },
        { .name = "main_over_en", .kind = DRAW_MAIN, .ui = ui_en, .view = v_over, .tick = 30, .iters = 200 },
        { .name = "main_stale_en", .kind = DRAW_MAIN, .ui = ui_en, .view = v_stale, .tick = 30, .iters = 250 },
        { .name = "main_lowbatt_en", .kind = DRAW_MAIN, .ui = ui_lowbatt, .view = v_normal, .tick = 30, .iters = 300 },
        { .name = "main_unpaired_en", .kind = DRAW_MAIN, .ui = ui_en, .view = v_unpaired, .tick = 30, .iters = 300 },
        { .name = "main_codex_en", .kind = DRAW_MAIN, .ui = ui_en, .view = v_codex, .tick = 30, .iters = 300 },
        { .name = "detail_pulse_en", .kind = DRAW_DETAIL, .ui = ui_detail, .view = v_normal, .tick = 30, .iters = 300 },
        { .name = "detail_ledger_en", .kind = DRAW_DETAIL, .ui = ui_ledger, .view = v_normal, .tick = 30, .iters = 300 },
        { .name = "detail_log_zh", .kind = DRAW_DETAIL, .ui = ui_log_zh, .view = v_normal, .tick = 30, .iters = 250 },
        { .name = "detail_pulse_zh", .kind = DRAW_DETAIL, .ui = ui_detail_zh, .view = v_normal, .tick = 30, .iters = 250 },
        { .name = "hub_row0_en", .kind = DRAW_HUB, .ui = ui_hub, .view = v_normal, .tick = 30, .iters = 300 },
        { .name = "hub_row3_zh", .kind = DRAW_HUB, .ui = ui_hub3_zh, .view = v_normal, .tick = 30, .iters = 250 },
        { .name = "hub_row5_en", .kind = DRAW_HUB, .ui = ui_hub5, .view = v_normal, .tick = 30, .iters = 300 },
        { .name = "subpage_display_en", .kind = DRAW_SUBPAGE, .ui = ui_sub_disp, .view = v_normal, .tick = 30, .iters = 300 },
        { .name = "subpage_sound_en", .kind = DRAW_SUBPAGE, .ui = ui_sub_sound, .view = v_normal, .tick = 30, .iters = 300 },
        { .name = "subpage_system_zh", .kind = DRAW_SUBPAGE, .ui = ui_sub_sys_zh, .view = v_normal, .tick = 30, .iters = 250 },
        { .name = "aod_normal_en", .kind = DRAW_POWER, .ui = ui_aod, .view = v_normal, .tick = 30, .iters = 300 },
        { .name = "aod_stale_en", .kind = DRAW_POWER, .ui = ui_aod, .view = v_stale, .tick = 30, .iters = 250 },
        { .name = "dim_normal_en", .kind = DRAW_POWER, .ui = ui_dim, .view = v_normal, .tick = 30, .iters = 300 },
        { .name = "sleep_en", .kind = DRAW_POWER, .ui = ui_sleep, .view = v_normal, .tick = 30, .iters = 500 },
    };
    const int nsc = (int)(sizeof(sc) / sizeof(sc[0]));

    InitWindow(W, H, "token_dial");
    FILE *rf = raw_path ? fopen(raw_path, "wb") : NULL;
    FILE *jf = json_path ? fopen(json_path, "w") : NULL;
    if (jf) {
        fprintf(jf, "{\n  \"tag\": \"%s\",\n  \"scenarios\": {\n", tag);
    }
    printf("%-24s %10s %12s %16s\n", "scenario", "frame_ms", "DrawPixel", "hash");
    for (int i = 0; i < nsc; ++i) {
        scenario_t *s = &sc[i];
        // Deterministic capture.
        av_main_screen_reset();
        a4_drawpixel_calls = 0;
        memset(g_fb, 0, sizeof(g_fb));
        render_once(s, 0);
        uint64_t hash = fnv1a64(g_fb, sizeof(g_fb));
        unsigned long calls = a4_drawpixel_calls;
        // Stability check: second render must match byte-for-byte.
        av_main_screen_reset();
        a4_drawpixel_calls = 0;
        memset(g_fb, 0x55, sizeof(g_fb));
        render_once(s, 0);
        uint64_t hash2 = fnv1a64(g_fb, sizeof(g_fb));
        unsigned long calls2 = a4_drawpixel_calls;
        if (hash != hash2 || calls != calls2) {
            fprintf(stderr, "UNSTABLE scenario %s hash %016llx/%016llx calls %lu/%lu\n",
                    s->name, (unsigned long long)hash, (unsigned long long)hash2,
                    calls, calls2);
            return 3;
        }
        if (rf) {
            fwrite(g_fb, 1, sizeof(g_fb), rf);
        }
        // Timing loop.
        double t0 = now_ms();
        for (int k = 0; k < s->iters; ++k) {
            render_once(s, 0);
        }
        double t1 = now_ms();
        double ms = (t1 - t0) / (double)s->iters;
        printf("%-24s %10.4f %12lu %016llx\n", s->name, ms, calls,
               (unsigned long long)hash);
        if (jf) {
            fprintf(jf,
                    "    \"%s\": {\"frame_ms\": %.6f, \"drawpixel_calls\": %lu, \"hash\": \"%016llx\", \"iters\": %d}%s\n",
                    s->name, ms, calls, (unsigned long long)hash, s->iters,
                    i + 1 < nsc ? "," : "");
        }
    }
    if (jf) {
        fprintf(jf, "  }\n}\n");
        fclose(jf);
    }
    if (rf) {
        fclose(rf);
    }
    CloseWindow();
    raylib_lite_host_video_shutdown();
    return 0;
}
