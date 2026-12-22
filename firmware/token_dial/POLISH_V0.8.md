# Token Dial · v0.8「Direct Touch & Full-Screen Lens」契约

> 2026-12-22 · 主代理制定 · 5 路并行
> 基线：v0.7.0 已安装；真实 OpenCode 官方 usage → opencode_live → push_service 常驻心跳 → 设备 `● LIVE`；样图对齐主屏已验收。
> 目标：修复“交互糟糕 + 屏幕没用满 + 实际功能不足”：
> 1) 所有屏幕直接点选（MAIN 点表盘进详情、HUB 点磁贴直达、SUBPAGE 点行直接调整、全局返回箭头）；
> 2) 真实 5H / WK / 30D 三窗口上屏：MAIN 横滑切窗口镜头，DETAIL PULSE 三窗口卡片点击回主屏并选中对应窗口；
> 3) 屏幕利用率与美学：HUB 改 2×3 磁贴+图标、PULSE 三窗口卡片填满全屏、更大的触控目标、统一的返回箭头与渐变材质；
> 4) 提供 v0.8 QA 所需稳定 hit-test API 与几何常量。

## 核心数据契约（所有子代理必须遵守；由 CORE 落盘）

### av_game_view_t 新增字段（components/app_game/include/app_game.h）
```c
int week_reset_seconds;   /* weekly reset countdown seconds (>=0; 0 = unknown) */
int extra_left_pct;       /* 30D/extra remaining 0..100; -1 = unavailable */
int extra_reset_seconds;  /* 30D/extra reset countdown seconds (>=0; 0 = unknown) */
```
- 现有 `hero_left_pct` 保持为 5H primary 剩余；`week_left_pct` 为 weekly 剩余；`reset_seconds/reset_clock` 为 5H；`week_reset_clock` 保持 host 发来的紧凑倒计时字符串（如 `5d13h`，可用于展示/兼容）。
- DEMO（app_game.c 样例表）：`week_reset_seconds = 266400` (3d03h)；`extra_left_pct` 按 provider：Claude 71 / Codex 82 / OpenCode 76（UNPAIRED 为 -1）；`extra_reset_seconds = 2332800` (27d)（UNPAIRED 0）。所有现有 phase 相同 extra 值即可。

### av_ui_state_t 新增字段（components/app_game_runtime/av_ui_state.h）
```c
int lens; /* selected MAIN window: 0=5H, 1=WK, 2=30D; transient, default 0 */
```
- `av_ui_state_init()` 置 0；`reset_session_state()` 复位；不写入 NVS 偏好（av_prefs 不改，非法/缺省按 0）。
- CORE 负责。

### AVL1 64B 保留字节编码（版本/长度/格式串不变；reserved[6]）
```
offset 58 reserved[0] = extra_left_pct (0..100) 或 0xFF=无 extra
offset 59 reserved[1] = 0x80 (扩展标记；v0.6 旧包为 0 => 无 extra / week_reset 0)
offset 60 reserved[2] = extra_reset_hours & 0xFF (u16 LE，低字节)
offset 61 reserved[3] = extra_reset_hours >> 8
offset 62 reserved[4] = week_reset_hours & 0xFF (u16 LE)
offset 63 reserved[5] = week_reset_hours >> 8
```
- host `push_device.pack_snapshot`：
  - weekly 窗口 `resets_at - observed_at`（秒）取 floor hours（≥0，clamp 65535）→ week_reset_hours；无 weekly/无 resets -> 0。
  - extra 窗口（role=="extra" 或 id=="extra_monthly"；mock 里 opencode 有，claude/codex mock 无）→ `extra_left_pct = round(100-used_pct)` clamp 0..100；`extra_reset_hours = floor(delta/3600)` clamp 65535；无 extra -> reserved[0]=0xFF, marker 0x80, hours=0。
  - **所有新包都写 marker=0x80**（即使无 extra）；旧测试断言 reserved 全 0 的需更新为对应期望值。
  - unpack_packet 保持返回 `reserved_hex`，并新增 `extra_left_pct`（无= -1）、`extra_reset_hours`、`week_reset_hours`、`has_extra`。
  - `bridge/tests/test_push_device.py` 与 `bridge/tests/test_push_service.py` 如断言旧保留字节需更新；全量 bridge 测试必须通过。
- 固件 `av_live.c` `av_live_get_view()`：
  - marker==0x80 时解析 extra/week；extra[0]==0xFF → `extra_left_pct=-1`, extra_reset_seconds=0；否则 `extra_left_pct=clamp(0..100)`、`extra_reset_seconds=extra_hours*3600`；`week_reset_seconds=week_hours*3600`；marker!=0x80（旧包）→ `extra_left_pct=-1`, `extra_reset_seconds=0`, `week_reset_seconds=0`。
  - marker==0x80 且 extra_left_pct !=0xFF 但 >100 时按无效包拒绝（RPC 返回拒绝状态，不提交）。
  - `av_live_set_packet` host 直测路径也填这些字段；`av_live.h` 结构体/`_Static_assert` 不变（reserved 仍 6B）。
  - 旧 evidence 自测/静态契约：verify_v06_contracts 只检查格式/常量，别改 64B/版本/偏移。

## 交互模型（CORE 在 app_game_runtime.c 实现；屏幕 hit-test 由各屏提供）

### 统一返回箭头（非 MAIN 屏：DETAIL/HUB/SUBPAGE/ABOUT）
- 顶栏最左画 2px 矢量 chevron：折线 (42,45)->(34,53)->(42,61)，颜色 AV_COL_BONE；品牌 "TOKEN DIAL // 01" 起始 x 从 40 改为 **56**（避免重叠）；右侧 LIVE/DEMO 白字+彩点保持 right=440、y=44。
- 返回点击热区（CORE 判定）：**x ∈ [24, 84], y ∈ [26, 68]**。
- MAIN 保持现状（品牌 x=40、无 chevron）。

### MAIN（`AV_UI_MAIN`）
- **点击**：
  - 顶栏左区 x<=240,y<=68：仅 DEMO 时 `av_game_next_phase()`（隐藏 QA/调试手势，触发 phase haptic）；LIVE 下无操作。
  - provider 行区 x∈[100,380], y∈[96,138]：仅 DEMO 时 `av_game_next_provider(+1)`（haptic switch）；LIVE 下无操作。
  - 其它区域（表盘/底部周条/AI 胶囊等）：进入 `DETAIL / PULSE`（haptic tap）。
- **横滑**：切换窗口镜头 `ui.lens`: 0→1→2→0；若 `view.extra_left_pct < 0` 跳过 2（0↔1）；触发 haptic switch。DEMO 与 LIVE 都可用（provider 切换改为点 provider 行）。
- **纵滑**：上滑 → DETAIL/PULSE；下滑 → HUB。**长按**：→ DETAIL/PULSE（保留）。

### DETAIL（`AV_UI_DETAIL`）
- 点击返回箭头热区 → MAIN。
- 点击 tab 栏：`int av_detail_hit_tab(int x,int y)`（av_detail_screen.h）返回 0/1/2 或 -1；命中则设 `ui.tab`（haptic tap）。
- 点击三窗口卡片：`int av_detail_hit_window(int x,int y)` 返回 0/1/2 或 -1；命中 0/1，或 2 且 `view.extra_left_pct>=0` → 设 `ui.lens=idx`，`ui.screen=MAIN`，haptic tap；否则忽略。
- 横滑：prev/next tab 循环；下滑/长按：MAIN。

### HUB（`AV_UI_HUB`）
- 点击返回箭头 → MAIN。
- 点击磁贴：`int av_hub_hit_row(int x,int y)` 返回 0..5 或 -1；命中则 `hub_row=row; subpage=row; sub_row=0; screen=SUBPAGE`（haptic tap）。
- 横滑：hub_row ±1 循环；纵滑（上/下）/长按：MAIN。

### SUBPAGE（`AV_UI_SUBPAGE`）
- 点击返回箭头 → HUB（保留 subpage/sub_row）。
- 点击行：`int av_subpage_hit_row(int x,int y,av_ui_subpage_t page)` 返回 0..count-1 或 -1；命中则 `sub_row=row`；若 SYSTEM row3(About) → screen=ABOUT（haptic tap）；否则 `adjust_setting(+1)`（调整自身 haptic；若未变化返回 true 给通用 tap haptic 可选）。
- 横滑：`adjust_setting(dir)`；纵滑上/下：行选择 ±1 循环；长按：HUB。

### ABOUT（`AV_UI_ABOUT`）
- 返回箭头热区、任意点击、纵滑、长按 → 回到 `SUBPAGE/SYSTEM/sub_row=3`（保留 v0.7 行为）。

### 屏幕 hit-test API（各屏实现并在头文件声明）
```c
/* av_detail_screen.h */
int av_detail_hit_tab(int x, int y);     /* 0=PULSE,1=LEDGER,2=LOG,-1 */
int av_detail_hit_window(int x, int y);  /* 0=5H,1=WK,2=30D,-1; 需与绘制卡片 rect 一致 */
/* av_hub_screen.h */
int av_hub_hit_row(int x, int y);        /* 0..5, -1 */
int av_subpage_hit_row(int x, int y, av_ui_subpage_t page); /* 0..count-1, -1 */
```
坐标均为 480×480 整数；命中区域必须留 ≥4px 容差/覆盖完整可点卡片。

## 分工与所有权（禁止 git commit/push；禁止刷机/restart/真实设备 RPC；禁止运行共享 build/设备；临时测试放 C:\Windows\Temp\opencode；不要改 homing/desk_clock/esp-mosaico-claw）

### CORE（core/runtime/protocol）——子代理 1
- 改：`components/app_game/include/app_game.h`、`components/app_game/app_game.c`、`components/app_game_runtime/av_ui_state.h`、`av_ui_state.c`、`av_live.h`、`av_live.c`、`app_game_runtime.c`、`bridge/av_bridge/push_device.py`、`bridge/tests/test_push_device.py`、`bridge/tests/test_push_service.py`（如需要）、`bridge/README.md`（协议表/说明）、`components/app_game/CMakeLists`（如需无）。
- 实现上述数据/协议/交互/runtime/haptic/动画状态（lens 切换时 arc 动画自然过渡）。
- hit-test 函数由屏幕代理实现，CORE 直接 include header 调用；如并行阶段找不到符号，先用临时 stub 语法检查，不写进仓库。
- 不要改 `av_main_screen.c`、`av_detail_screen.c`、`av_hub_screen.c`、`av_about_view.c`（只读参考布局坐标/各自 hit API 契约）。
- 自检：bridge unittest 全过；host 单 TU/临时 stub harness 验证 tap/swipe/lens 路由与 packet reserved 编解码；RISC-V 语法检查（如可行）；不改协议大小/版本/偏移。

### MAIN（主屏 + lens 视觉）——子代理 2
- 改：`components/app_game_runtime/av_main_screen.c`（+ 注释/头文件如需要）。
- v0.8 视觉：
  * 按 `ui->lens` 选择窗口：使用局部 `av_game_view_t` 覆盖，不改 view 原值：
    - lens0：hero=hero_left_pct, eta=eta_minutes, reset=reset_seconds/reset_clock, 后缀 `5H`，RESET 保持 `HH:MM:SS → HH:MM`；
    - lens1：hero=week_left_pct, eta=-1 (显示 `OUT —`), reset=week_reset_seconds, 后缀 `WK`，RESET 行改为紧凑倒计时 `RESET 5d13h`（无箭头/无 clock）；
    - lens2：若 extra_left_pct<0 回退 lens0；否则 hero=extra_left_pct, eta=-1, reset=extra_reset_seconds, 后缀 `30D`，RESET 紧凑 `RESET 27d06h`。
    - 紧凑格式：>=1d → `XdYYh`（YYYY=对 24 取模? 用 days + hours 两位数，如 `27d06h`；总小时>99? 不会；用 hours%24）；<1d 且 >=1h → `XhYYm`；否则 `Xm`；0/未知显示 `—`。
  * provider 行文字后缀随 lens 变（`CLAUDE CODE · 5H` / `· WK` / `· 30D`）；provider 行本身仍居中、原字号自适应。
  * 在 provider 与 hero 之间或环内合适位置加 **3 个 2px 圆点 lens 指示器**（仅当 extra 可用=3 点，否则 2 点；active=AV_COL_BONE，inactive=AV_COL_TICK_MINOR，中心 y≈133，不碰文字/环/安全区；若 `large` 模式可省略以免重叠）。
  * 保持 v0.7 样图对齐的其它所有布局/颜色/字号/安全区（顶部白字+彩点、环 cy230 R150 W20、AI 胶囊、无底部 hint、双语标签等）；`OUT —`/`OUT ≈ 23m` 混排保持；RESET 紧凑行字号可用 26/28 与现有 RESET 样式一致。
  * 注意 arc 动画：切换 lens 改变传入 `view` 的 hero_left_pct（局部副本）使 `anim_update` 平滑过渡；若 CORE 尚未落盘，先按 `av_ui_state_t.lens` 字段写，最终可编译。
  * 自检：host cc 语法/临时 stub 验证 lens0/1/2 输出分支与 reduce_motion/大号不越界；`verify_ui_assets.py` 0 ERROR；不跑共享 build/设备/commit。

### DETAIL（详情三标签 + 三窗口 PULSE）——子代理 3
- 改：`components/app_game_runtime/av_detail_screen.c`、`av_detail_screen.h`。
- 统一返回箭头：非 MAIN 顶栏 chevron + 品牌文字 x=56（按契约）。
- 新增 hit-test API 并保证坐标与绘制一致。
- PULSE 重设计（用满 480 屏）：
  * 顶栏 y44；tab 栏 y72..106（3 段，绘制与 `av_detail_hit_tab` 一致）；
  * 信息区：provider（如 `OPENCODE`）+ 状态 chip（CRUISE/EASE OFF等，按 phase）+ 大号剩余 `85%` + `OUT —`/`OUT ≈ 23m`；保持现有配色/字体与 LIVE/DEMO 语义；不要破坏 `LIVE`/`DEMO` 顶栏探针（顶栏白字+彩点）。
  * **三张窗口卡片**（5H / WK / 30D）横排填满宽度：建议区域 x=28..452, y≈258..428（3 卡各 ~132 宽，间隔 8-10）；每卡显示：窗口标签（5H/WINDOW 或 5H/WK/30D）、剩余大数字%、已用 `USED xx%`、重置（5H: countdown/clock 或 compact；WK: compact from week_reset_seconds / week_reset_clock；30D: compact from extra_reset_seconds；extra_left_pct<0 时显示 `—` 或 N/A）；选中 lens（ui->lens）卡片用 signal 2px 描边+微弱高亮，其余 hairline；卡片为可点区域；`av_detail_hit_window` 返回 0/1/2。
  * 保留底部 hint 但更新文案（可读、不超安全区）：英文如 `TAP: TAB/WINDOW · DOWN: BACK`；中文用字表已有字（可用 `点击/横滑: 标签 · 下滑: 返回` 并可加窗口提示，需通过 CJK 白名单）。
  * 色彩层次/不同 phase 样式（PACE caution/WARN/CRIT/OVER）保持原语义；LIVE 顶栏仍白字彩点。
- LEDGER：保持 3 窗口/账本信息但适配新增字段；若 `ui->live` 则明确显示样例/非实时（例如右侧 `SAMPLE LEDGER · NOT LIVE` / 中文已有字；EN 也可 `DEMO LEDGER · NOT LIVE`），避免把演示账本当真实。填满屏幕并保持对比度。
- LOG：保持 7 天柱图与隐私条；`ui->live` 时明确 `LOCAL SAMPLE · NOT LIVE`（或等效）；填满屏幕。
- 自检：host cc 编译/临时 stub 画 PULSE/LEDGER/LOG 三 tab（配 view 86%/41%/extra 76）并导出 PNG 或断言；`verify_ui_assets.py` 0 ERROR；中文字符必须都在 `av_ui_cjk_strings.txt` 白名单内（只用已有字；如确需新字告知主代理）；不共享 build/设备/commit。

### HUB（2×3 磁贴 + 子页直点）——子代理 4
- 改：`components/app_game_runtime/av_hub_screen.c`、`av_hub_screen.h`。
- 统一返回箭头（chevron + 品牌 x=56）。
- HUB 重设计为 2×3 磁贴网格：
  * 标题区保留 `COMMAND DECK // SETTINGS 01 / 06`（或适配 2×3 磁贴的更紧凑标题），不越安全区；
  * 磁贴：2 列 × 3 行，x=28..228 与 236..436（宽 200），y=110..208 / 216..314 / 322..420（高 98，gap 8）左右；或等效安全布局（底部 hint y=442 保留可读，ink ≤458）；每块圆角渐变卡片，选中 tile signal 2px 描边 + 左侧呼吸竖条/柔光；内容：左上大号序号 `01`..`06`（Display Bold 30-34），右上/下方简洁矢量图标（6 个：display/speaker/haptic/focus/system/pair，用 av_draw 线/圆/矩形画，24px 级别，颜色 ash/bone/signal），标题（DISPLAY/SOUND/HAPTICS/FOCUS/SYSTEM/PAIR DEVICE，CJK 用现有标题函数），底部 summary（`av_ui_hub_summary`，mono 13/14，BONE 或 ASH）。
  * `av_hub_hit_row(x,y)` 必须与磁贴 rect 一致返回 0..5。
  * 更新底部 hint：`TAP: OPEN · SWIPE: SELECT · ‹ BACK`（或 `TAP: OPEN · SWIPE: SELECT · HOLD: BACK`），安全区。
- SUBPAGE 精修：
  * 统一返回箭头；
  * 行卡片适当加高/放大到填满屏幕（4 行页 y≈120..434，行高≥66、gap≥10；2/3 行页动态居中仍用满视觉），选中更明显（signal 描边+左竖条+微弱渐变），值用更清晰字重/色（BONE），页标题/页码排版保持；
  * `av_subpage_hit_row(x,y,page)` 与绘制行 rect 一致返回行号（0..count-1）。
  * 保留设置项、read-only 行、CJK 字符串、对比度；`verify_ui_assets.py` 0 ERROR；不新增白名单外中文；不共享 build/设备/commit。
- 自检：host cc + stub 渲染 hub/subpage PNG 检视；hit-test 边界断言；不共享 build/设备/commit。

### ABOUT（关于/手势指南 + 全局一致性）——子代理 5
- 改：`components/app_game_runtime/av_about_view.c`（+ 头文件注释如需）。
- 统一返回箭头（chevron + 品牌 x=56），版本字符串 `TOKEN DIAL v0.8.0`。
- 更新手势指南 4 行以匹配 v0.8 新交互（EN + ZH；中文只能用 `av_ui_cjk_strings.txt` 已有字符，禁止新增白名单外字符）：
  * MAIN：`TAP: DETAIL · SWIPE: WINDOW · DOWN: HUB` / 中文由已有字组合（点击: 详情 · 横滑: 窗口 · 下滑: 指令舱? 指令舱字符已有；请核对白名单）
  * DETAIL：`TAP: TAB / WINDOW · DOWN: BACK`
  * HUB：`TAP: OPEN · SWIPE: SELECT · ‹: BACK`
  * SUBPAGE：`TAP: CHANGE · SWIPE: ROW · ‹: BACK`
  * 如果中文组合需要字符不在白名单（如 窗/口/详/情 已有；请用 Python 校验），用已有字改写更短文案；不要靠新增字体。
- 美学：保持 2 卡片布局，可适当放大卡片/字距用满 480（安全区 [24,456]x[20,460]，对比度≥4.5，最小 12px）；更新注释版本；底栏 hint 保持。
- 自检：host cc 编译 + 临时 stub/PNG；`verify_ui_assets.py` 0 ERROR；不共享 build/设备/commit。

## 主代理整合后
- 版本升至 0.8.0（CMake/sdkconfig/av_ui_state/about）；host sim、Iris 构建、安装；真机验证直接点击/横滑 lens/30D 真实数据/返回键/HUB 直点/子页直点；截图证据；`qa_v08.py`（基于 qa_v07 更新探针与交互流程）或补丁式 QA；更新 README/docs/design/polish-v0.8 与 release evidence；复制 firmware snapshot；commit/push GitHub（仅主代理）。
