// A4 host microbenchmark for Token Dial av_font.c / av_draw.c hotspots.
// Uses a stub DrawPixel with the same RGB565 blend arithmetic as the engine
// host renderer, plus call counting, so timings include realistic blend cost.
#define _CRT_SECURE_NO_WARNINGS
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "av_draw.h"
#include "av_font.h"
#include "av_theme.h"

#define W 480
#define H 480

static uint16_t fb[H][W];
static long g_calls;

static inline uint16_t rgb565(Color c)
{
    return (uint16_t)(((uint16_t)(c.r & 0xf8U) << 8) |
                      ((uint16_t)(c.g & 0xfcU) << 3) | (c.b >> 3));
}

void DrawPixel(int x, int y, Color color)
{
    if ((unsigned)x >= (unsigned)W || (unsigned)y >= (unsigned)H) {
        return;
    }
    ++g_calls;
    uint16_t *dst = &fb[y][x];
    if (color.a == 255) {
        *dst = rgb565(color);
    } else if (color.a) {
        uint16_t old = *dst;
        unsigned a = color.a, ia = 255U - a;
        unsigned r = ((((old >> 11) & 31U) << 3) * ia + color.r * a) / 255U;
        unsigned g = ((((old >> 5) & 63U) << 2) * ia + color.g * a) / 255U;
        unsigned b = (((old & 31U) << 3) * ia + color.b * a) / 255U;
        *dst = (uint16_t)(((r & 0xf8U) << 8) | ((g & 0xfcU) << 3) | (b >> 3));
    }
}

int GetScreenWidth(void) { return W; }
int GetScreenHeight(void) { return H; }

extern int QueryPerformanceFrequency(long long *freq);
extern int QueryPerformanceCounter(long long *count);

static double now_ms(void)
{
    static long long freq;
    static int init;
    if (!init) {
        QueryPerformanceFrequency(&freq);
        init = 1;
    }
    long long c = 0;
    QueryPerformanceCounter(&c);
    return (double)c * 1000.0 / (double)freq;
}

typedef struct {
    const char *name;
    void (*fn)(void);
    int iters;
    double ms;
    long calls;
} bench_t;

static void clear_fb(void)
{
    memset(fb, 0, sizeof(fb));
}

static void b_font_hero(void)
{
    av_text_draw(AV_FACE_DISPLAY_BOLD, 112, 0, "64", 240, 145, AV_COL_BONE);
}
static void b_font_big_over(void)
{
    av_text_draw(AV_FACE_DISPLAY_BOLD, 36, 0, "OVER", 190, 300, AV_COL_OVER);
}
static void b_font_cjk36(void)
{
    av_text_draw(AV_FACE_CJK, 36, 1, "\xE9\xA2\x84\xE8\xAE\xA1", 190, 300, AV_COL_ASH);
}
static void b_font_cjk_hint14(void)
{
    av_text_draw_centered(AV_FACE_CJK, 14, 1,
                          "\xE7\x82\xB9\xE5\x87\xBB\xE7\x8A\xB6\xE6\x80\x81 \xC2\xB7 \xE6\xA8\xAA\xE6\xBB\x91\xE6\x9D\xA5\xE6\xBA\x90",
                          AV_CX, 447, AV_COL_ASH);
}
static void b_font_mono16(void)
{
    av_text_draw(AV_FACE_MONO, 16, 1, "TOKEN DIAL // 01", 34, 40, AV_COL_BONE);
}
static void b_font_measure_cjk(void)
{
    volatile int w = av_text_measure(AV_FACE_CJK, 14, 1,
                                     "\xE7\x82\xB9\xE5\x87\xBB\xE7\x8A\xB6\xE6\x80\x81 \xC2\xB7 \xE6\xA8\xAA\xE6\xBB\x91\xE6\x9D\xA5\xE6\xBA\x90");
    (void)w;
}
static void b_ring_arc_full(void)
{
    av_draw_ring_arc(240, 212, 146, 16, 120, 300, AV_COL_TRACK);
}
static void b_ring_arc_192(void)
{
    av_draw_ring_arc(240, 212, 146, 16, 120, 192, AV_COL_BONE);
}
static void b_ring_dashed(void)
{
    av_draw_ring_dashed(240, 212, 146, 10, 120, 300, 2.6f, 10.7f, AV_COL_ASH);
}
static void b_ring_hatch(void)
{
    av_draw_ring_hatch(240, 212, 146, 16, 120, 300, 8.0f, 2.0f, AV_COL_VOID);
}
static void b_gradient_card_opaque(void)
{
    av_draw_round_rect_gradient_v(40, 100, 400, 80, 16, AV_COL_CARBON, AV_COL_CARD);
}
static void b_gradient_card_alpha(void)
{
    Color top = { 199, 255, 58, 220 };
    Color bot = { 199, 255, 58, 8 };
    av_draw_round_rect_gradient_v(40, 200, 208, 140, 16, top, bot);
}
static void b_glow_cap(void)
{
    Color c = { 199, 255, 58, 120 };
    av_draw_circle_glow(331.5f, 103.5f, 8, 24, c);
}
static void b_glow_big(void)
{
    av_draw_circle_glow(240, 212, 20, 60, AV_COL_SIGNAL);
}
static void b_round_rect_fill(void)
{
    av_draw_round_rect_fill(40, 40, 400, 80, 16, AV_COL_CARD);
}
static void b_round_rect_stroke(void)
{
    av_draw_round_rect_stroke(40, 40, 400, 80, 16, 1.5f, AV_COL_DIVIDER);
}
static void b_disc(void)
{
    av_draw_disc(240, 212, 100, AV_COL_BONE);
}
static void b_line(void)
{
    av_draw_line_aa(10, 10, 470, 300, 4, AV_COL_BONE);
}
static void b_rect_aa(void)
{
    av_draw_rect_aa(20, 20, 440, 200, AV_COL_CARD);
}

int main(int argc, char **argv)
{
    const char *json_path = argc > 1 ? argv[1] : NULL;
    bench_t benches[] = {
        { .name = "av_text_draw_bold112_64", .fn = b_font_hero, .iters = 400 },
        { .name = "av_text_draw_bold36_OVER", .fn = b_font_big_over, .iters = 1000 },
        { .name = "av_text_draw_cjk36_eta", .fn = b_font_cjk36, .iters = 400 },
        { .name = "av_text_draw_centered_cjk14_hint", .fn = b_font_cjk_hint14, .iters = 400 },
        { .name = "av_text_draw_mono16_topbar", .fn = b_font_mono16, .iters = 1000 },
        { .name = "av_text_measure_cjk14_hint", .fn = b_font_measure_cjk, .iters = 4000 },
        { .name = "av_draw_ring_arc_300_full", .fn = b_ring_arc_full, .iters = 300 },
        { .name = "av_draw_ring_arc_192_partial", .fn = b_ring_arc_192, .iters = 300 },
        { .name = "av_draw_ring_dashed_300", .fn = b_ring_dashed, .iters = 150 },
        { .name = "av_draw_ring_hatch_300", .fn = b_ring_hatch, .iters = 60 },
        { .name = "av_draw_round_rect_gradient_v_400x80_opaque", .fn = b_gradient_card_opaque, .iters = 300 },
        { .name = "av_draw_round_rect_gradient_v_208x140_alpha", .fn = b_gradient_card_alpha, .iters = 250 },
        { .name = "av_draw_circle_glow_R8_H24_a120", .fn = b_glow_cap, .iters = 3000 },
        { .name = "av_draw_circle_glow_R20_H60_a255", .fn = b_glow_big, .iters = 600 },
        { .name = "av_draw_round_rect_fill_400x80", .fn = b_round_rect_fill, .iters = 400 },
        { .name = "av_draw_round_rect_stroke_400x80", .fn = b_round_rect_stroke, .iters = 300 },
        { .name = "av_draw_disc_R100", .fn = b_disc, .iters = 300 },
        { .name = "av_draw_line_aa_diag", .fn = b_line, .iters = 400 },
        { .name = "av_draw_rect_aa_440x200", .fn = b_rect_aa, .iters = 400 },
    };
    const int n = (int)(sizeof(benches) / sizeof(benches[0]));
    FILE *jf = NULL;
    if (json_path) {
        jf = fopen(json_path, "w");
    }
    if (jf) {
        fprintf(jf, "{\n  \"benchmarks\": {\n");
    }
    printf("%-46s %10s %12s %10s\n", "case", "ms/call", "DrawPixel", "iters");
    for (int i = 0; i < n; ++i) {
        bench_t *b = &benches[i];
        clear_fb();
        g_calls = 0;
        b->fn();
        long calls = g_calls;
        // warm-up
        for (int k = 0; k < 3; ++k) {
            clear_fb();
            b->fn();
        }
        double t0 = now_ms();
        for (int k = 0; k < b->iters; ++k) {
            clear_fb();
            b->fn();
        }
        double t1 = now_ms();
        b->calls = calls;
        b->ms = (t1 - t0) / (double)b->iters;
        printf("%-46s %10.4f %12ld %10d\n", b->name, b->ms, b->calls, b->iters);
        if (jf) {
            fprintf(jf, "    \"%s\": {\"ms\": %.6f, \"drawpixel_calls\": %ld, \"iters\": %d}%s\n",
                    b->name, b->ms, b->calls, b->iters, i + 1 < n ? "," : "");
        }
    }
    if (jf) {
        fprintf(jf, "  }\n}\n");
        fclose(jf);
    }
    return 0;
}
