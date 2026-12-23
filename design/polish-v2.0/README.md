# Token Dial v2.0 · Live Console 设计证据

2026-12-23 · 设备 `2.0.0`（boot `17919241495653182688`）真机截图。

## 文件

| 文件 | 说明 |
| --- | --- |
| `v20_screens_sheet.png` | 9 格总览：LIVE MAIN（OPENCODE 97% / AI 4）、左滑 WK（24%）、左滑 30D（51%）、PULSE DETAIL LIVE、AGENTS 4 行真实会话、STALE 留存（97% 保留，虚线环）、LIVE 自动恢复、语音 SENT overlay、overlay 8s 自动隐藏 |
| `compare_live_stale_demo.png` | LIVE / STALE / 首次 DEMO 三态对照（DEMO 仅作为从未收到 LIVE 时的 host-sim 参考） |
| `v20_main_live_5h_480.png` | `TOKEN DIAL // OPENCODE`、LIVE 点、97% 环、`USED 3%`（无 ETA 时）、`AI 4` 胶囊（运行点 + accent 描边） |
| `v20_main_wk_480.png` / `v20_main_30d_480.png` | 左滑后的 WK / 30D lens |
| `v20_detail_pulse_480.png` | PULSE 详情（LIVE、source/ETA/卡区保持 v1.0 原型结构） |
| `v20_agents_live_480.png` | AGENTS 4 行真实 OpenCode 会话 + STOP |
| `v20_stale_retention_480.png` | 停推 >18s：`STALE` 警示点、虚线环、`STALE · 27s`、保留 97% |
| `v20_live_recovered_480.png` | 服务恢复后的 LIVE MAIN |
| `v20_voice_overlay_sent_480.png` / `v20_voice_overlay_autohide_480.png` | SENT 叠加层与 8s 自动隐藏后 |

## 对应实现

- 设计/计划：`docs/superpowers/specs/2026-12-23-token-dial-v2-live-console-design.md`、`docs/superpowers/plans/2026-12-23-token-dial-v2.md`
- 说明：`docs/polish-v2.0.md`、`docs/voice-input.md`
- 自动化 QA：`tools/qa_v20.py` → `evidence/firmware/v2.0/final/qa_v20.json`（19/19 PASS）
- 手动/额外真机证据：`evidence/firmware/v2.0/device/`
