# Token Dial · 启动动画（Boot Animation）设计研究报告

> 类型：设计研究 / 方案与可行性，不含生产代码改动
> 基线：public repo `D:\Mosaico\token_dial` `main`（v2.4.0，`59217fd`）+ 固件快照 `firmware/token_dial/components/app_game_runtime/`；构建工作区 `D:\Mosaico\agent_vane_ws\projects\token_dial`
> 日期：2026-12-25
> 约束：不改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、`submodule/esp-mosaico-utils/`、NVS 布局/协议；不引入外部图片/视频/字体/依赖；不改现有产品代码（仅新增本文）

---

## 0. 结论摘要

**推荐概念：A「ZERO SWEEP / 归零扫针」。**

- **一句话**：不另做一张「开机海报」，而是让**主屏那只表盘自己醒来**——同一圆心/半径/开口的 300° 轨道描出，刻度沿角度擦亮，中心出现 Rajdhani 字标，主题色 8px 探针从满量程端（60°）逆时针扫回零位（120°）；探针在 120° 淡出后，表盘以真实状态（LIVE / STALE / DEMO）接手。全程 30 个 30 Hz tick（1000 ms），再用 133 ms 的既有黑纱淡出进入 MAIN。
- **为什么是它**：(1) 与 v1.0「dark instrument / runaway compass」同构，不是外挂 splash；(2) 完全在 `app_game_runtime` 内用现有 `av_draw` / `av_font` / `av_theme` 完成，无新素材；(3) 与 MAIN 共用同一几何常量，交接点没有位置跳变；(4) 启动期间**不显示任何数字、状态、provider 或 “LIVE/DEMO” 字样**，天然避免假数据/假阶段，还顺手遮住当前「首帧 DEMO 一帧后才加载 NVS STALE」的短暂闪变；(5) 可被任意触摸/AI 键跳过，默认静音、无振动，`reduce_motion` 退化为静态铭牌（概念 B）。
- **核心事实约束**：在现有引擎时序里，**模块 `initialize()` 在首帧渲染之前同步完成**，所以启动动画不是 loading screen，不能遮盖 NVS / BMI270 / 显示面板初始化，也不应声称在 “自检” 或 “加载”。它只能是一段发生在 **首帧提交之后** 的「instrument wake / handoff」序列。详见 §1。

---

## 1. 现状审计：从 app 启动到首个可用帧

### 1.1 启动链（代码级 + 真机时间证据）

引擎入口：`main/game_entry.c` 只导出 `raylib_lite_game_module_v1()`；`app_main` 和启动顺序由 Engine 的 `examples_common/native_module_main.c` 提供，实际运行 `app_game_runtime`。

| 阶段 | 位置 / 行为 | 真机/代码证据 | App 能否在此阶段绘制？ |
| --- | --- | --- | --- |
| 0. Bootloader / SDK 启动 | 保留的 base bootloader、ESP-IDF 初始化、Iris native services `boot()`（若启用） | 不由 Token Dial 拥有 | 否 |
| 1. Board 创建 | `raylib_lite_example_board_create()`：`nvs_flash_init()`、`mosaico_hardware_prepare()`、`esp_board_manager_init()`、取 `board_power` / `display_lcd`、触摸 CST9220 probe（失败会 `vTaskDelay(50ms)` 再重试一次，否则继续）、`esp_display_presenter_create()`（480×480 RGB565、34 行条带 ×2、`te_enabled=false`）、初始化 BMI270（`imu_sensor`）、`mosaico_video_open()`、input queue | `board.c:255-393`；v2.4 真机 log 在 1160 ms 之前已无游戏层输出 | 否（display/video 已打开但无应用 UI） |
| 2. `game_app_run` 启动 | `raylib_lite_raylib_port_init_backend()` → `InitWindow()` → `on_start` → `game_start()`：PSRAM 分配 `host_state_t`，调用模块 `initialize()` | `raylib_lite_game_app.c:143-190` | 否 |
| 3. `initialize()`（v2.4 快照 `app_game_runtime.c:2050-2086`） | `app_game_create()`；`av_live_init()`（仅注册 Iris RPC）；`av_remote_init()`；`av_voice_init()`（配置 GPIO7、注册 RPC，**不打开 ES8311**）；`av_audio_init()`（仅复位变量，音频服务惰性创建）；`av_agent_init()`（复位 + 注册 RPC）；`av_hw_init()`（board haptic 初始化因 LEDC fade service 缺失失败 → 回退 `vibration_motor` LEDC ch1，写 0）；`reset_session_state()`；`av_prefs_load()`（读 NVS namespace `token_dial` 的 ≤32 B blob）；`av_hw_brightness_set()`（**首帧前直接下发 CO5300 0x51**）；`apply_default_lens()`；`sync_agent_selected()`；`av_remote_publish()`；第二次 `InitWindow()`；`SetTargetFPS(30)`；`page_cache_alloc()`（3 × 480×480×2 B = 1,382,400 B PSRAM） | v2.4 `evidence/firmware/v2.4/device/hw_feedback_logs.txt`：`I(1160)`/`I(1166)` LEDC fade 错误、`I(1177)` 回退、`I(1192) haptic=ready (ledc ch=1)`、`I(1204) co5300 set brightness`、`I(1209) brightness=70 applied`；v2.3 `cache_logs.txt:1`：`I(1263) swipe_cache=ready bytes=1382400`。即模块 init 落在开机后约 **1.16–1.27 s** 窗口，随后立即首帧提交 | 否（`render()` 尚未被调用） |
| 4. 首帧渲染 | `game_app_run` 在 `on_start` 之后立刻调用一次 `on_render` → 模块 `render()`（此时 `clock_ticks = 0`，`render_dirty = true`，`fade_ticks = 0`） | `raylib_lite_game_app.c:180-190`；`app_game_runtime.c:2307-2444` | 是，但只有这一帧；其后 `flush(3000)` 等首帧真正 present |
| 5. `first_present` | `on_first_present` → `raylib_lite_example_board_start_input()` 才启动 touch / IMU worker；随后进入 Engine runner 循环 | `native_module_main.c:118-127`、`board.c:412-429` | 此时输入任务才开始运行 |
| 6. 主循环 | Engine runner 30 Hz logic + 30 Hz target fps；`update()` 先 `clock_ticks++`，再 `av_live_service(clock_ticks)`（**第一次调用才从 NVS 加载保留的 live 快照，并标记为 STALE**）、`av_remote_tick()`、`av_voice_tick()` 等；`render()` 在无事件时被应用层节流到 10 Hz（`IDLE_RENDER_DIV=3`，`app_game_runtime.c:107`），交互/转场/拖动/语音时 30 Hz | `app_game_runtime.c:2183-2444`；`av_live.c:660-664`；v2.4 stress log `logic=30.0 display=10.0 frame=2400 dropped=0` | 是 |

补充：`av_prefs_load()` 与亮度下发发生在 `initialize()` 内部，因此**首帧之前** `ui.lang / accent_theme / reduce_motion / brightness / show_30d / default_lens` 都已可用；v2.4 的亮度死锁修复要求 `update()` 中亮度变化必须先 `raylib_lite_raylib_port_flush(250u)`，初始化阶段仍允许首帧前直接应用（`polish-v2.4.md §1.2`）。BMI270、触摸、面板初始化均在模块 init 之前完成，**没有可被应用动画遮住的慢初始化阶段**。

### 1.2 审计发现（直接影响启动动画设计）

1. **启动动画不能是 loading screen。** Engine 在 `initialize()` 返回后才调用第一帧 `render()`，而所有 NVS/prefs/显示/IMU 初始化都在 `initialize()` 之前或其中完成。若把动画画在 init 期间需要改 Engine/启动顺序，超出 `app_game_runtime` 范围且会破坏「首帧前应用亮度」等约束；**不做**。正确形态是 **post-first-present 的 wake 序列**：首帧本身就是 boot frame 0，随后约 1 s 的纯 UI 过渡，再进入 MAIN。
2. **当前首帧有一次「DEMO → STALE」的一帧闪变（真实边界）。**
   - 首帧 `render()` 发生在任何 `update()` 之前：`resolve_view()` 调用 `av_live_get_view()` / `av_live_get_last_view()` 时，NVS 保留快照还没加载，所以首帧一定走 `av_game_view(state->game)` 的内置 DEMO 视图，顶栏显示 `● DEMO`。
   - 首个 `update()` 执行 `av_live_service(1)` → `live_nvs_load(1)`，把保留快照以 STALE 载入；第二帧起变成 `◌ STALE`。
   - 如果 boot frame 0 从 `initialize()` 起就接管首帧，并持续超过 1 个 tick，那么**数据交接发生在第 30 tick，NVS 保留快照早已加载完毕（tick 1）**；有保留快照时不会看到 DEMO→STALE 的闪变，无快照时从 boot 直接进入 DEMO，也符合诚实原则。
3. **首帧内容 = 顶栏 + 主表盘（内置 DEMO 数据）。** 在 v2.4 中开机会快速直接进入 MAIN，没有 splash；真机证据显示约 1.2–1.3 s 后模块已到 `swipe_cache=ready`，首帧提交紧随其后。加入 1.0 s 的 boot 会让「首帧可见」时间几乎不变（仅首帧内容由 MAIN 变为 boot frame 0），但「MAIN 可交互」推迟约 1.0–1.13 s；必须用「可跳过 + 时长上限」约束。
4. **主机 LIVE 包是异步的，不受 boot 控制。** `av_live` 的 Iris RPC 可能在开机后任意时刻到达；boot 不等待任何网络/主机状态，也不显示 “waiting for host”。交接时 `resolve_view()` 自动给出当前真实视图（LIVE / STALE / DEMO）。
5. **音频/触觉初始化不等于会发声。** `av_audio_init()` 不做 ES8311 初始化；`av_hw_init()` 只把马达占空比写 0。默认 `sound_on=false`、触觉有偏好门控；boot 不应触发任何 `av_audio_play()` 或 `haptics_pulse()`。当前 AI 键通过 `av_voice.c` 轮询 GPIO7（`voice_button_tick`），触摸/IMU worker 在 `first_present` 后才启动，因此跳过输入在首帧 present 之后可用。
6. **性能基线（真机日志，不是 FPS 宣称）。**
   - 空闲 MAIN：应用把渲染压到 10 Hz（`render()` 按 tick%3 跳帧），`v2.3/v2.4` 正常窗口 `render_perf normal frames≈50/5s avg_us≈11.4–21.9 ms max_us≈49–68 ms`（含周期性整页矢量重绘/预热）；缓存滑动帧约 7.8–8.5 ms；拖动/滑动缓存命中。
   - 矢量全帧的栅格统计：`primitive_pixels≈99.5k–100.4k`、`clear_pixels=230,400`、`primitive_runs≈15.2k–15.6k`（v2.4 stress log）。
   - 整帧 480×480 RGB565 = 460,800 B；`docs/technical-spec.md` 记录 QSPI 4 线 40 MHz 实测整帧约 24.3 ms；构建脚本把 LCD QSPI 提到 50 MHz（`native-app-and-flash.md §4.2`），理论/估算约 18–20 ms 量级。**结论：30 Hz tick=33.3 ms 下，整帧传输就占约 19–24 ms，矢量绘制预算约 9–14 ms/帧**。boot 必须比 MAIN 更轻，且是否稳定 30 Hz 必须用真机 `av_perf`/逐帧计时验证，不能靠 Host 毫秒数外推。
7. **几何常量以 `av_theme.h` 为准，文档已漂移。** 当前代码常量是：
   - `AV_CX=240, AV_CY=230, AV_RING_R=150, AV_RING_W=20`，`AV_RING_START_DEG=120`, `AV_RING_SWEEP_DEG=300`（`av_theme.h:79-88`）；
   - 内净半径 = `R − W/2 = 140`；外缘 = `160`；刻度从 outer=160 向外到约 175（19px 直径 cap 见 `av_main_screen.c:1526-1529`）。
   - `docs/design-spec.md` 与 `av_main_screen.c` 顶部注释仍写 `(240,212) R146 w16`，是旧基线；boot 必须直接复用 `AV_*` 常量与当前 `draw_ticks()` 的刻度规则，不能按设计文档硬编码。顶栏 MAIN 实际为 `x=40, y_top=44, Mono 16, tracking 1, BONE`（`av_main_screen.c:1313-1337` 的 `draw_top_bar`）。

### 1.3 启动窗口：什么可以展示、什么不能声称

| 初始化/事件 | 实际发生时机 | Boot 能否覆盖 | 说明 |
| --- | --- | --- | --- |
| Bootloader / SDK / Iris services | 首帧前（约前 1 s 的主体） | 否 | 不在应用可绘制范围 |
| 面板 / presenter / video open / 触摸 probe / BMI270 | `board_create`，首帧前 | 否 | 应用拿不到第一帧之前的面板控制；不改 board |
| NVS prefs load / 亮度 0x51 / RPC 注册 / haptic init | `initialize()`，首帧前 | 否 | 首帧前已完成；不能把动画当 "prefs loading" |
| NVS 保留 LIVE 快照载入 | 第一个 `update()`（实际 tick 1） | 可自然遮住 | 发生在 boot 持续期间，不会造成数据闪烁 |
| 主机 LIVE 包（Iris RPC） | 异步任意 tick | 不等待、不承诺 | 交接时按真实结果呈现 LIVE/STALE/DEMO |
| 触摸 / IMU worker 启动 | `on_first_present` 后 | 不需要覆盖 | 跳过输入依赖这两个 worker，首帧后即可用 |
| 音频服务（ES8311）/ 提示音 | 首次 `av_audio_play()` 才惰性创建 | 不触发 | Boot 绝不主动启动音频 |

**因此面向用户/评审的措辞应为「wake / hand-off / instrument zeroing」，不能出现 “CALIBRATING / LOADING / CHECKING IMU / SYNCING / 自检通过” 等假阶段。**

### 1.4 Skip / Abort / Failure fallback 规则（适用于全部概念）

| 事件 | Boot 行为 | 输入/后续处理 |
| --- | --- | --- |
| 任意触摸按下（track 0） | 立即结束 boot（下一帧渲染 MAIN；reduce_motion 时瞬切，否则 2 tick/67 ms 轻微淡入） | 吞掉本次按下与释放，不转成 MAIN 的 tap/swipe/长按；无提示音、无振动 |
| AI 键短按 / 任意 `av_voice_tick` TAP 事件 | 立即结束 boot | 吞掉本次 TAP（不进入 AGENTS/不切 Agent）；若为录音开始/停止/取消事件，结束 boot 并让既有 voice overlay 正常接管 |
| 录屏/上传叠层激活（`av_voice_recording() \|\| av_voice_clip_ready()`）或 `render_dirty` 来自语音 | 取消 boot | 语音 UI 优先级高于 boot，不遮挡叠层 |
| `ui.power != AV_POWER_ACTIVE`（面朝下 0.8 s 进入 SLEEP、AOD/DIM/SLEEP 预览、远端电源预览） | 立即取消 boot | 交给 `DrawCurrentScreen()` → `av_power_draw()`；绝不覆盖 SLEEP 全黑/预览 |
| `CONTROL_RESET` / `GAME_ACTION_RESET` / 会话 reset | 跳过 boot，直接 MAIN | 软复位/自动化归一化不应重播开场；仅冷启动（`initialize`）播放一次 |
| `ui.reduce_motion`（NVS 已加载） | 走概念 B 静态铭牌；无 sweep、无 glow、无 fade | 400 ms 静态后硬切；可被触摸/AI 跳过 |
| 计时超限（任何原因未在 30 tick 结束） | 第 34 tick（≈1133 ms）强制硬切 MAIN | defensive clamp；`elapsed = (uint32_t)(clock_ticks - boot_start_tick)` 无符号防回绕 |
| 渲染/主题异常 | accent 非法时 `av_accent_color()` 自动回退 SIGNAL；缺字/测量失败时按字号 ladder 降级 | Boot 无外部依赖，不引入新的失败态；引擎级 render 失败仍走现有错误处理 |
| 主机数据在 boot 中到达或 NVS 快照加载 | 不改变动画节奏、不提前/延后结束 | 交接帧 `resolve_view()` 用最新真实状态渲染；不补播告警、不触发声音/触觉 |

---

## 2. 设计原则（从项目自身视觉系统推导）

1. **连续的仪表，而不是独立的 Logo 页。** 使用与 MAIN 相同的圆心、半径、20 px 环宽、300° 开口和底部 60° 缺口；交接时轨道和刻度原位保留，只有内部读数与状态被“点亮”。
2. **一次受控运动，之后静止。** boot 只有一次轨道描出 + 一次探针归零；没有循环 spinner、没有呼吸/闪烁/扫描线、没有 glitch。符合 `design-spec.md §7`「减少动态时全部信息静态」「不制造焦虑」。
3. **沉默是默认状态。** 开机不响、不振动：sound 默认 OFF，触觉不应把 boot 当告警/确认；项目规则明确「恢复在线/启动不补播」。跳过输入也无声音。
4. **不展示任何未经验证的数据。** Boot 期间不出现百分比、provider、ETA、reset 时间、LIVE/DEMO/STALE、配对码、电量、版本号；避免「假读数」和「首帧跳数」。
5. **Restrained accent。** 主题色只用于探针帽、尾迹与静态铭牌细线；BONE/ASH/TRACK 承载全部结构；状态语义色（caution/critical/over/sync）在 boot 中不承担语义；不新增 hex。
6. **Typography is the instrument label.。** 只用已烘焙字体与字号梯：Rajdhani Bold / SemiBold、JetBrains Mono、Noto Sans SC；boot 文案仅 ASCII 品牌词，不新增 CJK 字形、不触发字体表重建。
7. **几何安全区。** 所有 ink 保持在 `[24,456] × [20,460]` 安全框内（与 ABOUT/AGENTS 的 v0.8/v0.9 约定一致），且围绕内净半径 140 px 的圆内布置中心字标，避免与环、刻度、顶栏碰撞。
8. **可退化、可跳过、可测量。** `reduce_motion` 有完整静态版本；跳过在 1 tick 内生效；时长、帧数、交接点全部由 `clock_ticks`（30 Hz 固定 tick）推导，Host/设备一致、可截图/可回放。

---

## 3. 概念方案

> 所有时间以 30 Hz tick 计：`t(p) = p × 33.33 ms`；`p` 是首帧提交之后的 tick 序号（首帧本身是 p=0）。几何默认使用 `AV_CX/AV_CY/AV_RING_R/AV_RING_W = 240/230/150/20`、`start=120°`、`sweep=300°`。顶栏统一为 `TOKEN DIAL // 01`（Mono 16, tracking 1, BONE, x=40, y_top=44），与 MAIN 相同。

### 3.1 概念 A（推荐）· ZERO SWEEP / 归零扫针

**概念**：表盘上电先“描出自身刻度”，再由主题色探针从满量程端 60° 一次平滑扫回零位 120°，中心只出现品牌铭牌与 `QUOTA COMPASS`；探针归零淡出后，MAIN 以真实状态接手。像实体仪表通电后指针回零，而不是软件 loading。

**画面构成**：
- 轨道：复用 MAIN 的 track 叠加层（暗轨 + 外肩高光 + 内切暗线），`r=150, w=20, 120°→420°`。
- 刻度：复用当前 `draw_ticks()` 规则（15° 刻度，跳过 60°–120° 缺口；0/180/270 major，90 在缺口内；45° 类中点；再加 7.5° 半步 micro ticks），颜色 `TICK_*` 与 MAIN 一致，描出时沿角度方向逐渐显形。
- 探针：与 MAIN 的 8px 信号端帽同构——`r=10.5` 实心圆帽（accent）、`r=3.9` 高光核（accent→BONE 0.42 混合）、`r=1.5` 镜面点（accent→BONE 0.88）、单层低透明度 `circle_glow`（halo≈28，alpha≈52–64，避免洗到中心字标）。尾迹为 18° 宽 20 的 accent 弧（alpha≈70）+ 6° 内尾（alpha≈130），贴着探针后方、沿 60° 来向展开。
- 中心铭牌：`TOKEN DIAL`（`AV_FACE_DISPLAY_BOLD`，48px，按 `av_text_measure` 若宽 >224 px 则逐级降到 40 / 36；tracking 2；BONE；居中于 x=240；字帽中心约 y=216），下方 `QUOTA COMPASS`（`AV_FACE_MONO` 12 或 13px，tracking 2，ASH，行盒中心约 y=250；宽约 120 px）。整块位于内净圆 R140 内（在 y≈199–260 的最窄弦宽仍 >260 px）。可选 1 px hairline（`AV_COL_DIVIDER`，宽 56 px，y≈266）作为仪表铭牌分隔。
- 背景：`AV_COL_VOID` 全屏清黑；不画卡片、不画导航、不画底部 week bar / AI capsule / 右上状态。

**场景分镜（p = 30 Hz tick；时长按 33.3 ms/tick 四舍五入）**

| 阶段 | Tick / 时间 | 帧数 | 画面与几何 | 颜色 / 字体 | 运动曲线 / 细节 |
| --- | --- | --- | --- | --- | --- |
| 0. 基帧 | p=0，0–33 ms | 1 | 纯黑 + 顶栏 `TOKEN DIAL // 01`（x=40, y_top=44）。环、刻度、字标均未出现 | `AV_COL_VOID` 背景；顶栏 Mono 16 / tracking 1 / BONE | 首帧即此画面；无闪白、无 full-screen logo |
| 1. 轨道描出 | p=0–9，0–300 ms | 9 | track 从 120° 顺时针描到 420°：`sweep = 300° × E_out(p/9)`；base/bevel/inner-cut 三层同 MAIN 样式 | `TRACK` 混合 `VOID`（与 MAIN `draw_dial_ring()` 同式 + bevel 层） | 三次 ease-out（`1-(1-t)³`），落点即完整 300°；此刻不显示探针/刻度 |
| 2. 刻度擦亮 | p=2–12，67–400 ms | 11 | 21 枚 15° 刻度 + 40 枚 7.5° micro 刻度沿角度随 wipe 显现；wipe 前沿角度 `120° + 300° × E_out((p-2)/10)`；每枚刻度在 wipe 越过其角度后 2 tick 内 alpha 0→满 | 与 MAIN 完全相同的 `tick_minor` / `tick_major` / 中刻度混色 / micro；major 2.4px 宽，minor 1.6px | ease-out cubic；不逐枚弹跳、无过冲；到 p=12 刻度与 MAIN 一致 |
| 3. 铭牌进入 | p=5–10（主标） / p=7–12（副标），167–400 ms | 6 | 中心 block 淡入：主标 alpha 0→255，同时 y 向下 +6px→0；副标随后淡入（仅 alpha）。无缩放、无旋转、无逐字打字 | 主标 Rajdhani Bold 48（降级 40/36）tr2 BONE；副标 Mono 12/13 tr2 ASH；hairline `DIVIDER` | ease-out cubic；主标 5 tick（167ms），副标 5 tick |
| 4. 探针就位 | p=6–8，200–267 ms | 3 | 探针淡入停在满量程端 60°（420°）；尾迹长度此时为 0 | accent = `av_accent_color(ui->accent_theme)`；核/镜面同 MAIN 帽 | 线性/缓出 alpha 0→255；位置固定，像指针从满刻度挡块旁出现 |
| 5. 归零扫针 | p=8–26，267–867 ms | 18 | 探针从 60°（420°）逆时针沿 300° 回到 120°：`A(p) = 420° − 300° × E_io((p-8)/18)`；尾迹角度 = `min(18°, A(p) − 120°)`，贴在探针朝向 420° 的一侧；尾迹内 6° 更深一层 | accent 帽/尾迹（alpha 70 / 130）；halo alpha 固定约 52–64（不呼吸）；底层轨道/刻度保持 | 三次 ease-in-out（`4t³` / `1-(-2t+2)³/2`）；起步柔、中段稳、末端在 120° 自然减速停住；无弹簧/回弹/过冲 |
| 6. 归零收束 | p=26–30，867–1000 ms | 4 | 探针停在 120°；尾迹长度 18°→0（4 tick）；p=27–30 探针 alpha 255→0、中心铭牌 alpha 255→0（3 tick）；p=30 画面只剩轨道 + 刻度 + 顶栏，已与 MAIN 的“空盘底图”重合 | accent / BONE / ASH 同步淡出到 0；无新元素 | 线性/缓出；无闪烁。若 `ui.power != ACTIVE` 或语音开始则按 §1.4 取消 |
| 7. 交接（Handoff） | p=30（1000 ms）起 | — | boot 状态关闭；同帧起渲染真实 MAIN（`resolve_view()` 已含 tick 1 加载的 NVS STALE / 异步 LIVE / 内置 DEMO）；叠加既有黑色 fade 遮罩：`fade_ticks=4`（alpha 100→0，p=30–34，133 ms）。几何上轨道/刻度/顶栏左标题完全原位，只“点亮”读数与状态 | 真实主题色 + 固定语义色（`● LIVE` / `◌ STALE` / `● DEMO`）；顶栏右侧状态与读数随 fade 显现 | fade 用现有 `fade_ticks` 机制（`FADE_TICKS=6`, `FADE_ALPHA_MAX=150`）；`reduce_motion` 不走该 fade；p=30 起输入可交互 |
| 8. 稳态 | p=34+（1133 ms+） | — | 与现有 MAIN 完全一致：10 Hz 空闲节流，事件脏标记 30 Hz | 保持既有语义 | 无 boot 状态残留，不写 NVS，不污染 page cache |

**总时长**：boot 画面 30 tick = **1000 ms**；视觉完全落定 34 tick = **1133 ms**；可交互从 **1000 ms** 开始。首个可见帧（p=0）在 `initialize()` 后立即提交，实际首帧时间与 v2.4 相同（约 1.2–1.3 s 后）。

**Accent 行为（5 主题）**：
| theme | 色值 | Boot 使用 | 注意 |
| --- | --- | --- | --- |
| 0 SIGNAL（默认） | `#C7FF3A` | 探针/尾迹/核 | 与 MAIN 默认帽一致；不附加绿色 “LIVE 点”，避免误读状态 |
| 1 CYAN | `#4DE8FF` | 同上 | 与 `sync` 同色；boot 不出现配对/同步文案与点，交接后由 MAIN 解释语义 |
| 2 AMBER | `#FFC400` | 同上 | 与 `caution` 同色；boot 不画 warning hatch/三角/告警 |
| 3 VIOLET | `#B08CFF` | 同上 | 较暗；保持 10.5px 实心帽 + 高光核，低亮度下仍可辨 |
| 4 CORAL | `#FF6E64` | 同上 | 较暗；同上 |

- 所有主题下 `BONE / ASH / TRACK` 不变；5 个 accent 对 `void` 的 WCAG 相对亮度估算约 7.7:1–17.8:1（非文本图形门槛 3:1 以上；以 `tools/verify_ui_assets.py` 复核为准）。不新增颜色常量，全部取自 `av_theme.h` / `av_accent_color()`。
- **没有 light theme**：v2.4 全应用固定深色（`AV_COL_VOID` 基色），5 accent 不是亮/暗模式切换；若未来加入浅色主题，boot 应改为取主题 surface token 而非新增硬编码 hex（列未来项，不在 v2.4 实现）。

**文案表（仅 ASCII，均已在烘焙表内）**：
| 位置 | 文案 | 字体 / 字号 | 颜色 |
| --- | --- | --- | --- |
| 顶栏左 | `TOKEN DIAL // 01` | Mono 16, tr1 | BONE |
| 中心主标 | `TOKEN DIAL` | DISPLAY_BOLD 48（降级 40/36）, tr2 | BONE |
| 中心副标 | `QUOTA COMPASS` | Mono 12/13, tr2 | ASH |
| （不出现） | 百分比、provider、LIVE/DEMO/STALE、时间、版本、中文状态、任何 “loading/calibrating” | — | — |

**DEMO / STALE / LIVE / UNPAIRED 交接矩阵**：
| 交接时实际状态 | Boot 期间 | 交接后 MAIN | 说明 |
| --- | --- | --- | --- |
| 主机有新鲜 LIVE 包（boot 期间或交接前到达） | 仍只画表盘/铭牌，不显示 LIVE | 顶栏 `● LIVE`（SIGNAL 点），真实余量/ETA/环 | 不因 LIVE 到达而中途打断动画；交接帧直接反映最新值 |
| NVS 有保留快照、主机当前未推包 | tick 1 `av_live_service` 已加载为 STALE；boot 无感 | `◌ STALE`、`~xx%`、虚线环、`OUT —` | 遮住现有首帧 DEMO 闪现；不补告警、不发声 |
| 首次安装 / 无快照 / 主机离线 | 不显示任何数据 | 现有内置 DEMO 视图（`● DEMO`、sync 点、样例值） | 交接后立刻明确标 DEMO；boot 不冒充配对/在线 |
| UNPAIRED / MISSING / EXPIRED 等模型状态 | 不显示配对码/状态 | 由现有 MAIN 状态机渲染（虚线环/`—`/等待等） | Boot 不引用 feature-settings-v2 中未实装的 LANGUAGE/PAIR DEVICE 流程（见 §4.4） |

**Reduce motion**：采用概念 B（静态铭牌）替代 A；见 3.2。

**音效 / 触觉**：全程无声（不调用 `av_audio_play`、不拉起 ES8311）；无触觉（不调用 `haptics_pulse`，包括自动完成与触摸跳过）。用户若在跳过时主动点击，也不给触发反馈，避免“开机被震一下”的侵扰。

---

### 3.2 概念 B · STATIC PLATE / 铭牌（极简，兼作 `reduce_motion` 版本）

**概念**：不做任何运动，只呈现一块“仪表铭牌”。它是 A 的无动态退化，也是设备性能/功耗异常时的最低成本 fallback。

**分镜**：
| 阶段 | Tick / 时间 | 画面 | 细节 |
| --- | --- | --- | --- |
| 0. 基帧（p=0） | 0 ms | 纯黑 + 顶栏 `TOKEN DIAL // 01` + 完整 track（300° 静态）+ 刻度（与 MAIN 同）+ 中心 `TOKEN DIAL` / `QUOTA COMPASS` + 2px × 56px accent 细横线（x=212..268，y≈268，R2） | 全部静态，不画探针、不画 glow；无 alpha 渐入（如用 reduce_motion，p=0 即完整铭牌） |
| 1. 保持 | p=0–12（0–400 ms） | 画面完全不变 | 无呼吸、无闪烁；可被任意触摸/AI 跳过 |
| 2. 硬切 | p=12（400 ms） | 直接切到真实 MAIN（无 fade、无 overlay） | 若用于普通模式（非 reduce_motion），可在 p=0–4 做 133 ms 整体淡入、p=16–20 做 133 ms fade 到 MAIN，总约 667 ms；`reduce_motion` 用 400 ms 硬切 |

**时长**：`reduce_motion` 12 tick = 400 ms 硬切；普通模式可 20 tick ≈ 667 ms。
**评价**：最低渲染成本（仅一帧静态，之后可 10 Hz 保持）；最安静；但缺少“仪表上电”的仪式感与 A 的记忆点。适合做 reduce_motion 与实现的第一阶段。

---

### 3.3 概念 C · FULL-SCALE CHECK / 全量自检（不推荐为默认）

**概念**：经典模拟仪表 full-scale deflection：探针先从零位（120°）顺时针扫到满量程（60°），短暂停顿，再回到零位；模拟一次“指针行程检查”。

**分镜（30 Hz）**：
| 阶段 | Tick / 时间 | 画面 |
| --- | --- | --- |
| 0 基帧 + 轨道描出 | p=0–8（0–267 ms） | 纯黑 + 顶栏；track 300° 描出（ease-out cubic） |
| 1 刻度擦亮 + 铭牌 | p=2–11（67–367 ms）；铭牌 p=4–10 | 刻度 wipe；中心字标淡入，+6px→0 |
| 2 探针淡入 | p=6–8（200–267 ms） | accent cap 在 120°（零位）淡入 |
| 3 正向满量程 | p=8–17（267–567 ms，9 tick） | 探针 120°→60° 顺时针，ease-out；尾迹跟随 |
| 4 满量程停顿 | p=17–20（567–667 ms，3 tick） | 停在 60°，尾迹保持 18° |
| 5 反向回零 | p=20–31（667–1033 ms，11 tick） | 60°→120° 逆时针，ease-in-out；尾迹跟随 |
| 6 收束 + 交接 | p=31–36（1033–1200 ms）；fade p=36–40 | 尾迹/探针/铭牌淡出；p=36（1200 ms）手交 MAIN，133 ms fade；总视觉落定 ≈1333 ms |

**不推荐理由**：两次 300° 扫掠带来双倍运动与 +200 ms 时长；“满量程行程检查”语义上容易滑向“假自检/假校准”，与项目“no fake readiness”冲突；动作更像游戏/展示用。仅在**明确要求 showroom/首发展示模式**时才考虑，且不应落成 NVS 设置（NVS 布局冻结）；默认仍用 A。

---

### 3.4 概念对比与推荐

| 维度 | A · ZERO SWEEP（推荐） | B · STATIC PLATE | C · FULL-SCALE CHECK |
| --- | --- | --- | --- |
| Boot 画面时长 | 1000 ms（30 tick）+ 133 ms fade | 400 ms（reduce_motion，硬切）/ 667 ms（普通） | 1200 ms + 133 ms fade |
| 视觉记忆点 | 强：一次归零，像实体仪表 | 弱：静态铭牌 | 很强但偏表演 |
| 与 MAIN 的连续性 | 最高：同几何、末帧=空盘底图 | 高：同几何静态 | 高：同几何 |
| 成本（渲染/传输） | 30 帧；每帧 ink 远小于 MAIN 全矢量帧 | 1 帧静态 + 10 Hz 保持 | 约 36 帧 |
| 假阶段/假自检风险 | 低（归零是装饰而非检查声明） | 无 | 中（“检查行程”暗示自检） |
| `reduce_motion` | 用 B 替代 | 本身就是 | 不适用（仍需取消运动） |
| 风险 | 30 Hz 持续 1 s 的渲染/传输预算需实测 | 过于平淡，辨识度弱 | 过长、过动、易像 loading/游戏 |
| 结论 | **推荐默认** | **作为 reduce_motion 与 fallback / MVP 第一步** | 不默认；仅展示备选 |

**推荐理由**：A 是唯一同时满足「原创、仪表语言、无新素材、无假信息、可跳过、和 MAIN 共享几何」的方案；它把开机从“进入一个界面”变成“表盘完成一次归零后开始读数”，与 Token Dial 的 compass/余量开环身份一致。

---

## 4. 可行性

### 4.1 代码落点（实现阶段；本报告不改）

- **新模块**：`components/app_game_runtime/av_boot.c` + `av_boot.h`，纯绘制 + 常量，无堆分配、无全局可变状态；输入输出只接收 `(const av_ui_state_t *ui, uint32_t tick, bool reduce_motion)` 之类的只读参数（具体签名实现时定）。
- **Runtime 状态**（`host_state_t` 内新增，仅 RAM，不持久化、不进 `av_ui_state_t`、不动 NVS）：
  - `bool boot_active;`
  - `uint32_t boot_start_tick;`
  - `bool boot_swallow_pointer;`（或等价，保证跳过的一次按压/释放不泄漏到 MAIN）
  - 可选 `bool boot_fade_done` 等小标志；总增量 < 32 B。
- **`initialize()`**：在现有流程末尾设置 `boot_active = true; boot_start_tick = state->clock_ticks;`（tick 0）。不新增任何阻塞或日志。因为 Engine 紧接着调用首帧 `render()`，**p=0 天然成为首帧**。
- **`update()`**：`clock_ticks++` 之后计算已播放 tick；boot 激活期间确保 `render_dirty = true`（或让 `render()` 把 `boot_active` 计入 `full_rate`），避免 idle 10 Hz 节流把动画压成 10 Hz；到达 handoff tick 时 `boot_active=false`，非 reduce_motion 时设 `fade_ticks = 4`（复用已有 fade overlay；注意现有 `transition_note()` 会对 reduce_motion 清零 fade）。处理语音/复位/power 预览事件时按 §1.4 取消。`av_live_service()` 保持原位（tick 1 自动载入 NVS STALE）。
- **`input()`**：若 `boot_active`：
  - pointer track 0 按下 → 结束 boot（并设置 `boot_swallow_pointer` 直到释放），不调用 `gesture_begin()`、不写 `app_game_set_pointer()`；释放事件在 swallow 状态中丢弃；
  - 其他输入（IMU）继续交给现有 `imu_handle()`，这样面朝下 SLEEP 预览照常生效，但 `ui.power != ACTIVE` 时 boot 立即让位；
  - `CONTROL_RESET` / `GAME_ACTION_RESET` 分支：清 `boot_active` 并按现有 reset 流程直接 MAIN。
- **`update()` 语音分支**：`av_voice_tick()` 产生事件时，若 `boot_active`：结束 boot；若事件为 TAP 则吞掉（不 `enter_agents` / 不 `av_agent_next`）；若为 RECORD_START/STOP/CANCEL 则让既有 overlay 逻辑继续。若 `av_voice_recording() || av_voice_clip_ready()` 则先结束 boot。
- **`render()`**：保留 BeginDrawing/`raylib_lite_raylib_frame_available()`/EndDrawing 骨架。若 `boot_active && ui.power == AV_POWER_ACTIVE`：`resolve_view()`（或不需要 view，仅为了保持状态更新；boot 绘制本身不依赖 view 数据），调用 `av_boot_draw(&state->ui, elapsed_tick)`；不进入 page cache、不画 voice overlay（已确保无录制）、不更新 `page_cache_*`。到 handoff 后自然走原 `resolve_view()` → `transition_note()` → `DrawCurrentScreen()` 路径；此时 `fade_ticks=4` 会让现有黑纱叠加并逐 tick 递减。  
  - 该分支位于 `render()` 内 `frame_available()` 之后，因此首帧的 `flush`/present 时序完全不变。
- **构建清单**：实现时需把 `av_boot.c` 加入 `components/app_game_runtime/CMakeLists.txt` 的 `SRCS` 以及 `game.sim.json` 的 `sources`；同步 workspace 源与 `firmware/token_dial` 快照。**无新依赖**（只用 `av_draw.h`、`av_font.h`、`av_theme.h`、`av_ui_state.h` 与 `<math.h>`/`<stdint.h>` 等现有）。
- **与 MAIN 几何共享**：轨道层与当前 `draw_ticks()` 是 `av_main_screen.c` 内部 static 实现；实现时有两个选择：(a) 在 `av_boot.c` 内按相同常量/规则复写 21+40 枚刻度与 3 层 track（约 60–80 行，零改动主屏）；(b) 把刻度/轨道几何提取为 runtime 内部共享 helper（需要轻微改 `av_main_screen.c`）。研究建议先用 (a) 控制回归面，并用 Host 像素对比验证与 MAIN 的轨道/刻度一致。**关键：刻度必须与当前 `draw_ticks()` 完全一致（含 7.5° micro ticks、跳过 60°–120° 缺口、major/minor/mid 半径与线宽），不要按旧 design-spec 的「255°/285° 省略」版本实现。**

### 4.2 复用原语与字体

| 需求 | 现有原语 / 资源 | 说明 |
| --- | --- | --- |
| track / 探针尾迹 | `av_draw_ring_arc(cx, cy, radius, width, start_deg, sweep_deg, Color)` | 支持任意 sweep、颜色 alpha；与 MAIN 环同一 SDF 管线，边缘 AA 一致 |
| 探针帽与 halo | `av_draw_circle_glow()`、`av_draw_disc()` | 单一 glow pass（halo≈28）比 MAIN 的双 pass 更省；核/镜面点复用 MAIN 的混合比例 |
| 刻度 | `av_draw_line_aa()` + `polar_point` 数学（自写小函数） | 圆环/刻度都是 2px 级别线段；角度与半径从 `AV_*` 常量推导 |
| 中心字标/副标 | `av_text_measure()`、`av_text_draw_centered()` / `av_text_draw()`、`av_font_line_height()`、`av_font_cap_height()` | 只用已烘焙 ASCII 字形；无需 CJK、无需新表；宽度自适应降级 48→40→36 |
| 主题色 | `av_accent_color(ui->accent_theme)`，`av_theme.h` 的 `AV_COL_BONE/ASH/TRACK/HAIRLINE/DIVIDER/VOID` | 不新增 hex；alpha 用 `av_with_alpha` 或局部 helper |
| 交接 fade | 现有 `fade_ticks` / `FADE_TICKS=6` / `FADE_ALPHA_MAX=150`（`app_game_runtime.c:110-111, 2420-2426`） | 复用已有整屏黑纱，不新增转场机制；`reduce_motion` 时清零 |
| 几何常量 | `AV_CX=240, AV_CY=230, AV_RING_R=150, AV_RING_W=20`, `AV_RING_START_DEG=120`, `AV_RING_SWEEP_DEG=300` | 直接引用常量，避免设计文档旧值 (212/146/16) 漂移 |

已烘焙字号（实现时必须选表内值）：`DISPLAY_BOLD`: 18/20/22/24/26/28/32/36/40/48/64/88/104/112；`MONO`: 12/13/14/16/18/20；`CJK`: 12…36；`DISPLAY`: 18…64。Boot 仅需 `DISPLAY_BOLD 48/40/36` + `MONO 16/12/13/14`。

### 4.3 每帧预算、内存与 Flash

**每帧绘制量估算（概念 A 的峰值帧：探针扫动中）**：
- `ClearBackground(VOID)`：230,400 px。
- 3 层 track（300°、r150、w20）：管线约 785 px × 20 px ≈ 15.7k px/层，叠加约 30–35k blended px（仅描出阶段动态增长）。
- 刻度：21 枚 15° + 40 枚 micro，约 1–2k px。
- 探针 + 尾迹 + halo：帽/核/镜面 ~400 px；glow halo（28²−10.5² 圆环）≈ 2.1k px；18° 尾迹（785×18/300×20）≈ 0.9k px。
- 字标：`TOKEN DIAL` 10 个 48px 字形 + 副标 13 个 12px 字形，约 5–8k px 带 alpha 覆盖。
- 合计渲染像素与笔画数显著小于 MAIN 全矢量帧（实测 `primitive_pixels≈99.5k–100.4k`、`primitive_runs≈15.2k`）。**预计 boot 单帧矢量绘制成本低于当前 MAIN 整页重绘**；但 boot 是 30 Hz **连续**提交，而 MAIN 空闲为 10 Hz，因此主导风险是整帧传输与调度，不是矢量算术。

**帧预算（30 Hz，33.3 ms/tick）**：
- 整帧 RGB565 = 460,800 B；QSPI 4 线 40 MHz 实测约 24.3 ms（`technical-spec.md`），当前构建 50 MHz 估算约 18–20 ms；Engine 用 3 个 PSRAM 帧缓冲 + 异步 presenter 条带提交，可与下一帧绘制重叠。
- 因此每 tick 留给「矢量绘制 + 调度」约 9–14 ms。A 的峰值帧预计接近但不超过 MAIN 整页重绘的 12–22 ms 区间（该值是 10 Hz 全局日志的平均值，含 present 等待，不能直接当作纯绘制时间）。
- **必须实测**：实现时在 Boot 帧上加临时/可保留的 `av_perf` 或 `av_boot` 计时（仅 `ESP_PLATFORM`），记录每帧 `render_us` 与 handoff tick；若真机连续 30 Hz 出现超过 1 tick 的帧/掉帧，优先方案是：减少 glow/halo、缩短扫针 18→14 tick、或将描出/擦亮合并为 15 Hz 步进（每 2 tick 一帧），**而不是**牺牲交接正确性或伪造结果。

**内存 / 存储**：
- RAM：boot 状态 < 32 B（`host_state_t` 内）；无堆分配；无新增全局缓冲；不动 1.38 MB PSRAM page cache。
- Flash：`av_boot.c` 约 150–250 行，const 表极小（几组关键帧/颜色/字号 ladder），代码体积 < ~3 KB；不新增图片、字体、PCM。Audio ES8311 不拉起，无额外 heap。
- NVS：**零新增 key / 零格式变化**；不写 `token_dial` prefs，不改 live/meta/配对/日志；重复开机不累积任何状态。

### 4.4 风险与边界

| 风险 / 边界 | 影响 | 规避 / 验证 |
| --- | --- | --- |
| 启动延迟 +1.0 s | 用户晚 1 s 进入 MAIN；自动化重启测试可能截到 boot 帧 | 30 tick 上限 + 任意触摸/AI 跳过 + reduce_motion 仅 400 ms；`CONTROL/ACTION RESET` 跳过；告知/调整 `qa_v21` 等重启后立即截图的等待逻辑；真机记录 handoff tick |
| 首帧可见时间不能变差 | 若在 `initialize()` 增加等待会拖慢首帧 | 不把 boot 放 init 前/中；只在首帧 `render()` 中画 p=0；用 v2.4 日志时间戳（1160–1263 ms）做前后对比 |
| 面板闪烁 / 亮度跳变 | 黑→亮闪屏或 boot 中调用 0x51 与 presenter 竞争 | 首帧就是近似全黑 + 顶栏；不在 boot 中调用 CO5300 亮度；沿用首帧前已应用 NVS 亮度；交接用 133 ms 黑纱缓出，不突然全亮；无全屏白/高亮块 |
| CO5300 SPI 并发（v2.4 教训） | 若 boot 触发亮度变更会重演死锁 | Boot 完全不调用 `av_hw_brightness_set()`；亮度仍只由 `initialize()` 与 `update()` 的 flush 路径处理 |
| 30 Hz 连续提交预算 | 连续 30 帧可能超过 tick 预算，出现掉帧/卡顿 | 峰值 ink 低于 MAIN；实测 `render_us`/`dropped`；准备降级：减少 halo、合并阶段、15 Hz 关键帧步进、或回到 B；不得以 Host 计时替代真机 |
| `reduce_motion` 漏网 | 无障碍违规 | boot 所有 alpha/sweep/glow/fade 都读取 `ui.reduce_motion`；加载路径为 NVS 首帧前；Host/真机各截 reduce_motion 帧 |
| 面朝下 SLEEP / DIM / AOD 预览被 boot 覆盖 | 用户扣下设备却仍亮着动画 | boot 绘制前必须检查 `ui.power == AV_POWER_ACTIVE`；`imu_handle` 照常运行；SLEEP 在 0.8 s 去抖后立即让位；Host 注入 IMU/真机翻面验证 |
| 语音叠层冲突 | 录音开始/上传中 boot 遮挡 | 任录音/上传状态立即取消 boot；TAP 事件在 boot 中被吞掉不触发 AGENTS；Host 测试按钮注入 |
| 跳过泄漏成 MAIN 手势 | 用户点一下跳过，结果误触打开 DETAIL/滑动 | 按下开始吞掉整个 pressed→release 周期；只在 press 时结束 boot 并设 swallow；自动化用 host replay 与真机 tap 验证 |
| 多次重启 / 自动化 | 每次 `iris restart` 都播放，连续重启拖慢 QA | 无持久化、无 boot 计数；跳过可被脚本用 reset 或触摸触发；QA 等待 handoff 或延迟截图；文档/脚本更新 |
| 无真实 RTC / 时间不可信 | Boot 若显示时间/“早安”会造假 | Boot 不显示时间、日期、reset/ETA；不读 `observed_second_of_day`；交接后由现有 MAIN 处理 WAITING CLOCK / STALE |
| 无硬件 AOD / DIM 仅预览 | 若把 boot 当 AOD/低功耗入口会误导 | Boot 只发生在 ACTIVE；不碰面板电源/AOD 命令；不宣称省电/续航；不修改 AOD 开关语义 |
| feature-settings-v2 中未实装的首启流程 | 按文档做 LANGUAGE→PAIR DEVICE→成功会做不出来 | v2.4 现状：无首启语言 gate、无真实 6 位配对协议/凭证交换、PAIR DEVICE 是静态演示、无 BQ27220 真实电量、AOD 仅保存偏好；boot 不依赖/不展示这些状态（`polish-v2.4.md §3`、`feature-settings-v2.md §8`） |
| 文档几何漂移 | 按 design-spec 240/212/146/16 实现会与真机 MAIN 错位 18 px/半径 4 px | 只用 `av_theme.h` 的 `AV_*` 常量；Host 像素对比 boot 末帧与 MAIN 空盘帧的轨道/刻度 |
| CJK / 新字体 | 若加中文品牌副标需重建 6 MB 字形表，违反“无新素材/保持 flash 适中” | Boot 仅 ASCII；不新增字符串到 `av_ui_cjk_strings.txt`；不重跑字体生成 |
| 构建工作区 WIP 干扰 | 工作区当前存在未提交的 v2.5 motion polish（`av_motion.h` 等），与公开 v2.4 快照不同 | 本报告以公开 v2.4 基线为准；实现时若 v2.5 曲线已落地，可复用 `av_motion_ease_out_cubic_q8` 等整数 helper，但不要把 boot 依赖在未提交/未验证代码上；同步 workspace → snapshot |
| 截图延迟导致无法抓动画中段 | 官方 `screenshot` 往返数秒，抓不到 1 s 动画 | 设备证据用日志证明 handoff tick + 交接后截图；视觉帧用 Host 同渲染器逐 tick 输出；如需真机中段照片，仅用临时 debug hold 构建（不发布） |

---

## 5. 验收标准与证据计划

### 5.1 验收标准（实现阶段）

**A. 时序与交互**
1. 首帧可见时间不退化：加入 boot 后，从冷启动到首帧 present 的相对时间与 v2.4 基线一致（`av_hw`/`swipe_cache`/首帧日志时间戳同量级，不新增 init；目标偏差 ≤ 1 tick）。
2. Boot 总时长：A 为 30 tick（1000 ms）到达 handoff，34 tick（≈1133 ms）视觉完全落定；允许 ±1 tick 误差；`reduce_motion` 为 12 tick（400 ms）硬切。
3. 任意触摸/AI TAP 跳过在一个 tick 内生效并进入 MAIN；不产生 MAIN 的 tap/swipe/长按；跳过无声音无振动。
4. 面朝下 SLEEP（IMU 模拟或真机）、`ui.power!=ACTIVE`、录音/上传、`RESET` 均可中断/跳过 boot，且无残留画面。

**B. 诚实性（硬门槛）**
5. Boot 任一帧的像素结果**不随** LIVE/STALE/DEMO/UNPAIRED 视图变化（相同 tick/相同 accent 下字节一致）；期间无百分比、provider、LIVE/DEMO/STALE、配对码、时间、电量、版本号、任何 “loading/checking/ready” 文案。
6. 交接帧正确反映真实状态：NVS 有保留快照 → 显示 STALE（不出现 DEMO 闪帧）；有新鲜 LIVE → LIVE；无数据 → DEMO；不补播告警、不主动发声/振动。
7. 不从 boot 调用 CO5300 亮度、NVS 写、ES8311/音频、触觉脉冲。

**C. 视觉与无障碍**
8. 几何：p=0..30 的所有 ink 在 `[24,456]×[20,460]`；环中心/半径/线宽/角度/刻度与 `av_theme.h` + 当前 `draw_ticks()` 一致；boot 末帧（去掉铭牌后）与 MAIN 空盘底图的 track/刻度在同 tick 下像素一致。
9. 5 个 accent 均正确取色（`av_accent_color`）：SIGNAL/CYAN/AMBER/VIOLET/CORAL 各有一张 Host 帧 +（可选）真机 20% 与 70%/100% 亮度截图；结构色不随 accent 变；无新 hex。
10. `reduce_motion`：无 sweep/glow/fade，显示静态铭牌并按时交接；静态文字对比度不低于既有 BONE/ASH on VOID 基线。
11. 默认静音：boot 窗口内设备日志无 `av_audio: tone=`、无 `mosaico_audio: ES8311`、无 `av_hw: haptic pulse`；即使 `sound_on=true` 也不响。

**D. 性能与稳定**
12. 真机 boot 窗口逐帧计时（临时/保留 `av_perf` 或 `av_boot` 日志）：无连续超 33 ms 的帧调度导致的掉帧/崩溃；handoff tick 记录准确；`crash_count` 不增加；`errors=0`。
13. `verify_firmware.py`（模型测试 / host_sim / gesture replay）、构建 exit 0、bridge tests、`verify_ui_assets.py`、QA v20/v21 与硬件反馈 21 项等既有门禁不回归；`qa_v21` 重启后校验等待 handoff（不得把 boot 帧当 MAIN 截图）。
14. NVS prefs 32 B blob 在 boot 前后字节不变；未改任何禁止目录。

### 5.2 Host 端证据（同渲染器，逐 tick 可控）

- **逐 tick 静帧**：用 `python mosaico.py game sim --project projects/token_dial --headless --frames N --state-output ...`（或实现阶段加只读测试开关）分别取 N ≈ 1、5、10、17、25、31、34、36，抓 `frame.png`；或用小型 Host 测试 driver 在固定 tick 渲染 `av_boot_draw()` 输出 PNG。拼成 contact sheet（p=0/4/8/12/16/20/24/28/30/31/34）落盘到 `design/` 或 `evidence/` 对应目录。
- **像素断言**：脚本检查每帧 480×480、顶栏 ink、无中心 hero 数字区域墨迹、无状态点；boot 段帧与注入不同 view 状态（LIVE/STALE/DEMO/UNPAIRED 夹具）后**字节相同**；accent=0..4 的探针区域颜色命中 `av_accent_color` 值；boot 最后一帧的 track/刻度与 MAIN 空盘帧按像素 diff ≈ 0（保留 AA 一致）。
- **时序断言（Host tick）**：模拟第 30 tick handoff、第 34 tick fade 结束；模拟触摸下/上事件验证 skip 在一次 press 内发生且不触发 MAIN 手势；模拟 voice TAP / RECORD_START / IMU face-down / RESET 分别验证取消。
- **回归**：`python -m tools/verify_firmware.py`（或项目等效命令）跑 host_sim 120 帧与 gesture replay，确认输出状态哈希仅在预期位置变化；模型/文案/LEDGER/HUB 等既有测试不变。
- **截图延迟说明**：Host 输出是 30 Hz tick 的确定性静帧，不宣称 Host 毫秒等于设备 FPS。

### 5.3 设备端证据（`iris`，真实初始化时序）

- **重启 + 日志时间线**：`mosaico.py iris restart`（或官方重启流程）后取 `iris logs` 快照，解析日志：
  - 现有 `av_hw`（约 1.16–1.27 s 区间）、`swipe_cache=ready` 时间戳与 v2.4 基线对比，证明首帧前 init 未被拖慢；
  - 新增两条防御性日志：`av_boot: start tick=0`（或等效）与 `av_boot: handoff tick=30 mode=normal` / `mode=reduce_motion`；验证 handoff tick 与时长。日志不打印用户数据/偏好。
  - 若保留逐帧计时：`av_perf` 或 `av_boot frame=.. us=..` 记录 boot 30 帧，保存原始 log 与摘要。
- **交接后截图**：重启后等待 ≥ 2 s（或等 handoff 日志），用官方 Gateway `screenshot` 抓 480×480：分别验证 (a) 主机推送正常 → `● LIVE` 真实数据；(b) 主机离线但有 NVS 保留快照 → `◌ STALE`（并与 boot 结合确认未闪 DEMO）；(c) 清空/无快照 → `● DEMO`。截图存 `evidence/firmware/v2.x/boot/`。
- **5 accent / reduce_motion / 亮度**：通过 WebUI/`POST /api/prefs` 或 RPC 设置 accent 0..4、reduce_motion、brightness=20/100，分别重启后截图（验证 NVS 加载在 boot 前生效）；boot 中段如需拍照，仅允许临时 debug 冻结构建（不入发布包），并注明非发布证据。
- **跳过**：官方触摸事件在重启后尽快注入（脚本需在 `on_first_present` 后、handoff 前送达；用日志/时间戳对齐；失败则明确标注时序不可控）；验证日志 `av_boot: skip`、随后截图是 MAIN 且未误入 DETAIL/AGENTS；AI 键用真机或 `av_voice_test_inject_button` 真机测试路径（仅测试构建）。
- **面朝下 / 语音**：真机翻面 0.9 s 验证 boot 立即变 SLEEP 黑屏；Host 注入 voice 事件与设备真机语音按钮验证不遮挡叠层；二者失败则不得通过视觉验收。
- **静音验证**：重启窗口日志无音频/触觉输出行（与 v2.4 硬件反馈测试相同过滤方式）。
- **既有设备门禁**：重跑 `verify_hw_feedback.py`（21/21）、`qa_v20.py`（20/20）、`qa_v21.py`（8/8，必要时更新其重启后等待 handoff 的截图时机）、`verify_firmware.py`（9/9）、构建与安装记录；证据落 `evidence/firmware/v2.x/...` 并在报告中引用。

### 5.4 验证缺口（诚实列出）

- 本次为设计研究，**未构建/未烧录/未修改任何代码**；所有 Host 帧与设备时间均为“实现后必须取得”的证据项，不是已完成结果。
- 真机无法在 1 s 动画中实时截多帧（官方截图链路延迟约数秒）；boot 中段视觉只能由 Host 同渲染器与临时 debug hold 证明，设备端以日志 tick + 交接后截图为主。
- “首帧物理点亮时刻”未单独用光电/高速相机测量；只能引用 ESP-IDF 日志时间戳与 present 统计。
- 30 Hz 下 boot 的帧预算未实测；`avg/max_us` 现有数据来自 10 Hz 空闲窗口（含预热的整页重绘），不等同连续 30 Hz 向量绘制，需实现后实测再给结论。

---

## 6. 非目标 / Anti-patterns（明确不做）

- ❌ 独立全屏 Logo 动画、品牌旋转/缩放、粒子、赛道/扫描线/glitch、游戏化开场、3D 透视、阴影/玻璃拟态、霓虹渐变。
- ❌ 假进度/假状态：进度条、“LOADING…”、“CALIBRATING IMU”、“SYNCING”、“SELF-TEST OK”、“已配对/未配对”、百分比/0%、LIVE 点、伪 ETA、版本号/构建日期在 boot 中出现。
- ❌ 开机提示音/启动震动/关机音；即使 `sound_on=true` 也不在 boot 发声。
- ❌ 新图片/位图/WAV/Lottie/视频/外部字体；新 CJK 字形表重建；新增依赖；新 NVS key 或 “boot 已播放” 标记。
- ❌ 在 boot 中调用 CO5300 亮度/电源/AOD/熄屏命令，或绕开 v2.4 的 flush 约束。
- ❌ 把 boot 当 loading 遮蔽真实 init，或把 `initialize()` 的耗时搬进动画（会拖慢首帧并可能破坏首帧前亮度）。
- ❌ 修改 Engine / BSP / Board / presenter / NVS 布局 / 协议 / 其它项目目录。
- ❌ 不可跳过长动画、超过 34 tick 的兜底、循环/重复播放（同一会话软 reset 不重播）。
- ❌ 用 Host 毫秒数宣称设备 FPS、用旧设计稿 (240,212,R146,W16) 直接硬编码坐标。
- ❌ 在 `reduce_motion` 下保留 sweep/glow/fade。

---

## 7. 相关参考（简短，项目优先）

- **实体仪表 / 航空 PFD 上电归零**：真实指针表通电后回零是行业惯例；只借用“一次受控行程，终止于静止基准位”的节奏，不借用 full-scale self-test 的“检查”宣示（因此不选 C）。归零动作还天然解释了从 boot 到 MAIN 读数弧的交接。
- **极简硬件铭牌（Teenage Engineering / Nothing 类设备的静态开机面）**：作为概念 B 的参照——短、静、只有字标与一条强调线；在 `reduce_motion` 下优先采用。
- **项目自身设计基线**：`design-spec.md §2` 已把参考游戏转译为「纯黑底、巨型数据数字、单一酸绿信号、硬网格、模拟仪表阻尼、无 logo、无扫描线、默认静音」；本方案只用这些原则，不引入任何外部品牌/角色/图标/音效素材。`docs/DECISIONS.md` D8–D12 的 AOD 视觉（小环居中 240,240/R84/w8）与 boot 不是同一场景，不混用。

---

## 8. 依据文件（只读核查）

- 文档：`docs/polish-v2.4.md`、`docs/polish-v2.3.md`、`docs/design-spec.md`、`docs/feature-settings-v2.md`、`docs/DECISIONS.md`、`docs/technical-spec.md`、`docs/feature-settings-v2.md §8`（首启/配对/AOD 未实装边界）
- 公开固件快照（v2.4.0）：
  - `firmware/token_dial/components/app_game_runtime/app_game_runtime.c`（`initialize` 2050–2086、`input` 2105–2181、`update` 2183–2305、`render` 2307–2444、`resolve_view` 1978–1998、`full_rate` 2318–2324、fade 2420–2426）
  - `av_theme.h`（色板、`AV_CX/AV_CY/AV_RING_R/AV_RING_W`、`av_accent_color`）
  - `av_draw.h/.c`、`av_font.h/.c`、`av_main_screen.c`（`draw_top_bar` 1313+、`draw_ticks` 1397+、`draw_dial_ring` 1473+、`MS_ARC_STEPS` 94、`ease_out_cubic` 565）
  - `av_about_view.c`（安全框/字号梯/呼吸基线）、`av_agent_screen.c`、`av_hub_screen.c`、`av_power_view.c`、`av_live.c`（`av_live_service` 660–664、`live_nvs_load` 625–658、`AV_LIVE_STALE_TICKS`）、`av_prefs.c`、`av_hw.c`、`av_audio.c`、`av_voice.c`（GPIO7 轮询与事件）、`av_ui_state.h`
- 构建工作区（v2.4 对应源）：`D:\Mosaico\agent_vane_ws\projects\token_dial\components\app_game_runtime\*`、`game.sim.json`、`CMakeLists.txt`（`av_boot.c` 实现时需同步加入）
- Engine 源码（工具链缓存只读）：`examples/common_components/examples_common/native_module_main.c`、`src/runtime/raylib_lite_game_app.c`、`src/runner/raylib_lite_runner.c`、`examples/boards/esp-mosaico/board.c`
- 真机证据：`evidence/firmware/v2.4/device/hw_feedback_logs.txt`（boot 1160–1209 ms）、`brightness_stress_logs.txt`、`evidence/firmware/v2.3/device/cache_logs.txt`（1263 ms `swipe_cache=ready`）、`perf_timing.txt`、`evidence/firmware/v2.4/README.md`
- 工作区旁注：`D:\Mosaico\agent_vane_ws\projects\token_dial` 当前有未提交的 v2.5 motion polish 改动（`av_motion.h` 等，`av_motion_ease_out_cubic_q8` 等整数曲线）；本报告以公开 repo `main` v2.4.0 与固件快照为准，未依赖未提交改动。
