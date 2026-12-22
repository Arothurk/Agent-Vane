// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.5 ABOUT / gesture guide screen.
 *
 * Full 480x480 frame, drawn in the shared chrome language of
 * av_hub_screen.c / av_main_screen.c:
 *
 *   - top bar: "TOKEN DIAL // 01" (Mono 16, tracking 1, x=34, y_top=40, BONE)
 *     and the sync dot + "DEMO" right-aligned to x=446.
 *   - title row: "ABOUT" (DISPLAY_BOLD 28, baseline 94, x=34) or "关于"
 *     (CJK 32, line-box centred on the 28 px cap centre y=85), with the
 *     version tag "TOKEN DIAL v0.5.0" (Mono 12, tracking 1, right 452,
 *     baseline 94, ASH).
 *   - privacy card (x=28, y=110, 424x80, r=10): CARBON->CARD vertical gradient
 *     + 1 px DIVIDER stroke, a 4 px SIGNAL accent bar at x=40 (h=48, r=2)
 *     with a faint halo and a restrained 2 s breathing (60 ticks @30 Hz);
 *     the halo and bar alpha freeze at the midpoint when
 *     ui->reduce_motion is set. Two text lines at x=58:
 *       EN  "QUOTA HERE." (DISPLAY_BOLD 24, BONE) /
 *           "CREDENTIALS STAY HOME." (ASH)
 *       ZH  "额度在这里，" (CJK 26, BONE) / "凭证留在主机。" (ASH)
 *     Sizes step down the baked ladder if a line would exceed 376 px.
 *   - gesture guide card (x=28, y=200, 424x232, r=10): same gradient/stroke.
 *     Header "GESTURE GUIDE" (DISPLAY_BOLD 20, tracking 1) or
 *     "点击 · 滑动 · 长按" (CJK 18), line-centred on y=226, followed by a
 *     1 px divider at y=247. Four 43 px slots (y=252..424) separated by
 *     1 px dividers hold a 70x22 r=6 outlined context pill at x=58
 *     (MAIN / DETAIL / HUB / SUBPAGE, Mono 12 tracking 1, ASH) and the
 *     gesture mappings at x=140 (max width 294 px):
 *       MAIN     TAP: STATE · SWIPE: SOURCE / HOLD / SWIPE UP: DETAIL
 *       DETAIL   TAP / SWIPE: TAB · DOWN: BACK
 *       HUB      SWIPE: SELECT · TAP: OPEN · UP: BACK
 *       SUBPAGE  UP/DOWN: ROW · TAP: CHANGE / HOLD: BACK
 *     EN mappings use Mono 13 (fallback 12) and ZH mappings CJK 16
 *     (fallback 14, 13, 12); one or two lines are vertically centred in
 *     the slot. ZH rows reuse only phrases from av_ui_cjk_strings.txt joined
 *     by " · " / "/" / ": " (点击状态, 横滑来源, 长按, 上滑, 详情,
 *     点击/横滑: 标签, 下滑: 返回, 横滑选择, 点击打开, 上滑返回,
 *     上下滑动选行, 点击调整, 长按返回).
 *   - bottom hint (y_top=444, centred): "TAP / SWIPE: BACK" (Mono 12,
 *     tracking 1) or "点击/滑动: 返回" (CJK 12).
 *
 * All ink stays inside the v0.5 safety box [24,456] x [20,460].
 * NULL ui renders the default state (EN, ACTIVE motion). Allocation-free, no
 * mutable static state; every call clears the frame to AV_COL_VOID.
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "av_about_view.h"
#include "av_draw.h"
#include "av_font.h"
#include "av_theme.h"
#include "av_ui_state.h"

/* ------------------------------------------------------------------------- */
/* Geometry and typography tokens                                            */
/* ------------------------------------------------------------------------- */
enum {
    /* Shared chrome (mirrors av_hub_screen.c / av_main_screen.c). */
    AB_TOPBAR_X = 40,
    AB_TOPBAR_RIGHT = 440,
    AB_TOPBAR_Y = 44,
    AB_TOPBAR_PX = 16,
    AB_TOPBAR_TRACK = 1,

    AB_CARD_X = 28,
    AB_CARD_W = 424,
    AB_CARD_RIGHT = 452,
    AB_CARD_RADIUS = 10,
    AB_TEXT_X = 58,        /* card left + 30 (leaves room for the accent bar) */
    AB_TEXT_RIGHT = 434,   /* card right - 18 */
    AB_DIVIDER_X = 58,
    AB_DIVIDER_RIGHT = 434,

    AB_TITLE_X = 34,
    AB_TITLE_BASELINE = 94,
    AB_TITLE_PX = 28,
    AB_TITLE_CJK_PX = 32,
    AB_TITLE_CY = 85,      /* cap centre of the 28 px EN title on baseline 94 */
    AB_VERSION_PX = 12,
    AB_VERSION_TRACK = 1,

    /* Privacy card. */
    AB_PRIV_Y = 110,
    AB_PRIV_H = 80,
    AB_PRIV_BAR_X = 40,
    AB_PRIV_BAR_W = 4,
    AB_PRIV_BAR_INSET = 16, /* bar height = 80 - 2 * 16 = 48 */
    AB_PRIV_BAR_RADIUS = 2,

    /* Gesture guide card. */
    AB_GUIDE_Y = 200,
    AB_GUIDE_H = 232,
    AB_GUIDE_HEADER_CY = 226,
    AB_GUIDE_DIVIDER_Y = 247,
    AB_SLOTS_Y0 = 252,
    AB_SLOT_H = 43,
    AB_SLOT_COUNT = 4,     /* 252 + 4 * 43 = 424, card bottom 432 */
    AB_PILL_X = 58,
    AB_PILL_W = 70,
    AB_PILL_H = 22,
    AB_PILL_RADIUS = 6,
    AB_PILL_TEXT_CX = 93,  /* AB_PILL_X + AB_PILL_W / 2 */
    AB_MAP_X = 140,        /* pill right (128) + 12 */
    AB_MAP_MAX_W = 294,    /* AB_TEXT_RIGHT - AB_MAP_X */
    AB_TAG_PX = 12,
    AB_TAG_TRACK = 1,

    /* Bottom hint. */
    AB_HINT_Y = 444,
    AB_HINT_PX = 12,
    AB_HINT_TRACK = 1,

    /* Restrained 2 s breathing shared with the hub cards (60 ticks @30 Hz). */
    AB_BREATH_TICKS = 60,
    AB_BREATH_HALF = 30,
    AB_LIVE_BREATH_TICKS = 60,   /* 2 s @30 Hz LIVE dot breathing */
    AB_LIVE_BREATH_HALF = 30,
    AB_LIVE_DOT_ALPHA_MIN = 200, /* ~0.78 */
    AB_LIVE_DOT_ALPHA_MAX = 255
};

/* Halo around the privacy accent bar; left edge 42 - 16 = 26 >= 24 margin. */
#define AB_PRIV_GLOW_RADIUS 2.0f
#define AB_PRIV_GLOW_HALO 16.0f

/* Fallback ladders: every size is baked for its face (see av_font_data_*.c). */
static const int kPrivEnSizes[] = { 24, 22, 20 };
static const int kPrivZhSizes[] = { 26, 24, 22, 20 };
static const int kHeaderEnSizes[] = { 20, 18 };
static const int kHeaderZhSizes[] = { 18, 16, 14 };
static const int kRowEnSizes[] = { 13, 12 };
static const int kRowZhSizes[] = { 16, 14, 13, 12 };

typedef struct {
    const char *tag;      /* context pill, branded and identical in both langs */
    const char *en[2];    /* up to two mapping lines, NULL terminated */
    const char *zh[2];
} ab_row_t;

/* EN lines are ASCII + U+00B7; ZH lines are exact av_ui_cjk_strings.txt
 * phrases joined by " · " or the existing "/" and ": " separators. */
static const ab_row_t kRows[AB_SLOT_COUNT] = {
    { "MAIN",
      { "TAP: STATE · SWIPE: SOURCE", "HOLD / SWIPE UP: DETAIL" },
      { "点击状态 · 横滑来源", "长按/上滑: 详情" } },
    { "DETAIL",
      { "TAP / SWIPE: TAB · DOWN: BACK", NULL },
      { "点击/横滑: 标签 · 下滑: 返回", NULL } },
    { "HUB",
      { "SWIPE: SELECT · TAP: OPEN · UP: BACK", NULL },
      { "横滑选择 · 点击打开 · 上滑返回", NULL } },
    { "SUBPAGE",
      { "UP/DOWN: ROW · TAP: CHANGE", "HOLD: BACK" },
      { "上下滑动选行 · 点击调整 · 长按返回", NULL } }
};

/* ------------------------------------------------------------------------- */
/* Small helpers                                                             */
/* ------------------------------------------------------------------------- */
static int ab_line_height(av_font_face_t face, int px)
{
    int lh = av_font_line_height(face, px);
    if (lh <= 0) {
        lh = (px * 4 + 2) / 3;
    }
    return lh;
}

/* Baseline y_top for the OFL faces, matching av_hub_screen.c. */
static int ab_y_baseline(av_font_face_t face, int px, int baseline)
{
    int lh = ab_line_height(face, px);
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
 * inside a row without depending on baseline ratios. */
static int ab_y_center_line(av_font_face_t face, int px, int center_y)
{
    return center_y - ab_line_height(face, px) / 2;
}

static Color ab_alpha(Color c, unsigned alpha)
{
    if (alpha > 255u) {
        alpha = 255u;
    }
    c.a = (unsigned char)alpha;
    return c;
}

/* LIVE dot breathing: triangle wave 255 -> 200 -> 255 over 60 ticks
 * (2 s @30 Hz). The LIVE text stays opaque; reduced motion freezes the dot
 * at full alpha. Demo keeps the static sync-cyan dot. */
static unsigned ab_live_dot_alpha(uint32_t tick, bool reduce_motion)
{
    if (reduce_motion) {
        return (unsigned)AB_LIVE_DOT_ALPHA_MAX;
    }
    uint32_t ph = tick % (uint32_t)AB_LIVE_BREATH_TICKS;
    unsigned half = (unsigned)AB_LIVE_BREATH_HALF;
    unsigned p = (ph < (uint32_t)half) ? (unsigned)((uint32_t)half - ph)
                                       : (unsigned)(ph - (uint32_t)half);
    unsigned span = (unsigned)(AB_LIVE_DOT_ALPHA_MAX - AB_LIVE_DOT_ALPHA_MIN);
    return (unsigned)AB_LIVE_DOT_ALPHA_MIN +
           (span * p + half / 2u) / half;
}

/* First (largest) size whose measured width fits max_w. */
static int ab_pick_size(const int *sizes, int count, av_font_face_t face,
                        int tracking, const char *text, int max_w)
{
    for (int i = 0; i < count; ++i) {
        if (av_text_measure(face, sizes[i], tracking, text) <= max_w) {
            return sizes[i];
        }
    }
    return sizes[count - 1];
}

/* First (largest) size that fits both lines of a pair inside max_w. */
static int ab_pick_pair_size(const int *sizes, int count, av_font_face_t face,
                             int tracking, const char *l0, const char *l1,
                             int max_w)
{
    for (int i = 0; i < count; ++i) {
        int w0 = l0 ? av_text_measure(face, sizes[i], tracking, l0) : 0;
        int w1 = l1 ? av_text_measure(face, sizes[i], tracking, l1) : 0;
        if (w0 <= max_w && w1 <= max_w) {
            return sizes[i];
        }
    }
    return sizes[count - 1];
}

/* ------------------------------------------------------------------------- */
/* Shared chrome: top bar, title row, bottom hint                            */
/* ------------------------------------------------------------------------- */
static void ab_draw_top_bar(bool live, uint32_t tick, bool reduce_motion)
{
    const int px = AB_TOPBAR_PX;
    const int tracking = AB_TOPBAR_TRACK;
    const char *right = live ? "LIVE" : "DEMO";
    const Color dot_base = live ? AV_COL_SIGNAL : AV_COL_SYNC;

    av_text_draw(AV_FACE_MONO, px, tracking, "TOKEN DIAL // 01",
                 AB_TOPBAR_X, AB_TOPBAR_Y, AV_COL_BONE);

    int rw = av_text_measure(AV_FACE_MONO, px, tracking, right);
    int rx = AB_TOPBAR_RIGHT - rw;
    av_text_draw(AV_FACE_MONO, px, tracking, right, rx, AB_TOPBAR_Y,
                 AV_COL_BONE);

    float dot_x = (float)rx - 12.0f;
    float dot_y = (float)AB_TOPBAR_Y +
                  (float)ab_line_height(AV_FACE_MONO, px) * 0.5f;
    Color dot_col = dot_base;
    if (live) {
        dot_col = ab_alpha(dot_col, ab_live_dot_alpha(tick, reduce_motion));
    }
    av_draw_disc(dot_x, dot_y, 5.5f, dot_col);
}

static void ab_draw_title(av_ui_lang_t lang)
{
    if (lang == AV_LANG_ZH) {
        av_text_draw(AV_FACE_CJK, AB_TITLE_CJK_PX, 0, "关于", AB_TITLE_X,
                     ab_y_center_line(AV_FACE_CJK, AB_TITLE_CJK_PX,
                                      AB_TITLE_CY),
                     AV_COL_BONE);
    } else {
        av_text_draw(AV_FACE_DISPLAY_BOLD, AB_TITLE_PX, 0, "ABOUT",
                     AB_TITLE_X,
                     ab_y_baseline(AV_FACE_DISPLAY_BOLD, AB_TITLE_PX,
                                   AB_TITLE_BASELINE),
                     AV_COL_BONE);
    }

    av_text_draw_right(AV_FACE_MONO, AB_VERSION_PX, AB_VERSION_TRACK,
                       "TOKEN DIAL v0.7.0", AB_CARD_RIGHT,
                       ab_y_baseline(AV_FACE_MONO, AB_VERSION_PX,
                                     AB_TITLE_BASELINE),
                       AV_COL_ASH);
}

static void ab_draw_hint(av_ui_lang_t lang)
{
    if (lang == AV_LANG_ZH) {
        av_text_draw_centered(AV_FACE_CJK, AB_HINT_PX, 0,
                              "点击/滑动: 返回", AV_CX, AB_HINT_Y,
                              AV_COL_ASH);
    } else {
        av_text_draw_centered(AV_FACE_MONO, AB_HINT_PX, AB_HINT_TRACK,
                              "TAP / SWIPE: BACK", AV_CX, AB_HINT_Y,
                              AV_COL_ASH);
    }
}

/* ------------------------------------------------------------------------- */
/* Privacy card                                                              */
/* ------------------------------------------------------------------------- */
/* Restrained accent breathing: triangle 0..30..0 over 60 ticks; fixed at the
 * midpoint (15) when reduce_motion is set. Same curve as the hub selection. */
static void ab_breath_alphas(bool reduce_motion, uint32_t tick,
                             Color *bar, Color *glow)
{
    unsigned p = 15u;
    if (!reduce_motion) {
        uint32_t ph = tick % (uint32_t)AB_BREATH_TICKS;
        p = (ph < (uint32_t)AB_BREATH_HALF)
                ? (unsigned)ph
                : (unsigned)(AB_BREATH_TICKS - ph);
    }
    *bar = ab_alpha(AV_COL_SIGNAL, 176u + (79u * p + 15u) / 30u);
    *glow = ab_alpha(AV_COL_SIGNAL, 22u + (26u * p + 15u) / 30u);
}

static void ab_draw_privacy_card(av_ui_lang_t lang, uint32_t tick,
                                 bool reduce_motion)
{
    const float x = (float)AB_CARD_X;
    const float y = (float)AB_PRIV_Y;
    const float w = (float)AB_CARD_W;
    const float h = (float)AB_PRIV_H;

    av_draw_round_rect_gradient_v(x, y, w, h, (float)AB_CARD_RADIUS,
                                  AV_COL_CARBON, AV_COL_CARD);
    av_draw_round_rect_stroke(x, y, w, h, (float)AB_CARD_RADIUS, 1.0f,
                              AV_COL_DIVIDER);

    /* Signal accent bar + faint halo behind it. */
    Color bar;
    Color glow;
    ab_breath_alphas(reduce_motion, tick, &bar, &glow);
    const float bar_h = (float)(AB_PRIV_H - 2 * AB_PRIV_BAR_INSET);
    const float bx = (float)AB_PRIV_BAR_X;
    const float cy = y + h * 0.5f;
    av_draw_circle_glow(bx + (float)AB_PRIV_BAR_W * 0.5f, cy,
                        AB_PRIV_GLOW_RADIUS, AB_PRIV_GLOW_HALO, glow);
    av_draw_round_rect_fill(bx, cy - bar_h * 0.5f, (float)AB_PRIV_BAR_W,
                            bar_h, (float)AB_PRIV_BAR_RADIUS, bar);

    const int tx = AB_TEXT_X;
    const int max_w = AB_TEXT_RIGHT - AB_TEXT_X;
    if (lang == AV_LANG_ZH) {
        const char *line1 = "额度在这里，";
        const char *line2 = "凭证留在主机。";
        int px = ab_pick_pair_size(kPrivZhSizes,
                                   (int)(sizeof(kPrivZhSizes) /
                                         sizeof(kPrivZhSizes[0])),
                                   AV_FACE_CJK, 0, line1, line2, max_w);
        int lh = ab_line_height(AV_FACE_CJK, px);
        int top = AB_PRIV_Y + (AB_PRIV_H - lh * 2) / 2;
        av_text_draw(AV_FACE_CJK, px, 0, line1, tx, top, AV_COL_BONE);
        av_text_draw(AV_FACE_CJK, px, 0, line2, tx, top + lh, AV_COL_ASH);
    } else {
        const char *line1 = "QUOTA HERE.";
        const char *line2 = "CREDENTIALS STAY HOME.";
        int px = ab_pick_pair_size(kPrivEnSizes,
                                   (int)(sizeof(kPrivEnSizes) /
                                         sizeof(kPrivEnSizes[0])),
                                   AV_FACE_DISPLAY_BOLD, 1, line1, line2,
                                   max_w);
        int lh = ab_line_height(AV_FACE_DISPLAY_BOLD, px);
        int top = AB_PRIV_Y + (AB_PRIV_H - lh * 2) / 2;
        av_text_draw(AV_FACE_DISPLAY_BOLD, px, 1, line1, tx, top,
                     AV_COL_BONE);
        av_text_draw(AV_FACE_DISPLAY_BOLD, px, 1, line2, tx, top + lh,
                     AV_COL_ASH);
    }
}

/* ------------------------------------------------------------------------- */
/* Gesture guide card                                                        */
/* ------------------------------------------------------------------------- */
static void ab_draw_guide_header(av_ui_lang_t lang)
{
    const int max_w = AB_TEXT_RIGHT - AB_TEXT_X;
    if (lang == AV_LANG_ZH) {
        const char *head = "点击 · 滑动 · 长按";
        int n = (int)(sizeof(kHeaderZhSizes) / sizeof(kHeaderZhSizes[0]));
        int px = ab_pick_size(kHeaderZhSizes, n, AV_FACE_CJK, 0, head,
                              max_w);
        av_text_draw(AV_FACE_CJK, px, 0, head, AB_TEXT_X,
                     ab_y_center_line(AV_FACE_CJK, px,
                                      AB_GUIDE_HEADER_CY),
                     AV_COL_BONE);
    } else {
        const char *head = "GESTURE GUIDE";
        int n = (int)(sizeof(kHeaderEnSizes) / sizeof(kHeaderEnSizes[0]));
        int px = ab_pick_size(kHeaderEnSizes, n,
                              AV_FACE_DISPLAY_BOLD, 1, head, max_w);
        av_text_draw(AV_FACE_DISPLAY_BOLD, px, 1, head, AB_TEXT_X,
                     ab_y_center_line(AV_FACE_DISPLAY_BOLD, px,
                                      AB_GUIDE_HEADER_CY),
                     AV_COL_BONE);
    }
}

static void ab_draw_guide_row(int index, av_ui_lang_t lang)
{
    const int slot_top = AB_SLOTS_Y0 + index * AB_SLOT_H;
    const int cy = slot_top + AB_SLOT_H / 2;
    const ab_row_t *row = &kRows[index];

    if (index > 0) {
        av_draw_rect_aa((float)AB_DIVIDER_X, (float)slot_top,
                        (float)(AB_DIVIDER_RIGHT - AB_DIVIDER_X), 1.0f,
                        AV_COL_DIVIDER);
    }

    /* Outlined context pill with Mono tag centred inside. */
    const int pill_y = cy - AB_PILL_H / 2;
    av_draw_round_rect_stroke((float)AB_PILL_X, (float)pill_y,
                              (float)AB_PILL_W, (float)AB_PILL_H,
                              (float)AB_PILL_RADIUS, 1.0f, AV_COL_DIVIDER);
    av_text_draw_centered(AV_FACE_MONO, AB_TAG_PX, AB_TAG_TRACK, row->tag,
                          AB_PILL_TEXT_CX,
                          ab_y_center_line(AV_FACE_MONO, AB_TAG_PX, cy),
                          AV_COL_ASH);

    /* Mapping lines: pick one size that fits every line in the row. */
    const char *lines[2];
    av_font_face_t face;
    int px;
    if (lang == AV_LANG_ZH) {
        lines[0] = row->zh[0];
        lines[1] = row->zh[1];
        face = AV_FACE_CJK;
        px = ab_pick_pair_size(kRowZhSizes,
                               (int)(sizeof(kRowZhSizes) /
                                     sizeof(kRowZhSizes[0])),
                               face, 0, lines[0], lines[1], AB_MAP_MAX_W);
    } else {
        lines[0] = row->en[0];
        lines[1] = row->en[1];
        face = AV_FACE_MONO;
        px = ab_pick_pair_size(kRowEnSizes,
                               (int)(sizeof(kRowEnSizes) /
                                     sizeof(kRowEnSizes[0])),
                               face, 0, lines[0], lines[1], AB_MAP_MAX_W);
    }

    const int lh = ab_line_height(face, px);
    const int line_count = lines[1] ? 2 : 1;
    const int top = cy - (line_count * lh) / 2;
    for (int i = 0; i < line_count; ++i) {
        av_text_draw(face, px, 0, lines[i], AB_MAP_X, top + i * lh,
                     AV_COL_BONE);
    }
}

static void ab_draw_guide_card(av_ui_lang_t lang)
{
    const float x = (float)AB_CARD_X;
    const float y = (float)AB_GUIDE_Y;
    const float w = (float)AB_CARD_W;
    const float h = (float)AB_GUIDE_H;

    av_draw_round_rect_gradient_v(x, y, w, h, (float)AB_CARD_RADIUS,
                                  AV_COL_CARBON, AV_COL_CARD);
    av_draw_round_rect_stroke(x, y, w, h, (float)AB_CARD_RADIUS, 1.0f,
                              AV_COL_DIVIDER);

    ab_draw_guide_header(lang);

    av_draw_rect_aa((float)AB_DIVIDER_X, (float)AB_GUIDE_DIVIDER_Y,
                    (float)(AB_DIVIDER_RIGHT - AB_DIVIDER_X), 1.0f,
                    AV_COL_DIVIDER);

    for (int i = 0; i < AB_SLOT_COUNT; ++i) {
        ab_draw_guide_row(i, lang);
    }
}

/* ------------------------------------------------------------------------- */
/* Public entry                                                              */
/* ------------------------------------------------------------------------- */
void av_about_draw(const av_ui_state_t *ui, uint32_t tick)
{
    av_ui_state_t fallback;
    if (!ui) {
        av_ui_state_init(&fallback);
        ui = &fallback;
    }

    const av_ui_lang_t lang =
        (ui->lang == AV_LANG_ZH) ? AV_LANG_ZH : AV_LANG_EN;
    const bool reduce_motion = ui->reduce_motion;

    ClearBackground(AV_COL_VOID);
    ab_draw_top_bar(ui->live, tick, reduce_motion);
    ab_draw_title(lang);
    ab_draw_privacy_card(lang, tick, reduce_motion);
    ab_draw_guide_card(lang);
    ab_draw_hint(lang);
}
