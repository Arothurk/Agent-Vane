# Token Dial v0.6 · 真机硬件与真实数据 · 设计目标、协议与架构审计（D6）

> 日期：2026-12-22 · 角色：D6（Design Targets & Architecture v0.6）· 主题：**真机硬件 + 真实数据（Real Hardware + Real Data）**
> 只写范围：`token_dial/design/polish-v0.6/**`、`token_dial/docs/polish-v0.6.md`；**未修改**固件/工具/证据/其他文档，**未触碰设备**，未刷机/未 restart/未直接串口，未 git commit。
> 依据：`projects/token_dial/POLISH_V0.6.md`、`docs/polish-v0.5.md`、`design/polish-v0.5/render_targets_v05.py` 与 v0.5 目标图、v0.5 实机证据 `evidence/firmware/v0.5/device/`（`about_en.png`、`main_zh_before_restart.png`）与 `evidence/firmware/v0.5/final/`、以及只读核对的 v0.6 源码/头文件：`av_live.h`/`av_live.c`、`av_hw.h`/`av_hw.c`、`av_ui_state.h`、`av_theme.h`、`av_ui_cjk_strings.txt`、`app_game_runtime.c`、四屏顶栏绘制与 `bridge/av_bridge/push_device.py`。
> **声明**：本文与目标图是 v0.6 的**离线设计基准与审计**，不是 v0.6 实机验收；最终以主代理整合、刷机后 `tools/qa_v06.py --device --host --tag final` 的设备截图/探针为准。目标数据中的 CODEX PACE `59% / 45m / 03:40:08 → 00:06` 为示意（取自固件内置 CODEX PACE 样例表），QA 应校验推送包字段与 LIVE 语义，而非逐值等于目标图。

---

## 0. 交付物清单

| 文件（均在 `design/polish-v0.6/`，除文档外） | 尺寸 | 说明 |
| --- | --- | --- |
| `render_targets_v06.py` | — | 可重复渲染/审计/指标脚本：`sys.dont_write_bytecode=True` 后只读复用 `design/polish-v0.5/render_targets_v05.py`（进而复用 v0.4 的 SDF 覆盖图元、渐变/顶缘高光/柔光与 FreeType 1:1 AA；Rajdhani SemiBold/Bold、JetBrains Mono Medium、Noto Sans SC VF `wght=500`）。只写 `design/polish-v0.6/`。 |
| `target_main_live_en_480.png` | 480×480 | **MAIN LIVE（EN）**：顶栏右 `● LIVE`（signal `#C7FF3A`，与 v0.5 `● DEMO` 同几何）；示意实时数据 `CODEX · 5H` / `PACE` / `59%` / `EASE OFF`（caution `#FFC400`）；`RESET 03:40:08 → 00:06`；`WK 67% · MON 00:00`；hint `TAP: STATE · SWIPE: SOURCE`。 |
| `target_main_demo_vs_live_compare.png` | 1620×930 | **DEMO vs LIVE 对比图**：并排 480×480（左 DEMO `CLAUDE CODE/NORMAL/64%/CRUISE`，右 LIVE `CODEX/PACE/59%/EASE OFF`），顶栏高亮框 + 3× NEAREST 放大、几何/对比度标注、数据差异表与 `LIVE VIA ESP-IRIS RPC 0x2001/1` 图注。 |
| `target_hardware_feedback_storyboard.png` | 1600×960 | **硬件反馈 storyboard**，3 帧 480×480：`1 ACTIVE（LIVE 正常画面）→ 2 翻面 0.8 s 后 SLEEP（纯黑，0 非黑像素）→ 3 翻回/触摸唤醒 ACTIVE`；含 BMI270 accel-z 阈值/去抖时序（`az <= -0.70 g` 24 ticks = 0.8 s；`az >= +0.30 g` 9 ticks = 0.3 s 或 pointer down）与 board haptic 脉冲档位/包络（30–100% / 40–200 ms，详表列出 6 个事件档）。 |
| `target_live_data_flow_diagram.png` | 1600×1090 | **实时数据流架构图**：Host Bridge 采集（Claude/Codex/OpenCode）→ snapshot JSON → `push_device.py`（AVL1 64 B）→ `mosaico.py iris rpc 0x2001 1 --payload-hex` → ESP-Iris USB HS → 设备 `av_live` RPC handler → `av_live_get_view`（fresh ≤ 15 s）→ runtime LIVE view → topbar `● LIVE`；超时/断链 → `● DEMO`；凭证留主机；底部附 64 B 包偏移图与字段表。 |
| `target_about_live_topbar_480.png` | 480×480 | （可选，已包含）**ABOUT 顶栏 LIVE 一致**：沿用 v0.5 目标 ABOUT 布局（EN），版本标注 `TOKEN DIAL v0.6.0`，顶栏 `● LIVE` signal，安全区/对比度/白名单一致。 |
| `layout-audit.json` | — | 3 个 480 屏（`main_live_en`、`about_live_en` + 对比图用 `main_demo_en` 辅助基线）的逐文本 ink bbox、字体/字号/颜色/对比度、容器内缩、hint、环带避让、CJK 白名单、顶栏 LIVE/DEMO 颜色/几何/对比度审计；3 张标注图（compare / storyboard / data flow）的文字越界/重叠/字体/CJK 与 sleep 帧纯黑审计；`summary.topbar_spec`。 |
| `current-vs-target.json` | — | v0.5 实机截图（只读）vs v0.6 目标图指标（颜色数/非黑占比/亮度/边缘平滑/off-palette）+ 对比度对（LIVE/DEMO/常规 token）。 |
| `docs/polish-v0.6.md` | — | 本文：v0.6 主题、v0.5 批判、顶栏规格、实时协议时序、硬件边界表、无障碍/性能/安全、审计结果、偏差/风险。 |

**复现**：在 `token_dial/` 下运行 `python design/polish-v0.6/render_targets_v06.py`（数秒；无网络/无时间戳/无随机数；导入 v0.5 前禁用字节码，不在 `design/polish-v0.5/` 或 `polish-v0.4/` 留 `__pycache__`）。连续两次运行 7 个产物（5 PNG + 2 JSON；脚本本身不计）SHA-256 完全一致：

| 产物 | SHA-256 |
| --- | --- |
| `target_main_live_en_480.png` | `f5d8c321d43c905ce743d2fd67cdb82e63f67f4649ce9a9e74a1c56e4c3da92c6` |
| `target_about_live_topbar_480.png` | `661221508bae91b4c16d1561e6c4b3fdd07f54c617da8196c2dd0e84ea4740ed` |
| `target_main_demo_vs_live_compare.png` | `cc173e281f05c1cd955204fa075504610d297ccfcd44dd09734758e6d6c1b37b` |
| `target_hardware_feedback_storyboard.png` | `0682df3a4e8f3e83c70e23c3c99f565161710f099612e9f24617b11963215b87` |
| `target_live_data_flow_diagram.png` | `20c2217afc5994f3ce662147f451af3902290b56b42286a4ae0716cd6757537b` |
| `layout-audit.json` | `41025353410401f6f16eee7491f661927031f4be072a0c688d95c5494056763e` |
| `current-vs-target.json` | `8ab29f04a90b3d6df0c0273bd8ec9b45dc977556235d1fdadba9f79377bae44f` |

---

## 1. v0.6 主题与对 v0.5 实机/目标的批判

### 1.1 v0.5 证据口径（只读复核）

- v0.5 `final/` 的 QA 自动化结果 `ok=false`：**仅 `about_en`/`about_zh` 两步失败**，原因是 `qa_v05.py` 导航时停在 2 行的 PAIR 子页而非 4 行的 SYSTEM 子页（`evidence/firmware/v0.5/device/README.md` 已记录）。`final/about.png` 实际是 PAIR 子页截图，**不是** ABOUT 画面；ABOUT 真机证据是手工采集的 `device/about_en.png`、`device/about_en_after_left.png`、`device/about-back-system.png`、`about-system-row3.png` 等（ABOUT EN 显示正常、横滑忽略、tap 返回 SYSTEM row3）。
- 其余 v0.5 设备步骤通过：安全区像素检查 `safety_zone_violations=[]`；`final_main_en.png` 为 EN/NORMAL/ACTIVE/USB；Host 仿真 `render_ms=0.5114`（目标 ≤1 ms），6/6 回放通过；NVS 会话内持久化通过，手工 `iris restart` 后中文偏好跨重启保持（`device/after_restart_zh_persisted.png`）；AOD/SLEEP 预览/唤醒、中文主屏、大字、低电 4%、DETAIL 三 tab、HUB、子页 tour 均通过。
- v0.5 实机是完整可演示界面（AA 矢量、EN/ZH、7 状态、3 tab、6 子页、ABOUT、AOD/DIM/SLEEP），但**全部仍为 DEMO 样例数据**，且硬件反馈/电量/音频/日志未接（`device/README.md` 已知待办明确列出）。v0.6 不重做 v0.5 的视觉精修，而是把「能演示的界面」推进为「**真实主机数据 + 真实硬件反馈**」。

### 1.2 定量对照（`current-vs-target.json`，同一指标口径）

| 截图/目标 | 唯一色数 | 非黑占比 | luma 均值 | 平滑边 ≤7 | 强边 ≥32 | off-palette |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.5 实机 `final_main_en.png` | 496 | 13.86% | 20.27 | 13.89% | 63.30% | 1.02% |
| v0.5 实机 `main_pace_en.png` | 519 | 13.79% | 18.65 | 14.44% | 61.19% | 1.07% |
| v0.5 目标 `target_main_polish_480.png` | 1610 | 13.94% | 20.24 | 19.96% | 58.95% | 0.93% |
| **v0.6 目标 `main_live_en`** | **1630** | **13.95%** | **20.23** | **20.67%** | **57.47%** | **1.04%** |
| v0.6 辅助 `main_demo_en`（对比图左） | 1610 | 13.94% | 20.24 | 19.96% | 58.95% | 0.93% |
| v0.5 实机 `detail_pulse.png` | 528 | 40.14% | 20.42 | 28.90% | 51.72% | 0.75% |
| v0.5 目标 `target_detail_polish_480.png` | 2017 | 39.01% | 16.38 | 42.09% | 37.46% | 0.69% |
| v0.5 实机 `hub.png` | 340 | 57.49% | 21.42 | 34.78% | 48.94% | 0.75% |
| v0.5 目标 `target_hub_polish_480.png` | 1491 | 54.83% | 18.57 | 50.60% | 31.06% | 0.57% |
| v0.5 实机 `subpage_system_zh.png` | 315 | 46.98% | 15.56 | 36.39% | 47.70% | 0.48% |
| v0.5 目标 `target_subpage_system_zh_polish_480.png` | 1362 | 47.09% | 15.61 | 49.87% | 33.22% | 0.50% |
| v0.5 实机 `device/about_en.png`（手工） | 287 | 58.57% | 18.15 | 11.55% | 55.92% | 1.15% |
| v0.5 目标 `target_about_en_480.png` | 1461 | 57.36% | 17.43 | 28.32% | 42.93% | 0.53% |
| **v0.6 目标 `about_live_en`** | **1423** | **57.33%** | **17.41** | **28.31%** | **42.90%** | **0.50%** |
| v0.5 实机 `aod.png` | 183 | 2.03% | 2.14 | 18.15% | 48.23% | 0.29% |
| v0.5 实机 `sleep.png` | 1 | 0.00% | 0.00 | 0.00% | 0.00% | 0.00% |

读法：v0.5 实机为性能/功耗收束采用了比 v0.5 目标更平的材质与部分不同排版（例如 DETAIL 选中 tab 为亮 signal 填充胶囊而非目标深色 pill；ABOUT 实机为 `ABOUT` Bold 28 + 两行隐私卡 `h=80` + `GESTURE GUIDE` 43 px 槽，而目标为 Bold 36 + 单行隐私卡 `h=58` + `GESTURES` 50 px 槽）；v0.6 目标图继续沿用 v0.5 目标视觉语言（便于新 LIVE 状态的对照），**但 v0.6 不要求实机为颜色数/逐像素回归 v0.5 目标**——硬约束是 v0.5 安全区、主屏/DETAIL/HUB/ABOUT 布局与文案、对比度、CJK 字表不回归，加上 v0.6 LIVE/DEMO 语义正确。

### 1.3 批判与 v0.6 提升点

| # | v0.5 现状/问题 | v0.6 提升 |
| --- | --- | --- |
| 1 | 所有数据为内置 DEMO 样例表；顶栏恒为 `● DEMO`；LEDGER/LOG 静态；host 无真实下发链路 | **真实数据链路**：Host Bridge 采集 → snapshot JSON → `push_device.py` 打包 64 B `AVL1` → `mosaico.py iris rpc 0x2001 1` → ESP-Iris USB → `av_live` handler → runtime live view；fresh ≤15 s；顶栏 `● LIVE`；超时/断链回 `● DEMO` |
| 2 | 触觉仅设置项 UI（`HAPTICS` 子页）；无真实马达输出 | **board haptic 触觉脉冲**（`av_hw` 非阻塞软件计时）：tap/setting/switch/WARN80/CRIT95/OVER 分档，`haptics_on=false` 立即停止/不触发，host no-op |
| 3 | 面朝下免打扰仅设置项；DIM/AOD/SLEEP 只是手动预览状态机 | **BMI270 翻面 SLEEP / 唤醒**：`az <= -0.70 g` 连续 24 ticks（0.8 s）+ `face_dnd` + `power==ACTIVE` → SLEEP（纯黑）；翻回 `az >= +0.30 g` 连续 9 ticks（0.3 s）或任意 pointer 按下唤醒；pointer 唤醒吞掉手势；不影响手动 power 预览 |
| 4 | QA v0.5 ABOUT 导航 bug（误入 PAIR），导致自动证据缺 ABOUT 画面 | v0.6 QA（D5 `tools/qa_v06.py`）改用 HUB 截图选中行/标题像素探针可靠进入 SYSTEM 并定位 row3；**待主代理最终运行**（本文不声称已通过） |
| 5 | v0.5 目标与实机材质有漂移；若把目标图当像素验收会误伤 | v0.6 明确目标图是设计基准；v0.6 新目标只新增 LIVE 顶栏/状态与硬件/数据语义，保持 v0.5 安全区/字号/对比度/CJK 契约 |
| 6 | 硬件边界未显式记录（容易把预览当已实现） | 本文 §4 明确「已实现 vs 仍未实现 + Wave 0 验证项」；目标图/图上标注不夸大（如 live packet 的 `battery_soc` 进包但尚未驱动电量 UI） |

---

## 2. v0.6 视觉与 LIVE/DEMO 顶栏规格

### 2.1 颜色/材质 token

不新增 `av_theme.h` 常量；v0.6 复用 v0.5 材质配方与以下语义色：

| Token | Hex | v0.6 用途 |
| --- | --- | --- |
| `void` | `#000000` | AMOLED 纯黑底；SLEEP 帧唯一颜色 |
| `signal` | `#C7FF3A` | **`● LIVE` 圆点+文字**；SLEEP 唤醒阈值/唤醒曲线；haptic 轨（部分） |
| `sync` | `#4DE8FF` | **`● DEMO` 圆点+文字**；回退/超时路径；USB/传输标注 |
| `caution` | `#FFC400` | PACE/EASE OFF（`%`、ETA 值、描边章文字）；WARN80/翻面阈值；安全边界标注 |
| `critical` | `#FF6A00` | CRIT95（验收参考，v0.6 目标未单出图） |
| `over` | `#FF2E4C` | OVER/100% haptic 档/低电（验收参考） |
| `bone` / `ash` / `track` / `divider` | `#F0EEE4` / `#8A8F98` / `#2A2E35` / `#272B32` | 主文字/次级文字/描边/分隔（同 v0.5） |

### 2.2 顶栏规格（MAIN / DETAIL / HUB / ABOUT 共用）

| 项 | `● LIVE` | `● DEMO` |
| --- | --- | --- |
| 文字标签 | `LIVE`（4 字符） | `DEMO`（4 字符） |
| 颜色（圆点 + 文字同色） | `AV_COL_SIGNAL` `#C7FF3A` | `AV_COL_SYNC` `#4DE8FF` |
| 字体/字号/字距 | `AV_FACE_MONO` 16 px，tracking 1 | 同左 |
| 位置 | y_top=40；布局右缘 x=446（text_x=403，宽 43 px） | 同左（text_x=403，宽 43 px） |
| 圆点 | 半径 4.5 px（直径 9 px），圆心 `(391.5, 51.0)`；与文字左缘间距 11.5 px | 同左 |
| 目标图 ink bbox | 文字 `[405,45,445,57]`；圆点 `[387,46.5,396,55.5]` | 文字 `[404,45,445,57]`；圆点 `[387,46.5,396,55.5]` |
| 左标题 | `TOKEN DIAL // 01` Mono 16 tr1 bone x=34, y_top=40，ink `[34,44,208,59]` | 同左 |
| 对比度（on void） | **17.79:1**（≥4.5 ✅） | **14.30:1**（≥4.5 ✅） |
| 动效建议 | 静态满 alpha 即可；可选**极轻呼吸**：仅圆点 alpha 204..255 三角波 60 ticks（2.0 s @30Hz），文字保持满 alpha；`reduce_motion=true` 固定满 alpha/静止 | 静态 |
| 约束 | 不加大柔光/外环（避免与主峰争抢、保持 AMOLED 省电）；LIVE/DEMO 不只是颜色差异（文字不同 + 圆点 + 颜色）；`ui==NULL` 默认 DEMO；`ui.live` 为 runtime 每帧派生，**不写入 NVS** | 同左 |

- 四屏（`av_main_screen.c` / `av_detail_screen.c` / `av_hub_screen.c` / `av_about_view.c`）顶栏统一 `ui->live ? "LIVE" : "DEMO"` 与 `signal/sync`，右缘/字号/位置与 v0.5 一致（只读源码核对；设备最终以 QA 截图像素探针为准）。SUBPAGE 在 v0.5/v0.6 设计中无顶栏，不涉及。
- `LIVE` 与 `DEMO` 在 JetBrains Mono 16 tr1 下宽度同为 43 px → 状态切换**无布局位移**；切换仅改变文字/颜色。

### 2.3 MAIN LIVE 示意数据（`target_main_live_en_480.png`）

| 元素 | 文案/值 | 字体/字号 | 颜色/位置 | ink bbox |
| --- | --- | --- | --- | --- |
| 顶栏 | `TOKEN DIAL // 01` / `● LIVE` | Mono 16 tr1 | bone / **signal** | `[34,44,208,59]` / LIVE `[405,45,445,57]` |
| Provider | `CODEX · 5H` | Mono 16 tr1 | ash，cx=240，cy=117.5 | `[187,111,294,123]` |
| 圆环 | 59% → 活动弧 177°（120°→297°） | R146 W16 300°；信号帽 r9 | 弧 bone、轨 track、帽 signal + halo（v0.5 正常配方） | 帽 `(306.28,81.91)` |
| Hero 数字 | `59` | Bold 112 | bone，ink top 145 | `[168,145,273,218]` |
| Hero `%` | `%` | Bold 40 | **caution**（PACE 风格），底对齐 218 | `[289,192,315,218]` |
| 余量标签 | `LEFT` | Mono 14 tr1 | ash，居中 cy=230.5 | `[223,225,257,235]` |
| ETA | `OUT ≈ 45m` | Display 30 | 前缀 ash；值 **caution** | `[175,247,221,266]` / `[230,247,304,266]` |
| 状态章 | `EASE OFF`（w=126,h=36, y=273..309） | Bold 20 tr1 | 2px caution 描边 + caution 字 + 章渐变/高光（outline_caution） | 字 `[200,284,281,297]`；盒 `[177,273,303,309]` |
| 重置行 | `RESET 03:40:08 → 00:06` | Display 24；矢量箭头 22×14 | 标签 ash；时间/目标 bone | 行 x=114..366，cy=362 |
| 周行 | `WK` + 10 段条 67% + `67% · MON 00:00` | Mono 14 / Mono 16 tr1 | 条 track+bone；点 ash；值 bone | 行 x=35.5..444.5，cy=404 |
| Hint | `TAP: STATE · SWIPE: SOURCE` | Mono 12 tr1 | ash，居中 y_top=442 | `[136,446,343,455]` |

- 环带避让：`text_ring_overlap_px = 0`；章内缩通过；安全区/无重叠/对比度通过；最低对比度 6.46（ash on void）。
- **演示数据说明**：`59% / OUT ≈ 45m / 03:40:08 → 00:06 / WK 67%` 取自固件内置 CODEX PACE 样例值，用于展示 LIVE 真实数据视觉与 PACE caution 状态。真实 `push_device.py --source codex` 读取 `bridge/out/snapshot_codex.json`（等同 `mock/snapshot_codex_pace.json`）：`used 48 → left 52%`、`week left 67%`、`eta 40m`、`reset_seconds 11528 → 03:12:08 → 23:38`、`MON 00:00`；QA 应以推送包字段与 `● LIVE` 语义为准。

### 2.4 DEMO vs LIVE 差异（`target_main_demo_vs_live_compare.png`）

| 维度 | DEMO（内置样例表） | LIVE（主机快照） |
| --- | --- | --- |
| 顶栏 | `● DEMO` sync `#4DE8FF`（14.30:1） | `● LIVE` signal `#C7FF3A`（17.79:1） |
| 几何 | Mono 16 tr1 · y_top 40 · 右缘 446 · 点 r4.5 @ (391.5,51) | **完全相同**；`LIVE`/`DEMO` 均 43 px 宽，无 reflow |
| 数据源 | 内置 3×9 样例表，静态 | `av_live_get_view()` 的新鲜视图（≤15 s），主机快照驱动 |
| 示例 provider/状态 | `CLAUDE CODE · 5H` / NORMAL / `CRUISE`（signal） | `CODEX · 5H` / PACE / `EASE OFF`（caution `#FFC400`） |
| 示例数值 | `64%`、`OUT ≈ 23m`、`02:14:08 → 22:40`、WK 41% | `59%`、`OUT ≈ 45m`（caution）、`03:40:08 → 00:06`、WK 67% |
| 回退 | 无新包/超时 >15 s 自动回到 DEMO | 新合法 AVL1 包（sequence 递增）立即恢复 LIVE |

对比图右侧还包括：3× 顶栏放大（原始像素）、`WHAT CHANGES ON LIVE` 说明、底部数据差异表与 `target data is illustrative · QA asserts pushed packet values` 注记；图内 48 个文本经越界/重叠/烘焙字号/CJK 审计通过。

### 2.5 ABOUT LIVE 目标（`target_about_live_topbar_480.png`，可选）

- 沿用 v0.5 目标 ABOUT（EN）布局：顶栏 `● LIVE`；`ABOUT` Bold 36 `[28,70,124,93]`；版本 `TOKEN DIAL v0.6.0` Mono 14 tr1 ash `[294,77,446,87]`；隐私卡 `[28,110,452,168]`（锁 + `QUOTA HERE. CREDENTIALS STAY HOME.` Mono 14 bone `[75,133,377,146]`）；手势卡 `[28,178,452,424]`（`GESTURES` / `TAP · SWIPE · HOLD` + MAIN/DETAIL/HUB/SUBPAGE 四组，同 v0.5 目标）；hint `TAP / SWIPE: BACK` `[172,444,307,456]`；卡片底 424 → hint ink 顶 444 = 20 px。
- 审计：24 项全通过；最低对比度 **5.38**（卡片头部 ash on 渐变顶）；全文本在安全区、无重叠、无 CJK 字符（全 EN）。
- 与实机偏差：v0.5 实机 ABOUT 采用较紧凑布局（标题 Bold 28、隐私句两行、`GESTURE GUIDE` 43 px 槽）；v0.6 目标只用于确认 LIVE 顶栏一致与 v0.5 文案/安全区不回归，不要求逐像素复刻目标布局。另：当前 `av_about_view.c` 仍硬编码 `TOKEN DIAL v0.5.0`、工程版本 0.5.0；主代理计划统一改 0.6.0，若未改则仅版本字符串与目标不同（布局不变）。

### 2.6 字体/安全区/中文契约（与 v0.5 一致）

- 安全区硬约束：所有文本/箭头 ink ∈ `[24,456] × [20,460]`；底部 hint 居中 cx=240、y_top=442；EN Mono 12 tr1 ash（ink 通常 444..456），本目标实际 ink 底：MAIN 455、ABOUT 456（≤458/460）。
- 字号全部在烘焙表：DISPLAY 12 档 / DISPLAY_BOLD 14 档 / MONO 6 档 / CJK 12 档；全目标最小 12 px（Mono），无 <12 px 文本。
- 中文白名单：运行时读取 `firmware/token_dial/components/app_game_runtime/av_ui_cjk_strings.txt`（119 行，SHA-256 `bee7ca62580c2c42e0270dc48ff0c89a1b6d7cb27827b50b99ec58a00ac34f06`；与 workspace 固件副本一致）；**v0.6 未新增/修改任何中文字符或字符串**，所有 v0.6 目标图/标注图均为英文，CJK 校验通过（`cjk_from_curated_set=true`，使用数 0）；若实现新增中文必须继续走该表。
- 符号：`●` 仅在 Mono/CJK 使用（Rajdhani Display/Bold 不含 `→ ● ▲` 等，脚本/glyph 检查确认）；标注图中箭头/圆点按字体能力选用或矢量绘制。

---

## 3. 实时数据协议与时序（AVL1 / ESP-Iris RPC 0x2001/1）

### 3.1 端到端链路（`target_live_data_flow_diagram.png`）

```text
[HOST PC · 持全部凭证]
  Claude Code statusline / Codex rollout / OpenCode usage  (只读本地字段)
        │ numeric fields only (no prompts / paths / tokens)
        ▼
  Host Bridge normalize ──► snapshot_<source>.json (schema v2 白名单)
        │  bridge/out/snapshot_<source>.json，缺失时可回落 mock/snapshot_*
        ▼
  bridge/av_bridge/push_device.py  ──► av_live_packet_t 64 B (AVL1, little-endian)
        │  sequence++ · reset_seconds · local HH:MM / MON 00:00 · observed_unix
        │  heartbeat ≈ 2 s (--repeat N --interval 2, default interval 2.0 s)
        ▼
  python mosaico.py iris rpc 0x2001 1 --payload-hex <128 hex> --project projects/token_dial --json
        │  service 0x2001 · method 1 · 64 B 请求
        ▼
  ESP-Iris USB HS (CDC0 control / CDC1 data)  ──  Gateway / 官方 CLI
        ▼
[ESP32-S31 · Token Dial v0.6]
  esp_iris_rpc_register(0x2001, 1, av_live_rpc_handler)
        │ payload_size == 64 → validate → sequence 严格递增 → 原子提交
        │ 状态字节 0x00 accepted / 0x01 rejected（capacity>=1 时返回 1 B）
        ▼
  av_live_get_view(&view, tick)  (30 Hz main-loop tick)
        │ fresh iff (uint32_t)(tick - rx_tick) <= 450   (= 15 s @30 Hz)
        │ countdown = max(0, reset_seconds - elapsed_s)，按 rx_tick 锚定
        ▼
  runtime resolve_view: live view 优先（不再叠加 demo countdown）· ui.live = fresh
        ▼
  topbar ● LIVE (signal #C7FF3A) + MAIN/DETAIL/HUB/ABOUT 数据
        │
        └─ 超时 >15 s / 断链 / 拒绝：av_live_get_view false → 内置 DEMO 模型 → ● DEMO (sync #4DE8FF)
```

- 关键模块与约定：
  - `push_device.py`：读取并校验 schema v2 snapshot；默认查找 `bridge/out/snapshot_<source>.json`，缺失且未传 `--no-sample` 时回落 `mock/snapshot_*`；`--file` 显式文件不回落；`--source claude|codex|opencode`；`--dry-run` 不调用设备 CLI；`--hex` 输出 128 位小写 hex；`--json` 输出逐包 JSON（NDJSON）；`--repeat N`（默认 `--once`；`--repeat 0` 持续到 Ctrl-C）；`--interval` 默认 `2.0` s；`--project` 默认 `projects/token_dial`；可选 `--device-id`；`--workspace` 指向含 `mosaico.py` 的 workspace。子进程调用 `mosaico.py iris rpc 0x2001 1 --payload-hex ... --project ... --json`，默认单次超时 20 s；不访问网络/凭证、不打印 payload 内容。实际结构体 `struct.Struct("<4sHBBhhhhhHiBB8s16sII6s")` 大小断言 64 B，与 C `av_live_packet_t` 偏移一致。
  - `mosaico.py iris rpc`：`service_id method_id` 位置参数 + `--payload-hex` + `--project` + `--json`（可选 `--device-id`、`--deadline-ms` 默认 3000）；64 B 对应 128 个 hex 字符。
  - ESP-Iris USB（HS）为主通道；设备侧 `av_live_init()` 注册 handler，`av_live_shutdown()` 反注册/清理；host 构建不依赖 IDF/ESP-Iris/examples_common，使用布局相同的 host stub。

### 3.2 64 字节 `AVL1` 包字段表（`#pragma pack(1)`，little-endian）

| 偏移 | 大小 | C 类型/字段 | 允许值/校验 | 说明 |
| ---: | ---: | --- | --- | --- |
| 0 | 4 | `char magic[4]` | 必须 `"AVL1"` | 包魔数 |
| 4 | 2 | `uint16_t version` | 必须 `1` | 协议版本 |
| 6 | 1 | `uint8_t provider` | `0..2`：0 claude / 1 codex / 2 opencode | 枚举，映射固定显示标签 |
| 7 | 1 | `uint8_t phase` | `0..8`（`av_phase_t`：0 NORMAL / 1 PACE / 2 WARN80 / 3 CRIT95 / 4 OVER / 5 STALE / 6 OFFLINE / 7 UNPAIRED / 8 DEMO） | host 由 snapshot `state` 映射（normal/pace/warn80/crit95/over/stale/offline/demo→8；7 UNPAIRED 仅设备本地态） |
| 8 | 2 | `int16_t hero_left_pct` | `-1` 或 `0..100` | 主窗口剩余%；`-1` 表示无数据 |
| 10 | 2 | `int16_t week_left_pct` | `0..100` | 周剩余%；无周窗口时 0 |
| 12 | 2 | `int16_t eta_minutes` | `-1` 或 `0..100000` | ETA 分钟；`-1` 表示无 |
| 14 | 2 | `int16_t overage_pct` | `0..100` | 超额 % |
| 16 | 2 | `int16_t age_minutes` | `0..100000` | host 填 0；设备 live age 由自身 tick 计算 |
| 18 | 2 | `uint16_t flags` | **bit0 必须为 1**（snapshot live）；其余位保留 0/忽略 | 非 live 包直接拒绝 |
| 20 | 4 | `int32_t reset_seconds` | `0..10000000` | 主窗口重置倒计时锚点（`resets_at - observed_at`） |
| 24 | 1 | `uint8_t battery_soc` | `0..100` | 默认 82；进 view 但 v0.6 UI 电量仍用 demo selector（见 §4） |
| 25 | 1 | `uint8_t reserved0` | 0（忽略） | 保留 |
| 26 | 8 | `char reset_clock[8]` | ASCII 清洗（32..126，遇 NUL 截止，NUL 结尾；空则回落 `"--:--"`）；本地 `"HH:MM"` | 显示用重置时钟 |
| 34 | 16 | `char week_reset_clock[16]` | 同上；本地 `"MON 00:00"` 或 `"--:--"` | 显示用周重置时钟 |
| 50 | 4 | `uint32_t sequence` | **必须严格大于**上次已接受值（首次任意；host 从 ≥1 开始） | 去重/防重放/单调 |
| 54 | 4 | `uint32_t observed_unix` | Unix 秒 | 主机观测时刻（排序/诊断；设备 freshness 用自己的 tick） |
| 58 | 6 | `uint8_t reserved[6]` | 0（忽略） | 保留；总计 64 B，`_Static_assert(sizeof == 64)` |

校验与并发实现（只读核对 `av_live.c`）：
- `live_validate()` 先在局部副本上完成全部检查（长度/魔数/版本/范围/flags bit0/clocks ASCII 清洗），失败**不修改**任何 live 状态；成功后在临界区（device `portMUX` spinlock；host 无锁桩）做 `sequence > last_sequence` 比较 + `s_packet` 拷贝 + 更新序列，整体原子。`reserved`/高位 flags 被规范化清零/忽略。
- RPC handler（`av_live_rpc_handler`）要求 `request->payload_size == 64`，否则拒绝；接受时置 `rx_pending`，**`rx_tick` 在首次 `av_live_get_view`/`av_live_age_ticks` 调用时用主循环 tick 锚定**（避免 RPC task 与 30 Hz loop tick 不同域），返回 0 且写状态字节 `0x00`（接受）/`0x01`（拒绝）；参数无效返回非零；state 不被无效请求改变。
- 静态状态（`s_packet` 64 B 等）无堆分配；`av_live_age_ticks()` 从未接受包时返回 `0xFFFFFFFF`。

### 3.3 freshness / 倒计时 / 回退时序

| 阶段 | 规则 |
| --- | --- |
| 启动 | `av_ui_state_init` 中 `live=false`；无新鲜包 → `av_live_get_view` false → 运行内置 DEMO 模型 → 顶栏 `● DEMO` |
| 接包 | handler 校验通过 + sequence 递增 → 原子提交，pending；下一次 runtime tick 的 `av_live_get_view(view, tick)` 锚定 `rx_tick=tick`，`age=0` |
| fresh 判定 | `av_live_get_view` 用无符号差 `(uint32_t)(tick - rx_tick) <= 450`（`AV_LIVE_STALE_TICKS=450`，30 Hz = **15 s**，tick 回绕安全）；`age > 450` 返回 false 且不写 `*out` |
| 倒计时 | `elapsed_s = age_ticks / 30`；`view.reset_seconds = max(0, reset_seconds - elapsed_s)`；`reset_clock`/`week_reset_clock` 为包内本地时钟文本；每 frame 重算，只有整秒变化 |
| view 填充 | provider/phase/hero/week/eta/overage/age/battery_soc 来自包；`demo = (phase == AV_PHASE_DEMO)`（live 常规相位为 false）；`on_battery=false`、`charging=false`；时钟 NUL 截断保证 |
| runtime 渲染 | `resolve_view`：默认 demo view + demo countdown；若 `av_live_get_view` true → 用 live view 覆盖（live 已自带倒计时，不再叠加 demo countdown）并 `ui.live=true`；否则 `ui.live=false`。四屏顶栏按 `ui.live` 绘制 |
| 过期/断链 | 15 s 内无新的已接受包（或 USB 断开/推送停止/包被拒绝）→ `av_live_get_view` false → 立即回退内置 DEMO 视图 + `● DEMO`；不显示“假 LIVE”或把旧数据当新鲜 |
| 恢复 | 新合法包（sequence 严格递增）到达 → 下一 tick fresh=true → `ui.live=true` → `● LIVE`；若设备重启，内存序列状态清零（首次任意序列可接受） |
| 推送心跳 | host 用 `--repeat N --interval 2`（默认间隔 2.0 s）或循环 `--once` 保持 fresh；15 s = 3×5 s 预算，~2 s 推送可容忍约 7 次丢失仍保持 LIVE；停止推送后最多 15 s 内回退 DEMO（QA 验证） |
| 注意 | 设备序列号**严格递增**（`>` 非 `>=`）：同一设备跨多次 `push_device --once` 时若重放相同/更小 sequence 会被拒绝；需使用持续进程的 `--repeat`（每包递增）或 `--file` 提供更高 transport sequence（D5 QA 已考虑），或设备重启后重新计数 |

---

## 4. 硬件反馈与能力边界

### 4.1 v0.6 已实现（真机硬件 / 真实数据）

| 能力 | v0.6 实现（只读核对源码） | 来源/约束 |
| --- | --- | --- |
| **实时数据（真实快照）** | Host Bridge → `push_device.py` → AVL1 64 B → ESP-Iris RPC 0x2001/1 → `av_live` → runtime live view → topbar `● LIVE`；15 s fresh，超时回退 DEMO | `av_live.h/c`、`push_device.py`、runtime `resolve_view`、四屏顶栏；host 构建 no-op stub |
| **触觉脉冲（board haptic）** | `av_hw_init/shutdown/tick/haptic_pulse/haptic_stop/haptic_available`；device 调 `raylib_lite_example_board_haptic_init/set`；非阻塞软件计时（`ticks = ceil(duration_ms*30/1000)`，≥1 tick；强度截 0..100；时长截 ≤600 ms；后续脉冲替换；≤0/不可用即 stop）；host 全部 no-op；`haptics_on=false` 立即 `stop` 且不触发 | `av_hw.h/c`、runtime `haptics_pulse`；API 上限 100% / ≤600 ms |
| **触觉档位（runtime 实际常量）** | tap：35%（LIGHT）/ 60%（STANDARD）× 40 ms（长按触发同为 tap 档）；设置调整：30% × 30 ms；phase/provider 切换：50% × 50 ms；WARN80：60% × 80 ms；CRIT95：80% × 120 ms；OVER：100% × 200 ms；`haptics_on=false` 停止/不触发 | 设计包络 **30–100% / 40–200 ms**；注：SETTING 30 ms 为一次短确认 tick（低于 40 ms），其余落在 40–200 ms 内；**v0.6 未在唤醒时自动额外触发脉冲** |
| **BMI270 翻面 SLEEP / 唤醒** | 输入事件 `RAYLIB_LITE_GAME_INPUT_IMU` 的 `value_z`（g，板侧 `milli-g / 1000`）；当 `z <= -0.70 g` 累计 24 ticks（0.8 s @30 Hz）且 `ui.face_dnd=true` 且 `power==ACTIVE` → `power=SLEEP` + `face_sleep_latched=true`（纯黑）；期间 `z > -0.55 g` 复位（-0.70..-0.55 为保持死区）；唤醒：翻回 `z >= +0.30 g` 连续 9 ticks（0.3 s）或任意 pointer 按下 → ACTIVE；pointer 唤醒的按下被吞掉（不泄漏点击）；只唤醒翻面锁存的 SLEEP，手动 power 预览逻辑不变；不写 NVS | runtime `imu_handle` / pointer 流程；阈值/去抖见 `target_hardware_feedback_storyboard.png` |
| **顶栏 LIVE/DEMO 状态** | `● LIVE` signal `#C7FF3A` / `● DEMO` sync `#4DE8FF`，几何与 v0.5 完全一致（右缘 446、Mono 16 tr1、y_top 40、点 r4.5 @391.5）；四屏统一 | `ui.live` 不持久化；`ui==NULL` 默认 DEMO |
| **ABOUT 验收修复** | D5 `tools/qa_v06.py` 以 HUB 像素探针定位 SYSTEM row4 并进入 row3 选 ABOUT，修复 v0.5 机械导航误入 PAIR | 脚本已写；**设备最终运行/证据待主代理执行**（本代理未运行设备） |

### 4.2 仍未实现（v0.6 边界，勿在 UI/文档/发布中声称已实现）

| 硬件/能力 | v0.6 实际状态 | Wave 0 验证/风险项 |
| --- | --- | --- |
| **BQ27220 电量计**（I²C 0x55） | 未接：主屏/子页电量仍由 `av_ui_battery_demo_values()` 的 DEMO selector 决定（USB/82/12/4%）；live 包的 `battery_soc` 只是进 view 字段，尚未驱动 UI 电量 glyph/低电 pill；`on_battery=false/charging=false` | H11：BSP 默认 CEDV 为 80 mAh/25°C 临时 profile 而整机 65 mAh，需校准 SOC；充电/放电方向（DSG/电流/满电浮充）与滞回；无专用 VBUS API；低电阈值实测 |
| **CO5300 AOD / 背光** | 未接驱动：AOD/DIM/SLEEP 是应用层预览状态（AOD 纯黑画布 + 细环/数字；SLEEP 纯黑帧；DIM 黑纱覆盖），未下发面板 AOD/off/亮度命令，背光仍走默认；无烧屏/残影实测 | H3/H4/H5：CO5300 AOD 参考序列刷写/恢复、AOD 可读性（不保证原渐变）、平均电流（历史约 10 mA 条件不全）、8 h 烧屏/残影；亮度 boost/dim 实测 |
| **AI / Function 键**（GPIO7） | 未接：所有导航仍只靠触摸（单指 tap/滑动/长按）；AI 键事件未注册；启动时按住进 Vibe Mode、初始按住屏蔽未验证 | H7：上电初始按住忽略、30 ms 去抖、双击窗/1.2 s 长按/2×3 s 重置确认时序、误触统计 |
| **音频（ES8311 + NS4150B）** | 未接：`SOUND` 设置仅 UI 状态；无提示音、无麦克风/自适应提示采样、无 PA 控制；`sound_on`/`volume`/`tone` 未驱动硬件 | H10/H17：提示音 pop/削波/最大干净音量、PA 开关时序、麦克风环境 RMS ≤150 ms 采样与关闭时延、安静时段/翻面/SLEEP 静音、音频与马达 PWM 声学耦合 |
| **NAND Runway Log**（`/nand`） | 未接：LOG 柱图为静态 DEMO 样本；未写 `/nand/token_dial` 日聚合，无 30 天日志/CRC/恢复；未使用 `mosaico_nand_storage` 挂载/回收 | H15：NAND P/E/写放大、LittleFS `fsync`/`rename` 掉电原子性、坏块/满盘降级、30 天日志实际写入量、reclaim 时机；禁止自动格式化 NAND |
| **电源/休眠硬件 + 传输备选** | DIM/AOD/SLEEP 为软件预览，MCU/USB-Iris 仍在运行；无 light/deep sleep、无真实功耗降低；Wi-Fi TCP 备通道未实现（`PAIR DEVICE` 仍为演示 UI）；BLE 不在 v0.6 | H13/H14/H16：USB/TCP 时延与 100 次重连、Wi-Fi 凭据/重连/mDNS/功耗、TCP 仅认证不加密威胁模型、BLE 后置；电源实测 H4 |
| **显示/刷新基线** | 沿用 Raylib Lite 480×480 RGB565 整帧路径；未改 TE/QSPI/40 MHz 参数 | H1/H2：TE/刷新、整帧 24.3 ms 预算、烧屏/亮度长期观测 |

> 结论：v0.6 的「真机硬件」边界 = **board haptic（输出）+ BMI270 翻面/唤醒（输入）+ ESP-Iris USB RPC/AVL1（真实数据）**；其余外设仍是独立 Wave 0 课题，目标图/文档不越界承诺。

### 4.3 Wave 0 / v0.6 专项验证清单（建议主代理/D5 执行）

1. **LIVE E2E**：设备运行 v0.6 后由 `push_device.py --source codex --repeat 6 --interval 2` 实推；确认 0x2001/1 返回 status `0x00`、设备顶栏变 `● LIVE`（signal 像素探针）、数据与推进包字段一致（provider CODEX、PACE 时 `EASE OFF` caution、数值/时钟/倒计时递减 1 s/s，且 live 倒计时不与 demo countdown 二次扣减）。
2. **15 s 回退**：停止推送后确认 ≤15 s（450 ticks @30 Hz）顶栏回 `● DEMO`（sync），数据回内置样例；再推合法新包立即恢复 `● LIVE`。
3. **序列/非法包**：重复或更小 sequence 被拒且不破坏当前 live view；错误 magic/version/flags bit0=0/越界字段/64 B 长度异常被拒；时钟非 ASCII 被清洗/回落 `--:--`；连续无效请求不崩溃、不泄漏旧状态。
4. **触觉真机**：确认 `av_hw_haptic_available()` 为真；tap LIGHT 35%/STANDARD 60% 40 ms、设置 30%/30 ms、切换 50%/50 ms、WARN 60%/80 ms、CRIT 80%/120 ms、OVER 100%/200 ms 的主观强度/脉宽误差/5 kHz PWM 声噪；`haptics_on=false` 无震动；翻面 SLEEP/不可用时不残留震动（`av_hw_tick`/stop）。
5. **IMU 翻面真机**：核对 `value_z` 符号与屏幕法向轴（旧 claw 平台存在 90° 安装旋转/轴变换，必须真机标定，见 H8）；`face_dnd=true` 时翻面 0.8 s 进入 SLEEP（纯黑，0 非黑像素）；`face_dnd=false` 不自动 SLEEP；翻回 0.3 s 或触摸唤醒 ACTIVE，触摸唤醒按下被吞掉不触发页面点击；手动 DIM/AOD/SLEEP 预览不被 IMU 意外改写；无 NVS 写入。
6. **性能/内存**：30 Hz 下 `av_live_get_view`/`av_hw_tick`/顶栏绘制无堆分配、无掉帧；host `host_render_ms` 仍 ≤1 ms（v0.5 基线 0.5114 ms）；RPC 高频推送下临界区短、无竞态；live 模式无 NVS 写入。
7. **无障碍/安全**：LIVE/DEMO 对比度（17.79/14.30）像素复核、非颜色单通道；`reduce_motion` 下任何 live 圆点动效静止；包内无 prompt/路径/凭证；`push_device` 错误输出不回显敏感内容；`ui==NULL` 默认 DEMO。
8. **回归**：v0.5 安全区/文案/中文白名单/ZH 布局不回归；ABOUT EN/ZH、横滑忽略、tap/长按返回 SYSTEM row3 由 qa_v06 自动验证；`verify_firmware` 静态契约通过（runtime 不出现大写 `LIVE` 字面量）。

---

## 5. 无障碍、性能与安全

### 5.1 无障碍

- **对比度**：`● LIVE` signal `#C7FF3A` on void **17.79:1**；`● DEMO` sync `#4DE8FF` on void **14.30:1**；caution on void 13.15:1；ASH on void 6.46:1；v0.6 目标屏最低对比度 **5.38:1**（ABOUT 手势卡头部 ash on 渐变顶）；全部文本 ≥4.5:1。
- **非颜色单通道**：LIVE/DEMO 同时改变**文字标签**（`LIVE` vs `DEMO`）、**圆点**与**颜色**；超时回退后文字变为 `DEMO`，不依赖颜色识别；PACE/EASE OFF 保持 v0.5 的多通道（caution `%`/ETA/描边章 + 文本 `EASE OFF`）。
- **动效**：目标图静态满 alpha；建议的 live 圆点呼吸仅作用于 9 px 圆点的 alpha（204..255 / 60 ticks = 2.0 s），文字与对比度不降；`reduce_motion=true` → 静止；若固件保持静态（当前 D3 基线）也完全可接受。无整屏闪烁/频闪/模糊/位移。
- **触觉**：仅事件脉冲、不连续震动；尊重 `haptics_on` 与 `haptics_strength`（LIGHT/STANDARD）；失能立即停止；视觉/文字已表达相同信息，不依赖触觉唯一传递。
- **字号/安全区/CJK**：全目标最小 12 px（Mono）；所有文本在 `[24,456]×[20,460]`；无重叠；无新 CJK 字符（119 行表不变）；中文实现继续使用表内字符/短语。
- **诚实状态**：未收到新鲜包一律显示 `● DEMO`；不把旧数据/拒绝包伪装 LIVE；不显示伪造 0% 或假电量（电量仍是 DEMO selector，文档/目标均标注）。

### 5.2 性能

- **零新增全屏混合/模糊/堆**：live 路径每帧仅 `av_live_get_view`（O(1) 校验后的 64 B 拷贝 + 整数运算）与顶栏 4 字符文本 + 1 个 r4.5 圆点（与 DEMO 同成本，宽度相同无重排）；不新增全屏渐变/阴影；live 圆点呼吸若实现也只画 1 个小圆盘（30 Hz 下最多 60 tick 周期）。
- **RPC/临界区**：`av_live` 状态为静态 64 B，无堆；校验在锁外完成，临界区仅序列比较 + 64 B 拷贝；`rx_tick` 在主循环 tick 域锚定；RPC task 与 30 Hz 主循环无数据竞争。
- **触觉**：`av_hw_tick` 每 30 Hz update 一次，软件计时（`ticks_left`），无阻塞延时/无定时器线程；强度/时长边界钳制；不可用/失能即 no-op。
- **IMU**：每 IMU 事件 O(1) 阈值/计数；无滤波队列/无堆；30 Hz 下 24/9 ticks 去抖；不写 NVS。
- **Host**：v0.5 host render 0.5114 ms（≤1 ms 目标）基线不被目标图/协议改变；固件 live 渲染未新增每帧大开销；`push_device` 为离线打包 + 子进程调用，默认 2 s 间隔；`mosaico.py iris rpc` 默认 deadline 3 s / 子进程 20 s。
- **状态保存**：`ui.live`、`face_sleep_latched`、`av_live` 包与序列均为运行时内存态，不写 NVS / 不碰 `/nand`，避免无谓擦写与持久化“假 LIVE”。

### 5.3 安全与隐私

- **凭证留在主机**：claude/codex/opencode 的 token、cookie、账号、原始日志/路径只在 Host Bridge；`push_device.py` 不访问凭证、不联网、不日志化 payload/敏感路径；设备永不接收凭证。
- **包内容白名单**：AVL1 仅含配额数值（hero/week/eta/overage/age/reset_seconds/battery_soc）、时钟文本（ASCII 清洗、`HH:MM` / `MON 00:00` 或 `--:--`）、枚举（provider/phase/flags）、sequence/observed_unix；**无 prompt、token、项目路径、邮箱、账号 ID、日志行**。设备端显示文本只来自固定枚举/数值格式化/清洗后的时钟 ASCII，不直接渲染任意主机字符串。
- **校验与防重放**：精确 64 B；magic `AVL1`、version 1、flags bit0=1、全部范围与 ASCII 时钟校验；sequence 严格递增拒重复/旧包；失败原子拒绝不改状态；无 `LIVE` 假状态：last packet 不持久化，重启后必须等新包才 LIVE。
- **设备只读显示**：不回写配额、不执行 Agent 操作、无 shell、无远程审批；RPC 仅注册 0x2001/1 单方法；参数无效返回错误且不改状态；响应仅 1 B 状态码。
- **传输**：v0.6 走 USB ESP-Iris（HS、官方 Gateway/CLI 所有权）；TCP/Wi-Fi 备通道未实现，未来若启用须注意 TCP 仅认证不加密、仅可信 LAN；BLE/配对等不扩大 v0.6 攻击面。
- **拒绝服务面**：固定 64 B 小包、校验在临界区外、临界区 O(1)；错误包/重复包不消耗内存；`--dry-run` 不触设备；`push_device` 子进程失败/超时不泄露 payload。

---

## 6. 目标图审计结果与规格索引

### 6.1 自动审计摘要（`design/polish-v0.6/layout-audit.json`）

- `summary.all_checks_passed = true`；`sheets_all_checks_passed = true`；3 屏审计（`main_live_en` 20 项、`about_live_en` 24 项、辅助 `main_demo_en` 20 项）全部通过；安全区 `[24,456]×[20,460]` 零例外；任意文本/箭头 ink 两两不相交；最小字号 **12 px**；全部字号在烘焙表；CJK 白名单通过（119 行表、SHA-256 见 §2.6；v0.6 目标零中文新增）；全部文本对比度 ≥4.5，最低 **5.38**。
- 顶栏专项：`topbar_live_contrast_ge_4_5=true`（17.79）、`topbar_demo_contrast_ge_4_5=true`（14.30）、`topbar_label_exact=true`、`topbar_geometry_v05=true`、`topbar_dot_text_color_match=true`、`topbar_right_ink_inside_safe=true`（LIVE ink 右 445 ≤456）、`topbar_present=true`。
- Hint：MAIN ink `[136,446,343,455]`（Mono 12 tr1 ash，y_top=442，底 455≤458）；ABOUT ink `[172,444,307,456]`；ABOUT 卡片底 424 → hint ink 顶 444 间距 **20 px**（`content_clears_hint_gap_ge_12=true`）。
- MAIN：`text_clears_ring_band=true`（重叠像素 0）；章内缩 `[177,273,303,309]` 包含 `EASE OFF` ink `[200,284,281,297]`。
- 标注图：
  - `compare_demo_vs_live` 1620×930，48 文本，无越界/重叠、烘焙字号、CJK 通过；
  - `hardware_feedback_storyboard` 1600×960，43 文本同上 + `sleep_frame_pure_black=true`（SLEEP 帧 480×480 最大像素值 0，非黑 0%）+ `three_frames_480x480=true`；
  - `live_data_flow` 1600×1090，125 文本同上；包含 64 B 字段图/偏移 0..64 与安全边界。

| 审计屏 | min px | min contrast | hint ink | 顶栏 ink / 圆点 | 备注 |
| --- | ---: | ---: | --- | --- | --- |
| `main_live_en` | 12 | 6.46 | `[136,446,343,455]` | LIVE `[405,45,445,57]`；点 `[387,46.5,396,55.5]` | 20/20 通过；环带重叠 0 |
| `about_live_en` | 12 | 5.38 | `[172,444,307,456]` | LIVE `[405,45,445,57]`；点同上 | 24/24 通过；内容→hint 20 px |
| `main_demo_en`（对比图左，辅助） | 12 | 6.46 | `[136,446,343,455]` | DEMO `[404,45,445,57]`；点 `[387,46.5,396,55.5]` | 20/20 通过；v0.5 基线 |

### 6.2 对比度表（`current-vs-target.json`）

| 对 | 对比度 | 结论 |
| --- | ---: | --- |
| `LIVE` signal `#C7FF3A` / void | **17.79** | ✅ 远高于 4.5 |
| `DEMO` sync `#4DE8FF` / void | **14.30** | ✅ |
| `BONE` / void | 18.06 | ✅ |
| `CAUTION` / void | 13.15 | ✅ |
| `EASE OFF` caution / 描边章底（记录值） | 11.34 | ✅（`chip` 文本实测） |
| `ASH` / void | 6.46 | ✅ |
| ABOUT 头部 `ASH` / 卡片渐变顶 | 5.38 | ✅（v0.6 目标最低） |

---

## 7. 与并行实现的偏差、已知风险与验收建议

1. **目标图为离线基准**：v0.6 设备验收待主代理整合构建、安装/刷机与 `qa_v06 --device --host --tag final`；本代理未触碰设备、未运行共享 build、未 git commit。目标图数据 `CODEX PACE 59% / 45m / 03:40:08 → 00:06` 是内置 CODEX PACE 样例值；`push_device --source codex` 的 `snapshot_codex_pace` 实际为 `52% / 40m / 03:12:08 → 23:38 / WK 67%`。QA 应校验：`● LIVE` 绿色像素/文字、provider `CODEX`、`EASE OFF` caution、值等于推送包且倒计时递减、15 s 后回退 `● DEMO`。
2. **ABOUT 版本/布局**：当前 `av_about_view.c` 仍写 `TOKEN DIAL v0.5.0`（CMake 0.5.0），主代理计划改 0.6.0；若未改，目标 `target_about_live_topbar_480.png` 的版本字符串会与实机差 1 字符版本号（布局/对比度不受影响）。另 v0.5 实机 ABOUT 布局与 v0.5/v0.6 目标布局略有差异（见 §1.2），验收应检查 LIVE 顶栏、文案、安全区、对比度，不做像素级强制。
3. **v0.5 视觉漂移**：实机材质/部分排版与 v0.5 目标不同（颜色数/平滑边低）；v0.6 目标是设计参照，不应要求实机复刻 v0.5 目标材质；硬约束为安全区/文案/对比度/CJK/状态语义/LIVE-DEMO 顶栏几何。
4. **触觉档位**：目标图标注包络 `30–100% / 40–200 ms`；实际 runtime 常量中 SETTING 为 `30% / 30 ms`（一次短确认 tick，略低于 40 ms），其余为 tap 35/60% 40 ms、SWITCH 50% 50 ms、WARN80 60% 80 ms、CRIT95 80% 120 ms、OVER 100% 200 ms；api 上限 100% / ≤600 ms。**v0.6 未在唤醒时自动额外触发触觉脉冲**（唤醒按下只吞手势）；storyboard 已如实标注并在底部列 6 档 profile。若主代理调整常量，请同步更新目标图/文档。
5. **IMU 轴与阈值**：runtime 假设 `value_z` 已是屏幕法向 g 值（`RAW/1000`）；旧 claw 平台记录 BMI270 相对屏幕安装旋转 90°（硬件矩阵 C2/H8），必须真机确认符号与轴向；若轴不对需在 board/runtime 适配后再验收 0.8 s 翻面 SLEEP / 0.3 s 翻回唤醒。`face_dnd=false` 时不自动 SLEEP；手动 power 预览不被 IMU 意外改写；pointer 唤醒按下被吞掉是预期行为（避免穿透点击）。
6. **电量与硬件边界**：live 包虽含 `battery_soc`，主屏/子页电量仍由 demo selector 决定（`on_battery=false/charging=false`）；目标主屏为 USB 无电池 glyph，与契约一致；不要把 live 数据误读为真实电量已接入。BQ27220、CO5300 AOD/背光、AI 键、音频、NAND Runway Log、Wi-Fi TCP 备通道仍未实现（见 §4.2）。
7. **序列严格递增**：`av_live` 拒绝 `sequence <= last_sequence`；设备重启前再次 `push_device --once` 可能因同序列被拒（D5 已处理：使用 `--file` 提升 transport sequence 或循环 repeat）；手工测试建议用 `--repeat 0 --interval 2` 或重启设备/换更高 sequence。`--repeat 0` 持续到 Ctrl-C。
8. **live 圆点动效**：目标静态满 alpha；可选 204..255 / 60 ticks 呼吸仅为建议，非验收硬要求；当前 D3 顶栏为静态圆点也可接受；`reduce_motion` 必须静止（若实现动效）。
9. **中文**：v0.6 目标无中文新增；`av_ui_cjk_strings.txt` 119 行未改；中文实机路径（v0.5 的 `关于/额度在这里，凭证留在主机。` 等）继续受 `verify_ui_assets.py` 与字表校验约束；未出 ZH v0.6 目标图。
10. **v0.5 QA 证据缺口**：`final/about.png` 是 PAIR 误拍；v0.6 final 证据须由 `qa_v06.py` 重新采集（ABOUT + LIVE/回退）；本代理的 `layout-audit.json` 仅证明目标图/标注图离线合格，不替代设备证据。

---

## 8. 范围与合规

- 本代理仅新建/修改 `D:\Mosaico\token_dial\design\polish-v0.6\**`（`render_targets_v06.py`、5 张 PNG、`layout-audit.json`、`current-vs-target.json`）与 `D:\Mosaico\token_dial\docs\polish-v0.6.md`；未编辑固件、工具、证据或其他文档，未运行刷机/restart/仿真构建，未连接设备，未 git commit。
- `render_targets_v06.py` 对 `design/polish-v0.5/`、`polish-v0.4/` 与 `evidence/firmware/v0.5/**` 只读（导入前 `sys.dont_write_bytecode=True`，无 `__pycache__` 残留）；所有输出落在 `design/polish-v0.6/`，重复运行字节一致（SHA-256 见 §0）。
- 中文文本零新增；所有非 ASCII 符号（`· ≈ → × ●` 等）仅由具备字形的 Mono/CJK/Display 字体承载或矢量绘制；无 emoji、无外链资源、无时间戳/随机数。
