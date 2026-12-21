# Token Dial v0.3 QA 图像分析摘要

- 生成时间：2026-12-22T00:04:42+08:00
- 输出目录：`D:\Mosaico\token_dial\evidence\firmware\v0.3\baseline`
- 参考旧基线：`D:\Mosaico\token_dial\evidence\firmware\device\device-current-review.png`
- 分析图像数：28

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
| `device_claude_crit95.png` | 480×480 | 11.17 | 9 | 140.43 | 0.00 | 100.00 | 6.81 | `f14e617e8d88` |
| `device_claude_normal.png` | 480×480 | 11.52 | 9 | 178.42 | 0.00 | 99.97 | 0.00 | `19f5d17ed40d` |
| `device_claude_offline.png` | 480×480 | 12.10 | 10 | 112.18 | 0.00 | 99.81 | 9.53 | `3c3ddf67905a` |
| `device_claude_over.png` | 480×480 | 9.00 | 9 | 124.90 | 0.00 | 100.00 | 9.22 | `15c74b222fb6` |
| `device_claude_pace.png` | 480×480 | 11.94 | 10 | 169.99 | 0.00 | 99.89 | 2.57 | `2062121ba08f` |
| `device_claude_stale.png` | 480×480 | 12.03 | 10 | 112.30 | 0.00 | 99.81 | 9.36 | `824336716579` |
| `device_claude_warn80.png` | 480×480 | 11.84 | 9 | 162.95 | 0.00 | 99.83 | 5.75 | `a7cb4b4548d6` |
| `device_codex_crit95.png` | 480×480 | 10.90 | 9 | 142.26 | 0.00 | 100.00 | 8.51 | `876f84f0818a` |
| `device_codex_normal.png` | 480×480 | 11.43 | 9 | 187.01 | 0.00 | 99.94 | 3.02 | `01cb8d431c35` |
| `device_codex_offline.png` | 480×480 | 12.00 | 10 | 112.04 | 0.00 | 99.81 | 10.46 | `933f662f9d51` |
| `device_codex_over.png` | 480×480 | 8.88 | 9 | 125.22 | 0.00 | 100.00 | 10.73 | `b5da430348eb` |
| `device_codex_pace.png` | 480×480 | 11.94 | 10 | 176.02 | 0.00 | 99.92 | 3.55 | `fe8c733a788c` |
| `device_codex_stale.png` | 480×480 | 11.93 | 10 | 112.17 | 0.00 | 99.81 | 10.31 | `dd4df49fbbd1` |
| `device_codex_warn80.png` | 480×480 | 11.47 | 9 | 164.02 | 0.00 | 99.84 | 8.46 | `3acd095f5b93` |
| `device_opencode_crit95.png` | 480×480 | 10.93 | 9 | 141.82 | 0.00 | 100.00 | 7.95 | `2838e63c27d4` |
| `device_opencode_normal.png` | 480×480 | 11.71 | 9 | 181.08 | 0.00 | 99.97 | 2.50 | `54438a530c0c` |
| `device_opencode_offline.png` | 480×480 | 12.30 | 10 | 112.72 | 0.00 | 99.81 | 10.59 | `93b3d7385299` |
| `device_opencode_over.png` | 480×480 | 8.99 | 9 | 126.01 | 0.00 | 100.00 | 10.52 | `58d56478dd1a` |
| `device_opencode_pace.png` | 480×480 | 11.68 | 10 | 170.41 | 0.00 | 99.84 | 4.79 | `20c73cd10d95` |
| `device_opencode_stale.png` | 480×480 | 12.23 | 10 | 112.84 | 0.00 | 99.81 | 10.48 | `35a16d9b5326` |
| `device_opencode_warn80.png` | 480×480 | 11.47 | 9 | 163.03 | 0.00 | 99.80 | 8.39 | `650bbda90ced` |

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
