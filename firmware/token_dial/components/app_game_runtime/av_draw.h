// SPDX-License-Identifier: Apache-2.0
/* Analytic anti-aliased vector primitives for the 480x480 Token Dial UI.
 *
 * Conventions:
 * - Coordinates are continuous pixels with pixel (x,y) centered at
 *   (x+0.5, y+0.5). Coverage = clamp(0.5 - signed_distance, 0, 1) scales
 *   Color.a and is blended once per pixel through DrawPixel().
 * - Arcs: 0 deg = east (+x), positive sweep is clockwise on screen (y down).
 *   Stroke endpoints are round caps of radius width/2 (radius == the centerline
 *   radius). Sweep is clamped to 0..360: <=0 draws nothing, >=360 draws the
 *   full annulus; width <= 0 / radius < 0 draw nothing. radius < width/2 is
 *   valid (the tube simply closes through the center, no negative radii).
 * - ring_dashed: round-capped dashes repeat every dash_deg+gap_deg starting at
 *   start_deg inside the sweep; gap_deg <= 0 behaves like ring_arc. The caps
 *   add width/2 past each dash end, so the visible gap along the centerline is
 *   gap_deg*R*pi/180 - width (tune gap_deg accordingly for thick rings).
 * - ring_hatch: 45-degree slashes relative to the local radial direction clipped
 *   to the same round-capped arc tube. spacing_px is the stripe period along
 *   the centerline arc; thickness is the perpendicular stripe width.
 * - round_rect_fill/stroke: radius is clamped to 0..min(w,h)/2 (negative -> 0).
 *   The stroke border of `thickness` sits INSIDE [x,x+w] x [y,y+h], sharing
 *   the same outer bounds as the matching fill.
 * - Non-finite inputs and non-positive sizes are no-ops. All drawing is clipped
 *   to the framebuffer; no heap allocation and no global mutable state.
 */
#pragma once

#include "raylib_lite_raylib.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Angles: 0 deg = east (+x), positive sweep is clockwise on screen (y down).
 * Main dial arc: start 120 deg, sweep 300 deg. */
void av_draw_ring_arc(float cx, float cy, float radius, float width,
                      float start_deg, float sweep_deg, Color color);

void av_draw_ring_dashed(float cx, float cy, float radius, float width,
                         float start_deg, float sweep_deg,
                         float dash_deg, float gap_deg, Color color);

/* Diagonal 45-degree hatch clipped to an annular sector. */
void av_draw_ring_hatch(float cx, float cy, float radius, float width,
                        float start_deg, float sweep_deg,
                        float spacing_px, float thickness, Color color);

void av_draw_disc(float cx, float cy, float radius, Color color);

void av_draw_line_aa(float x0, float y0, float x1, float y1,
                     float width, Color color);

void av_draw_rect_aa(float x, float y, float w, float h, Color color);

void av_draw_round_rect_fill(float x, float y, float w, float h,
                             float radius, Color color);

void av_draw_round_rect_stroke(float x, float y, float w, float h,
                               float radius, float thickness, Color color);

/* v0.4 material helpers: vertical gradient inside a rounded rect (AA edges),
 * and a soft radial halo whose alpha fades to zero at halo_radius.
 *
 * round_rect_gradient_v: same outer bounds, radius clamp (0..min(w,h)/2) and
 * SDF coverage as round_rect_fill. Color is evaluated at the pixel-center row:
 * t = clamp((py - y) / h, 0, 1); RGB and alpha are linearly interpolated
 * top -> bottom, then alpha is scaled by coverage and blended once through
 * DrawPixel(). Non-finite inputs, w/h <= 0, or both alphas 0 draw nothing.
 *
 * circle_glow: covers the disc r <= radius at full coverage (peak alpha =
 * color.a, so it can sit under an opaque dot/cap) and fades quadratically
 * (1 - u)^2 over radius..halo_radius to zero at halo_radius, with the 1px AA
 * fringe of the core blended in. halo_radius <= radius degrades to
 * av_draw_disc(cx, cy, radius, color). Non-finite input, radius < 0, or
 * color.a == 0 draw nothing. Bounding box is clipped to the screen and each
 * pixel is blended at most once. */
void av_draw_round_rect_gradient_v(float x, float y, float w, float h,
                                   float radius, Color top, Color bottom);

void av_draw_circle_glow(float cx, float cy, float radius,
                         float halo_radius, Color color);

#ifdef __cplusplus
}
#endif
