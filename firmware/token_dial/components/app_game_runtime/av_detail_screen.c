// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial DETAIL screen: PULSE / LEDGER / WEEK tabs (480x480).
 *
 * v1.0 PULSE prototype parity (480x480, safe box [24,456]x[20,460]):
 *   top bar   : 2 px vector back chevron (42,45)->(34,53)->(42,61), BONE;
 *               brand at x=56 is "PULSE // {provider}" on PULSE,
 *               "LEDGER // {provider}" on LEDGER, "WEEK // {provider}" on WEEK
 *               (Mono 16 tracking 1, fitted down to 12 if needed); LIVE/DEMO
 *               white text + fixed semantic dot keep right=440, y=44 (LIVE
 *               breathing 60-tick triangle, dot r=5.5, min alpha 200; DEMO
 *               static sync cyan; accent_theme never recolors the dot).
 *   tab strip : unchanged v0.8 geometry x=28..452, y=72..106; PULSE / LEDGER
 *               / LOG; active pill uses the accent-theme gradient.
 *   PULSE     : replaced v0.9 hero/status/three-card layout with:
 *     5H card   : x=28..452, y=114..214 (h=100), rounded gradient card.
 *                 Tag "5H" (Display Bold 28) + "MASTER" filled pill;
 *                 right hero "64%" (Display Bold 40 + 22) + Mono 12 "LEFT";
 *                 progress bar x=44..436 y=164..172 (fill = remaining %,
 *                 bone, status colors for WARN80/CRIT95/OVER, quiet dim bone;
 *                 accent end cap 4 px, status-colored when escalated, hidden
 *                 when quiet/unpaired); bottom row left
 *                 "RESET HH:MM:SS -> HH:MM" (reset_seconds countdown + clock
 *                 target, or clock / em dash), right "ETA ~ 23m" (prefers
 *                 view->eta_minutes >= 0, else view->eta_estimate_minutes >= 0,
 *                 else "ETA —"; compact 23m / 5h12m / 2d16h). Unpaired or
 *                 hero_left_pct < 0 shows "—" / "ETA —" / "RESET --:--".
 *     WK card   : x=28..452, y=222..322 (h=100), same structure; tag "WK" +
 *                 outline "WEEKLY" pill; hero week_left_pct%; bar fill bone
 *                 (dim bone quiet), cap accent/caution/critical by week
 *                 headroom; bottom left "RESET 3d03h -> MON 00:00" (compact
 *                 week_reset_seconds + clock fallback MON 00:00), right
 *                 "ETA —" (no reliable weekly ETA, never fabricated).
 *     BURN card : x=28..452, y=330..410 (h=80). Left label
 *                 "BURN · 消耗速度" / "BURN RATE" + big "{x10/10:.1f}%/h" when
 *                 burn_reliable && x10 > 0 else "—"; middle 8-slot sparkline
 *                 from burn_history_x10 (ASH older bars, BONE latest, accent
 *                 dot when reliable; baseline always drawn); right label
 *                 "ETA · 预计耗尽" / "ETA" + big "~ 23m" (same ETA resolution;
 *                 "—" when unavailable).
 *     source row: y=411..429 (18 px band between BURN card and back pill;
 *                 moved up from y=416..438 so it never overlaps the fixed
 *                 back pill y=430..458). Left pill x=28.. with fixed semantic
 *                 dot: LIVE -> signal dot + "OFFICIAL · 官方 · {age}s"
 *                 (age_seconds clamped 0..9999, BONE); non-live -> sync dot
 *                 + "DEMO · 演示" (SYNC text, never OFFICIAL). Right "OBS
 *                 HH:MM:SS" (observed_second_of_day 0..86399, else
 *                 "OBS --:--:--") Mono 12 ASH right-aligned at x=452.
 *                 30D chip: only when ui->show_30d && extra_left_pct >= 0,
 *                 fixed rect x=220..356, y=411..429, "30D 71% · 27d00h"
 *                 (Mono 12, compact extra_reset_seconds); 2 px accent stroke
 *                 + accent text when lens == 2.
 *     footer    : back pill x=28..116, y=430..458 (r=14, outline, "← 返回" /
 *                 "← BACK", BONE); right hint vector down-arrow + "下滑 ·
 *                 DECK" / "SWIPE · DECK" (ASH), right edge 452, center y=444.
 *   lens      : ui->lens selects 5H (0), WK (1) or the 30D chip (2) with a
 *               2 px accent stroke + 3 px left bar (cards) / 2 px stroke +
 *               accent text (chip); accent = av_accent_color(ui->accent_theme).
 *               lens == 2 with 30D unavailable falls back to 5H. WARN/CRIT/OVER
 *               semantic colors win over accent on card values/fills/ETA.
 *   hit tests : av_detail_hit_tab unchanged; av_detail_hit_window returns
 *               0 for x in [24,456] & y in [110,218), 1 for x in [24,456] &
 *               y in [218,326], 2 for the 30D chip + 4 px tolerance
 *               x in [216,360] & y in [407,433] (visibility is gated by draw
 *               and runtime lens_30d_available), else -1; BURN card -> -1.
 *               av_detail_hit_back_pill returns x in [24,116] && y in
 *               [430,460).
 *   LEDGER/LOG: v0.9 content preserved (NOT LIVE markers, estimate card,
 *               window cards, log chart); shared footer draws the back pill +
 *               right hint on every tab. The LOG chart is a built-in demo
 *               sample, marked with DEMO/non-live text.
 *
 * All Chinese copy is composed only from characters present in
 * av_ui_cjk_strings.txt and rendered with AV_FACE_CJK at baked sizes. Layout
 * widths are measured with av_text_measure(). No heap allocation, no mutable
 * global state, every pixel stays inside 480x480.
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../app_game/include/app_game.h"
#include "av_detail_screen.h"
#include "av_draw.h"
#include "av_font.h"
#include "av_motion.h"
#include "av_theme.h"
#include "av_ui_state.h"

/* ------------------------------------------------------------------------- */
/* UTF-8 symbols and localized copy (hex escapes keep source encoding moot)  */
/* ------------------------------------------------------------------------- */
#define DT_MIDDOT "\xC2\xB7" /* U+00B7 */
#define DT_APPROX "\xE2\x89\x88" /* U+2248 */
#define DT_EMDASH "\xE2\x80\x94" /* U+2014 */
#define DT_ARROW_R "\xE2\x86\x92" /* U+2192 */
#define DT_ARROW_L "\xE2\x86\x90" /* U+2190 */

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
#define DT_ZH_STALE       "\xE6\x95\xB0\xE6\x8D\xAE\xE8\xBF\x87\xE6\x9C\x9F" /* data stale */
#define DT_ZH_BURN_RATE   "\xE6\xB6\x88\xE8\x80\x97\xE9\x80\x9F\xE5\xBA\xA6" /* burn rate (xiao hao su du) */
#define DT_ZH_ETA_RUNOUT  "\xE9\xA2\x84\xE8\xAE\xA1\xE8\x80\x97\xE5\xB0\xBD" /* estimated runout (yu ji hao jin) */
#define DT_ZH_BACK        "\xE8\xBF\x94\xE5\x9B\x9E" /* back (fan hui) */
#define DT_ZH_SWIPE       "\xE4\xB8\x8B\xE6\xBB\x91" /* swipe down (xia hua) */
#define DT_ZH_WEEK_TITLE  "\xE6\x9C\xAC\xE5\x91\xA8\xE5\x89\xA9\xE4\xBD\x99" /* this week remaining */

#define DT_HINT_EN "SWIPE " DT_MIDDOT " DECK"
#define DT_ZH_HINT_DECK DT_ZH_SWIPE " " DT_MIDDOT " DECK"
#define DT_NOT_LIVE_EN "NOT LIVE"
#define DT_SAMPLE_NOT_LIVE_EN "SAMPLE " DT_MIDDOT " " DT_NOT_LIVE_EN
#define DT_DEMO_LEDGER_NOT_LIVE_EN "DEMO LEDGER " DT_MIDDOT " " DT_NOT_LIVE_EN

/* ------------------------------------------------------------------------- */
/* Geometry tokens                                                           */
/* ------------------------------------------------------------------------- */
enum {
    DT_W = AV_SCREEN_W,
    DT_H = AV_SCREEN_H,
    DT_CX = AV_SCREEN_W / 2,
    DT_SAFE_X0 = 34,      /* legacy text grid left */
    DT_SAFE_X1 = 446,     /* LEDGER subtitle right grid */
    DT_CARD_X = 28,       /* card / tab container grid: 28..452 */
    DT_CARD_W = 424,
    DT_CARD_RIGHT = 452,
    DT_CARD_INSET = 16,   /* content inset -> 44..436 */
    DT_TOPBAR_Y = 44,
    DT_TAB_X = 28,
    DT_TAB_Y = 72,
    DT_TAB_W = 424,
    DT_TAB_H = 34,
    DT_HIT_PAD = 4,
    /* v1.0 PULSE layout */
    DT_PULSE_CARD_Y0 = 114,
    DT_PULSE_CARD_H = 100,
    DT_PULSE_5H_Y = 114,
    DT_PULSE_WK_Y = 222,
    DT_PULSE_BURN_Y = 330,
    DT_PULSE_BURN_H = 80,
    DT_PULSE_INNER_L = 44,
    DT_PULSE_INNER_R = 436,
    DT_PULSE_SRC_Y = 411,     /* 18 px band 411..429, clear of back pill 430 */
    DT_PULSE_SRC_H = 18,
    DT_PULSE_SRC_CY = 420,
    DT_PULSE_CHIP_X = 220,    /* fixed 30D chip rect 220..356 x 411..429 */
    DT_PULSE_CHIP_W = 136,
    DT_PULSE_BACK_X = 28,
    DT_PULSE_BACK_Y = 432,
    DT_PULSE_BACK_W = 88,
    DT_PULSE_BACK_H = 28,
    DT_PULSE_FOOT_CY = 446,
    DT_PULSE_OBS_RIGHT = 452,
    DT_PULSE_BURN_SPARK_X0 = 192,
    DT_PULSE_BURN_SPARK_BAR_W = 8,
    DT_PULSE_BURN_SPARK_GAP = 7,
    DT_PULSE_BURN_SPARK_BASE_Y = 386,
    DT_PULSE_BURN_SPARK_MAX_H = 26,
    /* LEDGER cards */
    DT_WIN_X0 = 28,       /* 3 cards: 28..164, 172..308, 316..452 */
    DT_WIN_W = 136,
    DT_WIN_GAP = 8,
    DT_WIN_Y = 250,
    DT_WIN_H = 180,
    DT_WIN_COUNT = 3,
    DT_LEDGER_EST_Y = 148,
    DT_LEDGER_EST_H = 94,
    /* WEEK real-time weekly view */
    DT_WEEK_HERO_Y = 146,
    DT_WEEK_HERO_H = 150,
    DT_WEEK_MINI_Y = 306,
    DT_WEEK_MINI_H = 92,
    DT_WEEK_MINI_W = 206,
    DT_WEEK_MINI_GAP = 12,
    DT_LIVE_BREATH_TICKS = 60,   /* 2 s @30 Hz LIVE dot breathing */
    DT_LIVE_BREATH_HALF = 30,
    DT_LIVE_DOT_ALPHA_MIN = 200, /* ~0.78 */
    DT_LIVE_DOT_ALPHA_MAX = 255
};

#define DT_CARD_R 12.0f
#define DT_TAB_R 17.0f

/* Instrument-grade material endpoints (shared v2.3 theme tokens). */
#define DT_CARD_TOP        AV_COL_SURFACE_TOP
#define DT_CARD_BOTTOM     AV_COL_SURFACE_BOT
#define DT_WIN_SEL_TOP     AV_COL_SURFACE_SEL_TOP
#define DT_WIN_SEL_BOTTOM  AV_COL_SURFACE_SEL_BOT
#define DT_WIN_DIS_TOP     ((Color){ 17, 20, 23, 255 })
#define DT_WIN_DIS_BOTTOM  ((Color){ 10, 12, 15, 255 })
#define DT_PANEL_TOP       ((Color){ 19, 22, 26, 255 })
#define DT_PANEL_BOTTOM    ((Color){ 11, 13, 16, 255 })
#define DT_TAB_TOP         AV_COL_CHIP_TOP
#define DT_TAB_BOTTOM      ((Color){ 12, 15, 18, 255 })
#define DT_TAB_SEL_TOP     ((Color){ 214, 255, 98, 255 })
#define DT_TAB_SEL_BOTTOM  ((Color){ 180, 236, 42, 255 })
#define DT_CHIP_TOP        AV_COL_CHIP_TOP
#define DT_CHIP_BOTTOM     AV_COL_CHIP_BOT
#define DT_HAIRLINE        AV_COL_HAIRLINE_BASE
#define DT_PROGRESS_TRACK  ((Color){ 35, 39, 46, 255 })
#define DT_BAR_BONE_BOTTOM ((Color){ 196, 193, 182, 255 })
#define DT_PILL_STROKE     AV_COL_STROKE_SOFT
#define DT_SRC_DEMO_STROKE ((Color){ 38, 92, 104, 255 })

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
    .week_reset_clock = "--:--",
    .week_reset_seconds = 0,
    .extra_left_pct = -1,
    .extra_reset_seconds = 0,
    .observed_second_of_day = -1,
    .burn_pp_per_h_x10 = 0,
    .burn_reliable = false,
    .eta_estimate_minutes = -1,
    .burn_history_x10 = { 0 },
    .burn_history_count = 0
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

static Color dt_accent(const av_ui_state_t *ui)
{
    return av_accent_color(ui ? ui->accent_theme : 0);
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

static Color dt_scale(Color c, float k)
{
    int r = (int)((float)c.r * k + 0.5f);
    int g = (int)((float)c.g * k + 0.5f);
    int b = (int)((float)c.b * k + 0.5f);
    Color out = {
        (uint8_t)(r < 0 ? 0 : (r > 255 ? 255 : r)),
        (uint8_t)(g < 0 ? 0 : (g > 255 ? 255 : g)),
        (uint8_t)(b < 0 ? 0 : (b > 255 ? 255 : b)),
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

static dt_style_t dt_style_for(dt_state_t state, Color accent)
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
            .accent = accent, .digit = AV_COL_BONE, .eta = AV_COL_BONE,
            .chip_fill = AV_COL_CARBON, .chip_stroke = accent,
            .chip_text = accent, .chip_filled = false
        };
    }
}

/* Window card accent (remaining headroom thresholds). */
static Color dt_week_accent(int left_pct, dt_state_t state, Color accent)
{
    if (state == DT_UNPAIRED || state == DT_STALE || state == DT_OFFLINE) {
        return AV_COL_ASH;
    }
    int left = dt_clamp_int(left_pct, 0, 100);
    if (left <= 5) {
        return AV_COL_CRITICAL;
    }
    if (left <= 20) {
        return AV_COL_CAUTION;
    }
    return accent;
}

/* LEDGER used-bar accent (remaining headroom thresholds + over state). */
static Color dt_used_accent(int left_pct, dt_state_t state, bool is_week, Color accent)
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
    return accent;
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

/* Compact window countdown: XdYYh / XhYYm / Xm; 0/unknown -> em dash. */
static void dt_format_compact(int seconds, char *out, size_t cap)
{
    if (!out || cap == 0) {
        return;
    }
    if (seconds <= 0) {
        snprintf(out, cap, "%s", DT_EMDASH);
        return;
    }
    if (seconds >= 86400) {
        int days = seconds / 86400;
        int hours = (seconds % 86400) / 3600;
        snprintf(out, cap, "%dd%02dh", days, hours);
    } else if (seconds >= 3600) {
        int hours = seconds / 3600;
        int mins = (seconds % 3600) / 60;
        snprintf(out, cap, "%dh%02dm", hours, mins);
    } else {
        int mins = (seconds + 59) / 60;
        if (mins < 1) {
            mins = 1;
        }
        snprintf(out, cap, "%dm", mins);
    }
}

/* 5H reset: HH:MM:SS countdown when reset_seconds > 0, else clock string. */
static void dt_format_countdown(int seconds, const char *clock_src, size_t clock_cap,
                                char *out, size_t cap)
{
    if (!out || cap == 0) {
        return;
    }
    if (seconds > 0) {
        int h = seconds / 3600;
        if (h > 99) {
            h = 99;
        }
        int m = (seconds % 3600) / 60;
        int s = seconds % 60;
        snprintf(out, cap, "%02d:%02d:%02d", h, m, s);
    } else {
        dt_clock_text(clock_src, clock_cap, out, cap);
    }
}

/* WK reset: compact countdown from week_reset_seconds, else week_reset_clock. */
static void dt_format_week_reset(const av_game_view_t *view, char *out, size_t cap)
{
    if (!out || cap == 0) {
        return;
    }
    if (view->week_reset_seconds > 0) {
        dt_format_compact(view->week_reset_seconds, out, cap);
        return;
    }
    char tmp[20];
    dt_copy_ascii(tmp, sizeof(tmp), view->week_reset_clock, sizeof(view->week_reset_clock));
    if (tmp[0] == '\0') {
        dt_copy_ascii(out, cap, DT_EMDASH, sizeof(DT_EMDASH));
    } else {
        dt_copy_ascii(out, cap, tmp, sizeof(tmp));
    }
}

/* A reset clock string is usable when it looks like "HH:MM" / "MON 00:00"
 * (contains a colon, is not the "--:--" placeholder, and is short enough to
 * fit the card row). Legacy compact countdowns like "3d03h" are rejected so
 * the WK card can fall back to "MON 00:00" without printing "3d03h -> 3d03h". */
static bool dt_clock_looks_valid(const char *src, size_t src_cap,
                                 char *out, size_t out_cap)
{
    char tmp[24];
    dt_copy_ascii(tmp, sizeof(tmp), src, src_cap);
    if (tmp[0] == '\0' || strcmp(tmp, "--:--") == 0 || strcmp(tmp, "--") == 0) {
        return false;
    }
    if (strchr(tmp, ':') == NULL || strlen(tmp) > 12u) {
        return false;
    }
    if (out && out_cap > 0) {
        snprintf(out, out_cap, "%s", tmp);
    }
    return true;
}

/* ETA minutes: prefer the host ETA, else the device burn estimate; -1 when
 * neither is reliable (UNPAIRED / hero unavailable always yields -1). */
static int dt_resolve_eta_minutes(const av_game_view_t *view, dt_state_t state)
{
    if (state == DT_UNPAIRED || view->hero_left_pct < 0) {
        return -1;
    }
    if (view->eta_minutes >= 0) {
        return view->eta_minutes;
    }
    if (view->eta_estimate_minutes >= 0) {
        return view->eta_estimate_minutes;
    }
    return -1;
}

/* Compact ETA minutes: 23m / 5h12m / 2d16h (7-day cap keeps the row safe). */
static void dt_format_eta_minutes(int minutes, char *out, size_t cap)
{
    if (!out || cap == 0) {
        return;
    }
    if (minutes < 0) {
        snprintf(out, cap, "%s", DT_EMDASH);
        return;
    }
    if (minutes > 10080) {
        minutes = 10080;
    }
    if (minutes < 60) {
        snprintf(out, cap, "%dm", minutes);
    } else if (minutes < 1440) {
        snprintf(out, cap, "%dh%02dm", minutes / 60, minutes % 60);
    } else {
        snprintf(out, cap, "%dd%02dh", minutes / 1440, (minutes % 1440) / 60);
    }
}

/* Burn rate: only reliable positive samples are shown ("14.2%/h"). */
static void dt_format_burn(const av_game_view_t *view, char *out, size_t cap)
{
    if (!out || cap == 0) {
        return;
    }
    if (!view->burn_reliable || view->burn_pp_per_h_x10 <= 0) {
        snprintf(out, cap, "%s", DT_EMDASH);
        return;
    }
    int x10 = view->burn_pp_per_h_x10;
    if (x10 > 999999) {
        x10 = 999999;
    }
    snprintf(out, cap, "%d.%d%%/h", x10 / 10, x10 % 10);
}

static void dt_append_text(char *out, size_t cap, size_t *len, const char *text)
{
    if (!out || cap == 0u || !len || !text) {
        return;
    }
    while (*text != '\0' && (*len + 1u) < cap) {
        out[(*len)++] = *text++;
    }
    out[*len] = '\0';
}

static void dt_build_reset_arrow(char *out, size_t cap,
                                 const char *countdown, const char *clock,
                                 bool has_clock)
{
    size_t len = 0u;
    if (!out || cap == 0u) {
        return;
    }
    out[0] = '\0';
    if (!has_clock) {
        snprintf(out, cap, "RESET %.24s", countdown ? countdown : DT_EMDASH);
        return;
    }
    dt_append_text(out, cap, &len, "RESET ");
    dt_append_text(out, cap, &len, countdown ? countdown : DT_EMDASH);
    dt_append_text(out, cap, &len, " " DT_ARROW_R " ");
    dt_append_text(out, cap, &len, clock ? clock : DT_EMDASH);
}

/* 5H bottom-left reset row: "RESET HH:MM:SS -> 22:40" (countdown from
 * reset_seconds + target clock), or "RESET 22:40" / "RESET —". */
static void dt_build_5h_reset(const av_game_view_t *view, bool unpaired,
                              char *out, size_t cap)
{
    if (unpaired) {
        snprintf(out, cap, "RESET --:--");
        return;
    }
    char clock[16];
    bool clock_ok = dt_clock_looks_valid(view->reset_clock, sizeof(view->reset_clock),
                                         clock, sizeof(clock));
    if (view->reset_seconds > 0) {
        char cd[16];
        dt_format_countdown(view->reset_seconds, view->reset_clock,
                            sizeof(view->reset_clock), cd, sizeof(cd));
        dt_build_reset_arrow(out, cap, cd, clock_ok ? clock : NULL, clock_ok);
    } else if (clock_ok) {
        snprintf(out, cap, "RESET %.30s", clock);
    } else {
        snprintf(out, cap, "RESET %s", DT_EMDASH);
    }
}

/* WK bottom-left reset row: "RESET 3d03h -> MON 00:00". Falls back to
 * "MON 00:00" when the packet carries a compact countdown instead of a clock
 * (legacy demo packets send "3d03h"). */
static void dt_build_wk_reset(const av_game_view_t *view, bool unpaired,
                              char *out, size_t cap)
{
    if (unpaired) {
        snprintf(out, cap, "RESET --:--");
        return;
    }
    char cd[20];
    if (view->week_reset_seconds > 0) {
        dt_format_compact(view->week_reset_seconds, cd, sizeof(cd));
    } else {
        snprintf(cd, sizeof(cd), "%s", DT_EMDASH);
    }
    char clock[20];
    if (!dt_clock_looks_valid(view->week_reset_clock, sizeof(view->week_reset_clock),
                              clock, sizeof(clock))) {
        snprintf(clock, sizeof(clock), "MON 00:00");
    }
    dt_build_reset_arrow(out, cap, cd, clock, true);
}

/* "OBS HH:MM:SS" from local seconds-of-day (0..86399), else "--:--:--". */
static void dt_format_obs(int second_of_day, char *out, size_t cap)
{
    if (!out || cap == 0) {
        return;
    }
    if (second_of_day < 0) {
        snprintf(out, cap, "OBS --:--:--");
        return;
    }
    if (second_of_day > 86399) {
        second_of_day = 86399;
    }
    snprintf(out, cap, "OBS %02d:%02d:%02d",
             second_of_day / 3600,
             (second_of_day % 3600) / 60,
             second_of_day % 60);
}

static void dt_build_source_text(bool live, bool stale, const av_game_view_t *view,
                                 char *out, size_t cap)
{
    if (live) {
        int age = dt_clamp_int(view->age_seconds, 0, 9999);
        snprintf(out, cap, "OFFICIAL " DT_MIDDOT " " DT_ZH_OFFICIAL " " DT_MIDDOT " %ds", age);
    } else if (stale) {
        int age = dt_clamp_int(view->age_seconds, 0, 9999);
        snprintf(out, cap, "STALE " DT_MIDDOT " " DT_ZH_STALE " " DT_MIDDOT " %ds", age);
    } else {
        snprintf(out, cap, "DEMO " DT_MIDDOT " " DT_ZH_DEMO);
    }
}

/* 30D chip text "30D 71% · 27d00h" (fits the 136 px chip; if an extreme
 * countdown would overflow, drop the countdown instead of clipping). */
static void dt_build_30d_text(const av_game_view_t *view, char *out, size_t cap)
{
    int pct = dt_clamp_int(view->extra_left_pct, 0, 100);
    char cd[20];
    if (view->extra_reset_seconds > 0) {
        dt_format_compact(view->extra_reset_seconds, cd, sizeof(cd));
    } else {
        snprintf(cd, sizeof(cd), "%s", DT_EMDASH);
    }
    char full[48];
    snprintf(full, sizeof(full), "30D %d%% " DT_MIDDOT " %s", pct, cd);
    if (av_text_measure(AV_FACE_MONO, 12, 0, full) > (DT_PULSE_CHIP_W - 8)) {
        snprintf(out, cap, "30D %d%%", pct);
    } else {
        snprintf(out, cap, "%s", full);
    }
}

static void dt_build_brand(const av_ui_state_t *ui, const av_game_view_t *view,
                           char *out, size_t cap)
{
    char prov[24];
    dt_provider_text(view, prov, sizeof(prov));
    switch (ui->tab) {
    case AV_TAB_LEDGER:
        snprintf(out, cap, "LEDGER // %s", prov);
        break;
    case AV_TAB_LOG:
        snprintf(out, cap, "WEEK // %s", prov);
        break;
    case AV_TAB_PULSE:
    default:
        snprintf(out, cap, "PULSE // %s", prov);
        break;
    }
}

/* ------------------------------------------------------------------------- */
/* Shared chrome: top bar, tab strip, footer, hit tests                      */
/* ------------------------------------------------------------------------- */
/* v2.5 LIVE dot breathing: shared smoothstep breath over the unified 2 s
 * (60-tick) period, mapped 200..255. The LIVE text stays opaque; reduced
 * motion freezes the dot at full alpha. Demo keeps the static dot. */
static unsigned dt_live_dot_alpha(uint32_t tick, bool reduce_motion)
{
    if (reduce_motion) {
        return (unsigned)DT_LIVE_DOT_ALPHA_MAX;
    }
    return (unsigned)av_motion_breath_span(
        tick, (uint32_t)DT_LIVE_DOT_ALPHA_MIN,
        (uint32_t)DT_LIVE_DOT_ALPHA_MAX);
}

typedef struct {
    int px;
    int tracking;
    int lh;
    int y;
    int rx;
    float dot_cx;
    float dot_cy;
    float dot_r;
} dt_topbar_geom_t;

static void dt_top_bar_geom(const av_ui_state_t *ui,
                            const av_game_view_t *view,
                            dt_topbar_geom_t *g)
{
    static const int sizes[] = { 16, 14, 12 };
    const int left_x = 56;
    const int right_x = 440;
    const bool live = ui->live;
    const bool stale = ui->stale;
    char left[40];
    dt_build_brand(ui, view, left, sizeof(left));
    const char *right = stale ? "STALE" : (live ? "LIVE" : "DEMO");
    const int right_gap = 18;
    const int dot_gap = 12;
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
    g->lh = dt_line_height(AV_FACE_MONO, px);
    g->y = DT_TOPBAR_Y;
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
}

static void dt_draw_top_bar_dot(const av_ui_state_t *ui,
                                const dt_topbar_geom_t *g, uint32_t tick)
{
    const bool live = ui->live;
    const bool stale = ui->stale;
    const Color dot_base = stale ? AV_COL_CAUTION : (live ? AV_COL_SIGNAL : AV_COL_SYNC);
    Color dot_col = dot_base;
    unsigned halo_alpha = 44u;
    if (live && !stale) {
        unsigned dot_a = dt_live_dot_alpha(tick, ui->reduce_motion);
        dot_col.a = (uint8_t)dot_a;
        halo_alpha = 34u + (dot_a - (unsigned)DT_LIVE_DOT_ALPHA_MIN) * 18u /
                        (unsigned)(DT_LIVE_DOT_ALPHA_MAX - DT_LIVE_DOT_ALPHA_MIN);
    }
    av_draw_circle_glow(g->dot_cx, g->dot_cy, g->dot_r, g->dot_r + 6.0f,
                        dt_alpha(dot_base, halo_alpha));
    av_draw_disc(g->dot_cx, g->dot_cy, g->dot_r, dot_col);
}

static void dt_draw_top_bar_ex(const av_ui_state_t *ui,
                               const av_game_view_t *view, uint32_t tick,
                               bool include_live_dot)
{
    const int left_x = 56;
    const bool live = ui->live;
    const bool stale = ui->stale;
    char left[40];
    dt_build_brand(ui, view, left, sizeof(left));
    const char *right = stale ? "STALE" : (live ? "LIVE" : "DEMO");

    /* Unified v0.8 back chevron: 2 px vector polyline, BONE. */
    av_draw_line_aa(42.0f, 45.0f, 34.0f, 53.0f, 2.0f, AV_COL_BONE);
    av_draw_line_aa(34.0f, 53.0f, 42.0f, 61.0f, 2.0f, AV_COL_BONE);

    dt_topbar_geom_t g;
    dt_top_bar_geom(ui, view, &g);
    av_text_draw(AV_FACE_MONO, g.px, g.tracking, left, left_x, g.y, AV_COL_BONE);
    av_text_draw(AV_FACE_MONO, g.px, g.tracking, right, g.rx, g.y, AV_COL_BONE);
    const bool live_dynamic = live && !stale;
    if (!live_dynamic || include_live_dot) {
        dt_draw_top_bar_dot(ui, &g, tick);
    }
}

static void dt_tab_sel_colors(int theme, Color *top, Color *bottom)
{
    if (theme < 0 || theme > 4) {
        theme = 0;
    }
    if (theme == 0) {
        /* Theme 0 (SIGNAL): exact v0.8 gradient endpoints. */
        *top = DT_TAB_SEL_TOP;
        *bottom = DT_TAB_SEL_BOTTOM;
        return;
    }
    Color a = av_accent_color(theme);
    *top = dt_lighten(a, 0.12f);
    *bottom = dt_scale(a, 0.90f);
}

static void dt_draw_tabs(const av_ui_state_t *ui)
{
    const float x = (float)DT_TAB_X;
    const float y = (float)DT_TAB_Y;
    const float w = (float)DT_TAB_W;
    const float h = (float)DT_TAB_H;
    const float seg_w = w / (float)AV_TAB_COUNT;
    Color sel_top = DT_TAB_SEL_TOP;
    Color sel_bottom = DT_TAB_SEL_BOTTOM;
    dt_tab_sel_colors(ui->accent_theme, &sel_top, &sel_bottom);

    av_draw_round_rect_gradient_v(x, y, w, h, DT_TAB_R, DT_TAB_TOP, DT_TAB_BOTTOM);
    av_draw_round_rect_stroke(x, y, w, h, DT_TAB_R, 1.0f, AV_COL_TRACK);
    av_draw_line_aa(x + DT_TAB_R, y + 1.5f, x + w - DT_TAB_R, y + 1.5f, 1.0f,
                    dt_alpha(DT_HAIRLINE, 34u));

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
                                          sel_top, sel_bottom);
            if (pw > 48.0f) {
                av_draw_line_aa(px + 20.0f, py + 1.5f, px + pw - 20.0f,
                                py + 1.5f, 1.0f, av_with_alpha(AV_COL_SHEEN, 92));
                av_draw_line_aa(px + 20.0f, py + ph - 1.8f, px + pw - 20.0f,
                                py + ph - 1.8f, 1.0f,
                                av_with_alpha(AV_COL_VOID, 36));
            }
            av_text_draw_centered(AV_FACE_DISPLAY_BOLD, label_px, label_tr,
                                  label, cx_i, ty, AV_COL_VOID);
        } else {
            av_text_draw_centered(AV_FACE_DISPLAY_BOLD, label_px, label_tr,
                                  label, cx_i, ty, AV_COL_ASH);
        }
    }
}

/* Shared DETAIL footer: back pill x=28..116, y=430..458 and right-aligned
 * hint (vector down arrow + "下滑 · DECK" / "SWIPE · DECK"), center y=444. */
static void dt_draw_footer(const av_ui_state_t *ui)
{
    const bool zh = (ui->lang == AV_LANG_ZH);
    const float bx = (float)DT_PULSE_BACK_X;
    const float by = (float)DT_PULSE_BACK_Y;
    const float bw = (float)DT_PULSE_BACK_W;
    const float bh = (float)DT_PULSE_BACK_H;
    const float br = bh * 0.5f;
    av_draw_round_rect_gradient_v(bx, by, bw, bh, br, DT_CHIP_TOP, DT_CHIP_BOTTOM);
    av_draw_round_rect_stroke(bx, by, bw, bh, br, 1.0f, DT_PILL_STROKE);
    av_draw_line_aa(bx + 13.0f, by + 2.0f, bx + bw - 13.0f, by + 2.0f, 1.0f,
                    dt_alpha(DT_HAIRLINE, 74u));

    const int bcy = DT_PULSE_FOOT_CY;
    if (zh) {
        const char *back = DT_ARROW_L " " DT_ZH_BACK;
        int tw = av_text_measure(AV_FACE_CJK, 13, 0, back);
        av_text_draw(AV_FACE_CJK, 13, 0, back,
                     DT_PULSE_BACK_X + (DT_PULSE_BACK_W - tw) / 2,
                     dt_y_top_line_center(AV_FACE_CJK, 13, bcy), AV_COL_BONE);
    } else {
        const char *back = DT_ARROW_L " BACK";
        int tw = av_text_measure(AV_FACE_MONO, 12, 1, back);
        av_text_draw(AV_FACE_MONO, 12, 1, back,
                     DT_PULSE_BACK_X + (DT_PULSE_BACK_W - tw) / 2,
                     dt_y_top_cap_center(AV_FACE_MONO, 12, bcy), AV_COL_BONE);
    }

    const char *hint = zh ? DT_ZH_HINT_DECK : DT_HINT_EN;
    int tw = zh ? av_text_measure(AV_FACE_CJK, 13, 0, hint)
                : av_text_measure(AV_FACE_MONO, 12, 1, hint);
    int tx = DT_PULSE_OBS_RIGHT - tw;
    const int arrow_w = 9;
    const int arrow_x = tx - 5 - arrow_w;
    const int acy = DT_PULSE_FOOT_CY;
    av_draw_line_aa((float)(arrow_x + 4), (float)(acy - 5),
                    (float)(arrow_x + 4), (float)(acy + 5), 1.5f, AV_COL_ASH);
    av_draw_line_aa((float)arrow_x, (float)(acy + 1),
                    (float)(arrow_x + 4), (float)(acy + 5), 1.5f, AV_COL_ASH);
    av_draw_line_aa((float)(arrow_x + 4), (float)(acy + 5),
                    (float)(arrow_x + 8), (float)(acy + 1), 1.5f, AV_COL_ASH);
    if (zh) {
        av_text_draw(AV_FACE_CJK, 13, 0, hint, tx,
                     dt_y_top_line_center(AV_FACE_CJK, 13, acy), AV_COL_ASH);
    } else {
        av_text_draw(AV_FACE_MONO, 12, 1, hint, tx,
                     dt_y_top_cap_center(AV_FACE_MONO, 12, acy), AV_COL_ASH);
    }
}

int av_detail_hit_tab(int x, int y)
{
    if (x < DT_TAB_X - DT_HIT_PAD || x > DT_TAB_X + DT_TAB_W + DT_HIT_PAD) {
        return -1;
    }
    if (y < DT_TAB_Y - DT_HIT_PAD || y > DT_TAB_Y + DT_TAB_H + DT_HIT_PAD) {
        return -1;
    }
    int cx = x;
    if (cx < DT_TAB_X) {
        cx = DT_TAB_X;
    }
    if (cx >= DT_TAB_X + DT_TAB_W) {
        cx = DT_TAB_X + DT_TAB_W - 1;
    }
    int seg = ((cx - DT_TAB_X) * (int)AV_TAB_COUNT) / DT_TAB_W;
    if (seg < 0) {
        seg = 0;
    }
    if (seg >= (int)AV_TAB_COUNT) {
        seg = (int)AV_TAB_COUNT - 1;
    }
    return seg;
}

int av_detail_hit_window(int x, int y)
{
    /* v1.0 PULSE hit geometry:
     *   5H big card: x in [24,456], y in [110,218)  -> 0
     *   WK big card: x in [24,456], y in [218,326]  -> 1
     *   30D chip   : drawn rect x=220..356, y=411..429 + 4 px tolerance
     *                x in [216,360], y in [407,433] -> 2
     *   BURN card / everything else -> -1.
     * The 30D chip is only drawn when ui->show_30d && extra_left_pct >= 0,
     * but this hit test has no ui/view arguments: it always exposes the chip
     * rect and runtime gates window==2 with lens_30d_available(); drawing and
     * lens selection fall back to 5H when the chip is unavailable. */
    if (x >= 24 && x <= 456) {
        if (y >= 110 && y < 218) {
            return 0;
        }
        if (y >= 218 && y <= 326) {
            return 1;
        }
    }
    if (x >= 216 && x <= 360 && y >= 407 && y <= 433) {
        return 2;
    }
    return -1;
}

bool av_detail_hit_back_pill(int x, int y)
{
    return x >= 24 && x <= 116 && y >= 430 && y < 460;
}

/* ------------------------------------------------------------------------- */
/* Shared content helpers: cards, chip, bars, percent, reset row             */
/* ------------------------------------------------------------------------- */
static int dt_win_x(int idx)
{
    return DT_WIN_X0 + idx * (DT_WIN_W + DT_WIN_GAP);
}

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
                    dt_alpha(DT_HAIRLINE, 54u));
}

static void dt_draw_card_bg(float x, float y, float w, float h)
{
    dt_draw_card_bg_r(x, y, w, h, DT_CARD_R, DT_CARD_TOP, DT_CARD_BOTTOM);
}

/* Horizontal progress bar; pct 0..100 fills from the left. */
static void dt_draw_bar(float x, float y, float w, float h, float pct, Color fill_col)
{
    const float r = h * 0.5f;
    av_draw_round_rect_gradient_v(x, y, w, h, r,
                                  (Color){ 40, 44, 52, 255 },
                                  (Color){ 30, 34, 40, 255 });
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

/* Window tag ("5H"/"WK"/"30D") + small localized sublabel, left aligned. */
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

/* Right-aligned Display Bold placeholder ("--" / "—"). */
static int dt_draw_value_right(int right_x, int cap_bottom, int num_px,
                               const char *text, Color col)
{
    int lh = dt_line_height(AV_FACE_DISPLAY_BOLD, num_px);
    int cap = dt_cap_height(AV_FACE_DISPLAY_BOLD, num_px);
    int w = av_text_measure(AV_FACE_DISPLAY_BOLD, num_px, 0, text);
    int x = right_x - w;
    int y = cap_bottom - cap - (lh - cap) / 2;
    av_text_draw(AV_FACE_DISPLAY_BOLD, num_px, 0, text, x, y, col);
    return x;
}

/* ------------------------------------------------------------------------- */
/* v0.8 three-window cards (PULSE lens picker + LEDGER window rows)          */
/* ------------------------------------------------------------------------- */
typedef struct {
    const char *tag;
    const char *sub;
    bool disabled;
    bool show_pct;
    int left_pct;
    int used_pct;
    Color accent;
    Color digit;
    Color used_accent;
    char value[8];
    char reset[16];
} dt_win_info_t;

static void dt_build_window_info(int idx, const av_game_view_t *view, dt_state_t state,
                                 const dt_style_t *st, bool unpaired, bool zh,
                                 bool ledger, bool show_30d, Color accent,
                                 dt_win_info_t *out)
{
    *out = (dt_win_info_t) { 0 };
    out->sub = zh ? DT_ZH_WINDOW : "WINDOW";

    if (idx == 0) {
        out->tag = "5H";
        char clock_txt[12];
        dt_clock_text(view->reset_clock, sizeof(view->reset_clock), clock_txt, sizeof(clock_txt));
        if (unpaired) {
            out->disabled = true;
            out->show_pct = false;
            snprintf(out->value, sizeof(out->value), "--");
            snprintf(out->reset, sizeof(out->reset), "%s", clock_txt);
            out->accent = AV_COL_ASH;
            out->digit = AV_COL_ASH;
            out->used_accent = AV_COL_ASH;
        } else {
            int left = dt_clamp_int(view->hero_left_pct, 0, 100);
            out->disabled = false;
            out->show_pct = true;
            out->left_pct = left;
            out->used_pct = 100 - left;
            snprintf(out->value, sizeof(out->value), "%d", left);
            out->accent = st->accent;
            out->digit = st->digit;
            out->used_accent = dt_used_accent(left, state, false, accent);
            dt_format_countdown(view->reset_seconds, view->reset_clock,
                                sizeof(view->reset_clock), out->reset, sizeof(out->reset));
        }
    } else if (idx == 1) {
        out->tag = "WK";
        out->sub = zh ? DT_ZH_WK_WINDOW : "WINDOW";
        char clock_wk[20];
        dt_clock_text(view->week_reset_clock, sizeof(view->week_reset_clock),
                      clock_wk, sizeof(clock_wk));
        if (unpaired) {
            out->disabled = true;
            out->show_pct = false;
            snprintf(out->value, sizeof(out->value), "--");
            dt_copy_ascii(out->reset, sizeof(out->reset), clock_wk,
                          sizeof(clock_wk));
            out->accent = AV_COL_ASH;
            out->digit = AV_COL_ASH;
            out->used_accent = AV_COL_ASH;
        } else {
            int left = dt_clamp_int(view->week_left_pct, 0, 100);
            out->disabled = false;
            out->show_pct = true;
            out->left_pct = left;
            out->used_pct = 100 - left;
            snprintf(out->value, sizeof(out->value), "%d", left);
            out->accent = dt_week_accent(view->week_left_pct, state, accent);
            out->digit = ledger ? AV_COL_BONE : st->digit;
            out->used_accent = dt_used_accent(left, state, true, accent);
            dt_format_week_reset(view, out->reset, sizeof(out->reset));
        }
    } else {
        out->tag = "30D";
        int extra = view->extra_left_pct;
        /* v0.9: show_30d == false disables the 30D card exactly like missing
         * extra data (dimmed "—", never selected). */
        if (unpaired || extra < 0 || !show_30d) {
            out->disabled = true;
            out->show_pct = false;
            snprintf(out->value, sizeof(out->value), "%s", DT_EMDASH);
            snprintf(out->reset, sizeof(out->reset), "%s", DT_EMDASH);
            out->accent = AV_COL_ASH;
            out->digit = AV_COL_ASH;
            out->used_accent = AV_COL_ASH;
        } else {
            int left = dt_clamp_int(extra, 0, 100);
            out->disabled = false;
            out->show_pct = true;
            out->left_pct = left;
            out->used_pct = 100 - left;
            snprintf(out->value, sizeof(out->value), "%d", left);
            out->accent = dt_week_accent(left, state, accent);
            out->digit = ledger ? AV_COL_BONE : st->digit;
            out->used_accent = dt_used_accent(left, state, true, accent);
            if (view->extra_reset_seconds > 0) {
                dt_format_compact(view->extra_reset_seconds, out->reset, sizeof(out->reset));
            } else {
                snprintf(out->reset, sizeof(out->reset), "%s", DT_EMDASH);
            }
        }
    }
}

static void dt_draw_window_card(int idx, const dt_win_info_t *info,
                                bool selected, bool ledger, bool zh, Color accent)
{
    const int x_i = dt_win_x(idx);
    const float x = (float)x_i;
    const float y = (float)DT_WIN_Y;
    const float w = (float)DT_WIN_W;
    const float h = (float)DT_WIN_H;
    const int y_i = DT_WIN_Y;
    const int inner_l = x_i + 12;
    const int inner_r = x_i + DT_WIN_W - 12;
    const int inner_w = inner_r - inner_l;

    Color top = DT_CARD_TOP;
    Color bottom = DT_CARD_BOTTOM;
    if (info->disabled) {
        top = DT_WIN_DIS_TOP;
        bottom = DT_WIN_DIS_BOTTOM;
    } else if (selected) {
        top = DT_WIN_SEL_TOP;
        bottom = DT_WIN_SEL_BOTTOM;
    }
    dt_draw_card_bg_r(x, y, w, h, DT_CARD_R, top, bottom);
    if (selected) {
        av_draw_round_rect_stroke(x, y, w, h, DT_CARD_R, 2.0f, accent);
        av_draw_line_aa(x + 16.0f, y + 3.0f, x + w - 16.0f, y + 3.0f, 1.0f,
                        dt_alpha(DT_HAIRLINE, 58u));
        av_draw_round_rect_fill(x + 3.0f, y + 18.0f, 3.0f, 44.0f, 1.5f, accent);
    }

    Color tag_col = info->disabled ? AV_COL_ASH : info->accent;
    dt_draw_window_tag((float)inner_l, y_i + 22, info->tag, info->sub, zh, tag_col);

    if (ledger) {
        if (zh) {
            av_text_draw(AV_FACE_CJK, 13, 0, DT_ZH_LEFT, inner_l,
                         dt_y_top_line_center(AV_FACE_CJK, 13, y_i + 54), AV_COL_ASH);
        } else {
            av_text_draw(AV_FACE_MONO, 12, 1, "LEFT", inner_l,
                         dt_y_top_cap_center(AV_FACE_MONO, 12, y_i + 54), AV_COL_ASH);
        }
        if (info->show_pct) {
            dt_draw_pct_right(inner_r, y_i + 64, info->value, 32, 20,
                              info->digit, info->accent);
        } else {
            dt_draw_value_right(inner_r, y_i + 64, 32, info->value, info->digit);
        }
    } else {
        if (info->show_pct) {
            dt_draw_pct_right(inner_r, y_i + 72, info->value, 40, 22,
                              info->digit, info->accent);
        } else {
            dt_draw_value_right(inner_r, y_i + 72, 40, info->value, info->digit);
        }
    }

    const int used_cy = ledger ? (y_i + 102) : (y_i + 96);
    char used_val[12];
    if (info->disabled) {
        snprintf(used_val, sizeof(used_val), "%s", DT_EMDASH);
    } else {
        snprintf(used_val, sizeof(used_val), "%d%%", info->used_pct);
    }
    Color used_val_col = info->disabled ? AV_COL_ASH : AV_COL_BONE;
    if (zh) {
        int yl = dt_y_top_line_center(AV_FACE_CJK, 13, used_cy);
        int wl = av_text_measure(AV_FACE_CJK, 13, 0, DT_ZH_USED);
        av_text_draw(AV_FACE_CJK, 13, 0, DT_ZH_USED, inner_l, yl, AV_COL_ASH);
        av_text_draw(AV_FACE_CJK, 13, 0, used_val, inner_l + wl + 5, yl, used_val_col);
    } else {
        int ys = dt_y_top_cap_center(AV_FACE_MONO, 12, used_cy);
        int wl = av_text_measure(AV_FACE_MONO, 12, 1, "USED ");
        av_text_draw(AV_FACE_MONO, 12, 1, "USED ", inner_l, ys, AV_COL_ASH);
        av_text_draw(AV_FACE_MONO, 12, 1, used_val, inner_l + wl, ys, used_val_col);
    }

    const float bar_y = ledger ? (y + 78.0f) : (y + 112.0f);
    float bar_pct = 0.0f;
    if (!info->disabled && info->left_pct > 0) {
        bar_pct = ledger ? (float)info->used_pct : (float)info->left_pct;
    }
    Color bar_col = info->disabled ? AV_COL_ASH : (ledger ? info->used_accent : info->accent);
    dt_draw_bar((float)inner_l, bar_y, (float)inner_w, 6.0f, bar_pct, bar_col);

    const int reset_label_cy = ledger ? (y_i + 134) : (y_i + 140);
    const int reset_val_cy = ledger ? (y_i + 158) : (y_i + 160);
    if (zh) {
        av_text_draw(AV_FACE_CJK, 13, 0, DT_ZH_RESET, inner_l,
                     dt_y_top_line_center(AV_FACE_CJK, 13, reset_label_cy), AV_COL_ASH);
    } else {
        av_text_draw(AV_FACE_MONO, 12, 1, "RESET", inner_l,
                     dt_y_top_cap_center(AV_FACE_MONO, 12, reset_label_cy), AV_COL_ASH);
    }
    int rpx = 20;
    if (av_text_measure(AV_FACE_DISPLAY, rpx, 0, info->reset) > inner_w) {
        rpx = 18;
    }
    av_text_draw(AV_FACE_DISPLAY, rpx, 0, info->reset, inner_l,
                 dt_y_top_cap_center(AV_FACE_DISPLAY, rpx, reset_val_cy),
                 info->disabled ? AV_COL_ASH : AV_COL_BONE);
}

/* ------------------------------------------------------------------------- */
/* v1.0 PULSE tab: 5H / WK big cards, BURN card, source/OBS row, 30D chip    */
/* ------------------------------------------------------------------------- */
static void dt_draw_card_bar(float x, float y, float w, float h, int left_pct,
                             Color fill_col, bool show_fill,
                             Color cap_col, bool show_cap)
{
    const float r = h * 0.5f;
    av_draw_round_rect_gradient_v(x, y, w, h, r,
                                  (Color){ 40, 44, 52, 255 },
                                  (Color){ 29, 33, 39, 255 });
    if (!show_fill) {
        return;
    }
    int pct = dt_clamp_int(left_pct, 0, 100);
    if (pct <= 0) {
        return;
    }
    float fw = w * (float)pct / 100.0f;
    if (fw < h) {
        fw = h;
    }
    if (fw > w) {
        fw = w;
    }
    av_draw_round_rect_gradient_v(x, y, fw, h, r,
                                  dt_lighten(fill_col, 0.12f), fill_col);
    if (show_cap) {
        /* End-stop thumb: a taller rounded marker centred on the fill edge
         * with a restrained LED glow reads as a hardware gauge index. */
        const float cw = 4.0f;
        const float ch = h + 4.0f;
        float cx = x + fw - cw * 0.5f;
        if (cx < x) {
            cx = x;
        }
        if (cx + cw > x + w + 2.0f) {
            cx = x + w + 2.0f - cw;
        }
        float cy = y + h * 0.5f;
        av_draw_circle_glow(cx + cw * 0.5f, cy, 2.5f, 9.0f,
                            dt_alpha(cap_col, 58u));
        av_draw_round_rect_fill(cx, y - 2.0f, cw, ch, cw * 0.5f, cap_col);
    }
}

typedef struct {
    int y;
    const char *tag;
    const char *pill;
    bool pill_filled;
    bool show_pct;
    int left_pct;
    Color tag_col;
    Color num_col;
    Color pct_col;
    Color bar_fill;
    Color bar_cap;
    bool show_fill;
    bool show_cap;
    Color reset_col;
    char reset[44];
    char eta[24];
    Color eta_col;
    bool selected;
    Color sel_accent;
} dt_big_card_t;

static void dt_draw_big_card(const dt_big_card_t *c)
{
    const float x = (float)DT_CARD_X;
    const float y = (float)c->y;
    const float w = (float)DT_CARD_W;
    const float h = (float)DT_PULSE_CARD_H;
    const int inner_l = DT_PULSE_INNER_L;
    const int inner_r = DT_PULSE_INNER_R;
    const int row1_cy = c->y + 27;

    dt_draw_card_bg_r(x, y, w, h, DT_CARD_R,
                      c->selected ? DT_WIN_SEL_TOP : DT_CARD_TOP,
                      c->selected ? DT_WIN_SEL_BOTTOM : DT_CARD_BOTTOM);
    if (c->selected) {
        Color bar_glow = c->sel_accent;
        bar_glow.a = 38u;
        av_draw_circle_glow(x + 5.5f, y + 50.0f, 1.5f, 15.0f, bar_glow);
        av_draw_round_rect_stroke(x, y, w, h, DT_CARD_R, 2.0f, c->sel_accent);
        av_draw_line_aa(x + 16.0f, y + 3.0f, x + w - 16.0f, y + 3.0f, 1.0f,
                        dt_alpha(DT_HAIRLINE, 58u));
        av_draw_round_rect_fill(x + 4.0f, y + 28.0f, 3.0f, 44.0f, 1.5f,
                                c->sel_accent);
    }

    /* Tag + small pill. */
    int tag_w = av_text_measure(AV_FACE_DISPLAY_BOLD, 28, 1, c->tag);
    av_text_draw(AV_FACE_DISPLAY_BOLD, 28, 1, c->tag, inner_l,
                 dt_y_top_cap_center(AV_FACE_DISPLAY_BOLD, 28, row1_cy),
                 c->tag_col);
    int pill_w = av_text_measure(AV_FACE_MONO, 12, 1, c->pill) + 16;
    const int pill_h = 18;
    int pill_x = inner_l + tag_w + 8;
    int pill_y = row1_cy - pill_h / 2;
    float pill_r = (float)pill_h * 0.5f;
    if (c->pill_filled) {
        av_draw_round_rect_gradient_v((float)pill_x, (float)pill_y,
                                      (float)pill_w, (float)pill_h, pill_r,
                                      AV_COL_BONE, dt_scale(AV_COL_BONE, 0.94f));
        av_draw_line_aa((float)pill_x + 8.0f, (float)pill_y + (float)pill_h - 2.0f,
                        (float)(pill_x + pill_w) - 8.0f,
                        (float)pill_y + (float)pill_h - 2.0f, 1.0f,
                        av_with_alpha(AV_COL_VOID, 34));
    } else {
        av_draw_round_rect_gradient_v((float)pill_x, (float)pill_y,
                                      (float)pill_w, (float)pill_h, pill_r,
                                      DT_CHIP_TOP, DT_CHIP_BOTTOM);
        av_draw_round_rect_stroke((float)pill_x, (float)pill_y,
                                  (float)pill_w, (float)pill_h, pill_r,
                                  1.0f, DT_PILL_STROKE);
        av_draw_line_aa((float)pill_x + 8.0f, (float)pill_y + 2.0f,
                        (float)(pill_x + pill_w) - 8.0f,
                        (float)pill_y + 2.0f, 1.0f,
                        dt_alpha(DT_HAIRLINE, 72u));
    }
    av_text_draw_centered(AV_FACE_MONO, 12, 1, c->pill, pill_x + pill_w / 2,
                          dt_y_top_cap_center(AV_FACE_MONO, 12, row1_cy),
                          c->pill_filled ? AV_COL_VOID : AV_COL_ASH);

    /* Right value block: number + % + LEFT (baseline aligned). */
    const int num_px = 40;
    const int pct_px = 22;
    const int cap_bottom = row1_cy + 13; /* BOLD 40 cap height 26 */
    int left_w = av_text_measure(AV_FACE_MONO, 12, 1, "LEFT");
    int left_x = inner_r - left_w;
    av_text_draw(AV_FACE_MONO, 12, 1, "LEFT", left_x,
                 dt_y_top_cap_top(AV_FACE_MONO, 12,
                                  cap_bottom - dt_cap_height(AV_FACE_MONO, 12)),
                 AV_COL_ASH);
    int pct_right = left_x - 7;
    if (c->show_pct) {
        char num[8];
        snprintf(num, sizeof(num), "%d", dt_clamp_int(c->left_pct, 0, 100));
        dt_draw_pct_right(pct_right, cap_bottom, num, num_px, pct_px,
                          c->num_col, c->pct_col);
    } else {
        dt_draw_value_right(pct_right, cap_bottom, num_px, DT_EMDASH, c->num_col);
    }

    /* Remaining bar + accent cap. */
    dt_draw_card_bar((float)inner_l, y + 50.0f, (float)(inner_r - inner_l), 8.0f,
                     c->left_pct, c->bar_fill, c->show_fill,
                     c->bar_cap, c->show_cap);

    /* Bottom row: RESET left, ETA right. */
    const int bot_cy = c->y + 77;
    av_text_draw(AV_FACE_MONO, 14, 0, c->reset, inner_l,
                 dt_y_top_cap_center(AV_FACE_MONO, 14, bot_cy), c->reset_col);
    av_text_draw_right(AV_FACE_DISPLAY_BOLD, 18, 0, c->eta, inner_r,
                       dt_y_top_cap_center(AV_FACE_DISPLAY_BOLD, 18, bot_cy),
                       c->eta_col);
}

static void dt_draw_burn_card(const av_ui_state_t *ui, const av_game_view_t *view,
                              dt_state_t state, const dt_style_t *st,
                              bool unpaired, Color accent)
{
    const bool zh = (ui->lang == AV_LANG_ZH);
    const bool quiet = (state == DT_STALE || state == DT_OFFLINE);
    const float x = (float)DT_CARD_X;
    const float y = (float)DT_PULSE_BURN_Y;
    const float w = (float)DT_CARD_W;
    const float h = (float)DT_PULSE_BURN_H;
    const int inner_l = DT_PULSE_INNER_L;
    const int inner_r = DT_PULSE_INNER_R;
    const int label_cy = DT_PULSE_BURN_Y + 22;
    const int value_cy = DT_PULSE_BURN_Y + 50;

    dt_draw_card_bg_r(x, y, w, h, DT_CARD_R, DT_CARD_TOP, DT_CARD_BOTTOM);

    /* Left column: BURN · 消耗速度 + burn rate. */
    if (zh) {
        av_text_draw(AV_FACE_CJK, 13, 0, "BURN " DT_MIDDOT " " DT_ZH_BURN_RATE,
                     inner_l, dt_y_top_line_center(AV_FACE_CJK, 13, label_cy),
                     AV_COL_ASH);
    } else {
        av_text_draw(AV_FACE_MONO, 12, 1, "BURN RATE", inner_l,
                     dt_y_top_cap_center(AV_FACE_MONO, 12, label_cy), AV_COL_ASH);
    }
    char burn[24];
    dt_format_burn(view, burn, sizeof(burn));
    bool burn_ok = (view->burn_reliable && view->burn_pp_per_h_x10 > 0);
    static const int burn_sizes[] = { 24, 22, 20, 18 };
    int burn_px = dt_fit_px(AV_FACE_DISPLAY_BOLD, burn_sizes, 4, 0, burn, 112);
    Color burn_col = AV_COL_BONE;
    if (!burn_ok || unpaired) {
        burn_col = AV_COL_ASH;
    } else if (quiet) {
        burn_col = AV_COL_DIM_BONE;
    }
    av_text_draw(AV_FACE_DISPLAY_BOLD, burn_px, 0, burn, inner_l,
                 dt_y_top_cap_center(AV_FACE_DISPLAY_BOLD, burn_px, value_cy),
                 burn_col);

    /* Middle: 8-slot sparkline with baseline (baseline always drawn). */
    const int bar_w = DT_PULSE_BURN_SPARK_BAR_W;
    const int gap = DT_PULSE_BURN_SPARK_GAP;
    const int base_y = DT_PULSE_BURN_SPARK_BASE_Y;
    const int max_h = DT_PULSE_BURN_SPARK_MAX_H;
    const int spark_total_w = 8 * bar_w + 7 * gap;
    av_draw_rect_aa((float)(DT_PULSE_BURN_SPARK_X0 - 24), (float)base_y,
                    (float)(spark_total_w + 48), 1.0f, AV_COL_DIVIDER);
    int count = (int)view->burn_history_count;
    if (count < 0) {
        count = 0;
    }
    if (count > 8) {
        count = 8;
    }
    if (count > 0) {
        int max_v = 0;
        int vals[8];
        for (int i = 0; i < 8; ++i) {
            int v = 0;
            if (i < count) {
                v = (int)view->burn_history_x10[i];
                if (v < 0) {
                    v = 0;
                }
                if (v > 32767) {
                    v = 32767;
                }
            }
            vals[i] = v;
            if (v > max_v) {
                max_v = v;
            }
        }
        for (int i = 0; i < count; ++i) {
            int bh = 3;
            if (max_v > 0) {
                bh = 3 + (vals[i] * (max_h - 3) + max_v / 2) / max_v;
            }
            if (bh < 3) {
                bh = 3;
            }
            if (bh > max_h) {
                bh = max_h;
            }
            int bx = DT_PULSE_BURN_SPARK_X0 + i * (bar_w + gap);
            int by = base_y - 1 - bh;
            bool latest = (i == count - 1);
            Color btop = latest ? AV_COL_BONE : AV_COL_ASH;
            if (quiet) {
                btop = latest ? AV_COL_DIM_BONE : AV_COL_ASH;
            }
            Color bbot = dt_scale(btop, latest ? 0.86f : 0.68f);
            av_draw_round_rect_gradient_v((float)bx, (float)by, (float)bar_w,
                                          (float)bh, 2.0f, btop, bbot);
            if (latest && view->burn_reliable && !unpaired) {
                float dot_cy = (float)by - 4.0f;
                if (dot_cy < (float)(DT_PULSE_BURN_Y + 6)) {
                    dot_cy = (float)(DT_PULSE_BURN_Y + 6);
                }
                Color dotc = quiet ? AV_COL_ASH : accent;
                av_draw_circle_glow((float)bx + (float)bar_w * 0.5f, dot_cy,
                                    2.0f, 6.0f, dt_alpha(dotc, 60u));
                av_draw_disc((float)bx + (float)bar_w * 0.5f, dot_cy, 2.0f,
                             dotc);
            }
        }
    }

    /* Right column: ETA · 预计耗尽 / ETA + big ≈ 23m / —. */
    if (zh) {
        av_text_draw_right(AV_FACE_CJK, 13, 0, "ETA " DT_MIDDOT " " DT_ZH_ETA_RUNOUT,
                           inner_r,
                           dt_y_top_line_center(AV_FACE_CJK, 13, label_cy),
                           AV_COL_ASH);
    } else {
        av_text_draw_right(AV_FACE_MONO, 12, 1, "ETA", inner_r,
                           dt_y_top_cap_center(AV_FACE_MONO, 12, label_cy),
                           AV_COL_ASH);
    }
    char eta_val[24];
    int eta_min = dt_resolve_eta_minutes(view, state);
    if (eta_min >= 0) {
        char e[16];
        dt_format_eta_minutes(eta_min, e, sizeof(e));
        snprintf(eta_val, sizeof(eta_val), DT_APPROX " %s", e);
    } else {
        snprintf(eta_val, sizeof(eta_val), "%s", DT_EMDASH);
    }
    static const int eta_sizes[] = { 24, 22, 20, 18 };
    int eta_px = dt_fit_px(AV_FACE_DISPLAY_BOLD, eta_sizes, 4, 0, eta_val, 96);
    Color eta_col = (eta_min >= 0) ? st->eta : AV_COL_ASH;
    av_text_draw_right(AV_FACE_DISPLAY_BOLD, eta_px, 0, eta_val, inner_r,
                       dt_y_top_cap_center(AV_FACE_DISPLAY_BOLD, eta_px, value_cy),
                       eta_col);
}

static void dt_draw_source_row(const av_ui_state_t *ui, const av_game_view_t *view,
                               Color accent, int lens, bool chip_available)
{
    const int cy = DT_PULSE_SRC_CY;
    const int pill_h = DT_PULSE_SRC_H;
    const int pill_y = DT_PULSE_SRC_Y;
    const float pr = (float)pill_h * 0.5f;

    /* Source pill: fixed semantic dot + live/demo text. */
    char src[48];
    dt_build_source_text(ui->live, ui->stale, view, src, sizeof(src));
    int tw = av_text_measure(AV_FACE_CJK, 13, 0, src);
    int pill_w = tw + 28;
    int pill_x = DT_CARD_X;
    av_draw_round_rect_gradient_v((float)pill_x, (float)pill_y, (float)pill_w,
                                  (float)pill_h, pr, DT_CHIP_TOP, DT_CHIP_BOTTOM);
    av_draw_round_rect_stroke((float)pill_x, (float)pill_y, (float)pill_w,
                              (float)pill_h, pr, 1.0f,
                              ui->stale ? AV_COL_CAUTION
                                        : (ui->live ? DT_PILL_STROKE : DT_SRC_DEMO_STROKE));
    av_draw_line_aa((float)pill_x + 10.0f, (float)pill_y + 2.0f,
                    (float)(pill_x + pill_w) - 10.0f, (float)pill_y + 2.0f, 1.0f,
                    dt_alpha(DT_HAIRLINE, 70u));
    Color src_dot = ui->stale ? AV_COL_CAUTION
                              : (ui->live ? AV_COL_SIGNAL : AV_COL_SYNC);
    av_draw_circle_glow((float)pill_x + 11.0f, (float)cy, 3.0f, 7.5f,
                        dt_alpha(src_dot, 64u));
    av_draw_disc((float)pill_x + 11.0f, (float)cy, 3.0f, src_dot);
    av_text_draw(AV_FACE_CJK, 13, 0, src, pill_x + 19,
                 dt_y_top_line_center(AV_FACE_CJK, 13, cy),
                 ui->stale ? AV_COL_CAUTION
                           : (ui->live ? AV_COL_BONE : AV_COL_SYNC));

    /* 30D chip in fixed rect x=220..356, y=411..429. */
    if (chip_available) {
        char chip[48];
        dt_build_30d_text(view, chip, sizeof(chip));
        const int cx0 = DT_PULSE_CHIP_X;
        const int cw = DT_PULSE_CHIP_W;
        bool sel = (lens == 2);
        av_draw_round_rect_gradient_v((float)cx0, (float)pill_y, (float)cw,
                                      (float)pill_h, pr, DT_CHIP_TOP,
                                      DT_CHIP_BOTTOM);
        if (sel) {
            av_draw_round_rect_stroke((float)cx0, (float)pill_y, (float)cw,
                                      (float)pill_h, pr, 2.0f, accent);
            av_draw_line_aa((float)cx0 + 24.0f, (float)pill_y + 3.0f,
                            (float)(cx0 + cw) - 24.0f, (float)pill_y + 3.0f,
                            1.0f, dt_alpha(DT_HAIRLINE, 92u));
        } else {
            av_draw_round_rect_stroke((float)cx0, (float)pill_y, (float)cw,
                                      (float)pill_h, pr, 1.0f, DT_PILL_STROKE);
            av_draw_line_aa((float)cx0 + 22.0f, (float)pill_y + 2.0f,
                            (float)(cx0 + cw) - 22.0f, (float)pill_y + 2.0f,
                            1.0f, dt_alpha(DT_HAIRLINE, 64u));
        }
        av_text_draw_centered(AV_FACE_MONO, 12, 0, chip, cx0 + cw / 2,
                              dt_y_top_cap_center(AV_FACE_MONO, 12, cy),
                              sel ? accent : AV_COL_BONE);
    }

    /* OBS HH:MM:SS right-aligned at x=452. */
    char obs[24];
    dt_format_obs(view->observed_second_of_day, obs, sizeof(obs));
    int obs_w = av_text_measure(AV_FACE_MONO, 12, 0, obs);
    av_text_draw(AV_FACE_MONO, 12, 0, obs, DT_PULSE_OBS_RIGHT - obs_w,
                 dt_y_top_cap_center(AV_FACE_MONO, 12, cy), AV_COL_ASH);
}

static void dt_draw_pulse(const av_ui_state_t *ui, const av_game_view_t *view)
{
    const dt_state_t state = dt_classify_view(view);
    const Color accent = dt_accent(ui);
    const dt_style_t st = dt_style_for(state, accent);
    const bool unpaired = (state == DT_UNPAIRED);
    const bool quiet = (state == DT_STALE || state == DT_OFFLINE);
    const bool chip_available = ui->show_30d && view->extra_left_pct >= 0;

    int lens = ui->lens;
    if (lens < 0 || lens > 2) {
        lens = 0;
    }
    if (lens == 2 && !chip_available) {
        lens = 0;
    }

    /* Resolve ETA once for both 5H card and BURN card. */
    int eta_min = dt_resolve_eta_minutes(view, state);
    char eta_5h[24];
    if (eta_min >= 0) {
        char e[16];
        dt_format_eta_minutes(eta_min, e, sizeof(e));
        snprintf(eta_5h, sizeof(eta_5h), "ETA " DT_APPROX " %s", e);
    } else {
        snprintf(eta_5h, sizeof(eta_5h), "ETA %s", DT_EMDASH);
    }

    /* --- 5H big card --- */
    dt_big_card_t card;
    memset(&card, 0, sizeof(card));
    card.y = DT_PULSE_5H_Y;
    card.tag = "5H";
    card.pill = "MASTER";
    card.pill_filled = true;
    card.show_pct = !unpaired;
    card.left_pct = unpaired ? 0 : dt_clamp_int(view->hero_left_pct, 0, 100);
    card.tag_col = unpaired ? AV_COL_ASH : st.accent;
    card.num_col = st.digit;
    card.pct_col = st.accent;
    card.show_fill = !unpaired;
    card.show_cap = !unpaired && !quiet;
    switch (state) {
    case DT_WARN80:
        card.bar_fill = AV_COL_CAUTION;
        card.bar_cap = AV_COL_CAUTION;
        break;
    case DT_CRIT95:
        card.bar_fill = AV_COL_CRITICAL;
        card.bar_cap = AV_COL_CRITICAL;
        break;
    case DT_OVER:
        card.bar_fill = AV_COL_OVER;
        card.bar_cap = AV_COL_OVER;
        break;
    case DT_STALE:
    case DT_OFFLINE:
        card.bar_fill = AV_COL_DIM_BONE;
        card.bar_cap = accent;
        break;
    case DT_UNPAIRED:
        card.bar_fill = AV_COL_ASH;
        card.bar_cap = AV_COL_ASH;
        break;
    case DT_NORMAL:
    case DT_PACE:
    default:
        card.bar_fill = AV_COL_BONE;
        card.bar_cap = accent;
        break;
    }
    card.reset_col = (unpaired || quiet) ? AV_COL_ASH : AV_COL_BONE;
    dt_build_5h_reset(view, unpaired, card.reset, sizeof(card.reset));
    snprintf(card.eta, sizeof(card.eta), "%s", eta_5h);
    card.eta_col = (eta_min >= 0) ? st.eta : AV_COL_ASH;
    card.selected = (lens == 0);
    card.sel_accent = accent;
    dt_draw_big_card(&card);

    /* --- WK big card (reuse the same stack struct) --- */
    memset(&card, 0, sizeof(card));
    card.y = DT_PULSE_WK_Y;
    card.tag = "WK";
    card.pill = "WEEKLY";
    card.pill_filled = false;
    card.show_pct = !unpaired;
    card.left_pct = unpaired ? 0 : dt_clamp_int(view->week_left_pct, 0, 100);
    Color wk_acc = dt_week_accent(view->week_left_pct, state, accent);
    card.tag_col = unpaired ? AV_COL_ASH : wk_acc;
    card.num_col = unpaired ? AV_COL_ASH : (quiet ? AV_COL_DIM_BONE : AV_COL_BONE);
    card.pct_col = unpaired ? AV_COL_ASH : wk_acc;
    card.bar_fill = quiet ? AV_COL_DIM_BONE : AV_COL_BONE;
    card.bar_cap = unpaired ? AV_COL_ASH : wk_acc;
    card.show_fill = !unpaired;
    card.show_cap = !unpaired && !quiet;
    card.reset_col = (unpaired || quiet) ? AV_COL_ASH : AV_COL_BONE;
    dt_build_wk_reset(view, unpaired, card.reset, sizeof(card.reset));
    snprintf(card.eta, sizeof(card.eta), "ETA %s", DT_EMDASH);
    card.eta_col = AV_COL_ASH;
    card.selected = (lens == 1);
    card.sel_accent = accent;
    dt_draw_big_card(&card);

    /* --- BURN card --- */
    dt_draw_burn_card(ui, view, state, &st, unpaired, accent);

    /* --- Source / OBS row + 30D chip --- */
    dt_draw_source_row(ui, view, accent, lens, chip_available);
}

/* ------------------------------------------------------------------------- */
/* LEDGER tab                                                                */
/* ------------------------------------------------------------------------- */
static void dt_draw_estimate_card(const av_ui_state_t *ui)
{
    const bool zh = (ui->lang == AV_LANG_ZH);
    const bool live = ui->live;
    const float ex = (float)DT_CARD_X;
    const float ey = (float)DT_LEDGER_EST_Y;
    const float ew = (float)DT_CARD_W;
    const float eh = (float)DT_LEDGER_EST_H;
    const int ey_i = DT_LEDGER_EST_Y;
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

    /* Row 3: SOURCE + right-aligned value with sync dot. */
    const int cy3 = ey_i + 78;
    if (live) {
        const int px = 12;
        const char *src_val = DT_SAMPLE_NOT_LIVE_EN;
        int ys = dt_y_top_cap_center(AV_FACE_MONO, px, cy3);
        if (zh) {
            av_text_draw(AV_FACE_CJK, 13, 0, DT_ZH_SOURCE, inner_l,
                         dt_y_top_line_center(AV_FACE_CJK, 13, cy3), AV_COL_ASH);
        } else {
            av_text_draw(AV_FACE_MONO, px, 1, "SOURCE", inner_l, ys, AV_COL_ASH);
        }
        int wv = av_text_measure(AV_FACE_MONO, px, 1, src_val);
        av_text_draw(AV_FACE_MONO, px, 1, src_val, inner_r - wv, ys, AV_COL_BONE);
        av_draw_disc((float)inner_r - (float)wv - 9.5f, (float)cy3, 3.0f,
                     AV_COL_SYNC);
    } else if (zh) {
        const int px = 13;
        int ys = dt_y_top_line_center(AV_FACE_CJK, px, cy3);
        av_text_draw(AV_FACE_CJK, px, 0, DT_ZH_SOURCE, inner_l, ys, AV_COL_ASH);
        const char *src_val = DT_ZH_OFFICIAL " " DT_MIDDOT " " DT_ZH_DEMO;
        int wv = av_text_measure(AV_FACE_CJK, px, 0, src_val);
        av_text_draw(AV_FACE_CJK, px, 0, src_val, inner_r - wv, ys, AV_COL_BONE);
        av_draw_disc((float)inner_r - (float)wv - 9.5f, (float)cy3, 3.0f,
                     AV_COL_SYNC);
    } else {
        const int px = 12;
        int ys = dt_y_top_cap_center(AV_FACE_MONO, px, cy3);
        av_text_draw(AV_FACE_MONO, px, 1, "SOURCE", inner_l, ys, AV_COL_ASH);
        const char *src_val = "OFFICIAL " DT_MIDDOT " DEMO";
        int wv = av_text_measure(AV_FACE_MONO, px, 1, src_val);
        av_text_draw(AV_FACE_MONO, px, 1, src_val, inner_r - wv, ys, AV_COL_BONE);
        av_draw_disc((float)inner_r - (float)wv - 9.5f, (float)cy3, 3.0f,
                     AV_COL_SYNC);
    }
}

static void dt_draw_ledger(const av_ui_state_t *ui, const av_game_view_t *view)
{
    const bool zh = (ui->lang == AV_LANG_ZH);
    const dt_state_t state = dt_classify_view(view);
    const Color accent = dt_accent(ui);
    const dt_style_t st = dt_style_for(state, accent);
    const bool unpaired = (state == DT_UNPAIRED);

    /* --- Title + subtitle (explicit NOT LIVE marker when ui->live) --- */
    if (zh) {
        av_text_draw(AV_FACE_CJK, 28, 0, DT_ZH_LEDGER, DT_CARD_X,
                     dt_y_top_line_center(AV_FACE_CJK, 28, 125), AV_COL_BONE);
        const char *sub = ui->live ? (DT_ZH_DEMO_LEDGER " " DT_MIDDOT " " DT_NOT_LIVE_EN)
                                   : DT_ZH_DEMO_LEDGER;
        av_text_draw_right(AV_FACE_CJK, 13, 0, sub, DT_SAFE_X1,
                           dt_y_top_line_center(AV_FACE_CJK, 13, 125), AV_COL_ASH);
    } else {
        av_text_draw(AV_FACE_DISPLAY_BOLD, 36, 0, "LEDGER", DT_CARD_X,
                     dt_y_top_cap_top(AV_FACE_DISPLAY_BOLD, 36, 116), AV_COL_BONE);
        const char *sub = ui->live ? DT_DEMO_LEDGER_NOT_LIVE_EN : "DEMO LEDGER";
        av_text_draw_right(AV_FACE_MONO, 12, 1, sub, DT_SAFE_X1,
                           dt_y_top_cap_center(AV_FACE_MONO, 12, 126), AV_COL_ASH);
    }

    /* --- Demo estimate card (y=148..242) --- */
    dt_draw_estimate_card(ui);

    /* --- 5H / WK / 30D window cards (y=250..430) --- */
    for (int i = 0; i < DT_WIN_COUNT; ++i) {
        dt_win_info_t info;
        dt_build_window_info(i, view, state, &st, unpaired, zh, true,
                             ui->show_30d, accent, &info);
        dt_draw_window_card(i, &info, false, true, zh, accent);
    }
}

/* ------------------------------------------------------------------------- */
/* WEEK tab: real-time weekly window overview from the current snapshot      */
/* ------------------------------------------------------------------------- */
typedef struct {
    int y;
    const char *tag;
    bool disabled;
    bool show_pct;
    int left_pct;
    Color accent;
    Color digit;
    Color bar_fill;
    Color reset_col;
    char reset[40];
} dt_week_mini_t;

static void dt_week_build_5h_reset(const av_game_view_t *view, bool disabled,
                                   char *out, size_t cap)
{
    if (!out || cap == 0) {
        return;
    }
    if (disabled) {
        snprintf(out, cap, "RESET --:--");
        return;
    }
    char cd[20];
    if (view->reset_seconds > 0) {
        dt_format_compact(view->reset_seconds, cd, sizeof(cd));
    } else {
        snprintf(cd, sizeof(cd), "%s", DT_EMDASH);
    }
    char clock[16];
    bool clock_ok = dt_clock_looks_valid(view->reset_clock, sizeof(view->reset_clock),
                                         clock, sizeof(clock));
    dt_build_reset_arrow(out, cap, cd, clock_ok ? clock : NULL, clock_ok);
}

static void dt_week_build_30d_reset(const av_game_view_t *view, bool disabled,
                                    bool hidden, char *out, size_t cap)
{
    if (!out || cap == 0) {
        return;
    }
    if (hidden) {
        snprintf(out, cap, "OFF");
        return;
    }
    char cd[20];
    if (!disabled && view->extra_reset_seconds > 0) {
        dt_format_compact(view->extra_reset_seconds, cd, sizeof(cd));
    } else {
        snprintf(cd, sizeof(cd), "%s", DT_EMDASH);
    }
    snprintf(out, cap, "RESET %.16s", cd);
}

static void dt_draw_week_segments(float x, float y, float w, float h,
                                  int pct, bool has_data,
                                  Color fill, Color tip)
{
    const int count = 10;
    const float gap = 5.0f;
    const float seg_w = (w - gap * (float)(count - 1)) / (float)count;
    const int p10 = has_data ? dt_clamp_int(pct, 0, 100) * 10 : 0;
    const int last_idx = p10 > 0 ? (p10 - 1) / 100 : -1;
    for (int i = 0; i < count; ++i) {
        const float sx = x + (float)i * (seg_w + gap);
        av_draw_round_rect_gradient_v(sx, y, seg_w, h, 2.5f,
                                      (Color){ 35, 39, 46, 255 },
                                      (Color){ 27, 30, 36, 255 });
        if (!has_data) {
            continue;
        }
        int part = p10 - i * 100;
        if (part <= 0) {
            continue;
        }
        if (part > 100) {
            part = 100;
        }
        float fw = seg_w * (float)part / 100.0f;
        if (fw < 3.0f) {
            fw = 3.0f;
        }
        if (fw > seg_w) {
            fw = seg_w;
        }
        Color fc = (i == last_idx) ? tip : fill;
        av_draw_round_rect_gradient_v(sx, y, fw, h, 2.5f,
                                      dt_lighten(fc, 0.10f), fc);
    }
}

static void dt_draw_week_hero(const av_ui_state_t *ui, const av_game_view_t *view,
                              dt_state_t state, const dt_style_t *st,
                              bool unpaired, bool quiet, Color week_acc)
{
    const bool zh = (ui->lang == AV_LANG_ZH);
    const float x = (float)DT_CARD_X;
    const float y = (float)DT_WEEK_HERO_Y;
    const float w = (float)DT_CARD_W;
    const float h = (float)DT_WEEK_HERO_H;
    const int inner_l = DT_CARD_X + DT_CARD_INSET;
    const int inner_r = DT_CARD_X + DT_CARD_W - DT_CARD_INSET;

    dt_draw_card_bg_r(x, y, w, h, DT_CARD_R, DT_CARD_TOP, DT_CARD_BOTTOM);

    /* Tag + pill, mirroring the PULSE window cards. */
    int tag_w = av_text_measure(AV_FACE_DISPLAY_BOLD, 28, 1, "WK");
    av_text_draw(AV_FACE_DISPLAY_BOLD, 28, 1, "WK", inner_l,
                 dt_y_top_cap_center(AV_FACE_DISPLAY_BOLD, 28, 174),
                 unpaired ? AV_COL_ASH : week_acc);
    int pill_w = av_text_measure(AV_FACE_MONO, 12, 1, "WEEKLY") + 16;
    const int pill_h = 18;
    int pill_x = inner_l + tag_w + 8;
    int pill_y = 174 - pill_h / 2;
    float pill_r = (float)pill_h * 0.5f;
    av_draw_round_rect_gradient_v((float)pill_x, (float)pill_y, (float)pill_w,
                                  (float)pill_h, pill_r, DT_CHIP_TOP, DT_CHIP_BOTTOM);
    av_draw_round_rect_stroke((float)pill_x, (float)pill_y, (float)pill_w,
                              (float)pill_h, pill_r, 1.0f, DT_PILL_STROKE);
    av_text_draw_centered(AV_FACE_MONO, 12, 1, "WEEKLY", pill_x + pill_w / 2,
                          dt_y_top_cap_center(AV_FACE_MONO, 12, 174), AV_COL_ASH);

    /* Right header label and hero percentage. */
    int lw = av_text_measure(AV_FACE_MONO, 12, 1, "LEFT");
    av_text_draw(AV_FACE_MONO, 12, 1, "LEFT", inner_r - lw,
                 dt_y_top_cap_center(AV_FACE_MONO, 12, 174), AV_COL_ASH);
    if (unpaired) {
        dt_draw_value_right(inner_r, 240, 64, "--", AV_COL_ASH);
    } else {
        char num[8];
        snprintf(num, sizeof(num), "%d", dt_clamp_int(view->week_left_pct, 0, 100));
        Color num_col = quiet ? AV_COL_DIM_BONE : st->digit;
        Color pct_col = quiet ? AV_COL_ASH : week_acc;
        dt_draw_pct_right(inner_r, 240, num, 64, 28, num_col, pct_col);
    }

    /* Left side: reset countdown, then full-width 10-segment weekly bar. */
    if (zh) {
        av_text_draw(AV_FACE_CJK, 13, 0, DT_ZH_RESET, inner_l,
                     dt_y_top_line_center(AV_FACE_CJK, 13, 204), AV_COL_ASH);
    } else {
        av_text_draw(AV_FACE_MONO, 12, 1, "RESET IN", inner_l,
                     dt_y_top_cap_center(AV_FACE_MONO, 12, 204), AV_COL_ASH);
    }
    char cd[20];
    if (unpaired) {
        snprintf(cd, sizeof(cd), "%s", DT_EMDASH);
    } else if (view->week_reset_seconds > 0) {
        dt_format_compact(view->week_reset_seconds, cd, sizeof(cd));
    } else {
        snprintf(cd, sizeof(cd), "%s", DT_EMDASH);
    }
    Color cd_col = unpaired ? AV_COL_ASH : (quiet ? AV_COL_DIM_BONE : AV_COL_BONE);
    av_text_draw(AV_FACE_DISPLAY_BOLD, 28, 0, cd, inner_l,
                 dt_y_top_cap_center(AV_FACE_DISPLAY_BOLD, 28, 230), cd_col);

    Color seg_fill = AV_COL_ASH;
    Color seg_tip = AV_COL_ASH;
    if (!unpaired && !quiet) {
        if (state == DT_WARN80 || state == DT_CRIT95 || state == DT_OVER) {
            seg_fill = week_acc;
            seg_tip = week_acc;
        } else {
            seg_fill = AV_COL_BONE;
            seg_tip = week_acc;
        }
    } else if (!unpaired) {
        seg_fill = AV_COL_DIM_BONE;
        seg_tip = AV_COL_ASH;
    }
    dt_draw_week_segments((float)inner_l, y + 102.0f, (float)(inner_r - inner_l),
                          12.0f, unpaired ? 0 : dt_clamp_int(view->week_left_pct, 0, 100),
                          !unpaired, seg_fill, seg_tip);

    /* Reset line: compact countdown + reset clock. */
    char reset[48];
    if (unpaired) {
        snprintf(reset, sizeof(reset), "RESET --:--");
    } else {
        dt_build_wk_reset(view, false, reset, sizeof(reset));
    }
    av_text_draw(AV_FACE_MONO, 14, 0, reset, inner_l,
                 dt_y_top_cap_center(AV_FACE_MONO, 14, 278),
                 (unpaired || quiet) ? AV_COL_ASH : AV_COL_BONE);
}

static void dt_draw_week_mini(float x, const dt_week_mini_t *m)
{
    const float y = (float)DT_WEEK_MINI_Y;
    const float w = (float)DT_WEEK_MINI_W;
    const float h = (float)DT_WEEK_MINI_H;
    const int inner_l = (int)x + 14;
    const int inner_r = (int)(x + w) - 14;
    Color top = m->disabled ? DT_WIN_DIS_TOP : DT_CARD_TOP;
    Color bottom = m->disabled ? DT_WIN_DIS_BOTTOM : DT_CARD_BOTTOM;

    dt_draw_card_bg_r(x, y, w, h, DT_CARD_R, top, bottom);
    av_text_draw(AV_FACE_DISPLAY_BOLD, 22, 1, m->tag, inner_l,
                 dt_y_top_cap_center(AV_FACE_DISPLAY_BOLD, 22, m->y + 26),
                 m->disabled ? AV_COL_ASH : m->accent);
    if (m->show_pct) {
        char num[8];
        snprintf(num, sizeof(num), "%d", dt_clamp_int(m->left_pct, 0, 100));
        dt_draw_pct_right(inner_r, m->y + 44, num, 32, 18,
                          m->digit, m->accent);
        dt_draw_bar((float)inner_l, y + 52.0f, (float)(inner_r - inner_l),
                    6.0f, (float)dt_clamp_int(m->left_pct, 0, 100), m->bar_fill);
    } else {
        dt_draw_value_right(inner_r, m->y + 44, 32, DT_EMDASH, AV_COL_ASH);
    }
    av_text_draw(AV_FACE_MONO, 12, 0, m->reset, inner_l,
                 dt_y_top_cap_center(AV_FACE_MONO, 12, m->y + 76), m->reset_col);
}

static void dt_draw_week(const av_ui_state_t *ui, const av_game_view_t *view)
{
    const dt_state_t state = dt_classify_view(view);
    const Color accent = dt_accent(ui);
    const dt_style_t st = dt_style_for(state, accent);
    const bool unpaired = (state == DT_UNPAIRED);
    const bool quiet = (state == DT_STALE || state == DT_OFFLINE);
    const bool zh = (ui->lang == AV_LANG_ZH);
    Color week_acc = dt_week_accent(view->week_left_pct, state, accent);

    /* Title row. */
    if (zh) {
        av_text_draw(AV_FACE_CJK, 28, 0, DT_ZH_WEEK_TITLE, DT_CARD_X,
                     dt_y_top_line_center(AV_FACE_CJK, 28, 125), AV_COL_BONE);
    } else {
        av_text_draw(AV_FACE_DISPLAY_BOLD, 36, 0, "THIS WEEK", DT_CARD_X,
                     dt_y_top_cap_top(AV_FACE_DISPLAY_BOLD, 36, 116), AV_COL_BONE);
    }

    dt_draw_week_hero(ui, view, state, &st, unpaired, quiet, week_acc);

    dt_week_mini_t five = { 0 };
    five.y = DT_WEEK_MINI_Y;
    five.tag = "5H";
    bool five_ok = !unpaired && view->hero_left_pct >= 0;
    five.disabled = !five_ok;
    five.show_pct = five_ok;
    if (five_ok) {
        five.left_pct = dt_clamp_int(view->hero_left_pct, 0, 100);
        five.accent = st.accent;
        five.digit = st.digit;
        if (quiet) {
            five.bar_fill = AV_COL_DIM_BONE;
        } else if (state == DT_WARN80 || state == DT_CRIT95 || state == DT_OVER) {
            five.bar_fill = st.accent;
        } else {
            five.bar_fill = AV_COL_BONE;
        }
    } else {
        five.accent = AV_COL_ASH;
        five.digit = AV_COL_ASH;
        five.bar_fill = AV_COL_ASH;
    }
    five.reset_col = (five.disabled || quiet) ? AV_COL_ASH : AV_COL_BONE;
    dt_week_build_5h_reset(view, five.disabled, five.reset, sizeof(five.reset));
    dt_draw_week_mini((float)DT_CARD_X, &five);

    dt_week_mini_t thirty = { 0 };
    thirty.y = DT_WEEK_MINI_Y;
    thirty.tag = "30D";
    bool thirty_ok = !unpaired && view->extra_left_pct >= 0 && ui->show_30d;
    thirty.disabled = !thirty_ok;
    thirty.show_pct = thirty_ok;
    if (thirty_ok) {
        thirty.left_pct = dt_clamp_int(view->extra_left_pct, 0, 100);
        thirty.accent = dt_week_accent(view->extra_left_pct, state, accent);
        thirty.digit = quiet ? AV_COL_DIM_BONE : AV_COL_BONE;
        thirty.bar_fill = quiet ? AV_COL_DIM_BONE : AV_COL_BONE;
    } else {
        thirty.accent = AV_COL_ASH;
        thirty.digit = AV_COL_ASH;
        thirty.bar_fill = AV_COL_ASH;
    }
    thirty.reset_col = (thirty.disabled || quiet) ? AV_COL_ASH : AV_COL_BONE;
    dt_week_build_30d_reset(view, thirty.disabled, !ui->show_30d,
                            thirty.reset, sizeof(thirty.reset));
    dt_draw_week_mini((float)(DT_CARD_X + DT_WEEK_MINI_W + DT_WEEK_MINI_GAP), &thirty);

    /* Source / freshness pill + OBS time (30D context already shown above). */
    dt_draw_source_row(ui, view, accent, -1, false);
}

/* ------------------------------------------------------------------------- */
/* Public entry point                                                        */
/* ------------------------------------------------------------------------- */
static void detail_draw_content(const av_ui_state_t *ui,
                                const av_game_view_t *view, uint32_t tick,
                                bool include_live_dot)
{
    av_ui_state_t fallback_ui = { 0 };
    if (!ui) {
        av_ui_state_init(&fallback_ui);
        ui = &fallback_ui;
    }
    if (!view) {
        view = &DT_EMPTY_VIEW;
    }

    dt_draw_top_bar_ex(ui, view, tick, include_live_dot);
    dt_draw_tabs(ui);

    switch (ui->tab) {
    case AV_TAB_LEDGER:
        dt_draw_ledger(ui, view);
        break;
    case AV_TAB_LOG:
        dt_draw_week(ui, view);
        break;
    case AV_TAB_PULSE:
    default:
        dt_draw_pulse(ui, view);
        break;
    }

    dt_draw_footer(ui);
}

void av_detail_draw_layer(const av_ui_state_t *ui, const av_game_view_t *view,
                          uint32_t tick)
{
    detail_draw_content(ui, view, tick, true);
}

void av_detail_draw_layer_base(const av_ui_state_t *ui,
                               const av_game_view_t *view, uint32_t tick)
{
    detail_draw_content(ui, view, tick, false);
}

void av_detail_draw_live_overlay(const av_ui_state_t *ui,
                                 const av_game_view_t *view, uint32_t tick)
{
    av_ui_state_t fallback_ui = { 0 };
    if (!ui) {
        av_ui_state_init(&fallback_ui);
        ui = &fallback_ui;
    }
    if (!view) {
        view = &DT_EMPTY_VIEW;
    }
    if (!(ui->live && !ui->stale)) {
        return;
    }
    dt_topbar_geom_t g;
    dt_top_bar_geom(ui, view, &g);
    dt_draw_top_bar_dot(ui, &g, tick);
}

void av_detail_draw(const av_ui_state_t *ui, const av_game_view_t *view, uint32_t tick)
{
    ClearBackground(AV_COL_VOID);
    av_detail_draw_layer(ui, view, tick);
}
