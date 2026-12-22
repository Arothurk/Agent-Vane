# v0.7 sample-parity 实拍与对比（2026-12-22）

用户反馈真机与早期样图差距过大（“机上多了”）。本目录保存样图对齐后的真机实拍与新目标，代替 `design/polish-v0.7/` 旧版目标图/服务状态板中的旧视觉（旧板保留为历史设计研究）。

| 文件 | 内容 |
| --- | --- |
| `compare_v06_vs_v07.png` | 左：v0.6 真机 DEMO（底部多 `TAP: STATE · SWIPE: SOURCE`，绿字 `DEMO`、绿色 `%`/胶囊、无 AI/双语标签）；右：v0.7 真机 DEMO（样图对齐） |
| `actual_device_screens.png` | 新主屏三态：DEMO 64%/41%；真实 OpenCode LIVE 85%/40%（`OUT —`）；CODEX PACE mock 52%/67% |
| `actual_demo_main_en_480.png` | `evidence/firmware/v0.7/final/final_main_en.png` 原图 |
| `actual_live_opencode_t0_480.png` / `t1_480.png` | 真实 OpenCode 官方额度 `qa_v07 final` 两张 LIVE 截图（间隔 18.093s） |
| `actual_live_codex_pace_480.png` | mock CODEX PACE `fixtures/live_codex_mock.png`（状态配色验证） |
| `actual_live_now_480.png` | 常驻 `push_service` 运行中设备当前画面（`device/live_now.png`） |

`../target_main_live_opencode_en_480.png` 已替换为新版 62%/70% CRUISE LIVE 实拍（`fixtures/live_opencode_mock.png`，与 mock `snapshot_opencode_normal.json` 一致）。`target_main_live_opencode_zh_480.png`、`target_live_service_status.png`、`target_real_opencode_data_flow.png`、`target_opencode_live_vs_demo_compare.png` 仍是 v0.7a 预对齐设计板（图中顶栏绿字、底部 hint 等旧视觉仅作流程/时序说明）；视觉基线以本目录实拍与 `docs/polish-v0.7.md` §9 为准。
