# Token Dial v0.5 · A4 Render Performance 报告

日期：2026-12-22
范围：只修改 `components/app_game_runtime/av_font.c`、`av_draw.c`；未改 `av_font.h` / `av_draw.h` / `av_font_internal.h` / 数据表 / 其他屏幕文件；未运行共享 build/sim，未触碰设备，未 commit。

## 1. 结论

- **像素等价**：24 个代表性帧（主屏 EN/ZH/大字、NORMAL/WARN80/CRIT95/OVER/STALE/低电/UNPAIRED/CODEX、DETAIL 3 tab、HUB 3 行、子页 DISPLAY/SOUND/SYSTEM、AOD/DIM/SLEEP）在优化前后 **24/24 RGB565 hash 完全一致、DrawPixel 调用数 24/24 完全一致、原始帧缓冲逐字节完全一致**。
- **既有测试**：v0.3 `av_draw` 自检 ALL PASS（8/8 测试版逐字节一致）；v0.4 `av_draw` FX 自检 ALL PASS（3/3 raw plate 逐字节一致）；v0.3 `av_font` 测试 ALL PASS（17/17 hash case 一致）。
- **编译**：`av_font.c`、`av_draw.c` 用 host `zig cc -std=c11 -Wall -Wextra -Werror -O2` 单独编译零警告。
- **性能**（同组冻结 v0.4 屏幕源 + 真实 Raylib Lite Engine host 渲染器，min-of-3）：
  - 主屏 EN 默认帧：**0.4573 ms → 0.3095 ms（1.48x）**；参考 v0.4 `host-sim-v0.4.log` 的 `host_render_ms = 0.6578 ms`（不同测量环境，未运行共享 sim）。
  - 最重帧 DETAIL LEDGER：**1.3058 ms → 0.6927 ms（1.89x）**；HUB/子页 1.27–1.08 ms → 0.67–0.55 ms（约 1.9x）。
  - 全部 24 帧优化后均 **< 0.70 ms**（本 host harness；目标 ≤ 1 ms 有充足余量）。
  - 微基准热点：`av_draw_line_aa` 8.35x、`av_draw_round_rect_stroke` 4.80x、`av_draw_round_rect_fill` 2.39x、`av_draw_round_rect_gradient_v` 2.15–2.35x、`av_draw_ring_arc` 1.95–2.09x、`av_draw_rect_aa` 1.84x、`av_draw_ring_hatch/dashed` 1.33–1.36x、`av_text_draw` 1.07–1.37x。所有 `DrawPixel` 调用数不变。

完整数据：`perf.json`；harness 源码：`harness/`。

## 2. 优化点与原因

### 2.1 `av_font.c`

- **字形包围盒提前剔除 + 全屏内快速路径**：完全在屏内时去掉逐像素 `x/y` 边界检查；部分出屏保留原逐像素裁剪分支（`draw_glyph_clipped`），far-offscreen 直接返回不解码。
- **PackBits 流保持逐像素顺序**：全零/舍入为 0 的重复 run 直接按行宽算术推进 `col/row/x/y`；opaque（`color.a==255`）时 alpha 精确等于 coverage（`(255*c+127)/255 == c`），把乘除/截断提到循环外。
- **ASCII 快路径**：文本解码对可打印 ASCII 直接取码点；符号 switch 与 CJK 二分查找拆分，CJK 表查找只在非 ASCII 时进入。
- **`centered/right` 复用 `find_size` 与 measure 结果**，减少重复查表；`av_text_measure` 与 `av_text_draw` 共享内部 helper。
- 无堆分配、无静态可变缓存；多实例/线程安全语义不变。

### 2.2 `av_draw.c`

- **`av_plot_coverage` 全覆盖快路径**：coverage ≥ 1 时原逻辑 clamp 后 alpha 必等于 `color.a`，直接 `DrawPixel(x,y,color)`；`color.a==0` 保护保留。
- **圆角矩形 SDF 等价改写**：`av_round_box_d(qx,qy,r)` 仅在 `qx>0 && qy>0` 的角区做 `sqrtf(qx²+qy²)-r`，其余区域用 `max(qx,qy)-r`；与原 `ox/oy/m/sqrtf` 序列逐位等价（已穷举验证相关范围 `sqrtf(x*x)==x`），避免大面积 sqrt。
- **圆角填充/渐变/描边**：
  - `round_rect_fill` / `gradient_v` 按行区分：`qy<=0` 且 `r>0.51` 时中间 x 区为保守全覆盖带（1 px 安全余量，`av_fast_span` 直接 `DrawPixel` 紧循环），两侧仍走原精确 SDF；`qy>0` 时 `qx<=0` 的 `d=qy-r` 为常量，alpha 每行只算一次并紧循环绘制，角区保留 `sqrtf` 与精确 `av_plot_rgba`。`full_alpha==0` 整行跳过（原逻辑 alpha<1 不绘制）。
  - `round_rect_stroke` 先算外框 SDF；内框深内部（`d_in <= -0.5`，含 1 px 保守安全区）整段跳过，不再对整张卡片面积做两次 SDF；内框坐标表达式与原 `av_sd_round_box` 保持相同运算顺序。
  - 渐变边缘/部分覆盖仍用原 `av_plot_rgba(base_alpha, coverage)` 的浮点公式，未改舍入。
- **圆环/虚线环/斜线环**：`av_annulus_spans` 按行用 2 次 `sqrtf` 求保守水平跨度，跳过圆外与内孔（2 px 安全余量），循环内仍保留原逐像素 `r2` 检查；`ring_arc` 在全覆盖带（`half>0.51`，0.01 px 安全余量）直接 `DrawPixel`；`ring_dashed` 在 gap 中用严格下界（`sin(x) >= x - x³/6`、0.975 系数、0.02 px 半径余量）证明候选距离超出 AA reach 后跳过 `sinf`，否则走原公式。
- **圆/线/矩形**：
  - `av_draw_disc`：内部保守全覆盖（`r-0.51`）直接 `DrawPixel`，仅边缘算 `sqrtf`。
  - `av_draw_line_aa`：零长度直接委托 `av_draw_disc`（像素/calls 等价，测试已验证）；按行用保守无限直线带求 x 跨度（2 px 余量），循环内仍保留原投影/端点距离公式；粗线内部全覆盖快路径。
  - `av_draw_rect_aa`：行级提前算 `iy`；内部 `ix>=0.5 && iy>=0.5` 直接 `DrawPixel`，边缘保留原 SDF。
  - `av_draw_circle_glow`：行级 `dy²>=halo²` 跳过；实心核心内直接 `DrawPixel`（0.001 px 余量），halo 原二次衰减公式不变。
- 所有快路径只做保守提前判定/跳过，边界像素仍走原始精确表达式；未绕过 `DrawPixel` 的 alpha 混合/裁剪/row_mask；无堆分配、无全局可变状态、无线程/多实例共享状态。

## 3. 微基准对比（host，`clock` 等价 QPC，min-of-5，ms/call）

DrawPixel stub 使用与引擎 host 渲染器相同的 RGB565 混合算术并计数。优化前后 `DrawPixel` 调用数 19/19 完全一致。

| case | 优化前 ms | 优化后 ms | 加速 | DrawPixel 调用 |
| --- | ---: | ---: | ---: | ---: |
| `av_text_draw_bold112_64` | 0.0198 | 0.0144 | 1.37x | 4696 |
| `av_text_draw_bold36_OVER` | 0.0086 | 0.0080 | 1.07x | 1039 |
| `av_text_draw_cjk36_eta` | 0.0091 | 0.0080 | 1.14x | 1097 |
| `av_text_draw_centered_cjk14_hint` | 0.0092 | 0.0082 | 1.12x | 994 |
| `av_text_draw_mono16_topbar` | 0.0083 | 0.0077 | 1.07x | 757 |
| `av_text_measure_cjk14_hint` | 0.0055 | 0.0054 | 1.00x | 0 |
| `av_draw_ring_arc_300_full` | 0.1279 | 0.0656 | 1.95x | 13212 |
| `av_draw_ring_arc_192_partial` | 0.1015 | 0.0485 | 2.09x | 8540 |
| `av_draw_ring_dashed_300` | 0.2666 | 0.1965 | 1.36x | 3874 |
| `av_draw_ring_hatch_300` | 0.2940 | 0.2211 | 1.33x | 6973 |
| `av_draw_round_rect_gradient_v_400x80_opaque` | 0.1447 | 0.0616 | 2.35x | 31824 |
| `av_draw_round_rect_gradient_v_208x140_alpha` | 0.1992 | 0.0926 | 2.15x | 28942 |
| `av_draw_circle_glow_R8_H24_a120` | 0.0183 | 0.0181 | 1.01x | 1649 |
| `av_draw_circle_glow_R20_H60_a255` | 0.0838 | 0.0835 | 1.00x | 10660 |
| `av_draw_round_rect_fill_400x80` | 0.1424 | 0.0596 | 2.39x | 31824 |
| `av_draw_round_rect_stroke_400x80` | 0.1095 | 0.0228 | 4.80x | 1896 |
| `av_draw_disc_R100` | 0.1195 | 0.0825 | 1.45x | 31700 |
| `av_draw_line_aa_diag` | 0.2044 | 0.0245 | 8.35x | 2736 |
| `av_draw_rect_aa_440x200` | 0.3819 | 0.2077 | 1.84x | 88000 |

（与 `evidence/polish-v0.4/fx/fx-report.md` 的旧 FX harness 结果一致方向：gradient 400×80 0.206→0.120 ms，alpha card 0.250→0.150 ms。）

## 4. 整帧对比（真实 host 渲染器，min-of-3，ms/帧）

方法：冻结 v0.4 屏幕源副本（`av_main_screen.c` / `av_detail_screen.c` / `av_hub_screen.c` / `av_power_view.c` / runtime / app_game / 数据表，hash 见 `perf.json`），分别链接优化前 `av_font.c`+`av_draw.c` 与优化后版本；使用真实 Raylib Lite Engine host 源（RGB565、相同 `BeginDrawing/ClearBackground/EndDrawing` 流程），每个场景渲染 24 个代表性状态并计算 FNV-1a 64 hash。

| 场景 | 优化前 ms | 优化后 ms | 加速 | DrawPixel 调用 | hash 一致 |
| --- | ---: | ---: | ---: | ---: | :---: |
| main_normal_en | 0.4573 | 0.3095 | 1.48x | 43562 | ✅ |
| main_normal_zh | 0.4705 | 0.3190 | 1.48x | 44398 | ✅ |
| main_large_en | 0.4776 | 0.3257 | 1.47x | 45936 | ✅ |
| main_warn80_en | 0.4333 | 0.3233 | 1.34x | 40496 | ✅ |
| main_crit95_en | 0.3554 | 0.2626 | 1.35x | 35139 | ✅ |
| main_over_en | 0.8218 | 0.5785 | 1.42x | 52896 | ✅ |
| main_stale_en | 0.6695 | 0.4850 | 1.38x | 38228 | ✅ |
| main_lowbatt_en | 0.5131 | 0.3506 | 1.46x | 50152 | ✅ |
| main_unpaired_en | 0.5613 | 0.4177 | 1.34x | 29801 | ✅ |
| main_codex_en | 0.4861 | 0.3309 | 1.47x | 45389 | ✅ |
| detail_pulse_en | 0.9980 | 0.5206 | 1.92x | 106248 | ✅ |
| detail_ledger_en | 1.3058 | 0.6927 | 1.89x | 144504 | ✅ |
| detail_log_zh | 0.5249 | 0.3523 | 1.49x | 59380 | ✅ |
| detail_pulse_zh | 0.9732 | 0.5335 | 1.82x | 106397 | ✅ |
| hub_row0_en | 1.2728 | 0.6706 | 1.90x | 140894 | ✅ |
| hub_row3_zh | 1.2729 | 0.6714 | 1.90x | 139852 | ✅ |
| hub_row5_en | 1.2689 | 0.6727 | 1.89x | 140904 | ✅ |
| subpage_display_en | 1.0675 | 0.5583 | 1.91x | 118800 | ✅ |
| subpage_sound_en | 1.0699 | 0.5520 | 1.94x | 118320 | ✅ |
| subpage_system_zh | 1.0814 | 0.5669 | 1.91x | 119002 | ✅ |
| aod_normal_en | 0.1128 | 0.0735 | 1.53x | 7524 | ✅ |
| aod_stale_en | 0.2105 | 0.1681 | 1.25x | 6864 | ✅ |
| dim_normal_en | 0.6407 | 0.5040 | 1.27x | 43562 | ✅ |
| sleep_en | 0.0126 | 0.0123 | 1.03x | 0 | ✅ |

- 24/24 hash 一致、24/24 调用数一致、两份 24 帧 raw RGB565 拼接文件逐字节一致。
- 最重优化后帧 `detail_ledger_en` 0.6927 ms（优化前 1.3058 ms）；主屏默认 0.3095 ms。
- `sleep_en` 只有 `ClearBackground`，无 `DrawPixel` 调用，差异为噪声。

## 5. 像素等价与回归证据

| 检查 | 结果 |
| --- | --- |
| 24 帧 host RGB565 hash（含主屏 10 状态、DETAIL 4、HUB 3、子页 3、AOD/DIM/SLEEP 4） | 24/24 一致，raw bytes 完全相同 |
| 帧 `DrawPixel` 调用数 | 24/24 一致 |
| v0.3 `av_draw` harness（`av_draw_test/harness.c`） | ALL CHECKS PASSED；8/8 plate PPM 与基线逐字节一致 |
| v0.4 `av_draw` FX harness（`av_fx_test/harness_fx.c`） | ALL FX CHECKS PASSED；3/3 raw PPM 逐字节一致；无 oob、无 alpha=0 调用 |
| v0.3 `av_font` test（`font_test/test_font.c`） | ALL C CHECKS PASSED；17/17 HASHCASE hash/calls 与基线一致 |
| 微基准 DrawPixel 调用数 | 19/19 一致 |
| 编译 | `zig cc -std=c11 -Wall -Wextra -Werror -O2` 对 `av_font.c`/`av_draw.c` 零警告 |

## 6. 文件与风险

- 修改：`agent_vane_ws/projects/token_dial/components/app_game_runtime/av_font.c`（sha256 `192183E3…`）、`av_draw.c`（sha256 `035F6C86…`）。
- 未修改：`av_font.h`、`av_draw.h`、`av_font_internal.h`、所有 `av_font_data_*.c`、屏幕/运行时文件。
- 风险/限制：
  - 整帧对比使用冻结的 v0.4 屏幕源；其他代理正在改屏幕文件，整合后建议主代理按契约重跑共享 host sim 确认 `host_render_ms` 与状态 hash；本优化只影响 `av_font.c`/`av_draw.c`，不改变任何 API、布局或绘制调用次数。
  - 未运行共享 `mosaico.py game sim/build`，未上设备；绝对耗时以整合后的 host/设备测量为准。
  - 快路径依赖浮点确定性（同一编译器/架构下逐位一致）；已通过严格边界余量 + 全帧/测试逐字节对比验证，未使用 fast-math 或近似三角函数替换。
