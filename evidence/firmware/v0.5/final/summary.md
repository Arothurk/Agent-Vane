# Token Dial v0.5 QA 摘要

- 生成时间：2026-12-22T13:32:12+08:00
- 输出目录：`D:\Mosaico\token_dial\evidence\firmware\v0.5\final`
- 运行结果：`ok=false`
- 模式：device=True host=True analyze=False
- 分析图像数：37

## 设备（v0.5，探测驱动导航）

- 状态：`incomplete`
- 设备：`4553502d49524953010030eda0f4609e` app_version=0.5.0 firmware_mode=normal boot_id=4612524627226598672
- 固件 SHA-256：`6103a3806fef84c775ea5bb14002a7b4cd3ab1c0537123765d04b8e79335aa34`
- Gateway 清理：started_by_us=True clean=True
- 截图：30，手势：114，raw pointer 长按：19，探测：183
- source markers：app_game_runtime.c:AV_UI_ABOUT, app_game_runtime.c:av_about_draw, app_game_runtime.c:av_prefs_load, app_game_runtime.c:av_prefs_save, app_game_runtime.c:av_about_view.h, app_game_runtime.c:av_prefs.h, av_ui_state.h:AV_UI_ABOUT, av_about_view.h, av_prefs.h, CMakeLists.txt:av_about_view.c, CMakeLists.txt:av_prefs.c

- start alignment：ok=True main=main lang=en phase=normal
- initial language：toggled=False skipped=True main_before=en
- phase alignment：ok=True best_sample=0 verify_green=1533 threshold=765 taps=6+1
- restore_language_en：ok=True toggled=True skipped=False after=en
- restore_language_en_final：ok=True toggled=True skipped=False after=en
- lowbattery 4%：battery_trail=[(0, 'usb'), (1, 'mid'), (2, 'mid'), (3, '4')]
- power preview：base nonblack=0.473069 directions={'aod': 1, 'sleep': -1}
  - aod: classified=aod wake=subpage same_screen=True changed=0.004696
  - sleep: classified=sleep wake=subpage same_screen=True changed=0.010278
  - restore battery：ok=True trail=[(0, '4'), (1, 'usb')]
- about：file=about.png lang=en swipe_left_ignored=False tap_back=3 long_press_back=3 errors=['tap on SYSTEM row3 did not produce ABOUT (screen=subpage kind=subpage rows=2 sel=0)', 'about.png: screen=subpage expected about', 'horizontal swipe left ABOUT (screen=subpage kind=subpage)', 'second ABOUT entry failed (screen=subpage kind=subpage)']

### 子页 tour（实际语言由像素探针判定）

| HUB row | 文件 | 探测语言 | 方法 | rows | selected_row | SHA-256 |
| --- | --- | --- | --- | ---: | ---: | --- |
| `display` | `subpage_display_en.png` | `en` | hint | 4 | 0 | `31d73d6355d1` |
| `sound` | `subpage_sound_en.png` | `en` | hint | 4 | 0 | `48ad2ef85431` |
| `haptics` | `subpage_haptics_en.png` | `en` | hint | 2 | 0 | `168548bb50d9` |
| `focus` | `subpage_focus_en.png` | `en` | hint | 3 | 0 | `3ecc2ca23a92` |
| `system` | `subpage_system_en.png` | `en` | system_row0_value_bbox+hint | 4 | 0 | `51e499abb09e` |
| `pair` | `subpage_pair_en.png` | `en` | hint | 2 | 0 | `38eef2bce40f` |
- all_en=True hub_row_before_main_exit=0 errors=[]
- nvs_persistence：ok=True persisted_in_session=True baseline_restored=True scope=in-session UI/prefs-save path only; cross-restart NVS reload NOT tested (restart forbidden)

- final：file=final_main_en.png checks={'screen': True, 'phase_normal': True, 'language_en': True, 'active': True, 'large_type_false': True, 'not_low_battery': True, 'battery_usb': True, 'hub_row_0': True} saved_checks={'screen_main': True, 'phase_normal': True, 'language_en': True, 'active': True, 'large_type_false': True, 'battery_indicator_absent': True, 'not_low_battery': True, 'safety_zone': True}
  - detected：screen=main kind=main phase=normal green=1532 lang=en (hint+main_label) large=hint_kind=text battery_ink=0 hub_row=0

### 步骤

| 步骤 | 必选 | 状态 | 耗时(s) | 手势数 | 长按数 | 截图 | 错误 |
| --- | --- | --- | ---: | ---: | ---: | --- | --- |
| `start_align_main` | True | pass | 1.86 | 0 | 0 | — |  |
| `align_language_en` | True | pass | 1.95 | 0 | 0 | — |  |
| `align_phase_normal` | True | pass | 34.78 | 7 | 0 | — |  |
| `main_en_phases` | True | pass | 29.25 | 7 | 0 | `main_normal_en.png`, `main_pace_en.png`, `main_warn80_en.png`, `main_crit95_en.png`, `main_over_en.png` |  |
| `hub_system_zh` | True | pass | 51.34 | 8 | 1 | `hub.png`, `hub_row2.png`, `subpage_system.png`, `subpage_system_zh.png`, `main_zh.png` |  |
| `display_large` | True | pass | 47.55 | 7 | 1 | `subpage_display_zh.png`, `subpage_display_large.png`, `main_large.png` |  |
| `restore_large_off` | True | pass | 42.12 | 5 | 1 | — |  |
| `restore_language_en` | True | pass | 47.45 | 8 | 1 | — |  |
| `lowbattery_4` | True | pass | 50.38 | 7 | 1 | `subpage_system_battery4.png`, `main_lowbattery_4.png` |  |
| `power_probe` | True | pass | 53.2 | 8 | 0 | — |  |
| `power_capture_aod` | True | pass | 11.27 | 2 | 0 | `aod.png`, `after_aod_wake.png` |  |
| `power_capture_sleep` | True | pass | 10.61 | 2 | 0 | `sleep.png`, `after_sleep_wake.png` |  |
| `power_capture_dim` | False | pass | 0.0 | 0 | 0 | — |  |
| `power_restore` | True | pass | 22.75 | 3 | 1 | — |  |
| `detail_en_tabs` | True | pass | 19.7 | 3 | 0 | `detail_pulse.png`, `detail_ledger.png`, `detail_log.png` |  |
| `about_en` | True | fail | 47.5 | 8 | 1 | `about.png` | DeviceFlowError: tap on SYSTEM row3 did not produce ABOUT (screen=subpage kind=subpage rows=2 sel=0); about.png: screen=subpage expected about; horizontal swipe left ABOUT (screen=subpage kind=subpage); second ABOUT entr… |
| `about_zh` | False | fail | 36.88 | 6 | 1 | — | DeviceFlowError: ABOUT ZH entry failed (screen=subpage kind=subpage) |
| `restore_language_en_final` | True | pass | 40.11 | 5 | 3 | — |  |
| `subpage_tour` | True | pass | 163.62 | 16 | 6 | `subpage_display_en.png`, `subpage_sound_en.png`, `subpage_haptics_en.png`, `subpage_focus_en.png`, `subpage_system_en.png`, `subpage_pair_en.png` |  |
| `nvs_persistence` | False | pass | 79.42 | 12 | 2 | — |  |
| `final_main_capture` | True | pass | 3.53 | 0 | 0 | `final_main_en.png` |  |

### 设备失败 / 警告

- FAIL: `about_en` tap on SYSTEM row3 did not produce ABOUT (screen=subpage kind=subpage rows=2 sel=0); about.png: screen=subpage expected about; horizontal swipe left ABOUT (screen=subpage kind=subpage); second ABOUT entry failed (screen=subpage kind=subpage)
- WARN: `about_zh` ABOUT ZH entry failed (screen=subpage kind=subpage)

### 视觉安全区（[24,456]×[20,460]，像素阈值>40）

- 全部设备截图安全区通过。

## Host 仿真（v0.5）

- 状态：`pass`
- 主仿真：480×480 frames=120 render_ms=0.5114 mean_ms=0.5114 encode_ms=23.8288 state_hash=069b0478 budget_ok=True
- v0.5 ≤1ms 目标：target_ok=True warnings=[]

| Replay | 状态 | 尺寸 | frames | render_ms | encode_ms | state_hash | frame |
| --- | --- | --- | ---: | ---: | ---: | --- | --- |
| `tap` | pass | 480×480 | 8 | 0.4875 | 23.7286 | `00e1ce67` | replay_tap_frame.png |
| `swipe_right` | pass | 480×480 | 8 | 0.6063 | 27.9379 | `0117ea51` | replay_swipe_right_frame.png |
| `swipe_left` | pass | 480×480 | 8 | 0.5498 | 27.1155 | `00aa5ce2` | replay_swipe_left_frame.png |
| `long_press` | pass | 480×480 | 34 | 1.0042 | 32.6128 | `024fbd22` | replay_long_press_frame.png |
| `swipe_down` | pass | 480×480 | 8 | 1.1667 | 26.2035 | `00e36794` | replay_swipe_down_frame.png |
| `swipe_up` | pass | 480×480 | 8 | 0.9178 | 21.423 | `00df4c7c` | replay_swipe_up_frame.png |

### Host 失败

- 无。

## 设备截图

| 文件 | 尺寸 | 非黑% | 颜色数 | edge mean | smooth≤7% | strong≥32% | 屏幕/语言/phase | safety | old diff% | SHA-256 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- | ---: | --- |
| `about.png` | 480×480 | 58.57 | 290 | 64.39 | 11.86 | 55.86 | subpage/en/ | ok | 60.20 | `52e79bb0828b` |
| `after_aod_wake.png` | 480×480 | 47.31 | 303 | 53.01 | 35.25 | 48.85 | subpage/en/ | ok | 50.98 | `81fc1baaf4e4` |
| `after_sleep_wake.png` | 480×480 | 47.31 | 307 | 53.37 | 35.36 | 48.76 | subpage/en/ | ok | 50.95 | `600c2d058c83` |
| `aod.png` | 480×480 | 2.03 | 183 | 47.03 | 18.49 | 48.19 | aod/unknown/ | ok | 13.12 | `31159d2b811d` |
| `detail_ledger.png` | 480×480 | 54.26 | 468 | 52.38 | 28.59 | 49.93 | detail/en/ledger | ok | 55.83 | `cf782504043a` |
| `detail_log.png` | 480×480 | 27.08 | 590 | 59.62 | 24.63 | 58.49 | detail/en/log | ok | 33.84 | `a9427d0fb30d` |
| `detail_pulse.png` | 480×480 | 40.14 | 528 | 54.92 | 28.38 | 51.79 | detail/en/pulse | ok | 44.02 | `deaaadeeecdb` |
| `final_main_en.png` | 480×480 | 13.86 | 496 | 73.95 | 14.11 | 63.32 | main/en/normal | ok | 10.75 | `57506c67b07e` |
| `hub.png` | 480×480 | 57.49 | 340 | 50.74 | 34.76 | 49.05 | hub/en/ | ok | 58.57 | `22470202dbff` |
| `hub_row2.png` | 480×480 | 57.49 | 346 | 50.47 | 34.73 | 49.14 | hub/en/ | ok | 58.62 | `36c061d40fd1` |
| `main_crit95_en.png` | 480×480 | 12.83 | 470 | 60.30 | 15.60 | 55.82 | main/en/crit95 | ok | 13.98 | `89bacea1e2e2` |
| `main_large.png` | 480×480 | 14.43 | 506 | 75.53 | 13.94 | 64.80 | main/zh/normal | ok | 11.77 | `cdad87b0f3c5` |
| `main_lowbattery_4.png` | 480×480 | 16.02 | 588 | 70.08 | 15.05 | 61.98 | main/en/normal | ok | 12.92 | `1261fa20ed2a` |
| `main_normal_en.png` | 480×480 | 13.82 | 508 | 74.23 | 13.79 | 63.55 | main/en/normal | ok | 10.72 | `eee0738e686a` |
| `main_over_en.png` | 480×480 | 10.80 | 385 | 52.40 | 10.88 | 57.63 | main/en/over | ok | 15.83 | `40dea3817e9a` |
| `main_pace_en.png` | 480×480 | 13.79 | 519 | 70.72 | 14.60 | 61.30 | main/en/pace | ok | 11.33 | `f6e7f8924dd8` |
| `main_warn80_en.png` | 480×480 | 13.44 | 520 | 67.29 | 14.60 | 60.03 | main/en/warn80 | ok | 14.52 | `a0fd0630aca6` |
| `main_zh.png` | 480×480 | 13.82 | 501 | 75.06 | 13.09 | 64.43 | main/zh/normal | ok | 10.78 | `f2c0f6bd5564` |
| `sleep.png` | 480×480 | 0.00 | 1 | 0.00 | 0.00 | 0.00 | sleep/unknown/ | ok | 11.52 | `5788502112a7` |
| `subpage_display_en.png` | 480×480 | 47.31 | 303 | 52.48 | 36.58 | 47.79 | subpage/en/ | ok | 50.61 | `31d73d6355d1` |
| `subpage_display_large.png` | 480×480 | 46.93 | 306 | 52.51 | 37.57 | 47.26 | subpage/zh/ | ok | 50.28 | `f89412087d47` |
| `subpage_display_zh.png` | 480×480 | 46.93 | 304 | 53.95 | 37.75 | 47.11 | subpage/zh/ | ok | 50.23 | `ccad11443283` |
| `subpage_focus_en.png` | 480×480 | 38.00 | 308 | 58.11 | 33.24 | 50.66 | subpage/en/ | ok | 42.33 | `3ecc2ca23a92` |
| `subpage_haptics_en.png` | 480×480 | 29.73 | 300 | 62.39 | 32.06 | 52.27 | subpage/en/ | ok | 36.61 | `168548bb50d9` |
| `subpage_pair_en.png` | 480×480 | 30.01 | 300 | 63.86 | 30.72 | 52.91 | subpage/en/ | ok | 36.64 | `38eef2bce40f` |
| `subpage_sound_en.png` | 480×480 | 47.24 | 308 | 51.38 | 37.64 | 46.74 | subpage/en/ | ok | 50.58 | `48ad2ef85431` |
| `subpage_system.png` | 480×480 | 47.31 | 303 | 52.43 | 34.90 | 49.07 | subpage/en/ | ok | 50.61 | `fb588d52e94f` |
| `subpage_system_battery4.png` | 480×480 | 47.31 | 305 | 52.52 | 35.40 | 48.49 | subpage/en/ | ok | 50.65 | `c0ea54b7b5aa` |
| `subpage_system_en.png` | 480×480 | 47.31 | 302 | 52.97 | 35.01 | 48.98 | subpage/en/ | ok | 50.60 | `51e499abb09e` |
| `subpage_system_zh.png` | 480×480 | 46.98 | 315 | 52.35 | 36.36 | 47.78 | subpage/zh/ | ok | 50.30 | `da460a079f0a` |

## Host 仿真帧

| 文件 | 尺寸 | 非黑% | 颜色数 | edge mean | smooth≤7% | strong≥32% | 屏幕/语言/phase | safety | old diff% | SHA-256 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- | ---: | --- |
| `host/host_sim_frame.png` | 480×480 | 13.82 | 501 | 74.07 | 13.76 | 63.58 | main/en/normal | ok | 10.99 | `67a29435229b` |
| `host/replays/replay_long_press_frame.png` | 480×480 | 9.94 | 180 | 27.24 | 22.38 | 34.14 | dark_other/unknown/ | ok | 20.08 | `1e258850d094` |
| `host/replays/replay_swipe_down_frame.png` | 480×480 | 10.18 | 128 | 24.49 | 27.11 | 29.37 | dark_other/unknown/ | ok | 19.95 | `2e80c81a662b` |
| `host/replays/replay_swipe_left_frame.png` | 480×480 | 13.79 | 496 | 74.09 | 14.61 | 63.09 | main/en/normal | ok | 10.83 | `1afb19f17016` |
| `host/replays/replay_swipe_right_frame.png` | 480×480 | 13.59 | 493 | 75.99 | 14.59 | 64.59 | main/en/normal | ok | 11.76 | `f3e0bc398ce4` |
| `host/replays/replay_swipe_up_frame.png` | 480×480 | 9.94 | 180 | 27.24 | 22.38 | 34.14 | dark_other/unknown/ | ok | 20.08 | `1e258850d094` |
| `host/replays/replay_tap_frame.png` | 480×480 | 13.81 | 523 | 69.78 | 15.34 | 60.72 | main/en/pace | ok | 11.61 | `d9ce0da1c651` |

## 分析警告

- 无。
