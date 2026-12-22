# v0.7 真机验收（真实 OpenCode LIVE + 样图对齐）

- 固件：`0.7.0`（Vibe Mode `0.5.1`），`.irisfw` 1,448,946 B，SHA-256 `e37fd934cd222739d10123484cf83e43ce5f2cb9b5af17b1a8d13971198f2b4e`；app 2,474,912 B，SHA-256 `fd5dd9ecafb43fed6618b45a18ddfd2f399b4c0c9ba77ed1757efe39d8674b81`；`system-update` operation `60089dd9-afda-4fb2-ac8c-0a8d27a3d984`；安装后 boot_id `7509161318742250515`、`crash_count=0`。
- 主屏样图对齐实拍：`main_demo_en.png`（DEMO，64% / 41% / `3d03h` / 无底部提示 / 白字+青点顶栏 / AI 胶囊）。
- 手工真实链路验证：`push_service --source opencode --interval 4 --max-ticks 8`（真实凭证、`sample=false`）跨 **29s** 保持 `● LIVE`：
  - `live_opencode_t0.png`：`● LIVE`、`OPENCODE · 5H`、86%、`LEFT · 剩余`、`OUT —`、`CRUISE · 巡航`、`RESET 04:24:42 → 22:42`、`WK 41% · 5d13h`、AI。
  - `live_opencode_t1.png`：间隔 29s 仍 `● LIVE`，倒计时递减为 `04:24:13 → 22:42`（同一次真实快照周期）。
  - `after_stop_demo.png`：停服 ~17s 后回退 `● DEMO`、`CLAUDE CODE 64%`、`OUT ≈ 23m`、`WK 41% · 3d03h`。
  - `live_now.png`：常驻 `bridge/out/start_push_service.ps1`（pid 写 `bridge/out/push_service.pid`，日志 `bridge/out/push_service.log`）启动后设备当前状态（85% / 40% / `5d13h` / `● LIVE`）。
- 正式 QA：`qa_v07.py --device --tag final` → `ok=true / real=True / sample=False`，t0→t1 间隔 **18.093s** 均 LIVE（provider 宽 139px，环扫弧 86.3/86.7 vs 期望 86.7，周条 4/10 vs 期望 4），停服回退 DEMO 通过，ABOUT EN 通过，最终 DEMO/EN/NORMAL/USB/large=false/hub_row=0。证据见 `../final/`。
- 自检样本：`../fixtures/README.md`（设备实拍 mock 62%/70% OpenCode 与 CODEX PACE，仅用于 `qa_v07 --self-test` / mock 流程，不作为真实数据证据）。
- 说明：`OUT —` 是因为官方 usage 端点未提供可靠 pace/ETA（`eta_minutes=null`）；不是渲染缺失。设备当前由常驻服务保持 LIVE；停止服务约 15s 后 DEMO 属设计行为。
