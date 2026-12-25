# Token Dial 待机画面（Standby Screen）设计研究报告

> 日期：2026-12-25 · 范围：设计研究（不改生产代码）· 基线：Token Dial v2.4.0 / ESP-Mosaico ESP32-S31 / CO5300 480×480 AMOLED
>
> 结论口径：文中「已证实」= 仓库源码、官方驱动头文件或现有真机日志可核对；「未验证 / 未知」= 仓库与文档里没有证据，必须做硬件 spike，禁止在文案或实现里当成既有能力。
>
> 核心约束回顾：保持 v1.0「dark instrument / runaway compass」仪表美学；保持 `LIVE / STALE / DEMO` 真实性；本地时刻只能来自 AVL1 `observed_second_of_day`（0..86399，-1 未知），不得假设 RTC；电池 / 充电为演示数据（BQ27220 未接入）；不写 NVS 布局 / 协议；不改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、`submodule/esp-mosaico-utils`、`desk_clock` 启动规则。

---

## 0. 结论摘要

1. **推荐概念：「NIGHT DIAL / 夜航罗盘」（方案 A）**。它是当前 v0.5 AOD 预览的「同源升级」：纯黑底上保留唯一一个 300° 开环仪表（圆心 `(240,236)`、半径 `R=96`、线宽 `6px`），环内三行 = `5H` 窗口微标 + **64px Rajdhani Bold 本地时刻** + 32px 剩余百分比；环下两行 = `WK / 30D` 次窗口微读数 + `RESET 22:40`；顶部一行 = provider/窗口 + 真实性状态（`● LIVE` / `○ STALE 12m` / `DEMO`）+ 静音时段（DND）矢量 glyph。不做日期、不做充电指示，因为没有可信数据源。
2. **同一套「待机家族」分两档**：
   - **`STANDBY // FULL`（DIM）**：完整版，真实面板亮度降到 `min(用户亮度, 30%)`（夜间 20%），按「分钟翻转 / 状态变化 / 像素平移」事件出帧，稳态 ≤1 帧/分钟。
   - **`STANDBY // LITE`（AOD）**：去掉 `WK/30D/RESET` 两行、线宽降到 5px、去掉 track 亮色或压暗，只留环 + 时刻 + 主窗口 % + 状态点；面板亮度 20%（0x51 软件档，或在通过硬件验证后使用 CO5300 模块级 AOD 序列），≤1 帧/分钟，每 10 分钟整组 +2px 确定性跳移。
   - **`SLEEP`**：纯黑帧缓冲，0 出帧，不画任何图标；面板命令（`0x28/0x10/0x4F`）全部放在能力门控之后，验证失败时仅黑屏降亮度/不出帧。
3. **硬件现实**：仓库内 `esp_lcd_co5300` 驱动与 BSP **没有 AOD API**（无 `0x39` 封装）；只有亮度 `0x51`（v2.3/v2.4 已真机验证）、Display On/Off `0x28/0x29`、`disp_sleep`（本板带复位 GPIO，驱动会进一步发 `0x4F DSTBON` 深待机，唤醒需复位 + 完整重初始化，不能直接当日常熄屏用）。AOD 面板序列 `FE 00→51 0x33→39` 是模块级文档做法，H3/H4/H5 未验证。因此**第一阶段可以在没有面板 AOD 的情况下交付「软件待机」**：已证实的 0x51 调光 + 纯黑稀疏像素 + 帧提交门控 + 像素平移；面板 AOD / 熄屏作为 Phase 2/3 能力门控项。
4. **当前固件必须补齐的缺口**（否则待机设计落不了地）：
   - 没有空闲计时：60s → DIM 等自动转换不存在，`power` 只能手动在 SYSTEM 页循环或由面朝下 IMU 置 SLEEP；
   - 非 ACTIVE 状态不改真实面板亮度（DIM 只是 alpha 165 黑色遮罩，AOD/SLEEP 只改帧缓冲），且仍按 idle 10 Hz 全帧提交（SLEEP 也在推黑帧），AOD 还有呼吸柔光动画；
   - 当前 AOD 没有时钟 / WK / 30D / DND / 2px 平移，DEMO 被归类成 NORMAL 正常环（真实性缺口）；
   - **AI 键不唤醒待机**：`AV_VOICE_EVT_TAP` 在 `power != ACTIVE` 时仍执行 `enter_agents()`，长按还会启动录音；文档要求「待机首次 AI 只唤醒并消费」；
   - 进入待机时不立即 `av_audio_stop()` / `av_hw_haptic_stop()`；`render()` 在待机态仍无条件叠加 `av_voice_draw_ui` 与转场 fade（进入待机反而多 6 帧淡入）。
5. **时间真实性策略**：时钟锚定最近一次 fresh AVL1 的 `observed_second_of_day`，用 30 Hz `clock_ticks` 外推分钟；15 s 无新包进入 STALE：≤120 s 允许继续外推但时钟转灰并显示 `STALE`，>120 s 隐藏时钟（只保留 `~NN%` 配额与年龄），>30 min 或从未收到快照 / 未配对 / DEMO 自动待机 → 回退 SLEEP 纯黑。不显示日期（协议没有 date/weekday）；`observed_second_of_day == -1`（legacy 包）不画时钟。

---

## 1. 现状与硬件能力审计

### 1.1 当前 idle / power / standby 行为（代码级审计）

证据文件：`firmware/token_dial/components/app_game_runtime/{app_game_runtime.c, av_power_view.c, av_ui_state.c, av_hub_screen.c, av_hw.c, av_voice.c, av_live.h, av_live.c, av_remote.c, av_theme.h}`，以及 `docs/polish-v2.3.md`、`docs/polish-v2.4.md`、`docs/hardware-fusion.md`、`docs/hardware-capability-matrix.json`。

| 项 | 当前实现（v2.4） | 与待机目标的关系 / 缺口 |
| --- | --- | --- |
| 电源状态模型 | `av_ui_power_t`：`ACTIVE / AOD / DIM / SLEEP`，`ui.power` 是 transient 字段，不持久化（`av_prefs` 明确排除） | 可作为待机态基础，但需新增真实状态机字段（空闲起点、时钟锚点、像素平移相位、面板已应用亮度、能力等级） |
| 进入方式 | ① SYSTEM 子页第 2 行「电源模式」手动循环（`av_ui_setting_adjust`）；② BMI270 面朝下：z ≤ −0.70g 连续 24 tick（≈0.8s）且 `face_dnd==true` 且 `power==ACTIVE` → `SLEEP` + `face_sleep_latched` | **没有自动 idle 计时**（无 `last_input`、无 60s→DIM、无 timeout→AOD/SLEEP；固件也未读取 Vibe `timeout`） |
| 唤醒方式 | 触摸按下：非 ACTIVE 时 `av_ui_power_wake()` 并吞掉手势（例外：SYSTEM 电源行 release 允许继续循环预览）；面朝下睡眠：翻回正面 z ≥ +0.30g 连续 9 tick（≈0.3s）唤醒；remote `ACTION_APPLIED` 会唤醒；**AI 键不唤醒**，且 TAP 会 `enter_agents()`、长按可触发录音；手动 DIM/AOD 预览下 IMU 不唤醒（注释写死「Manual power previews are never overridden」） | 待机必须补「AI 键首次按下仅唤醒并消费、不录音不导航」；翻面唤醒只适用于面朝下锁存的 SLEEP（平放桌面 z≈+1g，不能作为 AOD 唤醒条件，否则永不入睡） |
| 面板亮度 | `av_hw_brightness_set()` → `esp_lcd_panel_co5300_set_brightness(panel, 0–100)`（0x51，0–100→0–255）；仅当 `ui.brightness != applied_brightness` 时在 `update()` 中先 `raylib_lite_raylib_port_flush(250u)` 再下发，失败 30 tick 后重试；启动首帧前应用一次 | **power 状态完全不改面板亮度**：DIM 是主屏上叠 `DrawRectangle(0,0,480,480, alpha 165)` 黑纱；AOD 是低 alpha 颜色；SLEEP 只是清成黑色。真机亮度仍停留在用户设定值 |
| DIM 画面 | `av_power_draw()` 里固定调用 `av_main_screen_draw_ui(dim_ui, view, tick)`（强制 `power=ACTIVE`）+ 黑纱 | 不管进入前在哪个页面都画主屏；与设计稿「保留当前页」不一致；静态 + 仍随 idle 节奏重绘 |
| AOD 画面 | 纯黑；圆心 `(240,240)`、`R=84`、线宽 8、120°→60° 300° 环；`5H`（Mono 12，cap top 213）+ 40px 数字（cap top 242）+ 18px `%`；实心弧 + r=3.2 端帽 + 14px halo（`sinf` 呼吸，base alpha 30，周期 96 tick）；STALE/OFFLINE 珠链（ash）、UNPAIRED 珠链（sync）、OVER 满环；alpha 层级 track 110–140 / arc 155–180 / digit 180–195 | 无时钟、无 WK/30D、无 DND/充电指示、无 2px/10min 平移、无昼夜调光；**`AV_PHASE_DEMO` 被映射为 `PW_ST_NORMAL`，DEMO 样例会以正常信号色环显示**；`aod_enabled` 偏好不参与逻辑；无能力门控 |
| SLEEP 画面 | `ClearBackground(AV_POWER_VOID)` | 仅清黑帧缓冲；不关面板、不改亮度 |
| 渲染节奏 | 固定 30 Hz tick；`render()` 在非 dirty 且无触摸/滑动/fade/voice 时每 3 tick 才画一次（`IDLE_RENDER_DIV=3` → 10 Hz）；power≠ACTIVE **不在跳过条件内**；`page_cache_screen_ok` 要求 `power==ACTIVE`，所以待机态不走 PSRAM 页缓存，每次 idle 帧都矢量重绘并 present 整帧 | 待机态（含 SLEEP）仍按 10 Hz 全帧提交；AOD 呼吸动画使每帧内容都变，无法静态复用。无「仅事件/分钟出帧」门控 |
| 渲染叠加层 | `render()` 在 `DrawCurrentScreen` 之后无条件执行 `av_voice_draw_ui()`，若 `fade_ticks>0` 再叠全屏黑 fade；power 变化也算 transition（`transition_note` 检查 `ui.power != last_power`）→ 进入待机会先 6 帧（约 200ms）淡入 | 待机画面不应被语音叠层/转场 fade 覆盖；进入待机应瞬切 |
| 输出门控 | `output_muted()` = `power != ACTIVE` 或 `quiet_hours_active()`；后者要求 `ui.dnd && observed_second_of_day ∈ [22:00, 08:00)`，`sod < 0` 返回 false（未知时间不静音）；`haptics_pulse` / `sound_play_feedback` 均检查；门控时 `av_hw_haptic_stop()` | 非 ACTIVE 全静音已成立；但进入非 ACTIVE 的瞬间没有显式 `av_audio_stop()`；`quiet_hours_active` 只用包内时间不外推，与「待机时钟」需统一；未知时间不静音与设计稿 fail-safe 有出入（报告只记录，不越权改） |
| 告警 / 补播 | 当前固件没有自动告警队列：phase 切换/触觉音只在 DEMO 主屏手动点 phase 区域时触发；无 pending 队列 | 「唤醒不补播」目前天然成立，但实现真实告警/待机状态机时必须把它写成不变量（无队列、进入待机立即停输出） |
| 数据真实性 | `resolve_view()`：fresh live（age ≤ `AV_LIVE_STALE_TICKS=450` ≈15s）→ live；否则有历史包 → `AV_PHASE_STALE` 保留最后真实数据（age 更新、无 ETA、`demo=false`）；从未有过包 → 内置 DEMO 样本（`demo=true`，`observed_second_of_day=73552` 固定值） | 待机必须沿用同一优先级，不能把 DEMO 样本或旧时间画成实时 |
| 电池 / 充电 | `av_ui_battery_demo_values()` 仅按 SYSTEM 页演示选择器返回 82/12/4% 或 USB，`charging` 恒为 false；无 BQ27220 读取 | 待机**不显示充电/电池指示**；保留为后续能力门控项 |
| AOD 偏好 | `aod_enabled` 进 `token_dial` NVS blob、WebUI 标注 `saved pref · panel AOD not wired`；本地 DISPLAY 行仍可切换 ON/OFF，无「不可用」文案/禁用 | 后续需能力门控与诚实文案（`panel AOD 未接入 / 仅软件待机`） |

### 1.2 CO5300 / BSP / IDF 可用 API 核查

| 来源 | 已提供的接口 / 事实 | 未提供 / 未知 |
| --- | --- | --- |
| `managed_components/espressif__esp_lcd_co5300/include/esp_lcd_co5300.h` | `esp_lcd_new_panel_co5300()`；`esp_lcd_panel_co5300_set_brightness(panel, 0–100)`；注释：低功耗由 `esp_lcd_panel_disp_sleep()` 提供，带 reset GPIO 时驱动也会进入 Deep Standby 并在 wake 时恢复面板，否则标准 Sleep In/Out | **没有任何 AOD API / `0x39` 接口** |
| `esp_lcd_co5300_spi.c` | 亮度 `0x51`（`percent*255/100`）；`disp_on_off`：`0x28/0x29`；`disp_sleep(true)`：`0x10 SLPIN`，延时 120ms，**若 `reset_gpio_num >= 0` 再发 `0x4F DSTBON` 深待机**；`disp_sleep(false)`：深待机则先 reset + 重新 init，否则 `0x11 SLPOUT` | 标准 Sleep In 后若想避免 DSTBON，驱动没有「仅 SLPIN 不进深待机」的独立 API；本板 BSP 初始化传入了 reset GPIO（日志打印 RST 引脚），照搬 `esp_lcd_panel_disp_sleep(true)` 会进深待机 |
| BSP `bsp/display.h`（workspace submodule 快照） | `bsp_display_brightness_set()`（0x51）、`bsp_display_on()`（Sleep Out 0x11 + Display On 0x29）、`bsp_display_off()`（0x28 + Sleep In）、`bsp_display_enter_deep_standby()`（0x4F，需 RESX 脉冲 + 完整重初始化）、`bsp_display_isolate_cs()` | 无公开 AOD 封装；Token Dial 应用本身不通过 BSP 的 LVGL 路径，而是通过 Board Manager 的 `display_lcd` 面板句柄直接调驱动（见 `av_hw.c`） |
| 模块功耗文档 `.agents/skills/mosaico-power/references/sleep-peripherals.md` | 模块级参考：AOD 进入 `FE 00 → 51 xx → 39`（20% 用 `xx=0x33`），恢复 `FE 00 → 38` 再恢复用户亮度；黑屏睡眠 `28 → 10`，恢复 `11` + 延时 + `29`；警告：**AOD 不保证原渐变/灰度，需检查文字可读性**；`28→10` 不能保留画面；检查驱动是否附加 Deep Standby | 未在本机实测；未说明 AOD 模式下能否继续接收 QSPI 帧更新、TE 行为、与 Raylib presenter 的交互 |
| 触摸 CST9220 | 驱动 `esp_lcd_touch_new_i2c_cst9220()`；产品说明写 CST9217；INT=GPIO6 | 休眠 `D1 05` / 恢复 `D1 09` 是否支持触摸唤醒未确认；无已确认的低速扫描命令；待机期间触摸轮询需保持现状 |
| `av_hw.c`（Token Dial 侧） | 通过 `esp_board_manager_get_device_handle("display_lcd", &lcd)` 取 `panel_handle` 调 `esp_lcd_panel_co5300_set_brightness`；v2.4 证明**必须先用 `raylib_lite_raylib_port_flush(250u)` 排空 presenter 队列**，否则与异步 SPI 颜色传输并发会死锁 | 当前只取了 `panel_handle`；是否能从 `display_lcd` 句柄拿到 panel IO 句柄发原始命令（如 `0x39`/`0x38`/`0x12`/`0x10`）未在代码中确认；需薄适配并验证访问路径 |
| 总线与 presenter（`hardware-fusion.md`、`hardware-capability-matrix.json`） | TE_SYNC 下每次 present 推整帧 460,800 B；40 MHz 实测约 24.3 ms（≈19.1 MB/s），**无部分刷新**；50 MHz 为 CO5300 规格上限，80 MHz 属超规格不发布；稳态建议 0 帧或 ≤1 Hz | 驱动 / 引擎是否支持局部窗口更新未验证（TE_SYNC 整帧路径下「脏区只省 CPU 不省总线」） |
| 功耗证据 | 历史参考：320 MHz、60% 亮度静止画面整板黑≈78 mA、白≈160 mA（条件不全）；AOD 历史约 10 mA 待复核；light sleep 保留显示 12.3 mA / 拔屏 2.98 mA（条件不全，不可跨表拆算） | **本机各电压态电流、AOD 平均 ≤15 mA、8h 无可见烧屏/残影（H4/H5）均未实测**；不写续航承诺 |
| MCU 睡眠 | 无 light/deep sleep 集成；USB-Iris 心跳需常连；deep sleep 会重启丢 RAM/会话；BSP `bsp_power_enter_deep_sleep()` 存在但不在应用路径 | 硬件 light sleep 仅列 P2；待机是「应用级软件待机 + 可选面板态」，不是 MCU 睡眠 |

**关键判断**：在当前仓库与驱动能力下，可立即依赖的面板能力只有 **`0x51` 亮度**（已真机验证）。`0x39` AOD、`0x28+0x10` 熄屏、深待机都不是已验证能力；`esp_lcd_panel_disp_sleep(true)` 在本板还会被驱动升级成 `0x4F` 深待机（需复位重初始化），不能不加判断地用于日常 SLEEP。

### 1.3 数据与真实性约束（待机设计的硬边界）

| 数据 | 来源 / 语义 | 待机可用规则 |
| --- | --- | --- |
| 本地时刻 | AVL1 64B 包 `flags` bit1 + `reserved0` 携带 `observed_second_of_day`（0..86399，主机观测时刻的本地秒）；legacy 包 / 无 bit1 → `-1` | 仅在 fresh LIVE 包上可信，可用 `clock_ticks` 锚定外推分钟；**无 date/weekday**，不显示日期；未知 → 不显示时钟 / 占位；STALE 超过宽限期隐藏时钟 |
| 5H / WK / 30D | `hero_left_pct`（主窗）、`week_left_pct`、`extra_left_pct` / `reserved[0]`（0xFF=无 30D）；`reset_clock[8]`、`week_reset_clock[16]`（主机给的本地时刻字符串） | 与主屏同一口径：剩余 % 整数；缺失写 `—`；STALE 写 `~NN%`；`30D` 在 `show_30d==false` 或无 extra 时不显示；`reset_clock` 仅在有效字符串时显示 |
| LIVE / STALE / DEMO | fresh ≤15s = LIVE；有过包但过期 = STALE 保留真实旧值；从未有包 = 内置 DEMO 样本（`demo=true`，时钟字段固定 20:25:52） | 自动待机：LIVE/短期 STALE 可进待机画面；DEMO / UNPAIRED / 超过 TTL 的 STALE → SLEEP 纯黑；手动预览若必须显示 DEMO，需显式 `DEMO · SAMPLE` 标记、不显示伪时钟、不画成普通 LIVE 环 |
| DND / 静音时段 | `ui.dnd` + 本地时间 ∈ [22:00, 08:00) 时 `quiet_hours_active()` 为真（当前仅用于输出门控） | 待机顶部可显示静音 glyph 仅当 `ui.dnd && 有效本地时间 ∈ [22:00,08:00)`；时间未知不显示；DEMO 不显示；与实测输出门控共用同一时间函数 |
| 电池 / 充电 | 仅演示选择器；无 BQ27220；`charging` 恒 false | **待机不显示电池 / 充电图标**；后续只有在真实电量计接入且充电态去抖确认后才显示，未知保持隐藏 |
| AI 键 | GPIO7 低有效，`av_voice.c` 30 Hz 轮询并注入测试 hook；物理按压未人工验证 | 设计上作为唤醒路径，但实现必须补待机门控并做注入 + 实机验证；不能假设一定可用（触摸始终是保底唤醒） |

---

## 2. 待机画面设计

### 2.0 共同视觉规范

- **画布与安全区**：480×480，纯黑 `void #000000`；R60 物理圆角。待机内容组基准安全框 `x∈[64,416]`、`y∈[72,404]`，加像素平移 +2px 后仍留 ≥12px 边缘，所有关键内容同时落在 `[56,424]×[44,424]` 设计安全区与 R60 圆角内。
- **像素平移**：整个待机内容组（环/文字/指示）做整数偏移，四相位循环 `(0,0) → (+2,0) → (+2,+2) → (0,+2)`，每 10 分钟整点跳一次（与分钟帧重合，不额外加帧）。单帧硬切、不补间；`reduce_motion` 下照常执行（防烧屏优先）。
- **配色（只用 `av_theme.h` 既有 token）**：
  - 背景 `void`；环轨 `track #2A2E35`（AOD-LITE 可压到 alpha≈140 叠黑，进一步减亮像素）；文字 `bone #F0EEE4` / `ash #8A8F98` / STALE 数值 `dim_bone #84837D`；
  - 语义状态：CRUISE/PACE `bone`（弧）+ `signal` 端帽；WARN80 `caution #FFC400`；CRIT95 `critical #FF6A00`；OVER `over #FF2E4C` 满环；STALE/OFFLINE `ash` 珠链；UNPAIRED `sync #4DE8FF` 虚线；DEMO `sync` 顶边斜纹 / 标记；
  - 文字只用整色（不靠降 alpha 到 4.5:1 以下）；层级靠字号、字重、ash/bone 区分；面板调光由真实 `0x51` 负责，不用「再压 alpha」代替低亮度。
- **Accent 使用**：5 档 accent 主题只作用于 LIVE 正常态的**弧端 6–7px 端帽圆点**（及可选极小的当前窗口刻度点），不用于大面积弧、背景或状态色；`● LIVE` 状态点固定用语义 `signal`，保证真实性颜色不随主题漂移。
- **字体与可用字号（`av_font_data_*` 已烘焙）**：
  - `AV_FACE_DISPLAY_BOLD`（Rajdhani Bold）：18–64、88、104、112（64px：line 83 / ascent 60 / cap 42）；
  - `AV_FACE_DISPLAY`（Rajdhani SemiBold）：18–64（32px cap 20，36px cap 23）；
  - `AV_FACE_MONO`（JetBrains Mono Medium）：12、13、14、16、18、20（12px line 17 / cap 9；16px line 22 / cap 12）；
  - `AV_FACE_CJK`：12–36；待机全部用 ASCII + 既有符号（`·`、`—`、`→`、`~`），不新增中文字形，避免改字体子集与增大 flash。
- **文字定位**：沿用现有 `y_top = cap_top − (line_height − cap_height)/2` 约定（`av_power_view.c` 的 `pw_y_top_for_cap_top`）；下列所有 y 均为 cap top。
- **状态编码（形状 + 颜色 + 文本三通道，不靠颜色独义）**：

| 状态 | 环 / 图形 | 主数值 | 顶部状态标签 | 时钟 | 自动待机是否进入 |
| --- | --- | --- | --- | --- | --- |
| LIVE · CRUISE / PACE | 实心弧（剩余%×300°）+ accent 端帽（PACE 另在弧缺口方向加 6px caution 小三角，只出现在 DIM-FULL） | `68%` bone | 6px signal 圆点 + `LIVE` | 正常 bone | 是 |
| LIVE · WARN80 | 实心弧 caution + 端帽（用状态色或 signal） | `20%` caution | `● LIVE` | bone | 是 |
| LIVE · CRIT95 | 实心弧 critical + 端帽 + 端帽外侧 2px 双短刻线 | `5%` critical | `● LIVE` | bone | 是 |
| LIVE · OVER | 满 300° over 环（无端帽；形状通道=满环） | `0%` over | `● LIVE` | bone | 是（不自动亮屏） |
| LIVE · 时钟未知（sod=-1） | 同 LIVE 对应状态 | 中置 48px `68%` | `● LIVE`（无时钟，不显示 DND glyph） | 不画 | 是（仅配额） |
| STALE 15s < age ≤ 120s | 4px `ash` 珠链/虚线环（10/8），无端帽 | `~68%` dim_bone | 空心小圆 + `STALE 12m`（ash） | dim_bone 继续走（外推） | 是 |
| STALE 120s < age ≤ 30min | 同上 | 中置 48px `~68%` dim_bone | `STALE 3m` + 年龄 | 不画 | 是（仅配额） |
| STALE > 30min / 无包 / UNPAIRED | — | — | — | — | **否 → SLEEP 黑**（手动预览保留最小虚线环 + `UNPAIRED` / `NO DATA`） |
| DEMO | 手动预览：sync 顶边 4px 斜纹条 + `DEMO` 章；自动待机不允许 | 手动预览 `SAMPLE 64%`（不画 LIVE 环） | `DEMO` sync | 不画（样本时间不是真实时间） | **否 → SLEEP 黑** |
| 面朝下 / 手动 SLEEP | 无（纯黑） | — | — | — | SLEEP |

> 说明：STALE 阈值 15s 来自当前固件 `AV_LIVE_STALE_TICKS=450`（而非旧设计稿的 30min 门槛）；本报告区分「运行态 STALE 起点 15s」与「待机黑屏回退 TTL 30min」，两者都是常量，后续实现集中在同一头文件便于测试。

---

### 2.1 方案 A：NIGHT DIAL / 夜航罗盘（推荐）

延续主屏的「开环罗盘」符号：一个 300° 环既是配额计量器，也是时刻的仪表盘边框；环内读时刻与主窗口余量，环下读次窗口。没有呼吸光、没有渐变、没有装饰扫描线。

#### 2.1.1 FULL 版（DIM / 软件待机）

```text
 480 x 480  (pure black #000000; all coords = base, group shifts +0/+2 px)
 +--------------------------------------------------------------+ y=0
 |                                                              |
 |      CLAUDE CODE · 5H                 [DND glyph]  ● LIVE    | cap top 88  (x 104..376)
 |                                                              |
 |                    . - - - 300° ring - - - .                 | outer top 137
 |                 (       5H                )                  | cap top 168  Mono 12 ash
 |                 (                         )                  |
 |                 (       20:25             )                  | cap top 198  Rajdhani Bold 64 bone (cap 42)
 |                 (                         )                  |
 |                 (        68%              )                  | cap top 250  Rajdhani Bold 32 (cap 20)
 |                    ` - - -  gap - - - '                      | bottom 335 (gap 60°..120°)
 |                     center (240,236) R=96 w=6               |
 |                                                              |
 |                    WK 41%   ·   30D 52%                      | cap top 356  Mono 16, tracking 1
 |                        RESET 22:40                           | cap top 386  Mono 12 ash
 |                                                              |
 +--------------------------------------------------------------+
```

| 元素 | 几何 / 样式 | 内容与规则 |
| --- | --- | --- |
| 顶部左 | x=104 左对齐，cap top 88，`AV_FACE_MONO` 12，tracking 1，`ash` | `CLAUDE CODE · 5H`：provider 枚举 + 主窗口标签（主窗口= `default_lens` 夹取后可用者，不可用回退 5H；`5H`/`WK`/`30D`/`EXTRA` 同 L1 口径）。STALE 时仍保留（标明显示的是哪个窗口的旧值） |
| 顶部右 | 右缘 x=376，cap top 88，`AV_FACE_MONO` 12；文本左由 measure 定位，前面放矢量图标 | LIVE：6px `signal` 实心点 + `LIVE`（bone）；STALE：5px `ash` 空心环（描边 1.5px）+ `STALE Nm`（ash，分钟取 `age_seconds/60` 向上取整，0m 显示 `STALE`）；DEMO 仅手动预览：`DEMO`（sync） |
| DND glyph | 14×12 矢量喇叭 + 斜线，`ash`，位于状态标签左侧 12px 处，纵向与 12px 行盒居中 | 仅当 `ui.dnd && 有效本地时间 ∈ [22:00,08:00)` 时出现；DEMO / 时间未知 / SLEEP 不显示；不接收点击，不写文字「勿扰」以减像素 |
| 电池 / 充电 | 预留顶部 x≈84..102 的 18×10 槽位，**当前一律不画** | 只有未来 `battery_known && charging_confirmed` 才允许出现；低电 ≤15% 只在 future 策略里抑制 AOD，不在当前画面伪造 |
| 主环 | 圆心 `(240,236)`，`R=96`，线宽 6，起点 120° 顺时针 300°（底部 60° 缺口）；轨道 `track`（alpha 约 200；LITE 140） | 活动弧 = 主窗口剩余% × 300°；CRUISE/PACE 用 `bone`，WARN80 `caution`，CRIT95 `critical`，OVER 满 300° `over`；LIVE 非 OVER 端帽 r=3.5px：CRUISE/PACE 用 accent 主题色，WARN/CRIT 用状态色；STALE/OFFLINE 改 4px 珠链（`av_draw_ring_dashed`，dash 0.2°/gap 9.8° 或等价 10/8px 虚线，ash），无端帽；UNPAIRED 同法用 sync。**无 halo、无呼吸** |
| 窗口标签 | 居中 x=240，cap top 168，`AV_FACE_MONO` 12，tracking 2，`ash` | 主窗口标签 `5H` / `WK` / `30D`。画在 `R=96` 环内（y=168 处内弦宽约 127px，余量充足） |
| 时钟 | 居中 x=240，cap top 198，`AV_FACE_DISPLAY_BOLD` 64，`bone`，tracking 0 | `HH:MM` 24 小时制，分钟精度；不画秒、不闪冒号。仅当 LIVE 且 `observed_second_of_day ≥ 0`（或 STALE 宽限期内）显示；未知时整行不画，改由数值占中（见下） |
| 主数值 | 居中 x=240，cap top 250，`AV_FACE_DISPLAY_BOLD` 32（cap 20），tracking 0 | `68%`，颜色随状态（bone/caution/critical/over；STALE 用 `dim_bone` 并加 `~` 前缀）。时钟不显示时：改用 48px（cap 32）cap top 212 居中显示 `68%` / `~68%` / `—`，窗口标签保持 y=168 |
| 次窗口行 | 居中 x=240，cap top 356，`AV_FACE_MONO` 16，tracking 1 | `WK 41%` + `·` + `30D 52%`；标签 ash、数值 bone；`30D` 在 `show_30d==false` 或无 extra 时整段省略（只剩 `WK 41%`）；缺失写 `—`；STALE 时数值加 `~` 并转 `dim_bone`。不显示 Live 点、不轮播 |
| 重置行 | 居中 x=240，cap top 386，`AV_FACE_MONO` 12，tracking 1，`ash` | `RESET 22:40`（来自 `reset_clock`；主窗口为 WK 时 `RESET MON 00:00` 取 `week_reset_clock`；无效/过期写 `RESET —` 或省略）。STALE 保留旧 reset 时间但顶部已有 STALE 年龄 |
| 帧缓冲底 | `void` | FULL 估计亮像素 <6%（以 host 逐像素统计为准，不作为验收数值） |

#### 2.1.2 LITE 版（AOD / 低像素负载）

```text
 |      CLAUDE CODE · 5H                 [DND]  ● LIVE          | cap top 88
 |                 (       5H                )                 |
 |                 (       20:25             )                 | cap top 198  Rajdhani Bold 64
 |                 (        68%              )                 | cap top 250  Bold 32
 |                    ` - - -  gap - - - '                     | R=96 w=5, track alpha 140
```

- 与 FULL 相同圆心、字号、位置与状态规则；
- 差异：环线宽 5px（STALE 珠链 4px），track 压暗到 alpha≈140；**省略 `WK/30D` 行与 `RESET` 行**，顶部仅保留 provider·窗口与状态（+DND glyph）；总亮像素目标 <3–4%。
- 若通过硬件验证后确认 `0x39 AOD` 下细弧 AA 边缘发糊/灰阶丢失（模块文档明确警告不保证渐变/灰度），可退化到「LITE-TXT」：环改为 4 段等分刻度块 + 全靠 64px 时钟与 `5H 68%` 文本，保证可读性；此为硬件验证后的条件变体，不预先假设可行。

#### 2.1.3 亮度、刷新、时间、动效与交互策略（方案 A）

| 项 | 策略 |
| --- | --- |
| 面板亮度（已验证的 0x51 路径） | ACTIVE = `ui.brightness`（用户设置，20–100）；DIM-FULL = `min(ui.brightness, 30)`，夜间（有效时钟 ∈ [22:00,08:00) 且 `ui.dnd`）再降一档到 20；AOD-LITE 软件档 = 20（夜间 15，不低于面板可用范围，0x51 支持 0–100）；SLEEP 首选亮度 0 或纯黑不发帧。任何一次 0x51 下发都必须走 v2.4 的「`raylib_lite_raylib_port_flush(250)` 成功 → 更新 applied 值 → `av_hw_brightness_set()`；失败 30 tick 重试」路径；临时亮度只存运行时，不写 NVS、不改 `ui.brightness`；唤醒恢复 `ui.brightness` |
| 刷新节拍 | 取消待机态 10 Hz 轮询出帧。只有以下事件允许出 1 帧：① 分钟边界（LIVE 时钟；每分钟 1 帧）；② 状态/数值级别变化（LIVE↔STALE、WARN/CRIT/OVER 进入或退出、百分比变化且距上次帧 ≥60s；不足 60s 的普通百分比变化合并到下一分钟帧；预警级别跃迁立即出 1 帧）；③ 每 10 分钟像素平移（与分钟帧同帧）；④ 进入/退出待机、亮度档切换（22:00/08:00）、偏好变化；⑤ 唤醒。主循环 30 Hz 继续跑（触摸/IMU/AVL1 心跳不能停），但 `render()` 在无上述事件时直接返回 0，不 `BeginDrawing()`、不 present。稳态 AOD ≈1 帧/分钟 |
| 时钟模型 | 收到 fresh 包时记录 `anchor_sod=view.observed_second_of_day`、`anchor_tick=clock_ticks`；显示 `(anchor_sod + (clock_ticks-anchor_tick)/30) % 86400`（整数运算）；新包到达重新锚定，跳变 >2s 以新包为准（新一轮分钟帧生效）。`sod < 0` 视为未知 → 不画时钟行。15s 无新包 → STALE：宽限 120s 内继续外推但时钟用 `dim_bone` 且顶部 `STALE Nm`；超过 120s 隐藏时钟（中置 `~NN%`）；超过 30min → SLEEP。无日期、无秒、不假设 RTC/时区 |
| 昼夜调光 | 仅当本地时间有效且 `ui.dnd` 开启时：[22:00,08:00) 视作夜间，DIM 面板亮度 20%（日间 30%），软件 AOD 15%（日间 20%）；08:00 整点若仍在待机，出 1 帧并恢复日间亮度；时钟未知按日间处理，不猜夜间。硬件 `0x39` AOD 若启用，白天固定用文档值 `0x33`（20%），夜间是否可更低需 H3 实测后再议，不发明寄存器值 |
| 动效 | 待机零常驻动画：无呼吸 halo、无 LIVE 点脉冲、无秒针、无 fade/滑入；分钟翻转是直接替换帧；状态变化直接替换（AOD 不淡入；DIM 最多 120ms 交叉淡入也可省去）；像素平移为 +2px 硬切；进入待机瞬切，不播放 6 帧入场 fade；`reduce_motion` 下所有行为不变（本来无动效，像素平移保留） |
| Accent | 仅 LIVE 正常态端帽小圆点跟 accent 主题；其余语义色/文字色固定，避免待机画面变成霓虹 |
| STALE / DEMO / 未知 | 见 §2.0 状态表与 §0；核心原则：**自动待机永不呈现 DEMO 样例、未知时钟或过期超 TTL 的旧值**。手动「电源模式」预览为 QA/设置演示保留最小显示，但 DEMO 必须带 sync 标记、无伪时钟 |
| 唤醒与交互 | ① 触摸按下（任意位置，≥全屏可用命中，不要求小目标）：从 DIM/AOD/SLEEP 唤醒到进入待机前的页面，**吞掉本次手势**（不触发点击/导航）；唤醒帧 + 恢复用户亮度 + 可选 10s 提亮；② 翻面：面朝下 ≥0.8s（既有 BMI270 逻辑）从任一状态直接进 SLEEP 并锁存；翻回正面 ≥0.3s 唤醒锁存的 SLEEP；平放桌面的 DIM/AOD 不因 z≈+1g 自动唤醒；不实现拿起/敲击/摇晃唤醒；③ AI 键：GPIO7 任意按下沿在待机态只触发唤醒并消费（长按不录音、不打开 Deck、不进入 AGENTS；释放后再按才正常生效），物理按键需实测；④ 无告警补播：进入待机瞬间 `av_audio_stop()` + `av_hw_haptic_stop()`；待机期间不产生声音/触觉；唤醒不播放提示音/不振动、不重放任何 pending；WARN/CRIT/OVER 变化只更新画面（最多 1 帧），不自动点亮整屏；SLEEP 中接收的数据只更新内存快照，唤醒后按当前状态静态重绘 |

#### 2.1.4 方案 A 优缺点

- 优点：与主屏/历史 v0.5 AOD 视觉同源，品牌识别最强；单一环 + 大时钟，3 秒可读（时刻与主余量）；仅用现有字体、现有矢量 primitive 与 ASCII 文案；像素稀疏、无渐变，对 `0x39` 灰阶退化相对稳健；FULL→LITE→SLEEP 降级路径自然；代码改动集中在 `av_power_view.c` + 少量状态字段。
- 缺点：环在 HAL 下仍有 ~3k 亮像素（可通过 LITE 降线宽/track 压暗）；时钟 64px 的宽度依赖 Rajdhani 字形（「20:25」约 130–150px，需在 host sim 实测确认在环内不碰弧）；`WK/30D` 在 AOD-LITE 中缺席（需唤醒看全量）。

---

### 2.2 方案 B：HORIZON LINE / 地平线（无环排版型）

去掉环形，改用钟表式排版 + 三条 10 段进度条，接近智能手表 AOD 的「大时间 + 小指标」。

```text
 |      CLAUDE CODE · 5H                 [DND]  ● LIVE          | cap top 88
 |                        20:25                                 | cap top 132  Rajdhani Bold 88 (cap 57)
 |                       5H  68%                                | cap top 206  Rajdhani SemiBold 36 (cap 23)
 |   -------------------------------------------------------    | y=254  1px track hairline x=112..368
 |   [5H]  ▰▰▰▰▰▰▰▰▰▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱  68%          | row cy 282
 |   [WK]  ▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱  41%          | row cy 318
 |   [30D] ▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▱▱▱▱▱▱▱▱▱▱▱▱▱▱▱  52%          | row cy 354 (可省略)
 |                        RESET 22:40                           | cap top 386  Mono 12 ash
```

- 顶部状态行与方案 A 相同（cap top 88，左 provider·window，右状态/DND）。
- 时钟：`AV_FACE_DISPLAY_BOLD` 88px（line 113 / ascent 82 / cap 57），居中，cap top 132（cap 132..189），`bone`；时钟未知时该行替换为 `5H 68%` 的 64px 版本或直接隐藏（中置 48px 百分比）。
- 当前/主窗口摘要：`5H 68%`，`AV_FACE_DISPLAY` SemiBold 36，cap top 206，状态色（STALE 用 dim_bone + `~`）。
- 发丝线：y=254，x=112..368，1px `track`/`AV_COL_DIVIDER`。
- 三条窗口行（固定槽位，不随 30D 开关移位）：标签左对齐 x=112（Mono 14，ash，垂直居中于行中心）；10 段条 x=160..336（段宽 14、缝隙 4、高 8；剩余%自左填充；`track` 底；状态色填充；STALE 虚线段 + 55% 值；OVER 满条 over）；数值右对齐 x=368（Mono 16，bone/dim_bone）。`30D` 行在 `show_30d==false` 或无 extra 时整行不画（留空）。
- 状态形状编码：WARN80/CRIT95/OVER 用条色 + 主摘要行颜色 + 文本标签；OVER 主条满格；STALE 虚线条 + `~`；UNPAIRED 虚线 sync 条 + `—`。
- LITE 版（AOD）：状态行 + 88px 时钟（cap top 156）+ 单条 `5H` 10 段条（x=112..368，y=256，段 21×8 缝 4）+ 数值/状态一行；省略 WK/30D/RESET。
- 亮度/刷新/时间/动效/唤醒策略同方案 A（像素平移 + 事件帧 + 0x51 调光）。
- 优点：时钟字号最大（88px），远距离最易读；全部为文字 + 直线/矩形，无曲线 AA，**若 `0x39` AOD 下弧线抗锯齿效果差，方案 B 是最稳的替代**；矢量 primitive 更少。
- 缺点：丢掉「罗盘开环」品牌符号，更像通用手表/手环 AOD；5H 用条形表达不如环直观；三条进度条略像电池仪表盘；WK/30D 与主窗口层级较平。

---

### 2.3 方案 C：TRI-LENS / 三窗同视（多环仪表群）

三个等大 300° 小环并排显示 5H / WK / 30D，时钟置于下方。强调「三个窗口同屏」，但视觉上更接近仪表群/游戏 HUD。

```text
 |      CLAUDE CODE · 5H                 [DND]  ● LIVE          | cap top 86
 |           5H                WK                30D            | cap top 130  Mono 12 ash
 |        . - - - .        . - - - .         . - - - .          |
 |       (   68%   )      (   41%   )       (   52%   )         | centers (112,200)(240,200)(368,200) R=40 w=5
 |        ` - - '          ` - - '           ` - - '            |
 |                        20:25                                 | cap top 282  Rajdhani Bold 64 (cap 42)
 |                      RESET 22:40                             | cap top 372  Mono 12 ash
```

- 顶部状态行同 A（cap top 86）。
- 三环：圆心 `(112,200)`、`(240,200)`、`(368,200)`，`R=40`、线宽 5、300° 开环；外接范围 x≈69.5..410.5（+2px 平移后 ≤412.5，仍在安全区）。各环上方标签 `5H`/`WK`/`30D`（Mono 12，ash，cap top 130）；环内数值 `AV_FACE_DISPLAY_BOLD` 28（cap 约 18）居中；5H 弧用状态色，WK/30D 弧用 `bone`（各自进入 WARN/CRIT/OVER 时也可切状态色，但画面会同时出现多块警示色，需克制：只让 5H 状态色承担告警，WK/30D 始终 bone/ash——非颜色告警信息仍由 5H 承担）；端帽 r=2.5 只用 signal。30D 关闭时第三环不画，布局改为两环居中 `(176,200)`、`(304,200)`。
- 时钟：`AV_FACE_DISPLAY_BOLD` 64，居中，cap top 282（cap 282..324），bone；时钟未知时中置改为 `5H 68%` 36px 或隐藏。
- 重置行：`RESET 22:40` Mono 12 ash，cap top 372。
- LITE 版：保留三环无时钟（或退化为单环+时钟，实际等于方案 A-LITE），降级路径不如 A 干净。
- 优点：三个窗口余量完全平权，一眼看全；三环像素总计与单大环相当（3×~1k px）。
- 缺点：480×480 上三环 + 三数字 + 64px 时钟造成 4 个注意力焦点，1 秒内「先看哪」不明确；28px 环内数字在 50–80cm 距离的可读性弱于方案 A 的 64px 时钟 + 32px 主数值；三组弧线同时受 `0x39` 灰阶退化影响面更大；更接近「控制台 HUD」而非安静的桌面仪器，长期 AOD 的静态亮像素位置更多（烧屏面积略大）；若同时给 WK/30D 状态色会破坏克制用色。

---

### 2.4 方案对比与推荐

| 维度（1–5） | A · NIGHT DIAL | B · HORIZON LINE | C · TRI-LENS |
| --- | --- | --- | --- |
| 与 v1.0 仪表/罗盘美学统一 | **5** | 3 | 4 |
| 时刻 3 秒可读（50–80cm） | 4（64px） | **5**（88px） | 3（64px 但焦点多） |
| 主窗口余量 3 秒可读 | **5** | 3 | 3（40px 小环） |
| WK / 30D 副窗余量 | 4（DIM-FULL 文本行） | 4（条形行） | **5** |
| 像素稀疏 / 低烧屏面积 | **5** | 4 | 4（三环静态面积更大） |
| AOD 面板灰阶退化鲁棒性 | 4（细弧依赖 AA） | **5**（纯文本+矩形） | 3（三组细弧） |
| 降级到 LITE / SLEEP 的干净程度 | **5** | 4 | 2 |
| 实现/测试工作量（复用现有代码） | **5**（改既有 `av_power_view.c`） | 4 | 3 |
| 被误读为游戏 HUD/手表的脸谱风险 | **低** | 中（通用手表感） | 中高（仪表群） |

**推荐 A（NIGHT DIAL）**：它用最少的语义元素同时回答待机最常问的两件事——「现在几点」「额度还剩多少」，并让罗盘环继续充当产品符号；FULL/LITE/SLEEP 三档共享同一几何与状态表，测试矩阵与降级规则最容易收敛。若 Phase 3 实测证明 `0x39 AOD` 会破坏细弧可读性，**B 作为已准备好的条件替代**（不是并行开发两套；A 的实现将环绘制封装为 `draw_dial_group()` 即可切换）。

---

## 3. 可行性与实现说明

### 3.1 可复用 primitives、字体与代码位置

- **绘制 primitive（全部已有、无堆分配）**：`av_draw_ring_arc()`（实心弧/空心环）、`av_draw_ring_dashed()`（STALE 珠链/虚线）、`av_draw_disc()`（LIVE 点、端帽）、`av_draw_rect_aa()` / `DrawRectangle()`（发丝线、斜纹、状态条）、`av_draw_line_aa()`（DND 斜线/喇叭轮廓）、`av_text_draw()/centered()/right()/measure()`、`ClearBackground()`；`av_with_alpha()` / `av_accent_color()`（`av_theme.h`）。**不再使用 `av_draw_circle_glow()`**（渐变柔光增加像素与动画，且官方警告 AOD 不保证灰度/渐变）。
- **字体**：只用已烘焙字号：`AV_FACE_DISPLAY_BOLD 64/48/32`、`AV_FACE_DISPLAY 36`（方案 B/C）、`AV_FACE_MONO 16/14/12`；无需新增字形或改 `av_ui_cjk_strings.txt`（待机文案全 ASCII + 既有符号 `· — → ~`，`av_font.c` 已支持）。
- **代码落点（实现阶段参考，本次未改）**：
  - `av_power_view.c/h`：新待机渲染器（FULL/LITE/SLEEP + 像素平移组偏移 + 状态表 + DND glyph），替换现有 `pw_draw_aod` / DIM 黑纱分支；保留 `av_power_draw()` 入口与 `ui->power` 预览兼容；
  - `app_game_runtime.c`：待机状态机（`last_input_tick`、`dim_ticks`、`standby_since`、`clock_anchor_*`、`panel_applied_brightness`、`shift_phase`、`capability_level`）；`render()` 待机出帧门控；待机跳过 `fade_ticks` 与 `av_voice_draw_ui`；AI 键待机门控；进入待机立即停音/停触觉；
  - `av_hw.c/h`：`av_hw_brightness_set()` 复用 + 可选 `av_hw_standby_caps()` / 薄面板命令适配（只在 Phase 2/3 添加，必须经 `port_flush` 串行）；不涉及 NVS / 协议改动；
  - `game.sim.json` 与 `CMakeLists.txt`：若新增 `av_standby.c/h` 需同步加入（两份工程副本：`token_dial/firmware/token_dial` 与 `agent_vane_ws/projects/token_dial`）。

### 3.2 帧与刷新预算（为什么「少提交」是主要杠杆）

TE_SYNC 下每次 present = 整帧 460,800 B，40 MHz 实测约 24.3 ms；无部分刷新。按当前 idle 10 Hz 路径计算：

| 场景 | 帧率 | 帧/天 | 每日 SPI 数据量 | 每日 SPI 占用（按 24.3 ms/帧） |
| --- | --- | --- | --- | --- |
| 现状待机（DIM/AOD/SLEEP 均走 idle 10 Hz） | 600 帧/分钟 | 864,000 | ≈398 GB | ≈5.8 小时（≈24% 占空） |
| 目标待机稳态（1 帧/分钟 + 少量状态帧） | 1,440 + 事件帧 | ≈1,500–2,000 | ≈0.7–0.9 GB | ≈36–49 秒（≈0.04%） |

- 1 帧/分钟对 AMOLED 的耗电主要来自**面板静态发光**而非 SPI；但 SPI/CPU/presenter 从 24% 占空降到 0.04%，同时消除 10 Hz 矢量重绘（v2.3 文档记录主屏矢量重绘约 45 ms/次量级；待机画面元素更少，但每次仍为全屏 clear + AA 环 + 文字）。实测帧耗时与设备电流仍以真机 `av_perf` / 功率计为准。
- 像素平移与分钟边界对齐，不增加帧数；普通 5% 数据抖动被合并到分钟帧；预警级别跃迁立即出 1 帧，最多 5 次/几分钟，不构成负担。
- 唤醒帧最坏延迟 = 下一 tick（≤33ms）+ `port_flush`（通常 ≤24ms，上限 250ms）。

### 3.3 RAM / Flash

- 渲染器栈上结构体 < 200B，无堆分配；不新增页缓存，不占用 PSRAM。
- `host_state_t` 预计新增 < 64B（锚点/相位/计时/能力字段）；`av_font` 零新增（不新增字号/中文字形则字体表 0 增长）。
- Flash：新增待机渲染与状态机代码估计 +2–4 KB（量级估计，构建后以 `iris-build` 的 firmware 大小核对）；如为中文待机标签新增字形才会显著增加字体表，本期避免。
- 不写 NVS：待机临时亮度、空闲计时、像素平移相位、能力探测结果均为运行时状态。

### 3.4 局部刷新与面板命令可行性

- **部分刷新：不可依赖**。TE_SYNC 整帧路径下引擎每次 present 都推 460,800 B；「只画脏区」只省 CPU，不省总线。设计不假设局部刷新；如未来要让 CO5300 做窗口刷新，需要绕过/改造 presenter，属未验证的系统级改动，不进本期范围。
- **0x51 亮度**：已验证，待机调光的主力；必须串行化（flush 250ms → 0x51 → 记录 applied；失败 30 tick 重试）。注意 `update()` 目前只比较 `ui.brightness` 与 `applied_brightness`，需要把「有效面板亮度 = f(power, brightness, night)」纳入比较，且预览切换时也要走该路径。
- **SLEEP 面板熄屏（Phase 2 spike）**：BSP 文档给的是 `0x28 → 0x10`（Display Off + Sleep In），恢复 `0x11` + 延时 + `0x29`；但当前 `esp_lcd_co5300` 驱动的 `esp_lcd_panel_disp_sleep(true)` 在本板（有 reset GPIO）会**额外发 `0x4F DSTBON` 进深待机**，唤醒走复位 + 完整重初始化，presenter/TE/MADCTL 状态都需要重新同步，风险高。因此：
  - Phase 1 的 SLEEP = 纯黑帧缓冲 + 不出帧（+ 可选 0x51 亮度 0；0% 是否等同熄屏、能否无闪烁恢复需小实验确认，失败则保持低亮度黑帧）；
  - Phase 2 若要做真正面板 Sleep In，需薄适配发原始 `0x10/0x11`（不发 `0x4F`）并验证 presenter 在 `0x11` 后能恢复 TE/帧输出与亮度，失败即回退 Phase 1 黑屏方案；日常 SLEEP 不建议用深待机。
- **AOD 面板序列（Phase 3 spike）**：`FE 00 → 51 0x33 → 39`，退出 `FE 00 → 38` 再恢复用户亮度（模块文档值）。未知点必须验证：
  1. 从 `display_lcd` 句柄能否取得 panel IO 发原始命令；所有命令必须与 presenter 串行（先 `port_flush(250)`，停帧期间操作）；
  2. 进入 `0x39` 后是否还能接收 QSPI 帧更新；若不保证，则采用「`0x38` 退出 → 刷 1 帧 → 重新 `0x39` 进入」的分钟节拍（每次多两条命令与一次模式切换，仍远低于 10Hz；但每次切换的闪烁/亮度瞬变需实测）；若连切换都不可靠，AOD 仅作为静态一次成像（不推荐，数据过期无法更新）或直接放弃面板 AOD、保留软件 20% 稀疏面；
  3. `0x39` 下灰阶/抗锯齿弧线/12px 小字可读性（文档明确不保证原渐变/灰度；方案 A 已去掉渐变和柔光；若仍发糊，退方案 B 的 LITE-TXT）；
  4. 唤醒恢复原亮度、连续多次进出可逆、低电/高温重复；
  5. 电流平均值 ≤15 mA（H4）与 8h 烧屏/残影（H5）。
- **能力分级与回退**：

| 等级 | 能力 | 启用条件 | 行为 |
| --- | --- | --- | --- |
| L0（当前可交付） | 0x51 调光 + 纯黑稀疏帧缓冲 + 出帧门控 | 无额外硬件前提（0x51 已验证） | DIM-FULL（面板 30%/夜 20%）、AOD-LITE 软件档（面板 20%/夜 15%）、SLEEP 黑屏不出帧；`aod_enabled=OFF` 时自动待机不进 AOD 面（DIM→SLEEP） |
| L1（Phase 2） | SLEEP 面板 Sleep In（0x28+0x10，非深待机） | spike 通过：presenter 恢复、无花屏、亮度恢复、多次循环稳定 | SLEEP 真正关显示；失败保持 L0 |
| L2（Phase 3） | CO5300 模块 AOD（0x39） | H3 可逆/可读/亮度恢复 + H4 ≤15 mA + H5 8h 无烧屏 + 帧更新语义确认 | AOD-LITE 使用面板 AOD 序列；任一项失败永久停留 L0/L1，不引用 `0x39` |
| 数据回退 | — | 不满足 LIVE/宽限 STALE | 自动待机回退 SLEEP；手动预览显示显式占位状态 |

- 用户偏好 `aod_enabled` 只在 L0/L1/L2 任一可用时才有意义；在 L2 未通过前，本地 DISPLAY 行应诚实标注「息屏显示 = 软件待机（面板 AOD 未接入）」或禁用并给出原因，而不是让用户以为已开启硬件 AOD。

### 3.5 烧屏与 AMOLED 风险

- **风险**：480×480 AMOLED 长期静态高亮内容会产生亮度衰减/残影；待机画面虽暗但仍长时间静止。目前没有任何 8h 烧屏实测数据。
- **缓解**：纯黑背景（≥92% 像素不发光）；仅细线（4–6px 环）与小字号文字，无大面积 bone/白块、无渐变、无 glow；面板亮度 ≤20–30%；AOD ≤1 帧/分钟；每 10 分钟整组 +2px 四相位跳移（覆盖所有静态位置）；夜间再降亮度；SLEEP 纯黑；`reduce_motion` 不影响平移。
- **残余风险**：2px 平移对细字（12px）只能分散边缘像素，不能完全消除同一像素长期点亮（10 分钟周期内每个位置停留 ~2.5 分钟，40 分钟循环）；相对主屏大字/环已大幅降低。若 L2 通过后仍观察到残影，可优先减少 AOD-LITE 的静态文字（只留 5H + 时钟 + %，去掉 provider 文本）或扩大到 3px/4 相位，但需重新做 H5。任何亮度/电流数字只作为 H4 实测记录，不作为续航承诺。

### 3.6 分阶段实施路线

| 阶段 | 内容 | 可交付物 / 是否依赖硬件 AOD |
| --- | --- | --- |
| Phase 0 · 设计冻结与 Host 原型 | 在 `av_power_view.c` 实现待机家族（可先仅预览驱动，无自动 idle）：FULL/LITE/SLEEP、状态表、像素平移、时钟外推纯 C 模型与单测；Host 产出 480×480 截图矩阵 | host sim PNG + 纯 C 测试；零硬件风险 |
| Phase 1 · 软件待机（可先于 AOD 确认上线） | 自动 idle 状态机（如 idle 60s→DIM；再 240s→AOD 软件档（仅 `aod_enabled` 且数据有效）；否则 SLEEP；面朝下 0.8s→SLEEP）；真实 0x51 亮度（DIM 30/夜 20、软件 AOD 20/夜 15、SLEEP 黑屏不出帧，唤醒恢复用户亮度）；`render()` 出帧门控；去掉 AOD 呼吸 halo 与待机 fade/voice overlay；修 AI 键待机唤醒消费与进入待机立即停音/停触觉；统一 quiet-hours 时钟函数；修正 DEMO/STALE 待机表现；DISPLAY/WebUI 诚实文案 | 真机可验收的「待机画面 v1」：全部基于已验证 0x51 + 帧门控，不宣称面板 AOD |
| Phase 2 · SLEEP 面板熄屏 spike | 原始 `0x28/0x10`（避开驱动 `0x4F` 路径）与恢复；presenter/TE 恢复；电流测量 | L1 能力开关，通过才启用 |
| Phase 3 · CO5300 AOD spike | `FE00→51 0x33→39` / `FE00→38` 薄适配；H3/H4/H5；帧更新语义；灰阶可读性；失败则方案 B-LITE-TXT 或维持 L0 | L2 能力开关；通过后才把 `aod_enabled` 标为真实面板 AOD |
| Phase 4 · 后续 | 只读 Vibe `timeout` 集成自动休眠阈值；BQ27220 真实电量/充电/低电抑制 AOD；AI 键物理按压与触摸低功耗唤醒评估；8h 烧屏复测 | 每项单独能力门控与真机证据 |

### 3.7 现状缺口清单（实现 Phase 1 必须一并修复）

1. **AI 键待机语义**：`app_game_runtime.c` 的 `update()` 处理 `AV_VOICE_EVT_TAP` 时未检查 `ui.power != ACTIVE`；`av_voice.c` 长按直接 `voice_start_recording_locked()`；需在待机态拦截并消费按键消费，禁止录音/导航，唤醒后保持释放再按才生效。
2. **自动 idle 状态机缺失**：需 `last_input_tick`（只由触摸/AI 有效交互重置，不被 5s 心跳/快照刷新重置），60s→DIM、继续空闲→AOD（仅能力 + `aod_enabled` + 数据有效）或 SLEEP；面朝下优先；SLEEP 中新增数据不唤醒。
3. **待机真实亮度**：将有效面板亮度从「只跟 `ui.brightness`」改为 `f(power, night, ui.brightness)`，临时覆盖不写偏好；0x51 发送必须走 flush 串行路径。
4. **出帧门控**：`render()` 在非 ACTIVE 且无待机事件时不 `BeginDrawing()`；移除 AOD `sinf` 呼吸 halo；待机不画 `av_voice_draw_ui`、不叠 fade。
5. **进入待机立即停止输出**：在状态切换点调用 `av_audio_stop()` / `av_hw_haptic_stop()`（或让 `av_audio_tick` 在非 ACTIVE 时直接停止），不依赖下一次输出门控才顺带停止。
6. **真实性修正**：`pw_classify_view` 不能把 DEMO 当 NORMAL；STALE 需 `~` 与年龄；未知时钟不画占位假时刻；`quiet_hours_active()` 与待机时钟共用同一锚定时间函数（当前它用包内原始 `observed_second_of_day` 且 `sod<0` 不静音，本报告只标注差异，不在设计阶段改行为）。
7. **能力门控与诚实 UI**：`aod_enabled` 只在能力可用时可开启；DISPLAY/WebUI 文案区分「软件待机」与「面板 AOD」。
8. **DIM 行为统一**：待机家族取代「永远画主屏 + 黑纱」；唤醒回到进入前的 `ui.screen`。

---

## 4. 验收标准、测试与证据

### 4.1 功能与真实性验收（Phase 1/2/3 共用，按能力级别裁剪）

1. **状态真实性**：LIVE 时顶部 `● LIVE` + 实心弧 + 时钟；te 停推 >15s 后 ≤1 个待机帧内切 `STALE Nm` + 珠链 + `~NN%`；≤120s 内时钟继续走且转 `dim_bone`；>120s 时钟位置变为中置 `~NN%`（无时钟）；>30min 自动回 SLEEP；legacy 包（`sod=-1`）不出现时钟且不显示 DND glyph；从未收到 LIVE 的 DEMO 自动待机恒为 SLEEP（不出现样例环）；手动预览 DEMO 显示 `DEMO` 标记且无伪时钟。
2. **时间正确性**：23:59→00:00 跨日回绕无跳错；分钟边界在整分后 ≤1 帧（≤1s + 33ms tick）更新；主机重锚跳变以新包为准；所有时间只源于 `observed_second_of_day` + `clock_ticks`，无 RTC/系统墙钟调用（静态扫描确认）。
3. **亮度与恢复**：进入 DIM/AOD/SLEEP 后真机日志出现对应 `av_hw: brightness=.. applied`（DIM 30/夜 20；软件 AOD 20/夜 15；SLEEP 不高于 0/保持黑帧）；唤醒后恢复用户保存亮度（如 70 → `hardware value: 178`）；NVS 用户亮度不被改写；`aod_enabled=OFF` 时 idle 不进 AOD。
4. **唤醒**：触摸（任意点，含圆角边缘）、面朝下后翻回（≥0.3s）、注入 AI 键单击/长按均能唤醒；SLEEP 首次触摸/AI 只唤醒不执行动作；DIM/AOD 首次触摸吞掉不误触；AI 长按从待机唤醒不录音、不开 AGENTS、不打开 Deck；唤醒后无提示音、无触觉、无告警补播（日志无 `av_hw: haptic pulse`、无 `av_audio: tone=`），画面直接显示当前状态，不播放淡入。
5. **刷新与像素平移**：抓取 `av_perf` / 新增 `av_standby` 日志统计 5 分钟窗口，稳态出帧 ≤1 帧/分钟 + 允许的状态帧；像素平移日志/截图确认四相位 `(0,0)→(2,0)→(2,2)→(0,2)`、每 10 分钟一次、内容在安全框内；无触摸时主循环心跳持续且 `raf` 不阻塞；SLEEP 窗口出帧数 = 0。
6. **健壮性**：连续 20 次 wake/sleep 循环无卡死（`video_present` 心跳继续、`crash_count=0`）；亮度命令并发压测（参考 v2.4 120 次亮度切换脚本）不触发 SPI 死锁；待机期间 `push_service` 恢复 LIVE 后，唤醒画面为最新值且不回放旧告警；低电/充电指示在未接入 BQ27220 时永不出现。

### 4.2 视觉验收

- Host 截图矩阵（480×480）逐张检查：无文字重叠/裁切；全部内容（含 +2px 平移）位于 `x∈[64,416] y∈[72,404]` 且不受 R60 圆角裁切；时钟「20:25」等最宽字符串在环内不碰弧（measure 断言）；逻辑对比度：bone/ash 文本对黑 ≥4.5:1，非文本图形 ≥3:1；AOD-LITE 亮像素占比以像素统计为准（目标 <4%）；无渐变/柔光/阴影/大圆角卡片；仅 accent 端帽一处使用主题强调色。
- 50–80cm 3 秒可读性：受试者能在 3 秒内指出「几点」与「5H 剩多少」；不要求读出 WK/30D（次窗口为第二眼信息）。

### 4.3 测试与证据落点

| 类型 | 方法 / 现有工具 | 证据建议 |
| --- | --- | --- |
| 纯 C 模型单测 | 扩展现有 `verify_firmware.py` 的 `model_test.c`（或新增独立测试）：时钟锚点外推、23:59 回绕、`sod=-1`、15s/120s/30min 状态迁移、分钟/平移相位计算、DND 窗口 [22,8)、亮度函数 `f(power,night,brightness)` | `model_test.log` 全 PASS |
| Host 模拟与截图 | `verify_firmware.py` 的 `host_sim`（raylib_lite_host headless + 事件脚本）复放：进入 DIM/AOD/SLEEP、等待分钟翻转、四相位平移、BLE 式注入 AVL1 控制状态；输出 `host_sim_frame.png` 矩阵与帧哈希；逐像素统计亮像素/安全区 | `evidence/firmware/vX.Y/standby/*.png`、`host_sim_standby.log`、像素统计 JSON |
| 静态契约 | `verify_v06_contracts.py --strict --skip-ui-assets`、`verify_ui_assets.py`（确认 `LIVE/DEMO` 字面量契约与 UI 资源规则）、`game_sim.json` 同步检查 | 既有门禁日志 + 新增静态检查（无 RTC/wall-clock API、无 `0x39` 未门控引用） |
| 构建 / 安装 | 官方 `mosaico.py game build --project projects/token_dial --target iris`；`mosaico.py iris system-update --bundle ... --device-id ... --json` | 构建日志 exit 0、firmware 体积变化、boot/crash_count |
| 真机截图 | 官方 `mosaico.py iris screenshot` / 现有 QA 脚本（`qa_v20.py`、`qa_v21.py` 扩展或新增 `qa_v25.py`）：LIVE 待机、STALE（hold 推流 >18s）、恢复 LIVE、DEMO 手动预览、DND 夜间/日间、像素平移两相位、唤醒前后 ACTIVE 截图 | `device/standby_*.png`、对比 JSON、`crash_count=0` |
| 真机日志 | `mosaico.py iris logs --snapshot --grep av_perf\|av_standby\|av_hw\|av_audio\|video_present` | `av_hw: brightness=... applied` 序列、待机帧计数、无 haptic/tone 行、唤醒后亮度恢复、心跳持续 |
| 功耗与烧屏（仅 Phase 2/3 门控） | USB 功率计 + 日志，同条件记录 ACTIVE/DIM/AOD(软件/面板)/SLEEP 10 分钟均值；面板 AOD 连续 8h 静态 + 亮度均匀性/残影照片；记录温度、亮度、固件哈希 | `power_standby_check.json`、`burnin_8h_*.png`；不据此宣称电池续航 |
| 物理输入 | AI 键物理短按/长按（待机唤醒）、触摸四角与中心唤醒、翻面唤醒 各 ≥10 次 | 操作录像/日志 + 人工确认记录（AI 键尚未人工验证） |

### 4.4 非目标与反模式

- **不做**：智能手表式表盘市场/复杂 complication/通知角标/步数环/秒针/闪烁冒号/常驻动画/呼吸光/扫描线/彩色渐变/霓虹 HUD；全屏亮底或白色待机；游戏化/打卡/排行榜暗示。
- **不伪造**：日期/星期（协议没有）；时钟（未知或过期则隐藏，不写 `--:--` 或假时间）；充电/电池（BQ27220 未接入）；DEMO 样例当 LIVE；STALE 数值不带 `~`/年龄；已过 TTL 继续显示看似有效的待机画面。
- **不假设硬件**：不把 `0x39` AOD、`0x28+0x10` 熄屏、`esp_lcd_panel_disp_sleep`（会进深待机）、触摸休眠唤醒、MCU light/deep sleep、部分刷新、TE 下脏区省总线、Vibe `timeout` 读取写成既有能力；不在未验证前让 `aod_enabled` 看起来已生效。
- **不越界**：不改 NVS 布局/AVL1/AVC1 协议；不改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、`submodule/esp-mosaico-utils`、Desk 启动规则；不新增外部图片资源/LVGL/新字体；不写电池续航分钟/小时承诺；不在待机/唤醒时发声或振动；不因 5s 快照刷新唤醒或重绘。
- **不做过度设计**：不并行维护三套完整待机皮肤；不引入局部刷新引擎改造；不做可自定义布局编辑器。

---

## 5. 参考模式对照（落地可行性约束下）

| 参考模式 | 可借鉴原则 | 明确不照搬 | 与本硬件约束的对应 |
| --- | --- | --- | --- |
| 智能手表 AOD（Apple Watch / Wear OS 环境模式） | 时间优先、极简且降亮的内容；环境模式约 1 次/分钟更新（不显示秒）；抬腕/触摸即恢复完整亮度与视图；像素位移防烧屏；低像素点亮（LPO）思路 | 表盘商店/复杂 complication；常亮秒针；心率/活动环等无关信息；依赖专用低功耗协处理器/DDIC LPO 硬件 | 我们的「1 帧/分钟」直接对应 AOD 更新节拍；但本机没有已验证的面板 LPO/0x39，所以用 0x51 调光 + 纯黑稀疏面模拟同一体验；MCU 仍 30Hz 轮询，不承诺手表级续航 |
| 混合表/仪表风打字时钟（Braun / Dieter Rams 式） | 大号数字 + 细线分隔 + 单一强调点；信息分级清楚，远距离读时刻 | 物理段码/LCD 对比度限制决定的粗块面；无意义的品牌复制 | 方案 B 采用同类排版；方案 A 把它收进罗盘环内，保留产品符号 |
| 航空「Dark Cockpit」/ 待机仪表 | 正常状态不主动发光、不制造存在感；只有异常/降级（STALE/OVER）用形状+颜色表达；不闪屏、不催促 | 航空告警优先级与常亮主飞行显示器的高密度信息 | 待机稳态零动画；WARN/CRIT/OVER 只做静态形状/颜色（满环、双刻线）最多 1 帧更新；不自动点亮全屏 |
| 手机/阅读器 AMOLED 常显与烧屏保护 | 纯黑底、少量亮像素、固定位置整组周期性平移（常见 1px/分钟或数分钟级）、低亮度夜间策略 | 依赖系统 Doze/传感器 hub 的极低功耗待机；高亮度白字时钟 | 2px/10min 四相位整组平移与 ≤20% 亮度；仅用已验证 0x51；8h 烧屏仍需 H5 实测后再定最终参数 |
| 反例：游戏 HUD / 赛博朋克待机皮肤 | — | 多环堆叠、扫描线、霓虹渐变、常驻 glitch/脉冲、大片高饱和色 | 方案 C 因此不推荐为默认；待机中 accent 只保留端帽一个点，状态色只在异常时出现 |

---

## 附：待机状态 → 画面速查

| 条件 | FULL（DIM） | LITE（AOD） | SLEEP |
| --- | --- | --- | --- |
| LIVE、时钟有效、CRUISE | 环 + 端帽 + 时钟 + 68% + WK/30D + RESET + `● LIVE` | 环 + 时钟 + 68% + `● LIVE`（+DND） | — |
| LIVE、时钟有效、WARN80/CRIT95/OVER | 环/数值转 caution/critical/over；OVER 满环；不自动唤醒 | 同色简化 | — |
| LIVE、`sod=-1` | 无时钟，中置 48px `68%`；无 DND glyph | 无时钟，中置 48px `68%` | — |
| STALE ≤120s | 珠链 `ash` + `~68%` + 灰时钟 + `STALE Nm` | 同左（无 WK/30D/RESET） | — |
| STALE 120s–30min | 珠链 + 中置 `~68%` + `STALE Nm`（无时钟） | 同左 | — |
| STALE >30min / 无快照 / UNPAIRED / DEMO | 自动待机：—（回退） | 自动待机：—（回退） | 纯黑 |
| 手动预览 DEMO/UNPAIRED | sync 标记 / 虚线环 + `—`，无 LIVE 样式、无伪时钟 | 同左最小化 | — |
| 面朝下 ≥0.8s / 手动 SLEEP | — | — | 纯黑、0 出帧、全静音、无补播 |
