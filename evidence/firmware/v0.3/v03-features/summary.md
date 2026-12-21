# Token Dial v0.3 QA 图像分析摘要

- 生成时间：2026-12-22T00:13:36+08:00
- 输出目录：`D:\Mosaico\token_dial\evidence\firmware\v0.3\v03-features`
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
| `device_claude_crit95.png` | 480×480 | 12.47 | 328 | 64.73 | 8.46 | 60.51 | 14.11 | `a5eae151aac9` |
| `device_claude_normal.png` | 480×480 | 13.20 | 380 | 78.91 | 7.23 | 67.98 | 10.18 | `e89464a06232` |
| `device_claude_offline.png` | 480×480 | 13.24 | 240 | 51.32 | 8.80 | 54.90 | 15.01 | `19baa7768cde` |
| `device_claude_over.png` | 480×480 | 10.27 | 355 | 53.03 | 8.76 | 58.96 | 15.74 | `5e4535b86001` |
| `device_claude_pace.png` | 480×480 | 13.39 | 395 | 75.39 | 7.99 | 65.64 | 11.14 | `eee88312bdd1` |
| `device_claude_stale.png` | 480×480 | 13.19 | 241 | 51.17 | 8.82 | 54.79 | 14.95 | `dcb97c80d2f8` |
| `device_claude_warn80.png` | 480×480 | 13.12 | 377 | 71.69 | 8.37 | 64.45 | 14.57 | `e4cc886484c7` |
| `device_codex_crit95.png` | 480×480 | 12.35 | 325 | 65.73 | 8.45 | 60.54 | 13.88 | `5482ea959d11` |
| `device_codex_normal.png` | 480×480 | 12.91 | 386 | 82.08 | 7.02 | 69.97 | 11.31 | `fe3fee14185d` |
| `device_codex_offline.png` | 480×480 | 12.94 | 239 | 51.10 | 9.06 | 54.25 | 14.83 | `2387c07d26ab` |
| `device_codex_over.png` | 480×480 | 10.12 | 357 | 52.88 | 8.77 | 58.69 | 15.69 | `74ce957dc3e9` |
| `device_codex_pace.png` | 480×480 | 13.47 | 398 | 78.20 | 7.75 | 67.04 | 10.70 | `68029f47d32e` |
| `device_codex_stale.png` | 480×480 | 12.88 | 240 | 50.95 | 9.08 | 54.15 | 14.77 | `52e24bd7e653` |
| `device_codex_warn80.png` | 480×480 | 12.74 | 383 | 72.16 | 8.43 | 64.00 | 14.59 | `71d7ead0c24a` |
| `device_opencode_crit95.png` | 480×480 | 12.41 | 324 | 65.88 | 8.42 | 60.72 | 13.93 | `af7ab32f301a` |
| `device_opencode_normal.png` | 480×480 | 13.11 | 378 | 79.84 | 7.18 | 68.15 | 10.32 | `8e8f1cd9462c` |
| `device_opencode_offline.png` | 480×480 | 13.19 | 240 | 51.48 | 8.95 | 54.69 | 15.10 | `79b2c3522e0a` |
| `device_opencode_over.png` | 480×480 | 10.25 | 356 | 53.13 | 8.72 | 58.99 | 15.78 | `11d42678adf9` |
| `device_opencode_pace.png` | 480×480 | 13.39 | 392 | 76.08 | 8.27 | 65.51 | 11.26 | `67c98b4331f2` |
| `device_opencode_stale.png` | 480×480 | 13.14 | 241 | 51.32 | 8.97 | 54.58 | 15.04 | `412f261938c2` |
| `device_opencode_warn80.png` | 480×480 | 12.78 | 380 | 72.16 | 8.34 | 64.07 | 14.55 | `1aa92a09a806` |

## Host 仿真帧

- 无。

## 警告

- 无。
