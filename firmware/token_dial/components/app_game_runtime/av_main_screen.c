// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.5 main RUNWAY dial screen (crisp vector + OFL font renderer).
 *
 * Layout (480x480, ring center 240/212, R146, stroke 16):
 *   - top bar   : "TOKEN DIAL // 01" (Mono 16, bone, left 34), "(dot) DEMO"
 *                 (sync disc + Mono 16, right 446) and, on battery only, a
 *                 vector battery glyph (18x11 + 3x5 nub) + percent left of DEMO.
 *   - dial      : 300-degree open ring (gap at bottom 60..120 deg), 15-degree
 *                 ticks outside the ring, animated sweep with 260 ms cubic
 *                 ease-out, state hatches for WARN80/CRIT95/OVER, 9 px signal
 *                 cap at the active arc end with a restrained breathing halo
 *                 glow (halo 26, fixed when reduce_motion is set).
 *   - inner text: provider (Mono 14/16, ash), hero digits (Rajdhani Bold
 *                 112/104/88, optically aligned with "%") + "%" (40/36) +
 *                 optional vector "~", LEFT (Mono 14 / CJK 14), ETA line
 *                 (EN: Rajdhani 26/28/30 normal, 36 large, brighter prefix;
 *                 ZH: CJK 18/20 prefix + Rajdhani 30/36 value + CJK 20/24
 *                 unit), WARN/CRIT subtext (Mono 12 / CJK 14), status pill
 *                 (Rajdhani Bold 20/22, min width 124, gradient fill or
 *                 gradient + 2 px signal stroke + hairline highlight).
 *   - below ring: RESET countdown -> clock with vector arrow (Rajdhani 24
 *                 normal / 28 large, label CJK 20/22), weekly 10-segment bar
 *                 (Mono 16/18, 18x14 normal or 19x16 large segments, ZH weekday
 *                 "周一" from the curated CJK table), low-battery pill
 *                 replacing the bottom hint when on battery and soc <= 5,
 *                 bottom hint at y_top 442 (Mono 12 / CJK 13).
 *
 * v0.4 additions: bilingual EN/ZH via AV_FACE_CJK, large-type layout,
 * battery demo indicator, reduce_motion snapping (arc transition and glow
 * breathing), and restrained card/glow material polish. v0.5 refines main
 * screen parity with the target (mixed-face ZH ETA, chip geometry/material,
 * vector reset arrow, week-row alignment, low-battery pill) while keeping
 * the legacy entry av_main_screen_draw() as an equivalent default-UI wrapper.
 *
 * v0.8 window lens: ui->lens selects the MAIN window (0=5H, 1=WK, 2=30D;
 * 30D without extra data falls back to 5H). A local av_game_view_t override
 * drives hero/ETA/reset from the selected window without mutating the caller
 * view; WK/30D show OUT — and a compact RESET countdown (no arrow/clock).
 * The provider suffix follows the lens and 2/3 dots between provider and
 * hero indicate the active window. All v0.7 geometry/colors are unchanged.
 *
 * v0.9 display themes + 30D toggle:
 *   - ui->show_30d == false disables the 30D lens (lens 2 falls back to 0)
 *     and draws only the 2 lens dots (5H / WK); provider suffix follows the
 *     resolved lens.
 *   - ui->accent_theme recolors the NORMAL/PACE cap + glow (the former
 *     AV_COL_SIGNAL positions) and the active lens dot via
 *     av_accent_color(); WARN/CRIT/OVER status colors and the fixed
 *     LIVE/DEMO top-bar dot colors are unchanged. Theme 0 (SIGNAL) matches
 *     the v0.8 cap/glow colors.
 *
 * All coordinates are static/stack only; animation state is a small static
 * struct, so the render path performs no heap allocation.
 */
#include <math.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../app_game/include/app_game.h"
#include "av_draw.h"
#include "av_font.h"
#include "av_motion.h"
#include "av_main_screen.h"
#include "av_theme.h"

/* ------------------------------------------------------------------------- */
/* Constants and UTF-8 glyphs (supported by the OFL font set)                */
/* ------------------------------------------------------------------------- */
#define MS_UTF8_MIDDOT "\xC2\xB7"
#define MS_UTF8_APPROX "\xE2\x89\x88"
#define MS_UTF8_EMDASH "\xE2\x80\x94"

/* Chinese labels: only characters present in av_ui_cjk_strings.txt. */
#define MS_ZH_LEFT "\xE5\x89\xA9\xE4\xBD\x99"                         /* 剩余 */
#define MS_ZH_CRUISE "\xE5\xB7\xA1\xE8\x88\xAA"                       /* 巡航 */
#define MS_ZH_OUT "\xE9\xA2\x84\xE8\xAE\xA1"                          /* 预计 */
#define MS_ZH_MIN "\xE5\x88\x86"                                      /* 分 */
#define MS_ZH_RESET "\xE9\x87\x8D\xE7\xBD\xAE"                        /* 重置 */
#define MS_ZH_WEEK "\xE5\x91\xA8"                                     /* 周 */
#define MS_ZH_WEEKDAY "\xE5\x91\xA8\xE4\xB8\x80"                      /* 周一 */
#define MS_ZH_WARN_SUB "\xE7\x95\x99\xE7\x82\xB9\xE4\xBD\x99\xE9\x87\x8F\xE3\x80\x82" /* 留点余量。 */
#define MS_ZH_CRIT_SUB "\xE7\x95\x99\xE7\x82\xB9\xE4\xBD\x99\xE9\x87\x8F\xEF\xBC\x8C\xE7\xAD\x89\xE9\x87\x8D\xE7\xBD\xAE\xE3\x80\x82" /* 留点余量，等重置。 */
#define MS_ZH_HINT "\xE7\x82\xB9\xE5\x87\xBB\xE7\x8A\xB6\xE6\x80\x81 \xC2\xB7 \xE6\xA8\xAA\xE6\xBB\x91\xE6\x9D\xA5\xE6\xBA\x90" /* 点击状态 · 横滑来源 */
#define MS_ZH_LOW_POWER "\xE4\xBD\x8E\xE7\x94\xB5\xE9\x87\x8F"        /* 低电量 */
#define MS_ZH_PLUG_IN "\xE8\xAF\xB7\xE6\x8F\x92\xE7\x94\xB5"          /* 请插电 */

#define MS_DEG2RAD (3.14159265358979323846f / 180.0f)
#define MS_TWO_PI 6.28318530717958647692f

enum {
    MS_ARC_STEPS = 8,                 /* 8 ticks @30 Hz = 267 ms (~260 ms) */
    MS_HERO_CAP_TOP = 146,            /* top of hero digit caps */
    MS_CHIP_H = 36,
    MS_CHIP_Y = 286,                  /* target capsule top (normal type) */
    MS_CHIP_Y_LARGE = 288,            /* target capsule top (large type) */
    MS_RESET_CAP_CY = 382,            /* visual cap center of reset row */
    MS_WEEK_CY_NORMAL = 424,          /* target week row center (normal) */
    MS_WEEK_CY_LARGE = 426,           /* target week row center (large) */
    MS_HINT_Y = 442,                  /* legacy constant; main hint removed in v0.7 */
    MS_LOW_BATT_Y = 434,              /* low-battery pill top (h=24 -> 458) */
    MS_LOW_BATT_H = 24,
    MS_TOPBAR_Y = 44,
    MS_PROVIDER_Y = 108,
    MS_AI_PILL_X = 34,
    MS_AI_PILL_Y = 432,
    MS_AI_PILL_W = 48,
    MS_AI_PILL_H = 24,
    MS_RING_INNER_R = AV_RING_R - AV_RING_W / 2, /* 140 */
    MS_SAFE_SIDE = 24,
    MS_WEEK_SEGMENTS = 10,
    MS_WEEK_SEG_W = 18,
    MS_WEEK_SEG_H = 14,
    MS_WEEK_SEG_GAP = 4,
    MS_ETA_GAP_PREFIX = 8,
    MS_ETA_GAP_UNIT = 3,
    MS_RESET_LABEL_GAP = 8,
    MS_RESET_ARROW_GAP = 10,
    MS_LIVE_BREATH_TICKS = 60,   /* 2 s @30 Hz LIVE dot breathing */
    MS_LIVE_BREATH_HALF = 30,
    MS_LIVE_DOT_ALPHA_MIN = 200, /* ~0.78 */
    MS_LIVE_DOT_ALPHA_MAX = 255,
    MS_LENS_DOT_CY = 133,        /* lens indicator row, between provider/hero */
    MS_LENS_DOT_R = 2,           /* 4 px diameter quiet beads */
    MS_LENS_DOT_PITCH = 10       /* center-to-center spacing */
};

typedef enum {
    MS_NORMAL = 0,
    MS_PACE,
    MS_WARN80,
    MS_CRIT95,
    MS_OVER,
    MS_STALE,
    MS_OFFLINE,
    MS_UNPAIRED
} ms_state_t;

typedef struct {
    Color arc;
    Color cap;
    Color digit;
    Color percent;
    Color eta_value;
    Color chip_fill;
    Color chip_fill_top;
    Color chip_stroke;
    Color chip_text;
    Color subtext;
    Color tick_minor;
    Color tick_major;
    Color week_fill;
    Color week_pct;
    Color week_clock;
    bool hatch;
    bool cap_enabled;
    bool ticks;
    bool double_ticks;
    bool dashed;
    bool chip_filled;
} ms_style_t;

/* Resolved per-frame UI configuration (defaults used when ui == NULL). */
typedef struct {
    av_ui_lang_t lang;
    bool zh;
    bool large;
    bool reduce_motion;
    int battery_soc;
    bool on_battery;
    bool charging;
    bool live;
    bool stale;
    bool show_30d;
    Color accent;
    const char *provider;
    uint8_t agent_count;
    uint8_t agent_running;
} ms_ui_t;

typedef struct {
    int hero_px;
    int pct_px;
    int tilde_w;
    int tilde_gap;
    int pct_gap;
    int hero_cap_top;
    int hero_cap_h;
    int hero_cap_bottom;
    int left_y_top;
    int left_px;
    int left_tracking;
    av_font_face_t left_face;
    const char *left_text;
    int eta_px;
    int eta_tracking;
    av_font_face_t eta_face;
    int eta_y_top;
    int sub_px;
    int sub_tracking;
    av_font_face_t sub_face;
    int sub_y_top;
    int chip_y;
    int chip_px;
    int chip_h;
    int chip_w;
    int chip_tr;
    bool eta_en_mixed;     /* EN mixed-face ETA: MONO prefix + DISPLAY_BOLD value */
    bool eta_mixed;        /* ZH mixed-face ETA: CJK prefix + DISPLAY value + CJK unit */
    int eta_center_y;
    int eta_prefix_px;
    int eta_value_px;
    int eta_unit_px;
    bool has_left;
    bool has_eta;
    bool has_sub;
    bool has_tilde;
    bool has_percent;
} ms_layout_t;

/* ------------------------------------------------------------------------- */
/* Small helpers                                                             */
/* ------------------------------------------------------------------------- */
static int clamp_int(int v, int lo, int hi)
{
    if (v < lo) {
        return lo;
    }
    if (v > hi) {
        return hi;
    }
    return v;
}

static int min_int(int a, int b)
{
    return a < b ? a : b;
}

static float clamp_float(float v, float lo, float hi)
{
    if (v < lo) {
        return lo;
    }
    if (v > hi) {
        return hi;
    }
    return v;
}

static Color color_set_alpha(Color c, unsigned alpha)
{
    if (alpha > 255u) {
        alpha = 255u;
    }
    c.a = (uint8_t)alpha;
    return c;
}

static Color color_mix(Color a, Color b, float t)
{
    if (t < 0.0f) {
        t = 0.0f;
    }
    if (t > 1.0f) {
        t = 1.0f;
    }
    Color out = {
        (uint8_t)((float)a.r + ((float)b.r - (float)a.r) * t + 0.5f),
        (uint8_t)((float)a.g + ((float)b.g - (float)a.g) * t + 0.5f),
        (uint8_t)((float)a.b + ((float)b.b - (float)a.b) * t + 0.5f),
        a.a
    };
    return out;
}

/* v0.5 ETA prefix: brighter than ash for legibility, still clearly below the
 * bone value digits (roughly 9.5:1 vs 18:1 on void). */
static Color eta_prefix_color_for(const char *prefix)
{
    if (prefix && strstr(prefix, MS_UTF8_APPROX) != NULL) {
        return color_mix(AV_COL_ASH, AV_COL_BONE, 0.34f);
    }
    return AV_COL_ASH;
}

/* Copy a bounded ASCII field, replacing non-printable bytes and trimming. */
static void copy_ascii_bounded(char *dst, size_t dst_cap, const char *src, size_t src_cap)
{
    if (!dst || dst_cap == 0) {
        return;
    }
    size_t n = 0;
    if (src) {
        for (size_t i = 0; i < src_cap && n + 1 < dst_cap; ++i) {
            unsigned char c = (unsigned char)src[i];
            if (c == '\0') {
                break;
            }
            dst[n++] = (c >= 32 && c <= 126) ? (char)c : ' ';
        }
    }
    while (n > 0 && dst[n - 1] == ' ') {
        --n;
    }
    dst[n] = '\0';
}

/* v0.8 compact RESET countdown for WK/30D: XdYYh, XhYYm, Xm, or em dash
 * when reset_seconds is 0/unknown. */
static void format_compact_reset(int seconds, char *out, size_t cap)
{
    if (!out || cap == 0) {
        return;
    }
    if (seconds <= 0) {
        snprintf(out, cap, MS_UTF8_EMDASH);
        return;
    }
    int days = seconds / 86400;
    if (days >= 1) {
        int hours = (seconds % 86400) / 3600;
        snprintf(out, cap, "%dd%02dh", days, hours);
        return;
    }
    int hours = seconds / 3600;
    if (hours >= 1) {
        int minutes = (seconds % 3600) / 60;
        snprintf(out, cap, "%dh%02dm", hours, minutes);
        return;
    }
    int minutes = seconds / 60;
    snprintf(out, cap, "%dm", minutes);
}

/* v0.8 MAIN window lens: 0=5H, 1=WK, 2=30D. Invalid values, 30D disabled via
 * ui->show_30d == false, and 30D without extra data fall back to 5H. */
static int ms_resolve_lens(const av_ui_state_t *ui, const av_game_view_t *view)
{
    int lens = ui ? ui->lens : 0;
    bool show_30d = ui ? ui->show_30d : true;
    if (lens != 1 && lens != 2) {
        lens = 0;
    }
    if (lens == 2 && (!show_30d || view->extra_left_pct < 0)) {
        lens = 0;
    }
    return lens;
}

/* Build the local render view for the active lens without mutating view. */
static void ms_apply_lens_view(const av_game_view_t *view, int lens,
                               av_game_view_t *out)
{
    *out = *view;
    if (lens == 1) {
        out->hero_left_pct = view->week_left_pct;
        out->eta_minutes = -1;
        out->reset_seconds = view->week_reset_seconds;
        snprintf(out->reset_clock, sizeof(out->reset_clock), "--:--");
    } else if (lens == 2) {
        out->hero_left_pct = view->extra_left_pct;
        out->eta_minutes = -1;
        out->reset_seconds = view->extra_reset_seconds;
        snprintf(out->reset_clock, sizeof(out->reset_clock), "--:--");
    }
}

static int face_line_height(av_font_face_t face, int px, int fb_num, int fb_den)
{
    int lh = av_font_line_height(face, px);
    if (lh <= 0) {
        lh = px * fb_num / fb_den;
        if (lh <= 0) {
            lh = px;
        }
    }
    return lh;
}

static int face_cap_height(av_font_face_t face, int px)
{
    int ch = av_font_cap_height(face, px);
    if (ch < 1) {
        ch = px * 2 / 3;
    }
    return ch;
}

static void ms_ui_init(const av_ui_state_t *ui, ms_ui_t *out)
{
    memset(out, 0, sizeof(*out));
    out->lang = AV_LANG_EN;
    out->zh = false;
    out->large = false;
    out->reduce_motion = false;
    out->battery_soc = 0;
    out->on_battery = false;
    out->charging = false;
    out->live = false;
    out->stale = false;
    out->show_30d = true;
    out->accent = av_accent_color(0);
    out->provider = "DEMO";
    out->agent_count = 0;
    out->agent_running = 0;
    if (!ui) {
        return;
    }
    out->lang = (ui->lang == AV_LANG_ZH) ? AV_LANG_ZH : AV_LANG_EN;
    out->zh = (out->lang == AV_LANG_ZH);
    out->large = ui->large_type;
    out->reduce_motion = ui->reduce_motion;
    out->live = ui->live;
    out->stale = ui->stale;
    out->show_30d = ui->show_30d;
    out->accent = av_accent_color(ui->accent_theme);
    out->agent_count = ui->agent_count;
    out->agent_running = ui->agent_running;

    int soc = 0;
    bool on_battery = false;
    bool charging = false;
    av_ui_battery_demo_values(ui, &soc, &on_battery, &charging);
    out->battery_soc = clamp_int(soc, 0, 100);
    out->on_battery = on_battery;
    out->charging = charging;
}

/* ------------------------------------------------------------------------- */
/* State classification and style tokens                                     */
/* ------------------------------------------------------------------------- */
static ms_state_t classify_view(const av_game_view_t *view)
{
    if (view->phase == AV_PHASE_UNPAIRED || view->hero_left_pct < 0) {
        return MS_UNPAIRED;
    }
    switch (view->phase) {
    case AV_PHASE_NORMAL:
    case AV_PHASE_DEMO:
        return MS_NORMAL;
    case AV_PHASE_PACE:
        return MS_PACE;
    case AV_PHASE_WARN80:
        return MS_WARN80;
    case AV_PHASE_CRIT95:
        return MS_CRIT95;
    case AV_PHASE_OVER:
        return MS_OVER;
    case AV_PHASE_STALE:
        return MS_STALE;
    case AV_PHASE_OFFLINE:
        return MS_OFFLINE;
    default:
        return MS_UNPAIRED;
    }
}

static bool state_has_arc(ms_state_t state)
{
    return state != MS_STALE && state != MS_OFFLINE && state != MS_UNPAIRED;
}

static ms_style_t style_for(ms_state_t state)
{
    switch (state) {
    case MS_PACE:
        return (ms_style_t) {
            .arc = AV_COL_BONE, .cap = AV_COL_SIGNAL, .digit = AV_COL_BONE,
            .percent = AV_COL_CAUTION, .eta_value = AV_COL_CAUTION,
            .chip_fill = AV_COL_CARBON, .chip_fill_top = AV_COL_SURFACE_TOP,
            .chip_stroke = AV_COL_CAUTION, .chip_text = AV_COL_CAUTION,
            .subtext = AV_COL_CAUTION,
            .tick_minor = AV_COL_TICK_MINOR, .tick_major = AV_COL_TICK_MAJOR,
            .week_fill = AV_COL_BONE, .week_pct = AV_COL_BONE, .week_clock = AV_COL_ASH,
            .cap_enabled = true, .ticks = true, .chip_filled = true
        };
    case MS_WARN80:
        return (ms_style_t) {
            .arc = AV_COL_CAUTION, .cap = AV_COL_BONE, .digit = AV_COL_BONE,
            .percent = AV_COL_CAUTION, .eta_value = AV_COL_CAUTION,
            .chip_fill = AV_COL_CAUTION, .chip_fill_top = { 255, 213, 58, 255 },
            .chip_stroke = AV_COL_CAUTION, .chip_text = AV_COL_VOID,
            .subtext = AV_COL_CAUTION,
            .tick_minor = AV_COL_TICK_WARN, .tick_major = AV_COL_CAUTION,
            .week_fill = AV_COL_BONE, .week_pct = AV_COL_BONE, .week_clock = AV_COL_ASH,
            .hatch = true, .cap_enabled = true, .ticks = true, .chip_filled = true
        };
    case MS_CRIT95:
        return (ms_style_t) {
            .arc = AV_COL_CRITICAL, .cap = AV_COL_BONE, .digit = AV_COL_BONE,
            .percent = AV_COL_CRITICAL, .eta_value = AV_COL_CRITICAL,
            .chip_fill = AV_COL_CRITICAL, .chip_fill_top = { 255, 128, 40, 255 },
            .chip_stroke = AV_COL_CRITICAL, .chip_text = AV_COL_VOID,
            .subtext = AV_COL_CRITICAL,
            .tick_minor = AV_COL_TICK_CRIT, .tick_major = AV_COL_CRITICAL,
            .week_fill = AV_COL_BONE, .week_pct = AV_COL_BONE, .week_clock = AV_COL_ASH,
            .hatch = true, .cap_enabled = true, .ticks = true, .double_ticks = true,
            .chip_filled = true
        };
    case MS_OVER:
        return (ms_style_t) {
            .arc = AV_COL_OVER, .cap = AV_COL_OVER, .digit = AV_COL_OVER,
            .percent = AV_COL_OVER, .eta_value = AV_COL_OVER,
            .chip_fill = AV_COL_OVER, .chip_fill_top = { 255, 70, 94, 255 },
            .chip_stroke = AV_COL_OVER, .chip_text = AV_COL_VOID,
            .subtext = AV_COL_OVER,
            .tick_minor = AV_COL_TICK_OVER_MINOR, .tick_major = AV_COL_TICK_OVER_MAJOR,
            .week_fill = AV_COL_WEEK_DIM, .week_pct = AV_COL_ASH, .week_clock = AV_COL_ASH,
            .hatch = true, .ticks = true, .chip_filled = true
        };
    case MS_STALE:
    case MS_OFFLINE:
        return (ms_style_t) {
            .arc = AV_COL_ASH, .cap = AV_COL_ASH, .digit = AV_COL_DIM_BONE,
            .percent = AV_COL_DIM_BONE, .eta_value = AV_COL_ASH,
            .chip_fill = AV_COL_CARBON, .chip_fill_top = AV_COL_SURFACE_TOP,
            .chip_stroke = AV_COL_ASH, .chip_text = AV_COL_ASH,
            .subtext = AV_COL_ASH,
            .tick_minor = AV_COL_TICK_DIM_MINOR, .tick_major = AV_COL_TICK_DIM_MAJOR,
            .week_fill = AV_COL_WEEK_DIM, .week_pct = AV_COL_ASH, .week_clock = AV_COL_ASH,
            .ticks = true, .dashed = true, .chip_filled = true
        };
    case MS_UNPAIRED:
        return (ms_style_t) {
            .arc = AV_COL_SYNC, .cap = AV_COL_SYNC, .digit = AV_COL_ASH,
            .percent = AV_COL_ASH, .eta_value = AV_COL_ASH,
            .chip_fill = AV_COL_CARBON, .chip_fill_top = AV_COL_SURFACE_TOP,
            .chip_stroke = AV_COL_SYNC, .chip_text = AV_COL_SYNC,
            .subtext = AV_COL_ASH,
            .tick_minor = AV_COL_TICK_DIM_MINOR, .tick_major = AV_COL_TICK_DIM_MAJOR,
            .week_fill = AV_COL_DIM_BONE, .week_pct = AV_COL_ASH, .week_clock = AV_COL_ASH,
            .dashed = true, .chip_filled = true
        };
    case MS_NORMAL:
    default:
        return (ms_style_t) {
            .arc = AV_COL_BONE, .cap = AV_COL_SIGNAL, .digit = AV_COL_BONE,
            .percent = AV_COL_BONE, .eta_value = AV_COL_BONE,
            .chip_fill = AV_COL_CARBON, .chip_fill_top = AV_COL_SURFACE_TOP,
            .chip_stroke = AV_COL_BONE, .chip_text = AV_COL_BONE,
            .subtext = AV_COL_SIGNAL,
            .tick_minor = AV_COL_TICK_MINOR, .tick_major = AV_COL_TICK_MAJOR,
            .week_fill = AV_COL_BONE, .week_pct = AV_COL_BONE, .week_clock = AV_COL_BONE,
            .cap_enabled = true, .ticks = true, .chip_filled = true
        };
    }
}

/* ------------------------------------------------------------------------- */
/* Arc sweep animation (8 ticks, cubic ease-out)                             */
/* ------------------------------------------------------------------------- */
typedef struct {
    bool initialized;
    int last_provider;
    int last_phase;
    int last_hero_pct;
    int last_state;
    float from_pct;
    float to_pct;
    uint32_t start_tick;
    bool animating;
} ms_anim_t;

static ms_anim_t s_anim;

static float ease_out_cubic(float t)
{
    if (t <= 0.0f) {
        return 0.0f;
    }
    if (t >= 1.0f) {
        return 1.0f;
    }
    float u = 1.0f - t;
    return 1.0f - u * u * u;
}

static float anim_value(const ms_anim_t *a, uint32_t tick)
{
    if (!a->animating) {
        return a->to_pct;
    }
    uint32_t dt = tick - a->start_tick;
    if (dt >= (uint32_t)MS_ARC_STEPS) {
        return a->to_pct;
    }
    float t = (float)dt / (float)MS_ARC_STEPS;
    return a->from_pct + (a->to_pct - a->from_pct) * ease_out_cubic(t);
}

static float arc_target_pct(ms_state_t state, const av_game_view_t *view)
{
    if (!state_has_arc(state)) {
        return 0.0f;
    }
    return (state == MS_OVER) ? 100.0f
                              : (float)clamp_int(view->hero_left_pct, 0, 100);
}

/* Returns the arc fill percentage (0..100) to draw this frame. When commit is
 * false (neighbor carousel layer), the animation state is read-only: matching
 * views report the current animated value and any other view reports its
 * target directly. */
static float anim_update_ex(const av_game_view_t *view, ms_state_t state, uint32_t tick,
                            bool reduce_motion, bool commit)
{
    bool arc = state_has_arc(state);
    float target = arc_target_pct(state, view);

    if (!commit) {
        if (!s_anim.initialized) {
            return target;
        }
        if ((int)view->provider != s_anim.last_provider ||
            (int)view->phase != s_anim.last_phase ||
            view->hero_left_pct != s_anim.last_hero_pct) {
            return target;
        }
        if (!arc || reduce_motion) {
            return target;
        }
        return clamp_float(anim_value(&s_anim, tick), 0.0f, 100.0f);
    }

    if (!s_anim.initialized) {
        s_anim.initialized = true;
        s_anim.from_pct = target;
        s_anim.to_pct = target;
        s_anim.start_tick = tick;
        s_anim.animating = false;
    } else if ((int)view->provider != s_anim.last_provider ||
               (int)view->phase != s_anim.last_phase ||
               view->hero_left_pct != s_anim.last_hero_pct) {
        bool prev_arc = state_has_arc((ms_state_t)s_anim.last_state);
        if (arc && prev_arc && !reduce_motion) {
            float shown = clamp_float(anim_value(&s_anim, tick), 0.0f, 100.0f);
            s_anim.from_pct = shown;
            s_anim.to_pct = target;
            s_anim.start_tick = tick;
            s_anim.animating = fabsf(target - shown) > 0.05f;
            if (!s_anim.animating) {
                s_anim.from_pct = target;
                s_anim.to_pct = target;
            }
        } else {
            s_anim.from_pct = target;
            s_anim.to_pct = target;
            s_anim.start_tick = tick;
            s_anim.animating = false;
        }
    }

    s_anim.last_provider = (int)view->provider;
    s_anim.last_phase = (int)view->phase;
    s_anim.last_hero_pct = view->hero_left_pct;
    s_anim.last_state = (int)state;

    if (reduce_motion) {
        s_anim.from_pct = target;
        s_anim.to_pct = target;
        s_anim.start_tick = tick;
        s_anim.animating = false;
    }

    if (!arc) {
        return 0.0f;
    }

    float shown = anim_value(&s_anim, tick);
    if (s_anim.animating && (uint32_t)(tick - s_anim.start_tick) >= (uint32_t)MS_ARC_STEPS) {
        s_anim.animating = false;
        s_anim.from_pct = s_anim.to_pct;
    }
    return clamp_float(shown, 0.0f, 100.0f);
}

bool av_main_screen_animating(void)
{
    return s_anim.animating;
}

/* v2.7: time-bounded predicate so a MAIN sweep interrupted by a screen change
 * cannot disable caching / force 30 Hz redraws elsewhere. */
bool av_main_screen_animating_at(uint32_t tick)
{
    return s_anim.animating &&
           (uint32_t)(tick - s_anim.start_tick) < (uint32_t)MS_ARC_STEPS;
}

/* Finish a due sweep once its 8-tick window elapsed; returns true only when
 * the state actually transitioned so the runtime can repaint the exact
 * target value and refresh the page cache. */
bool av_main_screen_anim_finish_if_due(uint32_t tick)
{
    if (!s_anim.animating ||
        (uint32_t)(tick - s_anim.start_tick) < (uint32_t)MS_ARC_STEPS) {
        return false;
    }
    s_anim.animating = false;
    s_anim.from_pct = s_anim.to_pct;
    return true;
}

void av_main_screen_reset(void)
{
    memset(&s_anim, 0, sizeof(s_anim));
}

/* ------------------------------------------------------------------------- */
/* Geometry / typography helpers                                             */
/* ------------------------------------------------------------------------- */
static void polar_point(float deg, float radius, float *x, float *y)
{
    float a = deg * MS_DEG2RAD;
    *x = (float)AV_CX + cosf(a) * radius;
    *y = (float)AV_CY + sinf(a) * radius;
}

/* Half-width (px) of the ring's inner clear circle at scanline y. */
static int inner_limit_at(int y)
{
    int dy = y - AV_CY;
    int rem = MS_RING_INNER_R * MS_RING_INNER_R - dy * dy;
    if (rem <= 0) {
        return 0;
    }
    return (int)sqrtf((float)rem);
}

/* A text cap span [cap_top, cap_bottom] fits inside the ring with margin. */
static bool fits_inner_span(int cap_top, int cap_bottom, int width, int margin)
{
    int h0 = inner_limit_at(cap_top);
    int h1 = inner_limit_at(cap_bottom);
    int h = min_int(h0, h1);
    return h > 0 && width + 2 * margin <= 2 * h;
}

static int text_cap_pad(av_font_face_t face, int px)
{
    int lh = av_font_line_height(face, px);
    int ch = av_font_cap_height(face, px);
    int pad = (lh - ch) / 2;
    return pad < 0 ? 0 : pad;
}

/* y_top that puts the glyph cap top at cap_top (cap centered in line box). */
static int y_top_for_cap_top(av_font_face_t face, int px, int cap_top)
{
    return cap_top - text_cap_pad(face, px);
}

/* y_top that vertically centers the line box (and cap) at cy. */
static int y_top_for_line_center(av_font_face_t face, int px, int cy)
{
    return cy - av_font_line_height(face, px) / 2;
}

static int y_top_for_cap_center(av_font_face_t face, int px, int cy)
{
    int ch = av_font_cap_height(face, px);
    return y_top_for_cap_top(face, px, cy - ch / 2);
}

/* ------------------------------------------------------------------------- */
/* Strings derived from the model view                                       */
/* ------------------------------------------------------------------------- */
static const char *lens_provider_suffix(int lens)
{
    if (lens == 1) {
        return "WK";
    }
    if (lens == 2) {
        return "30D";
    }
    return "5H";
}

static void provider_text(const av_game_view_t *view, int lens, char *out, size_t cap)
{
    const char *src = "SOURCE";
    if ((unsigned)view->provider < (unsigned)AV_PROVIDER_COUNT) {
        const char *label = av_source_label(view->provider);
        if (label && *label) {
            src = label;
        }
    }
    char label[28];
    copy_ascii_bounded(label, sizeof(label), src, 24);
    if (label[0] == '\0') {
        snprintf(label, sizeof(label), "SOURCE");
    }
    snprintf(out, cap, "%s " MS_UTF8_MIDDOT " %s", label, lens_provider_suffix(lens));
}

static void build_eta_text(ms_state_t state, const av_game_view_t *view, int lens, bool zh,
                           char *prefix, size_t pcap, char *value, size_t vcap)
{
    prefix[0] = '\0';
    value[0] = '\0';
    if (state == MS_UNPAIRED) {
        return;
    }
    if (state == MS_OVER && lens == 0) {
        /* OVER is a 5H-window state; WK/30D keep OUT — from eta_minutes=-1. */
        int over = view->overage_pct;
        if (over < 0) {
            snprintf(value, vcap, "OVER --");
        } else {
            if (over > 999) {
                over = 999;
            }
            snprintf(value, vcap, "OVER +%d%%", over);
        }
        return;
    }
    if (state == MS_STALE || state == MS_OFFLINE) {
        if (zh) {
            snprintf(prefix, pcap, MS_ZH_OUT " ");
        } else {
            snprintf(prefix, pcap, "OUT ");
        }
        snprintf(value, vcap, MS_UTF8_EMDASH);
        return;
    }
    int eta = view->eta_minutes;
    if (eta < 0) {
        /* v2.1 direction: keep the calm instrument "OUT —" reading when no
         * ETA is available (never substitute USED on the main dial). */
        if (zh) {
            snprintf(prefix, pcap, MS_ZH_OUT " ");
        } else {
            snprintf(prefix, pcap, "OUT ");
        }
        snprintf(value, vcap, MS_UTF8_EMDASH);
    } else {
        if (zh) {
            snprintf(prefix, pcap, MS_ZH_OUT " " MS_UTF8_APPROX " ");
        } else {
            snprintf(prefix, pcap, "OUT " MS_UTF8_APPROX " ");
        }
        if (eta > 9999) {
            eta = 9999;
        }
        if (zh) {
            snprintf(value, vcap, "%d" MS_ZH_MIN, eta);
        } else {
            snprintf(value, vcap, "%dm", eta);
        }
    }
}

static void build_chip_text(ms_state_t state, const av_game_view_t *view, bool zh,
                            char *buf, size_t cap)
{
    switch (state) {
    case MS_NORMAL:
        if (zh) {
            snprintf(buf, cap, "%s", MS_ZH_CRUISE);
        } else {
            snprintf(buf, cap, "CRUISE " MS_UTF8_MIDDOT " %s", MS_ZH_CRUISE);
        }
        break;
    case MS_PACE:
    case MS_WARN80:
        snprintf(buf, cap, "EASE OFF");
        break;
    case MS_CRIT95:
        snprintf(buf, cap, "WRAP UP");
        break;
    case MS_OVER:
        snprintf(buf, cap, "HOLD");
        break;
    case MS_STALE:
    case MS_OFFLINE: {
        const char *base = (state == MS_STALE) ? "STALE" : "OFFLINE";
        int age = view->age_minutes;
        if (state == MS_STALE && age <= 0 && view->age_seconds > 0) {
            int sec = view->age_seconds;
            if (sec > 999) {
                sec = 999;
            }
            snprintf(buf, cap, "%s " MS_UTF8_MIDDOT " %ds", base, sec);
        } else if (age > 0) {
            if (age > 999) {
                age = 999;
            }
            snprintf(buf, cap, "%s " MS_UTF8_MIDDOT " %dm", base, age);
        } else {
            snprintf(buf, cap, "%s", base);
        }
        break;
    }
    case MS_UNPAIRED:
    default:
        snprintf(buf, cap, "UNPAIRED");
        break;
    }
}

/* Split the localized ZH ETA strings into the mixed-face pieces used by the
 * target layout: CJK "预计" + DISPLAY "≈ 23" + CJK "分". */
static void zh_eta_split(const char *prefix, const char *value, bool *has_approx,
                         char *num, size_t cap, bool *has_unit)
{
    *has_approx = (prefix && strstr(prefix, MS_UTF8_APPROX) != NULL);
    *has_unit = false;
    const char *v = value ? value : "";
    size_t len = strlen(v);
    size_t unit_len = strlen(MS_ZH_MIN);
    if (len >= unit_len && strcmp(v + len - unit_len, MS_ZH_MIN) == 0) {
        *has_unit = true;
        len -= unit_len;
    }
    if (cap == 0) {
        return;
    }
    if (len >= cap) {
        len = cap - 1;
    }
    memcpy(num, v, len);
    num[len] = '\0';
}

static void zh_eta_value_text(bool has_approx, const char *num, char *out, size_t cap)
{
    if (cap == 0) {
        return;
    }
    if (has_approx) {
        snprintf(out, cap, MS_UTF8_APPROX " %s", num);
    } else {
        snprintf(out, cap, "%s", num);
    }
}

/* ------------------------------------------------------------------------- */
/* Layout                                                                    */
/* ------------------------------------------------------------------------- */
/* Split a chip label at the first 3-byte UTF-8 sequence (curated CJK).
 * The ASCII + 2-byte middle-dot prefix uses DISPLAY_BOLD; the CJK suffix
 * uses AV_FACE_CJK two pixels smaller, matching the sample capsule. */
static size_t chip_cjk_offset(const char *text)
{
    if (!text) {
        return 0;
    }
    const unsigned char *p = (const unsigned char *)text;
    size_t i = 0;
    while (p[i] != '\0') {
        if (p[i] < 0x80u) {
            i += 1;
        } else if ((p[i] & 0xE0u) == 0xC0u) {
            i += (p[i + 1] != '\0') ? 2 : 1;
        } else if ((p[i] & 0xF0u) == 0xE0u && p[i + 1] != '\0' && p[i + 2] != '\0') {
            return i;
        } else {
            i += 1;
        }
    }
    return i;
}

static int chip_text_width(const char *text, int px, int tr,
                           int *prefix_w_out, int *suffix_w_out)
{
    size_t off = chip_cjk_offset(text ? text : "");
    char prefix[48];
    size_t n = off < sizeof(prefix) - 1 ? off : sizeof(prefix) - 1;
    if (n > 0) {
        memcpy(prefix, text, n);
    }
    prefix[n] = '\0';
    int cjk_px = (px > 18) ? px - 2 : px;
    int aw = (n > 0) ? av_text_measure(AV_FACE_DISPLAY_BOLD, px, tr, prefix) : 0;
    int cw = (text && text[off] != '\0')
                 ? av_text_measure(AV_FACE_CJK, cjk_px, 0, text + off)
                 : 0;
    if (prefix_w_out) {
        *prefix_w_out = aw;
    }
    if (suffix_w_out) {
        *suffix_w_out = cw;
    }
    return aw + cw;
}

static int choose_eta_px_caps(int preferred, int cap_top, const char *prefix,
                              const char *value, bool large)
{
    static const int normal_sizes[] = { 30, 28, 26, 24, 22, 20, 18 };
    static const int large_sizes[] = { 36, 32, 30, 28, 26, 24, 22, 20, 18 };
    const int *sizes = large ? large_sizes : normal_sizes;
    int count = large ? (int)(sizeof(large_sizes) / sizeof(large_sizes[0]))
                      : (int)(sizeof(normal_sizes) / sizeof(normal_sizes[0]));
    int start = count - 1;
    for (int i = 0; i < count; ++i) {
        if (sizes[i] <= preferred) {
            start = i;
            break;
        }
    }
    for (int i = start; i < count; ++i) {
        int px = sizes[i];
        int ch = face_cap_height(AV_FACE_DISPLAY, px);
        int w = 0;
        if (prefix[0] != '\0') {
            w += av_text_measure(AV_FACE_DISPLAY, px, 0, prefix);
        }
        if (value[0] != '\0') {
            w += av_text_measure(AV_FACE_DISPLAY, px, 0, value);
        }
        if (fits_inner_span(cap_top, cap_top + ch, w, 6)) {
            return px;
        }
    }
    return sizes[count - 1];
}

static bool chip_metrics_fit_ex(const char *chip_text, int chip_px, int chip_tr,
                                int chip_y, int chip_h, int hpad, int min_w, int *out_w)
{
    int tw = chip_text_width(chip_text, chip_px, chip_tr, NULL, NULL);
    int w = tw + 2 * hpad;
    if (w < min_w) {
        w = min_w;
    }
    if (out_w) {
        *out_w = w;
    }
    return fits_inner_span(chip_y, chip_y + chip_h, w, 6);
}

static void choose_chip(bool large, const char *chip_text, int chip_y,
                        int *px_out, int *h_out, int *w_out, int *tr_out)
{
    static const struct {
        int px;
        int h;
        int pad;
        int min_w;
        int tr;
    } large_opts[] = {
        { 22, 42, 22, 124, 1 },
        { 20, 40, 16, 112, 1 },
        { 18, 38, 12, 100, 1 },
        { 18, 38, 10, 92, 0 }
    };
    static const struct {
        int px;
        int h;
        int pad;
        int min_w;
        int tr;
    } normal_opts[] = {
        { 20, 36, 22, 124, 1 },
        { 18, 36, 16, 108, 1 },
        { 18, 36, 10, 92, 0 }
    };
    int count = large ? 4 : 3;
    int last_w = 0;
    for (int i = 0; i < count; ++i) {
        int px = large ? large_opts[i].px : normal_opts[i].px;
        int h = large ? large_opts[i].h : normal_opts[i].h;
        int pad = large ? large_opts[i].pad : normal_opts[i].pad;
        int min_w = large ? large_opts[i].min_w : normal_opts[i].min_w;
        int tr = large ? large_opts[i].tr : normal_opts[i].tr;
        int w = 0;
        bool fit = chip_metrics_fit_ex(chip_text, px, tr, chip_y, h, pad, min_w, &w);
        last_w = w;
        if (fit || i == count - 1) {
            *px_out = px;
            *h_out = h;
            *w_out = w;
            *tr_out = tr;
            return;
        }
    }
    /* Unreachable, kept to satisfy static analyzers. */
    *px_out = 18;
    *h_out = MS_CHIP_H;
    *w_out = last_w;
    *tr_out = 1;
}

static void compute_layout(ms_state_t state, const ms_ui_t *U, const char *num_text,
                           const char *eta_prefix, const char *eta_value,
                           const char *chip_text, ms_layout_t *out)
{
    static const int hero_sizes[3] = { 112, 104, 88 };
    static const int pct_sizes[3] = { 64, 48, 40 };
    static const int tilde_widths[3] = { 40, 36, 32 };
    const bool zh = U->zh;
    const bool large = U->large;

    ms_layout_t fallback;
    memset(&fallback, 0, sizeof(fallback));

    for (int i = 0; i < 3; ++i) {
        ms_layout_t L;
        memset(&L, 0, sizeof(L));
        L.hero_px = hero_sizes[i];
        L.pct_px = pct_sizes[i];
        L.tilde_w = tilde_widths[i];
        L.tilde_gap = (hero_sizes[i] >= 104) ? 7 : 6;
        L.pct_gap = 8;
        L.hero_cap_top = MS_HERO_CAP_TOP;
        L.hero_cap_h = face_cap_height(AV_FACE_DISPLAY_BOLD, L.hero_px);
        L.hero_cap_bottom = L.hero_cap_top + L.hero_cap_h;

        L.has_left = (state != MS_UNPAIRED);
        L.has_eta = (state != MS_UNPAIRED);
        L.has_sub = (state == MS_WARN80 || state == MS_CRIT95) && !large;
        L.has_tilde = (state == MS_STALE || state == MS_OFFLINE);
        L.has_percent = (state != MS_UNPAIRED);
        L.chip_tr = 1;

        if (state == MS_UNPAIRED) {
            L.chip_y = L.hero_cap_bottom + (large ? 30 : 24);
        } else if (!zh) {
            if (!large) {
                /* v0.7 sample-aligned EN layout: bilingual LEFT, mixed-size
                   ETA (mono prefix + bold value), white capsule. */
                L.left_face = AV_FACE_CJK;
                L.left_px = 16;
                L.left_tracking = 0;
                L.left_text = "LEFT " MS_UTF8_MIDDOT " " MS_ZH_LEFT;
                int left_center_y = L.hero_cap_bottom + 15;
                L.left_y_top = y_top_for_line_center(AV_FACE_CJK, 16, left_center_y);

                L.eta_en_mixed = true;
                L.eta_face = AV_FACE_MONO;
                L.eta_px = 16;
                L.eta_tracking = 1;
                L.eta_value_px = L.has_sub ? 28 : 36;
                int eta_cap_top = L.has_sub ? 248 : 250;
                L.eta_y_top = y_top_for_cap_top(AV_FACE_DISPLAY_BOLD, L.eta_value_px,
                                                eta_cap_top);

                if (L.has_sub) {
                    int eta_ch = face_cap_height(AV_FACE_DISPLAY_BOLD, L.eta_value_px);
                    int eta_cap_bottom = eta_cap_top + eta_ch;
                    int sub_ch = av_font_cap_height(AV_FACE_MONO, 12);
                    if (sub_ch < 1) {
                        sub_ch = 8;
                    }
                    int sub_cap_top = eta_cap_bottom + 5;
                    L.sub_face = AV_FACE_MONO;
                    L.sub_px = 12;
                    L.sub_tracking = 1;
                    L.sub_y_top = y_top_for_cap_top(AV_FACE_MONO, 12, sub_cap_top);
                    L.chip_y = sub_cap_top + sub_ch + 7;
                } else {
                    L.chip_y = MS_CHIP_Y;
                }
            } else {
                /* Large type EN: bigger LEFT / ETA / chip, hero stays 112. */
                int left_ch = face_cap_height(AV_FACE_MONO, 16);
                int left_cap_top = L.hero_cap_bottom + 8;
                int left_cap_bottom = left_cap_top + left_ch;
                L.left_face = AV_FACE_MONO;
                L.left_px = 16;
                L.left_tracking = 2;
                L.left_text = "LEFT";
                L.left_y_top = y_top_for_cap_top(AV_FACE_MONO, 16, left_cap_top);

                int eta_cap_top = left_cap_bottom + 4;
                L.eta_face = AV_FACE_DISPLAY;
                L.eta_tracking = 0;
                L.eta_px = choose_eta_px_caps(36, eta_cap_top, eta_prefix, eta_value, true);
                L.eta_y_top = y_top_for_cap_top(AV_FACE_DISPLAY, L.eta_px, eta_cap_top);
                L.chip_y = MS_CHIP_Y_LARGE;
            }
        } else {
            /* Chinese: CJK labels and line-box-centered row bands. */
            L.left_face = AV_FACE_CJK;
            L.left_px = large ? 16 : 14;
            L.left_tracking = 1;
            L.left_text = MS_ZH_LEFT;
            int left_lh = face_line_height(AV_FACE_CJK, L.left_px, 5, 4);
            L.left_y_top = 234 - left_lh / 2;

            if (state == MS_OVER) {
                /* OVER is a branded badge: keep Rajdhani glyphs. */
                int eta_cap_top = 250;
                L.eta_face = AV_FACE_DISPLAY;
                L.eta_tracking = 0;
                L.eta_px = choose_eta_px_caps(large ? 36 : 28, eta_cap_top,
                                              eta_prefix, eta_value, large);
                L.eta_y_top = y_top_for_cap_top(AV_FACE_DISPLAY, L.eta_px, eta_cap_top);
                L.chip_y = large ? MS_CHIP_Y_LARGE : MS_CHIP_Y;
            } else {
                /* Target mixed-face ETA: CJK 预计 + DISPLAY ≈ 23 + CJK 分. */
                L.eta_mixed = true;
                L.eta_face = AV_FACE_DISPLAY;
                L.eta_tracking = 0;
                L.eta_center_y = large ? 262 : (L.has_sub ? 258 : 260);
                L.eta_prefix_px = large ? 20 : 18;
                L.eta_value_px = large ? 36 : 30;
                L.eta_unit_px = large ? 24 : 20;
                L.eta_px = L.eta_value_px;
                L.eta_y_top = y_top_for_line_center(AV_FACE_DISPLAY, L.eta_value_px,
                                                    L.eta_center_y);
                if (L.has_sub) {
                    const char *sub_txt = (state == MS_WARN80) ? MS_ZH_WARN_SUB : MS_ZH_CRIT_SUB;
                    static const int sub_sizes[] = { 14, 13, 12 };
                    int sub_px = sub_sizes[2];
                    int sub_lh = face_line_height(AV_FACE_CJK, sub_px, 5, 4);
                    int sub_y = 282 - sub_lh / 2;
                    for (int s = 0; s < 3; ++s) {
                        int cand = sub_sizes[s];
                        int cand_lh = face_line_height(AV_FACE_CJK, cand, 5, 4);
                        int cand_y = 282 - cand_lh / 2;
                        int w = av_text_measure(AV_FACE_CJK, cand, 0, sub_txt);
                        sub_px = cand;
                        sub_lh = cand_lh;
                        sub_y = cand_y;
                        if (fits_inner_span(cand_y, cand_y + cand_lh, w, 5)) {
                            break;
                        }
                    }
                    L.sub_face = AV_FACE_CJK;
                    L.sub_px = sub_px;
                    L.sub_tracking = 0;
                    L.sub_y_top = sub_y;
                    L.chip_y = sub_y + sub_lh + 3;
                } else {
                    L.chip_y = large ? MS_CHIP_Y_LARGE : MS_CHIP_Y;
                }
            }
        }

        choose_chip(large, chip_text, L.chip_y, &L.chip_px, &L.chip_h,
                    &L.chip_w, &L.chip_tr);
        bool vertical_ok = (L.chip_y + L.chip_h) <= 332;

        int num_w = av_text_measure(AV_FACE_DISPLAY_BOLD, L.hero_px, 0, num_text);
        int pct_w = L.has_percent
                        ? av_text_measure(AV_FACE_DISPLAY_BOLD, L.pct_px, 0, "%")
                        : 0;
        int hero_w = (L.has_tilde ? L.tilde_w + L.tilde_gap : 0) + num_w +
                     (L.has_percent ? L.pct_gap + pct_w : 0);
        bool hero_fits = fits_inner_span(L.hero_cap_top, L.hero_cap_bottom, hero_w, 8);

        fallback = L;
        if (hero_fits && vertical_ok) {
            *out = L;
            return;
        }
    }
    *out = fallback;
}

/* ------------------------------------------------------------------------- */
/* Drawing: top bar + battery indicator                                      */
/* ------------------------------------------------------------------------- */
static Color battery_color(int soc)
{
    if (soc <= 5) {
        return AV_COL_OVER;
    }
    if (soc <= 15) {
        return AV_COL_CAUTION;
    }
    return AV_COL_BONE;
}

static void draw_battery_glyph(const ms_ui_t *U, float right_x, float center_y, int min_left)
{
    char pct_text[16];
    snprintf(pct_text, sizeof(pct_text), "%d%%", U->battery_soc);

    const int icon_w = 18;
    const int icon_h = 11;
    const int nub_w = 3;
    const int gap = 4;
    static const int pct_sizes[] = { 14, 13, 12 };
    int pct_px = pct_sizes[2];
    int tw = 0;
    for (int i = 0; i < 3; ++i) {
        int cand = pct_sizes[i];
        int w = av_text_measure(AV_FACE_MONO, cand, 0, pct_text);
        pct_px = cand;
        tw = w;
        int group_w = icon_w + nub_w + gap + tw;
        if (group_w <= 52 && right_x - (float)group_w >= (float)min_left) {
            break;
        }
    }
    int group_w = icon_w + nub_w + gap + tw;
    int x0 = (int)right_x - group_w;
    if (x0 < min_left) {
        return; /* keep top bar legible; never collide with the title */
    }

    Color col = battery_color(U->battery_soc);
    float ix = (float)x0;
    float iy = center_y - (float)icon_h * 0.5f;

    av_draw_round_rect_stroke(ix, iy, (float)icon_w, (float)icon_h, 2.5f, 1.5f, col);
    av_draw_round_rect_fill(ix + (float)icon_w + 0.8f, center_y - 2.5f,
                            (float)nub_w, 5.0f, 1.0f, col);

    float inner_x = ix + 2.8f;
    float inner_y = iy + 2.8f;
    float inner_max_w = 12.0f;
    float inner_h = (float)icon_h - 5.6f;
    float fill_w = inner_max_w * (float)U->battery_soc / 100.0f;
    if (U->battery_soc > 0 && fill_w < 2.0f) {
        fill_w = 2.0f;
    }
    if (fill_w > inner_max_w) {
        fill_w = inner_max_w;
    }
    if (fill_w > 0.0f) {
        av_draw_round_rect_fill(inner_x, inner_y, fill_w, inner_h, 1.2f, col);
    }

    int lh = face_line_height(AV_FACE_MONO, pct_px, 5, 4);
    int ty = (int)(center_y + 0.5f) - lh / 2;
    int tx = x0 + icon_w + nub_w + gap;
    av_text_draw(AV_FACE_MONO, pct_px, 0, pct_text, tx, ty, col);
}

/* v2.5 LIVE dot breathing: shared smoothstep breath over the unified 2 s
 * (60-tick) instrument period, mapped 200..255. The LIVE text stays opaque;
 * reduced motion freezes the dot at full alpha. Demo keeps the static dot. */
static unsigned live_dot_alpha(uint32_t tick, bool reduce_motion)
{
    if (reduce_motion) {
        return (unsigned)MS_LIVE_DOT_ALPHA_MAX;
    }
    return (unsigned)av_motion_breath_span(
        tick, (uint32_t)MS_LIVE_DOT_ALPHA_MIN,
        (uint32_t)MS_LIVE_DOT_ALPHA_MAX);
}

typedef struct {
    int px;
    int tracking;
    int lh;
    int y;
    int lw;
    int rw;
    int rx;
    float dot_cx;
    float dot_cy;
    float dot_r;
} ms_topbar_geom_t;

static void top_bar_geom(const ms_ui_t *U, ms_topbar_geom_t *g)
{
    static const int sizes[] = { 16, 14, 12 };
    const int left_x = 40;
    const int right_x = 440;
    /* v2.1 direction: the main dial always carries the instrument title,
     * independent of the selected provider/lens. */
    const char *left = "TOKEN DIAL // 01";
    const char *right = U->stale ? "STALE" : (U->live ? "LIVE" : "DEMO");
    const int right_gap = 18; /* gap between left text and right group */
    const int dot_gap = 12;   /* dot center to right text */
    g->dot_r = 5.5f;

    int px = sizes[0];
    int lw = 0, rw = 0;
    for (size_t i = 0; i < sizeof(sizes) / sizeof(sizes[0]); ++i) {
        int cand = sizes[i];
        int tr = (cand >= 14) ? 1 : 0;
        lw = av_text_measure(AV_FACE_MONO, cand, tr, left);
        rw = av_text_measure(AV_FACE_MONO, cand, tr, right);
        px = cand;
        int total = left_x + lw + right_gap + (int)(g->dot_r * 2.0f) + 4 + rw;
        if (total <= right_x) {
            break;
        }
    }
    g->px = px;
    g->tracking = (px >= 14) ? 1 : 0;
    g->lh = av_font_line_height(AV_FACE_MONO, px);
    g->y = MS_TOPBAR_Y;
    if (g->y + g->lh > 62) {
        g->y = 62 - g->lh;
    }
    if (g->y < 4) {
        g->y = 4;
    }
    g->rx = right_x - rw;
    int min_rx = left_x + lw + right_gap;
    if (g->rx < min_rx) {
        g->rx = min_rx;
    }
    g->dot_cx = (float)g->rx - (float)dot_gap;
    if (g->dot_cx - g->dot_r < (float)(left_x + lw + 6)) {
        g->dot_cx = (float)(left_x + lw + 6) + g->dot_r;
    }
    g->dot_cy = (float)g->y + (float)g->lh * 0.5f;
    g->lw = lw;
    g->rw = rw;
}

/* Draw only the topbar semantic dot (+halo); separated so cached pages can
 * overlay the breathing LIVE dot over a static snapshot. */
static void draw_top_bar_dot(const ms_ui_t *U, const ms_topbar_geom_t *g,
                             uint32_t tick)
{
    const Color dot_base = U->stale ? AV_COL_CAUTION
                                    : (U->live ? AV_COL_SIGNAL : AV_COL_SYNC);
    Color dot_col = dot_base;
    unsigned halo_alpha = 44u;
    if (U->live && !U->stale) {
        unsigned dot_a = live_dot_alpha(tick, U->reduce_motion);
        dot_col.a = (uint8_t)dot_a;
        halo_alpha = 34u + (dot_a - (unsigned)MS_LIVE_DOT_ALPHA_MIN) * 18u /
                        (unsigned)(MS_LIVE_DOT_ALPHA_MAX - MS_LIVE_DOT_ALPHA_MIN);
    }
    /* Soft halo keeps the fixed semantic dot legible without changing its
     * classification color (the core disc keeps the full semantic alpha);
     * the LIVE halo breathes in step with the core. */
    av_draw_circle_glow(g->dot_cx, g->dot_cy, g->dot_r, g->dot_r + 6.0f,
                        color_set_alpha(dot_base, halo_alpha));
    av_draw_disc(g->dot_cx, g->dot_cy, g->dot_r, dot_col);
}

static void draw_top_bar(const ms_ui_t *U, uint32_t tick, bool include_live_dot)
{
    const int left_x = 40;
    const char *left = "TOKEN DIAL // 01";
    const char *right = U->stale ? "STALE" : (U->live ? "LIVE" : "DEMO");
    ms_topbar_geom_t g;
    top_bar_geom(U, &g);

    av_text_draw(AV_FACE_MONO, g.px, g.tracking, left, left_x, g.y, AV_COL_BONE);
    av_text_draw(AV_FACE_MONO, g.px, g.tracking, right, g.rx, g.y, AV_COL_BONE);
    const bool live_dynamic = U->live && !U->stale;
    if (!live_dynamic || include_live_dot) {
        draw_top_bar_dot(U, &g, tick);
    }
    if (U->on_battery) {
        int min_left = left_x + g.lw + 10;
        float right_limit = g.dot_cx - g.dot_r - 12.0f;
        draw_battery_glyph(U, right_limit, g.dot_cy, min_left);
    }
}

/* ------------------------------------------------------------------------- */
/* Drawing: dial ring, ticks, hatches, cap                                   */
/* ------------------------------------------------------------------------- */
static void draw_tick_radial(float deg, float r0, float r1, float width, Color color)
{
    float x0, y0, x1, y1;
    polar_point(deg, r0, &x0, &y0);
    polar_point(deg, r1, &x1, &y1);
    av_draw_line_aa(x0, y0, x1, y1, width, color);
}

static void draw_ticks(const ms_style_t *style)
{
    const float outer = (float)AV_RING_R + (float)AV_RING_W * 0.5f;
    /* Finer half-step graduations between the 15-degree ticks give the dial
     * a machined instrument scale without crossing the probe annulus. */
    Color micro = color_mix(style->tick_minor, AV_COL_VOID, 0.30f);
    for (int hd = 15; hd < 720; hd += 15) {
        float deg = (float)hd * 0.5f;
        if (deg > 60.0f && deg < 120.0f) {
            continue;
        }
        draw_tick_radial(deg, outer + 5.2f, outer + 8.8f, 1.2f, micro);
    }
    for (int deg = 0; deg < 360; deg += 15) {
        if (deg > 60 && deg < 120) {
            continue; /* bottom opening of the ring */
        }
        bool major = (deg == 0 || deg == 90 || deg == 180 || deg == 270);
        bool mid = !major && (deg % 90 == 45);
        float r0, r1, width;
        Color color;
        if (major) {
            r0 = outer + 1.8f;
            r1 = outer + 15.0f;
            width = 2.4f;
            color = style->tick_major;
        } else if (mid) {
            r0 = outer + 2.6f;
            r1 = outer + 13.2f;
            width = 2.0f;
            color = color_mix(style->tick_minor, style->tick_major, 0.5f);
        } else {
            r0 = outer + 4.0f;
            r1 = outer + 12.0f;
            width = 1.6f;
            color = style->tick_minor;
        }
        draw_tick_radial((float)deg, r0, r1, width, color);
        if (style->double_ticks) {
            float a = (float)deg * MS_DEG2RAD;
            float ox = -sinf(a) * 3.0f;
            float oy = cosf(a) * 3.0f;
            float x0, y0, x1, y1;
            polar_point((float)deg, r0, &x0, &y0);
            polar_point((float)deg, r1, &x1, &y1);
            av_draw_line_aa(x0 + ox, y0 + oy, x1 + ox, y1 + oy, 1.8f, AV_COL_CRITICAL);
        }
    }
}

static Color cap_glow_color(ms_state_t state, const ms_style_t *style)
{
    Color c = style->cap;
    if (state == MS_WARN80 || state == MS_CRIT95) {
        c = style->arc;
    }
    return c;
}

/* v2.5: brief LED flare while the 8-tick arc sweep settles; zero at rest or
 * under reduce_motion so the idle breath remains the only motion. */
static unsigned anim_cap_flare(uint32_t tick)
{
    if (!s_anim.animating) {
        return 0u;
    }
    uint32_t dt = tick - s_anim.start_tick;
    if (dt >= (uint32_t)MS_ARC_STEPS) {
        return 0u;
    }
    uint32_t t_q8 = (dt * 256u + (uint32_t)MS_ARC_STEPS / 2u) /
                    (uint32_t)MS_ARC_STEPS;
    uint32_t remain = 256u - av_motion_ease_out_cubic_q8(t_q8);
    return (unsigned)((remain * remain * 24u + 32768u) / 65536u);
}

static unsigned glow_alpha_for(const ms_ui_t *U, uint32_t tick, unsigned base,
                               bool allow_flare)
{
    uint32_t a = base;
    if (!U->reduce_motion) {
        /* Shared 2 s smooth breath around the base value (+/-12), plus the
         * short sweep flare when the main arc is animating. */
        const uint32_t lo = base > 12u ? base - 12u : 0u;
        a = av_motion_breath_span(tick, lo, base + 12u);
        if (allow_flare) {
            a += anim_cap_flare(tick);
        }
    }
    if (a < 48u) {
        a = 48u;
    }
    if (a > 128u) {
        a = 128u;
    }
    return (unsigned)a;
}

static void draw_dial_cap(ms_state_t state, const ms_style_t *style,
                          float active_pct, const ms_ui_t *U, uint32_t tick,
                          bool allow_flare)
{
    if (!style->cap_enabled || style->dashed) {
        return;
    }
    const float r = (float)AV_RING_R;
    float pct = clamp_float(active_pct, 0.0f, 100.0f);
    float sweep = pct * (AV_RING_SWEEP_DEG / 100.0f);
    if (sweep <= 0.05f) {
        return;
    }
    float x, y;
    polar_point(AV_RING_START_DEG + sweep, r, &x, &y);
    Color base_glow = cap_glow_color(state, style);
    unsigned glow_a = glow_alpha_for(U, tick, 72u, allow_flare);
    /* Two-pass halo: a wide, low-alpha outer falloff plus the tighter inner
     * bloom keeps the cap luminous and soft at 1x pixel density. */
    av_draw_circle_glow(x, y, 10.5f, 34.0f,
                        color_set_alpha(base_glow, glow_a * 40u / 100u + 4u));
    av_draw_circle_glow(x, y, 10.5f, 22.5f, color_set_alpha(base_glow, glow_a));
    av_draw_disc(x, y, 10.5f, style->cap);
    /* Lit-lens core: a warm centre + small specular pin make the cap read as
     * a glassy hardware LED instead of a flat vector disc. */
    Color core = color_mix(style->cap, AV_COL_BONE, 0.42f);
    av_draw_disc(x, y, 3.9f, color_set_alpha(core, 225u));
    Color spec = color_mix(style->cap, AV_COL_BONE, 0.88f);
    av_draw_disc(x - 1.7f, y - 1.7f, 1.5f, color_set_alpha(spec, 190u));
}

static void draw_dial_ring(ms_state_t state, const ms_style_t *style, float active_pct,
                           const ms_ui_t *U, uint32_t tick, bool include_cap,
                           bool allow_flare)
{
    const float cx = (float)AV_CX;
    const float cy = (float)AV_CY;
    const float r = (float)AV_RING_R;
    const float w = (float)AV_RING_W;

    Color track_base = color_mix(AV_COL_TRACK, AV_COL_VOID, 0.12f);
    av_draw_ring_arc(cx, cy, r, w, AV_RING_START_DEG, AV_RING_SWEEP_DEG, track_base);
    /* Milled three-step channel: lit outer shoulder, base, soft inner shade
     * and a crisp inner cut line give the dormant track hardware depth
     * (every layer stays below ink thresholds used by the ring probe). */
    av_draw_ring_arc(cx, cy, r + w * 0.5f - 1.5f, 2.6f,
                     AV_RING_START_DEG, AV_RING_SWEEP_DEG, AV_COL_BEVEL_LIGHT);
    av_draw_ring_arc(cx, cy, r - w * 0.5f + 2.8f, 3.8f,
                     AV_RING_START_DEG, AV_RING_SWEEP_DEG,
                     color_mix(AV_COL_TRACK, AV_COL_VOID, 0.42f));
    av_draw_ring_arc(cx, cy, r - w * 0.5f + 0.8f, 1.2f,
                     AV_RING_START_DEG, AV_RING_SWEEP_DEG, AV_COL_BEVEL_DEEP);

    if (style->dashed) {
        /* Refined stale/offline/unpaired scale: finer beads seated in the
         * track, still clearly distinct from a solid live arc. */
        Color bead = color_mix(style->arc, AV_COL_BONE, 0.16f);
        av_draw_ring_dashed(cx, cy, r, 7.0f, AV_RING_START_DEG, AV_RING_SWEEP_DEG,
                            1.1f, 6.2f, bead);
    } else {
        float pct = clamp_float(active_pct, 0.0f, 100.0f);
        float sweep = pct * (AV_RING_SWEEP_DEG / 100.0f);
        if (sweep > 0.05f) {
            av_draw_ring_arc(cx, cy, r, w, AV_RING_START_DEG, sweep, style->arc);
            if (style->hatch) {
                av_draw_ring_hatch(cx, cy, r, w, AV_RING_START_DEG, sweep,
                                   7.0f, 2.6f, AV_COL_VOID);
            }
        }
    }

    if (style->ticks) {
        draw_ticks(style);
    }
    if (include_cap) {
        draw_dial_cap(state, style, active_pct, U, tick, allow_flare);
    }
}

/* ------------------------------------------------------------------------- */
/* Drawing: inner dial content                                               */
/* ------------------------------------------------------------------------- */
static void draw_provider(const av_game_view_t *view, int lens)
{
    char text[64];
    provider_text(view, lens, text, sizeof(text));

    static const struct {
        int px;
        int tracking;
    } opts[] = {
        { 16, 1 }, { 16, 0 }, { 14, 1 }, { 14, 0 }, { 13, 0 }, { 12, 0 }
    };

    int chosen_px = 12;
    int chosen_tr = 0;
    bool found = false;
    for (size_t i = 0; i < sizeof(opts) / sizeof(opts[0]); ++i) {
        int px = opts[i].px;
        int tr = opts[i].tracking;
        int lh = av_font_line_height(AV_FACE_MONO, px);
        int ch = av_font_cap_height(AV_FACE_MONO, px);
        int pad = (lh - ch) / 2;
        if (pad < 0) {
            pad = 0;
        }
        int cap_top = MS_PROVIDER_Y + pad;
        int w = av_text_measure(AV_FACE_MONO, px, tr, text);
        if (fits_inner_span(cap_top, cap_top + ch, w, 5)) {
            chosen_px = px;
            chosen_tr = tr;
            found = true;
            break;
        }
    }
    if (!found) {
        chosen_px = opts[sizeof(opts) / sizeof(opts[0]) - 1].px;
        chosen_tr = opts[sizeof(opts) / sizeof(opts[0]) - 1].tracking;
    }
    av_text_draw_centered(AV_FACE_MONO, chosen_px, chosen_tr, text,
                          AV_CX, MS_PROVIDER_Y,
                          color_mix(AV_COL_ASH, AV_COL_BONE, 0.14f));
}

/* v0.8 lens indicator: 3 dots when extra/30D is available, else 2; the active
 * window reads as a short accent capsule (same ink run 2..9 px) and inactive
 * windows as quiet beads. Active follows ui->accent_theme (v0.9), inactive
 * beads sit between tick-minor and ash. Omitted in large type. */
static void draw_lens_indicator(int lens, bool extra_available, const ms_ui_t *U)
{
    if (U->large) {
        return;
    }
    int count = extra_available ? 3 : 2;
    if (lens < 0 || lens >= count) {
        lens = 0;
    }
    const float pitch = (float)MS_LENS_DOT_PITCH;
    const float cy = (float)MS_LENS_DOT_CY;
    float x0 = (float)AV_CX - pitch * (float)(count - 1) * 0.5f;
    Color bead = color_set_alpha(AV_COL_ASH, 200u);
    for (int i = 0; i < count; ++i) {
        float cx = x0 + pitch * (float)i;
        if (i == lens) {
            av_draw_round_rect_fill(cx - 4.0f, cy - 2.0f, 9.0f, 5.0f,
                                    2.5f, U->accent);
        } else {
            av_draw_disc(cx, cy, (float)MS_LENS_DOT_R, bead);
        }
    }
}

static void draw_tilde(float x, float w, int cap_top, int cap_h, Color color, int hero_px)
{
    float cy = (float)cap_top + (float)cap_h * 0.42f;
    float amp = (float)cap_h * 0.075f;
    if (amp < 3.0f) {
        amp = 3.0f;
    }
    float thick = (float)hero_px * 0.05f;
    if (thick < 3.5f) {
        thick = 3.5f;
    }
    if (thick > 6.0f) {
        thick = 6.0f;
    }
    const int segs = 10;
    float px = x;
    float py = cy;
    for (int i = 1; i <= segs; ++i) {
        float t = (float)i / (float)segs;
        float nx = x + w * t;
        float ny = cy - amp * sinf(t * MS_TWO_PI);
        av_draw_line_aa(px, py, nx, ny, thick, color);
        px = nx;
        py = ny;
    }
}

static void draw_hero(ms_state_t state, const ms_style_t *style, const ms_layout_t *L,
                      const char *num_text)
{
    /* Optical baseline fix: the baked hero glyph ink sits 2 px above the
     * cap-height box, so nudge digits/tilde down to align the digit bottom
     * with "%" at y=217 (target ink top/bottom 144/145..217). */
    const int hero_shift = 2;
    int y_digits = y_top_for_cap_top(AV_FACE_DISPLAY_BOLD, L->hero_px, L->hero_cap_top) +
                   hero_shift;
    int num_w = av_text_measure(AV_FACE_DISPLAY_BOLD, L->hero_px, 0, num_text);

    if (state == MS_UNPAIRED) {
        av_text_draw(AV_FACE_DISPLAY_BOLD, L->hero_px, 0, num_text,
                     AV_CX - num_w / 2, y_digits, style->digit);
        return;
    }

    int pct_w = av_text_measure(AV_FACE_DISPLAY_BOLD, L->pct_px, 0, "%");
    int tilde_part = L->has_tilde ? (L->tilde_w + L->tilde_gap) : 0;
    int total = tilde_part + num_w + L->pct_gap + pct_w;
    int x = AV_CX - total / 2;
    if (L->has_tilde) {
        draw_tilde((float)x, (float)L->tilde_w, L->hero_cap_top + hero_shift,
                   L->hero_cap_h, style->digit, L->hero_px);
        x += tilde_part;
    }
    av_text_draw(AV_FACE_DISPLAY_BOLD, L->hero_px, 0, num_text, x, y_digits, style->digit);
    x += num_w + L->pct_gap;

    int pct_ch = face_cap_height(AV_FACE_DISPLAY_BOLD, L->pct_px);
    int pct_cap_top = L->hero_cap_bottom - pct_ch; /* baseline-aligned with digits */
    int y_pct = y_top_for_cap_top(AV_FACE_DISPLAY_BOLD, L->pct_px, pct_cap_top);
    av_text_draw(AV_FACE_DISPLAY_BOLD, L->pct_px, 0, "%", x, y_pct, style->percent);
}

static void draw_eta_row(const ms_style_t *style, const ms_layout_t *L,
                         const char *prefix, const char *value)
{
    if (L->eta_en_mixed) {
        const int pre_px = 16;
        const int pre_tr = 1;
        const int val_px = L->eta_value_px;
        int w_pre = (prefix[0] != '\0') ? av_text_measure(AV_FACE_MONO, pre_px, pre_tr, prefix) : 0;
        int w_val = (value[0] != '\0') ? av_text_measure(AV_FACE_DISPLAY_BOLD, val_px, 0, value) : 0;
        int x = AV_CX - (w_pre + w_val) / 2;
        int val_pad = text_cap_pad(AV_FACE_DISPLAY_BOLD, val_px);
        int val_cap_top = L->eta_y_top + val_pad;
        int val_cap_bottom = val_cap_top + face_cap_height(AV_FACE_DISPLAY_BOLD, val_px);
        int pre_ch = face_cap_height(AV_FACE_MONO, pre_px);
        int pre_cap_top = val_cap_bottom - pre_ch;
        int y_pre = y_top_for_cap_top(AV_FACE_MONO, pre_px, pre_cap_top);
        if (w_pre > 0) {
            av_text_draw(AV_FACE_MONO, pre_px, pre_tr, prefix, x, y_pre, AV_COL_ASH);
        }
        if (w_val > 0) {
            av_text_draw(AV_FACE_DISPLAY_BOLD, val_px, 0, value, x + w_pre,
                         L->eta_y_top, style->eta_value);
        }
        return;
    }
    if (L->eta_mixed) {
        bool has_approx = false;
        bool has_unit = false;
        char num[24];
        char val[32];
        zh_eta_split(prefix, value, &has_approx, num, sizeof(num), &has_unit);
        zh_eta_value_text(has_approx, num, val, sizeof(val));

        int pre_px = L->eta_prefix_px;
        int val_px = L->eta_value_px;
        int unit_px = L->eta_unit_px;
        const char *pre_text = MS_ZH_OUT;
        int w_pre = av_text_measure(AV_FACE_CJK, pre_px, 0, pre_text);
        int w_val = av_text_measure(AV_FACE_DISPLAY, val_px, 0, val);
        int w_unit = has_unit ? av_text_measure(AV_FACE_CJK, unit_px, 0, MS_ZH_MIN) : 0;
        int total = w_pre + MS_ETA_GAP_PREFIX + w_val +
                    (has_unit ? MS_ETA_GAP_UNIT + w_unit : 0);
        int x = AV_CX - total / 2;
        int y_pre = y_top_for_line_center(AV_FACE_CJK, pre_px, L->eta_center_y);
        int y_val = y_top_for_line_center(AV_FACE_DISPLAY, val_px, L->eta_center_y);
        int y_unit = y_top_for_line_center(AV_FACE_CJK, unit_px, L->eta_center_y);
        Color pre_col = has_approx ? eta_prefix_color_for(prefix) : AV_COL_ASH;
        av_text_draw(AV_FACE_CJK, pre_px, 0, pre_text, x, y_pre, pre_col);
        x += w_pre + MS_ETA_GAP_PREFIX;
        av_text_draw(AV_FACE_DISPLAY, val_px, 0, val, x, y_val, style->eta_value);
        if (has_unit) {
            x += w_val + MS_ETA_GAP_UNIT;
            av_text_draw(AV_FACE_CJK, unit_px, 0, MS_ZH_MIN, x, y_unit,
                         style->eta_value);
        }
        return;
    }

    int px = L->eta_px;
    av_font_face_t face = L->eta_face;
    int tr = L->eta_tracking;
    int w_pre = (prefix[0] != '\0') ? av_text_measure(face, px, tr, prefix) : 0;
    int w_val = (value[0] != '\0') ? av_text_measure(face, px, tr, value) : 0;
    int x = AV_CX - (w_pre + w_val) / 2;
    if (w_pre > 0) {
        av_text_draw(face, px, tr, prefix, x, L->eta_y_top,
                     eta_prefix_color_for(prefix));
    }
    if (w_val > 0) {
        av_text_draw(face, px, tr, value, x + w_pre, L->eta_y_top, style->eta_value);
    }
}

static void draw_subtext(ms_state_t state, const ms_style_t *style, const ms_layout_t *L,
                         const ms_ui_t *U)
{
    const char *text;
    if (U->zh) {
        text = (state == MS_WARN80) ? MS_ZH_WARN_SUB : MS_ZH_CRIT_SUB;
    } else {
        text = (state == MS_WARN80) ? "Keep some in reserve." : "Hold the big push.";
    }
    av_text_draw_centered(L->sub_face, L->sub_px, L->sub_tracking, text,
                          AV_CX, L->sub_y_top, style->subtext);
}

static void draw_chip(const ms_style_t *style, const ms_layout_t *L, const char *text)
{
    int x = AV_CX - L->chip_w / 2;
    int y = L->chip_y;
    float w = (float)L->chip_w;
    float h = (float)L->chip_h;
    float r = h * 0.5f;

    if (style->chip_filled) {
        Color top = style->chip_fill_top;
        av_draw_round_rect_gradient_v((float)x, (float)y, w, h, r, top, style->chip_fill);
        av_draw_line_aa((float)x + r, (float)y + 2.0f,
                        (float)x + w - r, (float)y + 2.0f, 1.0f,
                        av_with_alpha(AV_COL_SHEEN, 78));
        av_draw_line_aa((float)x + r * 0.7f, (float)y + h - 2.2f,
                        (float)x + w - r * 0.7f, (float)y + h - 2.2f, 1.0f,
                        av_with_alpha(AV_COL_VOID, 46));
    } else {
        av_draw_round_rect_gradient_v((float)x, (float)y, w, h, r,
                                      AV_COL_CHIP_TOP, AV_COL_CHIP_BOT);
        av_draw_round_rect_stroke((float)x, (float)y, w, h, r, 1.6f, style->chip_stroke);
        av_draw_line_aa((float)x + r, (float)y + 2.0f,
                        (float)x + w - r, (float)y + 2.0f, 1.0f,
                        av_with_alpha(AV_COL_HAIRLINE_BASE, 92));
    }
    int aw = 0;
    int cw = 0;
    (void)chip_text_width(text, L->chip_px, L->chip_tr, &aw, &cw);
    if (cw == 0) {
        int lh = av_font_line_height(AV_FACE_DISPLAY_BOLD, L->chip_px);
        int ty = y + (L->chip_h - lh) / 2;
        av_text_draw_centered(AV_FACE_DISPLAY_BOLD, L->chip_px, L->chip_tr, text,
                              AV_CX, ty, style->chip_text);
        return;
    }
    size_t off = chip_cjk_offset(text);
    char prefix[48];
    size_t n = off < sizeof(prefix) - 1 ? off : sizeof(prefix) - 1;
    memcpy(prefix, text, n);
    prefix[n] = '\0';
    int cjk_px = (L->chip_px > 18) ? L->chip_px - 2 : L->chip_px;
    int total = aw + cw;
    int tx = AV_CX - total / 2;
    int lh_ascii = av_font_line_height(AV_FACE_DISPLAY_BOLD, L->chip_px);
    int lh_cjk = av_font_line_height(AV_FACE_CJK, cjk_px);
    int ty_ascii = y + (L->chip_h - lh_ascii) / 2;
    int ty_cjk = y + (L->chip_h - lh_cjk) / 2;
    if (n > 0) {
        av_text_draw(AV_FACE_DISPLAY_BOLD, L->chip_px, L->chip_tr, prefix,
                     tx, ty_ascii, style->chip_text);
    }
    av_text_draw(AV_FACE_CJK, cjk_px, 0, text + off, tx + aw, ty_cjk,
                 style->chip_text);
}

/* ------------------------------------------------------------------------- */
/* Drawing: reset row, week row, low battery, hint                           */
/* ------------------------------------------------------------------------- */
static void draw_reset_arrow(float x0, float cy, float w, Color color, float stroke_w)
{
    float tip = x0 + w;
    float head_x = tip - w * 0.32f;
    float head_dy = w * 0.25f;
    av_draw_line_aa(x0 + 1.0f, cy, tip - 0.5f, cy, stroke_w, color);
    av_draw_line_aa(tip, cy, head_x, cy - head_dy, stroke_w, color);
    av_draw_line_aa(tip, cy, head_x, cy + head_dy, stroke_w, color);
}

static void draw_reset_row(ms_state_t state, const av_game_view_t *view, const ms_ui_t *U,
                           int lens)
{
    char clock[12];
    copy_ascii_bounded(clock, sizeof(clock), view->reset_clock, sizeof(view->reset_clock));

    char time_text[24];
    char text[64];
    time_text[0] = '\0';
    text[0] = '\0';
    const char *label = U->zh ? MS_ZH_RESET : "RESET";
    bool show_label = false;
    bool show_target = false;
    Color label_color = AV_COL_ASH;
    Color text_color = AV_COL_BONE;

    if (state == MS_UNPAIRED) {
        snprintf(text, sizeof(text), "PAIR TO START");
        text_color = AV_COL_SYNC;
        label_color = AV_COL_SYNC;
    } else if (state == MS_STALE || state == MS_OFFLINE) {
        int age = view->age_minutes;
        if (age > 999) {
            age = 999;
        }
        if (age > 0) {
            snprintf(text, sizeof(text), "AGE %dm", age);
        } else {
            snprintf(text, sizeof(text), "AGE --");
        }
        text_color = AV_COL_ASH;
        label_color = AV_COL_ASH;
    } else {
        if (lens != 0) {
            format_compact_reset(view->reset_seconds, time_text, sizeof(time_text));
        } else {
            int total = clamp_int(view->reset_seconds, 0, 359999);
            int hh = total / 3600;
            int mm = (total % 3600) / 60;
            int ss = total % 60;
            snprintf(time_text, sizeof(time_text), "%02d:%02d:%02d", hh, mm, ss);
        }
        show_label = true;
        show_target = (lens == 0) && (clock[0] != '\0');
        label_color = AV_COL_ASH;
        text_color = AV_COL_BONE;
    }

    static const int sizes_normal[] = { 26, 24, 22, 20, 18 };
    static const int sizes_large[] = { 28, 26, 24, 22, 20, 18 };
    const int *sizes = U->large ? sizes_large : sizes_normal;
    int count = U->large ? (int)(sizeof(sizes_large) / sizeof(sizes_large[0]))
                         : (int)(sizeof(sizes_normal) / sizeof(sizes_normal[0]));
    int label_cjk_px = U->large ? 22 : 20;
    int arrow_w = U->large ? 24 : 22;
    float arrow_stroke = U->large ? 2.4f : 2.2f;

    int chosen = sizes[count - 1];
    int lw = 0, tw1 = 0, tw2 = 0;
    for (int i = 0; i < count; ++i) {
        int px = sizes[i];
        chosen = px;
        if (show_label) {
            if (U->zh) {
                lw = av_text_measure(AV_FACE_CJK, label_cjk_px, 0, label);
            } else {
                lw = av_text_measure(AV_FACE_DISPLAY, px, 0, label);
            }
            tw1 = av_text_measure(AV_FACE_DISPLAY, px, 0, time_text);
            tw2 = show_target ? av_text_measure(AV_FACE_DISPLAY, px, 0, clock) : 0;
            int total = lw + MS_RESET_LABEL_GAP + tw1 +
                        (show_target ? (2 * MS_RESET_ARROW_GAP + arrow_w + tw2) : 0);
            if (total + 2 * MS_SAFE_SIDE <= AV_SCREEN_W) {
                break;
            }
        } else {
            lw = 0;
            tw1 = av_text_measure(AV_FACE_DISPLAY, px, 0, text);
            tw2 = 0;
            if (tw1 + 2 * MS_SAFE_SIDE <= AV_SCREEN_W) {
                break;
            }
        }
    }

    int total_w;
    if (show_label) {
        total_w = lw + MS_RESET_LABEL_GAP + tw1 +
                  (show_target ? (2 * MS_RESET_ARROW_GAP + arrow_w + tw2) : 0);
    } else {
        total_w = tw1;
    }
    int x = AV_CX - total_w / 2;
    if (x < MS_SAFE_SIDE) {
        x = MS_SAFE_SIDE;
    }
    int y = y_top_for_cap_center(AV_FACE_DISPLAY, chosen, MS_RESET_CAP_CY);
    if (!show_label) {
        av_text_draw_centered(AV_FACE_DISPLAY, chosen, 0, text, AV_CX, y, text_color);
        return;
    }

    if (U->zh) {
        int lh = face_line_height(AV_FACE_CJK, label_cjk_px, 5, 4);
        int y_label = MS_RESET_CAP_CY - lh / 2;
        av_text_draw(AV_FACE_CJK, label_cjk_px, 0, label, x, y_label, label_color);
    } else {
        av_text_draw(AV_FACE_DISPLAY, chosen, 0, label, x, y, label_color);
    }
    int cur = x + lw + MS_RESET_LABEL_GAP;
    av_text_draw(AV_FACE_DISPLAY, chosen, 0, time_text, cur, y, text_color);
    cur += tw1;
    if (show_target) {
        cur += MS_RESET_ARROW_GAP;
        draw_reset_arrow((float)cur, (float)MS_RESET_CAP_CY, (float)arrow_w,
                         text_color, arrow_stroke);
        cur += arrow_w + MS_RESET_ARROW_GAP;
        av_text_draw(AV_FACE_DISPLAY, chosen, 0, clock, cur, y, text_color);
    }
}

typedef struct {
    int pct;
    int dot;
    int sep;
    int clock;
    int total;
} week_val_w_t;

static week_val_w_t week_value_widths(ms_state_t state, int val_px, int tr, int dot_gap,
                                      const char *pct_text, const char *dot, const char *clock)
{
    week_val_w_t w = { 0, 0, 0, 0, 0 };
    if (state == MS_UNPAIRED) {
        w.total = av_text_measure(AV_FACE_MONO, val_px, tr, "--");
        return w;
    }
    w.pct = av_text_measure(AV_FACE_MONO, val_px, tr, pct_text);
    w.dot = av_text_measure(AV_FACE_MONO, val_px, tr, dot);
    w.sep = w.dot + 2 * dot_gap;
    w.clock = av_text_measure(AV_FACE_MONO, val_px, tr, clock);
    w.total = w.pct + w.sep + w.clock;
    return w;
}

static bool zh_week_split_clock(const char *clock, char *weekday, size_t wd_cap,
                                char *time_text, size_t tm_cap)
{
    if (!clock || strncmp(clock, "MON ", 4) != 0 || clock[4] == '\0') {
        return false;
    }
    if (weekday && wd_cap > 0) {
        snprintf(weekday, wd_cap, "%s", MS_ZH_WEEKDAY);
    }
    if (time_text && tm_cap > 0) {
        snprintf(time_text, tm_cap, "%s", clock + 4);
    }
    return true;
}

static void draw_week_row(ms_state_t state, const av_game_view_t *view,
                          const ms_style_t *style, const ms_ui_t *U)
{
    const int week_cy = U->large ? MS_WEEK_CY_LARGE : MS_WEEK_CY_NORMAL;
    char clock[20];
    copy_ascii_bounded(clock, sizeof(clock), view->week_reset_clock, sizeof(view->week_reset_clock));
    if (clock[0] == '\0') {
        snprintf(clock, sizeof(clock), "--");
    }
    int pct = clamp_int(view->week_left_pct, 0, 100);
    char pct_text[12];
    snprintf(pct_text, sizeof(pct_text), "%d%%", pct);
    const char *dot = MS_UTF8_MIDDOT;
    const char *dot_sp = " " MS_UTF8_MIDDOT " ";
    const char *wk = U->zh ? MS_ZH_WEEK : "WK";
    av_font_face_t wk_face = U->zh ? AV_FACE_CJK : AV_FACE_MONO;
    int wk_px = U->zh ? (U->large ? 16 : 14) : (U->large ? 16 : 14);
    int wk_tr = U->zh ? 0 : (U->large ? 2 : 1);
    int wk_w = av_text_measure(wk_face, wk_px, wk_tr, wk);

    int val_px = 12;
    int tr = 0;
    int dot_gap = 3;
    int seg_w = MS_WEEK_SEG_W;
    int seg_h = U->large ? 16 : MS_WEEK_SEG_H;
    int seg_gap = MS_WEEK_SEG_GAP;
    float seg_r = U->large ? 3.0f : 2.5f;
    int gap1 = 8;
    int gap2 = 8;
    week_val_w_t vw = { 0, 0, 0, 0, 0 };
    int bar_w = 0;
    int total = AV_SCREEN_W;

    bool zh_weekday = false;
    char weekday[16] = { 0 };
    char time_text[16] = { 0 };
    if (U->zh && state != MS_UNPAIRED) {
        zh_weekday = zh_week_split_clock(clock, weekday, sizeof(weekday),
                                         time_text, sizeof(time_text));
    }
    int pct_w = 0;
    int dot_sp_w = 0;
    int wd_px = U->large ? 16 : 14;
    int wd_w = 0;
    int time_w = 0;
    int small_gap = U->large ? 3 : 4;

    if (zh_weekday) {
        val_px = U->large ? 18 : 16;
        tr = 1;
        seg_w = U->large ? 19 : 18;
        seg_h = U->large ? 16 : 14;
        seg_gap = MS_WEEK_SEG_GAP;
        seg_r = U->large ? 3.0f : 2.5f;
        gap1 = U->large ? 6 : 10;
        gap2 = U->large ? 6 : 12;
        wd_px = U->large ? 16 : 14;
        pct_w = av_text_measure(AV_FACE_MONO, val_px, tr, pct_text);
        dot_sp_w = av_text_measure(AV_FACE_MONO, val_px, tr, dot_sp);
        wd_w = av_text_measure(AV_FACE_CJK, wd_px, 0, weekday);
        time_w = av_text_measure(AV_FACE_MONO, val_px, tr, time_text);
        bar_w = MS_WEEK_SEGMENTS * seg_w + (MS_WEEK_SEGMENTS - 1) * seg_gap;
        total = wk_w + gap1 + bar_w + gap2 + pct_w + dot_sp_w + wd_w + small_gap + time_w;
        if (total + 2 * MS_SAFE_SIDE > AV_SCREEN_W) {
            val_px = U->large ? 16 : 14;
            wd_px = U->large ? 14 : 12;
            small_gap = 3;
            pct_w = av_text_measure(AV_FACE_MONO, val_px, tr, pct_text);
            dot_sp_w = av_text_measure(AV_FACE_MONO, val_px, tr, dot_sp);
            wd_w = av_text_measure(AV_FACE_CJK, wd_px, 0, weekday);
            time_w = av_text_measure(AV_FACE_MONO, val_px, tr, time_text);
            total = wk_w + gap1 + bar_w + gap2 + pct_w + dot_sp_w + wd_w + small_gap + time_w;
        }
        vw.pct = pct_w;
        vw.dot = dot_sp_w;
        vw.clock = time_w;
        vw.total = pct_w + dot_sp_w + wd_w + small_gap + time_w;
    } else if (!U->large) {
        static const int val_sizes[] = { 16, 14, 13, 12 };
        for (int i = 0; i < 4; ++i) {
            val_px = val_sizes[i];
            tr = (val_px >= 13) ? 1 : 0;
            dot_gap = (val_px >= 14) ? 4 : 3;
            vw = week_value_widths(state, val_px, tr, dot_gap, pct_text, dot, clock);
            bar_w = MS_WEEK_SEGMENTS * seg_w + (MS_WEEK_SEGMENTS - 1) * seg_gap;
            gap1 = (val_px == 16) ? 10 : 8;
            gap2 = (val_px == 16) ? 12 : 8;
            total = wk_w + gap1 + bar_w + gap2 + vw.total;
            if (total + 2 * MS_SAFE_SIDE <= AV_SCREEN_W) {
                break;
            }
        }
    } else {
        static const struct {
            int val_px;
            int seg_w;
            int seg_gap;
            int gap1;
            int gap2;
        } presets[] = {
            { 18, 20, 4, 10, 10 },
            { 18, 18, 4, 10, 10 },
            { 16, 20, 4, 8, 10 },
            { 16, 18, 4, 8, 12 },
            { 14, 18, 4, 8, 8 },
            { 13, 18, 4, 8, 8 },
            { 12, 18, 4, 8, 8 }
        };
        int pcount = (int)(sizeof(presets) / sizeof(presets[0]));
        for (int i = 0; i < pcount; ++i) {
            val_px = presets[i].val_px;
            tr = (val_px >= 13) ? 1 : 0;
            dot_gap = (val_px >= 14) ? 4 : 3;
            seg_w = presets[i].seg_w;
            seg_gap = presets[i].seg_gap;
            gap1 = presets[i].gap1;
            gap2 = presets[i].gap2;
            vw = week_value_widths(state, val_px, tr, dot_gap, pct_text, dot, clock);
            bar_w = MS_WEEK_SEGMENTS * seg_w + (MS_WEEK_SEGMENTS - 1) * seg_gap;
            total = wk_w + gap1 + bar_w + gap2 + vw.total;
            if (total + 2 * MS_SAFE_SIDE <= AV_SCREEN_W) {
                break;
            }
        }
    }

    int x = (AV_SCREEN_W - total) / 2;
    if (x < MS_SAFE_SIDE) {
        x = MS_SAFE_SIDE;
    }

    int wk_y = y_top_for_line_center(wk_face, wk_px, week_cy);
    av_text_draw(wk_face, wk_px, wk_tr, wk, x, wk_y, AV_COL_ASH);

    int bx = x + wk_w + gap1;
    int by = week_cy - seg_h / 2;
    const int pitch = seg_w + seg_gap;
    Color week_track_top = AV_COL_WELL_TOP;
    Color week_track_bot = AV_COL_WELL_BOT;
    for (int i = 0; i < MS_WEEK_SEGMENTS; ++i) {
        av_draw_round_rect_gradient_v((float)(bx + i * pitch), (float)by,
                                      (float)seg_w, (float)seg_h,
                                      seg_r, week_track_top, week_track_bot);
    }

    if (state != MS_UNPAIRED) {
        Color fill_top = color_mix(style->week_fill, AV_COL_BONE, 0.08f);
        Color fill_bot = color_mix(style->week_fill, AV_COL_VOID, 0.08f);
        int scaled = pct * MS_WEEK_SEGMENTS; /* 0..1000 */
        int full = scaled / 100;
        int rem = scaled % 100;
        if (full > MS_WEEK_SEGMENTS) {
            full = MS_WEEK_SEGMENTS;
        }
        for (int i = 0; i < full; ++i) {
            av_draw_round_rect_gradient_v((float)(bx + i * pitch), (float)by,
                                          (float)seg_w, (float)seg_h,
                                          seg_r, fill_top, fill_bot);
        }
        if (full < MS_WEEK_SEGMENTS && rem > 0) {
            int part = (seg_w * rem + 50) / 100;
            if (part < 2) {
                part = 2;
            }
            if (part > seg_w) {
                part = seg_w;
            }
            float pr = (float)part * 0.5f;
            if (pr > seg_r) {
                pr = seg_r;
            }
            av_draw_round_rect_gradient_v((float)(bx + full * pitch), (float)by,
                                          (float)part, (float)seg_h,
                                          pr, fill_top, fill_bot);
        }
    }

    int vx = bx + bar_w + gap2;
    if (state == MS_UNPAIRED) {
        int vy = y_top_for_line_center(AV_FACE_MONO, val_px, week_cy);
        av_text_draw(AV_FACE_MONO, val_px, tr, "--", vx, vy, AV_COL_ASH);
    } else if (zh_weekday) {
        int vy_mono = y_top_for_line_center(AV_FACE_MONO, val_px, week_cy);
        int vy_wd = y_top_for_line_center(AV_FACE_CJK, wd_px, week_cy);
        av_text_draw(AV_FACE_MONO, val_px, tr, pct_text, vx, vy_mono, style->week_pct);
        vx += pct_w;
        av_text_draw(AV_FACE_MONO, val_px, tr, dot_sp, vx, vy_mono, AV_COL_ASH);
        vx += dot_sp_w;
        av_text_draw(AV_FACE_CJK, wd_px, 0, weekday, vx, vy_wd, style->week_clock);
        vx += wd_w + small_gap;
        av_text_draw(AV_FACE_MONO, val_px, tr, time_text, vx, vy_mono, style->week_clock);
    } else {
        int vy = y_top_for_line_center(AV_FACE_MONO, val_px, week_cy);
        av_text_draw(AV_FACE_MONO, val_px, tr, pct_text, vx, vy, style->week_pct);
        vx += vw.pct + dot_gap;
        av_text_draw(AV_FACE_MONO, val_px, tr, dot, vx, vy, AV_COL_ASH);
        vx += vw.dot + dot_gap;
        av_text_draw(AV_FACE_MONO, val_px, tr, clock, vx, vy, style->week_clock);
    }
}

static void draw_low_battery_bar(const ms_ui_t *U)
{
    const int bar_y = MS_LOW_BATT_Y;
    const int bar_h = MS_LOW_BATT_H;
    const Color top = { 32, 14, 18, 255 };
    const Color bottom = { 12, 8, 9, 255 };
    const Color stroke = color_set_alpha(AV_COL_OVER, 230);

    if (U->zh) {
        const int lpx = 14;
        const int dpx = 13;
        const int ppx = 14;
        const char *lbl = MS_ZH_LOW_POWER;
        const char *plug = MS_ZH_PLUG_IN;
        char pct_text[16];
        snprintf(pct_text, sizeof(pct_text), "%d%%", U->battery_soc);
        int w_lbl = av_text_measure(AV_FACE_CJK, lpx, 0, lbl);
        int w_dot = av_text_measure(AV_FACE_MONO, dpx, 0, MS_UTF8_MIDDOT);
        int w_pct = av_text_measure(AV_FACE_MONO, ppx, 0, pct_text);
        int w_plug = av_text_measure(AV_FACE_CJK, lpx, 0, plug);
        const int g1 = 3, g2 = 4, g3 = 4, g4 = 3;
        int content_w = w_lbl + g1 + w_dot + g2 + w_pct + g3 + w_dot + g4 + w_plug;
        int bar_w = content_w + 36;
        int max_w = AV_SCREEN_W - 2 * MS_SAFE_SIDE;
        if (bar_w > max_w) {
            bar_w = max_w;
        }
        int bar_x = AV_CX - bar_w / 2;
        if (bar_x < MS_SAFE_SIDE) {
            bar_x = MS_SAFE_SIDE;
        }
        if (bar_x + bar_w > AV_SCREEN_W - MS_SAFE_SIDE) {
            bar_x = AV_SCREEN_W - MS_SAFE_SIDE - bar_w;
        }
        av_draw_round_rect_gradient_v((float)bar_x, (float)bar_y, (float)bar_w,
                                      (float)bar_h, 12.0f, top, bottom);
        av_draw_round_rect_stroke((float)bar_x, (float)bar_y, (float)bar_w,
                                  (float)bar_h, 12.0f, 1.2f, stroke);
        int x = bar_x + (bar_w - content_w) / 2;
        int cy = bar_y + bar_h / 2;
        int y_lbl = y_top_for_line_center(AV_FACE_CJK, lpx, cy);
        int y_dot = y_top_for_line_center(AV_FACE_MONO, dpx, cy);
        int y_pct = y_top_for_line_center(AV_FACE_MONO, ppx, cy);
        av_text_draw(AV_FACE_CJK, lpx, 0, lbl, x, y_lbl, AV_COL_OVER);
        x += w_lbl + g1;
        av_text_draw(AV_FACE_MONO, dpx, 0, MS_UTF8_MIDDOT, x, y_dot, AV_COL_ASH);
        x += w_dot + g2;
        av_text_draw(AV_FACE_MONO, ppx, 0, pct_text, x, y_pct, AV_COL_OVER);
        x += w_pct + g3;
        av_text_draw(AV_FACE_MONO, dpx, 0, MS_UTF8_MIDDOT, x, y_dot, AV_COL_ASH);
        x += w_dot + g4;
        av_text_draw(AV_FACE_CJK, lpx, 0, plug, x, y_lbl, AV_COL_OVER);
        return;
    }

    char text[64];
    snprintf(text, sizeof(text),
             "LOW POWER " MS_UTF8_MIDDOT " %d%% " MS_UTF8_MIDDOT " PLUG IN",
             U->battery_soc);
    int px = 13;
    int tracking = 1;
    int tw = av_text_measure(AV_FACE_MONO, px, tracking, text);
    if (tw + 36 + 2 * MS_SAFE_SIDE > AV_SCREEN_W) {
        px = 12;
        tw = av_text_measure(AV_FACE_MONO, px, tracking, text);
    }
    int bar_w = tw + 36;
    int bar_x = AV_CX - bar_w / 2;
    if (bar_x < MS_SAFE_SIDE) {
        bar_x = MS_SAFE_SIDE;
    }
    if (bar_x + bar_w > AV_SCREEN_W - MS_SAFE_SIDE) {
        bar_x = AV_SCREEN_W - MS_SAFE_SIDE - bar_w;
    }
    av_draw_round_rect_gradient_v((float)bar_x, (float)bar_y, (float)bar_w,
                                  (float)bar_h, 12.0f, top, bottom);
    av_draw_round_rect_stroke((float)bar_x, (float)bar_y, (float)bar_w,
                              (float)bar_h, 12.0f, 1.2f, stroke);
    int cy = bar_y + bar_h / 2;
    int ty = y_top_for_line_center(AV_FACE_MONO, px, cy);
    av_text_draw_centered(AV_FACE_MONO, px, tracking, text, AV_CX, ty, AV_COL_OVER);
}

static void draw_ai_pill(const ms_ui_t *U)
{
    /* v2.7: 48x24 capsule silhouette at (34,432), still entirely inside the
     * [26,92)x[430,468) hit zone, with 13 px "AI" label. A tiny accent dot +
     * accent stroke signal running sessions without changing the hit zone. */
    const bool running = U->agent_running > 0;
    const char *label = "AI";
    const int px = 13;
    const int tr = 1;
    const int lh = av_font_line_height(AV_FACE_MONO, px);
    const int tw = av_text_measure(AV_FACE_MONO, px, tr, label);
    const int x = MS_AI_PILL_X;
    const int y = MS_AI_PILL_Y;
    const int w = MS_AI_PILL_W;
    const int h = MS_AI_PILL_H;
    const float r = (float)h * 0.5f;
    av_draw_round_rect_gradient_v((float)x, (float)y, (float)w, (float)h, r,
                                  AV_COL_CHIP_TOP, AV_COL_CHIP_BOT);
    av_draw_round_rect_stroke((float)x, (float)y, (float)w, (float)h, r,
                              running ? 1.5f : 1.2f,
                              running ? U->accent : AV_COL_TICK_MAJOR);
    av_draw_line_aa((float)x + 9.0f, (float)y + 2.0f,
                    (float)x + (float)w - 9.0f, (float)y + 2.0f, 1.0f,
                    av_with_alpha(AV_COL_HAIRLINE_BASE, running ? 84 : 58));
    int ty = y + (h - lh) / 2;
    const float dot_space = running ? 8.0f : 0.0f;
    int tx = x + (int)(((float)w - ((float)tw + dot_space)) * 0.5f);
    if (running) {
        float dx = (float)tx + 2.4f;
        float dy = (float)y + (float)h * 0.5f;
        av_draw_circle_glow(dx, dy, 2.2f, 6.5f,
                            color_set_alpha(U->accent, 70u));
        av_draw_disc(dx, dy, 2.2f, U->accent);
        tx += (int)dot_space;
    }
    av_text_draw(AV_FACE_MONO, px, tr, label, tx, ty, AV_COL_BONE);
}

/* ------------------------------------------------------------------------- */
/* Public draw                                                               */
/* ------------------------------------------------------------------------- */
static void main_draw_content(const av_ui_state_t *ui,
                              const av_game_view_t *view, uint32_t tick,
                              bool animate, bool base_only)
{
    if (!view) {
        return;
    }

    ms_ui_t U;
    ms_ui_init(ui, &U);

    const int lens = ms_resolve_lens(ui, view);
    av_game_view_t v;
    ms_apply_lens_view(view, lens, &v);
    {
        const char *label = av_source_label(v.provider);
        if (label && label[0] != '\0') {
            U.provider = label;
        }
    }

    ms_state_t state = classify_view(&v);
    ms_style_t style = style_for(state);
    /* v0.9 accent theme: only the former AV_COL_SIGNAL cap/glow positions on
     * NORMAL/PACE follow the accent; caution/critical/over/sync caps stay. */
    if (state == MS_NORMAL || state == MS_PACE) {
        style.cap = U.accent;
    }
    float active_pct;
    if (base_only && !animate) {
        /* Static cache base always bakes the final target value; live cap
         * breathing/flare is supplied by av_main_screen_draw_live_overlay(). */
        active_pct = arc_target_pct(state, &v);
    } else {
        active_pct = anim_update_ex(&v, state, tick, U.reduce_motion, animate);
    }

    char num_text[8];
    if (state == MS_UNPAIRED) {
        snprintf(num_text, sizeof(num_text), "--");
    } else {
        int hp = clamp_int(v.hero_left_pct, 0, 100);
        snprintf(num_text, sizeof(num_text), "%d", hp);
    }

    char eta_prefix[24];
    char eta_value[24];
    build_eta_text(state, &v, lens, U.zh, eta_prefix, sizeof(eta_prefix),
                   eta_value, sizeof(eta_value));

    char chip_text[48];
    build_chip_text(state, &v, U.zh, chip_text, sizeof(chip_text));

    ms_layout_t L;
    compute_layout(state, &U, num_text, eta_prefix, eta_value, chip_text, &L);

    draw_top_bar(&U, tick, !base_only);
    draw_dial_ring(state, &style, active_pct, &U, tick, !base_only, true);
    draw_provider(&v, lens);
    draw_lens_indicator(lens, U.show_30d && view->extra_left_pct >= 0, &U);
    draw_hero(state, &style, &L, num_text);
    if (L.has_left) {
        av_text_draw_centered(L.left_face, L.left_px, L.left_tracking, L.left_text,
                              AV_CX, L.left_y_top, AV_COL_ASH);
    }
    if (L.has_eta) {
        draw_eta_row(&style, &L, eta_prefix, eta_value);
    }
    if (L.has_sub) {
        draw_subtext(state, &style, &L, &U);
    }
    draw_chip(&style, &L, chip_text);
    draw_reset_row(state, &v, &U, lens);
    /* Quiet hairline frames the lower instrument bands (reset + week). */
    av_draw_line_aa(64.0f, 407.5f, 416.0f, 407.5f, 1.0f,
                    (Color){ 29, 33, 40, 255 });
    av_draw_line_aa(184.0f, 407.5f, 296.0f, 407.5f, 1.0f,
                    av_with_alpha(AV_COL_HAIRLINE_BASE, 34));
    draw_week_row(state, &v, &style, &U);

    if (U.on_battery && U.battery_soc <= 5) {
        draw_low_battery_bar(&U);
    }
    if (!U.large) {
        draw_ai_pill(&U);
    }
}

void av_main_screen_draw_ui_layer(const av_ui_state_t *ui, const av_game_view_t *view,
                                  uint32_t tick, bool animate)
{
    main_draw_content(ui, view, tick, animate, false);
}

void av_main_screen_draw_ui_layer_base(const av_ui_state_t *ui,
                                       const av_game_view_t *view,
                                       uint32_t tick, bool animate)
{
    main_draw_content(ui, view, tick, animate, true);
}

/* v2.7 dynamic overlay for cached MAIN pages: draws only the breathing LIVE
 * dot and the ring end-cap (+glow). follow_animation is true immediately after
 * a live vector base draw; cached blits pass false so the cap uses the static
 * target baked into the cache base. */
void av_main_screen_draw_live_overlay(const av_ui_state_t *ui,
                                      const av_game_view_t *view,
                                      uint32_t tick, bool follow_animation)
{
    if (!view) {
        return;
    }
    ms_ui_t U;
    ms_ui_init(ui, &U);
    const int lens = ms_resolve_lens(ui, view);
    av_game_view_t v;
    ms_apply_lens_view(view, lens, &v);
    {
        const char *label = av_source_label(v.provider);
        if (label && label[0] != '\0') {
            U.provider = label;
        }
    }
    ms_state_t state = classify_view(&v);
    ms_style_t style = style_for(state);
    if (state == MS_NORMAL || state == MS_PACE) {
        style.cap = U.accent;
    }
    if (U.live && !U.stale) {
        ms_topbar_geom_t g;
        top_bar_geom(&U, &g);
        draw_top_bar_dot(&U, &g, tick);
    }
    if (style.cap_enabled && !style.dashed) {
        float active_pct = arc_target_pct(state, &v);
        if (follow_animation && s_anim.initialized && state_has_arc(state) &&
            !U.reduce_motion &&
            (int)v.provider == s_anim.last_provider &&
            (int)v.phase == s_anim.last_phase &&
            v.hero_left_pct == s_anim.last_hero_pct) {
            active_pct = clamp_float(anim_value(&s_anim, tick), 0.0f, 100.0f);
        }
        draw_dial_cap(state, &style, active_pct, &U, tick,
                      follow_animation);
    }
}

void av_main_screen_draw_ui(const av_ui_state_t *ui, const av_game_view_t *view,
                            uint32_t tick)
{
    ClearBackground(AV_COL_VOID);
    av_main_screen_draw_ui_layer(ui, view, tick, true);
}

void av_main_screen_draw(const av_game_view_t *view, uint32_t tick)
{
    av_main_screen_draw_ui(NULL, view, tick);
}
