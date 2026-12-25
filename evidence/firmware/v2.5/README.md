# Token Dial v2.5 证据索引（动效打磨 + 设置界面中文化 + 启动/待机调研）

设备 `4553502d49524953010030eda0f4609e` · app `2.5.0` · 最终 boot `10157568914982245620` · `crash_count=0`
WebUI 2.5（`http://127.0.0.1:8791`）

> v2.4 用户确认：触觉 LIGHT/STANDARD 强弱、面板视觉亮度变化、提示音听感三项已由用户确认全部成功。

## 构建与安装

| 项 | 值 |
| --- | --- |
| 构建命令 | `python -X utf8 mosaico.py game build --project projects/token_dial --target iris`（workspace `D:\Mosaico\agent_vane_ws`，需 ESP-IDF 6.2 环境；删除生成的 `project/build/sdkconfig` 以完整 reconfigure，纳入 `av_motion.h`） |
| 构建结果 | exit 0，firmware 2.53 MiB，warnings 4（既有 ESP-IDF/wpa_supplicant/board CMake 组件校验 warning，无 C 编译错误） |
| 构建日志 | `build/iris-build-v2.5-final.log` |
| Bundle | `build/token_dial-system-update.irisfw`，**1,564,833 B**，SHA-256 `8304304743A6BC8E78B01D1883B862BC26569996E64C48F8BD18F5DD42027B7C` |
| 目标应用 | **2,652,000 B**，SHA-256 `B9CE6A3F9861D1700C576D63B46F5952F27FD38ED04D0FAA4F280FED47EA200C`，version `2.5.0` |
| ELF SHA-256 | `73960327C62DB986184DBCA45E6EB3D661BC696FE016C0DD33B8B15DC5931A1F` |
| 安装 | `install-final.json`：官方 `mosaico.py iris system-update`，`ok=true`，`status=succeeded`；operation `93e0857f-8a40-4809-abd8-374fcfc598af`；healthy=true；boot `7828518493355811634 → 15451536547026892814` |
| QA 重启 | `qa_v21.py` 官方 `iris restart`：boot `14918481281025922248 → 10157568914982245620`（前一次 boot 来自安装后的第一次 QA v21 重启用例；最终 JSON 为修正检查命名后的重跑） |

## 真机验证

- **`device/hw_feedback_check.json`**（`verify_hw_feedback.py`，控制台 `hw_feedback_console.log`）：**21/21 PASS**。
  起始态 brightness 70 / dnd false 做确定性测试，结束恢复用户原快照（`brightness=100, lang=1, sound_on=false, sound_tone=1, sound_volume=35, haptics_strength=1, dnd=true ...`）并 readback 一致。涵盖：
  boot `haptic=ready (ledc ch=1)`、`brightness=70 applied`；HAPTICS LIGHT 52%×80 ms / STANDARD 80%×80 ms、关闭静默、开启预览 LIGHT 52；本地 SOUND 页 ON→SOFT 35%（ES8311 启动 + Non-silent PCM）、切 RELAY 35%、音量 +→RELAY 40%、OFF 后无 tone；DISPLAY + 70→80 (`hardware value: 204`)、− 80→70 (`hardware value: 178`)；返回 MAIN；恢复原 prefs。
- **真实夜间 DND 验证**：22:20 左右首次执行时本地已进入 22:00–08:00 且 `dnd=true`，触觉/提示音预览被运行时正确静默（无脉冲/无 tone），因此脚本改为测试期间 dnd=false、结束恢复 dnd=true；最终通过。
- **`device/dnd_sound_test.log`**（`test_dnd_sound.py`）：**10/10 checks True**；注入 23:00 / 16:00 AVL1 时间并保持 push 序列单调：23:00 静默；23:00 + dnd off 放行 80%×80 ms；16:00 LIGHT 52 / STANDARD 80 / SOFT 55% PCM 通过；release 后 push 恢复 `sent=ok`。
- **`device/brightness_stress_console.log` / `brightness_stress_logs.txt`**（`stress_brightness.py`）：120/120 ACK（`err None`，5.17 s），`restore_ok=True brightness_after=100 prefs_match=True`；日志持续输出、无卡死；日志快照记录 58 次亮度 applied / 58 次 CO5300 命令（高并发请求合并）。
- **`device/perf_idle_logs.txt`**：QA v21 重启后的 idle 5 s 窗口 `frames=49–51 avg_us=11,938–16,908 max_us≈51,919–68,030`（主弧扫 8 tick 全速 + 每秒矢量刷新后仍与 v2.3/v2.4 的 11.4–18.1 ms 同量级）。
- **`device/webui_language_check.json`**：WebUI 2.5 浏览器实测记录；`html.lang=zh-CN`、标题“自定义设置”、legend/字段/按钮/aria/note/status 全中文；草稿点 EN/中文即时切换、未 Apply；Reload 恢复设备语言。
- **`device/lang_main_zh.png` / `lang_hub_zh.png` / `lang_system_zh.png`**：v2.5 真机中文设置界面（HUB 六磁贴、SYSTEM 子页）截图，确认设备端设置页面为中文。
- **`device/hw_*.png`**：官方输入/截图脚本抓取的 480×480 设备画面（MAIN / HUB / HAPTICS / SOUND / DISPLAY）。
- **`final/qa_v20.json`**（`qa_v20-console.log`）：**20/20 PASS**，22:29:59–22:32:40 +08；WebUI 2.5 / app 2.5.0；MAIN LIVE 5H 96% / ring 97.7%、WK 13%、30D 45%；PULSE/AGENTS/STALE 保留与 LIVE 恢复；语音采集 `bytes=42112, chunks=21, nonzero_ratio=0.8325, peak_dbfs=-0.0, clipped=27`；叠层发送自动隐藏 `sent_strip_diff_px=19876, hidden=0`；无待发送片段。
- **`final/qa_v21.json`**（`qa_v21-console.log`）：**8/8 PASS**，22:34:13–22:35:09 +08；检查键 `webui_health_2_5`、`device_app_2_5_online`；官方重启 boot `14918481281025922248 → 10157568914982245620`；NVS STALE（caution 88、hero ink 4511、非 DEMO）→ release 后 LIVE 96%。
- **`final/device-status-final.json`**：最终 `/api/health`（version 2.5）、`/api/device`（2.5.0，boot `10157568914982245620`，crash 0，online true）、`/api/service`（running）、`/api/prefs`（保持用户原值 brightness 100 / lang 1 / dnd true 等）、push 日志尾 `sent=ok`、`supervisor.hold` 不存在、bundle hash、安装记录。

## 静态 / Host 验证

- **`build/verify_firmware-final.log` / `build/verify/`**：**9/9 PASS**；model_test 338 checks；host_sim 120 帧 exit 0；gesture replay `tap=4270293c874e`、`swipe_right=c9199f333693`、`swipe_left=4e0b09647a2e`（动效改动后的新回放帧哈希）。
- **`build/verify_v06_contracts-final.log` / `build/contracts/`**：`--strict --skip-ui-assets` **22/22 PASS**。
- **`build/verify_ui_assets-final.log` / `build/ui_assets/`**：exit 0，`PASS_WITH_WARNINGS`，**errors=0 warnings=5**。
- **`build/bridge-tests-final.log`**：**316 tests OK**（含设置面板中文化与设计可视化页测试）。
- 自检：`qa_v20.py --self-test` 24/24；`qa_v21.py --self-test` 10/10。

## 设计可视化页（侧边栏展示 addendum）

- `/design`（`bridge/webui/design.html` / `design.css` / `design.js`）：480×480 Canvas 交互模拟 ZERO SWEEP 启动动画与 NIGHT DIAL 待机画面。
- 入口：`http://127.0.0.1:8791/design` 或控制台导航 `Design lab`。
- 侧边栏浏览器实测无 console error；截图 8 张：`design/design-study/{boot_zero_sweep,boot_handoff_live,boot_static_plate,standby_full_live,standby_night_dnd,standby_stale,standby_lite_aod,standby_sleep}.png`。
- 新增 `test_design_study_page_and_assets_are_local_and_csp_safe`；Bridge 全量 **316 tests OK**。
- 说明：`../../../docs/design-visualization.md`；仅概念模拟，未改固件/设备。

## 设计研究（子智能体，不改生产代码）

- `docs/research-boot-animation.md`（~32 KB）：启动动画研究；推荐 **ZERO SWEEP / 归零扫针**，包含真实启动链审计、逐 tick 分镜、30 tick 交接、跳过/reduce_motion/降级方案、帧预算与验收计划。
- `docs/research-standby-screen.md`（~36 KB）：待机画面研究；推荐 **NIGHT DIAL / 夜航罗盘**（FULL/LITE/SLEEP 三档、1 帧/分钟提交、像素移位、诚实状态与 AOD 能力回退、现状缺口清单）。

## 文档 / 截图

- 说明：`../../../docs/polish-v2.5.md`、`../../../docs/local-console.md`（设置面板中文化说明）
- 发布记录：`../../release/v2.5-motion-settings-research.json`
- WebUI 截图：`../../../design/polish-v2.5/webui_local_console.png`、`webui_zh_settings.png`
- 设备语言截图：`device/lang_*.png`

## 复现命令

```powershell
# 设备测试（需常驻 supervisor / WebUI 127.0.0.1:8791 与 workspace 环境）
cd D:\Mosaico\token_dial
python -X utf8 evidence\firmware\v2.5\device\verify_hw_feedback.py
python -X utf8 evidence\firmware\v2.5\device\test_dnd_sound.py
python -X utf8 evidence\firmware\v2.5\device\stress_brightness.py
python -X utf8 tools\qa_v20.py --out evidence\firmware\v2.5\final
python -X utf8 tools\qa_v21.py --out evidence\firmware\v2.5\final

# Host/静态（需要 ESP-IDF 环境；--out 建议绝对路径）
python -X utf8 tools\verify_firmware.py --out D:\Mosaico\token_dial\evidence\firmware\v2.5\build\verify
python -X utf8 tools\verify_v06_contracts.py --strict --skip-ui-assets --out-dir evidence\firmware\v2.5\build\contracts
python -X utf8 tools\verify_ui_assets.py --out evidence\firmware\v2.5\build\ui_assets
cd bridge; python -X utf8 -m unittest discover -s tests
```

## 边界

- 用户已确认 v2.4 三项硬件体感成功；v2.5 未新增物理标定，PWM 仍开环、WebUI 预览亮度仍为 CSS 近似。
- 动效只改节奏/曲线；主弧扫 8 tick 允许 30 Hz，空闲仍 10 Hz + PSRAM 缓存；`reduce_motion` 冻结呼吸/去掉转场。
- WebUI 设置面板中文化只影响面板自身与相关状态/日志/aria，不改变 API/AVC1 字段顺序或设备端行为。
- 本地时间 22:00–08:00 且 `dnd=true` 时，触觉/提示音被功能性子系统静音（用户偏好，不是故障）。
- 启动动画/待机画面只是调研报告，尚未实现；真实 AOD/低功耗硬件能力仍待验证。
- 未改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、`submodule/esp-mosaico-utils/`、NVS 布局或协议；未改主用户 OpenCode 会话。
