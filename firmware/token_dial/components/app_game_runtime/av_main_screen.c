// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.3 main RUNWAY dial screen (crisp vector + OFL font renderer).
 *
 * Layout (480x480, ring center 240/212, R146, stroke 16):
 *   - top bar   : "TOKEN DIAL // 01" (Mono 16, bone, left 34) and
 *                 "(dot) DEMO" (sync disc + Mono 16, right 446)
 *   - dial      : 300-degree open ring (gap at bottom 60..120 deg), 15-degree
 *                 ticks outside the ring, animated sweep with 260 ms cubic
 *                 ease-out, state hatches for WARN80/CRIT95/OVER, 9 px signal
 *                 cap at the active arc end.
 *   - inner text: provider (Mono 14/16, ash), hero digits (Rajdhani Bold
 *                 112/104/88) + "%" (40/36) + optional vector "~", LEFT
 *                 (Mono 14 ash), OUT line (Rajdhani 26/28/30), WARN/CRIT
 *                 hint (Mono 12), status pill (Rajdhani Bold 20/18).
 *   - below ring: RESET countdown -> clock (Rajdhani 24), weekly 10-segment
 *                 bar (Mono 14/16 + 18x14 segments), bottom hint (Mono 12).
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

#define MS_DEG2RAD (3.14159265358979323846f / 180.0f)
#define MS_TWO_PI 6.28318530717958647692f

enum {
    MS_ARC_STEPS = 8,                 /* 8 ticks @30 Hz = 267 ms (~260 ms) */
    MS_HERO_CAP_TOP = 145,            /* top of hero digit caps */
    MS_CHIP_H = 36,
    MS_RESET_CAP_CY = 364,            /* visual cap center of reset row */
    MS_WEEK_CY = 404,
    MS_HINT_Y = 456,
    MS_TOPBAR_Y = 40,
    MS_PROVIDER_Y = 104,
    MS_RING_INNER_R = AV_RING_R - AV_RING_W / 2, /* 138 */
    MS_SAFE_SIDE = 16,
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
    int eta_px;
    int eta_y_top;
    int sub_y_top;
    int chip_y;
    int chip_px;
    int chip_w;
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
static float anim_update(const av_game_view_t *view, ms_state_t state, uint32_t tick)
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
        if (arc && prev_arc) {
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

static void build_eta_text(ms_state_t state, const av_game_view_t *view,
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
        snprintf(prefix, pcap, "OUT ");
        snprintf(value, vcap, MS_UTF8_EMDASH);
        return;
    }
    snprintf(prefix, pcap, "OUT " MS_UTF8_APPROX " ");
    int eta = view->eta_minutes;
    if (eta < 0) {
        snprintf(value, vcap, MS_UTF8_EMDASH);
    } else {
        if (eta > 9999) {
            eta = 9999;
        }
        snprintf(value, vcap, "%dm", eta);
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
static int choose_eta_px(int preferred, int cap_top, const char *prefix, const char *value)
{
    static const int sizes[] = { 30, 28, 26, 24, 22, 20, 18 };
    int start = 0;
    for (int i = 0; i < 7; ++i) {
        if (sizes[i] <= preferred) {
            start = i;
            break;
        }
    }
    for (int i = start; i < 7; ++i) {
        int px = sizes[i];
        int ch = av_font_cap_height(AV_FACE_DISPLAY, px);
        if (ch < 1) {
            ch = px * 2 / 3;
        }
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
    return 18;
}

static bool chip_metrics_fit(const char *chip_text, int chip_px, int chip_y, int *out_w)
{
    int tw = av_text_measure(AV_FACE_DISPLAY_BOLD, chip_px, 1, chip_text);
    int pad = (chip_px == 20) ? 18 : 14;
    int w = tw + 2 * pad;
    if (w < 92) {
        w = 92;
    }
    if (out_w) {
        *out_w = w;
    }
    return fits_inner_span(chip_y, chip_y + MS_CHIP_H, w, 6);
}

static void compute_layout(ms_state_t state, const char *num_text,
                           const char *eta_prefix, const char *eta_value,
                           const char *chip_text, ms_layout_t *out)
{
    static const int hero_sizes[3] = { 112, 104, 88 };
    static const int pct_sizes[3] = { 40, 40, 36 };
    static const int tilde_widths[3] = { 40, 37, 32 };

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
        L.hero_cap_h = av_font_cap_height(AV_FACE_DISPLAY_BOLD, L.hero_px);
        if (L.hero_cap_h < 1) {
            L.hero_cap_h = L.hero_px / 2;
        }
        L.hero_cap_bottom = L.hero_cap_top + L.hero_cap_h;

        L.has_left = (state != MS_UNPAIRED);
        L.has_eta = (state != MS_UNPAIRED);
        L.has_sub = (state == MS_WARN80 || state == MS_CRIT95);
        L.has_tilde = (state == MS_STALE || state == MS_OFFLINE);
        L.has_percent = (state != MS_UNPAIRED);

        if (state == MS_UNPAIRED) {
            L.chip_y = L.hero_cap_bottom + 24;
        } else {
            int left_ch = av_font_cap_height(AV_FACE_MONO, 14);
            if (left_ch < 1) {
                left_ch = 10;
            }
            int left_cap_top = L.hero_cap_bottom + 8;
            int left_cap_bottom = left_cap_top + left_ch;
            L.left_y_top = y_top_for_cap_top(AV_FACE_MONO, 14, left_cap_top);

            int eta_pref = 30;
            if (L.has_sub) {
                eta_pref = 26;
            } else if (state == MS_OVER || state == MS_STALE || state == MS_OFFLINE) {
                eta_pref = 28;
            }
            int eta_cap_top = left_cap_bottom + 6;
            L.eta_px = choose_eta_px(eta_pref, eta_cap_top, eta_prefix, eta_value);
            int eta_ch = av_font_cap_height(AV_FACE_DISPLAY, L.eta_px);
            if (eta_ch < 1) {
                eta_ch = L.eta_px * 2 / 3;
            }
            int eta_cap_bottom = eta_cap_top + eta_ch;
            L.eta_y_top = y_top_for_cap_top(AV_FACE_DISPLAY, L.eta_px, eta_cap_top);

            if (L.has_sub) {
                int sub_ch = av_font_cap_height(AV_FACE_MONO, 12);
                if (sub_ch < 1) {
                    sub_ch = 8;
                }
                int sub_cap_top = eta_cap_bottom + 4;
                L.sub_y_top = y_top_for_cap_top(AV_FACE_MONO, 12, sub_cap_top);
                L.chip_y = sub_cap_top + sub_ch + 8;
            } else {
                L.chip_y = eta_cap_bottom + 12;
            }
        }

        int num_w = av_text_measure(AV_FACE_DISPLAY_BOLD, L.hero_px, 0, num_text);
        int pct_w = L.has_percent
                        ? av_text_measure(AV_FACE_DISPLAY_BOLD, L.pct_px, 0, "%")
                        : 0;
        int hero_w = (L.has_tilde ? L.tilde_w + L.tilde_gap : 0) + num_w +
                     (L.has_percent ? L.pct_gap + pct_w : 0);
        bool hero_fits = fits_inner_span(L.hero_cap_top, L.hero_cap_bottom, hero_w, 8);

        L.chip_px = 20;
        bool chip_ok = chip_metrics_fit(chip_text, 20, L.chip_y, &L.chip_w);
        if (!chip_ok) {
            L.chip_px = 18;
            chip_ok = chip_metrics_fit(chip_text, 18, L.chip_y, &L.chip_w);
        }
        bool vertical_ok = (L.chip_y + MS_CHIP_H) <= 332;

        fallback = L;
        if (hero_fits && chip_ok && vertical_ok) {
            *out = L;
            return;
        }
    }
    *out = fallback;
}

/* ------------------------------------------------------------------------- */
/* Drawing: top bar                                                          */
/* ------------------------------------------------------------------------- */
static void draw_top_bar(void)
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

static void draw_dial_ring(const ms_style_t *style, float active_pct)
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

    int pct_ch = av_font_cap_height(AV_FACE_DISPLAY_BOLD, L->pct_px);
    if (pct_ch < 1) {
        pct_ch = L->pct_px / 2;
    }
    int pct_cap_top = L->hero_cap_bottom - pct_ch; /* baseline-aligned with digits */
    int y_pct = y_top_for_cap_top(AV_FACE_DISPLAY_BOLD, L->pct_px, pct_cap_top);
    av_text_draw(AV_FACE_DISPLAY_BOLD, L->pct_px, 0, "%", x, y_pct, style->percent);
}

static void draw_eta_row(const ms_style_t *style, const ms_layout_t *L,
                         const char *prefix, const char *value)
{
    int px = L->eta_px;
    int w_pre = (prefix[0] != '\0') ? av_text_measure(AV_FACE_DISPLAY, px, 0, prefix) : 0;
    int w_val = (value[0] != '\0') ? av_text_measure(AV_FACE_DISPLAY, px, 0, value) : 0;
    int x = AV_CX - (w_pre + w_val) / 2;
    if (w_pre > 0) {
        av_text_draw(AV_FACE_DISPLAY, px, 0, prefix, x, L->eta_y_top, AV_COL_ASH);
    }
    if (w_val > 0) {
        av_text_draw(AV_FACE_DISPLAY, px, 0, value, x + w_pre, L->eta_y_top, style->eta_value);
    }
}

static void draw_subtext(ms_state_t state, const ms_style_t *style, const ms_layout_t *L)
{
    const char *text = (state == MS_WARN80) ? "Keep some in reserve." : "Hold the big push.";
    av_text_draw_centered(AV_FACE_MONO, 12, 1, text, AV_CX, L->sub_y_top, style->subtext);
}

static void draw_chip(const ms_style_t *style, const ms_layout_t *L, const char *text)
{
    int x = AV_CX - L->chip_w / 2;
    int y = L->chip_y;
    float w = (float)L->chip_w;
    float h = (float)MS_CHIP_H;
    float r = h * 0.5f;

    if (style->chip_filled) {
        av_draw_round_rect_fill((float)x, (float)y, w, h, r, style->chip_fill);
    } else {
        av_draw_round_rect_fill((float)x, (float)y, w, h, r, AV_COL_CARBON);
        av_draw_round_rect_stroke((float)x + 1.0f, (float)y + 1.0f,
                                  w - 2.0f, h - 2.0f, r - 1.0f, 2.0f, style->chip_stroke);
    }
    int lh = av_font_line_height(AV_FACE_DISPLAY_BOLD, L->chip_px);
    int ty = y + (MS_CHIP_H - lh) / 2;
    av_text_draw_centered(AV_FACE_DISPLAY_BOLD, L->chip_px, 1, text, AV_CX, ty, style->chip_text);
}

/* ------------------------------------------------------------------------- */
/* Drawing: reset row, week row, hint                                        */
/* ------------------------------------------------------------------------- */
static void draw_reset_row(ms_state_t state, const av_game_view_t *view)
{
    char clock[12];
    copy_ascii_bounded(clock, sizeof(clock), view->reset_clock, sizeof(view->reset_clock));

    char text[64];
    const char *label = "RESET";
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

    static const int sizes[] = { 24, 22, 20, 18 };
    int px = sizes[0];
    int gap = 8;
    int lw = 0, mw = 0;
    int chosen = sizes[3];
    for (size_t i = 0; i < sizeof(sizes) / sizeof(sizes[0]); ++i) {
        px = sizes[i];
        lw = show_label ? av_text_measure(AV_FACE_DISPLAY, px, 0, label) : 0;
        mw = av_text_measure(AV_FACE_DISPLAY, px, 0, text);
        chosen = px;
        int total = lw + (show_label ? gap : 0) + mw;
        if (total + 2 * MS_SAFE_SIDE <= AV_SCREEN_W) {
            break;
        }
    }
    int total_w = lw + (show_label ? gap : 0) + mw;
    int x = AV_CX - total_w / 2;
    int min_x = MS_SAFE_SIDE;
    if (x < min_x) {
        x = min_x;
    }
    int y = y_top_for_cap_center(AV_FACE_DISPLAY, chosen, MS_RESET_CAP_CY);
    if (show_label) {
        av_text_draw(AV_FACE_DISPLAY, chosen, 0, label, x, y, label_color);
        av_text_draw(AV_FACE_DISPLAY, chosen, 0, text, x + lw + gap, y, text_color);
    } else {
        av_text_draw_centered(AV_FACE_DISPLAY, chosen, 0, text, AV_CX, y, text_color);
    }
}

static void draw_week_row(ms_state_t state, const av_game_view_t *view, const ms_style_t *style)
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
    const char *wk = "WK";

    int wk_w = av_text_measure(AV_FACE_MONO, 14, 1, wk);
    int bar_w = MS_WEEK_SEGMENTS * MS_WEEK_SEG_W +
                (MS_WEEK_SEGMENTS - 1) * MS_WEEK_SEG_GAP;

    static const int val_sizes[] = { 16, 14, 13, 12 };
    int val_px = val_sizes[3];
    int gap1 = 8, gap2 = 8;
    int dot_gap = 3, w_dot = 0;
    int w_pct = 0, w_sep = 0, w_clock = 0, w_val = 0;
    int total = AV_SCREEN_W;
    for (size_t i = 0; i < sizeof(val_sizes) / sizeof(val_sizes[0]); ++i) {
        val_px = val_sizes[i];
        int tr = (val_px >= 13) ? 1 : 0;
        if (state == MS_UNPAIRED) {
            w_pct = 0;
            w_dot = 0;
            w_sep = 0;
            w_clock = 0;
            w_val = av_text_measure(AV_FACE_MONO, val_px, tr, "--");
        } else {
            dot_gap = (val_px >= 14) ? 4 : 3;
            w_pct = av_text_measure(AV_FACE_MONO, val_px, tr, pct_text);
            w_dot = av_text_measure(AV_FACE_MONO, val_px, tr, dot);
            w_sep = w_dot + 2 * dot_gap;
            w_clock = av_text_measure(AV_FACE_MONO, val_px, tr, clock);
            w_val = w_pct + w_sep + w_clock;
        }
        gap1 = (val_px == 16) ? 10 : 8;
        gap2 = (val_px == 16) ? 12 : 8;
        total = wk_w + gap1 + bar_w + gap2 + w_val;
        if (total + 2 * MS_SAFE_SIDE <= AV_SCREEN_W) {
            break;
        }
    }
    int tr = (val_px >= 13) ? 1 : 0;
    int x = (AV_SCREEN_W - total) / 2;
    if (x < MS_SAFE_SIDE) {
        x = MS_SAFE_SIDE;
    }

    int wk_y = y_top_for_line_center(AV_FACE_MONO, 14, MS_WEEK_CY);
    av_text_draw(AV_FACE_MONO, 14, 1, wk, x, wk_y, AV_COL_ASH);

    int bx = x + wk_w + gap1;
    int by = MS_WEEK_CY - MS_WEEK_SEG_H / 2;
    const int pitch = MS_WEEK_SEG_W + MS_WEEK_SEG_GAP;
    for (int i = 0; i < MS_WEEK_SEGMENTS; ++i) {
        av_draw_round_rect_fill((float)(bx + i * pitch), (float)by,
                                (float)MS_WEEK_SEG_W, (float)MS_WEEK_SEG_H,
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
                                    (float)MS_WEEK_SEG_W, (float)MS_WEEK_SEG_H,
                                    2.5f, style->week_fill);
        }
        if (full < MS_WEEK_SEGMENTS && rem > 0) {
            int part = (MS_WEEK_SEG_W * rem + 50) / 100;
            if (part < 2) {
                part = 2;
            }
            if (part > MS_WEEK_SEG_W) {
                part = MS_WEEK_SEG_W;
            }
            float pr = (float)part * 0.5f;
            if (pr > 2.5f) {
                pr = 2.5f;
            }
            av_draw_round_rect_fill((float)(bx + full * pitch), (float)by,
                                    (float)part, (float)MS_WEEK_SEG_H,
                                    pr, style->week_fill);
        }
    }

    int vx = bx + bar_w + gap2;
    int vy = y_top_for_line_center(AV_FACE_MONO, val_px, MS_WEEK_CY);
    if (state == MS_UNPAIRED) {
        av_text_draw(AV_FACE_MONO, val_px, tr, "--", vx, vy, AV_COL_ASH);
    } else {
        av_text_draw(AV_FACE_MONO, val_px, tr, pct_text, vx, vy, style->week_pct);
        vx += w_pct + dot_gap;
        av_text_draw(AV_FACE_MONO, val_px, tr, dot, vx, vy, AV_COL_ASH);
        vx += w_dot + dot_gap;
        av_text_draw(AV_FACE_MONO, val_px, tr, clock, vx, vy, style->week_clock);
    }
}

static void draw_hint(void)
{
    av_text_draw_centered(AV_FACE_MONO, 12, 1,
                          "TAP: STATE " MS_UTF8_MIDDOT " SWIPE: SOURCE",
                          AV_CX, MS_HINT_Y, AV_COL_ASH);
}

/* ------------------------------------------------------------------------- */
/* Public draw                                                               */
/* ------------------------------------------------------------------------- */
void av_main_screen_draw(const av_game_view_t *view, uint32_t tick)
{
    ClearBackground(AV_COL_VOID);
    if (!view) {
        return;
    }

    ms_state_t state = classify_view(view);
    ms_style_t style = style_for(state);
    float active_pct = anim_update(view, state, tick);

    char num_text[8];
    if (state == MS_UNPAIRED) {
        snprintf(num_text, sizeof(num_text), "--");
    } else {
        int hp = clamp_int(view->hero_left_pct, 0, 100);
        snprintf(num_text, sizeof(num_text), "%d", hp);
    }

    char eta_prefix[24];
    char eta_value[24];
    build_eta_text(state, view, eta_prefix, sizeof(eta_prefix), eta_value, sizeof(eta_value));

    char chip_text[32];
    build_chip_text(state, view, chip_text, sizeof(chip_text));

    ms_layout_t L;
    compute_layout(state, num_text, eta_prefix, eta_value, chip_text, &L);

    draw_top_bar();
    draw_dial_ring(&style, active_pct);
    draw_provider(view);
    draw_hero(state, &style, &L, num_text);
    if (L.has_left) {
        av_text_draw_centered(AV_FACE_MONO, 14, 1, "LEFT", AV_CX, L.left_y_top, AV_COL_ASH);
    }
    if (L.has_eta) {
        draw_eta_row(&style, &L, eta_prefix, eta_value);
    }
    if (L.has_sub) {
        draw_subtext(state, &style, &L);
    }
    draw_chip(&style, &L, chip_text);
    draw_reset_row(state, view);
    draw_week_row(state, view, &style);
    draw_hint();
}
