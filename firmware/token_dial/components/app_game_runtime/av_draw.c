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
    if (coverage > 1.0f) {
        coverage = 1.0f;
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

/* Signed distance to a rounded rectangle box (negative inside). */
static inline float av_sd_round_box(float px, float py, float x, float y,
                                    float w, float h, float r)
{
    float hw = 0.5f * w;
    float hh = 0.5f * h;
    float qx = fabsf(px - (x + hw)) - (hw - r);
    float qy = fabsf(py - (y + hh)) - (hh - r);
    float ox = qx > 0.0f ? qx : 0.0f;
    float oy = qy > 0.0f ? qy : 0.0f;
    float m = qx > qy ? qx : qy;
    if (m > 0.0f) {
        m = 0.0f;
    }
    return sqrtf(ox * ox + oy * oy) + m - r;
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

    for (int y = y0; y <= y1; ++y) {
        float py = ((float)y + 0.5f) - cy;
        for (int x = x0; x <= x1; ++x) {
            float px = ((float)x + 0.5f) - cx;
            float r2 = px * px + py * py;
            if (r2 > rout2) {
                continue;
            }
            if (has_inner && r2 < rin2) {
                continue;
            }
            float d_spine;
            if (full) {
                d_spine = fabsf(sqrtf(r2) - radius);
            } else {
                float c0 = u0x * py - u0y * px;
                float c1 = px * u1y - py * u1x;
                bool in_span = short_span ? (c0 >= 0.0f && c1 >= 0.0f)
                                          : (c0 >= 0.0f || c1 >= 0.0f);
                if (in_span) {
                    d_spine = fabsf(sqrtf(r2) - radius);
                } else {
                    float dx0 = px - e0x;
                    float dy0 = py - e0y;
                    float dx1 = px - e1x;
                    float dy1 = py - e1y;
                    float d0 = dx0 * dx0 + dy0 * dy0;
                    float d1 = dx1 * dx1 + dy1 * dy1;
                    d_spine = sqrtf(d0 < d1 ? d0 : d1);
                }
            }
            av_plot_sdf(x, y, d_spine - half, color);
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

    for (int y = y0; y <= y1; ++y) {
        float py = ((float)y + 0.5f) - cy;
        for (int x = x0; x <= x1; ++x) {
            float px = ((float)x + 0.5f) - cx;
            float r2 = px * px + py * py;
            if (r2 > (radius + reach) * (radius + reach)) {
                continue;
            }
            if (radius > reach) {
                float rin = radius - reach;
                if (r2 < rin * rin) {
                    continue;
                }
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
                    float sp = sinf(0.5f * dp);
                    float best = dr + 4.0f * r * radius * sp * sp;
                    float dn = pitch - phase;
                    float next_start = delta + dn;
                    if (next_start <= last_end_rad + 1e-4f) {
                        float sn = sinf(0.5f * dn);
                        float cand = dr + 4.0f * r * radius * sn * sn;
                        if (cand < best) {
                            best = cand;
                        }
                    }
                    float d0x = a - radius;
                    float cand0 = d0x * d0x + b * b;
                    if (cand0 < best) {
                        best = cand0;
                    }
                    float d1x = a - last_ex;
                    float d1y = b - last_ey;
                    float cand1 = d1x * d1x + d1y * d1y;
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
        for (int x = x0; x <= x1; ++x) {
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
    for (int y = y0; y <= y1; ++y) {
        float dy = ((float)y + 0.5f) - cy;
        for (int x = x0; x <= x1; ++x) {
            float dx = ((float)x + 0.5f) - cx;
            float d2 = dx * dx + dy * dy;
            if (d2 >= reach2) {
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
    float minx = x0 < x1 ? x0 : x1;
    float maxx = x0 > x1 ? x0 : x1;
    float miny = y0 < y1 ? y0 : y1;
    float maxy = y0 > y1 ? y0 : y1;
    int bx0, by0, bx1, by1;
    if (!av_pixel_bounds(minx - half, miny - half, maxx + half, maxy + half,
                         &bx0, &by0, &bx1, &by1)) {
        return;
    }
    float vx = x1 - x0;
    float vy = y1 - y0;
    float len2 = vx * vx + vy * vy;
    float reach = half + AV_FILTER;
    float reach2 = reach * reach;
    for (int y = by0; y <= by1; ++y) {
        float py = ((float)y + 0.5f) - y0;
        for (int x = bx0; x <= bx1; ++x) {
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
            av_plot_sdf(x, y, sqrtf(d2) - half, color);
        }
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
    for (int py = y0; py <= y1; ++py) {
        float fy = (float)py + 0.5f;
        for (int px = x0; px <= x1; ++px) {
            float fx = (float)px + 0.5f;
            float ix = fminf(fx - x, xr - fx);
            float iy = fminf(fy - y, yb - fy);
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
    for (int py = y0; py <= y1; ++py) {
        float fy = (float)py + 0.5f;
        float qy = fabsf(fy - cy) - qybase;
        for (int px = x0; px <= x1; ++px) {
            float fx = (float)px + 0.5f;
            float qx = fabsf(fx - cx) - qxbase;
            if (qx > qlimit || qy > qlimit) {
                continue;
            }
            float ox = qx > 0.0f ? qx : 0.0f;
            float oy = qy > 0.0f ? qy : 0.0f;
            float m = qx > qy ? qx : qy;
            if (m > 0.0f) {
                m = 0.0f;
            }
            float d = sqrtf(ox * ox + oy * oy) + m - r;
            if (d < AV_AA_REACH) {
                av_plot_sdf(px, py, d, color);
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
    for (int py = y0; py <= y1; ++py) {
        float fy = (float)py + 0.5f;
        float qy = fabsf(fy - cy) - qybase;
        for (int px = x0; px <= x1; ++px) {
            float fx = (float)px + 0.5f;
            float qx = fabsf(fx - cx) - qxbase;
            if (qx > qlimit || qy > qlimit) {
                continue;
            }
            float ox = qx > 0.0f ? qx : 0.0f;
            float oy = qy > 0.0f ? qy : 0.0f;
            float m = qx > qy ? qx : qy;
            if (m > 0.0f) {
                m = 0.0f;
            }
            float d_out = sqrtf(ox * ox + oy * oy) + m - r;
            if (!(d_out < AV_AA_REACH)) {
                continue;
            }
            float d_in = av_sd_round_box(fx, fy, ix, iy, iw, ih, ir);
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
        float oy = qy > 0.0f ? qy : 0.0f;
        for (int px = x0; px <= x1; ++px) {
            float fx = (float)px + 0.5f;
            float qx = fabsf(fx - cx) - qxbase;
            if (qx > qlimit) {
                continue;
            }
            float ox = qx > 0.0f ? qx : 0.0f;
            float m = qx > qy ? qx : qy;
            if (m > 0.0f) {
                m = 0.0f;
            }
            float d = sqrtf(ox * ox + oy * oy) + m - r;
            if (d < AV_AA_REACH) {
                av_plot_rgba(px, py, cr, cg, cb, base_a, AV_AA_REACH - d);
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
    bool has_core = radius > 0.5f;
    float core2 = has_core ? (radius - 0.5f) * (radius - 0.5f) : 0.0f;
    float base_alpha = (float)color.a;

    for (int y = y0; y <= y1; ++y) {
        float dy = ((float)y + 0.5f) - cy;
        float dy2 = dy * dy;
        for (int x = x0; x <= x1; ++x) {
            float dx = ((float)x + 0.5f) - cx;
            float d2 = dx * dx + dy2;
            if (d2 >= halo2) {
                continue;
            }
            if (has_core && d2 <= core2) {
                /* Fully inside the solid core: peak alpha = color.a. */
                DrawPixel(x, y, color);
                continue;
            }
            float d = sqrtf(d2);
            float cov;
            if (d <= radius) {
                cov = 1.0f;
            } else {
                float u = (d - radius) / halo_w;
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
    }
}
