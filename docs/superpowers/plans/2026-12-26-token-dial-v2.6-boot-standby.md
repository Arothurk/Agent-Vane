# Token Dial v2.6 — Boot Animation + Standby Screen Implementation Plan

> Specs: `docs/research-boot-animation.md` (ZERO SWEEP), `docs/research-standby-screen.md` (NIGHT DIAL)
> Baseline: v2.5 (`30b0734` + design page `7c0483d`), device `4553502d49524953010030eda0f4609e`

## Non-negotiables

- Boot is a post-first-present wake sequence, never a fake loading/self-test screen.
- Boot pixels do not depend on LIVE/STALE/DEMO/UNPAIRED data; no digits/status/provider/time.
- Boot: 30 ticks (1000 ms) → MAIN + 4-tick fade (α 100→0); `reduce_motion` = 12 ticks (400 ms) static plate hard cut; any touch / AI key skips within one tick and is swallowed; voice/power/IMU sleep cancels; no audio, haptics, NVS writes, CO5300 brightness from boot.
- Standby NIGHT DIAL: FULL (DIM, 6 px ring) / LITE (AOD, 5 px ring) / SLEEP (black, zero frames after entry). Pure black, sparse pixels, 300° ring at (240,236) R=96.
- Data honesty: clock only from extrapolated `observed_second_of_day`; STALE bead ring + `~NN%` + age; no clock after 120 s stale; >30 min / DEMO / UNPAIRED never auto-standby (→ SLEEP); manual preview DEMO exposes `DEMO`/`SAMPLE`; no battery/charge/date invented.
- Idle: 60 s → DIM (if data usable else SLEEP); +240 s (300 s total) → LITE if `aod_enabled && usable` else SLEEP; face-down 0.8 s → SLEEP. Manual previews never auto-change.
- Brightness via verified `0x51`: ACTIVE user; DIM min(user, 30) / night 20; LITE 20 / night 15; SLEEP 0. Every update-path 0x51 write is preceded by successful `raylib_lite_raylib_port_flush(250u)`, retry +30 ticks on failure. Wake restores user brightness.
- Standby suppresses voice overlay/transition fade; entering standby immediately stops audio+haptics; AI key / touch wake is swallowed (no tap, no AGENTS, no recording); sleep/idle/dim frames are event/minute gated (~1 frame/min steady); SLEEP draws one black frame on entry then 0.
- No new dependencies/assets/NVS keys/protocol changes. Do not touch `homing/`, `desk_clock/`, `esp-mosaico-claw/`, `submodule/esp-mosaico-utils/`, user session.

## TDD steps

1. **Pure model tests first (red)**
   - New host test (extend `tools/verify_firmware.py` model test or dedicated `tools/verify_boot_standby.py`) covering:
     - boot timing/duration/reduce_motion/probe angle endpoints & monotonicity/ease;
     - standby clock extrapolation (23:59→00:00 wrap, `sod<0`), stale visibility (≤120 s / >120 s), night `[22:00,08:00)` only with valid clock + `dnd`, brightness table f(power, night, user), shift phase 10-minute cycle + tick fallback, data usability (DEMO/UNPAIRED/>30 min), auto transitions (60 s/300 s/aod flag/manual immunity/busy/boot), stale minute label.
2. **Pure model headers implementation (green)**: `av_boot.h` inline boot math, `av_standby_model.h` pure helpers. Verify tests pass.
3. **Boot renderer + runtime (red/green)**
   - `av_boot.c/.h`: base frame, track sweep, ticks wipe (same geometry/colors as MAIN `draw_dial_ring`/`draw_ticks`), nameplate fade, probe sweep/trail/halo/fade, static plate; accent via `av_accent_color`; no new hex.
   - Runtime state: `boot_active/boot_start_tick/pointer_swallowed/boot_fade_*`; initialize starts boot after prefs load; update handoff at 30/12 ticks with logs; input skip/swallow; voice TAP/swallow, recording/power/IMU/reset cancel; render boot branch 30 Hz, no cache/voice/fade; handoff fade 4 ticks α100 in ACTIVE path; reset never replays boot.
   - Add `av_boot.c` to `CMakeLists.txt` + `game.sim.json`.
4. **Standby renderer + runtime**
   - `av_power_view.c/.h`: NIGHT DIAL FULL/LITE/SLEEP scene build, key (`av_power_frame_keys`), brightness target helper, clock, ring/ticks/text/DND glyph/shift, DEMO & UNPAIRED honest manual previews, no halo/breathing.
   - Runtime: idle timers/last_input_tick, auto standby transitions, central enter/wake helpers (stop audio+haptics, clear fade/swipe, frame invalidation, restore brightness), frame gating in render before ACTIVE throttle, skip voice overlay/fade/cache in standby, brightness effective target with flush/retry, unified extrapolated quiet-hours, AI-key wake consume via `av_voice_set_button_wake_only`, face-down/face-up, remote apply/config behavior, reset state.
   - `av_voice.c/.h`: add wake-only button mode (press edge queues TAP, no long-press record, release swallowed).
   - Device logs `av_boot` / `av_standby` (throttled/event only).
5. **Host verification**
   - Update `tools/verify_firmware.py`: adapt gesture replays after boot (frame 34+), add boot skip/cancel scenarios, model tests; keep 480x480 frames distinct.
   - Add `tools/verify_boot_standby.py`: host sim frame matrix (boot p=0/8/16/24/29 with replay no-reset, static plate reduce_motion via NVS? via scenario/prefs?), pixel assertions (safe area, no text/data in boot, accent pixels per theme, handoff MAIN), standby frames via host helper? (if host sim can't reach standby, compile a tiny host harness against runtime? Prefer pure tests + device evidence; host sim used for boot matrix).
   - Run `verify_firmware.py`, `verify_v06_contracts.py --strict --skip-ui-assets`, `verify_ui_assets.py`, bridge unittest (update expectations/version).
6. **Version + docs**
   - Bump workspace & snapshot `version.txt`, `CMakeLists.txt` 2.6.0, `sdkconfig.defaults` `CONFIG_APP_PROJECT_VER="2.6.0"`, `av_about_view.c` `TOKEN DIAL v2.6.0`, WebUI `CONSOLE_VERSION="2.6"`, related bridge tests, `qa_v21.py` gates to 2.6; `qa_v20` unaffected.
   - New docs `docs/polish-v2.6.md`, update README/design-visualization (implemented status), sync `firmware/token_dial/`, evidence `v2.6/`.
7. **Build + device verification (when device online)**
   - Delete generated `project/build/sdkconfig`, build official `mosaico.py game build --project projects/token_dial --target iris` with ESP-IDF env, install official `mosaico.py iris system-update`.
   - Device tests via official CLI/WebUI: boot logs (`av_boot start/handoff tick=30`, no audio/haptic lines, brightness untouched), boot skip touch/AI injected TAP, reduce_motion boot 12 tick, LIVE/STALE/DEMO handoff screenshots; standby manual preview screenshots FULL/LITE/SLEEP + brightness log targets; auto idle 60 s → DIM; optional 300 s → AOD/SLEEP; touch/AI wake restore brightness; SLEEP zero frame logs; 120s/30min stale logic via host push hold (long) or at least stale 45s clock grey + brightness night; face-down if hardware motion feasible; verify_hw_feedback 21/21, qa_v20 20/20, qa_v21 8/8, verify_firmware, contracts, ui assets, bridge tests.
   - Restore user prefs (`brightness=100, lang=1, accent=0, ... dnd=true`) and device brightness 100; leave supervisor/WebUI running.
8. **Sync + publish**
   - Copy `components/app_game_runtime/*`, `game.sim.json`, CMakeLists/version/etc. to `D:\Mosaico\token_dial\firmware\token_dial\`; evidence PNG/log/JSON; release JSON; README updated; git commit + push `origin main`.
