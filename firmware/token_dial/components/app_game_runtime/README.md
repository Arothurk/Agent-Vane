# app_game_runtime

Composes `app_game` with the Engine's native/Host module ABI, input translation,
rendering and diagnostic JSON. The same implementation runs on both platforms.
It depends publicly on `examples_common` for the Engine ABI type, privately on
`app_game` and Raylib Lite. The model never depends back on this adapter.

```c
const raylib_lite_game_module_v1_t *module = app_game_runtime_module();
/* The Engine allocates module->state_size and drives the documented lifecycle. */
```

The getter returns an immutable borrowed descriptor without errors or timeouts.
The Engine allocates zeroed `state_size` bytes per instance and retains them through
shutdown. That storage holds one owned opaque model handle. Shutdown releases it,
including after partial initialization. Callbacks run serially on the owning
loop, never from an ISR or after shutdown. State/input remain valid for each call.

`initialize` borrows nullable `asset_root` for the call (this template has no assets),
returning 0 on success or -1 on model allocation/configuration failure. `render`
pairs `BeginDrawing`/`EndDrawing` on every path and returns 0 both when a frame
is submitted and when `raylib_lite_raylib_frame_available()` reports no frame
(it returns -1 only when the model handle is missing). `state_json` borrows output;
capacity counts bytes including NUL, while its result excludes NUL. It returns -1
for NULL output, zero capacity or truncation. Other results follow Engine ABI v1.

Callbacks do not wait on worker tasks. Initialization and rendering use Engine
scheduling with no additional deadline. Its single drawing context permits one
active renderer; model instances remain isolated.

Project identity, viewport pixels and tick frequency (Hz) live in
`private/game_config.h`; this directory is never exported to another component.
Keep gameplay in `app_game`, platform translation and drawing here. Introduce a
separate renderer only when its independent responsibility warrants it.

The current Engine Host runner accepts source lists but cannot declare component
include directories. Source files therefore reference application **public**
headers by relative path, while firmware also declares explicit CMake dependencies.
No private headers cross component boundaries and no third-party runner is patched.

## Token Dial v0.2 renderer and gestures

The runtime renders the 480x480 main screen (RUNWAY // 01) from
`av_game_view()` and consumes the model API from `app_game.h`. Every frame
clears to black and redraws with Raylib Lite compatibility calls only
(`DrawLineEx`, `DrawCircle`, `DrawRectangle`, `DrawRectangleRounded`,
`DrawText`, `MeasureText`). There is no heap allocation in `input`, `update`
or `render`; buffers are small stack arrays.

Layout follows `design/tokens.json`: ring center `(240,212)`, `R=146`, stroke
16, arc 120→420 degrees (300 degrees clockwise, 60 degree bottom opening),
15-degree ticks at `R156..164` (major 0/180/270 at `R152..164`; 90 in the gap
and 255/285 omitted), ticks/arc/caps state-colored. The 8 px signal cap sits
on the leading arc end for NORMAL/PACE/WARN80/CRIT95 only. WARN80 gets 45-degree
void slashes on the active arc; OVER gets a full 300-degree hatched ring;
CRIT95 adds parallel doubled ticks plus 2 px orange emphasis. STALE/OFFLINE and
UNPAIRED draw a 4 px dashed ring (10/8 along the circumference) and dim ticks
(stale/offline only); stale/offline numbers use a drawn tilde wave prefix plus
dimmed bone (55%).

Text uses the Engine's built-in 5x10 bitmap font (`DrawText` scales the 10-row
glyph by `font_size/10`; digits/uppercase ink occupies rows 1..7). Hero number
is 104 px with a 36 px `%` suffix on the same baseline; a 104 px two-digit hero
is ~73 px of visible ink height and fits with all secondary rows. All visible
labels are English/ASCII except the Latin-1 middle dot U+00B7 (supported by the
built-in font, encoded `C2 B7`); glyphs outside its 32..255 range (em dash,
arrows, `≈`, filled circle) would render as `?` and are never used. Arrows are
represented as `->` and missing values as `--`.

State channels:

| Phase | Ring / ticks | Hero + `%` | Chip | Extra |
| --- | --- | --- | --- | --- |
| NORMAL/DEMO | bone arc, signal cap | bone / signal | CRUISE (signal) | `OUT ~ 23m` |
| PACE | bone arc, signal cap | bone / caution | EASE OFF (caution) | caution ETA |
| WARN80 | caution arc + 45° void hatch, signal cap | bone / caution | EASE OFF (caution) | `Keep some in reserve.` |
| CRIT95 | critical arc + doubled ticks, signal cap | bone / critical | WRAP UP (critical) | `Hold the big push.` |
| OVER | full over ring + full hatch, no cap/ticks red dim | over / over | HOLD (over) | `OVER +N%` |
| STALE/OFFLINE | dashed ash ring, dim ticks, no cap | `~N` dim bone / dim | `STALE · 32m` / `OFFLINE · 5m` | `OUT --`, `AGE 32m · RESET 22:40` |
| UNPAIRED | dashed sync ring, no ticks | `--` | UNPAIRED (sync) | `PAIR TO START` |

The top bar shows `TOKEN DIAL // 01` left and a status dot with `DEMO` (sync)
right whenever `view.demo` is true; `UNPAIRED` replaces it in the unpaired
state and the string `LIVE` is never emitted. The week row renders 10 segments
(14x12 px, 4 px gap) with a partial next segment proportional to the remaining
percentage, followed by `{week_left_pct}% · {week_reset_clock}` (fallback
`3d04h`); stale/offline dim the row, OVER uses gray fill.
Bottom hint: `TAP: STATE · SWIPE: SOURCE`.

Gesture timing uses the runtime's fixed-tick clock (`update` count, 30 Hz), not
wall time. Track 0 pointer events are forwarded to the model unchanged (coords
clamped to viewport) and also tracked in `host_state_t`:

- Press: record `(press_x, press_y)`, tick, last position and flags.
- Held/move events: update the latest position and mark `moved_far` once any
  observed point leaves the 24 px tap slop. This tolerates Host event streams
  that send moves as repeated pressed pointer events and send the final release
  at the last pressed coordinates.
- Release: use the release coordinates, or the last pressed position when the
  release event repeats the press coordinates after movement (Host stream
  shape). If `|dx| >= 48` and `|dx| > |dy| * 1.5`, call
  `av_game_next_provider(dir)` with `dir = sign(dx)`; otherwise if nothing left
  the 24 px slop and held time is at most 15 ticks (~500 ms), call
  `av_game_next_phase()`. One gesture per press via `gesture_fired`; duplicate
  up events are ignored because `pointer_down` is cleared. Release-only
  coordinates (down at x0, up at x1 without move events) are also recognized
  as swipe/tap.
- CONTROL RESET / GAME_ACTION_RESET clear gesture state along with the model
  reset. PAUSE/RESUME semantics are unchanged.

`state_hash` and `state_json` keep the original model-snapshot format
(`phase`, `tick`, `pointer_x`, `pointer_y`, `pointer_down`, `state_hash`).
