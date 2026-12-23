# Token Dial v2.0 · Live Console（真实断联状态 / 跟手滑动 / 语音增益 / 主机自启）

2026-12-23 · 设备 `2.0.0`（boot `17919241495653182688`，`crash_count=0`）

## 1. 解决的真实问题

| v1.0 现象 | 根因 | v2.0 处理 |
| --- | --- | --- |
| 主机重启后设备屏幕变成 DEMO（CLAUDE CODE 64%） | 常驻 `push_service`/WebUI 未自启；设备 15 s 无包后回退假 DEMO | 登录自启 `host_supervisor`（看门狗重启子进程）；设备保留最后有效 AVL1 数据并显示 **STALE**，只在从未收到 LIVE 时显示 DEMO |
| 滑动无跟手感、方向反直觉 | 只在抬手且位移 ≥48 px 时切换；右滑=下一档 | 按住拖动时当前页跟手、相邻页滑入（30 Hz）；**左滑=下一档、右滑=上一档**；轴锁定收紧到 5:6 |
| 画面像演示版 | 顶栏固定 `TOKEN DIAL // 01`、`OUT —`、AI 胶囊只有 `AI` | `TOKEN DIAL // {provider}`、无 ETA 显示真实 `USED n%`、AI 胶囊显示会话数与运行点 |
| 麦克风几乎录不到声音 | ES8311 默认 0 dB 输入增益（实测 clip peak 48 / -56.7 dBFS） | `esp_codec_dev_set_in_gain(30 dB)`；实测 **peak 8316 / -11.9 dBFS、rms 507.79、非零 90.13%** |
| 主机重启后语音卡在 `CLIP READY / UPLOADING...` | AgentWorker 首次 poll 直接 baseline 掉 pending clip | 启动先读设备 seq 再同步；首轮 poll 对 `clip_ready && voice_len>0` 保留待处理并立即走语音流程（旧 interrupt 仍跳过） |
| `SENT`/`ERROR` 叠加层一直不消失 | 设备只在 host 发 state 0 时清除 | 设备端计时：SENT 240 ticks（8 s）、ERROR 150 ticks（5 s）后自动隐藏 |
| 桌面反复弹出终端窗口 | ESP-Iris Gateway 由官方 CLI 以 `DETACHED_PROCESS` 启动控制台 `python.exe`；旧服务无控制台时子进程弹出终端 | supervisor 以隐藏控制台运行并每 0.25 s 隐藏标题含 `esp-mosaico\runtimes\esp-iris` 的 Gateway 终端窗口；注册当前用户 Startup 隐藏 VBS 启动项 |
| 空闲仍 30 Hz 全屏重绘 | 渲染每 tick 全量重绘 | 交互/拖动/转场/环形动画/语音时 30 Hz；空闲每 3 tick（10 Hz）重绘 |

## 2. 主要改动

- **固件**
  - `av_live.c/h`：新增 `av_live_get_last_view()`；超过 15 s 以 `AV_PHASE_STALE` 返回最后数据（age_minutes/age_seconds 更新、ETA 置 -1、demo=false）。
  - `av_ui_state.h/c`：新增 transient `stale`、`agent_count`、`agent_running`（不写 NVS）。
  - `app_game_runtime.c`：`resolve_view()` 优先级 fresh live → last live stale → demo；MAIN/DETAIL 拖动预览（`BeginMode2D` 平移 + layer draw，不重复清屏）；自然方向切换；`render_dirty` + 10 Hz 空闲帧预算；AI 胶囊热区扩到 `x∈[26,92)`。
  - `av_main_screen.c/h`：`av_main_screen_draw_ui_layer()`（不 clear、可只读动画）；`av_main_screen_animating()`；顶栏 provider/STALE；无 ETA 显示 `USED n%`（中文 `已用`）；STALE chip 秒/分钟；AI 胶囊动态宽度 + 运行点/描边。
  - `av_detail_screen.c/h` / `av_hub_screen.c` / `av_agent_screen.c` / `av_about_view.c`：`STALE` 状态与 source pill `STALE · 数据过期 · Ns`；DETAIL layer draw；ABOUT 版本 `v2.0.0`。
  - `av_voice.c`：+30 dB 输入增益；叠加层录制时长/片段时长；SENT/ERROR 自动隐藏；host 状态变更重置计时。
  - `version.txt` = `2.0.0`（raylib-iris 构建包装器读取）；`CMakeLists.txt` / `sdkconfig.defaults` 同步 2.0.0。
- **Host Bridge**
  - `bridge/av_bridge/host_supervisor.py`：常驻管理 WebUI (8791) 与 push_service；子进程退出指数退避重启；`bridge/out/supervisor.hold` 可暂停 push_service（维护/测试）；强制子进程使用隐藏控制台 `python.exe` + `CREATE_NO_WINDOW`；`_hide_gateway_console_windows()` 隐藏 Gateway 终端窗口；写 `host_supervisor.pid/state.json/log`。
  - `bridge/scripts/register_startup.ps1`：在当前用户 Startup 目录生成 `TokenDialHost.vbs` 隐藏启动 supervisor（`-Unregister` 可移除）。
  - `bridge/av_bridge/agent_worker.py`：启动先 `_prime_from_device()`（采用设备 `last_sync_seq`、基线 action_seq、保留 pending clip 待处理）；新增 pending clip 启动处理测试。
  - `bridge/av_bridge/webui.py`：`CONSOLE_VERSION = "2.0"`。
- **测试工具**
  - `tools/qa_v20.py`：真机 19 项检查（实时/滑动/PULSE/AGENTS/STALE/恢复/语音增益/overlay 自动隐藏/最终服务状态）；运行期间不发送 prompt/STOP，语音阶段用 hold 暂停 push_service 并在恢复前清除 clip。

## 3. 真机验证（摘要）

- **安装**：`mosaico.py iris system-update --bundle evidence/firmware/v2.0/build/token_dial-system-update.irisfw --device-id ... --json`
  - bundle `1,548,303 B` SHA-256 `1af7f4100107c748193c85ef05c5cf089e420e2d86abd9258c20a92193a05e65`
  - op `b84609f4-e1cb-432f-8318-6bd618686136`；`ota_0.bin` `2,627,088 B` SHA-256 `a4c6c026e50ba58cb130fb8dfcbe32a7cc5b80b1165e75e590644ff116bbb3d0`；ELF SHA-256 `76ff1bf55bdaf9cbe90d462fc07d82dec327c77b7f03b5ae005075b9a9282dd3`
  - boot `17919241495653182688`（前 `9995846427755484582`）；app `2.0.0`；`firmware_mode=normal`；crash 0。日志 `evidence/firmware/v2.0/device/system-update-v2.0.log`。
- **qa_v20.py**：**19/19 PASS**（`evidence/firmware/v2.0/final/qa_v20.json`、`summary.md`、14 张截图）。
  - LIVE MAIN：`TOKEN DIAL // OPENCODE`、LIVE 绿点、hero 97%/环探针 98.3、AI 胶囊 accent px 156（`v2_main_live_5h.png`）。
  - 滑动：左滑 → WK（24%，ring 25.7，active dot 1）→ 30D（51%，ring 52.7，dot 2）；右滑 → WK → 5H（dot 0）。
  - PULSE：`pulse_probe.all_region_ok=True`；返回胶囊回 MAIN LIVE。
  - AGENTS：AGP1 count=4、rows_inked=4、STOP 可见；返回 MAIN 仍 LIVE（未发送 STOP/未篡改任何会话）。
  - STALE：停 push_service >18 s：topbar caution 点（caution=88, green=0, cyan=0）、hero ink 3502、虚线环；最后真实读数保留（见 `v2_stale_retention.png` 97% + `STALE · 27s`）；解除 hold 后自动恢复 LIVE（ring 98.7 对应 97）。
  - 语音：`peak=8316 (-11.9 dBFS), rms=507.79, nonzero_ratio=0.9013, chunks=21, bytes=42112`；状态 1 清除 clip 确认 `voice_flags=0, voice_len=0`。`v2_voice_overlay_sent.png` 到 `v2_voice_overlay_autohide.png` 底部区域差异 17620 px → 0 px；overlay 8 s 自动隐藏。
- **Host 验证**：
  - `verify_firmware.py` 9/9 PASS（host_sim 120 frames `state_hash=069b0478`；3 gesture replay 帧各异）。
  - `live-stale-host-test.c` 29/29 checks PASS（fresh→stale→retained→live 替换）。
  - `drag_preview_scenario.json` host sim 抓帧 `drag_preview_frame.png`（5H 左移、WK 从右侧滑入）。
  - bridge 全量 **294 tests OK**（含 supervisor 7 tests、pending clip 启动、device gate 静默锁等）。
  - `verify_ui_assets.py` exit 0（0 errors，6 warnings：既有对比度/硬编码/提示安全区/非烘焙 10px CJK 告警）；`verify_v06_contracts.py --strict --skip-ui-assets` exit 0。
- **截图总览**：`design/polish-v2.0/v20_screens_sheet.png`（9 格）、`compare_live_stale_demo.png`（LIVE / STALE / 首次 DEMO 对照）。

## 4. 已知边界

- 物理 AI 键 GPIO7 仍无法自动按压；`VOICE_CMD 1/2/3/4` 同一状态机已由真机 RPC 与 host 测试覆盖。
- 本机仍没有可被设备麦克风识别的声学回放路径；设备麦克风采集由真机 QA 实测（增益后 peak 8316/rms 507.79），ASR→OpenCode prompt 闭环仍由注入 16 kHz clip 的真实 AgentWorker/Hex/OpenCode 测试覆盖（见 `docs/voice-input.md`）。
- Gateway 控制台窗口隐藏属于 Windows 侧兼容处理（官方 CLI 以 DETACHED_PROCESS 启动 Gateway 的行为未改 utils 子模块）；只在标题匹配 ESP-Iris runtime 时隐藏，不影响用户自己的终端。
- 需要重启/登录 Windows 才能完全验证自启动；本轮已通过实际执行 Startup VBS + supervisor 进程树 + `/api/health` `/api/service` 验证启动链路，未强制重启用户桌面。
- 电源/AOD 仍为 UI 预览；BURN/ETA 仍为连续 LIVE 推导估算，非官方 ETA。
