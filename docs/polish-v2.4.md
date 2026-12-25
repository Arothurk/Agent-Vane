# Token Dial v2.4 · 卡死修复 + 声音 / 勿扰 / 触觉强度实装 + WebUI 设置即时生效（2026-12-25）

设备 `4553502d49524953010030eda0f4609e` · app `2.4.0` · 最终 boot `7828518493355811634` · `crash_count=0`
WebUI `http://127.0.0.1:8791/` · version `2.4`

## 1. 用户反馈的“调几次设置就卡住”

### 1.1 复现与根因

在修复前的 v2.3 固件上，用官方 `GatewayRawRpc`（service `0x2001` method `2` + `webui.pack_avc1(prefs)`）以 20 ms 间隔连续发送 120 次亮度 `60/80` 切换：

- 请求仍返回 ACK，`/api/prefs` 读到新值，但设备屏幕停在旧画面，设备日志最后停在
  `BOARD_DEVICE: Device handle display_lcd found`，主循环不再输出后续日志/心跳；
- 复现证据：`evidence/firmware/v2.3/device/hang_before_fix_logs.txt`、`hang_before_fix_screen.png`、
  `hang_repro_stress_logs.txt`。

**根因**：`update()` 中新增的 `av_hw_brightness_set()` 通过 `esp_lcd_panel_co5300_set_brightness()` 直接向面板发送 CO5300 `0x51` 命令；与此同时，异步 display/presenter worker 可能仍有排队的 SPI 颜色传输。两者并发访问共享面板 IO，在真机上导致主循环卡死（`display_lcd` 句柄获取处成为最后一条日志）。这不是 NVS/偏好问题，而是面板 SPI 并发访问问题。

### 1.2 修复

- `app_game_runtime.c`：亮度变化时，先在主循环 `update()` 中调用
  `raylib_lite_raylib_port_flush(250u)` 排空显示/presenter 的队列；返回 `RAYLIB_LITE_OK` 后才更新
  `applied_brightness` 并调用 `av_hw_brightness_set()`；若超时则设置 `brightness_retry_tick = clock + 30`
  延后重试，不阻塞主循环。初始化阶段仍在首帧前直接应用 NVS 亮度。
- 修复后的 v2.4 真机同样压测 120 次请求：`ok 120 err None elapsed 7.21`，设备日志记录 94 次
  `av_hw: brightness=... applied` 与 94 次 `co5300_spi: set brightness ...`，随后继续输出
  `video_present: frames=900`，在线且 `crash_count=0`。
- 证据：`evidence/firmware/v2.4/device/brightness_stress_console.log`、
  `brightness_stress_logs.txt`；修复后设备仍保持原偏好（亮度 70%）。

## 2. v2.4 实装内容

### 2.1 触觉强度全局缩放

- `app_game_runtime.c` 新增 `haptic_scale_strength()`：`LIGHT`（0）把基础占空比按 **65%** 缩放并设
  **15% 下限**，`STANDARD`（1）为 100%。所有触觉脉冲（tap、设置确认、阶段/电源/来源切换、HAPTICS 预览）
  统一经过 `haptics_pulse()`，因此强度选择对全局生效。
- HAPTICS 页面预览：LIGHT = `80% × 65% = 52% × 80 ms`，STANDARD = `80% × 80 ms`；关闭触觉或静音/
  预览状态时调用 `av_hw_haptic_stop()`。
- 真机日志：`av_hw: haptic pulse strength=52 ms=80 ticks=3`（LIGHT）与
  `strength=80 ms=80 ticks=3`（STANDARD）；关闭时无新脉冲；本地 UI 与远程 RPC 改强度均触发预览。
- 证据：`evidence/firmware/v2.4/device/hw_feedback_check.json`（21/21）、`hw_feedback_logs.txt`；
  `design/polish-v2.4/device_haptics_light.png`。

### 2.2 DND 静音时段门控

- `quiet_hours_active()` 使用当前 LIVE/显示视图的 `observed_second_of_day`（来自 AVL1 包，`-1` 视为
  未知），在 `ui.dnd == true` 且本地时间处于 **22:00–08:00** 时静音；未知时间不静音。
- `output_muted()` 同时覆盖非 `ACTIVE` 电源预览状态（DIM/AOD/SLEEP 等）；所有触觉与提示音输出都经过
  该门控，门控期间还会停止正在进行的提示音。
- 真机测试（`test_dnd_sound.py`，用官方 RPC 注入 23:00/16:00 的 AVL1 时间并在测试后恢复 push 序列）：
  - 23:00 静音：改 LIGHT/开声音无 `av_hw: haptic pulse`、无 `av_audio: tone=`、无 ES8311 启动日志；
  - 23:00 但 DND 关闭：允许触觉脉冲（80%×80 ms）；
  - 16:00 白天：LIGHT 52%×80 ms、STANDARD 80%×80 ms、SOFT 55% 提示音（`Non-silent PCM submitted to
    ES8311`）均正常；release 后 push 立刻恢复 `sent=ok`。
- 证据：`evidence/firmware/v2.4/device/dnd_sound_test.log`（10/10 checks 全 True）、`test_dnd_sound.py`。
- 说明：该功能门控的是本应用生成的触觉/提示音；不等同于系统级音频静音、屏幕断电或通知拦截。`face_dnd`
  仍是 BMI270 翻面检测驱动的既有睡眠路径。

### 2.3 ES8311 合成提示音

- 新增 `av_audio.c` / `av_audio.h`（workspace + `firmware/token_dial` 同步），`CMakeLists.txt` 加入源文件并
  依赖 `examples_audio`，`game.sim.json` 加入 `av_audio.c`。
- 实现：首次播放时懒创建 `platform_esp_audio_service`（`platform_esp_audio_service_create/start/stop/destroy`），
  通过拉取回调 `audio_pull` 输出 **24 kHz / mono / S16**；`RELAY` 为 2304 帧（96 ms，基频 1568 Hz + 二次
  谐波），`SOFT` 为 2688 帧（112 ms，1046.5 Hz）；每次附加 2880 帧（120 ms）静音尾部冲刷 DAC；音量 20–100
  缩放；尾部拉完后停止服务并关闭 ES8311，下次播放复用服务。
- 路径：本地 SOUND 页 `pref_set` 在 `AV_SUB_SOUND` 时调用 `sound_play_feedback()`；远程/WebUI 改声音字段
  时 `av_remote_tick()` 的 `AV_REMOTE_TICK_CONFIG_CHANGED` 也触发；`av_voice.c` 打开录音设备前调用
  `av_audio_stop()`，主循环在录音或待发送片段期间停止/不启动提示音，避免 ES8311 输入输出冲突。
- 真机日志（本地 UI 与远程均验证）：
  - `mosaico_audio: ES8311 playback started: 24 kHz, mono, S16`
  - `mosaico_audio: Non-silent PCM submitted to ES8311`
  - `av_audio: tone=soft vol=35 frames=2688` / `tone=relay vol=40 frames=2304` / `tone=stopped`
- 证据：`hw_feedback_logs.txt`（本地 SOUND 页：ON→SOFT 35、切 RELAY 35、音量 +→RELAY 40、OFF 后调音无
  tone）、`dnd_sound_test.log`（远程 SOFT 55、静音时段抑制）；`design/polish-v2.4/device_sound_relay.png`。

### 2.4 WebUI 2.4：Custom settings 真正改变预览与设备

- `renderPreview()` 现在读取表单草稿 `state.formPrefs`：亮度通过 `--preview-brightness`（CSS `filter:
  brightness(...)`）近似预览、Large type 改变 hero 数字尺寸、EN/中文切换状态胶囊与 RESET 标签、accent 与
  30D 开关/减弱动效即时反映；`bindStepper` 的滑条 `input/change`、分段按钮、开关均调用 `syncFormDerived()`，
  修改后提示 `Unsaved changes — preview updated; press Apply to send.`。
- Apply 发送 AVC1（`0x2001/2`）成功后 350 ms 自动调用 `captureScreenshot()` 刷新真实设备截图；设备 card
  显示 480×480 新画面。浏览器实测：亮度 100%、Large type、CYAN、30D off 立即反映在预览（
  `--preview-brightness: 1.000`、hero `122`、accent `#4DE8FF`、30D lens 禁用）；Reload 恢复设备值
  （0.820、hero 104、SIGNAL、30D enabled）；Apply 后截图更新。
- `index.html` 增加说明与诚实标签：`AOD` = `saved pref · panel AOD not wired`、`Adaptive chime` = `saved
  pref · no mic analysis`、`Large type` = `MAIN focus numerals`，并说明电源/电池仍为 UI 演示。无 CDN、
  无 `innerHTML`/`eval`，CSP 约束保持。
- 版本 `2.4`（`webui.py`、`test_webui.py`、`qa_v21.py` 门禁与默认输出 v2.4），Bridge 单测 **314 tests OK**。
- 截图：`design/polish-v2.4/webui_local_console.png`（已应用状态）、`webui_live_preview.png`（未应用的
  预览变化）。

## 3. 设置项真实状态审计（截至 v2.4）

| 设置 / 页面 | 当前状态 | 说明 / 证据 |
| --- | --- | --- |
| 亮度（DISPLAY） | **已真实驱动 + 并发死锁修复** | CO5300 `0x51`，20–100%；启动应用 NVS；`update()` 先 `raylib_lite_raylib_port_flush(250u)` 再下发，忙则 30 tick 重试；v2.4 压测 120/120 |
| 触觉开关 / 强度（HAPTICS） | **已真实驱动** | LEDC ch1；`haptic=ready (ledc ch=1)`；强度全局缩放 LIGHT 65%（下限 15）、STANDARD 100%；HAPTICS 预览 52%×80 ms / 80%×80 ms；关闭即停 |
| DND / 静音时段（FOCUS） | **已实装运行时门控** | 基于 AVL1 本地时间 `[22:00, 08:00)` 静音触觉/提示音；DND off 放行；未知时间不静音；10/10 checks |
| 面朝下 DND（FOCUS） | 已实装 | BMI270 `value_z` 翻面检测进入睡眠；`face_dnd` 开关有效 |
| Sound 开关 / 音量 / 音色（SOUND） | **已实装** | 本地 SOUND 页与远程/WebUI 改设置触发 ES8311 合成提示音（RELAY 96 ms / SOFT 112 ms + 120 ms 尾音，音量 20–100）；录音前停音 |
| Adaptive chime（SOUND） | **仅保存偏好 / 未实装** | 无环境麦克风采样/上下文分析；WebUI 与文档已标注 |
| 语言（SYSTEM） | 已实装 | 英文/中文标签、状态胶囊与重置标签；WebUI 预览同步 |
| Large type（DISPLAY） | **部分实装** | MAIN 主屏数字/标签变大；DETAIL/HUB/ABOUT 未全面适配；WebUI 预览中 hero 数字变化；标签已改 `MAIN focus numerals` |
| Reduce motion（DISPLAY） | 已实装 | 固件转场/呼吸 lifeless 减弱；WebUI 表单预览切换 `body.reduce-motion` |
| Accent theme（DISPLAY） | 已实装 | 5 档 accent 色贯穿 MAIN/DETAIL/HUB/ABOUT；WebUI 预览同步 |
| 30D window（DISPLAY） | 已实装 | 关闭后 MAIN 第三 lens 禁用、DETAIL 30D 卡/页同步；WebUI 预览禁用 30D lens |
| Default lens（SYSTEM） | 已实装 | 启动/重置恢复所选 lens；应用后持久化 |
| 电池演示（SYSTEM） | 演示占位 | USB/82/12/4% 循环演示，无 BQ27220 读取；标签与文档说明演示 |
| 电源模式 ACTIVE/DIM/AOD/SLEEP（SYSTEM） | **UI 预览状态** | 仅界面预览/节奏效果，不做真实面板断电、熄屏或硬件 AOD；非 ACTIVE 预览时反馈输出静音 |
| AOD 开关（DISPLAY） | **仅保存偏好** | 无 CO5300 AOD/低功耗面板配置；WebUI 与文档标注 `panel AOD not wired` |
| PAIR DEVICE（PAIR） | **静态演示** | `123 456 / WAITING` 固定文案；无真实配对协议/二维码/凭证交换 |
| 语音采集 / 叠层（AI 键） | 采集与叠层已实现并 QA 验证；物理按键未验证 | QA v20 采集 `bytes=42112, chunks=21, nonzero_ratio=0.826, peak_dbfs=-0.0, clipped=56`（强音输入）；发送后叠层自动隐藏；物理 AI 键/真实声学 ASR 仍为边界 |
| BURN / ETA | 设备推导值 | 由历史 LIVE 快照估算，不是官方剩余额度；无可靠 ETA 时显示 `OUT —` |
| Windows 注销/登录自启 | 未实现/未验证 | 文档边界；现有 `host_supervisor` 登录自启脚本不干预系统注销 |

## 4. 构建、安装、版本

- 构建环境：官方 `mosaico.py game build --project projects/token_dial --target iris`（workspace `D:\Mosaico\agent_vane_ws`；
  `IDF_PATH=D:\Mosaico\esp-idf`，`IDF_TOOLS_PATH=D:\Mosaico\esp-idf-tools`，
  `IDF_PYTHON_ENV_PATH=...\idf6.2_py3.12_env`，`CC=...\.tools\host-cc\bin\cc.cmd`）。
- 构建日志：`evidence/firmware/v2.4/build/iris-build-v2.4.log`，exit 0，firmware 2.53 MiB，warnings 4（均为
  ESP-IDF/wpa_supplicant 组件包含目录校验的既有 CMake warning，无 C 编译错误）。
- 产物：
  - Bundle `evidence/firmware/v2.4/build/token_dial-system-update.irisfw`：
    **1,564,441 B**，SHA-256 `DD6A08CB1F165A67D7A819AE4881435B3169D7D837CD07AC79D5DDD9EC796A23`
  - 安装目标应用（`target_application`）：**2,651,744 B**，SHA-256
    `CDDF9696476978B8E4F5F781F2CF063014931476B30E9A6C8093EA506F2C4A5C`，version `2.4.0`
  - ELF SHA-256：`93F1264DFECC9ADBE43B04E497F1C29B56813366227A51E687D25EA92DB13346`
- 安装：`mosaico.py iris system-update --bundle ... --device-id 4553502d49524953010030eda0f4609e --json`，
  `ok=true`，operation `f7f86137-5c4e-4dae-b0b1-f6aea486f3fe`，healthy=true，release 2.4.0，
  boot `3230715032445559437 → 4053877956201711313`；`evidence/firmware/v2.4/install-final.json`。
- 版本同步：workspace 与 `firmware/token_dial/` 的 `version.txt` = `2.4.0`，`CMakeLists.txt` project VERSION、
  `sdkconfig.defaults` `CONFIG_APP_PROJECT_VER`、`av_about_view.c`、WebUI `2.4`、`qa_v21.py` 门禁均更新。
- 后续真机重启：硬件测试前官方 restart → boot `16368296913134934044`；`qa_v21.py` 重启持久性测试后
  boot `7828518493355811634`，`crash_count=0`。

## 5. 验证结果

- **`qa_v20.py`**（`evidence/firmware/v2.4/final/qa_v20.json`）：**20/20 PASS**，16:52:37–16:55:18 +08。
  WebUI 2.4 / app 2.4.0；MAIN LIVE 5H 88% / ring 89.7%、WK 15%、30D 46%；PULSE、AGENTS、STALE 保留与
  LIVE 恢复、语音采集（`bytes=42112, chunks=21, nonzero_ratio=0.826, peak_dbfs=-0.0, clipped=56`）、
  发送叠层自动隐藏（`sent_strip_diff_px=19873, hidden_strip_diff_px=0`）全部通过；最终无待发送片段。
- **`qa_v21.py`**（`evidence/firmware/v2.4/final/qa_v21.json`）：**8/8 PASS**，16:55:26–16:56:22 +08；
  官方 `iris restart`：boot `16368296913134934044 → 7828518493355811634`；hold push 后重启显示 NVS
  STALE（caution 88、hero ink 4773、非 DEMO），release 后恢复 LIVE 5H 88%。
- **硬件 + 本地设置反馈**：`verify_hw_feedback.py` / `hw_feedback_check.json` **21/21 PASS**（boot
  `haptic=ready (ledc ch=1)`、`brightness=70 applied`、LIGHT 52%/STANDARD 80%、关闭静默、本地 SOUND 页
  SOFT35 / RELAY35 / RELAY40 / OFF 抑制、DISPLAY + 70→80 (`hardware value: 204`) / − 80→70
  (`hardware value: 178`)、回到 MAIN、恢复原 prefs）。
- **DND + 声音远程测试**：`test_dnd_sound.py` / `dnd_sound_test.log` **10/10 checks True**（quiet packet
  接受、quiet 静默、quiet+DND off 放行、day 包接受、LIGHT 52、STANDARD 80、SOFT 55 PCM、push 恢复）。
- **亮度压力测试**：120/120 ACK（7.21 s），94 次应用/CO5300 命令，无卡死；见 §1.2。
- **静态/构建验证**：
  - `verify_firmware.py`：**9/9 PASS**（model_test 338 checks；host_sim 120 帧；gesture replay
    `tap=4270293c874e` / `swipe_right=dd79fa56cf84` / `swipe_left=acefefe4529d`）；
    `evidence/firmware/v2.4/build/verify/`。
  - `verify_v06_contracts.py --strict --skip-ui-assets`：**22/22 PASS**，`verify_v06_contracts-final.log` +
    `contracts/static-contract.*`。
  - `verify_ui_assets.py`：exit 0，`PASS_WITH_WARNINGS`，**errors=0 warnings=5**，`build/ui_assets/`。
  - Bridge：`cd bridge; python -X utf8 -m unittest discover -s tests` → **314 tests OK**
    （`evidence/firmware/v2.4/bridge-tests-final.log`）。
  - `qa_v20.py --self-test` 24/24；`qa_v21.py --self-test` 10/10。
- **最终真机状态**（`evidence/firmware/v2.4/final/device-status-final.json`）：
  `app_version=2.4.0`，boot `7828518493355811634`，`crash_count=0`，online=true；`/api/service` 运行中；
  `supervisor.hold` 不存在；push log 最新 `sent=ok`；偏好恢复为 accent SIGNAL、brightness 70%、30D ON、
  default 5H、sound off / SOFT / volume 35%、haptics on / STANDARD、lang 中文、dnd on、face_dnd on。

## 6. 证据与预览索引

- 文档：`docs/polish-v2.4.md`（本文）；v2.3 历史：`docs/polish-v2.3.md`
- 证据索引：`evidence/firmware/v2.4/README.md`
- 发布记录：`evidence/release/v2.4-runtime-sound-dnd.json`
- 构建/安装：`evidence/firmware/v2.4/build/iris-build-v2.4.log`、`install-final.json`、`build/token_dial-system-update.irisfw`
- 设备证据：`evidence/firmware/v2.4/device/`（硬件反馈、DND/声音、亮度压力、屏幕截图）
- QA：`evidence/firmware/v2.4/final/`（qa_v20/qa_v21 JSON、控制台日志、设备截图）
- WebUI/设备预览：`design/polish-v2.4/`（`webui_local_console.png`、`webui_live_preview.png`、
  `device_haptics_light.png`、`device_sound_relay.png`、`device_brightness_80.png`）

## 7. 边界与需用户确认

- **体感确认**：真机日志证明 LEDC 占空比/通道、CO5300 `0x51` 亮度命令和 ES8311 PCM 写入路径均执行，但
  LIGHT/STANDARD 的实际振动强弱差、面板视觉明暗变化、提示音音量/音色是否足够清晰仍需用户亲手/亲耳确认；
  PWM 强度是开环百分比，尚未做振感标定。
- **声学/电源边界**：Adaptive chime 没有进行环境麦克风采样与上下文分析；DND 只门控本应用提示音/触觉，
  不屏蔽外部系统声音；AOD 没有配置 CO5300 低功耗 AOD；DIM/AOD/SLEEP 仍是 UI 预览状态，不做真实断电/熄屏；
  BQ27220 电量、真实配对协议、物理 AI 键、真实声学 ASR、Windows 注销/登录自启、官方 BURN/ETA 仍未实装。
- **Large type** 仅 MAIN 主屏适配，其他页面保持固定字号；WebUI 预览的亮度是 CSS 近似（0.40 + 0.60 ×
  brightness/100），不是面板光度计。
- 未改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、`submodule/esp-mosaico-utils/` 或 NVS 布局；主用户
  OpenCode 会话未被提示/中断。
