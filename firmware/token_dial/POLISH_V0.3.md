# Token Dial · v0.3 美学与清晰度打磨冲刺（POLISH_V0.3）

> 2026-12-21 · 主代理制定 · 7 路并行工作流
> 目标：彻底替换当前“位图放大字 + 锯齿”观感，做到真正 480×480 像素级清晰、优雅、流畅、有层次；并新增 PULSE 详情 / COMMAND DECK Hub / 实时倒计时等基础功能。

## 1. 当前实机问题（来自 `mosaico.py iris screenshot`）

- Hero `64`、标签、STR `RESET` 等全部是 5×10 默认位图字体按整数放大：笔画粗块、无抗锯齿、字形不成比例，完全没有设计稿的 Rajdhani/JetBrains Mono 气质。
- 圆环用 2° 折线线段拼成：内外边缘都有折角/锯齿；刻度、信号帽、状态章轮廓发硬。
- 文案层级不清：`LEFT`、`OUT`、`CRUISE`、`RESET`、`WK` 字重几乎一样，缺少“主数字 > 状态 > ETA > 辅助标签 > 注释”的层级。
- 静态感强：没有切换过渡、没有倒计时走动；缺少 PULSE / Hub 等可探索的第二层功能。
- 符号被降级成 ASCII 替代：`→` 显示为 `->`，`≈` 显示为 `~`，`●` 用圆点，设计意图丢失。

## 2. v0.3 美学方向（Crisp Instrument）

- **字体真实化**：使用仓库内 OFL 字体生成抗锯齿 alpha 字形位图，直接嵌入固件：
  - `Rajdhani SemiBold/Bold`：hero 数字、状态章、重置行、ETA。
  - `JetBrains Mono Medium`：顶栏、provider、LEFT/OUT/WK 微文案、底部提示。
  - 支持符号：`→ ≈ ● · — – •`。
  - 每个字形在 480×480 物理像素下**精确 1:1 光栅化**（不再放大），逐像素 alpha 混合到设备帧缓冲。
- **Analytic AA 矢量图形**：圆环、弧、信号帽、圆点、刻度、状态章圆角矩形、斜纹、虚线全部用解析覆盖率（SDF）做抗锯齿，边缘平滑；不要再用折线硬拼。
- **视觉层级**：
  - 顶栏：`TOKEN DIAL // 01` JetBrains Mono 18 / 骨白；右侧 `● DEMO` 同步青圆点 + Mono 18。
  - 环内：provider `CLAUDE CODE · 5H` Mono 16 宽字距 ash；hero 数字 Rajdhani Bold **112px** 骨白 + `%` Rajdhani Bold 40 信号色；`LEFT` Mono 14 ash；ETA Rajdhani SemiBold 30 骨白；状态章 Rajdhani SemiBold 20 字高约 40 圆角胶囊（2px 描边/或填色+黑字，按状态色）。
  - WARN/CRIT 保留副文 `Keep some in reserve.` / `Hold the big push.` Mono 12/13；OVER 显示 `OVER +4%` + `HOLD`。
  - 环下：`RESET 02:14:08 → 22:40` Rajdhani SemiBold 24（标签 RESET 用 ash 或整体骨白，箭头符号要清晰）；`WK` 10 段条（每段 18×14，圆角 2，填充骨白）+ `41% · MON 00:00` Mono 16。
  - 底部提示 `TAP: STATE  ·  SWIPE: SOURCE` Mono 12，降低亮度 ash，不要抢主体。
- **颜色 token**（与设计一致，见 `av_theme.h`）：void `#000000`、bone `#F0EEE4`、ash `#8A8F98`、track `#2A2E35`、signal `#C7FF3A`、caution `#FFC400`、critical `#FF6A00`、over `#FF2E4C`、sync `#4DE8FF`。
- **动效（流畅感）**：
  - 切换 phase/provider 时，主亮弧从旧百分比以 cubic ease-out 在 260ms（约 8 个 30Hz tick）过渡到新值，信号帽随弧端移动；百分比数字可切换即显（或短暂交叉淡化）。
  - 状态色可线性过渡或直接切换，但弧长过渡必须顺滑。
  - 倒计时每秒 -1（仅在 NORMAL/PACE/WARN80/CRIT95/OVER 有效，最低为 0；切换阶段/provider 时重新锚定）。
  - 扫动结束可给 10px 轻微回弹/高光？保持克制，以清晰稳定为先。
- **功能扩展**：
  - **PULSE 详情屏**：在主屏长按（≥18 ticks ≈600ms 不移动）进入；显示 provider、大号剩余值、5H 与 WK 两个窗口卡片（label/minutes/剩余百分比/reset 时刻）、底部 `LONG PRESS: BACK`；长按或点击返回主屏。
  - **COMMAND DECK Hub 屏**：在主屏向下滑（|dy|≥48 且 |dy|>1.5|dx|）进入；单屏 6 行：`DISPLAY / SOUND / HAPTICS / FOCUS / SYSTEM / PAIR DEVICE`，每行右侧简短摘要（如 `AUTO 60s`、`OFF`、`STD`、`DND 22-08`、`LANG EN`、`UNPAIRED`）；选中行高亮（骨白左竖条 + 信号色文字/描边），tap 移动选中行，向上滑返回主屏，长按返回主屏。不写存储（演示交互）。
  - 主屏向上滑也可进入 PULSE；左右滑仍切 provider；主屏 tap 仍切下一个 phase。

## 3. 共享契约（必须严格遵守；签名已写入头文件）

组件目录：`D:\Mosaico\agent_vane_ws\projects\token_dial\components\app_game_runtime\`

### `av_theme.h`（主代理已写，只读）
颜色宏 + 屏幕常量。

### `av_font.h`（A 实现）
```c
int  av_font_line_height(av_font_face_t face, int px);
int  av_font_cap_height(av_font_face_t face, int px);
int  av_text_measure(av_font_face_t face, int px, int tracking, const char *text);
void av_text_draw(av_font_face_t face, int px, int tracking, const char *text, int x, int y_top, Color color);
void av_text_draw_centered(av_font_face_t face, int px, int tracking, const char *text, int cx, int y_top, Color color);
void av_text_draw_right(av_font_face_t face, int px, int tracking, const char *text, int right_x, int y_top, Color color);
```
- face: `AV_FACE_DISPLAY`（Rajdhani SemiBold）、`AV_FACE_DISPLAY_BOLD`（Rajdhani Bold）、`AV_FACE_MONO`（JetBrains Mono Medium）。
- `y_top` 是行盒顶部；返回/绘制均按行盒顶部对齐。`tracking` 是额外字距像素（可 0/1/2）。`av_text_measure` 返回字符串绘制宽度（含 tracking）。
- 支持的字号：
  - DISPLAY: 18,20,22,24,26,28,30,32,36,40,48,64
  - DISPLAY_BOLD: 18,20,22,24,26,28,32,36,40,48,64,88,104,112
  - MONO: 12,13,14,16,18,20
- 支持字符：ASCII 32..126 + `·`(U+00B7) `–`(U+2013) `—`(U+2014) `→`(U+2192) `←`(U+2190) `≈`(U+2248) `●`(U+25CF) `•`(U+2022)。缺字形生成脚本必须报错；运行期未知字符跳过/绘制空白不得崩溃。
- 实现建议：离线 Pillow 按目标 px 直接光栅化（FreeType）生成 8-bit alpha 蒙版，紧裁 bbox + 每字形 advance/bearing；C 侧用 `DrawPixel` alpha 混合。数据放 `av_font_data.c`（可拆分），必须无动态内存分配于绘制路径；初始化可惰性（无初始化也行，静态数据直接可读）。

### `av_draw.h`（B 实现）
```c
void av_draw_ring_arc(float cx, float cy, float radius, float width, float start_deg, float sweep_deg, Color color);
void av_draw_ring_dashed(float cx, float cy, float radius, float width, float start_deg, float sweep_deg, float dash_deg, float gap_deg, Color color);
void av_draw_ring_hatch(float cx, float cy, float radius, float width, float start_deg, float sweep_deg, float spacing_px, float thickness, Color color);
void av_draw_disc(float cx, float cy, float radius, Color color);
void av_draw_line_aa(float x0, float y0, float x1, float y1, float width, Color color);
void av_draw_rect_aa(float x, float y, float w, float h, Color color);
void av_draw_round_rect_fill(float x, float y, float w, float h, float radius, Color color);
void av_draw_round_rect_stroke(float x, float y, float w, float h, float radius, float thickness, Color color);
```
- 角度：0°=右（东），屏幕坐标顺时针增大（y 向下）；主弧 `start=120, sweep=300`。
- 所有图元用解析 SDF 覆盖率 + `Color.a`（≤255）经 `DrawPixel` 混合；禁止用粗折线拼接圆环。边缘覆盖率平滑；不依赖堆分配。
- `av_draw_ring_hatch` 在给定环形扇区内画斜纹（45°，用 `spacing_px/thickness`），用于 WARN/CRIT/OVER 状态纹理；`av_draw_ring_dashed` 按角度周期画虚线弧。

### `av_main_screen.h`（C 实现）
```c
void av_main_screen_reset(void);
void av_main_screen_draw(const av_game_view_t *view, uint32_t tick); /* tick: 30Hz monotonic tick */
```
- 自行维护动画状态（static，无堆分配）：检测 `hero_left_pct`/`provider`/`phase` 变化，260ms 弧长过渡；首次调用直接到位。
- 使用 `av_font` + `av_draw` + `av_theme`。布局见 §2；所有坐标 480×480 内，不重叠/不溢出。
- STALE/OFFLINE：灰虚线环、`~` 前缀保留（用矢量/文字均可，建议直接不显示 `~` 而是 dim 数值 + 虚线 + 状态章 `STALE · 32m` 或清晰 `~` 前缀）；UNPAIRED：`PAIR TO START` / `--`。
- 不修改模型/输入。

### `av_secondary.h`（D 实现）
```c
void av_pulse_draw(const av_game_view_t *view, uint32_t tick);
void av_hub_draw(int selected_row, uint32_t tick);
```
- PULSE：480×480 完整屏；顶栏 `TOKEN DIAL // 01` + `● DEMO`；标题 `PULSE`；provider 名；巨大剩余值 + 状态章；两个窗口卡片（5H: `WL`? 用 `5H` + 剩余百分比 + 重置时刻；WK: `WK` + 剩余百分比 + `MON 00:00`）；若 `age_minutes>0` 显示 `AGE 32m`；底部 `LONG PRESS: BACK`；保留状态色和统一字体/AA。
- HUB：标题 `COMMAND DECK`；6 行（行高 52，左右边距 28，间距 8；选中行高亮，圆角/描边）；左侧序号/标签，右侧摘要（`AUTO 60s`、`OFF`、`STD`、`DND 22-08`、`LANG EN`、`UNPAIRED`）；底部 `TAP: SELECT · SWIPE UP: BACK`。使用 `av_theme` / `av_font` / `av_draw`。

### `app_game_runtime.c`（E 集成 + 输入/功能）
- 保留 `raylib_lite_game_module_v1_t` ABI、状态哈希/JSON、render `frame_available` 逻辑、旧 tap/左右滑语义。
- 新输入：
  - 主屏：tap → `av_game_next_phase`；左右滑 → `av_game_next_provider(dir)`；**长按 ≥18 tick（无移动）** 或 **上滑** → PULSE；**下滑** → HUB。
  - PULSE：tap 或长按 → 返回主屏；左右滑仍切 provider。
  - HUB：tap → `selected_row = (selected_row + 1) % 6`；上滑或长按 → 主屏；左右滑忽略或切 provider（保持简单）。
  - 不得误触：移动/对角线/短滑按原规则；注意保留原 host replay 行为（tap、swipe_right、swipe_left）。
- 倒计时：在调用渲染前复制 `av_game_view_t` 并根据 `tick` 衍生每秒递减的 `reset_seconds`（仅当原始 `reset_seconds>0` 且 phase 非 STALE/OFFLINE/UNPAIRED/DEMO? DEMO phase 单独 enum 不用；仅主流程有效）；当 raw.reset_seconds 变化（阶段/provider 切换）重新锚定；不要修改模型状态。
- CMake/host：`components/app_game_runtime/CMakeLists.txt` 增加新源文件；`projects/token_dial/game.sim.json` 的 sources 同步加入所有新 C 文件（用相对项目路径）。`app_game_runtime.c` 是唯一编辑该文件的人。

## 4. 文件所有权（严禁越界）

- **A FONT**：`components/app_game_runtime/av_font.h`（已存在，不可改签名；可补注释）、`av_font.c`、`av_font_data.c`（可加 `av_font_internal.h`）；`token_dial/tools/build_firmware_fonts.py`、`token_dial/tools/firmware_font_config.json`（可选）。
- **B DRAW**：`components/app_game_runtime/av_draw.h`（已存在）、`av_draw.c`。
- **C MAIN**：`components/app_game_runtime/av_main_screen.c`（可加内部 `.h`）。
- **D SECONDARY**：`components/app_game_runtime/av_secondary.c`。
- **E RUNTIME**：`components/app_game_runtime/app_game_runtime.c`、`components/app_game_runtime/CMakeLists.txt`、`projects/token_dial/game.sim.json`。
- **F DESIGN**：`token_dial/design/polish-v0.3/**`、`token_dial/docs/polish-v0.3.md`（及必要 design 资产）。
- **G QA**：`token_dial/tools/qa_v03.py`、`token_dial/evidence/firmware/v0.3/**`（不修改产品代码）。
- 禁止：修改 `D:\Mosaico\homing`、`desk_clock`、`esp-mosaico-claw`、外层仓库、`token_dial/tools/verify_firmware.py`（除非 QA 指定），禁止 `git commit/push`，禁止触碰设备的刷写/重启/恢复（G 只可只读截图/状态，且用官方 `mosaico.py`）。不要并发运行 `mosaico.py game sim/build` 以免共享 build 目录冲突；纯 C 语法检查可用已安装 `D:\Mosaico\agent_vane_ws\.tools\host-cc\bin\cc.cmd` 或 `riscv32-esp-elf-gcc` 对临时副本做 `-fsyntax-only`，不要改引擎缓存。

## 5. 验收（主代理整合后执行）

1. `verify_firmware.py`（host sim + 模型测试 + `.irisfw`）全过；`game build --target iris` 成功。
2. `mosaico.py iris system-update` 安装到设备（无需下载模式）；实机截图呈现清晰字体/平滑圆环/层级分明；tap/右滑/左滑与 PULSE/Hub/长按/下滑/倒计时按预期工作。
3. 设备截图为 480×480；主屏、PULSE、Hub 均无文字裁切、重叠或越界；文字与环不碰撞。
4. QA 矩阵：3 provider × 主要 phase（NORMAL/PACE/WARN80/CRIT95/OVER/STALE/OFFLINE）+ PULSE + HUB，截图保存 `token_dial/evidence/firmware/v0.3/`。
5. Host 仿真 30Hz 帧耗时记录（`host_render_ms` 不高于原 0.6ms 太多；可接受 <3ms）。
