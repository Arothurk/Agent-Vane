# Token Dial v2.5 · 动效打磨 + 设置界面中文化 + 启动/待机设计调研（2026-12-25）

设备 `4553502d49524953010030eda0f4609e` · app `2.5.0`
WebUI `http://127.0.0.1:8791/` · version `2.5`

## 0. v2.4 用户确认

用户已亲手/亲耳确认 v2.4 待确认的三项全部成功：

- HAPTICS 页 LIGHT / STANDARD 实际振动强弱差可辨；
- DISPLAY 亮度调节的面板视觉明暗变化可见；
- SOUND 页提示音（RELAY / SOFT / 音量）清晰可听。

因此 v2.4 的硬件路径（LEDC ch1、CO5300 `0x51`、ES8311 PCM）从“日志验证 + 待体感确认”升级为**日志 + 用户确认**。仍需保持诚实的边界不变：PWM 占空比没有做振感标定、WebUI 预览亮度是 CSS 近似、没有硬件分贝/光度计测量。

## 1. 动画进一步打磨（v2.5）

v2.4 的动画由各屏各自的三角波/正弦波拼成：LIVE 圆点 2 s 三角波、HUB 选中卡 2.4 s 线性三角波、主屏端帽 2.4 s 正弦、PULSE 左点 3 s 三角波、语音点 2 s 三角波；转场黑纱为 6 帧线性衰减；主表盘弧扫动画虽然按 8 tick 缓动，但被 v2.3 的全速预算移除压到空闲 10 Hz 重绘。v2.5 统一为“一台仪表，一次呼吸”：

### 1.1 统一运动 token：`av_motion.h`

新增纯头文件 `components/app_game_runtime/av_motion.h`（workspace 与 `firmware/token_dial` 同步，无新依赖/无堆/无浮点）：

- `AV_MOTION_BREATH_TICKS = 60`（30 Hz 下 2 s，半周期 30 tick）。
- `av_motion_breath_q8(tick)`：Q8 的 **smoothstep 呼吸**（0→256→0），替代带硬拐角的线性三角波；起止仍是原来的极值 tick，避免改变原有无障碍/缓存采样相位。
- `av_motion_breath_span(tick, lo, hi)`：把呼吸映射到指定 alpha/尺寸区间。
- `av_motion_ease_out_cubic_q8(t)` 与 `av_motion_fade_remaining_q8(tick, duration)`：Q8 三次缓出衰减，供转场黑纱复用；整数运算保证 host/device 可复现。

### 1.2 全屏统一的 2 s 呼吸

以下元素全部改用共享平滑呼吸（`reduce_motion` 时冻结在峰值，行为与之前一致）：

| 位置 | 改动 | 极值 |
| --- | --- | --- |
| MAIN / DETAIL / HUB / AGENTS 顶栏 LIVE 圆点 | 三角波 → smoothstep 2 s 呼吸，与主屏/子页相位一致 | alpha 200–255（原范围不变） |
| HUB 选中卡（`av_hub_screen.c`） | 2.4 s 线性三角 → 2 s smoothstep，与 LIVE 点同一呼吸 | stroke 224–255 / bar 196–255 / halo 26–52（端点不变） |
| PULSE 左点（`av_secondary.c`） | 3 s 线性三角 → 2 s smoothstep | 半径 2.4–3.3 px（原端点不变） |
| 主屏表盘端帽光晕 | 2.4 s 正弦 → 2 s smoothstep（±12 基准），并叠加弧扫短暂 flare | 基准 ±12，clamp 48–128 |
| 语音叠层指示点（`av_voice.c`） | 2 s 线性三角 → 2 s smoothstep | alpha 140–255（端点不变） |
| HUB 旧版备用绘制（`av_secondary.c`） | 2 s 线性 → smoothstep，保持构建完整 | 176–255 / 204–255 |

### 1.3 转场与主弧扫

- **转场黑纱**：仍为 6 tick（200 ms）、最大 alpha 150，但由线性递减改为三次缓出衰减：第一帧后快速透出、尾部柔和收束（alpha 序列从 150/125/100/75/50/25 改为 150→86→42→19→6→1→0）。`reduce_motion` 仍完全无 fade。
- **主表盘弧扫**：恢复并仅对 `av_main_screen_animating()` 为真的 8 tick（267 ms）开放 30 Hz 重绘（`render()` 的 `full_rate` 条件），空闲仍恢复 10 Hz + PSRAM 页缓存直贴；弧扫期间端帽光晕叠加 0→24 的二次衰减 flare，弧线落位后回到常态呼吸。不是全时 30 Hz 矢量风暴。
- **保持不变**：v2.2 三页 PSRAM 缓存与滑动合成、v2.3 swipe settle 三次缓出、v2.4 的亮度 flush 防死锁与触觉/声音反馈、所有命中区与 480×480 安全区、`reduce_motion` 静态语义。
- **验证**：host `verify_firmware.py` **9/9 PASS**（手势回放缓动帧哈希已更新）；真机 QA v20/v21 见 §4。

## 2. 设置界面中文化（用户反馈：“选择中文，但设置界面还是英文”）

### 2.1 根因（先复现，再修复）

- 先用官方输入/截图检查**设备端**：当前 `lang=1` 时 HUB 标题为“指令舱 // 设置”，六个磁贴为“显示/声音/触觉/专注/系统/配对设备”，SYSTEM 子页为“语言/演示电量/电源模式/默认窗口/关于”，值“中文/插电/常亮/5H”，底部提示“点击: 打开 · 横滑: 选择 · ←: 返回”。设备端设置界面已经是中文（截图见 `evidence/firmware/v2.5/device/lang_hub_zh.png`、`lang_system_zh.png`）。
- 实际停留在英文的是 **WebUI 的 `CUSTOM SETTINGS` 面板自身**：v2.4 只把 `lang` 用于 SVG 预览的少量标签（RESET 等）与设备下发，表单的标题、分组、开关说明、按钮、状态行、摘要全部仍是硬编码英文。这就是“选了中文但设置界面还是英文”的来源。

### 2.2 修复

- `bridge/webui/index.html`：为设置面板的标题、分组 legend、字段主标签、副提示、滑条标签、音色/强度/预设/操作按钮添加 **42 个 `data-i18n` / `data-i18n-aria` 钩子**；英文原文保留为回退文本。
- `bridge/webui/app.js`：
  - 新增 `PANEL_ZH` 中文词典与 `applyPanelLanguage(lang)`；只改 `textContent` / `aria-label`，并在 `<html lang>` 上切换 `zh-CN` / `en`；无 `innerHTML`/`eval`/外部资源。
  - `applyPanelLanguage` 在初始加载（`applyPrefsToUI`）、表单即时变化（`syncFormDerived`）、Apply 回应后都会调用：在表单里点“中文”**尚未 Apply** 时面板立即变中文，切回 EN 立即恢复英文；设备加载为中文时首屏即中文。
  - 摘要行、状态行（加载/未应用更改/应用成功失败/读取失败）、预设/默认值动作与相关活动日志、aria-label 全部按当前语言输出中文或英文；摘要显示“设备：强调色 SIGNAL · 30D 开 · 默认 5H · 亮度 100% · 音量 35% · 设备语言 中文”。
  - 中文状态文案示例：`已读取设备偏好（AVC1 · 0x2001/3）。`、`未应用更改 — 预览已更新；点击“应用”发送。`、`已应用 — 设备已接受强调色 CYAN。`。
- `bridge/webui/style.css`：`html[lang="zh-CN"] #prefs-panel` 使用本地 CJK 字体栈（`--font-cjk`），中文副提示 10 px、正文 11 px，压缩 letter-spacing；无外部字体请求。
- 版本同步 WebUI `2.5`；桥接单测新增 `test_custom_settings_panel_localizes_with_language`（**316 tests OK**）。
- 浏览器实测（OpenCode 内置浏览器，reload 后）：
  - 设备 `lang=1` 加载后：`html.lang=zh-CN`，标题“自定义设置”，legend“显示/声音与触感/专注与系统”，tone“接力/柔和”，strength“轻/标准”，按钮“应用/重新读取/恢复默认”，aria“降低亮度”，note 中文，状态“已读取设备偏好…”。
  - 点击 EN 分段：面板立即切回 `Custom settings` / `Apply` / `Device: accent ...` / 英文状态；点击中文立即恢复；全过程未调用 Apply 修改设备偏好。
  - 中文面板排版已截图检查（`design/polish-v2.5/`）。

## 3. 启动动画 / 待机画面设计调研（2 个子智能体）

按用户要求并行派出两个研究子智能体，仅做调研、不改生产代码；报告已落盘：

- `docs/research-boot-animation.md`：**启动动画**（推荐概念 **ZERO SWEEP / 归零扫针**）。审计了真实启动链：`initialize()` 在首帧之前同步完成（NVS/prefs/显示/IMU/亮度初始化，真机约 1.16–1.27 s），所以启动动画不能伪装成 loading screen；应是首帧提交后的 post-present wake / handoff 序列。方案复用主表盘真实几何（`AV_CX=240, AV_CY=230, AV_RING_R=150, AV_RING_W=20`，300° 开口）：0–300 ms 轨道描出、刻度沿角度擦亮、中心 `TOKEN DIAL` 字标淡入、主题色 8 px 探针从满量程端逆时针扫回零位、约 1000 ms（30 tick）交接给真实 MAIN 并复用 133 ms fade；启动期间不显示数字/状态/provider、不播放声音/触觉、不新增素材/依赖/NVS key；任意触摸/AI 键可跳过并吞掉该次输入；`reduce_motion` 用 400 ms 静态铭牌；并列出帧预算风险（整帧 RGB565 传输约 19–24 ms）与验收/降级路径。
- `docs/research-standby-screen.md`：**待机画面**调研报告（推荐概念 **NIGHT DIAL / 夜航罗盘**）。审计了当前 idle/power/standby 行为与 CO5300/BSP/IDF 可用 API，明确当前 DIM/AOD/SLEEP 仅为 UI 预览态、没有真实 AOD/低功耗 API（`esp_lcd_panel_disp_sleep(true)` 在本板是 `0x4F` 深度待机，不能当常规睡眠用）。方案：480×480 纯黑底、稀疏像素、只用现有字体；单个 300° 开口环（圆心 240,236、R=96、6px/5px），环内 `5H` 小标 + 64px 本地时钟 + 32px 剩余百分比，环下 `WK 41% · 30D 52%` 与 `RESET 22:40`，顶行 provider/window + 诚实状态（`● LIVE` / `STALE` / `DEMO` 预览）+ 静音时段 DND glyph；不显示日期（AVL1 无日期/星期），不显示电池/充电（BQ27220 未接）。变体 FULL（DIM，真实 0x51 亮度 20–30%）、LITE（AOD：去掉次要/重置行，20%/15% 夜间，或仅在 AOD API 验证通过后 gated CO5300 命令）、SLEEP（纯黑且零提交）。刷新只在分钟切换、状态变化、10 分钟 2px 像素移位、亮度/偏好变化或唤醒时提交（约 1 帧/分钟，对比当前 idle 约 10 Hz 整帧提交）；时钟基于 AVL1 `observed_second_of_day` + `clock_ticks` 外推（>15s stale 显示 bead ring/`~NN%`/`STALE`，>120s 隐藏时钟，>30min/无包/UNPAIRED/DEMO 自动回退 SLEEP）；所有亮度写都走 v2.4 的 `port_flush(250ms)` 串行路径。报告还列出实现 Phase 1 前需补齐的缺口：当前无自动 idle timer、AI 键不负责唤醒且待机中可能误入 AGENTS/录音、进入待机时没有立即停音/停触觉、待机时 fade/voice overlay 仍可能绘制、AOD 误把 DEMO 当正常状态。

两份报告均为设计研究，不包含生产实现；实现前需另行确认概念与硬件能力（尤其 CO5300 AOD/局部刷新尚属能力待验证阶段）。

## 4. 构建、版本与验证

- **构建环境**：官方 `mosaico.py game build --project projects/token_dial --target iris`（workspace `D:\Mosaico\agent_vane_ws`；`IDF_PATH=D:\Mosaico\esp-idf`、`IDF_TOOLS_PATH=D:\Mosaico\esp-idf-tools`、`IDF_PYTHON_ENV_PATH=...\idf6.2_py3.12_env`、`CC=...\.tools\host-cc\bin\cc.cmd`）；因版本变更移除生成的 `project/build/sdkconfig` 做完整 reconfigure（含新头文件 `av_motion.h`）。
- **构建结果**：exit 0，firmware 2.53 MiB，warnings 4（同前版：ESP-IDF/wpa_supplicant/board 组件包含目录既有 CMake 校验 warning，无 C 编译错误）；日志 `evidence/firmware/v2.5/build/iris-build-v2.5-final.log`。
- **产物**：
  - Bundle `evidence/firmware/v2.5/build/token_dial-system-update.irisfw`：**1,564,833 B**，SHA-256
    `8304304743A6BC8E78B01D1883B862BC26569996E64C48F8BD18F5DD42027B7C`
  - 目标应用：**2,652,000 B**，SHA-256
    `B9CE6A3F9861D1700C576D63B46F5952F27FD38ED04D0FAA4F280FED47EA200C`，version `2.5.0`
  - ELF SHA-256：`73960327C62DB986184DBCA45E6EB3D661BC696FE016C0DD33B8B15DC5931A1F`
- **安装**：`mosaico.py iris system-update --bundle ... --device-id 4553502d49524953010030eda0f4609e --json` → `ok=true`，status `succeeded`，operation `93e0857f-8a40-4809-abd8-374fcfc598af`，healthy=true，release 2.5.0，boot `7828518493355811634 → 15451536547026892814`；`evidence/firmware/v2.5/install-final.json`。
- **WebUI / 服务**：随后重启常驻 supervisor 让 WebUI 2.5 / push service 重载（设备重启刷机期间 push 日志短暂 `missing_payload`，安装完成后恢复 `sent=ok`）；WebUI 实测 `health.version=2.5`、设备 `app_version=2.5.0`。
- **真机硬件/设置路径**（`verify_hw_feedback.py` → `evidence/firmware/v2.5/device/hw_feedback_check.json`）：**21/21 PASS**。
  当前用户原偏好 `brightness=100, lang=1, sound_on=false, sound_tone=1, sound_volume=35, haptics_standard, dnd=true`；脚本临时把起始态设为 brightness 70 / dnd false 做确定性测试，结束后恢复原快照（readback 完全一致，brightness 100）。
  - 触点：`haptic=ready (ledc ch=1)`；HAPTICS LIGHT 52%×80 ms / STANDARD 80%×80 ms；关闭静默、关闭改强度静默、重新开启预览 LIGHT 52。
  - 本地 SOUND 页：ON → SOFT 35%（ES8311 启动 + Non-silent PCM）、切 RELAY 35%、音量 + → RELAY 40%、OFF 后切音色无 tone。
  - DISPLAY：+ → 80% (`hardware value: 204`)、− → 70% (`hardware value: 178`)，恢复 100%；最终回到 MAIN。
  - **真实夜间静音时段验证**：22:20 左右首次运行脚本时（本地已进入 22:00–08:00，DND=true）触觉/声音预览被运行时门控正确抑制（日志无脉冲/无 tone），因此改为测试期间 dnd=false、结束恢复 dnd=true；这也现场证明 DND 时段门控在真实时钟下生效。
- **DND + 声音远程测试**（`test_dnd_sound.py` → `dnd_sound_test.log`）：**10/10 checks True**；注入 23:00/16:00 AVL1 时间、保持 push 序列单调并恢复 `sent=ok`：23:00 静默无触觉/音频；23:00 + dnd off 放行 80%×80 ms 脉冲；16:00 LIGHT 52 / STANDARD 80 / SOFT 55%（`Non-silent PCM submitted to ES8311`）通过。
- **亮度压力/卡死回归**（`stress_brightness.py` → `brightness_stress_console.log` + `brightness_stress_logs.txt`）：120/120 ACK（`err None`，5.17 s），`restore_ok=True brightness_after=100 prefs_match=True`；日志持续输出且无卡死；共 58 次亮度 applied / 58 次 CO5300 命令（快速请求合并）。
- **Idle 计时采样**（`perf_idle_logs.txt`，QA v21 重启后）：正常 5 s 窗口 `frames=49–51 avg_us=11,938–16,908 max_us≈51,919–68,030`（与 v2.3/v2.4 的 11.4–18.1 ms 同量级；主弧扫 8 tick 全速 + 每秒矢量刷新仍保持平均值低于 17 ms）。Host/device 均只作计时证据，不等同硬件 FPS 宣称。
- **`qa_v20.py`**（`evidence/firmware/v2.5/final/qa_v20.json`）：**20/20 PASS**，22:29:59–22:32:40 +08；WebUI 2.5 / app 2.5.0；MAIN LIVE 5H 96% / ring 97.7%、WK 13%、30D 45%；PULSE/AGENTS/STALE 保留与 LIVE 恢复均通过；语音采集 `bytes=42112, chunks=21, nonzero_ratio=0.8325, peak_dbfs=-0.0, clipped=27`，发送叠层自动隐藏 `sent_strip_diff_px=19876, hidden=0`；最终无待发送片段。
- **`qa_v21.py`**（`evidence/firmware/v2.5/final/qa_v21.json`）：**8/8 PASS**，22:34:13–22:35:09 +08；官方 `iris restart` 重启持久性 boot `14918481281025922248 → 10157568914982245620`，app 2.5.0 / crash 0；hold push 后重启显示 NVS STALE（caution 88、hero ink 4511、非 DEMO），release 后恢复 LIVE 96%。检查键名同步为 `webui_health_2_5`、`device_app_2_5_online`。
- **静态/构建验证**：
  - `verify_firmware.py`：**9/9 PASS**（model_test 338 checks；host_sim 120 帧；gesture replay `tap=4270293c874e`、`swipe_right=c9199f333693`、`swipe_left=4e0b09647a2e`；`build/verify/`）。
  - `verify_v06_contracts.py --strict --skip-ui-assets`：**22/22 PASS**（`build/verify_v06_contracts-final.log` + `build/contracts/`）。
  - `verify_ui_assets.py`：exit 0，`PASS_WITH_WARNINGS`，**errors=0 warnings=5**（`build/verify_ui_assets-final.log` + `build/ui_assets/`）。
  - Bridge：`python -X utf8 -m unittest discover -s tests` → **316 tests OK**（新增设置面板本地化测试；`build/bridge-tests-final.log`）。
  - `qa_v20.py --self-test` 24/24；`qa_v21.py --self-test` 10/10。
- **WebUI 2.5 浏览器实测**（`device/webui_language_check.json`）：reload 后 `html.lang=zh-CN`，设置面板标题/legend/tone/strength/presets/actions/aria/note/status 全中文；未 Apply 点击 EN → 面板立即英文并显示 `Unsaved changes…`，点回中文 → 立即中文并显示“未应用更改…”；全程不改设备偏好；随后 Reload 恢复“已读取设备偏好…”。截图 `design/polish-v2.5/webui_zh_settings.png`、`webui_local_console.png`。
- **最终真机状态**（`evidence/firmware/v2.5/final/device-status-final.json`）：`app_version=2.5.0`，boot `10157568914982245620`，`crash_count=0`，online=true；WebUI health version 2.5；service running；`supervisor.hold` 不存在；push 日志最新 `sent=ok`；偏好保持用户原值（brightness 100、SIGNAL、30D on、5H、sound off / SOFT / 35%、haptics on / STANDARD、lang 中文、dnd true、face_dnd true）。
- **说明**：当前本地时间已进入 22:00–08:00，用户偏好 `dnd=true`，因此设备现在会按已实装的门控静音触觉/提示音（不是故障）；白天或关闭 DND 即恢复。


## 4.1 设计可视化页（侧边栏展示 addendum）

按用户要求把启动动画 / 待机画面研究通过侧边栏可视化展示：新增本地控制台页面 `/design`（`docs/design-visualization.md`），提供 480×480 Canvas 交互模拟。

- **01 启动动画**：逐 tick 模拟 ZERO SWEEP（轨道描出 / 刻度擦亮 / 铭牌 / 探针 60°→120° 归零扫针 / 收束 / MAIN 黑纱交接），支持暂停/重播/跳过/循环/时间轴 scrub、Reduce motion 静态铭牌、5 档 accent、LIVE/STALE/DEMO 交接切换；启动期间不显示百分比/状态。
- **02 待机画面**：NIGHT DIAL 的 FULL / LITE / SLEEP，LIVE / STALE（45s / 12m / 35m 自动 SLEEP）/ DEMO / UNPAIRED，时间滑条（20:25 日间 / 23:00 夜间 DND glyph + 夜间亮度）、30D 开关、像素移位四相位与真实 0x51 亮度目标值标签（页面 CSS 亮度仅为示意）。
- **实现**：`bridge/webui/design.html` / `design.css` / `design.js`，`webui.py` 新增 `/design` 等静态路由（沿用 self-only CSP），`index.html` 导航增加 `Design lab`；无外部资源 / 无 inline 脚本 / 无 `innerHTML` / `eval`。新增 `test_design_study_page_and_assets_are_local_and_csp_safe`；Bridge **316 tests OK**。
- **侧边栏实测**：OpenCode 浏览器 tab 打开 `http://127.0.0.1:8791/design`，无 console error；Boot/Standby 控件交互验证通过；8 张 1530×1271 截图在 `design/design-study/`（`boot_zero_sweep.png`、`boot_handoff_live.png`、`boot_static_plate.png`、`standby_full_live.png`、`standby_night_dnd.png`、`standby_stale.png`、`standby_lite_aod.png`、`standby_sleep.png`）。
- **诚实边界**：页面顶部明确标注 CONCEPT SIMULATION / NO TELEMETRY / NOT IMPLEMENTED；内置数值为研究报告示例，不代表设备遥测；未修改固件/设备/NVS/协议；WebUI 版本保持 2.5（设计可视化 addendum）。

## 5. 证据索引

- 文档：`docs/polish-v2.5.md`（本文）；v2.4：`docs/polish-v2.4.md`；v2.3：`docs/polish-v2.3.md`
- 研究：`docs/research-boot-animation.md`、`docs/research-standby-screen.md`
- 设计可视化页：`docs/design-visualization.md`、`/design`、`bridge/webui/design.{html,css,js}`、`design/design-study/`（8 张侧边栏截图）
- 证据索引：`evidence/firmware/v2.5/README.md`
- 发布记录：`evidence/release/v2.5-motion-settings-research.json`
- 构建/安装：`evidence/firmware/v2.5/build/iris-build-v2.5-final.log`、`build/token_dial-system-update.irisfw`、`install-final.json`
- 设备证据：`evidence/firmware/v2.5/device/`
  - `hw_feedback_check.json` / `hw_feedback_logs.txt` / `hw_feedback_console.log`
  - `dnd_sound_test.log`、`brightness_stress_console.log`、`brightness_stress_logs.txt`、`stress_brightness.py`、`perf_idle_logs.txt`
  - `webui_language_check.json`、`lang_main_zh.png`、`lang_hub_zh.png`、`lang_system_zh.png`
  - 设备截图 `hw_*.png` 与校验脚本 `verify_hw_feedback.py`、`test_dnd_sound.py`
- QA：`evidence/firmware/v2.5/final/{qa_v20.json,qa_v21.json,device-status-final.json,summary.md,*.png}`、`qa_v20-console.log`、`qa_v21-console.log`
- Host/静态：`evidence/firmware/v2.5/build/verify/`、`build/contracts/`、`build/ui_assets/`、`build/bridge-tests-final.log`
- WebUI 预览：`design/polish-v2.5/`（`webui_local_console.png`、`webui_zh_settings.png`；可补充设备截图）

## 6. 边界

- 动效打磨只改绘制节奏与转场曲线；不新增采集/持久化/协议字段/命中区；页面缓存与 30 Hz 空闲约束保留（仅主弧扫 8 tick 全速）。
- WebUI 设置面板中文化只影响 `#prefs-panel` 及其相关状态/日志/aria，不改变后端 API、AVC1 字段顺序或设备端语言（设备端本来就已中文化）。
- `av_motion.h` 采用整数运算，无新增依赖；`reduce_motion` 仍冻结呼吸/跳过转场。
- 始终未改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、`submodule/esp-mosaico-utils/`、NVS 布局或协议；未改主用户 OpenCode 会话。
