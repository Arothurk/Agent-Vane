# v0.7 QA 自检 fixtures（设备实拍，仅用于 self-test / mock 流程）

这些截图来自 0.7.0 真机，但推送的是 `mock/snapshot_*.json` 样例（非真实账号数据），只用于 `tools/qa_v07.py --self-test` 与 mock 流程的像素探针校准，**不得当作真实 OpenCode 验收证据**。真实证据在 `../final/`。

| 文件 | 内容 | 对应快照/说明 |
| --- | --- | --- |
| `demo_main_en.png` | 真机 DEMO 主屏（新样图对齐样式，64% / 41% / `3d03h`） | 固件内置 DEMO；与 `../device/main_demo_en.png` 同源 |
| `live_opencode_mock.png` | 真机 LIVE `OPENCODE · 5H` 62% / `WK 70% · 3d03h` / `OUT ≈ 41m` / `CRUISE · 巡航` | `mock/snapshot_opencode_normal.json`（sequence 高序号单次推送，`sample` 路径之外的手工 fixture） |
| `live_codex_mock.png` | 真机 LIVE `CODEX · 5H` 52% / PACE / `EASE OFF` / `WK 67% · 3d03h` | `mock/snapshot_codex_pace.json` |

`qa_v07.py` 的 v0.7 探针常量已按新布局校准：环心 `(239.5,230)`、半径 `142..158`（64%→65.7%，62%→63.7%）；provider bbox `(170..310,111..127)`（CLAUDE 126px / OPENCODE 139px / CODEX 105px，由此区分来源）；周条动态发现 18px 段（y=419..429，DEMO 5 段、OpenCode 7 段、CODEX 7 段）；顶栏只统计彩色圆点（白字+彩点，LIVE green≈88、DEMO cyan≈88）。`qa_v07 --self-test` 44/44 通过。
