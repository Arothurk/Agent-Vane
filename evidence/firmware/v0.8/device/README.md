# v0.8 设备手工/当前状态

- `main_demo_en.png`：安装 0.8.0 后首张 DEMO 主屏（64% / WK 41% · 3d03h / 三窗口指示点）。
- `system-update-v0.8.log`：安装日志（op `234599b0-7e95-45b1-912d-771dc989e142`）。
- `live_now.png`：重启常驻 `push_service` 后设备状态（真实 OpenCode `● LIVE`）；说明见下方。
- 真实/交互完整体验证据在 `../final/`（qa_v08 37/37 通过）。

## 常驻服务
- 启动：`powershell -NoProfile -ExecutionPolicy Bypass -File D:\Mosaico\token_dial\bridge\out\start_push_service.ps1`
- 日志：`D:\Mosaico\token_dial\bridge\out\push_service.log`；pid：`bridge\out\push_service.pid`。
- 停止后设备约 15s 回退 `● DEMO` 属设计行为；重新启动即可恢复 `● LIVE`。
- 注意：截图/QA 前需停止常驻服务并等待 Gateway idle；`qa_v08.py` 检测到 running Gateway 会 `skipped-busy`，不会抢占或杀其他进程。
