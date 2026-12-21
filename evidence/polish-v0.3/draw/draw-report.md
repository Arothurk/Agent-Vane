# B · Analytic AA Vector Primitives (`av_draw.c`) — v0.3 preview

Source: `projects/token_dial/components/app_game_runtime/av_draw.c` (+ header docs in `av_draw.h`).
Preview plates were rendered with a host C11 harness at 480×480 (stub Raylib Lite framebuffer).

## Files / previews

- `draw-main.png` — track ring (120°→420°) + 64% bone active arc (round caps) + 8px signal cap + AA ticks.
- `draw-warn-hatch.png` — 60° caution arc + 45° void hatch (`spacing=8`, `thickness=2`) + cap.
- `draw-over-hatch.png` — full 300° over arc + full hatch.
- `draw-hatch-full360.png` — full-circle hatch (spacing snapped to fit an integer stripe count; seam-free wrap).
- `draw-dashed-thick.png` — 16px dashed ring (round pill dashes, STALE/OFFLINE mockup look).
- `draw-dashed-thin.png` — 4px classic dashed ring.
- `draw-primitives.png` — discs, lines (round caps, zero-length dot), rect, rounded fills/strokes, alpha.
- `draw-caps-arcs.png` — mixed arcs/dashes/hatch showing all endpoint caps.
- `draw-zoom-*.png` — pixel zooms of caps and hatch clipping.

## Contract details implemented

- Pixel `(x,y)` center `(x+0.5, y+0.5)`; signed distance → coverage `clamp(0.5 - d, 0, 1)`;
  alpha `= clamp(round(Color.a * coverage), 0, 255)`, one `DrawPixel()` per pixel (no double blend).
- Arcs: 0°=east, positive sweep clockwise (y down). Round caps radius `width/2` (tube around spine).
  `sweep<=0` / `width<=0` / `radius<0` draw nothing; `sweep>=360` draws full annulus; `radius<width/2`
  is valid (full ring closes to disc radius `radius+width/2`).
- Dashed: round-capped dashes repeat every `dash_deg+gap_deg` from `start_deg`; `gap_deg<=0` equals solid arc.
  Caps extend `width/2` past each dash end (visible gap along centerline = `gap_deg*R*rad - width`).
- Hatch: 45° slashes relative to local radial, clipped to the rounded-cap tube with AA;
  `spacing_px` is centerline-arc period, `thickness` is perpendicular stripe width.
- Rounded-rect stroke: border thickness lies inside `[x,x+w]×[y,y+h]` (shares outer bounds with fill);
  radius clamped to `0..min(w,h)/2`.
- Non-finite inputs / non-positive sizes are no-ops; bbox clipped to framebuffer; no heap, no global state.

## Host verification (zig cc `-std=c11 -Wall -Wextra -Werror -O2`)

All checks passed (area integrals, AA edge counts, bounds, NaN/degenerate inputs, determinism, alpha).

| Case | Measured | Analytic |
| --- | --- | --- |
| disc r40 | 5025.91 | 5026.55 |
| rect 100×40 | 4000.66 | 4000 |
| line L100 w6 (caps) | 628.78 | 628.27 |
| rounded fill 120×48 r20 | 5416.35 | 5416.64 |
| rounded stroke 200×60 r30 t2 | 924.44 | 924.42 |
| ring arc 300° R146 w16 | 12435.18 | 12432.33 |
| ring arc 360° R146 w16 | 14679.67 | 14677.52 |
| ring R4 w16 360° (→disc r12) | 453.36 | 452.39 |
| hatch 300° ratio to band | 0.3534 | 0.3536 (duty) |

- Ring 300° R146 w16: 13,212 `DrawPixel` calls (≈ band pixels, no full-screen sweep).
- `av_fast_atan2` max abs error 2.38e-7 rad (0.00003 px at R146).
- Host timing: main-mimic comp 0.31–0.37 ms/frame; over+hatch 0.52–0.56 ms/frame;
  dashed thick 0.45–0.51 ms/frame.
- Zero out-of-bounds `DrawPixel` calls across all tests (including NaN and offscreen shapes).
