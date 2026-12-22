# Token Dial v0.6 QA 摘要

- 生成时间：2026-12-22T14:28:04+08:00
- 输出目录：`D:\Mosaico\token_dial\evidence\firmware\v0.6\quick`
- 运行结果：`ok=true`
- 模式：device=True host=False analyze=False quick=True skip_live_expiry=False
- 分析图像数：7

## 设备（v0.6）

- 状态：`completed`
- 设备：`4553502d49524953010030eda0f4609e` app_version=0.6.0 firmware_mode=normal boot_id=6718848519544632136
- 固件 SHA-256：`1a35296ecd70d913f0923ba92a93cf4c564c801007c96527511ebdda2cbd33af`
- Gateway 清理：started_by_us=True clean=True
- 截图：7，手势：35，raw pointer 长按：4，探测：78
- source markers v0.6：app_game_runtime.c:av_live_init, app_game_runtime.c:av_live_get_view, app_game_runtime.c:av_hw_init, app_game_runtime.c:ui.live, app_game_runtime.c:AV_UI_ABOUT, app_game_runtime.c:av_about_draw, av_ui_state.h:bool live, av_ui_state.h:AV_UI_ABOUT, av_live.h, av_hw.h, av_about_view.h, CMakeLists.txt:av_live.c, CMakeLists.txt:av_hw.c, CMakeLists.txt:av_about_view.c
- push_device 可用：True path=`D:\Mosaico\token_dial\bridge\av_bridge\push_device.py`

- about_en：file=`about.png` screen_probe=True checks={'topbar_accent': True, 'topbar_known': True, 'nonblack_ratio_range': True, 'title_ink_range': True, 'title_bbox': True, 'content_green_accent': True, 'two_card_clusters': True, 'selected_row_0': True, 'no_dial_ring': True, 'not_detail_tabstrip': True, 'version_tag_box': True, 'language_matches': True, 'topbar_demo': True} lang=en swipe_left_ignored=True swipe_right_ignored=True tap_back_sel=3 long_press_back_sel=3 errors=[]
- about_zh：file=`about_zh.png` checks={'topbar_accent': True, 'topbar_known': True, 'nonblack_ratio_range': True, 'title_ink_range': True, 'title_bbox': True, 'content_green_accent': True, 'two_card_clusters': True, 'selected_row_0': True, 'no_dial_ring': True, 'not_detail_tabstrip': True, 'version_tag_box': True, 'language_matches': True, 'topbar_demo': True} lang=zh pre_lang=en after_lang=zh errors=[]

### LIVE 模式验收

- push initial：ok=True rc=0 method=once elapsed=2.16s
- live_codex.png：topbar=live checks={'screen_main': True, 'topbar_live': True, 'topbar_not_cyan': True, 'phase_pace': True, 'dial_ring': True, 'ring_sweep_52pct': True, 'provider_codex': True, 'differs_from_demo_normal': True, 'differs_from_demo_pace_provider': True, 'differs_from_demo_pace_week': True, 'differs_from_demo_pace_content': True, 'provider_shorter_than_claude_code': True} errors=[]
  - metrics：ring={'ok': True, 'sweep_degrees': 161, 'sweep_pct': 53.7, 'max_coord': 160, 'gaps': 0} provider={'ok': True, 'ink': 212, 'bw': 105, 'bh': 12, 'x0': 188, 'x1': 292, 'y0': 109, 'y1': 120} yellow=1515 green_content=267
- heartbeat：ok=True method=repeat live_heartbeat.png topbar=live checks={'screen_main': True, 'topbar_live': True, 'phase_pace': True, 'ring_sweep_52pct': True, 'provider_codex': True, 'still_same_live_view': True} errors=[]
- expiry：restored_demo=True wait=15.72s topbar=demo checks={'screen_main': True, 'topbar_demo_cyan': True, 'phase_normal_demo': True, 'ring_sweep_64pct': True, 'provider_claude_code': True, 'differs_from_live_codex': True, 'matches_demo_normal_baseline': True} errors=[]
- live errors：[]

- final：file=final_main_en.png checks={'screen': True, 'phase_normal': True, 'language_en': True, 'active': True, 'topbar_demo': True, 'large_type_false': True, 'not_low_battery': True, 'battery_usb': True, 'hub_row_0': True} saved_checks={'screen_main': True, 'phase_normal': True, 'language_en': True, 'active': True, 'topbar_demo': True, 'large_type_false': True, 'battery_indicator_absent': True, 'not_low_battery': True, 'safety_zone': True}
  - detected：screen=main kind=main phase=normal green=1533 topbar=demo live=False lang=en (hint+main_label) large=hint_kind=text battery_ink=0 hub_row=0

### 步骤

| 步骤 | 必选 | 状态 | 耗时(s) | 手势数 | 长按数 | 截图 | 错误 |
| --- | --- | --- | ---: | ---: | ---: | --- | --- |
| `start_align_main` | True | pass | 3.14 | 0 | 0 | — |  |
| `align_language_en` | True | pass | 1.51 | 0 | 0 | — |  |
| `align_phase_normal` | True | pass | 28.31 | 7 | 0 | — |  |
| `main_baseline` | True | pass | 3.14 | 0 | 0 | `main_normal_en.png` |  |
| `about_en` | True | pass | 61.81 | 12 | 1 | `about.png` |  |
| `about_zh` | False | pass | 44.58 | 7 | 1 | `about_zh.png` |  |
| `restore_language_en_final` | True | pass | 30.11 | 5 | 2 | — |  |
| `live_codex` | True | pass | 34.33 | 0 | 0 | `live_codex.png`, `live_heartbeat.png` |  |
| `live_expiry` | True | pass | 17.5 | 0 | 0 | `live_expired_demo.png` |  |
| `final_main_capture` | True | pass | 22.11 | 4 | 0 | `final_main_en.png` |  |

### 设备失败 / 警告

- 失败：无。
- 警告：无。

### 视觉安全区（[24,456]×[20,460]，像素阈值>40）

- 全部设备截图安全区通过。

## 设备截图

| 文件 | 尺寸 | 非黑% | 颜色数 | 屏幕/语言/phase | 顶栏 | safety | SHA-256 |
| --- | --- | ---: | ---: | --- | --- | --- | --- |
| `about.png` | 480×480 | 58.57 | 289 | about/en/ | demo | ok | `5d8fc4fb0600` |
| `about_zh.png` | 480×480 | 58.55 | 284 | about/zh/ | demo | ok | `fe7243dfd354` |
| `final_main_en.png` | 480×480 | 13.85 | 502 | main/en/normal | demo | ok | `9d15f5b9d91b` |
| `live_codex.png` | 480×480 | 13.66 | 489 | main/en/pace | live | ok | `683867af2856` |
| `live_expired_demo.png` | 480×480 | 13.82 | 508 | main/en/normal | demo | ok | `90044cd5394c` |
| `live_heartbeat.png` | 480×480 | 13.61 | 481 | main/en/pace | live | ok | `ba951b325f03` |
| `main_normal_en.png` | 480×480 | 13.82 | 509 | main/en/normal | demo | ok | `133de024e51a` |

## Host 仿真帧

- 无。

## 分析警告

- 无。
