// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.3 secondary screens.
 *
 *   - PULSE detail: provider, hero remaining quota, 5H/WK window cards.
 *   - COMMAND DECK hub: six setting rows with a highlighted selection.
 *
 * Each entry point owns the full 480x480 frame (ClearBackground) and draws
 * only through av_font / av_draw / av_theme. No heap allocation is used.
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "av_secondary.h"
#include "av_draw.h"
#include "av_font.h"
#include "av_theme.h"

/* UTF-8 glyphs provided by the firmware font atlas. */
#define AV_GLYPH_APPROX "\xE2\x89\x88" /* U+2248 almost equal to */
#define AV_GLYPH_DOT    "\xC2\xB7"     /* U+00B7 middle dot */

/* ------------------------------------------------------------------------- */
/* Layout (480x480). Content stays inside x 24..456 / y 20..460; the footer  */
/* hint at y=456 mirrors av_main_screen.c (ink ends at y=468).               */
/* ------------------------------------------------------------------------- */
enum {
    /* Shared chrome (mirrors av_main_screen.c). */
    TOPBAR_X = 34,
    TOPBAR_RIGHT = 446,
    TOPBAR_Y = 40,
    TOPBAR_PX = 16,
    TOPBAR_TRACK = 1,
    HINT_Y = 456,
    HINT_PX = 12,
    HINT_TRACK = 1,

    /* PULSE detail. */
    PULSE_MARGIN = 34,
    PULSE_CONTENT_W = 412, /* x 34..446 */
    PULSE_TITLE_BASE = 97,
    PULSE_TITLE_PX = 32,
    PULSE_PROVIDER_PX = 16,
    PULSE_DIVIDER_Y = 114,
    PULSE_HERO_BASE = 192,
    PULSE_HERO_PX = 88,
    PULSE_PCT_PX = 36,
    PULSE_LEFT_BASE = 212,
    PULSE_LEFT_PX = 14,
    PULSE_STATUS_BASE = 242,
    PULSE_STATUS_PX = 28,
    PULSE_CHIP_H = 36,
    PULSE_CHIP_PX = 20,
    PULSE_CHIP_PAD = 18,
    PULSE_CHIP_TRACK = 1,
    PULSE_CARD_Y1 = 254,
    PULSE_CARD_Y2 = 348,
    PULSE_CARD_H = 86,
    PULSE_CARD_RADIUS = 10,
    PULSE_CARD_PAD = 18,

    /* COMMAND DECK hub. */
    HUB_MARGIN = 28,
    HUB_ROW_W = 424, /* x 28..452 */
    HUB_ROW_H = 48,
    HUB_ROW_GAP = 6,
    HUB_ROW_Y0 = 114,
    HUB_ROW_RADIUS = 10,
    HUB_TITLE_BASE = 94,
    HUB_TITLE_PX = 28,
    HUB_LABEL_PX = 22,
    HUB_INDEX_PX = 12,
    HUB_SUMMARY_PX = 14
};

/* ------------------------------------------------------------------------- */
/* Typography helpers                                                        */
/* ------------------------------------------------------------------------- */
static int clamp_int(int value, int lo, int hi)
{
    if (value < lo) {
        return lo;
    }
    if (value > hi) {
        return hi;
    }
    return value;
}

static int font_line_h(av_font_face_t face, int px)
{
    int h = av_font_line_height(face, px);
    return h > 0 ? h : px;
}

static int font_cap_h(av_font_face_t face, int px)
{
    int h = av_font_cap_height(face, px);
    return h > 0 ? h : px;
}

/* av_font positions glyphs by line-box top and only exposes line/cap height,
 * so the baseline offset is derived from the fixed OFL faces' ascent ratios
 * (Rajdhani ~72.5% of its line box, JetBrains Mono ~76.5%). This keeps mixed
 * faces on an exact shared baseline without touching the font tables. */
static int font_ascent(av_font_face_t face, int px)
{
    int lh = font_line_h(face, px);
    if (face == AV_FACE_MONO) {
        return (lh * 765 + 500) / 1000;
    }
    return (lh * 725 + 500) / 1000;
}

static int y_for_baseline(av_font_face_t face, int px, int baseline)
{
    return baseline - font_ascent(face, px);
}

static int y_for_cap_center(av_font_face_t face, int px, int center_y)
{
    return center_y + font_cap_h(face, px) / 2 - font_ascent(face, px);
}

/* ------------------------------------------------------------------------- */
/* Shared chrome                                                             */
/* ------------------------------------------------------------------------- */
static void draw_top_bar(void)
{
    const int px = TOPBAR_PX;
    const int track = TOPBAR_TRACK;

    const char *left = "TOKEN DIAL // 01";
    av_text_draw(AV_FACE_MONO, px, track, left, TOPBAR_X, TOPBAR_Y, AV_COL_BONE);

    /* Fixed milestone label: this build always renders demo data. */
    const char *right = "DEMO";
    int rw = av_text_measure(AV_FACE_MONO, px, track, right);
    int rx = TOPBAR_RIGHT - rw;
    av_text_draw(AV_FACE_MONO, px, track, right, rx, TOPBAR_Y, AV_COL_SYNC);

    float dot_r = 4.5f;
    float dot_x = (float)rx - 11.0f;
    float dot_y = (float)TOPBAR_Y + (float)font_line_h(AV_FACE_MONO, px) * 0.5f;
    av_draw_disc(dot_x, dot_y, dot_r, AV_COL_SYNC);
}

static void draw_hint(const char *text)
{
    av_text_draw_centered(AV_FACE_MONO, HINT_PX, HINT_TRACK, text, AV_CX, HINT_Y, AV_COL_ASH);
}

/* ------------------------------------------------------------------------- */
/* Visual state (aligned with the main dial's colour channels)               */
/* ------------------------------------------------------------------------- */
typedef enum {
    VIS_NORMAL = 0,
    VIS_PACE,
    VIS_WARN80,
    VIS_CRIT95,
    VIS_OVER,
    VIS_STALE,
    VIS_OFFLINE,
    VIS_UNPAIRED
} av_vis_t;

static av_vis_t classify_view(const av_game_view_t *view)
{
    /* Missing/unpaired data always wins, matching the main dial. */
    if (view->phase == AV_PHASE_UNPAIRED || view->hero_left_pct < 0) {
        return VIS_UNPAIRED;
    }
    switch (view->phase) {
    case AV_PHASE_NORMAL:
    case AV_PHASE_DEMO:
        return VIS_NORMAL;
    case AV_PHASE_PACE:
        return VIS_PACE;
    case AV_PHASE_WARN80:
        return VIS_WARN80;
    case AV_PHASE_CRIT95:
        return VIS_CRIT95;
    case AV_PHASE_OVER:
        return VIS_OVER;
    case AV_PHASE_STALE:
        return VIS_STALE;
    case AV_PHASE_OFFLINE:
        return VIS_OFFLINE;
    case AV_PHASE_UNPAIRED:
    default:
        return VIS_UNPAIRED;
    }
}

typedef struct {
    Color accent;     /* pulse dot / state colour */
    Color digit;      /* hero digits */
    Color percent;    /* hero "%" suffix */
    Color eta;        /* OUT / AGE status line */
    Color chip;       /* chip border or solid fill */
    Color chip_fill;
    Color chip_text;
    Color card_value;
    Color card_label;
    Color card_bar;
    Color card_clock;
    bool chip_solid;
} av_vis_style_t;

static av_vis_style_t style_for(av_vis_t vis)
{
    switch (vis) {
    case VIS_PACE:
        return (av_vis_style_t) {
            .accent = AV_COL_CAUTION, .digit = AV_COL_BONE, .percent = AV_COL_CAUTION,
            .eta = AV_COL_CAUTION, .chip = AV_COL_CAUTION, .chip_fill = AV_COL_CARBON,
            .chip_text = AV_COL_CAUTION, .card_value = AV_COL_BONE,
            .card_label = AV_COL_CAUTION, .card_bar = AV_COL_CAUTION,
            .card_clock = AV_COL_BONE
        };
    case VIS_WARN80:
        return (av_vis_style_t) {
            .accent = AV_COL_CAUTION, .digit = AV_COL_BONE, .percent = AV_COL_CAUTION,
            .eta = AV_COL_CAUTION, .chip = AV_COL_CAUTION, .chip_fill = AV_COL_CAUTION,
            .chip_text = AV_COL_VOID, .card_value = AV_COL_BONE,
            .card_label = AV_COL_CAUTION, .card_bar = AV_COL_CAUTION,
            .card_clock = AV_COL_BONE, .chip_solid = true
        };
    case VIS_CRIT95:
        return (av_vis_style_t) {
            .accent = AV_COL_CRITICAL, .digit = AV_COL_BONE, .percent = AV_COL_CRITICAL,
            .eta = AV_COL_CRITICAL, .chip = AV_COL_CRITICAL, .chip_fill = AV_COL_CRITICAL,
            .chip_text = AV_COL_VOID, .card_value = AV_COL_BONE,
            .card_label = AV_COL_CRITICAL, .card_bar = AV_COL_CRITICAL,
            .card_clock = AV_COL_BONE, .chip_solid = true
        };
    case VIS_OVER:
        return (av_vis_style_t) {
            .accent = AV_COL_OVER, .digit = AV_COL_OVER, .percent = AV_COL_OVER,
            .eta = AV_COL_OVER, .chip = AV_COL_OVER, .chip_fill = AV_COL_OVER,
            .chip_text = AV_COL_VOID, .card_value = AV_COL_BONE,
            .card_label = AV_COL_OVER, .card_bar = AV_COL_DIM_BONE,
            .card_clock = AV_COL_BONE, .chip_solid = true
        };
    case VIS_STALE:
    case VIS_OFFLINE:
        return (av_vis_style_t) {
            .accent = AV_COL_ASH, .digit = AV_COL_DIM_BONE, .percent = AV_COL_DIM_BONE,
            .eta = AV_COL_ASH, .chip = AV_COL_ASH, .chip_fill = AV_COL_CARBON,
            .chip_text = AV_COL_ASH, .card_value = AV_COL_DIM_BONE,
            .card_label = AV_COL_ASH, .card_bar = AV_COL_WEEK_DIM,
            .card_clock = AV_COL_ASH
        };
    case VIS_UNPAIRED:
        return (av_vis_style_t) {
            .accent = AV_COL_SYNC, .digit = AV_COL_ASH, .percent = AV_COL_ASH,
            .eta = AV_COL_ASH, .chip = AV_COL_SYNC, .chip_fill = AV_COL_CARBON,
            .chip_text = AV_COL_SYNC, .card_value = AV_COL_ASH,
            .card_label = AV_COL_ASH, .card_bar = AV_COL_ASH,
            .card_clock = AV_COL_ASH
        };
    case VIS_NORMAL:
    default:
        return (av_vis_style_t) {
            .accent = AV_COL_SIGNAL, .digit = AV_COL_BONE, .percent = AV_COL_SIGNAL,
            .eta = AV_COL_BONE, .chip = AV_COL_SIGNAL, .chip_fill = AV_COL_CARBON,
            .chip_text = AV_COL_SIGNAL, .card_value = AV_COL_BONE,
            .card_label = AV_COL_SIGNAL, .card_bar = AV_COL_SIGNAL,
            .card_clock = AV_COL_BONE
        };
    }
}

/* ------------------------------------------------------------------------- */
/* PULSE detail                                                              */
/* ------------------------------------------------------------------------- */
/* Bounded copy of a model ASCII field; non-printable bytes become spaces and
 * trailing spaces are trimmed. Always NUL-terminates. */
static void copy_ascii_field(char *dst, size_t cap, const char *src, size_t max_src)
{
    size_t n = 0;
    if (!dst || cap == 0) {
        return;
    }
    if (src) {
        while (n < max_src && n + 1 < cap && src[n] != '\0') {
            unsigned char ch = (unsigned char)src[n];
            dst[n] = (ch >= 32 && ch <= 126) ? (char)ch : ' ';
            ++n;
        }
    }
    while (n > 0 && dst[n - 1] == ' ') {
        --n;
    }
    dst[n] = '\0';
}

static void copy_clock(char *dst, size_t cap, const char *src, size_t max_src)
{
    copy_ascii_field(dst, cap, src, max_src);
    if (dst[0] == '\0') {
        snprintf(dst, cap, "%s", "--:--");
    }
}

static const char *pulse_chip_text(const av_game_view_t *view, av_vis_t vis,
                                   char *buf, size_t cap)
{
    if (vis == VIS_UNPAIRED) {
        return "UNPAIRED";
    }
    if (vis == VIS_STALE || vis == VIS_OFFLINE) {
        const char *base = (vis == VIS_STALE) ? "STALE" : "OFFLINE";
        int age = clamp_int(view->age_minutes, 0, 999);
        if (age > 0) {
            snprintf(buf, cap, "%s " AV_GLYPH_DOT " %dm", base, age);
            return buf;
        }
        return base;
    }
    const char *label = av_phase_chip(view->phase);
    if (label && *label) {
        return label;
    }
    return "CRUISE";
}

static void draw_pulse_chip(int right_x, int center_y, const char *text,
                            const av_vis_style_t *style)
{
    const int px = PULSE_CHIP_PX;
    const int track = PULSE_CHIP_TRACK;
    int text_w = av_text_measure(AV_FACE_DISPLAY_BOLD, px, track, text);
    int w = text_w + PULSE_CHIP_PAD * 2;
    int x = right_x - w;
    if (x < PULSE_MARGIN) {
        x = PULSE_MARGIN;
    }
    int y = center_y - PULSE_CHIP_H / 2;
    float fx = (float)x;
    float fy = (float)y;
    float fw = (float)w;
    float fh = (float)PULSE_CHIP_H;
    float radius = fh * 0.5f;

    if (style->chip_solid) {
        av_draw_round_rect_fill(fx, fy, fw, fh, radius, style->chip_fill);
    } else {
        av_draw_round_rect_fill(fx, fy, fw, fh, radius, style->chip_fill);
        av_draw_round_rect_stroke(fx + 1.0f, fy + 1.0f, fw - 2.0f, fh - 2.0f,
                                  radius - 1.0f, 2.0f, style->chip);
    }
    av_text_draw_centered(AV_FACE_DISPLAY_BOLD, px, track, text, x + w / 2,
                          y_for_cap_center(AV_FACE_DISPLAY_BOLD, px, center_y),
                          style->chip_text);
}

static void draw_pulse_header(const av_game_view_t *view, const av_vis_style_t *style,
                              const char *chip_text)
{
    const int base = PULSE_TITLE_BASE;
    int tx = PULSE_MARGIN;

    av_text_draw(AV_FACE_DISPLAY_BOLD, PULSE_TITLE_PX, 0, "PULSE", tx,
                 y_for_baseline(AV_FACE_DISPLAY_BOLD, PULSE_TITLE_PX, base), AV_COL_BONE);
    tx += av_text_measure(AV_FACE_DISPLAY_BOLD, PULSE_TITLE_PX, 0, "PULSE") + 10;
    av_text_draw(AV_FACE_MONO, PULSE_PROVIDER_PX, 0, "//", tx,
                 y_for_baseline(AV_FACE_MONO, PULSE_PROVIDER_PX, base), AV_COL_WEEK_DIM);
    tx += av_text_measure(AV_FACE_MONO, PULSE_PROVIDER_PX, 0, "//") + 8;

    const char *provider = av_source_label(view->provider);
    if (!provider || !*provider) {
        provider = "SOURCE";
    }
    av_text_draw(AV_FACE_MONO, PULSE_PROVIDER_PX, 1, provider, tx,
                 y_for_baseline(AV_FACE_MONO, PULSE_PROVIDER_PX, base), AV_COL_ASH);

    int cap_center = base - font_cap_h(AV_FACE_DISPLAY_BOLD, PULSE_TITLE_PX) / 2;
    draw_pulse_chip(PULSE_MARGIN + PULSE_CONTENT_W, cap_center, chip_text, style);
}

static void draw_pulse_hero(const av_game_view_t *view, const av_vis_style_t *style)
{
    const int base = PULSE_HERO_BASE;
    if (view->hero_left_pct < 0) {
        av_text_draw_centered(AV_FACE_DISPLAY_BOLD, PULSE_HERO_PX, 0, "--", AV_CX,
                              y_for_baseline(AV_FACE_DISPLAY_BOLD, PULSE_HERO_PX, base),
                              style->digit);
        return;
    }

    int pct = clamp_int(view->hero_left_pct, 0, 100);
    char num[8];
    snprintf(num, sizeof(num), "%d", pct);
    int num_w = av_text_measure(AV_FACE_DISPLAY_BOLD, PULSE_HERO_PX, 0, num);
    int pct_w = av_text_measure(AV_FACE_DISPLAY_BOLD, PULSE_PCT_PX, 0, "%");
    const int gap = 6;
    int total = num_w + gap + pct_w;
    int x = AV_CX - total / 2;
    if (x < PULSE_MARGIN) {
        x = PULSE_MARGIN;
    }
    av_text_draw(AV_FACE_DISPLAY_BOLD, PULSE_HERO_PX, 0, num, x,
                 y_for_baseline(AV_FACE_DISPLAY_BOLD, PULSE_HERO_PX, base), style->digit);
    av_text_draw(AV_FACE_DISPLAY_BOLD, PULSE_PCT_PX, 0, "%", x + num_w + gap,
                 y_for_baseline(AV_FACE_DISPLAY_BOLD, PULSE_PCT_PX, base), style->percent);
}

static void draw_pulse_left(const av_vis_style_t *style, uint32_t tick)
{
    const int px = PULSE_LEFT_PX;
    const int track = 2;
    int w = av_text_measure(AV_FACE_MONO, px, track, "LEFT");
    int cy = PULSE_LEFT_BASE - font_cap_h(AV_FACE_MONO, px) / 2;

    /* Restrained breathing dot: 3 s period (90 ticks at 30 Hz). */
    uint32_t ph = tick % 90u;
    int tri = ph < 45u ? (int)ph : (int)(90u - ph); /* 0..45 */
    float radius = 2.4f + (0.9f * (float)tri) / 45.0f;
    float dot_x = (float)(AV_CX - w / 2 - 12);
    av_draw_disc(dot_x, (float)cy, radius, style->accent);

    av_text_draw_centered(AV_FACE_MONO, px, track, "LEFT", AV_CX,
                          y_for_baseline(AV_FACE_MONO, px, PULSE_LEFT_BASE), AV_COL_ASH);
}

static void draw_pulse_status(const av_game_view_t *view, av_vis_t vis,
                              const av_vis_style_t *style)
{
    const int base = PULSE_STATUS_BASE;
    const int px = PULSE_STATUS_PX;
    const int track = 1;
    if (view->hero_left_pct < 0 || vis == VIS_UNPAIRED) {
        av_text_draw_centered(AV_FACE_DISPLAY_BOLD, px, track, "PAIR TO START", AV_CX,
                              y_for_baseline(AV_FACE_DISPLAY_BOLD, px, base),
                              AV_COL_SYNC);
        return;
    }
    if (view->overage_pct > 0) {
        char over[24];
        snprintf(over, sizeof(over), "OVER +%d%%", clamp_int(view->overage_pct, 0, 999));
        av_text_draw_centered(AV_FACE_DISPLAY_BOLD, px, track, over, AV_CX,
                              y_for_baseline(AV_FACE_DISPLAY_BOLD, px, base),
                              AV_COL_OVER);
        return;
    }
    if (vis == VIS_OVER) {
        av_text_draw_centered(AV_FACE_DISPLAY_BOLD, px, track, "OVER", AV_CX,
                              y_for_baseline(AV_FACE_DISPLAY_BOLD, px, base),
                              AV_COL_OVER);
        return;
    }

    const int y = y_for_baseline(AV_FACE_DISPLAY, px, base);
    bool has_eta = view->eta_minutes >= 0;
    bool has_age = view->age_minutes > 0;
    if (!has_eta) {
        char age_text[24];
        const char *text = "OUT --";
        if (has_age) {
            snprintf(age_text, sizeof(age_text), "AGE %dm",
                     clamp_int(view->age_minutes, 0, 999));
            text = age_text;
        }
        av_text_draw_centered(AV_FACE_DISPLAY, px, track, text, AV_CX, y, AV_COL_ASH);
        return;
    }

    /* Two-tone ETA row (ash prefix, state-coloured value) like the main dial. */
    char value[16];
    snprintf(value, sizeof(value), "%dm", clamp_int(view->eta_minutes, 0, 9999));
    char suffix[32];
    suffix[0] = '\0';
    if (has_age) {
        snprintf(suffix, sizeof(suffix), " " AV_GLYPH_DOT " AGE %dm",
                 clamp_int(view->age_minutes, 0, 999));
    }
    const char *prefix = "OUT " AV_GLYPH_APPROX " ";
    int w_pre = av_text_measure(AV_FACE_DISPLAY, px, track, prefix);
    int w_val = av_text_measure(AV_FACE_DISPLAY, px, track, value);
    int w_suf = has_age ? av_text_measure(AV_FACE_DISPLAY, px, track, suffix) : 0;
    int x = AV_CX - (w_pre + w_val + w_suf) / 2;
    av_text_draw(AV_FACE_DISPLAY, px, track, prefix, x, y, AV_COL_ASH);
    av_text_draw(AV_FACE_DISPLAY, px, track, value, x + w_pre, y, style->eta);
    if (has_age) {
        av_text_draw(AV_FACE_DISPLAY, px, track, suffix, x + w_pre + w_val, y, AV_COL_ASH);
    }
}

typedef struct {
    const char *tag;    /* "5H" / "WK" */
    const char *subtag; /* "WINDOW" / "WEEKLY" */
    char value[8];      /* "64%" / "--" */
    int pct;            /* 0..100 fill, -1 = no fill */
    char clock[20];     /* reset clock, ASCII */
    Color value_color;
    Color label_color;
    Color bar_color;
    Color clock_color;
} pulse_card_t;

static void draw_pulse_card(int y, const pulse_card_t *card)
{
    const int x = PULSE_MARGIN;
    const int w = PULSE_CONTENT_W;
    const int h = PULSE_CARD_H;
    const float radius = (float)PULSE_CARD_RADIUS;
    av_draw_round_rect_fill((float)x, (float)y, (float)w, (float)h, radius, AV_COL_CARD);
    av_draw_round_rect_stroke((float)x, (float)y, (float)w, (float)h, radius, 1.0f, AV_COL_DIVIDER);

    int inner_x = x + PULSE_CARD_PAD;
    int inner_r = x + w - PULSE_CARD_PAD;
    int base1 = y + 34;
    int base2 = y + 72;

    int tag_w = av_text_measure(AV_FACE_MONO, 14, 1, card->tag);
    av_text_draw(AV_FACE_MONO, 14, 1, card->tag, inner_x,
                 y_for_baseline(AV_FACE_MONO, 14, base1), card->label_color);
    if (card->subtag && *card->subtag) {
        av_text_draw(AV_FACE_MONO, 12, 1, card->subtag, inner_x + tag_w + 8,
                     y_for_baseline(AV_FACE_MONO, 12, base1), AV_COL_ASH);
    }
    av_text_draw_right(AV_FACE_DISPLAY_BOLD, 36, 0, card->value, inner_r,
                       y_for_baseline(AV_FACE_DISPLAY_BOLD, 36, base1), card->value_color);

    /* Optional 4 px progress bar. */
    int bar_x = inner_x;
    int bar_w = inner_r - inner_x;
    int bar_y = y + 46;
    av_draw_round_rect_fill((float)bar_x, (float)bar_y, (float)bar_w, 4.0f, 2.0f, AV_COL_TRACK);
    if (card->pct > 0) {
        int pct = clamp_int(card->pct, 0, 100);
        int fill_w = (bar_w * pct + 50) / 100;
        if (fill_w < 4) {
            fill_w = 4;
        }
        if (fill_w > bar_w) {
            fill_w = bar_w;
        }
        av_draw_round_rect_fill((float)bar_x, (float)bar_y, (float)fill_w, 4.0f, 2.0f,
                                card->bar_color);
    }

    int reset_y = y_for_baseline(AV_FACE_MONO, 14, base2);
    const char *label = "RESET";
    av_text_draw(AV_FACE_MONO, 14, 1, label, inner_x, reset_y, AV_COL_ASH);
    int clock_x = inner_x + av_text_measure(AV_FACE_MONO, 14, 1, label) + 8;
    av_text_draw(AV_FACE_MONO, 14, 1, card->clock, clock_x, reset_y, card->clock_color);
}

void av_pulse_draw(const av_game_view_t *view, uint32_t tick)
{
    av_game_view_t fallback;
    if (!view) {
        memset(&fallback, 0, sizeof(fallback));
        fallback.provider = AV_PROVIDER_CLAUDE;
        fallback.phase = AV_PHASE_UNPAIRED;
        fallback.demo = true;
        fallback.hero_left_pct = -1;
        fallback.eta_minutes = -1;
        memcpy(fallback.reset_clock, "--:--", 6);
        memcpy(fallback.week_reset_clock, "--:--", 6);
        view = &fallback;
    }

    ClearBackground(AV_COL_VOID);

    av_vis_t vis = classify_view(view);
    av_vis_style_t style = style_for(vis);

    draw_top_bar();

    char chip_buf[24];
    const char *chip_text = pulse_chip_text(view, vis, chip_buf, sizeof(chip_buf));
    draw_pulse_header(view, &style, chip_text);

    av_draw_rect_aa((float)PULSE_MARGIN, (float)PULSE_DIVIDER_Y,
                    (float)PULSE_CONTENT_W, 1.0f, AV_COL_DIVIDER);

    draw_pulse_hero(view, &style);
    draw_pulse_left(&style, tick);
    draw_pulse_status(view, vis, &style);

    pulse_card_t card5;
    memset(&card5, 0, sizeof(card5));
    card5.tag = "5H";
    card5.subtag = "WINDOW";
    bool has5 = view->hero_left_pct >= 0;
    if (has5) {
        snprintf(card5.value, sizeof(card5.value), "%d%%", clamp_int(view->hero_left_pct, 0, 100));
    } else {
        snprintf(card5.value, sizeof(card5.value), "--");
    }
    card5.pct = (has5 && vis != VIS_UNPAIRED) ? clamp_int(view->hero_left_pct, 0, 100) : -1;
    card5.value_color = (vis == VIS_OVER && has5) ? AV_COL_OVER : style.card_value;
    card5.label_color = style.card_label;
    card5.bar_color = style.card_bar;
    card5.clock_color = style.card_clock;
    copy_clock(card5.clock, sizeof(card5.clock), view->reset_clock, sizeof(view->reset_clock));

    pulse_card_t card_wk;
    memset(&card_wk, 0, sizeof(card_wk));
    card_wk.tag = "WK";
    card_wk.subtag = "WEEKLY";
    bool has_wk = vis != VIS_UNPAIRED;
    if (has_wk) {
        snprintf(card_wk.value, sizeof(card_wk.value), "%d%%",
                 clamp_int(view->week_left_pct, 0, 100));
    } else {
        snprintf(card_wk.value, sizeof(card_wk.value), "--");
    }
    card_wk.pct = has_wk ? clamp_int(view->week_left_pct, 0, 100) : -1;
    if (vis == VIS_OVER) {
        /* OVER dims the week channel exactly like the main dial. */
        card_wk.value_color = AV_COL_ASH;
        card_wk.label_color = AV_COL_ASH;
        card_wk.bar_color = AV_COL_DIM_BONE;
        card_wk.clock_color = AV_COL_ASH;
    } else {
        card_wk.value_color = style.card_value;
        card_wk.label_color = style.card_label;
        card_wk.bar_color = style.card_bar;
        card_wk.clock_color = style.card_clock;
    }
    copy_clock(card_wk.clock, sizeof(card_wk.clock), view->week_reset_clock,
               sizeof(view->week_reset_clock));

    draw_pulse_card(PULSE_CARD_Y1, &card5);
    draw_pulse_card(PULSE_CARD_Y2, &card_wk);

    draw_hint("TAP: BACK  " AV_GLYPH_DOT "  LONG PRESS: BACK");
}

/* ------------------------------------------------------------------------- */
/* COMMAND DECK hub                                                          */
/* ------------------------------------------------------------------------- */
static const char *const kHubLabels[AV_HUB_ROWS] = {
    "DISPLAY", "SOUND", "HAPTICS", "FOCUS", "SYSTEM", "PAIR DEVICE"
};

static const char *const kHubSummaries[AV_HUB_ROWS] = {
    "AUTO 60s", "OFF", "STD", "DND 22-08", "LANG EN", "UNPAIRED"
};

void av_hub_draw(int selected_row, uint32_t tick)
{
    ClearBackground(AV_COL_VOID);

    int row = selected_row % AV_HUB_ROWS;
    if (row < 0) {
        row += AV_HUB_ROWS;
    }

    draw_top_bar();

    /* Title: COMMAND DECK // SETTINGS */
    const int base = HUB_TITLE_BASE;
    int tx = HUB_MARGIN;
    av_text_draw(AV_FACE_DISPLAY_BOLD, HUB_TITLE_PX, 0, "COMMAND DECK", tx,
                 y_for_baseline(AV_FACE_DISPLAY_BOLD, HUB_TITLE_PX, base), AV_COL_BONE);
    tx += av_text_measure(AV_FACE_DISPLAY_BOLD, HUB_TITLE_PX, 0, "COMMAND DECK") + 10;
    av_text_draw(AV_FACE_MONO, 12, 1, "//", tx,
                 y_for_baseline(AV_FACE_MONO, 12, base), AV_COL_WEEK_DIM);
    tx += av_text_measure(AV_FACE_MONO, 12, 1, "//") + 8;
    av_text_draw(AV_FACE_MONO, 12, 1, "SETTINGS", tx,
                 y_for_baseline(AV_FACE_MONO, 12, base), AV_COL_ASH);

    /* Restrained 2 s selection pulse (60 ticks at 30 Hz). */
    uint32_t ph = tick % 60u;
    int tri = ph < 30u ? (int)ph : (int)(60u - ph); /* 0..30 */
    Color sel_bar = AV_COL_SIGNAL;
    sel_bar.a = (unsigned char)(176 + (79 * tri) / 30);
    Color sel_stroke = AV_COL_SIGNAL;
    sel_stroke.a = (unsigned char)(204 + (51 * tri) / 30);

    for (int i = 0; i < AV_HUB_ROWS; ++i) {
        int y = HUB_ROW_Y0 + i * (HUB_ROW_H + HUB_ROW_GAP);
        int cy = y + HUB_ROW_H / 2;
        bool selected = (i == row);
        float fx = (float)HUB_MARGIN;
        float fy = (float)y;
        float fw = (float)HUB_ROW_W;
        float fh = (float)HUB_ROW_H;
        float fr = (float)HUB_ROW_RADIUS;

        av_draw_round_rect_fill(fx, fy, fw, fh, fr, AV_COL_CARD);
        if (selected) {
            av_draw_round_rect_stroke(fx, fy, fw, fh, fr, 1.5f, sel_stroke);
            av_draw_round_rect_fill((float)(HUB_MARGIN + 12), (float)(y + 12), 4.0f, 24.0f,
                                    2.0f, sel_bar);
        } else {
            av_draw_round_rect_stroke(fx, fy, fw, fh, fr, 1.0f, AV_COL_DIVIDER);
            av_draw_round_rect_fill((float)(HUB_MARGIN + 12), (float)(y + 14), 4.0f, 20.0f,
                                    2.0f, AV_COL_TRACK);
        }

        char index[4];
        snprintf(index, sizeof(index), "%02d", i + 1);
        av_text_draw(AV_FACE_MONO, HUB_INDEX_PX, 1, index, HUB_MARGIN + 28,
                     y_for_cap_center(AV_FACE_MONO, HUB_INDEX_PX, cy),
                     selected ? AV_COL_SIGNAL : AV_COL_WEEK_DIM);
        av_text_draw(AV_FACE_DISPLAY_BOLD, HUB_LABEL_PX, 1, kHubLabels[i], HUB_MARGIN + 56,
                     y_for_cap_center(AV_FACE_DISPLAY_BOLD, HUB_LABEL_PX, cy),
                     selected ? AV_COL_BONE : AV_COL_DIM_BONE);
        av_text_draw_right(AV_FACE_MONO, HUB_SUMMARY_PX, 1, kHubSummaries[i],
                           HUB_MARGIN + HUB_ROW_W - 18,
                           y_for_cap_center(AV_FACE_MONO, HUB_SUMMARY_PX, cy),
                           selected ? AV_COL_BONE : AV_COL_ASH);
    }

    draw_hint("TAP: SELECT  " AV_GLYPH_DOT "  SWIPE UP: BACK");
}
