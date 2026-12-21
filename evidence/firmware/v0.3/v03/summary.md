# Token Dial v0.3 QA 图像分析摘要

- 生成时间：2026-12-22T00:11:36+08:00
- 输出目录：`D:\Mosaico\token_dial\evidence\firmware\v0.3\v03`
- 参考旧基线：`D:\Mosaico\token_dial\evidence\firmware\device\device-current-review.png`
- 分析图像数：21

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
| `device_claude_normal.png` | 480×480 | 13.19 | 380 | 79.00 | 7.18 | 68.03 | 10.17 | `a4fe8089a740` |
| `device_claude_offline.png` | 480×480 | 13.24 | 240 | 51.32 | 8.80 | 54.90 | 15.01 | `19baa7768cde` |
| `device_claude_over.png` | 480×480 | 10.27 | 355 | 53.03 | 8.76 | 58.96 | 15.74 | `5e4535b86001` |
| `device_claude_pace.png` | 480×480 | 13.41 | 395 | 75.48 | 7.97 | 65.63 | 11.16 | `7e874bf4d291` |
| `device_claude_stale.png` | 480×480 | 13.19 | 241 | 51.17 | 8.82 | 54.79 | 14.95 | `dcb97c80d2f8` |
| `device_claude_warn80.png` | 480×480 | 13.10 | 376 | 71.61 | 8.38 | 64.46 | 14.55 | `7e8772268119` |
| `device_codex_crit95.png` | 480×480 | 12.37 | 326 | 65.83 | 8.43 | 60.55 | 13.91 | `6a17b19dbf53` |
| `device_codex_normal.png` | 480×480 | 12.93 | 386 | 82.15 | 7.01 | 69.96 | 11.32 | `fa656e4e1ecb` |
| `device_codex_offline.png` | 480×480 | 12.94 | 239 | 51.10 | 9.06 | 54.25 | 14.83 | `2387c07d26ab` |
| `device_codex_over.png` | 480×480 | 10.14 | 358 | 52.98 | 8.76 | 58.69 | 15.69 | `4c87b2d32a83` |
| `device_codex_pace.png` | 480×480 | 13.48 | 398 | 78.28 | 7.73 | 67.03 | 10.74 | `d70ef7b34d1b` |
| `device_codex_stale.png` | 480×480 | 12.88 | 240 | 50.95 | 9.08 | 54.15 | 14.77 | `52e24bd7e653` |
| `device_codex_warn80.png` | 480×480 | 12.76 | 384 | 72.25 | 8.41 | 64.00 | 14.58 | `e168e2ca01ab` |
| `device_opencode_crit95.png` | 480×480 | 12.43 | 325 | 65.98 | 8.40 | 60.73 | 13.95 | `e6fd362bcb12` |
| `device_opencode_normal.png` | 480×480 | 13.13 | 378 | 79.91 | 7.17 | 68.14 | 10.32 | `6a868374bc7a` |
| `device_opencode_offline.png` | 480×480 | 13.19 | 240 | 51.48 | 8.95 | 54.69 | 15.10 | `79b2c3522e0a` |
| `device_opencode_over.png` | 480×480 | 10.26 | 356 | 53.22 | 8.71 | 58.99 | 15.77 | `26507690c349` |
| `device_opencode_pace.png` | 480×480 | 13.40 | 392 | 76.16 | 8.25 | 65.50 | 11.26 | `a3aa03283bf8` |
| `device_opencode_stale.png` | 480×480 | 13.14 | 241 | 51.32 | 8.97 | 54.58 | 15.04 | `412f261938c2` |
| `device_opencode_warn80.png` | 480×480 | 12.78 | 380 | 72.16 | 8.34 | 64.07 | 14.55 | `1aa92a09a806` |

## Host 仿真帧

- 无。

## 警告

- 无。
