# Token Dial v0.3 · 视觉目标与批判（F · Design Target & Visual Critique）

> 日期：2026-12-21（v0.3 polish 冲刺）· 角色：F Design
> 范围：只读设计基线 + 生成目标图/指标；**未改固件、工具、证据或既有文档**，非实机验证声明。
> 依据：`POLISH_V0.3.md`、`docs/design-spec.md`（v0.2 补丁）、`docs/DECISIONS.md`、`design/tokens.json`、`design/mockups/`、实机截图 `evidence/firmware/device/device-current-review.png`、`components/app_game_runtime/av_theme.h`（只读）。

## 0. 交付物清单（均在允许写入范围内）

| 文件 | 说明 |
| --- | --- |
| `design/polish-v0.3/render_targets.py` | 可重复执行的渲染/审计/指标脚本（Pillow + NumPy，SDF 解析覆盖率抗锯齿 + FreeType 1:1 文字，无网络、无外链字体） |
| `design/polish-v0.3/target_main_normal_480.png` | L1 NORMAL 目标（64% / CRUISE / OUT ≈ 23m / 02:14:08 → 22:40） |
| `design/polish-v0.3/target_main_warn80_480.png` | L1 WARN80 目标（20% / EASE OFF / Keep some in reserve. / caution + 斜纹） |
| `design/polish-v0.3/target_main_crit95_480.png` | L1 CRIT95 目标（5% / WRAP UP / Hold the big push. / critical + 斜纹 + 双刻度） |
| `design/polish-v0.3/target_main_over_480.png` | L1 OVER 目标（0% / OVER +4% / HOLD / over 满环斜纹） |
| `design/polish-v0.3/target_pulse_480.png` | L2 PULSE 详情屏目标（CLAUDE CODE / 64% / 5H + WK 卡） |
| `design/polish-v0.3/target_hub_480.png` | L3 COMMAND DECK Hub 目标（6 行，选中第 1 行 DISPLAY） |
| `design/polish-v0.3/current-metrics.json` | 实机截图与 6 张目标图的定量指标对比 |
| `design/polish-v0.3/layout-audit.json` | 脚本输出的逐文本 ink bbox、几何参数与自动检查结果 |
| `docs/polish-v0.3.md` | 本文（批判、规格、动效、自检、偏差） |

复现：`python design/polish-v0.3/render_targets.py`（在 `token_dial/` 下运行；只写 `design/polish-v0.3/`）。

---

## 1. 当前实机截图逐项批判（`device-current-review.png`）

### 1.1 定量证据（来自 `current-metrics.json`）

| 指标（480×480） | 当前实机 | 目标 `main_normal` | 读法 |
| --- | --- | --- | --- |
| 唯一 RGB 颜色数 | **9** | **1080**（其余目标 938–1215） | 实机是纯 1-bit/调色板硬边图；目标包含 AA 覆盖率混合色与字形灰阶 |
| 非黑像素占比（max 通道 > 8） | 11.52% | 13.87% | 实机并不更“空”，而是笔画粗块、边缘硬 |
| 距调色板 >24 的混合像素占比 | **0.00%** | **0.87%**（其余 0.70–1.40%） | 直接证明实机 0 抗锯齿像素；唯一颜色不代表有灰阶 |
| 边缘梯度均值 / p95 / p99 | 7.05 / 71.3 / 120.1 | 6.79 / 68.3 / 123.8 | 梯度幅值对“锯齿 vs 平滑”不敏感（硬边阶跃同样大），只能作辅证；**应看颜色数与混合像素占比** |
| 平均亮度（0–255） | 19.3 | 20.4 | 亮度预算相当，目标用更细的字形/弧线换取层次 |

> 结论：当前截图不是“对比度不够”，而是**字体与图形管线停留在 1-bit 位图时代**：9 种颜色、0 混合像素、笔画是 5×10 点阵的整数放大块。

### 1.2 逐项批判与优先级

| # | 维度 | 实机观察（截图证据） | 后果 | v0.3 目标 | 优先级 |
| --- | --- | --- | --- | --- | --- |
| 1 | 分辨率利用 | 480×480 仅 9 色；Hero `64` 由约 10px 方块拼成，数字笔画宽 10px 阶梯；顶栏、provider、LEFT、OUT、RESET、WK 值全部是同一套 5×10 点阵整数放大（如 12–18px 正文实际是 2× 放大的 10 行点阵）；非黑占比 11.5% | 480px 物理像素的细节被浪费；远看“块大”，近看无字形设计；3 秒扫读只剩色块，没有“仪表精度” | 真实 OFL 字体 1:1 光栅化（Rajdhani + JetBrains Mono），不同字号/字重承担层级；AA 混合像素占比 0.7–1.4% | **P0** |
| 2 | 位图字体 | 默认位图字无 Rajdhani 的窄肩/切角数字结构，`%` 与数字同粗；`RESET`/`OUT` 字重相同；`R`、`S`、`4`、`2` 出现像素台阶和断笔 | 丢失 mockup 的 Rajdhani/JetBrains Mono 气质；小字（14–16px）在 480 屏上反而像“粗体块”，可读性下降 | 见 §4 字体表：112/40 主数字、30 ETA、24 RESET、20 章、18 顶栏、16 provider/WK、14 LEFT/摘要、13 副文、12 提示 | **P0** |
| 3 | 圆环/刻度锯齿 | 弧用 2° 折线 `DrawLineEx` 拼接：外缘可见多边折角，顶部/左肩最明显；刻度 2px 线段端点方硬；绿色信号帽是半径 8 的无 AA `DrawCircle`，截图呈菱形台阶；状态章用 `DrawRectangleRounded`+描边无 AA；WK 段为无 AA `DrawRectangle` | 环是画面最大形状，锯齿直接拉低整机质感；端帽看着像“贴上的贴纸” | 全矢量解析 SDF 覆盖率：`av_draw_ring_arc/ring_hatch/ring_dashed/disc/line_aa/rect_aa/round_rect_fill/stroke`；边缘为平滑 AA 覆盖率 | **P0** |
| 4 | 层级 | `LEFT`(18px?糊块) 与 provider(16) 都亮；`OUT`(22) 与 `RESET`(22) 同字号同亮度；章文字 18px 与顶栏 16px 接近；`%` 绿、`DEMO` 青、`CRUISE` 绿同时抢第一眼 | 3 秒读法不唯一：先看到绿色块还是 64 不明确；RESET 与 ETA 争第二层级 | 单一主峰：`64` 112 Bold（骨白）→ `%` 40（信号色）→ 章 40h 胶囊 / ETA 30 → RESET 24 → provider/LEFT 16/14 ash → WK 16 → hint 12 ash；颜色只落在弧/章/副文/ETA/刻度 | **P0** |
| 5 | 颜色对比与语义 | 环轨 `track #2A2E35` 对黑仅 1.54:1，但占了 300° 底环视觉面积；ash 标签 6.46:1 合格但与其他亮字挤在一起；DEMO 青与 % 绿同屏高饱和，无“主色–辅色”预算；状态只换色，无斜纹/双刻度/副文 | 颜色语义单薄（色弱不可读）；WARN/CRIT/OVER 只有换色，缺形状/纹理冗余；绿色/青色面积失控风险 | 颜色 token 严格对齐 `av_theme.h`；WARN/CRIT 用填充章 + 45° void 斜纹；CRIT 加并排双刻度；OVER 满环斜纹且无端帽；CRIT `signal` 帽仅 16px 小面积；同步青只给 `● DEMO`/顶栏点 | **P0**（章/色）/**P1**（刻度细化） |
| 6 | 符号降级 | 截图可见 `RESET 02:14:08 -> 22:40`（ASCII `->`）、`OUT ~ 23m`（`~` 代替 `≈`）、`·` 与 `●` 走默认位图字形（DEMO 前圆点呈菱形块） | 设计稿的 `→ ≈ · ●` 语义丢失；`~` 与 `-` 易被读成减号/噪声 | 使用真实 `·`(U+00B7)、`≈`(U+2248)、`→`(U+2192)、`●`(U+25CF)；**字体覆盖核实**：Rajdhani 无 `→`/`●`，故 RESET 箭头用 3 条 AA 矢量线绘制、`●` 用 `av_draw_disc` 4px 圆点；`≈ ·` 用 Rajdhani/Mono 原生字形 | **P0** |
| 7 | 静态感 | 单帧静止；切换 phase/provider 时弧长瞬跳；倒计时固定在 `02:14:08` 不走；无端帽/点呼吸；无缓出过渡 | 像静态测试画面而非仪表；数值变化时视觉跳变 | 260ms 弧长 cubic ease-out（30Hz≈8 ticks）；信号帽随弧端连续移动；倒计时每秒 -1（有效阶段）；DEMO 点可选 0.5Hz ±15% 呼吸；数字/状态色即时切换不闪屏 | **P1** |
| 8 | 功能缺口 | 无 PULSE 详情屏、无 COMMAND DECK Hub；无长按/上下滑手势；WARN80/CRIT95 无副文；OVER 无满环斜纹表现；CRIT95 无双刻度 | 只能看单一主屏，信息无法下钻；打磨冲刺要求的新交互不可达 | 新增 `target_pulse_480.png` / `target_hub_480.png` 完整布局；状态副文、双刻度、满环斜纹、手势说明见 §4/§5 | **P0**（屏存在）/**P1**（手势细化） |

### 1.3 一句话诊断

实机的问题不是“信息不够多”，而是**文字与图形以低分辨率像素块直出**：9 色、0 AA 混合像素、单一字重字号系统。v0.3 的改进顺序应是：**真实字体光栅化 + SDF 矢量环/形状（P0）→ 层级与状态语义（P0）→ PULSE/HUB（P0/P1）→ 260ms 动效与倒计时（P1）**。

---

## 2. 目标图总览

| 目标图 | 状态/样例数据（来自 `app_game.c` 演示表，CLAUDE CODE） | 关键读法 |
| --- | --- | --- |
| `target_main_normal_480.png` | NORMAL：left 64% / WK 41% / OUT ≈ 23m / reset 02:14:08 → 22:40 / `● DEMO` | 骨白弧 192°（120°→312°）+ signal 端帽 + signal `%` + 描边胶囊 `CRUISE` |
| `target_main_warn80_480.png` | WARN80：20% / OUT ≈ 28m / 副文 `Keep some in reserve.` / 章 `EASE OFF` | caution 弧 60°（120°→180°）+ void 斜纹 + 黄底黑字章 |
| `target_main_crit95_480.png` | CRIT95：5% / OUT ≈ 7m / 副文 `Hold the big push.` / 章 `WRAP UP` / reset 00:18:08 → 20:44 | critical 弧 15°（120°→135°）+ 斜纹 + 橙色并排双刻度 |
| `target_main_over_480.png` | OVER：0% / `OVER +4%` / 章 `HOLD` / reset 02:14:08 → 22:40 | over 满环 300° + 全斜纹 + 无端帽 + `0%` 全 over 色 |
| `target_pulse_480.png` | PULSE：CLAUDE CODE / `LEFT` 64% / CRUISE / OUT ≈ 23m / 5H WINDOW 64% reset 02:14:08 → 22:40 / WK WINDOW 41% reset MON 00:00 | 无环信息屏：标题 + 大剩余值 + 两张窗口卡 |
| `target_hub_480.png` | COMMAND DECK：6 行（01 DISPLAY / 02 SOUND / 03 HAPTICS / 04 FOCUS / 05 SYSTEM / 06 PAIR DEVICE），选中行 0 | 骨白左竖条 + signal 2px 内描边 + signal 标签；右侧摘要 |

> 目标图全部英文；中文 mockup 仅作布局参考。固件 `av_font` 仅 3 款拉丁字面（无 CJK），v0.3 文案以英文/符号为主；若后续中文化，CJK 走 Noto Sans SC ≥18px，不挤进当前 3 字面契约。

---

## 3. 设计令牌与全局几何（与 `av_theme.h` 一致）

### 3.1 颜色 token

| Token | Hex / RGB | 用途（v0.3 目标） | 对比度（对 void #000） |
| --- | --- | --- | --- |
| `void` | `#000000` (0,0,0) | 背景、斜纹镂空 | 基准 |
| `carbon` | `#14171A` (20,23,26) | 胶囊/行卡底、CRUISE 章底 | 表面 |
| `card` | `#0F1114` (15,17,20) | PULSE 卡片底（`AV_COL_CARD`） | 表面 |
| `bone` | `#F0EEE4` (240,238,228) | 主文字、正常弧、正常主数字、重置时刻、WK 填充 | **18.06:1** |
| `ash` | `#8A8F98` (138,143,152) | provider、LEFT、RESET 标签、WK 标签、未选摘要、hint、副刻度 | **6.46:1** |
| `track` | `#2A2E35` (42,46,53) | 底轨、WK 空段、行卡描边、未选行描边 | 1.54:1（仅装饰） |
| `signal` | `#C7FF3A` (199,255,58) | CRUISE 章/描边/文字、NORMAL `%`、端帽、选中行描边/标签、PULSE 卡片 `%` | **17.79:1**（on carbon 15.24:1） |
| `caution` | `#FFC400` (255,196,0) | WARN80 弧/章底/副文/ETA/`%`、major 刻度 | **13.15:1**（黑字 on caution 13.15:1） |
| `critical` | `#FF6A00` (255,106,0) | CRIT95 弧/章底/副文/ETA/`%`、双刻度 | **7.31:1**（黑字 on critical 7.31:1） |
| `over` | `#FF2E4C` (255,46,76) | OVER 满环/`0`/`%`/`OVER +4%`/章底 | **5.75:1**（黑字 on over 5.75:1） |
| `sync` | `#4DE8FF` (77,232,255) | 顶栏 `● DEMO` 圆点与文字 | **14.30:1** |
| `divider` | `#272B32` (39,43,50) | PULSE 分隔细线 | 1.48:1（仅装饰） |
| `tick_minor` / `tick_major` | `#454C56` / `#6B737D` | NORMAL 刻度（次/主） | 2.42 / 4.37（装饰） |
| `tick_warn` | `#7A6420` (122,100,32) | WARN80 次刻度；主刻度用 `caution` | 3.67（装饰） |
| `tick_crit` | `#B85000` (184,80,0) | CRIT95 次刻度；主/双刻度用 `critical` | 4.19（装饰） |
| `tick_over_minor` / `tick_over_major` | `#3C1A21` / `#7A1E2B` | OVER 刻度（压暗 over） | 1.36 / 2.05（装饰） |

补充：`dim_bone #84837D`、`week_dim #5F656E`、`tick_dim_minor/major` 仅用于 STALE/OFFLINE（本批目标未画，但脚本 palette 保留以便后续）。所有文字/关键图形对比度 ≥4.5:1；黑色 on over 5.75:1，20px Bold 胶囊为 large text（≥3:1）仍富余。

### 3.2 全局几何（480×480 物理像素）

| 项 | 值 | 说明 |
| --- | --- | --- |
| 画布 | 480×480，原点左上 | 1:1 物理像素，无缩放/DPR |
| 内容安全区 | `x∈[56,424]`、`y∈[44,424]` | `tokens.json` `safe_area`；例外见 §7.3 |
| 主环 | 圆心 `(240,212)`，`R=146`，线宽 `16`（径向 138..154） | 与 `av_theme.h` `AV_CX/AV_CY/AV_RING_R/AV_RING_W` 一致 |
| 主弧角度 | `start=120°`，顺时针 `sweep=300°`（到 420°≡60°），底部缺口 60°–120° | 屏幕坐标 y 向下：0°=右，90°=下，180°=左，270°=上 |
| 活动弧 | `剩余% × 300° / 100`，自 120° 顺时针 | 64%→192° 到 312°；20%→60° 到 180°；5%→15° 到 135° |
| 信号端帽 | `R=8` 圆盘（直径 16px），位于活动弧前端 `R=146` 上，`signal` | 与现有固件 `CAP_RADIUS=8`、mockup 约 18px 端帽一致；见 §8 风险 2 |
| 刻度 | 每 15°；次刻度 `R156→164`，主刻度 `R152→164`（0/90/180/270°，90° 在缺口内省略），2px 线宽 | 跳过 60°、75°、90°、105°、120° 与 255°、285°（避让文本）；保留 270° 顶刻度 |
| 文字对齐约定 | `y_top` 为 `av_font_line_height` 行盒顶部；下文 ink box 为 FreeType 实际墨迹 bbox | 脚本按 1:1 FreeType 绘制，C 侧 `av_text_draw*` 使用同一 y_top 约定 |

---

## 4. 精确规格表

> 坐标单位均为 480×480 像素；`ink` 为 `[x0,y0,x1,y1)` 墨迹范围（来自 `layout-audit.json`）。C/D 允许 ±2px 实现偏差，但**层级、字号、颜色、对齐与不重叠**必须保留。

### 4.1 L1 主屏（以 `target_main_normal_480.png` 为基准）

| 元素 | 文案（样例） | 字体 / 字重 / px / 字距 | 颜色 | 位置与对齐 | ink bbox（NORMAL） |
| --- | --- | --- | --- | --- | --- |
| 顶栏标题 | `TOKEN DIAL // 01` | Mono Medium 18 / tr0 | `bone` | 左对齐 `x=56`，`y_top=38`（基线 57）；字母 ink y=44..57，`//` 斜杠装饰性探至 y=42..59 | [56,42,231,59] |
| 顶栏状态点 | `●`（矢量圆盘） | `av_draw_disc` r=4 | `sync` | 圆心 `(368,51)`，位于 DEMO 左侧 8px | [364,47,372,55] |
| 顶栏状态字 | `DEMO` | Mono Medium 18 / tr0 | `sync` | 右对齐 `right_x=424`，`y_top=38` | [381,44,423,57] |
| 刻度 | — | 2px 线 | 见 §4.1.1 | 每 15°，次 R156→164 / 主 R152→164；跳过 60–120、255、285 | — |
| 圆环底轨 | — | `ring_arc R146 W16` 120°→420° | `track` | 全 300° 底轨（OVER 不画底轨，直接满环 over） | — |
| 活动弧 | 64% | `ring_arc` 120°→312°（192°） | `bone`（状态色见 4.1.1） | 圆头/平端由 SDF 覆盖率处理；WARN/CRIT/OVER 叠 45° void 斜纹（间距 8px，粗 2.5px） | — |
| 信号端帽 | — | `disc r=8` | `signal` | 弧端 `R146`：NORMAL `(337.69,103.5)`；WARN80 `(94,212)`；CRIT95 `(136.76,315.24)`；OVER 无 | — |
| 环内 provider | `CLAUDE CODE · 5H` | Mono Medium 16 / tr1 | `ash` | 居中 `cx=240`，`y_top=106` | [153,111,326,123] |
| Hero 数字 | `64`（20 / 5 / 0） | Rajdhani Bold 112 / tr0 | `bone`（OVER 为 `over`） | 与 `%` 组合整体居中：`x_num=round(240-(num_w+8+pct_w)/2)`，`y_top=108`，墨迹底 y=213 | [166,140,280,213] |
| Hero `%` | `%` | Rajdhani Bold 40 / tr0 | NORMAL `signal`；WARN80 `caution`；CRIT95 `critical`；OVER `over` | `x_pct=x_num+num_w+8`，`y_top=175`（与数字共底 y=213） | [291,187,317,213] |
| 余量标签 | `LEFT` | Mono Medium 14 / tr2 | `ash` | 居中 `cx=240`，`y_top=218` | [222,223,259,233] |
| ETA / OVER 行 | `OUT ≈ 23m` / `OUT ≈ 28m` / `OUT ≈ 7m` / `OVER +4%` | Rajdhani SemiBold 30 / tr0 | NORMAL `bone`；WARN `caution`；CRIT `critical`；OVER `over` | 居中 `cx=240`，`y_top=235` | 例 NORMAL [175,244,303,263] |
| 状态章 | `CRUISE` / `EASE OFF` / `WRAP UP` / `HOLD` | Rajdhani SemiBold 20 / tr1 | 见下 | 居中胶囊：`w=max(124, text_w+44)`，`h=40`，`R=20`，`y=267..307`；文字居中 `y_top=274` | 文字 [209,280,271,293] |
| 状态章样式 | — | `round_rect` | NORMAL：`carbon` 底 + 2px `signal` 内描边 + `signal` 字；WARN：`caution` 填充 + `void` 字；CRIT：`critical` 填充 + `void` 字；OVER：`over` 填充 + `void` 字 | 实测：CRUISE x=178 w=124；EASE OFF x=176 w=127；WRAP UP x=177 w=126；HOLD x=178 w=124 | — |
| 副文案（仅 WARN/CRIT） | `Keep some in reserve.` / `Hold the big push.` | Mono Medium 13 / tr0 | 对应 `caution` / `critical` | 居中 `cx=240`，`y_top=348`；位于环端（外缘最低 y=345.4）下方，不压环 | WARN [157,351,321,365]；CRIT [169,351,309,365] |
| 重置行 | `RESET 02:14:08 → 22:40`（CRIT：`RESET 00:18:08 → 20:44`） | Rajdhani SemiBold 24 / tr0 | `RESET` = `ash`；倒计时/目标时刻/箭头 = `bone` | 组合居中（总宽约 245–247，`x≈116–119`），`y_top=364`，墨迹 y=372..387；`RESET` 与倒计时间保留原空格；倒计时与时刻间：gap 10 + 矢量箭头 22 + gap 10 | RESET [119,372,179,387]；时钟 [185,372,265,387]；箭头 [275,371,300,386]；22:40 [309,372,362,387] |
| 重置箭头 | `→`（矢量） | 3 条 AA 线（胶囊 SDF）：轴线 `(x0+1,yc)→(x1-0.5,yc)` + 2 条箭头翼 `(x1,yc)→(x1-7,yc±5.5)`，线宽 2.2px | `bone` | 箭头中心 `yc = y_top + px*0.5 + 2.5`（24px 时约 378.5–379.75，视觉居中于数字）；占据 `x..x+22` | [275,371,300,386] |
| WK 标签 | `WK` | Mono Medium 16 / tr0 | `ash` | 行组合居中（总宽 408，`x=36..444`）；`WK` 左起 x=36，`y_top=396` | [36,401,55,413] |
| WK 10 段条 | 41% | 10 段，每段 18×14、R2、段距 4；底 `track`、填充 `bone`；41% = 4 整段 + 第 5 段 2px 残段（`max(2, round(18×0.1))=2`） | 底 `track` / 填充 `bone` | `x=66..282`，`y=400..414`（中心 y=407，与文字墨迹中心对齐） | — |
| WK 数值 | `41% · MON 00:00` | Mono Medium 16 / tr0 | `bone` | 左起 `x=294`（条右缘 + 12），`y_top=396` | [295,401,443,413] |
| 底部提示 | `TAP: STATE  ·  SWIPE: SOURCE`（`·` 两侧双空格） | Mono Medium 12 / tr1 | `ash` | 居中 `cx=240`，`y_top=440`；位于底部 R60 圆角之外的平直区 | [128,444,351,453] |

Hero 组合宽度参考（Bold 112/40，gap=8）：`64` num_w=120 → `x_num=161`；`20` num_w=115 → x=164；`5` num_w=57 → x=192；`0` num_w=60 → x=191。

#### 4.1.1 主屏状态差异（WARN80 / CRIT95 / OVER）

| 项 | NORMAL | WARN80 | CRIT95 | OVER |
| --- | --- | --- | --- | --- |
| 剩余百分比 / 弧长 | 64% / 192°（120→312°） | 20% / 60°（120→180°） | 5% / 15°（120→135°） | 0% / 满环 300°（120→420°） |
| 弧颜色 | `bone` | `caution` | `critical` | `over` |
| 斜纹 | 无 | 活动弧内 45° `void` 斜纹（8px 间距 / 2.5px 粗） | 同 WARN（critical 弧内） | **全 300° 环** 45° `void` 斜纹 |
| 底轨 | `track` 余下 108° | `track` 余下 240° | `track` 余下 285° | **不画底轨**（整环 over） |
| 信号端帽 | 有，`(337.69,103.5)` | 有，`(94,212)` | 有，`(136.76,315.24)` | **无** |
| 刻度 | 次 `#454C56` / 主 `#6B737D` | 次 `#7A6420` / 主 `caution` | 次 `#B85000` / 主 `critical`；**并排双刻度**（每刻度 2 条平行 2px 线，角向偏移 ±2px，保证线间 2px 缝） | 次 `#3C1A21` / 主 `#7A1E2B` |
| Hero 数字 | `64` `bone` | `20` `bone` | `5` `bone` | `0` **`over`** |
| Hero `%` | `signal` | `caution` | `critical` | **`over`** |
| ETA 行 | `OUT ≈ 23m` `bone` | `OUT ≈ 28m` `caution` | `OUT ≈ 7m` `critical` | `OVER +4%` `over` |
| 状态章 | `CRUISE` 描边（carbon 底/2px signal/signal 字） | `EASE OFF` 填充 caution + void 字 | `WRAP UP` 填充 critical + void 字 | `HOLD` 填充 over + void 字 |
| 副文案 | — | `Keep some in reserve.` `caution` | `Hold the big push.` `critical` | — |
| 重置行 | `RESET 02:14:08 → 22:40` | 同 NORMAL | `RESET 00:18:08 → 20:44` | 同 NORMAL（`RESET 02:14:08 → 22:40`） |
| 顶栏/底栏/提示 | 相同（`● DEMO` 青点+青字；WK 41% · MON 00:00；hint） | 同左 | 同左 | 同左 |

> 说明：WARN80 实际 `av_phase_chip(WARN80)` 为 `EASE OFF`，目标图按此绘制（无 `▲` 图标；`av_font` 支持字符集不含 `▲`/`✕`/`◌`）。OVER 的 `HOLD` 与 `OVER +4%` 均已出现；`RESET` 行沿用 mockup 05 样式，未改成 `已触顶 · 22:40 回满`（见 §8 风险 4）。

### 4.2 L2 PULSE（`target_pulse_480.png`）

默认样例：`CLAUDE CODE` / NORMAL 64% / WK 41% / OUT ≈ 23m / 5H reset 02:14:08 → 22:40 / WK reset MON 00:00。

| 元素 | 文案 | 字体 / 字重 / px / 字距 | 颜色 | 位置与对齐 | ink bbox |
| --- | --- | --- | --- | --- | --- |
| 顶栏 | 同主屏 | Mono 18 tr0（左/右） | `bone` / 圆点+`DEMO` `sync` | 标题左 x=56 y_top=38；DEMO 右 x=424；圆点 `(368,51)` r=4 | [56,42,231,59] / [381,44,423,57] |
| 标题 | `PULSE` | Rajdhani Bold 48 / tr0 | `bone` | 左对齐 `x=56`，`y_top=76` | [59,89,177,121] |
| Provider | `CLAUDE CODE` | Mono Medium 16 / tr2 | `ash` | 右对齐 `right_x=424`，`y_top=94` | [295,99,423,111] |
| 分隔线 | — | 1px 矩形（`rect_aa`），`x=56..424` | `divider` | y=137..138 | — |
| 余量标签 | `LEFT` | Mono Medium 14 / tr2 | `ash` | 左对齐 `x=56`，`y_top=146` | [57,151,94,161] |
| Hero 数字 | `64` | Rajdhani Bold 104 / tr0 | `bone` | 左对齐 `x=56`，`y_top=144`；墨迹底 y=241 | [61,174,167,241] |
| Hero `%` | `%` | Rajdhani Bold 36 / tr0 | `signal`（状态色随 phase） | `x=56+num_w+8`（样例 175），`y_top=207`（底对齐 241） | [176,218,200,241] |
| 状态章 | `CRUISE` | Rajdhani SemiBold 20 / tr1 | `signal` | 右对齐块：`x=284..408`、`y=158..198`（w=124 h=40 R20）；`carbon` 底 + 2px signal 内描边；文字居中 x=346，`y_top=165` | 文字 [315,171,377,184] |
| ETA 行 | `OUT ≈ 23m` | Rajdhani SemiBold 30 / tr0 | `bone`（状态色随 phase） | 右对齐 `right_x=408`，`y_top=207` | [278,216,406,235] |
| 5H 卡片 | 背景 | `round_rect` R8，`x=56,y=258,w=368,h=64`，`card` 填充 + 1px `track` 内描边 | — | 卡片外框 [56,258,424,322] | — |
| 5H 标签 | `5H WINDOW` | Mono Medium 16 / tr1 | `ash` | 左 x=74，`y_top=269` | [75,274,172,286] |
| 5H 重置行 | `RESET 02:14:08 → 22:40` | Rajdhani SemiBold 22 / tr0 | `RESET` ash；其余 `bone`；箭头矢量（18px 宽，两侧 gap 7，线宽 2.0，头 6×4.5） | 左 x=74，`y_top=292`；墨迹 y=299..313 | RESET [75,299,130,313]；时钟 [136,299,208,313]；箭头 [216,299,235,312]；22:40 [242,299,290,313] |
| 5H 百分比 | `64` + `%` | 数字 Rajdhani Bold 40 / `%` Bold 22 | 数字 `bone`，`%` `signal`（状态色随 phase） | 右对齐 408；数字 x=348，`y_top=265`；`%` x=393，`y_top=282`（底对齐 303）；数字与 `%` gap=3 | 数字 [348,277,389,303]；% [393,289,408,303] |
| WK 卡片 | 背景 | 同 5H 卡，`x=56,y=330,w=368,h=64` | — | 外框 [56,330,424,394] | — |
| WK 标签 | `WK WINDOW` | Mono Medium 16 / tr1 | `ash` | x=74，`y_top=341` | [74,346,172,358] |
| WK 重置行 | `RESET MON 00:00` | Rajdhani SemiBold 22 / tr0 | `RESET` ash；`MON 00:00` bone（无箭头） | x=74，`y_top=364`；墨迹 y=371..385 | RESET [75,371,130,385]；MON 00:00 [136,371,232,385] |
| WK 百分比 | `41` + `%` | 数字 Rajdhani Bold 40 / `%` Bold 22 | 数字 `bone`，`%` `signal`（状态色随 phase） | 右对齐 408；数字 x=355，`y_top=337`；`%` x=393，`y_top=354`（底对齐 375） | 数字 [355,349,387,375]；% [393,361,408,375] |
| AGE 行（保留） | `AGE 32m`（仅 `age_minutes>0`） | Mono Medium 14 / tr1 | `ash` | 预留 `x=74`，`y_top=404`（墨迹约 y=409..419）；样例 age=0 不显示，出现时不移动其他元素 | — |
| 底部提示 | `LONG PRESS: BACK` | Mono Medium 12 / tr1 | `ash` | 居中 `cx=240`，`y_top=440` | [177,444,303,453] |

状态适配备注：PULSE 沿用主屏状态语义——hero 数字按 D4（NORMAL/WARN/CRIT 为 `bone`，OVER 为 `over`）；`%`、章、ETA、卡片 `%` 后缀随状态色；章样式与主屏一致（CRUISE 描边 signal，EASE OFF/WRAP UP/HOLD 填充+黑字）；WARN/CRIT 的副文默认不在 PULSE 重复（由卡片与章承担）。`provider` 为 `CODEX`/`OPENCODE` 时仅替换文本（右对齐 424，宽度变化不移动其他元素）。中文原稿中的 `TAP`/长按返回以 `LONG PRESS: BACK` 为准。

### 4.3 L3 COMMAND DECK Hub（`target_hub_480.png`）

| 元素 | 文案 | 字体 / 字重 / px / 字距 | 颜色 | 位置与对齐 | ink bbox |
| --- | --- | --- | --- | --- | --- |
| 标题 | `COMMAND DECK` | Rajdhani Bold 36 / tr0 | `bone` | 左 x=28，`y_top=42` | [29,53,264,76] |
| 页码 | `01 / 06` | Mono Medium 14 / tr1 | `ash` | 右对齐 `right_x=452`，`y_top=52` | [391,55,452,69] |
| 行容器 | 6 行 | `round_rect` R8，`x=28..452`（w=424），`h=52`，行距 8（pitch 60） | 未选：`carbon` 填充 + 1px `track` 内描边；选中：`carbon` 填充 + 2px `signal` 内描边 | 各行 y：92–144 / 152–204 / 212–264 / 272–324 / 332–384 / 392–444 | — |
| 选中左竖条 | — | `round_rect` w=4 h=28 R2 | `bone` | 选中行内 `x=40..44`，`y=row_y+12..row_y+40` | — |
| 行序号 | `01`…`06` | Mono Medium 14 / tr0 | 选中 `signal`，未选 `ash` | x=56，`y_top=row_y+16` | 行1 [57,113,72,123]；行6 [57,413,72,423] |
| 行标签 | `DISPLAY` / `SOUND` / `HAPTICS` / `FOCUS` / `SYSTEM` / `PAIR DEVICE` | Rajdhani SemiBold 24 / tr0 | 选中 `signal`，未选 `bone` | x=86，`y_top=row_y+10`（墨迹 y=row+18..row+33） | 行1 [87,110,167,125]；行6 [87,410,204,425] |
| 行摘要 | `AUTO 60s` / `OFF` / `STD` / `DND 22-08` / `LANG EN` / `UNPAIRED` | Mono Medium 14 / tr0 | 选中 `bone`，未选 `ash` | 右对齐 `right_x=436`，`y_top=row_y+16` | 行1 [372,113,436,123]；行6 [373,413,436,423] |
| 底部提示 | `TAP: SELECT · SWIPE UP: BACK` | Mono Medium 12 / tr1 | `ash` | 居中 `cx=240`，`y_top=450` | [128,454,351,463] |

Hub 说明：按 `POLISH_V0.3.md` 的 `av_secondary.h` 契约，Hub 不加 `TOKEN DIAL // 01` 顶栏（标题 `COMMAND DECK` 直接占据顶部，右上角页码作为 6 行中的位置提示）；左右边距 28（行 x=28..452），以容纳 6×52+5×8=352px 的行区并在底部留出提示行。行距 8 使整行命中区 60px（≥D9 的 ≥60 命中要求）；选中行第 1 行为 `selected_row=0`（DISPLAY），点击/选择逻辑由 E 实现。

---

## 5. 动效与交互

### 5.1 动效（与 `POLISH_V0.3.md` §2 一致，克制优先）

| 动效 | 参数 | 触发/范围 | 实现要点 |
| --- | --- | --- | --- |
| 弧长过渡 `arc_ease` | **260ms**，cubic ease-out：`p(t)=1-(1-t)^3`，30Hz 下约 8 ticks | 检测 `hero_left_pct`/`provider`/`phase` 变化；首次绘制直接到位 | 维护 `static` 旧百分比/起始 tick；插值活动扫角 `sweep = lerp(old, new, p)` 与端帽角度；轨道不动；数字/ETA/章即时切换（不滚动/不闪） |
| 信号帽跟随 | 与活动弧同一插值角度；位置 `(240+cos(a)·146, 212+sin(a)·146)` | 有活动弧的 NORMAL/PACE/WARN80/CRIT95；OVER 无帽 | `av_draw_disc(r=8, signal)`；斜纹裁剪到插值后的弧段 |
| 倒计时 | 每秒 -1s，仅在 NORMAL/PACE/WARN80/CRIT95/OVER 且 `reset_seconds>0` 时；最低减到 0 停 | 原始 `reset_seconds` 变化（阶段/provider 切换）重新锚定；不修改模型 | 渲染前以 `tick` 派生副本（30 ticks/s）；格式 `HH:MM:SS`；STALE/OFFLINE/UNPAIRED/EXPIRED 不走表（保持 `AGE`/`—` 语义） |
| `live/DEMO` 点 | 可选：0.5Hz（2000ms 周期）不透明度 ±15%（仅 8px 点区域） | `● DEMO` 稳态唯一常驻微动效；不动主体 | 保持克制；减少动态/静态截图时停在 100% |
| 状态色切换 | 颜色即时切换；弧长仍按 260ms 插值 | 切 phase/provider | 避免整屏闪烁；WARN/CRIT 斜纹随活动弧出现 |
| 状态自检/脉冲（可选） | WARN80 进入 900ms 一次环扫；CRIT95 端帽 0.5Hz 脉冲 ≤30s；OVER 进入 ≤100ms ±3px 水平切片一次 | 仅进入态一次，不循环；不抢主读数 | 可在 v0.3 后置；若实现必须一次性且可被减少动态关闭 |

不做：弹簧/回弹、霓虹渐变、阴影/模糊、持续扫描线、整屏闪烁、数字老虎机滚动。

### 5.2 手势与导航（设计意图；精确判定以共享契约/E 实现为准）

| 屏幕 | 输入 | 动作 | 判定/备注 |
| --- | --- | --- | --- |
| 主屏 | 轻点 tap | 下一个 phase（NORMAL→PACE→WARN80→CRIT95→OVER→STALE→OFFLINE→NORMAL） | 位移 < 24px 且 ≤15 ticks（~500ms）；UP 时触发 |
| 主屏 | 左/右滑 | 切 provider（`CLAUDE→CODEX→OPENCODE` 循环，dir=±1） | `|dx|≥48` 且 `|dx|>1.5·|dy|`；右滑 dir=+1，左滑 dir=-1 |
| 主屏 | 长按 | 进入 PULSE | ≥18 ticks（~600ms）且未离开位移 slop、不触发横滑 |
| 主屏 | 上滑（dy<0） | 进入 PULSE | `|dy|≥48` 且 `|dy|>1.5·|dx|` |
| 主屏 | 下滑（dy>0） | 进入 COMMAND DECK Hub | 同上；自内容区起手，避免与边缘手势冲突 |
| PULSE | 轻点 / 长按（≥18 ticks） | 返回主屏 | 左右滑仍切 provider；保留原 tap/swipe 主机回放语义时只在 PULSE 激活 |
| PULSE | 左/右滑 | 切 provider | 与主屏同阈值 |
| HUB | 轻点 | 选择下一行 `selected=(selected+1)%6`（DISPLAY→SOUND→…→PAIR DEVICE→DISPLAY） | 每行命中区 ≥60px 高（行 52 + 间距 8） |
| HUB | 上滑（dy<0）或长按 | 返回主屏 | 与进入手势方向对称；下滑/横滑忽略或维持当前选中 |
| 页面过渡（可选） | L1↔PULSE/HUB | 120–200ms ease-out 淡入/位移 ≤8px；减少动态时瞬切 | 不做弹簧；不延迟输入 |

手势防误触要点：横向与纵向互斥用 1.5 倍轴向约束；长按必须无位移；一次按压只触发一个手势（`gesture_fired`）；HUB/PULSE 返回后状态保持；不修改原有 host replay（tap/swipe_left/swipe_right）行为。

---

## 6. 引擎可实现性映射（Raylib Lite 兼容边界）

| 目标元素 | 可用 `av_draw.h` 原语 | 说明 |
| --- | --- | --- |
| 主环底轨 / 活动弧 | `av_draw_ring_arc(cx,cy,R,W,start,sweep,color)` | 解析覆盖率抗锯齿；角度 0°=东，顺时针；目标 120°→(120+sweep)° |
| WARN/CRIT/OVER 斜纹 | `av_draw_ring_hatch(cx,cy,R,W,start,sweep,spacing_px=8,thickness≈2.5,void)` | 45° 斜纹裁在给定环扇区内；仅活动弧（OVER 为全 300°） |
| 信号端帽 / 顶栏 `●` | `av_draw_disc(x,y,r,color)` | 端帽 r=8；顶栏点 r=4；AA 覆盖率 |
| 刻度 / 双刻度 / RESET 箭头 | `av_draw_line_aa(x0,y0,x1,y1,width,color)` | 刻度 2px；CRIT 每刻度 ±2px 平行双线；箭头 3 条 2.2px 线（圆头用胶囊 SDF 或平端线与目标近似） |
| 状态胶囊 / 卡片 / Hub 行 / 左侧竖条 / WK 段 | `av_draw_round_rect_fill` / `av_draw_round_rect_stroke`（或先 fill 后覆盖 stroke） | 胶囊 R20 h40；卡片 R8；WK 段 R2；描边为内描边 1px/2px（SDF 差分） |
| PULSE 分隔细线 / 1px 边框 | `av_draw_rect_aa` / `av_draw_line_aa` | 1px 分隔线 x=56..424, y=137..138 |
| 全部文字 | `av_text_draw*`（`AV_FACE_DISPLAY`、`AV_FACE_DISPLAY_BOLD`、`AV_FACE_MONO`） | 所有目标字号均在契约允许清单内：DISPLAY 20/22/24/30；DISPLAY_BOLD 22/36/40/48/104/112；MONO 12/13/14/16/18；tracking 0/1/2 |

**字形覆盖核实（fontTools 检查 TTF cmap）**

| 字符 | Rajdhani SemiBold/Bold | JetBrains Mono Medium | 目标处理 |
| --- | --- | --- | --- |
| `·` U+00B7 / `≈` U+2248 / `–` `—` | 有 | 有 | 直接字形 |
| `→` U+2192 / `←` | **无** | 有 | 目标图用 3 条矢量线绘制 →（与 `av_draw_line_aa` 兼容）；主屏/PULSE 卡均不用 Rajdhani 字形画箭头 |
| `●` U+25CF / `▲` / `✕` | **无** | 有 | `●` 用 `av_draw_disc`；`▲`/`✕`/`◌` 不在 `av_font` 支持字符集，本批目标不使用（WARN/CRIT 章仅文字 `EASE OFF`/`WRAP UP`/`HOLD`） |
| `•` / `◌`（Mono） | `•` 有、Mono 有 `◌` | — | 未使用 |

> 给 A/B/C/D 的接口提醒：`av_font.h` 契约把 `→`/`●` 列为支持字符，但 Rajdhani 源字体没有这两个 glyph。A 的生成脚本若严格执行“缺字形报错”，会需要把 DISPLAY 的 `→`/`●` 回退到 Mono 字形、或在 C 端用矢量线/圆盘（建议，正是本目标的画法）。实现时请勿让 `RESET ... → ...` 出现 tofu 或丢箭头。

**写法约束**
- 所有形状用平涂 + 解析覆盖率（`cov = clamp(0.5 - sdf, 0, 1)`），无渐变、无阴影、无模糊、无外发光。
- 斜纹是 45° 周期条带（`u=(x+y)/√2`，间距 8px、粗 2.5px），乘在环扇区覆盖率上；OVER 满环且不向下叠底轨。
- 文本按 `av_text_draw*` 的 `y_top` 行盒顶部对齐；提示/副文/卡内文字均按上表整数坐标。
- Pillow 逐字符 advance 取整（Mono 16=10px/字、18=11、14=8、12=7）；若 C 侧 `av_text_measure` 因取整差 1–2px，居中元素以 `cx` 为中心即可，不改变层级。

---

## 7. 自检清单

### 7.1 脚本自动检查（已通过）

运行：`python design/polish-v0.3/render_targets.py`

`layout-audit.json` 中 6 屏均应满足：
- [x] `all_text_within_canvas = true`：所有文本 ink bbox 在 [0,480) 内。
- [x] `no_text_ink_overlap = true`：同屏任意两段文本/箭头的墨迹 bbox 不相交。
- [x] `min_font_px_ge_12 = true`：最小字号 12px（hint）；子文案 13；标签 14；无 <12px 文字。
- [x] 主屏 4 图 `text_clears_ring_band = true`（`geometry.text_ring_overlap_px = 0`）：文本 alpha 与 300° 环带（含底轨）重叠像素 = 0（顶栏 `//` 斜杠距环 ≥3.8px）。
- [x] PULSE `card_text_inside_cards = true`：卡内标题/重置行/百分比均在卡片内缩（左右 ≥8px、上下 ≥4px）。
- [x] HUB `row_text_inside_rows = true`：行序号/标签/摘要均在行卡内缩（左右 ≥8px、上下 ≥6px）。
- [x] `current-metrics.json`：目标 `unique_colors` 938–1215（当前 9，≥100×）；`off_palette_blend_ratio` 0.70–1.40%（当前 0.00%）；`nonblack_ratio` 目标 L1 11.9–13.9% vs 当前 11.5%；PULSE 26.9%、HUB 59.1%（卡片底面积）。
- [x] 二次运行产出相同 PNG（确定性；无网络/外部字体依赖）。

### 7.2 肉眼 / 实机验收（1:1 像素，勿缩放查看）

1. **边缘**：50–100% 放大环外/内缘，无 2° 折线折角；绿帽为光滑圆；斜纹为平滑 45° 平行条；胶囊/卡片圆角无阶梯；文字笔画有灰阶 AA，无 10px 方块台阶。
2. **层级（3 秒测试，50–80cm）**：第一眼 `64`；第二眼状态章/色（CRUISE 描边绿、EASE OFF 黄底黑字、WRAP UP 橙底黑字、HOLD 红底黑字）或 OVER 满环；第三眼 `OUT ≈ 23m` 与 `RESET 02:14:08 → 22:40`。眯眼/灰度化后层级仍成立（主数字 > 章 > ETA > RESET > WK > 提示）。
3. **无重叠/溢出**：顶栏文字不碰顶刻度/环；provider/hero/LEFT/ETA/章均在环内且边缘不碰环；副文在环外下方；RESET 行与 WK 行间距清晰；PULSE 卡内不压边；HUB 六行与底部提示不重叠；四角不被 R60 圆角裁切（逐项可对照 `layout-audit.json` ink bbox）。
4. **字形与符号**：`·` 居中点、`≈` 双波浪、`→` 箭头清晰不显示为 `?`/`->`/`~`；`● DEMO` 为真实圆盘+文本；`%` 与数字同底；无缺字/裁字。
5. **对比度**：所有文字对背景 ≥4.5:1（bone 18.1、ash 6.5、signal 17.8、caution 13.2、critical 7.3、over 5.8、sync 14.3）；填充章黑字 ≥5.75:1；底轨/刻度仅装饰不承载必读信息；实机查 0 渐变/0 模糊/0 阴影。
6. **状态差异**：WARN80 黄弧+斜纹+黄底章+黄副文；CRIT95 橙短弧+斜纹+双刻度+橙章+橙副文；OVER 红满环+全斜纹+无帽+红 `0%`/`OVER +4%`；底栏 WK 始终骨白 41% 不随状态变色（OVER 也是 bone，按 brief 统一骨白）。
7. **动效（实机/仿真）**：切 phase 时弧长 260ms 缓出、端帽跟随、不闪屏；倒计时每秒减 1 且切 phase/provider 重新锚定；OVER/STALE 等语义不误走表；PULSE/HUB 手势不误触。

### 7.3 480 安全区与最小字号约束

| 规则 | 值 | 本批目标执行情况 |
| --- | --- | --- |
| 画布 | 480×480 物理像素，1:1 栅格化（禁止再放大） | 全部目标 1:1 |
| 内容安全区 | `x∈[56,424]`、`y∈[44,424]` | 主体遵守；例外见下行 |
| 例外 1：主屏 WK 行 | brief 指定 `10×18×14` 段 + Mono 16 值 → 总宽 408px，`x=36..444`（超安全区 20px/侧，未溢出屏幕；R60 圆角在 y≥420 才开始，不裁切） | 目标保留 brief 规格；若 C 严格要求安全区，回退方案见 §8-1（350px 可完全落进 56..424） |
| 例外 2：底部提示 | 主屏/PULSE `y=444..453`；HUB `y=454..463`（均在 y>424 的下缘留白区；居中，远离 R60 圆角裁切；非交互） | 按 brief 保留 |
| 例外 3：HUB 行 | `x=28..452`（POLISH §2 指定左右边距 28），行 y=92..444，超出 56..424 安全区但距屏幕边 ≥28px；R60 圆角处（y≥420）x=28 仍在圆角切线内（y=444 时圆角内缩仅 ≈0.1px） | 按 Hub 专属契约 |
| 例外 4：顶栏 `//` | `//` 斜杠 ink y=42..59（字母 y=44..57，基线 57）；仅斜杠装饰性超出 y_min=44 2px，与环保持 ≥3.8px 间距 | 可接受；如需绝对严格，顶栏基线需上移或降字号（与 brief 18px 冲突） |
| 最小字号 | **辅助文字 ≥12px**（提示 12、副文 13）；**正文/标签 ≥14px**（LEFT/摘要/页码 14）；provider/WK 16；顶栏 18；章 20；重置 22–24；ETA 30；Hero 104/112 | 全部满足；禁止 <12px |
| 最小触控区 | 参考 D9/HUB 行含间距 60px（52+8）；主屏整屏可点；PULSE 返回整屏/长按 | 由 E 实现，设计已留足命中 |
| 文字/环间距 | 主屏文本与环带重叠像素 = 0；副文距环外缘端点 ≥4.6px | 脚本检查通过 |

---

## 8. 与 brief 的偏差 / 风险 / 待裁项

1. **WK 行宽 vs 安全区（brief 内部冲突）**：`10×18×14` 段（含 4px 缝）=216px，加 `WK`（Mono16=20）与 `41% · MON 00:00`（Mono16=150）最少 386px，即使零间距也超过 56..424 的 368px；目标按 brief 原规格居中为 408px（x=36..444），不重叠不溢出屏幕但超安全区 20px/侧。**回退方案**：段改为 `16×12`（条 196px）+ 值 Mono 14（120px）+ `WK` Mono 14（16px）+ 间距 8/10 = 350px → x=65..415 完全落入安全区（字号仍 ≥14）。请 C/D/主代理裁定优先 brief 图形规格还是严格安全区。
2. **端帽尺寸**：`design-spec.md §3.4` 写“直径 8px”，但 `tokens.json` `signal_cap_px=8`、现有固件 `CAP_RADIUS=8`、mockup 实测端帽约 18–19px。目标图取 **半径 8（直径 16px）**，与现有代码/mockup 一致；若 A/B/C 按“直径 8”实现（半径 4），端帽会明显偏小，建议统一为半径 8 并修正旧规范措辞。
3. **Rajdhani 缺 `→`/`●`**：字体实测无这两个 glyph，而 `av_font.h` 支持字符表含它们。目标图用矢量箭头/圆盘解决；需 A 明确缺字回退策略（Mono glyph 或要求 C/D 用 `av_draw_line_aa`/`av_draw_disc`），否则 `RESET ... → ...` 可能丢箭头或触发构建报错。同理 `▲`/`✕`/`◌` 不在契约字符集：目标章不带图标（WARN/CRIT/OVER 仅文字），与旧 mockup 的 `▲`/`✕` 不同；如需图标需 B 提供矢量图元，v0.3 不做。
4. **文案差异待锁定**：
   - 目标按 brief：WARN80 副文 `Keep some in reserve.`、CRIT95 副文 `Hold the big push.`、CRIT 章 `WRAP UP`、WARN 章 `EASE OFF`（实际 `av_phase_chip(WARN80)`）；`DECISIONS.md` D5 还出现短版 `Wrap it up.` 与完整版 `Save the big push for reset.`，请文案/主代理锁定唯一版本（固件当前代码已用 brief 版本）。
   - OVER 重置行：目标保留 `RESET 02:14:08 → 22:40`（与 mockup 05 一致）；`design-spec.md §4.1` 曾建议 `已触顶 · 22:40 回满`/`Limit reached · back at 22:40`。brief 未要求替换，若 C 采用替代句，垂直基线需重新校（现预留 7px 上方间距）。
   - PULSE 卡第二行文案（`RESET 02:14:08 → 22:40` / `RESET MON 00:00`）与 `AGE` 行位置为 F 的设计提案，`av_secondary.h` 只规定字段要点；允许 D 在保持层级/字号/边距的前提下微调。
5. **顶栏 `. //` 超出 y=44 约 2px**：Mono 18 下斜杠自然下探；字母 ink 正好在 44..57（基线 57）。若必须绝对遵守 safe area，需顶栏 y_top≥40 但会与环顶间距离缩小（数字/环间隙 <2px），不推荐；保持现状并记录例外。
6. **HUB 无顶栏**：目标 Hub 不画 `TOKEN DIAL // 01`/`● DEMO`，以 `COMMAND DECK` + `01 / 06` 替代，换取 6×52px 行 + 底部提示；若必须保留顶栏，需将行高压到 ~46px 或删提示，与 `POLISH §2`（52px 行高 + 提示）冲突。
7. **指标边注**：`edge_gradient_mean` 当前 7.05 vs 目标 6.79，说明梯度均值不能单独证明 AA；评判清晰度请用 `unique_colors`（9→1080）与 `off_palette_blend_ratio`（0→0.87%）。
8. **验证边界**：本交付只是设计目标与离线渲染，不是实机验收；C/D 实现后需由 G 按 `evidence/firmware/v0.3/**` 截图矩阵复核，并允许与目标存在 ±2px 的实现偏差。
9. **字体 advance 差异**：脚本用 Pillow 逐字符取整 advance；A 的字库生成脚本若采用不同取整，居中行可能偏移 1–2px，不影响布局与层级，但 QA 对像素时请以 ink bbox ±2px 容差判定。
