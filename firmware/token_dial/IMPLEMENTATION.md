# Token Dial firmware v0.2 — implementation brief (Agent Vane)

> Workspace: `D:\Mosaico\agent_vane_ws` (official `esp-mosaico/esp-mosaico-vibe` clone, 2026-12-21)
> Project: `projects/token_dial` (created via `python mosaico.py game create token_dial --template blank`; Raylib Lite Engine blank game, 480×480, 30 Hz)
> Design source of truth: `D:\Mosaico\token_dial\` (prototype, mockups, docs/DECISIONS.md D1–D12, docs/hardware-fusion.md)
> Do NOT modify `D:\Mosaico\homing`, `desk_clock`, `esp-mosaico-claw`, or any existing Homing files.

## Objective (first on-device milestone)

Build a **bootable Token Dial demo firmware** for ESP-Mosaico (480×480, R60, AMOLED) that renders the main `RUNWAY // 余量开环` dial in **explicit DEMO mode** with sample data and lets the user touch-cycle the 7 demo phases and swipe-cycle 3 providers:
- Providers: `CLAUDE CODE`, `CODEX`, `OPENCODE` (exactly 3 presets)
- Demo phases: `NORMAL(64/41)`, `PACE(52/…)`, `WARN80(20)`, `CRIT95(5)`, `OVER(0, +4%)`, `STALE(~64)`, `OFFLINE(~64)`; default boot `CLAUDE CODE / NORMAL` with `demo=true`.
- Top bar: `TOKEN DIAL // 01` left, `● DEMO` right (never `LIVE` until a real host bridge exists); ring-top label `{PROVIDER} · 5H`; sample reset/countdown etc.
- Touch: tap = next demo phase; horizontal swipe = next provider (+1 right, -1 left); no multi-touch dependency. (AI key/full settings/host bridge are next wave; do not fake live data.)
- Text on firmware is **English/ASCII** (Raylib built-in font); Chinese glyph atlas is deliberately deferred (design docs note Wave 0 font path). Keep copy concise: `CRUISE`, `EASE OFF`, `WRAP UP`, `HOLD`, `STALE`, `OFFLINE`, `LEFT`, `OUT`, `RESET`, `WK`, `TAP: STATE · SWIPE: SOURCE`.
- No sound/haptics yet (hardware spike later). Battery glyph only if model reports on_battery; default USB => hidden.
- 30 Hz fixed tick; full 480×480 frame is okay for first device bring-up, but keep per-frame work light (no allocations in render loop). Target host sim headless PASS and ability to `game build --target iris` + `.irisfw`.

## Architecture & file ownership

```
agent_vane_ws/projects/token_dial/
├─ IMPLEMENTATION.md                   (this file, read-only)
├─ CMakeLists.txt / partitions / sdkconfig / main/*      [S1 Platform]
├─ components/
│  ├─ app_game/                                          [S2 Firmware Model]
│  │  ├─ include/app_game.h       (extend existing public header; keep existing ABI functions)
│  │  └─ app_game.c               (pure C, no hardware/raylib deps)
│  ├─ app_game_runtime/                                  [S3 Firmware Renderer/Input]
│  │  ├─ app_game_runtime.c       (Raylib Lite adapter, 480×480 renderer, gesture handling)
│  │  └─ include/app_game_runtime.h (keep existing)
│  └─ (no extra component required for v0.2 first build)
└─ tools/quality/* (existing; do not touch)
```
S1 may edit root/main/CMake files only; if a component CMakeLists needs adjustment, coordinate via final report (S1 may edit `components/*/CMakeLists.txt` only when integration requires; S2/S3 must not edit CMake files). S2 only edits `components/app_game/**`; S3 only edits `components/app_game_runtime/**`. S4/S5 only write under `D:\Mosaico\token_dial\bridge/**`; S6 only writes under `D:\Mosaico\token_dial\tools\verify_firmware*` and `D:\Mosaico\token_dial\evidence\firmware/**`; S7 owns GitHub release only.

## Shared C contract (S2 implements; S3 consumes; exact names)

`components/app_game/include/app_game.h` keeps existing `app_game_*` API/structs and ADDS:

```c
typedef enum {
    AV_PROVIDER_CLAUDE = 0, AV_PROVIDER_CODEX = 1, AV_PROVIDER_OPENCODE = 2, AV_PROVIDER_COUNT = 3
} av_provider_t;

typedef enum {
    AV_PHASE_NORMAL = 0, AV_PHASE_PACE, AV_PHASE_WARN80, AV_PHASE_CRIT95, AV_PHASE_OVER,
    AV_PHASE_STALE, AV_PHASE_OFFLINE, AV_PHASE_UNPAIRED, AV_PHASE_DEMO, AV_PHASE_COUNT
} av_phase_t;

typedef struct {
    av_provider_t provider;
    av_phase_t phase;
    bool demo;                 /* always true in this firmware milestone */
    int hero_left_pct;         /* 0..100; -1 = show -- (unpaired) */
    int week_left_pct;         /* 0..100 */
    int eta_minutes;           /* >=0, or -1 = show — */
    int overage_pct;           /* >=0 when over (e.g. 4 for OVER +4%) */
    int reset_seconds;         /* 5H reset countdown, >=0 */
    int age_minutes;           /* stale/offline age; 0 otherwise */
    int battery_soc;           /* 0..100 */
    bool on_battery;           /* false; USB powered */
    bool charging;             /* false */
    char reset_clock[8];       /* "22:40" / "23:31" / "20:44" etc (ASCII, null-terminated) */
    char week_reset_clock[16]; /* "MON 00:00" (ASCII) */
} av_game_view_t;

/* Called on touch tap: cycles NORMAL -> PACE -> WARN80 -> CRIT95 -> OVER -> STALE -> OFFLINE -> NORMAL */
void av_game_next_phase(app_game_handle_t game);
/* Called on horizontal swipe: dir>0 next provider, dir<0 previous; wraps 3 providers */
void av_game_next_provider(app_game_handle_t game, int dir);
/* Current view snapshot for rendering/tests; NULL handle returns safe defaults (unpaired/--). */
av_game_view_t av_game_view(app_game_handle_t game);
/* ASCII labels; never NULL: "CLAUDE CODE", "CODEX", "OPENCODE". */
const char *av_source_label(av_provider_t provider);
const char *av_phase_chip(av_phase_t phase); /* English ASCII chip text only */
```
Sample semantics (same as prototype/design):
- CLAUDE CODE: NORMAL left 64, WK left 41, reset 02:14:08 -> 22:40, eta 23; PACE left 52 eta 40; WARN80 left 20 eta 28; CRIT95 left 5 reset 00:18:08 -> 20:44 eta 7; OVER left 0 +4% over; STALE/OFFLINE last known left 64 age 32/5; WK countdown 3d04h -> MON 00:00.
- CODEX: sample values can follow prototype (NORMAL left 78, etc. or choose consistent; document table in code comments); must be visibly different and self-consistent; include reset_clock/week.
- OPENCODE: NORMAL left 62, WK left 70, reset 03:05:08 -> 23:31, eta 41; PACE left 45 eta 33; WARN80 left 16 eta 22; CRIT95 left 4 reset 00:14:08 -> 20:40 eta 6; OVER left 0 +2% over; STALE/OFFLINE left 62 age 32/5; WK 3d04h -> MON 00:00.
- UNPAIRED/DEMO phases exist in enum; default cycle excludes UNPAIRED. `demo` flag always true for this build.

## Build environment notes (for S1)

- Official workspace at `D:\Mosaico\agent_vane_ws`; project created. Submodules manually restored at pinned commits:
  - `submodule/esp-mosaico-utils` = 6dd96954673960832a04c0d0b315a72cff4a69e6
  - `submodule/esp-mosaico-bsp` = 92216013548b15d39ee760a7fe7cd3d86a55f2f3
  - Note: global git replaces github URLs with stale mirrors; use `GIT_CONFIG_GLOBAL=C:\Windows\Temp\opencode\empty.gitconfig` for direct GitHub if needed.
- Pinned ESP-IDF already at `D:\Mosaico\esp-idf` (7b9cc1ac), tools at `D:\Mosaico\esp-idf-tools`; command env:
  ```powershell
  $env:IDF_PATH='D:\Mosaico\esp-idf'; $env:IDF_TOOLS_PATH='D:\Mosaico\esp-idf-tools'
  $env:PATH='D:\Mosaico\esp-idf-tools\python_env\idf6.2_py3.12_env\Scripts;' + $env:PATH
  ```
- Engine toolchain cache: `agent_vane_ws\.codex-runs\mosaico\toolchains\raylib-lite-engine\040b84e75640c325bca45515a4135f4b1640fd82` (headers/examples/docs).
- Host sim: `python mosaico.py game sim --project projects/token_dial --headless --frames 120` (interactive may need host env / esp-iris cache; see docs). Build: `python mosaico.py game build --project projects/token_dial --target iris` (first build may download Registry deps; network/proxy pitfalls noted in `.learnings/2026-12-21-build-env-and-soak-allowlist.md`).
- Device: currently application CDC `COM8` (PID 1001) after an esptool read; ROM download mode `COM7` (PID 0020) can be re-entered with the existing IDF python + `D:\Mosaico\tools\usb_enter_download.py --port COM8` (do NOT edit that homing tool). **Do not flash yet** in first pass; S1 reports exact recovery/flash procedure + backups first. Before any write: backup NOR flash (16 MiB) to `D:\Mosaico\backup\agent-vane-preflash\` and preserve existing freeze package (`backup\20261221-freeze`); no NAND erase/reformat unless unavoidable and explicitly approved.
- Global proxy env may intercept HTTP; use `curl.exe --noproxy '*'` or case-specific direct connections for device HTTP if needed. Current device is running user's Homing firmware, do not assume Vibe Mode base exists.

## Host Bridge contract (S4/S5)

- `D:\Mosaico\token_dial\bridge\av_bridge\adapters.py` (S4): normalize provider inputs into schema v2 snapshot dicts matching `token_dial/mock/schema.json`; support `claude`, `codex`, `opencode`; use sample data when no live source; for OpenCode distinguish official Go usage (`rolling/weekly/monthly`) from `opencode stats --json` local estimate (never turn estimate into remaining %). Expose `collect_snapshot(source: str) -> dict` and CLI `python -m av_bridge.adapters --source all --out bridge/out` writing `snapshot_<source>.json`.
- `D:\Mosaico\token_dial\bridge\av_bridge\daemon.py` + `__main__.py` + `bridge/README.md` (S5): local-only HTTP daemon (`127.0.0.1:8765` default) serving `/health`, `/snapshots`, `/snapshot/<source>` from `bridge/out` (generated by S4; fallback to copying/validating sample snapshots if output missing); no cloud credentials stored/logged; stdlib only; tests.

## Acceptance for this wave

1. Host model/unit checks pass for all 3 providers × phases; tap/swipe semantics correct.
2. Host simulator headless run exits PASS and produces evidence (logs / preview/screenshots under `token_dial/evidence/firmware/`), no crashes/allocations in render loop.
3. `game build --target iris` succeeds and `.irisfw` artifact path + SHA/size recorded.
4. Bridge adapter CLI + daemon tests pass; OpenCode official-vs-estimate boundary enforced.
5. No edit to `D:\Mosaico\homing`, `D:\Mosaico\desk_clock`, `D:\Mosaico\esp-mosaico-claw`, no device flash by S2–S6.
6. GitHub release agent creates `Agent-Vane` repo via GitHub MCP and pushes current design+firmware source snapshot; README centered on Token Dial.
