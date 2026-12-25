# Token Dial v2.3 · 仪表精修 + 渲染计时 + 真实亮度 / 触觉反馈（2026-12-25）

设备 `4553502d49524953010030eda0f4609e` · app `2.3.0` · boot `3470670065237014461` · `crash_count=0`
WebUI `http://127.0.0.1:8791/` · version `2.3`

## 1. 用户反馈与根因（先回答）

### 1.1 为什么“触觉”设置切强度没反应？

**根因有两层，且第一层导致此前真机完全没有任何振动：**

1. **Board 适配层的马达输出 API 用错**：`examples/boards/esp-mosaico/mosaico_hardware.c` 的
   `mosaico_hardware_haptic_set()` 调用 `ledc_set_duty_and_update()`。该 API 需要 LEDC fade
   service；本工程没有安装 fade service，真机启动日志为：
   - `E (1210) ledc: Fade service not installed, call ledc_fade_func_install`
   - `E (1216) ledc: ledc_set_duty_and_update(1655): LEDC fade channel init error, not enough memory or service not installed`
   - 随后 `raylib_lite_example_board_haptic_init()` 返回 `ESP_FAIL`，`av_hw.c` 把触觉标为
     `unavailable`，之后所有脉冲（点击、设置调整、告警等）都被跳过。即：**v2.3 之前真机触觉根本没有输出**，
   不是用户没感觉到，而是马达从未被正确驱动。
2. **设置页强度切换使用固定脉冲**：即使马达可用，旧 `haptic_setting_adjust()` 对
   `HAPTICS` 行的 ON/OFF 和强度切换都发同一个 `30% × 30 ms`，LIGHT 与 STANDARD 手感相同，
   且 30 ms、30% 对马达来说非常弱。

**v2.3 修复：**

- `av_hw.c` 在 board haptic hook 初始化失败时，自动回退到同一个 Board Manager
  `vibration_motor` LEDC 设备（`board_peripherals.yaml`: GPIO8 / LEDC low-speed channel 1 /
  20 kHz / 10-bit），用不带 fade 的 `ledc_set_duty()` + `ledc_update_duty()` 输出。
  最终启动日志：`av_hw: haptic=ready (ledc ch=1)`。
- HAPTICS 子页的强度预览脉冲改为按当前强度区分：
  - `LIGHT` = **50% × 80 ms**（`ticks=3`）
  - `STANDARD` = **80% × 80 ms**（`ticks=3`）
  - 关闭触觉后调整强度不振动；重新打开触觉时按当前强度预览一次。
  - 通用设置确认仍为 `30% × 30 ms`；点击/导航 `haptic_tap` 为 LIGHT 35% / STANDARD 60% × 40 ms；
    阶段/来源/告警档位常量保持原有设计值。
- 真机日志验证（`evidence/firmware/v2.3/device/hw_feedback_logs.txt`）：
  - `haptic pulse strength=60 ms=40 ticks=2`（导航/点击）
  - `haptic pulse strength=50 ms=80 ticks=3`（STANDARD→LIGHT）
  - `haptic pulse strength=80 ms=80 ticks=3`（LIGHT→STANDARD）
  - 关闭触觉：`(no new matching log lines)`；再打开：`strength=50 ms=80`。
- 说明：固定版本 toolchain cache 内 board adapter 本身未改；本工程用应用层回退修复。
  长期上游修复应把 `mosaico_hardware_haptic_set()` 改为 `ledc_set_duty` + `ledc_update_duty`。

### 1.2 为什么“亮度”设置没变化？

**根因**：`ui->brightness` 只做了状态/滑条显示/NVS 持久化/RPC 同步，**从未调用任何面板亮度 API**；
旧固件一直停留在面板 init 的全亮默认（CO5300 `0x51 0xFF`）。BSP 注释里“应用首帧后应用保存亮度”
的约定一直没有在 runtime 实现。

**v2.3 修复：**

- `av_hw.c` 新增 `av_hw_brightness_set()`：通过 Board Manager `display_lcd` 句柄调用
  `esp_lcd_panel_co5300_set_brightness()`（CO5300 `0x51` 命令，0–100% 映射 0–255）。
- 启动加载 NVS 偏好后立即应用；之后 `update()` 检测 `ui.brightness` 变化（本地 ±10 步进、
  远程配置、RESET）并应用。当前设备保存值为 80%，启动后实际下发 80%（硬件值 204）。
- 真机日志验证（`evidence/firmware/v2.3/device/hw_feedback_logs.txt`）：
  - 启动：`co5300_spi: set brightness to 80% (hardware value: 204)`、`av_hw: brightness=80 applied`
  - DISPLAY 亮度 `+`：`set brightness to 90% (hardware value: 229)`、`av_hw: brightness=90 applied`
  - 亮度 `−`：`set brightness to 80% (hardware value: 204)`、`av_hw: brightness=80 applied`
- 设备端测试脚本 `device/verify_hw_feedback.py` 通过官方 ESP-Iris 手势与官方 `mosaico.py iris logs`
  验证上述两条链路；`hw_feedback_check.json` 为 **14/14 PASS**。

## 2. 设置项真实状态审计（截至 v2.3）

用户怀疑“很多功能没有实装”是合理的：目前仍有若干设置只是保存偏好并显示，没有驱动真实硬件。
本表按源码消费者 + 真机日志逐项给出事实；未实装项在 UI 中仍可操作，确实会造成“看起来有但没作用”的观感。

| 设置 / 页面 | 当前真实状态 | 说明 / 证据 |
| --- | --- | --- |
| 亮度（DISPLAY） | **已真实驱动面板** | CO5300 `0x51`；v2.3 修复，日志 `brightness=.. applied` |
| 大字模式（DISPLAY） | 部分实装：**仅 MAIN 主屏缩放** | `av_main_screen.c: out->large = ui->large_type`；DETAIL/HUB/ABOUT 未跟随 |
| 减弱动效（DISPLAY） | 实装 | 转场 fade、滑动缓动、界面呼吸/动画均读取 `ui->reduce_motion` |
| 息屏显示 AOD 开关（DISPLAY） | **仅保存/显示** | `aod_enabled` 没有门控电源预览或硬件 AOD；无 CO5300 AOD 序列 |
| 强调色（DISPLAY） | 实装 | `av_accent_color()` 用于 MAIN 环帽/指示点、DETAIL、HUB、ABOUT、语音叠层 |
| 30D 窗口（DISPLAY） | 实装 | `show_30d=false` 隐藏 MAIN 30D lens、DETAIL 30D 卡/点 |
| 声音开关 / 音量 / 音色 / 自适应提示（SOUND） | **仅保存/显示，未接音频输出** | runtime 无提示音/音频播放实现；ES8311 当前仅用于语音输入采集（`av_voice.c`） |
| 触觉开关 / 强度（HAPTICS） | **已真实驱动马达** | 开关门控全部触觉脉冲；强度影响 tap 与 HAPTICS 预览脉冲；v2.3 修复 LEDC 路径 |
| 免打扰 / 静音时段（FOCUS） | **仅保存/显示** | `dnd` 尚未门控触觉/声音；`22:00-08:00` 行为只读静态文案 |
| 面朝下免打扰（FOCUS） | 实装 | BMI270 `value_z` 去抖 0.8 s 进入 SLEEP、0.3 s 翻回/触摸唤醒；`face_dnd` 开关生效 |
| 语言（SYSTEM） | 实装 | EN / 中文 全屏切换，NVS 持久化 |
| 演示电量（SYSTEM） | 实装（有意演示） | USB/82/12/4% 样例选择器，明确标注“演示电量” |
| 电源模式 ACTIVE / DIM / AOD / SLEEP（SYSTEM） | **UI 预览状态** | 仅软件绘制不同页面（DIM 黑纱覆盖等）；未关面板/未进低功耗/未发 AOD 命令 |
| 默认窗口（SYSTEM） | 实装 | 开机/重置应用 lens 并受 30D 可用性钳制 |
| 关于（SYSTEM） | 实装 | 真实信息/手势指南页面 |
| 配对码 / 状态（PAIR DEVICE） | **静态演示** | `123 456 / WAITING` 固定样例；真实配对码/传输由 ESP-Iris + Host Bridge 流程处理 |

后续可选方向（需产品确认）：给未实装项加只读/“演示”标记以免误导，或按 Wave 0 逐项接入
ES8311 提示音、DND 门控、真实 AOD/熄屏与配对 UI。本轮先修复了用户直接指出的亮度与触觉两项。

## 3. v2.3 视觉精修

- 共享材质 token 集中在 `av_theme.h`：统一卡片上下渐变、选中态、分隔线、控制面与高光；
  MAIN / DETAIL / AGENT DECK / HUB / SUBPAGE / ABOUT 沿用同一套材质语言，保留 v1.0 深色仪表基线。
- 主屏环轨道层次/微刻度/LED 端帽精修；状态胶囊与 AI 胶囊材质统一；DETAIL 仪表条与
  sparkline 更清晰；AGENT 卡、空态准星与 STOP 按钮精修；HUB 键帽/开关/滑条与 ABOUT 细节统一。
- 预览图见 `design/polish-v2.3/`（18 张 480×480 最终屏 + 11 张局部放大图 + `webui_local_console.png`）。
- 静态审计：`verify_ui_assets.py` exit 0，**errors=0**，warnings=5（既有 CJK 10px、3 组
  非文本表面/文字对比提示、21 处硬编码颜色待复核）。

## 4. 性能与设备计时

- **设备端计时日志** `av_perf`：每 5 s 输出 normal 帧窗口摘要；每次拖动结束输出
  `render_perf gesture=drag frames=.. avg_us=.. max_us=.. cached=.. fallback=..`。
  最终 boot 设备日志（`evidence/firmware/v2.3/device/{cache_logs.txt,perf_timing.txt}`）：
  - `swipe_cache=ready bytes=1382400`
  - 两次拖动采样：`frames=4 avg_us=8490 max_us=9016 cached=4 fallback=0`、
    `frames=4 avg_us=7815 max_us=7949 cached=4 fallback=0`
  - normal 5 s 窗口：`avg_us≈11.4–18.1 ms`，`max_us≈49–68 ms`（含偶发预热）
- **优化**：
  - 拖动/松手继续使用 v2.2 的 PSRAM 三页 RGB565 整页缓存与双页逐行 `memcpy` 合成；
  - normal 帧在语义 key 与同秒向量快照均未变化时，直接 blit 当前页缓存；每秒或语义/动画变化时
    才做一次矢量重绘，预热仅在缓存空闲帧执行；
  - `input()` 不再对每个 IMU 采样/控制事件无条件标脏，仅在电源/翻面状态变化时标脏；
  - 绘制层片段填充合并（span fill）：像素一致；`av_draw.c` / `av_font.c` 降低正常帧的
    primitive 写次数；
  - 移除 `av_main_screen_animating()` 对全速渲染预算的干扰，避免 30 Hz 矢量风暴。
- **Host 同渲染器相对测量**（`evidence/firmware/v2.3/build/swipe_cache_host_measure.log`；
  不等同设备绝对 FPS）：
  - normal cold/warm 0.4989 ms；pointer-down 0.015 ms
  - drag 0.015–0.017 ms，`primitive_pixels=0`、`clear_pixels=0`
  - 松手 settle 0.004–0.019 ms（其中一帧 0.515 ms 为 5 秒边界/预热矢量帧）
- 未加硬件帧率仪表；设备绝对 FPS 仍以体感为准。

## 5. WebUI 2.3

- 响应式侧栏优先布局：左侧/顶部节导航（PREVIEW / WINDOWS / AGENTS / REMOTE / SERVICE / SETTINGS / ACTIVITY）；
  预览、截图卡更紧凑；窗口卡片支持横向 scroll-snap。
- 新增/强化 **`DIAL VOICE TARGET`** 卡片与 Agent 行的 `VOICE Sx` 标签，展示当前语音目标
  （本机当前显示已有真实记录：`S1 · Mosaico ASCII小游戏创意方案 · SENT`，未被 QA 改动）。
- 在 OpenCode 侧栏内实际刷新 `http://127.0.0.1:8791/` 验证：页面头部 `V2.3`、`DATA LIVE · 5S`、
  `LIVE DEVICE PREVIEW`、`DEVICE CAPTURE` 点击后显示真实 480×480 截图（14:29:58）、
  `DIAL VOICE TARGET` + `S1 SENT Mosaico ASCII…`；侧栏截图保存至
  `design/polish-v2.3/webui_local_console.png`。
- Bridge 测试：`cd bridge; python -X utf8 -m unittest discover -s tests` → **313 tests OK**。
- 主机可靠性：`push_service._send_via_raw_gateway` 的原始 RPC 回退把 CLI `timeout` 加入可重试错误；
  `test_push_service` 增至 47 tests。常驻 supervisor / WebUI 2.3 / push_service 运行中，
  `push_service.log` 持续 `sent=ok`。

## 6. 构建、安装与验证

- **构建**：`python -X utf8 mosaico.py game build --project projects/token_dial --target iris`
  exit 0，warnings 1，firmware 2.52 MiB（`evidence/firmware/v2.3/build/iris-build-v2.3-final.log`）。
- **最终产物**（bundle 位于 `evidence/firmware/v2.3/build/`；`ota_0.bin` 与 ELF 为构建产物，仅记录 hash 不入库）：
  - bundle `token_dial-system-update.irisfw`：**1,559,221 B**，SHA-256
    `DD44F86FC0A93BFE15A10B26D5DFE69F605D8CCD1A666BD3314C8465A348AC98`
  - `ota_0.bin`（bundle manifest 组件）：**2,643,600 B**，SHA-256
    `FBC4A1351FD3426C6B695D49CDCBEE3844369896DE24C02B283BA38C33070465`
  - `token_dial.elf`：**16,858,400 B**，SHA-256
    `88ACE51480AEFE8E30E4207065177DD364B5D30C34A68C86FA9FC8354B738E0D`
- **安装**（`install-final.json`）：官方 `mosaico.py iris system-update` → ok=true，
  operation `33e430a4-c21b-423b-b40d-3ffb2ee90c44`，target app `2.3.0` healthy=true，
  安装后 boot `233524221112801572`（前 `14556810382016328681`）。
- **QA**：
  - `qa_v20.py`（`evidence/firmware/v2.3/final/qa_v20.json`）：**20/20 PASS**，
    14:16:49→14:19:36 +08；MAIN LIVE 5H 94%（ring 95.7）、左滑 WK 17%/30D 47%、右滑回 WK/5H、
    PULSE/AGENTS/STALE 保留与恢复、语音采集 `bytes=42112, peak=8722 (-11.5 dBFS), rms=657.3, clipped=0`、
    叠层 `sent_strip_diff_px=19873 → hidden=0`。
  - `qa_v21.py`（`evidence/firmware/v2.3/final/qa_v21.json`）：**8/8 PASS**，
    14:19:44→14:20:42 +08；官方重启 `233524221112801572 → 3470670065237014461`；
    重启后主机离线先显示 NVS 保留 STALE 94%，恢复后 LIVE 95.7。
  - 设备硬件反馈测试：**14/14 PASS**（`evidence/firmware/v2.3/device/hw_feedback_check.json`）。
- **最终设备状态**（`final/device-status-final.json`）：app `2.3.0`，boot
  `3470670065237014461`，crash 0，online true，firmware sha256 `88ace514…`。
- **主机验证**：
  - `verify_firmware.py`：**9/9 PASS**（model_test 338 checks；host_sim 120 帧；
    gesture replay `tap=4270293c874e, swipe_right=dd79fa56cf84, swipe_left=acefefe4529d`）。
  - `verify_v06_contracts.py --strict --skip-ui-assets`：**22/22 PASS**。
  - `verify_ui_assets.py`：exit 0，errors=0，warnings=5。
  - Bridge：**313 tests OK**。
  - `qa_v20.py --self-test` 24/24；`qa_v21.py --self-test` 10/10。
- **证据索引**：`evidence/firmware/v2.3/README.md`；发布记录：`evidence/release/v2.3-instrument-hwfix.json`。

## 7. 边界与未验证项

- **物理手感/视觉亮度需用户确认**：日志已证明 LEDC duty 与 CO5300 `0x51` 命令被正确下发且参数区分，
  但没有振动计/亮度计测量；请用户在真机 HAPTICS 页切换 LIGHT/STANDARD 感受强度差，
  并在 DISPLAY 页调整亮度确认面板明暗变化。马达输出为 10-bit PWM 开环，占空比与体感强度曲线未标定。
- 亮度暂未受低电/Vibe 只读上限封顶；AOD/DIM/SLEEP 仍为软件预览，不会真正熄屏或进入低功耗。
- 声音输出（ES8311 提示音）、DND/静音时段门控、真实配对 UI、BQ27220 电量、物理 AI 键 GPIO7、
  真实声学→ASR 人工环境、Windows 注销/登录自启、BURN/ETA 估算仍是后续 Wave 0/独立验证项。
- `av_hw.c` 回退路径依赖于本 Board 的 `vibration_motor` LEDC 设备；其他 board 应继续走其可用的
  board haptic hook。上游修复后此回退不会触发。
- Host 毫秒数为同渲染器相对测量；设备侧只有 `av_perf` 帧计时日志，无硬件帧率仪表。
