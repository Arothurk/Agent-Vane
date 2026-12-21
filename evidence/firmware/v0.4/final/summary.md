# Token Dial v0.4 QA 摘要

- 生成时间：2026-12-22T01:17:41+08:00
- 输出目录：`D:\Mosaico\token_dial\evidence\firmware\v0.4\final`
- 运行结果：`ok=true`
- 模式：device=True host=True analyze=False
- 分析图像数：37

## 设备（v0.4）

- 状态：`completed`
- 设备：`4553502d49524953010030eda0f4609e` app_version=0.4.0 firmware_mode=normal boot_id=14791980527522356007
- 固件 SHA-256：`82de02e1a0c6cf74d4d17b21b06cee63bf8efd24b0da3e292bab7ecef45fb455`
- Gateway 清理：started_by_us=True clean=True
- 截图：30，手势：93，raw pointer 长按：13
- source markers：app_game_runtime.c:av_ui_state_init, app_game_runtime.c:av_main_screen_draw_ui, app_game_runtime.c:av_detail_draw, app_game_runtime.c:av_hub_draw_ui, app_game_runtime.c:av_subpage_draw_ui, app_game_runtime.c:av_power_draw

- start alignment：ok=True attempt=1 nonblack=0.133459
- phase alignment：best_sample=0 green=[1395, 263, 0, 0, 0, 0, 0] verify_green=1396 taps=6+1
- subpage row direction：previous method=highlight_centroid centroid_y=[157.83, 375.64, 302.82, None]
- power preview：base nonblack=0.470412 directions={'aod': 1, 'sleep': -1}
  - after_aod_wake: classified=active same_screen=True changed_ratio=0.009774
  - after_sleep_wake: classified=active same_screen=True changed_ratio=0.010113
  - restore: ok=True battery_demo=USB
- final：screen/phase=normal lang=en large_type=False battery_demo=USB power=ACTIVE hub_row=0

### 步骤

| 步骤 | 必选 | 状态 | 耗时(s) | 手势数 | 长按数 | 截图 |
| --- | --- | --- | ---: | ---: | ---: | --- |
| `start_align_main` | True | pass | 1.66 | 0 | 0 | — |
| `align_phase_normal` | True | pass | 26.39 | 7 | 0 | — |
| `main_en_phases` | True | pass | 22.47 | 7 | 0 | `main_normal_en.png`, `main_pace_en.png`, `main_warn80_en.png`, `main_crit95_en.png`, `main_over_en.png` |
| `hub_system_enter` | True | pass | 27.56 | 10 | 0 | `hub.png`, `hub_row2.png`, `subpage_system.png` |
| `switch_zh_main` | True | pass | 9.97 | 2 | 1 | `subpage_system_zh.png`, `main_zh.png` |
| `display_large_main` | True | pass | 21.47 | 7 | 1 | `subpage_display_zh.png`, `subpage_display_large.png`, `main_large.png` |
| `restore_lowbattery` | True | pass | 35.61 | 13 | 2 | `subpage_system_battery4.png`, `main_lowbattery_4.png` |
| `power_probe` | True | pass | 24.09 | 8 | 0 | — |
| `power_capture_aod` | True | pass | 8.56 | 2 | 0 | `aod.png`, `after_aod_wake.png` |
| `power_capture_sleep` | True | pass | 8.7 | 2 | 0 | `sleep.png`, `after_sleep_wake.png` |
| `power_capture_dim` | False | pass | 0.0 | 0 | 0 | — |
| `power_restore_battery` | True | pass | 10.78 | 3 | 1 | — |
| `detail_en_tabs` | True | pass | 10.23 | 3 | 0 | `detail_pulse.png`, `detail_ledger.png`, `detail_log.png` |
| `detail_log_zh` | False | pass | 20.64 | 8 | 1 | `detail_log_zh.png` |
| `restore_language_en` | True | pass | 12.66 | 4 | 1 | — |
| `subpage_tour_en` | True | pass | 65.56 | 17 | 6 | `subpage_display_en.png`, `subpage_sound_en.png`, `subpage_haptics_en.png`, `subpage_focus_en.png`, `subpage_system_en.png`, `subpage_pair_en.png` |
| `final_main_capture` | True | pass | 2.91 | 0 | 0 | `final_main_en.png` |

### 设备失败 / 警告

- 失败：无。
- 警告：无。

## Host 仿真（v0.4）

- 状态：`pass`
- 主仿真：480×480 frames=120 render_ms=0.6578 mean_ms=0.6578 encode_ms=21.8672 state_hash=069b0478 budget_ok=True

| Replay | 状态 | 尺寸 | frames | render_ms | encode_ms | state_hash | frame |
| --- | --- | --- | ---: | ---: | ---: | --- | --- |
| `tap` | pass | 480×480 | 8 | 0.7006 | 22.6304 | `00e1ce67` | replay_tap_frame.png |
| `swipe_right` | pass | 480×480 | 8 | 0.7949 | 25.4105 | `0117ea51` | replay_swipe_right_frame.png |
| `swipe_left` | pass | 480×480 | 8 | 0.6177 | 20.0835 | `00aa5ce2` | replay_swipe_left_frame.png |
| `long_press` | pass | 480×480 | 34 | 0.9898 | 20.3434 | `024fbd22` | replay_long_press_frame.png |
| `swipe_down` | pass | 480×480 | 8 | 1.434 | 20.11 | `00e36794` | replay_swipe_down_frame.png |
| `swipe_up` | pass | 480×480 | 8 | 1.1537 | 20.851 | `00df4c7c` | replay_swipe_up_frame.png |

### Host 失败

- 无。

## 图像分析指标说明

- `nonblack%`：任一通道 > 8 的像素占比。
- `colors`：24-bit RGB 唯一颜色数。
- `edge mean`：相邻像素亮度差（水平+垂直）非零边的平均差。
- `smooth<=7%`：非零边中差值 1..7 的占比（抗锯齿边缘会提高该值）。
- `strong>=32%`：非零边中差值 >= 32 的占比（硬边/位图锯齿通常偏高）。
- `old diff%`：与旧 `device-current-review.png` 相比，最大通道差 > 8 的像素占比。

## 设备截图

| 文件 | 尺寸 | 非黑% | 颜色数 | edge mean | smooth≤7% | strong≥32% | old diff% | SHA-256 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `after_aod_wake.png` | 480×480 | 47.04 | 338 | 54.18 | 21.65 | 55.97 | 50.72 | `069d2ad6c55b` |
| `after_sleep_wake.png` | 480×480 | 47.04 | 345 | 55.50 | 22.14 | 55.62 | 50.72 | `69466f0c69da` |
| `aod.png` | 480×480 | 2.02 | 144 | 49.24 | 13.02 | 50.40 | 13.12 | `74f7af423d06` |
| `detail_ledger.png` | 480×480 | 52.35 | 407 | 54.29 | 18.90 | 49.49 | 54.03 | `168b65973c48` |
| `detail_log.png` | 480×480 | 20.99 | 477 | 56.16 | 28.46 | 54.41 | 28.71 | `37d4d6a15d0e` |
| `detail_log_zh.png` | 480×480 | 21.04 | 485 | 58.60 | 28.36 | 55.47 | 28.65 | `9c0f746955b0` |
| `detail_pulse.png` | 480×480 | 37.55 | 449 | 58.83 | 19.02 | 52.48 | 41.55 | `a0fd95dd9292` |
| `final_main_en.png` | 480×480 | 13.52 | 448 | 68.74 | 11.62 | 62.78 | 15.33 | `2a06acb807f3` |
| `hub.png` | 480×480 | 54.78 | 330 | 49.79 | 22.45 | 52.48 | 56.80 | `cd1f1c23f827` |
| `hub_row2.png` | 480×480 | 54.78 | 333 | 51.03 | 22.81 | 52.32 | 56.82 | `70c35224052f` |
| `main_crit95_en.png` | 480×480 | 12.62 | 424 | 61.53 | 13.45 | 57.34 | 14.28 | `a1dc2c4dced5` |
| `main_large.png` | 480×480 | 14.55 | 469 | 75.72 | 11.60 | 65.73 | 12.27 | `4c110ce2cad3` |
| `main_lowbattery_4.png` | 480×480 | 15.60 | 561 | 68.95 | 15.06 | 62.41 | 12.88 | `19c335e80494` |
| `main_normal_en.png` | 480×480 | 13.31 | 469 | 74.94 | 12.04 | 64.40 | 10.53 | `bae207711206` |
| `main_over_en.png` | 480×480 | 10.27 | 387 | 52.24 | 10.41 | 58.00 | 15.76 | `58cfb4bb15b9` |
| `main_pace_en.png` | 480×480 | 13.54 | 492 | 70.60 | 13.79 | 61.36 | 11.52 | `67d3808d7228` |
| `main_warn80_en.png` | 480×480 | 13.20 | 443 | 69.16 | 11.55 | 62.24 | 14.65 | `1afe11bbf1e3` |
| `main_zh.png` | 480×480 | 13.63 | 481 | 74.58 | 12.05 | 64.93 | 11.30 | `efb5a4379c49` |
| `sleep.png` | 480×480 | 0.00 | 1 | 0.00 | 0.00 | 0.00 | 11.52 | `5788502112a7` |
| `subpage_display_en.png` | 480×480 | 46.92 | 334 | 54.91 | 23.67 | 53.45 | 50.07 | `89ecd09f5918` |
| `subpage_display_large.png` | 480×480 | 46.92 | 306 | 55.91 | 23.44 | 53.69 | 50.09 | `38e5e16d9286` |
| `subpage_display_zh.png` | 480×480 | 46.92 | 337 | 53.46 | 23.18 | 53.80 | 50.08 | `9eb7d99b7c33` |
| `subpage_focus_en.png` | 480×480 | 37.72 | 312 | 60.02 | 21.98 | 56.70 | 41.82 | `045329586753` |
| `subpage_haptics_en.png` | 480×480 | 29.43 | 311 | 68.65 | 20.79 | 61.92 | 36.09 | `dd357dd717a9` |
| `subpage_pair_en.png` | 480×480 | 29.79 | 349 | 69.45 | 18.63 | 63.78 | 36.37 | `5d08023b1030` |
| `subpage_sound_en.png` | 480×480 | 46.95 | 321 | 54.05 | 23.76 | 53.74 | 50.11 | `7c5e5b275f5d` |
| `subpage_system.png` | 480×480 | 47.04 | 320 | 55.41 | 21.70 | 55.87 | 50.28 | `15adc7902e45` |
| `subpage_system_battery4.png` | 480×480 | 47.04 | 337 | 55.86 | 22.23 | 55.28 | 50.33 | `6de16f78919a` |
| `subpage_system_en.png` | 480×480 | 47.00 | 334 | 55.28 | 22.11 | 55.17 | 50.16 | `0186aafdad61` |
| `subpage_system_zh.png` | 480×480 | 47.00 | 335 | 55.21 | 22.02 | 55.23 | 50.16 | `cafb5844f057` |

## Host 仿真帧

| 文件 | 尺寸 | 非黑% | 颜色数 | edge mean | smooth≤7% | strong≥32% | old diff% | SHA-256 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `host/host_sim_frame.png` | 480×480 | 13.32 | 473 | 74.40 | 12.40 | 64.17 | 10.50 | `08d307e4e3db` |
| `host/replays/replay_long_press_frame.png` | 480×480 | 37.55 | 450 | 58.75 | 18.93 | 52.55 | 41.61 | `79a119fceefa` |
| `host/replays/replay_swipe_down_frame.png` | 480×480 | 54.78 | 329 | 49.86 | 22.67 | 52.33 | 56.87 | `f0fee87fdb2c` |
| `host/replays/replay_swipe_left_frame.png` | 480×480 | 13.28 | 466 | 74.50 | 13.07 | 63.69 | 10.63 | `545a627c91c8` |
| `host/replays/replay_swipe_right_frame.png` | 480×480 | 13.08 | 465 | 76.52 | 12.94 | 65.31 | 11.59 | `3d2b2cb02e3a` |
| `host/replays/replay_swipe_up_frame.png` | 480×480 | 37.55 | 432 | 58.99 | 18.60 | 52.78 | 41.61 | `392c3bc09410` |
| `host/replays/replay_tap_frame.png` | 480×480 | 13.55 | 492 | 70.19 | 14.07 | 61.21 | 11.46 | `bffc4de3f996` |

## 分析警告

- 无。
