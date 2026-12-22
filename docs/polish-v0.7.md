# Token Dial v0.7 · 真实 OpenCode 额度上线 · 设计目标、交互与协议审计（OC5）

> 日期：2026-12-22 · 角色：OC5（Design & Operational Guide）· 主题：**真实 OpenCode 上线（Real OpenCode Live）**
> 只写范围：`token_dial/design/polish-v0.7/**`、`token_dial/docs/polish-v0.7.md`、`token_dial/docs/real-opencode-live.md`；**未修改**固件/工具/证据/其他文档，未联网/未触碰设备/未刷机/未运行共享 build，未 git commit。
> 依据：`projects/token_dial/POLISH_V0.7.md`、`docs/polish-v0.6.md`、`design/polish-v0.6/render_targets_v06.py`、`docs/DECISIONS.md` D12、`firmware/token_dial/components/app_game_runtime/av_theme.h`、`av_ui_cjk_strings.txt`（119 行，SHA-256 `bee7ca62580c2c42e0270dc48ff0c89a1b6d7cb27827b50b99ec58a00ac34f06`）、v0.6 实机证据（`evidence/firmware/v0.6/device/live_codex.png`、`live_expired_demo.png`、`evidence/firmware/v0.6/quick/about.png` 与 `quick/summary.md`），以及只读核对并行落盘的 OC1/OC2 实现 `bridge/av_bridge/opencode_live.py`、`push_service.py` 与脱敏实探 `evidence/polish-v0.7/opencode-live/real-probe.json`。
> **声明**：本文与目标图是 v0.7 的**离线设计基准与审计**，不是 v0.7 实机验收。最终以主代理整合（版本 0.7.0、OC3 顶栏呼吸、OC4 `tools/qa_v07.py`）后的设备截图/探针为准。目标图中的 OPENCODE 数据 `62% / CRUISE / OUT ≈ 41m / RESET 03:05:08 → 23:31 / WK 70% / MON 00:00` 取自 `mock/snapshot_opencode_normal.json`（官方窗口样例）；真实账号数值随时间变化（见 §3.2 实探摘要），QA 应校验推送包/快照字段与 LIVE/DEMO 语义，而非逐值等于目标图。

---

## 0. 交付物清单

| 文件（均在 `design/polish-v0.7/`，除文档外） | 尺寸 | 说明 |
| --- | --- | --- |
| `render_targets_v07.py` | — | 可重复渲染/审计/指标脚本：`sys.dont_write_bytecode=True` 后只读复用 `design/polish-v0.6/render_targets_v06.py`（进而复用 v0.5/v0.4 的 SDF 覆盖图元、渐变/顶缘高光/柔光与 FreeType 1:1 AA；Rajdhani SemiBold/Bold、JetBrains Mono Medium、Noto Sans SC VF `wght=500`）。只写 `design/polish-v0.7/`。 |
| `target_main_live_opencode_en_480.png` | 480×480 | **MAIN LIVE OPENCODE（EN）**：顶栏 `● LIVE`（signal `#C7FF3A`，圆点呼吸示意：峰值圆点 + 1 px 低 alpha 目标提示环）；`OPENCODE · 5H` / `62%`（signal `%`）/ `LEFT` / `OUT ≈ 41m` / `CRUISE`（signal 描边章）/ `RESET 03:05:08 → 23:31` / `WK 70% · MON 00:00`；hint `TAP: STATE · SWIPE: SOURCE`。 |
| `target_main_live_opencode_zh_480.png` | 480×480 | **MAIN LIVE OPENCODE（ZH）**：顶栏 `● LIVE`；`OPENCODE · 5H` / `62%` / `剩余` / `预计 ≈ 41 分` / `CRUISE` / `重置 03:05:08 → 23:31` / `周 [10 段条] 70% · 周一 00:00`；hint `点击状态 · 横滑来源`；全部中文来自 `av_ui_cjk_strings.txt`。 |
| `target_live_service_status.png` | 1600×1040 | **运维视角**：`push_service --source opencode --interval 4` 终端日志示意（`ts/source/seq/provider/state/hero/week/sent/error`，字段名与实际 `format_log_line` 一致）、4 张健康卡（INTERVAL/SEQUENCE/COLLECT FAIL/RPC FAIL）、设备 480 帧（`● LIVE` 呼吸说明 + 数据 + freshness）、心跳→15 s 过期→`● DEMO` 时间线、安全边界（凭证只留主机）。 |
| `target_real_opencode_data_flow.png` | 1600×1160 | **真实 OpenCode 数据流/时序图**：本机 OpenCode 官方 usage API（Cookie/凭证留主机）→ `opencode_live.py` → v2 snapshot（OPENCODE / rolling 5H / weekly WK / monthly 30D / official）→ `push_service` 每 4 s 心跳 + 单调 sequence → `push_device` AVL1 64 B → `mosaico.py iris rpc 0x2001/1` → ESP-Iris USB → `av_live`（15 s fresh）→ runtime LIVE 视图 + 顶栏 `● LIVE`（呼吸）→ 超时 `● DEMO`；标注 `opencode stats` 仅本地估算绝不入主环；序列/丢包/失败不伪造。 |
| `target_opencode_live_vs_demo_compare.png` | 1620×960 | **OPENCODE LIVE vs DEMO 对比图**：并排 480×480（左 DEMO `CLAUDE CODE/NORMAL/64%/CRUISE`，右 LIVE `OPENCODE/NORMAL/62%/CRUISE`），顶栏高亮框 + 3× NEAREST 放大、呼吸圆点条（alpha 204/230/255）、数据差异表、来源与回退条件。 |
| `layout-audit.json` | — | 3 个 480 屏（`main_live_opencode_en`、`main_live_opencode_zh` + 辅助 `main_demo_en`）逐文本 ink bbox/字体/字号/颜色/对比度/环带避让/顶栏像素探针/CJK 白名单/呼吸规格审计；3 张标注图文本越界/重叠/字号/对比度/CJK 审计；`summary` 汇总。 |
| `current-vs-target.json` | — | v0.6 实机截图（只读：`live_codex`、`live_expired_demo`、`about`、`final_main_en`、`live_heartbeat`）vs v0.7 目标图指标（颜色数/非黑占比/亮度/边缘平滑/off-palette）+ 对比度对（LIVE 绿/DEMO 青/呼吸最小 alpha/常规 token）。 |
| `docs/polish-v0.7.md` | — | 本文：v0.7 主题、对 v0.6 实机批判、视觉/交互规格、数据协议/sequence/15 s freshness/回退、硬件/隐私边界、审计结果与偏差。 |
| `docs/real-opencode-live.md` | — | 操作手册：为什么曾显示 DEMO、前置凭证、运行步骤/PowerShell 后台常驻/开机自启建议、停止后 15 s 回 DEMO、故障排查表、验证命令、隐私/安全边界。 |

**复现**：在 `token_dial/` 下运行 `python design/polish-v0.7/render_targets_v07.py`（数秒；无网络/无时间戳/无随机数；导入 v0.6/v0.5/v0.4 前禁用字节码，不在旧目录留 `__pycache__`）。连续两次运行 7 个产物（5 PNG + 2 JSON；脚本本身不计）SHA-256 完全一致：

| 产物 | SHA-256 |
| --- | --- |
| `target_main_live_opencode_en_480.png` | `1e6b43e6bb4ed2cb473bf3a9af312dd731be4fab20defb360e28f802342a442b` |
| `target_main_live_opencode_zh_480.png` | `c6dce6ca74f5f2c2e6a3b1a6a371059d56511163648700524582e505ba93417e` |
| `target_live_service_status.png` | `340c5867db5d4467ae3e9f95bdd96247756a279ae9b04d4e586eac054be72cd6` |
| `target_real_opencode_data_flow.png` | `0b8c2efa3412f08ebca2b5372f0c11aaf8ac6d6973e019fbee00e85c12dae880` |
| `target_opencode_live_vs_demo_compare.png` | `d964ca5df76d1d88626f7a23bc5f6fb9a530465e177885776ddc9930ebefbec2` |
| `layout-audit.json` | `48eac37ea394b48b0b0ba29790d67a903087eb7cbf543808e5ea1c2cf88c4c25` |
| `current-vs-target.json` | `2813f436787a4793faeb799291e2b05a9c4b96c7dcacb3c4bfb758312c3e61da` |

---

## 1. v0.7 主题与对 v0.6 实机的批判

### 1.1 v0.6 证据口径（只读复核）

- `evidence/firmware/v0.6/device/live_codex.png`：单次 `python -m av_bridge.push_device --source codex --file ../mock/snapshot_codex_pace.json ... --json` 推送后，设备顶栏 `● LIVE`（signal 绿），显示 `CODEX · 5H` / `52%` / `EASE OFF`（caution）/ `OUT ≈ 40m` / `RESET 03:11:59 → 23:38` / `WK 67%`；RPC `0x2001/1` 返回 1 B `0x00`（接受）。
- `evidence/firmware/v0.6/device/live_expired_demo.png`：同一份 v0.6 实机在 **15 秒无新包** 后自动回退：顶栏 `● DEMO`（sync 青），`CLAUDE CODE · 5H` / `64%` / `CRUISE` / `OUT ≈ 23m` / `RESET 02:13:10 → 22:40` / `WK 41%`。这证明 freshness/回退按设计工作，但同时也说明：**没有常驻心跳时，设备必然在 15 s 后回到 DEMO**。
- `evidence/firmware/v0.6/quick/about.png`：ABOUT 画面顶栏为 `● DEMO`（此时无 live 包），`QUOTA HERE. / CREDENTIALS STAY HOME.` 与 `GESTURE GUIDE` 正常；`quick/summary.md`：`live_codex`、`live_heartbeat`（短时 `--repeat`）、`live_expiry`（`wait=15.72s` → `restored_demo=True`）全部通过，但整个流程是 QA 驱动的临时推送，不是用户日常状态。
- v0.6 实机能力边界（`docs/polish-v0.6.md` §4）：只有 `push_device.py` 读取 `bridge/out/snapshot_<source>.json`（缺失回落 mock）做 64 B 打包；`av_bridge.live` 仅读本机 payload 文件/stdin，**不联网、不读凭证、不采集 OpenCode 官方额度**；`bridge/out/snapshot_opencode.json` 只是 mock 样例的副本；没有常驻推送服务。

### 1.2 为什么设备曾显示 DEMO（根因）

| # | 根因 | 证据/机制 | v0.7 解决 |
| --- | --- | --- | --- |
| 1 | 设备 live freshness 只有 15 s | `av_live_get_view`：`(tick - rx_tick) <= 450`（450 / 30 Hz = 15 s）；超时立即回退内置 DEMO 模型 + `● DEMO` | 常驻 `push_service --source opencode --interval 4` 每轮推送，间隔 4 s ≪ 15 s（可容忍 ~3 次失败） |
| 2 | v0.6 只有单次 `push_device --once`（或 QA 临时 `--repeat`），无常驻进程 | 单包只续 15 s；手动推送后无人续包 | 新增 `bridge/av_bridge/push_service.py`（常驻心跳、失败不崩、Ctrl-C 干净退出、可选后台/计划任务） |
| 3 | 重复独立 `--once` 会被设备拒绝（`0x01`） | `av_live` 要求 `sequence` 严格递增（`>`）；`push_device` 每次从 snapshot sequence 起（如 103），重复独立调用同/低序号被拒 | `push_service` 跨进程单调 sequence：`max(state+1, in_memory+1, snapshot.sequence, epoch_s)`，状态文件 `bridge/out/.push_sequence.json` 原子写；每次发送尝试都消耗序号 |
| 4 | v0.6 没有真实 OpenCode 官方额度采集 | `live.py` 只读本地 `opencode_go_usage.json`/stdin；不联网、不读凭证；`opencode stats` 只是本地估算（`local_estimate_only`） | 新增 `bridge/av_bridge/opencode_live.py`：只读本机 OpenCode 凭证 → `GET https://opencode.ai/inference/go/v1/usage`（或本机 `/api/experimental/usage/limits`）→ v2 snapshot（`source=official`、`raw_source=opencode_go.usage`）；失败固定错误码、不写假快照 |
| 5 | DEMO 是安全默认（无新鲜包必须显示样例） | 开机/断链/拒绝/过期都回 DEMO；`ui.live` 不持久化 | 保留该安全默认；只有真实官方快照被接受且 ≤15 s 才 `● LIVE`；`opencode stats` 绝不进主环；采集失败不推送假数据 |
| 6 | 顶栏 LIVE 静态，和 DEMO 只差颜色/文字 | v0.6 `● LIVE` 圆点与文字均静态；长时间看与 DEMO 的“活跃感”接近 | v0.7 给 LIVE 圆点加极轻呼吸（60 ticks = 2.0 s，alpha 204..255；文字满 alpha；`reduce_motion` 静止；DEMO 静止） |

### 1.3 批判与 v0.7 提升点

| # | v0.6 现状/问题 | v0.7 提升 |
| --- | --- | --- |
| 1 | 用户打开设备看到 `● DEMO`：v0.6 只证明了“能推一次 LIVE”，没有“持续 LIVE”的运行形态 | 常驻 `push_service`（默认 `--source opencode --interval 4`）+ 跨进程单调 sequence + 失败不伪造；运行手册给出 PowerShell 后台常驻与任务计划建议 |
| 2 | OpenCode 只有 mock/本地 payload，无真实官方额度链路 | `opencode_live.py` 真实采集 OpenCode Go 官方 usage（`rolling/weekly/monthly` → 5H/WK/30D，`percent`=已用）；凭证只留主机；脱敏实探已 HTTP 200 拿到三窗口（`evidence/polish-v0.7/opencode-live/real-probe.json`） |
| 3 | `opencode stats` 易被误当额度 | 明确隔离：只经 `collect_local_estimate()` 进 LEDGER/估算；`live.py`/`opencode_live.py` 对 stats 结构报 `local_estimate_only`；绝不生成官方窗口/剩余%/主环 |
| 4 | LIVE/DEMO 顶栏只差颜色与文字，LIVE 无“正在心跳”的微动效 | LIVE 圆点极轻呼吸（2.0 s 周期，204..255）；LIVE 文字保持满 alpha（17.79:1）；`reduce_motion` 静止；DEMO 静止；几何/宽度完全不变（43 px，无 reflow） |
| 5 | 没有 OPENCODE 的 EN/ZH 目标与 LIVE 数据样例 | 新增 `target_main_live_opencode_en_480.png` / `_zh_480.png`（62% NORMAL CRUISE / 41m / 03:05:08→23:31 / WK 70% / MON 00:00；中文全部来自 119 行字表） |
| 6 | 运维/故障时用户不知道“服务是否在跑、为什么回 DEMO” | 新增服务状态图（日志字段/健康卡/时间线/安全边界）、数据流时序图、LIVE vs DEMO 对比图与中文操作手册 `docs/real-opencode-live.md` |
| 7 | 数据来源可信标识弱（CODEX 样例与真实 CODE 快照肉眼难分） | 目标/对比/流程/手册统一标明：`● LIVE` = 15 s 内被设备接受的 **official** OpenCode Go 快照（`source=official`、`raw_source=opencode_go.usage`）；DEMO = 内置样例；`opencode stats` = 本地估算仅 LEDGER |

### 1.4 定量对照（`current-vs-target.json`，同一指标口径）

| 截图/目标 | 唯一色数 | 非黑占比 | luma 均值 | 平滑边 ≤7 | 强边 ≥32 | off-palette |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.6 实机 `device/live_codex.png`（LIVE CODEX 52%） | 488 | 13.63% | 19.07 | 14.82% | 60.79% | 1.07% |
| v0.6 实机 `device/live_expired_demo.png`（DEMO） | 501 | 13.84% | 20.21 | 14.03% | 63.01% | 1.03% |
| v0.6 实机 `quick/about.png`（DEMO） | 289 | 58.58% | 18.20 | 11.99% | 55.65% | 1.09% |
| v0.6 实机 `quick/final_main_en.png`（DEMO） | 502 | 13.85% | 20.24 | 14.00% | 63.08% | 1.03% |
| v0.6 实机 `quick/live_heartbeat.png`（LIVE） | 481 | 13.61% | 19.06 | 14.47% | 61.24% | 1.03% |
| **v0.7 目标 `main_live_opencode_en`** | **1498** | **13.89%** | **20.53** | **20.37%** | **58.68%** | **0.93%** |
| **v0.7 目标 `main_live_opencode_zh`** | **1510** | **13.86%** | **20.42** | **20.15%** | **59.38%** | **0.94%** |
| v0.7 辅助 `main_demo_en`（对比图左） | 1610 | 13.94% | 20.24 | 19.96% | 58.95% | 0.93% |
| v0.7 标注 `target_live_service_status` | 3678 | 88.08% | 21.31 | 11.85% | 62.78% | 1.28% |
| v0.7 标注 `target_real_opencode_data_flow` | 1923 | 100.00% | 23.62 | 11.47% | 58.49% | 0.77% |
| v0.7 标注 `target_opencode_live_vs_demo_compare` | 3236 | 72.18% | 19.71 | 11.96% | 65.69% | 1.03% |

读法：v0.6 实机（约 480–500 色、平滑边 ~14%）仍比目标图（~1500 色、平滑边 ~20%）更平；v0.7 目标图继续沿用 v0.5/v0.6 目标视觉语言（便于新 OPENCODE LIVE 状态的对照），**不要求实机逐像素复刻目标**——硬约束是安全区/字号/对比度/CJK 白名单/顶栏 LIVE 几何与呼吸语义/LIVE-DEMO 数据来源语义不回归。

---

## 2. v0.7 视觉与交互规格

### 2.1 颜色/材质 token

不新增 `av_theme.h` 常量；复用 v0.5/v0.6 材质配方与语义色：

| Token | Hex | v0.7 用途 |
| --- | --- | --- |
| `void` | `#000000` | AMOLED 纯黑底；SLEEP 帧唯一颜色 |
| `signal` | `#C7FF3A` | **`● LIVE` 圆点（呼吸 204..255）+ 文字（满 alpha）**；NORMAL `%` 与 `CRUISE` 描边章；主环信号帽；`opencode stats` 隔离警示边框之外的 LIVE 语义 |
| `sync` | `#4DE8FF` | **`● DEMO` 圆点+文字（静止）**；回退/超时路径；USB/传输标注 |
| `caution` | `#FFC400` | PACE/EASE OFF、WARN80、安全边界/失败警示标题（数据流图 `opencode stats` 隔离、状态图安全边界、对比图回退注记） |
| `bone` / `ash` / `track` / `divider` | `#F0EEE4` / `#8A8F98` / `#2A2E35` / `#272B32` | 主文字/次级文字/描边/分隔（同 v0.5/v0.6） |

### 2.2 顶栏规格（MAIN / DETAIL / HUB / ABOUT 共用）

| 项 | `● LIVE`（v0.7） | `● DEMO`（v0.7） |
| --- | --- | --- |
| 文字标签 | `LIVE`（4 字符） | `DEMO`（4 字符） |
| 颜色（圆点 + 文字同色） | `AV_COL_SIGNAL` `#C7FF3A` | `AV_COL_SYNC` `#4DE8FF` |
| 字体/字号/字距 | `AV_FACE_MONO` 16 px，tracking 1 | 同左 |
| 位置 | y_top=40；布局右缘 x=446（text_x=403，宽 43 px） | 同左（text_x=403，宽 43 px） |
| 圆点 | 半径 4.5 px（直径 9 px），圆心 `(391.5, 51.0)`；与文字左缘间距 11.5 px | 同左 |
| 目标图 ink bbox | 文字 `[405,45,445,57]`；圆点 `[387,46.5,396,55.5]` | 文字 `[404,45,445,57]`；圆点 `[387,46.5,396,55.5]` |
| 左标题 | `TOKEN DIAL // 01` Mono 16 tr1 bone x=34, y_top=40，ink `[34,44,208,59]` | 同左 |
| 对比度（on void） | **17.79:1**（文字满 alpha）；圆点峰值 17.79:1；呼吸最低 alpha 204（0.80）混合色 `(159,204,46)` = **11.15:1**（均 ≥4.5 ✅） | **14.30:1**（静止 ✅） |
| 动效 | **仅圆点呼吸**：三角波 alpha `204..255`，周期 **60 ticks = 2.0 s @30 Hz**；**LIVE 文字保持满 alpha（255）**；`ui->reduce_motion=true` → **静止满 alpha**（圆点 255、文字 255）；不新增柔光/外环/位移 | **静止**（永不呼吸） |
| 目标图静态帧 | 峰值帧（圆点 255 + 文字 255）；另加 1 px、alpha 0.22、r=7.0 的**目标提示环**仅用于在静态图示意呼吸包络（**target-only**，固件不画该环；见 §7） | 静态 |
| 约束 | 不加大柔光/外环（避免与主峰争抢、保持 AMOLED 省电）；LIVE/DEMO 不只是颜色差异（文字不同 + 圆点 + 颜色 + LIVE 呼吸）；`ui==NULL` 默认 DEMO；`ui.live` 每帧派生、不写 NVS | 同左 |

- 四屏（`av_main_screen.c` / `av_detail_screen.c` / `av_hub_screen.c` / `av_about_view.c`）统一 `ui->live ? "LIVE" : "DEMO"` 与 `signal/sync`，右缘/字号/位置与 v0.5/v0.6 一致（OC3 实现，最终以设备 QA 截图像素探针为准）；SUBPAGE 无顶栏。
- `LIVE` 与 `DEMO` 宽度同为 43 px → 状态切换无布局位移；呼吸只改变 9 px 圆点 alpha，不改变几何/文字对比度，**不破坏 v0.6 QA 的 live green / demo cyan 顶栏像素探针**（LIVE 文字始终满 alpha signal，圆点在最低 alpha 仍为绿色 `(159,204,46)`）。
- 目标图像素探针（`layout-audit.json` `v07.topbar_pixel_probe`，区域 local `[376,36,456,66]`）：EN/ZH LIVE 绿像素 158 / 青像素 0；DEMO 青像素 178 / 绿像素 0。

### 2.3 MAIN LIVE OPENCODE（EN）目标（`target_main_live_opencode_en_480.png`）

| 元素 | 文案/值 | 字体/字号 | 颜色/位置 | ink bbox |
| --- | --- | --- | --- | --- |
| 顶栏 | `TOKEN DIAL // 01` / `● LIVE` | Mono 16 tr1 | bone / **signal** | `[34,44,208,59]` / LIVE `[405,45,445,57]` |
| Provider | `OPENCODE · 5H` | Mono 16 tr1 | ash，cx=240，cy=117.5 | `[170,111,310,123]` |
| 圆环 | 62% → 活动弧 186°（120°→306°） | R146 W16 300°；信号帽 r9 | 弧 bone、轨 track、帽 signal + halo（v0.5 正常配方） | — |
| Hero 数字 | `62` | Bold 112 | bone，ink top 145 | `[169,145,274,218]` |
| Hero `%` | `%` | Bold 40 | **signal**（NORMAL 风格），底对齐 218 | `[288,192,314,218]` |
| 余量标签 | `LEFT` | Mono 14 tr1 | ash，居中 cy=230.5 | `[223,225,257,235]` |
| ETA | `OUT ≈ 41m` | Display 30 | 前缀 ash；值 bone（NORMAL） | `[177,247,223,266]` / `[232,247,301,266]` |
| 状态章 | `CRUISE`（w=124,h=36, y=273..309） | Bold 20 tr1 | 2 px signal 描边 + signal 字 + 章渐变/高光（outline_signal） | 字 `[209,284,271,297]`；盒 `[178,273,302,309]` |
| 重置行 | `RESET 03:05:08 → 23:31` | Display 24；矢量箭头 22×14 | 标签 ash；时间/目标 bone | 行 x=119..362，cy=362 |
| 周行 | `WK` + 10 段条 70% + `70% · MON 00:00` | Mono 14 / Mono 16 tr1 | 条 track+bone；点 ash；值 bone | 行 x=35.5..444.5，cy=404 |
| Hint | `TAP: STATE · SWIPE: SOURCE` | Mono 12 tr1 | ash，居中 y_top=442 | `[136,446,343,455]` |

- 环带避让：`text_ring_overlap_px = 0`；章内缩通过；安全区/无重叠/对比度通过；最低对比度 6.46（ash on void）；章内 `CRUISE` 对比度 15.35。
- **示意数据说明**：`62% / OUT ≈ 41m / 03:05:08 → 23:31 / WK 70% / MON 00:00` 取自 `mock/snapshot_opencode_normal.json`（`windows`：5H used 38→left 62；WK used 30→left 70；30D used 24→left 76；`master_window_id=five_hour`；`pace.eta_minutes=41`、`pace.status=cruise`；`state=normal`），用于展示 NORMAL/CRUISE 的真实 OpenCode 官方窗口视觉。真实账号数值以推送包为准（见 §3.2）。

### 2.4 MAIN LIVE OPENCODE（ZH）目标（`target_main_live_opencode_zh_480.png`）

| 元素 | 文案/值 | 字体/字号 | 颜色/位置 | ink bbox |
| --- | --- | --- | --- | --- |
| 顶栏 | `TOKEN DIAL // 01` / `● LIVE` | Mono 16 tr1 | bone / **signal** | `[34,44,208,59]` / LIVE `[405,45,445,57]` |
| Provider | `OPENCODE · 5H` | Mono 16 tr1 | ash，cx=240，cy=117.5 | `[170,111,310,123]` |
| 圆环/Hero | 62% / `62` / `%` | 同 EN | `%` signal | `[169,145,274,218]` / `[288,192,314,218]` |
| 余量标签 | `剩余` | CJK 14，tracking 2 | ash，cy=230.5 | `[225,224,255,237]` |
| ETA | `预计` + `≈ 41` + `分` | CJK 18 / Display 30 / CJK 20 | ash / bone / bone | `[182,248,218,265]` / `[228,247,273,266]` / `[278,247,298,267]` |
| 状态章 | `CRUISE` | Bold 20 tr1 | signal 描边章（同 EN） | 字 `[209,284,271,297]` |
| 重置行 | `重置` + `03:05:08` + 箭头 + `23:31` | CJK 20 / Display 24 | ash / bone | 行 x=129..352，cy=362 |
| 周行 | `周` + 10 段条 70% + `70% · 周一 00:00` | CJK 14 / Mono 16 / CJK 14 | 条 track+bone；标签 ash；值 bone | 行 x=39..441，cy=404 |
| Hint | `点击状态 · 横滑来源` | CJK 13 | ash，居中 y_top=442 | `[178,443,301,457]` |

- CJK 白名单：目标中实际使用的中文串为 `剩余 / 预计 / 分 / 重置 / 周 / 周一 / 点击状态 / 横滑来源`（`layout-audit.json` `summary.cjk_used_in_v07_targets`），全部逐字/逐串命中 `av_ui_cjk_strings.txt`（119 行，SHA-256 见文首）；`·` 为字表允许符号；无新增中文字符/串。
- ZH 目标最小字号 13 px（hint CJK 13；其余 ≥14），最低对比度 6.46；`OPENCODE · 5H`、`CRUISE`、数字/时钟保持 Latin 字体（与 v0.5 ZH 主屏一致，固件 `av_main_screen.c` 同样如此）。

### 2.5 运维视角：服务状态图（`target_live_service_status.png`，1600×1040）

- **左侧服务日志（示意格式，字段名与实际 `format_log_line` 一致）**：命令 `python -m av_bridge.push_service --source opencode --interval 4 --project projects/token_dial --workspace D:\Mosaico\agent_vane_ws --device-id 4553502d49524953010030eda0f4609e`；逐轮日志 `ts source=opencode seq=104 provider=opencode state=normal hero=62 week=70 sent=ok`；含一轮 `sent=error error=rate_limited`（不推送假数据）与 `^C interrupted (exit 0)` 后 15 s 回 DEMO 的示意。实际 `ts` 为完整 ISO-8601 UTC；`--json` 每轮输出一行 NDJSON（字段 `tick/ts/ok/sent/source/sequence/provider/state/hero_left_pct/week_left_pct/sample/origin/status/error/observed_unix/fallback_error/state_saved/final`）。
- **4 张健康卡**：`INTERVAL 4 s`（≤15 s freshness，~3 beats/window）、`SEQUENCE strict up`（state file + time fallback，restart safe）、`COLLECT FAIL no send`（固定错误码，never fake 0%/sample）、`RPC FAIL retry`（下一轮重试、不崩、只记 ok/error）。
- **右侧设备帧**：480 帧 + 顶栏 `● LIVE` 呼吸说明（`signal #C7FF3A`、17.79:1、文字满 alpha、圆点 204..255、60 ticks=2.0 s、`reduce_motion` 静止满 alpha、DEMO 静止）+ 数据（`OPENCODE · 5H`、`62% NORMAL`、`CRUISE`、`OUT ≈ 41m`、`WK 70% · MON 00:00`、`seq 104..110 ok`、`source official`）+ freshness（450 ticks @30 Hz = 15 s；no packet >15 s → `● DEMO`）+ 说明（设备不访问 OpenCode/网络，只收 64 B USB 包）。
- **底部时间线**：`t=0,4,8,12,16,20,24 s` 七个绿色包（seq 104..110）→ `t=24 s` 停止（Ctrl-C）→ 新鲜窗口延续到 `t=39 s`（最后包 + 15 s，虚线）→ `t=39 s` 起青色 `● DEMO`；注记：每 4 s 一包、15 s 容忍 ~3 次丢拍；采集失败（401/403/429/network）固定错误码不推包下一轮重试；RPC 失败/USB 拔掉/Gateway 忙 → 下一轮重试，15 s 后回退；sequence 严格递增，重复/旧序号设备拒 `0x01` 不改状态；新合法包自动恢复 `● LIVE`。
- **安全边界框**：HOST ONLY（OpenCode auth/cookie/API key，只读）；不打印/不日志/不入 snapshot/不进 packet；SNAPSHOT schema v2 仅白名单字段（无 token/prompt/email/path/raw response）；PACKET 64 B 仅数值/枚举/时钟（字符串只有 `HH:MM` / `MON 00:00`）；设备 display-only、USB ESP-Iris RPC `0x2001/1`、无网络；`opencode stats --json` 仅本地估算绝不入主环；采集失败不推包、>15 s 回 DEMO（绝不假 LIVE）；日志只含固定字段。

### 2.6 真实 OpenCode 数据流图（`target_real_opencode_data_flow.png`，1600×1160）

三段式布局（Host / Transport / Device）+ 底部隔离与不伪造声明：

1. **Host 面板**：`1` 本机 OpenCode 官方 usage API（`GET /api/experimental/usage/limits` 本机服务；`GET https://opencode.ai/inference/go/v1/usage`，Bearer key 只留主机；`rolling/weekly/monthly`，`percent`=已用，`status`，`resetsAt`）→ `2` `av_bridge/opencode_live.py`（只读凭证发现 auth file/env/`--auth-file`；stdlib urllib；超时 4–6 s；不打印 header/cookie/token；401/403/420/429/网络/缺字段 → 固定错误码；失败非零退出、不写假官方快照）→ `3` v2 snapshot `bridge/out/snapshot_opencode.json`（`provider=opencode`、`agent_label=OPENCODE`、`source=official`、`raw_source=opencode_go.usage`；`rolling → 5H (300 m)`、`weekly → WK (10080 m)`、`monthly → 30D (43200 m)`；`observed_at/expires_at/windows/pace.eta`；无 token/prompt/email/path/raw response）→ `4` `av_bridge/push_service.py --source opencode`（每轮 collect→snapshot→pack→RPC；sequence 跨重启严格递增 `.push_sequence.json` + 时间兜底；采集失败不推包；RPC 失败记错误、下一轮重试、不崩；Ctrl-C 干净退出）→ `5` `push_device.pack_snapshot` AVL1 64 B（`provider=2`、phase、hero/week/eta、reset_seconds、clocks、seq）。
2. **Transport 面板**：`mosaico.py iris rpc 0x2001 1 --payload-hex <128 hex> --project projects/token_dial --device-id <id> --json` → 请求 64 B / 响应 1 B（`0x00 ok` / `0x01 rejected`）→ `ESP-Iris USB HS`（CDC0 control / CDC1 data，service `0x2001`，method `1`，Gateway/官方 CLI，设备无网络）→ 节奏（push_service 4 s；RPC ~2–4 s；freshness 15 s = 450 ticks @30 Hz；采集超时 4–6 s；USB 拔出/Gateway 忙 → rpc error → 下一轮重试 → 15 s 无包设备回 DEMO）。
3. **Device 面板**：`av_live` RPC handler（64 B、magic `AVL1`、version 1、provider 0..2、phase 0..8、pct 范围、clocks ASCII；sequence 严格递增，重复/旧/重放 → `0x01`；校验后临界区一次原子提交；`rx_tick` 锚定主循环 tick；返回 0 + 状态字节 `0x00/0x01`）→ `av_live_get_view` freshness（`(tick - rx_tick) <= 450`，回绕安全；新包重置 `rx_tick`；倒计时锚定；`demo=(phase==DEMO)`）→ runtime LIVE 视图（`OPENCODE · 5H · 62% · NORMAL · CRUISE`；顶栏 `● LIVE` signal + 圆点呼吸 60 ticks 204..255；文字满 alpha；`reduce_motion` 静止；DEMO 静止；四屏共用顶栏右缘 446 无 reflow；`ui.live` 不持久化、开机无包保持 DEMO）→ 超时/停止/拒绝 → `● DEMO` sync（内置样例 `CLAUDE CODE 64% NORMAL`；绝不把旧数据当新鲜；新合法包恢复 LIVE；sequence 单调；包无凭证）。
4. **底部**：左框 `opencode stats --json · LOCAL ESTIMATE ONLY`（本地会话 tokens/费用估算 → `collect_opencode_local_estimate` → 仅 LEDGER/费用视图；绝不进 5H/WK 主环/ETA/告警/主窗口/官方窗口；绝不产生官方快照；`live.py` 拒绝 stats 输入 `local_estimate_only`；无官方窗口时 L1 不显示数据、不把估算换算成剩余%；官方映射 rolling/weekly/monthly；`percent=used`；`status ok/rate-limited → blocked`；`resetsAt → resets_at`；401/403/420/429/缺字段/无订阅 → 无官方窗口）；右框 `NO FABRICATION · SECURITY BOUNDARY`（采集失败不推包只记固定错误码；重复/旧序号拒 `0x01` 视图不变；包仅 64 B 数值/枚举/时钟；snapshot 白名单无 token/cookie/prompt/email/path/raw JSON；凭证只留主机、不进日志/git；设备 display-only 无回写/shell/远程审批/网络；仅 USB ESP-Iris；15 s freshness 用设备本地 tick，不依赖主机时钟信任）。

### 2.7 OPENCODE LIVE vs DEMO 对比图（`target_opencode_live_vs_demo_compare.png`，1620×960）

| 维度 | DEMO（内置样例表） | LIVE（主机官方 OpenCode 快照） |
| --- | --- | --- |
| 顶栏 | `● DEMO` sync `#4DE8FF`（14.30:1，静止） | `● LIVE` signal `#C7FF3A`（17.79:1；圆点呼吸 204..255 / 2.0 s，最低 11.15:1；文字满 alpha） |
| 几何 | Mono 16 tr1 · y_top 40 · 右缘 446 · 点 r4.5 @ (391.5,51) · 宽 43 px | **完全相同**；无 reflow |
| 数据源 | 内置 3×9 样例表，静态、永不过期 | 官方 OpenCode Go usage（`source=official`、`raw_source=opencode_go.usage`），`push_service` 心跳，fresh ≤15 s |
| 示例 provider/状态 | `CLAUDE CODE · 5H` / NORMAL / `CRUISE`（signal） | `OPENCODE · 5H` / NORMAL / `CRUISE`（signal） |
| 示例数值 | `64%`、`OUT ≈ 23m`、`02:14:08 → 22:40`、WK 41% | `62%`、`OUT ≈ 41m`、`03:05:08 → 23:31`、WK 70% |
| 新鲜度 | 内置样例，永不过期 | official snapshot fresh ≤15 s（`av_live_get_view` 450 ticks） |
| 回退 | 无（不依赖主机） | 停止服务 / 采集持续失败未推包 / USB 断开 / Gateway 忙 / sequence 被拒 → 无新包 >15 s 回 DEMO；新合法包（sequence 递增）立即恢复 LIVE |

- 右侧含 3× 顶栏放大（DEMO/LIVE 对照）、呼吸圆点条（alpha 204 = 0.80 / 230 = 0.90 / 255 = 1.00 峰值，标注最差 11.15:1）、`WHAT CHANGES ON LIVE`、底部数据差异表（TOPBAR/PROVIDER/STATE CHIP/HERO·ETA/RESET·WEEK/FRESHNESS·FALLBACK）与回退脚注。共 55 个文本，审计全通过。

### 2.8 字体/安全区/中文契约（与 v0.5/v0.6 一致）

- 安全区硬约束：所有文本/箭头 ink ∈ `[24,456] × [20,460]`；底部 hint 居中 cx=240、y_top=442；EN hint ink `[136,446,343,455]`，ZH hint ink `[178,443,301,457]`（底 ≤458/460）。
- 字号全部在烘焙表：DISPLAY 12 档 / DISPLAY_BOLD 14 档 / MONO 6 档 / CJK 12 档；480 目标最小 12 px（EN Mono）/13 px（ZH CJK），标注图最小 12 px，无 <12 px 文本。
- 中文白名单：运行时读取 `firmware/token_dial/components/app_game_runtime/av_ui_cjk_strings.txt`（119 行，SHA-256 `bee7ca62580c2c42e0270dc48ff0c89a1b6d7cb27827b50b99ec58a00ac34f06`）；v0.7 **未新增/修改任何中文字符或字符串**；ZH 目标与标注图 CJK 校验通过（逐字 + 连续汉字串均为表内子串）。
- 符号：`●` 仅用于 Mono/CJK（Rajdhani Display/Bold 不含 `●`；目标标题/对比标题避免在 Display 使用 `●`）；`→ ≈ · ×` 仅用于具备字形的 Mono/Display/Sheet 文本或矢量绘制；无 emoji、无外链资源、无时间戳/随机数。

---

## 3. 数据协议、sequence、15 s freshness 与回退

### 3.1 端到端链路（与 OC1/OC2 实际实现对齐）

```text
[HOST PC · 持全部凭证]
  OpenCode 本机凭证（~/.local/share/opencode/auth.json 的 opencode-go key，
  或 OPENCODE_API_KEY；或显式 --auth-file/--token-env/--cookie-env/--cookie-file）
        │ 只读；仅放进请求头；不打印/不日志/不入 snapshot
        ▼
  bridge/av_bridge/opencode_live.py
    GET https://opencode.ai/inference/go/v1/usage  (Authorization: Bearer …)
    或 GET http://127.0.0.1:<port>/api/experimental/usage/limits  (Cookie；仅 loopback 允许 http)
        │ 超时默认 6 s；拒绝重定向；响应 ≤1 MiB；固定错误码
        │ rolling/weekly/monthly 必须三窗口齐全；percent=used；status/resetsAt
        ▼
  bridge/out/snapshot_opencode.json  (schema v2)
    provider=opencode · agent_label=OPENCODE · source=official
    raw_source=opencode_go.usage · state 由 snapshot.py 派生
    rolling→five_hour/5H/300 · weekly→seven_day/WK/10080 · monthly→extra_monthly/30D/43200
        │ 失败：不写文件、保留旧文件、非零退出；绝不伪造 0% / 样例
        ▼
  bridge/av_bridge/push_service.py  (常驻，默认 --source opencode --interval 4)
    每轮：collect_to_out_dir(out) → 校验/加载 snapshot → pack AVL1 → send_rpc
    sequence = max(state+1, in_memory+1, snapshot.sequence, epoch_s)
    状态文件 bridge/out/.push_sequence.json（原子写；每次发送尝试都推进）
    采集失败 → 不推包（仅 --allow-sample 显式回退 demo-marked 样例并标 sample=true）
        ▼
  push_device.pack_snapshot → av_live_packet_t 64 B (AVL1, little-endian)
    provider=2 (opencode) · phase · hero_left_pct · week_left_pct · eta_minutes
    overage_pct · flags bit0=1 · reset_seconds · battery_soc · reset_clock HH:MM
    week_reset_clock "MON 00:00" · sequence · observed_unix
        ▼
  python mosaico.py iris rpc 0x2001 1 --payload-hex <128 hex>
      --project projects/token_dial --device-id <id> --json
        │ RPC 超时默认 12 s；响应首字节 0x00=接受 / 0x01=拒绝
        ▼
  ESP-Iris USB HS (CDC0 control / CDC1 data) —— Gateway / 官方 CLI
        ▼
[ESP32-S31 · Token Dial v0.7]
  av_live RPC handler：64 B → validate → sequence 严格递增 → 原子提交 → 0x00/0x01
        ▼
  av_live_get_view(&view, tick)：fresh iff (tick - rx_tick) <= 450 (= 15 s @30 Hz)
        │ 新合法包重置 rx_tick；倒计时 = max(0, reset_seconds - elapsed_s)
        ▼
  runtime LIVE 视图 + 顶栏 ● LIVE（signal；圆点呼吸 204..255 / 60 ticks；
    LIVE 文字满 alpha；reduce_motion 静止；DEMO 静止）
        │
        └─ 15 s 无已接受包 / 停止 / 断链 / 拒绝 → 内置 DEMO 模型 → ● DEMO（sync）
```

### 3.2 OpenCode 官方字段映射（D12 + OC1 实现）

| 官方字段（`usage` 或 `go` 容器，或扁平） | v2 snapshot | 设备显示 | 说明 |
| --- | --- | --- | --- |
| `rolling.percent` / `go.rolling.percent` | `five_hour`（role primary, label `5H`, 300 m）`used_pct` | 主窗口（若为 master）：hero 余量 = `100 - used` | `percent` 为 **used%**；`rate-limited`/`limited=true` → `blocked=true` 且保留原 `used_pct` |
| `weekly.percent` | `seven_day`（role weekly, label `WK`, 10080 m） | 周行 `WK xx%` + 周重置时钟 | `resetsAt` 归一化为 `resets_at`（ISO 或 epoch_ms） |
| `monthly.percent` | `extra_monthly`（role extra, label `30D`, 43200 m） | 第 3 窗口（DETAIL/LEDGER；主屏不显示） | 三窗口上限 3 |
| `status`（`ok`/`rate-limited`） | `blocked` | 触顶/暂停语义 | 不改变 used 原值 |
| `resetsAt` | `resets_at` | `reset_clock` / `week_reset_clock` | 本地时区由 `utc_offset_minutes` 格式化（默认 +480） |
| 顶层 | `provider="opencode"`、`agent_label="OPENCODE"`、`source_id="opencode-main"`、`source="official"`、`raw_source="opencode_go.usage"`、`state` 派生、`observed_at/expires_at` | 顶栏 `● LIVE` 仅当该快照被接受且 ≤15 s | 缺字段/401/403/420/429/网络 → 固定错误码，不写 snapshot |

- **`opencode stats --json` 隔离**：只能通过 `opencode_live.collect_local_estimate()` / `live.collect_opencode_local_estimate()` 进入 LEDGER/费用估算（`source="local_estimate"`、`raw_source="opencode_stats.local_estimate"`，无 `windows`/无 `master_window_id`）；作为官方输入传给 `live.py`/`opencode_live.py` 会被拒（`local_estimate_only`），绝不进 5H/WK 主环、ETA、告警、主窗口或官方快照。
- **真实探测摘要（脱敏，只读引用 `evidence/polish-v0.7/opencode-live/real-probe.json`，2026-12-22T09:44:32Z）**：`GET https://opencode.ai/inference/go/v1/usage` → HTTP 200，`response_shape="usage"`，三窗口齐全；`rolling.status=ok used=1% resets 2026-12-22T14:42:52Z`；`weekly.status=ok used=54% resets 2026-12-28T00:00:00Z`；`monthly.status=ok used=38% resets 2027-01-17T15:20:24Z`；snapshot 摘要 `provider=opencode`、`agent_label=OPENCODE`、`source=official`、`raw_source=opencode_go.usage`、`state=pace`、`master_window_id=seven_day`、`overage_pct=0`、窗口 `five_hour/seven_day/extra_monthly`。**不含任何凭证/cookie/token/原始响应**。数值随账号与时间变化；目标图用 mock 样例（master=five_hour、state=normal）示意。
- **重要显示语义（偏差/风险）**：`push_device` 的 `hero_left_pct` 取 snapshot `master_window_id` 对应窗口的剩余（`100 - used`）；真实探测的 master 是 `seven_day`（周窗口），而 v0.5–v0.7 主屏 provider 行固定后缀 `· 5H`（`av_main_screen.c: provider_text`），因此真实数据下主屏 hero 数字可能对应周窗口剩余而标签仍显示 `OPENCODE · 5H`。目标图按 mock 样例（master=five_hour）示意；QA 应以推送包字段（`hero_left_pct`/`week_left_pct`/`phase`）与 LIVE 语义为准，不把目标数值当实机必等值；若需主屏标签随 master 变化，属于固件后续改进项（不在 OC5 范围）。

### 3.3 `push_service` 行为（OC2 实际实现）

| 项 | 规格 |
| --- | --- |
| 默认 | `--source opencode`、`--interval 4.0`（必须 `>=0` 且 `<15`）、`--out bridge/out`、`--state-file bridge/out/.push_sequence.json`、`--project projects/token_dial`、`--workspace` 默认 `agent_vane_ws`、`--timeout` RPC 12 s、`--collect-timeout` 6 s |
| 每轮 | 调用 `av_bridge.opencode_live.collect_to_out_dir(out_dir, timeout=collect_timeout)`（模块不可用则子进程 `python -m av_bridge.opencode_live --out DIR`）→ 校验/加载 `snapshot_opencode.json` → 选 sequence → `pack_snapshot` → `send_rpc`（`mosaico.py iris rpc 0x2001 1`） |
| sequence | `max(state+1, in_memory+1, snapshot.sequence, epoch_s)`；每次发送尝试（含失败/结果不明）都推进并原子写状态文件；超 `0xFFFFFFFF` 报 `sequence_exhausted`；**跨进程/重启不复用旧序号** |
| 采集失败 | 记录 `error=<固定码>`，**不推包**（设备在最后有效包后 15 s 回 DEMO）；下一轮继续重试；`--allow-sample` 才回退 demo-marked 样例并标 `sample=true`（仅流程自测，绝不冒充真实） |
| RPC 失败 | `sent=error error=<code>`（如 `status_0x01`、`rpc_failed`、`timeout`）；不崩，下一轮重试；有界运行（`--once`/`--max-ticks N`）任一失败退出码 1；无界循环 Ctrl-C 干净退出 0 |
| 日志（默认） | 一行：`<ISO ts> source=opencode seq=<n> provider=opencode state=<s> hero=<left> week=<left> [sample=true] sent=ok|error [error=<code>]`；不含原始采集输出/原始 RPC 响应/payload/path/凭证 |
| 日志（`--json`） | 每轮一行 NDJSON：`tick, ts, ok, sent, source, sequence, provider, state, hero_left_pct, week_left_pct, sample, origin, status, error, observed_unix, fallback_error, state_saved, final` |
| 验证参数 | `--once`（单轮，失败非零）、`--max-ticks N`（N 轮，任一失败非零）、`--allow-sample`（显式 demo 回退）、`--state-file PATH`、`--out DIR` |

### 3.4 AVL1 64 B 包（沿用 v0.6，不变）

字段表见 `docs/polish-v0.6.md` §3.2（`struct "<4sHBBhhhhhHiBB8s16sII6s"`，`_Static_assert == 64`）。v0.7 关键取值：`magic="AVL1"`、`version=1`、`provider=2`（opencode）、`phase` 由 snapshot `state` 映射（normal=0 / pace=1 / warn80=2 / crit95=3 / over=4 / stale=5 / offline=6 / demo=8）、`flags bit0=1`、`hero_left_pct = 100 - master.used_pct`（clamp 0..100；无 master → -1）、`week_left_pct = 100 - weekly.used_pct`（缺 → 0）、`eta_minutes = pace.eta_minutes`（缺 → -1）、`reset_seconds = max(0, resets_at - observed_at)`、`reset_clock`/`week_reset_clock` 为 ASCII 本地时钟（缺 `--:--`）、`sequence`（严格递增）、`observed_unix`（每包刷新为当前主机时间）、reserved 清零。**无任何字符串字段除清洗后的时钟 ASCII；无凭证/prompt/email/path。**

### 3.5 设备 freshness / 回退时序

| 阶段 | 规则 |
| --- | --- |
| 启动 | `ui.live=false`；无新鲜包 → 内置 DEMO → `● DEMO`（静止） |
| 接包 | `av_live` handler 校验 64 B/魔数/版本/范围/时钟/`flags bit0`/`sequence > last` → 临界区原子提交；下一 tick `av_live_get_view` 锚定 `rx_tick`，`age=0` |
| fresh 判定 | `(uint32_t)(tick - rx_tick) <= 450`（30 Hz = **15 s**，回绕安全）；`age > 450` 返回 false |
| 倒计时 | `elapsed_s = age_ticks / 30`；`reset_seconds = max(0, reset_seconds - elapsed_s)`；按 `rx_tick` 锚定，每整秒变化 |
| LIVE 顶栏 | `ui.live=true` → `● LIVE` signal；圆点呼吸 204..255 / 60 ticks；文字满 alpha；`reduce_motion` 静止满 alpha |
| 过期/断链 | 15 s 无新的已接受包（或停止服务/USB 断开/Gateway 失败/包被拒）→ `av_live_get_view` false → 立即回内置 DEMO + `● DEMO`（sync，静止）；**不显示假 LIVE 或把旧数据当新鲜** |
| 恢复 | 新合法包（sequence 严格递增）到达 → 下一 tick fresh → `● LIVE`；设备重启后内存序列清零，首包任意 sequence 可接受 |
| 心跳预算 | 4 s 间隔 ≪ 15 s → 可容忍约 3 次连续失败/丢包仍保持 LIVE；单轮 collect（≤6 s）+ RPC（~2–4 s，超时 12 s）超 15 s 时才回退；停止服务后 ≤15 s 回 DEMO 属正常 |

### 3.6 场景矩阵：不伪造/不假 LIVE

| 场景 | Host 行为 | 设备行为 |
| --- | --- | --- |
| 本机无 OpenCode 凭证 | `opencode_live` 报 `missing_credentials`，不写快照、退出 1；`push_service` 记 `sent=error error=missing_credentials`，不推包 | 无新包 → 15 s 内回 `● DEMO`；绝不显示假 LIVE |
| 401 / 403 | 固定码 `unauthorized` / `forbidden`；不写快照、不打印响应体 | 同上（不推包） |
| 420 / 429 | 固定码 `rate_limited`；不写快照 | 同上；下一轮重试，不紧循环 |
| 无网络/代理错误/超时 | `network_error` / `timeout`（HTTP 超时 6 s 默认，可 `--timeout`）；不写快照 | 同上 |
| 响应缺 rolling/weekly/monthly 任一或字段缺失 | `missing_fields` / `no_official_data`；不写快照、不造 0% | 同上 |
| 官方返回 stats 结构 | `local_estimate_only`；拒绝 | 同上 |
| 重复/旧 sequence | 理论上不会发生（服务单调）；若手工 `--once` 重放 → 设备返回 `0x01`；`push_service` 记 `status_0x01` | 拒绝且不改当前 live 状态；原包在 15 s 内仍 fresh 则继续 LIVE，否则回 DEMO |
| 采集偶发失败一轮 | 该轮不推包；下一轮成功推新包（4 s 后） | 间隔 <15 s → 仍保持 LIVE，无闪烁 |
| 停止服务 / 持续失败 >15 s | 无包 | 回 `● DEMO`（正常行为）；重启服务后新包恢复 `● LIVE` |
| `opencode stats --json` | 仅 `collect_local_estimate()` 入 LEDGER；绝不写官方 snapshot | 不影响主环/LIVE/DEMO |

---

## 4. 硬件与隐私边界

| 边界 | v0.7 规则 |
| --- | --- |
| **凭证只留主机** | OpenCode auth/cookie/API key 只由 `opencode_live.py` 只读读取并放入请求头（`Authorization: Bearer …` 或 `Cookie`）；默认 `~/.local/share/opencode/auth.json`（provider `opencode-go`/`opencode`，字段 `key/api_key/token/access_token/access`），文件不存在时回退 `OPENCODE_API_KEY` 环境变量；显式覆盖 `--auth-file`/`--token-env`/`--cookie-env`/`--cookie-file`（任一显式覆盖时不再读默认文件/默认 env）。**绝不打印/写日志/写 snapshot/入 packet/入 git**；错误只含固定码（无路径/响应体/头/凭证）。 |
| **HTTP 安全** | 仅 GET；拒绝重定向（避免 Authorization/Cookie 被带到其他 URL）；明文 http 只允许 loopback（`127.0.0.1`/`localhost`/`::1`）用于本机 `/api/experimental/usage/limits` 或测试；响应上限 1 MiB；超时默认 6 s（最大 120 s）；urllib 走标准代理环境变量（`HTTPS_PROXY`/`HTTP_PROXY`/`NO_PROXY`），无 `--noproxy` 参数，必要时在进程环境设置 `NO_PROXY`。 |
| **Snapshot 白名单** | schema v2：`provider/state/windows(used_pct, resets_at, label, minutes, role, source, blocked)/pace/ledger/bridge/observed_at/expires_at` 等；**无 token、cookie、key、邮箱、prompt、项目路径、账号 ID、原始响应**。 |
| **Packet 白名单** | AVL1 64 B：仅数值（hero/week/eta/overage/age/reset_seconds/battery_soc）、枚举（provider/phase/flags）、ASCII 清洗时钟（`HH:MM` / `MON 00:00` / `--:--`）、`sequence`、`observed_unix`、reserved 零。 |
| **日志** | 仅 `ts/source/seq/provider/state/hero/week/sent/error`（+ `sample=true` 显式标注）；不记录原始采集输出、原始 RPC 响应、payload hex、路径、凭证。 |
| **设备** | 只读显示：不回写额度、不执行 Agent 操作、无 shell、无远程审批、无网络访问；仅 USB ESP-Iris RPC `0x2001/1`（64 B 入、1 B 状态出）；`ui.live`/序列/包均为内存态，不写 NVS/`/nand`；设备不保存任何 OpenCode 凭证。 |
| **opencode stats** | 本地估算仅 LEDGER/费用；绝不进官方窗口/主环/ETA/告警/主窗口/官方快照；无官方窗口时 L1 不显示数据（不把估算换算成剩余%）。 |
| **传输** | USB HS ESP-Iris 由官方 Gateway/CLI 拥有；不停止其他客户端 Gateway；不直接串口；不刷机（OC5 未触设备）。Wi-Fi/TCP 备通道不在 v0.7。 |
| **无伪造** | 采集失败不推包；缺字段不造 0%；重复/旧包拒绝；15 s 超时回 DEMO；`--allow-sample` 仅显式 demo-marked 自测，不冒充真实。 |

---

## 5. 无障碍、性能与安全

- **对比度**：`● LIVE` signal on void **17.79:1**（文字满 alpha）；呼吸最低 alpha 204 混合色 `(159,204,46)` **11.15:1**（≥4.5）；`● DEMO` sync **14.30:1**；BONE 18.06；CAUTION 13.15；ASH 6.46；480 目标最低 **6.46**；标注图最低 **5.69**（ASH on `BOX_BG`），全部 ≥4.5。
- **非颜色单通道**：LIVE/DEMO 同时改变文字标签（`LIVE`/`DEMO`）、圆点、颜色与动效（LIVE 呼吸 vs DEMO 静止）；超时回退文字变 `DEMO`；NORMAL `CRUISE` 与 `%` signal、PACE `EASE OFF`/caution 延续 v0.5/v0.6 多通道。
- **动效/减弱动效**：仅 LIVE 圆点 alpha 三角波 204..255（60 ticks = 2.0 s）；LIVE 文字不呼吸；`ui.reduce_motion=true` → 静止满 alpha（圆点 255、文字 255）；DEMO 静止；无位移/闪烁/整屏混合。目标图静态帧为峰值；呼吸条与提示环仅目标示意。
- **性能**：live 路径每帧仍是 O(1) 64 B 拷贝 + 4 字符文本 + 1 个 r4.5 圆点（呼吸只改 1 个小圆盘的 alpha），不新增全屏渐变/模糊/堆；`push_service` 每 4 s 一次子进程 RPC + 一次 HTTP GET（主机侧），设备侧无额外开销；`av_live` 临界区仅序列比较 + 64 B 拷贝；`ui.live` 不持久化。
- **QA 探针兼容**：v0.6 的 live green / demo cyan 顶栏像素探针在 v0.7 继续有效（LIVE 文字满 alpha signal；圆点最低 alpha 仍为绿色；DEMO 静止青色）；目标图探针绿 158 / 青 0（LIVE）、青 178 / 绿 0（DEMO）。
- **拒绝服务面**：固定 64 B 包、校验在锁外、临界区 O(1)；错误/重复包不消耗内存、不改状态；`opencode_live` 响应大小上限、超时、拒绝重定向；`push_service` 不因采集/RPC 失败崩溃；`--dry-run`/`--once` 可无设备验证。

---

## 6. 审计结果与规格索引

### 6.1 自动审计摘要（`design/polish-v0.7/layout-audit.json`）

- `summary.all_checks_passed = true`；`sheets_all_checks_passed = true`；3 屏审计全部通过（`main_live_opencode_en` 28 项、`main_live_opencode_zh` 30 项、辅助 `main_demo_en` 23 项）；安全区 `[24,456]×[20,460]` 零例外；任意文本/箭头 ink 两两不相交；最小字号 **12 px**（EN/标注）/ **13 px**（ZH）；全部字号在烘焙表；CJK 白名单通过（119 行表，SHA-256 见 §2.8；ZH 使用 `剩余/预计/分/重置/周/周一/点击状态/横滑来源`）；全部文本对比度 ≥4.5，480 目标最低 **6.46**。
- 顶栏专项：`topbar_live_breathing_spec=true`（60 ticks / 30 Hz / 2.0 s / 204..255 / text 255 / reduce_motion static_full_alpha / demo_motion static / live_only）；`topbar_live_text_full_alpha=true`；`topbar_live_dot_min_alpha_contrast_ge_4_5=true`（11.15）；`topbar_live_green_pixels_present=true`（158）；`topbar_live_not_cyan=true`（0）；`topbar_live_ring_cue_target_only=true`；`opencode_live_provider_label=true`（`OPENCODE · 5H` / provider OPENCODE / source official / raw_source opencode_go.usage）；`opencode_live_normal_signal_state=true`（NORMAL / `%` signal / `CRUISE` outline_signal）；`topbar_demo_static=true`（辅助 DEMO）；`topbar_demo_cyan_pixels_present=true`（178）；`topbar_demo_not_green=true`（0）；`zh_hint_exact=true`；`zh_labels_curated=true`。
- Hint：EN ink `[136,446,343,455]`（Mono 12 tr1 ash）；ZH ink `[178,443,301,457]`（CJK 13 ash）；均 ≤458。
- MAIN：`text_clears_ring_band=true`（重叠像素 0）；章内缩 `[178,273,302,309]` 包含 `CRUISE` ink `[209,284,271,297]`；周条 70%（7 满段）；重置箭头矢量绘制。
- 标注图：
  - `live_service_status` 1600×1040，98 文本，最小 12 px，最低对比度 5.69，无越界/重叠、烘焙字号、CJK 通过；
  - `real_opencode_data_flow` 1600×1160，106 文本，最小 12 px，最低对比度 5.69，同上；
  - `opencode_live_vs_demo_compare` 1620×960，55 文本，最小 12 px，最低对比度 5.91，同上。

| 审计屏 | min px | min contrast | hint ink | 顶栏 ink / 圆点 | 探针（绿/青） | 备注 |
| --- | ---: | ---: | --- | --- | --- | --- |
| `main_live_opencode_en` | 12 | 6.46 | `[136,446,343,455]` | LIVE `[405,45,445,57]`；点 `[387,46.5,396,55.5]` | 158 / 0 | 28/28 通过；环带重叠 0 |
| `main_live_opencode_zh` | 13 | 6.46 | `[178,443,301,457]` | LIVE `[405,45,445,57]`；点同上 | 158 / 0 | 30/30 通过；CJK 白名单通过 |
| `main_demo_en`（对比图左，辅助） | 12 | 6.46 | `[136,446,343,455]` | DEMO `[404,45,445,57]`；点同上 | 0 / 178 | 23/23 通过；DEMO 静止 |

### 6.2 对比度表（`current-vs-target.json`）

| 对 | 对比度 | 结论 |
| --- | ---: | --- |
| `LIVE` signal `#C7FF3A` / void（文字满 alpha） | **17.79** | ✅ 远高于 4.5 |
| `DEMO` sync `#4DE8FF` / void（静止） | **14.30** | ✅ |
| LIVE 圆点呼吸最低 alpha 204（`(159,204,46)`）/ void | **11.15** | ✅ 最差情况仍 ≥4.5 |
| LIVE 圆点 alpha 230（`(180,230,52)`）/ void | 14.29 | ✅ |
| `BONE` / void | 18.06 | ✅ |
| `CAUTION` / void | 13.15 | ✅ |
| `ASH` / void | 6.46 | ✅（480 目标最低） |
| 标注图 `ASH` / `PANEL_BG` / `BOX_BG` | 5.91 / 5.69 | ✅（标注图最低 5.69） |
| `CAUTION` / `PANEL_BG` | 12.03 | ✅ |

---

## 7. 与并行实现的偏差、已知风险与验收建议

1. **目标图为离线基准**：v0.7 设备验收待主代理整合（版本 0.7.0、OC3 顶栏呼吸、OC4 `tools/qa_v07.py`）后执行；本代理未触设备、未运行共享 build、未 git commit。目标数据 `62% / 41m / 03:05:08 → 23:31 / WK 70%` 为 mock 官方样例示意；真实探测（2026-12-22）为 rolling used 1% / weekly used 54% / monthly used 38%、`state=pace`、`master=seven_day`。QA 应校验：`● LIVE` 绿色像素/文字、provider `OPENCODE`、值与推送包/快照字段一致、倒计时递减、服务持续 >15 s 仍 LIVE、停服后 >15 s 回 `● DEMO`。
2. **主屏 provider 固定 `· 5H` 与 master 窗口**：真实快照 master 可能是 `seven_day`（实探即如此），此时 `hero_left_pct` 为周窗口剩余，但主屏 provider 行仍固定 `OPENCODE · 5H`（`av_main_screen.c` v0.5–v0.7 现状）；目标按 mock master=`five_hour` 示意。验收以包字段为准；若主代理/后续版本让 provider 行随 master 标签变化，需同步目标图与 QA 探针（`OPENCODE · 5H` → `OPENCODE · WK` 等）。
3. **呼吸圆点提示环为 target-only**：`target_main_live_opencode_en/zh_480.png` 在圆点外加了 r=7.0、1 px、alpha 0.22 的极淡提示环，仅用于在静态图示意呼吸包络；**固件不画该环**（OC3 仅调制圆点 alpha 204..255）。QA 探针只统计顶栏绿/青像素与对比度，不应把提示环当设备像素要求；若 OC3 实现为“圆点+文字”都呼吸或不同 alpha，须保证文字满 alpha 更稳妥、最低 alpha ≥0.78 且对比度 ≥4.5、`reduce_motion` 静止、DEMO 静止，并更新本文/目标审计。
4. **OC1/OC2 实现已只读核对**：`opencode_live.py` 要求 rolling/weekly/monthly **三窗口齐全**（缺任一 → `missing_fields`，不写快照）；默认凭证 `~/.local/share/opencode/auth.json`（provider `opencode-go`/`opencode`）→ 回退 `OPENCODE_API_KEY`；默认端点 `https://opencode.ai/inference/go/v1/usage`；`--base-url`/`--endpoint` 明文 http 仅 loopback；拒绝重定向；无 `--noproxy` 参数（urllib 走标准代理环境变量，必要时设 `NO_PROXY`）。`push_service` 默认 `--source opencode --interval 4`（强制 `<15`）、状态文件 `bridge/out/.push_sequence.json`、每次发送尝试都消耗序号、`--once`/`--max-ticks` 任一失败退出 1、无界循环 Ctrl-C 退出 0；`--allow-sample` 显式 demo 回退并标 `sample=true`。若主代理整合时改动这些契约，请同步更新 `docs/real-opencode-live.md` 与状态图/流程图。
5. **序列状态文件风险**：`push_service` 状态文件丢失/损坏时会回退到 `max(snapshot.sequence, epoch_s)`；若设备此前已接受过更大的序号（例如手工推送用了很大的 sequence），可能持续收到 `0x01` 直到使用更大序号或设备重启。运维手册给出排查步骤（保留/检查 `.push_sequence.json`、避免重复常驻实例、必要时重启设备或提高序号）。
6. **服务状态图日志为示意格式**：字段名与 `format_log_line` 一致（`ts/source/seq/provider/state/hero/week/sent/error`），时间戳在图中缩写为 `HH:MM:SS`，实际输出为完整 ISO-8601 UTC；`--json` 输出 NDJSON 每轮一行（字段见 §3.3）。图中 seq 104..110 为示意，实际由 `.push_sequence.json` 决定。
7. **中文**：v0.7 未新增/修改任何中文字符或串；`av_ui_cjk_strings.txt` 119 行未改；ZH 目标所有中文均来自该表；标注图为英文（符号 `· ≈ → ● ×` 限于具备字形的字体，Display/Bold 不使用 `●`）。
8. **实机证据缺口**：v0.6 `live_codex.png` 是单次推送的 CODEX PACE 52%，`live_expired_demo.png` 是 15 s 回退 DEMO，`about.png` 为 DEMO；v0.7 尚无设备截图（`evidence/firmware/v0.7/` 待 OC4/主代理在整合刷机后生成）。本文的 `layout-audit.json` 仅证明目标图/标注图离线合格，不替代设备证据；`qa_v07` 若因本机凭证缺失/401/429 无法真实采集，应明确记录 blocker/FAIL，不伪造 PASS（`--allow-sample` 仅流程自测并须标明 sample）。
9. **`--allow-sample` 的显示陷阱（重要）**：`push_service --allow-sample` 在真实采集失败时回退到 demo-marked 样例（`demo:true`/`source:"demo"`/`state:"demo"`，日志 `sample=true`），但设备侧 `resolve_view()` 只要收到新鲜合法包就置 `ui.live=true`（`av_live_get_view` 不区分 demo phase），因此**样例包也可能让顶栏显示 `● LIVE`**（provider OPENCODE、样例数值）。这不是真实官方额度：运维/QA 必须检查日志 `sample=false`、snapshot `source="official"` 且 `raw_source="opencode_go.usage"`，绝不能把 `--allow-sample` 的结果当真实 LIVE 证据；日常运行不要加 `--allow-sample`。

---

## 8. 范围与合规

- 本代理仅新建 `D:\Mosaico\token_dial\design\polish-v0.7\**`（`render_targets_v07.py`、5 张 PNG、`layout-audit.json`、`current-vs-target.json`）与 `D:\Mosaico\token_dial\docs\polish-v0.7.md`、`D:\Mosaico\token_dial\docs\real-opencode-live.md`；未编辑固件、工具、证据或其他文档，未运行刷机/restart/仿真构建，未连接设备，未联网，未 git commit。
- `render_targets_v07.py` 对 `design/polish-v0.6/`、`polish-v0.5/`、`polish-v0.4/` 与 `evidence/firmware/v0.6/**` 只读（导入前 `sys.dont_write_bytecode=True`，无 `__pycache__` 残留）；所有输出落在 `design/polish-v0.7/`，重复运行字节一致（SHA-256 见 §0）。
- 中文文本零新增；所有非 ASCII 符号仅由具备字形的 Mono/CJK/Display 字体承载或矢量绘制；无 emoji、无外链资源、无时间戳/随机数。

---

## 9. v0.7 样图对齐修订（2026-12-22，实机验证后）

用户截图反馈：真机与提供的 480 样图差距过大，尤其“机上多了”。实际逐像素对照 v0.6 真机 `evidence/firmware/v0.6/quick/final_main_en.png` 与样图，问题包括：

1. **多出底部 `TAP: STATE · SWIPE: SOURCE` 提示行**（样图无此元素，空出底部用于左下 `AI` 胶囊）。
2. 顶栏 `● LIVE/DEMO` 是整组绿色/青色文字；样图是**白色文字 + 仅圆点彩**（LIVE 绿点）。
3. 主环中心偏高偏细（v0.6 `(240,212) R146 W16`；样图更居中厚实）。
4. `%`、状态胶囊描边/文字被染成 signal 绿；样图为米白（仅圆点/帽点保留绿色强调）。
5. 缺少样图的双语标签（`LEFT · 剩余`、`CRUISE · 巡航`）与左下 `AI` 胶囊；EN 仅 `LEFT` / `CRUISE`。
6. `OUT ≈ 23m` 样图是灰色小前缀 + 大号粗数值；v0.6 为同字号同字重。
7. WK 行样图为 `41% · 3d03h`（周剩余倒计时）；v0.6 为 `MON 00:00`。
8. 主屏及功能字号/间距整体偏小偏紧，底部留白过多。

### 9.1 已实现修正

- 固件：`av_theme.h`（`AV_CY=230`、`AV_RING_R=150`、`AV_RING_W=20`）；`av_main_screen.c`（顶栏白字+彩点 r=5.5、外刻度/帽点 r=10.5、`%` 64px bone、`LEFT · 剩余` CJK 16、`OUT ≈` MONO 16 + DISPLAY_BOLD 36 混排、`eta<0` 时 `OUT —`、`CRUISE · 巡航` 白描边混合字胶囊、RESET 26px、WK 行 y=424、新增 `AI` 胶囊 34×20、删除底部 hint、demo 周字符串 `3d03h`）；`av_detail_screen.c`/`av_hub_screen.c`/`av_about_view.c` 顶栏同步白字+彩点并更新 ABOUT 版本 `v0.7.0`；`app_game.c` 样例表 `week_reset_clock="3d03h"`；`av_ui_cjk_strings.txt` 新增 `巡航` 并重烘 CJK 字库（294 字形/0 缺失）。版本 `0.7.0`（CMake/sdkconfig/av_ui_state）。
- Host：`opencode_live.py` 默认 `preferred_master_window_id="five_hour"`（主环 `· 5H` 语义与真实数值一致；真实快照 `normal` / CRUISE）；`push_device.py` 把 `week_reset_clock[16]` 改为按 weekly `resets_at-observed_at` 生成 `3dHHh`/`HhMMm`；`push_service.py` 解析真实 `mosaico.py iris rpc --json` 返回的 `response.payload_base64` 首字节（`AA==`=0x00 接受 / `AQ==`=0x01 拒绝），修复此前真实 RPC 一直 `missing_status` 未推成功的问题；bridge 测试 147 OK。
- QA：`qa_v07.py` 适配新几何/配色/文案：环探针 `(239.5,230)`、半径 142..158；provider bbox `(170..310,111..127)`（OPENCODE 139 / CLAUDE 126 / CODEX 105）；动态周条探测（y=419..429）；双语 LEFT 语言探测（EN `main_label bw=117/ink=416`，ZH 窄）；`NORMAL_GREEN_MIN=120`（主屏只剩帽点/顶栏圆点绿色）；v0.7 final 步骤（大字/低电/电池探针不依赖旧 hint）；fixtures 切换为设备实拍（`evidence/firmware/v0.7/fixtures/`）；`--self-test` **44/44**。`qa_v06.py` 为 v0.6 历史工具，旧几何常量不再适用于 v0.7 新样式。

### 9.2 验证结果（实拍）

- 构建/安装：`0.7.0`，`.irisfw` 1,448,946 B SHA-256 `e37fd934…98f2b4e`；operation `60089dd9-afda-4fb2-ac8c-0a8d27a3d984`；app SHA-256 `fd5dd9ec…d8674b81`；boot_id `7509161318742250515`；`crash_count=0`。
- 真实 OpenCode LIVE：`qa_v07 --device --tag final` → **ok=true / device=completed / real=True / sample=False**；t0/t1 间隔 **18.093s** 均 `● LIVE`、`OPENCODE · 5H`、`OUT —`、`CRUISE · 巡航`，真实数据 `85%（5H 剩余，按 84~86% 实时变化） / WK 40% · 5d13h`；停服后 `after_stop_demo.png` 回退 `● DEMO` + `CLAUDE CODE 64%`；ABOUT/final 全过（0 失败、0 安全区越界）。
- 对比实拍：`design/polish-v0.7/sample-parity/compare_v06_vs_v07.png`（before/after）与 `actual_device_screens.png`（DEMO / 真实 LIVE / CODEX PACE）。本目录旧目标板（中文目标、服务状态、数据流、对比板）保留为预对齐设计研究，视觉基线以 `sample-parity/` 实拍为准。

### 9.3 仍未解决 / 诚实边界

- `OUT —` 是真实官方 usage 未提供可靠 ETA 时的诚实显示，不是渲染 bug；不伪造 ETA，不使用本地估算。
- `AI` 胶囊仅视觉对齐，GPIO7 AI 按键尚未接入固件。
- 触觉/IMU 仍只有代码路径验证；BQ27220/CO5300 亮度/AI 键/ES8311 音频未接硬件（Wave 0）。
- 主机需保持 `bridge/out/start_push_service.ps1` 常驻（或前台 `push_service`）才有 `● LIVE`；停止约 15s 回 `● DEMO` 属设计行为。当前本机常驻服务已启动（见 `evidence/firmware/v0.7/README.md` §11）。
