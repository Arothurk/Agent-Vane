# v0.9 设备实拍 / 当前状态

- `main_demo_en.png`：安装 0.9.0 后首次重启的 DEMO 主屏（CLAUDE CODE / NORMAL / 5H / 65%，3 个 lens 指示点）。
- `system-update-v0.9.log`：`iris system-update` 安装日志（UTF-16；op `9d5ee8ac-ed1f-4428-8d2b-21d067c7175d`，accepted=true，succeeded）。
- `live_now.png`：重启后重新启动常驻 `push_service` 的真机状态（`● LIVE`，OPENCODE 5H 65% / WK 32%，boot `724652995907585398`）。
- `webui_cyan_no30d.png`：通过 WebUI `POST /api/prefs`（accent=CYAN、show_30d=false、default_lens=1）+ `POST /api/remote`（lens=1）后的真实 480 设备截图（CYAN 帽 + 2 个 lens 点 + WK 41% / 3d03h）。
- `webui_detail_log.png`：通过 WebUI `POST /api/remote`（detail tab=2 LOG）后的真实 LOG 页（CYAN 选中 tab，`NOT LIVE` 标识保持）。
- `prefs_after_restart.json`：WebUI SET 琥珀 → Reset Defaults → `iris restart --device-id` 后 `device-status` 与 `GET_PREFS`（24B AVC1 默认值），证明 NVS v2 跨重启持久化；`boot_id 498187941501973576 → 724652995907585398`、`crash_count=0`。
- 真实 QA/子页/主题/远程 RPC/LIVE 冒烟证据见 `../final/`（qa_v09 61/61）。

## 常驻服务（当前运行中）

- 启动：`powershell -NoProfile -ExecutionPolicy Bypass -File D:\Mosaico\token_dial\bridge\out\start_push_service.ps1`
- 日志：`D:\Mosaico\token_dial\bridge\out\push_service.log`；pid：`bridge\out\push_service.pid`（当前 36444）。
- 停止后设备约 15s 回落 `● DEMO`（安全默认）；下次心跳恢复 `● LIVE`。
- 注意：截图/QA 前先停止常驻服务并确认 Gateway idle；`qa_v09.py` 检测到 Gateway busy 会 `skipped-busy`，不会抢占或误杀外部服务。
