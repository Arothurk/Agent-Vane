# Token Dial v2.6 · ZERO SWEEP 启动动画 + NIGHT DIAL 待机画面实装

设备 `4553502d49524953010030eda0f4609e` · app `2.6.0` · WebUI `http://127.0.0.1:8791/` version `2.6`

> 基线：v2.5（`30b0734` 动效打磨 + 设置面板中文化；`7c0483d` `/design` 设计可视化页）。本版把两份调研报告（`docs/research-boot-animation.md`、`docs/research-standby-screen.md`）落为固件生产代码，并将设计可视化页的“概念模拟”更新为“已实装（v2.6）”。未改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、`submodule/esp-mosaico-utils/`、NVS 布局/协议或既有滚动/手势契约。

## 1. ZERO SWEEP / 归零扫针（启动唤醒序列）

### 1.1 形态与边界

- **不是 loading screen**：`initialize()` 仍在首帧前同步完成 NVS/prefs/BMI270/显示/audio init 与启动亮度；boot 只是首帧 `render()` 之后的 **post-first-present instrument wake**，绝不遮挡或假装初始化。
- **几何与 MAIN 同源**：复用 `AV_CX=240, AV_CY=230, AV_RING_R=150, AV_RING_W=20, 120°→420° 300° 开口`；轨道四层（base/bevel/inner shade/inner cut）、21 枚 15° 刻度 + 40 枚 7.5° micro、major/mid/minor 线宽/混色与当前 `draw_dial_ring()`/`draw_ticks()` 一致；顶栏左字 `TOKEN DIAL // 01`（Mono 16 tr1 BONE，同 MAIN y 规则）。
- **分镜（30 tick = 1000 ms，30 Hz）**：
  - p=0–9：轨道 300° ease-out cubic 描出（p=0 仅顶栏基帧，p=8/9 满轨）；
  - p=2–12：刻度沿 wipe 角度依次显形，p=12 全亮（与 MAIN 完全一致）；
  - p=5–10 / p=7–12：中心铭牌 `TOKEN DIAL`（Rajdhani Bold 48，宽 >224 px 自动降 40/36；tracking 2 BONE，+6px→0 下落淡入）+ `QUOTA COMPASS`（Mono 13/12 tr2 ASH）+ 1 px hairline；
  - p=6–8：主题色探针在满量程端 420°(60°) 淡入；p=8–26：从 420° 逆时针 ease-in-out 扫回 120° 零位（经过 420→120 全 300°），尾迹 18°（内 6° 更深）贴后方展开，单层 `circle_glow` halo≈28 固定 alpha 56，无呼吸/回弹；
  - p=27–30：探针/铭牌淡出、尾迹 18°→0；p=30 交接 MAIN（boot 帧 0–29 之后同一帧直接绘制真实 MAIN）。
- **无假信息**：boot 像素只依赖 `ui->accent_theme` 与 `ui->reduce_motion`；不读取/显示 LIVE/STALE/DEMO/UNPAIRED、百分比、provider、时间、电量、版本或 loading/自检文案；tick 1 `av_live_service` 加载 NVS 保留快照，p=30 交接时直接进真实 STALE（不再闪 DEMO）、真实 LIVE 或真实 DEMO。
- **`reduce_motion` = STATIC PLATE**：12 tick / 400 ms 静态铭牌（完整轨道 + 刻度 + 铭牌 + 2px × 56px accent 细横线），无 sweep/glow/fade，p=12 硬切 MAIN；正常模式 skip 用 2 tick α72 轻淡入，自然交接用 4 tick α100 ease-out 黑纱（p=30–34，~133 ms）。
- **跳过/取消/吞掉**：
  - 任意触摸按下：1 tick 内结束 boot 进 MAIN，`pointer_swallowed` 吞掉本次按下→释放全程，不写 `app_game_set_pointer`、不产生 MAIN tap/swipe/长按；下次触摸正常。
  - AI 键：`av_voice_set_button_wake_only(true)` 在按下沿直接产出一次 TAP（不触发长按录音/释放二次事件）；boot 吞掉 TAP 并跳过；持续按住 ≥30 tick 不录音，释放后再按才正常进入 AGENTS。录音/上传叠层激活时取消 boot 并交回既有 overlay。
  - 面朝下 SLEEP（IMU 0.8 s 阈值；v2.6 起优先于任意 power 状态）、`ui.power != ACTIVE`、`CONTROL_RESET`/`GAME_ACTION_RESET` 均取消/跳过 boot 且不重播；软 reset 直接 MAIN。
  - boot 全程无 `av_audio_play`/`ES8311`、无 `haptics_pulse`、无亮度 `0x51` 调用、无 NVS 写；remote config 在 boot 窗口内也不触发触觉/提示音预览。
- **设备日志**：`av_boot: start tick=0 mode=normal|reduce_motion`、`av_boot: handoff tick=30 elapsed=30 mode=normal reason=handoff`（或 tick=12 reduce_motion / reason=skip_touch|skip_ai|cancel）。
- **代码**：新增 `av_boot.c/.h`（纯绘制 + 纯数学 helper，无堆/全局可变状态/新依赖）；`app_game_runtime.c` 新增 RAM-only 状态 `boot_active/boot_start_tick/pointer_swallowed/boot_fade_*`；`CMakeLists.txt` + `game.sim.json` 已加入。

## 2. NIGHT DIAL / 夜航罗盘（待机画面）

### 2.1 画面

- 480×480 纯黑 `VOID`；整组内容按 10 分钟四相位做 2 px 确定性平移 `(0,0)→(2,0)→(2,2)→(0,2)`（时钟有效用 `observed_second_of_day` 计算，未知时按固定 tick fallback；`reduce_motion` 照常执行防烧屏）。
- 环：圆心 `(240,236)`、`R=96`、300° 开口；FULL/DIM 线宽 6 px、track alpha 200；LITE/AOD 线宽 5 px、track alpha 140。**无 halo、无呼吸、无秒针、无常驻动画**。
- 顶行：左 `CLAUDE CODE · 5H`（Mono 12 tr1 ASH；provider 取快照、主窗口由 `default_lens` 夹取可用者 5H/WK/30D）；右状态 `● LIVE`（6px SIGNAL 实心点 + BONE）/ `○ STALE[ Nm]`（5px ASH 空心环 + ASH，分钟取 `age_seconds/60`，0 显示 `STALE`）；DND glyph（14×12 喇叭斜线 ASH）仅当 `dnd && 有效时钟 ∈ [22:00,08:00)` 出现在状态左侧 12px。
- 环内：窗口标签（Mono 12 tr2 ASH，cap top 168）；64px Rajdhani Bold 本地时钟 `HH:MM`（cap top 198，LIVE BONE / STALE 宽限期 DIM_BONE）；32px 余量 `68%` / `~68%`（cap top 250）；时钟隐藏时改 48px 居中余量（cap top 212）。
- FULL 环下：`WK 41% · 30D 52%`（Mono 16 tr1，标签 ASH、数值 BONE、STALE 加 `~` 转 DIM_BONE；`show_30d=false` 或无 extra 整段省略 30D）；`RESET 22:40`（Mono 12 tr1 ASH，主窗口 WK 时取 `week_reset_clock`，无效写 `RESET —`）。LITE 省略 WK/30D 与 RESET 两行。
- 状态样式：LIVE 实心弧（余量%×300°）+ 3.5px 端帽（NORMAL/PACE 用 accent 主题色，WARN80 `caution`、CRIT95 `critical`，OVER 满 300° `over` 无端帽；弧/数值随状态色）；STALE/OFFLINE 4px ASH 珠链（10/8 虚线）环、`~` 数值、无端帽；UNPAIRED 为 SYNC 虚线环 + `NO DATA`；DEMO 仅手动预览显示 SYNC 顶边 4px 斜纹条 + `DEMO` 章 + `SAMPLE` + 示例值（不画 LIVE 环/时钟/伪实测），自动待机不会出现 DEMO/UNPAIRED 画面。
- 时钟规则：只源于 AVL1 `observed_second_of_day` + `age_seconds`（`(sod + age) % 86400`，23:59→00:00 回绕正确）；STALE ≤120 s 继续外推且时钟转灰，>120 s 隐藏时钟只保留 `~NN%`；`sod=-1`（legacy 包）不画时钟；不显示日期/星期/电量/充电。

### 2.2 自动待机状态机（Phase 1 · 纯软件待机）

- **空闲来源**：`last_input_tick` 只由触摸按下/AI 事件（以及唤醒）重置；5 s 心跳/快照刷新不重置；指针按住、swipe settle、录音/上传期间重置并暂停进入待机。
- **阈值**：idle 60 s（1800 tick）→ 若数据诚实可用（非 DEMO/UNPAIRED、非 >30 min STALE）进入 DIM（FULL）；否则直接 SLEEP。DIM 且自动待机中再过 240 s（总 300 s/9000 tick）→ `aod_enabled=true` 且数据可用则 LITE（AOD），否则 SLEEP；实时数据在自动 DIM/LITE 中失效（>30 min STALE/DEMO/UNPAIRED）→ SLEEP。手动电源预览不受自动计时影响。
- **面朝下**：`face_dnd=true` 且 z ≤ −0.70 g 连续 ~0.8 s → SLEEP 并锁存（优先级高于任意状态）；翻回正面 z ≥ +0.30 g ~0.3 s 或任意触摸唤醒。`face_dnd=false` 不触发。
- **进入待机瞬切**：`power_transition()` 立即 `av_audio_stop()` + `av_hw_haptic_stop()`，清 fade/swipe settle，打断 boot；唤醒无 fade、无提示音、无触觉、不补播告警；唤醒恢复进入前页面（不重置页面/屏幕状态，软 reset 除外）。
- **输出静音**：非 ACTIVE 全部静音；`quiet_hours_active()` 统一使用与待机时钟相同的 `observed_second_of_day + age_seconds` 外推（`[22:00,08:00)` + `dnd=true`；未知时间不静音）。
- **唤醒与消费**：
  - 自动待机：任意触摸按下唤醒并吞掉本次按下/释放（不产生 tap/swipe/长按，也不误触 SYSTEM 电源行）；手动预览保留既有 SYSTEM 电源行横滑循环/点击唤醒语义（唤醒改为无触觉）。
  - AI 键：待机时 `av_voice_set_button_wake_only(true)` 在按下沿仅唤醒并消费（短按/长按都不进 AGENTS、不录音、不打开 Deck；长按 30+ tick 仍不录音），释放后再按才正常生效；`STATE` 验证唤醒后仍停留原 SUBPAGE/页面。
- **帧提交门控**：`render()` 在非 ACTIVE 时优先于 ACTIVE 10 Hz 节流，比较两级键：
  - 立即键：模式/数据类别/状态级别/时钟分钟/stale 分钟/DND·夜间/像素相位/主窗口/provider/accent/重置字符串等；
  - 数值键：主/周/30D 百分比变化，仅当距上一待机帧 ≥60 s 或随分钟边界一起提交（避免 5 s 心跳刷新导致 12 帧/分）。
  - 稳态 ≤1 帧/分钟（分钟边界）；SLEEP 进入时仅提交 1 帧纯黑，之后 **0 帧**（数据到达、心跳、时钟变化都不再绘制），仅唤醒离开；待机帧不经过 PSRAM 页缓存、不叠 `av_voice_draw_ui`、不叠转场/黑纱。设备日志 `av_standby: enter/wake/frame`（仅实际提交帧时记录）。
- **真实 0x51 亮度（不写 NVS）**：

| 电源态 | 日间 | 夜间（`dnd && 有效时钟 ∈ [22,8)`） |
| --- | --- | --- |
| ACTIVE | `ui.brightness`（20–100） | 同左（不调暗） |
| FULL / DIM | `min(ui.brightness, 30)` | `min(ui.brightness, 20)` |
| LITE / AOD | 20 | 15 |
| SLEEP | 0 | 0 |

  - `update()` 计算有效目标并与 `applied_brightness` 比较；每次下发严格走 **先 `raylib_lite_raylib_port_flush(250u)` 成功 → 记录 applied → `av_hw_brightness_set()`**，flush 失败延后 30 tick 重试；启动 init 仍是首帧前直接应用用户亮度。唤醒/切回 ACTIVE 恢复 `ui.brightness`（NVS 原值不变）。夜间判定用快照自身 `(sod+age)` 与 `dnd`（内置 DEMO 时间不参与；STALE >120 s 按日间不猜夜间）。

### 2.3 代码与模式

- 新增 `av_standby_model.h`（纯整数模型：时钟外推/回绕、120 s 宽限、夜间窗口、亮度表、10 分钟相位、数据可用性、60 s/300 s 自动状态机、STALE 分钟标签），被 `av_power_view.c`、`app_game_runtime.c` 与 Host 模型测试共同引用。
- 重写 `av_power_view.c/.h`：FULL/LITE/SLEEP 渲染、`av_power_frame_keys()` 两级帧键、`av_power_brightness_target()`；仅使用 `av_theme.h` 既有 token 与 `av_accent_color()`，无新 hex/字体/素材/依赖。
- `av_voice.c/.h`：新增 `av_voice_set_button_wake_only()`（按下沿一次 TAP + 屏蔽长按/释放二次事件）。
- `app_game_runtime.c`：boot 状态/分支、待机状态机、统一 `power_transition()`/`runtime_power_wake()`、待机帧门控与独立渲染分支、亮度目标路径、静音/唤醒消费、统一 DND 时钟；`state_json` 增加只读调试字段 `boot/power/screen/standby_auto/brightness`（不改 ABI/协议/NVS/状态哈希）。
- `CMakeLists.txt` + `game.sim.json` 加入 `av_boot.c`；同步到 `firmware/token_dial/`；`version.txt` / `CMakeLists.txt` / `sdkconfig.defaults` / `av_about_view.c` = `2.6.0`，WebUI `CONSOLE_VERSION=2.6`，`qa_v21.py` 版本门禁与检查键 `webui_health_2_6` / `device_app_2_6_online`。

### 2.4 硬件能力边界（保持诚实）

- 本版只依赖已验证的 **CO5300 `0x51` 亮度** + 纯黑稀疏帧缓冲 + 提交门控；**没有**调用 `0x39` AOD、`0x28/0x10` 熄屏、局部刷新或 `esp_lcd_panel_disp_sleep()`（本板会进 `0x4F` 深度待机）。`aod_enabled` 现在控制自动待机的软件 LITE(AOD) 档；*面板级 AOD* 仍未接入/未验证。
- SLEEP 通过 `0x51=0%` + 一帧黑屏 + 零后续提交实现；是否等价熄屏/最低电流需后续功率计与面板态 spike 验证，当前不宣称续航或电流数值。
- 真实物理 AI 按键仍未经手指按压验证（Host harness + RPC 事件注入 + 逻辑路径已测）。
- 面朝下翻面唤醒需要真实 IMU 姿态（Host 注入覆盖）；`_dnd` 夜间时段静默仍按既有功能工作。

## 3. Host / 静态验证（2026-12-26，全部实际运行）

- **`tools/verify_firmware.py`**（快照工程）：**9/9 PASS**；`model_test` **460 checks**（含新增 boot 曲线/时序与 standby 时钟/亮度/自动状态机/相位模型断言）；host_sim 120 帧 exit 0；gesture replay（boot 后第 34 帧起）`tap=e77a29e78d20`、`swipe_right=2f95b89dd6cb`、`swipe_left=1eebcb608198`（互异且异于基线）。
- **`tools/verify_boot_standby.py`**（官方 `mosaico.py game sim`，23 次 headless run）：**20/20 PASS**：boot 基帧仅顶栏、安全区/右上状态角为空、轨道/刻度描出、铭牌淡入淡出、探针 accent 只在中段、p=30 handoff、触摸跳过+释放吞掉+下一次 tap 正常、reset 不重播、手动 AOD/DIM/SLEEP 预览（DEMO 章+sync 斜纹，SLEEP 纯黑）、SLEEP 点击唤醒保留原 SYSTEM 页、面朝下 IMU 0.8 s→SLEEP、触摸唤醒吞 tap、无数据 idle 60 s 边界直接 SLEEP（tick 1828 vs 1829）且触摸重置倒计时。
- **`tools/verify_standby_frames.py` + `tools/standby_harness.c`**（真实 runtime 模块 + Host 渲染器，注入 AVL1/按键/RPC 风格事件）：**15/15 PASS**：LIVE FULL/LITE 日/夜亮度 30/20/20/15、DND glyph 有无、STALE 45 s（外推时钟仍显示）与 130 s（隐藏时钟只留 `~68%`）与 STALE 标签分钟、UNPAIRED 同步虚线环、自动 60 s→DIM(`auto=1`,30%)、自动 300 s→LITE(`aod_enabled=true`,20%) 或 SLEEP(0%)、AI 键 boot skip/待机唤醒只消费且长按 30+ tick 不录音（释放后再按正常进 AGENTS）、帧门控重复帧 0 提交/60 s 数值延后/分钟边界 1 帧/SLEEP 1 黑帧后 0 帧且忽略数据、STATIC PLATE 与 5 档 accent 颜色。
- **`verify_v06_contracts.py --strict --skip-ui-assets`**：**22/22 PASS**（NVS/AVL1/AVC1 布局无变化；runtime 无 LIVE 字面量；game_sim/CMake 清单包含 `av_boot.c`）。
- **`verify_ui_assets.py`**：**PASS_WITH_WARNINGS**，errors=0 warnings=5（与 v2.5 相同既有 warning：av_main_screen CJK 10px、对比度 3 对、hardcoded review；新代码全部使用 token）。
- **Bridge**：**316 tests OK**（`CONSOLE_VERSION=2.6` 与 WebUI health 测试同步；设计页安全测试保持通过）；`qa_v20 --self-test` 24/24、`qa_v21 --self-test` 10/10。
- 证据：`evidence/firmware/v2.6/build/{verify,contracts,ui_assets,host_boot,host_standby}/`、`build/*-final.log`。

## 4. 构建与安装

- 构建：官方 `python mosaico.py game build --project projects/token_dial --target iris`（workspace `D:\Mosaico\agent_vane_ws`；删除生成的 `project/build/sdkconfig` 做过完整 reconfigure，版本/新源生效后增量复构建）；**exit 0**，firmware **2.54 MiB**（最终增量 build warnings=1，既有依赖/组件校验 warning；无 C 编译错误）。
- 产物（`evidence/firmware/v2.6/build/`）：
  - Bundle `token_dial-system-update.irisfw`：**1,572,158 B**，SHA-256 `0D8AFA25818DD6C0243CCAFC4EE0BE47CE894D8E6151224B4CB0378F06F762C7`
  - 目标应用 `token_dial.bin`：**2,663,136 B**，SHA-256 `4DCFD81758709CEBA599C465FD8EB96971E88D85B2B5FFFDBB145F4AAE76C0AA`
  - ELF：**17,021,260 B**，SHA-256 `C6DA36ACE2A52851C91A654AD545DBC219AC57804921E330DE9D8781D0C0587A`
- 安装：官方 `mosaico.py iris system-update --bundle ... --device-id 4553502d49524953010030eda0f4609e`：`iris system-update: succeeded`，validation healthy；安装流程 32.5 s 完成传输/提交/健康校验；设备随后 `app_version=2.6.0`、`boot_id=6619294014440398376`、`crash_count=0`、online=true；QA 重启后最终 boot `14919280185361410216`。安装日志 `evidence/firmware/v2.6/install-v26.json`。
- WebUI/push_service 由常驻 `host_supervisor` 重启子进程重载到 v2.6（health version `2.6`，push service running，最终 `sent=ok`）。

## 5. 真机验证

- **boot/standby 专项**（`evidence/firmware/v2.6/device/verify_boot_standby_device.py` + `boot_standby_device_check.json` + 截图）：**24/24 PASS**：
  - **普通启动（官方 `iris restart`）**：`I (...) av_boot: start tick=0 mode=normal` → 约 1003 ms 后 `av_boot: handoff tick=30 elapsed=30 mode=normal reason=handoff`；start 与 handoff 之间无任何音频（`av_audio: tone=`/`mosaico_audio`/`ES8311`）、无 `av_hw: haptic pulse`、无 `av_hw: brightness=`/`co5300_spi: set brightness`（窗口 0 行），交接后截图 `boot_after_handoff_main.png` 为 MAIN 且 topbar LIVE。
  - **reduce_motion 启动**：`start tick=0 mode=reduce_motion` → `handoff tick=12 elapsed=12 mode=reduce_motion reason=handoff`（日志时间戳 1316→1738 ms ≈422 ms，含启动调度开销；`reduce_motion` 下无 fade）；`boot_reduce_motion_after.png` 为 MAIN。
  - **手动待机预览 LIVE**（注入 AVL1 实时快照，真实 OpenCode 数据 97%）：
    - LITE 日间 20:25：`av_standby: enter mode=lite auto=0` → `brightness=20 applied` → `frame mode=lite`，截图 `standby_live_lite_day.png`（LITE 无 WK/30D/RESET、5px 环、● LIVE + accent 端帽）；
    - LITE 夜间 23:00：`brightness=15 applied`，`standby_live_lite_night.png` 出现 DND 喇叭斜线 glyph（glyph 区像素 97）且 23:00 时钟；
    - FULL 夜间：`enter mode=full auto=0` → `brightness=20 applied` → `frame mode=full`，`standby_live_full_night.png` 有 23:00 + WK/30D/RESET + DND glyph；
    - FULL 日间 20:25：`brightness=30 applied`，`standby_live_full_day.png` 无 DND glyph；
    - SLEEP：`enter mode=sleep auto=0` → `brightness=0 applied` → `frame mode=sleep` 仅 1 帧；截图 `standby_sleep.png` 全黑（ink=0）；随后注入新数据等待 1.6 s，sleep 帧计数仍为 1（零额外提交）。
    - AI 键唤醒：SLEEP 中通过 RPC 注入 TAP（`voice_cmd(4)`）→ `av_standby: wake` → `brightness=100 applied`（恢复用户亮度），截图 `standby_ai_wake_system.png` 回到 SYSTEM 子页（非 AGENTS），唤醒窗口无 haptic pulse / audio tone/ES8311。
    - STALE：推送 LIVE 后保持 push service 挂起、18 s 无新包 → 截图 `standby_stale_full.png` 显示珠链环 + `STALE` + `~97%` + 灰色外推时钟（20:25），LIVE 绿色像素 0、cyan 0。
  - **自动 idle 60 s**：返回 MAIN 并保持无交互 66 s → `I (214721) av_standby: enter mode=full auto=1 tick=6272` → `brightness=30 applied` → `frame mode=full`（之后 stale 分钟标签变化 1 帧）；截图 `standby_auto_dim_stale.png`（ink=9442，超过 60 s 后 STALE 仍诚实显示）。随后触摸 → `av_standby: wake tick=6936` → `brightness=100 applied`，截图 `standby_auto_wake_main.png` 回到 MAIN。
  - 全部结束后 `restored_orig_prefs`（RPC AVC1 回读与原偏好一致：brightness 100 / lang 1 / accent SIGNAL / 30D on / default 5H / sound off SOFT 35 / haptics on STANDARD / dnd true / face_dnd true）且 `device_end_online_crash0`（app 2.6.0、boot `9574722799223026291`、crash 0、online）。
- **既有真机门禁回归**（全部 exit 0，最终设备 `2.6.0` / boot `14919280185361410216` / crash 0 / prefs 原值恢复）：`verify_hw_feedback.py` **21/21 PASS**、`test_dnd_sound.py` **10/10 checks True**、`stress_brightness.py` **120/120 ACK / 6.13 s / restore_ok True / brightness_after 100 / prefs_match True**、`qa_v20.py` **20/20 PASS**（WebUI 2.6 / app 2.6.0）、`qa_v21.py` **8/8 PASS**（官方 restart boot `9574722799223026291 → 14919280185361410216`，NVS STALE→LIVE）。证据见 `evidence/firmware/v2.6/final/{qa_v20.json,qa_v21.json,device-status-final.json}`、`evidence/firmware/v2.6/device/{hw_feedback_check.json,dnd_sound_test.log,brightness_stress_console.log,brightness_stress_logs.txt}`。
- 真机截图联系表：`evidence/firmware/v2.6/device/device_contact.png`、`design/polish-v2.6/device_boot_standby.png`。

## 6. 证据索引

- 文档：`docs/polish-v2.6.md`（本文）；研究：`docs/research-boot-animation.md`、`docs/research-standby-screen.md`；可视化：`docs/design-visualization.md`（v2.6 已实装注记）
- 固件源码快照：`firmware/token_dial/`（含 `av_boot.c/.h`、`av_standby_model.h`、重写 `av_power_view.c/.h`、运行时/语音/构建清单）
- Host/静态证据：`evidence/firmware/v2.6/build/`
- 真机证据：`evidence/firmware/v2.6/device/`（boot/standby 脚本与截图）、`evidence/firmware/v2.6/final/`（qa_v20/qa_v21/hw_feedback/最终状态）
- 设计图：`design/polish-v2.6/`（Host 帧联系表 + 真机截图）
- 发布记录：`evidence/release/v2.6-boot-standby.json`

## 7. 边界与未做项

- 未实装/未验证：CO5300 面板级 AOD（`0x39`）、`0x28/0x10` 熄屏、局部刷新、MCU light/deep sleep、真实电流/8h 烧屏、Vibe `timeout` 集成、真实电量/充电接入、物理 AI 键人工按压、真实 ASR；继续按能力门控，不写进画面/文案。
- 自动待机 300 s→LITE/SLEEP、STALE >30 min 回退、面朝下睡眠由纯模型测试 + Host harness 覆盖（真实 5 分钟等待与翻面动作由用户体感/后续实测补充）；真机自动 idle 60 s 已实测。
- `0x51=0%` 是否等价熄屏需后续功率计验证；本版不宣称功耗/续航。
- 未改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、`submodule/esp-mosaico-utils/`、NVS/协议/主用户 OpenCode 会话。
