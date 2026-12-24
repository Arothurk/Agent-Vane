# Token Dial v2.1 · 滑动性能 / 语音目标 / 美学回调（真机 + Host 证据，2026-12-24）

设备 `4553502d49524953010030eda0f4609e` · app `2.1.0` · boot `14024096356139893708` · `firmware_mode=normal` · `crash_count=0`

## 1. 交付物

| 项 | 值 |
| --- | --- |
| 固件 bundle | `build/token_dial-system-update.irisfw` · 1,550,488 B · SHA-256 `EB27BE9FBFA8DC3D819877516C23CC4B4AA50FF87EDE1D3D42158A26349A1F4E` |
| 构建日志 | `build/iris-build-v2.1-final.log`（exit 0，warnings 1，firmware 2.51 MiB） |
| 安装操作 | 官方 `mosaico.py iris system-update --bundle ... --device-id ... --json` · op `293d35ea-3160-4b1f-b288-7b4154027403` |
| 安装产物 | `ota_0.bin` 2,630,784 B · SHA-256 `235b1e055d927ec4c5ed5579eca145502c01661ade2f8d216780d112c50db05c`；ELF SHA-256 `e86086d7c79e981630e008fb8108f2a3561257ee1623f62f60de2ef428d2a036` |
| 设备 boot | 安装后 `10230634212444570600`（前 `1093939640686746930`）；重启 QA 后 `14024096356139893708` |
| 日志 | `device/system-update-v2.1-final.log`、`final/qa_v20-console.log`、`final/qa_v21-console.log` |
| 源码快照 | `firmware/token_dial/`（`version.txt=2.1.0`） |

> 历史开发构建 `build/iris-build-v2.1.log` / `device/system-update-v2.1.log`（bundle 1,548,608 B，op `23a0de79-…`）保留为 v2.1 迭代记录；最终以 `*-final.log` 与 `final/` 为准。

## 2. 真机 QA（`tools/qa_v20.py`，20/20 PASS）

`final/qa_v20.json`、`final/summary.md`、19 张 480×480 截图（13:42:13→13:44:40 +08）

- **LIVE MAIN**：`TOKEN DIAL // 01` + LIVE 绿点；快照 `left {5H:94, WK:21, 30D:49}`；环 95.7；AI 胶囊 accent px 108（运行指示）。
- **滑动**：左滑 5H→WK（ring 22.7 / dot 1）→30D（ring 51.0 / dot 2）；右滑 30D→WK（23.0）→5H（95.7 / dot 0）。
- **PULSE / AGENTS**：PULSE 区域全通过、返回 MAIN LIVE；AGP1 count=4、rows_inked=4、STOP 可见、返回 MAIN LIVE；未发 STOP/prompt。
- **STALE 与恢复**：hold >18s 保留 94% 读数（caution 点 88、green 0；无 fake DEMO）；release 后恢复 LIVE 95.7。
- **语音采集（+24 dB）**：`bytes=40576, chunks=20, nonzero_bytes=33649 (0.8293), peak=30776 (-0.5 dBFS), rms=390.89, clipped=0, gain_db=24, cleared=true`。
- **语音叠层自动隐藏**：SENT 与基线底部差异 `19805 px → 0 px`（9.5 s 后）。
- **最终状态**：驻留服务 running，`voice_flags=0`，`action_seq=0`。

## 3. 重启持久 STALE（`tools/qa_v21.py`，8/8 PASS）

`final/qa_v21.json`、`v21_*.png`

- 官方 `mosaico.py iris restart --device-id 4553502d49524953010030eda0f4609e` 返回 ok。
- boot `10230634212444570600 → 14024096356139893708`，app 仍 `2.1.0`，crash 0。
- 重启后主机未恢复期间：设备从 NVS 恢复最后读数 94% 并显示 STALE（caution 点，非 DEMO），lens 点仍在 5H。
- 恢复 push 服务后自动 LIVE（ring 95.7）。

## 4. 语音目标可见性证据（`design/polish-v2.1/`）

- `v21_01_main_live.png`：v1.0 参考美学恢复（真实 LIVE 94%）。
- `v21_02_agents_target.png`：AGENT DECK 卡片 `S1..S4` 槽位、底部 `TAP: SELECT · HOLD AI -> S1`。
- `v21_03_voice_sending_target.png`：`SENDING... / S1/4 / TO S1` + 目标会话标题位图。
- `v21_04_voice_sent_target_strip.png`：`SENT -> S1` + 转写 strip + 目标会话标题三行叠层。
- `v21_screens_sheet.png`：六格总览（含 STALE 与 host 滑动中帧）。
- `v21_swipe_settle_preview.png`：host sim 中 5H 滑出 / WK 滑入的过渡帧。

## 5. Host 验证

- `build/bridge-tests.log`：`python -m unittest discover -s tests` → **311 tests OK**。
- `build/verify/`：`verify_firmware.py` → **9/9 PASS**（model_test 338 checks；host_sim 120 帧 exit 0；tap/swipe_right/swipe_left 三组回放帧各异 `522ea907e7dd / 5284d9c0a122 / 7f21bba4df64`；build_artifact 指向历史 `evidence/firmware/build/*.irisfw`）。
- `build/verify_ui_assets.log` + `build/ui_assets/`：exit 0，errors=0，warnings=6（既有 CJK 10px/对比度提示/硬编码色/旧 hint）。
- `build/verify_v06_contracts.log` + `build/contracts/`：`--strict --skip-ui-assets` exit 0。
- `tools/qa_v20.py --self-test` 24/24；`tools/qa_v21.py --self-test` 10/10。
- Host 模拟：`game sim --headless --frames 6` → `state_hash=00548d06`，`host_render_ms≈0.71`；`game sim` 120 帧见 verify 输出。

## 6. 运行状态

- 常驻：`host_supervisor` + WebUI `127.0.0.1:8791`（version 2.1）+ `push_service`（`--raw-rpc`、`TOKEN_DIAL_LOCAL_USAGE=1`）；`bridge/out/supervisor.hold` 已清理。
- `/api/device`：online `2.1.0`，boot `14024096356139893708`，crash 0；`/api/agents` connected；`/api/voice` 可读。
- 证据目录：`build/`、`device/`、`final/`、`docs/polish-v2.1.md`、`evidence/release/v2.1-voice-target-swipe.json`、`design/polish-v2.1/`。
