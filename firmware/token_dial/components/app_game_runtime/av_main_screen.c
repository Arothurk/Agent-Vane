// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.4 main RUNWAY dial screen (crisp vector + OFL font renderer).
 *
 * Layout (480x480, ring center 240/212, R146, stroke 16):
 *   - top bar   : "TOKEN DIAL // 01" (Mono 16, bone, left 34), "(dot) DEMO"
 *                 (sync disc + Mono 16, right 446) and, on battery only, a
 *                 vector battery glyph + percent left of DEMO.
 *   - dial      : 300-degree open ring (gap at bottom 60..120 deg), 15-degree
 *                 ticks outside the ring, animated sweep with 260 ms cubic
 *                 ease-out, state hatches for WARN80/CRIT95/OVER, 9 px signal
 *                 cap at the active arc end with a restrained halo glow.
 *   - inner text: provider (Mono 14/16, ash), hero digits (Rajdhani Bold
 *                 112/104/88) + "%" (40/36) + optional vector "~", LEFT
 *                 (Mono 14 / CJK 14), OUT line (Rajdhani 26/28/30 normal,
 *                 Rajdhani 36 / CJK 36 large), WARN/CRIT hint (Mono 12 / CJK
 *                 14), status pill (Rajdhani Bold 20/18 normal, 22/20/18
 *                 large) with a subtle vertical gradient fill.
 *   - below ring: RESET countdown -> clock (Rajdhani 24 normal / 32 large),
 *                 weekly 10-segment bar (Mono 14/16/18 + 18x14 normal or
 *                 18x16 large segments), low-battery bar replacing the bottom
 *                 hint when on battery and soc <= 5, bottom hint (Mono 12 /
 *                 CJK 14).
 *
 * v0.4 additions: bilingual EN/ZH via AV_FACE_CJK, large-type layout,
 * battery demo indicator, reduce_motion snapping (arc transition and glow
 * breathing), and restrained card/glow material polish. The legacy entry
 * av_main_screen_draw() is an equivalent default-UI wrapper.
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
#define MS_ZH_OUT "\xE9\xA2\x84\xE8\xAE\xA1"                          /* 预计 */
#define MS_ZH_MIN "\xE5\x88\x86"                                      /* 分 */
#define MS_ZH_RESET "\xE9\x87\x8D\xE7\xBD\xAE"                        /* 重置 */
#define MS_ZH_WEEK "\xE5\x91\xA8"                                     /* 周 */
#define MS_ZH_WARN_SUB "\xE7\x95\x99\xE7\x82\xB9\xE4\xBD\x99\xE9\x87\x8F\xE3\x80\x82" /* 留点余量。 */
#define MS_ZH_CRIT_SUB "\xE7\x95\x99\xE6\x8A\x8A\xE5\x8A\xB2\xEF\xBC\x8C\xE7\xAD\x89\xE9\x87\x8D\xE7\xBD\xAE\xE3\x80\x82" /* 留把劲，等重置。 */
#define MS_ZH_HINT "\xE7\x82\xB9\xE5\x87\xBB\xE7\x8A\xB6\xE6\x80\x81 \xC2\xB7 \xE6\xA8\xAA\xE6\xBB\x91\xE6\x9D\xA5\xE6\xBA\x90" /* 点击状态 · 横滑来源 */
#define MS_ZH_LOW_POWER "\xE4\xBD\x8E\xE7\x94\xB5\xE9\x87\x8F"        /* 低电量 */
#define MS_ZH_PLUG_IN "\xE8\xAF\xB7\xE6\x8F\x92\xE7\x94\xB5"          /* 请插电 */

#define MS_DEG2RAD (3.14159265358979323846f / 180.0f)
#define MS_TWO_PI 6.28318530717958647692f

enum {
    MS_ARC_STEPS = 8,                 /* 8 ticks @30 Hz = 267 ms (~260 ms) */
    MS_HERO_CAP_TOP = 145,            /* top of hero digit caps */
    MS_CHIP_H = 36,
    MS_RESET_CAP_CY = 364,            /* visual cap center of reset row */
    MS_WEEK_CY = 404,
    MS_HINT_Y = 447,                  /* ink ends at y=460: 20 px safe margin */
    MS_LOW_BATT_Y = 431,
    MS_LOW_BATT_H = 24,
    MS_TOPBAR_Y = 40,
    MS_PROVIDER_Y = 104,
    MS_RING_INNER_R = AV_RING_R - AV_RING_W / 2, /* 138 */
    MS_SAFE_SIDE = 24,
    MS_WEEK_SEGMENTS = 10,
    MS_WEEK_SEG_W = 18,
    MS_WEEK_SEG_H = 14,
    MS_WEEK_SEG_GAP = 4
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

static Color color_lighten(Color c, float t)
{
    if (t < 0.0f) {
        t = 0.0f;
    }
    if (t > 1.0f) {
        t = 1.0f;
    }
    Color out = {
        (uint8_t)((float)c.r + (255.0f - (float)c.r) * t + 0.5f),
        (uint8_t)((float)c.g + (255.0f - (float)c.g) * t + 0.5f),
        (uint8_t)((float)c.b + (255.0f - (float)c.b) * t + 0.5f),
        c.a
    };
    return out;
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
    if (!ui) {
        return;
    }
    out->lang = (ui->lang == AV_LANG_ZH) ? AV_LANG_ZH : AV_LANG_EN;
    out->zh = (out->lang == AV_LANG_ZH);
    out->large = ui->large_type;
    out->reduce_motion = ui->reduce_motion;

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
            .chip_fill = AV_COL_CARBON, .chip_stroke = AV_COL_CAUTION, .chip_text = AV_COL_CAUTION,
            .subtext = AV_COL_CAUTION,
            .tick_minor = AV_COL_TICK_MINOR, .tick_major = AV_COL_TICK_MAJOR,
            .week_fill = AV_COL_BONE, .week_pct = AV_COL_BONE, .week_clock = AV_COL_ASH,
            .cap_enabled = true, .ticks = true
        };
    case MS_WARN80:
        return (ms_style_t) {
            .arc = AV_COL_CAUTION, .cap = AV_COL_BONE, .digit = AV_COL_BONE,
            .percent = AV_COL_CAUTION, .eta_value = AV_COL_CAUTION,
            .chip_fill = AV_COL_CAUTION, .chip_stroke = AV_COL_CAUTION, .chip_text = AV_COL_VOID,
            .subtext = AV_COL_CAUTION,
            .tick_minor = AV_COL_TICK_WARN, .tick_major = AV_COL_CAUTION,
            .week_fill = AV_COL_BONE, .week_pct = AV_COL_BONE, .week_clock = AV_COL_ASH,
            .hatch = true, .cap_enabled = true, .ticks = true, .chip_filled = true
        };
    case MS_CRIT95:
        return (ms_style_t) {
            .arc = AV_COL_CRITICAL, .cap = AV_COL_BONE, .digit = AV_COL_BONE,
            .percent = AV_COL_CRITICAL, .eta_value = AV_COL_CRITICAL,
            .chip_fill = AV_COL_CRITICAL, .chip_stroke = AV_COL_CRITICAL, .chip_text = AV_COL_VOID,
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
            .chip_fill = AV_COL_OVER, .chip_stroke = AV_COL_OVER, .chip_text = AV_COL_VOID,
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
            .chip_fill = AV_COL_CARBON, .chip_stroke = AV_COL_ASH, .chip_text = AV_COL_ASH,
            .subtext = AV_COL_ASH,
            .tick_minor = AV_COL_TICK_DIM_MINOR, .tick_major = AV_COL_TICK_DIM_MAJOR,
            .week_fill = AV_COL_WEEK_DIM, .week_pct = AV_COL_ASH, .week_clock = AV_COL_ASH,
            .ticks = true, .dashed = true
        };
    case MS_UNPAIRED:
        return (ms_style_t) {
            .arc = AV_COL_SYNC, .cap = AV_COL_SYNC, .digit = AV_COL_ASH,
            .percent = AV_COL_ASH, .eta_value = AV_COL_ASH,
            .chip_fill = AV_COL_CARBON, .chip_stroke = AV_COL_SYNC, .chip_text = AV_COL_SYNC,
            .subtext = AV_COL_ASH,
            .tick_minor = AV_COL_TICK_DIM_MINOR, .tick_major = AV_COL_TICK_DIM_MAJOR,
            .week_fill = AV_COL_DIM_BONE, .week_pct = AV_COL_ASH, .week_clock = AV_COL_ASH,
            .dashed = true
        };
    case MS_NORMAL:
    default:
        return (ms_style_t) {
            .arc = AV_COL_BONE, .cap = AV_COL_SIGNAL, .digit = AV_COL_BONE,
            .percent = AV_COL_SIGNAL, .eta_value = AV_COL_BONE,
            .chip_fill = AV_COL_CARBON, .chip_stroke = AV_COL_SIGNAL, .chip_text = AV_COL_SIGNAL,
            .subtext = AV_COL_SIGNAL,
            .tick_minor = AV_COL_TICK_MINOR, .tick_major = AV_COL_TICK_MAJOR,
            .week_fill = AV_COL_BONE, .week_pct = AV_COL_BONE, .week_clock = AV_COL_ASH,
            .cap_enabled = true, .ticks = true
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

/* Returns the arc fill percentage (0..100) to draw this frame. */
static float anim_update(const av_game_view_t *view, ms_state_t state, uint32_t tick,
                         bool reduce_motion)
{
    bool arc = state_has_arc(state);
    float target = 0.0f;
    if (arc) {
        target = (state == MS_OVER) ? 100.0f : (float)clamp_int(view->hero_left_pct, 0, 100);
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
static void provider_text(const av_game_view_t *view, char *out, size_t cap)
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
    snprintf(out, cap, "%s " MS_UTF8_MIDDOT " 5H", label);
}

static void build_eta_text(ms_state_t state, const av_game_view_t *view, bool zh,
                           char *prefix, size_t pcap, char *value, size_t vcap)
{
    prefix[0] = '\0';
    value[0] = '\0';
    if (state == MS_UNPAIRED) {
        return;
    }
    if (state == MS_OVER) {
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
    if (zh) {
        snprintf(prefix, pcap, MS_ZH_OUT " " MS_UTF8_APPROX " ");
    } else {
        snprintf(prefix, pcap, "OUT " MS_UTF8_APPROX " ");
    }
    int eta = view->eta_minutes;
    if (eta < 0) {
        snprintf(value, vcap, MS_UTF8_EMDASH);
    } else {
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

static void build_chip_text(ms_state_t state, const av_game_view_t *view,
                            char *buf, size_t cap)
{
    switch (state) {
    case MS_NORMAL:
        snprintf(buf, cap, "CRUISE");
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
        if (age > 999) {
            age = 999;
        }
        if (age > 0) {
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

/* ------------------------------------------------------------------------- */
/* Layout                                                                    */
/* ------------------------------------------------------------------------- */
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

/* Chinese ETA row: centered line box, measured with the CJK face. */
static int choose_eta_px_cjk(int preferred, int center_y, const char *prefix,
                             const char *value, int *out_y_top, int *out_lh)
{
    static const int sizes[] = { 36, 32, 28, 26, 24, 22, 20, 18, 16 };
    const int count = (int)(sizeof(sizes) / sizeof(sizes[0]));
    int start = count - 1;
    for (int i = 0; i < count; ++i) {
        if (sizes[i] <= preferred) {
            start = i;
            break;
        }
    }
    int chosen = sizes[count - 1];
    int chosen_y = 0;
    int chosen_lh = 0;
    for (int i = start; i < count; ++i) {
        int px = sizes[i];
        int lh = face_line_height(AV_FACE_CJK, px, 5, 4);
        int y_top = center_y - lh / 2;
        int w = 0;
        if (prefix[0] != '\0') {
            w += av_text_measure(AV_FACE_CJK, px, 0, prefix);
        }
        if (value[0] != '\0') {
            w += av_text_measure(AV_FACE_CJK, px, 0, value);
        }
        if (fits_inner_span(y_top, y_top + lh, w, 6)) {
            chosen = px;
            chosen_y = y_top;
            chosen_lh = lh;
            break;
        }
    }
    if (chosen_lh == 0) {
        chosen = sizes[count - 1];
        chosen_lh = face_line_height(AV_FACE_CJK, chosen, 5, 4);
        chosen_y = center_y - chosen_lh / 2;
    }
    if (out_y_top) {
        *out_y_top = chosen_y;
    }
    if (out_lh) {
        *out_lh = chosen_lh;
    }
    return chosen;
}

static bool chip_metrics_fit_ex(const char *chip_text, int chip_px, int chip_tr,
                                int chip_y, int chip_h, int hpad, int min_w, int *out_w)
{
    int tw = av_text_measure(AV_FACE_DISPLAY_BOLD, chip_px, chip_tr, chip_text);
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
        { 22, 42, 18, 104, 1 },
        { 20, 40, 14, 92, 1 },
        { 18, 38, 12, 92, 1 },
        { 18, 38, 10, 92, 0 }
    };
    static const struct {
        int px;
        int h;
        int pad;
        int min_w;
        int tr;
    } normal_opts[] = {
        { 20, 36, 18, 92, 1 },
        { 18, 36, 14, 92, 1 },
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
    static const int pct_sizes[3] = { 40, 40, 36 };
    static const int tilde_widths[3] = { 40, 37, 32 };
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
        L.pct_gap = 2;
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
                /* v0.3 geometry preserved for default EN main screen. */
                int left_ch = av_font_cap_height(AV_FACE_MONO, 14);
                if (left_ch < 1) {
                    left_ch = 10;
                }
                int left_cap_top = L.hero_cap_bottom + 8;
                int left_cap_bottom = left_cap_top + left_ch;
                L.left_face = AV_FACE_MONO;
                L.left_px = 14;
                L.left_tracking = 1;
                L.left_text = "LEFT";
                L.left_y_top = y_top_for_cap_top(AV_FACE_MONO, 14, left_cap_top);

                int eta_pref = 30;
                if (L.has_sub) {
                    eta_pref = 26;
                } else if (state == MS_OVER || state == MS_STALE || state == MS_OFFLINE) {
                    eta_pref = 28;
                }
                int eta_cap_top = left_cap_bottom + 6;
                L.eta_face = AV_FACE_DISPLAY;
                L.eta_tracking = 0;
                L.eta_px = choose_eta_px_caps(eta_pref, eta_cap_top, eta_prefix, eta_value, false);
                int eta_ch = face_cap_height(AV_FACE_DISPLAY, L.eta_px);
                int eta_cap_bottom = eta_cap_top + eta_ch;
                L.eta_y_top = y_top_for_cap_top(AV_FACE_DISPLAY, L.eta_px, eta_cap_top);

                if (L.has_sub) {
                    int sub_ch = av_font_cap_height(AV_FACE_MONO, 12);
                    if (sub_ch < 1) {
                        sub_ch = 8;
                    }
                    int sub_cap_top = eta_cap_bottom + 4;
                    L.sub_face = AV_FACE_MONO;
                    L.sub_px = 12;
                    L.sub_tracking = 1;
                    L.sub_y_top = y_top_for_cap_top(AV_FACE_MONO, 12, sub_cap_top);
                    L.chip_y = sub_cap_top + sub_ch + 8;
                } else {
                    L.chip_y = eta_cap_bottom + 12;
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
                int eta_ch = face_cap_height(AV_FACE_DISPLAY, L.eta_px);
                int eta_cap_bottom = eta_cap_top + eta_ch;
                L.eta_y_top = y_top_for_cap_top(AV_FACE_DISPLAY, L.eta_px, eta_cap_top);
                L.chip_y = eta_cap_bottom + 12;
            }
        } else {
            /* Chinese: CJK labels and line-box-centered row bands. */
            L.left_face = AV_FACE_CJK;
            L.left_px = large ? 16 : 14;
            L.left_tracking = 1;
            L.left_text = MS_ZH_LEFT;
            int left_lh = face_line_height(AV_FACE_CJK, L.left_px, 5, 4);
            L.left_y_top = 230 - left_lh / 2;

            if (state == MS_OVER) {
                /* OVER is a branded badge: keep Rajdhani glyphs. */
                int eta_cap_top = 242;
                L.eta_face = AV_FACE_DISPLAY;
                L.eta_tracking = 0;
                L.eta_px = choose_eta_px_caps(large ? 36 : 28, eta_cap_top,
                                              eta_prefix, eta_value, large);
                int eta_ch = face_cap_height(AV_FACE_DISPLAY, L.eta_px);
                L.eta_y_top = y_top_for_cap_top(AV_FACE_DISPLAY, L.eta_px, eta_cap_top);
                L.chip_y = eta_cap_top + eta_ch + 12;
            } else {
                L.eta_face = AV_FACE_CJK;
                L.eta_tracking = 0;
                int pref = large ? 36 : (L.has_sub ? 26 : 28);
                int center = large ? 258 : (L.has_sub ? 254 : 255);
                int eta_lh = 0;
                L.eta_px = choose_eta_px_cjk(pref, center, eta_prefix, eta_value,
                                             &L.eta_y_top, &eta_lh);
                if (L.has_sub) {
                    const char *sub_txt = (state == MS_WARN80) ? MS_ZH_WARN_SUB : MS_ZH_CRIT_SUB;
                    static const int sub_sizes[] = { 14, 13, 12 };
                    int sub_px = sub_sizes[2];
                    int sub_lh = face_line_height(AV_FACE_CJK, sub_px, 5, 4);
                    int sub_y = 278 - sub_lh / 2;
                    for (int s = 0; s < 3; ++s) {
                        int cand = sub_sizes[s];
                        int cand_lh = face_line_height(AV_FACE_CJK, cand, 5, 4);
                        int cand_y = 278 - cand_lh / 2;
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
                    L.chip_y = L.eta_y_top + eta_lh + (large ? 4 : 8);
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
    char pct_text[8];
    snprintf(pct_text, sizeof(pct_text), "%d%%", U->battery_soc);

    const int icon_w = 20;
    const int icon_h = 11;
    const int nub_w = 2;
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

    av_draw_round_rect_stroke(ix, iy, (float)icon_w, (float)icon_h, 3.0f, 1.4f, col);
    av_draw_round_rect_fill(ix + (float)icon_w + 1.0f, center_y - 2.5f,
                            (float)nub_w, 5.0f, 1.0f, col);

    float inner_x = ix + 2.6f;
    float inner_y = iy + 2.6f;
    float inner_max_w = (float)icon_w - 5.2f;
    float inner_h = (float)icon_h - 5.2f;
    float fill_w = inner_max_w * (float)U->battery_soc / 100.0f;
    if (U->battery_soc > 0 && fill_w < 2.0f) {
        fill_w = 2.0f;
    }
    if (fill_w > 0.0f) {
        av_draw_round_rect_fill(inner_x, inner_y, fill_w, inner_h, 1.2f, col);
    }

    int lh = face_line_height(AV_FACE_MONO, pct_px, 5, 4);
    int ty = (int)(center_y + 0.5f) - lh / 2;
    int tx = x0 + icon_w + nub_w + gap;
    av_text_draw(AV_FACE_MONO, pct_px, 0, pct_text, tx, ty, col);
}

static void draw_top_bar(const ms_ui_t *U)
{
    static const int sizes[] = { 16, 14, 12 };
    const int left_x = 34;
    const int right_x = 446;
    const char *left = "TOKEN DIAL // 01";
    const char *right = "DEMO";
    const int right_gap = 18; /* gap between left text and right group */
    const int dot_gap = 11;   /* dot center to right text */
    const float dot_r = 4.5f;

    int px = sizes[0];
    int lw = 0, rw = 0;
    for (size_t i = 0; i < sizeof(sizes) / sizeof(sizes[0]); ++i) {
        int cand = sizes[i];
        int tr = (cand >= 14) ? 1 : 0;
        lw = av_text_measure(AV_FACE_MONO, cand, tr, left);
        rw = av_text_measure(AV_FACE_MONO, cand, tr, right);
        px = cand;
        int total = left_x + lw + right_gap + (int)(dot_r * 2.0f) + 4 + rw;
        if (total <= right_x) {
            break;
        }
    }
    int tracking = (px >= 14) ? 1 : 0;
    int lh = av_font_line_height(AV_FACE_MONO, px);
    int y = MS_TOPBAR_Y;
    if (y + lh > 62) {
        y = 62 - lh;
    }
    if (y < 4) {
        y = 4;
    }

    int rx = right_x - rw;
    int min_rx = left_x + lw + right_gap;
    if (rx < min_rx) {
        rx = min_rx;
    }
    float dot_cx = (float)rx - (float)dot_gap;
    if (dot_cx - dot_r < (float)(left_x + lw + 6)) {
        dot_cx = (float)(left_x + lw + 6) + dot_r;
    }
    float dot_cy = (float)y + (float)lh * 0.5f;

    av_text_draw(AV_FACE_MONO, px, tracking, left, left_x, y, AV_COL_BONE);
    av_text_draw(AV_FACE_MONO, px, tracking, right, rx, y, AV_COL_SYNC);
    av_draw_disc(dot_cx, dot_cy, dot_r, AV_COL_SYNC);

    if (U->on_battery) {
        int min_left = left_x + lw + 10;
        float right_limit = dot_cx - dot_r - 12.0f;
        draw_battery_glyph(U, right_limit, dot_cy, min_left);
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
    for (int deg = 0; deg < 360; deg += 15) {
        if (deg > 60 && deg < 120) {
            continue; /* bottom opening of the ring */
        }
        bool major = (deg == 0 || deg == 90 || deg == 180 || deg == 270);
        float r0 = major ? 155.5f : 157.5f;
        float r1 = major ? 165.0f : 164.0f;
        float width = major ? 2.4f : 2.0f;
        Color color = major ? style->tick_major : style->tick_minor;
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
    } else if (state == MS_PACE) {
        c = AV_COL_SIGNAL;
    }
    return c;
}

static unsigned glow_alpha_for(const ms_ui_t *U, uint32_t tick, unsigned base)
{
    if (U->reduce_motion) {
        return base;
    }
    float phase = (float)(tick % 72u) / 72.0f;
    float wave = sinf(phase * MS_TWO_PI);
    int a = (int)base + (int)(wave * 12.0f);
    if (a < 32) {
        a = 32;
    }
    if (a > 120) {
        a = 120;
    }
    return (unsigned)a;
}

static void draw_dial_ring(ms_state_t state, const ms_style_t *style, float active_pct,
                           const ms_ui_t *U, uint32_t tick)
{
    const float cx = (float)AV_CX;
    const float cy = (float)AV_CY;
    const float r = (float)AV_RING_R;
    const float w = (float)AV_RING_W;

    av_draw_ring_arc(cx, cy, r, w, AV_RING_START_DEG, AV_RING_SWEEP_DEG, AV_COL_TRACK);

    if (style->dashed) {
        /* Narrower bead chain inside the track: 0.6 deg dash + 8 deg gap yields
         * ~35 dotted marks around the 300-degree sweep with clear spacing. */
        av_draw_ring_dashed(cx, cy, r, 10.0f, AV_RING_START_DEG, AV_RING_SWEEP_DEG,
                            0.6f, 8.0f, style->arc);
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

    if (style->cap_enabled && !style->dashed) {
        float pct = clamp_float(active_pct, 0.0f, 100.0f);
        float sweep = pct * (AV_RING_SWEEP_DEG / 100.0f);
        if (sweep > 0.05f) {
            float x, y;
            polar_point(AV_RING_START_DEG + sweep, r, &x, &y);
            Color glow = color_set_alpha(cap_glow_color(state, style),
                                         glow_alpha_for(U, tick, 62u));
            av_draw_circle_glow(x, y, 9.0f, 22.0f, glow);
            av_draw_disc(x, y, 9.0f, style->cap);
        }
    }
}

/* ------------------------------------------------------------------------- */
/* Drawing: inner dial content                                               */
/* ------------------------------------------------------------------------- */
static void draw_provider(const av_game_view_t *view)
{
    char text[64];
    provider_text(view, text, sizeof(text));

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
                          AV_CX, MS_PROVIDER_Y, AV_COL_ASH);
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
    int y_digits = y_top_for_cap_top(AV_FACE_DISPLAY_BOLD, L->hero_px, L->hero_cap_top);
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
        draw_tilde((float)x, (float)L->tilde_w, L->hero_cap_top, L->hero_cap_h,
                   style->digit, L->hero_px);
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
    int px = L->eta_px;
    av_font_face_t face = L->eta_face;
    int tr = L->eta_tracking;
    int w_pre = (prefix[0] != '\0') ? av_text_measure(face, px, tr, prefix) : 0;
    int w_val = (value[0] != '\0') ? av_text_measure(face, px, tr, value) : 0;
    int x = AV_CX - (w_pre + w_val) / 2;
    if (w_pre > 0) {
        av_text_draw(face, px, tr, prefix, x, L->eta_y_top, AV_COL_ASH);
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
        Color top = color_lighten(style->chip_fill, 0.12f);
        av_draw_round_rect_gradient_v((float)x, (float)y, w, h, r, top, style->chip_fill);
    } else {
        Color top = { 27, 30, 34, 255 };
        Color bottom = { 13, 15, 18, 255 };
        av_draw_round_rect_gradient_v((float)x, (float)y, w, h, r, top, bottom);
        av_draw_round_rect_stroke((float)x + 1.0f, (float)y + 1.0f,
                                  w - 2.0f, h - 2.0f, r - 1.0f, 2.0f, style->chip_stroke);
    }
    int lh = av_font_line_height(AV_FACE_DISPLAY_BOLD, L->chip_px);
    int ty = y + (L->chip_h - lh) / 2;
    av_text_draw_centered(AV_FACE_DISPLAY_BOLD, L->chip_px, L->chip_tr, text,
                          AV_CX, ty, style->chip_text);
}

/* ------------------------------------------------------------------------- */
/* Drawing: reset row, week row, low battery, hint                           */
/* ------------------------------------------------------------------------- */
static void draw_reset_row(ms_state_t state, const av_game_view_t *view, const ms_ui_t *U)
{
    char clock[12];
    copy_ascii_bounded(clock, sizeof(clock), view->reset_clock, sizeof(view->reset_clock));

    char text[64];
    const char *label = U->zh ? MS_ZH_RESET : "RESET";
    bool show_label = false;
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
        int total = clamp_int(view->reset_seconds, 0, 359999);
        int hh = total / 3600;
        int mm = (total % 3600) / 60;
        int ss = total % 60;
        if (clock[0] != '\0') {
            snprintf(text, sizeof(text), "%02d:%02d:%02d " "\xE2\x86\x92" " %s",
                     hh, mm, ss, clock);
        } else {
            snprintf(text, sizeof(text), "%02d:%02d:%02d", hh, mm, ss);
        }
        show_label = true;
        label_color = AV_COL_ASH;
        text_color = AV_COL_BONE;
    }

    static const int sizes_normal[] = { 24, 22, 20, 18 };
    static const int sizes_large[] = { 32, 30, 28, 26, 24, 22, 20, 18 };
    const int *sizes = U->large ? sizes_large : sizes_normal;
    int count = U->large ? (int)(sizeof(sizes_large) / sizeof(sizes_large[0]))
                         : (int)(sizeof(sizes_normal) / sizeof(sizes_normal[0]));
    int label_cjk_px = U->large ? 24 : 20;
    int label_cjk_tr = 1;
    int gap = U->large ? 10 : 8;

    int chosen = sizes[count - 1];
    int lw = 0, mw = 0;
    for (int i = 0; i < count; ++i) {
        int px = sizes[i];
        if (!show_label) {
            lw = 0;
        } else if (U->zh) {
            lw = av_text_measure(AV_FACE_CJK, label_cjk_px, label_cjk_tr, label);
        } else {
            lw = av_text_measure(AV_FACE_DISPLAY, px, 0, label);
        }
        mw = av_text_measure(AV_FACE_DISPLAY, px, 0, text);
        chosen = px;
        int total = lw + (show_label ? gap : 0) + mw;
        if (total + 2 * MS_SAFE_SIDE <= AV_SCREEN_W) {
            break;
        }
    }
    int total_w = lw + (show_label ? gap : 0) + mw;
    int x = AV_CX - total_w / 2;
    if (x < MS_SAFE_SIDE) {
        x = MS_SAFE_SIDE;
    }
    int y = y_top_for_cap_center(AV_FACE_DISPLAY, chosen, MS_RESET_CAP_CY);
    if (show_label) {
        if (U->zh) {
            int lh = face_line_height(AV_FACE_CJK, label_cjk_px, 5, 4);
            int y_label = MS_RESET_CAP_CY - lh / 2;
            av_text_draw(AV_FACE_CJK, label_cjk_px, label_cjk_tr, label,
                         x, y_label, label_color);
        } else {
            av_text_draw(AV_FACE_DISPLAY, chosen, 0, label, x, y, label_color);
        }
        av_text_draw(AV_FACE_DISPLAY, chosen, 0, text, x + lw + gap, y, text_color);
    } else {
        av_text_draw_centered(AV_FACE_DISPLAY, chosen, 0, text, AV_CX, y, text_color);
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

static void draw_week_row(ms_state_t state, const av_game_view_t *view,
                          const ms_style_t *style, const ms_ui_t *U)
{
    char clock[20];
    copy_ascii_bounded(clock, sizeof(clock), view->week_reset_clock, sizeof(view->week_reset_clock));
    if (clock[0] == '\0') {
        snprintf(clock, sizeof(clock), "--");
    }
    int pct = clamp_int(view->week_left_pct, 0, 100);
    char pct_text[12];
    snprintf(pct_text, sizeof(pct_text), "%d%%", pct);
    const char *dot = MS_UTF8_MIDDOT;
    const char *wk = U->zh ? MS_ZH_WEEK : "WK";
    av_font_face_t wk_face = U->zh ? AV_FACE_CJK : AV_FACE_MONO;
    int wk_px = U->zh ? (U->large ? 18 : 14) : (U->large ? 16 : 14);
    int wk_tr = U->zh ? 1 : (U->large ? 2 : 1);
    int wk_w = av_text_measure(wk_face, wk_px, wk_tr, wk);

    int val_px = 12;
    int tr = 0;
    int dot_gap = 3;
    int seg_w = MS_WEEK_SEG_W;
    int seg_h = U->large ? 16 : MS_WEEK_SEG_H;
    int seg_gap = MS_WEEK_SEG_GAP;
    int gap1 = 8;
    int gap2 = 8;
    week_val_w_t vw = { 0, 0, 0, 0, 0 };
    int bar_w = 0;
    int total = AV_SCREEN_W;

    if (!U->large) {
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

    int wk_y = y_top_for_line_center(wk_face, wk_px, MS_WEEK_CY);
    av_text_draw(wk_face, wk_px, wk_tr, wk, x, wk_y, AV_COL_ASH);

    int bx = x + wk_w + gap1;
    int by = MS_WEEK_CY - seg_h / 2;
    const int pitch = seg_w + seg_gap;
    for (int i = 0; i < MS_WEEK_SEGMENTS; ++i) {
        av_draw_round_rect_fill((float)(bx + i * pitch), (float)by,
                                (float)seg_w, (float)seg_h,
                                2.5f, AV_COL_TRACK);
    }

    if (state != MS_UNPAIRED) {
        int scaled = pct * MS_WEEK_SEGMENTS; /* 0..1000 */
        int full = scaled / 100;
        int rem = scaled % 100;
        if (full > MS_WEEK_SEGMENTS) {
            full = MS_WEEK_SEGMENTS;
        }
        for (int i = 0; i < full; ++i) {
            av_draw_round_rect_fill((float)(bx + i * pitch), (float)by,
                                    (float)seg_w, (float)seg_h,
                                    2.5f, style->week_fill);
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
            if (pr > 2.5f) {
                pr = 2.5f;
            }
            av_draw_round_rect_fill((float)(bx + full * pitch), (float)by,
                                    (float)part, (float)seg_h,
                                    pr, style->week_fill);
        }
    }

    int vx = bx + bar_w + gap2;
    int vy = y_top_for_line_center(AV_FACE_MONO, val_px, MS_WEEK_CY);
    if (state == MS_UNPAIRED) {
        av_text_draw(AV_FACE_MONO, val_px, tr, "--", vx, vy, AV_COL_ASH);
    } else {
        av_text_draw(AV_FACE_MONO, val_px, tr, pct_text, vx, vy, style->week_pct);
        vx += vw.pct + dot_gap;
        av_text_draw(AV_FACE_MONO, val_px, tr, dot, vx, vy, AV_COL_ASH);
        vx += vw.dot + dot_gap;
        av_text_draw(AV_FACE_MONO, val_px, tr, clock, vx, vy, style->week_clock);
    }
}

static void draw_low_battery_bar(const ms_ui_t *U)
{
    char text[64];
    av_font_face_t face;
    int px;
    int tracking;
    if (U->zh) {
        snprintf(text, sizeof(text),
                 MS_ZH_LOW_POWER " " MS_UTF8_MIDDOT " %d%% " MS_UTF8_MIDDOT " " MS_ZH_PLUG_IN,
                 U->battery_soc);
        face = AV_FACE_CJK;
        px = 14;
        tracking = 0;
        if (av_text_measure(face, px, tracking, text) + 28 + 2 * MS_SAFE_SIDE > AV_SCREEN_W) {
            px = 13;
        }
        if (av_text_measure(face, px, tracking, text) + 28 + 2 * MS_SAFE_SIDE > AV_SCREEN_W) {
            px = 12;
        }
    } else {
        snprintf(text, sizeof(text),
                 "LOW POWER " MS_UTF8_MIDDOT " %d%% " MS_UTF8_MIDDOT " PLUG IN",
                 U->battery_soc);
        face = AV_FACE_MONO;
        px = 13;
        tracking = 1;
        if (av_text_measure(face, px, tracking, text) + 28 + 2 * MS_SAFE_SIDE > AV_SCREEN_W) {
            px = 12;
        }
    }
    int tw = av_text_measure(face, px, tracking, text);
    int bar_w = tw + 28;
    int bar_x = AV_CX - bar_w / 2;
    if (bar_x < MS_SAFE_SIDE) {
        bar_x = MS_SAFE_SIDE;
    }
    if (bar_x + bar_w > AV_SCREEN_W - MS_SAFE_SIDE) {
        bar_x = AV_SCREEN_W - MS_SAFE_SIDE - bar_w;
    }
    int bar_y = MS_LOW_BATT_Y;
    Color top = { 46, 18, 25, 255 };
    Color bottom = { 25, 10, 15, 255 };
    av_draw_round_rect_gradient_v((float)bar_x, (float)bar_y, (float)bar_w,
                                  (float)MS_LOW_BATT_H, 12.0f, top, bottom);
    av_draw_round_rect_stroke((float)bar_x, (float)bar_y, (float)bar_w,
                              (float)MS_LOW_BATT_H, 12.0f, 1.0f,
                              color_set_alpha(AV_COL_OVER, 120));
    int lh = face_line_height(face, px, 5, 4);
    int ty = bar_y + (MS_LOW_BATT_H - lh) / 2;
    av_text_draw_centered(face, px, tracking, text, AV_CX, ty, AV_COL_OVER);
}

static void draw_hint(const ms_ui_t *U)
{
    if (U->zh) {
        /* CJK 14 line box height 17: y_top 444 keeps ink bottom at 460. */
        static const int sizes[] = { 14, 13, 12 };
        int px = sizes[2];
        int y = 444;
        for (int i = 0; i < 3; ++i) {
            px = sizes[i];
            int lh = face_line_height(AV_FACE_CJK, px, 5, 4);
            y = 461 - lh;
            int w = av_text_measure(AV_FACE_CJK, px, 1, MS_ZH_HINT);
            if (w + 2 * MS_SAFE_SIDE <= AV_SCREEN_W) {
                break;
            }
        }
        av_text_draw_centered(AV_FACE_CJK, px, 1, MS_ZH_HINT, AV_CX, y, AV_COL_ASH);
    } else {
        av_text_draw_centered(AV_FACE_MONO, 12, 1,
                              "TAP: STATE " MS_UTF8_MIDDOT " SWIPE: SOURCE",
                              AV_CX, MS_HINT_Y, AV_COL_ASH);
    }
}

/* ------------------------------------------------------------------------- */
/* Public draw                                                               */
/* ------------------------------------------------------------------------- */
void av_main_screen_draw_ui(const av_ui_state_t *ui, const av_game_view_t *view,
                            uint32_t tick)
{
    ClearBackground(AV_COL_VOID);
    if (!view) {
        return;
    }

    ms_ui_t U;
    ms_ui_init(ui, &U);

    ms_state_t state = classify_view(view);
    ms_style_t style = style_for(state);
    float active_pct = anim_update(view, state, tick, U.reduce_motion);

    char num_text[8];
    if (state == MS_UNPAIRED) {
        snprintf(num_text, sizeof(num_text), "--");
    } else {
        int hp = clamp_int(view->hero_left_pct, 0, 100);
        snprintf(num_text, sizeof(num_text), "%d", hp);
    }

    char eta_prefix[24];
    char eta_value[24];
    build_eta_text(state, view, U.zh, eta_prefix, sizeof(eta_prefix),
                   eta_value, sizeof(eta_value));

    char chip_text[32];
    build_chip_text(state, view, chip_text, sizeof(chip_text));

    ms_layout_t L;
    compute_layout(state, &U, num_text, eta_prefix, eta_value, chip_text, &L);

    draw_top_bar(&U);
    draw_dial_ring(state, &style, active_pct, &U, tick);
    draw_provider(view);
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
    draw_reset_row(state, view, &U);
    draw_week_row(state, view, &style, &U);

    if (U.on_battery && U.battery_soc <= 5) {
        draw_low_battery_bar(&U);
    } else if (!U.large) {
        draw_hint(&U);
    }
}

void av_main_screen_draw(const av_game_view_t *view, uint32_t tick)
{
    av_main_screen_draw_ui(NULL, view, tick);
}
