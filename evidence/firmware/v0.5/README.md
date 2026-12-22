# Token Dial v0.5 QA harness (A8)

Script: `D:\Mosaico\token_dial\tools\qa_v05.py` (Python 3.12 stdlib; imports
`qa_v03.py` device/Gateway/PNG helpers and `qa_v04.py` host/step helpers).
Evidence defaults to `evidence/firmware/v0.5/<tag>/`.

## Commands

```powershell
# static + mock self-test (no device / Gateway / simulator / shared build)
python D:\Mosaico\token_dial\tools\qa_v05.py --self-test
python -m py_compile D:\Mosaico\token_dial\tools\qa_v05.py
python D:\Mosaico\token_dial\tools\qa_v05.py --help

# final evidence run after v0.5 is integrated + flashed (main agent)
python D:\Mosaico\token_dial\tools\qa_v05.py --device --host --tag final

# if v0.5 keeps app_version=0.4.0, pass --force-v05:
python D:\Mosaico\token_dial\tools\qa_v05.py --device --host --tag final --force-v05

# host-only check
python D:\Mosaico\token_dial\tools\qa_v05.py --host --replay all --tag host-check

# analyze existing captures only
python D:\Mosaico\token_dial\tools\qa_v05.py --analyze --out evidence\firmware\v0.5\final
```

Useful options: `--force-v05` (pre-0.5 app_version gate override),
`--no-about-zh` (skip optional `about_zh.png`), `--zh-detail` (also capture
optional `detail_log_zh.png`), `--skip-nvs` (skip optional in-session prefs
check), `--gesture-wait` (keep `>= 0.4` so the v0.5 ~200 ms transition fade
finishes before probes), `--long-press-hold`, `--hold-settle`, `--frames`.
No device/restart/flash/serial operation is in this harness; manual fallback
after an interrupted manual run is the official `mosaico.py iris restart
--project projects/token_dial --device-id ...`.

## Fixes vs qa_v04 (tracker drift root causes)

qa_v04's flow trusted `NavTracker`; `recover_to_main()` treated any frame with
`nonblack < 0.28` as MAIN, which misclassified DETAIL LOG (~0.21) and WARN80 /
ZH main states, so language restore/tour/final drifted (verified README: v0.4
`final_main_en.png` was actually ZH WARN80, subpage `_en` files were ZH).
qa_v05 replaces tracker trust with pixel feature probes on every key step:

- **Screen**: cyan topbar + detail tab-strip fill + green selected-bar cluster
  count (hub=6, subpage=2..4 + page-count) + dial ring coverage (main) + title
  ink (about) + power heuristics (sleep/aod/dim). Back navigation is a
  classified loop (`recover_to_main`) that probes before/after every gesture.
- **HUB row**: selected row is derived from the signal-green bar cluster, never
  from memory. `align_hub_row(target)` uses repeated `swipe_right` (<=6) with a
  screenshot probe after each step and records green centroid y + row trail.
- **Subpage row**: detected from the green bar cluster; direction is calibrated
  from an actual swipe probe (not assumed) and every row move is verified.
- **Language**: MAIN uses hint ink/width ratio + compact left-label ratio;
  subpages/hub/detail/about use hint ratio; SYSTEM language is additionally
  confirmed by the row0 value bbox (`EN` width ~20 vs `中文` ~35) and battery
  demo by row1 value width (`PLUGGED` ~74, `4%` ~21, `82/12%` ~32).
- **Phase**: 7-sample tap scan classifies accent colors
  (green/yellow/orange/red = normal/pace/warn80/crit95/over) and verifies
  NORMAL with the signal-green threshold after alignment and at wrap/final.
- **Final**: strict saved-screenshot checks for MAIN/EN/NORMAL/ACTIVE/
  large=false/USB plus hub_row=0 verified on HUB before exit; any unknown or
  failed probe fails `final_main_capture` (no false PASS). WARN-level v0.4
  known issue (`final_main_en.png` ZH/WARN80) is detected by the same probes
  on the v0.4 evidence.
- **Subpage tour**: reset HUB row0 by probe (<=6 swipes), advance row by row,
  capture `subpage_<row>_<actual_lang>.png` using the detected language, probe
  each saved capture again, verify long-press retained HUB row.
- **ABOUT**: SYSTEM row4 -> probe sub_row=3 -> tap -> ABOUT probe; captures
  `about.png`, checks horizontal swipe is ignored, tap returns
  SUBPAGE/SYSTEM row3, re-enter then raw long-press returns SYSTEM row3;
  optional `about_zh.png`.
- **Safety zone**: analysis and device run check bright ink bbox (channel > 40)
  within `[24,456] x [20,460]`; violations are failures in device mode and
  listed in `analysis.json` / `summary.md`.
- **NVS/prefs**: optional in-session check only (no restart): toggle DISPLAY
  row2 reduce_motion, verify value region hash changed, leave/re-enter DISPLAY
  and verify it persisted in-session, toggle back and verify baseline restored.
  Scope is explicitly recorded as not cross-restart.

## Scenario coverage

Required device captures: MAIN EN NORMAL/PACE/WARN80/CRIT95/OVER, `main_zh.png`,
`main_large.png`, `main_lowbattery_4.png`, `hub.png`, `hub_row2.png`,
`subpage_system.png`, `subpage_system_zh.png`, `subpage_display_zh.png`,
`subpage_display_large.png`, `subpage_system_battery4.png`, `aod.png`,
`after_aod_wake.png`, `sleep.png`, `after_sleep_wake.png`, DETAIL
PULSE/LEDGER/LOG, `about.png`, `final_main_en.png`, plus six dynamic tour files
`subpage_{display,sound,haptics,focus,system,pair}_{en|zh}.png`. Optional:
`dim.png`/`after_dim_wake.png` (normally unreachable from ACTIVE via +/-1),
`detail_log_zh.png` (`--zh-detail`), `about_zh.png`.

Outputs: `device_matrix.json`, `host/host_results.json`, `analysis.json`,
`summary.md`, `run.json`, `environment.json`, `run.log`, `logs/` (probe
screenshots, gateway/cleanup logs). Host target `host_render_ms <= 1 ms` is
recorded as `v05_render_target_ok` (warning, non-fatal); qa_v04 3 ms budget is
unchanged. Gateway cleanup mirrors qa_v04: release owned device -> taskkill our
own client PID tree -> idle wait -> conditional reconcile.

## Local verification done (no device/build)

- `python -m py_compile tools/qa_v05.py` -> OK.
- `python tools/qa_v05.py --self-test` -> 56/56 passed (detection, synthetic
  phases/languages/rows/system values/detail tabs/ABOUT/power/security,
  parsing, mock HUB alignment, ZH->EN restore, ABOUT round trip, final failure
  honesty, final success).
- Full-flow mock driver (`C:\Windows\Temp\opencode\mock_flow_test.py`): initial
  uncertain state `hub_row=3 + lang=zh + phase=warn80 + battery=12%` -> 21
  steps pass, 31 captures, six tour `_en` files, `about.png`/`about_zh.png`,
  final checks pass. Forced final language flip -> `final_main_capture` fails,
  saved check `language_en=false`. `--analyze` on mock evidence wrote valid
  `analysis.json`/`summary.md`/`run.json` (31 images, 0 warnings).
- Detection sanity on existing v0.4 final PNGs: correctly identifies
  `final_main_en.png` as main/ZH/warn80, the mislabeled subpage `_en` files as
  ZH, hub rows, subpage rows, detail tabs and v0.4 hint y_max>460 safety
  violations.

## Risks to verify on real v0.5 device (follow-up run)

1. ABOUT classifier assumes topbar cyan + no detail tab strip + no green
   selected-bar selection + no page-count text; if A7 draws green selection-like
   bars or a page-count-like string in the title row, tune `classify_screen`.
2. ABOUT language probe uses the bottom hint band (`y 434..470`, ink/width
   ratio: EN <=2.75, ZH >=3.0); verify `about.png`/`about_zh.png` probes on real
   screenshots.
3. MAIN left-label probe box `x170..310, y217..240`; if A3 shifts it more than a
   few px, hint probe still decides normal/low-battery but large-type language
   probe (`main_large.png`) may need box adjustment.
4. SYSTEM value bbox assumes selected-row card top..center geometry and right
   alignment near x<=446; if A2 moves cards/values significantly, update
   `system_value_probe` geometry.
5. Safety-zone audit uses bright threshold >40; if v0.5 intentionally keeps a
   decorative glow below/near boundaries, check the reported bbox before
   treating as a real violation.
6. AOD/SLEEP reachability order and swallowed-wake are verified dynamically;
   DIM is expected to be unreachable from ACTIVE via +/-1 and skipped as
   optional. If v0.5 changes the power cycle, directions adapt from probes.
7. `app_version` gating: device `0.5.0+` runs by default; if v0.5 still reports
   `0.4.0`, pass `--force-v05` explicitly after flashing.
8. NVS persistence is in-session only (restart forbidden); cross-reboot reload
   of `av_prefs_load` must be validated separately by the main agent if needed.
9. Keep `--gesture-wait >= 0.4`; shorter waits may probe during the 6-tick
   transition fade and fail classification honestly.
