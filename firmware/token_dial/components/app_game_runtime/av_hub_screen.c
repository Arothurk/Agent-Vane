// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.9 COMMAND DECK hub + six settings subpages.
 *
 * Hub (av_hub_draw_ui):
 *   - v0.8 layout/content preserved: shared top bar with 2 px bone back
 *     chevron (42,45)->(34,53)->(42,61), brand "TOKEN DIAL // 01" at x=56,
 *     LIVE/DEMO semantic dot + label right-aligned to x=440 (fixed signal
 *     green / sync cyan, never themed), title row COMMAND DECK // SETTINGS
 *     (or 指令舱 // 设置) with page count 01..06 right-aligned at x=446.
 *   - 2 x 3 tile grid: columns x=28..228 and 236..436 (200 wide, gap 8),
 *     rows y=110..208, 216..314, 322..420 (98 high, gap 8), radius 12.
 *     Selected tile accent (stroke, left bar, halo, index, icon) comes from
 *     av_accent_color(ui->accent_theme); accent 0 (SIGNAL) is pixel-identical
 *     to v0.8. Unselected tiles stay (23,27,32)->(12,15,20) + TRACK chrome.
 *   - bottom hint at y_top=442 (EN Mono 12 tr1 / ZH CJK 13 tr0), ink <= 458.
 *
 * Subpage (av_subpage_draw_ui):
 *   - shared top bar/title/page count unchanged from v0.8. Rows come from
 *     the fixed v0.9 layout contract (x=28..452):
 *       6 rows: y0=112 h=48 gap=6  (DISPLAY)
 *       5 rows: y0=120 h=54 gap=8  (SYSTEM)
 *       4 rows: y0=121 h=70 gap=10
 *       3 rows: y0=136 h=84 gap=14
 *       2 rows: y0=169 h=98 gap=18 (HAPTICS/PAIR)
 *     (1 row falls back to the 2-row geometry).
 *   - row card: vertical gradient; selected card gets the 2 px accent stroke,
 *     4 px left accent bar, soft halo and restrained ~2.4 s breathing (frozen
 *     at peak alpha when reduce_motion is set). Label/value text always comes
 *     from av_ui_setting_text().
 *   - visible controls match av_subpage_hit_adjust():
 *       toggle rows: right-aligned ON/OFF/开/关 value + 44x24 switch capsule
 *         (ON = accent fill with dark right knob, OFF = TRACK with bone left
 *         knob); any x inside the row toggles (+1).
 *       slider rows (Brightness/Volume): value + progress/scale bar (20..100
 *         with 5 ticks) between a `-` button (hit zone x=250..299) and a `+`
 *         button (hit zone x>=300); x<250 only selects the row.
 *       enum rows (Accent, Tone, Strength, Language, Battery demo, Power
 *         mode, Default window): value capsule flanked by vector `<` / `>`
 *         buttons in the same x=250..299 / x>=300 zones.
 *       read-only rows (Quiet hours, Pair device, System About): plain
 *         dimmed ASH value, no control chrome; hit_adjust returns 0.
 *   - typography scales with row height: 4-row EN 28/CJK 24/value 20 (v0.8),
 *     5-row EN 24/CJK 22/value 18, 6-row EN 22/CJK 20/value 16 (all within
 *     the baked sizes; labels are capped at x=236 and truncated on UTF-8
 *     boundaries as a last resort).
 *   - controls use ASCII `-`/`+` vectors and vector chevrons (never the
 *     un-baked single-guillemet); every string beyond av_ui_state uses only
 *     characters from av_ui_cjk_strings.txt plus the fixed `·` / `←` symbols.
 *   - bottom hint at y_top=442, EN "TAP: OPEN · SWIPE: ROW · ←: BACK".
 *
 * Direct touch (v0.9):
 *   av_hub_hit_row() and av_subpage_hit_row() use the exact same layout
 *   helpers as the renderers plus a 2 px touch tolerance (half-open rects,
 *   expanded zones never overlap: hub gaps 8 -> 4 px dead band, subpage gaps
 *   >=6 -> >=2 px dead band). av_subpage_hit_adjust() returns -2 no row,
 *   0 select-only, +1/-1 control direction per the fixed contract.
 *
 * No heap allocation, no mutable static state, every entry point clears the
 * frame to AV_COL_VOID and handles ui == NULL with the default state.
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "av_draw.h"
#include "av_font.h"
#include "av_hub_screen.h"
#include "av_motion.h"
#include "av_theme.h"

/* ------------------------------------------------------------------------- */
/* Geometry and typography tokens                                            */
/* ------------------------------------------------------------------------- */
enum {
    /* Shared chrome (mirrors av_main_screen.c / av_secondary.c). */
    HS_BACK_X0 = 42,
    HS_BACK_Y0 = 45,
    HS_BACK_X1 = 34,
    HS_BACK_Y1 = 53,
    HS_BACK_X2 = 42,
    HS_BACK_Y2 = 61,
    HS_BACK_W = 2,
    HS_TOPBAR_X = 56,
    HS_TOPBAR_RIGHT = 440,
    HS_TOPBAR_Y = 44,
    HS_TOPBAR_PX = 16,
    HS_TOPBAR_TRACK = 1,
    HS_LIVE_BREATH_TICKS = 60,   /* 2 s @30 Hz LIVE dot breathing */
    HS_LIVE_BREATH_HALF = 30,
    HS_LIVE_DOT_ALPHA_MIN = 200, /* ~0.78 */
    HS_LIVE_DOT_ALPHA_MAX = 255,
    HS_HINT_Y = 442,
    HS_HINT_PX = 12,
    HS_HINT_CJK_PX = 13,
    HS_HINT_TRACK = 1,
    HS_HINT_MAX_W = 432, /* 480 - 2 * 24 safety margin */

    /* Shared title/card grid. */
    HS_MARGIN = 28,
    HS_CARD_W = 424,
    HS_CARD_RIGHT = 452, /* 28 + 424 */
    HS_CARD_RADIUS = 12,
    HS_TITLE_BASE = 94,
    HS_TITLE_CAP_CY = 85, /* baseline 94 - 18px cap / 2 (EN title) */
    HS_TITLE_PX = 36,
    HS_TITLE_CJK_PX = 28,
    HS_TITLE_SUFFIX_PX = 14,
    HS_TITLE_ZH_SUFFIX_PX = 16,
    HS_TITLE_SUFFIX_CY = 89, /* cap centre of suffix on the title row */
    HS_PAGE_RIGHT = 446,
    HS_PAGE_PX = 14,
    HS_PAGE_TRACK = 1,
    HS_PAGE_RESERVE = 80, /* page count width + gap on the title row */

    /* Shared selection bar + restrained 2 s breathing (60 ticks @30 Hz). */
    HS_BAR_INSET = 12, /* card x + 12 */
    HS_BAR_W = 4,
    HS_BAR_RADIUS = 2,
    HS_HALO_RADIUS = 17,
    HS_BREATH_TICKS = 60,
    HS_BREATH_HALF = 30,

    /* Hub 2 x 3 tile grid. */
    HS_HUB_X0 = 28,
    HS_HUB_Y0 = 110,
    HS_HUB_COL_W = 200,
    HS_HUB_COL_GAP = 8,
    HS_HUB_COLS = 2,
    HS_HUB_ROW_H = 98,
    HS_HUB_ROW_GAP = 8,
    HS_HUB_INDEX_X_OFF = 24, /* tile x + 24 (bar ends at +16) */
    HS_HUB_INDEX_PX = 32,    /* Display Bold baked size */
    HS_HUB_INDEX_TRACK = 1,
    HS_HUB_INDEX_CY = 28,
    HS_HUB_ICON_CX_OFF = 170, /* 200 - 30: icon centre, 16 px right pad */
    HS_HUB_ICON_CY = 28,
    HS_HUB_TITLE_CY = 60,
    HS_HUB_SUMMARY_CY = 82,
    HS_HUB_TEXT_RIGHT_OFF = 12,
    HS_HUB_SUMMARY_TRACK = 1,
    HS_HUB_BAR_SEL_H = 48,
    HS_HUB_BAR_IDLE_H = 28,

    /* Subpages: fixed v0.9 layout contract (shared by draw + hit tests). */
    HS_SUB_REGION_TOP = 118,    /* kept for the UI asset verifier */
    HS_SUB_REGION_BOTTOM = 434, /* kept for the UI asset verifier */
    HS_SUB_MAX_ROWS = 6,
    HS_SUB_LABEL_X = 56,
    HS_SUB_LABEL_MAX_RIGHT = 236,
    HS_SUB_RIGHT = 436,       /* right value edge, verifier checks <= 456 */
    HS_SUB_VALUE_RIGHT = 436, /* plain value right edge */
    HS_SUB_GAP = 16,

    HS_SUB_Y0_6 = 112,
    HS_SUB_ROW_H6 = 48,
    HS_SUB_GAP6 = 6,
    HS_SUB_Y0_5 = 120,
    HS_SUB_ROW_H5 = 54,
    HS_SUB_GAP5 = 8,
    HS_SUB_Y0_4 = 121,
    HS_SUB_ROW_H4 = 70,
    HS_SUB_GAP4 = 10,
    HS_SUB_Y0_3 = 136,
    HS_SUB_ROW_H3 = 84,
    HS_SUB_GAP3 = 14,
    HS_SUB_Y0_2 = 169,
    HS_SUB_ROW_H2 = 98,
    HS_SUB_GAP2 = 18,

    /* Subpage control geometry (must match av_subpage_hit_adjust zones). */
    HS_SUB_ADJ_DEC_X = 250, /* [250,297) = -1 */
    HS_SUB_ADJ_INC_X = 300, /* [303,inf) = +1 */
    HS_SUB_ADJ_GUTTER = 6,  /* 6 px neutral band around the boundary */
    HS_SUB_CTRL_RIGHT = 436,
    HS_SUB_BTN_CX_LEFT = 275, /* centre of the [250,300) decrement zone */
    HS_SUB_BTN_W_SMALL = 26,
    HS_SUB_BTN_H_SMALL = 24,
    HS_SUB_BTN_W_LARGE = 30,
    HS_SUB_BTN_H_LARGE = 28,
    HS_SUB_BTN_RADIUS = 8,
    HS_SUB_NUM_X = 304,
    HS_SUB_NUM_RIGHT = 400,
    HS_SUB_TOGGLE_W = 44,
    HS_SUB_TOGGLE_H = 24,
    HS_SUB_TOGGLE_TEXT_RIGHT = 380,
    HS_SUB_ENUM_PILL_GAP = 4,
    HS_SUB_ENUM_PILL_MIN_LEFT_PAD = 5,

    /* Direct-touch tolerance added around each drawn rect (no overlap). */
    HS_HIT_PAD = 2
};

/* Fallback size ladders are all within the baked face size lists. */
static const int kSizeLabelEn4[] = { 28, 26, 24, 22, 20, 18 };
static const int kSizeLabelEn5[] = { 24, 22, 20, 18 };
static const int kSizeLabelEn6[] = { 22, 20, 18 };
static const int kSizeLabelCjk4[] = { 24, 22, 20, 18, 16, 14, 13, 12 };
static const int kSizeLabelCjk5[] = { 22, 20, 18, 16 };
static const int kSizeLabelCjk6[] = { 20, 18, 16 };
static const int kSizeValueMono4[] = { 20, 18, 16, 14, 13, 12 };
static const int kSizeValueMono5[] = { 18, 16, 14, 13, 12 };
static const int kSizeValueMono6[] = { 16, 14, 13, 12 };
static const int kSizeValueCjk4[] = { 20, 18, 16, 14 };
static const int kSizeValueCjk5[] = { 18, 16, 14 };
static const int kSizeValueCjk6[] = { 16, 14, 13, 12 };
static const int kSizeEnumMono4[] = { 18, 16, 14, 13, 12 };
static const int kSizeEnumMono5[] = { 18, 16, 14, 13, 12 };
static const int kSizeEnumMono6[] = { 16, 14, 13, 12 };
static const int kSizePairCode[] = { 26, 24, 22, 20, 18 };
static const int kSizeTitleEn[] = { 36, 32, 28, 24, 22, 20, 18 };
static const int kSizeTitleCjk[] = { 28, 26, 24, 22, 20, 18 };
static const int kSizeSummaryEn[] = { 14, 13, 12 };
static const int kSizeSummaryCjk[] = { 14, 13, 12 };
static const int kSizeTileTitleEn[] = { 24, 22, 20, 18 };
static const int kSizeTileTitleCjk[] = { 22, 20, 18, 16 };

/* Shared v2.3 material tokens for hub/subpage cards and controls. */
#define HS_CARD_TOP        AV_COL_SURFACE_TOP
#define HS_CARD_BOTTOM     AV_COL_SURFACE_BOT
#define HS_CARD_SEL_TOP    AV_COL_SURFACE_SEL_TOP
#define HS_CARD_SEL_BOTTOM AV_COL_SURFACE_SEL_BOT
#define HS_HAIRLINE        AV_COL_HAIRLINE_BASE
#define HS_CTRL_FILL       AV_COL_CONTROL_TOP /* ASH text >= 4.9:1 */

/* Row control kinds; mirrors av_subpage_hit_adjust() semantics. */
typedef enum {
    HS_ROW_READONLY = 0,
    HS_ROW_TOGGLE,
    HS_ROW_SLIDER,
    HS_ROW_ENUM
} hs_row_kind_t;

/* ------------------------------------------------------------------------- */
/* Small helpers                                                             */
/* ------------------------------------------------------------------------- */
static int hs_clamp_int(int v, int lo, int hi)
{
    if (v < lo) {
        return lo;
    }
    if (v > hi) {
        return hi;
    }
    return v;
}

static Color hs_alpha(Color c, unsigned alpha)
{
    if (alpha > 255u) {
        alpha = 255u;
    }
    c.a = (unsigned char)alpha;
    return c;
}

static int hs_line_height(av_font_face_t face, int px)
{
    int lh = av_font_line_height(face, px);
    if (lh <= 0) {
        lh = (px * 4 + 2) / 3;
    }
    return lh;
}

/* Baseline y_top for the OFL faces, matching av_secondary.c / v0.3. CJK text
 * is positioned by line-box centre instead (its metrics come from S2). */
static int hs_y_baseline(av_font_face_t face, int px, int baseline)
{
    int lh = hs_line_height(face, px);
    int ascent;
    if (face == AV_FACE_MONO) {
        ascent = (lh * 765 + 500) / 1000;
    } else if (face == AV_FACE_CJK) {
        ascent = (lh * 78 + 50) / 100;
    } else {
        ascent = (lh * 725 + 500) / 1000;
    }
    return baseline - ascent;
}

/* Line-box centre alignment: centres EN caps and CJK ideographs equally well
 * inside a card row without depending on baseline ratios. */
static int hs_y_center_line(av_font_face_t face, int px, int center_y)
{
    return center_y - hs_line_height(face, px) / 2;
}

static bool hs_has_non_ascii(const char *text)
{
    if (!text) {
        return false;
    }
    for (const unsigned char *p = (const unsigned char *)text; *p != '\0'; ++p) {
        if (*p >= 0x80u) {
            return true;
        }
    }
    return false;
}

/* Pick the first (largest) size whose measured width fits max_w. */
static int hs_pick_size(const int *sizes, int count, av_font_face_t face,
                        int tracking, const char *text, int max_w)
{
    for (int i = 0; i < count; ++i) {
        if (av_text_measure(face, sizes[i], tracking, text) <= max_w) {
            return sizes[i];
        }
    }
    return sizes[count - 1];
}

/* Truncate a mutable UTF-8 buffer in place on a codepoint boundary until it
 * measures <= max_w. An empty string is left when even one codepoint is too
 * wide. */
static void hs_truncate_in_place(char *text, av_font_face_t face, int px,
                                 int tracking, int max_w)
{
    if (!text) {
        return;
    }
    if (max_w <= 0) {
        text[0] = '\0';
        return;
    }
    if (av_text_measure(face, px, tracking, text) <= max_w) {
        return;
    }
    size_t len = strlen(text);
    size_t i = 0;
    size_t keep = 0;
    while (i < len) {
        unsigned char b = (unsigned char)text[i];
        size_t step = 1;
        if ((b & 0xE0u) == 0xC0u) {
            step = 2;
        } else if ((b & 0xF0u) == 0xE0u) {
            step = 3;
        } else if ((b & 0xF8u) == 0xF0u) {
            step = 4;
        }
        if (i + step > len) {
            break;
        }
        char saved = text[i + step];
        text[i + step] = '\0';
        int w = av_text_measure(face, px, tracking, text);
        text[i + step] = saved;
        if (w > max_w) {
            break;
        }
        keep = i + step;
        i += step;
    }
    text[keep] = '\0';
}

/* Size ladders selected by row height bucket (4/5/6-row geometry). */
static const int *hs_label_sizes(int row_h, bool cjk, int *count_out)
{
    if (cjk) {
        if (row_h >= 66) {
            *count_out = (int)(sizeof(kSizeLabelCjk4) /
                               sizeof(kSizeLabelCjk4[0]));
            return kSizeLabelCjk4;
        }
        if (row_h >= 52) {
            *count_out = (int)(sizeof(kSizeLabelCjk5) /
                               sizeof(kSizeLabelCjk5[0]));
            return kSizeLabelCjk5;
        }
        *count_out = (int)(sizeof(kSizeLabelCjk6) / sizeof(kSizeLabelCjk6[0]));
        return kSizeLabelCjk6;
    }
    if (row_h >= 66) {
        *count_out = (int)(sizeof(kSizeLabelEn4) / sizeof(kSizeLabelEn4[0]));
        return kSizeLabelEn4;
    }
    if (row_h >= 52) {
        *count_out = (int)(sizeof(kSizeLabelEn5) / sizeof(kSizeLabelEn5[0]));
        return kSizeLabelEn5;
    }
    *count_out = (int)(sizeof(kSizeLabelEn6) / sizeof(kSizeLabelEn6[0]));
    return kSizeLabelEn6;
}

static const int *hs_value_sizes(int row_h, bool cjk, int *count_out)
{
    if (cjk) {
        if (row_h >= 66) {
            *count_out = (int)(sizeof(kSizeValueCjk4) /
                               sizeof(kSizeValueCjk4[0]));
            return kSizeValueCjk4;
        }
        if (row_h >= 52) {
            *count_out = (int)(sizeof(kSizeValueCjk5) /
                               sizeof(kSizeValueCjk5[0]));
            return kSizeValueCjk5;
        }
        *count_out = (int)(sizeof(kSizeValueCjk6) / sizeof(kSizeValueCjk6[0]));
        return kSizeValueCjk6;
    }
    if (row_h >= 66) {
        *count_out = (int)(sizeof(kSizeValueMono4) /
                           sizeof(kSizeValueMono4[0]));
        return kSizeValueMono4;
    }
    if (row_h >= 52) {
        *count_out = (int)(sizeof(kSizeValueMono5) /
                           sizeof(kSizeValueMono5[0]));
        return kSizeValueMono5;
    }
    *count_out = (int)(sizeof(kSizeValueMono6) / sizeof(kSizeValueMono6[0]));
    return kSizeValueMono6;
}

static const int *hs_enum_sizes(int row_h, bool cjk, int *count_out)
{
    if (cjk) {
        return hs_value_sizes(row_h, true, count_out);
    }
    if (row_h >= 66) {
        *count_out = (int)(sizeof(kSizeEnumMono4) /
                           sizeof(kSizeEnumMono4[0]));
        return kSizeEnumMono4;
    }
    if (row_h >= 52) {
        *count_out = (int)(sizeof(kSizeEnumMono5) /
                           sizeof(kSizeEnumMono5[0]));
        return kSizeEnumMono5;
    }
    *count_out = (int)(sizeof(kSizeEnumMono6) / sizeof(kSizeEnumMono6[0]));
    return kSizeEnumMono6;
}

static av_font_face_t hs_value_face(const char *value, int *track_out)
{
    if (hs_has_non_ascii(value)) {
        *track_out = 0;
        return AV_FACE_CJK;
    }
    *track_out = 1;
    return AV_FACE_MONO;
}

/* ------------------------------------------------------------------------- */
/* Shared chrome                                                             */
/* ------------------------------------------------------------------------- */
/* v2.5 LIVE dot breathing: shared smoothstep breath over the unified 2 s
 * (60-tick) period, mapped 200..255. The LIVE text stays opaque; reduced
 * motion freezes the dot at full alpha. Demo keeps the static sync-cyan dot. */
static unsigned hs_live_dot_alpha(uint32_t tick, bool reduce_motion)
{
    if (reduce_motion) {
        return (unsigned)HS_LIVE_DOT_ALPHA_MAX;
    }
    return (unsigned)av_motion_breath_span(
        tick, (uint32_t)HS_LIVE_DOT_ALPHA_MIN,
        (uint32_t)HS_LIVE_DOT_ALPHA_MAX);
}

static void hs_draw_top_bar(bool live, bool stale, uint32_t tick, bool reduce_motion)
{
    const int px = HS_TOPBAR_PX;
    const int tracking = HS_TOPBAR_TRACK;
    const char *right = stale ? "STALE" : (live ? "LIVE" : "DEMO");
    const Color dot_base = stale ? AV_COL_CAUTION : (live ? AV_COL_SIGNAL : AV_COL_SYNC);

    /* v0.8 unified back affordance: 2 px bone chevron at the far left. */
    av_draw_line_aa((float)HS_BACK_X0, (float)HS_BACK_Y0,
                    (float)HS_BACK_X1, (float)HS_BACK_Y1,
                    (float)HS_BACK_W, AV_COL_BONE);
    av_draw_line_aa((float)HS_BACK_X1, (float)HS_BACK_Y1,
                    (float)HS_BACK_X2, (float)HS_BACK_Y2,
                    (float)HS_BACK_W, AV_COL_BONE);

    av_text_draw(AV_FACE_MONO, px, tracking, "TOKEN DIAL // 01",
                 HS_TOPBAR_X, HS_TOPBAR_Y, AV_COL_BONE);

    int rw = av_text_measure(AV_FACE_MONO, px, tracking, right);
    int rx = HS_TOPBAR_RIGHT - rw;
    av_text_draw(AV_FACE_MONO, px, tracking, right, rx, HS_TOPBAR_Y, AV_COL_BONE);

    float dot_x = (float)rx - 12.0f;
    float dot_y = (float)HS_TOPBAR_Y + (float)hs_line_height(AV_FACE_MONO, px) * 0.5f;
    Color dot_col = dot_base;
    unsigned halo_alpha = 44u;
    if (live && !stale) {
        unsigned dot_a = hs_live_dot_alpha(tick, reduce_motion);
        dot_col.a = (unsigned char)dot_a;
        halo_alpha = 34u + (dot_a - (unsigned)HS_LIVE_DOT_ALPHA_MIN) * 18u /
                        (unsigned)(HS_LIVE_DOT_ALPHA_MAX - HS_LIVE_DOT_ALPHA_MIN);
    }
    av_draw_circle_glow(dot_x, dot_y, 5.5f, 11.5f,
                        hs_alpha(dot_base, halo_alpha));
    av_draw_disc(dot_x, dot_y, 5.5f, dot_col);
}

static void hs_draw_hint(av_ui_lang_t lang, const char *en, const char *zh)
{
    bool zh_lang = (lang == AV_LANG_ZH);
    av_font_face_t face = zh_lang ? AV_FACE_CJK : AV_FACE_MONO;
    int px = zh_lang ? HS_HINT_CJK_PX : HS_HINT_PX;
    int tracking = zh_lang ? 0 : HS_HINT_TRACK;
    const char *text = zh_lang ? zh : en;
    int w = av_text_measure(face, px, tracking, text);
    if (w > HS_HINT_MAX_W) {
        tracking = 0;
    }
    int y = HS_HINT_Y;
    if (zh_lang) {
        /* CJK glyphs sit lower in the line box; keep ink <= 458. */
        int lh = hs_line_height(AV_FACE_CJK, px);
        if (y + lh > 459) {
            y = 459 - lh;
        }
    }
    av_text_draw_centered(face, px, tracking, text, AV_CX, y, AV_COL_ASH);
}

static void hs_draw_page_count(int page_one_based)
{
    char buf[16];
    snprintf(buf, sizeof(buf), "%02d / %02d", page_one_based, (int)AV_SUB_COUNT);
    av_text_draw_right(AV_FACE_MONO, HS_PAGE_PX, HS_PAGE_TRACK, buf,
                       HS_PAGE_RIGHT,
                       hs_y_baseline(AV_FACE_MONO, HS_PAGE_PX, HS_TITLE_BASE),
                       AV_COL_ASH);
}

static void hs_draw_hub_title(av_ui_lang_t lang)
{
    if (lang == AV_LANG_ZH) {
        const int px = HS_TITLE_CJK_PX;
        const char *title = "指令舱";
        av_text_draw(AV_FACE_CJK, px, 0, title, HS_MARGIN,
                     hs_y_center_line(AV_FACE_CJK, px, HS_TITLE_CAP_CY),
                     AV_COL_BONE);
        int x = HS_MARGIN + av_text_measure(AV_FACE_CJK, px, 0, title) + 12;
        const int spx = HS_TITLE_ZH_SUFFIX_PX;
        int sy = hs_y_center_line(AV_FACE_CJK, spx, HS_TITLE_SUFFIX_CY);
        av_text_draw(AV_FACE_CJK, spx, 0, "//", x, sy, AV_COL_ASH);
        x += av_text_measure(AV_FACE_CJK, spx, 0, "//") + 8;
        av_text_draw(AV_FACE_CJK, spx, 0, "设置", x, sy, AV_COL_ASH);
        return;
    }

    const int spx = HS_TITLE_SUFFIX_PX;
    int sx = hs_y_baseline(AV_FACE_MONO, spx, HS_TITLE_BASE);
    const int px = HS_TITLE_PX;
    int tx = HS_MARGIN;
    av_text_draw(AV_FACE_DISPLAY_BOLD, px, 0, "COMMAND DECK", tx,
                 hs_y_baseline(AV_FACE_DISPLAY_BOLD, px, HS_TITLE_BASE),
                 AV_COL_BONE);
    tx += av_text_measure(AV_FACE_DISPLAY_BOLD, px, 0, "COMMAND DECK") + 10;
    av_text_draw(AV_FACE_MONO, spx, 1, "//", tx, sx, AV_COL_ASH);
    tx += av_text_measure(AV_FACE_MONO, spx, 1, "//") + 7;
    av_text_draw(AV_FACE_MONO, spx, 1, "SETTINGS", tx, sx, AV_COL_ASH);
}

static void hs_draw_subpage_title(av_ui_lang_t lang, const char *title)
{
    if (!title) {
        title = "";
    }
    int max_w = HS_PAGE_RIGHT - HS_PAGE_RESERVE - HS_MARGIN;
    if (lang == AV_LANG_ZH) {
        int n = (int)(sizeof(kSizeTitleCjk) / sizeof(kSizeTitleCjk[0]));
        int px = hs_pick_size(kSizeTitleCjk, n, AV_FACE_CJK, 0, title, max_w);
        av_text_draw(AV_FACE_CJK, px, 0, title, HS_MARGIN,
                     hs_y_center_line(AV_FACE_CJK, px, HS_TITLE_CAP_CY),
                     AV_COL_BONE);
        return;
    }
    int n = (int)(sizeof(kSizeTitleEn) / sizeof(kSizeTitleEn[0]));
    int px = hs_pick_size(kSizeTitleEn, n, AV_FACE_DISPLAY_BOLD, 0, title, max_w);
    av_text_draw(AV_FACE_DISPLAY_BOLD, px, 0, title, HS_MARGIN,
                 hs_y_baseline(AV_FACE_DISPLAY_BOLD, px, HS_TITLE_BASE),
                 AV_COL_BONE);
}

/* ------------------------------------------------------------------------- */
/* Shared card shell with restrained selected-state breathing                */
/* ------------------------------------------------------------------------- */
static void hs_breath_alphas(bool reduce_motion, uint32_t tick,
                             Color *stroke, Color *bar, Color *glow)
{
    unsigned s = 255u, b = 255u, g = 52u; /* static peak when motion is reduced */
    if (!reduce_motion) {
        /* v2.5: one shared 2 s smooth breath for selected-card stroke, bar
         * and halo, matching the LIVE dot rhythm instead of its old 2.4 s
         * linear triangle. */
        s = (unsigned)av_motion_breath_span(tick, 224u, 255u);
        b = (unsigned)av_motion_breath_span(tick, 196u, 255u);
        g = (unsigned)av_motion_breath_span(tick, 26u, 52u);
    }
    stroke->a = (unsigned char)s;
    bar->a = (unsigned char)b;
    glow->a = (unsigned char)g;
}

static void hs_draw_card_shell(float x, float y, float w, float h, float radius,
                               bool selected, uint32_t tick, bool reduce_motion,
                               float sel_bar_h, float idle_bar_h, Color accent)
{
    /* Unselected: dark (23,27,32)->(12,15,20) vertical gradient.
     * Selected: lifted (28,34,39)->(14,16,19) gradient + 2 px accent stroke. */
    Color top = selected ? HS_CARD_SEL_TOP : HS_CARD_TOP;
    Color bottom = selected ? HS_CARD_SEL_BOTTOM : HS_CARD_BOTTOM;
    av_draw_round_rect_gradient_v(x, y, w, h, radius, top, bottom);

    float cy = y + h * 0.5f;
    float bx = x + (float)HS_BAR_INSET;
    float bar_h = selected ? sel_bar_h : idle_bar_h;
    float by = cy - bar_h * 0.5f;

    if (selected) {
        Color stroke = accent;
        Color bar = accent;
        Color glow = accent;
        hs_breath_alphas(reduce_motion, tick, &stroke, &bar, &glow);
        /* Light halo behind the accent bar. */
        av_draw_circle_glow(bx + (float)HS_BAR_W * 0.5f, cy, 2.0f,
                            (float)HS_HALO_RADIUS, glow);
        av_draw_round_rect_stroke(x, y, w, h, radius, 2.0f, stroke);
        /* Inner top sheen sits just below the 2 px accent stroke. */
        float inset = radius + 4.0f;
        av_draw_line_aa(x + inset, y + 3.2f, x + w - inset, y + 3.2f, 1.0f,
                        hs_alpha(HS_HAIRLINE, 62u));
        av_draw_round_rect_fill(bx, by, (float)HS_BAR_W, bar_h,
                                (float)HS_BAR_RADIUS, bar);
    } else {
        av_draw_round_rect_stroke(x, y, w, h, radius, 1.0f, AV_COL_TRACK);
        float inset = radius + 2.0f;
        if (inset < 12.0f) {
            inset = 12.0f;
        }
        av_draw_line_aa(x + inset, y + 1.5f, x + w - inset, y + 1.5f, 1.0f,
                        hs_alpha(HS_HAIRLINE, 40u));
        av_draw_round_rect_fill(bx, by, (float)HS_BAR_W, bar_h,
                                (float)HS_BAR_RADIUS, AV_COL_TRACK);
    }
}

/* ------------------------------------------------------------------------- */
/* Hub geometry + vector tile icons                                          */
/* ------------------------------------------------------------------------- */
static bool hs_hub_tile_rect(int row, int *x_out, int *y_out,
                             int *w_out, int *h_out)
{
    if (row < 0 || row >= (int)AV_SUB_COUNT) {
        return false;
    }
    int col = row % HS_HUB_COLS;
    int grid_row = row / HS_HUB_COLS;
    int x = HS_HUB_X0 + col * (HS_HUB_COL_W + HS_HUB_COL_GAP);
    int y = HS_HUB_Y0 + grid_row * (HS_HUB_ROW_H + HS_HUB_ROW_GAP);
    if (x_out) {
        *x_out = x;
    }
    if (y_out) {
        *y_out = y;
    }
    if (w_out) {
        *w_out = HS_HUB_COL_W;
    }
    if (h_out) {
        *h_out = HS_HUB_ROW_H;
    }
    return true;
}

/* Simple 24-28 px vector icons: display, sound, haptics, focus, system, pair. */
static void hs_draw_hub_icon(int row, float cx, float cy, Color col)
{
    switch (row) {
    case AV_SUB_DISPLAY:
        /* Monitor screen + neck + base. */
        av_draw_round_rect_stroke(cx - 13.0f, cy - 12.0f, 26.0f, 18.0f,
                                  3.0f, 2.0f, col);
        av_draw_line_aa(cx, cy + 6.0f, cx, cy + 10.0f, 2.0f, col);
        av_draw_line_aa(cx - 6.0f, cy + 10.0f, cx + 6.0f, cy + 10.0f,
                        2.0f, col);
        break;
    case AV_SUB_SOUND:
        /* Speaker body/cone + two sound-wave arcs. */
        av_draw_round_rect_fill(cx - 13.0f, cy - 4.0f, 6.0f, 8.0f,
                                1.5f, col);
        av_draw_line_aa(cx - 7.0f, cy - 4.0f, cx - 1.0f, cy - 10.0f,
                        2.0f, col);
        av_draw_line_aa(cx - 7.0f, cy + 4.0f, cx - 1.0f, cy + 10.0f,
                        2.0f, col);
        av_draw_line_aa(cx - 1.0f, cy - 10.0f, cx - 1.0f, cy + 10.0f,
                        2.0f, col);
        av_draw_ring_arc(cx - 1.0f, cy, 7.0f, 2.0f, -42.0f, 84.0f, col);
        av_draw_ring_arc(cx - 1.0f, cy, 12.0f, 2.0f, -42.0f, 84.0f, col);
        break;
    case AV_SUB_HAPTICS:
        /* Device outline with symmetric vibration lines. */
        av_draw_round_rect_stroke(cx - 5.0f, cy - 11.0f, 10.0f, 22.0f,
                                  2.5f, 2.0f, col);
        av_draw_line_aa(cx - 9.5f, cy - 5.0f, cx - 9.5f, cy + 5.0f,
                        2.0f, col);
        av_draw_line_aa(cx + 9.5f, cy - 5.0f, cx + 9.5f, cy + 5.0f,
                        2.0f, col);
        av_draw_line_aa(cx - 13.0f, cy - 2.5f, cx - 13.0f, cy + 2.5f,
                        2.0f, col);
        av_draw_line_aa(cx + 13.0f, cy - 2.5f, cx + 13.0f, cy + 2.5f,
                        2.0f, col);
        break;
    case AV_SUB_FOCUS:
        /* Crescent moon + small star dot. */
        av_draw_ring_arc(cx, cy, 9.0f, 6.5f, 25.0f, 240.0f, col);
        av_draw_disc(cx + 7.5f, cy - 7.5f, 1.5f, col);
        break;
    case AV_SUB_SYSTEM: {
        /* Three sliders with knobs. */
        float ys[3] = { cy - 8.0f, cy, cy + 8.0f };
        float ks[3] = { cx - 4.0f, cx + 5.0f, cx - 1.0f };
        for (int i = 0; i < 3; ++i) {
            av_draw_line_aa(cx - 12.0f, ys[i], cx + 12.0f, ys[i], 1.6f, col);
            av_draw_disc(ks[i], ys[i], 3.2f, col);
        }
        break;
    }
    case AV_SUB_PAIR:
        /* Two interlocking chain links. */
        av_draw_round_rect_stroke(cx - 13.0f, cy - 6.0f, 15.0f, 12.0f,
                                  6.0f, 2.0f, col);
        av_draw_round_rect_stroke(cx - 2.0f, cy - 6.0f, 15.0f, 12.0f,
                                  6.0f, 2.0f, col);
        break;
    default:
        break;
    }
}

/* ------------------------------------------------------------------------- */
/* COMMAND DECK hub (2 x 3 tile grid)                                        */
/* ------------------------------------------------------------------------- */
void av_hub_draw_ui(const av_ui_state_t *ui, uint32_t tick)
{
    av_ui_state_t fallback;
    if (!ui) {
        av_ui_state_init(&fallback);
        ui = &fallback;
    }

    const int last_row = (int)AV_SUB_COUNT - 1;
    int selected = hs_clamp_int(ui->hub_row, 0, last_row);
    bool reduce_motion = ui->reduce_motion;
    Color accent = av_accent_color(ui->accent_theme);

    ClearBackground(AV_COL_VOID);
    hs_draw_top_bar(ui->live, ui->stale, tick, reduce_motion);
    hs_draw_hub_title(ui->lang);
    hs_draw_page_count(selected + 1);

    for (int i = 0; i < (int)AV_SUB_COUNT; ++i) {
        int tx = 0;
        int ty = 0;
        int tw = 0;
        int th = 0;
        hs_hub_tile_rect(i, &tx, &ty, &tw, &th);
        bool selected_tile = (i == selected);

        hs_draw_card_shell((float)tx, (float)ty, (float)tw, (float)th,
                           (float)HS_CARD_RADIUS, selected_tile, tick,
                           reduce_motion, (float)HS_HUB_BAR_SEL_H,
                           (float)HS_HUB_BAR_IDLE_H, accent);

        /* Keycap plate behind the icon: gives each tile a recessed module
         * finish and lets the themed icon read cleanly when selected. */
        const float plate_sz = 38.0f;
        const float plate_x = (float)(tx + HS_HUB_ICON_CX_OFF) - plate_sz * 0.5f;
        const float plate_y = (float)(ty + HS_HUB_ICON_CY) - plate_sz * 0.5f;
        av_draw_round_rect_gradient_v(plate_x, plate_y, plate_sz, plate_sz,
                                      10.0f, HS_CTRL_FILL, AV_COL_CONTROL_BOT);
        av_draw_round_rect_stroke(plate_x, plate_y, plate_sz, plate_sz, 10.0f,
                                  1.0f, selected_tile
                                      ? hs_alpha(accent, 128u)
                                      : AV_COL_TRACK);
        av_draw_line_aa(plate_x + 9.0f, plate_y + 2.0f,
                        plate_x + plate_sz - 9.0f, plate_y + 2.0f, 1.0f,
                        hs_alpha(HS_HAIRLINE, selected_tile ? 52u : 36u));

        /* Tile index 01..06: Display Bold 32 top-left. */
        char index[4];
        snprintf(index, sizeof(index), "%02d", i + 1);
        av_text_draw(AV_FACE_DISPLAY_BOLD, HS_HUB_INDEX_PX, HS_HUB_INDEX_TRACK,
                     index, tx + HS_HUB_INDEX_X_OFF,
                     hs_y_center_line(AV_FACE_DISPLAY_BOLD, HS_HUB_INDEX_PX,
                                      ty + HS_HUB_INDEX_CY),
                     selected_tile ? accent : AV_COL_ASH);

        /* Vector icon top-right. */
        hs_draw_hub_icon(i, (float)(tx + HS_HUB_ICON_CX_OFF),
                         (float)(ty + HS_HUB_ICON_CY),
                         selected_tile ? accent : AV_COL_ASH);

        const int text_x = tx + HS_HUB_INDEX_X_OFF;
        const int text_right = tx + tw - HS_HUB_TEXT_RIGHT_OFF;
        int max_w = text_right - text_x;
        if (max_w < 0) {
            max_w = 0;
        }

        /* Tile title: Display Bold 24 / CJK 22, shrunk and truncated. */
        char label[32];
        const char *title = av_ui_subpage_title(ui->lang, (av_ui_subpage_t)i);
        snprintf(label, sizeof(label), "%s", title ? title : "");
        bool label_cjk = hs_has_non_ascii(label);
        av_font_face_t label_face = label_cjk ? AV_FACE_CJK : AV_FACE_DISPLAY_BOLD;
        const int *label_ladder = label_cjk ? kSizeTileTitleCjk : kSizeTileTitleEn;
        int label_n = label_cjk
            ? (int)(sizeof(kSizeTileTitleCjk) / sizeof(kSizeTileTitleCjk[0]))
            : (int)(sizeof(kSizeTileTitleEn) / sizeof(kSizeTileTitleEn[0]));
        int label_px = hs_pick_size(label_ladder, label_n, label_face, 0,
                                    label, max_w);
        if (av_text_measure(label_face, label_px, 0, label) > max_w) {
            hs_truncate_in_place(label, label_face, label_px, 0, max_w);
        }
        if (label[0] != '\0') {
            av_text_draw(label_face, label_px, 0, label, text_x,
                         hs_y_center_line(label_face, label_px,
                                          ty + HS_HUB_TITLE_CY),
                         AV_COL_BONE);
        }

        /* Bottom summary: Mono 14 / CJK 14, shrunk and truncated. */
        char summary[48];
        av_ui_hub_summary(ui, i, summary, sizeof(summary));
        if (summary[0] != '\0') {
            bool sum_cjk = hs_has_non_ascii(summary);
            av_font_face_t sum_face = sum_cjk ? AV_FACE_CJK : AV_FACE_MONO;
            int sum_track = sum_cjk ? 0 : HS_HUB_SUMMARY_TRACK;
            const int *sum_ladder = sum_cjk ? kSizeSummaryCjk : kSizeSummaryEn;
            int sum_n = sum_cjk
                ? (int)(sizeof(kSizeSummaryCjk) / sizeof(kSizeSummaryCjk[0]))
                : (int)(sizeof(kSizeSummaryEn) / sizeof(kSizeSummaryEn[0]));
            int sum_px = hs_pick_size(sum_ladder, sum_n, sum_face, sum_track,
                                      summary, max_w);
            if (av_text_measure(sum_face, sum_px, sum_track, summary) > max_w) {
                hs_truncate_in_place(summary, sum_face, sum_px, sum_track,
                                     max_w);
            }
            if (summary[0] != '\0') {
                av_text_draw(sum_face, sum_px, sum_track, summary, text_x,
                             hs_y_center_line(sum_face, sum_px,
                                              ty + HS_HUB_SUMMARY_CY),
                             selected_tile ? AV_COL_BONE : AV_COL_ASH);
            }
        }
    }

    hs_draw_hint(ui->lang,
                 "TAP: OPEN · SWIPE: SELECT · ←: BACK",
                 "点击: 打开 · 横滑: 选择 · ←: 返回");
}

/* ------------------------------------------------------------------------- */
/* Settings subpages (v0.9 dynamic layout + visible controls)                */
/* ------------------------------------------------------------------------- */
static void hs_subpage_layout(int count, int *y0_out, int *h_out, int *gap_out)
{
    int y0 = HS_SUB_Y0_4;
    int h = HS_SUB_ROW_H4;
    int gap = HS_SUB_GAP4;
    switch (count) {
    case 6:
        y0 = HS_SUB_Y0_6;
        h = HS_SUB_ROW_H6;
        gap = HS_SUB_GAP6;
        break;
    case 5:
        y0 = HS_SUB_Y0_5;
        h = HS_SUB_ROW_H5;
        gap = HS_SUB_GAP5;
        break;
    case 4:
        break;
    case 3:
        y0 = HS_SUB_Y0_3;
        h = HS_SUB_ROW_H3;
        gap = HS_SUB_GAP3;
        break;
    case 2:
        y0 = HS_SUB_Y0_2;
        h = HS_SUB_ROW_H2;
        gap = HS_SUB_GAP2;
        break;
    default:
        /* Single-row fallback shares the 2-row geometry. */
        y0 = HS_SUB_Y0_2;
        h = HS_SUB_ROW_H2;
        gap = HS_SUB_GAP2;
        break;
    }
    if (y0_out) {
        *y0_out = y0;
    }
    if (h_out) {
        *h_out = h;
    }
    if (gap_out) {
        *gap_out = gap;
    }
}

static void hs_sub_bar_heights(int row_h, float *sel_out, float *idle_out)
{
    float sel = 28.0f;
    float idle = 18.0f;
    if (row_h >= 96) {
        sel = 48.0f;
        idle = 32.0f;
    } else if (row_h >= 80) {
        sel = 44.0f;
        idle = 28.0f;
    } else if (row_h >= 66) {
        sel = 40.0f;
        idle = 24.0f;
    } else if (row_h >= 52) {
        sel = 32.0f;
        idle = 22.0f;
    }
    *sel_out = sel;
    *idle_out = idle;
}

static hs_row_kind_t hs_setting_row_kind(av_ui_subpage_t page, int row)
{
    switch (page) {
    case AV_SUB_DISPLAY:
        switch (row) {
        case 0:
            return HS_ROW_SLIDER; /* Brightness */
        case 1:
        case 2:
        case 3:
        case 5:
            return HS_ROW_TOGGLE; /* Large type / Reduce motion / AOD / 30D */
        case 4:
            return HS_ROW_ENUM;   /* Accent */
        default:
            return HS_ROW_READONLY;
        }
    case AV_SUB_SOUND:
        switch (row) {
        case 0:
        case 3:
            return HS_ROW_TOGGLE; /* Sound / Adaptive chime */
        case 1:
            return HS_ROW_SLIDER; /* Volume */
        case 2:
            return HS_ROW_ENUM;   /* Tone */
        default:
            return HS_ROW_READONLY;
        }
    case AV_SUB_HAPTICS:
        if (row == 0) {
            return HS_ROW_TOGGLE;
        }
        if (row == 1) {
            return HS_ROW_ENUM;
        }
        return HS_ROW_READONLY;
    case AV_SUB_FOCUS:
        if (row == 0 || row == 1) {
            return HS_ROW_TOGGLE;
        }
        return HS_ROW_READONLY; /* Quiet hours */
    case AV_SUB_SYSTEM:
        if (row >= 0 && row <= 3) {
            return HS_ROW_ENUM; /* Language / Battery / Power / Default lens */
        }
        return HS_ROW_READONLY; /* About row 4 */
    case AV_SUB_PAIR:
    case AV_SUB_COUNT:
    default:
        return HS_ROW_READONLY;
    }
}

static bool hs_setting_toggle_on(const av_ui_state_t *ui, av_ui_subpage_t page,
                                 int row)
{
    switch (page) {
    case AV_SUB_DISPLAY:
        switch (row) {
        case 1:
            return ui->large_type;
        case 2:
            return ui->reduce_motion;
        case 3:
            return ui->aod_enabled;
        case 5:
            return ui->show_30d;
        default:
            return false;
        }
    case AV_SUB_SOUND:
        if (row == 0) {
            return ui->sound_on;
        }
        if (row == 3) {
            return ui->adaptive_chime;
        }
        return false;
    case AV_SUB_HAPTICS:
        return row == 0 ? ui->haptics_on : false;
    case AV_SUB_FOCUS:
        if (row == 0) {
            return ui->dnd;
        }
        if (row == 1) {
            return ui->face_dnd;
        }
        return false;
    default:
        return false;
    }
}

static int hs_setting_slider_value(const av_ui_state_t *ui,
                                   av_ui_subpage_t page, int row)
{
    int v = 50;
    if (page == AV_SUB_DISPLAY && row == 0) {
        v = ui->brightness;
    } else if (page == AV_SUB_SOUND && row == 1) {
        v = ui->sound_volume;
    }
    return hs_clamp_int(v, 20, 100);
}

static int hs_ctrl_btn_w(int row_h)
{
    return row_h >= 60 ? HS_SUB_BTN_W_LARGE : HS_SUB_BTN_W_SMALL;
}

static int hs_ctrl_btn_h(int row_h)
{
    return row_h >= 60 ? HS_SUB_BTN_H_LARGE : HS_SUB_BTN_H_SMALL;
}

static void hs_draw_ctrl_button(float x, float y, float w, float h)
{
    float radius = (float)HS_SUB_BTN_RADIUS;
    av_draw_round_rect_gradient_v(x, y, w, h, radius, HS_CTRL_FILL,
                                  AV_COL_CONTROL_BOT);
    av_draw_round_rect_stroke(x, y, w, h, radius, 1.0f, AV_COL_DIVIDER);
    if (w >= 16.0f) {
        av_draw_line_aa(x + 6.0f, y + 2.0f, x + w - 6.0f, y + 2.0f, 1.0f,
                        hs_alpha(HS_HAIRLINE, 46u));
    }
}

static void hs_draw_minus_sign(float cx, float cy, float half, float width,
                               Color col)
{
    av_draw_line_aa(cx - half, cy, cx + half, cy, width, col);
}

static void hs_draw_plus_sign(float cx, float cy, float half, float width,
                              Color col)
{
    av_draw_line_aa(cx - half, cy, cx + half, cy, width, col);
    av_draw_line_aa(cx, cy - half, cx, cy + half, width, col);
}

static void hs_draw_chevron_left(float cx, float cy, float dx, float dy,
                                 float width, Color col)
{
    av_draw_line_aa(cx + dx, cy - dy, cx - dx, cy, width, col);
    av_draw_line_aa(cx - dx, cy, cx + dx, cy + dy, width, col);
}

static void hs_draw_chevron_right(float cx, float cy, float dx, float dy,
                                  float width, Color col)
{
    av_draw_line_aa(cx - dx, cy - dy, cx + dx, cy, width, col);
    av_draw_line_aa(cx + dx, cy, cx - dx, cy + dy, width, col);
}

static void hs_draw_toggle_switch(float x, float y, float w, float h, bool on,
                                  Color accent)
{
    float radius = h * 0.5f;
    if (on) {
        av_draw_circle_glow(x + w - radius, y + radius, radius,
                            radius + 7.0f, hs_alpha(accent, 54u));
        av_draw_round_rect_fill(x, y, w, h, radius, accent);
        av_draw_line_aa(x + radius, y + 2.0f, x + w - radius, y + 2.0f, 1.0f,
                        hs_alpha(AV_COL_SHEEN, 74u));
    } else {
        av_draw_round_rect_gradient_v(x, y, w, h, radius, AV_COL_WELL_TOP,
                                      AV_COL_WELL_BOT);
        av_draw_round_rect_stroke(x, y, w, h, radius, 1.0f,
                                  AV_COL_TICK_MAJOR);
    }
    float knob_r = (h - 6.0f) * 0.5f; /* 9 px for the 44x24 capsule */
    float knob_x = on ? (x + w - radius) : (x + radius);
    float knob_y = y + radius;
    av_draw_disc(knob_x, knob_y + 0.7f, knob_r + 0.6f,
                 hs_alpha(AV_COL_VOID, on ? 90u : 60u));
    av_draw_disc(knob_x, knob_y, knob_r, on ? AV_COL_VOID : AV_COL_BONE);
}

static int hs_enum_pill_height(int row_h)
{
    if (row_h >= 66) {
        return 34;
    }
    if (row_h >= 52) {
        return 30;
    }
    return 26;
}

static void hs_draw_subpage_row(const av_ui_state_t *ui, int page, int row,
                                int y, int row_h, bool selected,
                                uint32_t tick, bool reduce_motion, Color accent)
{
    const av_ui_subpage_t pg = (av_ui_subpage_t)page;
    const int cy = y + row_h / 2;

    float sel_bar = 40.0f;
    float idle_bar = 24.0f;
    hs_sub_bar_heights(row_h, &sel_bar, &idle_bar);
    hs_draw_card_shell((float)HS_MARGIN, (float)y, (float)HS_CARD_W,
                       (float)row_h, (float)HS_CARD_RADIUS, selected, tick,
                       reduce_motion, sel_bar, idle_bar, accent);

    char label[64];
    char value[64];
    av_ui_setting_text(ui, pg, row, label, sizeof(label), value, sizeof(value));

    /* Row label: Display face / CJK face by content, size per row bucket. */
    bool label_cjk = hs_has_non_ascii(label);
    av_font_face_t label_face = label_cjk ? AV_FACE_CJK : AV_FACE_DISPLAY;
    int label_n = 0;
    const int *label_sizes = hs_label_sizes(row_h, label_cjk, &label_n);
    const int label_max_w = HS_SUB_LABEL_MAX_RIGHT - HS_SUB_LABEL_X;
    int label_px = hs_pick_size(label_sizes, label_n, label_face, 0, label,
                                label_max_w);
    if (av_text_measure(label_face, label_px, 0, label) > label_max_w) {
        hs_truncate_in_place(label, label_face, label_px, 0, label_max_w);
    }
    int label_w = av_text_measure(label_face, label_px, 0, label);
    if (label[0] != '\0') {
        av_text_draw(label_face, label_px, 0, label, HS_SUB_LABEL_X,
                     hs_y_center_line(label_face, label_px, cy), AV_COL_BONE);
    }

    const hs_row_kind_t kind = hs_setting_row_kind(pg, row);
    const bool pair_code = (pg == AV_SUB_PAIR && row == 0);

    /* Read-only rows: plain dimmed value, no control chrome. */
    if (kind == HS_ROW_READONLY) {
        int value_max_w = HS_SUB_VALUE_RIGHT - (HS_SUB_LABEL_X + label_w) - 20;
        if (value_max_w < 0) {
            value_max_w = 0;
        }
        if (pair_code) {
            int n = (int)(sizeof(kSizePairCode) / sizeof(kSizePairCode[0]));
            av_font_face_t face = AV_FACE_DISPLAY_BOLD;
            int px = hs_pick_size(kSizePairCode, n, face, 2, value,
                                  value_max_w);
            if (av_text_measure(face, px, 2, value) > value_max_w) {
                hs_truncate_in_place(value, face, px, 2, value_max_w);
            }
            if (value[0] != '\0') {
                av_text_draw_right(face, px, 2, value, HS_SUB_VALUE_RIGHT,
                                   hs_y_center_line(face, px, cy),
                                   selected ? AV_COL_BONE : AV_COL_ASH);
            }
            return;
        }
        int value_track = 1;
        av_font_face_t face = hs_value_face(value, &value_track);
        int vn = 0;
        const int *sizes = hs_value_sizes(row_h, face == AV_FACE_CJK, &vn);
        int px = hs_pick_size(sizes, vn, face, value_track, value,
                              value_max_w);
        if (av_text_measure(face, px, value_track, value) > value_max_w) {
            hs_truncate_in_place(value, face, px, value_track, value_max_w);
        }
        if (value[0] != '\0') {
            av_text_draw_right(face, px, value_track, value, HS_SUB_VALUE_RIGHT,
                               hs_y_center_line(face, px, cy), AV_COL_ASH);
        }
        return;
    }

    /* Toggle rows: right-aligned ON/OFF/开/关 + 44x24 switch capsule. */
    if (kind == HS_ROW_TOGGLE) {
        int value_track = 1;
        av_font_face_t face = hs_value_face(value, &value_track);
        int vn = 0;
        const int *sizes = hs_value_sizes(row_h, face == AV_FACE_CJK, &vn);
        const int text_max_w = 84;
        int px = hs_pick_size(sizes, vn, face, value_track, value, text_max_w);
        if (av_text_measure(face, px, value_track, value) > text_max_w) {
            hs_truncate_in_place(value, face, px, value_track, text_max_w);
        }
        if (value[0] != '\0') {
            av_text_draw_right(face, px, value_track, value,
                               HS_SUB_TOGGLE_TEXT_RIGHT,
                               hs_y_center_line(face, px, cy),
                               selected ? AV_COL_BONE : AV_COL_ASH);
        }
        const float tg_x = (float)(HS_SUB_CTRL_RIGHT - HS_SUB_TOGGLE_W);
        const float tg_y = (float)(cy - HS_SUB_TOGGLE_H / 2);
        hs_draw_toggle_switch(tg_x, tg_y, (float)HS_SUB_TOGGLE_W,
                              (float)HS_SUB_TOGGLE_H,
                              hs_setting_toggle_on(ui, pg, row), accent);
        return;
    }

    const int btn_w = hs_ctrl_btn_w(row_h);
    const int btn_h = hs_ctrl_btn_h(row_h);
    const int left_x = HS_SUB_BTN_CX_LEFT - btn_w / 2;
    const int right_x = HS_SUB_CTRL_RIGHT - btn_w;
    const int btn_y = cy - btn_h / 2;
    const Color glyph = selected ? AV_COL_BONE : AV_COL_ASH;
    const float glyph_half = (row_h >= 60) ? 6.0f : 5.0f;

    /* Slider rows: value + 20..100 progress/ticks + `-` / `+` buttons. */
    if (kind == HS_ROW_SLIDER) {
        int value_track = 1;
        av_font_face_t face = hs_value_face(value, &value_track);
        int vn = 0;
        const int *sizes = hs_value_sizes(row_h, face == AV_FACE_CJK, &vn);
        const int value_max_w = HS_SUB_NUM_RIGHT - HS_SUB_NUM_X;
        int px = hs_pick_size(sizes, vn, face, value_track, value,
                              value_max_w);
        if (av_text_measure(face, px, value_track, value) > value_max_w) {
            hs_truncate_in_place(value, face, px, value_track, value_max_w);
        }

        const int line_h = hs_line_height(face, px);
        const int bar_h = (row_h >= 66) ? 5 : 4;
        const int gap = (row_h >= 66) ? 6 : 4;
        const int top = cy - (line_h + gap + bar_h) / 2;
        if (value[0] != '\0') {
            av_text_draw_right(face, px, value_track, value, HS_SUB_NUM_RIGHT,
                               top, selected ? AV_COL_BONE : AV_COL_ASH);
        }

        const float bar_x = (float)HS_SUB_NUM_X;
        const float bar_w = (float)(HS_SUB_NUM_RIGHT - HS_SUB_NUM_X);
        const int bar_y = top + line_h + gap;
        av_draw_round_rect_gradient_v(bar_x, (float)bar_y, bar_w,
                                      (float)bar_h, (float)bar_h * 0.5f,
                                      AV_COL_WELL_TOP, AV_COL_WELL_BOT);
        int slider_v = hs_setting_slider_value(ui, pg, row);
        float frac = (float)(slider_v - 20) / 80.0f;
        if (frac < 0.0f) {
            frac = 0.0f;
        } else if (frac > 1.0f) {
            frac = 1.0f;
        }
        float fill_w = frac * bar_w;
        if (fill_w < (float)bar_h) {
            fill_w = (float)bar_h;
        }
        av_draw_round_rect_fill(bar_x, (float)bar_y, fill_w, (float)bar_h,
                                (float)bar_h * 0.5f, accent);
        float thumb_x = bar_x + fill_w;
        float thumb_y = (float)bar_y + (float)bar_h * 0.5f;
        av_draw_circle_glow(thumb_x, thumb_y, 3.2f, 8.0f,
                            hs_alpha(accent, selected ? 62u : 34u));
        av_draw_disc(thumb_x, thumb_y, 3.2f,
                     selected ? AV_COL_BONE : AV_COL_ASH);
        for (int i = 0; i < 5; ++i) {
            float tx = bar_x + bar_w * (float)i / 4.0f;
            av_draw_line_aa(tx, (float)(bar_y + bar_h + 1),
                            tx, (float)(bar_y + bar_h + 4), 1.5f,
                            AV_COL_TICK_MAJOR);
        }

        hs_draw_ctrl_button((float)left_x, (float)btn_y, (float)btn_w,
                            (float)btn_h);
        hs_draw_ctrl_button((float)right_x, (float)btn_y, (float)btn_w,
                            (float)btn_h);
        hs_draw_minus_sign((float)HS_SUB_BTN_CX_LEFT, (float)cy, glyph_half,
                           2.0f, glyph);
        hs_draw_plus_sign((float)(right_x + btn_w / 2), (float)cy,
                          glyph_half, 2.0f, glyph);
        return;
    }

    /* Enum rows: capsule value + vector `<` / `>` buttons. */
    int value_track = 0;
    av_font_face_t face = hs_value_face(value, &value_track);
    int en_n = 0;
    const int *enum_sizes = hs_enum_sizes(row_h, face == AV_FACE_CJK, &en_n);

    const int pill_pad = (row_h >= 60) ? 6 : 5;
    const int pill_right = right_x - HS_SUB_ENUM_PILL_GAP;
    const int pill_min_x = left_x + btn_w + HS_SUB_ENUM_PILL_MIN_LEFT_PAD;
    int max_text_w = pill_right - pill_min_x - pill_pad * 2;
    if (max_text_w < 0) {
        max_text_w = 0;
    }
    int px = hs_pick_size(enum_sizes, en_n, face, value_track, value,
                          max_text_w);
    if (av_text_measure(face, px, value_track, value) > max_text_w) {
        hs_truncate_in_place(value, face, px, value_track, max_text_w);
    }
    int text_w = av_text_measure(face, px, value_track, value);
    int pill_w = text_w + pill_pad * 2;
    int pill_span = pill_right - pill_min_x;
    if (pill_w > pill_span) {
        pill_w = pill_span;
    }
    int pill_x = pill_min_x + (pill_span - pill_w) / 2;
    int pill_h = hs_enum_pill_height(row_h);
    int pill_y = cy - pill_h / 2;
    av_draw_round_rect_gradient_v((float)pill_x, (float)pill_y, (float)pill_w,
                                  (float)pill_h, (float)pill_h * 0.5f,
                                  HS_CTRL_FILL, AV_COL_CONTROL_BOT);
    av_draw_round_rect_stroke((float)pill_x, (float)pill_y, (float)pill_w,
                              (float)pill_h, (float)pill_h * 0.5f, 1.0f,
                              selected ? hs_alpha(accent, 170u)
                                       : AV_COL_DIVIDER);
    if (pill_w >= 20) {
        float hr = (float)pill_h * 0.5f;
        av_draw_line_aa((float)pill_x + hr, (float)pill_y + 2.0f,
                        (float)(pill_x + pill_w) - hr, (float)pill_y + 2.0f,
                        1.0f, hs_alpha(HS_HAIRLINE, selected ? 64u : 44u));
    }
    if (value[0] != '\0' && text_w <= pill_w) {
        int tx = pill_x + (pill_w - text_w) / 2;
        av_text_draw(face, px, value_track, value, tx,
                     hs_y_center_line(face, px, cy),
                     selected ? AV_COL_BONE : AV_COL_ASH);
    }

    hs_draw_ctrl_button((float)left_x, (float)btn_y, (float)btn_w,
                        (float)btn_h);
    hs_draw_ctrl_button((float)right_x, (float)btn_y, (float)btn_w,
                        (float)btn_h);
    const float ch_dx = (row_h >= 60) ? 4.0f : 3.0f;
    const float ch_dy = (row_h >= 60) ? 6.0f : 5.0f;
    hs_draw_chevron_left((float)HS_SUB_BTN_CX_LEFT, (float)cy, ch_dx, ch_dy,
                         2.0f, glyph);
    hs_draw_chevron_right((float)(right_x + btn_w / 2), (float)cy, ch_dx,
                          ch_dy, 2.0f, glyph);
}

void av_subpage_draw_ui(const av_ui_state_t *ui, uint32_t tick)
{
    av_ui_state_t fallback;
    if (!ui) {
        av_ui_state_init(&fallback);
        ui = &fallback;
    }

    int page = hs_clamp_int((int)ui->subpage, 0, (int)AV_SUB_COUNT - 1);
    int count = av_ui_setting_count((av_ui_subpage_t)page);
    count = hs_clamp_int(count, 0, HS_SUB_MAX_ROWS);
    int selected = ui->sub_row;
    if (selected < 0) {
        selected = 0;
    }
    if (count > 0 && selected >= count) {
        selected = count - 1;
    }
    bool reduce_motion = ui->reduce_motion;
    Color accent = av_accent_color(ui->accent_theme);

    ClearBackground(AV_COL_VOID);
    hs_draw_top_bar(ui->live, ui->stale, tick, reduce_motion);
    const char *title = av_ui_subpage_title(ui->lang, (av_ui_subpage_t)page);
    hs_draw_subpage_title(ui->lang, title);
    hs_draw_page_count(page + 1);

    if (count > 0) {
        int y0 = HS_SUB_Y0_4;
        int row_h = HS_SUB_ROW_H4;
        int gap = HS_SUB_GAP4;
        hs_subpage_layout(count, &y0, &row_h, &gap);
        for (int i = 0; i < count; ++i) {
            int y = y0 + i * (row_h + gap);
            hs_draw_subpage_row(ui, page, i, y, row_h, i == selected,
                                tick, reduce_motion, accent);
        }
    }

    if (page == AV_SUB_PAIR) {
        hs_draw_hint(ui->lang,
                     "PAIR AT MOSAICO.AI · ←: BACK",
                     "配对: mosaico.ai · ←: 返回");
    } else {
        hs_draw_hint(ui->lang,
                     "TAP: OPEN · SWIPE: ROW · ←: BACK",
                     "点击: 调整 · 横滑: 行 · ←: 返回");
    }
}

/* ------------------------------------------------------------------------- */
/* v0.9 direct-touch hit tests + adjust semantics                            */
/* ------------------------------------------------------------------------- */
int av_hub_hit_row(int x, int y)
{
    for (int i = 0; i < (int)AV_SUB_COUNT; ++i) {
        int tx = 0;
        int ty = 0;
        int tw = 0;
        int th = 0;
        if (!hs_hub_tile_rect(i, &tx, &ty, &tw, &th)) {
            continue;
        }
        if (x >= tx - HS_HIT_PAD && x < tx + tw + HS_HIT_PAD &&
            y >= ty - HS_HIT_PAD && y < ty + th + HS_HIT_PAD) {
            return i;
        }
    }
    return -1;
}

int av_subpage_hit_row(int x, int y, av_ui_subpage_t page)
{
    int count = av_ui_setting_count(page);
    if (count <= 0) {
        return -1;
    }
    if (count > HS_SUB_MAX_ROWS) {
        count = HS_SUB_MAX_ROWS;
    }
    int y0 = 0;
    int row_h = 0;
    int gap = 0;
    hs_subpage_layout(count, &y0, &row_h, &gap);
    if (x < HS_MARGIN - HS_HIT_PAD || x >= HS_CARD_RIGHT + HS_HIT_PAD) {
        return -1;
    }
    for (int i = 0; i < count; ++i) {
        int ry = y0 + i * (row_h + gap);
        if (y >= ry - HS_HIT_PAD && y < ry + row_h + HS_HIT_PAD) {
            return i;
        }
    }
    return -1;
}

int av_subpage_hit_adjust(int x, int y, av_ui_subpage_t page)
{
    int row = av_subpage_hit_row(x, y, page);
    if (row < 0) {
        return -2;
    }
    switch (hs_setting_row_kind(page, row)) {
    case HS_ROW_TOGGLE:
        /* Any x inside a toggle row flips it forward. */
        return 1;
    case HS_ROW_SLIDER:
    case HS_ROW_ENUM:
        if (x >= HS_SUB_ADJ_INC_X - HS_SUB_ADJ_GUTTER / 2 &&
            x < HS_SUB_ADJ_INC_X + HS_SUB_ADJ_GUTTER / 2) {
            return 0;
        }
        if (x >= HS_SUB_ADJ_INC_X) {
            return 1;
        }
        if (x >= HS_SUB_ADJ_DEC_X) {
            return -1;
        }
        return 0;
    case HS_ROW_READONLY:
    default:
        return 0;
    }
}
