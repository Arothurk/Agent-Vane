# Token Dial v0.4 QA harness usage (S10)

Script: `D:\Mosaico\token_dial\tools\qa_v04.py` (Python 3.12 stdlib; imports
helpers from the sibling `qa_v03.py`).  Evidence outputs go to
`evidence/firmware/v0.4/<tag>/`.

## Commands

```powershell
# static self-test (no device / Gateway / build / simulator)
python D:\Mosaico\token_dial\tools\qa_v04.py --self-test
python -m py_compile D:\Mosaico\token_dial\tools\qa_v04.py
python D:\Mosaico\token_dial\tools\qa_v04.py --help

# final evidence run after v0.4 is integrated + flashed (main agent)
python D:\Mosaico\token_dial\tools\qa_v04.py --device --host --tag final

# host-only check
python D:\Mosaico\token_dial\tools\qa_v04.py --host --replay all --tag host-check

# analyze existing captures only
python D:\Mosaico\token_dial\tools\qa_v04.py --analyze --out evidence\firmware\v0.4\final
```

Useful options: `--subpage-next-swipe {auto,down,up}` (override the auto
calibration of subpage up/down row direction), `--force-v04` (run the device
flow even if `app_version < 0.4.0`), `--long-press-hold 0.95`,
`--hold-settle 0.7`, `--gesture-wait 1.2`, `--frames 120`.

## Outputs

`device_matrix.json`, `host/host_results.json`, `analysis.json`, `summary.md`,
`run.json`, `environment.json`, `run.log`, `logs/` (probes, gateway log,
cleanup/preflight records) and the PNG matrix below.

Required captures (`REQUIRED_SCREENSHOTS`):

| File | Scenario |
| --- | --- |
| `main_normal_en.png` | MAIN, NORMAL phase, EN |
| `main_pace_en.png` | tap → PACE |
| `main_warn80_en.png`, `main_crit95_en.png`, `main_over_en.png` | tap → WARN80 / CRIT95 / OVER |
| `hub.png` | swipe down → HUB (row0 DISPLAY) |
| `hub_row2.png` | swipe right ×2 → HUB row2 HAPTICS selected |
| `subpage_system.png` | HUB row4 SYSTEM tap → row0 语言 (EN) |
| `subpage_system_zh.png` | tap row0 → ZH |
| `main_zh.png` | raw-pointer long press SYSTEM → HUB, swipe up → MAIN (ZH) |
| `subpage_display_zh.png` | HUB DISPLAY row0 (ZH) |
| `subpage_display_large.png` | DISPLAY row1 tap large type ON (ZH) |
| `main_large.png` | long press → HUB → swipe up → MAIN (ZH large) |
| `main_lowbattery_4.png` | restored EN/large off; SYSTEM row1 演示电量 → 4%; MAIN |
| `aod.png` | SYSTEM row2 电源模式 → AOD (max darkness ring view) |
| `after_aod_wake.png` | wake tap (swallowed; must stay SYSTEM, ACTIVE) |
| `sleep.png` | SYSTEM row2 电源模式 → SLEEP (all black) |
| `detail_pulse.png`, `detail_ledger.png`, `detail_log.png` | MAIN swipe up → DETAIL PULSE, tap LEDGER, tap LOG (EN) |
| `subpage_{display,sound,haptics,focus,system,pair}_en.png` | tour all 6 subpages in restored EN |
| `final_main_en.png` | final MAIN/EN/ACTIVE confirmation |

Optional captures: `dim.png` + `after_dim_wake.png`, `after_sleep_wake.png`,
`subpage_system_battery4.png`, `detail_log_zh.png` (ZH LOG round-trip).

## Device flow and recovery strategy

* Startup: uses official `mosaico.py iris run --project projects/token_dial`;
  skips without killing if another Gateway is already running; if the device
  reports `app_version < 0.4.0` the v0.4 flow is skipped as
  `expected-unsupported` (unless `--force-v04`).
* Start alignment: probe screenshots classify dark power views
  (`nonblack < 0.06` or dim luminance `< 8`) and wake them with taps; MAIN is
  recognized by `nonblack < 0.28`; other screens are backed out with an
  alternating `swipe_down` / raw-pointer long press until MAIN is confirmed.
* NORMAL phase: scans the 7-phase tap cycle with 7 probe screenshots and picks
  the sample with the most signal-green pixels (expected NORMAL); taps the
  needed offset and verifies with another probe.
* Subpage row direction: on first SYSTEM entry, the highlight centroid
  (signal-green selected row) after swipe 1 vs swipe 2 determines whether
  `swipe_down` selects the next or previous row; four `swipe_down` swipes wrap
  back to row0.  Fallback is `swipe_down = next`; override with
  `--subpage-next-swipe`.
* Long press: raw pointer/v1 RPC (`ctl rpc-raw`, service `0x1001` method 1),
  phase0 down / phase2 up with 0.95s wall-clock hold and 0.7s settle; a safety
  phase2 release is attempted if down/up fails.
* Power preview: from ACTIVE SYSTEM row2, the script probes both adjust
  directions (`tap` = +1, `swipe_left` = -1), classifies the resulting screen
  (`sleep`: nearly 0 nonblack; `aod`: sparse ring <9% nonblack/low luminance;
  `dim`: darkened main-like frame vs active base), and wakes with a swallowed
  tap after each probe.  Reachable targets are then re-entered and captured;
  `after_aod_wake.png` is compared pixel-wise against the pre-probe SYSTEM
  base to catch navigation penetration.  `dim.png` is optional.
* Restore: turns large type OFF, language back to EN, battery demo back to USB
  (note: v0.3 header enum order is USB → 82 → 12 → 4), restores power ACTIVE
  via wake, leaves MAIN with `hub_row=0`; checks `boot_id` unchanged and
  expects clean Gateway cleanup.
* Fault tolerance: every step is wrapped; exceptions log `[FAIL]` and add to
  `failures` (required) or `warnings` (optional) and the flow continues to
  the next step / final recovery.  Cleanup (`iris release`, own PID tree
  `taskkill /PID /T /F`, idle wait, conditional reconcile) runs in `finally`.

## Known assumptions / items to verify on real v0.4 device

1. Fresh-state defaults are assumed at start: `MAIN / EN / ACTIVE / hub_row=0 /
   large_type=false / battery_demo=USB`.  The flow restores these at the end
   so reruns on the same boot should also start clean; an interrupted manual
   run may require a reset/reflash.
2. Power-mode cycle order in `av_ui_state.c` is unknown at authoring time.
   Because any pointer down while `power != ACTIVE` wakes and resets to ACTIVE,
   only the two preview states adjacent to ACTIVE in the row's adjust cycle
   are reachable via ±1.  If AOD or SLEEP is not reachable, the corresponding
   step fails with the probe-class map recorded in `power_preview.probes`.
3. Highlight centroid calibration expects the selected subpage row to use the
   signal-green outline/left bar (`AV_COL_SIGNAL`).  If v0.4 rendering uses a
   different accent, pass `--subpage-next-swipe down|up`.
4. MAIN (`<0.28` nonblack) / dark power (`<0.06`) heuristics are inherited
   from v0.3 measurements; check `start_alignment` / probe logs if v0.4
   changes overall luminance much.
5. Host mode replays `tap,swipe_right,swipe_left,long_press,swipe_down,swipe_up`
   with the same IDF/CC environment as `qa_v03.py`; all six replays must pass
   for host status `pass`.
