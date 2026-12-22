# app_game

Owns viewport configuration, pointer state, pause/reset and fixed-step game rules.
It is pure C with no Engine, RTOS, display or other application dependency.
The private instance is defined only in `app_game.c`; `include/app_game.h` exports
an opaque handle, configuration values and value snapshots.

```c
app_game_handle_t game = NULL;
const app_game_config_t config = {480, 480}; /* pixels */
if (app_game_create(&config, &game) == APP_GAME_OK) {
    app_game_set_pointer(game, 20, 30, true);
    app_game_update(game); /* one fixed tick, not elapsed milliseconds */
    app_game_snapshot_t snapshot = app_game_read(game);
    (void)snapshot;
    app_game_destroy(&game);
}
```

The creator owns the handle and serializes every call on one loop. Config is
copied, snapshots contain no owned pointers, destroy clears the owner handle.
Destroy before reusing an owned handle slot; callbacks must not retain freed handles.
Calls are synchronous, with no locks, waits or deadlines; only create/destroy use
the allocator. Other operations perform bounded in-memory work. Creation reports
invalid arguments or allocation failure; harmless NULL behavior for other
operations is documented in the public header. Ticks wrap modulo 2^32; viewport
coordinates are pixels and are clamped.

Add gameplay here; adapters translate input into these public calls. Rendering
reads snapshots and must not reach into the private struct. Test game rules with
a native C compiler without firmware or graphics dependencies.

## Token Dial demo model

The model also owns the fixed demo sample for the first on-device milestone:
the current provider (default `AV_PROVIDER_CLAUDE`), the current phase (default
`AV_PHASE_NORMAL`) and `demo = true` (never changed by input in this milestone).
All sample data lives in a `static const` table in `app_game.c`; the `av_*`
calls and `update` perform no allocation.

- `av_game_next_phase(game)` cycles the 7 phases
  `NORMAL -> PACE -> WARN80 -> CRIT95 -> OVER -> STALE -> OFFLINE -> NORMAL`.
  `UNPAIRED` and `DEMO` are excluded from the cycle. A NULL handle is a no-op.
- `av_game_next_provider(game, dir)` cycles `CLAUDE -> CODEX -> OPENCODE`.
  `dir > 0` moves forward, `dir < 0` moves backward, `dir == 0` is ignored.
  A NULL handle is a no-op.
- `av_game_view(game)` returns a value snapshot of the current provider/phase.
  A NULL handle returns safe unpaired defaults: `provider = CLAUDE`,
  `phase = UNPAIRED`, `demo = true`, `hero_left_pct = -1`, `eta_minutes = -1`,
  `week_left_pct = 0`, resets `0`, clocks `"--:--"`, `week_reset_seconds = 0`,
  `extra_left_pct = -1`, `extra_reset_seconds = 0`, `age_seconds = 0`,
  `observed_second_of_day = -1`, `burn_pp_per_h_x10 = 0`,
  `burn_reliable = false`, `eta_estimate_minutes = -1`,
  `burn_history_count = 0` (history zeroed), battery 82% USB.
  Paired samples carry `week_reset_seconds = 270000`, `extra_reset_seconds =
  2332800`, and per-provider `extra_left_pct` (CLAUDE 71 / CODEX 82 /
  OPENCODE 76); UNPAIRED has no extra window. `age_seconds` is the live
  snapshot freshness age in seconds (filled by `av_live_get_view`); the demo
  model always reports 0. Paired demo samples also carry
  `observed_second_of_day = 73852` (20:25:52 local), `burn_pp_per_h_x10 = 142`,
  `burn_reliable = true`, `eta_estimate_minutes = 23` and the 8-sample history
  `{76, 92, 104, 112, 120, 128, 136, 142}` (`burn_history_count = 8`).
- `av_source_label(provider)` returns `"CLAUDE CODE"`, `"CODEX"`, `"OPENCODE"`
  (never NULL; invalid values fall back to `"CLAUDE CODE"`).
- `av_phase_chip(phase)` returns ASCII chip text in enum order: `CRUISE`,
  `EASE OFF` (PACE), `EASE OFF` (WARN80), `WRAP UP` (CRIT95), `HOLD` (OVER),
  `STALE`, `OFFLINE`, `UNPAIRED`, `DEMO`; never NULL (invalid falls back to
  `"CRUISE"`).
- `app_game_reset(handle)` resets input, tick, pause state, provider and phase
  to the boot defaults above while keeping the viewport. `app_game_update`
  remains a fixed tick counter; it does not mutate sample values.

Demo table summary (`hero / week / eta / reset_seconds -> reset_clock`; all
samples use 82% battery, USB powered, `week_reset_clock = "3d03h"` and the new
`week_reset_seconds` / `extra_*` values above):

| Provider | NORMAL | PACE | WARN80 | CRIT95 | OVER |
| --- | --- | --- | --- | --- | --- |
| CLAUDE CODE | 64/41/23/8048 -> 22:40 | 52/41/40/11408 -> 23:36 | 20/41/28/8048 -> 22:40 | 5/41/7/1088 -> 20:44 | 0/41/-/8048 +4% -> 22:40 |
| CODEX | 78/67/35/11528 -> 23:38 | 59/67/45/13208 -> 00:06 | 18/67/30/7508 -> 22:31 | 4/67/10/1328 -> 20:48 | 0/67/-/908 +1% -> 20:41 |
| OPENCODE | 62/70/41/11108 -> 23:31 | 45/70/33/9608 -> 23:06 | 16/70/22/11108 -> 23:31 | 4/70/6/848 -> 20:40 | 0/70/-/11108 +2% -> 23:31 |

STALE and OFFLINE keep the provider's NORMAL values and set `age_minutes` to
32 and 5 respectively. Clocks assume the 20:25:52 local baseline; countdown and
reset clock agree on the minute. UNPAIRED uses `hero = -1`, `eta = -1` and
`"--:--"`; DEMO reuses the provider's NORMAL row.

## Host test

`tests/test_app_game.c` exercises the legacy model API, NULL safety, the 7-phase
cycle, 3-provider wrap in both directions and the sample values. It is not in
the component `SRCS`, so firmware builds do not compile it. With a host C
compiler:

```sh
cc -std=c11 -Wall -Wextra -Werror -Icomponents/app_game/include \
  components/app_game/app_game.c components/app_game/tests/test_app_game.c \
  -o test_app_game && ./test_app_game
```
