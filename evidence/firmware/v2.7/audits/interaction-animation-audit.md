# Token Dial v2.7 · 交互与动画体验审计报告

- 日期：2027-01-01
- 审计对象：Token Dial v2.6（`D:\Mosaico\agent_vane_ws\projects\token_dial`，公开仓库快照 `D:\Mosaico\token_dial`）
- 范围：输入手势、点击/长按/滑动/settle、转场淡出与 boot/fade、页面缓存与帧节奏、弧扫/端帽/呼吸、待机唤醒与 AI 键、触觉/声音时序、reduce_motion 一致性
- 方式：只读源码 + Host 真实 runtime 模块仿真（`raylib_lite_host_video` + 真实 `app_game_runtime.c` 与全部屏幕模块，30 Hz 固定 tick）。**未修改生产源码，未操作真机。**
- 证据目录：`D:\Mosaico\agent_vane_ws\evidence\v27-agents\interaction\`
  - `interaction_harness.c` / `analyze_interaction.py`：本次新增的独立审计 harness 与运行脚本
  - `interaction_results.json`：解析后的量化结果；`*.log`：每个场景的原始 EV 行
  - `fade_clock38/43/45.{rgb,png}`：转场淡出对照帧；`compile.log`：harness 编译日志

> 说明：所有 tick 为 30 Hz 固定 tick（1 tick ≈ 33.3 ms）。Host harness 逐 tick 调用 `update()` + `render()`，用哨兵帧缓冲检测 `render()` 是否真正提交了帧，并从真实 RGB565 帧缓冲计算区域信号强度、亮度与帧哈希。标注「代码推导」的条目为纯源码分析，未单独截帧。

---

## 1. 现状时序表

### 1.1 启动 / 跳过 / 交接（host 实测）

| 事件 | tick / 时刻 | 现状 | 证据 |
| --- | --- | --- | --- |
| boot p=0 | tick 0 首帧 | 仅顶栏 `TOKEN DIAL // 01`，luma 0.33M，ink 741 | `boot_timeline.log` |
| boot 轨/刻度/铭牌/探针 | p=0..29，30/30 tick 连续提交 | 30 Hz 全帧提交，无音频/触觉/亮度/NVS | 同上 |
| boot 自然交接 | tick 30（1000 ms） | 切真实 MAIN + 黑纱 alpha 100；luma 9.50M（正常 16.11M 的 59%） | 同上 |
| handoff fade | tick 30..33 | alpha 100 → 42 → 13 → 2，tick 34 起空闲 10 Hz | 同上 |
| 触摸跳过 | tick 8 按下 → tick 9 出 MAIN | 1 tick（33 ms）出画面（alpha 72 黑纱）；释放被吞，`pointer_down=0`；下一次 tap 正常进 DETAIL | `boot_skip.log` |
| AI 键跳过 | 按下后第 3 次 update（100 ms） | 3 tick 去抖后 skip；持续按住不录音；释放后再按正常进 AGENTS（screen=5） | `boot_ai_skip.log` |
| reduce_motion 启动 | 12 tick（400 ms）静态铭牌 | 无扫描/淡入，p=12 硬切 MAIN（源码 `av_boot.h`） | 源码 + 既有测试 |

### 1.2 触摸手势与阈值（host 实测）

| 参数 / 行为 | 现状值 | 实测结果 |
| --- | --- | --- |
| `TAP_SLOP_PX` | 24 px（半径，48 px 直径） | ≥24 px 记 `moved_far`，不再触发 tap |
| `DRAG_PREVIEW_MIN_PX` | 10 px | dx=9 帧不变；dx=10 帧立即变化（进入滑动预览） |
| `SWIPE_MIN_PX` | 48 px | dx=-47 松手回弹不换页；dx=-48 松手提交换页 |
| `TAP_MAX_TICKS` / `LONG_PRESS_TICKS` | 15 / 18（500 / 600 ms） | HUB 按住：N≤15 松手=tap 进 SUBPAGE；**N=16/17 松手无任何反应**；N=18 在 update #18 触发长按进 MAIN（不等松手） |
| 预览与 tap 冲突 | 10 ≤ |dx| < 24 且短按 | dx=10 松手触发 tap（MAIN→DETAIL），此前画面已显示邻页滑入 |
| 预览与长按冲突 | 10 ≤ |dx| < 24 仍算 tap slop | dx=18 按住到 18 tick 触发长按（MAIN→DETAIL），此时 `pointer_down=1` 且预览仍在；dx=24 因 `moved_far` 不触发长按 |
| tap 命中坐标 | 使用**松手坐标** `end_x/end_y` | 按在 Brightness `-`（x=295）滑到 `+`（x=305，10 px）松手：亮度 60→**70**（对照按/松同点 60→50） |
| 水平/垂直滑动判定 | `adx*5 > ady*6` / `ady*5 > adx*6` | 约 40°–50° 对角带两者都不满足（拖到松手可能无动作） |
| 长按触发 | update 内 `held≥18 && !moved_far && !gesture_fired` | 不检查 `horizontal_drag_preview`；预览中也会触发 |
| 直接操作预览 | MAIN/DETAIL 支持手指跟随，页缓存合成 | HUB/SUBPAGE/AGENTS 无预览；HUB 横滑松手瞬间换选中项（无过渡） |
| reduce_motion 手势 | 预览仍跟手；松手无 settle 硬切；转场无黑纱 | 代码 `gesture_finish` / `transition_note` |

### 1.3 滑动 settle 曲线（host + 源码公式）

`swipe_settle_offset()` 固定 `SWIPE_SETTLE_TICKS=5`、三次 ease-out、`swipe_settle_elapsed` 在 `update()` 先自增再渲染。

| 场景 | elapsed 0（不渲染） | 1 | 2 | 3 | 4 | 5（回正常页） | 首帧跳变 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 提交 dx=-48 → -480 | -48 | **-258** | -386 | -452 | -476 | -480 | **210 px / 33 ms（≈6300 px/s）** |
| 提交 dx=-60 → -480 | -60 | **-264** | -389 | -453 | -476 | -480 | 204 px |
| 提交 dx=-400 → -480 | -400 | -439 | -462 | -474 | -478 | -480 | 39 px |
| 回弹 dx=-40 → 0 | -40 | -21 | -9 | -3 | -1 | 0 | 19 px |

- 实测 dx=-47 松手后约 4 个插值帧+正常页，最终帧哈希与基准完全一致；dx=-48 提交换页，最终帧为 WK 页。阈值行为正确，问题在曲线形状与时长。
- 同 5 tick 时长下，距阈值越近（残余越大）首帧跳变越大：残余 432 px 与残余 80 px 的峰值速度相差约 5 倍，机械感/“弹一下”来源明确。

### 1.4 转场与淡出（host 实测）

| 项目 | 现状 | 实测 |
| --- | --- | --- |
| 转场触发 | screen/tab/subpage/power 变化；`FADE_TICKS=6`、`FADE_ALPHA_MAX=150`、ease-out cubic | MAIN→DETAIL 第一次新画面 luma 6.11M，仅为稳定帧 18.43M 的 33%（黑纱 59%） |
| alpha 序列 | 150 → 86 → 45 → 19 → 5 → 1（elapsed 0..5） | luma 6.11 → 10.46 → 13.64 → 14.99 → 15.54 → 15.60M |
| 尾帧量化跳变 | alpha=1 仍执行 `DrawRectangle` 黑色叠加 | RGB565 下所有非零通道各掉 1 LSB：最亮像素 246→238，暗辉光大量 1→0；整帧 luma 15.60M → 淡出结束后 18.43M（+18%），出现一次尾帧亮度回跳 |
| boot handoff 淡出 | 4 tick，alpha 100 → 42 → 13 → 2 | 末帧 alpha=2 同样有 1-LSB 量化损失；tick 33 luma 15.33M → tick 36 16.11M（+5%） |
| 转场期间渲染 | `fade_ticks>0` 强制 full_rate 30 Hz，内容走缓存 blit | 6 tick 全提交 |
| 待机进出 | `transition_note` 对非 ACTIVE 直接清 fade；`power_transition` 清 fade/settle | 瞬切，无淡出 |

### 1.5 动画 / 呼吸与帧节奏（host 实测）

| 屏幕 | 150 tick 提交帧 | 可见呼吸变化 | 结论 |
| --- | --- | --- | --- |
| MAIN（LIVE） | 50（10 Hz） | 仅 6 次变化；先出现旧缓存快照 10279（clock 63–89），之后 9139 ↔ 10467 约 1 Hz 交替 | **2 s smoothstep 呼吸退化为约 1 Hz 方波/冻结画面** |
| DETAIL（LIVE） | 50（10 Hz） | 仅 6 次变化；3 个值（9139/9631/10467），每秒一个值交替 | 同上（top bar LIVE 点） |
| HUB（LIVE） | 50（10 Hz） | 50 次变化，11 个量化值，每 3 tick 更新 | 10 Hz 阶梯，平滑可接受 |

- 原因：`page_cache_try_blit_normal()` 在同一秒内直接 blit 冻结快照；`page_vector_second` 只在整秒边界后的下一次空闲帧刷新，因此呼吸相位被冻结约 1 s，且 snapshot 的刷新受 `memcmp` 全 key（含 `age_seconds/reset_seconds`）影响，会短暂恢复旧快照。
- **主弧扫卡死（P0-1）实测**：MAIN 触发弧扫后 4 tick 内切到 DETAIL，随后 60 tick 空闲窗口内：异常组提交 **60/60 帧**、48 个不同哈希；对照组仅 **20/60 帧**、3 个不同哈希。`s_anim.animating` 只在 MAIN 的 `anim_update_ex()` 清除，`av_main_screen_animating()` 被全局用于 `full_rate` 与缓存快速路径，导致其它屏幕永久 30 Hz 全量矢量重绘并禁用页缓存，直到回到 MAIN 或 reset。
- 主弧扫本身：8 tick（267 ms）cubic ease-out，首 tick 走 33% 距离；端帽 flare 在 sweep 期间额外加最多约 +24 alpha。DEMO/LIVE phase/provider/hero_pct 变化时触发，reduce_motion 直接吸附。
- 待机 NIGHT DIAL：零常驻动画、SLEEP 后 0 帧（既有 v2.6 测试已覆盖）；reduce_motion 下静态板/冻结呼吸。

### 1.6 待机 ↔ 唤醒 / AI 键（host 实测）

| 路径 | 触发时刻 | 首帧延迟 | 亮度 | 实测 |
| --- | --- | --- | --- | --- |
| 自动待机 SLEEP → 触摸 | 按下即唤醒并吞掉按下/释放 | 同一 tick（33 ms） | 0 → 60（用户亮度，同 tick 直接跳变） | clock1832 睡；按下 clock1833 出帧 power0 screen0 brightness60 pointer_down0；下一次 tap 正常进 DETAIL |
| 手动预览 SLEEP（停在 SYSTEM 电源行）→ 触摸 | **松手**才唤醒（`power_row_preview` 分支） | 按下 tick 不渲染（`drew=0`，power 仍 3）；松手 tick 唤醒 | 0 → 60 同 tick | 按下 clock57 无画面；松手 clock58 出 SYSTEM 页 luma 12.54M，无 fade |
| 待机 → AI 键 | 3 tick 去抖后按下沿 TAP（wake-only） | 3 tick（100 ms） | 0 → 60 | 第 1/2 tick 仍睡且不渲染；第 3 tick 唤醒页面；长按不录音；释放后正常 |
| 手动 AOD/DIM 预览触摸 | 电源行上松手唤醒/横滑循环预览；其它区域按下唤醒并吞掉 | 1 tick / 松手 | 同 tick | 源码 + 既有测试 |
| 唤醒淡入 | 无 fade、无提示音、无触觉；首个 ACTIVE 帧即全亮 | — | — | 首帧 luma 与后续稳定帧差 <0.1%（仅呼吸） |

### 1.7 触觉 / 声音时序（代码推导）

| 事件 | 触发位置 | 时序与观感 |
| --- | --- | --- |
| tap 触觉 | `gesture_finish()` 在 `input()` 内同步调用 `haptic_tap()`（60% / 40 ms） | 触觉早于该 tick 的 `render()`，抖动 0–33 ms；按下期间无任何视觉按压反馈 |
| tap 声音 | 普通 tap 不调用 `sound_play_feedback()` | `sound_on` 仅对 phase/provider/设置/远程配置生效；普通点击/返回无声（需确认是否设计意图） |
| 长按触觉 | `update()` 达到 18 tick 时 `handle_long_press()` + `haptic_tap()` | 与短 tap 完全相同的 60%/40 ms 脉冲，无「已进入长按」的区分；无长按进度提示 |
| 设置调整 | `adjust_setting()` 内 `haptic_setting_adjust()` | HAPTICS 页预览 80%/80 ms（LIGHT 缩放 52%），其它 30%/30 ms；SOUND 页额外试听 |
| 待机静音 | `output_muted()` 覆盖 standby 与 DND 夜间；`power_transition` 进入待机立即 `av_hw_haptic_stop()` + `av_audio_stop()` | 现有行为正确 |
| 语音叠层 | 录音/上传期间全帧 30 Hz；呼吸 140..255；reduce_motion 冻结 255 | 正确 |

---

## 2. 发现的问题（按严重度）

### P0 · 严重（直接影响性能/主视觉，建议 v2.7 必做）

#### P0-1 离开 MAIN 的 8 tick 窗口会把 `s_anim.animating` 永久卡在 true，导致全机 30 Hz 全量矢量重绘并禁用页缓存
- 位置：`av_main_screen.c:595-674`（`anim_update_ex()`/`av_main_screen_animating()`）、`app_game_runtime.c:2700-2704`（`full_rate`）、`app_game_runtime.c:1680-1682`（`page_cache_try_blit_normal` 检查全局 `av_main_screen_animating()`）。
- 证据：`stuck_anim.log` vs `stuck_control.log`，异常组 60/60 帧、48 个不同哈希；对照组 20/60 帧、3 个哈希。触发条件：LIVE 数据更新/相位/供应商切换启动 267 ms 主弧扫后，用户在 8 tick 内切到 DETAIL/HUB/SUBPAGE/AGENTS（正常操作很常见）。
- 影响：待机功耗与 CPU 明显升高（每 tick 全屏矢量，设备此前测得单次矢量约 45 ms）、页缓存与预暖全部失效、DETAIL 呼吸退化成 30 Hz 重绘但从不可见收益；只有回到 MAIN 或 reset 才恢复。

#### P0-2 MAIN / DETAIL 空闲呼吸被页缓存冻结为约 1 Hz 方波，并出现旧快照回闪
- 位置：`app_game_runtime.c:1676-1704`（`page_cache_try_blit_normal` 同秒 blit 冻结快照）、`1838-1864`（`page_cache_refresh_active` 仅在整秒矢量帧刷新）、`av_main_screen.c:1300-1368 / 1470-1554`、`av_detail_screen.c:866-950`。
- 证据：MAIN、DETAIL 150 tick（5 s）仅 50 次提交却只有 6 次可见变化；MAIN 出现 9139↔10467 按秒翻转，且 clock 63–89 恢复旧快照 10279；同一时间 HUB 为 50 次变化、11 个量化值。v2.5/v2.6 主打的「统一 2 s smoothstep 呼吸」在两个主屏实际上像 1 Hz 闪烁/冻结。
- 影响：主屏处于常亮最高停留时长，呼吸是最显眼的动态签名；当前观感廉价且与副屏节奏不一致。

### P1 · 高（误触、手感、转场与唤醒突兀，建议 v2.7 完成）

#### P1-1 预览阈值(10px) < tap slop(24px) < 长按(18 tick) 相互打架；tap 用松手坐标命中
- 证据：
  - `preview_threshold.log`：dx=9 帧不变、dx=10 开始滑出邻页；dx=10 松手仍判 tap，MAIN 中心→DETAIL。
  - `preview_long.log`：dx=18 预览中，按住到第 18 tick 触发长按→DETAIL（此时 `pointer_down=1` 仍在预览）；`preview_long24.log` dx=24 才因 `moved_far` 阻止长按。
  - `drift_adjust.log`：在 DISPLAY 亮度行按住 `-`（x=295）滑到 `+`（x=305，10 px）松手，亮度 60→70；按/松同点正确为 60→50。
- 位置：`app_game_runtime.c:105-112` 常量、`1109-1208` `gesture_finish()`、`1341-1362` `horizontal_drag_preview()`、`2570-2579` 长按 update、`av_hub_screen.c:1445-1467` 调整区（250/300 连续分区无间隔）。
- 影响：想轻扫却跳页/触发返回；预览期间长按突然切页；小按钮上轻微滑指会把参数改反。直接操作的“所见即所得”被破坏。

#### P1-2 15–18 tick 点击/长按死区：0.5–0.6 s 的静止长按松手无任何响应
- 证据：`gesture_hold.log`：HUB 上 N=1/14/15 松手=tap→SUBPAGE；**N=16/17 松手保持 HUB，无任何反馈**；N=18 在 update #18 触发长按→MAIN。
- 位置：`app_game_runtime.c:111, 1195-1199, 2572-2579`。
- 影响：老人/慢速点击（约 530–600 ms）约有 2 tick（67 ms）释放窗口直接丢点击；紧接着 600 ms 又触发会改变页面的长按，用户无法建立稳定预期。

#### P1-3 滑动 settle 固定 5 tick + 三次 ease-out：近阈值松手首帧跳 210 px，速度快慢不一致
- 证据：`interaction_results.json.curves` 与 `swipe_settle.log`：dx=-48→-480 的展示帧从 -48 直接到 -258（跳过 elapsed=0），首帧位移 210 px（占剩余距离 49%，约 6300 px/s）；dx=-400 首帧仅 39 px；回弹 -40 首帧 19 px。固定 5 tick 导致峰值速度随距离变化 5 倍以上。
- 位置：`app_game_runtime.c:2067-2082`、`376-385`、`2395-2402`。
- 影响：轻扫刚过阈值像“被吸过去/瞬移”，大幅滑动又显拖沓；与手指抬起时的速度无关，机械感强。

#### P1-4 转场黑纱是“新页瞬间压暗 59% 再变亮”，且最后一帧 alpha=1 在 RGB565 上造成亮度回跳
- 证据：`transition_fade.log` + `fade_clock38/43/45.png`：MAIN→DETAIL 首帧 luma 6.11M（稳定 18.43M 的 33%），随后 10.46/13.64/14.99/15.54/15.60M；`fade_clock43` 相对 `fade_clock45` 所有非零通道各少 1 个 RGB565 LSB（亮像素 246→238，大量暗辉光 1→0），整帧 luma 15.60M→18.43M（+18%）。boot handoff fade 末帧 alpha=2 也有同类跳变（15.33M→16.11M）。
- 位置：`app_game_runtime.c:113-116`（`FADE_TICKS=6, FADE_ALPHA_MAX=150`）、`1224-1247`、`2804-2818`、`2819-2838`；`av_motion.h:70-78`。
- 影响：切 tab/进入 DETAIL/HUB 像闪一下黑；尾帧在暗室/暗部辉光上可见跳变；淡出时长 200 ms 偏长且首暗过重，与 boot skip（2 tick、alpha72）不统一。

#### P1-5 待机唤醒路径不一致且刺眼：自动待机按下即醒，手动 SLEEP 要等松手；0→100% 亮度无缓冲
- 证据：`standby_touch_wake.log`（手动 SLEEP 停在 SYSTEM 电源行：按下 clock57 不渲染且 power=3；松手 clock58 才 power=0、brightness 0→60、全亮 luma 12.54M）；`standby_auto_wake.log`（按下 clock1833 同 tick 唤醒并吞掉）；`standby_ai_wake.log`（AI 键 3 tick=100 ms 唤醒）。源码 `app_game_runtime.c:2310-2345`、`1138-1157`、`2549-2568`、`av_power_view.c:711-736`。夜间自动待机 15/20% 亮度，唤醒直接跳到用户亮度（可 100%），无 fade/ramp。
- 位置与影响：手动 SLEEP 观感像“点一下没反应，松手才亮”；自动 SLEEP 夜间唤醒是突然满亮画面，暗室刺眼；AI 键 100 ms 属可接受去抖但比触摸慢 3 倍。待机内部仍应坚持零常驻动画，只调整「进入/退出边界帧」。

### P2 · 中/低（打磨与一致性，按余力做）

#### P2-1 按下阶段无视觉按压反馈；长按触觉与短 tap 相同；触觉可能早于画面
- `input()` 只有 `render_dirty=true` 与手势状态，无 pressed 样式；`gesture_finish()` 在 input 内先发触觉、下一次 render 才切页（0–33 ms 抖动）。长按与 tap 都使用 `haptic_tap()`（60%/40 ms），动作不同但手感无区分；600 ms 无任何进度暗示。普通 tap 无声音（`sound_play_feedback` 仅用于 phase/provider/设置）。

#### P2-2 拖动期间 LIVE 数据变化会绕过弧扫，松手后可能延迟/回跳补播 8 tick 弧扫（代码推导）
- `page_cache_render_page()` 以 `animate=false` 调用 `av_main_screen_draw_ui_layer()`；`anim_update_ex(commit=false)` 对变化视图直接返回 target 且不更新 `s_anim.last_*`。若拖动/预览期间数据更新，缓存页直接显示新百分比；settle 结束后 `page_cache_try_blit_normal()` 又命中该缓存，不调用矢量渲染；直到下一次矢量帧 `commit=true` 才发现 `s_anim` 仍是旧视图，从旧值补播 267 ms 弧扫（回跳再扫）。同时任意 1 pp 的 LIVE 更新也会触发完整 8 tick sweep 与最大 +24 alpha 端帽 flare。

#### P2-3 HUB 横滑选择无预览/无过渡
- `hub_swipe.log`：松手瞬间切换选中项（`hub_row` 不在 `transition_note` 检测里），没有 settle/fade，也没有选中条位置过渡；与 MAIN/DETAIL 手指跟手 + settle 的语言不一致（可作为克制取舍，但建议至少 2–3 tick 选中态淡入或保留现状并记录）。

#### P2-4 遗留 `av_secondary.c` 的 reduce_motion 漏洞（当前 runtime 未调用）
- `av_secondary.c:413-429`（`draw_pulse_left` 用 `av_motion_breath_q8(tick)` 直接改圆点半径）与 `672-676`（`av_hub_draw` 选中条呼吸）未检查 `reduce_motion`；`av_pulse_draw/av_hub_draw` 已不在 `app_game_runtime.c` 调用路径，但仍编入 CMake/game.sim，存在被复用后违反 reduce_motion 的风险。

#### P2-5 对角滑动有约 10° 无操作带
- `adx*5 > ady*6` 与 `ady*5 > adx*6` 之间（约 40°–50°）两方向都不成立；若位移 ≥24 px 则 `moved_far=true` 也不会 tap，轻扫无反馈。可接受但可补充「主导轴 >= 另一轴」规则消除死带。

---

## 3. v2.7 建议规格（可直接实施）

> 原则：不伪造状态；待机内零常驻动画；reduce_motion 下关闭所有非必要运动；所有曲线保持整数/固定 tick、Host 与设备确定性；不新增堆分配（仅在既有 `host_state_t` 增加少量字段）。

### S1 [P0] 弧扫动画按时间有界，绝不影响其它屏幕
- 文件：`av_main_screen.c`、`app_game_runtime.c`
- 规格：
  1. 新增 `bool av_main_screen_animating_at(uint32_t tick)`：仅当 `s_anim.animating && (uint32_t)(tick - s_anim.start_tick) < (uint32_t)MS_ARC_STEPS` 返回 true；旧 `av_main_screen_animating()` 可保留为 `tick` 无关（不推荐 runtime 用）。
  2. `app_game_runtime.c` `full_rate` 改为：
     `... || (state->ui.screen == AV_UI_MAIN && av_main_screen_animating_at(state->clock_ticks))`
  3. `page_cache_try_blit_normal()` 同样只在 `state->ui.screen == AV_UI_MAIN` 检查该有界谓词；并在 `update()` 检测到离开 MAIN 或 `elapsed >= MS_ARC_STEPS` 时，可直接 `s_anim.animating = false; s_anim.from_pct = s_anim.to_pct;`（提供 `av_main_screen_anim_cancel_if_done(tick)` 最小 API）。
  4. `av_main_screen_reset()` 保持清零。
- 验收：新 harness `stuck_anim` 场景窗口 15..74 提交数必须 =20（与对照一致），不再 60；DETAIL/HUB 空闲保持 10 Hz；动画结束后下一 tick 恢复缓存 blit。

### S2 [P0] 页缓存把「静态页面」与「动态呼吸叠加层」分离
- 文件：`app_game_runtime.c`、`av_main_screen.c/.h`、`av_detail_screen.c/.h`
- 规格（推荐 overlay 方案，保持性能）：
  1. 新增 MAIN 动态元素绘制函数 `av_main_screen_draw_idle_overlay(const av_ui_state_t *ui, const av_game_view_t *view, uint32_t tick)`：只绘制 **topbar LIVE 点 + halo**（仅 `ui->live && !ui->stale`）与 **主弧端帽 halo/glow + flare**（cap 实心圆和 core/spec 也可放这里或留在静态层）；数学与现 `live_dot_alpha()`、`glow_alpha_for()` 完全相同；`reduce_motion` 时按现状画固定峰值（或静态层已含、不再叠加）。
  2. 新增 DETAIL 对应 `av_detail_draw_topbar_overlay(ui, view, tick)`：只画 LIVE 点 + halo（坐标复用 `dt_draw_topbar` 计算出的 `dot_cx/dot_cy`，可抽出纯几何 helper）。
  3. 绘制静态页面进缓存时（`page_cache_render_page`、`DrawCurrentScreen` 首次 snapshot）使用 `av_main_screen_draw_ui_layer_omit_pulse(...)` 或传入 `animate=false` 同时跳过动态元素；`live_dot`/cap glow 完全由 overlay 提供。DEMO/STALE 静态点/珠链仍在静态层。
  4. 缓存命中路径（`page_cache_try_blit_normal` 成功、`page_cache_blit_active_if_fresh` 成功、`draw_swipe_pair_cached` 之后）在 `EndDrawing()` 前调用 overlay（仅 ACTIVE 且 screen 匹配）。overlay 只有 4–8 个圆/shape 调用，不触发全屏矢量重排。
  5. `reduce_motion`：overlay 绘制固定峰值（与现状冻结值一致）；无呼吸变化。
  6. 缓存 key 不改语义；`page_vector_second` 逻辑保留用于文字/倒计时刷新（1 Hz 可接受），但不再决定呼吸相位。
- 预期体感：MAIN/DETAIL/HUB 统一为 10 Hz 采样的 2 s smoothstep 呼吸（2 s 内约 20 个量化台阶，HUB 实测 11 个量化值/变化 50/150 tick）；主屏不再出现 1 Hz 矩形闪烁或旧快照回闪；设备 perf 仍为缓存 blit + 少量 overlay（避免 10 Hz 全屏矢量 ~450 ms/s CPU）。
- 备选（仅当 overlay 改动风险过大）：整秒刷新仍保留，但把 cache snapshot 的 LIVE 点/端帽 glow 从 snapshot 剔除并在 blit 后叠加——与上面等价，代码量更小；不要采用「每 3 tick 重绘全屏矢量」。

### S3 [P1] 重写手势状态机边界（预览、tap、长按、按钮漂移）
- 文件：`app_game_runtime.c`、`av_hub_screen.c`（仅 hit 区可选）
- 建议常量：
  - `TAP_SLOP_PX = 16`（由 24 缩小；屏幕 480，16 px 半径仍容错）
  - `DRAG_PREVIEW_MIN_PX = 12`
  - `SWIPE_MIN_PX = 48`（保持；既有 host 手势都用 ≥120 px）
  - `TAP_MAX_TICKS` **删除**（或设为 `LONG_PRESS_TICKS - 1` 且仅作兼容常量）
  - `LONG_PRESS_TICKS = 18`（保持 600 ms；若希望更稳可 20，但须同步调整死区逻辑）
  - 对角判定：`horizontal = adx >= SWIPE_MIN && adx >= ady`；`vertical = ady >= SWIPE_MIN && ady > adx`（消除死带）
- 状态规则（优先级从高到低）：
  1. `gesture_begin()` 记录 `press_x/press_y`（tap 命中 anchor）、重置 `preview_started=false`。
  2. 每次 press/move 更新 `last_x/y`；一旦 `horizontal_drag_preview()` 成立（`pointer_down && !gesture_fired && screen in MAIN/DETAIL && power ACTIVE && dx/dy 满足 adx>=12 && adx>=ady`）置 `preview_started=true`。
  3. `gesture_finish()`：
     - 若 `preview_started`：
       - `horizontal_swipe`（adx>=48 且水平主导）→ 提交换页 + settle；
       - 否则 → 取消回弹 settle（若 `reduce_motion` 则立即恢复）。
       - **不再进入 tap 分支**（即使 adx<slop）。
     - 若未 `preview_started`：
       - 水平/垂直 swipe 按阈值处理；
       - 否则若 `!state->moved_far`（按新 16px slop）→ **无时长上限（只要长按未在 update 触发）** 执行 `handle_tap(state, press_x, press_y)`；
       - 否则无动作（或按主导轴小位移忽略）。
  4. `update()` 长按条件增加 `!preview_started`（或 `!horizontal_drag_preview(state)`），且 `moved_far` 使用 16 px；长按触发后置 `gesture_fired=true`。
  5. `handle_tap` 收到的是 `press_x/press_y`（不再传松手坐标），`gesture_finish` 中保留 Host 释放坐标 fallback 仅用于 `end_x` 计算滑动距离，不用于命中。
- HUB 调整区：在 `av_subpage_hit_adjust()` 的 `x` 判定给 `HS_SUB_ADJ_DEC_X`/`INC_X` 之间加 6 px 中性带（例如 `[294,306)` 返回 0/仅选中不调整，视觉按钮中心不变）；或要求 press+release 都落在同一 50 px 控件区（推荐两者都做：press 命中 + 中性带）。
- 预期体感：
  - 10–23 px 抖动不再「预览后误跳页」，一旦页面开始跟手就是拖动，松手 <48 px 回弹；
  - 慢按 500–600 ms 松手仍可靠触发 tap，无 67 ms 丢点击；
  - 预览/按住拖动期间不会意外触发长按返回；
  - `-`/`+` 轻微滑指不会反向改值；命中动作使用按下的控件，符合“按哪是哪”。
- 兼容注意：`verify_boot_standby.py` 的 tap 坐标/松手一致（dx=0）不受影响；swipe 距离远超 48；`verify_firmware.py` gesture replay 的 swipe/tap 仍成立。

### S4 [P1] 滑动 settle：速度感知 Hermite + 距离自适应时长 + 回弹 smoothstep
- 文件：`app_game_runtime.c`
- 新状态字段（加入 `host_state_t`）：
  - `uint32_t last_move_tick; int32_t last_move_x; int32_t pointer_vel_q8;`（px/tick ×256，手势开始清零；每次 pressed 移动按 `dt=max(1, clock_ticks-last_move_tick)` 更新并 clamp ±48 px/tick）
  - `uint8_t swipe_settle_steps;`（当前本次 settle 的总步数）
- 常量：`SWIPE_SETTLE_MIN_TICKS = 4`、`SWIPE_SETTLE_MAX_TICKS = 7`（必须 ≤7：保留 `verify_firmware.py` 在 release 后第 7 帧截图已稳定的既有断言）。
- `swipe_settle_begin(state, from_dx, dir, commit, to_dx, v0_q8)`：
  - `dist = abs(to_dx - from_dx)`；`N = clamp(4, 7, 3 + (dist + 79) / 80)`（432→7，80→4，40→4，300→7）。
  - 记录 `swipe_settle_steps = N` 与朝目标方向的初速度 `v0 = clamp(v0_q8, 0, ...)`（若速度方向与 delta 相反则取 0；`m0 = clamp(v0*N*256/dist, 0, 1.5*256)`）。
  - `swipe_settle_commit` / 方向字段保持原语义。
- `swipe_settle_offset()` 整数实现：
  - `elapsed >= N` → `to_dx`；`elapsed==0` → `from_dx`（仍只在 update 后渲染 1..N-1；N 定义已含最终正常帧）。
  - 提交（`commit=true`）用归一化三次 Hermite：`u = elapsed*256/N`；`s(u) = h01(u) + m0_norm * h10(u)`，其中 `h01=3u²-2u³`，`h10=u³-2u²+u`，全部 Q8/Q16 定点：`offset = from + (delta * s) >> ...`。`m0_norm` 同上 clamp 0..1.5，单调不越界。
  - 取消回弹（`commit=false`）用 smoothstep：`s=u²(3-2u)`，忽略速度，`N=4`（133 ms）。
- 建议曲线数值（30 Hz，供测试断言）：

| 场景 | N | 展示帧 offsets（elapsed 1..N-1，末尾回到正常页） |
| --- | --- | --- |
| 提交 -48→-480，慢放（v0=0） | 7 | -72, -134, -218, -310, -394, -456 →（N 帧正常页 -480） |
| 提交 -48→-480，中速（v0=-20 px/t） | 7 | -87, -154, -238, -325, -403, -459 → 正常 |
| 提交 -48→-480，快速（v0=-40 px/t） | 7 | -101, -174, -257, -339, -411, -461 → 正常 |
| 提交 -400→-480（v0=0） | 4 | -412, -440, -468 → 正常 |
| 回弹 -40→0 | 4 | -34, -20, -6 → 正常（smoothstep） |

（上表中 elapsed=0 帧本来就不渲染；首帧跳变由 210 px 降至 24–53 px。）
- 预期体感：轻扫过阈值不再“瞬移”，约 133–233 ms 滑到位；快速甩动延续手指速度，慢速拖动柔和起停；回弹 133 ms 更干净且无 19 px 突跳。
- 后续可调：`N` 公式、m0 clamp（1.5）与回弹 N=4 可按真机手感微调；所有都是固定 tick，Host replay 可确定复现。

### S5 [P1] 统一转场与 boot 黑纱，去掉尾帧量化跳变
- 文件：`app_game_runtime.c` 常量与 render，`av_motion.h` 可加统一 helper
- 规格：
  - `FADE_TICKS = 4`、`FADE_ALPHA_MAX = 100`（与 `AV_BOOT_FADE_TICKS=4 / ALPHA=100` 统一；不再使用 6/150）。
  - 在计算 `alpha` 后统一阈值：`if (alpha < 12u) alpha = 0u;`，`alpha==0` 不调用 `DrawRectangle`（transition fade、boot fade、boot skip 全部走同一 helper `av_motion_veil_alpha(elapsed,total,max)`）。
  - 实得转场帧：elapsed 0..3 → alpha 100、42、13、0（绘制 3 帧，约 100 ms）；boot handoff 同；boot skip（2 tick/72）→ 72、9→0（只绘 1 帧，约 33 ms）。
  - `reduce_motion` 保持 `fade_ticks=0`、boot 硬切、跳过任何 veil；待机进出仍无 fade（由 `transition_note` 现有早退保证）。
- 预期体感：切页/进 DETAIL 的黑闪从 59% 降到 39%，时长 200→100 ms，更轻快；RGB565 下不再出现 alpha=1/2 把暗部辉光整级抹掉的尾帧回跳。
- 兼容：`verify_firmware.py` 的 boot 曲线断言不涉及 fade 常量；`verify_boot_standby.py` 的 boot p=0..29 与 tick30/34 检查不变（tick34 本就淡出完成）；既有无障碍/UI 资源对比度检查不依赖 fade。

### S6 [P1] 待机唤醒一致性与暗室友好
- 文件：`app_game_runtime.c`（input/power_transition/brightness）、`av_voice.c`（可选）、`docs/polish-v2.6.md` 语义同步
- 规格：
  1. **SLEEP 按下即醒**：`input()` 处理 pointer pressed 时，若 `power == AV_POWER_SLEEP`（无论 `standby_auto` 与否）优先 `runtime_power_wake` + 置 `pointer_swallowed=true`（或 `gesture_fired` 吞掉）并返回；即手动 SLEEP 不再等松手。AOD/DIM 手动预览仍保留 SYSTEM 电源行横滑循环/松手点击语义（或仅当 `power` 为 AOD/DIM 时才走 `power_row_preview`）。
  2. **唤醒微淡入**：`power_transition` 唤回 ACTIVE 时设 `wake_fade_left = reduce_motion ? 0 : 2`、`wake_fade_max = 72`（复用 2 tick ease-out + 阈值 12 → 首帧 alpha72、第二帧 9 被阈值省略，实际 1 帧、约 33–67 ms）；`full_rate` 加入 `wake_fade_left>0`；渲染在正常 ACTIVE 内容后叠加黑纱。**不产生声音/触觉**，不进入待机渲染路径；`reduce_motion` 直接硬亮。既有 wake 测试只查唤醒状态/最终帧 ink（frame 72 已是 6 帧后），保持通过。
  3. **夜间亮度缓冲（可选但推荐）**：仅当真实时钟有效且 DND 夜间 [22:00,08:00) 时，从待机唤醒首 tick 把 `applied_brightness` 目标设 `min(user, 35)`，5 tick 后再恢复 `user`（通过新增 `wake_bright_hold_tick`，两次 0x51 命令各走既有 `port_flush(250u)` 路径，失败重试仍复用 `brightness_retry_tick`）。不写 NVS、不改预置亮度、日志追加 `av_standby: wake_brightness step=...`；白天/DEMO/无效时钟不触发（现有 host standby tests 使用 20:25 或 DEMO，不受影响）。
  4. AI 键 wake-only 去抖保持 3 tick（100 ms）以防硬件抖动；若必须更快，可将 wake-only 路径独立为 2 tick（67 ms），但需真机按键验证后再改。
- 预期体感：任何待机状态触摸按下当 tick 出画面（≤33 ms）；暗室唤醒不再“啪”地满亮，有 67 ms 软起和夜间两段亮度；待机内仍 0 常驻动画/0 额外提交。

### S7 [P2] 按压反馈、长按触觉与微细节（克制）
- 文件：`app_game_runtime.c`、`av_hub_screen.c`、`av_main_screen.c`（仅状态传参，不新增动画）
- 规格：
  1. **按下态**：`pointer_down && !gesture_fired && !moved_far && !preview_started && power ACTIVE && !boot_active` 时，在 render 调用新 helper `av_draw_pressed_feedback(ui, press_x, press_y)`：对命中的可交互目标（HUB tile / SUBPAGE 行或 +/- 按钮 / DETAIL tab 与 back pill / MAIN AI capsule）叠加 1 px 的非主题亮边或把对应卡片底色略提亮（颜色 token 复用 `AV_COL_DIVIDER`/`AV_COL_SHEEN`，不动布局/文字，不遮内容）；随 `gesture_fired`/移动/抬起立即消失。reduce_motion 保持同样静态按下态（无动画），待机/启动路径不调用。
  2. **长按触觉**：新增 `HAPTIC_LONG_PCT=72`、`HAPTIC_LONG_MS=70`，`handle_long_press()` 触发时替代 `haptic_tap()` 使用；普通 tap/haptic 设置/phase 脉冲不变。600 ms 长按前可选在 `held >= LONG_PRESS_TICKS-3` 发一次极短 20%/20 ms「预备」脉冲——建议真机确认是否过吵，默认先只做触发脉冲区分。
  3. 普通 tap 音效：若产品希望 `sound_on` 覆盖所有点击，可在 `handle_tap()` 成功且非 phase/provider/设置时调用 `sound_play_feedback()`；需先确认是否与“安静仪器”设计冲突（当前无声，列为待确认项而非 bug）。
  4. 弧扫 end-cap flare 缩放：`anim_cap_flare` 乘以 `min(1, |Δpct|/4)`（1 pp 更新几乎不闪，≥4 pp 保持满 flare），仍是 8 tick ease-out，最终值精确到目标；reduce_motion 仍无。
  5. P2-2 防护：给 `av_main_screen` 增加 `bool av_main_screen_anim_consistent(const av_game_view_t *view)`（比较 provider/phase/hero_pct 与 `s_anim.last_*`，含未提交缓存期间的 stale 判定）；`page_cache_try_blit_normal()` 对 MAIN 额外要求该值为 true，否则让矢量路径渲染并启动/延续动画；同时在 `page_cache_render_page()` 用 commit=false 时不要覆盖 `s_anim.last_*`（保持现状），由下一次正常帧补一次连续动画，不出现回跳（起点从 `anim_value(now)` 取当前显示值，而不是旧 s_anim 值——需在 `av_main_screen_anim_sync_pending(view,tick)` 中把 `from_pct` 设为缓存已显示的 `target` 或当前值，再决定是否扫）。实现时新增 Host 用例：拖动中注入新 hero_pct，settle 后不得出现“目标→旧值→目标”。
  6. P2-3 HUB 选择：可选在 `av_hub_screen` 为选中 tile/row 的描边加 3 tick ease-out 淡入（需要把选中变化 tick 存入 runtime 并像 `s_anim` 一样全局有界），reduce_motion 立即高亮；默认优先级低于 S1–S6，不做也可接受。
  7. P2-4：删除 `av_secondary.c` 旧入口或从 CMake/game.sim 移除 `av_secondary.c`（若仅测试用则保留但改名为 legacy 并加 reduce_motion 参数）；避免继续编入死代码。

---

## 4. 与既有 Host / 真机测试的兼容性与回归检查清单

### 4.1 受影响的既有测试与注意点

| 测试 | 必查断言 | 对 v2.7 变更的兼容要点 |
| --- | --- | --- |
| `tools/verify_firmware.py` `model_test`（460 checks） | `av_boot_duration_ticks` 30/12；`av_boot_*` 角度/alpha/name 曲线精确值；`av_standby_*` 模型；其它纯模型 | S1–S7 不应改 `av_boot.h` 曲线/`av_standby_model.h`；S5 仅改运行时 fade 常量/helper，不动 boot probe/name 模型；若改 `LONG_PRESS_TICKS` 等常量需同步常量断言（当前 model_test 未断言手势常量，但含 `av_boot` 值） |
| `verify_firmware.py` host sim + gesture replay（3 场景，frame 34..44） | 3 个 replay 帧哈希互异且≠基线；tap/swipe_right/swipe_left 在释放后第 7 帧截图（frame 44）必须已稳定；`model_test`/`contracts` 等 | S4 的 settle `N ≤ 7` 保证 frame 44 已回到正常页；S3 修改 tap 使用 press 坐标（replay press/release 坐标相同或几乎相同）应仍产生同语义不同哈希；S5 fade 结束后截图仍稳定；不要改变 replay 输入时序/状态 JSON 字段名 |
| `tools/verify_boot_standby.py`（20 checks） | boot p=0..29 boot=true；tick30 handoff、tick34 main ink>30000；p=0 仅顶栏；安全区 [24,456]×[20,460] 与右上状态角为空；p8/p16/p24 轨迹/探针；p29 center< p20 且>0；p0..29 帧互异；touch skip 在 frame8 按下、10 松开后 boot=false、pointer_x=0、pointer_down=false、ink>30000；frame14/15 下一次 tap 进 DETAIL；reset 不重播；手动 AOD/DIM/SLEEP 状态与亮度/inK；AOD 横滑到 DIM、SLEEP 黑帧；SLEEP tap 唤回 screen3；face-down 0.8 s→SLEEP、touch 唤醒吞 tap；demo idle 在 tick1828/1829 边界进 SLEEP；tick500 tap 重置倒计时 | S5 fade 变化不影响 boot p0..29 与 tick34（fade 已结束）；S6 SLEEP 按下即醒会让 manual sleep wake 早 1 tick，仍满足最终 screen3 ink>30000；`standby_manual_sleep_wake` tap 释放坐标不变；**idle 边界 1828/1829 与 boot handoff tick30 不得改 update 顺序/计数**；`wake_fade` 不能在 tick30/34 的像素断言上引入非零墨迹（只在待机唤醒） |
| `verify_standby_frames.py` + `standby_harness.c`（15 checks） | 状态 JSON `boot/power/screen/standby_auto/brightness`；FULL/LITE 30/20/15；夜间；STALE 45/130；UNPAIRED；自动 60s→DIM、300s→LITE/SLEEP；帧门控：重复不提交、数值 60 s 延迟、分钟边界提交、SLEEP 1 黑帧后 0 帧且忽略数据；AI boot skip/wake 吞掉且 30+ tick 不录音、释放后再按进 AGENTS；reduce_motion static plate 两帧全等；5 主题 accent 精确匹配 | **待机渲染分支与帧键不可改动**（S2/S6 只改 ACTIVE 路径和唤醒边界，不向 NIGHT DIAL 加动画）；S6 白天/无有效时钟不改变 brightness（ai_wake 期望 60）；boot 启动路径不新增帧；S3 AI 按键状态机不动 `wake_only` 逻辑；S5 boot plate 仍应完全相同且 ink 范围不变 |
| `verify_v06_contracts.py --strict --skip-ui-assets`（22） | NVS/AVL1/AVC1 布局不变；runtime 无 LIVE 字面量；CMake/game.sim 源列表包含所需文件；状态哈希/协议不被破坏 | 新增字段仅加在 `host_state_t`（非持久化）；若新增 `.c/.h` 需同步 `CMakeLists.txt`、`game.sim.json`、`firmware/token_dial` 快照；不要改 state_hash 定义；state_json 保持现有 key（可追加但需确认 contracts 不校验多余字段） |
| `verify_ui_assets.py` | 颜色 token、CJK 10px、对比度、硬编码审查、安全区 | S7 按压反馈只用现有 token；不新增 hex/字体；overlay 不改变静态布局/安全区；S2 overlay 颜色与现绘制一致以保持 contrast/ink 检查 |
| Bridge 316 tests / `qa_v20.py` / `qa_v21.py` | WebUI `CONSOLE_VERSION`、版本门禁、设计页安全测试、NVS STALE→LIVE | v2.7 版本号/文档发布时再更新；本审计不改版本/WebUI |
| 真机既有门禁 | `verify_hw_feedback`、`test_dnd_sound`、`stress_brightness`、boot/standby 24/24、`hw_feedback_check`、`brightness_stress` | S2 overlay 实测需要设备验证每帧耗时（期望仍接近缓存 blit）；S4/S3 需真机手指体感验证；S6 夜间亮度缓冲若实施需更新 boot/standby 真机脚本的 brightness 日志期望（在 wake 帧可能出现中间 brightness=35）；备份 `/router_rules` 与 Desk 脚本、不动 `desk_clock/`/`homing/` |

### 4.2 建议新增的回归用例（可把本次 harness 场景移植进 v2.7 验证脚本）

1. `anim_stuck_guard`：触发主弧扫后 1 tick 切 DETAIL，随后 60 tick 空闲窗口提交数必须 =20（不是 60），页缓存命中恢复。对应 P0-1/S1。
2. `idle_breath_uniform`：LIVE 状态 MAIN/DETAIL/HUB 各 150 tick 同时采样 topbar LIVE 点信号强度：每屏应有 ≥8 个不同量化值、变化 ≥40 次/150 tick（10 Hz），主屏不得出现整秒冻结或旧值回闪。对应 P0-2/S2。
3. `gesture_hold_matrix`：HUB 上按住 N=1..20 tick 矩阵；N<18 松手→SUBPAGE（无死区），N≥18 在 update #18 →MAIN；dx=10/18 预览中松手→回弹不 tap；dx=18 按住 20 tick 不触发长按；dx=24 松手回弹不 tap；MAIN/DETAIL 预览一致。对应 S3/P1-1/P1-2。
4. `hit_anchor_and_gutter`：DISPLAY 亮度行按 `-`(x=295) 滑到 `+`(x=305) 松手，亮度必须 60→50；按 `+` 滑到 `-` 必须 60→50（或中性带无变化）不得反向；随机 ±15 px 抖动命中同一控件。对应 S3。
5. `settle_continuity`：dx=-47 回弹、-48/-60/-400 提交；记录每个展示帧 offset（可用截图/像素位移或导出调试）；断言首帧位移 ≤ `max(32, 0.25*|delta|)`、总时长 4–7 tick、速度快的 fling 首帧位移 ≥ 慢放，final 回到目标页；replay 在 release+7 帧已稳定。对应 S4。
6. `fade_curve_no_tail`：MAIN→DETAIL 逐帧 luma：首暗帧 ≥ 稳定帧 60%（新 alpha100），最长 4 tick 内稳定；不存在“已接近稳定后又整体回跳 >1 个 RGB565 LSB”；reduce_motion 下无任何 veil 帧。对应 S5。
7. `standby_wake_consistency`：自动 SLEEP / 手动 SLEEP / AOD / DIM / face-down SLEEP 每种状态触摸按下必须在同 tick 唤醒（手动 SLEEP 不再等松手）；AI 键 ≤3 tick 唤醒且不录音；唤醒微淡入 ≤2 tick 结束（reduce_motion 为 0 帧）；待机内仍有 SLEEP 1 黑帧后 0 提交、帧门控重复不提交。对应 S6。
8. `touch_feedback`（可选）：按下某 HUB tile/设置按钮期间只局部像素变化（不整屏矢量重排、不越安全区），松手恢复；reduce_motion 同样；长按 v2.7 触觉参数在真机 `verify_hw_feedback` 中校验。

### 4.3 实施顺序建议

1. S1（1 个约束函数 + 两处判定，收益最大/风险最低）
2. S3 手势边界 + S4 settle（直接改善误触与手感，需同步 Host 手势用例）
3. S2 页缓存 overlay（主屏呼吸根治，需设备性能采样确认）
4. S5 转场统一淡出（小改动，注意 3 帧序列的截图基线）
5. S6 待机唤醒一致性/微淡入/夜间亮度（先更新 docs/测试预期）
6. S7/P2 打磨与旧代码清理

---

## 5. 红线与未做项

- 未修改 `D:\Mosaico\token_dial` 公开仓库、`projects/token_dial` 生产源码、`homing/`、`desk_clock/`、设备/NVS/协议；证据文件全部位于 `evidence/v27-agents/interaction*`。
- 所有建议保持：**不伪造状态**（弧扫/呼吸只改变同一真实百分比/状态的视觉呈现，动画结束必须精确落回目标值）、**待机 NIGHT DIAL 零常驻动画、SLEEP 后 0 帧**、**reduce_motion 下无扫描/无呼吸/无 settle/无转场淡出**、**安静时段与待机静音不被破坏**。
- 本报告中的设备耗时/真实触感（如 S2 overlay 每帧耗时、S4/S6 真机手感、AI 键去抖）仍需 v2.7 在真机用既有测试与截图/日志复核；Host 结论不能替代设备验收。
