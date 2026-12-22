# Token Dial v0.8 · Direct Touch & Full-Screen Lens（实拍/对比）

2026-12-22 真机 `0.8.0` 实拍与 v0.7 对比。所有 PNG 来自 `evidence/firmware/v0.8/final/`（`qa_v08.py --device --tag final`：37/37 检查通过，真实 OpenCode 数据）。

## 文件

| 文件 | 内容 |
| --- | --- |
| `v08_screens_sheet.png` | 8 屏总览：MAIN DEMO 5H / LIVE 5H / LIVE WK / LIVE 30D / LIVE PULSE / HUB 磁贴 / SYSTEM 子页 / ABOUT |
| `compare_v07_vs_v08.png` | 左 v0.7 / 右 v0.8：MAIN（增加窗口指示点）、PULSE（2→3 窗口卡片）、HUB（列表→2×3 磁贴+图标） |
| `v08_main_demo_en_480.png` 等 | 各屏 480×480 原图：MAIN（DEMO 5H/WK/30D、LIVE 5H/WK/30D、t1）、DETAIL PULSE/LOG、HUB、SUBPAGE、ABOUT、停服回退 DEMO |

## 关键变化（对应“交互糟糕 + 屏幕没用满 + 实际功能不足”）

1. **直接点选**：MAIN 点表盘 → DETAIL；DETAIL 点 tab / 三窗口卡片（卡片点击回 MAIN 并切到该窗口）；HUB 点任意磁贴直达子页；SUBPAGE 点任意行直接选中并调整；非 MAIN 屏统一左上返回箭头（点击热区 `[24,84]×[26,68]`）。
2. **真实三窗口上屏**：主屏横滑左依次切换 `5H → WK → 30D`（provider 后缀/剩余%/弧长/RESET 紧凑倒计时/指示点同步变化）；真实 OpenCode 官方 `rolling/weekly/monthly` 三窗口分别映射 5H/WK/30D；`OUT —` 仍诚实表示暂无可靠 ETA。
3. **屏幕利用率/美学**：HUB 改 2×3 大磁贴（序号、6 个矢量图标、标题、摘要、选中呼吸/竖条）；PULSE 改三张横排窗口卡（各含剩余%、USED、进度条、RESET）填满下半屏；子页 4 行加大到 70px 高；统一顶栏返回箭头；LEDGER/LOG 在 LIVE 下明确 `NOT LIVE` 样例标识。
4. **保持**：v0.7 样图对齐主屏（白字+彩点、粗环、双语标签、白胶囊、AI 胶囊、无底部 hint）、真实 OpenCode 常驻心跳 `● LIVE`、15s 回退 `● DEMO`、NVS 偏好、触觉/IMU 路径。
