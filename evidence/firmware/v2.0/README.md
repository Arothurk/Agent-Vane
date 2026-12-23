# Token Dial v2.0 · Live Console — 真机与 Host 证据（2026-12-23）

设备 `4553502d49524953010030eda0f4609e` · app `2.0.0` · boot `17919241495653182688` · `firmware_mode=normal` · `crash_count=0`

## 1. 交付物

| 项 | 值 |
| --- | --- |
| 固件 bundle | `build/token_dial-system-update.irisfw` · 1,548,303 B · SHA-256 `1af7f4100107c748193c85ef05c5cf089e420e2d86abd9258c20a92193a05e65` |
| 构建日志 | `build/iris-build-v2-retry3.log`（exit 0，warnings 1，firmware 2.51 MiB） |
| 安装操作 | 官方 `mosaico.py iris system-update --bundle ... --device-id ... --json` · op `b84609f4-e1cb-432f-8318-6bd618686136` |
| 安装产物 | `ota_0.bin` 2,627,088 B · SHA-256 `a4c6c026e50ba58cb130fb8dfcbe32a7cc5b80b1165e75e590644ff116bbb3d0`；ELF SHA-256 `76ff1bf55bdaf9cbe90d462fc07d82dec327c77b7f03b5ae005075b9a9282dd3` |
| 设备 boot | `17919241495653182688`（前 `9995846427755484582`）；安装日志 `device/system-update-v2.0.log` |
| WebUI | `http://127.0.0.1:8791/` `/api/health` → `ok=true, version=2.0` |
| 源码快照 | `firmware/token_dial/`（含 `version.txt=2.0.0`） |

## 2. 真机 QA（`tools/qa_v20.py`）

`python tools/qa_v20.py` → **19/19 PASS**（`final/qa_v20.json`、`final/summary.md`、14 张 480×480 截图；13:09:25–13:11:40 +08）。

- **LIVE MAIN**：`TOKEN DIAL // OPENCODE` + LIVE 绿点；快照 `left {5H:97, WK:24, 30D:51}`；环探针 98.3 对应 97%；AI 胶囊 accent px 156（真实 4 会话、运行点）。
- **滑动**：左滑 5H→WK（ring 25.7 / dot 1）→30D（ring 52.7 / dot 2）；右滑 30D→WK→5H（dot 0）。滑动方向为“左=下一档、右=上一档”。
- **PULSE**：`pulse_probe.all_region_ok=true`（5H/WK/BURN/source/back pill 全通过）；返回胶囊回 MAIN LIVE。
- **AGENTS**：AGP1 count=4、rows_inked=4、STOP 可见；返回 MAIN 仍 LIVE。QA 全程不发送 STOP/prompt。
- **STALE 留存**：`supervisor.hold` + 停 push_service >18 s 后截图：topbar caution 点（caution=88、green=0、cyan=0），hero ink 3502，保留最后真实 97%（`STALE · 27s`、虚线环、AGE --）；**没有回退到 DEMO 的 65.7/64%**。解除 hold 后自动恢复 LIVE（ring 98.7 对应 97）。
- **语音增益**：`supervisor.hold` 下 `VOICE_CMD 1→1.5s→2`，AUD1 分块读取：`bytes=42112, chunks=21, nonzero_bytes=37957 (90.13%), peak=8316 (-11.9 dBFS), rms=507.79`；`AVS1 state=1→0` 清除确认 `voice_flags=0, voice_len=0`（v1.0 同流程无增益 peak 48/-56.7 dBFS）。不保存原始 PCM 到公开仓库。
- **语音叠加层自动隐藏**：发送 `AVS1 state=3` 后截图（`v2_voice_overlay_sent.png`），9.5s 后再次截图（`v2_voice_overlay_autohide.png`）；底部条带与基线差异 `17620 px → 0 px`，overlay 8s 自动收起。
- **最终状态**：驻留服务 running、`voice_flags & 2 == 0`、`action_seq=0`。

## 3. Host 验证

- `tools/verify_firmware.py` → **9/9 PASS**（`build/verify/`）：model_test 338 checks；host_sim 120 frames `state_hash=069b0478`；3 个 gesture replay 帧各异（tap `372a94d8acad` / swipe_left `9ec57854ce25` / swipe_right `c6eb1fd0d9db`）。
- `build/live-stale-host-test.c` → **29 checks, 0 failures**（`live-stale-host-test.log`）：fresh→stale 保留、`AV_PHASE_STALE`、`demo=false`、ETA -1、age 更新、新 LIVE 替换。
- `build/drag_preview_scenario.json` host sim 抓帧 `build/drag_preview_frame.png`：按住左拖 160 px 时 5H 左移、WK 从右侧滑入（`BeginMode2D` 图层预览）。
- Bridge 全量 `python -m unittest discover -s tests` → **294 tests OK**（新增 `test_host_supervisor.py` 7 tests、pending clip 启动处理测试；包含旧 286 基线）。
- `verify_ui_assets.py --runtime-dir ...` → exit 0，errors=0 warnings=6（3 个既有对比度提示、硬编码字面色、旧 secondary hint、1 个非烘焙 10px CJK 提示）。
- `verify_v06_contracts.py --strict --skip-ui-assets` → exit 0。
- 证据路径索引：
  - 截图/QA：`final/`
  - 安装与补充真机验证：`device/`（`system-update-v2.0.log`、`voice_capture_v2.json`、`stale_retention_19s.png`、`stale_retention_22s.png`、`live_after_stale_recovery.png` 等）
  - 构建/验证：`build/`（bundle、build logs、`verify/`、host harness、drag frame）
  - 设计总览：`design/polish-v2.0/`（`v20_screens_sheet.png`、`compare_live_stale_demo.png`、9 张 480 截图）

## 4. 主机可靠性 / 终端弹窗修复

- `bridge/av_bridge/host_supervisor.py` 常驻管理 WebUI + push_service；`Startup\TokenDialHost.vbs`（由 `bridge/scripts/register_startup.ps1` 生成）以隐藏 `python.exe` 启动 supervisor。
- Supervisor 子进程使用 `CREATE_NO_WINDOW` 隐藏控制台；每 0.25s 隐藏标题包含 `esp-mosaico\runtimes\esp-iris` 的 Gateway 控制台窗口（官方 CLI 用 `DETACHED_PROCESS` 启动 Gateway python.exe 导致的终端弹窗）。用户自己的 Windows Terminal 不受影响。
- 当前驻留进程：见 `bridge/out/host_supervisor_state.json` / `host_supervisor.pid`；`bridge/out/supervisor.hold` 存在于测试期间时暂停 push_service，测试结束已移除。
- 验证：实际执行 Startup VBS 后 supervisor 与两个子进程存活、`/api/health` 200、`/api/service` running、`/api/device` 2.0.0 online、`/api/agents` connected（5 real sessions）、`/api/screenshot` 200；桌面可见 console 窗口枚举为空（除用户自己的终端外未出现 esp-iris 窗口）。

## 5. 限制与未自动覆盖

- 物理 AI 键 GPIO7 的短按/长按/松手/5s 冻结仍需人工按压确认；状态机由 `VOICE_CMD` RPC、host 测试与 QA 覆盖。
- 本机没有可被设备麦克风拾取的声学回放路径；麦克风硬件采集和增益已真机实测，ASR→OpenCode prompt 闭环仍由注入 16 kHz clip 的真实 AgentWorker/Hex/临时会话测试（`evidence/firmware/v1.0/device/voice_pipeline_host_test.json`）覆盖；真实“开口说话→识别”需人工在有可用扬声器环境复核。
- 未强制重启用户 Windows 来实测登录自启；已通过执行 Startup VBS、验证进程树/接口完成启动链路验证。
- Gateway 控制台窗口隐藏是 host 侧兼容措施，未修改 `submodule/esp-mosaico-utils`。
- 主会话 `ses_d68057519ffdslOcSiIDsi6Qel` 未被 QA 发送 prompt 或打断；QA 仅读取 `/api/agents` 与 AGP1。
