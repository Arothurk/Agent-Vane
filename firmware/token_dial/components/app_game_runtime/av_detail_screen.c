// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.5 DETAIL screen: PULSE / LEDGER / LOG tabs (480x480).
 *
 * Layout (v0.5 polish: hint raised above the bottom safe margin; cards and
 * tab strip aligned to the 28..452 container grid; 2 px chip stroke; brighter
 * signal tab pill; chart/privacy hierarchy refined).
 * ------
 *   top bar   : "TOKEN DIAL // 01" (Mono 16 tracking 1, x=34, y_top=40, bone)
 *               and "(dot) DEMO" (sync disc r=4.5 + Mono 16, right edge 446),
 *               identical to the main screen.
 *   tab strip : rounded gradient capsule x=28..452, y=72..106; three equal
 *               segments PULSE / LEDGER / LOG (DISPLAY_BOLD 18 tracking 1).
 *               The active segment gets a raised signal gradient pill with a
 *               top hairline highlight and void text; inactive labels are ash.
 *   content   : y=110..418, switched by ui->tab:
 *     PULSE   : provider + state chip (chip y=112..144), hero remaining value
 *               (DISPLAY_BOLD 88 + "%" 36), LEFT, OUT/AGE/OVER status stack,
 *               and two 5H/WK window cards (x=28 w=424 h=82, y=244..416) with
 *               remaining fill bars and reset clock rows.
 *     LEDGER  : title + DEMO subtitle, two window cards (x=28 w=424 h=80,
 *               y=148..316) with remaining value, used bars and reset rows, and
 *               an estimate card (y=324..418) with TOKENS / EST COST / SOURCE
 *               (OFFICIAL / DEMO), all right-aligned values.
 *     LOG     : 7-day peak used bar chart (sample peaks {42,55,78,40,95,64,52})
 *               with >=80 % caution gradient + diagonal hatch, summary and a
 *               privacy panel (lock icon + privacy line, y=388..420).
 *   hint      : EN Mono 12 tracking 1 / ZH CJK 13, centered, y_top=442
 *               (ink stays above y=458, >= 22 px from the bottom edge).
 *
 * All Chinese copy is composed only from characters present in
 * av_ui_cjk_strings.txt and rendered with AV_FACE_CJK at the baked sizes
 * (12,13,14,16,18,20,22,24,26,28,32,36). All layout widths are measured with
 * av_text_measure() and degrade to smaller baked sizes when needed.
 * No heap allocation, no mutable global state, every pixel stays inside
 * 480x480.
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#include "../app_game/include/app_game.h"
#include "av_detail_screen.h"
#include "av_draw.h"
#include "av_font.h"
#include "av_theme.h"
#include "av_ui_state.h"

/* ------------------------------------------------------------------------- */
/* UTF-8 symbols and localized copy (hex escapes keep source encoding moot)  */
/* ------------------------------------------------------------------------- */
#define DT_MIDDOT "\xC2\xB7" /* U+00B7 */
#define DT_APPROX "\xE2\x89\x88" /* U+2248 */
#define DT_EMDASH "\xE2\x80\x94" /* U+2014 */

#define DT_ZH_LEFT        "\xE5\x89\xA9\xE4\xBD\x99" /* remaining (sheng yu) */
#define DT_ZH_OUT         "\xE9\xA2\x84\xE8\xAE\xA1" /* estimate (yu ji) */
#define DT_ZH_MIN         "\xE5\x88\x86"             /* minute (fen) */
#define DT_ZH_PAIR        "\xE7\xAD\x89\xE5\xBE\x85\xE9\x85\x8D\xE5\xAF\xB9" /* wait for pairing */
#define DT_ZH_WINDOW      "\xE7\xAA\x97\xE5\x8F\xA3" /* window (chuang kou) */
#define DT_ZH_WK_WINDOW   "\xE5\x91\xA8\xE7\xAA\x97\xE5\x8F\xA3" /* week window */
#define DT_ZH_RESET       "\xE9\x87\x8D\xE7\xBD\xAE" /* reset (chong zhi) */
#define DT_ZH_AGO         "\xE5\x88\x86\xE9\x92\x9F\xE5\x89\x8D" /* minutes ago */
#define DT_ZH_OVER        "\xE8\xB6\x85\xE5\x87\xBA" /* over (chao chu) */
#define DT_ZH_LEDGER      "\xE8\xB4\xA6\xE6\x9C\xAC" /* ledger (zhang ben) */
#define DT_ZH_DEMO_LEDGER "\xE6\xBC\x94\xE7\xA4\xBA\xE8\xB4\xA6\xE6\x9C\xAC" /* demo ledger */
#define DT_ZH_USED        "\xE5\xB7\xB2\xE7\x94\xA8" /* used (yi yong) */
#define DT_ZH_TOKENS      "\xE4\xBB\xA4\xE7\x89\x8C" /* tokens (ling pai) */
#define DT_ZH_EST_COST    "\xE4\xBC\xB0\xE7\xAE\x97\xE8\xB4\xB9\xE7\x94\xA8" /* est cost */
#define DT_ZH_SOURCE      "\xE6\x9D\xA5\xE6\xBA\x90" /* source (lai yuan) */
#define DT_ZH_OFFICIAL    "\xE5\xAE\x98\xE6\x96\xB9" /* official (guan fang) */
#define DT_ZH_DEMO        "\xE6\xBC\x94\xE7\xA4\xBA" /* demo (yan shi) */
#define DT_ZH_LOG_TITLE   "\xE8\xBF\x91 7 \xE5\xA4\xA9\xE4\xBD\xBF\xE7\x94\xA8\xE5\xB3\xB0\xE5\x80\xBC" /* 7-day peak used */
#define DT_ZH_WORST       "\xE6\x9C\x80\xE9\xAB\x98" /* worst / highest */
#define DT_ZH_LOCAL       "\xE6\x9C\xAC\xE5\x9C\xB0\xE8\xAE\xB0\xE5\xBD\x95" /* local records */
#define DT_ZH_PRIVACY     "\xE4\xBB\x85\xE6\xAF\x8F\xE6\x97\xA5\xE8\x81\x9A\xE5\x90\x88 " DT_MIDDOT " \xE4\xB8\x8D\xE5\xAD\x98\xE6\x8F\x90\xE7\xA4\xBA\xE8\xAF\x8D" /* daily aggregates only, no prompts */
#define DT_ZH_HINT        "\xE7\x82\xB9\xE5\x87\xBB/\xE6\xA8\xAA\xE6\xBB\x91: \xE6\xA0\x87\xE7\xAD\xBE " DT_MIDDOT " \xE4\xB8\x8B\xE6\xBB\x91: \xE8\xBF\x94\xE5\x9B\x9E" /* tap/swipe tab, down back */

#define DT_HINT_EN "TAP/SWIPE: TAB " DT_MIDDOT " DOWN: BACK"

/* ------------------------------------------------------------------------- */
/* Geometry tokens                                                           */
/* ------------------------------------------------------------------------- */
enum {
    DT_W = AV_SCREEN_W,
    DT_H = AV_SCREEN_H,
    DT_CX = AV_SCREEN_W / 2,
    DT_SAFE_X0 = 34,      /* text grid left (hero / labels / header) */
    DT_SAFE_X1 = 446,     /* text grid right (chip / status column) */
    DT_CARD_X = 28,       /* card / tab container grid: 28..452 */
    DT_CARD_W = 424,
    DT_CARD_RIGHT = 452,
    DT_CARD_INSET = 16,   /* content inset -> 44..436 */
    DT_TOPBAR_Y = 44,
    DT_TAB_X = 28,
    DT_TAB_Y = 72,
    DT_TAB_W = 424,
    DT_TAB_H = 34,
    DT_HINT_Y = 442,
    DT_LOG_DAYS = 7,
    DT_LIVE_BREATH_TICKS = 60,   /* 2 s @30 Hz LIVE dot breathing */
    DT_LIVE_BREATH_HALF = 30,
    DT_LIVE_DOT_ALPHA_MIN = 200, /* ~0.78 */
    DT_LIVE_DOT_ALPHA_MAX = 255
};

#define DT_CARD_R 12.0f
#define DT_TAB_R 17.0f

/* Instrument-grade material endpoints (restrained dark gradients). */
#define DT_CARD_TOP        ((Color){ 23, 27, 32, 255 })
#define DT_CARD_BOTTOM     ((Color){ 12, 15, 20, 255 })
#define DT_PANEL_TOP       ((Color){ 19, 22, 26, 255 })
#define DT_PANEL_BOTTOM    ((Color){ 11, 13, 16, 255 })
#define DT_TAB_TOP         ((Color){ 20, 23, 27, 255 })
#define DT_TAB_BOTTOM      ((Color){ 12, 15, 18, 255 })
#define DT_TAB_SEL_TOP     ((Color){ 214, 255, 98, 255 })
#define DT_TAB_SEL_BOTTOM  ((Color){ 180, 236, 42, 255 })
#define DT_CHIP_TOP        ((Color){ 25, 29, 34, 255 })
#define DT_CHIP_BOTTOM     ((Color){ 13, 15, 18, 255 })
#define DT_HAIRLINE        ((Color){ 150, 164, 184, 255 })
#define DT_PROGRESS_TRACK  ((Color){ 35, 39, 46, 255 })
#define DT_BAR_BONE_BOTTOM ((Color){ 196, 193, 182, 255 })

/* LOG sample data: 7 daily peak used percentages (M..S), demo sample. */
static const int DT_LOG_PEAKS[DT_LOG_DAYS] = { 42, 55, 78, 40, 95, 64, 52 };
static const char *const DT_LOG_DAY_LABELS[DT_LOG_DAYS] = { "M", "T", "W", "T", "F", "S", "S" };

/* Safe empty view used when the caller passes view == NULL. */
static const av_game_view_t DT_EMPTY_VIEW = {
    .provider = AV_PROVIDER_CLAUDE,
    .phase = AV_PHASE_UNPAIRED,
    .demo = true,
    .hero_left_pct = -1,
    .week_left_pct = 0,
    .eta_minutes = -1,
    .overage_pct = 0,
    .reset_seconds = 0,
    .age_minutes = 0,
    .battery_soc = 82,
    .on_battery = false,
    .charging = false,
    .reset_clock = "--:--",
    .week_reset_clock = "--:--"
};

/* ------------------------------------------------------------------------- */
/* Small helpers                                                             */
/* ------------------------------------------------------------------------- */
static int dt_clamp_int(int v, int lo, int hi)
{
    if (v < lo) {
        return lo;
    }
    if (v > hi) {
        return hi;
    }
    return v;
}

static int dt_line_height(av_font_face_t face, int px)
{
    int lh = av_font_line_height(face, px);
    if (lh <= 0) {
        lh = px + px / 4;
        if (lh <= 0) {
            lh = 1;
        }
    }
    return lh;
}

static int dt_cap_height(av_font_face_t face, int px)
{
    int ch = av_font_cap_height(face, px);
    if (ch < 1) {
        ch = px * 2 / 3;
        if (ch < 1) {
            ch = 1;
        }
    }
    return ch;
}

/* y_top that places the cap ink top near cap_top (same convention as main). */
static int dt_y_top_cap_top(av_font_face_t face, int px, int cap_top)
{
    int lh = dt_line_height(face, px);
    int ch = dt_cap_height(face, px);
    int pad = (lh - ch) / 2;
    if (pad < 0) {
        pad = 0;
    }
    return cap_top - pad;
}

static int dt_y_top_cap_center(av_font_face_t face, int px, int center_y)
{
    return dt_y_top_cap_top(face, px, center_y - dt_cap_height(face, px) / 2);
}

static int dt_y_top_line_center(av_font_face_t face, int px, int center_y)
{
    return center_y - dt_line_height(face, px) / 2;
}

static Color dt_alpha(Color c, unsigned alpha)
{
    if (alpha > 255u) {
        alpha = 255u;
    }
    c.a = (uint8_t)alpha;
    return c;
}

static Color dt_lighten(Color c, float t)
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
static void dt_copy_ascii(char *dst, size_t dst_cap, const char *src, size_t src_cap)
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

/* Pick the first (largest) baked size whose measured width fits max_w. */
static int dt_fit_px(av_font_face_t face, const int *sizes, int count, int tracking,
                     const char *text, int max_w)
{
    if (!sizes || count <= 0) {
        return 12;
    }
    int px = sizes[count - 1];
    for (int i = 0; i < count; ++i) {
        px = sizes[i];
        if (av_text_measure(face, px, tracking, text) <= max_w) {
            break;
        }
    }
    return px;
}

/* ------------------------------------------------------------------------- */
/* View state classification and palette mapping (mirrors the main screen)   */
/* ------------------------------------------------------------------------- */
typedef enum {
    DT_NORMAL = 0,
    DT_PACE,
    DT_WARN80,
    DT_CRIT95,
    DT_OVER,
    DT_STALE,
    DT_OFFLINE,
    DT_UNPAIRED
} dt_state_t;

typedef struct {
    Color accent;        /* percent sign, window tag, fill bars */
    Color digit;         /* hero / card digits */
    Color eta;           /* OUT value color */
    Color chip_fill;
    Color chip_stroke;
    Color chip_text;
    bool chip_filled;
} dt_style_t;

static dt_state_t dt_classify_view(const av_game_view_t *view)
{
    if (view->phase == AV_PHASE_UNPAIRED || view->hero_left_pct < 0) {
        return DT_UNPAIRED;
    }
    switch (view->phase) {
    case AV_PHASE_NORMAL:
    case AV_PHASE_DEMO:
        return DT_NORMAL;
    case AV_PHASE_PACE:
        return DT_PACE;
    case AV_PHASE_WARN80:
        return DT_WARN80;
    case AV_PHASE_CRIT95:
        return DT_CRIT95;
    case AV_PHASE_OVER:
        return DT_OVER;
    case AV_PHASE_STALE:
        return DT_STALE;
    case AV_PHASE_OFFLINE:
        return DT_OFFLINE;
    case AV_PHASE_UNPAIRED:
    default:
        return DT_UNPAIRED;
    }
}

static dt_style_t dt_style_for(dt_state_t state)
{
    switch (state) {
    case DT_PACE:
        return (dt_style_t) {
            .accent = AV_COL_CAUTION, .digit = AV_COL_BONE, .eta = AV_COL_CAUTION,
            .chip_fill = AV_COL_CARBON, .chip_stroke = AV_COL_CAUTION,
            .chip_text = AV_COL_CAUTION, .chip_filled = false
        };
    case DT_WARN80:
        return (dt_style_t) {
            .accent = AV_COL_CAUTION, .digit = AV_COL_BONE, .eta = AV_COL_CAUTION,
            .chip_fill = AV_COL_CAUTION, .chip_stroke = AV_COL_CAUTION,
            .chip_text = AV_COL_VOID, .chip_filled = true
        };
    case DT_CRIT95:
        return (dt_style_t) {
            .accent = AV_COL_CRITICAL, .digit = AV_COL_BONE, .eta = AV_COL_CRITICAL,
            .chip_fill = AV_COL_CRITICAL, .chip_stroke = AV_COL_CRITICAL,
            .chip_text = AV_COL_VOID, .chip_filled = true
        };
    case DT_OVER:
        return (dt_style_t) {
            .accent = AV_COL_OVER, .digit = AV_COL_OVER, .eta = AV_COL_OVER,
            .chip_fill = AV_COL_OVER, .chip_stroke = AV_COL_OVER,
            .chip_text = AV_COL_VOID, .chip_filled = true
        };
    case DT_STALE:
    case DT_OFFLINE:
        return (dt_style_t) {
            .accent = AV_COL_ASH, .digit = AV_COL_DIM_BONE, .eta = AV_COL_ASH,
            .chip_fill = AV_COL_CARBON, .chip_stroke = AV_COL_ASH,
            .chip_text = AV_COL_ASH, .chip_filled = false
        };
    case DT_UNPAIRED:
        return (dt_style_t) {
            .accent = AV_COL_ASH, .digit = AV_COL_ASH, .eta = AV_COL_ASH,
            .chip_fill = AV_COL_CARBON, .chip_stroke = AV_COL_SYNC,
            .chip_text = AV_COL_SYNC, .chip_filled = false
        };
    case DT_NORMAL:
    default:
        return (dt_style_t) {
            .accent = AV_COL_SIGNAL, .digit = AV_COL_BONE, .eta = AV_COL_BONE,
            .chip_fill = AV_COL_CARBON, .chip_stroke = AV_COL_SIGNAL,
            .chip_text = AV_COL_SIGNAL, .chip_filled = false
        };
    }
}

/* Weekly card accent (remaining headroom thresholds). */
static Color dt_week_accent(int week_left_pct, dt_state_t state)
{
    if (state == DT_UNPAIRED || state == DT_STALE || state == DT_OFFLINE) {
        return AV_COL_ASH;
    }
    int left = dt_clamp_int(week_left_pct, 0, 100);
    if (left <= 5) {
        return AV_COL_CRITICAL;
    }
    if (left <= 20) {
        return AV_COL_CAUTION;
    }
    return AV_COL_SIGNAL;
}

/* LEDGER used-bar accent (remaining headroom thresholds + over state). */
static Color dt_used_accent(int left_pct, dt_state_t state, bool is_week)
{
    if (state == DT_UNPAIRED || state == DT_STALE || state == DT_OFFLINE) {
        return AV_COL_ASH;
    }
    if (!is_week && state == DT_OVER) {
        return AV_COL_OVER;
    }
    if (!is_week && state == DT_PACE) {
        return AV_COL_CAUTION;
    }
    int left = dt_clamp_int(left_pct, 0, 100);
    if (left <= 5) {
        return AV_COL_CRITICAL;
    }
    if (left <= 20) {
        return AV_COL_CAUTION;
    }
    return AV_COL_SIGNAL;
}

/* ------------------------------------------------------------------------- */
/* Model-derived strings                                                     */
/* ------------------------------------------------------------------------- */
static void dt_provider_text(const av_game_view_t *view, char *out, size_t cap)
{
    const char *src = "CLAUDE CODE";
    if ((unsigned)view->provider < (unsigned)AV_PROVIDER_COUNT) {
        const char *label = av_source_label(view->provider);
        if (label && *label) {
            src = label;
        }
    }
    dt_copy_ascii(out, cap, src, 16);
    if (out[0] == '\0') {
        snprintf(out, cap, "SOURCE");
    }
}

static void dt_clock_text(const char *src, size_t src_cap, char *out, size_t out_cap)
{
    dt_copy_ascii(out, out_cap, src, src_cap);
    if (out[0] == '\0') {
        snprintf(out, out_cap, "--:--");
    }
}

static void dt_build_chip_text(dt_state_t state, const av_game_view_t *view,
                               char *buf, size_t cap)
{
    switch (state) {
    case DT_NORMAL:
        snprintf(buf, cap, "CRUISE");
        break;
    case DT_PACE:
    case DT_WARN80:
        snprintf(buf, cap, "EASE OFF");
        break;
    case DT_CRIT95:
        snprintf(buf, cap, "WRAP UP");
        break;
    case DT_OVER:
        snprintf(buf, cap, "HOLD");
        break;
    case DT_STALE:
    case DT_OFFLINE: {
        const char *base = (state == DT_STALE) ? "STALE" : "OFFLINE";
        int age = dt_clamp_int(view->age_minutes, 0, 999);
        if (age > 0) {
            snprintf(buf, cap, "%s " DT_MIDDOT " %dm", base, age);
        } else {
            snprintf(buf, cap, "%s", base);
        }
        break;
    }
    case DT_UNPAIRED:
    default:
        snprintf(buf, cap, "UNPAIRED");
        break;
    }
}

/* ------------------------------------------------------------------------- */
/* Shared chrome: top bar, tab strip, bottom hint                            */
/* ------------------------------------------------------------------------- */
/* LIVE dot breathing: triangle wave 255 -> 200 -> 255 over 60 ticks
 * (2 s @30 Hz). The LIVE text stays opaque; reduced motion freezes the dot
 * at full alpha. Demo keeps the static sync-cyan dot. */
static unsigned dt_live_dot_alpha(uint32_t tick, bool reduce_motion)
{
    if (reduce_motion) {
        return (unsigned)DT_LIVE_DOT_ALPHA_MAX;
    }
    uint32_t ph = tick % (uint32_t)DT_LIVE_BREATH_TICKS;
    unsigned half = (unsigned)DT_LIVE_BREATH_HALF;
    unsigned p = (ph < (uint32_t)half) ? (unsigned)((uint32_t)half - ph)
                                       : (unsigned)(ph - (uint32_t)half);
    unsigned span = (unsigned)(DT_LIVE_DOT_ALPHA_MAX - DT_LIVE_DOT_ALPHA_MIN);
    return (unsigned)DT_LIVE_DOT_ALPHA_MIN +
           (span * p + half / 2u) / half;
}

static void dt_draw_top_bar(bool live, uint32_t tick, bool reduce_motion)
{
    static const int sizes[] = { 16, 14, 12 };
    const int left_x = 40;
    const int right_x = 440;
    const char *left = "TOKEN DIAL // 01";
    const char *right = live ? "LIVE" : "DEMO";
    const Color dot_base = live ? AV_COL_SIGNAL : AV_COL_SYNC;
    const int right_gap = 18;
    const int dot_gap = 12;
    const float dot_r = 5.5f;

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
    int lh = dt_line_height(AV_FACE_MONO, px);
    int y = DT_TOPBAR_Y;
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
    av_text_draw(AV_FACE_MONO, px, tracking, right, rx, y, AV_COL_BONE);
    Color dot_col = dot_base;
    if (live) {
        dot_col.a = (uint8_t)dt_live_dot_alpha(tick, reduce_motion);
    }
    av_draw_disc(dot_cx, dot_cy, dot_r, dot_col);
}

static void dt_draw_tabs(const av_ui_state_t *ui)
{
    const float x = (float)DT_TAB_X;
    const float y = (float)DT_TAB_Y;
    const float w = (float)DT_TAB_W;
    const float h = (float)DT_TAB_H;
    const float seg_w = w / (float)AV_TAB_COUNT;

    av_draw_round_rect_gradient_v(x, y, w, h, DT_TAB_R, DT_TAB_TOP, DT_TAB_BOTTOM);
    av_draw_round_rect_stroke(x, y, w, h, DT_TAB_R, 1.0f, AV_COL_TRACK);

    int active = (int)ui->tab;
    if (active < 0 || active >= (int)AV_TAB_COUNT) {
        active = (int)AV_TAB_PULSE;
    }

    const int label_px = 18;
    const int label_tr = 1;
    const int cy = DT_TAB_Y + DT_TAB_H / 2;

    for (int i = 0; i < (int)AV_TAB_COUNT; ++i) {
        const char *label = av_ui_tab_label((av_ui_tab_t)i);
        if (!label) {
            label = "";
        }
        float sx = x + seg_w * (float)i;
        float cx = sx + seg_w * 0.5f;
        int cx_i = (int)(cx + 0.5f);
        int ty = dt_y_top_cap_center(AV_FACE_DISPLAY_BOLD, label_px, cy);

        if (i == active) {
            float px = sx + 3.0f;
            float pw = seg_w - 6.0f;
            float py = y + 3.0f;
            float ph = h - 6.0f;
            av_draw_round_rect_gradient_v(px, py, pw, ph, 14.0f,
                                          DT_TAB_SEL_TOP, DT_TAB_SEL_BOTTOM);
            if (pw > 44.0f) {
                av_draw_line_aa(px + 18.0f, py + 1.5f, px + pw - 18.0f,
                                py + 1.5f, 1.0f, (Color) { 255, 255, 255, 82 });
            }
            av_text_draw_centered(AV_FACE_DISPLAY_BOLD, label_px, label_tr,
                                  label, cx_i, ty, AV_COL_VOID);
        } else {
            av_text_draw_centered(AV_FACE_DISPLAY_BOLD, label_px, label_tr,
                                  label, cx_i, ty, AV_COL_ASH);
        }
    }
}

static void dt_draw_hint(const av_ui_state_t *ui)
{
    if (ui->lang == AV_LANG_ZH) {
        av_text_draw_centered(AV_FACE_CJK, 13, 0, DT_ZH_HINT, DT_CX, DT_HINT_Y,
                              AV_COL_ASH);
    } else {
        av_text_draw_centered(AV_FACE_MONO, 12, 1, DT_HINT_EN, DT_CX, DT_HINT_Y,
                              AV_COL_ASH);
    }
}

/* ------------------------------------------------------------------------- */
/* Shared content helpers: cards, chip, bars, percent, reset row             */
/* ------------------------------------------------------------------------- */
static void dt_draw_card_bg_r(float x, float y, float w, float h, float r,
                              Color top, Color bottom)
{
    av_draw_round_rect_gradient_v(x, y, w, h, r, top, bottom);
    av_draw_round_rect_stroke(x, y, w, h, r, 1.0f, AV_COL_TRACK);
    /* 1 px top edge highlight, kept inside the straight section of the radius. */
    float inset = r + 2.0f;
    if (inset < 12.0f) {
        inset = 12.0f;
    }
    av_draw_line_aa(x + inset, y + 1.5f, x + w - inset, y + 1.5f, 1.0f,
                    dt_alpha(DT_HAIRLINE, 46u));
}

static void dt_draw_card_bg(float x, float y, float w, float h)
{
    dt_draw_card_bg_r(x, y, w, h, DT_CARD_R, DT_CARD_TOP, DT_CARD_BOTTOM);
}

static int dt_chip_width(const char *text)
{
    int tw = av_text_measure(AV_FACE_DISPLAY_BOLD, 18, 1, text);
    int w = tw + 28;
    if (w < 82) {
        w = 82;
    }
    return w;
}

static void dt_draw_chip(float x, float y, float w, float h, const char *text,
                         const dt_style_t *st)
{
    const float r = h * 0.5f;
    if (st->chip_filled) {
        av_draw_round_rect_gradient_v(x, y, w, h, r,
                                      dt_lighten(st->chip_fill, 0.12f),
                                      st->chip_fill);
        if (w > r * 2.0f + 12.0f) {
            av_draw_line_aa(x + r + 4.0f, y + 1.5f, x + w - r - 4.0f,
                            y + 1.5f, 1.0f, (Color) { 255, 255, 255, 54 });
        }
    } else {
        av_draw_round_rect_gradient_v(x, y, w, h, r, DT_CHIP_TOP, DT_CHIP_BOTTOM);
        av_draw_round_rect_stroke(x + 1.0f, y + 1.0f, w - 2.0f, h - 2.0f,
                                  r - 1.0f, 2.0f, st->chip_stroke);
    }
    int lh = dt_line_height(AV_FACE_DISPLAY_BOLD, 18);
    int ty = (int)(y + (h - (float)lh) * 0.5f + 0.5f);
    av_text_draw_centered(AV_FACE_DISPLAY_BOLD, 18, 1, text,
                          (int)(x + w * 0.5f + 0.5f), ty, st->chip_text);
}

/* Horizontal progress bar; pct 0..100 fills from the left. */
static void dt_draw_bar(float x, float y, float w, float h, float pct, Color fill_col)
{
    const float r = h * 0.5f;
    av_draw_round_rect_fill(x, y, w, h, r, DT_PROGRESS_TRACK);
    if (!(pct > 0.0f)) {
        return;
    }
    if (pct > 100.0f) {
        pct = 100.0f;
    }
    float fw = w * pct / 100.0f;
    if (fw < h) {
        fw = h;
    }
    av_draw_round_rect_gradient_v(x, y, fw, h, r,
                                  dt_lighten(fill_col, 0.14f), fill_col);
}

/* Window tag ("5H"/"WK") + small localized sublabel, left aligned. */
static void dt_draw_window_tag(float x, int cap_center, const char *tag,
                               const char *sub, bool zh_sub, Color accent)
{
    const int tag_px = 20;
    int tag_y = dt_y_top_cap_center(AV_FACE_DISPLAY_BOLD, tag_px, cap_center);
    int tag_w = av_text_measure(AV_FACE_DISPLAY_BOLD, tag_px, 1, tag);
    av_text_draw(AV_FACE_DISPLAY_BOLD, tag_px, 1, tag, (int)x, tag_y, accent);

    int sub_x = (int)x + tag_w + 7;
    if (zh_sub) {
        int sub_y = dt_y_top_line_center(AV_FACE_CJK, 13, cap_center);
        av_text_draw(AV_FACE_CJK, 13, 1, sub, sub_x, sub_y, AV_COL_ASH);
    } else {
        int sub_y = dt_y_top_cap_center(AV_FACE_MONO, 12, cap_center);
        av_text_draw(AV_FACE_MONO, 12, 1, sub, sub_x, sub_y, AV_COL_ASH);
    }
}

/* Right-aligned "<number>%" with a smaller percent sign on the same baseline.
 * Returns the left edge of the number (for placing a label to its left). */
static int dt_draw_pct_right(int right_x, int cap_bottom, const char *num,
                             int num_px, int pct_px, Color num_col, Color pct_col)
{
    int lh_n = dt_line_height(AV_FACE_DISPLAY_BOLD, num_px);
    int cap_n = dt_cap_height(AV_FACE_DISPLAY_BOLD, num_px);
    int lh_p = dt_line_height(AV_FACE_DISPLAY_BOLD, pct_px);
    int cap_p = dt_cap_height(AV_FACE_DISPLAY_BOLD, pct_px);
    int num_w = av_text_measure(AV_FACE_DISPLAY_BOLD, num_px, 0, num);
    int pct_w = av_text_measure(AV_FACE_DISPLAY_BOLD, pct_px, 0, "%");

    int x_pct = right_x - pct_w;
    int x_num = x_pct - 2 - num_w;
    int y_num = cap_bottom - cap_n - (lh_n - cap_n) / 2;
    int y_pct = cap_bottom - cap_p - (lh_p - cap_p) / 2 - 1;

    av_text_draw(AV_FACE_DISPLAY_BOLD, num_px, 0, num, x_num, y_num, num_col);
    av_text_draw(AV_FACE_DISPLAY_BOLD, pct_px, 0, "%", x_pct, y_pct, pct_col);
    return x_num;
}

/* Right-aligned "--" placeholder (unpaired window value). */
static int dt_draw_dashes_right(int right_x, int cap_bottom, int num_px, Color col)
{
    int lh = dt_line_height(AV_FACE_DISPLAY_BOLD, num_px);
    int cap = dt_cap_height(AV_FACE_DISPLAY_BOLD, num_px);
    int w = av_text_measure(AV_FACE_DISPLAY_BOLD, num_px, 0, "--");
    int x = right_x - w;
    int y = cap_bottom - cap - (lh - cap) / 2;
    av_text_draw(AV_FACE_DISPLAY_BOLD, num_px, 0, "--", x, y, col);
    return x;
}

/* "RESET 22:40" / localized reset prefix + clock (or week clock), left aligned at x. */
static void dt_draw_reset_pair(int x, int center_y, bool zh, const char *clock)
{
    if (zh) {
        const int lpx = 18;
        int y = dt_y_top_line_center(AV_FACE_CJK, lpx, center_y);
        int w = av_text_measure(AV_FACE_CJK, lpx, 0, DT_ZH_RESET);
        av_text_draw(AV_FACE_CJK, lpx, 0, DT_ZH_RESET, x, y, AV_COL_ASH);
        int yc = dt_y_top_cap_center(AV_FACE_DISPLAY, 20, center_y);
        av_text_draw(AV_FACE_DISPLAY, 20, 0, clock, x + w + 7, yc, AV_COL_BONE);
    } else {
        const int lpx = 20;
        int y = dt_y_top_cap_center(AV_FACE_DISPLAY, lpx, center_y);
        int w = av_text_measure(AV_FACE_DISPLAY, lpx, 0, "RESET");
        av_text_draw(AV_FACE_DISPLAY, lpx, 0, "RESET", x, y, AV_COL_ASH);
        av_text_draw(AV_FACE_DISPLAY, lpx, 0, clock, x + w + 7, y, AV_COL_BONE);
    }
}

/* ------------------------------------------------------------------------- */
/* PULSE tab                                                                 */
/* ------------------------------------------------------------------------- */
static void dt_pulse_card(bool zh, bool unpaired, float y, const char *tag,
                          const char *sub, const char *clock, int left_pct,
                          Color accent, Color digit_col)
{
    const float x = (float)DT_CARD_X;
    const float w = (float)DT_CARD_W;
    const float h = 82.0f;
    const int y_i = (int)y;
    const int inner_l = DT_CARD_X + DT_CARD_INSET;
    const int inner_r = DT_CARD_X + DT_CARD_W - DT_CARD_INSET;

    dt_draw_card_bg(x, y, w, h);
    dt_draw_window_tag((float)inner_l, y_i + 23, tag, sub, zh, accent);

    if (unpaired) {
        dt_draw_dashes_right(inner_r, y_i + 34, 32, digit_col);
    } else {
        char num[8];
        snprintf(num, sizeof(num), "%d", left_pct);
        dt_draw_pct_right(inner_r, y_i + 34, num, 32, 20, digit_col, accent);
    }

    dt_draw_bar((float)inner_l, y + 45.0f, (float)(inner_r - inner_l), 6.0f,
                unpaired ? 0.0f : (float)left_pct, accent);
    dt_draw_reset_pair(inner_l, y_i + 65, zh, clock);
}

/* Mixed-face ZH ETA row: CJK label + Rajdhani value + CJK unit. */
static void dt_draw_eta_zh(int right, int center_y, bool has_eta, int eta,
                           Color value_col)
{
    char num[16];
    if (has_eta) {
        snprintf(num, sizeof(num), DT_APPROX " %d", eta);
    } else {
        snprintf(num, sizeof(num), DT_EMDASH);
    }
    const int pre_px = 18;
    const int num_px = 28;
    const int unit_px = 20;
    int w_pre = av_text_measure(AV_FACE_CJK, pre_px, 0, DT_ZH_OUT);
    int w_num = av_text_measure(AV_FACE_DISPLAY, num_px, 0, num);
    int w_unit = has_eta ? av_text_measure(AV_FACE_CJK, unit_px, 0, DT_ZH_MIN) : 0;
    const int gap1 = 6;
    const int gap2 = 3;
    int total = w_pre + gap1 + w_num + (has_eta ? gap2 + w_unit : 0);
    int xs = right - total;
    int y_num = dt_y_top_cap_top(AV_FACE_DISPLAY, num_px, center_y - 9);
    av_text_draw(AV_FACE_CJK, pre_px, 0, DT_ZH_OUT, xs,
                 dt_y_top_line_center(AV_FACE_CJK, pre_px, center_y), AV_COL_ASH);
    av_text_draw(AV_FACE_DISPLAY, num_px, 0, num, xs + w_pre + gap1,
                 y_num, value_col);
    if (has_eta) {
        av_text_draw(AV_FACE_CJK, unit_px, 0, DT_ZH_MIN,
                     xs + w_pre + gap1 + w_num + gap2,
                     dt_y_top_line_center(AV_FACE_CJK, unit_px, center_y),
                     value_col);
    }
}

static void dt_draw_pulse(const av_ui_state_t *ui, const av_game_view_t *view)
{
    const bool zh = (ui->lang == AV_LANG_ZH);
    const dt_state_t state = dt_classify_view(view);
    const dt_style_t st = dt_style_for(state);
    const bool unpaired = (state == DT_UNPAIRED);

    /* --- Header row: provider (left) + state chip (right) --- */
    char prov[24];
    dt_provider_text(view, prov, sizeof(prov));
    char chip[32];
    dt_build_chip_text(state, view, chip, sizeof(chip));
    int chip_w = dt_chip_width(chip);
    int chip_x = DT_SAFE_X1 - chip_w;
    static const int prov_sizes[] = { 14, 13, 12 };
    int prov_px = dt_fit_px(AV_FACE_MONO, prov_sizes, 3, 2, prov,
                            chip_x - 12 - DT_SAFE_X0);
    av_text_draw(AV_FACE_MONO, prov_px, 2, prov, DT_SAFE_X0,
                 dt_y_top_cap_center(AV_FACE_MONO, prov_px, 128), AV_COL_ASH);
    dt_draw_chip((float)chip_x, 112.0f, (float)chip_w, 32.0f, chip, &st);

    /* --- Hero block --- */
    const int hero_cap_top = 166;

    if (zh) {
        int lh = dt_line_height(AV_FACE_CJK, 14);
        av_text_draw(AV_FACE_CJK, 14, 2, DT_ZH_LEFT, DT_SAFE_X0, 152 - lh / 2,
                     unpaired ? AV_COL_SYNC : AV_COL_ASH);
    } else {
        av_text_draw(AV_FACE_MONO, 13, 2, "LEFT", DT_SAFE_X0,
                     dt_y_top_cap_center(AV_FACE_MONO, 13, 152),
                     unpaired ? AV_COL_SYNC : AV_COL_ASH);
    }

    char hero_num[8];
    if (unpaired) {
        snprintf(hero_num, sizeof(hero_num), "--");
    } else {
        snprintf(hero_num, sizeof(hero_num), "%d", dt_clamp_int(view->hero_left_pct, 0, 100));
    }
    const int hero_px = 88;
    const int pct_px = 36;
    int y_hero = dt_y_top_cap_top(AV_FACE_DISPLAY_BOLD, hero_px, hero_cap_top);
    int num_w = av_text_measure(AV_FACE_DISPLAY_BOLD, hero_px, 0, hero_num);
    av_text_draw(AV_FACE_DISPLAY_BOLD, hero_px, 0, hero_num, DT_SAFE_X0, y_hero, st.digit);
    if (!unpaired) {
        int hero_cap = dt_cap_height(AV_FACE_DISPLAY_BOLD, hero_px);
        int pct_cap = dt_cap_height(AV_FACE_DISPLAY_BOLD, pct_px);
        int y_pct = dt_y_top_cap_top(AV_FACE_DISPLAY_BOLD, pct_px,
                                     hero_cap_top + hero_cap - pct_cap) - 2;
        av_text_draw(AV_FACE_DISPLAY_BOLD, pct_px, 0, "%", DT_SAFE_X0 + num_w + 2,
                     y_pct, st.accent);
    }

    /* --- Right status stack --- */
    const int right = DT_SAFE_X1;
    if (unpaired) {
        if (zh) {
            const int px = 22;
            av_text_draw_right(AV_FACE_CJK, px, 1, DT_ZH_PAIR, right,
                               dt_y_top_line_center(AV_FACE_CJK, px, 187), AV_COL_SYNC);
        } else {
            av_text_draw_right(AV_FACE_DISPLAY_BOLD, 26, 1, "PAIR TO START", right,
                               dt_y_top_cap_center(AV_FACE_DISPLAY_BOLD, 26, 187),
                               AV_COL_SYNC);
        }
    } else {
        const int age = dt_clamp_int(view->age_minutes, 0, 999);
        const int over = dt_clamp_int(view->overage_pct, 0, 999);
        const bool over_state = (state == DT_OVER);

        /* Line 1: ETA (all states except OVER) or OVER +n%. */
        if (over_state) {
            if (zh) {
                char val[40];
                if (over > 0) {
                    snprintf(val, sizeof(val), DT_ZH_OVER " +%d%%", over);
                } else {
                    snprintf(val, sizeof(val), DT_ZH_OVER);
                }
                const int px = 22;
                av_text_draw_right(AV_FACE_CJK, px, 1, val, right,
                                   dt_y_top_line_center(AV_FACE_CJK, px, 188), AV_COL_OVER);
            } else {
                char val[24];
                if (over > 0) {
                    snprintf(val, sizeof(val), "OVER +%d%%", over);
                } else {
                    snprintf(val, sizeof(val), "OVER");
                }
                av_text_draw_right(AV_FACE_DISPLAY_BOLD, 28, 0, val, right,
                                   dt_y_top_cap_top(AV_FACE_DISPLAY_BOLD, 28, 178),
                                   AV_COL_OVER);
            }
        } else {
            bool has_eta = (view->eta_minutes >= 0);
            int eta = has_eta ? dt_clamp_int(view->eta_minutes, 0, 9999) : 0;
            if (zh) {
                dt_draw_eta_zh(right, 188, has_eta, eta, st.eta);
            } else {
                char val[24];
                if (has_eta) {
                    snprintf(val, sizeof(val), DT_APPROX " %dm", eta);
                } else {
                    snprintf(val, sizeof(val), DT_EMDASH);
                }
                const int px = 28;
                int y = dt_y_top_cap_top(AV_FACE_DISPLAY, px, 178);
                int w_pre = av_text_measure(AV_FACE_DISPLAY, px, 0, "OUT ");
                int w_val = av_text_measure(AV_FACE_DISPLAY, px, 0, val);
                int xs = right - (w_pre + w_val);
                av_text_draw(AV_FACE_DISPLAY, px, 0, "OUT ", xs, y, AV_COL_ASH);
                av_text_draw(AV_FACE_DISPLAY, px, 0, val, xs + w_pre, y, st.eta);
            }
        }

        /* Line 2: OVER / AGE extras. */
        const bool has_extra_over = (over > 0 && !over_state);
        if (has_extra_over && age > 0) {
            if (zh) {
                char buf[64];
                snprintf(buf, sizeof(buf), DT_ZH_OVER " +%d%% " DT_MIDDOT " %d" DT_ZH_AGO,
                         over, age);
                av_text_draw_right(AV_FACE_CJK, 14, 0, buf, right,
                                   dt_y_top_line_center(AV_FACE_CJK, 14, 209), AV_COL_OVER);
            } else {
                char buf[48];
                snprintf(buf, sizeof(buf), "OVER +%d%% " DT_MIDDOT " AGE %dm", over, age);
                av_text_draw_right(AV_FACE_DISPLAY_BOLD, 20, 0, buf, right,
                                   dt_y_top_cap_center(AV_FACE_DISPLAY_BOLD, 20, 209),
                                   AV_COL_OVER);
            }
        } else if (has_extra_over) {
            if (zh) {
                char buf[32];
                snprintf(buf, sizeof(buf), DT_ZH_OVER " +%d%%", over);
                av_text_draw_right(AV_FACE_CJK, 16, 1, buf, right,
                                   dt_y_top_line_center(AV_FACE_CJK, 16, 209), AV_COL_OVER);
            } else {
                char buf[24];
                snprintf(buf, sizeof(buf), "OVER +%d%%", over);
                av_text_draw_right(AV_FACE_DISPLAY_BOLD, 20, 0, buf, right,
                                   dt_y_top_cap_center(AV_FACE_DISPLAY_BOLD, 20, 209),
                                   AV_COL_OVER);
            }
        } else if (age > 0) {
            if (zh) {
                char buf[32];
                snprintf(buf, sizeof(buf), "%d" DT_ZH_AGO, age);
                av_text_draw_right(AV_FACE_CJK, 14, 0, buf, right,
                                   dt_y_top_line_center(AV_FACE_CJK, 14, 209), AV_COL_ASH);
            } else {
                char buf[24];
                snprintf(buf, sizeof(buf), "AGE %dm", age);
                av_text_draw_right(AV_FACE_MONO, 14, 1, buf, right,
                                   dt_y_top_cap_center(AV_FACE_MONO, 14, 209), AV_COL_ASH);
            }
        }
    }

    /* --- 5H / WK window cards --- */
    char clock_5h[12];
    char clock_wk[20];
    dt_clock_text(view->reset_clock, sizeof(view->reset_clock), clock_5h, sizeof(clock_5h));
    dt_clock_text(view->week_reset_clock, sizeof(view->week_reset_clock),
                  clock_wk, sizeof(clock_wk));

    int left_5h = unpaired ? 0 : dt_clamp_int(view->hero_left_pct, 0, 100);
    int left_wk = unpaired ? 0 : dt_clamp_int(view->week_left_pct, 0, 100);
    Color wk_accent = dt_week_accent(view->week_left_pct, state);

    dt_pulse_card(zh, unpaired, 244.0f, "5H", zh ? DT_ZH_WINDOW : "WINDOW",
                  clock_5h, left_5h, st.accent, st.digit);
    dt_pulse_card(zh, unpaired, 334.0f, "WK", zh ? DT_ZH_WK_WINDOW : "WINDOW",
                  clock_wk, left_wk, wk_accent, st.digit);
}

/* ------------------------------------------------------------------------- */
/* LEDGER tab                                                                */
/* ------------------------------------------------------------------------- */
static void dt_ledger_window_card(bool zh, bool unpaired, dt_state_t state,
                                  float y, const char *tag, const char *sub,
                                  const char *clock, int left_pct, bool is_week,
                                  Color accent, Color digit_col)
{
    const float x = (float)DT_CARD_X;
    const float w = (float)DT_CARD_W;
    const float h = 80.0f;
    const int y_i = (int)y;
    const int inner_l = DT_CARD_X + DT_CARD_INSET;
    const int inner_r = DT_CARD_X + DT_CARD_W - DT_CARD_INSET;

    dt_draw_card_bg(x, y, w, h);
    dt_draw_window_tag((float)inner_l, y_i + 23, tag, sub, zh, accent);

    /* Top right: localized "LEFT/remaining" label + "<n>%" value. */
    int value_x;
    if (unpaired) {
        value_x = dt_draw_dashes_right(inner_r, y_i + 33, 28, digit_col);
    } else {
        char num[8];
        snprintf(num, sizeof(num), "%d", left_pct);
        value_x = dt_draw_pct_right(inner_r, y_i + 33, num, 28, 20, digit_col, accent);
    }
    if (zh) {
        av_text_draw_right(AV_FACE_CJK, 13, 0, DT_ZH_LEFT, value_x - 8,
                           dt_y_top_line_center(AV_FACE_CJK, 13, y_i + 23),
                           AV_COL_ASH);
    } else {
        av_text_draw_right(AV_FACE_MONO, 12, 1, "LEFT", value_x - 8,
                           dt_y_top_cap_center(AV_FACE_MONO, 12, y_i + 23),
                           AV_COL_ASH);
    }

    /* Used bar: remaining headroom converted to used share. */
    int used_pct = unpaired ? 0 : 100 - left_pct;
    Color bar_col = dt_used_accent(left_pct, state, is_week);
    dt_draw_bar((float)inner_l, y + 45.0f, (float)(inner_r - inner_l), 6.0f,
                unpaired ? 0.0f : (float)used_pct, bar_col);

    /* Bottom row: reset clock (left) + USED share (right). */
    dt_draw_reset_pair(inner_l, y_i + 65, zh, clock);

    char used_txt[12];
    if (unpaired) {
        snprintf(used_txt, sizeof(used_txt), "--");
    } else {
        snprintf(used_txt, sizeof(used_txt), "%d%%", used_pct);
    }
    if (zh) {
        const int px = 13;
        int ys = dt_y_top_line_center(AV_FACE_CJK, px, y_i + 65);
        int wv = av_text_measure(AV_FACE_CJK, px, 1, used_txt);
        int wl = av_text_measure(AV_FACE_CJK, px, 1, DT_ZH_USED);
        av_text_draw(AV_FACE_CJK, px, 1, used_txt, inner_r - wv, ys, AV_COL_BONE);
        av_text_draw(AV_FACE_CJK, px, 1, DT_ZH_USED, inner_r - wv - 6 - wl, ys, AV_COL_ASH);
    } else {
        const int px = 12;
        int ys = dt_y_top_cap_center(AV_FACE_MONO, px, y_i + 65);
        int wv = av_text_measure(AV_FACE_MONO, px, 1, used_txt);
        int wl = av_text_measure(AV_FACE_MONO, px, 1, "USED");
        av_text_draw(AV_FACE_MONO, px, 1, used_txt, inner_r - wv, ys, AV_COL_BONE);
        av_text_draw(AV_FACE_MONO, px, 1, "USED", inner_r - wv - 6 - wl, ys, AV_COL_ASH);
    }
}

static void dt_draw_ledger(const av_ui_state_t *ui, const av_game_view_t *view)
{
    const bool zh = (ui->lang == AV_LANG_ZH);
    const dt_state_t state = dt_classify_view(view);
    const dt_style_t st = dt_style_for(state);
    const bool unpaired = (state == DT_UNPAIRED);

    /* --- Title + DEMO subtitle --- */
    if (zh) {
        av_text_draw(AV_FACE_CJK, 28, 0, DT_ZH_LEDGER, DT_CARD_X,
                     dt_y_top_line_center(AV_FACE_CJK, 28, 125), AV_COL_BONE);
        av_text_draw_right(AV_FACE_CJK, 13, 0, DT_ZH_DEMO_LEDGER, DT_SAFE_X1,
                           dt_y_top_line_center(AV_FACE_CJK, 13, 125), AV_COL_ASH);
    } else {
        av_text_draw(AV_FACE_DISPLAY_BOLD, 36, 0, "LEDGER", DT_CARD_X,
                     dt_y_top_cap_top(AV_FACE_DISPLAY_BOLD, 36, 116), AV_COL_BONE);
        av_text_draw_right(AV_FACE_MONO, 12, 1, "DEMO LEDGER", DT_SAFE_X1,
                           dt_y_top_cap_center(AV_FACE_MONO, 12, 126), AV_COL_ASH);
    }

    /* --- 5H / WK window cards --- */
    char clock_5h[12];
    char clock_wk[20];
    dt_clock_text(view->reset_clock, sizeof(view->reset_clock), clock_5h, sizeof(clock_5h));
    dt_clock_text(view->week_reset_clock, sizeof(view->week_reset_clock),
                  clock_wk, sizeof(clock_wk));

    int left_5h = unpaired ? 0 : dt_clamp_int(view->hero_left_pct, 0, 100);
    int left_wk = unpaired ? 0 : dt_clamp_int(view->week_left_pct, 0, 100);
    Color wk_accent = dt_week_accent(view->week_left_pct, state);

    dt_ledger_window_card(zh, unpaired, state, 148.0f, "5H",
                          zh ? DT_ZH_WINDOW : "WINDOW", clock_5h,
                          left_5h, false, st.accent, st.digit);
    dt_ledger_window_card(zh, unpaired, state, 236.0f, "WK",
                          zh ? DT_ZH_WK_WINDOW : "WINDOW", clock_wk,
                          left_wk, true, wk_accent, AV_COL_BONE);

    /* --- Demo estimate card (sample values, explicitly labeled DEMO) --- */
    const float ex = (float)DT_CARD_X;
    const float ey = 324.0f;
    const float ew = (float)DT_CARD_W;
    const float eh = 94.0f;
    const int ey_i = (int)ey;
    const int inner_l = DT_CARD_X + DT_CARD_INSET;
    const int inner_r = DT_CARD_X + DT_CARD_W - DT_CARD_INSET;

    dt_draw_card_bg(ex, ey, ew, eh);

    /* Rows 1-2: label left, bold value right-aligned at x=436. */
    static const int row_cy[2] = { 21, 49 };
    const char *est_labels[2] = { zh ? DT_ZH_TOKENS : "TOKENS",
                                  zh ? DT_ZH_EST_COST : "EST COST" };
    const char *est_values[2] = { "1.28M", "$4.20" };
    for (int i = 0; i < 2; ++i) {
        int cy = ey_i + row_cy[i];
        if (zh) {
            av_text_draw(AV_FACE_CJK, 13, 0, est_labels[i], inner_l,
                         dt_y_top_line_center(AV_FACE_CJK, 13, cy), AV_COL_ASH);
        } else {
            av_text_draw(AV_FACE_MONO, 12, 1, est_labels[i], inner_l,
                         dt_y_top_cap_center(AV_FACE_MONO, 12, cy), AV_COL_ASH);
        }
        av_text_draw_right(AV_FACE_DISPLAY_BOLD, 32, 0, est_values[i], inner_r,
                           dt_y_top_cap_center(AV_FACE_DISPLAY_BOLD, 32, cy), AV_COL_BONE);
    }

    /* Divider. */
    av_draw_rect_aa((float)inner_l, ey + 67.0f, (float)(inner_r - inner_l), 1.0f,
                    AV_COL_DIVIDER);

    /* Row 3: SOURCE + right-aligned DEMO value with small sync dot. */
    const int cy3 = ey_i + 78;
    const char *src_val;
    if (zh) {
        const int px = 13;
        int ys = dt_y_top_line_center(AV_FACE_CJK, px, cy3);
        av_text_draw(AV_FACE_CJK, px, 0, DT_ZH_SOURCE, inner_l, ys, AV_COL_ASH);
        src_val = DT_ZH_OFFICIAL " " DT_MIDDOT " " DT_ZH_DEMO;
        int wv = av_text_measure(AV_FACE_CJK, px, 0, src_val);
        av_text_draw(AV_FACE_CJK, px, 0, src_val, inner_r - wv, ys, AV_COL_BONE);
        av_draw_disc((float)inner_r - (float)wv - 9.5f, (float)cy3, 3.0f,
                     AV_COL_SYNC);
    } else {
        const int px = 12;
        int ys = dt_y_top_cap_center(AV_FACE_MONO, px, cy3);
        av_text_draw(AV_FACE_MONO, px, 1, "SOURCE", inner_l, ys, AV_COL_ASH);
        src_val = "OFFICIAL " DT_MIDDOT " DEMO";
        int wv = av_text_measure(AV_FACE_MONO, px, 1, src_val);
        av_text_draw(AV_FACE_MONO, px, 1, src_val, inner_r - wv, ys, AV_COL_BONE);
        av_draw_disc((float)inner_r - (float)wv - 9.5f, (float)cy3, 3.0f,
                     AV_COL_SYNC);
    }
}

/* ------------------------------------------------------------------------- */
/* LOG tab                                                                   */
/* ------------------------------------------------------------------------- */
/* Diagonal 45-degree void stripes clipped to the inner body of a bar. */
static void dt_draw_bar_hatch(float x, float y, float w, float h)
{
    const float xl = x + 3.0f;
    const float xr = x + w - 3.0f;
    const float yt = y + 5.0f;
    const float yb = y + h - 3.0f;
    if (xr <= xl || yb <= yt) {
        return;
    }
    const float spacing = 6.6f;
    const float thick = 2.0f;
    const float body_h = yb - yt;
    const float body_w = xr - xl;
    /* Stripe family x = xl + c + t, y = yb - t (bottom-left to top-right). */
    for (float c = -body_h; c < body_w; c += spacing) {
        float t0 = 0.0f;
        if (c < 0.0f) {
            t0 = -c;
        }
        float t1 = body_h;
        if (c + t1 > body_w) {
            t1 = body_w - c;
        }
        if (t1 - t0 > 0.5f) {
            av_draw_line_aa(xl + c + t0, yb - t0, xl + c + t1, yb - t1,
                            thick, AV_COL_VOID);
        }
    }
}

static void dt_draw_log_summary(bool zh)
{
    static const char *const parts_en[7] = {
        "RESETS ", "4", " " DT_MIDDOT " ", "WORST ", "95%", " " DT_MIDDOT " ", "LOCAL"
    };
    static const char *const parts_zh[7] = {
        DT_ZH_RESET " ", "4", " " DT_MIDDOT " ", DT_ZH_WORST " ", "95%",
        " " DT_MIDDOT " ", DT_ZH_LOCAL
    };
    const int center_y = 374;
    const int max_w = DT_CARD_W - 56;

    int px = 12;
    int total = 0;
    if (zh) {
        static const int sizes[] = { 18, 16, 14, 13, 12 };
        for (size_t s = 0; s < sizeof(sizes) / sizeof(sizes[0]); ++s) {
            px = sizes[s];
            total = 0;
            for (int i = 0; i < 7; ++i) {
                total += av_text_measure(AV_FACE_CJK, px, 0, parts_zh[i]);
            }
            if (total <= max_w) {
                break;
            }
        }
        int x = DT_CX - total / 2;
        int y = dt_y_top_line_center(AV_FACE_CJK, px, center_y);
        for (int i = 0; i < 7; ++i) {
            Color col = AV_COL_ASH;
            if (i == 1 || i == 6) {
                col = AV_COL_BONE;
            } else if (i == 4) {
                col = AV_COL_CAUTION;
            }
            av_text_draw(AV_FACE_CJK, px, 0, parts_zh[i], x, y, col);
            x += av_text_measure(AV_FACE_CJK, px, 0, parts_zh[i]);
        }
    } else {
        static const int sizes[] = { 22, 20, 18 };
        for (size_t s = 0; s < sizeof(sizes) / sizeof(sizes[0]); ++s) {
            px = sizes[s];
            total = 0;
            for (int i = 0; i < 7; ++i) {
                total += av_text_measure(AV_FACE_DISPLAY, px, 0, parts_en[i]);
            }
            if (total <= max_w) {
                break;
            }
        }
        int x = DT_CX - total / 2;
        int y = dt_y_top_cap_center(AV_FACE_DISPLAY, px, center_y);
        for (int i = 0; i < 7; ++i) {
            Color col = AV_COL_ASH;
            if (i == 1 || i == 6) {
                col = AV_COL_BONE;
            } else if (i == 4) {
                col = AV_COL_CAUTION;
            }
            av_text_draw(AV_FACE_DISPLAY, px, 0, parts_en[i], x, y, col);
            x += av_text_measure(AV_FACE_DISPLAY, px, 0, parts_en[i]);
        }
    }
}

/* Small vector padlock for the LOG privacy panel (11 x 11 px, no text). */
static void dt_draw_lock_icon(float x, float cy)
{
    av_draw_ring_arc(x + 5.5f, cy - 1.5f, 3.2f, 1.5f, 180.0f, 180.0f, AV_COL_ASH);
    av_draw_round_rect_stroke(x, cy - 1.0f, 11.0f, 8.5f, 2.2f, 1.5f, AV_COL_ASH);
    av_draw_disc(x + 5.5f, cy + 2.8f, 1.15f, AV_COL_ASH);
}

static void dt_draw_privacy_panel(bool zh)
{
    const float x = (float)DT_CARD_X;
    const float y = 388.0f;
    const float w = (float)DT_CARD_W;
    const float h = 32.0f;
    const int cy = (int)(y + h * 0.5f);

    dt_draw_card_bg_r(x, y, w, h, h * 0.5f, DT_PANEL_TOP, DT_PANEL_BOTTOM);

    const char *text = zh ? DT_ZH_PRIVACY
                          : "DAILY AGGREGATES ONLY " DT_MIDDOT " NO PROMPTS";
    av_font_face_t face = zh ? AV_FACE_CJK : AV_FACE_MONO;
    const int px = 13;
    int tracking = zh ? 0 : 1;
    int tw = av_text_measure(face, px, tracking, text);
    const int icon_w = 11;
    const int gap = 10;
    int total = icon_w + gap + tw;
    int gx = DT_CX - total / 2;
    if (gx < DT_CARD_X + 16) {
        gx = DT_CARD_X + 16;
    }
    dt_draw_lock_icon((float)gx, (float)cy);
    int tx = gx + icon_w + gap;
    int ty = zh ? dt_y_top_line_center(AV_FACE_CJK, px, cy)
                : dt_y_top_cap_center(AV_FACE_MONO, px, cy);
    av_text_draw(face, px, tracking, text, tx, ty, AV_COL_BONE);
}

static void dt_draw_log(const av_ui_state_t *ui)
{
    const bool zh = (ui->lang == AV_LANG_ZH);

    /* --- Title --- */
    if (zh) {
        av_text_draw(AV_FACE_CJK, 28, 0, DT_ZH_LOG_TITLE, DT_CARD_X,
                     dt_y_top_line_center(AV_FACE_CJK, 28, 125), AV_COL_BONE);
    } else {
        av_text_draw(AV_FACE_DISPLAY_BOLD, 36, 0, "7-DAY PEAK USED %", DT_CARD_X,
                     dt_y_top_cap_top(AV_FACE_DISPLAY_BOLD, 36, 116), AV_COL_BONE);
    }

    /* --- Chart geometry --- */
    const int x0 = 48;
    const int x1 = 432;
    const int base_y = 330;
    const int top_y = 160;
    const float plot_h = (float)(base_y - top_y);

    /* Shallow horizontal grid at 25/50/75/100 %. */
    for (int k = 1; k <= 4; ++k) {
        int gy = base_y - (int)(plot_h * (float)k / 4.0f + 0.5f);
        Color gc = (k == 2 || k == 4) ? AV_COL_DIVIDER
                                      : (Color) { 29, 33, 39, 255 };
        av_draw_rect_aa((float)x0, (float)gy, (float)(x1 - x0), 1.0f, gc);
    }

    /* Dashed 80 % threshold line (subtle caution). */
    {
        int ty = base_y - (int)(plot_h * 0.8f + 0.5f);
        for (int dx = x0; dx < x1; dx += 9) {
            int dw = (dx + 4 <= x1) ? 4 : (x1 - dx);
            av_draw_rect_aa((float)dx, (float)ty, (float)dw, 1.0f,
                            dt_alpha(AV_COL_CAUTION, 104u));
        }
    }

    /* Baseline under the bars. */
    av_draw_rect_aa((float)x0, (float)base_y, (float)(x1 - x0), 2.0f,
                    (Color) { 54, 60, 68, 255 });

    /* Bars. */
    const float bar_w = 36.0f;
    const float pitch = 58.0f;
    float centers[DT_LOG_DAYS];
    for (int i = 0; i < DT_LOG_DAYS; ++i) {
        int val = dt_clamp_int(DT_LOG_PEAKS[i], 0, 100);
        float bx = (float)x0 + pitch * (float)i;
        float bh = plot_h * (float)val / 100.0f;
        float by = (float)base_y - bh;
        centers[i] = bx + bar_w * 0.5f;
        bool high = val > 80;

        Color ctop = high ? AV_COL_CAUTION : AV_COL_BONE;
        Color cbot = high ? (Color) { 122, 100, 32, 255 } : DT_BAR_BONE_BOTTOM;
        av_draw_round_rect_gradient_v(bx, by, bar_w, bh, 5.0f, ctop, cbot);
        if (high) {
            dt_draw_bar_hatch(bx, by, bar_w, bh);
        }

        /* Value label above the bar (small void backing keeps grid lines from
         * cutting through the digits). */
        char vs[8];
        snprintf(vs, sizeof(vs), "%d", val);
        const int vpx = 13;
        int vcap = dt_cap_height(AV_FACE_MONO, vpx);
        int cap_bottom = (int)(by + 0.5f) - 6;
        int vy = dt_y_top_cap_top(AV_FACE_MONO, vpx, cap_bottom - vcap);
        int vcxi = (int)(centers[i] + 0.5f);
        av_draw_round_rect_fill((float)(vcxi - 11), (float)(vy + 2), 22.0f,
                                13.0f, 2.0f, AV_COL_VOID);
        av_text_draw_centered(AV_FACE_MONO, vpx, 1, vs, vcxi,
                              vy, high ? AV_COL_CAUTION : AV_COL_ASH);
    }

    /* Day labels under the bars. */
    const int day_y = dt_y_top_line_center(AV_FACE_MONO, 13, 345);
    for (int i = 0; i < DT_LOG_DAYS; ++i) {
        bool high = DT_LOG_PEAKS[i] > 80;
        av_text_draw_centered(AV_FACE_MONO, 13, 1, DT_LOG_DAY_LABELS[i],
                              (int)(centers[i] + 0.5f), day_y,
                              high ? AV_COL_CAUTION : AV_COL_ASH);
    }

    /* Divider + summary + privacy panel. */
    av_draw_rect_aa((float)x0, 357.0f, (float)(x1 - x0), 1.0f, AV_COL_DIVIDER);
    dt_draw_log_summary(zh);
    dt_draw_privacy_panel(zh);
}

/* ------------------------------------------------------------------------- */
/* Public entry point                                                        */
/* ------------------------------------------------------------------------- */
void av_detail_draw(const av_ui_state_t *ui, const av_game_view_t *view, uint32_t tick)
{
    ClearBackground(AV_COL_VOID);

    av_ui_state_t fallback_ui;
    if (!ui) {
        av_ui_state_init(&fallback_ui);
        ui = &fallback_ui;
    }
    if (!view) {
        view = &DT_EMPTY_VIEW;
    }

    dt_draw_top_bar(ui->live, tick, ui->reduce_motion);
    dt_draw_tabs(ui);

    switch (ui->tab) {
    case AV_TAB_LEDGER:
        dt_draw_ledger(ui, view);
        break;
    case AV_TAB_LOG:
        dt_draw_log(ui);
        break;
    case AV_TAB_PULSE:
    default:
        dt_draw_pulse(ui, view);
        break;
    }

    dt_draw_hint(ui);
}
