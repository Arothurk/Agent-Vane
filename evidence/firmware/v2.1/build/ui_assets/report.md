# Token Dial · UI Assets & Accessibility Audit (A10 · v0.5)

- 生成时间：`2026-12-24T13:48:07+08:00`
- 工具：`tools/verify_ui_assets.py` v0.5.0（Python 标准库；无 Pillow 依赖）
- Root：`D:\Mosaico\token_dial`
- Runtime dir：`D:\Mosaico\agent_vane_ws\projects\token_dial\components\app_game_runtime`
- 结论：**PASS_WITH_WARNINGS** · exit code = `0`
- 统计：ERROR **0** · WARN **6** · INFO **0**
- 产物：`report.json`、`report.md`、`contrast.json`（均在本目录）

## 用法、退出码与自检

```powershell
python D:\Mosaico\token_dial\tools\verify_ui_assets.py
python D:\Mosaico\token_dial\tools\verify_ui_assets.py --self-test
python D:\Mosaico\token_dial\tools\verify_ui_assets.py --root D:\Mosaico\agent_vane_ws --json
python -m py_compile D:\Mosaico\token_dial\tools\verify_ui_assets.py
```

- `--root` 默认指向脚本所在 repo（`D:\Mosaico\token_dial`），会自动解析 sibling `agent_vane_ws/projects/token_dial/components/app_game_runtime`；也可显式传 repo/workspace 根。`--out` 可改输出目录，`--json` 把报告 JSON 打到 stdout。
- **退出码**：`0` = 无 ERROR（WARN/INFO 不影响）；`1` = 存在 ERROR；`2` = 命令行用法错误。
- **ERROR 范围**（契约项）：① CJK/非 ASCII 白名单表外字符；② AV_FACE_CJK 字库缺字（表外/缺失/空字形/缺字号）；③ 正文/辅助/状态文本对对比度 < 4.5:1。
- **非致命（WARN/INFO）**：`AV_FACE_CJK` 字号启发式（误报按 WARN）、非文本/装饰/禁用态低对比、硬编码 Color 清单（仅供审阅，永不判错）、安全区/hint 常量、设置行数一致性、缺失可选文件（如 `av_about_view.c`）。
- `--self-test` 用临时目录/内置坏样本验证：转义解码（`\x` UTF-8、`\u`/`\U`、相邻字面量拼接、注释忽略）、合规字符串通过、表外 CJK 失败、坏字库缺失检测、对比度公式（黑/白 21:1、灰/黑及已知 token 比值）、字号/安全区/设置一致性启发式；不触碰固件/设备/共享 build。

## 0. 扫描清单与缺失文件

- 扫描 `components/app_game_runtime/*.c` + `*.h` 共 **39** 个文件（含生成字库表）。

| 文件 | 字节 | 生成文件 |
| --- | ---: | --- |
| `components/app_game_runtime/app_game_runtime.c` | 51783 | no |
| `components/app_game_runtime/av_about_view.c` | 22953 | no |
| `components/app_game_runtime/av_about_view.h` | 428 | no |
| `components/app_game_runtime/av_agent.c` | 23131 | no |
| `components/app_game_runtime/av_agent.h` | 8083 | no |
| `components/app_game_runtime/av_agent_screen.c` | 23024 | no |
| `components/app_game_runtime/av_agent_screen.h` | 1509 | no |
| `components/app_game_runtime/av_detail_screen.c` | 86543 | no |
| `components/app_game_runtime/av_detail_screen.h` | 1356 | no |
| `components/app_game_runtime/av_draw.c` | 52374 | no |
| `components/app_game_runtime/av_draw.h` | 4283 | no |
| `components/app_game_runtime/av_font.c` | 15224 | no |
| `components/app_game_runtime/av_font.h` | 1361 | no |
| `components/app_game_runtime/av_font_data_cjk.c` | 6119602 | yes |
| `components/app_game_runtime/av_font_data_display.c` | 1432452 | yes |
| `components/app_game_runtime/av_font_data_display_bold.c` | 2595256 | yes |
| `components/app_game_runtime/av_font_data_mono.c` | 318988 | yes |
| `components/app_game_runtime/av_font_internal.h` | 2981 | no |
| `components/app_game_runtime/av_hub_screen.c` | 53024 | no |
| `components/app_game_runtime/av_hub_screen.h` | 1948 | no |
| `components/app_game_runtime/av_hw.c` | 2036 | no |
| `components/app_game_runtime/av_hw.h` | 789 | no |
| `components/app_game_runtime/av_live.c` | 26452 | no |
| `components/app_game_runtime/av_live.h` | 4944 | no |
| `components/app_game_runtime/av_main_screen.c` | 86274 | no |
| `components/app_game_runtime/av_main_screen.h` | 1397 | no |
| `components/app_game_runtime/av_power_view.c` | 15558 | no |
| `components/app_game_runtime/av_power_view.h` | 525 | no |
| `components/app_game_runtime/av_prefs.c` | 17541 | no |
| `components/app_game_runtime/av_prefs.h` | 951 | no |
| `components/app_game_runtime/av_remote.c` | 15993 | no |
| `components/app_game_runtime/av_remote.h` | 3868 | no |
| `components/app_game_runtime/av_secondary.c` | 26693 | no |
| `components/app_game_runtime/av_secondary.h` | 386 | no |
| `components/app_game_runtime/av_theme.h` | 2386 | no |
| `components/app_game_runtime/av_ui_state.c` | 17238 | no |
| `components/app_game_runtime/av_ui_state.h` | 4551 | no |
| `components/app_game_runtime/av_voice.c` | 50069 | no |
| `components/app_game_runtime/av_voice.h` | 5582 | no |

显式检查文件：`av_ui_state.c`=present/scanned；`av_about_view.c`=present/scanned。

缺失/跳过文件（已记录，不阻断）：
- 无。

## 1. CJK / 非 ASCII 白名单与 AV_FACE_CJK 字号

- 白名单来源 `components/app_game_runtime/av_ui_cjk_strings.txt`：非 ASCII 唯一字符 **216** 个；固定符号 `·–—→←≈●•`（U+00B7, U+2013, U+2014, U+2192, U+2190, U+2248, U+25CF, U+2022）；白名单有效合计 223。
- 扫描字面量 **641** 个（其中含非 ASCII 的字面量 122 个）；源码实际使用非 ASCII 唯一字符 166 个。
- 表外字符违规：**0**
- 未发现表外非 ASCII 字符。

### AV_FACE_CJK 字号检查（启发式，违规仅 WARN）

- 允许烘焙字号：`[12, 13, 14, 16, 18, 20, 22, 24, 26, 28, 32, 36]`；检测到调用点 **88** 个，数字字面量已校验 36 个，变量/符号解析 45 个，无法静态解析 7 个（已列入 `report.json`，不计 WARN）。
- 字号警告：**1**

| 文件:行 | 调用 | 字号 | 说明 |
| --- | --- | --- | --- |
| `components/app_game_runtime/av_main_screen.c:948` | `av_text_measure` | `[10]` | components/app_game_runtime/av_main_screen.c:948: av_text_measure(AV_FACE_CJK, cjk_px) resolves to non-baked CJK size(s) [10] (allowed: [12, 13, 14, 16, 18, 20, 22, 24, 26, 28, 32, 36]) |

CJK 字号 ladder 数组：`components/app_game_runtime/av_hub_screen.c:198` kSizeLabelCjk4=[24, 22, 20, 18, 16, 14, 13, 12] -> OK；`components/app_game_runtime/av_hub_screen.c:199` kSizeLabelCjk5=[22, 20, 18, 16] -> OK；`components/app_game_runtime/av_hub_screen.c:200` kSizeLabelCjk6=[20, 18, 16] -> OK；`components/app_game_runtime/av_hub_screen.c:204` kSizeValueCjk4=[20, 18, 16, 14] -> OK；`components/app_game_runtime/av_hub_screen.c:205` kSizeValueCjk5=[18, 16, 14] -> OK；`components/app_game_runtime/av_hub_screen.c:206` kSizeValueCjk6=[16, 14, 13, 12] -> OK；`components/app_game_runtime/av_hub_screen.c:212` kSizeTitleCjk=[28, 26, 24, 22, 20, 18] -> OK；`components/app_game_runtime/av_hub_screen.c:214` kSizeSummaryCjk=[14, 13, 12] -> OK；`components/app_game_runtime/av_hub_screen.c:216` kSizeTileTitleCjk=[22, 20, 18, 16] -> OK

## 2. AV_FACE_CJK 字库覆盖

- 字库文件 `components/app_game_runtime/av_font_data_cjk.c`；来源 `components/app_game_runtime/av_ui_cjk_strings.txt`；必需字符 = ASCII **95** + 固定符号 **8** + 字符串表非 ASCII **216** → 去重总计 **318**。
- 字号表：期望 `[12, 13, 14, 16, 18, 20, 22, 24, 26, 28, 32, 36]`；解析得到 `[12, 13, 14, 16, 18, 20, 22, 24, 26, 28, 32, 36]`；缺失字号 `[]`。
- 码点索引表：声明 `215` / 解析 `215` / count 符号 `215`；升序=True；唯一=True；与字符串表额外码点一致=True。
- 覆盖：**3816 / 3816** 个 (字符×字号) 条目存在有效字形；缺失 **0**（应为空）。
- 缺失列表为空 ✅。
- 生成报告对照：`D:\Mosaico\token_dial\evidence\polish-v0.4\fonts\cjk-report.json`；font SHA 一致=True；strings SHA 一致=True；演练缺失数=0。

## 3. 对比度审计（WCAG 2.1）

- 主题文件：`components/app_game_runtime/av_theme.h`；公式见 `contrast.json`；阈值：正文 **4.5:1**，大字/非文本图形 **3.0:1**。
- 配对数 **37**；低于阈值 ERROR **0**，WARN **3**；最低文本配对：`AV_COL_DIM_BONE_on_AV_COL_TRACK` = 3.59:1。
- 缺失主题 token：`[]`；无法计算的配对：`0`。

### 低于阈值的配对（区分实际文本 / 装饰 / 禁用态 / 非文本表面）

| 严重度 | 配对 | 比值 | 阈值 | 类别 | 用途与说明 | 修复建议 |
| --- | --- | ---: | ---: | --- | --- | --- |
| **WARN** | `AV_COL_ASH` on `AV_COL_TRACK` | 4.19:1 | 4.5 | aux_text | Secondary/auxiliary labels, hints, axes, unit text；TRACK is a progress-bar/ruler surface, not a text background in current sources; if used as text surface it fails normal-text 4.5:1. | Do not draw ASH text on TRACK (4.19:1 < 4.5:1); darken the track surface, or use AV_COL_BONE (11.72:1 on TRACK). If TRACK is only a bar/ruler fill, no text fix is needed. |
| **WARN** | `AV_COL_DIM_BONE` on `AV_COL_TRACK` | 3.59:1 | 4.5 | dim_text | Dimmed/stale/unselected secondary text and AOD dim digit；TRACK is a non-text bar/ruler surface; dimmed text is not drawn on it. Passes 3.0:1 non-text threshold, fails 4.5:1 text threshold. | TRACK is a bar/ruler surface, not a text surface; DIM_BONE on TRACK is 3.59:1 (passes 3.0:1 non-text threshold, fails 4.5:1 text). Do not place dimmed text on TRACK; use AV_COL_BONE (11.72:1) if text is required. |
| **WARN** | `AV_COL_WEEK_DIM` on `AV_COL_TRACK` | 3.62:1 | 4.5 | dim_text_plus_graphic | Unselected HUB row index (01..06) and '//' separators (small text), plus week/bar graphic fill in stale/over states；TRACK is a non-text bar/ruler surface; fails even the 3.0:1 non-text graphic threshold. | WEEK_DIM on TRACK is 2.32:1, below even the 3.0:1 non-text graphic threshold. Brighten WEEK_DIM for bar fills, or use AV_COL_ASH / AV_COL_BONE and darken TRACK. |

### 补充：源码实际硬编码渐变表面

| 配对/表面 | RGB | 比值 | 阈值 | 结果 | 来源 |
| --- | --- | ---: | ---: | --- | --- |
| `AV_COL_OVER` on actual low-battery pill top gradient | `#200E12` | 5.07:1 | 4.5 | PASS | `components/app_game_runtime/av_main_screen.c:2145` |
| `AV_COL_OVER` on actual low-battery pill bottom gradient | `#0C0809` | 5.45:1 | 4.5 | PASS | `components/app_game_runtime/av_main_screen.c:2146` |

### 完整配对矩阵

| 配对 | 前景/背景 hex | 比值 | 阈值 | 结果 | 非文本≥3.0 | 类别/用途 |
| --- | --- | ---: | ---: | --- | --- | --- |
| `AV_COL_BONE` on `AV_COL_VOID` | `#F0EEE4` / `#000000` | 18.06:1 | 4.5 | PASS | yes | body_text · Primary/body text and large numbers |
| `AV_COL_BONE` on `AV_COL_CARBON` | `#F0EEE4` / `#14171A` | 15.47:1 | 4.5 | PASS | yes | body_text · Primary/body text and large numbers |
| `AV_COL_BONE` on `AV_COL_CARD` | `#F0EEE4` / `#0F1114` | 16.26:1 | 4.5 | PASS | yes | body_text · Primary/body text and large numbers |
| `AV_COL_BONE` on `AV_COL_TRACK` | `#F0EEE4` / `#2A2E35` | 11.72:1 | 4.5 | PASS | yes | body_text · Primary/body text and large numbers |
| `AV_COL_ASH` on `AV_COL_VOID` | `#8A8F98` / `#000000` | 6.46:1 | 4.5 | PASS | yes | aux_text · Secondary/auxiliary labels, hints, axes, unit text |
| `AV_COL_ASH` on `AV_COL_CARBON` | `#8A8F98` / `#14171A` | 5.54:1 | 4.5 | PASS | yes | aux_text · Secondary/auxiliary labels, hints, axes, unit text |
| `AV_COL_ASH` on `AV_COL_CARD` | `#8A8F98` / `#0F1114` | 5.82:1 | 4.5 | PASS | yes | aux_text · Secondary/auxiliary labels, hints, axes, unit text |
| `AV_COL_ASH` on `AV_COL_TRACK` | `#8A8F98` / `#2A2E35` | 4.19:1 | 4.5 | WARN | yes | aux_text · Secondary/auxiliary labels, hints, axes, unit text |
| `AV_COL_DIM_BONE` on `AV_COL_VOID` | `#84837D` / `#000000` | 5.52:1 | 4.5 | PASS | yes | dim_text · Dimmed/stale/unselected secondary text and AOD dim digit |
| `AV_COL_DIM_BONE` on `AV_COL_CARBON` | `#84837D` / `#14171A` | 4.73:1 | 4.5 | PASS | yes | dim_text · Dimmed/stale/unselected secondary text and AOD dim digit |
| `AV_COL_DIM_BONE` on `AV_COL_CARD` | `#84837D` / `#0F1114` | 4.97:1 | 4.5 | PASS | yes | dim_text · Dimmed/stale/unselected secondary text and AOD dim digit |
| `AV_COL_DIM_BONE` on `AV_COL_TRACK` | `#84837D` / `#2A2E35` | 3.59:1 | 4.5 | WARN | yes | dim_text · Dimmed/stale/unselected secondary text and AOD dim digit |
| `AV_COL_WEEK_DIM` on `AV_COL_VOID` | `#7E848E` / `#000000` | 5.58:1 | 4.5 | PASS | yes | dim_text_plus_graphic · Unselected HUB row index (01..06) and '//' separators (small text), plus week/bar graphic fill in stale/over states |
| `AV_COL_WEEK_DIM` on `AV_COL_CARBON` | `#7E848E` / `#14171A` | 4.78:1 | 4.5 | PASS | yes | dim_text_plus_graphic · Unselected HUB row index (01..06) and '//' separators (small text), plus week/bar graphic fill in stale/over states |
| `AV_COL_WEEK_DIM` on `AV_COL_CARD` | `#7E848E` / `#0F1114` | 5.02:1 | 4.5 | PASS | yes | dim_text_plus_graphic · Unselected HUB row index (01..06) and '//' separators (small text), plus week/bar graphic fill in stale/over states |
| `AV_COL_WEEK_DIM` on `AV_COL_TRACK` | `#7E848E` / `#2A2E35` | 3.62:1 | 4.5 | WARN | yes | dim_text_plus_graphic · Unselected HUB row index (01..06) and '//' separators (small text), plus week/bar graphic fill in stale/over states |
| `AV_COL_SIGNAL` on `AV_COL_VOID` | `#C7FF3A` / `#000000` | 17.79:1 | 4.5 | PASS | yes | status_text_or_graphic · Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks) |
| `AV_COL_SIGNAL` on `AV_COL_CARBON` | `#C7FF3A` / `#14171A` | 15.24:1 | 4.5 | PASS | yes | status_text_or_graphic · Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks) |
| `AV_COL_SIGNAL` on `AV_COL_CARD` | `#C7FF3A` / `#0F1114` | 16.02:1 | 4.5 | PASS | yes | status_text_or_graphic · Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks) |
| `AV_COL_CAUTION` on `AV_COL_VOID` | `#FFC400` / `#000000` | 13.15:1 | 4.5 | PASS | yes | status_text_or_graphic · Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks) |
| `AV_COL_CAUTION` on `AV_COL_CARBON` | `#FFC400` / `#14171A` | 11.26:1 | 4.5 | PASS | yes | status_text_or_graphic · Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks) |
| `AV_COL_CAUTION` on `AV_COL_CARD` | `#FFC400` / `#0F1114` | 11.84:1 | 4.5 | PASS | yes | status_text_or_graphic · Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks) |
| `AV_COL_CRITICAL` on `AV_COL_VOID` | `#FF6A00` / `#000000` | 7.31:1 | 4.5 | PASS | yes | status_text_or_graphic · Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks) |
| `AV_COL_CRITICAL` on `AV_COL_CARBON` | `#FF6A00` / `#14171A` | 6.27:1 | 4.5 | PASS | yes | status_text_or_graphic · Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks) |
| `AV_COL_CRITICAL` on `AV_COL_CARD` | `#FF6A00` / `#0F1114` | 6.59:1 | 4.5 | PASS | yes | status_text_or_graphic · Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks) |
| `AV_COL_OVER` on `AV_COL_VOID` | `#FF2E4C` / `#000000` | 5.75:1 | 4.5 | PASS | yes | status_text_or_graphic · Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks) |
| `AV_COL_OVER` on `AV_COL_CARBON` | `#FF2E4C` / `#14171A` | 4.92:1 | 4.5 | PASS | yes | status_text_or_graphic · Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks) |
| `AV_COL_OVER` on `AV_COL_CARD` | `#FF2E4C` / `#0F1114` | 5.17:1 | 4.5 | PASS | yes | status_text_or_graphic · Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks) |
| `AV_COL_SYNC` on `AV_COL_VOID` | `#4DE8FF` / `#000000` | 14.30:1 | 4.5 | PASS | yes | status_text_or_graphic · Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks) |
| `AV_COL_SYNC` on `AV_COL_CARBON` | `#4DE8FF` / `#14171A` | 12.25:1 | 4.5 | PASS | yes | status_text_or_graphic · Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks) |
| `AV_COL_SYNC` on `AV_COL_CARD` | `#4DE8FF` / `#0F1114` | 12.88:1 | 4.5 | PASS | yes | status_text_or_graphic · Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks) |
| `AV_COL_VOID` on `AV_COL_CAUTION` | `#000000` / `#FFC400` | 13.15:1 | 4.5 | PASS | yes | inverse_text_on_fill · Black text on filled status badge / selected tab pill |
| `AV_COL_VOID` on `AV_COL_CRITICAL` | `#000000` / `#FF6A00` | 7.31:1 | 4.5 | PASS | yes | inverse_text_on_fill · Black text on filled status badge / selected tab pill |
| `AV_COL_VOID` on `AV_COL_OVER` | `#000000` / `#FF2E4C` | 5.75:1 | 4.5 | PASS | yes | inverse_text_on_fill · Black text on filled status badge / selected tab pill |
| `AV_COL_VOID` on `AV_COL_SIGNAL` | `#000000` / `#C7FF3A` | 17.79:1 | 4.5 | PASS | yes | inverse_text_on_fill · Black text on filled status badge / selected tab pill |
| `AV_COL_OVER` on `AV_COL_CARBON` | `#FF2E4C` / `#14171A` | 4.92:1 | 4.5 | PASS | yes | low_battery_text · Low-battery pill text (OVER) over dark surfaces |
| `AV_COL_OVER` on `AV_COL_CARD` | `#FF2E4C` / `#0F1114` | 5.17:1 | 4.5 | PASS | yes | low_battery_text · Low-battery pill text (OVER) over dark surfaces |

## 4. 硬编码颜色 / 安全区 / 尺寸 / 设置一致性

### 4.1 硬编码 Color 字面量（清单供审阅；不直接判错）

- 共 **59** 条：`known_special` 1 条（允许特例，如 `av_power_view.c` DIM 黑遮罩），待审阅 `review` **58** 条。

| 文件:行 | 类型 | RGB / hex | alpha | 状态 | 说明 |
| --- | --- | --- | --- | --- | --- |
| `components/app_game_runtime/app_game_runtime.c:1447` | cast_literal | [0, 0, 0] `#000000` | alpha | review | Screen-transfer black fade overlay with dynamic alpha (review; v0.5 transition). |
| `components/app_game_runtime/av_about_view.c:361` | cast_literal | [23, 27, 32] `#171B20` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_about_view.c:362` | cast_literal | [12, 15, 20] `#0C0F14` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_about_view.c:367` | cast_literal | [150, 164, 184] `#96A4B8` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_about_view.c:466` | cast_literal | [25, 29, 34] `#191D22` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_about_view.c:467` | cast_literal | [13, 15, 18] `#0D0F12` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_about_view.c:471` | cast_literal | [60, 66, 76] `#3C424C` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_agent_screen.c:277` | cast_literal | [150, 164, 184] `#96A4B8` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_agent_screen.c:382` | cast_literal | [150, 164, 184] `#96A4B8` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_agent_screen.c:400` | cast_literal | [30, 34, 40] `#1E2228` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_agent_screen.c:401` | cast_literal | [15, 17, 21] `#0F1115` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_agent_screen.c:409` | cast_literal | [150, 164, 184] `#96A4B8` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:207` | cast_literal | [23, 27, 32] `#171B20` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:208` | cast_literal | [12, 15, 20] `#0C0F14` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:209` | cast_literal | [27, 34, 33] `#1B2221` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:210` | cast_literal | [12, 17, 18] `#0C1112` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:211` | cast_literal | [17, 20, 23] `#111417` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:212` | cast_literal | [10, 12, 15] `#0A0C0F` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:213` | cast_literal | [19, 22, 26] `#13161A` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:214` | cast_literal | [11, 13, 16] `#0B0D10` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:215` | cast_literal | [20, 23, 27] `#14171B` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:216` | cast_literal | [12, 15, 18] `#0C0F12` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:217` | cast_literal | [214, 255, 98] `#D6FF62` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:218` | cast_literal | [180, 236, 42] `#B4EC2A` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:219` | cast_literal | [25, 29, 34] `#191D22` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:220` | cast_literal | [13, 15, 18] `#0D0F12` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:221` | cast_literal | [150, 164, 184] `#96A4B8` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:222` | cast_literal | [35, 39, 46] `#23272E` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:223` | cast_literal | [196, 193, 182] `#C4C1B6` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:224` | cast_literal | [60, 66, 76] `#3C424C` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:225` | cast_literal | [38, 92, 104] `#265C68` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:1002` | cast_literal | [255, 255, 255] `#FFFFFF` | 82 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:1151` | cast_literal | [40, 44, 52] `#282C34` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:1152` | cast_literal | [30, 34, 40] `#1E2228` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:1439` | cast_literal | [40, 44, 52] `#282C34` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:1440` | cast_literal | [29, 33, 39] `#1D2127` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:2159` | cast_literal | [29, 33, 39] `#1D2127` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:2175` | cast_literal | [54, 60, 68] `#363C44` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_detail_screen.c:2190` | cast_literal | [122, 100, 32] `#7A6420` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_hub_screen.c:219` | cast_literal | [23, 27, 32] `#171B20` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_hub_screen.c:220` | cast_literal | [12, 15, 20] `#0C0F14` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_hub_screen.c:221` | cast_literal | [28, 34, 39] `#1C2227` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_hub_screen.c:222` | cast_literal | [14, 16, 19] `#0E1013` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_hub_screen.c:223` | cast_literal | [150, 164, 184] `#96A4B8` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_hub_screen.c:224` | cast_literal | [30, 34, 40] `#1E2228` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_main_screen.c:1455` | cast_literal | [47, 52, 60] `#2F343C` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_main_screen.c:1457` | cast_literal | [29, 33, 39] `#1D2127` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_main_screen.c:1727` | cast_literal | [255, 255, 255] `#FFFFFF` | 56 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_main_screen.c:1729` | color_declaration | [27, 31, 37] `#1B1F25` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_main_screen.c:1730` | color_declaration | [11, 13, 16] `#0B0D10` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_main_screen.c:1733` | color_declaration | [150, 164, 184] `#96A4B8` | 104 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_main_screen.c:2077` | color_declaration | [40, 45, 52] `#282D34` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_main_screen.c:2078` | color_declaration | [31, 35, 41] `#1F2329` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_main_screen.c:2145` | color_declaration | [32, 14, 18] `#200E12` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_main_screen.c:2146` | color_declaration | [12, 8, 9] `#0C0809` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_main_screen.c:2240` | color_declaration | [18, 21, 25] `#121519` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_main_screen.c:2241` | color_declaration | [9, 10, 12] `#090A0C` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_main_screen.c:2327` | cast_literal | [29, 33, 40] `#1D2128` | 255 | review | Hardcoded RGB literal; prefer av_theme.h token when applicable. |
| `components/app_game_runtime/av_power_view.c:418` | cast_literal | [0, 0, 0] `#000000` | PW_DIM_OVERLAY_ALPHA | known_special | DIM 35% black overlay (PW_DIM_OVERLAY_ALPHA) — explicit task exception. |

### 4.2 480 / 安全区 / 底部 hint 常量

- 安全区口径：`x∈[24,456]`、`y∈[20,460]`；画布 480×480；hint 目标 `y_top≈442–447`，ink ≤458/460；报告同时给出 `≤444`（严格）与 `≤448`（回退）标记。
- 屏幕常量：`AV_SCREEN_W`=`480` (components/app_game_runtime/av_theme.h:53)；`AV_SCREEN_H`=`480` (components/app_game_runtime/av_theme.h:54)；代码字面量 `480` 出现 3 处。

底部 hint 常量：

| 常量 | 文件:行 | 值 | ≤444 | ≤448 | 442–447 目标 | 状态 | 说明 |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| `AB_HINT_Y` | `components/app_game_runtime/av_about_view.c:125` | 444 | yes | yes | yes | ok | Meets <=444 strict and <=448 limits. |
| `AS_EMPTY_HINT_Y` | `components/app_game_runtime/av_agent_screen.c:125` | 258 | yes | yes | no | ok | Meets <=444 strict and <=448 limits. |
| `AS_HINT_Y` | `components/app_game_runtime/av_agent_screen.c:129` | 444 | yes | yes | yes | ok | Meets <=444 strict and <=448 limits. |
| `HINT_Y` | `components/app_game_runtime/av_secondary.c:37` | 456 | NO | NO | no | warn_gt448 | Exceeds 444/448 limit; bottom hint ink likely crosses y=460 safe zone. Move y_top to 442-447 (e.g. 444). |
| `HS_HINT_Y` | `components/app_game_runtime/av_hub_screen.c:94` | 442 | yes | yes | yes | ok | Meets <=444 strict and <=448 limits. |
| `MS_HINT_Y` | `components/app_game_runtime/av_main_screen.c:102` | 442 | yes | yes | yes | ok | Meets <=444 strict and <=448 limits. |

期望但未找到的 hint 常量：`DT_HINT_Y` (components/app_game_runtime/av_detail_screen.c)

安全区常量抽查：

| 常量 | 文件:行 | 值 | 约束 | 结果 | 说明 |
| --- | --- | ---: | --- | --- | --- |
| `MS_SAFE_SIDE` | `components/app_game_runtime/av_main_screen.c:112` | 24 | ≥ 24 | OK | left/right safe margin |
| `DT_SAFE_X0` | `components/app_game_runtime/av_detail_screen.c:141` | 34 | ≥ 24 | OK | detail left safe x |
| `DT_SAFE_X1` | `components/app_game_runtime/av_detail_screen.c:142` | 446 | ≤ 456 | OK | detail right safe x |
| `DT_TOPBAR_Y` | `components/app_game_runtime/av_detail_screen.c:147` | 44 | ≥ 20 | OK | detail top bar y |
| `HS_TOPBAR_X` | `components/app_game_runtime/av_hub_screen.c:85` | 56 | ≥ 24 | OK | hub top bar left x |
| `HS_TOPBAR_RIGHT` | `components/app_game_runtime/av_hub_screen.c:86` | 440 | ≤ 456 | OK | hub top bar right x |
| `HS_TOPBAR_Y` | `components/app_game_runtime/av_hub_screen.c:87` | 44 | ≥ 20 | OK | hub top bar y |
| `HS_MARGIN` | `components/app_game_runtime/av_hub_screen.c:101` | 28 | ≥ 24 | OK | hub card left x |
| `HS_CARD_RIGHT` | `components/app_game_runtime/av_hub_screen.c:103` | 452 | ≤ 456 | OK | hub card right x |
| `HS_HUB_SUMMARY_RIGHT` | - | - | ≤ 456 | missing | hub summary right x |
| `HS_SUB_RIGHT` | `components/app_game_runtime/av_hub_screen.c:152` | 436 | ≤ 456 | OK | subpage value right x |
| `HS_SUB_REGION_BOTTOM` | `components/app_game_runtime/av_hub_screen.c:148` | 434 | ≤ 460 | OK | subpage region bottom y |
| `HS_HINT_MAX_W` | `components/app_game_runtime/av_hub_screen.c:98` | 432 | ≤ 432 | OK | hint max width (480-2*24) |
| `MS_TOPBAR_Y` | `components/app_game_runtime/av_main_screen.c:105` | 44 | ≥ 20 | OK | main top bar y |
| `TOPBAR_X` | `components/app_game_runtime/av_secondary.c:32` | 34 | ≥ 24 | OK | secondary top bar left x |
| `TOPBAR_RIGHT` | `components/app_game_runtime/av_secondary.c:33` | 446 | ≤ 456 | OK | secondary top bar right x |
| `TOPBAR_Y` | `components/app_game_runtime/av_secondary.c:34` | 40 | ≥ 20 | OK | secondary top bar y |
| `PULSE_MARGIN` | `components/app_game_runtime/av_secondary.c:42` | 34 | ≥ 24 | OK | legacy pulse left margin |
| `HUB_MARGIN` | `components/app_game_runtime/av_secondary.c:66` | 28 | ≥ 24 | OK | legacy hub left margin |
| `AB_TOPBAR_X` | `components/app_game_runtime/av_about_view.c:74` | 56 | ≥ 24 | OK | about top bar left x |
| `AB_TOPBAR_RIGHT` | `components/app_game_runtime/av_about_view.c:75` | 440 | ≤ 456 | OK | about top bar right x |
| `AB_TOPBAR_Y` | `components/app_game_runtime/av_about_view.c:76` | 44 | ≥ 20 | OK | about top bar y |
| `AB_MARGIN` | `components/app_game_runtime/av_about_view.c:80` | 28 | ≥ 24 | OK | about card left x |
| `AB_CARD_RIGHT` | `components/app_game_runtime/av_about_view.c:83` | 452 | ≤ 456 | OK | about card right x |
| `AB_TEXT_X` | `components/app_game_runtime/av_about_view.c:85` | 58 | ≥ 24 | OK | about inner text left x |
| `AB_TEXT_RIGHT` | `components/app_game_runtime/av_about_view.c:86` | 434 | ≤ 456 | OK | about inner text right x |

- 低电 pill 几何：`MS_LOW_BATT_Y=434` + `MS_LOW_BATT_H=24` → bottom=458 (≤460 OK)。

### 4.3 av_ui_state 设置行数 / 枚举一致性

- `av_ui_subpage_t`：AV_SUB_DISPLAY=0, AV_SUB_SOUND=1, AV_SUB_HAPTICS=2, AV_SUB_FOCUS=3, AV_SUB_SYSTEM=4, AV_SUB_PAIR=5；屏幕枚举含 `AV_UI_ABOUT`=yes。

| 子页 | av_ui_setting_count | text 行 | adjust 行 | 期望行数 0..n-1 | 结果 |
| --- | ---: | --- | --- | --- | --- |
| `AV_SUB_DISPLAY` | 6 | `[0, 1, 2, 3, 4, 5]` | `[0, 1, 2, 3, 4, 5]` | 6 | OK |
| `AV_SUB_SOUND` | 4 | `[0, 1, 2, 3]` | `[0, 1, 2, 3]` | 4 | OK |
| `AV_SUB_HAPTICS` | 2 | `[0, 1]` | `[0, 1]` | 2 | OK |
| `AV_SUB_FOCUS` | 3 | `[0, 1, 2]` | `[0, 1, 2]` | 3 | OK |
| `AV_SUB_SYSTEM` | 5 | `[0, 1, 2, 3, 4]` | `[0, 1, 2, 3, 4]` | 5 | OK |
| `AV_SUB_PAIR` | 2 | `[0, 1]` | `[]` | 2 | OK |

- 枚举、setting_count、setting_text 行、setting_adjust 行（PAIR 只读 no-op）与标题数组长度均一致。
- 标题数组字符串计数：`titles_en`=6, `titles_zh`=6

## 5. 发现与修复建议

### ERROR
- 无。

### WARN

| 代码 | 位置 | 说明 | 修复建议 |
| --- | --- | --- | --- |
| `cjk_size_not_baked` | `components/app_game_runtime/av_main_screen.c:948` | components/app_game_runtime/av_main_screen.c:948: av_text_measure(AV_FACE_CJK, cjk_px) resolves to non-baked CJK size(s) [10] (allowed: [12, 13, 14, 16, 18, 20, 22, 24, 26, 28, 32, 36]) | Use only baked AV_FACE_CJK sizes 12,13,14,16,18,20,22,24,26,28,32,36. |
| `contrast_pair_below_threshold` | `components/app_game_runtime/av_theme.h:11` | AV_COL_ASH on AV_COL_TRACK: 4.19:1 below 4.5:1 threshold (aux_text; TRACK is a progress-bar/ruler surface, not a text background in current sources; if used as text surface it fails normal-text 4.5:1.); observed sites: components/app_game_runtime/av_about_view.c:323, components/app_game_runtime/av_about_view.c:331, components/app_game_runtime/av_about_view.c:335, components/app_game_runtime/av_about_view.c:404, components/app_game_runtime/av_about_view.c:418, components/app_game_runtime/av_about_view.c:475, components/app_game_runtime/av_agent_screen.c:340, components/app_game_runtime/av_agent_screen.c:366 | Do not draw ASH text on TRACK (4.19:1 < 4.5:1); darken the track surface, or use AV_COL_BONE (11.72:1 on TRACK). If TRACK is only a bar/ruler fill, no text fix is needed. |
| `contrast_pair_below_threshold` | `components/app_game_runtime/av_theme.h:18` | AV_COL_DIM_BONE on AV_COL_TRACK: 3.59:1 below 4.5:1 threshold (dim_text; TRACK is a non-text bar/ruler surface; dimmed text is not drawn on it. Passes 3.0:1 non-text threshold, fails 4.5:1 text threshold.); observed sites: components/app_game_runtime/av_detail_screen.c:483, components/app_game_runtime/av_detail_screen.c:1609, components/app_game_runtime/av_detail_screen.c:1665, components/app_game_runtime/av_detail_screen.c:1823, components/app_game_runtime/av_detail_screen.c:1855, components/app_game_runtime/av_detail_screen.c:1857, components/app_game_runtime/av_main_screen.c:516, components/app_game_runtime/av_main_screen.c:517 | TRACK is a bar/ruler surface, not a text surface; DIM_BONE on TRACK is 3.59:1 (passes 3.0:1 non-text threshold, fails 4.5:1 text). Do not place dimmed text on TRACK; use AV_COL_BONE (11.72:1) if text is required. |
| `contrast_pair_below_threshold` | `components/app_game_runtime/av_theme.h:19` | AV_COL_WEEK_DIM on AV_COL_TRACK: 3.62:1 below 4.5:1 threshold (dim_text_plus_graphic; TRACK is a non-text bar/ruler surface; fails even the 3.0:1 non-text graphic threshold.); observed sites: components/app_game_runtime/av_main_screen.c:510, components/app_game_runtime/av_main_screen.c:521, components/app_game_runtime/av_secondary.c:254, components/app_game_runtime/av_secondary.c:371, components/app_game_runtime/av_secondary.c:666, components/app_game_runtime/av_secondary.c:704 | WEEK_DIM on TRACK is 2.32:1, below even the 3.0:1 non-text graphic threshold. Brighten WEEK_DIM for bar fills, or use AV_COL_ASH / AV_COL_BONE and darken TRACK. |
| `hardcoded_color_literals_review` | `components/app_game_runtime/app_game_runtime.c, components/app_game_runtime/av_about_view.c, components/app_game_runtime/av_agent_screen.c, components/app_game_runtime/av_detail_screen.c, components/app_game_runtime/av_hub_screen.c, components/app_game_runtime/av_main_screen.c` | 58 hardcoded Color literal(s) outside av_theme.h need review (see report list): components/app_game_runtime/app_game_runtime.c:1447, components/app_game_runtime/av_about_view.c:361, components/app_game_runtime/av_about_view.c:362, components/app_game_runtime/av_about_view.c:367, components/app_game_runtime/av_about_view.c:466, components/app_game_runtime/av_about_view.c:467, components/app_game_runtime/av_about_view.c:471, components/app_game_runtime/av_agent_screen.c:277 ... | Prefer named av_theme.h tokens or document intentional gradient endpoints; not an error. |
| `hint_y_safe_area_exceeded` | `components/app_game_runtime/av_secondary.c:37` | components/app_game_runtime/av_secondary.c:37: HINT_Y=456 exceeds 444/448 limit (le_444=False, le_448=False); target y_top 442-447 and ink <=458/460 | Change HINT_Y from 456 to 442-447 (e.g. 444) and re-check ink bottom <=458/460. |

## 6. 修复建议汇总与复现

| 严重度 | 代码 | 位置 | 建议 |
| --- | --- | --- | --- |
| WARN | `cjk_size_not_baked` | `components/app_game_runtime/av_main_screen.c:948` | Use only baked AV_FACE_CJK sizes 12,13,14,16,18,20,22,24,26,28,32,36. |
| WARN | `contrast_pair_below_threshold` | `components/app_game_runtime/av_theme.h:11` | Do not draw ASH text on TRACK (4.19:1 < 4.5:1); darken the track surface, or use AV_COL_BONE (11.72:1 on TRACK). If TRACK is only a bar/ruler fill, no text fix is needed. |
| WARN | `contrast_pair_below_threshold` | `components/app_game_runtime/av_theme.h:18` | TRACK is a bar/ruler surface, not a text surface; DIM_BONE on TRACK is 3.59:1 (passes 3.0:1 non-text threshold, fails 4.5:1 text). Do not place dimmed text on TRACK; use AV_COL_BONE (11.72:1) if text is required. |
| WARN | `contrast_pair_below_threshold` | `components/app_game_runtime/av_theme.h:19` | WEEK_DIM on TRACK is 2.32:1, below even the 3.0:1 non-text graphic threshold. Brighten WEEK_DIM for bar fills, or use AV_COL_ASH / AV_COL_BONE and darken TRACK. |
| WARN | `hardcoded_color_literals_review` | `components/app_game_runtime/app_game_runtime.c, components/app_game_runtime/av_about_view.c, components/app_game_runtime/av_agent_screen.c, components/app_game_runtime/av_detail_screen.c, components/app_game_runtime/av_hub_screen.c, components/app_game_runtime/av_main_screen.c` | Prefer named av_theme.h tokens or document intentional gradient endpoints; not an error. |
| WARN | `hint_y_safe_area_exceeded` | `components/app_game_runtime/av_secondary.c:37` | Change HINT_Y from 456 to 442-447 (e.g. 444) and re-check ink bottom <=458/460. |

- 本工具不修改固件/文本表/其他工具；发现违规只报告并给出修复建议。
- 复现：`python D:\Mosaico\token_dial\tools\verify_ui_assets.py`（或 `--root ... --out ...`）。
