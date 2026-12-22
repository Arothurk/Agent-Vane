# v0.6 真机验证（LIVE 实时数据 + QA quick）

## 构建与安装
- 固件 `0.6.0`：应用 2,463,776 B；`.irisfw` 1,441,006 B，SHA-256 `d6dd2fdb64150e542bdd1638ad7043cdf58b577a5e848a5237fa4d9600920154`；构建 2.35 MiB；`system-update` op `f290c644-de69-4ea3-b624-bc621070da9a`，安装后 boot_id `6718848519544632136`，`healthy=true`。

## 真实 Host Bridge → 设备 LIVE 链路（手工实推）
- 命令：在 `bridge/` 运行
  `python -m av_bridge.push_device --source codex --file ../mock/snapshot_codex_pace.json --workspace D:\Mosaico\agent_vane_ws --project projects/token_dial --device-id 4553502d49524953010030eda0f4609e --json`
- 结果：`ok=true`，ESP-Iris `rpc.raw` service `0x2001` method `1` request 64B；响应 1B `0x00`（接受）；`live_codex.png` 实机画面显示：
  - 顶栏右侧 **`● LIVE`**（signal 绿色）
  - `CODEX · 5H`、**52%**、`EASE OFF`、`OUT ≈ 40m`、`RESET 03:11:59 → 23:38`、`WK 67%`（数据来自推送的 v2 快照，非 DEMO 模型）
- 15 秒无新包后：`live_expired_demo.png` 自动回退为 `● DEMO`（sync 青色）、`CLAUDE CODE · 5H`、64%、`CRUISE`、`RESET 02:13:10 → 22:40`、`WK 41%`；证明 LIVE freshness/fallback 工作正常。

## QA v0.6 quick（全自动）
- 命令：`python tools/qa_v06.py --device --quick --tag quick`
- 结果：**`ok=True`（255.11s，device=completed）**；7 张截图、35 次手势、4 次 raw-pointer 长按、78 次像素探针；Gateway 清理干净。
- 验证通过项：
  - `about_en`、`about_zh`：修复 v0.5 QA 导航 bug 后，ABOUT EN/ZH 分类/返回/横滑忽略全通过，`about.png`/`about_zh.png` 保存。
  - **`live_codex`**：顶栏 live 探针通过；`live_heartbeat.png` 多次心跳保持 LIVE；`live_expired_demo.png` 过期回退 DEMO（cyan topbar + NORMAL 64%）。
  - `final_main_en.png`：EN / DEMO / NORMAL / ACTIVE / USB / large=false / hub_row=0，安全区 `safety=True`。
- 证据：`../quick/summary.md`、`device_matrix.json`、`analysis.json`；手工截图在本目录 `live_codex.png`、`live_expired_demo.png`。

## 尚未自动/物理验证
- 触觉马达脉冲（`av_hw.c` → board haptic）未用传感器测量；需物理触感确认。
- BMI270 翻面 SLEEP/唤醒阈值（`az<=-0.70g` 0.8s）未物理翻面验证；Host 合成事件测试通过。
- 未运行完整 `qa_v06.py --device --host --tag final`（已在 v0.6 quick 覆盖 ABOUT/LIVE/关键屏；完整矩阵可在后续补跑）。
- BQ27220 电量、CO5300 AOD/亮度、AI 按键、ES8311 声音仍未接硬件（见 `evidence/polish-v0.6/hw/report.md`）。
- PWA/设备当前为 DEMO/EN/NORMAL/MAIN；固件真实数据收藏于 packet，未生成 Runway Log/NAND 日志。
