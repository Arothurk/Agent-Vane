# Token Dial 固件里程碑 QA 验证摘要

- 生成时间：2026-12-23T12:41:04+08:00
- 工具：`token_dial/tools/verify_firmware.py`
- 项目：`D:\Mosaico\agent_vane_ws\projects\token_dial`
- 输出目录：`D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify`
- Host C 编译器：`D:\Mosaico\agent_vane_ws\.tools\host-cc\bin\cc.cmd` (kind=gnu)
- 总判定：**OK** (pass=9, fail=0, pending=0, blocked=0, total=9)
- 等待/重试：请求 0.0s，轮询 1 次，耗时 0.01s，源码就绪=True

## 检查结果

| 检查项 | 状态 | 说明 |
| --- | --- | --- |
| `impl_brief` | PASS | D:\Mosaico\agent_vane_ws\projects\token_dial\IMPLEMENTATION.md (10038 bytes) |
| `header_contract` | PASS | D:\Mosaico\agent_vane_ws\projects\token_dial\components\app_game\include\app_game.h: base API missing=none; v0.2 contract missing=none |
| `model_source` | PASS | D:\Mosaico\agent_vane_ws\projects\token_dial\components\app_game\app_game.c: TODO=0; missing contract functions=none; leftover template comments=['Add touch-driven game logic here', 'Add fixed-step game logic here'] |
| `runtime_contract` | PASS | D:\Mosaico\agent_vane_ws\projects\token_dial\components\app_game_runtime\app_game_runtime.c: TODO=0; missing model refs=none; draw calls=['DrawCurrentScreen', 'DrawRectangle']; DEMO literal=True; LIVE literal=False; leftover template comments=none |
| `game_sim_manifest` | PASS | D:\Mosaico\agent_vane_ws\projects\token_dial\game.sim.json: schema=raylib-lite-game-sim/v1; sources=['main/game_entry.c', 'components/app_game/app_game.c', 'components/app_game_runtime/app_game_runtime.c', 'components/app_game_runtime/av_draw.c', 'components/app_game_runtime/av_font.c', 'components/app_game_runtime/av_font_data_cjk.c', 'components/app_game_runtime/av_font_data_display.c', 'components/app_game_runtime… |
| `model_test` | PASS | MODEL_TEST_PASS (338 checks) |
| `host_sim` | PASS | PASS: exit 0, 480x480 frame rendered from projects/token_dial after 120 headless frames; frame copied to D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\host_sim_frame.png (38744 bytes); game_id=token_dial |
| `host_sim_gestures` | PASS | 3 replay scenarios rendered distinct 480x480 frames after 8 headless frames (input adapter exercised; baseline differs): tap=372a94d8acad; swipe_right=c6eb1fd0d9db; swipe_left=9ec57854ce25 |
| `build_artifact` | PASS | found 1 .irisfw artifact(s) (checksummed only, never sent to device): evidence/firmware/build/token_dial-system-update.irisfw size=468395 sha256=5d913e58c8d66d2619d5ab42e7f8f2966f3a24dd6f263169cccc5a21b00554d4 |

## 未完成 / 阻塞项

- 无。

## 设备操作边界

- 本次 QA 未执行任何 COM7/COM8 串口访问、esptool 操作、刷机或 `iris system-update`；
  未触碰 homing / desk_clock / 现役设备。S1 产出的 `.irisfw` 仅做只读校验和，不写设备。
- `device_write_performed`: false

## 证据文件（`evidence/firmware/qa/`）

- `model_test_source`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\model_test.c`
- `model_test_log`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\model_test.log`
- `host_sim_log`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\host_sim.log`
- `host_sim_state`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\host_sim_state.json`
- `host_sim_frame`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\host_sim_frame.png`
- `host_sim_frame_sha256`: `4c8d628840924ba660a97e938a448b4774edfd644c845db92d51ddcdc2d4f6ad`
- `host_sim_frame_size`: `38744`
- `replay_tap_scenario`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\replay_tap.json`
- `replay_tap_log`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\replay_tap.log`
- `replay_tap_frame`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\replay_tap_frame.png`
- `replay_tap_state`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\replay_tap_state.json`
- `replay_tap_sha256`: `372a94d8acad8ec3cbd35cd5cf6d5cddf103cb16fe72d8140d52279f2d2a37b6`
- `replay_swipe_right_scenario`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\replay_swipe_right.json`
- `replay_swipe_right_log`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\replay_swipe_right.log`
- `replay_swipe_right_frame`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\replay_swipe_right_frame.png`
- `replay_swipe_right_state`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\replay_swipe_right_state.json`
- `replay_swipe_right_sha256`: `c6eb1fd0d9db2db868821a24a522631117320ab58e5fe6ce7304997cff74ee55`
- `replay_swipe_left_scenario`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\replay_swipe_left.json`
- `replay_swipe_left_log`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\replay_swipe_left.log`
- `replay_swipe_left_frame`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\replay_swipe_left_frame.png`
- `replay_swipe_left_state`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\replay_swipe_left_state.json`
- `replay_swipe_left_sha256`: `9ec57854ce25e9bd3142a22e29edffb74ada3d45ed0903dd02946df9d4bdcf97`
- `irisfw`: `evidence/firmware/build/token_dial-system-update.irisfw`
- `verification_json`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\verification.json`
- `summary_md`: `D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\summary.md`
- 完整机器可读结果：`D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify\verification.json`

## 重跑命令

```powershell
$env:CC='D:\Mosaico\agent_vane_ws\.tools\host-cc\bin\cc.cmd'; python "D:\Mosaico\token_dial\tools\verify_firmware.py" --project "D:\Mosaico\agent_vane_ws\projects\token_dial" --out "D:\Mosaico\token_dial\evidence\firmware\v2.0\build\verify"
```
