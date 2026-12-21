# Token Dial v0.4 · 设计目标与实机批判（S9 · Design Targets & Critique）

> 日期：2026-12-22 · 角色：S9（Design Targets & Critique）· 方向：**Crisp Instrument → Instrument Grade**
> 只写范围：`token_dial/design/polish-v0.4/**`、`token_dial/docs/polish-v0.4.md`；**未改**固件/工具/证据/其他文档，**未触碰设备**，未 git commit。
> 依据：`POLISH_V0.4.md`、`docs/polish-v0.3.md`、`design/tokens.json`、`design/mockups/` 参考稿、v0.3 实机截图 `evidence/firmware/v0.3/final/`（`device_claude_normal.png`、`device_pulse.png`、`device_hub.png`、`device_claude_over.png` 等）、`components/app_game_runtime/av_theme.h`、`av_ui_state.h/.c`（S1 已落地字符串/值）、`av_ui_cjk_strings.txt`、`av_font_data_cjk.c`/`build_firmware_fonts.py`（S2：Noto Sans SC Medium，wght=500）、`av_draw.h`（S3：`av_draw_round_rect_gradient_v`/`av_draw_circle_glow`）。
> **声明**：本文与目标图是设计基准与离线审核，**不是 v0.4 实机验收**。最终以主代理整合、刷机后 `qa_v04.py` 的设备截图为验收依据。

---

## 0. 交付物清单

| 文件（均在 `design/polish-v0.4/`） | 说明 |
| --- | --- |
| `render_targets_v04.py` | 可重复执行的渲染/审计/指标脚本（Pillow 10.4 + NumPy 2.1；解析覆盖率 SDF 图元 + 垂直渐变 + 顶缘高光 + 柔光；FreeType 1:1 AA；无网络/无外链字体）。只写 `design/polish-v0.4/`。 |
| `target_detail_pulse_480.png` | DETAIL · PULSE（EN）：顶栏 + 标题 + **PULSE/LEDGER/LOG tab bar** + hero/chip/OUT + **5H/WK 两张卡片**（% + 进度条 + 重置时钟） |
| `target_detail_pulse_zh_480.png` | （附加）DETAIL · PULSE 中文：`剩余/预计/分/窗口/周窗口/重置/周一` + ZH hint |
| `target_detail_ledger_480.png` | DETAIL · LEDGER（EN）：DEMO 账本摘要、5H/WK 已用条卡片、OFFICIAL/LOCAL ESTIMATE 说明条（4 个区域） |
| `target_detail_log_480.png` | DETAIL · LOG（EN）：7 天柱图（95% 峰值 caution 斜纹高亮）+ 摘要行 + 隐私面板（锁图标 + 隐私句） |
| `target_hub_480.png` | HUB（EN）：顶栏 + `COMMAND DECK // SETTINGS` + 6 行（选中行渐变/2px 信号描边/左条/轻柔光） |
| `target_subpage_display_480.png` | SUBPAGE · DISPLAY（EN）：4 行设置（Brightness / Large type / Reduce motion / AOD） |
| `target_subpage_system_480.png` | SUBPAGE · SYSTEM（ZH）：`语言/演示电量/电源模式/关于` 4 行（中文模式） |
| `target_main_zh_480.png` | MAIN 中文普通态：`剩余 / 预计 ≈ 23分 / 重置 02:14:08 → 22:40 / 周 41% · 周一 00:00 / 点击状态 · 横滑来源` |
| `target_main_low_battery_480.png` | MAIN 中文低电态：顶栏电池 glyph + `4%`（over 色）+ 底部低电条 `低电量 · 4% · 请插电`（替换 hint） |
| `target_main_large_type_480.png` | （附加）MAIN 中文大字模式：ETA 36 / 章 22+42h / 重置 28 / 周条 Mono18 + 19×16 段 / 隐藏 hint |
| `target_aod_480.png` | AOD（NORMAL 64%）：纯黑、中心 (240,240) R84 8px 300° 细环 + 小 `5H` + `64%` |
| `layout-audit.json` | 11 屏逐文本 ink bbox、字体/字号/颜色/对比度、容器内缩、CJK 字表、无重叠/安全区/环带避让审计 |
| `current-vs-target.json` | v0.3 实机截图 vs v0.4 目标图指标（颜色数、非黑占比、亮度、边缘梯度、平滑边比例等） |
| `docs/polish-v0.4.md` | 本文（批判、规格、手势、可访问性、审核结果、偏差/风险） |

复现：在 `token_dial/` 下运行 `python design/polish-v0.4/render_targets_v04.py`（约数秒；输出确定性 PNG + 两份 JSON）。

---

## 1. 对 v0.3 实机截图的批判（`evidence/firmware/v0.3/final/`）

v0.3 实机已经是**真正的 AA 矢量 UI**（不是早期 9 色点阵图），主屏/ PULSE / HUB 的清晰度、配色、层级都成立；v0.4 的批判集中在**演示完整性（parity）、语言、材质层次、可访问性边界**，而不是推倒重来。

### 1.1 定量证据（同一 `image_metrics` 口径，见 `current-vs-target.json`）

| 图像 | unique_colors | nonblack_ratio | luma_mean | edge_smooth_ratio≤7 | edge_strong_ratio≥32 | off_palette_blend |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.3 实机 `device_claude_normal.png` | 380 | 13.17% | 19.88 | 7.49% | 67.70% | 0.70% |
| v0.3 实机 `device_pulse.png` | 393 | 35.66% | 15.07 | 4.75% | 67.57% | 0.76% |
| v0.3 实机 `device_hub.png` | 300 | 54.63% | 14.58 | 4.61% | 63.91% | 0.82% |
| v0.3 实机 `device_claude_over.png` | 355 | 10.27% | 8.18 | 10.41% | 54.77% | 2.54% |
| v0.4 目标 `main_zh` | 1621 | 13.91% | 20.14 | 19.70% | 59.98% | 1.02% |
| v0.4 目标 `main_low_battery` | 2010 | 15.34% | 20.44 | 19.98% | 58.78% | 1.51% |
| v0.4 目标 `detail_pulse` | 1890 | 43.79% | 23.59 | 41.56% | 39.64% | 0.93% |
| v0.4 目标 `detail_ledger` | 2004 | 56.12% | 24.17 | 36.84% | 41.31% | 1.05% |
| v0.4 目标 `detail_log` | 2566 | 57.55% | 29.06 | 42.41% | 37.07% | 4.22% |
| v0.4 目标 `hub` | 1741 | 59.65% | 21.90 | 49.59% | 33.03% | 1.04% |
| v0.4 目标 `subpage_display` | 1523 | 51.71% | 18.22 | 50.59% | 33.74% | 0.83% |
| v0.4 目标 `subpage_system` | 1579 | 51.39% | 17.37 | 50.57% | 33.46% | 0.73% |
| v0.4 目标 `aod` | 339 | 2.07% | 2.24 | 13.57% | — | — |

读法：
- **清晰度已不是 v0.3 的问题**：实机 300–393 色、off-palette 混合像素 0.7–2.5%，说明 AA 字体/环/胶囊真实生效；不能用早期“9 色/0 混合”的旧结论。
- 目标图颜色数 1.5k–2.6k、平滑边比例 20–51%，主要来自**垂直渐变卡片、顶缘 1px 高光、小面积柔光与中文笔画**；`nonblack_ratio` 上升是卡片填充面积增加（PULSE 35.7→43.8%，HUB 54.6→59.7%），不是“变亮刺眼”（L1 主屏 luma 19.9→20.1，几乎不变）。
- `detail_log` 的 `off_palette_blend` 4.22% 偏高，来自峰值柱的 caution×void 45° 斜纹与条内渐变的混合像素；属预期，不是脏色。
- 指标是**丰富度/平滑度代理**，不是质量评分：它们不能替代 3 秒层级、文案正确性、状态语义与不重叠检查。

### 1.2 逐屏观察（实机截图）

**MAIN（`device_claude_normal.png` / `over` / `warn80` / `stale` / `offline`）**
- 优点：300° 开环 + 刻度 + 信号帽清晰；`64` / `%` / `OUT ≈ 23m` / `CRUISE` / `RESET` / 周条层级成立；WARN/CRIT/OVER 的颜色+斜纹+填充章语义有效（`device_claude_over.png` 满环斜纹+红章一眼可辨）；顶栏 `TOKEN DIAL // 01` + `● DEMO` 完整。
- 不足：
  1. **纯英文**：`LEFT/OUT/RESET/WK`、单位 `m`、WARN/CRIT 副文、提示全部未本地化；固件无 CJK 字面。
  2. **无状态扩展**：没有大字模式、低电条、顶栏电池 glyph；中文/低电/AOD 等演示状态在设备上不可达。
  3. **材质仍平**：弧/帽/章都是纯平涂 + 硬描边，无顶缘高光/轻渐变/柔光；信号帽是无光晕的实心圆（视觉上“贴上去”）。
  4. **安全区/提示**：顶栏左起 x=34（< 56 旧安全区）、底部提示 ink 约 y=460..468（贴底）；周条行 x≈38..444（近边缘）。v0.3 契约把这些记为 caption 例外；v0.4 需统一收进 24/20 安全区。
  5. **符号**：`·`、`≈`、箭头已正常（无 `->`/`~`），这是应保留的资产。

**PULSE（`device_pulse.png`）**
- 优点：`PULSE // CLAUDE CODE` 标题 + CRUISE 章 + `64%` hero + 两张卡（标签、大 %、绿色进度条、重置行）清晰；卡片 1px 描边在实机可辨。
- 不足：
  1. **没有 tab bar，也没有 LEDGER/LOG**：详情屏只有单页 PULSE，ledger/log/7 天日志/隐私句全部缺失（演示 parity 最大缺口）。
  2. 标题 `PULSE // CLAUDE CODE` 与主屏顶栏品牌重复；芯片与 hero/OUT 的纵向关系偏居中对称，仪表感弱于主屏。
  3. 底部提示 `TAP: BACK · LONG PRESS: BACK` **语义重复**（tap 与长按都写 BACK），且未提示左右滑切 provider / 详情标签导航。
  4. 卡片为纯平 `#0F1114` + 1px `track` 边框，无渐变/顶缘高光/`%` 色彩层次；进度条 4px 纯绿。
  5. 无中文（`窗口/周窗口/重置/预计/周一` 均无）；无 stale/offline/over/unpaired 的详情态降级。

**HUB（`device_hub.png`）**
- 优点：一屏 6 行不滚动（行高 48 + 间距 6，x=28..452），选中行绿色描边 + 左条 + 序号高亮，右侧摘要对齐良好；`COMMAND DECK // SETTINGS` 标题层级清楚；整体是 v0.3 完成度最高的一屏。
- 不足：
  1. **子页全部缺失**：6 行点击后没有 DISPLAY/SOUND/HAPTICS/FOCUS/SYSTEM/PAIR 任何一页，也无法调设置（语言/大字/演示电量/电源模式）。
  2. 摘要值是 v0.3 旧文案（`AUTO 60s`、`STD`、`LANG EN`、`UNPAIRED`），与 v0.4 S1 的 `av_ui_hub_summary`（`BRIGHT 60%`、`STANDARD`、`EN`、`WAITING`）不一致。
  3. 提示 `TAP: SELECT · SWIPE UP: BACK` 与 v0.4 交互不符（v0.4：左右滑选行、tap 打开子页、上滑/下滑/长按返回）；且未体现“选中态轻呼吸/柔光”。
  4. 行卡是平 carbon + 1px track，选中只靠描边/竖条；未利用渐变、顶缘高光、弱柔光（reduce_motion 可停）的克制层次。
  5. 标题旁没有页码/位置提示（`01 / 06`）；顶栏 x=34 与标题/行 x=28 的左缘不齐。

**缺失的 v0.4 屏（实机为 0）**：中文主屏、低电条+电池 glyph、大字模式、DETAIL 三 tab、HUB 6 子页、DIM/AOD/SLEEP 电源预览、PAIR 码页。

### 1.3 问题与优先级

| # | 维度 | 实机观察 | 后果 | v0.4 目标 | 优先级 |
| --- | --- | --- | --- | --- | --- |
| 1 | 演示完整性 | 只有 MAIN(EN)/PULSE/HUB；无 LEDGER/LOG/tab/子页/电源视图 | 无法演示产品闭环，设置不可达 | DETAIL 3 tab + HUB 6 子页 + DIM/AOD/SLEEP + AOD 目标图 | **P0** |
| 2 | 中文与 CJK | 全英文；无 CJK 字面 | 中文用户不可用；S4–S7 文案无法验收 | `AV_FACE_CJK`（Noto Sans SC Medium 12–36）+ ZH 主屏/子页/提示/低电条 | **P0** |
| 3 | 材质层次 | 平涂卡片/章/帽子，无光晕/渐变 | 功能齐但观感“测试界面” | 8% 级垂直渐变卡片 + 1px 顶缘高光 + 2px 内描边 + 信号帽/选中条克制柔光 | **P1**（观感）/ **P0**（选中态不只靠色） |
| 4 | 状态与警示 | 无低电 glyph/低电条、无大字模式；PULSE 无状态降级 | 演示覆盖不全；低电/大字不可验收 | 低电 glyph+`4%` over + 底部低电 pill；大字层级；PULSE stale/offline/over/unpaired 适配 | **P0**（低电）/ **P1**（大字） |
| 5 | 信息层级与一致性 | PULSE 标题与主屏不统一；HUB 摘要/提示与 v0.4 不一致；hint 贴底 | 跨屏跳转有割裂；操作提示误导 | 统一顶栏/标题行/tab bar/hint 栅格；每屏单一主峰；底部 caption 统一 y_top=442（ink ≤458） | **P1** |
| 6 | 安全区 | 顶栏 x=34、hint ink y=460..468、PULSE 卡 x=34..445 | 贴边/圆角裁切风险；与 24/20 安全区口径冲突 | 所有文本 ink ∈ [24,456]×[20,460]；卡片 x=28..452；审计自动验证 | **P1** |
| 7 | 动效/性能 | 260ms 弧过渡、倒计时有效 | 新增柔光/呼吸/页面切换可能掉帧或闪烁 | 呼吸仅选中条（2400ms，0.55–1.0，reduce_motion 静止）；弧/帽保持 30Hz；无整屏模糊/堆分配 | **P1** |
| 8 | 图标/结构 | 仅圆点/文字；无电池/锁/柱状图结构 | 依赖文字说明，扫读慢 | 矢量电池 glyph、锁图标、柱状图、斜纹峰值柱、左条/勾选胶囊 | **P2**（多数随 P0/P1 一并落地） |

### 1.4 一句话诊断

v0.3 的“清晰度”已经达标，v0.4 的任务不是再加粗/加亮，而是：**补齐完整演示界面（三 tab 详情、六子页、中文、低电/大字/电源视图）**，用**克制的渐变 + 顶缘高光 + 小面积柔光**把平面线框提升为仪表质感，同时把提示/文案/安全区/选中态做成可验证的系统约束。

**不应回退的 v0.3 资产**：AA 字体/环/刻度/斜纹、260ms 弧长缓出 + 端帽跟随、WARN/CRIT/OVER 的填充章+斜纹+双刻度、`· ≈ → ●` 真字形/矢量箭头、周条 10 段、30Hz 性能。

---

## 2. v0.4 设计系统（Instrument Grade）

### 2.1 颜色与材质 token

既有 token 严格沿用 `av_theme.h`（`void #000000`、`carbon #14171A`、`card #0F1114`、`bone #F0EEE4`、`ash #8A8F98`、`track #2A2E35`、`signal #C7FF3A`、`caution #FFC400`、`critical #FF6A00`、`over #FF2E4C`、`sync #4DE8FF`、`divider #272B32`、`tick_*`、`dim_bone #84837D` 等）。v0.4 新增**材质端点**（只作为渐变参数传给 `av_draw_round_rect_gradient_v`，不新增 token 常量即可实现；本文档与渲染脚本使用同一组值）：

| 材质用途 | top RGB / Hex | bottom RGB / Hex | 说明 |
| --- | --- | --- | --- |
| 普通卡片 / HUB 未选行 / SUBPAGE 未选行 | `(23,27,32)` `#171B20` | `(12,14,17)` `#0C0E11` | R12（行 R10），1px `track` 内描边，顶缘 1px 高光 `(72,80,94)` α≈0.55，x 内缩 max(r+2,12) |
| 选中卡片 / 选中行（HUB/SUBPAGE） | `(28,34,39)` `#1C2227` | `(14,16,19)` `#0E1013` | R10/R12，2px `signal` 内描边，顶缘高光 α≈0.70，左侧 4px `signal` 条 + 轻柔光 |
| 底栏条（说明条/隐私面板/低电 pill） | `(19,22,26)` `#13161A` | `(11,13,16)` `#0B0D10` | 同卡片配方，视觉权重低于主卡 |
| Tab 容器 | `(20,23,27)` `#14171B` | `(12,14,17)` `#0C0E11` | R20，1px `track` 描边，内边距 3px |
| Tab 选中胶囊 | `(214,255,98)` `#D6FF62` | `(180,236,42)` `#B4EC2A` | R17/18；`void` 字；顶部 1px 白 α0.32 高光 |
| 信号章描边底（CRUISE 等） | `(25,29,34)` `#191D22` | `(13,15,18)` `#0D0F12` | 2px `signal` 内描边，信号色字 |
| 填充章 caution / critical / over | `#FFD53A → #FAB800` / `#FF8028 → #FA6000` / `#FF465E → #FA2440` | — | 轻垂直渐变（顶亮底深），`void` 字；仍保持黑字 ≥ 7:1 |
| 进度条轨 / 低电 pill | 轨 `(35,39,46)`；低电 `(32,14,18) → (12,8,9)` | — | 进度填充用 Tab 选中色渐变（signal）；低电 pill 1.2px `over` 描边 α0.9 |
| 主屏信号帽 | `signal` 实心 r=9 + 柔光 | — | `av_draw_circle_glow(capx, capy, 9, 26, signal @ α0.30)`，再画实心帽 |
| 选中行左条柔光 | `signal` | — | `av_draw_circle_glow(barx, bary, 2.5, 17, signal @ α0.26)`，再画 4px 圆角左条 |

约束：**禁止**大面积发光、彩虹/多色渐变、投影/模糊、整屏叠色（DIM 预览的整屏黑纱除外）。渐变只用于卡片/胶囊/柱体等小到中等面积，柔光只用于 r=9 信号帽与 4px 选中条两个局部（≤52×52 px 与 ≤34×34 px）。

### 2.2 材质配方与 S3 API 映射

| 效果 | 目标图实现（脚本） | 固件对应（全部无堆、无状态） |
| --- | --- | --- |
| 卡片垂直渐变 + 圆角 AA | `gradient_rr`: 覆盖率 SDF × 行插值 `t=(py-y)/h` | `av_draw_round_rect_gradient_v(x,y,w,h,r,top,bottom)` |
| 1px/2px 内描边 | `rr_stroke_cov` 外轮廓 − 内缩同形 | `av_draw_round_rect_stroke(x,y,w,h,r,thickness,color)` |
| 顶缘 1px 高光 | 胶囊 SDF 线 y+1.5，内缩 `max(r+2,12)`，α0.55（选中 0.70） | `av_draw_line_aa(x0,y,x1,y,1.0f, hairline@alpha)` 或 `av_draw_rect_aa` |
| 信号帽柔光 | 圆内满覆盖 + `(1-u)^2` 衰减至 halo | `av_draw_circle_glow(cx,cy,9,26, signal@62)` + `av_draw_disc(cx,cy,9,signal)` |
| 选中条柔光 | 同上，radius 2.5 halo 17/18 α0.26 | `av_draw_circle_glow(bar_cx, bar_cy, 2.5f, 17.0f, signal@66)` 后画左条 |
| 选中行轻呼吸（仅 HUB/子页） | 静态图取 α=1.0（峰值） | 2400ms 周期 sin²，左条/描边 α 0.55..1.0；`reduce_motion=true` 固定 1.0；主屏帽子柔和呼吸幅度 ≤±15% 且可关 |
| 弧长过渡 | 目标图为静态终值 | 沿用 v0.3：260ms/8 ticks cubic ease-out；`reduce_motion` 直达 |
| 斜纹 | `u=(x+y)/√2` 周期条带 | 环：`av_draw_ring_hatch`（spacing 7, thickness 2.6, void）；峰值柱：逐像素/小条带裁剪 6px/2px |

### 2.3 布局与安全区

- 画布 480×480，1:1 物理像素；AMOLED 纯黑底。
- **v0.4 安全区（本批执行）**：文本/图标 ink 必须落在 `x∈[24,456]`、`y∈[20,460]`（左右 ≥24、上下 ≥20）。审计脚本逐条验证，**零例外**（v0.3 的 WK 行/提示/HUB 行/顶栏 `//` 例外在 v0.4 全部消除）。
- 栅格：
  - 顶栏：左起 `x=34`（`TOKEN DIAL // 01`），右止 `x=446`（`● DEMO`）；文字 y_top=38（ink 42..57）。低电时电池组在 DEMO 左侧，与 DEMO 点 ≥14px、与标题 ≥20px。
  - 卡片/行/tab 轨道：`x=28..452`（宽 424），左右边距 28；DETAIL/HUB/SUBPAGE 标题左缘 `x=28`；SUBPAGE 页码右止 446。
  - DETAIL 卡片内缩：左右 16（内容 44..436）或半宽卡 14（内容 42..216 / 264..438）。
  - 底部 caption（hint）：统一 `y_top=442`：EN Mono 12 → ink `444..456`；ZH CJK 13 → ink `443..458`；均在 y≤460。HUB 最后一行底 y=440（与 hint ink 间 6px），DETAIL/SUBPAGE 最后容器底 ≤440/≤432。
  - 主屏垂直节奏：顶栏 ink 42..57 → 环 300°（R146 中心 240,212）→ provider ink 111..123 → hero ink 144..217 → 标签 ink 224..237 → ETA ink 247..267 → 章 273..309 → 重置 ink 352..372 → 周条/文字 ~393..407 → hint ink 443..458。文本与环带（R138..154 的 300° 扇区）重叠像素 = **0**。

### 2.4 字体契约（只使用已烘焙字号）

| Face | 字体 / 文件 | 烘焙字号（px） | 目标图用法 |
| --- | --- | --- | --- |
| `AV_FACE_DISPLAY` | Rajdhani SemiBold | 18, 20, 22, 24, 26, 28, 30, 32, 36, 40, 48, 64 | 主屏 ETA/重置/PULSE 卡重置/SUBPAGE 英文标签 26/HUB 标签 24 |
| `AV_FACE_DISPLAY_BOLD` | Rajdhani Bold | 18, 20, 22, 24, 26, 28, 32, 36, 40, 48, 64, 88, 104, 112 | 主屏 hero 112 + `%` 40、DETAIL 标题 36、tab 18、PULSE hero 88+`%` 32、卡片 % 32、LEDGER 大数 40/36/大 % 40、LOG 数字 36、章 20/22、重置 24/28、AOD `64%` 36 |
| `AV_FACE_MONO` | JetBrains Mono Medium | 12, 13, 14, 16, 18, 20 | 顶栏 16、provider 16、LEFT/标签 12–14、hint 12、卡片重置 20、值/摘要 12–18、轴/日期 12、隐私句 13 |
| `AV_FACE_CJK` | Noto Sans SC Medium（VF wght=500） | 12, 13, 14, 16, 18, 20, 22, 24, 26, 28, 32, 36 | 中文标签/单位/提示/子页标签与值；目标图只用 13/14/16/18/20/22/24/28 |

- 字距：Mono 标签/顶栏 tracking 1–2；Rajdhani 标题/大数 tracking 0；章/tab tracking 1；CJK 一般 0（`剩余` 14 用 tracking 2 做小标签拉开，`周窗口` tracking 1）。
- 字形/符号：`·` `≈` `→` `●` 使用真字形或矢量箭头/圆盘（Rajdhani 无 `→`/`●`，目标图箭头为 3 条 AA 胶囊线、状态点为 `av_draw_disc`）。CJK 面只含 `av_ui_cjk_strings.txt` 字符集 + 允许符号；脚本自动校验（见 §6）。
- 纵向对齐：目标图混排行（CJK 标签 + Rajdhani 数字 + CJK 单位）按**墨迹中心**对齐；hero 数字与 `%` 按**墨迹底边**对齐；C 实现允许 ±2px 光学微调。

### 2.5 文案表（EN / ZH，中文只来自 `av_ui_cjk_strings.txt`）

| 场景 | EN | ZH | 备注 |
| --- | --- | --- | --- |
| 顶栏 | `TOKEN DIAL // 01` / `● DEMO` | 同左（品牌保留） | 无论语言均英文品牌 |
| 主屏余量标签 | `LEFT` | `剩余` | ZH 用 CJK 14 |
| 主屏 ETA | `OUT ≈ 23m` `OUT ≈ 28m` `OUT ≈ 7m` `OUT --` | `预计 ≈ 23分`（ash 前缀 + bone 数字/单位） | `m→分`；WARN/CRIT 用状态色 |
| 主屏状态章 | `CRUISE` `EASE OFF` `WRAP UP` `HOLD` `STALE` `OFFLINE` `UNPAIRED` | 同左（英文品牌） | 状态章不翻译 |
| WARN/CRIT 副文 | `Keep some in reserve.` / `Hold the big push.` | `留点余量。` / `留把劲，等重置。` | 大字模式隐藏 |
| 主屏重置 | `RESET 02:14:08 → 22:40` | `重置 02:14:08 → 22:40` | 箭头矢量 22px；CRIT 目标如 `20:44` |
| 周行 | `WK` + `41% · MON 00:00` | `周` + `41% · 周一 00:00` | ZH 可用 `MON 00:00` 回退（见 §7） |
| 主屏提示 | `TAP: STATE · SWIPE: SOURCE` | `点击状态 · 横滑来源` | 低电替换为低电条；大字隐藏 |
| 低电条 | `LOW POWER · 4% · PLUG IN` | `低电量 · 4% · 请插电` | SOC≤15 caution；SOC≤5 over；充电/USB 隐藏 glyph |
| DETAIL 标题/tab | 标题 `PULSE`/`LEDGER`/`LOG`；tab `PULSE` `LEDGER` `LOG` | 同左 | 右列 `CLAUDE CODE`（Mono 14 tr2 ash） |
| PULSE 标签 | `LEFT` / `OUT ≈ 23m` / `5H WINDOW` / `WK WINDOW` / `RESET` | `剩余` / `预计 ≈ 23分` / `5H 窗口` / `周窗口` / `重置` | 卡片内 `%` 仍 Rajdhani |
| LEDGER 摘要 | `DEMO LEDGER` / `LOCAL ESTIMATE` / `TOKENS · 5H + WK` / `EST. COST` / `612k` / `$1.86` | 可中文化为 `演示账本 / 本地估算 / 令牌 / 估算费用 / 官方 / 本地估算`（S1/S5 文本） | 必须显式标 DEMO/样本，不得声称真实 token/费用；`EST.` 非账单 |
| LEDGER 窗口卡 | `5H WINDOW` `WK WINDOW`、`● OFFICIAL`、`USED 36%` / `USED 59%`、`RESET 22:40` / `RESET MON 00:00` | `5H 窗口`/`周窗口`、`官方`、`已用` | 剩余 % 大数 + 已用条（remaining 64/41） |
| LEDGER 说明条 | `OFFICIAL: 5H / WK WINDOWS`；`TOKENS & COST: LOCAL ESTIMATE · DEMO ONLY` | — | 双行说明，bar 高 50 |
| LOG 标题 | `7-DAY PEAK USED %` / `7 SAMPLES` | `近 7 天使用峰值`（S5） | 7 天样本值 `[42,58,71,95,64,38,64]` |
| LOG 摘要 | `RESETS 4 · WORST 95% · LOCAL` | `重置 4 · 最高 95% · 本地记录`（若字符允许） | `95%` caution |
| LOG 隐私 | `DAILY AGGREGATES ONLY · NO PROMPTS` | `仅每日聚合 · 不存提示词` | 带锁图标面板 |
| DETAIL 提示 | `TAP/SWIPE: TAB · DOWN: BACK` | `点击/横滑: 标签 · 下滑: 返回` | |
| HUB 标题 | `COMMAND DECK // SETTINGS` | `指令舱 // 设置`（S6） | 子标题 Mono 14 tr1 ash；无页码（避免拥挤） |
| HUB 行标签 | `DISPLAY` `SOUND` `HAPTICS` `FOCUS` `SYSTEM` `PAIR DEVICE` | `显示` `声音` `触觉` `专注` `系统` `配对设备` | 来自 `av_ui_subpage_title` |
| HUB 摘要（S1 默认态） | `BRIGHT 60%` `OFF` `STANDARD` `DND 22-08` `EN` `WAITING` | `亮度 60%` `关` `标准` `DND 22-08` `中文` `等待配对` | 来自 `av_ui_hub_summary`；以 S1 为准 |
| HUB 提示 | `SWIPE: SELECT · TAP: OPEN · UP: BACK` | `横滑选择 · 点击打开 · 上滑返回` | |
| SUBPAGE 标题/页码 | `DISPLAY` + `01 / 06` | `系统` + `05 / 06` | 标题 Bold 36 / CJK 28；页码 Mono 14 tr1 ash |
| SUBPAGE DISPLAY 行（S1） | `Brightness` 60% / `Large type` OFF / `Reduce motion` OFF / `AOD` OFF | `亮度` 60% / `大字模式` 关 / `减弱动效` 关 / `息屏显示` 关 | 标签 DISPLAY 26 / CJK 22；值 Mono 18 / CJK 18 |
| SUBPAGE SYSTEM 行（S1） | `Language` EN / `Battery demo` PLUGGED / `Power mode` ACTIVE / `About` TOKEN DIAL v0.4 | `语言` 中文 / `演示电量` 插电（或 4%）/ `电源模式` 常亮 / `关于` TOKEN DIAL v0.4 | 只读行（关于/时段/配对）值右对齐不变 |
| SUBPAGE 提示 | `UP/DOWN: ROW · TAP/SWIPE: CHANGE · HOLD: BACK` | `上下滑动选行 · 点击调整 · 长按返回` | |
| AOD | `5H` / `64%` | 同左（AOD 不显示中文） | 无顶栏/ETA/重置/周条/提示 |

> 中文串校验：目标图实际渲染的中文串只使用 `av_ui_cjk_strings.txt` 中的字符/短语（如 `剩余`、`预计`、`重置`、`周`、`周一`、`分`、`窗口`、`周窗口`、`点击/横滑: 标签 · 下滑: 返回`、`低电量`、`请插电`、`点击状态 · 横滑来源`、`语言`、`演示电量`、`电源模式`、`关于`、`中文`、`插电`、`常亮`、`上下滑动选行 · 点击调整 · 长按返回`、`系统`）。

---

## 3. 目标屏精确规格

> 坐标均为 480×480 像素；`ink` 为 `[x0,y0,x1,y1)` 实际墨迹框（来自 `layout-audit.json`，C 实现允许 ±2px；层级/颜色/字号/对齐/不重叠是硬约束）。完整逐文本记录见 `design/polish-v0.4/layout-audit.json`。

### 3.1 公共组件

| 组件 | 规格 |
| --- | --- |
| 顶栏 | `TOKEN DIAL // 01` Mono 16 tr1 bone，左 x=34，y_top=38，ink `[34,42,208,57]`；`DEMO` Mono 16 tr1 sync，右 x=446（x=403），ink `[404,43,445,55]`；● 圆盘 r=4.5 sync，圆心 `(391, 49)`（距 DEMO 左 12px，bbox `[386.5,44.5,395.5,53.5]`）。顶栏同样用于 MAIN/DETAIL/HUB/SUBPAGE；AOD 不画。 |
| 标题行（DETAIL/HUB/SUBPAGE） | 标题 Rajdhani Bold 36 bone（ZH：CJK 28），x=28，ink top=70、bottom≈93（ZH ink 70..97）；右列 provider `CLAUDE CODE` Mono 14 tr2 ash 右对齐 446、ink 中心≈92.5（DETAIL）；SUBPAGE 右列页码 `01 / 06` Mono 14 tr1 ash 右对齐 446；HUB 无右列。 |
| Tab bar（DETAIL） | 容器 x=28..452、y=106..146（424×40，R20），渐变 `#14171B→#0C0E11`，1px `track` 描边。内边距 3 → 3 段各 139.33×34，段圆角 17。选中段：signal 渐变 `#D6FF62→#B4EC2A` + 顶部 1px 白 α0.32 高光 + `void` 字 Bold 18 tr1；未选段：透明底 + ash 字 Bold 18 tr1。文字 ink y≈120..131。 |
| 卡片 | 圆角 12（HUB 行 10），宽 424（x=28..452）；渐变 + 1px `track` 内描边 + 顶缘高光；选中行 2px signal 描边 + 左条 + 柔光。 |
| 状态章 | 胶囊高 36（大字 42），R=18/21；宽度 `max(124, text_w+44)`；描边底渐变 + 2px signal + signal Bold 20(22) tr1；填充章（caution/critical/over）轻渐变 + void 字。 |
| 重置行 | 标签 ash + 时钟/目标 bone；箭头为 22×11 px（大字 24）3 条 AA 胶囊线（线宽 2.2/2.4，头 32% 宽、25% 高）；组合居中（主屏）或左对齐（卡片）。 |
| 底部 hint | 居中 cx=240；EN Mono 12 tr1 ash y_top=442（ink 444..456）；ZH CJK 13 tr0 ash y_top=442（ink 443..458）。 |
| 矢量电池 glyph | 外壳 18×11 圆角 2.5、1.5px 描边 + 右侧 3×5 触点；内部填充宽 `max(2, 12×soc/100)`；体高 11，垂直居中于顶栏文字 ink 中心（cy=49）。低电 4% 用 `over`，12% 用 `caution`；充电/USB 不显示。 |
| 锁图标（LOG 隐私面板） | 16×18 区域：锁身 13×10.5 R2.5 1.5px `ash` 描边 + 上方半圆锁梁 R4 1.5px `ash`；圆角/线条抗锯齿。 |

### 3.2 MAIN（`target_main_zh_480.png`；EN 为同几何 v0.3 + v0.4 材质）

**几何/层级**

| 元素 | 文案 | 字体 / px / tr | 颜色 | 位置 / 对齐 | ink bbox（ZH） |
| --- | --- | --- | --- | --- | --- |
| 顶栏 | 见 3.1 | Mono 16 tr1 | bone / sync | x=34 / 右 446，y_top=38 | `[34,42,208,57]` / `[404,43,445,55]` |
| 圆环 | 64% / 300° | 中心 (240,212)，R146，W16；活动 120°→312°（192°） | 底轨 track；弧 bone（NORMAL） | 刻度每 15°（跳过 60°–120°；主 0/90/180/270，r155.5→165 w2.4；次 r157.5→164 w2.0） | — |
| 信号帽 | — | r=9，圆心 (337.69,103.5)（312° 处） | signal + 柔光 α0.30 halo 26 | 先 glow 后实心圆 | bbox `[328.69,94.5,346.69,112.5]` |
| Provider | `CLAUDE CODE · 5H` | Mono 16 tr1 | ash | 居中 cx=240，y_top=106 | `[153,111,326,123]` |
| Hero 数字 | `64` | Bold 112 | bone | 与 `%` 组合居中：数字 x=161，y_top=112 | `[166,144,280,217]` |
| Hero `%` | `%` | Bold 40 | signal（状态色） | x=289，与数字底对齐（ink 底 217） | `[291,191,317,217]` |
| 余量标签 | `剩余`（EN `LEFT`） | CJK 14 tr2（EN Mono 14 tr2） | ash | 居中，ink 中心 y≈230.5 | `[225,224,255,237]` |
| ETA | `预计 ≈ 23分`（EN `OUT ≈ 23m`） | CJK 18（前缀）+ DISPLAY 30（数字）+ CJK 20（`分`） | 前缀 ash；值/单位 bone（WARN/CRIT 用状态色） | 组合居中 cx=240，ink 中心 y≈256.5；字距 gap 8/3 | `预计 [180,248,216,265]`；`≈ 23 [226,247,276,266]`；`分 [280,247,300,267]` |
| 状态章 | `CRUISE`（WARN `EASE OFF` / CRIT `WRAP UP` / OVER `HOLD`） | Bold 20 tr1；h=36 R18，w=124；y=273..309 | NORMAL：描边底渐变 + 2px signal + signal 字；WARN/CRIT/OVER：填充渐变 + void 字 | 居中 cx=240；文字 y_top=278 | 字 `[209,284,271,297]` |
| WARN/CRIT 副文 | 见 2.5 | CJK 14（EN Mono 13） | caution / critical | 居中 ink 中心 y≈329（位于章与重置之间；本批目标未画） | — |
| 重置行 | `重置 02:14:08 → 22:40` | CJK 20（重置 ash）+ DISPLAY 24（时间/目标 bone）+ 矢量箭头 22 | ash / bone | 组合居中，ink 中心 y=362；x=126..354 | `重置 [127,353,165,372]`；`02:14:08 [175,354,255,369]`；箭头 `[266,355,290,369]`；`22:40 [299,354,352,369]` |
| 周行 | `周` + `41% · 周一 00:00` | CJK 14（周 ash）；Mono 16 tr1（41%、` · `、00:00）；CJK 14（周一） | 条：track + bone；41%/周一/00:00 bone；点 ash | 条：10 段 18×14 R2.5 gap4（x=63..279，y=393..407，cy=400），41%=4 整段+第5段 2px 残段；整行 x=39..441 | `周 [38,393,52,406]`；`41% [292,394,323,406]`；`周一 [354,393,383,406]`；`00:00 [388,394,440,406]` |
| 提示 | `点击状态 · 横滑来源` | CJK 13 tr0 | ash | 居中 y_top=442 | `[178,443,301,457]` |

- 状态差异沿用 v0.3：NORMAL bone 弧/描边章；PACE 同 NORMAL 色+bone；WARN80 caution 弧+斜纹+caution 填充章+caution 副文/ETA/`%`；CRIT95 critical 弧+斜纹+双刻度+critical 填充章+副文；OVER over 满环斜纹+无帽+over 字/章；STALE/OFFLINE 主数字 bone、弧/虚线降级、`AGE`；UNPAIRED `--`/`PAIR TO START`、sync 虚线环。颜色语义与形状冗余（斜纹/双刻度/填充/无帽）必须保留。
- EN 主屏：同几何，`LEFT/OUT ≈ 23m/RESET/WK/TAP: STATE · SWIPE: SOURCE`，周值 `41% · MON 00:00`（v0.3 实机已具备；v0.4 只需加信号帽柔光/章渐变/低电与电池 glyph）。
- 文字与环带重叠像素 = 0（审计项 `text_clears_ring_band`）。

**低电态（`target_main_low_battery_480.png`）**
- 顶栏新增：`4%` Mono 14 tr0 `over`，右对齐到 DEMO 圆点左侧 14px（ink `[356,44,373,54]`）；电池 glyph bbox `[329,44,351,55]`（over，内填 2px nub），与标题 ink 右缘 208 间隔 ≥100px、与 DEMO 圆点 ≥27px。
- 低电 pill：替换 hint，居中 cx=240，`x=157..323, y=430..454`（166×24，R12），渐变 `#200E12→#0C0809` + 1.2px `over` 描边 α0.9；内容 `低电量 · 4% · 请插电`（CJK 14 `over` + Mono 13 `·` ash；块 ink `[175,435,305,449]`）；不遮挡周行（周条底 407 → pill 顶 430 间距 23px）。审计对比度最低 5.28:1（over on pill 渐变顶）。
- 行为：仅 `on_battery` 时顶栏显示电池 glyph+百分比；`soc≤15` caution、`soc≤5` over；`soc≤5` 才显示底部低电 pill；`charging` 或 USB demo 隐藏 glyph/pill；12% demo 显示 caution `12%` 无底部 pill。

**大字模式（`target_main_large_type_480.png`，附加）**
- Hero 保持 112/40 为唯一主峰；`预计` CJK 20 + `≈ 23` DISPLAY 36 + `分` CJK 24（ink 中心 258）；章高 42、Bold 22（y=276..318，宽 124 起）；重置 DISPLAY 28 + 标签 CJK 22（x=112..368）；周行 `周` CJK 16 + 条 10 段 **19×16 R3** gap4（x=53..279，宽 226）+ `41%`/`00:00` Mono 18 tr1 + `周一` CJK 16（整行 x=31..449，仍留 ≥7px 到 24 安全边）；**隐藏 WARN/CRIT 副文与底部 hint**；`reduce_motion`/`large_type` 可在子页切换，切换后不抖动、不裁切。
- 说明：S4 已实现等价的大字升级（其 ETA 36、重置 32、周条 18×16），差异见 §7；目标图与 S4 均满足“hero 仍 112 主峰 + 辅助字号明显升级 + 隐藏 hint/副文”。

### 3.3 DETAIL · PULSE（`target_detail_pulse_480.png` / 附加 `target_detail_pulse_zh_480.png`）

**公共标题与 tab**：顶栏同 3.1；标题 `PULSE` Bold 36 x=28 y_top=59（ink `[30,70,118,93]`）；右列 `CLAUDE CODE` Mono 14 tr2 ash 右对齐 446（ink `[339,87,446,97]`）；tab bar 见 3.1，选中 `PULSE`（索引 0），未选 `LEDGER`/`LOG` ash（ink x 211..271 / 365..393，y 120..131）。

**内容区（EN）**

| 元素 | 文案 | 字体 / px / tr | 颜色 | 位置 / 对齐 | ink bbox |
| --- | --- | --- | --- | --- | --- |
| 余量小标签 | `LEFT`（ZH `剩余`） | Mono 13 tr2 / CJK 14 tr2 | ash | x=34，ink 中心 y=164 | `[35,159,72,169]` |
| Hero 数字 | `64` | Bold 88 | bone | x=34，ink top 181，ink bottom 238 | `[38,181,127,238]` |
| Hero `%` | `%` | Bold 32 | signal | x=134，与数字底对齐（底 238） | `[135,218,157,238]` |
| 状态章 | `CRUISE` | Bold 18 tr1，h=36 R18，w=116 | 描边底渐变 + 2px signal + signal 字 | 右对齐块 x=330..446，y=150..186；文字居中 x=388 | `[358,162,416,173]` |
| ETA 行 | `OUT ≈ 23m`（ZH `预计 ≈ 23分`） | DISPLAY 28（`OUT` ash + 值 bone）；ZH：CJK 18 + DISPLAY 28 + CJK 20 | 前缀 ash，值 bone（WARN/CRIT/OVER 用状态色） | 右对齐 right_x=446，ink 中心 y=213 | `OUT [325,204,367,222]`；`≈ 23m [375,204,445,222]` |

**两张卡片（EN / ZH 同结构）**：卡片 x=28..452，高 86，R12，渐变 + 1px track + 顶缘高光；5H `y=252..338`，WK `y=346..432`（gap 8）。

| 元素 | 5H 卡 | WK 卡 | 字体 / 颜色 / 位置 |
| --- | --- | --- | --- |
| 标签 | `5H WINDOW`（ZH `5H 窗口`） | `WK WINDOW`（ZH `周窗口`） | Mono 13 tr1 ash（ZH：`5H` Mono13 + `窗口` CJK14；`周窗口` CJK14 tr1）；左 x=44，ink 中心 y=273 / 367；EN ink `[44,268,124,278]` / `[44,362,124,372]` |
| 大 % | `64%` | `41%` | 数字 Bold 32 bone + `%` Bold 18 signal（gap 2），右对齐 436；数字 ink 底 = 卡顶+37（289 / 383）；ink：`64 [388,269,421,289] + % [423,278,436,289]`；`41 [394,363,419,383] + % [423,372,436,383]` |
| 进度条（剩余比例） | 64% | 41% | x=44..436（w=392），y=卡顶+47..+53（h=6，R3），轨 `#23272E`，填充 signal 渐变并裁剪在圆角条内；5H 填充宽 250.9，WK 160.7 |
| 重置行 | `RESET 02:14:08 → 22:40`（ZH `重置 02:14:08 → 22:40`） | `RESET MON 00:00`（ZH `重置 周一 00:00`） | DISPLAY 20；`RESET` ash + 时钟/目标 bone + 矢量箭头 18px（ZH：`重置` CJK 18 ash + 数字 DISPLAY 20 + `周一` CJK 18 + `00:00` DISPLAY 20）；x=44，ink 中心 y=313 / 407；EN 5H ink：RESET `[45,313,95,326]`、时钟 `[101,313,168,326]`、箭头 `[177,314,196,325]`、目标 `[203,313,248,326]` |
| 提示 | `TAP/SWIPE: TAB · DOWN: BACK` / ZH `点击/横滑: 标签 · 下滑: 返回` | — | 见 3.1，y_top=442 |

- 状态适配（S5）：`%`、章、ETA、卡片 `%` 随状态色；WARN/CRIT 用填充章；CRUISE 用描边章；OVER 用 over 填章 + hero 数字 over（按 v0.3 D4）；STALE/OFFLINE：`OUT` 替换为 `AGE 32m` / `OFFLINE · 18m` 等（使用 `av_ui_cjk_strings.txt` 中 `分钟前/离线/数据过期` 或保持英文状态章），主数字仍按 v0.3 的 `~` 前缀/降级；UNPAIRED：hero `--`，卡片 % 显示 `--`，章 `UNPAIRED`，重置行 `PAIR TO START` / `等待配对`；不伪装 0%。
- 不重叠：hero ink 底 238 → 卡顶 252（14px）；卡底 432 → hint ink 444（12px）。所有卡内文字由审计验证距卡边 ≥10px 左右、≥6px 上下。

### 3.4 DETAIL · LEDGER（`target_detail_ledger_480.png`，EN）

标题 `LEDGER`（ink `[30,70,137,93]`）+ `CLAUDE CODE`；tab 选中索引 1。内容 4 个区域，全部为样本/DEMO 数据，显式标注：

| 区域 | bbox / 样式 | 内容（字体/颜色/位置） | ink bbox |
| --- | --- | --- | --- |
| ① DEMO 摘要卡 | `x=28..452, y=154..242`（h=88，R12 渐变） | `DEMO LEDGER` Mono 12 tr1 sync（x=44，cy=172）；`LOCAL ESTIMATE` Mono 12 tr1 ash（右 436，cy=172）；`TOKENS · 5H + WK` Mono 12 tr1 ash（x=44，cy=191.5）；`EST. COST` Mono 12 tr1 ash（右 436）；`612k` Bold 40 bone（x=44，ink 底 229）；`$1.86` Bold 36 bone（右 436，ink 底 229） | `612k [46,200,117,229]`；`$1.86 [360,199,435,229]`；标签 `[44,187,171,196]` / `[366,187,436,196]` |
| ② 5H 窗口卡 | `x=28..230, y=250..376`（202×126，R12） | 顶行：`5H WINDOW` Mono 12 tr1 ash（x=42）+ `● OFFICIAL`（3px sync 圆点在左，sync 字，右 216）；大剩余 `64` Bold 40 bone + `%` Bold 20 signal（x=42，ink 底 308）；**已用条** 36%：轨 x=42..216 y=318..324 R3，填充 bone 宽 62.6；`USED 36%` Mono 12 tr1 ash（x=42，cy=339）；`RESET 22:40` DISPLAY 18（RESET ash + 22:40 bone，x=42，cy=356.5） | `64 [44,282,85,308]`；`% [89,295,102,308]`；`USED 36% [43,334,106,343]`；`RESET [43,351,88,362]`；`22:40 [92,351,133,362]` |
| ③ WK 窗口卡 | `x=250..452, y=250..376`（202×126，R12） | 同上：`WK WINDOW` + `● OFFICIAL`；`41` + `%`（ink 底 308）；已用条 59%（按已用比例 59%，填 bone 宽 102.7；注意 41% 是剩余，条形按 `USED 59%` 填充，避免歧义）；`USED 59%`；`RESET MON 00:00` | `41 [265,282,297,308]`；`% [303,295,316,308]`；`USED 59% [265,334,328,343]`；`MON 00:00 [315,351,395,362]` |
| ④ 说明条 | `x=28..452, y=382..432`（h=50，R12 渐变） | `OFFICIAL: 5H / WK WINDOWS` Mono 12 tr1 bone（x=44，cy=398）；`TOKENS & COST: LOCAL ESTIMATE · DEMO ONLY` Mono 12 tr1 ash（x=44，cy=415） | 两行 ink `[45,392,243,404]` / `[44,410,371,419]` |

- 语义：5H/WK 的剩余百分比与 `OFFICIAL` 标签来自官方窗口（样本）；tokens/cost 标为 `LOCAL ESTIMATE` 且 `DEMO ONLY`，**不得**把本地估算写成官方配额或真实账单。中文可对应：`演示账本/本地估算/令牌/估算费用/官方/本地估算/已用`（来自 CJK 表）。
- 提示 `TAP/SWIPE: TAB · DOWN: BACK`。

### 3.5 DETAIL · LOG（`target_detail_log_480.png`，EN）

标题 `LOG`（ink `[30,70,82,93]`）+ `CLAUDE CODE`；tab 选中索引 2。

| 区域 | bbox / 样式 | 内容 |
| --- | --- | --- |
| 图表卡 | `x=28..452, y=154..372`（h=218，R12 渐变） | 顶行 `7-DAY PEAK USED %` Mono 13 tr1 ash（ink `[45,169,196,179]`）+ `7 SAMPLES` Mono 12 tr1 ash 右 436（ink `[365,170,436,179]`） |
| 坐标系 | 绘图区 `x=84..436`，`y100=206`、`y50=258`、`y_base=310`（图高 104） | 网格线 1px：100/50 用 `divider`，0 基线用 `track`；Y 标签 `100/50/0` Mono 12 tr0 ash 右对齐 x=76，ink 中心对齐网格线 |
| 7 天柱 | 样本 `[42,58,71,95,64,38,64]`（D-6…NOW）；槽宽 50.29、柱宽 28、间距 22.29；圆角 R3 | 普通柱：bone 渐变（`#F0EEE4→#C4C1B6`）；峰值柱（D-3，95%>80）：caution 渐变 + 45° void 斜纹（6px 间距 / 2px 粗）；柱值标签 Mono 12 tr0 居中位于柱顶上方 9px（峰值 caution，其余 ash；峰值 ink `[253,198,267,207]`）；X 标签 Mono 12 `D-6…D-1` ash、`NOW` bone，cy=327（ink 322..331） |
| 摘要行 | 分隔细线 `y=338.5`（x=60..420，divider）；行 cy=351 | `RESETS 4` bone · `WORST` ash `95%` caution · `LOCAL` ash（Mono 12，点分隔 gap 8）；整体居中 cx=240（ink x≈133..347） |
| 隐私面板 | `x=28..452, y=380..430`（h=50，R12 渐变 + 顶缘高光） | 锁图标（ash，16×18，组居中） + `DAILY AGGREGATES ONLY · NO PROMPTS` Mono 13 tr1 bone（ink `[103,400,406,410]`）；图标与文字 gap 12，整组水平居中 |

- 柱值标签与柱体零相交（审计 `log_value_labels_clear_bars`）；峰值数字 `95` 与摘要 `95%` 一致；摘要 `RESETS 4` 对应样本重置次数 4；中文版：标题 `近 7 天使用峰值`、摘要 `重置 4 · 最高 95% · 本地记录`、隐私句 `仅每日聚合 · 不存提示词`（S5 实现时用 CJK 13）。
- 提示 `TAP/SWIPE: TAB · DOWN: BACK`。

### 3.6 HUB（`target_hub_480.png`，EN）

| 元素 | 文案 | 字体 / px / tr | 颜色 | 位置 / 对齐 | ink bbox |
| --- | --- | --- | --- | --- | --- |
| 顶栏 | `TOKEN DIAL // 01` / `● DEMO` | Mono 16 tr1 | bone / sync | 同 3.1 | `[34,42,208,57]` 等 |
| 标题 | `COMMAND DECK` | Bold 36 | bone | x=28，ink top 70 | `[29,70,264,93]` |
| 子标题 | `//` + `SETTINGS` | Mono 14 tr1 | ash | `//` x=274（gap 10），`SETTINGS` x=298（gap 7）；ink 中心≈92.5 | `// [275,85,291,99]`；`[298,87,369,97]` |
| 行容器 | 6 行 | 424×52，gap 4（pitch 56），R10；首行 y=108 → 行 y=108/164/220/276/332/388，末行底 440 | 未选：卡片渐变 + 1px track；选中（行 1）：选中渐变 + 2px signal + 左条 + 柔光 | x=28..452 | — |
| 选中左条 | — | 4×28 R2，x=34..38，行内 y+12..y+40；柔光 r2.5 halo17 α0.26 | signal | 仅在选中行绘制，文字位置不随选中位移 | — |
| 行序号 | `01`…`06` | Mono 14 tr1 | 选中 signal；未选 ash | x=52，ink 中心=行 cy | 行1 `[53,129,69,139]`；行6 `[53,409,69,419]` |
| 行标签 | `DISPLAY` / `SOUND` / `HAPTICS` / `FOCUS` / `SYSTEM` / `PAIR DEVICE` | DISPLAY SemiBold 24 | 全部 bone（ZH 标签 CJK 22） | x=78，ink 中心=行 cy | 行1 `[79,126,159,141]`；行6 `[79,406,196,421]` |
| 行摘要 | `BRIGHT 60%` / `OFF` / `STANDARD` / `DND 22-08` / `EN` / `WAITING` | Mono 14 tr1 | 选中 bone；未选 ash | 右对齐 right_x=436，ink 中心=行 cy | 行1 `[348,129,437,139]`；行6 `[374,409,436,419]` |
| 提示 | `SWIPE: SELECT · TAP: OPEN · UP: BACK` | Mono 12 tr1 | ash | 居中 y_top=442 | `[96,446,383,455]` |

- 选中态不只是颜色：2px 描边 + 4px 左条 + 更亮渐变 + 更亮摘要 + 轻呼吸；`reduce_motion=true` 时呼吸固定 α=1.0；`hub_row` 0..5 循环，切换后内容位置不变。
- 中文（S6）：标题 `指令舱 // 设置`（CJK 28 + `//` + `设置`；本批目标未出图，布局同 EN）；行标签 CJK 22；摘要 CJK 13/14（`亮度 60%`、`关`、`标准`、`DND 22-08`、`中文`、`等待配对`）右对齐；提示 CJK 13 居中。长摘要自适应/截断，不压标签（标签右缘最大约 x=196，摘要左缘 ≥ 约 348，留有 ≥150px 安全距离）。

### 3.7 SUBPAGE

**几何（两页共用）**：顶栏同 3.1；标题行：左标题 x=28，ink top 70；右页码 `01 / 06`（DISPLAY）/ `05 / 06`（SYSTEM）Mono 14 tr1 ash 右对齐 446。内容 4 行：x=28..452（424），**h=68、gap=8、首行 y=116** → 行 y=116/192/268/344，末行底 412；R12 渐变卡。选中行：2px signal 描边 + 4px×36 左条（x=38..42，行内 y+16..y+52，R2，glow r2.5 halo18 α0.26）；标签 x=58；值右对齐 436；文字位置不随选中位移。底部 hint y_top=442。

**DISPLAY（EN，`target_subpage_display_480.png`）** — 选中行 0（Brightness），默认值来自 S1：

| 行 | 标签（DISPLAY SemiBold 26 bone） | 值（Mono 18 tr1；选中 bone / 未选 ash） | 标签 ink | 值 ink |
| --- | --- | --- | --- | --- |
| 1（选中） | `Brightness` | `60%` | `[59,139,170,161]` | `[402,144,436,157]` |
| 2 | `Large type` | `OFF` | `[59,216,170,236]` | `[402,220,435,233]` |
| 3 | `Reduce motion` | `OFF` | `[59,293,214,311]` | `[402,296,435,309]` |
| 4 | `AOD` | `OFF` | `[58,370,99,386]` | `[402,372,435,385]` |

提示：`UP/DOWN: ROW · TAP/SWIPE: CHANGE · HOLD: BACK`（ink `[61,444,419,456]`）。

**SYSTEM（ZH，`target_subpage_system_480.png`）** — 选中行 0（语言），默认值来自 S1；标签 CJK 22 bone，值 CJK 18（选中 bone / 未选 ash）右对齐 436：

| 行 | 标签 | 值 | 标签 ink | 值 ink |
| --- | --- | --- | --- | --- |
| 1（选中） | `语言` | `中文` | `[59,138,101,161]` | `[401,141,436,159]` |
| 2 | `演示电量` | `插电`（选 4% 时为 `4%`） | `[58,215,146,237]` | `[400,217,436,235]` |
| 3 | `电源模式` | `常亮`（切到微光/息屏/睡眠时由 runtime 转 `av_power_draw`） | `[60,291,146,313]` | `[401,293,436,311]` |
| 4 | `关于`（只读） | `TOKEN DIAL v0.4` | `[58,367,101,389]` | `[292,371,437,384]` |

标题 `系统` CJK 28 ink `[29,70,84,97]`，页码 `05 / 06` ink `[385,81,446,95]`；提示 `上下滑动选行 · 点击调整 · 长按返回` CJK 13（ink `[130,443,350,457]`）。

- 其它子页（S6 覆盖，未单出目标图）：SOUND 4 行（`声音/音量/提示音/自适应提示`；值 `关`、`35%`、`接力`/`柔和`、`关`）、HAPTICS 2 行（`触觉反馈/强度`；`开`、`轻/标准`）、FOCUS 3 行（`免打扰/面朝下免打扰/时段`；`关`、`关`、`22:00-08:00` 只读）、PAIR 2 行（`配对码` 大字 `123 456` + `状态` `等待配对` 只读，使用 `AV_FACE_DISPLAY_BOLD` 26 / CJK 26 或按 S6 布局）。行数少于 4 的页面按居中/上对齐卡片垂直排布，保持行高与间距一致。

### 3.8 AOD（`target_aod_480.png`）与 DIM/SLEEP

| 元素 | 规格 | ink/几何 |
| --- | --- | --- |
| 背景 | 纯黑 `void`（0,0,0） | — |
| 细环 | 中心 (240,240)，R=84，线宽 8，300°（120°→420°，底缺口 60°–120°） | 外接 bbox `[152,152,328,328]` |
| 底轨 | 300° 全环，RGB `(29,33,39)`（≈ `tick_dim_minor` 的压暗） | — |
| 活动弧 | 64% → 192°（120°→312°），颜色 `dim_bone #84837D`（NORMAL；WARN caution、CRIT/OVER 状态色） | — |
| 端帽 | 小圆 r=4，signal，圆心位于 312° 处 `(296.21,177.58)` | bbox `[292.21,173.58,300.21,181.58]` |
| `5H` | Mono 14 tr1 ash，居中 cx=240，ink `[233,218,249,228]` | ink 中心 y=223 |
| `64%` | Bold 36 bone，居中 cx=240，ink `[209,238,271,261]`（文字块中心 y≈239.5） | — |
| 禁止 | 无顶栏、无 DEMO、无刻度、无 ETA/重置/周条/hint、无中文 | 审计 `aod_minimal_texts_only` |

- 状态适配（S7）：OVER → 满 300° 环、over 色、无帽或满环；STALE/OFFLINE → dim bone / 虚线细环（`av_draw_ring_dashed`）、数字保留但降低对比；UNPAIRED → 虚线环 + `--`。`64%` 数字用 DISPLAY_BOLD 36（若 S7 拆成 40 数字 + 18 `%`，同样可接受，见 §7）。
- 无持续动画；若硬件支持 burn-in 平移，按 D8 每 10 分钟整组像素跳移 2px（固件 preview 静态即可）。
- **DIM**（未出图）：调用 `av_main_screen_draw_ui`（power 临时置 ACTIVE）后叠整屏黑 α≈150–165，保留可读；**SLEEP**：纯黑全屏无文字；唤醒手势规则见 §4。

---

## 4. 导航与交互手势（提示表）

> 判定阈值/防抖沿用 S8 契约（tap slop、1.5× 轴向互斥、`|dx|/|dy|≥48px`、长按 ≥18 ticks≈600ms、`gesture_fired` 单次按压只触发一个手势、释放坐标回退）。屏幕状态存于 `av_ui_state_t ui`。

| 场景/屏幕 | 输入 | 动作 | 备注 |
| --- | --- | --- | --- |
| 任意屏幕 `power != ACTIVE`（DIM/AOD/SLEEP） | 下一次指针按下 | `av_ui_power_wake(&ui)` 回 ACTIVE 并**吞掉**该次手势 | 首次触摸只唤醒，不触发导航/不切页；界面显示“点击唤醒”语义 |
| MAIN | tap（位移小、UP 触发） | `av_game_next_phase` | NORMAL→PACE→WARN80→CRIT95→OVER→STALE→OFFLINE→NORMAL |
| MAIN | 左/右滑 | `av_game_next_provider(dir)`（右 +1，左 -1，3 来源循环） | 文案：横滑来源 / SWIPE: SOURCE |
| MAIN | 上滑或长按 ≥18 ticks | 进入 DETAIL，`tab=PULSE` | 主屏 → 详情 |
| MAIN | 下滑 | 进入 HUB（`hub_row` 保留，默认 0） | 主屏 → 指令舱 |
| DETAIL（PULSE/LEDGER/LOG） | tap | 下一个 tab（循环 0→1→2→0） | 提示 `TAP/SWIPE: TAB` |
| DETAIL | 左/右滑 | 上一/下一 tab（循环） | 右 +1、左 -1 |
| DETAIL | 下滑或长按 | 返回 MAIN | 提示 `DOWN: BACK`；长按同样返回 |
| DETAIL | 上滑 | 忽略 | 不切屏 |
| HUB | 左/右滑 | `hub_row = (hub_row ±1 + 6) % 6` | 提示 `SWIPE: SELECT`；选中行轻呼吸（reduce_motion 停） |
| HUB | tap | `subpage = hub_row; sub_row = 0; screen = SUBPAGE` | 提示 `TAP: OPEN` |
| HUB | 上滑 / 下滑 / 长按 | 返回 MAIN | 方向对称、长按返回 |
| SUBPAGE | 上/下滑 | `sub_row` 在 `0..av_ui_setting_count(subpage)-1` 循环 | 上下滑动选行 |
| SUBPAGE | tap | `av_ui_setting_adjust(ui, subpage, sub_row, +1)` | 点击调整 +1 |
| SUBPAGE | 左/右滑 | `adjust(dir)`（右 +1、左 -1） | 数值步进：亮度 ±10（20..100）、音量 ±5（20..100）；枚举/开关循环；只读行 no-op |
| SUBPAGE | 长按 | 返回 HUB | 提示 `HOLD: BACK` |
| SYSTEM 电源模式行 | adjust 改变 `ui.power` | runtime 下一帧转 `av_power_draw()` | 见 POLISH_V0.4 §2；唤醒后回 ACTIVE |
| RESET / 控制 RESET | 重置 | `av_game_reset`、`av_ui_state_init(&ui)`、`av_main_screen_reset()`、清锚点/手势、回 MAIN | 默认态：MAIN/PULSE/hub_row0/DISPLAY/sub_row0/EN/ACTIVE/USB/large=false/reduce_motion=false/aod=false/brightness 60/sound off 35 RELAY/adaptive off/haptics on STANDARD/dnd on/face_dnd on |
| 旧 host replay | tap / swipe_left / swipe_right | 默认 MAIN 行为不变 | 旧回放状态哈希不得破坏 |
| 倒计时 | 每秒 -1 | 仅有效 phase 且 `reset_seconds>0`，最低 0；切 phase/provider 重锚 | 不修改模型；STALE/OFFLINE/UNPAIRED 不走表 |

**屏上提示（与实现一致性）**：主屏 EN `TAP: STATE · SWIPE: SOURCE` / ZH `点击状态 · 横滑来源`；DETAIL EN `TAP/SWIPE: TAB · DOWN: BACK` / ZH `点击/横滑: 标签 · 下滑: 返回`；HUB EN `SWIPE: SELECT · TAP: OPEN · UP: BACK` / ZH `横滑选择 · 点击打开 · 上滑返回`；SUBPAGE EN `UP/DOWN: ROW · TAP/SWIPE: CHANGE · HOLD: BACK` / ZH `上下滑动选行 · 点击调整 · 长按返回`。低电态低电条替换主屏 hint；大字模式隐藏主屏 hint（及 WARN/CRIT 副文）。

---

## 5. 可访问性 / 最小字号 / 对比度 / 性能

### 5.1 对比度（脚本按文本实际背景中值计算，逐条写入 `layout-audit.json`）

| 前景 / 背景 | 对比度 | 用途 |
| --- | ---: | --- |
| bone / void | 18.06:1 | 主数字、标题、数值 |
| ash / void | 6.46:1 | 顶栏以外标签、hint、轴/日期 |
| signal / void（或描边章底） | 17.79:1（15.35:1） | `%`、选中态、选中摘要 |
| caution / void | 13.15:1 | WARN、峰值数字/hatch 柱 |
| critical / void | 7.31:1 | CRIT 弧/副文 |
| over / void | 5.75:1 | OVER、低电 `4%` |
| sync / void | 14.30:1 | `● DEMO`、DEMO 标签、OFFICIAL |
| ash / 卡片渐变（顶/中） | 5.39–5.66:1 | 卡片标签、轴、未选摘要/值 |
| ash / 选中卡片渐变 | 5.65–6.46:1 | 未选行摘要、页码 |
| void / 选中 tab signal 渐变 | 16.5–16.6:1 | PULSE/LEDGER/LOG 选中 |
| ash / tab 容器渐变 | 5.75–5.76:1 | 未选 tab |
| over / 低电 pill 渐变（顶） | **5.28:1**（全目标最低） | 低电条文字 |

- 全部 11 屏所有文本自动审计 `contrast ≥ 4.5:1`，最低 **5.28:1**；无仅靠颜色传递的状态：WARN/CRIT/OVER 有斜纹/双刻度/填充章/无帽，选中行有左条+2px 描边+更亮渐变，峰值柱有斜纹+`95` 数值，DEMO/样本有文字标签，OFFICIAL/LOCAL 文字明示。

### 5.2 最小字号与白名单

- 全目标最小字号 **12px**（Mono 12：hint、轴/日期标签、卡片小标签；CJK 最小 13：低电/tab 提示；CJK 烘焙最小 12 可回退）；正文/值 ≥14–18；标题 24–36；hero 88–112。无 <12px 文本、无 emoji、无外链图片。
- 脚本审计 `font_sizes_baked=true`：所有文本的 face+px 都在 S2 已烘焙表内（DISPLAY 12 档 / DISPLAY_BOLD 14 档 / MONO 6 档 / CJK 12 档 12–36）。实现时若长文本自适应，只能回退到同 face 的已烘焙字号；不得使用缺字面/缺字号。
- 中文所有非 ASCII 字符与连续汉字短语来自 `av_ui_cjk_strings.txt`（脚本 `cjk_from_curated_set=true`）；`AV_FACE_CJK` 仅承载中文/混排值；拉丁字体串不得混入中文（`no_cjk_in_latin_face=true`）。

### 5.3 命中区与触控

- DETAIL tab：每段 139×34 视觉胶囊，容器高 40，段宽 139（>48px 宽；高 34+上下留白，实际点按整段 x 范围即可满足 48px 宽、34px 高；如需严格 48px 高命中，S5/S8 可将 tab 上下各扩 4px 到 48px 热区，不改变视觉）。
- HUB 行：52px 高 + 4px 间距（pitch 56）；SUBPAGE 行：68px 高 + 8px 间距（pitch 76）；全屏宽 424px；均超过 48px 最小触控高度。主屏整屏可点；AOD/DIM/SLEEP 整屏任意按下唤醒。
- 所有 caption（hint）字号小且非交互，不承担关键操作说明的唯一载体（配合图形/选中态/章）。

### 5.4 性能注意（30Hz 预算、无堆）

- 每帧先 `ClearBackground(void)`，不需要的屏不绘制；“无堆分配”沿用 S5–S7 契约（全部静态字形表 + 栈上小缓冲）。
- 渐变卡片为新增大头：一屏最多 6 张行卡 + 1 tab 容器 + 1–2 张小卡；每张仅 SDF 圆角覆盖率 + 行插值 + 一次 alpha 混合。不要在每帧对大区域做多次半透明叠加；DIM 的整屏黑纱是唯一全屏混合（且仅电源预览）。
- 柔光只在两个局部：主屏信号帽（bbox 52×52）与选中左条（bbox 34×34）；`reduce_motion=true` 时跳过帽子呼吸/选中呼吸、弧长直达、页面瞬切（无额外重绘）。避免整屏 glitch/扫描线。
- 文字全部 1:1 烘焙 alpha 位图，无运行时 FreeType；CJK 表约 5.4MB flash（S2 生成）为静态常量，读取开销与拉丁一致；预计算/缓存文本宽度由各屏按需 `av_text_measure`（或无堆局部缓存），不要每帧多次重复测量大段中文。
- 目标 30Hz（每帧 ≤~33ms 预算）；S4–S7 若新增每帧全屏渐变/柔光超过 2–3 个大区域，需在实机 benchmark 确认帧率不退化（v0.3 渲染 ~0.64ms/host 仅参考，不代表设备）。
- AMOLED 面板色深有限：深色卡片渐变顶部 `#171B20` 与纯黑差异很小，可能出现轻微色阶；这是可接受的“克制层次”，不要为提高可见度而把卡片调成明显灰块（会抬高 nonblack/亮度并削弱黑底仪表感）。低电 pill/草稿边框 α 建议保持 ≥0.8 描边、文字用纯 `over` 实色，避免低对比。
- AOD 为静态帧（≤1fps），只画 1 个环 + 2 行文字 + 小帽，可忽略功耗；SLEEP 纯黑不绘制。

---

## 6. 目标图清单与审核结果

### 6.1 自动审计（`layout-audit.json`）

`summary.all_checks_passed = true`（11/11 屏全通过）：

| 检查项 | 结果 | 说明 |
| --- | --- | --- |
| `all_text_within_canvas` | ✅ | 所有 ink bbox 在 480×480 内 |
| `all_text_within_safe_area_24_20` | ✅ | 所有文本/箭头 ink ∈ [24,456]×[20,460]，**无例外** |
| `no_text_ink_overlap` | ✅ | 任意文本/箭头 ink bbox 两两不相交（含混合行各段） |
| `min_font_px_ge_12` | ✅ | 最小 12px（Mono）；CJK 最小 13px |
| `font_sizes_baked` | ✅ | 全部字号在 4 个 face 的烘焙表内 |
| `cjk_from_curated_set` | ✅ | 所有 CJK 文本的非 ASCII 字符/短语均在 `av_ui_cjk_strings.txt` 中 |
| `text_contrast_ge_4_5` | ✅ | 全部文本 ≥4.5:1；最低 5.28:1（low battery pill 的 `over` 文本） |
| `no_cjk_in_latin_face` | ✅ | 拉丁 face 未混入中文 |
| 主屏 `text_clears_ring_band` | ✅ | 3 个主屏目标 `text_ring_overlap_px=0` |
| `card_text_inside_cards`（PULSE） | ✅ | 卡内文本距边 ≥10px 左右 / ≥6px 上下 |
| `ledger_card_text_inside_cards` | ✅ | 摘要卡/两张窗口卡/说明条 |
| `log_text_inside_cards` + `log_value_labels_clear_bars` | ✅ | 图表卡/隐私面板内缩；柱值标签与柱体零相交 |
| `hub_row_text_inside_rows` / `subpage_row_text_inside_rows` | ✅ | 6 行 / 4 行文本均在行卡内缩 ≥8/6px |
| `low_battery_text_inside_pill` + `battery_clears_title_and_demo` | ✅ | 低电 pill 内缩；电池组与标题/DEMO 间距 |
| AOD `aod_text_inside_ring_hole` / `aod_no_text_ring_overlap` / `aod_minimal_texts_only` | ✅ | 文本距环内缘 ≥8px；仅 `5H`/`64%` 两段文本 |

各屏最小字号/最低对比度：

| 目标屏 | min px | min contrast |
| --- | ---: | ---: |
| detail_pulse / detail_pulse_zh | 12 / 13 | 5.49 / 5.49 |
| detail_ledger | 12 | 5.43 |
| detail_log | 12 | 5.39 |
| hub | 12 | 5.65 |
| subpage_display | 12 | 5.66 |
| subpage_system | 13 | 5.65 |
| main_zh | 13 | 6.46 |
| main_low_battery | 13 | 5.28 |
| main_large_type | 14 | 6.46 |
| aod | 14 | 6.46 |

### 6.2 目标文件与指标（`current-vs-target.json`）

| 目标 PNG | unique_colors | nonblack | luma | smooth≤7 | strong≥32 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `target_detail_pulse_480.png` | 1890 | 43.79% | 23.59 | 41.56% | 39.64% |
| `target_detail_pulse_zh_480.png` | 1864 | 43.90% | 23.56 | 41.92% | 39.28% |
| `target_detail_ledger_480.png` | 2004 | 56.12% | 24.17 | 36.84% | 41.31% |
| `target_detail_log_480.png` | 2566 | 57.55% | 29.06 | 42.41% | 37.07% |
| `target_hub_480.png` | 1741 | 59.65% | 21.90 | 49.59% | 33.03% |
| `target_subpage_display_480.png` | 1523 | 51.71% | 18.22 | 50.59% | 33.74% |
| `target_subpage_system_480.png` | 1579 | 51.39% | 17.37 | 50.57% | 33.46% |
| `target_main_zh_480.png` | 1621 | 13.91% | 20.14 | 19.70% | 59.98% |
| `target_main_low_battery_480.png` | 2010 | 15.34% | 20.44 | 19.98% | 58.78% |
| `target_main_large_type_480.png` | 1627 | 14.42% | 20.96 | 19.99% | 60.84% |
| `target_aod_480.png` | 339 | 2.07% | 2.24 | 13.57% | — |

对比（v0.3 实机 → v0.4 目标）：PULSE 393→1890 色、平滑边 4.75%→41.56%；HUB 300→1741 色、4.61%→49.59%；主屏 380→1621 色、7.49%→19.70%（中文目标，语言/内容不同，只作参考）；OVER/低电等仍保持以黑底为主（主屏 nonblack 仍 ~14–15%）。

### 6.3 复现与容差

- 运行 `python design/polish-v0.4/render_targets_v04.py` 可重建全部 PNG 与 JSON；无随机数、无网络/时间戳，二次运行字节一致（确定性）。
- 实现容差：坐标/字号 ±2px 偏差可接受；**必须保持**：安全区、无文本重叠/裁切、最小字号 ≥12（CJK ≥12 烘焙）、对比度 ≥4.5:1、单一主峰层级、状态色+形状冗余、中文只使用字表字符、样本/DEMO 标注。像素级差异不作为失败，除非造成可读性/重叠/语义问题。

---

## 7. 与 S4–S7 的可实现性映射、偏差与风险

### 7.1 可实现性（均已对齐 S1–S3 接口）

- 图元：目标图全部由 `av_draw_ring_arc / ring_dashed / ring_hatch / disc / line_aa / rect_aa / round_rect_fill / round_rect_stroke / round_rect_gradient_v / circle_glow` 覆盖；无渐变条纹外的花哨效果、无模糊/阴影/外链图片。
- 字形：目标图所有 face+px 均在已烘焙表内（见 2.4）；CJK 与 S2 一致使用 Noto Sans SC VF **wght=500 Medium**（`render_targets_v04.py` 中 `CJK_WEIGHT=500`）。中文串全部来自 `av_ui_cjk_strings.txt`。
- 状态/值：HUB/子页/摘要/值直接取 S1 `av_ui_state.c` 默认态（`BRIGHT 60%`、`OFF`、`STANDARD`、`DND 22-08`、`EN`、`WAITING`；DISPLAY 4 行 `Brightness/Large type/Reduce motion/AOD`；SYSTEM 4 行 `语言/演示电量/电源模式/关于`）；PULSE 数据来自 `av_game_view_t` 样例（CLAUDE CODE/NORMAL/64%/41%/OUT ≈ 23m/02:14:08→22:40）。
- 供电/电量：低电目标对应 `av_ui_battery_demo_values` 的 `AV_BATT_DEMO_4` → `soc=4, on_battery=true, charging=false`；色规则 `soc≤15 caution`、`soc≤5 over`。
- 电源：AOD 几何 (240,240)/R84/W8/120°+300°/64% 与 D8/`POLISH_V0.4` §S7 一致；DIM/SLEEP 由 S7 实现。

### 7.2 并行实现偏差（已在工作区只读观察到，供主代理整合/QA 取舍）

S4–S7 与本目标图由并行工作流独立落地，**能力与文案基本一致，几何不逐像素相同**。主代理若追求“目标图 parity”，需在整合后微调；若按“层级/可读性/不重叠”验收，以下为已知差异（建议记录/接受或统一）：

1. **底部 hint 位置**：目标图统一 `y_top=442`（ink ≤458，严格满足上下 ≥20 安全区）。S4 已对齐（`MS_HINT_Y=447`，ink 至 460）；但 S5 `DT_HINT_Y=456`、S6 `HS_HINT_Y=456` 仍与 v0.3 实机一致（ink 约 460–469），会超出 20px 底部安全边距。建议 S5/S6 上移到 442–447，或在验收文档记录 caption 例外（v0.3 先例）。
2. **DETAIL 标题/tab 排布**：目标图：标题行（`PULSE`/`LEDGER`/`LOG` + 右列来源）在 y_top≈59、tab bar 在 y=106..146、卡 252..432；S5 现行代码把标题与 tab 组合在 y=72..104 附近（tab `DT_TAB_Y=72`、卡片 x=34..446），信息架构等价但视觉更紧凑。目标图的三段式（顶栏→标题→tab→内容）为设计建议；若保留 S5 布局，请核对 tab 点击/高亮、卡片内缩与不重叠仍满足。
3. **PULSE hero 位置**：目标图左对齐 hero（x=34，88px） + 右列章/OUT（右 446）；S5 现行代码为居中 hero/卡片布局。两种皆可读；目标图的左侧 hero 更贴近“仪表读数”，但非硬性语义变更。
4. **主屏大字模式**：目标图 ETA 36 / 章 42·22 / 重置 28·22 / 周条 19×16 / Mono18 值；S4 现行代码 ETA 36 / 重置 32 / 周条 18×16 等；均满足“hero 112 主峰 + 辅助放大 + 隐藏 hint/副文”，无需强制逐像素统一，但请确保周行不越过 24px 左右安全边（目标图 x=31..449；S4 有自适应 `MS_SAFE_SIDE=24`，应以审计实测为准）。
5. **主屏中文周重置时钟**：目标图 ZH 用 `周一 00:00`；S4 若继续用 ASCII `MON 00:00`，周行会短约 10–15px 且不溢出，可接受（`MON` 为品牌时间码，`周一` 在字表内）。主屏 ZH 的 ETA 目标图为混排（CJK 前缀/单位 + Rajdhani 数字）；S4 若整串用 CJK 面，宽度略增，需用 `av_text_measure` 自适应，但语义/字号应保持 ≥ 目标。
6. **HUB 标题与行**：目标图 `COMMAND DECK // SETTINGS`（副标题 Mono 14）无页码、行高 52 / gap 4 / 行标签 24 / 摘要 14 / 序号 14；S6 现行代码行高 48/gap 6、标签 22/序号 12/摘要 13，并在标题行保留 `01 / 06` 页码。S6 更接近 v0.3 实机且信息齐全；目标图把行距改 52+4 以提升可读性与选中态空间，二者均可接受，但摘要应与 S1 一致（`BRIGHT 60%`/`STANDARD`/`EN`/`WAITING`）。
7. **SUBPAGE 行高与标签 face**：目标图 h=68/gap 8（4 行 y=116..412）、英文标签 DISPLAY SemiBold 26、中文标签 CJK 22；S6 现行 `H4=62/gap 10`，标签 22/20。差异属等价布局；请确保 4 行不碰 hint（目标图 412 → hint 443，S6 `HS_SUB_REGION_BOTTOM=430` → hint 456 也 ok）且选中行 `signal` 描边+左条可见。
8. **AOD 文案与环**：目标图 `5H` Mono 14 + `64%` Bold 36（单串），NORMAL 弧 `dim_bone` + 小 signal 帽 r=4；S7 现行使用 `5H` 12 + 数字 40 + `%` 18、alpha 调暗的 bone/caution 与 r=3.2 帽、POINTS 标记。几何 R84/W8/300° 一致；差异属视觉微调，均可接受，但请保持纯黑、无顶栏/无中文、OVER 满环、UNPAIRED 虚线、`reduce_motion` 无关（静态）。
9. **LEDGER/LOG 样本值**：目标图 LEDGER 样本 `612k/$1.86`、5H 剩余 64% / 已用 36%、WK 剩余 41% / 已用 59%；LOG 7 天 `[42,58,71,95,64,38,64]`、WORST 95%、RESETS 4。S5 现行 LOG 样本数组为 `{42,55,78,40,95,64,52}`（同样含 95% 峰值>80%），LEDGER 文本也可能略有不同。这些是**演示样本**，QA 不应要求逐值一致，但必须满足：峰值>80% 高亮斜纹、摘要/标题/隐私句存在、DEMO/LOCAL ESTIMATE 标注、不声称真实数据。
10. **顶栏/标题像素**：目标图顶栏 Mono 16 在 x=34/y_top=38（ink 42..57）；S4–S6 现行多为 `y_top=40`（ink 44..59）。1–2px 纵向差异不影响层级；以同一行可读、不碰环/刻度为准（目标图环顶刻度 y≈47 与顶栏文字在 x=34..208/403..446 不冲突，中间 x≈240 刻度才到 y=47）。

### 7.3 其它风险与注意

- **CJK 字体权重**：目标图按 S2 最终 Medium(500) 渲染；若后续重建字库改权重，字宽（Han 字符 1em）基本不变，仅笔画粗细变化，不影响布局审计；如 S2 字表扩充/缩减，需重跑脚本确认 `cjk_from_curated_set`。
- **混合字体 advance 取整**：Pillow 逐字符 advance 取整与固件 `av_text_measure` 可能有 ±1px/字符差异；居中/右对齐元素请以 `av_text_measure` 实测宽度定位，保留 ±2px 容差；长中文值（如 `TOKEN DIAL v0.4`、`点击/横滑: 标签 · 下滑: 返回`）应自适应到可用最大宽度，不得溢出卡片/行。
- **低电 pill 对比度**：目标图最低对比度 5.28:1 来自 `over` 文字落在暗红渐变顶；实现时不要把 pill 顶部调亮（保持≤ `#200E12` 附近），描边可用 α 0.8–0.9，文字用纯 `AV_COL_OVER`；`4%` glyph/文字在顶栏为纯 over（5.75:1）。
- **过度材质化风险**：渐变/柔光在目标图中非常克制（暗部 delta 约 10–12 RGB）。若实现把卡片提亮/光晕放大，容易(a)让 AMOLED 黑底发灰、功耗上升；(b)「信号帽」变霓虹；(c) PULSE/LEDGER 卡片抢过 `64%` 主峰。审核时以“眯眼/灰度层级”仍以主数字/主标题为第一眼为准。
- **大字体/长文本**：俄/英文长标签（`Reduce motion`、`UP/DOWN: ROW · TAP/SWIPE: CHANGE · HOLD: BACK`、`TOKENS & COST: LOCAL ESTIMATE · DEMO ONLY`）已实测在 424px 宽内留有余量；若本地化或数值变长（如 `TOKEN DIAL v0.4`、`MON 00:00`），按 S6 契约缩字号/截断，不可换行顶开布局或压到相邻元素。
- **动效可关**：`reduce_motion=true` 时弧长直达（无 260ms 过渡）、信号帽/选中条呼吸停止、页面切换瞬切；呼吸/柔光不得引起整屏闪烁或数字抖动。
- **样本/隐私口径**：本固件快照全为 demo 数据；所有目标图标注 `DEMO`；LEDGER 明确 `DEMO LEDGER / LOCAL ESTIMATE / DEMO ONLY`；LOG 隐私句 `DAILY AGGREGATES ONLY · NO PROMPTS`；不得写入真实 token/费用声明。
- **范围合规**：本次仅新增/修改 `design/polish-v0.4/**` 与 `docs/polish-v0.4.md`；未编辑任何固件/工具/证据/既有文档，未连接设备，未提交 git。工作区中并行出现的 `av_*screen.c`/`av_power_view.c`/`av_ui_state.c` 等由其他子代理写入，本代理仅只读参考其接口与文案以保持设计可实现。

---

## 8. 验收建议（给主代理 / S10）

1. 整合刷机后，先看 3 秒层级：MAIN `64%` 为唯一主峰；DETAIL 标题 + tab 选中明确，PULSE 卡 `%` 次之；HUB 选中行唯一；SUBPAGE 选中行唯一；AOD 只有环 + 5H + 64%。
2. 逐屏对照本文章节 3 的“文案 / 最小字号 / 对比度 / 安全区 / 不重叠”，以及 `layout-audit.json` 中的 ink bbox（±2–4px 或等价布局可接受）。
3. 中文态检查：不出现豆腐块/缺字、不出现 `->`/`~`、`预计 ≈ 23分`/`重置`/`周`/`低电量 · 4% · 请插电`/子页中文提示完整，且长中文值不溢出。
4. 状态矩阵（EN/ZH × NORMAL/PACE/WARN80/CRIT95/OVER/STALE/OFFLINE/UNPAIRED，CLAUDE/CODEX/OPENCODE）+ 大字 + 低电（USB/82/12/4）+ 电源（DIM/AOD/SLEEP 唤醒）+ 导航（MAIN↔DETAIL/HUB/SUBPAGE、切 tab、调设置、语言/大字/演示电量/电源模式）+ RESET 回默认。
5. 性能：30Hz 无明显掉帧；`reduce_motion` 下过渡/呼吸停止；切换不闪屏/不裁切。
