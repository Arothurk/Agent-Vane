# Token Dial v0.6 Static Contracts Report

- Generated: `2026-12-22T20:56:04+08:00`
- Tool: `verify_v06_contracts.py` v0.6.0 (Python stdlib only; static-only)
- Repo root: `D:\Mosaico\token_dial`
- Firmware project: `D:\Mosaico\agent_vane_ws\projects\token_dial`
- Runtime dir: `D:\Mosaico\agent_vane_ws\projects\token_dial\components\app_game_runtime`
- Strict mode: `true`
- Overall: **PASS** (ok=true, strict_ok=true, exit_code=0)
- Checks: PASS=23, FAIL=0, PENDING=0, total=23

## Checks

| ID | Category | Status | Detail |
| --- | --- | --- | --- |
| `av_live_h_file` | live_contract | **PASS** | components/app_game_runtime/av_live.h present |
| `av_live_h_constants` | live_contract | **PASS** | components/app_game_runtime/av_live.h: AV_LIVE_PACKET_SIZE=64, AV_LIVE_SERVICE_ID=0x2001, AV_LIVE_METHOD_ID=1, AV_LIVE_STALE_TICKS=450 |
| `av_live_h_packet_layout` | live_contract | **PASS** | components/app_game_runtime/av_live.h: packed av_live_packet_t=64 bytes, 18 fields/offsets match Python <4sHBBhhhhhHiBB8s16sII6s (64 bytes), _Static_assert sizeof==64 present |
| `av_live_c_file` | live_contract | **PASS** | components/app_game_runtime/av_live.c present |
| `av_live_c_functions` | live_contract | **PASS** | components/app_game_runtime/av_live.c: defines av_live_init, av_live_shutdown, av_live_set_packet, av_live_get_view, av_live_age_ticks, av_live_rpc_handler |
| `av_live_c_device_host_split` | live_contract | **PASS** | components/app_game_runtime/av_live.c: ESP_PLATFORM device branch registers esp_iris_rpc_register; host-visible branch has no esp_iris include/reference |
| `av_hw_c_file` | live_contract | **PASS** | components/app_game_runtime/av_hw.c present |
| `av_hw_c_functions` | live_contract | **PASS** | components/app_game_runtime/av_hw.c: defines av_hw_init, av_hw_shutdown, av_hw_tick, av_hw_haptic_pulse, av_hw_haptic_stop, av_hw_haptic_available |
| `av_hw_c_host_isolation` | live_contract | **PASS** | components/app_game_runtime/av_hw.c: host-visible code has no raylib_lite_example_board symbols; device branch uses raylib_lite_example_board_haptic_init/set |
| `av_ui_state_live_field` | live_contract | **PASS** | components/app_game_runtime/av_ui_state.h: av_ui_state_t contains `bool live;` |
| `av_ui_state_live_init` | live_contract | **PASS** | components/app_game_runtime/av_ui_state.c: av_ui_state_init sets ui->live = false |
| `runtime_symbols` | runtime | **PASS** | components/app_game_runtime/app_game_runtime.c: contains av_live_init, av_live_get_view, av_hw_init, av_hw_tick, av_hw_haptic_pulse, IMU |
| `runtime_live_literal` | runtime | **PASS** | components/app_game_runtime/app_game_runtime.c: no uppercase LIVE string literal or standalone word in code (comments and string contents excluded as appropriate) |
| `runtime_demo_literal` | runtime | **PASS** | components/app_game_runtime/app_game_runtime.c: preserves uppercase DEMO string literal (verify_firmware.py contract) |
| `cmake_srcs_deps` | build_manifest | **PASS** | components/app_game_runtime/CMakeLists.txt: SRCS has av_live.c, av_hw.c; deps include esp_iris, nvs_flash, examples_common |
| `game_sim_sources` | build_manifest | **PASS** | game.sim.json: lists av_live.c and av_hw.c; all 20 sources exist |
| `screens_topbar_live` | ui_topbar | **PASS** | all 4 screens contain LIVE literal + live-state logic + DEMO fallback: av_main_screen.c, av_detail_screen.c, av_hub_screen.c, av_about_view.c |
| `entry_push_device` | integration_entries | **PASS** | bridge/av_bridge/push_device.py present (37674 bytes) |
| `entry_push_device_test` | integration_entries | **PASS** | bridge/tests/test_push_device.py present (50066 bytes) |
| `entry_qa_v06` | integration_entries | **PASS** | tools/qa_v06.py present (159086 bytes) |
| `entry_docs_polish_v06` | integration_entries | **PASS** | docs/polish-v0.6.md present (47672 bytes) |
| `entry_design_layout_audit` | integration_entries | **PASS** | design/polish-v0.6/layout-audit.json present (141395 bytes) |
| `ui_assets_audit` | ui_assets | **PASS** | verify_ui_assets.py exit=0, errors=0, warnings=11, whitelist_violations=0, font_missing=0, contrast_error_pairs=0 (output written to temp dir only) |

## Live packet layout

- Python format: `<4sHBBhhhhhHiBB8s16sII6s` (calcsize=64, expected total=64)
- Parsed C struct total: `64`, fields_match=`True`, pack_ok=`True`, static_assert_ok=`True`

| Field | C type | Count | Offset | Expected offset |
| --- | --- | --- | --- | --- |
| `magic` | `char` | 4 | 0 | 0 |
| `version` | `uint16_t` | 1 | 4 | 4 |
| `provider` | `uint8_t` | 1 | 6 | 6 |
| `phase` | `uint8_t` | 1 | 7 | 7 |
| `hero_left_pct` | `int16_t` | 1 | 8 | 8 |
| `week_left_pct` | `int16_t` | 1 | 10 | 10 |
| `eta_minutes` | `int16_t` | 1 | 12 | 12 |
| `overage_pct` | `int16_t` | 1 | 14 | 14 |
| `age_minutes` | `int16_t` | 1 | 16 | 16 |
| `flags` | `uint16_t` | 1 | 18 | 18 |
| `reset_seconds` | `int32_t` | 1 | 20 | 20 |
| `battery_soc` | `uint8_t` | 1 | 24 | 24 |
| `reserved0` | `uint8_t` | 1 | 25 | 25 |
| `reset_clock` | `char` | 8 | 26 | 26 |
| `week_reset_clock` | `char` | 16 | 34 | 34 |
| `sequence` | `uint32_t` | 1 | 50 | 50 |
| `observed_unix` | `uint32_t` | 1 | 54 | 54 |
| `reserved` | `uint8_t` | 6 | 58 | 58 |

## Pending (missing / parallel dependencies)

- 无。

## Failures

- 无。

## UI assets audit (verify_ui_assets.py --json)

- Script present: `True`; exit_code: `0`
- Summary: `{"status": "pass_with_warnings", "exit_code": 0, "errors": 0, "warnings": 11, "infos": 0, "whitelist_violations": 0, "font_missing": 0, "contrast_error_pairs": 0, "contrast_warn_pairs": 3, "cjk_size_warnings": 0, "settings_consistency_ok": false}`
- Invocation uses a temporary `--out` directory (does not overwrite `evidence/polish-v0.5/assets/`).

## Scope / safety

- Static source contract checks only; this script never builds firmware, runs the host
  simulator, flashes, restarts, opens serial ports or touches any device/Gateway state.
- Host sim, Iris build, system-update, qa_v06 and live/demo push are executed separately
  by the main agent (see `evidence/firmware/v0.6/README.md`).
- PENDING items are allowed in default mode (exit 0 unless a FAIL exists); `--strict`
  treats missing items as failures (exit 1).

## Rerun

```powershell
python D:\Mosaico\token_dial\tools\verify_v06_contracts.py
python D:\Mosaico\token_dial\tools\verify_v06_contracts.py --strict
python D:\Mosaico\token_dial\tools\verify_v06_contracts.py --self-test
python D:\Mosaico\token_dial\tools\verify_v06_contracts.py --json
```
