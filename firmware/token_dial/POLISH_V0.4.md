# Token Dial · v0.4「完整演示界面」打磨契约

> 2026-12-22 · 主代理制定 · 10 路并行工作流
> 基线：v0.3 Crisp Instrument 已安装并 QA final ok=true（`evidence/firmware/v0.3/final/`）。
> 目标：在保持 v0.3 清晰度/30Hz 性能的基础上，补齐**完整演示界面 parity** + 质感 + 交互闭环，继续提高美学质量与性能。

## 0. 现有 v0.3 代码（只读参考）

- `components/app_game_runtime/av_theme.h`：颜色/几何 token。
- `av_font.[ch]` + `av_font_data_{display,display_bold,mono}.c`：OFL 抗锯齿字体；**v0.4 新增 `AV_FACE_CJK`**（见 §3 S2）。
- `av_draw.[ch]`：解析 AA 图元；**v0.4 新增渐变卡片/柔光**（见 §3 S3）。
- `av_main_screen.c`：v0.3 主屏；v0.4 扩展 `av_main_screen_draw_ui()`。
- `av_secondary.c`：v0.3 PULSE/HUB（保留编译，不再由 runtime 调用）。
- `app_game_runtime.c`：ABI、手势、倒计时、屏幕状态；v0.4 由 S8 接管。
- 字体生成器：`D:\Mosaico\token_dial\tools\build_firmware_fonts.py`。

## 1. v0.4 视觉方向（Crisp Instrument → Instrument Grade）

保持 RUNWAY 黑底、骨白/信号绿/琥珀/橙/红/青、无衬线 Rajdhani + JetBrains Mono 气质；新增：
- **质感**：极克制的层次——卡片使用垂直渐变（`av_draw_round_rect_gradient_v`）、1px 顶缘高光/分隔线、信号帽/选中态轻量柔光（`av_draw_circle_glow`）；禁止大面积发光/彩虹渐变/花哨阴影。
- **图标/结构**：用矢量线条/圆点/圆角块做小图标（电池、箭头、柱状图、勾选/开关块），不使用 emoji/外部图片。
- **动效**：沿用 260ms 弧长过渡、秒级倒计时；新增轻微柔和选中呼吸（仅 HUB/子页选中条，可被 `reduce_motion` 关闭）、数字切换不抖动、页面切换不闪烁；`reduce_motion=true` 时弧长直达（无过渡）、呼吸停止。
- **层级**：每屏一个主峰（MAIN 百分比 / DETAIL 主标题与 hero / HUB 标题与选中行 / SUBPAGE 标题与选中行）；辅助信息 ≥12px 且对比清晰。
- **安全区**：480×480 内左右 ≥24、上下 ≥20；不得文字重叠/裁切；所有文字宽度用 `av_text_measure` 计算并自适应。

## 2. 导航与功能规格（S8 实现）

屏幕：`AV_UI_MAIN`、`AV_UI_DETAIL`（tabs: PULSE / LEDGER / LOG）、`AV_UI_HUB`（6 行）、`AV_UI_SUBPAGE`（6 子页）。
状态存于 `av_ui_state_t ui`（`av_ui_state.h`，S1 实现 `.c`）。默认 `MAIN / PULSE / hub_row=0 / DISPLAY row0 / EN / ACTIVE / USB / large_type=false / reduce_motion=false / dnd=true / face_dnd=true / sound_on=false / volume=35 / tone=RELAY / haptics_on=true / strength=STANDARD`。

手势：
- **任何屏幕若 `ui.power != ACTIVE`**：进入时渲染 `av_power_draw()`；下一次指针按下即 `av_ui_power_wake(&ui)` 唤醒并吞掉该次手势，不触发导航。
- **MAIN**：tap → `av_game_next_phase`；左右滑 → `av_game_next_provider(dir)`；上滑或长按(≥18 tick) → `screen=DETAIL, tab=PULSE`；下滑 → `screen=HUB`（`hub_row` 保留/默认 0）。
- **DETAIL**：tap → 下一个 tab（循环）；左右滑 → 上/下一个 tab（循环）；下滑或长按 → MAIN；上滑忽略。
- **HUB**：左右滑 → `hub_row = (hub_row ±1 + 6) % 6`；tap → `subpage=(av_ui_subpage_t)hub_row; sub_row=0; screen=SUBPAGE`；上滑/下滑或长按 → MAIN。
- **SUBPAGE**：上下滑 → `sub_row` 在 `0..av_ui_setting_count-1` 循环；tap → `av_ui_setting_adjust(ui, subpage, sub_row, +1)`；左右滑 → `adjust(dir)`（右=+1，左=-1）；长按 → HUB。
- 保留现有手势防抖/起始点/释放坐标回退/`gesture_fired`/tap slop 逻辑；保持旧 host replay（tap/左右滑）在默认 MAIN 行为不变。
- 倒计时逻辑保持 v0.3（每秒递减，切阶段/provider 重新锚定；只对有效 phase 生效）。
- `RESET`/控制 RESET：`av_game_reset`、`av_ui_state_init(&ui)`、`av_main_screen_reset()`、清手势/倒计时锚点、回 MAIN。

## 3. 子任务与文件所有权（严禁越界；不 git commit/push；不刷机/不 recover/不直接碰串口）

- **S1 State & Copy**：实现 `components/app_game_runtime/av_ui_state.c`（头文件 `av_ui_state.h` 已写，不可改签名；可加内部头）；实现设置行/值、`av_ui_hub_summary`、`av_ui_subpage_title`、电池 demo 映射、power wake；英/中文字符串**只能使用 `components/app_game_runtime/av_ui_cjk_strings.txt` 中出现的非 ASCII 字符**（新字符须先报告，不能擅自增加）；行数：DISPLAY 4（亮度/大字模式/减弱动效/息屏显示）、SOUND 4（声音/音量/提示音/自适应提示）、HAPTICS 2（触觉反馈/强度）、FOCUS 3（免打扰/面朝下免打扰/时段只读）、SYSTEM 4（语言/演示电量/电源模式/关于只读）、PAIR 2（配对码只读/状态只读）。写临时 C 单测（可放 C:\Windows\Temp\opencode）验证默认值/循环/clamp/文本缓冲/EN-ZH。
- **S2 CJK Font**：扩展 `D:\Mosaico\token_dial\tools\build_firmware_fonts.py`、`av_font.h`/`av_font.c`/`av_font_internal.h`，新增 `av_font_data_cjk.c`；支持 `AV_FACE_CJK`（Noto Sans SC，按 `av_ui_cjk_strings.txt` 提取全部非 ASCII 字符 + ASCII 32..126 + 符号 `· – — → ← ≈ ● •`），烘焙字号 **12,13,14,16,18,20,22,24,26,28,32,36**；保持现有 3 个 face/数据行为不变（可重生成但字形结果一致）；`av_text_measure/draw/centered/right` 支持 CJK face；无堆分配；自检未知字符跳过、CJK 测量/预览图存 `D:\Mosaico\token_dial\evidence\polish-v0.4\fonts\`。注意不要改 `av_ui_cjk_strings.txt`。
- **S3 Material FX**：扩展 `av_draw.c` 实现头文件新增的 `av_draw_round_rect_gradient_v`、`av_draw_circle_glow`（解析覆盖/alpha 混合、无堆、裁剪 480）；保持现有图元行为/性能；可把渐变/柔光用于任何新屏；benchmark 并写 `evidence/polish-v0.4/fx/` 预览与报告。不改其他文件。
- **S4 Main v0.4**：修改 `av_main_screen.c`，实现 `av_main_screen_draw_ui(const av_ui_state_t*, const av_game_view_t*, uint32_t tick)`；`av_main_screen_draw()` 保留为默认 UI 包装/旧路径，不得破坏旧 host replay 帧（除预期改进）。新增：
  - 中英双语（`ui->lang==AV_LANG_ZH`）：主标签 `LEFT→剩余`、`OUT→预计`、`RESET→重置`、`WK→周`、ETA 单位 `m→分`、提示 `点击状态 · 横滑来源`、WARN/CRIT 副文 `留点余量。` / `留把劲，等重置。`、低电条 `低电量 · 4% · 请插电`；顶栏 `TOKEN DIAL // 01` + `● DEMO` 与状态章保留英文品牌；字体用 `AV_FACE_CJK`（字号须在 CJK 支持列表内）并保持不溢出。
  - 大字模式 `ui->large_type`：EST 布局明显更醒目（可把 chip/ETA/RESET/WK 字号升级、隐藏 WARN/CRIT 副文与底部提示，确保 480 内不溢出；hero 仍 112px 为主峰）。
  - 电池 demo：`av_ui_battery_demo_values(ui,&soc,&on_battery,&charging)`；仅 `on_battery` 时顶栏右侧（DEMO 左边或左侧？不要与 DEMO 碰撞，例如放在 DEMO 左侧）显示电池图标+`soc%`；`soc<=15` caution，`soc<=5` over；`soc<=5` 时底部显示低电条（替换/上移 hint，不重叠周条）；`charging`/USB 隐藏 glyph。
  - 质感：信号帽柔光（`av_draw_circle_glow` 克制）、必要时状态章填充轻微渐变/顶缘高光；`reduce_motion` 时跳过弧过渡与微动效；不改变颜色 token/核心信息位置（保持 3 provider×7 phase 清晰）。
- **S5 Detail Screen**：新建 `av_detail_screen.c` 实现 `av_detail_draw()`（`av_detail_screen.h` 已写）。顶栏与主屏一致；下方 **PULSE / LEDGER / LOG 三 tab**（选中态用信号色下划线/胶囊，不要与 body 重叠）；内容区 480×480 安全：
  - PULSE：provider + 状态章 + hero（例如 DISPLAY_BOLD 64/88）+ `OUT/AGE/OVER` + 5H/WK 两张卡片（剩余%、进度条、重置时钟）；用中文时标签 `窗口/周窗口/重置/预计` 等（使用 `av_ui_cjk_strings.txt` 中的字符串；状态章保持英文）；可按 `view->age_minutes/overage_pct/hero_left_pct<0` 处理 stale/offline/unpaired/over；不要与 tab/hint 冲突。
  - LEDGER：4 个卡片/区域——5H、WK 窗口（剩余%、已用 bar）、DEMO 账本摘要（`TOKENS`、`EST COST`、`OFFICIAL`/`LOCAL ESTIMATE` 可中文 `令牌/估算费用/官方/本地估算`；样本值明确标注 DEMO）；不得声称真实 token/cost 数据。
  - LOG：7 天柱图（样本数组，峰值 >80% 用 caution 斜纹/高亮），标题 `7-DAY PEAK USED %`（EN）/`近 7 天使用峰值`（ZH），摘要 `RESETS 4 · WORST 95% · LOCAL`（中文 `重置 4 · 最高 95% · 本地记录` 如字符允许；否则 `最高 95% · 本地记录`），隐私句 `仅每日聚合 · 不存提示词`（EN `DAILY AGGREGATES ONLY · NO PROMPTS`）。
  - 底部 hint 按语言：EN `TAP/SWIPE: TAB · DOWN: BACK`；ZH `点击/横滑: 标签 · 下滑: 返回`（字符串在文件中）。
  - 使用 `av_ui_state`、`av_font`、`av_draw`（可用渐变/柔光），无堆、每帧清屏。
- **S6 Hub + Subpages**：新建 `av_hub_screen.c` 实现 `av_hub_draw_ui()`、`av_subpage_draw_ui()`（`av_hub_screen.h` 已写）。
  - HUB：顶栏；标题 `COMMAND DECK // SETTINGS`（EN）/`指令舱 // 设置`（ZH，若字符串支持）；6 行用 `av_ui_subpage_title(lang, i)`，右侧摘要用 `av_ui_hub_summary(ui,i,buf,cap)`；选中行使用渐变卡片+信号描边/左侧条+轻呼吸（reduce_motion 停止）；行高/间距调整以便底部 hint；底部 hint：EN `SWIPE: SELECT · TAP: OPEN · UP: BACK`，ZH `横滑选择 · 点击打开 · 上滑返回`（字符串在文件中）。
  - SUBPAGE：顶栏；标题 `av_ui_subpage_title(lang, ui->subpage)`；行来自 `av_ui_setting_count` / `av_ui_setting_text`；选中行高亮（不要只靠颜色）；值右对齐，长值自适应字号；最多 4 行，居中卡片布局；底部 hint EN `UP/DOWN: ROW · TAP/SWIPE: CHANGE · HOLD: BACK`，ZH `上下滑动选行 · 点击调整 · 长按返回`。PAIR 页显示配对码大字（`123 456`）与 `等待配对` 状态（只读）也要清晰；SYSTEM 的 `电源模式` 改变后由 runtime 切到 power view。
  - 使用 `av_ui_state`、`av_font`（ZH 用 `AV_FACE_CJK`）、`av_draw`，无堆、清屏。
- **S7 Power Preview**：新建 `av_power_view.c` 实现 `av_power_draw()`（`av_power_view.h` 已写）：
  - DIM：调用 `av_main_screen_draw_ui`（临时把 ui 复制为 power=ACTIVE 以正常绘制）后叠加整屏黑色 alpha（约 150–170）使画面进入微光；保持可读；不用真实背光硬件。
  - AOD：纯黑；中心 (240,240) R≈84、线宽 8、120°起 300° 细环（状态色/dim）；极小 `5H`（Mono/CJK 不需要）+ `64%`（DISPLAY_BOLD 36 或可用 36）；无 ETA/重置/周条/顶栏（可留极小 `●`? 不加）；不显示中文；处理 stale/offline/unpaired/over 颜色（over 红/满环；unpaired 虚线）。
  - SLEEP：纯黑全屏（AMOLED 全黑）；不加文字。
  - 无堆、清屏；`av_font`/`av_draw` 现有能力即可。
- **S8 Runtime Integration**：重写/更新 `app_game_runtime.c`、`components/app_game_runtime/CMakeLists.txt`、`projects/token_dial/game.sim.json`：
  - 集成 `av_ui_state_t`、新导航/唤醒逻辑见 §2；包含新模块并调用：`av_main_screen_draw_ui`、`av_detail_draw`、`av_hub_draw_ui`、`av_subpage_draw_ui`、`av_power_draw`；旧 `av_secondary.c` 保留编译但不再调用。
  - CMake/game.sim sources 增加：`av_ui_state.c`、`av_detail_screen.c`、`av_hub_screen.c`、`av_power_view.c`、`av_font_data_cjk.c`（与所有新 .c；请实际 ls 核对）。
  - 保留 ABI/state_hash/state_json/倒计时/旧手势防抖；`ui.power` 点击唤醒吞手势；`RESET` 重置 ui。
  - 自检 `-fsyntax-only`；不运行共享 build/sim（主代理整合后跑）。
- **S9 Design Targets v0.4**：只写 `token_dial/design/polish-v0.4/**` 与 `token_dial/docs/polish-v0.4.md`；用 Pillow 生成 480×480 目标图：DETAIL 的 PULSE/LEDGER/LOG、HUB、SUBPAGE（DISPLAY、SYSTEM 至少）、中文主屏、低电/ AOD 目标（不少于 8 张），并写设计批判/规格（对比 v0.3 实际设备截图 `evidence/firmware/v0.3/final/`，列出 v0.4 改进点、色/字/间距、交互提示）；给出目标图审核（文本 bbox 不重叠）。参考 `design/polish-v0.3/` 现有脚本/风格。
- **S10 QA v0.4**：只写 `D:\Mosaico\token_dial\tools\qa_v04.py` 与 `evidence/firmware/v0.4/**`；复用/参考 `qa_v03.py` 的 Gateway/gesture/raw pointer/清理经验，写 v0.4 完整自动化矩阵（设备+host+分析）：覆盖 MAIN EN/ZH/large_type/low battery、DETAIL 三 tab、HUB、6 子页、设置调整（语言/大字/演示电量/电源模式）、AOD/DIM/SLEEP 唤醒、长按/上下滑；必须 try/finally 清理自己的 Gateway/调用 `iris release`/必要时 reconcile，不刷机/不 restart（除非明确允许，本轮不 restart）。**先不要启动设备/共享 build 测试**，只做脚本语法/help 自检并报告（主代理整合刷机后会用此脚本跑 final）。可读取现有设备/QA 证据参考。

## 4. 验证与整合（主代理）

1. 等 10 路交付后：更新 CMake/game.sim（若缺）、`game sim --headless`、模型/契约检查、Iris 构建（保持 ~1.5-2.5MB 固件，0 warnings）。
2. `mosaico.py iris system-update --bundle` 安装（无需下载模式）；核对设备 `app_version=0.4.0`（主代理负责版本号，不要各代理改 version）。
3. 用 `qa_v04.py` 抓全屏矩阵 + 实机肉眼/图检（中文、AOD、低电、子页、LEDGER/LOG、切换不裁切），发现缺陷立即迭代修复后重装。
4. 更新 README/证据并提交 GitHub。
