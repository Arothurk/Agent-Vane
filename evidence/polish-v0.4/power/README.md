# S7 · Power Preview (DIM / AOD / SLEEP) — self-check evidence

Source: `projects/token_dial/components/app_game_runtime/av_power_view.c`
(implemented in `D:\Mosaico\agent_vane_ws\projects\token_dial\components\app_game_runtime\av_power_view.c`).
Only this `.c` file was added; no other source/build/device files were touched.

## Implementation

`av_power_draw(const av_ui_state_t *ui, const av_game_view_t *view, uint32_t tick)`

- `ui == NULL` / `AV_POWER_ACTIVE` / unknown enum: `ClearBackground(AV_COL_VOID)` and return
  (NULL defaults to ACTIVE, black is deterministic).
- `view == NULL`: uses a stack `av_game_view_t` matching `av_game_view(NULL)` (UNPAIRED,
  demo, hero=-1, eta=-1, clocks `--:--`), passed to both DIM and AOD.
- No heap, no globals; only stack copies `dim_ui` (av_ui_state_t) and `safe_view`
  (av_game_view_t), both < 128 bytes.

### DIM
1. `dim_ui = *ui; dim_ui.power = AV_POWER_ACTIVE;`
2. `av_main_screen_draw_ui(&dim_ui, v, tick);` (main screen clears and paints).
3. `DrawRectangle(0, 0, 480, 480, (Color){0, 0, 0, 165});`
   Engine `raylib_lite_raylib_draw_rectangle` → `raylib_lite_primitive_draw_rectangle`
   blends by alpha (same for `DrawPixel` in `put_pixel`), verified in toolchain source
   `040b84e7…/src/renderer/raylib_lite_raylib_impl.c` + `raylib_lite_renderer.c`.
   Residual brightness ≈ 35% (matches DIM 30% target, keeps text/dial readable).
   No text hint added; runtime wakes on next pointer press.

### AOD
- `ClearBackground(AV_COL_VOID)`.
- Ring: center (240,240), R=84, stroke=8, start 120°, sweep 300° (gap 60°..120°).
  - Track: `AV_COL_TRACK` alpha 140 (dim states alpha 110).
  - Solid live states: `av_draw_ring_arc` sweep = `clamp(hero_left_pct,0,100) * 3.0°`;
    OVER = full 300°.
  - End cap: `av_draw_disc` r=3.2 at `120° + sweep` for NORMAL/PACE/WARN80/CRIT95
    (signal for NORMAL/PACE, bone for WARN80/CRIT95; OVER full ring has no cap).
  - STALE/OFFLINE/UNPAIRED: `av_draw_ring_dashed` R=84, w=8, start 120°, sweep 300°,
    dash 0.2°, gap 9.8° → 30 round-capped beads (≈8 px beads, ≈6 px gaps).
  - Four faint cardinal dots at r=106.5 (r=1.7), `AV_COL_TICK_MAJOR` alpha 95/75,
    matching mockup 16.
- Typography (all centered at x=240):
  - `5H`: `AV_FACE_MONO` 12 (10 px not baked), tracking 2, y_top=209
    (cap 213..222), width 16 px; ash alpha 190 (dim states 150).
  - Digits: `AV_FACE_DISPLAY_BOLD` 40, y_top=229 (cap 242..268, baseline 267).
    Widths: "64"=43, "100"=55, "--"=24. `hero_left_pct<0` or UNPAIRED → `--` (no `%`).
  - `%`: `AV_FACE_DISPLAY_BOLD` 18, cap 11, baseline-aligned to digits
    (pct cap top 257, y_top=251), gap 3 px; width 13.
    Max total width ("100%") = 71 px → x=204..275, well inside inner chord
    (≥ 149 px at digit cap span). No `~`, no Chinese, no ETA/reset/week/topbar/hint.
- `tick` is not used by AOD: static/low-power preview; the 10-minute 2 px burn-in
  shift is omitted because the runtime tick is a 30 Hz update counter (no wall clock).

### AOD state mapping (colors are theme tokens × alpha)
| State | Ring | Cap | Digits | `%` | Text |
| --- | --- | --- | --- | --- | --- |
| NORMAL / DEMO | bone a155 | signal a170 | bone a180 | signal a170 | `64%` |
| PACE | bone a155 | signal a170 | bone a180 | caution a170 | `52%` |
| WARN80 | caution a165 | bone a175 | bone a180 | caution a170 | `20%` |
| CRIT95 | critical a165 | bone a175 | bone a180 | critical a170 | `5%` |
| OVER | over a180, full 300° | — | over a190 | over a170 | `0%` |
| STALE / OFFLINE | ash bead chain a165 | — | dim bone a195 | dim bone a165 | `64%` |
| UNPAIRED / hero<0 | sync bead chain a165 | — | ash a195 | — | `--` |

### SLEEP
`ClearBackground(AV_COL_VOID)` only; no text/shapes. Verified 0 non-black pixels.

## Verification

- Host strict compile (`zig cc`, C11):
  `-std=c11 -Wall -Wextra -Wpedantic -Werror -Wshadow -c av_power_view.c`
  with a temp `raylib_lite_raylib.h` stub → exit 0, zero warnings.
- Host render harness (software RGB888 framebuffer with engine alpha-blend
  semantics; temp files in `C:\Windows\Temp\opencode\power_check\`):
  18 scenarios rendered, 16 assertions PASS (`selfcheck.txt`).
  DIM preview linked a temporary `av_main_screen_draw_ui` stub delegating to
  v0.3 `av_main_screen_draw` because S4's v0.4 main screen had not landed in
  this workspace at check time; the real module only calls the contracted
  `av_main_screen_draw_ui`.
- Preview files:
  - `power_modes_contact_sheet.png` — AOD (NORMAL 64%) | DIM | SLEEP
  - `aod_states_contact_sheet.png` — 12 AOD states/fallbacks
  - individual `aod_*.png`, `dim_normal.png`, `dim_null_view.png`, `sleep_black.png`

## Limitations

- Host preview is RGB888, not the device's RGB565 AMOLED; final brightness/contrast
  must be eyeballed on device after integration (AOD is intentionally alpha-dimmed).
- AOD is static (no 10-minute 2 px shift, no real-time clock available in preview).
- `age_minutes` is not rendered (AOD minimal spec has no age text); STALE and OFFLINE
  share the dim ash bead-chain style just as the main screen does.
- DIM preview used v0.3 main content under the veil; final DIM uses S4's
  `av_main_screen_draw_ui` unchanged.
