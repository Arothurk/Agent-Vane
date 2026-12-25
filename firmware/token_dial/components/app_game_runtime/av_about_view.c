// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v2.3 ABOUT / gesture guide screen.
 *
 * Full 480x480 frame, drawn in the shared chrome language of
 * av_hub_screen.c / av_detail_screen.c / av_main_screen.c:
 *
 *   - top bar: 2 px vector back chevron (42,45)->(34,53)->(42,61) in BONE
 *     (inside the CORE back hit zone [24,84] x [26,68]), brand
 *     "TOKEN DIAL // 01" (Mono 16, tracking 1, x=56, y_top=44, BONE) and the
 *     sync dot + LIVE/DEMO right-aligned to x=440, y_top=44 (white label,
 *     5.5 px signal/sync dot with the 2 s LIVE breathing loop; frozen at full
 *     alpha when ui->reduce_motion is set). Fixed semantic colors, not themed.
 *   - title row: "ABOUT" (DISPLAY_BOLD 32, baseline 96, x=34) or "关于"
 *     (CJK 32, line-box centred on y=85), with the version tag
 *     "TOKEN DIAL v2.3.0" (Mono 12, tracking 1, right 452, baseline 96, ASH).
 *   - privacy card (x=28, y=108, 424x84, r=10): CARBON->CARD vertical
 *     gradient + 1 px DIVIDER stroke, a 4 px accent bar at x=40 (h=52, r=2)
 *     using av_accent_color(ui->accent_theme) with a faint halo and a
 *     restrained 2 s breathing (60 ticks @30 Hz); halo and bar alpha freeze
 *     at the midpoint when reduce_motion is set. Two text lines at x=58:
 *       EN  "QUOTA HERE." (DISPLAY_BOLD 26, BONE) /
 *           "CREDENTIALS STAY HOME." (DISPLAY_BOLD 26, ASH)
 *       ZH  "额度在这里，" (CJK 26, BONE) / "凭证留在主机。" (CJK 26, ASH)
 *     Sizes step down the baked ladder if a line would exceed 376 px.
 *   - gesture guide card (x=28, y=202, 424x234, r=10): same gradient/stroke.
 *     Header "GESTURE GUIDE" (DISPLAY_BOLD 22, tracking 1) or
 *     "点击 · 滑动 · 长按" (CJK 20), centred on y=228, followed by a
 *     1 px divider at y=249. Four 44 px slots (y=254..430) separated by
 *     1 px dividers hold a 72x24 r=8 outlined context pill at x=58
 *     (MAIN / DETAIL / HUB / SUBPAGE, Mono 12 tracking 1, ASH) and the
 *     gesture mappings at x=140 (max width 294 px):
 *       MAIN     TAP: DETAIL · SWIPE: WINDOW / DOWN: HUB · HOLD: DETAIL
 *       DETAIL   TAP: TAB / WINDOW · DOWN: BACK
 *       HUB      TAP: OPEN · SWIPE: SELECT · ←: BACK
 *       SUBPAGE  TAP: ADJUST · SWIPE: ROW · ←: BACK
 *     EN mappings use Mono 13 (fallback 12); ZH mappings use CJK 16
 *     (fallback 14, 13, 12) and are vertically centred in the slot:
 *       MAIN     "点击: 详情 · 横滑: 窗口" / "下滑: 指令舱 · 长按: 详情"
 *       DETAIL   "点击: 标签 / 窗口 · 下滑: 返回"
 *       HUB      "点击: 打开 · 横滑: 选择 · ←: 返回"
 *       SUBPAGE  "点击: 调整 · 横滑: 行 · ←: 返回"
 *     Every non-ASCII character above comes from av_ui_cjk_strings.txt or
 *     one of the eight fixed symbols (· and U+2190 left arrow); the curved
 *     single-guillemet form is not in the baked face and is not used.
 *   - bottom hint (y_top=444, centred): "← / TAP: BACK" (Mono 12,
 *     tracking 1) or "← / 点击: 返回" (CJK 12), ASH.
 *
 * All ink stays inside the v0.8/v0.9 safety box [24,456] x [20,460].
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
    /* Shared chrome (mirrors av_hub_screen.c / av_detail_screen.c). */
    AB_BACK_X0 = 42,
    AB_BACK_JOIN_X = 34,
    AB_BACK_Y0 = 45,
    AB_BACK_CY = 53,
    AB_BACK_Y1 = 61,
    AB_BACK_W = 2,
    AB_TOPBAR_X = 56,      /* brand clears the back chevron */
    AB_TOPBAR_RIGHT = 440,
    AB_TOPBAR_Y = 44,
    AB_TOPBAR_PX = 16,
    AB_TOPBAR_TRACK = 1,

    AB_MARGIN = 28,
    AB_CARD_X = AB_MARGIN,
    AB_CARD_W = 424,
    AB_CARD_RIGHT = 452,
    AB_CARD_RADIUS = 12,
    AB_TEXT_X = 58,        /* card left + 30 (leaves room for the accent bar) */
    AB_TEXT_RIGHT = 434,   /* card right - 18 */
    AB_DIVIDER_X = 58,
    AB_DIVIDER_RIGHT = 434,

    AB_TITLE_X = 34,
    AB_TITLE_BASELINE = 96,
    AB_TITLE_PX = 32,
    AB_TITLE_CJK_PX = 32,
    AB_TITLE_CY = 85,      /* centres CJK 32 ink on the 32 px EN cap centre */
    AB_VERSION_PX = 12,
    AB_VERSION_TRACK = 1,

    /* Privacy card. */
    AB_PRIV_Y = 108,
    AB_PRIV_H = 84,
    AB_PRIV_BAR_X = 40,
    AB_PRIV_BAR_W = 4,
    AB_PRIV_BAR_INSET = 16, /* bar height = 84 - 2 * 16 = 52 */
    AB_PRIV_BAR_RADIUS = 2,

    /* Gesture guide card. */
    AB_GUIDE_Y = 202,
    AB_GUIDE_H = 234,
    AB_GUIDE_HEADER_CY = 228,
    AB_GUIDE_DIVIDER_Y = 249,
    AB_SLOTS_Y0 = 254,
    AB_SLOT_H = 44,
    AB_SLOT_COUNT = 4,     /* 254 + 4 * 44 = 430, card bottom 436 */
    AB_PILL_X = 58,
    AB_PILL_W = 72,
    AB_PILL_H = 24,
    AB_PILL_RADIUS = 8,
    AB_PILL_TEXT_CX = 94,  /* AB_PILL_X + AB_PILL_W / 2 */
    AB_MAP_X = 140,        /* pill right (130) + 10 */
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
static const int kPrivEnSizes[] = { 26, 24, 22, 20 };
static const int kPrivZhSizes[] = { 26, 24, 22, 20 };
static const int kHeaderEnSizes[] = { 22, 20, 18 };
static const int kHeaderZhSizes[] = { 20, 18, 16, 14 };
static const int kRowEnSizes[] = { 13, 12 };
static const int kRowZhSizes[] = { 16, 14, 13, 12 };

typedef struct {
    const char *tag;      /* context pill, branded and identical in both langs */
    const char *en[2];    /* up to two mapping lines, NULL terminated */
    const char *zh[2];
} ab_row_t;

/* EN lines are ASCII plus the fixed "·" and "←" symbols; ZH lines use only
 * characters from av_ui_cjk_strings.txt joined by the existing ASCII
 * separators and fixed symbols. */
static const ab_row_t kRows[AB_SLOT_COUNT] = {
    { "MAIN",
      { "TAP: DETAIL · SWIPE: WINDOW", "DOWN: HUB · HOLD: DETAIL" },
      { "点击: 详情 · 横滑: 窗口", "下滑: 指令舱 · 长按: 详情" } },
    { "DETAIL",
      { "TAP: TAB / WINDOW · DOWN: BACK", NULL },
      { "点击: 标签 / 窗口 · 下滑: 返回", NULL } },
    { "HUB",
      { "TAP: OPEN · SWIPE: SELECT · ←: BACK", NULL },
      { "点击: 打开 · 横滑: 选择 · ←: 返回", NULL } },
    { "SUBPAGE",
      { "TAP: ADJUST · SWIPE: ROW · ←: BACK", NULL },
      { "点击: 调整 · 横滑: 行 · ←: 返回", NULL } }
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
/* Shared chrome: back chevron, top bar, title row, bottom hint              */
/* ------------------------------------------------------------------------- */
static void ab_draw_back_chevron(void)
{
    /* Two 2 px round-capped segments share the join at (34,53). */
    av_draw_line_aa((float)AB_BACK_X0, (float)AB_BACK_Y0,
                    (float)AB_BACK_JOIN_X, (float)AB_BACK_CY,
                    (float)AB_BACK_W, AV_COL_BONE);
    av_draw_line_aa((float)AB_BACK_JOIN_X, (float)AB_BACK_CY,
                    (float)AB_BACK_X0, (float)AB_BACK_Y1,
                    (float)AB_BACK_W, AV_COL_BONE);
}

static void ab_draw_top_bar(bool live, bool stale, uint32_t tick, bool reduce_motion)
{
    const int px = AB_TOPBAR_PX;
    const int tracking = AB_TOPBAR_TRACK;
    const char *right = stale ? "STALE" : (live ? "LIVE" : "DEMO");
    const Color dot_base = stale ? AV_COL_CAUTION : (live ? AV_COL_SIGNAL : AV_COL_SYNC);

    ab_draw_back_chevron();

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
    unsigned halo_alpha = 44u;
    if (live && !stale) {
        unsigned dot_a = ab_live_dot_alpha(tick, reduce_motion);
        dot_col = ab_alpha(dot_col, dot_a);
        halo_alpha = 34u + (dot_a - (unsigned)AB_LIVE_DOT_ALPHA_MIN) * 18u /
                        (unsigned)(AB_LIVE_DOT_ALPHA_MAX - AB_LIVE_DOT_ALPHA_MIN);
    }
    av_draw_circle_glow(dot_x, dot_y, 5.5f, 11.5f,
                        ab_alpha(dot_base, halo_alpha));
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
                       "TOKEN DIAL v2.3.0", AB_CARD_RIGHT,
                       ab_y_baseline(AV_FACE_MONO, AB_VERSION_PX,
                                     AB_TITLE_BASELINE),
                       AV_COL_ASH);
}

static void ab_draw_hint(av_ui_lang_t lang)
{
    if (lang == AV_LANG_ZH) {
        av_text_draw_centered(AV_FACE_CJK, AB_HINT_PX, 0,
                              "← / 点击: 返回", AV_CX, AB_HINT_Y,
                              AV_COL_ASH);
    } else {
        av_text_draw_centered(AV_FACE_MONO, AB_HINT_PX, AB_HINT_TRACK,
                              "← / TAP: BACK", AV_CX, AB_HINT_Y,
                              AV_COL_ASH);
    }
}

/* ------------------------------------------------------------------------- */
/* Privacy card                                                              */
/* ------------------------------------------------------------------------- */
/* Restrained accent breathing: triangle 0..30..0 over 60 ticks; fixed at the
 * midpoint (15) when reduce_motion is set. Same curve as the hub selection. */
static void ab_breath_alphas(bool reduce_motion, uint32_t tick, Color accent,
                             Color *bar, Color *glow)
{
    unsigned p = 15u;
    if (!reduce_motion) {
        uint32_t ph = tick % (uint32_t)AB_BREATH_TICKS;
        p = (ph < (uint32_t)AB_BREATH_HALF)
                ? (unsigned)ph
                : (unsigned)(AB_BREATH_TICKS - ph);
    }
    *bar = ab_alpha(accent, 176u + (79u * p + 15u) / 30u);
    *glow = ab_alpha(accent, 22u + (26u * p + 15u) / 30u);
}

static void ab_draw_card_shell(float x, float y, float w, float h)
{
    av_draw_round_rect_gradient_v(x, y, w, h, (float)AB_CARD_RADIUS,
                                  AV_COL_SURFACE_TOP, AV_COL_SURFACE_BOT);
    av_draw_round_rect_stroke(x, y, w, h, (float)AB_CARD_RADIUS, 1.0f,
                              AV_COL_TRACK);
    float inset = (float)AB_CARD_RADIUS + 2.0f;
    av_draw_line_aa(x + inset, y + 1.5f, x + w - inset, y + 1.5f, 1.0f,
                    ab_alpha(AV_COL_HAIRLINE_BASE, 52u));
}

static void ab_draw_privacy_card(av_ui_lang_t lang, uint32_t tick,
                                 bool reduce_motion, Color accent)
{
    const float x = (float)AB_CARD_X;
    const float y = (float)AB_PRIV_Y;
    const float w = (float)AB_CARD_W;
    const float h = (float)AB_PRIV_H;

    ab_draw_card_shell(x, y, w, h);

    /* Theme accent bar + faint halo behind it. */
    Color bar;
    Color glow;
    ab_breath_alphas(reduce_motion, tick, accent, &bar, &glow);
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

    /* Outlined context pill with subtle chip fill + Mono tag centred inside. */
    const int pill_y = cy - AB_PILL_H / 2;
    av_draw_round_rect_gradient_v((float)AB_PILL_X, (float)pill_y,
                                  (float)AB_PILL_W, (float)AB_PILL_H,
                                  (float)AB_PILL_RADIUS,
                                  AV_COL_CHIP_TOP, AV_COL_CHIP_BOT);
    av_draw_round_rect_stroke((float)AB_PILL_X, (float)pill_y,
                              (float)AB_PILL_W, (float)AB_PILL_H,
                              (float)AB_PILL_RADIUS, 1.0f,
                              AV_COL_STROKE_SOFT);
    av_draw_line_aa((float)AB_PILL_X + 10.0f, (float)pill_y + 2.0f,
                    (float)(AB_PILL_X + AB_PILL_W) - 10.0f,
                    (float)pill_y + 2.0f, 1.0f,
                    ab_alpha(AV_COL_HAIRLINE_BASE, 58u));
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

    ab_draw_card_shell(x, y, w, h);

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
    const Color accent = av_accent_color(ui->accent_theme);

    ClearBackground(AV_COL_VOID);
    ab_draw_top_bar(ui->live, ui->stale, tick, reduce_motion);
    ab_draw_title(lang);
    ab_draw_privacy_card(lang, tick, reduce_motion, accent);
    ab_draw_guide_card(lang);
    ab_draw_hint(lang);
}
