// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v2.6 ZERO SWEEP boot wake sequence.
 *
 * Shares the real MAIN instrument geometry (AV_CX/AV_CY/R/W, 300-degree
 * opening, current tick rules) so the handoff lands exactly on the empty
 * dial base: track traces p=0..9, ticks wipe p=2..12, nameplate enters
 * p=5..12, accent probe sweeps 420 -> 120 deg p=8..26, then everything
 * except track/ticks/top bar fades out p=27..30. All pixels depend only on
 * ui->accent_theme and ui->reduce_motion; no view/status data, clock, sound,
 * haptics, NVS or brightness commands exist here.
 */
#include <math.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "av_boot.h"
#include "av_draw.h"
#include "av_font.h"
#include "av_theme.h"

#define BOOT_DEG2RAD (3.14159265358979323846f / 180.0f)

/* MAIN top bar left label (Mono 16, tracking 1, BONE, same y rule). */
static void boot_draw_top_bar(void)
{
    const char *left = "TOKEN DIAL // 01";
    const int px = 16;
    const int tracking = 1;
    const int lh = av_font_line_height(AV_FACE_MONO, px);
    int y = 44;
    if (y + lh > 62) {
        y = 62 - lh;
    }
    if (y < 4) {
        y = 4;
    }
    av_text_draw(AV_FACE_MONO, px, tracking, left, 40, y, AV_COL_BONE);
}

static Color boot_mix(Color a, Color b, float t)
{
    if (t < 0.0f) {
        t = 0.0f;
    }
    if (t > 1.0f) {
        t = 1.0f;
    }
    return (Color){
        (uint8_t)((float)a.r + ((float)b.r - (float)a.r) * t + 0.5f),
        (uint8_t)((float)a.g + ((float)b.g - (float)a.g) * t + 0.5f),
        (uint8_t)((float)a.b + ((float)b.b - (float)a.b) * t + 0.5f),
        a.a
    };
}

static void boot_polar(float deg, float radius, float *x, float *y)
{
    float a = deg * BOOT_DEG2RAD;
    *x = (float)AV_CX + cosf(a) * radius;
    *y = (float)AV_CY + sinf(a) * radius;
}

static void boot_tick_radial(float deg, float r0, float r1, float width,
                             Color color)
{
    float x0, y0, x1, y1;
    boot_polar(deg, r0, &x0, &y0);
    boot_polar(deg, r1, &x1, &y1);
    av_draw_line_aa(x0, y0, x1, y1, width, color);
}

/* Same three-plane channel + inner cut as MAIN draw_dial_ring(). */
static void boot_draw_track(float sweep)
{
    if (sweep <= 0.05f) {
        return;
    }
    const float cx = (float)AV_CX;
    const float cy = (float)AV_CY;
    const float r = (float)AV_RING_R;
    const float w = (float)AV_RING_W;
    Color track_base = boot_mix(AV_COL_TRACK, AV_COL_VOID, 0.12f);
    av_draw_ring_arc(cx, cy, r, w, AV_RING_START_DEG, sweep, track_base);
    av_draw_ring_arc(cx, cy, r + w * 0.5f - 1.5f, 2.6f,
                     AV_RING_START_DEG, sweep, AV_COL_BEVEL_LIGHT);
    av_draw_ring_arc(cx, cy, r - w * 0.5f + 2.8f, 3.8f,
                     AV_RING_START_DEG, sweep,
                     boot_mix(AV_COL_TRACK, AV_COL_VOID, 0.42f));
    av_draw_ring_arc(cx, cy, r - w * 0.5f + 0.8f, 1.2f,
                     AV_RING_START_DEG, sweep, AV_COL_BEVEL_DEEP);
}

static float boot_tick_rel_deg(float deg)
{
    float rel = deg - AV_RING_START_DEG;
    if (rel < 0.0f) {
        rel += 360.0f;
    }
    return rel;
}

/* Per-tick reveal: 0 before the wipe front passes, full once p >= 12. */
static unsigned boot_tick_alpha(uint32_t p, float rel)
{
    if (p >= 12u) {
        return 255u;
    }
    float front = av_boot_tick_wipe_deg(p);
    if (front <= rel) {
        return 0u;
    }
    float a = (front - rel) / 22.0f;
    if (a > 1.0f) {
        a = 1.0f;
    }
    return (unsigned)(255.0f * a + 0.5f);
}

/* Same 7.5-degree micro + 15-degree tick rules as MAIN draw_ticks(). */
static void boot_draw_ticks(uint32_t p)
{
    const float outer = (float)AV_RING_R + (float)AV_RING_W * 0.5f;
    const Color micro = boot_mix(AV_COL_TICK_MINOR, AV_COL_VOID, 0.30f);
    if (p >= 2u) {
        for (int hd = 15; hd < 720; hd += 15) {
            float deg = (float)hd * 0.5f;
            if (deg > 60.0f && deg < 120.0f) {
                continue;
            }
            unsigned a = boot_tick_alpha(p, boot_tick_rel_deg(deg));
            if (a == 0u) {
                continue;
            }
            Color c = micro;
            if (a < 255u) {
                c = av_with_alpha(micro, a);
            }
            boot_tick_radial(deg, outer + 5.2f, outer + 8.8f, 1.2f, c);
        }
    }
    for (int deg = 0; deg < 360; deg += 15) {
        if (deg > 60 && deg < 120) {
            continue;
        }
        unsigned a = boot_tick_alpha(p, boot_tick_rel_deg((float)deg));
        if (a == 0u) {
            continue;
        }
        bool major = (deg == 0 || deg == 90 || deg == 180 || deg == 270);
        bool mid = !major && (deg % 90 == 45);
        float r0, r1, width;
        Color color;
        if (major) {
            r0 = outer + 1.8f;
            r1 = outer + 15.0f;
            width = 2.4f;
            color = AV_COL_TICK_MAJOR;
        } else if (mid) {
            r0 = outer + 2.6f;
            r1 = outer + 13.2f;
            width = 2.0f;
            color = boot_mix(AV_COL_TICK_MINOR, AV_COL_TICK_MAJOR, 0.5f);
        } else {
            r0 = outer + 4.0f;
            r1 = outer + 12.0f;
            width = 1.6f;
            color = AV_COL_TICK_MINOR;
        }
        if (a < 255u) {
            color = av_with_alpha(color, a);
        }
        boot_tick_radial((float)deg, r0, r1, width, color);
    }
}

static int boot_text_pad(av_font_face_t face, int px)
{
    int lh = av_font_line_height(face, px);
    int ch = av_font_cap_height(face, px);
    int pad = (lh - ch) / 2;
    return pad < 0 ? 0 : pad;
}

static int boot_y_top_cap_center(av_font_face_t face, int px, int cap_cy)
{
    int cap = av_font_cap_height(face, px);
    int cap_top = cap_cy - cap / 2;
    return cap_top - boot_text_pad(face, px);
}

static int boot_y_top_line_center(av_font_face_t face, int px, int cy)
{
    return cy - av_font_line_height(face, px) / 2;
}

static int boot_title_px(void)
{
    static const int sizes[] = { 48, 40, 36 };
    for (size_t i = 0; i < sizeof(sizes) / sizeof(sizes[0]); ++i) {
        int w = av_text_measure(AV_FACE_DISPLAY_BOLD, sizes[i], 2,
                                "TOKEN DIAL");
        if (w <= 224) {
            return sizes[i];
        }
    }
    return 36;
}

static void boot_draw_probe(const av_ui_state_t *ui, uint32_t p)
{
    unsigned p_alpha = av_boot_probe_alpha(p);
    if (p_alpha == 0u) {
        return;
    }
    const Color accent = av_accent_color(ui->accent_theme);
    const float cx = (float)AV_CX;
    const float cy = (float)AV_CY;
    const float r = (float)AV_RING_R;
    const float w = (float)AV_RING_W;
    const float angle = av_boot_probe_angle_deg(p);

    /* Trail sits behind the cap toward the full-scale side. */
    float trail = av_boot_trail_deg(p);
    if (trail > 0.05f) {
        Color outer_c = av_with_alpha(accent, 70u);
        Color inner_c = av_with_alpha(accent, 130u);
        av_draw_ring_arc(cx, cy, r, w, angle, trail, outer_c);
        float inner = trail < 6.0f ? trail : 6.0f;
        av_draw_ring_arc(cx, cy, r, w, angle, inner, inner_c);
    }

    float x, y;
    boot_polar(angle, r, &x, &y);
    unsigned halo_a = (56u * p_alpha + 127u) / 255u;
    if (halo_a > 0u) {
        av_draw_circle_glow(x, y, 10.5f, 28.0f,
                            av_with_alpha(accent, halo_a));
    }
    Color cap_col = p_alpha >= 255u ? accent : av_with_alpha(accent, p_alpha);
    av_draw_disc(x, y, 10.5f, cap_col);

    Color core = boot_mix(accent, AV_COL_BONE, 0.42f);
    unsigned core_a = (225u * p_alpha + 127u) / 255u;
    if (core_a > 0u) {
        av_draw_disc(x, y, 3.9f, av_with_alpha(core, core_a));
    }
    Color spec = boot_mix(accent, AV_COL_BONE, 0.88f);
    unsigned spec_a = (190u * p_alpha + 127u) / 255u;
    if (spec_a > 0u) {
        av_draw_disc(x - 1.7f, y - 1.7f, 1.5f,
                     av_with_alpha(spec, spec_a));
    }
}

void av_boot_draw(const av_ui_state_t *ui, uint32_t p)
{
    av_ui_state_t fallback;
    if (!ui) {
        av_ui_state_init(&fallback);
        ui = &fallback;
    }
    ClearBackground(AV_COL_VOID);
    boot_draw_top_bar();

    if (ui->reduce_motion) {
        /* STATIC PLATE: complete instrument nameplate, zero motion. */
        boot_draw_track(AV_RING_SWEEP_DEG);
        boot_draw_ticks(12u);
        const int title_px = boot_title_px();
        int y_title = boot_y_top_cap_center(AV_FACE_DISPLAY_BOLD, title_px, 216);
        av_text_draw_centered(AV_FACE_DISPLAY_BOLD, title_px, 2, "TOKEN DIAL",
                              240, y_title, AV_COL_BONE);
        int sub_px = 13;
        if (av_text_measure(AV_FACE_MONO, sub_px, 2, "QUOTA COMPASS") > 224) {
            sub_px = 12;
        }
        av_text_draw_centered(AV_FACE_MONO, sub_px, 2, "QUOTA COMPASS",
                              240, boot_y_top_line_center(AV_FACE_MONO,
                                                          sub_px, 250),
                              AV_COL_ASH);
        av_draw_round_rect_fill(212.0f, 267.0f, 56.0f, 2.0f, 2.0f,
                                av_accent_color(ui->accent_theme));
        return;
    }

    if (p > AV_BOOT_TICKS_NORMAL) {
        p = AV_BOOT_TICKS_NORMAL;
    }
    /* 1. track trace p=0..9 (clamped by the helper). */
    boot_draw_track(av_boot_track_sweep_deg(p));
    /* 2. tick wipe p=2..12. */
    boot_draw_ticks(p);
    /* 3. nameplate p=5..12, fade p=27..30. */
    unsigned name_a = av_boot_name_alpha(p, false);
    unsigned sub_a = av_boot_name_alpha(p, true);
    if (name_a > 0u) {
        const int title_px = boot_title_px();
        int y_title =
            boot_y_top_cap_center(AV_FACE_DISPLAY_BOLD, title_px, 216) +
            av_boot_name_dy(p);
        Color col = name_a >= 255u ? AV_COL_BONE
                                   : av_with_alpha(AV_COL_BONE, name_a);
        av_text_draw_centered(AV_FACE_DISPLAY_BOLD, title_px, 2, "TOKEN DIAL",
                              240, y_title, col);
    }
    if (sub_a > 0u) {
        int sub_px = 13;
        if (av_text_measure(AV_FACE_MONO, sub_px, 2, "QUOTA COMPASS") > 224) {
            sub_px = 12;
        }
        Color col = sub_a >= 255u ? AV_COL_ASH
                                  : av_with_alpha(AV_COL_ASH, sub_a);
        av_text_draw_centered(AV_FACE_MONO, sub_px, 2, "QUOTA COMPASS",
                              240,
                              boot_y_top_line_center(AV_FACE_MONO, sub_px, 250),
                              col);
    }
    unsigned line_a = name_a < sub_a ? name_a : sub_a;
    if (line_a > 0u) {
        av_draw_rect_aa(212.0f, 266.0f, 56.0f, 1.0f,
                        line_a >= 255u ? AV_COL_DIVIDER
                                       : av_with_alpha(AV_COL_DIVIDER, line_a));
    }
    /* 4-6. probe placement, zero sweep, fade-out. */
    boot_draw_probe(ui, p);
}
