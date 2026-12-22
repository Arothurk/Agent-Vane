// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.5 COMMAND DECK hub + six settings subpages.
 *
 * Hub (av_hub_draw_ui):
 *   - shared top bar (TOKEN DIAL // 01 / dot DEMO), title
 *     COMMAND DECK // SETTINGS (EN) or 指令舱 // 设置 (ZH), page count 01..06.
 *   - six 424x50 cards at x=28 / y=108..428 (gap 4, radius 10). Unselected
 *     cards use a subtle (23,27,32)->(12,15,20) vertical gradient, 1 px track
 *     stroke, top hairline and a 4 x 20 track bar; the selected card uses a
 *     lifted (28,34,39)->(14,16,19) gradient, 2 px signal stroke, 4 x 28 signal
 *     bar, soft halo and a fixed 1.0 alpha when reduce_motion is set.
 *   - row content: Mono 14 index, DISPLAY_BOLD 24 / CJK 22 label from
 *     av_ui_subpage_title(), right-aligned Mono 14 / CJK 14 summary from
 *     av_ui_hub_summary() (shrunk/truncated if it would touch the label).
 *   - bottom hint at y_top=442 (EN Mono 12 tr1 / ZH CJK 13 tr0).
 *
 * Subpage (av_subpage_draw_ui):
 *   - shared top bar, subpage title (DISPLAY_BOLD 36 / CJK 28, shrinkable),
 *     page count (Mono 14, right 446), 2..4 setting cards centered between
 *     y=118 and y=430:
 *       count 4: h=62 gap=10 (y 135..413)
 *       count 3: h=66 gap=12 (y 163..385)
 *       count 2: h=76 gap=14 (y 191..357)
 *   - labels/values come from av_ui_setting_text(); EN labels DISPLAY 26,
 *     values Mono 18 tracking 1; ZH labels CJK 22, values CJK 18; PAIR row 0
 *     uses DISPLAY_BOLD 26 for the "123 456" code. Long labels/values shrink
 *     and finally truncate on UTF-8 boundaries so they never collide or clip.
 *   - selected row: shared 2 px signal stroke + 4 x 32 signal bar + halo,
 *     lighter gradient and restrained breathing (frozen when reduce_motion).
 *   - bottom hint at y_top=442.
 *
 * All strings beyond those supplied by av_ui_state use only characters in
 * av_ui_cjk_strings.txt; Chinese text is drawn with AV_FACE_CJK using the
 * baked sizes 12,13,14,16,18,20,22,24,26,28,32,36. No heap allocation, no
 * mutable static state, every entry point clears the frame to AV_COL_VOID
 * and handles ui == NULL with the default state.
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "av_draw.h"
#include "av_font.h"
#include "av_hub_screen.h"
#include "av_theme.h"

/* ------------------------------------------------------------------------- */
/* Geometry and typography tokens                                            */
/* ------------------------------------------------------------------------- */
enum {
    /* Shared chrome (mirrors av_main_screen.c / av_secondary.c). */
    HS_TOPBAR_X = 40,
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
    HS_CARD_RADIUS = 10,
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

    /* Shared selection bar + restrained ~2.4 s breathing (72 ticks @30 Hz). */
    HS_BAR_X = 40, /* margin + 12 */
    HS_BAR_W = 4,
    HS_BAR_RADIUS = 2,
    HS_BREATH_TICKS = 72,
    HS_BREATH_HALF = 36,

    /* Hub. */
    HS_HUB_ROW_Y0 = 108,
    HS_HUB_ROW_H = 50,
    HS_HUB_ROW_GAP = 4,
    HS_HUB_INDEX_X = 56,        /* margin + 28 */
    HS_HUB_LABEL_X = 84,        /* margin + 56 */
    HS_HUB_SUMMARY_RIGHT = 436, /* margin + 424 - 16 */
    HS_HUB_INDEX_PX = 14,
    HS_HUB_INDEX_TRACK = 1,
    HS_HUB_LABEL_PX = 24,
    HS_HUB_LABEL_TRACK = 1,
    HS_HUB_LABEL_CJK_PX = 22,
    HS_HUB_SUMMARY_PX = 14,
    HS_HUB_SUMMARY_CJK_PX = 14,
    HS_HUB_SUMMARY_TRACK = 1,
    HS_HUB_BAR_SEL_H = 28,
    HS_HUB_BAR_IDLE_H = 20,

    /* Subpages. */
    HS_SUB_REGION_TOP = 118,
    HS_SUB_REGION_BOTTOM = 430,
    HS_SUB_LABEL_X = 56,
    HS_SUB_RIGHT = 436,
    HS_SUB_GAP = 16,
    HS_SUB_LABEL_PX = 26,
    HS_SUB_LABEL_CJK_PX = 22,
    HS_SUB_VALUE_PX = 18,
    HS_SUB_PAIR_PX = 26,
    HS_SUB_BAR_SEL_H = 32,
    HS_SUB_BAR_IDLE_H = 20,
    HS_SUB_ROW_H4 = 62,
    HS_SUB_ROW_H3 = 66,
    HS_SUB_ROW_H2 = 76,
    HS_SUB_GAP4 = 10,
    HS_SUB_GAP3 = 12,
    HS_SUB_GAP2 = 14
};

/* Fallback size ladders are all within the baked face size lists. */
static const int kSizeLabelEn[] = { 26, 24, 22, 20, 18 };
static const int kSizeLabelCjk[] = { 22, 20, 18, 16, 14, 13, 12 };
static const int kSizeValueMono[] = { 18, 16, 14, 13, 12 };
static const int kSizeValueCjk[] = { 18, 16, 14, 13, 12 };
static const int kSizePairCode[] = { 26, 24, 22, 20, 18 };
static const int kSizeTitleEn[] = { 36, 32, 28, 24, 22, 20, 18 };
static const int kSizeTitleCjk[] = { 28, 26, 24, 22, 20, 18 };
static const int kSizeSummaryEn[] = { 14, 13, 12 };
static const int kSizeSummaryCjk[] = { 14, 13, 12 };

/* Restrained material endpoints for hub/subpage cards. */
#define HS_CARD_TOP        ((Color){ 23, 27, 32, 255 })
#define HS_CARD_BOTTOM     ((Color){ 12, 15, 20, 255 })
#define HS_CARD_SEL_TOP    ((Color){ 28, 34, 39, 255 })
#define HS_CARD_SEL_BOTTOM ((Color){ 14, 16, 19, 255 })
#define HS_HAIRLINE        ((Color){ 150, 164, 184, 255 })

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

/* ------------------------------------------------------------------------- */
/* Shared chrome                                                             */
/* ------------------------------------------------------------------------- */
/* LIVE dot breathing: triangle wave 255 -> 200 -> 255 over 60 ticks
 * (2 s @30 Hz). The LIVE text stays opaque; reduced motion freezes the dot
 * at full alpha. Demo keeps the static sync-cyan dot. */
static unsigned hs_live_dot_alpha(uint32_t tick, bool reduce_motion)
{
    if (reduce_motion) {
        return (unsigned)HS_LIVE_DOT_ALPHA_MAX;
    }
    uint32_t ph = tick % (uint32_t)HS_LIVE_BREATH_TICKS;
    unsigned half = (unsigned)HS_LIVE_BREATH_HALF;
    unsigned p = (ph < (uint32_t)half) ? (unsigned)((uint32_t)half - ph)
                                       : (unsigned)(ph - (uint32_t)half);
    unsigned span = (unsigned)(HS_LIVE_DOT_ALPHA_MAX - HS_LIVE_DOT_ALPHA_MIN);
    return (unsigned)HS_LIVE_DOT_ALPHA_MIN +
           (span * p + half / 2u) / half;
}

static void hs_draw_top_bar(bool live, uint32_t tick, bool reduce_motion)
{
    const int px = HS_TOPBAR_PX;
    const int tracking = HS_TOPBAR_TRACK;
    const char *right = live ? "LIVE" : "DEMO";
    const Color dot_base = live ? AV_COL_SIGNAL : AV_COL_SYNC;

    av_text_draw(AV_FACE_MONO, px, tracking, "TOKEN DIAL // 01",
                 HS_TOPBAR_X, HS_TOPBAR_Y, AV_COL_BONE);

    int rw = av_text_measure(AV_FACE_MONO, px, tracking, right);
    int rx = HS_TOPBAR_RIGHT - rw;
    av_text_draw(AV_FACE_MONO, px, tracking, right, rx, HS_TOPBAR_Y, AV_COL_BONE);

    float dot_x = (float)rx - 12.0f;
    float dot_y = (float)HS_TOPBAR_Y + (float)hs_line_height(AV_FACE_MONO, px) * 0.5f;
    Color dot_col = dot_base;
    if (live) {
        dot_col.a = (unsigned char)hs_live_dot_alpha(tick, reduce_motion);
    }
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
    unsigned p = (unsigned)HS_BREATH_HALF; /* static peak when motion is reduced */
    if (!reduce_motion) {
        uint32_t ph = tick % (uint32_t)HS_BREATH_TICKS;
        p = (ph < (uint32_t)HS_BREATH_HALF) ? (unsigned)ph
                                            : (unsigned)(HS_BREATH_TICKS - ph);
    }
    stroke->a = (unsigned char)(224u + (31u * p + 17u) / 36u);
    bar->a = (unsigned char)(196u + (59u * p + 17u) / 36u);
    glow->a = (unsigned char)(26u + (26u * p + 17u) / 36u);
}

static void hs_draw_card_shell(float x, float y, float w, float h, float radius,
                               bool selected, uint32_t tick, bool reduce_motion,
                               float sel_bar_h, float idle_bar_h)
{
    /* Unselected: dark (23,27,32)->(12,15,20) vertical gradient.
     * Selected: lifted (28,34,39)->(14,16,19) gradient + 2 px signal stroke. */
    Color top = selected ? HS_CARD_SEL_TOP : HS_CARD_TOP;
    Color bottom = selected ? HS_CARD_SEL_BOTTOM : HS_CARD_BOTTOM;
    av_draw_round_rect_gradient_v(x, y, w, h, radius, top, bottom);

    float cy = y + h * 0.5f;
    float bx = (float)HS_BAR_X;
    float bar_h = selected ? sel_bar_h : idle_bar_h;
    float by = cy - bar_h * 0.5f;

    if (selected) {
        Color stroke = AV_COL_SIGNAL;
        Color bar = AV_COL_SIGNAL;
        Color glow = AV_COL_SIGNAL;
        hs_breath_alphas(reduce_motion, tick, &stroke, &bar, &glow);
        /* Light halo behind the signal bar (radius 17 keeps the falloff inside
         * the card except for ~3 px of nearly invisible edge spill). */
        av_draw_circle_glow(bx + (float)HS_BAR_W * 0.5f, cy, 2.0f, 17.0f, glow);
        av_draw_round_rect_stroke(x, y, w, h, radius, 2.0f, stroke);
        av_draw_round_rect_fill(bx, by, (float)HS_BAR_W, bar_h,
                                (float)HS_BAR_RADIUS, bar);
    } else {
        av_draw_round_rect_stroke(x, y, w, h, radius, 1.0f, AV_COL_TRACK);
        av_draw_round_rect_fill(bx, by, (float)HS_BAR_W, bar_h,
                                (float)HS_BAR_RADIUS, AV_COL_TRACK);
    }
    /* Subtle 1 px top edge hairline (drawn after the stroke so it stays
     * visible just inside the rounded top edge). */
    float inset = radius + 2.0f;
    if (inset < 12.0f) {
        inset = 12.0f;
    }
    float hy = selected ? y + 2.5f : y + 1.5f;
    Color hairline = HS_HAIRLINE;
    hairline.a = (unsigned char)(selected ? 48u : 34u);
    av_draw_line_aa(x + inset, hy, x + w - inset, hy, 1.0f, hairline);
}

/* ------------------------------------------------------------------------- */
/* COMMAND DECK hub                                                          */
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

    ClearBackground(AV_COL_VOID);
    hs_draw_top_bar(ui->live, tick, reduce_motion);
    hs_draw_hub_title(ui->lang);
    hs_draw_page_count(selected + 1);

    for (int i = 0; i < (int)AV_SUB_COUNT; ++i) {
        int y = HS_HUB_ROW_Y0 + i * (HS_HUB_ROW_H + HS_HUB_ROW_GAP);
        int cy = y + HS_HUB_ROW_H / 2;
        bool selected_row = (i == selected);

        hs_draw_card_shell((float)HS_MARGIN, (float)y, (float)HS_CARD_W,
                           (float)HS_HUB_ROW_H, (float)HS_CARD_RADIUS,
                           selected_row, tick, reduce_motion,
                           (float)HS_HUB_BAR_SEL_H, (float)HS_HUB_BAR_IDLE_H);

        /* Row index 01..06. */
        char index[4];
        snprintf(index, sizeof(index), "%02d", i + 1);
        av_text_draw(AV_FACE_MONO, HS_HUB_INDEX_PX, HS_HUB_INDEX_TRACK, index,
                     HS_HUB_INDEX_X,
                     hs_y_center_line(AV_FACE_MONO, HS_HUB_INDEX_PX, cy),
                     selected_row ? AV_COL_SIGNAL : AV_COL_ASH);

        /* Row label: DISPLAY_BOLD 24 or CJK 22. */
        const char *label = av_ui_subpage_title(ui->lang, (av_ui_subpage_t)i);
        if (!label) {
            label = "";
        }
        bool label_cjk = hs_has_non_ascii(label);
        av_font_face_t label_face = label_cjk ? AV_FACE_CJK : AV_FACE_DISPLAY_BOLD;
        int label_px = label_cjk ? HS_HUB_LABEL_CJK_PX : HS_HUB_LABEL_PX;
        int label_track = label_cjk ? 0 : HS_HUB_LABEL_TRACK;
        int label_w = av_text_measure(label_face, label_px, label_track, label);
        av_text_draw(label_face, label_px, label_track, label, HS_HUB_LABEL_X,
                     hs_y_center_line(label_face, label_px, cy), AV_COL_BONE);

        /* Right-aligned summary: Mono 14 / CJK 14, shrunk to 13/12 and finally
         * truncated so it never reaches the label. */
        char summary[48];
        av_ui_hub_summary(ui, i, summary, sizeof(summary));
        if (summary[0] != '\0') {
            bool sum_cjk = hs_has_non_ascii(summary);
            av_font_face_t sum_face = sum_cjk ? AV_FACE_CJK : AV_FACE_MONO;
            int sum_track = sum_cjk ? 0 : HS_HUB_SUMMARY_TRACK;
            const int *sum_ladder = sum_cjk ? kSizeSummaryCjk : kSizeSummaryEn;
            int sum_n = (int)(sizeof(kSizeSummaryEn) / sizeof(kSizeSummaryEn[0]));
            int avail = HS_HUB_SUMMARY_RIGHT - (HS_HUB_LABEL_X + label_w + 12);
            if (avail < 0) {
                avail = 0;
            }
            int sum_px = hs_pick_size(sum_ladder, sum_n, sum_face, sum_track,
                                      summary, avail);
            hs_truncate_in_place(summary, sum_face, sum_px, sum_track, avail);
            if (summary[0] != '\0') {
                av_text_draw_right(sum_face, sum_px, sum_track, summary,
                                   HS_HUB_SUMMARY_RIGHT,
                                   hs_y_center_line(sum_face, sum_px, cy),
                                   selected_row ? AV_COL_BONE : AV_COL_ASH);
            }
        }
    }

    hs_draw_hint(ui->lang,
                 "SWIPE: SELECT · TAP: OPEN · UP: BACK",
                 "横滑选择 · 点击打开 · 上滑返回");
}

/* ------------------------------------------------------------------------- */
/* Settings subpages                                                         */
/* ------------------------------------------------------------------------- */
static void hs_subpage_layout(int count, int *y0_out, int *h_out, int *gap_out)
{
    int h = HS_SUB_ROW_H4;
    int gap = HS_SUB_GAP4;
    if (count == 2) {
        h = HS_SUB_ROW_H2;
        gap = HS_SUB_GAP2;
    } else if (count == 3) {
        h = HS_SUB_ROW_H3;
        gap = HS_SUB_GAP3;
    }
    int total = count * h + (count > 1 ? (count - 1) * gap : 0);
    int region = HS_SUB_REGION_BOTTOM - HS_SUB_REGION_TOP;
    int y0 = HS_SUB_REGION_TOP + (region - total) / 2;
    if (y0 < HS_SUB_REGION_TOP) {
        y0 = HS_SUB_REGION_TOP;
    }
    *y0_out = y0;
    *h_out = h;
    *gap_out = gap;
}

static void hs_draw_subpage_row(const av_ui_state_t *ui, int page, int row,
                                int y, int row_h, bool selected,
                                uint32_t tick, bool reduce_motion)
{
    int cy = y + row_h / 2;
    hs_draw_card_shell((float)HS_MARGIN, (float)y, (float)HS_CARD_W,
                       (float)row_h, (float)HS_CARD_RADIUS, selected, tick,
                       reduce_motion, (float)HS_SUB_BAR_SEL_H,
                       (float)HS_SUB_BAR_IDLE_H);

    char label[64];
    char value[64];
    av_ui_setting_text(ui, (av_ui_subpage_t)page, row,
                       label, sizeof(label), value, sizeof(value));

    bool label_cjk = hs_has_non_ascii(label);
    av_font_face_t label_face = label_cjk ? AV_FACE_CJK : AV_FACE_DISPLAY;
    int label_track = 0;
    const int *label_sizes = label_cjk ? kSizeLabelCjk : kSizeLabelEn;
    int label_size_count = label_cjk
        ? (int)(sizeof(kSizeLabelCjk) / sizeof(kSizeLabelCjk[0]))
        : (int)(sizeof(kSizeLabelEn) / sizeof(kSizeLabelEn[0]));

    bool pair_code = (page == (int)AV_SUB_PAIR && row == 0);
    bool value_cjk = hs_has_non_ascii(value);
    av_font_face_t value_face;
    int value_track;
    const int *value_sizes;
    int value_size_count;
    if (pair_code) {
        value_face = AV_FACE_DISPLAY_BOLD;
        value_track = 2;
        value_sizes = kSizePairCode;
        value_size_count = (int)(sizeof(kSizePairCode) / sizeof(kSizePairCode[0]));
    } else if (value_cjk) {
        value_face = AV_FACE_CJK;
        value_track = 0;
        value_sizes = kSizeValueCjk;
        value_size_count = (int)(sizeof(kSizeValueCjk) / sizeof(kSizeValueCjk[0]));
    } else {
        value_face = AV_FACE_MONO;
        value_track = 1;
        value_sizes = kSizeValueMono;
        value_size_count = (int)(sizeof(kSizeValueMono) / sizeof(kSizeValueMono[0]));
    }

    const int total_w = HS_SUB_RIGHT - HS_SUB_LABEL_X; /* 378 */
    const int gap = HS_SUB_GAP;

    /* Keep at least 32 px for the value while picking the label size. */
    int label_max_w = total_w - gap - 32;
    int label_px = hs_pick_size(label_sizes, label_size_count, label_face,
                                label_track, label, label_max_w);
    int label_w = av_text_measure(label_face, label_px, label_track, label);
    if (label_w > label_max_w) {
        hs_truncate_in_place(label, label_face, label_px, label_track, label_max_w);
        label_w = av_text_measure(label_face, label_px, label_track, label);
    }

    int value_max_w = total_w - gap - label_w;
    if (value_max_w < 0) {
        value_max_w = 0;
    }
    int value_px = hs_pick_size(value_sizes, value_size_count, value_face,
                                value_track, value, value_max_w);
    if (av_text_measure(value_face, value_px, value_track, value) > value_max_w) {
        hs_truncate_in_place(value, value_face, value_px, value_track, value_max_w);
    }

    if (label[0] != '\0') {
        av_text_draw(label_face, label_px, label_track, label, HS_SUB_LABEL_X,
                     hs_y_center_line(label_face, label_px, cy), AV_COL_BONE);
    }
    if (value[0] != '\0') {
        av_text_draw_right(value_face, value_px, value_track, value, HS_SUB_RIGHT,
                           hs_y_center_line(value_face, value_px, cy),
                           selected ? AV_COL_BONE : AV_COL_ASH);
    }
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
    count = hs_clamp_int(count, 0, 4);
    int selected = ui->sub_row;
    if (selected < 0) {
        selected = 0;
    }
    if (count > 0 && selected >= count) {
        selected = count - 1;
    }
    bool reduce_motion = ui->reduce_motion;

    ClearBackground(AV_COL_VOID);
    hs_draw_top_bar(ui->live, tick, reduce_motion);
    const char *title = av_ui_subpage_title(ui->lang, (av_ui_subpage_t)page);
    hs_draw_subpage_title(ui->lang, title);
    hs_draw_page_count(page + 1);

    if (count > 0) {
        int y0 = HS_SUB_REGION_TOP;
        int row_h = HS_SUB_ROW_H4;
        int gap = HS_SUB_GAP4;
        hs_subpage_layout(count, &y0, &row_h, &gap);
        for (int i = 0; i < count; ++i) {
            int y = y0 + i * (row_h + gap);
            hs_draw_subpage_row(ui, page, i, y, row_h, i == selected,
                                tick, reduce_motion);
        }
    }

    hs_draw_hint(ui->lang,
                 "UP/DOWN: ROW · TAP/SWIPE: CHANGE · HOLD: BACK",
                 "上下滑动选行 · 点击调整 · 长按返回");
}
