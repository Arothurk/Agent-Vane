# Token Dial v2.0 · 真机补充证据

设备 app `2.0.0` · boot `17919241495653182688` · `crash_count=0`

| 文件 | 说明 |
| --- | --- |
| `system-update-v2.0.log` | 最终 v2.0 官方 `mosaico.py iris system-update --bundle ... --json`（op `b84609f4-e1cb-432f-8318-6bd618686136`，release 2.0.0，app 2,627,088 B，boot 17919241495653182688） |
| `voice_capture_v2.json` | 增益后真机采集统计：bytes 42112 / chunks 21 / nonzero 90.13% / peak 8316 (-11.9 dBFS) / rms 507.79 / cleared true（原始 PCM 未入库） |
| `stale_retention_19s.png` / `stale_retention_22s.png` | 手动停推测试：保留最后 LIVE 97%，顶栏 STALE、虚线环、`STALE · 2Ns`、`AGE --`，无 DEMO 64% |
| `live_after_stale_recovery.png` | 解除 hold/服务恢复后 LIVE 恢复（98%） |
| `v2_swipe_left_wk.png` / `v2_swipe_left_30d.png` / `v2_swipe_right_wk.png` / `v2_swipe_right_5h.png` | 手动真机滑动方向验证（左=下一档/右=上一档） |
| `v2_agents_open.png` / `v2_main_after_agents.png` | AI 胶囊打开真实 AGENTS（4 行/STOP）与返回 MAIN |
| `v2_voice_overlay_sent.png` / `v2_voice_overlay_autohide.png` | 早期手动 overlay 截图（SENT/自动隐藏）；最终 19/19 QA 的截图见 `../final/` |
| `v2_live_main_5h.png` | 安装后 LIVE MAIN 手动截图 |

最终自动化 QA 截图与 JSON 在 `../final/`（`v2_main_live_5h.png`、`v2_swipe_left_wk.png`、`v2_swipe_left_30d.png`、`v2_swipe_right_wk.png`、`v2_swipe_right_5h.png`、`v2_detail_pulse.png`、`v2_agents_live.png`、`v2_stale_retention.png`、`v2_live_recovered.png`、`v2_overlay_baseline.png`、`v2_voice_overlay_sent.png`、`v2_voice_overlay_autohide.png` 等）。

说明：QA 不向任何用户 OpenCode 会话发送 prompt 或 STOP；语音采集在 `supervisor.hold` 暂停 push_service 期间完成，采集后立即 `AVS1 state=1/0` 清除 clip，再释放服务。
