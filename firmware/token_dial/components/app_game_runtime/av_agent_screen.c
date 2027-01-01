// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v1.0 AGENT DECK screen (AV_UI_AGENTS).
 *
 * Layout (480x480, ink inside [24,456] x [20,460]):
 *   - ClearBackground(AV_COL_VOID).
 *   - Shared top bar: 2 px BONE back chevron (42,45)->(34,53)->(42,61),
 *     brand "AGENT DECK // OPENCODE" (Mono 16 tr1 BONE, x=56, y_top=44), and
 *     right-aligned LIVE/DEMO (Mono 16 tr1 BONE, right=440) with a 5.5 px
 *     fixed semantic dot (SIGNAL breathing / SYNC static, never themed).
 *   - Subtitle "N ACTIVE · M SESSIONS" (Mono 13 tr1 ASH, x=28, y_top=66),
 *     N = running entries, M = total count.
 *   - Four card slots x=28..452, y=88/170/252/334, h=76, gap=6, radius 12
 *     (only the first count slots are drawn). Vertical gradient from
 *     AV_COL_CARBON->AV_COL_CARD; selected cards get a lifted gradient
 *     (token mix), a 2 px accent stroke and a 4 px x 44 accent left bar at
 *     x=32; unselected cards keep a 1 px TRACK stroke and a 28 px TRACK bar.
 *     Left status dot (r=3) centred at (42.5, row_y+19.5): running=accent,
 *     idle=ASH, attention=CAUTION, error=OVER (CORAL semantic red).
 *     Top line: 1bpp MSB-left title strip drawn with BONE at x=48,
 *     y=row_y+9 (max 320x20, ink x=48..367); entries without a usable
 *     bitmap show "SESSION n" (Mono 16 tr1 BONE, x=48, y_top=row_y+8).
 *     Right status label IDLE/RUNNING/ATTENTION/ERROR (Mono 12 tr0, right=440,
 *     y_top=row_y+10, same status color) starts at x>=377 so it never
 *     overlaps a maximum-width title strip.
 *     Second line "S{slot} · OPENCODE · {children_running} SUB · UPD HH:MM"
 *     (Mono 12 tr1 ASH, x=48, y_top=row_y+42; slot is the 1-based AI/voice
 *     target index mirrored by the voice overlay; time derived from entry
 *     updated_unix as UTC HH:MM via modulo 86400 arithmetic, no time API).
 *   - Empty state (count == 0): centered placeholder card x=28..452,
 *     y=169..329 with "NO AGENT DATA" (Display Bold 24 BONE) and
 *     "NO SESSION TARGET" (Mono 12 tr1 ASH).
 *   - Footer: left hint "TAP: SELECT · HOLD AI -> S{n}" with the AI target
 *     suffix in BONE (Mono 12 tr1, x=28, y_top=444; safe ink <= y=458). When
 *     count == 0 the hint reads "NO SESSION TARGET · WAIT FOR SYNC". When
 *     count > 0 a STOP capsule at
 *     x=356..452, y=424..454 (r=15, CARBON fill, 2 px accent stroke,
 *     "STOP" Mono 14 tr1 BONE centered) mirrors av_agent_hit_stop().
 *
 * All copy is ASCII plus the fixed middle dot (U+00B7); no CJK strings.
 * No heap allocation, no mutable static state; tick only animates the LIVE
 * dot (frozen at full alpha when ui->reduce_motion is set).
 */
#include "av_agent_screen.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#include "av_agent.h"
#include "av_draw.h"
#include "av_font.h"
#include "av_motion.h"
#include "av_theme.h"

#define AS_MIDDOT "\xC2\xB7" /* U+00B7, baked fixed symbol */

/* ------------------------------------------------------------------------- */
/* Geometry and typography tokens (shared by drawing and hit testing)        */
/* ------------------------------------------------------------------------- */
enum {
    /* Shared top bar chrome (mirrors av_hub_screen.c / av_about_view.c). */
    AS_BACK_X0 = 42,
    AS_BACK_Y0 = 45,
    AS_BACK_X1 = 34,
    AS_BACK_Y1 = 53,
    AS_BACK_X2 = 42,
    AS_BACK_Y2 = 61,
    AS_BACK_W = 2,
    AS_TOPBAR_X = 56,
    AS_TOPBAR_RIGHT = 440,
    AS_TOPBAR_Y = 44,
    AS_TOPBAR_PX = 16,
    AS_TOPBAR_TRACK = 1,
    AS_LIVE_BREATH_TICKS = 60,   /* 2 s @30 Hz LIVE dot breathing */
    AS_LIVE_BREATH_HALF = 30,
    AS_LIVE_DOT_ALPHA_MIN = 200, /* ~0.78 */
    AS_LIVE_DOT_ALPHA_MAX = 255,

    /* Subtitle. */
    AS_SUBTITLE_X = 28,
    AS_SUBTITLE_Y = 66,
    AS_SUBTITLE_PX = 13,
    AS_SUBTITLE_TRACK = 1,

    /* Card list geometry (contract). */
    AS_CARD_X = 28,
    AS_CARD_Y0 = 88,
    AS_CARD_W = 424,
    AS_CARD_RIGHT = 452, /* 28 + 424 */
    AS_CARD_H = 76,
    AS_CARD_GAP = 6,
    AS_CARD_RADIUS = 12,

    /* Card internals. */
    AS_BAR_X = 32, /* 4 px left inset from card left */
    AS_BAR_W = 4,
    AS_BAR_RADIUS = 2,
    AS_BAR_SEL_H = 44,
    AS_BAR_IDLE_H = 28,
    AS_TITLE_X = 48,
    AS_TITLE_TOP = 9,
    AS_TITLE_PX = 16,
    AS_TITLE_TRACK = 1,
    AS_SESSION_Y = 8,
    AS_STATUS_RIGHT = 440,
    AS_STATUS_PX = 12,
    AS_STATUS_TRACK = 0,
    AS_STATUS_Y = 10,
    AS_META_X = 48,
    AS_META_Y = 42,
    AS_META_PX = 12,
    AS_META_TRACK = 1,
    AS_META_RIGHT = 440, /* inner right limit for metadata */

    /* Empty state. */
    AS_EMPTY_X = 28,
    AS_EMPTY_Y = 169,
    AS_EMPTY_W = 424,
    AS_EMPTY_H = 160,
    AS_EMPTY_RADIUS = 12,
    AS_EMPTY_TITLE_PX = 24,
    AS_EMPTY_TITLE_Y = 246,
    AS_EMPTY_HINT_PX = 12,
    AS_EMPTY_HINT_Y = 278,

    /* Footer. */
    AS_HINT_X = 28,
    AS_HINT_Y = 444,
    AS_HINT_PX = 12,
    AS_HINT_TRACK = 1,
    AS_STOP_X = 356,
    AS_STOP_Y = 424,
    AS_STOP_W = 96,
    AS_STOP_H = 30,
    AS_STOP_RIGHT = 452, /* 356 + 96 */
    AS_STOP_BOTTOM = 454, /* 424 + 30 */
    AS_STOP_RADIUS = 15,
    AS_STOP_PX = 14,
    AS_STOP_TRACK = 1,
    AS_STOP_TEXT_Y = 429,

    /* Direct-touch tolerance (half-open expanded rects). */
    AS_HIT_PAD = 2,
    AS_STOP_PAD = 3
};

/* ------------------------------------------------------------------------- */
/* Small helpers                                                             */
/* ------------------------------------------------------------------------- */
static Color as_alpha(Color c, unsigned alpha)
{
    if (alpha > 255u) {
        alpha = 255u;
    }
    c.a = (unsigned char)alpha;
    return c;
}

static int as_row_y(int row)
{
    return AS_CARD_Y0 + row * (AS_CARD_H + AS_CARD_GAP);
}

/* v2.5 LIVE dot breathing: shared smoothstep breath over the unified 2 s
 * (60-tick) period, mapped 200..255; reduced motion freezes at full alpha.
 * DEMO dot stays static. */
static unsigned as_live_dot_alpha(uint32_t tick, bool reduce_motion)
{
    if (reduce_motion) {
        return (unsigned)AS_LIVE_DOT_ALPHA_MAX;
    }
    return (unsigned)av_motion_breath_span(
        tick, (uint32_t)AS_LIVE_DOT_ALPHA_MIN,
        (uint32_t)AS_LIVE_DOT_ALPHA_MAX);
}

/* ------------------------------------------------------------------------- */
/* Shared top bar                                                            */
/* ------------------------------------------------------------------------- */
static void as_draw_top_bar(bool live, bool stale, uint32_t tick, bool reduce_motion)
{
    /* v1.0 unified back affordance: 2 px BONE chevron at the far left. */
    av_draw_line_aa((float)AS_BACK_X0, (float)AS_BACK_Y0,
                    (float)AS_BACK_X1, (float)AS_BACK_Y1,
                    (float)AS_BACK_W, AV_COL_BONE);
    av_draw_line_aa((float)AS_BACK_X1, (float)AS_BACK_Y1,
                    (float)AS_BACK_X2, (float)AS_BACK_Y2,
                    (float)AS_BACK_W, AV_COL_BONE);

    av_text_draw(AV_FACE_MONO, AS_TOPBAR_PX, AS_TOPBAR_TRACK,
                 "AGENT DECK // OPENCODE", AS_TOPBAR_X, AS_TOPBAR_Y,
                 AV_COL_BONE);

    const char *right = stale ? "STALE" : (live ? "LIVE" : "DEMO");
    int rw = av_text_measure(AV_FACE_MONO, AS_TOPBAR_PX, AS_TOPBAR_TRACK,
                             right);
    int rx = AS_TOPBAR_RIGHT - rw;
    av_text_draw(AV_FACE_MONO, AS_TOPBAR_PX, AS_TOPBAR_TRACK, right, rx,
                 AS_TOPBAR_Y, AV_COL_BONE);

    float dot_x = (float)rx - 12.0f;
    int lh = av_font_line_height(AV_FACE_MONO, AS_TOPBAR_PX);
    float dot_y = (float)AS_TOPBAR_Y + (float)lh * 0.5f;
    Color dot = stale ? AV_COL_CAUTION : (live ? AV_COL_SIGNAL : AV_COL_SYNC);
    unsigned halo_alpha = 44u;
    if (live && !stale) {
        unsigned dot_a = as_live_dot_alpha(tick, reduce_motion);
        dot = as_alpha(dot, dot_a);
        halo_alpha = 34u + (dot_a - (unsigned)AS_LIVE_DOT_ALPHA_MIN) * 18u /
                        (unsigned)(AS_LIVE_DOT_ALPHA_MAX - AS_LIVE_DOT_ALPHA_MIN);
    }
    Color halo = stale ? AV_COL_CAUTION : (live ? AV_COL_SIGNAL : AV_COL_SYNC);
    av_draw_circle_glow(dot_x, dot_y, 5.5f, 11.5f, as_alpha(halo, halo_alpha));
    av_draw_disc(dot_x, dot_y, 5.5f, dot);
}

/* ------------------------------------------------------------------------- */
/* Card shell, title strip, status and metadata                              */
/* ------------------------------------------------------------------------- */
static void as_draw_card_shell(int y, bool selected, Color accent)
{
    /* Shared v2.3 card material: same surface ramp as DETAIL/HUB/ABOUT. */
    Color top = selected ? AV_COL_SURFACE_SEL_TOP : AV_COL_SURFACE_TOP;
    Color bottom = selected ? AV_COL_SURFACE_SEL_BOT : AV_COL_SURFACE_BOT;
    av_draw_round_rect_gradient_v((float)AS_CARD_X, (float)y,
                                  (float)AS_CARD_W, (float)AS_CARD_H,
                                  (float)AS_CARD_RADIUS, top, bottom);

    float cy = (float)y + (float)AS_CARD_H * 0.5f;
    float bar_h = selected ? (float)AS_BAR_SEL_H : (float)AS_BAR_IDLE_H;
    float bar_y = cy - bar_h * 0.5f;
    if (selected) {
        Color glow = as_alpha(accent, 38u);
        av_draw_circle_glow((float)AS_BAR_X + (float)AS_BAR_W * 0.5f, cy,
                            1.5f, 15.0f, glow);
        av_draw_round_rect_stroke((float)AS_CARD_X, (float)y,
                                  (float)AS_CARD_W, (float)AS_CARD_H,
                                  (float)AS_CARD_RADIUS, 2.0f, accent);
        av_draw_line_aa((float)AS_CARD_X + 16.0f, (float)y + 3.2f,
                        (float)AS_CARD_X + (float)AS_CARD_W - 16.0f,
                        (float)y + 3.2f, 1.0f,
                        as_alpha(AV_COL_HAIRLINE_BASE, 64u));
        av_draw_round_rect_fill((float)AS_BAR_X, bar_y, (float)AS_BAR_W,
                                bar_h, (float)AS_BAR_RADIUS, accent);
    } else {
        av_draw_round_rect_stroke((float)AS_CARD_X, (float)y,
                                  (float)AS_CARD_W, (float)AS_CARD_H,
                                  (float)AS_CARD_RADIUS, 1.0f, AV_COL_TRACK);
        av_draw_line_aa((float)AS_CARD_X + 14.0f, (float)y + 1.5f,
                        (float)AS_CARD_X + (float)AS_CARD_W - 14.0f,
                        (float)y + 1.5f, 1.0f,
                        as_alpha(AV_COL_HAIRLINE_BASE, 44u));
        av_draw_round_rect_fill((float)AS_BAR_X, bar_y, (float)AS_BAR_W,
                                bar_h, (float)AS_BAR_RADIUS, AV_COL_TRACK);
    }
}

/* Draw a 1bpp MSB-left title strip (1=ink) with BONE pixels. Bounded to
 * 320x20 and to the entry's stored byte count; no local buffer. */
static void as_draw_title_bitmap(const av_agent_entry_t *entry, int x, int y)
{
    if (entry->title_bitmap == NULL) {
        return;
    }
    uint32_t w = entry->title_w;
    uint32_t h = entry->title_h;
    if (w > (uint32_t)AV_AGENT_MAX_TITLE_W) {
        w = (uint32_t)AV_AGENT_MAX_TITLE_W;
    }
    if (h > (uint32_t)AV_AGENT_MAX_TITLE_H) {
        h = (uint32_t)AV_AGENT_MAX_TITLE_H;
    }
    if (w == 0u || h == 0u) {
        return;
    }
    uint32_t stride = (w + 7u) / 8u;
    if (entry->title_bytes < stride * h) {
        return;
    }
    for (uint32_t row = 0u; row < h; ++row) {
        const uint8_t *src = entry->title_bitmap + (size_t)row * stride;
        for (uint32_t col = 0u; col < w; ++col) {
            uint8_t mask = (uint8_t)(0x80u >> (col & 7u));
            if ((src[col >> 3] & mask) != 0u) {
                DrawPixel(x + (int)col, y + (int)row, AV_COL_BONE);
            }
        }
    }
}

static const char *as_status_text(uint8_t status)
{
    switch (status) {
    case AV_AGENT_STATUS_RUNNING:
        return "RUNNING";
    case AV_AGENT_STATUS_ATTENTION:
        return "ATTENTION";
    case AV_AGENT_STATUS_ERROR:
        return "ERROR";
    case AV_AGENT_STATUS_IDLE:
    default:
        return "IDLE";
    }
}

static Color as_status_color(uint8_t status, Color accent)
{
    switch (status) {
    case AV_AGENT_STATUS_RUNNING:
        return accent;
    case AV_AGENT_STATUS_ATTENTION:
        return AV_COL_CAUTION;
    case AV_AGENT_STATUS_ERROR:
        return AV_COL_OVER; /* semantic CORAL red (no AV_COL_CORAL token) */
    case AV_AGENT_STATUS_IDLE:
    default:
        return AV_COL_ASH;
    }
}

/* Second line: "S{slot} · OPENCODE · {n} SUB · UPD HH:MM" (UTC derived
 * manually from entry->updated_unix via modulo 86400, avoiding time APIs on
 * device). The slot prefix matches the voice overlay's "TO S{n}" target. */
static void as_draw_meta(const av_agent_entry_t *entry, int y, int slot)
{
    uint32_t sec = entry->updated_unix % (uint32_t)86400u;
    unsigned hh = (unsigned)(sec / 3600u);
    unsigned mm = (unsigned)((sec % 3600u) / 60u);
    char slot_buf[16];
    char rest[64];
    int ns = snprintf(slot_buf, sizeof(slot_buf), "S%d", slot);
    int n = snprintf(rest, sizeof(rest),
                     " " AS_MIDDOT " OPENCODE " AS_MIDDOT " %u SUB "
                     AS_MIDDOT " UPD %02u:%02u",
                     (unsigned)entry->children_running, hh, mm);
    if (ns <= 0 || n <= 0) {
        return;
    }
    int max_w = AS_META_RIGHT - AS_META_X;
    int tracking = AS_META_TRACK;
    int w_slot = av_text_measure(AV_FACE_MONO, AS_META_PX, tracking, slot_buf);
    int w_rest = av_text_measure(AV_FACE_MONO, AS_META_PX, tracking, rest);
    if (w_slot + w_rest > max_w) {
        tracking = 0;
        w_slot = av_text_measure(AV_FACE_MONO, AS_META_PX, tracking, slot_buf);
    }
    int y_top = y + AS_META_Y;
    av_text_draw(AV_FACE_MONO, AS_META_PX, tracking, slot_buf, AS_META_X,
                 y_top, AV_COL_BONE);
    av_text_draw(AV_FACE_MONO, AS_META_PX, tracking, rest,
                 AS_META_X + w_slot, y_top, AV_COL_ASH);
}

static void as_draw_empty_state(Color accent)
{
    av_draw_round_rect_gradient_v((float)AS_EMPTY_X, (float)AS_EMPTY_Y,
                                  (float)AS_EMPTY_W, (float)AS_EMPTY_H,
                                  (float)AS_EMPTY_RADIUS, AV_COL_SURFACE_TOP,
                                  AV_COL_SURFACE_BOT);
    av_draw_round_rect_stroke((float)AS_EMPTY_X, (float)AS_EMPTY_Y,
                              (float)AS_EMPTY_W, (float)AS_EMPTY_H,
                              (float)AS_EMPTY_RADIUS, 1.0f, AV_COL_DIVIDER);
    float inset = (float)AS_EMPTY_RADIUS + 2.0f;
    av_draw_line_aa((float)AS_EMPTY_X + inset, (float)AS_EMPTY_Y + 1.5f,
                    (float)AS_EMPTY_X + (float)AS_EMPTY_W - inset,
                    (float)AS_EMPTY_Y + 1.5f, 1.0f,
                    as_alpha(AV_COL_HAIRLINE_BASE, 48u));
    /* Quiet acquisition reticle anchors the placeholder card in the same
     * instrument scale as the dial and live status LEDs. */
    const float rcx = (float)AV_CX;
    const float rcy = (float)AS_EMPTY_Y + 51.0f;
    av_draw_ring_arc(rcx, rcy, 11.0f, 1.5f, 0.0f, 360.0f, AV_COL_TICK_MAJOR);
    av_draw_line_aa(rcx, rcy - 17.0f, rcx, rcy - 13.5f, 1.5f, AV_COL_TICK_MINOR);
    av_draw_line_aa(rcx, rcy + 13.5f, rcx, rcy + 17.0f, 1.5f, AV_COL_TICK_MINOR);
    av_draw_line_aa(rcx - 17.0f, rcy, rcx - 13.5f, rcy, 1.5f, AV_COL_TICK_MINOR);
    av_draw_line_aa(rcx + 13.5f, rcy, rcx + 17.0f, rcy, 1.5f, AV_COL_TICK_MINOR);
    av_draw_circle_glow(rcx, rcy, 3.0f, 10.0f, as_alpha(accent, 76u));
    av_draw_disc(rcx, rcy, 3.0f, accent);
    av_text_draw_centered(AV_FACE_DISPLAY_BOLD, AS_EMPTY_TITLE_PX, 0,
                          "NO AGENT DATA", AV_CX, AS_EMPTY_TITLE_Y,
                          AV_COL_BONE);
    av_text_draw_centered(AV_FACE_MONO, AS_EMPTY_HINT_PX, 1,
                          "NO SESSION TARGET", AV_CX, AS_EMPTY_HINT_Y,
                          AV_COL_ASH);
}

static void as_draw_footer(const av_ui_state_t *ui, bool has_stop, int selected)
{
    const bool zh = ui && ui->lang == AV_LANG_ZH;
    if (has_stop) {
        /* STOP is destructive: use the semantic danger color, never the
         * positive selection accent. */
        const Color stop_col = AV_COL_OVER;
        av_draw_round_rect_gradient_v((float)AS_STOP_X, (float)AS_STOP_Y,
                                      (float)AS_STOP_W, (float)AS_STOP_H,
                                      (float)AS_STOP_RADIUS,
                                      AV_COL_CONTROL_TOP, AV_COL_CONTROL_BOT);
        av_draw_round_rect_stroke((float)AS_STOP_X, (float)AS_STOP_Y,
                                  (float)AS_STOP_W, (float)AS_STOP_H,
                                  (float)AS_STOP_RADIUS, 1.8f, stop_col);
        float inset = (float)AS_STOP_RADIUS + 2.0f;
        av_draw_line_aa((float)AS_STOP_X + inset, (float)AS_STOP_Y + 2.2f,
                        (float)AS_STOP_X + (float)AS_STOP_W - inset,
                        (float)AS_STOP_Y + 2.2f, 1.0f,
                        as_alpha(AV_COL_HAIRLINE_BASE, 60u));
        /* Small vector stop-square + centred label reads as a transport key. */
        const int sq = 8;
        const int sq_gap = 7;
        int tw = av_text_measure(AV_FACE_MONO, AS_STOP_PX, AS_STOP_TRACK,
                                 "STOP");
        int gx = AS_STOP_X + (AS_STOP_W - (sq + sq_gap + tw)) / 2;
        float stop_cy = (float)AS_STOP_Y + (float)AS_STOP_H * 0.5f;
        av_draw_circle_glow((float)gx + 4.0f, stop_cy, 4.0f, 10.0f,
                            as_alpha(stop_col, 54u));
        av_draw_round_rect_fill((float)gx, stop_cy - 4.0f, (float)sq,
                                (float)sq, 1.6f, stop_col);
        av_text_draw(AV_FACE_MONO, AS_STOP_PX, AS_STOP_TRACK, "STOP",
                     gx + sq + sq_gap, AS_STOP_TEXT_Y, AV_COL_BONE);

        char target[16];
        int n = snprintf(target, sizeof(target), "S%d", selected + 1);
        if (zh) {
            const char *lead = "点击: 选择 · 长按 AI: ";
            int px = 13;
            int lead_w = av_text_measure(AV_FACE_CJK, px, 0, lead);
            int target_w = n > 0 ? av_text_measure(AV_FACE_CJK, px, 0, target) : 0;
            int max_w = AS_STOP_X - 8 - AS_HINT_X;
            if (lead_w + target_w > max_w) {
                px = 12;
                lead_w = av_text_measure(AV_FACE_CJK, px, 0, lead);
                target_w = n > 0 ? av_text_measure(AV_FACE_CJK, px, 0, target) : 0;
            }
            int y = AS_HINT_Y;
            int lh = av_font_line_height(AV_FACE_CJK, px);
            if (y + lh > 459) {
                y = 459 - lh;
            }
            av_text_draw(AV_FACE_CJK, px, 0, lead, AS_HINT_X, y,
                         AV_COL_ASH);
            if (n > 0) {
                av_text_draw(AV_FACE_CJK, px, 0, target, AS_HINT_X + lead_w,
                             y, AV_COL_BONE);
            }
            return;
        }
        const char *lead = "TAP: SELECT " AS_MIDDOT " ";
        int lead_w = av_text_measure(AV_FACE_MONO, AS_HINT_PX, AS_HINT_TRACK,
                                     lead);
        av_text_draw(AV_FACE_MONO, AS_HINT_PX, AS_HINT_TRACK, lead,
                     AS_HINT_X, AS_HINT_Y, AV_COL_ASH);
        if (n > 0) {
            char en_target[32];
            int en_n = snprintf(en_target, sizeof(en_target),
                                "HOLD AI -> S%d", selected + 1);
            int max_w = AS_STOP_X - 8 - (AS_HINT_X + lead_w);
            int tracking = AS_HINT_TRACK;
            if (av_text_measure(AV_FACE_MONO, AS_HINT_PX, tracking, en_target) >
                    max_w) {
                tracking = 0;
            }
            if (en_n > 0) {
                av_text_draw(AV_FACE_MONO, AS_HINT_PX, tracking, en_target,
                             AS_HINT_X + lead_w, AS_HINT_Y, AV_COL_BONE);
            }
        }
        return;
    }
    if (zh) {
        int y = AS_HINT_Y;
        int lh = av_font_line_height(AV_FACE_CJK, 13);
        if (y + lh > 459) {
            y = 459 - lh;
        }
        av_text_draw(AV_FACE_CJK, 13, 0, "等待新读数", AS_HINT_X, y,
                     AV_COL_ASH);
        return;
    }
    av_text_draw(AV_FACE_MONO, AS_HINT_PX, AS_HINT_TRACK,
                 "NO SESSION TARGET " AS_MIDDOT " WAIT FOR SYNC", AS_HINT_X,
                 AS_HINT_Y, AV_COL_ASH);
}

/* ------------------------------------------------------------------------- */
/* Public entry                                                              */
/* ------------------------------------------------------------------------- */
void av_agent_screen_draw_ui(const av_ui_state_t *ui, uint32_t tick)
{
    av_ui_state_t fallback;
    if (ui == NULL) {
        av_ui_state_init(&fallback);
        ui = &fallback;
    }

    const bool reduce_motion = ui->reduce_motion;
    const Color accent = av_accent_color(ui->accent_theme);

    ClearBackground(AV_COL_VOID);
    as_draw_top_bar(ui->live, ui->stale, tick, reduce_motion);

    const av_agent_snapshot_t *snap = av_agent_snapshot();
    int count = 0;
    if (snap != NULL) {
        count = (int)snap->count;
        if (count < 0) {
            count = 0;
        }
        if (count > (int)AV_AGENT_MAX_ENTRIES) {
            count = (int)AV_AGENT_MAX_ENTRIES;
        }
    }
    int running = 0;
    for (int i = 0; i < count; ++i) {
        if (snap->entries[i].status == (uint8_t)AV_AGENT_STATUS_RUNNING) {
            running++;
        }
    }
    /* Split subtitle: active count gets the brighter ink when sessions are
     * running; separator and total sessions stay in ash for clear hierarchy. */
    char active_part[24];
    char sessions_part[24];
    int na = snprintf(active_part, sizeof(active_part), "%d ACTIVE", running);
    int ns = snprintf(sessions_part, sizeof(sessions_part), "%d SESSIONS",
                      count);
    if (na > 0 && ns > 0) {
        const char *sep = " " AS_MIDDOT " ";
        int wa = av_text_measure(AV_FACE_MONO, AS_SUBTITLE_PX,
                                 AS_SUBTITLE_TRACK, active_part);
        int wsep = av_text_measure(AV_FACE_MONO, AS_SUBTITLE_PX,
                                   AS_SUBTITLE_TRACK, sep);
        int sx = AS_SUBTITLE_X;
        av_text_draw(AV_FACE_MONO, AS_SUBTITLE_PX, AS_SUBTITLE_TRACK,
                     active_part, sx, AS_SUBTITLE_Y,
                     running > 0 ? AV_COL_BONE : AV_COL_ASH);
        sx += wa;
        av_text_draw(AV_FACE_MONO, AS_SUBTITLE_PX, AS_SUBTITLE_TRACK,
                     sep, sx, AS_SUBTITLE_Y, AV_COL_ASH);
        sx += wsep;
        av_text_draw(AV_FACE_MONO, AS_SUBTITLE_PX, AS_SUBTITLE_TRACK,
                     sessions_part, sx, AS_SUBTITLE_Y, AV_COL_ASH);
    }

    int selected = av_agent_selected();
    if (selected < 0) {
        selected = 0;
    }
    if (count > 0 && selected >= count) {
        selected = count - 1;
    }
    if (count == 0) {
        as_draw_empty_state(accent);
    } else {
        for (int i = 0; i < count; ++i) {
            int y = as_row_y(i);
            const av_agent_entry_t *entry = &snap->entries[i];
            uint8_t status = entry->status;
            if (status > (uint8_t)AV_AGENT_STATUS_ERROR) {
                status = (uint8_t)AV_AGENT_STATUS_IDLE;
            }
            bool is_selected = (i == selected);
            as_draw_card_shell(y, is_selected, accent);

            Color status_color = as_status_color(status, accent);
            av_draw_circle_glow(42.5f, (float)y + 19.5f, 3.0f, 8.0f,
                                as_alpha(status_color, 44u));
            av_draw_disc(42.5f, (float)y + 19.5f, 3.0f, status_color);

            bool has_title =
                ((entry->flags & (uint8_t)AV_AGENT_ENTRY_FLAG_HAS_TITLE) !=
                 0u) &&
                entry->title_w > 0u && entry->title_h > 0u &&
                entry->title_bitmap != NULL;
            if (has_title) {
                as_draw_title_bitmap(entry, AS_TITLE_X, y + AS_TITLE_TOP);
            } else {
                char session[24];
                int n = snprintf(session, sizeof(session), "SESSION %d",
                                 i + 1);
                if (n > 0) {
                    av_text_draw(AV_FACE_MONO, AS_TITLE_PX, AS_TITLE_TRACK,
                                 session, AS_TITLE_X, y + AS_SESSION_Y,
                                 AV_COL_BONE);
                }
            }

            av_text_draw_right(AV_FACE_MONO, AS_STATUS_PX, AS_STATUS_TRACK,
                               as_status_text(status), AS_STATUS_RIGHT,
                               y + AS_STATUS_Y, status_color);
            as_draw_meta(entry, y, i + 1);
        }
    }

    as_draw_footer(ui, count > 0, selected);
}

/* ------------------------------------------------------------------------- */
/* Direct-touch hit tests                                                    */
/* ------------------------------------------------------------------------- */
int av_agent_hit_row(int x, int y)
{
    int count = av_agent_count();
    if (count <= 0) {
        return -1;
    }
    if (count > (int)AV_AGENT_MAX_ENTRIES) {
        count = (int)AV_AGENT_MAX_ENTRIES;
    }
    if (x < AS_CARD_X - AS_HIT_PAD || x >= AS_CARD_RIGHT + AS_HIT_PAD) {
        return -1;
    }
    for (int i = 0; i < count; ++i) {
        int ry = as_row_y(i);
        if (y >= ry - AS_HIT_PAD && y < ry + AS_CARD_H + AS_HIT_PAD) {
            return i;
        }
    }
    return -1;
}

bool av_agent_hit_stop(int x, int y)
{
    if (av_agent_count() <= 0) {
        return false;
    }
    return x >= AS_STOP_X - AS_STOP_PAD &&
           x < AS_STOP_RIGHT + AS_STOP_PAD &&
           y >= AS_STOP_Y - AS_STOP_PAD &&
           y < AS_STOP_BOTTOM + AS_STOP_PAD;
}
