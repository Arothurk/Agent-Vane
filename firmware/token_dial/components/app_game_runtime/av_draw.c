// SPDX-License-Identifier: Apache-2.0
/*
 * Token Dial v0.3 analytic anti-aliased vector primitives (480x480 UI).
 *
 * Design notes
 * ------------
 * - Pixel (x, y) is the square [x, x+1) x [y, y+1) with its center at
 *   (x + 0.5, y + 0.5). Every primitive evaluates a signed distance (or a
 *   coverage product derived from distances) at pixel centers and converts it
 *   to a 0..1 coverage with `clamp(0.5 - d, 0, 1)`. The coverage scales the
 *   caller's Color.a, rounds to 0..255 and blends once through DrawPixel().
 * - All loops iterate only the primitive's clipped bounding box. No heap
 *   allocation, no global mutable state, and every pixel is blended at most
 *   once per primitive call.
 * - Arcs are stroked as the tube of radius width/2 around the circular spine
 *   of radius `radius`: the union of the annular sector and round end caps
 *   (full annulus when sweep >= 360). The spine distance is exact:
 *       inside angular span:  |r - radius|
 *       outside angular span: distance to the nearer spine endpoint
 *   This keeps the endpoint caps perfectly tangent to the band for any sweep
 *   and remains well-defined when radius < width/2 (no negative radii).
 */

#include "av_draw.h"

#include <math.h>
#include <stdbool.h>

#define AV_PI        3.14159265358979323846f
#define AV_HALF_PI   1.57079632679489661923f
#define AV_TWO_PI    6.28318530717958647692f
#define AV_DEG2RAD   0.01745329251994329577f
#define AV_INV_SQRT2 0.70710678118654752440f

/* Coverage is positive while signed distance d < 0.5; this extra reach keeps
 * box bounds safely inclusive and quick rejects free of edge pixels. */
#define AV_AA_REACH 0.5f
#define AV_FILTER   0.501f

/* ------------------------------------------------------------------------- */
/* Shared helpers                                                           */
/* ------------------------------------------------------------------------- */

static inline void av_plot_coverage(int x, int y, float coverage, Color color)
{
    if (!(coverage > 0.0f)) {
        return;
    }
    if (coverage >= 1.0f) {
        /* Full coverage: alpha == color.a after the +0.5 round/clamp. */
        if (color.a != 0u) {
            DrawPixel(x, y, color);
        }
        return;
    }
    float alpha = (float)color.a * coverage + 0.5f;
    if (alpha < 1.0f) {
        return;
    }
    if (alpha > 255.0f) {
        alpha = 255.0f;
    }
    Color px = { color.r, color.g, color.b, (unsigned char)alpha };
    DrawPixel(x, y, px);
}

static inline void av_plot_sdf(int x, int y, float sd, Color color)
{
    av_plot_coverage(x, y, AV_AA_REACH - sd, color);
}

/* Plot a pre-computed RGB with an interpolated base alpha scaled by coverage. */
static inline void av_plot_rgba(int x, int y, unsigned char r, unsigned char g,
                                unsigned char b, float base_alpha, float coverage)
{
    if (!(coverage > 0.0f)) {
        return;
    }
    if (coverage > 1.0f) {
        coverage = 1.0f;
    }
    float alpha = base_alpha * coverage + 0.5f;
    if (alpha < 1.0f) {
        return;
    }
    if (alpha > 255.0f) {
        alpha = 255.0f;
    }
    Color px = { r, g, b, (unsigned char)alpha };
    DrawPixel(x, y, px);
}

static inline unsigned char av_round_u8(float v)
{
    if (!(v > 0.0f)) {
        return 0;
    }
    if (v >= 255.0f) {
        return 255;
    }
    return (unsigned char)(v + 0.5f);
}

/* Fill an inclusive horizontal span of full-coverage pixels with one opaque
 * (or constant-alpha) rectangle. The engine paints a span with 32-bit pair /
 * PIE stores and the exact same RGB565 blend formula as DrawPixel(), so the
 * pixels are bit-identical to a per-pixel loop, without the per-pixel call,
 * camera transform, bounds/scissor checks and counter updates. */
static inline void av_fill_span(int y, int x0, int x1, Color color)
{
    if (x1 < x0) {
        return;
    }
    if (x1 == x0) {
        DrawPixel(x0, y, color);
        return;
    }
    DrawRectangle(x0, y, x1 - x0 + 1, 1, color);
}

/* Flush a pending run of full-coverage pixels on row y. run_hi < run_lo means
 * no run is pending. */
static inline void av_run_flush(int y, int *run_lo, int *run_hi, Color color)
{
    if (*run_hi >= *run_lo) {
        av_fill_span(y, *run_lo, *run_hi, color);
        *run_hi = -1;
    }
}

/* Clamp continuous geometric bounds to the framebuffer and return the range
 * of integer pixel indices whose centers can be covered. */
static bool av_pixel_bounds(float minx, float miny, float maxx, float maxy,
                            int *x0, int *y0, int *x1, int *y1)
{
    if (!(minx <= maxx) || !(miny <= maxy)) {
        return false;
    }
    int sw = GetScreenWidth();
    int sh = GetScreenHeight();
    if (sw <= 0 || sh <= 0) {
        return false;
    }
    float lx = minx - AV_FILTER;
    float ly = miny - AV_FILTER;
    float hx = maxx + AV_FILTER;
    float hy = maxy + AV_FILTER;
    if (!isfinite(lx) || !isfinite(ly) || !isfinite(hx) || !isfinite(hy)) {
        return false;
    }
    if (hx < 0.0f || hy < 0.0f || lx > (float)sw || ly > (float)sh) {
        return false;
    }
    if (lx < -2.0f) {
        lx = -2.0f;
    }
    if (ly < -2.0f) {
        ly = -2.0f;
    }
    if (hx > (float)sw + 2.0f) {
        hx = (float)sw + 2.0f;
    }
    if (hy > (float)sh + 2.0f) {
        hy = (float)sh + 2.0f;
    }
    int ix0 = (int)floorf(lx - 0.5f);
    int ix1 = (int)ceilf(hx - 0.5f);
    int iy0 = (int)floorf(ly - 0.5f);
    int iy1 = (int)ceilf(hy - 0.5f);
    if (ix0 < 0) {
        ix0 = 0;
    }
    if (iy0 < 0) {
        iy0 = 0;
    }
    if (ix1 >= sw) {
        ix1 = sw - 1;
    }
    if (iy1 >= sh) {
        iy1 = sh - 1;
    }
    if (ix0 > ix1 || iy0 > iy1) {
        return false;
    }
    *x0 = ix0;
    *y0 = iy0;
    *x1 = ix1;
    *y1 = iy1;
    return true;
}

/* Rounded-rect signed distance from box coordinates qx, qy: corner sqrt only
 * when both are positive, otherwise max(qx, qy) - r. Bit-identical to the
 * original clamp/sqrt sequence (sqrtf(x*x) == x for non-negative normals). */
static inline float av_round_box_d(float qx, float qy, float r)
{
    if (qx > 0.0f && qy > 0.0f) {
        return sqrtf(qx * qx + qy * qy) - r;
    }
    float m = qx > qy ? qx : qy;
    return m - r;
}

static inline void av_round_fill_pixel(int px, int py, float cx, float qxbase,
                                       float qlimit, float qy, float r,
                                       bool has_full_q, float full_q, Color color)
{
    float fx = (float)px + 0.5f;
    float qx = fabsf(fx - cx) - qxbase;
    if (qx > qlimit) {
        return;
    }
    if (has_full_q && qx <= full_q) {
        DrawPixel(px, py, color);
        return;
    }
    float d = av_round_box_d(qx, qy, r);
    if (d < AV_AA_REACH) {
        av_plot_sdf(px, py, d, color);
    }
}

static inline void av_round_fill_top_pixel(int px, int py, float cx, float qxbase,
                                           float qlimit, float qy, float r,
                                           bool has_corner_full, float corner_r2,
                                           Color c_const, Color color)
{
    float fx = (float)px + 0.5f;
    float qx = fabsf(fx - cx) - qxbase;
    if (qx > qlimit) {
        return;
    }
    if (qx <= 0.0f) {
        DrawPixel(px, py, c_const);
        return;
    }
    if (has_corner_full && qx * qx + qy * qy <= corner_r2) {
        DrawPixel(px, py, color);
        return;
    }
    float d = sqrtf(qx * qx + qy * qy) - r;
    if (d < AV_AA_REACH) {
        av_plot_sdf(px, py, d, color);
    }
}

static inline void av_grad_solid_pixel(int px, int py, float cx, float qxbase,
                                       float qlimit, float qy, float r,
                                       bool has_full_q, float full_q,
                                       unsigned char cr, unsigned char cg,
                                       unsigned char cb, float base_a,
                                       Color row_color)
{
    float fx = (float)px + 0.5f;
    float qx = fabsf(fx - cx) - qxbase;
    if (qx > qlimit) {
        return;
    }
    if (has_full_q && qx <= full_q) {
        DrawPixel(px, py, row_color);
        return;
    }
    float d = av_round_box_d(qx, qy, r);
    if (d < AV_AA_REACH) {
        av_plot_rgba(px, py, cr, cg, cb, base_a, AV_AA_REACH - d);
    }
}

static inline void av_grad_top_pixel(int px, int py, float cx, float qxbase,
                                     float qlimit, float qy, float r,
                                     bool has_corner_full, float corner_r2,
                                     unsigned char cr, unsigned char cg,
                                     unsigned char cb, float base_a,
                                     Color row_color, Color c_const)
{
    float fx = (float)px + 0.5f;
    float qx = fabsf(fx - cx) - qxbase;
    if (qx > qlimit) {
        return;
    }
    if (qx <= 0.0f) {
        DrawPixel(px, py, c_const);
        return;
    }
    if (has_corner_full && qx * qx + qy * qy <= corner_r2) {
        DrawPixel(px, py, row_color);
        return;
    }
    float d = sqrtf(qx * qx + qy * qy) - r;
    if (d < AV_AA_REACH) {
        av_plot_rgba(px, py, cr, cg, cb, base_a, AV_AA_REACH - d);
    }
}

typedef struct {
    int lo;
    int hi;
} av_xspan_t;

/* Integer x range whose pixel centers satisfy |fx - cx| <= half (margin is
 * already baked into `half`). */
static void av_fast_span(float cx, float half, int clip_x0, int clip_x1,
                         int *lo_out, int *hi_out)
{
    *lo_out = 1;
    *hi_out = 0;
    if (!(half > 0.0f)) {
        return;
    }
    int lo = (int)ceilf(cx - half - 0.5f);
    int hi = (int)floorf(cx + half - 0.5f);
    if (lo < clip_x0) {
        lo = clip_x0;
    }
    if (hi > clip_x1) {
        hi = clip_x1;
    }
    *lo_out = lo;
    *hi_out = hi;
}

/* Conservative horizontal spans of an annulus on integer row y. The inner
 * hole is skipped with a 2 px safety margin; callers still run the exact
 * per-pixel radius checks, so rounding at boundaries never drops a pixel. */
static int av_annulus_spans(int y, float cy, float rin2, float rout2,
                            bool has_inner, float cx,
                            int clip_x0, int clip_x1, av_xspan_t out[2])
{
    float dy = ((float)y + 0.5f) - cy;
    float dy2 = dy * dy;
    if (dy2 > rout2) {
        return 0;
    }
    float hout = sqrtf(rout2 - dy2);
    int lo = (int)floorf(cx - hout - 0.5f) - 2;
    int hi = (int)ceilf(cx + hout - 0.5f) + 2;
    if (lo < clip_x0) {
        lo = clip_x0;
    }
    if (hi > clip_x1) {
        hi = clip_x1;
    }
    if (lo > hi) {
        return 0;
    }
    int hlo = 1;
    int hhi = 0;
    if (has_inner && dy2 < rin2) {
        float hin = sqrtf(rin2 - dy2);
        if (hin > 2.0f) {
            float safe = hin - 2.0f;
            hlo = (int)ceilf(cx - safe - 0.5f);
            hhi = (int)floorf(cx + safe - 0.5f);
        }
    }
    if (hlo <= hhi && hhi >= lo && hlo <= hi) {
        int cnt = 0;
        if (lo <= hlo - 1) {
            out[cnt].lo = lo;
            out[cnt].hi = hlo - 1;
            ++cnt;
        }
        if (hhi + 1 <= hi) {
            out[cnt].lo = hhi + 1;
            out[cnt].hi = hi;
            ++cnt;
        }
        return cnt;
    }
    out[0].lo = lo;
    out[0].hi = hi;
    return 1;
}

/* Polynomial atan on |z| <= tan(pi/8) ~= 0.41421356. Truncation error at the
 * interval end is < 2e-7 rad (float rounding dominates, < 1e-6 rad). */
static inline float av_atan_poly(float z)
{
    float z2 = z * z;
    float p = 1.0f / 13.0f;
    p = -1.0f / 11.0f + z2 * p;
    p = 1.0f / 9.0f + z2 * p;
    p = -1.0f / 7.0f + z2 * p;
    p = 1.0f / 5.0f + z2 * p;
    p = -1.0f / 3.0f + z2 * p;
    p = 1.0f + z2 * p;
    return z * p;
}

/* Fast atan2 for angle-domain patterns (dashed ring, hatch phase). Accuracy is
 * ~1e-6 rad (< 0.001 px at radius 146), avoiding libm atan2 cost per pixel. */
static inline float av_fast_atan2(float y, float x)
{
    float ax = fabsf(x);
    float ay = fabsf(y);
    if (ax == 0.0f && ay == 0.0f) {
        return 0.0f;
    }
    float z;
    bool swap = ay > ax;
    if (swap) {
        z = (ay > 0.0f) ? ax / ay : 0.0f;
    } else {
        z = (ax > 0.0f) ? ay / ax : 0.0f;
    }
    float r;
    if (z > 0.41421356f) {
        float w = (z - 1.0f) / (z + 1.0f);
        r = 0.7853981633974483f + av_atan_poly(w);
    } else {
        r = av_atan_poly(z);
    }
    if (swap) {
        r = AV_HALF_PI - r;
    }
    if (x < 0.0f) {
        r = AV_PI - r;
    }
    if (y < 0.0f) {
        r = -r;
    }
    return r;
}

static inline float av_wrap_two_pi(float a)
{
    a = a - floorf(a * (1.0f / AV_TWO_PI)) * AV_TWO_PI;
    if (a < 0.0f) {
        a += AV_TWO_PI;
    }
    if (a >= AV_TWO_PI) {
        a -= AV_TWO_PI;
    }
    return a;
}

static inline float av_normalize_deg(float deg)
{
    deg = fmodf(deg, 360.0f);
    if (deg < 0.0f) {
        deg += 360.0f;
    }
    return deg;
}

/* Bounding box of the arc spine (circle radius R from start through sweep).
 * The tube bounds are this box expanded by width/2. */
static void av_arc_spine_bounds(float cx, float cy, float radius,
                                float start_rad, float sweep_rad, bool full,
                                float *minx, float *miny,
                                float *maxx, float *maxy)
{
    if (full) {
        *minx = cx - radius;
        *maxx = cx + radius;
        *miny = cy - radius;
        *maxy = cy + radius;
        return;
    }
    float x0 = cosf(start_rad) * radius;
    float y0 = sinf(start_rad) * radius;
    float end_rad = start_rad + sweep_rad;
    float x1 = cosf(end_rad) * radius;
    float y1 = sinf(end_rad) * radius;
    float lo_x = x0 < x1 ? x0 : x1;
    float hi_x = x0 > x1 ? x0 : x1;
    float lo_y = y0 < y1 ? y0 : y1;
    float hi_y = y0 > y1 ? y0 : y1;
    /* Cardinal extrema interleaved with the swept span. */
    for (int k = 0; k < 4; ++k) {
        float card = (float)k * AV_HALF_PI;
        float delta = av_wrap_two_pi(card - start_rad);
        if (delta <= sweep_rad + 1e-6f) {
            float px = 0.0f;
            float py = 0.0f;
            if (k == 0) {
                px = radius;
            } else if (k == 1) {
                py = radius;
            } else if (k == 2) {
                px = -radius;
            } else {
                py = -radius;
            }
            if (px < lo_x) {
                lo_x = px;
            }
            if (px > hi_x) {
                hi_x = px;
            }
            if (py < lo_y) {
                lo_y = py;
            }
            if (py > hi_y) {
                hi_y = py;
            }
        }
    }
    *minx = cx + lo_x;
    *maxx = cx + hi_x;
    *miny = cy + lo_y;
    *maxy = cy + hi_y;
}

/* ------------------------------------------------------------------------- */
/* Public primitives                                                        */
/* ------------------------------------------------------------------------- */

void av_draw_ring_arc(float cx, float cy, float radius, float width,
                      float start_deg, float sweep_deg, Color color)
{
    if (color.a == 0 || !isfinite(cx) || !isfinite(cy) ||
        !isfinite(radius) || !isfinite(width) ||
        !isfinite(start_deg) || !isfinite(sweep_deg)) {
        return;
    }
    if (!(radius >= 0.0f) || !(width > 0.0f) || !(sweep_deg > 0.0f)) {
        return;
    }
    float sweep_clamped = sweep_deg > 360.0f ? 360.0f : sweep_deg;
    bool full = sweep_clamped >= 360.0f;
    float sweep_rad = full ? AV_TWO_PI : sweep_clamped * AV_DEG2RAD;
    float start_rad = av_normalize_deg(start_deg) * AV_DEG2RAD;
    float half = 0.5f * width;

    float u0x = cosf(start_rad);
    float u0y = sinf(start_rad);
    float end_rad = start_rad + sweep_rad;
    float u1x = cosf(end_rad);
    float u1y = sinf(end_rad);
    float e0x = u0x * radius;
    float e0y = u0y * radius;
    float e1x = u1x * radius;
    float e1y = u1y * radius;

    float minx, miny, maxx, maxy;
    av_arc_spine_bounds(cx, cy, radius, start_rad, sweep_rad, full,
                        &minx, &miny, &maxx, &maxy);
    int x0, y0, x1, y1;
    if (!av_pixel_bounds(minx - half, miny - half, maxx + half, maxy + half,
                         &x0, &y0, &x1, &y1)) {
        return;
    }

    float rout = radius + half + AV_FILTER;
    float rin = radius - half - AV_FILTER;
    if (rin < 0.0f) {
        rin = 0.0f;
    }
    float rout2 = rout * rout;
    float rin2 = rin * rin;
    bool has_inner = rin > 0.0f;
    bool short_span = sweep_rad <= AV_PI;
    /* Full coverage holds when |r - radius| <= half - 0.5; keep a 0.01 px
     * safety margin so the fast path can never flip the clamped alpha. */
    bool full_band = half > 0.51f;
    float full_in = radius - (half - 0.51f);
    bool has_full_in = full_band && full_in > 0.0f;
    float full_in2 = has_full_in ? full_in * full_in : 0.0f;
    float full_out = radius + (half - 0.51f);
    float full_out2 = full_band ? full_out * full_out : 0.0f;
    /* Round end caps reach full coverage when the distance to the nearer
     * spine endpoint is <= half - 0.51; collect those pixels into row runs
     * exactly like the annular band. */
    float full_cap_r = half - 0.51f;
    bool has_full_cap = full_cap_r > 0.0f;
    float full_cap_r2 = has_full_cap ? full_cap_r * full_cap_r : 0.0f;

    for (int y = y0; y <= y1; ++y) {
        float py = ((float)y + 0.5f) - cy;
        av_xspan_t spans[2];
        int nspans = av_annulus_spans(y, cy, rin2, rout2, has_inner, cx,
                                      x0, x1, spans);
        for (int si = 0; si < nspans; ++si) {
            int run_lo = 0;
            int run_hi = -1;
            for (int x = spans[si].lo; x <= spans[si].hi; ++x) {
                float px = ((float)x + 0.5f) - cx;
                float r2 = px * px + py * py;
                bool full_cov = false;
                if (r2 <= rout2 && !(has_inner && r2 < rin2)) {
                    if (full) {
                        if (full_band && r2 <= full_out2 &&
                            (!has_full_in || r2 >= full_in2)) {
                            full_cov = true;
                        } else {
                            av_run_flush(y, &run_lo, &run_hi, color);
                            float d_spine = fabsf(sqrtf(r2) - radius);
                            av_plot_sdf(x, y, d_spine - half, color);
                        }
                    } else {
                        float c0 = u0x * py - u0y * px;
                        float c1 = px * u1y - py * u1x;
                        bool in_span = short_span ? (c0 >= 0.0f && c1 >= 0.0f)
                                                  : (c0 >= 0.0f || c1 >= 0.0f);
                        if (in_span) {
                            if (full_band && r2 <= full_out2 &&
                                (!has_full_in || r2 >= full_in2)) {
                                full_cov = true;
                            } else {
                                av_run_flush(y, &run_lo, &run_hi, color);
                                float d_spine = fabsf(sqrtf(r2) - radius);
                                av_plot_sdf(x, y, d_spine - half, color);
                            }
                        } else {
                            float dx0 = px - e0x;
                            float dy0 = py - e0y;
                            float dx1 = px - e1x;
                            float dy1 = py - e1y;
                            float d0 = dx0 * dx0 + dy0 * dy0;
                            float d1 = dx1 * dx1 + dy1 * dy1;
                            if (has_full_cap &&
                                (d0 < d1 ? d0 <= full_cap_r2
                                         : d1 <= full_cap_r2)) {
                                full_cov = true;
                            } else {
                                av_run_flush(y, &run_lo, &run_hi, color);
                                float d_spine = sqrtf(d0 < d1 ? d0 : d1);
                                av_plot_sdf(x, y, d_spine - half, color);
                            }
                        }
                    }
                }
                if (full_cov) {
                    if (run_hi < run_lo) {
                        run_lo = x;
                    }
                    run_hi = x;
                } else {
                    av_run_flush(y, &run_lo, &run_hi, color);
                }
            }
            av_run_flush(y, &run_lo, &run_hi, color);
        }
    }
}

void av_draw_ring_dashed(float cx, float cy, float radius, float width,
                         float start_deg, float sweep_deg,
                         float dash_deg, float gap_deg, Color color)
{
    if (color.a == 0 || !isfinite(cx) || !isfinite(cy) ||
        !isfinite(radius) || !isfinite(width) ||
        !isfinite(start_deg) || !isfinite(sweep_deg) ||
        !isfinite(dash_deg) || !isfinite(gap_deg)) {
        return;
    }
    if (!(radius >= 0.0f) || !(width > 0.0f) || !(sweep_deg > 0.0f) ||
        !(dash_deg > 0.0f)) {
        return;
    }
    if (!(gap_deg > 0.0f)) {
        /* No gap: identical to a solid round-capped arc. */
        av_draw_ring_arc(cx, cy, radius, width, start_deg, sweep_deg, color);
        return;
    }
    float sweep_clamped = sweep_deg > 360.0f ? 360.0f : sweep_deg;
    bool full = sweep_clamped >= 360.0f;
    float sweep_rad = full ? AV_TWO_PI : sweep_clamped * AV_DEG2RAD;
    float start_rad = av_normalize_deg(start_deg) * AV_DEG2RAD;
    float half = 0.5f * width;

    float pitch = (dash_deg + gap_deg) * AV_DEG2RAD;
    if (!(pitch > 1e-6f)) {
        av_draw_ring_arc(cx, cy, radius, width, start_deg, sweep_deg, color);
        return;
    }
    float dash_rad = dash_deg * AV_DEG2RAD;
    if (dash_rad > pitch) {
        dash_rad = pitch;
    }

    /* Angle (relative to start) where the last dash ends. */
    float k = floorf(sweep_rad / pitch);
    float last_start = k * pitch;
    if (last_start >= sweep_rad - 1e-5f) {
        k -= 1.0f;
        last_start = k * pitch;
    }
    if (k < 0.0f) {
        last_start = 0.0f;
    }
    float last_end_rad = last_start + dash_rad;
    if (last_end_rad > sweep_rad) {
        last_end_rad = sweep_rad;
    }
    float last_ex = cosf(last_end_rad) * radius;
    float last_ey = sinf(last_end_rad) * radius;

    float u0x = cosf(start_rad);
    float u0y = sinf(start_rad);
    float minx, miny, maxx, maxy;
    av_arc_spine_bounds(cx, cy, radius, start_rad, sweep_rad, full,
                        &minx, &miny, &maxx, &maxy);
    int x0, y0, x1, y1;
    if (!av_pixel_bounds(minx - half, miny - half, maxx + half, maxy + half,
                         &x0, &y0, &x1, &y1)) {
        return;
    }

    float reach = half + AV_FILTER;
    float rout = radius + reach;
    float rout2 = rout * rout;
    bool has_inner = radius > reach;
    float rin = radius - reach;
    float rin2 = has_inner ? rin * rin : 0.0f;

    for (int y = y0; y <= y1; ++y) {
        float py = ((float)y + 0.5f) - cy;
        av_xspan_t spans[2];
        int nspans = av_annulus_spans(y, cy, rin2, rout2, has_inner, cx,
                                      x0, x1, spans);
        for (int si = 0; si < nspans; ++si) {
            for (int x = spans[si].lo; x <= spans[si].hi; ++x) {
                float px = ((float)x + 0.5f) - cx;
                float r2 = px * px + py * py;
                if (r2 > rout2) {
                    continue;
                }
                if (has_inner && r2 < rin2) {
                    continue;
                }
                float r = sqrtf(r2);
                float u = r - radius;
                if (fabsf(u) > reach) {
                    continue;
                }
                /* Rotated frame: a along start ray, b clockwise tangent. */
                float a = px * u0x + py * u0y;
                float b = u0x * py - u0y * px;
                float delta = av_fast_atan2(b, a);
                if (delta < 0.0f) {
                    delta += AV_TWO_PI;
                }
                if (delta >= AV_TWO_PI) {
                    delta = 0.0f;
                }

                float d;
                if (delta > sweep_rad) {
                    /* Outside the swept sector: nearest spine points are the two
                     * outer endpoints (angle 0 and last_end_rad). */
                    float d0x = a - radius;
                    float d1x = a - last_ex;
                    float d1y = b - last_ey;
                    float dist0 = d0x * d0x + b * b;
                    float dist1 = d1x * d1x + d1y * d1y;
                    d = sqrtf(dist0 < dist1 ? dist0 : dist1) - half;
                } else {
                    float phase = delta - floorf(delta / pitch) * pitch;
                    if (phase < 0.0f) {
                        phase += pitch;
                    }
                    if (phase >= pitch) {
                        phase -= pitch;
                    }
                    if (phase <= dash_rad) {
                        d = fabsf(u) - half;
                    } else {
                        /* Inside a gap: nearest spine points are the previous
                         * dash end, the next dash start (when it exists) and the
                         * two outer endpoints for wrap-around gaps. */
                        float dr = u * u;
                        float dp = phase - dash_rad;
                        float dn = pitch - phase;
                        float next_start = delta + dn;
                        bool has_next = next_start <= last_end_rad + 1e-4f;
                        float d0x = a - radius;
                        float cand0 = d0x * d0x + b * b;
                        float d1x = a - last_ex;
                        float d1y = b - last_ey;
                        float cand1 = d1x * d1x + d1y * d1y;
                        /* Prove the pixel is beyond AA reach before sinf():
                         * sin(x) >= x - x^3/6 on [0,1]; 0.975 factor and
                         * 0.02 px margin keep every candidate bounded below. */
                        float limit_r = half + AV_AA_REACH + 0.02f;
                        float limit2 = limit_r * limit_r;
                        if (dr < limit2 || cand0 < limit2 || cand1 < limit2) {
                            float xp = 0.5f * dp;
                            float lbp = 0.0f;
                            if (xp > 0.0f && xp <= 1.0f) {
                                lbp = xp - xp * xp * xp / 6.0f;
                            }
                            float prev_lb = dr + 3.9f * r * radius * lbp * lbp;
                            float next_lb = limit2;
                            if (has_next) {
                                float xn = 0.5f * dn;
                                float lbn = 0.0f;
                                if (xn > 0.0f && xn <= 1.0f) {
                                    lbn = xn - xn * xn * xn / 6.0f;
                                }
                                next_lb = dr + 3.9f * r * radius * lbn * lbn;
                            }
                            float min_lb = prev_lb < next_lb ? prev_lb : next_lb;
                            if (cand0 < min_lb) {
                                min_lb = cand0;
                            }
                            if (cand1 < min_lb) {
                                min_lb = cand1;
                            }
                            if (min_lb >= limit2) {
                                continue;
                            }
                        } else {
                            continue;
                        }
                        float sp = sinf(0.5f * dp);
                        float best = dr + 4.0f * r * radius * sp * sp;
                        if (has_next) {
                            float sn = sinf(0.5f * dn);
                            float cand = dr + 4.0f * r * radius * sn * sn;
                            if (cand < best) {
                                best = cand;
                            }
                        }
                        if (cand0 < best) {
                            best = cand0;
                        }
                        if (cand1 < best) {
                            best = cand1;
                        }
                        d = sqrtf(best) - half;
                    }
                }
                if (d < AV_AA_REACH) {
                    av_plot_sdf(x, y, d, color);
                }
            }
        }
    }
}

void av_draw_ring_hatch(float cx, float cy, float radius, float width,
                        float start_deg, float sweep_deg,
                        float spacing_px, float thickness, Color color)
{
    if (color.a == 0 || !isfinite(cx) || !isfinite(cy) ||
        !isfinite(radius) || !isfinite(width) ||
        !isfinite(start_deg) || !isfinite(sweep_deg) ||
        !isfinite(spacing_px) || !isfinite(thickness)) {
        return;
    }
    if (!(radius >= 0.0f) || !(width > 0.0f) || !(sweep_deg > 0.0f) ||
        !(spacing_px > 0.0f) || !(thickness > 0.0f)) {
        return;
    }
    float sweep_clamped = sweep_deg > 360.0f ? 360.0f : sweep_deg;
    bool full = sweep_clamped >= 360.0f;
    float sweep_rad = full ? AV_TWO_PI : sweep_clamped * AV_DEG2RAD;
    float start_rad = av_normalize_deg(start_deg) * AV_DEG2RAD;
    float half = 0.5f * width;

    float u0x = cosf(start_rad);
    float u0y = sinf(start_rad);
    float end_rad = start_rad + sweep_rad;
    float u1x = cosf(end_rad);
    float u1y = sinf(end_rad);
    float e0x = u0x * radius;
    float e0y = u0y * radius;
    float e1x = u1x * radius;
    float e1y = u1y * radius;

    float minx, miny, maxx, maxy;
    av_arc_spine_bounds(cx, cy, radius, start_rad, sweep_rad, full,
                        &minx, &miny, &maxx, &maxy);
    int x0, y0, x1, y1;
    if (!av_pixel_bounds(minx - half, miny - half, maxx + half, maxy + half,
                         &x0, &y0, &x1, &y1)) {
        return;
    }

    float rout = radius + half + AV_FILTER;
    float rin = radius - half - AV_FILTER;
    if (rin < 0.0f) {
        rin = 0.0f;
    }
    float rout2 = rout * rout;
    float rin2 = rin * rin;
    bool has_inner = rin > 0.0f;
    bool short_span = sweep_rad <= AV_PI;

    /* Local 45-degree stripes have a phase holonomy around a closed loop;
     * when the loop is closed (or the gap is narrower than the caps) snap the
     * spacing by <1% so an integer number of stripes fits the circumference
     * and the pattern wraps without a seam. */
    bool periodic = full || ((AV_TWO_PI - sweep_rad) * radius < half) ||
                    (radius <= half);
    float spacing = spacing_px;
    if (periodic && radius > 0.0f) {
        float n = floorf((AV_TWO_PI * radius) / spacing_px + 0.5f);
        if (n >= 1.0f) {
            float snapped = (AV_TWO_PI * radius) / n;
            if (snapped > 1e-4f) {
                spacing = snapped;
            }
        }
    }
    float cap_margin = (radius > half) ? (asinf(half / radius) + 0.05f) : AV_PI;

    for (int y = y0; y <= y1; ++y) {
        float py = ((float)y + 0.5f) - cy;
        av_xspan_t spans[2];
        int nspans = av_annulus_spans(y, cy, rin2, rout2, has_inner, cx,
                                      x0, x1, spans);
        for (int si = 0; si < nspans; ++si) {
            for (int x = spans[si].lo; x <= spans[si].hi; ++x) {
                float px = ((float)x + 0.5f) - cx;
                float r2 = px * px + py * py;
                if (r2 > rout2) {
                    continue;
                }
                if (has_inner && r2 < rin2) {
                    continue;
                }
                float r = sqrtf(r2);
                float d_clip;
                if (full) {
                    d_clip = fabsf(r - radius) - half;
                } else {
                    float c0 = u0x * py - u0y * px;
                    float c1 = px * u1y - py * u1x;
                    bool in_span = short_span ? (c0 >= 0.0f && c1 >= 0.0f)
                                              : (c0 >= 0.0f || c1 >= 0.0f);
                    if (in_span) {
                        d_clip = fabsf(r - radius) - half;
                    } else {
                        float dx0 = px - e0x;
                        float dy0 = py - e0y;
                        float dx1 = px - e1x;
                        float dy1 = py - e1y;
                        float d0 = dx0 * dx0 + dy0 * dy0;
                        float d1 = dx1 * dx1 + dy1 * dy1;
                        d_clip = sqrtf(d0 < d1 ? d0 : d1) - half;
                    }
                }
                float clip_cov = AV_AA_REACH - d_clip;
                if (!(clip_cov > 0.0f)) {
                    continue;
                }
                if (clip_cov > 1.0f) {
                    clip_cov = 1.0f;
                }

                /* Angle after start (clockwise) in the rotated frame. */
                float a = px * u0x + py * u0y;
                float b = u0x * py - u0y * px;
                float raw = av_fast_atan2(b, a);
                float delta;
                if (periodic) {
                    delta = raw >= 0.0f ? raw : raw + AV_TWO_PI;
                    if (delta >= AV_TWO_PI) {
                        delta = 0.0f;
                    }
                } else if (raw >= 0.0f) {
                    delta = raw;
                } else {
                    float pos = raw + AV_TWO_PI;
                    if (pos <= sweep_rad + cap_margin) {
                        delta = pos; /* just past end angle (end cap) */
                    } else {
                        delta = raw; /* just before start angle (start cap) */
                    }
                }

                /* Unwrapped local coordinates: v = R * delta (arc length along
                 * centerline), u = r - R (radial offset). Lines at +45 degrees to
                 * the local radial satisfy q = v - u = const. */
                float q = radius * delta - (r - radius);
                float m = q - floorf(q / spacing) * spacing;
                if (m < 0.0f) {
                    m += spacing;
                }
                if (m >= spacing) {
                    m -= spacing;
                }
                float dist = fabsf(m - 0.5f * spacing);
                float d_stripe = dist * AV_INV_SQRT2 - 0.5f * thickness;
                float stripe_cov = AV_AA_REACH - d_stripe;
                if (!(stripe_cov > 0.0f)) {
                    continue;
                }
                if (stripe_cov > 1.0f) {
                    stripe_cov = 1.0f;
                }
                av_plot_coverage(x, y, clip_cov * stripe_cov, color);
            }
        }
    }
}

void av_draw_disc(float cx, float cy, float radius, Color color)
{
    if (color.a == 0 || !isfinite(cx) || !isfinite(cy) ||
        !isfinite(radius) || !(radius > 0.0f)) {
        return;
    }
    int x0, y0, x1, y1;
    if (!av_pixel_bounds(cx - radius, cy - radius, cx + radius, cy + radius,
                         &x0, &y0, &x1, &y1)) {
        return;
    }
    float reach = radius + AV_FILTER;
    float reach2 = reach * reach;
    float full_r = radius - 0.51f;
    bool has_full = full_r > 0.0f;
    float full2 = has_full ? full_r * full_r : 0.0f;
    for (int y = y0; y <= y1; ++y) {
        float dy = ((float)y + 0.5f) - cy;
        float dy2 = dy * dy;
        int full_lo = x1 + 1;
        int full_hi = x1;
        if (has_full && dy2 <= full2) {
            /* Interior full-coverage span: expand by 1 px, then tighten with
             * the exact per-pixel test so float rounding can never drop or
             * add a pixel compared to the scalar loop. */
            float h = sqrtf(full2 - dy2);
            int lo = (int)ceilf(cx - h - 0.5f) - 1;
            int hi = (int)floorf(cx + h - 0.5f) + 1;
            if (lo < x0) {
                lo = x0;
            }
            if (hi > x1) {
                hi = x1;
            }
            while (lo <= hi) {
                float dx = ((float)lo + 0.5f) - cx;
                if (dx * dx + dy2 <= full2) {
                    break;
                }
                ++lo;
            }
            while (lo <= hi) {
                float dx = ((float)hi + 0.5f) - cx;
                if (dx * dx + dy2 <= full2) {
                    break;
                }
                --hi;
            }
            full_lo = lo;
            full_hi = hi;
        }
        int x = x0;
        for (; x < full_lo && x <= x1; ++x) {
            float dx = ((float)x + 0.5f) - cx;
            float d2 = dx * dx + dy2;
            if (d2 >= reach2) {
                continue;
            }
            if (has_full && d2 <= full2) {
                DrawPixel(x, y, color);
                continue;
            }
            av_plot_sdf(x, y, sqrtf(d2) - radius, color);
        }
        if (full_lo <= full_hi) {
            av_fill_span(y, full_lo, full_hi, color);
            x = full_hi + 1;
        }
        for (; x <= x1; ++x) {
            float dx = ((float)x + 0.5f) - cx;
            float d2 = dx * dx + dy2;
            if (d2 >= reach2) {
                continue;
            }
            if (has_full && d2 <= full2) {
                DrawPixel(x, y, color);
                continue;
            }
            av_plot_sdf(x, y, sqrtf(d2) - radius, color);
        }
    }
}

void av_draw_line_aa(float x0, float y0, float x1, float y1,
                     float width, Color color)
{
    if (color.a == 0 || !isfinite(x0) || !isfinite(y0) ||
        !isfinite(x1) || !isfinite(y1) ||
        !isfinite(width) || !(width > 0.0f)) {
        return;
    }
    float half = 0.5f * width;
    float vx = x1 - x0;
    float vy = y1 - y0;
    if (vx == 0.0f && vy == 0.0f) {
        av_draw_disc(x0, y0, half, color);
        return;
    }
    float minx = x0 < x1 ? x0 : x1;
    float maxx = x0 > x1 ? x0 : x1;
    float miny = y0 < y1 ? y0 : y1;
    float maxy = y0 > y1 ? y0 : y1;
    int bx0, by0, bx1, by1;
    if (!av_pixel_bounds(minx - half, miny - half, maxx + half, maxy + half,
                         &bx0, &by0, &bx1, &by1)) {
        return;
    }
    float len2 = vx * vx + vy * vy;
    float reach = half + AV_FILTER;
    float reach2 = reach * reach;
    float full_r = half - 0.51f;
    bool has_full = full_r > 0.0f;
    float full2 = has_full ? full_r * full_r : 0.0f;
    float len = sqrtf(len2);
    bool use_band = (vy != 0.0f) && isfinite(len2) && len2 > 1e-12f;
    float halfband = use_band ? (reach * len / fabsf(vy)) : 0.0f;
    if (!(halfband < 1.0e6f)) {
        use_band = false;
    }
    float inv_vy = use_band ? (1.0f / vy) : 0.0f;

    for (int y = by0; y <= by1; ++y) {
        float fy = (float)y + 0.5f;
        float lo_f;
        float hi_f;
        if (vy == 0.0f) {
            float dy = fy - y0;
            if (dy < 0.0f) {
                dy = -dy;
            }
            if (dy > reach) {
                continue;
            }
            lo_f = minx - reach;
            hi_f = maxx + reach;
        } else if (use_band) {
            float xline = x0 + (fy - y0) * vx * inv_vy;
            lo_f = xline - halfband;
            hi_f = xline + halfband;
            if (!isfinite(lo_f) || !isfinite(hi_f)) {
                lo_f = (float)bx0;
                hi_f = (float)bx1;
            }
        } else {
            lo_f = (float)bx0;
            hi_f = (float)bx1;
        }
        int lx = (int)floorf(lo_f - 0.5f) - 2;
        int hx = (int)ceilf(hi_f - 0.5f) + 2;
        if (lx < bx0) {
            lx = bx0;
        }
        if (hx > bx1) {
            hx = bx1;
        }
        if (lx > hx) {
            continue;
        }
        float py = fy - y0;
        for (int x = lx; x <= hx; ++x) {
            float px = ((float)x + 0.5f) - x0;
            float ex;
            float ey;
            if (len2 > 1e-12f) {
                float t = (px * vx + py * vy) / len2;
                if (t < 0.0f) {
                    t = 0.0f;
                } else if (t > 1.0f) {
                    t = 1.0f;
                }
                ex = px - t * vx;
                ey = py - t * vy;
            } else {
                ex = px;
                ey = py;
            }
            float d2 = ex * ex + ey * ey;
            if (d2 >= reach2) {
                continue;
            }
            if (has_full && d2 <= full2) {
                DrawPixel(x, y, color);
                continue;
            }
            av_plot_sdf(x, y, sqrtf(d2) - half, color);
        }
    }
}

static inline void av_rect_aa_edge_pixel(int px, int py, float fx, float x,
                                         float xr, float fy, float y, float yb,
                                         float iy, Color color)
{
    float ix = fminf(fx - x, xr - fx);
    float d;
    if (ix > 0.0f && iy > 0.0f) {
        d = -fminf(ix, iy);
    } else {
        float ox = fmaxf(fmaxf(x - fx, fx - xr), 0.0f);
        float oy = fmaxf(fmaxf(y - fy, fy - yb), 0.0f);
        d = sqrtf(ox * ox + oy * oy);
    }
    if (d < AV_AA_REACH) {
        av_plot_sdf(px, py, d, color);
    }
}

void av_draw_rect_aa(float x, float y, float w, float h, Color color)
{
    if (color.a == 0 || !isfinite(x) || !isfinite(y) ||
        !isfinite(w) || !isfinite(h) || !(w > 0.0f) || !(h > 0.0f)) {
        return;
    }
    int x0, y0, x1, y1;
    if (!av_pixel_bounds(x, y, x + w, y + h, &x0, &y0, &x1, &y1)) {
        return;
    }
    float xr = x + w;
    float yb = y + h;
    /* Full-coverage x span (ix >= 0.5) does not depend on the row; tighten a
     * conservative estimate with the exact per-pixel expression used below. */
    int full_x_lo = x0;
    int full_x_hi = x1;
    while (full_x_lo <= full_x_hi) {
        float fx = (float)full_x_lo + 0.5f;
        if (fminf(fx - x, xr - fx) >= 0.5f) {
            break;
        }
        ++full_x_lo;
    }
    while (full_x_lo <= full_x_hi) {
        float fx = (float)full_x_hi + 0.5f;
        if (fminf(fx - x, xr - fx) >= 0.5f) {
            break;
        }
        --full_x_hi;
    }
    for (int py = y0; py <= y1; ++py) {
        float fy = (float)py + 0.5f;
        float iy = fminf(fy - y, yb - fy);
        if (iy >= 0.5f && full_x_lo <= full_x_hi) {
            for (int px = x0; px < full_x_lo; ++px) {
                av_rect_aa_edge_pixel(px, py, (float)px + 0.5f, x, xr, fy, y,
                                      yb, iy, color);
            }
            av_fill_span(py, full_x_lo, full_x_hi, color);
            for (int px = full_x_hi + 1; px <= x1; ++px) {
                av_rect_aa_edge_pixel(px, py, (float)px + 0.5f, x, xr, fy, y,
                                      yb, iy, color);
            }
        } else {
            for (int px = x0; px <= x1; ++px) {
                av_rect_aa_edge_pixel(px, py, (float)px + 0.5f, x, xr, fy, y,
                                      yb, iy, color);
            }
        }
    }
}

void av_draw_round_rect_fill(float x, float y, float w, float h,
                             float radius, Color color)
{
    if (color.a == 0 || !isfinite(x) || !isfinite(y) ||
        !isfinite(w) || !isfinite(h) || !isfinite(radius) ||
        !(w > 0.0f) || !(h > 0.0f)) {
        return;
    }
    float max_r = 0.5f * (w < h ? w : h);
    float r = radius;
    if (!(r > 0.0f)) {
        r = 0.0f;
    } else if (r > max_r) {
        r = max_r;
    }
    int x0, y0, x1, y1;
    if (!av_pixel_bounds(x, y, x + w, y + h, &x0, &y0, &x1, &y1)) {
        return;
    }
    float cx = x + 0.5f * w;
    float cy = y + 0.5f * h;
    float qlimit = r + AV_FILTER;
    float qxbase = 0.5f * w - r;
    float qybase = 0.5f * h - r;
    bool has_full_q = r > 0.51f;
    float full_q = has_full_q ? (r - 0.51f) : 0.0f;
    float corner_r = r - 0.51f;
    bool has_corner_full = corner_r > 0.0f;
    float corner_r2 = has_corner_full ? corner_r * corner_r : 0.0f;
    int fast_lo, fast_hi;
    av_fast_span(cx, has_full_q ? (qxbase + full_q - 1.0f) : 0.0f,
                 x0, x1, &fast_lo, &fast_hi);
    int fast0_lo, fast0_hi;
    av_fast_span(cx, qxbase > 1.0f ? (qxbase - 1.0f) : 0.0f,
                 x0, x1, &fast0_lo, &fast0_hi);
    for (int py = y0; py <= y1; ++py) {
        float fy = (float)py + 0.5f;
        float qy = fabsf(fy - cy) - qybase;
        if (qy > qlimit) {
            continue;
        }
        if (qy <= 0.0f) {
            if (fast_lo <= fast_hi) {
                for (int px = x0; px < fast_lo; ++px) {
                    av_round_fill_pixel(px, py, cx, qxbase, qlimit, qy, r,
                                        has_full_q, full_q, color);
                }
                av_fill_span(py, fast_lo, fast_hi, color);
                for (int px = fast_hi + 1; px <= x1; ++px) {
                    av_round_fill_pixel(px, py, cx, qxbase, qlimit, qy, r,
                                        has_full_q, full_q, color);
                }
            } else {
                for (int px = x0; px <= x1; ++px) {
                    av_round_fill_pixel(px, py, cx, qxbase, qlimit, qy, r,
                                        has_full_q, full_q, color);
                }
            }
            continue;
        }
        /* qy > 0: pixels with qx <= 0 share d = qy - r, so the scaled alpha is
         * constant across the row segment; compute it once. */
        float d_const = qy - r;
        float coverage = AV_AA_REACH - d_const;
        if (!(coverage > 0.0f)) {
            continue;
        }
        if (coverage > 1.0f) {
            coverage = 1.0f;
        }
        float alpha_f = (float)color.a * coverage + 0.5f;
        if (alpha_f < 1.0f) {
            continue;
        }
        if (alpha_f > 255.0f) {
            alpha_f = 255.0f;
        }
        Color c_const = { color.r, color.g, color.b, (unsigned char)alpha_f };
        if (fast0_lo <= fast0_hi) {
            for (int px = x0; px < fast0_lo; ++px) {
                av_round_fill_top_pixel(px, py, cx, qxbase, qlimit, qy, r,
                                        has_corner_full, corner_r2, c_const, color);
            }
            av_fill_span(py, fast0_lo, fast0_hi, c_const);
            for (int px = fast0_hi + 1; px <= x1; ++px) {
                av_round_fill_top_pixel(px, py, cx, qxbase, qlimit, qy, r,
                                        has_corner_full, corner_r2, c_const, color);
            }
        } else {
            for (int px = x0; px <= x1; ++px) {
                av_round_fill_top_pixel(px, py, cx, qxbase, qlimit, qy, r,
                                        has_corner_full, corner_r2, c_const, color);
            }
        }
    }
}

void av_draw_round_rect_stroke(float x, float y, float w, float h,
                               float radius, float thickness, Color color)
{
    if (color.a == 0 || !isfinite(x) || !isfinite(y) ||
        !isfinite(w) || !isfinite(h) || !isfinite(radius) ||
        !isfinite(thickness) || !(w > 0.0f) || !(h > 0.0f) ||
        !(thickness > 0.0f)) {
        return;
    }
    float max_r = 0.5f * (w < h ? w : h);
    float r = radius;
    if (!(r > 0.0f)) {
        r = 0.0f;
    } else if (r > max_r) {
        r = max_r;
    }
    /* Border is inset inside [x, x+w] x [y, y+h]; a border at least half the
     * short side collapses into a solid rounded rectangle. */
    if (thickness >= 0.5f * (w < h ? w : h)) {
        av_draw_round_rect_fill(x, y, w, h, r, color);
        return;
    }
    int x0, y0, x1, y1;
    if (!av_pixel_bounds(x, y, x + w, y + h, &x0, &y0, &x1, &y1)) {
        return;
    }
    float ix = x + thickness;
    float iy = y + thickness;
    float iw = w - 2.0f * thickness;
    float ih = h - 2.0f * thickness;
    float ir = r - thickness;
    if (ir < 0.0f) {
        ir = 0.0f;
    }
    float cx = x + 0.5f * w;
    float cy = y + 0.5f * h;
    float qlimit = r + AV_FILTER;
    float qxbase = 0.5f * w - r;
    float qybase = 0.5f * h - r;
    /* Inner rounded-rect coordinates, evaluated with the same expression
     * shape as the original av_sd_round_box() for bit-identical distances. */
    float icx = ix + 0.5f * iw;
    float icy = iy + 0.5f * ih;
    float iqxbase = 0.5f * iw - ir;
    float iqybase = 0.5f * ih - ir;
    bool inner_skip_ok = ir > 0.51f;
    float inner_skip_qy = ir - 0.51f;
    float inner_skip_half = iqxbase - 2.0f;
    for (int py = y0; py <= y1; ++py) {
        float fy = (float)py + 0.5f;
        float qy = fabsf(fy - cy) - qybase;
        if (qy > qlimit) {
            continue;
        }
        float qy_in = fabsf(fy - icy) - iqybase;
        int skip_lo = 1;
        int skip_hi = 0;
        if (inner_skip_ok && qy_in <= inner_skip_qy && inner_skip_half > 0.0f) {
            skip_lo = (int)ceilf(icx - inner_skip_half - 0.5f);
            skip_hi = (int)floorf(icx + inner_skip_half - 0.5f);
            if (skip_lo < x0) {
                skip_lo = x0;
            }
            if (skip_hi > x1) {
                skip_hi = x1;
            }
        }
        for (int px = x0; px <= x1; ++px) {
            if (px >= skip_lo && px <= skip_hi) {
                px = skip_hi;
                continue;
            }
            float fx = (float)px + 0.5f;
            float qx = fabsf(fx - cx) - qxbase;
            if (qx > qlimit) {
                continue;
            }
            float d_out = av_round_box_d(qx, qy, r);
            if (!(d_out < AV_AA_REACH)) {
                continue;
            }
            float qx_in = fabsf(fx - icx) - iqxbase;
            float d_in = av_round_box_d(qx_in, qy_in, ir);
            if (d_in <= -AV_AA_REACH) {
                continue;
            }
            float d = fmaxf(d_out, -d_in);
            if (d < AV_AA_REACH) {
                av_plot_sdf(px, py, d, color);
            }
        }
    }
}

void av_draw_round_rect_gradient_v(float x, float y, float w, float h,
                                   float radius, Color top, Color bottom)
{
    if (!isfinite(x) || !isfinite(y) || !isfinite(w) || !isfinite(h) ||
        !isfinite(radius) || !(w > 0.0f) || !(h > 0.0f) ||
        (top.a == 0 && bottom.a == 0)) {
        return;
    }
    float max_r = 0.5f * (w < h ? w : h);
    float r = radius;
    if (!(r > 0.0f)) {
        r = 0.0f;
    } else if (r > max_r) {
        r = max_r;
    }
    int x0, y0, x1, y1;
    if (!av_pixel_bounds(x, y, x + w, y + h, &x0, &y0, &x1, &y1)) {
        return;
    }
    float cx = x + 0.5f * w;
    float cy = y + 0.5f * h;
    float qlimit = r + AV_FILTER;
    float qxbase = 0.5f * w - r;
    float qybase = 0.5f * h - r;
    float dr = (float)bottom.r - (float)top.r;
    float dg = (float)bottom.g - (float)top.g;
    float db = (float)bottom.b - (float)top.b;
    float da = (float)bottom.a - (float)top.a;
    bool has_full_q = r > 0.51f;
    float full_q = has_full_q ? (r - 0.51f) : 0.0f;
    float corner_r = r - 0.51f;
    bool has_corner_full = corner_r > 0.0f;
    float corner_r2 = has_corner_full ? corner_r * corner_r : 0.0f;
    int fast_lo, fast_hi;
    av_fast_span(cx, has_full_q ? (qxbase + full_q - 1.0f) : 0.0f,
                 x0, x1, &fast_lo, &fast_hi);
    int fast0_lo, fast0_hi;
    av_fast_span(cx, qxbase > 1.0f ? (qxbase - 1.0f) : 0.0f,
                 x0, x1, &fast0_lo, &fast0_hi);

    for (int py = y0; py <= y1; ++py) {
        float fy = (float)py + 0.5f;
        float qy = fabsf(fy - cy) - qybase;
        if (qy > qlimit) {
            continue;
        }
        /* Vertical gradient parameter at the pixel-center row, clamped 0..1. */
        float t = (fy - y) / h;
        if (!(t > 0.0f)) {
            t = 0.0f;
        } else if (t > 1.0f) {
            t = 1.0f;
        }
        float base_a = (float)top.a + da * t;
        if (!(base_a > 0.0f)) {
            continue;
        }
        unsigned char cr = av_round_u8((float)top.r + dr * t);
        unsigned char cg = av_round_u8((float)top.g + dg * t);
        unsigned char cb = av_round_u8((float)top.b + db * t);
        unsigned char full_alpha = av_round_u8(base_a);
        if (full_alpha == 0u) {
            continue;
        }
        Color row_color = { cr, cg, cb, full_alpha };
        if (qy <= 0.0f) {
            if (fast_lo <= fast_hi) {
                for (int px = x0; px < fast_lo; ++px) {
                    av_grad_solid_pixel(px, py, cx, qxbase, qlimit, qy, r,
                                        has_full_q, full_q, cr, cg, cb, base_a,
                                        row_color);
                }
                av_fill_span(py, fast_lo, fast_hi, row_color);
                for (int px = fast_hi + 1; px <= x1; ++px) {
                    av_grad_solid_pixel(px, py, cx, qxbase, qlimit, qy, r,
                                        has_full_q, full_q, cr, cg, cb, base_a,
                                        row_color);
                }
            } else {
                for (int px = x0; px <= x1; ++px) {
                    av_grad_solid_pixel(px, py, cx, qxbase, qlimit, qy, r,
                                        has_full_q, full_q, cr, cg, cb, base_a,
                                        row_color);
                }
            }
            continue;
        }
        /* qy > 0: qx <= 0 shares d = qy - r and therefore one alpha value. */
        float d_const = qy - r;
        float coverage = AV_AA_REACH - d_const;
        if (!(coverage > 0.0f)) {
            continue;
        }
        if (coverage > 1.0f) {
            coverage = 1.0f;
        }
        float alpha_f = base_a * coverage + 0.5f;
        if (alpha_f < 1.0f) {
            continue;
        }
        if (alpha_f > 255.0f) {
            alpha_f = 255.0f;
        }
        Color c_const = { cr, cg, cb, (unsigned char)alpha_f };
        if (fast0_lo <= fast0_hi) {
            for (int px = x0; px < fast0_lo; ++px) {
                av_grad_top_pixel(px, py, cx, qxbase, qlimit, qy, r,
                                  has_corner_full, corner_r2, cr, cg, cb, base_a,
                                  row_color, c_const);
            }
            av_fill_span(py, fast0_lo, fast0_hi, c_const);
            for (int px = fast0_hi + 1; px <= x1; ++px) {
                av_grad_top_pixel(px, py, cx, qxbase, qlimit, qy, r,
                                  has_corner_full, corner_r2, cr, cg, cb, base_a,
                                  row_color, c_const);
            }
        } else {
            for (int px = x0; px <= x1; ++px) {
                av_grad_top_pixel(px, py, cx, qxbase, qlimit, qy, r,
                                  has_corner_full, corner_r2, cr, cg, cb, base_a,
                                  row_color, c_const);
            }
        }
    }
}

void av_draw_circle_glow(float cx, float cy, float radius,
                         float halo_radius, Color color)
{
    if (color.a == 0 || !isfinite(cx) || !isfinite(cy) ||
        !isfinite(radius) || !isfinite(halo_radius) || !(radius >= 0.0f)) {
        return;
    }
    /* No positive halo: degrade to a plain anti-aliased disc of `radius`. */
    if (!(halo_radius > radius + 1e-4f)) {
        av_draw_disc(cx, cy, radius, color);
        return;
    }
    int x0, y0, x1, y1;
    if (!av_pixel_bounds(cx - halo_radius, cy - halo_radius,
                         cx + halo_radius, cy + halo_radius,
                         &x0, &y0, &x1, &y1)) {
        return;
    }
    float halo2 = halo_radius * halo_radius;
    float halo_w = halo_radius - radius;
    float inv_halo_w = 1.0f / halo_w;
    float solid_r = radius - 0.001f;
    bool has_solid = solid_r > 0.0f;
    float solid2 = has_solid ? solid_r * solid_r : 0.0f;
    float base_alpha = (float)color.a;

    for (int y = y0; y <= y1; ++y) {
        float dy = ((float)y + 0.5f) - cy;
        float dy2 = dy * dy;
        if (dy2 >= halo2) {
            continue;
        }
        int solid_lo = x1 + 1;
        int solid_hi = x1;
        if (has_solid && dy2 <= solid2) {
            float h = sqrtf(solid2 - dy2);
            int lo = (int)ceilf(cx - h - 0.5f) - 1;
            int hi = (int)floorf(cx + h - 0.5f) + 1;
            if (lo < x0) {
                lo = x0;
            }
            if (hi > x1) {
                hi = x1;
            }
            while (lo <= hi) {
                float dx = ((float)lo + 0.5f) - cx;
                if (dx * dx + dy2 <= solid2) {
                    break;
                }
                ++lo;
            }
            while (lo <= hi) {
                float dx = ((float)hi + 0.5f) - cx;
                if (dx * dx + dy2 <= solid2) {
                    break;
                }
                --hi;
            }
            solid_lo = lo;
            solid_hi = hi;
        }
        int x = x0;
        for (; x < solid_lo && x <= x1; ++x) {
            float dx = ((float)x + 0.5f) - cx;
            float d2 = dx * dx + dy2;
            if (d2 >= halo2) {
                continue;
            }
            if (has_solid && d2 <= solid2) {
                DrawPixel(x, y, color);
                continue;
            }
            float d = sqrtf(d2);
            float cov;
            if (d <= radius) {
                cov = 1.0f;
            } else {
                float u = (d - radius) * inv_halo_w;
                if (u >= 1.0f) {
                    continue;
                }
                float s = 1.0f - u;
                float halo = s * s;
                /* Blend the 1px AA fringe of the solid core into the halo
                 * so a thin halo still has a smooth inner boundary. */
                float solid = (radius + AV_AA_REACH) - d;
                if (solid < 0.0f) {
                    solid = 0.0f;
                }
                cov = solid + (1.0f - solid) * halo;
            }
            av_plot_rgba(x, y, color.r, color.g, color.b, base_alpha, cov);
        }
        if (solid_lo <= solid_hi) {
            /* Fully inside the solid core: peak alpha = color.a. */
            av_fill_span(y, solid_lo, solid_hi, color);
            x = solid_hi + 1;
        }
        for (; x <= x1; ++x) {
            float dx = ((float)x + 0.5f) - cx;
            float d2 = dx * dx + dy2;
            if (d2 >= halo2) {
                continue;
            }
            if (has_solid && d2 <= solid2) {
                DrawPixel(x, y, color);
                continue;
            }
            float d = sqrtf(d2);
            float cov;
            if (d <= radius) {
                cov = 1.0f;
            } else {
                float u = (d - radius) * inv_halo_w;
                if (u >= 1.0f) {
                    continue;
                }
                float s = 1.0f - u;
                float halo = s * s;
                float solid = (radius + AV_AA_REACH) - d;
                if (solid < 0.0f) {
                    solid = 0.0f;
                }
                cov = solid + (1.0f - solid) * halo;
            }
            av_plot_rgba(x, y, color.r, color.g, color.b, base_alpha, cov);
        }
    }
}
