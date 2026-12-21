# Token Dial v0.3 QA 图像分析摘要

- 生成时间：2026-12-22T00:35:40+08:00
- 输出目录：`D:\Mosaico\token_dial\evidence\firmware\v0.3\final`
- 参考旧基线：`D:\Mosaico\token_dial\evidence\firmware\device\device-current-review.png`
- 分析图像数：32

## 指标说明

- `nonblack%`：任一通道 > 8 的像素占比。
- `colors`：24-bit RGB 唯一颜色数。
- `edge mean`：相邻像素亮度差（水平+垂直）非零边的平均差。
- `smooth<=7%`：非零边中差值 1..7 的占比（抗锯齿边缘会提高该值）。
- `strong>=32%`：非零边中差值 >= 32 的占比（硬边/位图锯齿通常偏高）。
- `old diff%`：与旧 `device-current-review.png` 相比，最大通道差 > 8 的像素占比。

## 设备截图

| 文件 | 尺寸 | 非黑% | 颜色数 | edge mean | smooth≤7% | strong≥32% | old diff% | SHA-256 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `device_claude_crit95.png` | 480×480 | 12.49 | 328 | 64.83 | 8.44 | 60.52 | 14.14 | `bb1cb2708820` |
| `device_claude_normal.png` | 480×480 | 13.17 | 380 | 78.88 | 7.22 | 67.90 | 10.14 | `3d3081b4fb80` |
| `device_claude_offline.png` | 480×480 | 13.24 | 240 | 51.32 | 8.80 | 54.90 | 15.01 | `19baa7768cde` |
| `device_claude_over.png` | 480×480 | 10.27 | 355 | 53.03 | 8.76 | 58.96 | 15.74 | `5e4535b86001` |
| `device_claude_pace.png` | 480×480 | 13.39 | 395 | 75.39 | 7.99 | 65.64 | 11.14 | `eee88312bdd1` |
| `device_claude_stale.png` | 480×480 | 13.19 | 241 | 51.17 | 8.82 | 54.79 | 14.95 | `dcb97c80d2f8` |
| `device_claude_warn80.png` | 480×480 | 13.10 | 376 | 71.61 | 8.38 | 64.46 | 14.55 | `7e8772268119` |
| `device_codex_crit95.png` | 480×480 | 12.35 | 325 | 65.73 | 8.45 | 60.54 | 13.88 | `5482ea959d11` |
| `device_codex_normal.png` | 480×480 | 12.91 | 386 | 82.08 | 7.02 | 69.97 | 11.31 | `fe3fee14185d` |
| `device_codex_offline.png` | 480×480 | 12.94 | 239 | 51.10 | 9.06 | 54.25 | 14.83 | `2387c07d26ab` |
| `device_codex_over.png` | 480×480 | 10.12 | 357 | 52.88 | 8.77 | 58.69 | 15.69 | `74ce957dc3e9` |
| `device_codex_pace.png` | 480×480 | 13.47 | 398 | 78.20 | 7.75 | 67.04 | 10.70 | `68029f47d32e` |
| `device_codex_stale.png` | 480×480 | 12.88 | 240 | 50.95 | 9.08 | 54.15 | 14.77 | `52e24bd7e653` |
| `device_codex_warn80.png` | 480×480 | 12.74 | 383 | 72.16 | 8.43 | 64.00 | 14.59 | `71d7ead0c24a` |
| `device_countdown_t0.png` | 480×480 | 13.19 | 380 | 79.04 | 7.13 | 68.07 | 10.17 | `58bff1e2ab49` |
| `device_countdown_t1.png` | 480×480 | 13.19 | 380 | 78.98 | 7.17 | 68.05 | 10.17 | `6329df1c9cf3` |
| `device_hub.png` | 480×480 | 54.63 | 300 | 62.56 | 4.68 | 64.14 | 56.65 | `69610e32d1f6` |
| `device_opencode_crit95.png` | 480×480 | 12.41 | 324 | 65.88 | 8.42 | 60.72 | 13.93 | `af7ab32f301a` |
| `device_opencode_normal.png` | 480×480 | 13.11 | 378 | 79.84 | 7.18 | 68.15 | 10.32 | `8e8f1cd9462c` |
| `device_opencode_offline.png` | 480×480 | 13.19 | 240 | 51.48 | 8.95 | 54.69 | 15.10 | `79b2c3522e0a` |
| `device_opencode_over.png` | 480×480 | 10.25 | 356 | 53.13 | 8.72 | 58.99 | 15.78 | `11d42678adf9` |
| `device_opencode_pace.png` | 480×480 | 13.39 | 392 | 76.08 | 8.27 | 65.51 | 11.26 | `67c98b4331f2` |
| `device_opencode_stale.png` | 480×480 | 13.14 | 241 | 51.32 | 8.97 | 54.58 | 15.04 | `412f261938c2` |
| `device_opencode_warn80.png` | 480×480 | 12.78 | 380 | 72.16 | 8.34 | 64.07 | 14.55 | `1aa92a09a806` |
| `device_pulse.png` | 480×480 | 35.66 | 393 | 75.51 | 4.77 | 67.63 | 40.19 | `9c0373046973` |

## Host 仿真帧

| 文件 | 尺寸 | 非黑% | 颜色数 | edge mean | smooth≤7% | strong≥32% | old diff% | SHA-256 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `host/host_sim_frame.png` | 480×480 | 13.21 | 380 | 78.49 | 7.53 | 67.73 | 10.25 | `03a9f100b9de` |
| `host/replays/replay_long_press_frame.png` | 480×480 | 35.67 | 395 | 75.22 | 4.94 | 67.51 | 40.23 | `fa6abe1b97c3` |
| `host/replays/replay_swipe_down_frame.png` | 480×480 | 54.63 | 301 | 62.09 | 4.75 | 64.12 | 56.72 | `9a50796fac20` |
| `host/replays/replay_swipe_left_frame.png` | 480×480 | 13.14 | 378 | 79.31 | 7.52 | 67.89 | 10.39 | `204b3c9746be` |
| `host/replays/replay_swipe_right_frame.png` | 480×480 | 12.94 | 386 | 81.53 | 7.35 | 69.69 | 11.38 | `c540b6c645bc` |
| `host/replays/replay_swipe_up_frame.png` | 480×480 | 35.67 | 394 | 75.20 | 4.84 | 67.50 | 40.23 | `011149b75fae` |
| `host/replays/replay_tap_frame.png` | 480×480 | 13.41 | 395 | 74.85 | 8.41 | 65.38 | 11.22 | `6c8a7ad09b60` |

## 警告

- 无。
