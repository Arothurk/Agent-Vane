# v0.8 真机验收（Direct Touch + 5H/WK/30D Lens + 2×3 HUB/PULSE）

- 版本：**0.8.0**；Vibe Mode 0.5.1；设备 `4553502d49524953010030eda0f4609e`。
- 构建：`game build --project projects/token_dial --target iris` → build_exit=0，2.36 MiB；`build/token_dial-system-update.irisfw` **1,451,953 B**，SHA-256 `faf10c3751443c2c94dd042aced8c47cd665dc84b01ef4e0b48f151943713917`；`build/iris-build-v0.8.log`、`build/host-sim-v0.8.log`（120 帧 PASS，`host_render_ms≈0.60`，`state_hash=069b0478`）。
- 安装：`iris system-update --bundle … --json` → ok=true，op `234599b0-7e95-45b1-912d-771dc989e142`；app `ota_0.bin` 2,480,272 B SHA-256 `976fdc6067ba239d4d172eeb7c1800f818c121a979703dc47f21febf1b8bfd5d`；日志 `device/system-update-v0.8.log`。
- QA：`python tools/qa_v08.py --device --tag final` → **status=completed / ok=True / 37 checks passed / 0 failed**（30 截图、31 手势；`real=True sample=False blocked=False`）。证据：
  - `final/device_matrix.json`、`final/summary.md`、`final/run.log`、`final/environment.json`、`final/snapshots/snapshot_opencode_t0.json`、`t1.json`
  - DEMO 交互：`main_demo_lens_wk.png`（41% / `3d03h`）、`main_demo_lens_30d.png`（71% / `27d00h`）、`detail_pulse_demo.png`（三窗口卡）、`detail_log_demo.png`、`main_demo_from_detail_wk.png`、`hub_demo.png`、`subpage_system_demo.png`、`about_demo.png`、`subpage_system_back.png`、`hub_back.png`、`main_demo_after_screens.png`、`main_demo_phase_pace.png`、`main_demo_provider_codex.png`、`main_demo_provider_opencode.png`、`main_demo_restored_claude.png`
  - REAL OpenCode LIVE：`live_opencode_lens0_t0.png`（5H 72%→环 73.7）、`live_opencode_lens_wk.png`（WK 35%→36.7）、`live_opencode_lens_30d.png`（30D 57%→58.3）、`live_opencode_lens0_back.png`、`live_detail_pulse.png`、`live_main_after_card.png`、`live_opencode_lens0_t1.png`；t0→t1 **17.55s**，3 轮心跳 ok，snapshot observed `11:56:57Z→11:57:12Z`、sequence `1→3`；`after_stop_demo.png`（停服 16.5s 后 DEMO 64%）、`final_main_demo.png`。
- 真机交互验证结果：直接点表盘进 DETAIL；点 LOG tab 切换（tab_green [0,0,3458]）；点 WK 卡片回 MAIN 并切到 WK lens；HUB 点 SYSTEM 磁贴直达子页；SYSTEM 点 About 行进 ABOUT；返回箭头 3 次 SUBPAGE→HUB→MAIN；DEMO 顶栏左区切 phase（PACE 黄 1643 像素）；provider 行点按 CODEX/OPENCODE/CLAUDE 循环；假数据/故障不涉及（全程真实 OpenCode 官方 usage）。
- 设备状态：安装后 boot_id（QA 前）`6882610043806324973`，QA 中 boot_id `13934412557926924560` 未重启；`crash_count` 由 `iris device-status` 确认为 0。当前驻留 `bridge/out/start_push_service.ps1` 常驻服务保持 `● LIVE`（见 `device/README.md`）。

## 相关文档/目标
- `docs/polish-v0.8.md`：问题批判、实现细节、验证、边界。
- `design/polish-v0.8/`：`v08_screens_sheet.png`、`compare_v07_vs_v08.png` 与 14 张 480 原图。
- `models`/`fixtures`：`fixtures/main_demo_en.png`、`fixtures/live_opencode_lens0.png` 供 `qa_v08 --self-test`（15/15）。
- 旧 `tools/qa_v07.py` 保留为 v0.7 历史 QA；v0.8 交互/布局以 `tools/qa_v08.py` 为准。
