# Agent Vane · Token Dial — 配额罗盘（ESP-Mosaico）设计交付包 v0.2.0

> **当前固件 v2.6 · ZERO SWEEP 启动动画 + NIGHT DIAL 待机画面实装（2026-12-26）**：Token Dial **2.6.0** 已安装并完成真机验证（安装后 boot `6619294014440398376`，`crash_count=0`）。**ZERO SWEEP / 归零扫针**：首帧 `render()` 即 p=0 基帧；30 tick（1000 ms）内完成轨道描出 / 刻度擦亮 / 铭牌进入 / 主题色探针 420°→120° 扫回零位 / 收束，p=30 交接真实 MAIN 并叠 4 tick α100 黑纱；`reduce_motion` 为 12 tick（400 ms）静态铭牌硬切；任意触摸/AI 键一个 tick 内跳过并吞掉输入，面朝下/录音/重置取消；boot 不显示任何数据/状态/时间，无音频/触觉/亮度/NVS 写。**NIGHT DIAL / 夜航罗盘**：480×480 纯黑、圆心 (240,236) R96 的 300° 开环，FULL（6px）环内 64px 本地时钟 + 32px 余量与环下 WK/30D + RESET，LITE（5px）省次窗与 RESET，SLEEP 纯黑 1 帧后零提交；时钟仅由 AVL1 `observed_second_of_day + age_seconds` 外推（23:59→00:00 回绕），STALE 15s 起珠链 + `~NN%` + 灰时钟（≤120s）→隐藏时钟（>120s）→>30min 自动回退 SLEEP，DEMO/UNPAIRED 仅手动预览显式标记；DND 夜间 [22:00,08:00) glyph + 真实 `0x51` 亮度（FULL 30/夜 20、LITE 20/夜 15、SLEEP 0、唤醒恢复用户亮度，全部先 flush(250ms) 再写、NVS 不写）；10 分钟四相位 2px 像素移位；空闲 60s→FULL（数据不可用直接 SLEEP）、+240s→LITE（仅 `aod_enabled`）否则 SLEEP，面朝下 0.8s→SLEEP 锁存；AI 键/触摸待机只唤醒并消费（长按不录音、不进 AGENTS、无音/无触觉），进入待机立即 `av_audio_stop + av_hw_haptic_stop`，待机无 voice overlay/fade/page-cache，稳态 ≤1 帧/分钟、SLEEP 0 帧。**验证**：真机 boot/standby 专项 **24/24 PASS**（boot 日志 tick 30/12、静音窗口 0 行、LITE/FULL LIVE 日/夜亮度 30/20/15/0、SLEEP 单帧零续帧、AI TAP 唤醒 consume、STALE 18s、自动 idle 60s→DIM 与触摸唤醒恢复 100）；`verify_firmware` **9/9**（model 460 checks，gesture `tap=e77a29e78d20 / swipe_right=2f95b89dd6cb / swipe_left=1eebcb608198`）；`verify_boot_standby` **20/20**；`verify_standby_frames` **15/15**；契约 **22/22**、UI assets 0 errors/5 warnings、Bridge **316 tests OK**；`qa_v20` **20/20**、`qa_v21` **8/8**、`verify_hw_feedback` **21/21**、`test_dnd_sound` **10/10**、亮度压力 **120/120**。设计与证据：`docs/polish-v2.6.md`、`docs/research-boot-animation.md`、`docs/research-standby-screen.md`、`/design`、`design/polish-v2.6/`、`evidence/firmware/v2.6/`、`evidence/release/v2.6-boot-standby.json`。真机硬件边界：CO5300 面板级 AOD (`0x39`)/局部刷新/熄屏仍属未验证能力，未接入；物理 AI 键按压未人工验证；当前设备偏好已恢复（brightness 100 / lang 中文 / SIGNAL / 30D on / 5H / sound off / haptics on STANDARD / dnd true）。

> **项目代号：Agent Vane**（GitHub 公开仓库 [`Arothurk/Agent-Vane`](https://github.com/Arothurk/Agent-Vane)）。首款产品是 **Token Dial / 配额罗盘**：一台为 ESP-Mosaico 打造的硬件融合配额仪表。
>
> 设计代号：**RUNWAY // 余量开环**  
> 一句话：`还剩多少，一眼知道。/ Know your runway.`  
> 状态：**设计基线 + 硬件融合研究 + 交互原型 v0.2 + 静态视觉稿 v0.2 + Bridge Mock v2 + Host Bridge v0.2 + Token Dial 固件 v2.6「ZERO SWEEP 启动动画 + NIGHT DIAL 待机画面」（英/中双语、MAIN / DETAIL 三标签 / Hub 2×3 磁贴 / 6 子页 / ABOUT 手势指南、转场与统一 2 s 呼吸、NVS v2 持久化、真实 CO5300 亮度 + 防死锁 + 待机亮度策略、LEDC 触觉 + 强度缩放 + DND 门控、ES8311 合成提示音、**ESP-Iris RPC 0x2001/1 实时快照 → `● LIVE` / 15s 过期保留最后真实读数 `● STALE`（不再回退假 DEMO）**、**真实 OpenCode Go 官方 usage → `opencode_live.py` → 常驻 `push_service` 心跳 + 登录自启 supervisor**；**5H / WK / 30D 三窗口真实数据上屏**；**远程配置 RPC 0x2001/2/3/4（AVC1 24B SET/GET + ACTION）**；**离线本机 Web 控制台 `av_bridge.webui` 2.6（响应式侧栏 + 实时预览随设置联动 + 中文设置面板 + 真实截图 + 偏好表单 + 远程控制 / 服务 / Agents / `DIAL VOICE TARGET` + `/design` 设计可视化）**；真机已安装 `2.6.0`；`qa_v20` **20/20**、`qa_v21` **8/8**、硬件反馈 **21/21**、DND/声音 **10/10**、boot/standby 专项 **24/24**）；未改 `homing/`、`desk_clock/`、`esp-mosaico-claw/` 源码。
>
> **发布状态（v0.2 设计包 + v2.6 固件 · 非量产）**：公开仓库包含设计/原型、Host Bridge（适配器 + daemon + live 采集 + 真实 OpenCode 采集 + 常驻推送服务 + 本机 Web 控制台 + 登录自启 supervisor）、Token Dial 固件源码/证据，以及真机安装与验证证据。真机当前运行 Token Dial `2.6.0`：**没有常驻 `push_service` 心跳超过 15s 时保留最后一份真实读数并显示 `● STALE`（不再用 DEMO 假数据覆盖）；只有从未收到过 LIVE 快照时才显示 `● DEMO`**。运行 `python -m av_bridge.host_supervisor`（或 `bridge/scripts/register_startup.ps1` 注册的登录启动项）会常驻 Web 控制台 `127.0.0.1:8791` 与 `push_service`（OpenCode 官方凭证有效时持续 `● LIVE`；无可靠 ETA 时显示 `OUT —`）。本机也可运行 `python -m av_bridge.webui`（默认 `127.0.0.1:8765`，端口占用时 `--port 8791`）修改偏好、查看设备截图与远程切屏。v2.6 已实装 ZERO SWEEP 启动唤醒与 NIGHT DIAL 软件待机家族（FULL/LITE/SLEEP、自动 idle、诚实 STALE/DEMO 规则、真实 0x51 亮度、AI 键/触摸唤醒消费、帧门控）；AOD 面板命令（`0x39`）/局部刷新、adaptive chime 声学分析、真实电池/配对 UI 与物理 AI 按键等仍未实装，完整审计与边界见 `docs/polish-v2.6.md`。
> **项目结构**：设计文档、视觉稿、Mock 与交互原型在根目录（`docs/`、`design/`、`prototype/`、`mock/`）；Host Bridge 位于 `bridge/`；固件源码快照位于 `firmware/token_dial/`（独立官方 Vibe 工作区 `D:\Mosaico\agent_vane_ws` 的构建副本）；构建、QA、备份清单、刷机与真机验证证据位于 `evidence/firmware/`；各版目标图与规格见 `design/polish-v0.3|v0.4|v0.5|v0.6|v0.7|v0.8|v0.9|v1.0|v2.0|v2.1|v2.2|v2.3|v2.4|v2.5/` 与 `docs/polish-v0.3|v0.4|v0.5|v0.6|v0.7|v0.8|v0.9|v1.0|v2.0|v2.1|v2.2|v2.3|v2.4|v2.5.md`（v2.5 动效/中文化/调研证据见 `evidence/firmware/v2.5/`、`design/polish-v2.5/`、`docs/research-boot-animation.md`、`docs/research-standby-screen.md`；v2.4 卡死修复/声音/DND/触觉强度见 `evidence/firmware/v2.4/` 与 `design/polish-v2.4/`；v2.3 硬件反馈/性能见 `design/polish-v2.3/` 与 `evidence/firmware/v2.3/`；v2.2 页缓存见 `evidence/firmware/v2.2/`；v2.1 语音目标/滑动/美学见 `design/polish-v2.1/` 与 `evidence/firmware/v2.1/`；本机控制台说明见 `docs/local-console.md`）。

---

## 1. 先看什么

| 想做什么 | 打开这个 |
| --- | --- |
| **体验交互原型 v0.2**（推荐） | 双击 `prototype/index.html`（Chrome/Edge，1440×900 或 1200×800） |
| 看 v0.2 全貌 | `design/mockups/24_v2_feature_sheet.png`（1920×3080，23 格总览；`00_overview.png` / `contact-sheet.png` 同版） |
| 看新增单屏稿 | `design/mockups/14`–`23`：大字、低电、AOD、SLEEP+DND、Runway Log、设置 Hub 与 DISPLAY/SOUND/SYSTEM/FOCUS |
| 看硬件融合结论 | `docs/hardware-fusion.md` + `docs/hardware-capability-matrix.json` |
| 看功能与设置全集 | `docs/feature-settings-v2.md` |
| 看 Bridge 协议与数据 | `docs/bridge-protocol-v2.md` + `mock/`（schema + 9 快照 + 5 本地状态样例） |
| 看最终冲突裁定 | **`docs/DECISIONS.md`（D1–D12，冲突以它为准）** |
| 看主设计规范 / 调研文案 | `docs/design-spec.md`、`docs/research-and-copy.md`、`docs/copy-matrix.json` |

原型为单文件 HTML（约 262 KB），**无 CDN、无外链、无外部图片**，仅相对引用 `assets/fonts/` 的 OFL 字体。

### 原型操作速览

- **设备内**：点环 → PULSE；详情/账本/LOG 三标签；下滑 → 设置 Hub；Hub 内 6 行进入 DISPLAY / SOUND / HAPTICS / FOCUS / SYSTEM / PAIR DEVICE；AI 键短按/双击/长按 1.2s；面朝下/睡眠熄屏；AOD/DIM 预览。
- **右侧 INSPECTOR**：
  - `STATE` 9 状态：NORMAL / PACE / 80% / 95% / OVER / STALE / OFFLINE / UNPAIRED / DEMO（键盘 `1–9`）
  - `SCREEN`：MAIN / PULSE / LEDGER / LOG / DECK / PAIR，以及 HUB / DISPLAY / SOUND / HAPTICS / FOCUS / SYSTEM 跳转
  - `06 POWER / MODE`：`USB / BAT 82% / BAT 12% / CHG 4% / BAT 4%` + `ACTIVE / DIM / AOD / SLEEP`
  - 设备：亮度、语言 中文/EN、LARGE TYPE、AOD、RM OFF、提示音、触觉、免打扰 22–08、面朝下 DND
- **URL 参数**（用于固定演示/截图）：`state`、`screen`、`tab`、`agent`、`lang`、`face`、`faceDnd`、`powerMode|mode`、`aod`、`power`、`soc`、`charging`、`large`、`bright`、`sound`、`volume`、`tone`、`adaptive`、`haptics`、`vibe`、`pulse`、`quiet`、`rm`、`bridge`、`lead`。示例：
  - `?state=normal&screen=main&lang=zh&large=1`
  - `?state=normal&screen=main&lang=zh&power=battery&soc=12&charging=0`
  - `?state=normal&screen=main&lang=zh&powerMode=aod&aod=1`
  - `?state=normal&screen=log&lang=zh`
- 原型时钟为模拟值（本地 2026-12-24 20:25:52 起走）；数值均为演示样本；电池/振动/提示音为前端模拟，不请求麦克风。

---

## 2. v0.2 新增了什么（硬件融合重点）

### 2.1 电源感知与低电

| 项 | 设计（最终口径以 `DECISIONS.md` D8 为准） |
| --- | --- |
| 供电定位 | **USB 桌面常电仪器**；65 mAh 电池只作短时兜底，不显示“还能用 X 分钟/小时”，不主动调用关机 |
| 主屏电池 glyph | 仅**确认电池放电**时显示在顶栏右侧（18×10 图标 + SOC）；确认 USB 供电/充电时隐藏；不改变环心、主数字、状态章 |
| 低电分级 | `SOC≤15%` 且未充电：glyph 转 caution + `12% LOW`，进入省电（亮度上限约 30%、停装饰动效、关 AOD/自适应提示、非关键告警静默）；`SOC≤5%` 转 over，主屏下方出现克制低电条 `LOW POWER · 4% · 请插电`（非模态）；`>20%` 滞回退出 |
| 真实读数 | BQ27220（0x55）；5s 采样、充电三拍约 15s 锁存、无公开 VBUS API；电量计不可用显示 `—` 并隐藏 glyph；USB 插拔不唤醒/不切页（真机时序 Wave 0 验证，原型为即时模拟） |
| SYSTEM 页 | `PWR · 电池 12% · 未充电`、`LOW POWER · 插电`、语言、RUNWAY LOG 清除（长按 2s）、UNPAIR、FACTORY RESET（长按 2s + 再次确认）、隐私句 |

### 2.2 电源/交互模式（显示态 + 正交 MUTE）

| 模式 | 触发/行为 |
| --- | --- |
| **ACTIVE** | 正常亮屏；按 Vibe 只读亮度 ≤60% 为上限；过渡 ≤30fps，稳态静止 |
| **DIM** | 60s 无触摸/AI 后，约 30% 亮度、停一切动效；触摸/AI 回 ACTIVE 并给 10s 提亮窗口 |
| **AOD（条件能力 / v0.2 原型预览）** | **默认 OFF**；仅 `timeout=0` 且 Wave 0 通过（CO5300 AOD 序列可逆、≤15 mA、8h 无烧屏/残影、唤醒恢复亮度）才允许启用，否则回退 DIM/SLEEP。视觉：纯黑，居中 `(240,240)`、`R=84`、8px、300° 细环 + 极小 `5H` + 36px `64%`；20% 亮度、≤1fps、每 10 分钟整组跳移 2px；无 ETA/reset/底条/LIVE |
| **SLEEP + DND** | 面朝下连续 0.8s、手动睡眠或空闲达阈值；**全黑熄屏（不显示 AOD 内容）**，全静默；翻回/触摸/AI 唤醒，首次输入只唤醒不执行动作；不补播离线/睡眠期间告警 |
| **MUTE**（正交） | 仅抑制声音+触感，屏幕照常；手动静音/免打扰时段 22:00–08:00/时钟不可信时显示顶栏斜线喇叭 glyph（AOD 不显示） |
| 优先级 | 面朝下/手动睡眠 > AOD/DIM/ACTIVE；≤15% 省电压过 AOD；MUTE 仅压输出；平台/锁屏接管期间让出 display，不抢不闪回 |

### 2.3 大字模式 / 简化模式

- 主屏：hero **112px + 40px `%`**、ETA 34、状态章高 44/字 22、重置行 26、周条 20/22；实测仍保留 provider 行、`LEFT · 剩余` 与 `3d04h` 在安全区，**仅隐藏 80%/95% 环内短副文与 DEMO 小字**。
- 子页/账本：字号与行高提升，命中区只增不减，可纵向滚动。
- 入口：DISPLAY 子页 / Inspector / URL `large=1`。

### 2.4 Runway Log · 本地 30 天聚合

- 详情页第三标签 **LOG**（`PULSE | LEDGER | LOG`）：7 天 `DAILY PEAK USED %` 柱图（>80% 柱用 caution 斜纹），摘要 `RESETS 4 · WORST 95% · NAND LOCAL`，隐私说明“仅每日聚合 · 不存提示词 / Daily aggregates only · no prompts or logs”。
- 只存每日聚合（`date, peak_5h_used_pct, peak_wk_used_pct, resets_5h, alerts_count`）于 `/nand/token_dial/`，30 天环形覆盖，约 1KB 量级（保留 8 KiB 余量），原子写入；坏槽/坏头只降级 LOG/System，不影响主屏/告警；清除/恢复出厂需 2s 长按确认。
- 不存 token 明细、费用、提示词、项目名、邮箱或会话标题；无 streak/排行/彩带/抽卡。

### 2.5 COMMAND DECK 2.0 · 设置中心

- **单屏 6 行 Hub（视觉稿 52px / 原型 56px 行高，间距 8px，整行命中含间距 ≥60px）**：`DISPLAY / SOUND / HAPTICS / FOCUS / SYSTEM / PAIR DEVICE`，每行带实时摘要。
- **DISPLAY**：亮度 20–100、LARGE TYPE、AOD ON/OFF（能力不可用显示 UNAVAILABLE）、REDUCE MOTION、60s DIM 只读、超时来自 Vibe 只读。
- **SOUND**：SOUND 默认 OFF、音量 20–100（默认 35%）、TONE `RELAY / SOFT`、ADAPTIVE CHIME 默认 OFF（仅事件提示前约 150ms 采样环境噪底，只留标量、不录音不上传、不请求麦克风）、TEST。
- **HAPTICS**：跟随 Vibe `haptics=0` 时显示 `VIBE OFF` 并禁用；强度 `LIGHT / STANDARD`；TEST 脉冲；ACK 20ms/30%、轻 60ms、95% 2×60ms、OVER 260ms。
- **FOCUS**：免打扰 22:00–08:00（默认 ON）、面朝下 DND（默认 ON）、告警预算 `once per window/level`、ACK 当前提醒（仅静默当前周期，不改环/数字/状态章/去重账本）。
- **SYSTEM**：语言 中文/EN、供电/电量、RUNWAY LOG 清除（长按 2s）、UNPAIR（二次确认）、FACTORY RESET（长按 2s + 再次确认；仅清 `token_dial` 私有 NVS/日志/配对，保留 Vibe 全局偏好）、关于与隐私句 `额度在这里，凭证留在主机。/ Quota here. Credentials stay home.`。
- **字体/口径**：Vibe `brightness/lang/timeout/haptics` 只读；不写 Vibe 命名空间；应用偏好写私有 NVS/host 只读镜像，不云同步。

### 2.6 多来源与多窗口范围

- v0.2 原型可切 **Claude Code / Codex / OpenCode 三个预制来源**（Inspector 三按钮、左右滑/方向键/双击 AI 循环切换；真实应用一次只显示一个活动来源）；不合并不同来源数据；每来源独立快照/日志/告警去重。
- **OpenCode（第三预置来源，详见 `DECISIONS.md` D12）**：`provider=opencode`、`agent_label=OPENCODE`、`source_id=opencode-main`（已加入 schema）；OpenCode Go 官方额度走 `GET /api/experimental/usage/limits` 或 Go usage endpoint（`rolling`→5H、`weekly`→WK、`monthly`→第三窗口 `30D/extra`，最多 3 窗）；`opencode stats --json` 只是本地会话估算，仅以 `local_estimate` 出现在 LEDGER，**不得**换算成剩余%进入主环/ETA/告警/LOG；Console/Go 凭证只留 Host。
- 协议 v2 支持最多 4 个来源配置与每来源 1–3 个窗口（`5H(300m)` / `WK(10080m)` / `EXTRA`）；v0.2 预置 3 来源 + 最多 3 窗口；>3 来源管理/SOURCES 页/四来源完整切换为 **v1.1**。原型以 5H/WK 演示，OpenCode 30D 窗口见 `mock/snapshot_opencode_normal.json` 与 PULSE 规范。
- 主窗口自动选择：`blocked/used≥100` > 最早可靠 ETA 耗尽 > 最低剩余；同级 `5H > WK > EXTRA`；60s 滞回（触顶立即抢占）；底条只放次优窗口。

---

## 3. 设计系统与已裁定口径

- **主视觉 RUNWAY // 余量开环**：黑底、300° 开环（R146、16px、圆心 240,212）、亮弧=剩余、8px 信号帽、骨白/琥珀/橙/红语义色；配色见 `design/tokens.json`。
- **主屏**：顶栏无时钟，仅 `TOKEN DIAL // 01` + 状态；环内 `{CLAUDE CODE | CODEX | OPENCODE} · {5H | WK | EXTRA}`；示意基准本地 20:25:52，Claude 5H `02:14:08 → 22:40`、95% `00:18:00 → 20:44`、离线最后同步 `20:22`；OpenCode 样例 5H `03:05:08 → 23:31`；周窗 `3d04h → MON 00:00`。
- **ETA 取整**：`<60m` 按 1 分钟（`≈23m` 合法）；`≥60m` 按 5 分钟；不可靠 `—`。
- **STALE**：年龄 `>30min (1800s)`；原型样例 **32m**（观测 19:53:52）；`resets_at` 已过直接 `— / 等新读数`；时钟不可信显示 `WAITING CLOCK · 等待对时`，不显示假倒计时。
- **触感/告警**：OVER 260ms；默认静音；95% 短副文 L1 `留把劲，等重置 / Hold the big push.`；告警每级每周期一次，回差 +2pp。
- **文案**：`docs/copy-matrix.json` 共 346 个双语词条（旧 198 + v2 148，20 个前缀分组）+ 4 个来源显示名，禁用短语 11 条。

---

## 4. 文件地图（v0.2）

```text
token_dial/
├─ README.md                              ← 本文件
├─ docs/
│  ├─ DESIGN_BRIEF.md                      初版共享设计 Brief + 一致性补丁
│  ├─ DECISIONS.md                         D1–D12 最终冲突裁定（优先）
│  ├─ design-spec.md                       初版视觉/交互规范（v0.1.1 头部已标注补丁）
│  ├─ research-and-copy.md                 6 路调研、参考转译与初版双语文案
│  ├─ feature-settings-v2.md                v0.2 功能/设置/模式/大字/日志/ACK/首启/验收（504 行）
│  ├─ hardware-fusion.md                    Mosaico 硬件融合研究 + 17 项 Wave 0（400 行）
│  ├─ hardware-capability-matrix.json       16 模块 × {证/测/缺} × 阶段归属
│  ├─ bridge-protocol-v2.md                 Host Bridge 协议 v2（245 行）
│  ├─ technical-spec.md                     GSP+Canvas/Raylib、数据源、安全、发布基线
│  └─ copy-matrix.json                      346 双语词条 + providers 显示名 + 11 禁用短语
├─ design/
│  ├─ tokens.json / tokens.css              色板/字体/几何/时长 Token
│  ├─ brand/                                mark/wordmark/lockup/icon（64×64 RGBA 2,465 B）+ PNG 预览
│  └─ mockups/                              28 PNG：24 张 480×480（含 17b studio 与 25 OpenCode）+ 4 张总览/联系表
│      ├─ 01–07、13 主屏状态（normal/pace/80/95/over/offline/demo/unpaired）
│      ├─ 08–11 详情 / 账本 / 指令舱 / 配对
│      ├─ 14 main_large_type / 15 main_low_battery / 16 AOD / 17 sleep（纯黑）+ 17b studio
│      ├─ 18 ledger_log / 19 command_deck_hub
│      ├─ 20 display / 21 sound / 22 system_power / 23 focus_haptics
│      ├─ 25_main_opencode_zh.png（OpenCode 第三来源样例：OPENCODE · 5H，62%，reset 03:05:08 → 23:31，WK 70%）
│      └─ 00_overview / 12_states_contact_sheet / contact-sheet / 24_v2_feature_sheet（23 格总览，OpenCode 单稿为 25）
├─ prototype/
│  └─ index.html                           单文件交互原型 v0.2（约 262 KB，内联 CSS/JS/SVG；无外链）
├─ mock/                                    15 JSON：schema.json + 9 快照（含 OpenCode）+ 5 本地状态/配置样例
│  ├─ schema.json                            Draft 2020-12，schema_version 2；provider 含 opencode，agent_label 含 OPENCODE
│  ├─ snapshot_{claude_normal, codex_pace, opencode_normal, warn80, crit95, over, stale, offline, demo}.json
│  └─ {sources,device_power,history_runway_log,settings,alert_ack}_example.json（sources 含 OPENCODE 5H/WK/30D）
├─ tools/
│  ├─ generate_mockups.py                   重生成全量视觉稿 + 汇总板 + 字形/拟合/电池 glyph/OpenCode 校验
│  ├─ make_brand_assets.py                  重生成品牌 SVG/PNG
│  ├─ capture_prototype.py                  无头 Chrome 截取 16 张原型图 → evidence/prototype
│  ├─ verify_prototype.mjs                  CDP 自动审计（33 用例，含 3 来源）→ evidence/verification/prototype-audit.json
│  └─ verify_deliverables.py                交付物总审计（23 项，含 schema 9/9 与 OpenCode）→ evidence/verification/deliverables-audit.json
├─ bridge/                                    Host Bridge v0.2：三来源适配器 + 本地只读 daemon
│  ├─ av_bridge/snapshot.py                    v2 快照构造/派生/主窗选择/可选 Schema 校验
│  ├─ av_bridge/adapters.py                    Claude Code / Codex / OpenCode 官方归一化 + 本地估算隔离
│  ├─ av_bridge/daemon.py + __main__.py        127.0.0.1:8765 只读 HTTP（/health、/snapshots、/snapshot/<source>）
│  ├─ tests/                                  51 个 unittest（适配器 31 + daemon 20）
│  └─ README.md                               启动、端点、安全与 OpenCode 官方/估算边界
├─ firmware/token_dial/                       固件首版源码快照（Raylib Lite，480×480 / 30Hz，ASCII 演示主屏）
│  ├─ components/app_game/                    纯 C 状态模型：3 provider × 7 演示 phase + 样例表 + host 测试
│  ├─ components/app_game_runtime/            Raylib Lite 渲染器 + 触摸 tap/左右滑手势
│  ├─ main/、CMakeLists.txt、game.sim.json 等 官方 Vibe blank 模板工程配置
│  └─ IMPLEMENTATION.md                       本轮实现契约/文件所有权/验收记录
├─ assets/fonts/                            Rajdhani / JetBrains Mono / Noto Sans SC + OFL 文本
└─ evidence/
   ├─ prototype/                            16 张 1440×900/1200×800 标准截图（v0.2 重生成）
   ├─ prototype-v2/                         20 张 v0.2 功能专项截图（含 19/20 OpenCode 主屏与 PULSE）
   ├─ verification/prototype-audit.json     33 用例审计结果（ok=true，0 失败）
   ├─ verification/deliverables-audit.json  交付物总审计结果（ok=true，23 项）
   ├─ mockups/                              verification.txt（rev 3）、渲染日志、裁切/放大预览
   ├─ firmware/
   │  ├─ build/                             v0.1 .irisfw 产物、Host 仿真日志、Iris 构建日志与校验和
   │  ├─ qa/                                v0.1 verification.json（9/9 PASS）、summary.md、帧/回放证据
   │  ├─ v0.3/                              v0.3 构建（1.47 MiB `.irisfw` 846,370 B）、真机安装日志、final QA 矩阵（32 图）
   │  ├─ v0.4/                              v0.4 构建（2.33 MiB `.irisfw` 1,425,599 B）、final QA（30 图/93 手势/13 长按）、verified/ 复核
   │  ├─ v0.5/                              v0.5 构建（2.35 MiB `.irisfw` 1,438,334 B）、final QA（30 图/NVS/AOD/子页/安全区）、device/ 手工 ABOUT + NVS 跨重启
   │  ├─ v0.6/                              v0.6 构建（2.35 MiB `.irisfw` 1,441,006 B）、QA quick、LIVE 推送/过期回退截图、契约/preflight
   │  ├─ v0.7/                              v0.7 构建（2.36 MiB `.irisfw` 1,448,946 B）、真实 OpenCode LIVE final QA、fixtures/自检样本、device/ 手工 LIVE/回退截图
   │  ├─ v0.8/                              v0.8 构建（2.36 MiB `.irisfw` 1,451,953 B）、37/37 QA（直接触控 + 5H/WK/30D lens + 真实 LIVE + 回退）
   │  ├─ v0.9/                              v0.9 构建（2.40 MiB .irisfw 1,470,533 B）、61/61 QA（控件设置页 + accent/30D/默认窗口 + AVC1 RPC + LIVE）、device/ WebUI 真实链路与 NVS 重启持久化
   │  ├─ device/                            v0.1 刷机/安装记录、备份清单与实机截图
   │  └─ platform-report.md                 平台/构建/刷机预检与执行补记
   ├─ release/github-push.json              公开仓库发布记录与提交 SHA
   └─ brand/                                preview-sheet.png、checks.json、icon-64-zoom4x.png
```

---

## 5. 复现与验证

```powershell
python D:\Mosaico\token_dial\tools\generate_mockups.py        # 视觉稿 28 PNG + 校验（含 OpenCode）
python D:\Mosaico\token_dial\tools\make_brand_assets.py       # 品牌 SVG/PNG + checks
python D:\Mosaico\token_dial\tools\capture_prototype.py       # 16 张标准截图
node   D:\Mosaico\token_dial\tools\verify_prototype.mjs       # 33 用例 CDP 审计
python D:\Mosaico\token_dial\tools\verify_deliverables.py     # 交付物总审计（23 项）
```

最近一次验证（2026-12-21，本机实际执行）：

- **原型审计**：`PROTOTYPE_AUDIT_PASS (33 cases)`，0 未捕获异常、0 横向溢出、3 套字体加载正常；覆盖 9 状态、PULSE/LEDGER/LOG、Deck/配对、低电 12%、极低电 4%+低电条、充电隐藏 glyph、AOD/DIM/SLEEP/面朝下、大字模式、LOG 7 柱、5 个设置子页，以及 **Claude Code / Codex / OpenCode 三来源**（含 OpenCode 主屏 62% 与 PULSE 标题）。证据：`evidence/verification/prototype-audit.json`。
- **交付物总审计**：`verify_deliverables.py` → ok=true，23 项全过（JSON 可读、Schema 9/9、mockup 28、证据截图、品牌、无外链、OpenCode 等）；证据：`evidence/verification/deliverables-audit.json`。
- **原型截图**：`evidence/prototype/` 16 张（全部重截为 v0.2）+ `evidence/prototype-v2/` 20 张功能截图（含 `19_opencode_main_zh.png`、`20_opencode_pulse_zh.png`）。
- **视觉稿**：`generate_mockups.py` 成功；`MISSING GLYPHS=[]`；**185 条拟合/几何检查 0 异常**；24 张 480×480（含 17b、25 OpenCode）+ 4 张总览/联系表；`17_sleep_dnd_zh.png` 非黑像素 0；`15` 低电 glyph 仅改动顶栏 56×16 px，环/数字/章/周条零位移；AOD/主屏平均亮度比约 0.101。证据：`evidence/mockups/verification.txt`。
- **品牌**：`icon-64.png` 64×64、8-bit RGBA、2,465 B（≤64 KiB）；见 `evidence/brand/checks.json`。
- **JSON / Mock**：`mock/` 15 个全部可 `json.load`；`schema.json` Draft 2020-12 校验：9 快照正例 9/9（新增 `snapshot_opencode_normal.json`，三窗口 5H/WK/30D）、负例 6/6 正确拒收；OpenCode 官方 Go 用量 vs `opencode stats` 本地估算已分层；敏感模式扫描 0 命中。
- **文案**：`copy-matrix.json` 可解析，346 双语词条 + `providers`（含 OPENCODE）/ 11 禁用短语。
- **原型无外链**：无远程 `src/href`、无远程 CSS `url()`、无 CDN。
- **Host Bridge**：`cd bridge; python -m unittest discover -s tests` → **51 tests OK**（适配器 31 + daemon 20，含 Windows 405 请求体排空修复）；`python -m av_bridge.adapters --source all --out out` 生成 `snapshot_claude.json` / `snapshot_codex.json` / `snapshot_opencode.json`，均通过 Draft 2020-12 Schema；`python -m av_bridge --once` 返回三来源摘要。OpenCode 官方 `usage/go` → 5H/WK/30D 与 `opencode stats` 本地估算隔离（`estimate_only`、无剩余%/主窗/告警资格）。
- **Token Dial 固件首版**（2026-12-21，`evidence/firmware/qa/verification.json`，**9/9 PASS**）：
  - 模型测试 `MODEL_TEST_PASS (338 checks)`：默认 `CLAUDE CODE / NORMAL`、`demo=true`；7 phase 单循环（NORMAL→PACE→WARN80→CRIT95→OVER→STALE→OFFLINE→NORMAL）；3 provider 双向环绕；NULL 安全；样例数值/倒计时/重置时刻自洽。
  - Host 仿真 `python mosaico.py game sim --project projects/token_dial --headless --frames 120` PASS（480×480，exit 0）；tap / swipe_right / swipe_left 三组回放产生互不相同的 480×480 帧，分别验证 PACE、CODEX、OPENCODE 状态切换。
  - Iris 构建 PASS：`.irisfw` = `evidence/firmware/build/token_dial-system-update.irisfw`，**468,395 B**，SHA-256 `5d913e58c8d66d2619d5ab42e7f8f2966f3a24dd6f263169cccc5a21b00554d4`；固件 819.5 KiB，0 warnings。首次失败原因为 `DEG2RAD` 重复定义，已加 `#ifndef` 保护后重跑成功。
  - 当前固件为 **ASCII 演示主屏 + 触摸 tap 切状态 / 横滑切来源**；三来源在固件内以样例表呈现（`demo=true`，顶栏 `● DEMO`，不伪造 `LIVE`）。中文点阵、AOD/电源/设置 Hub/Runway Log 持久化、声音/触觉、Host Bridge 真机传输仍属后续 Wave 0/真机阶段。
- **Token Dial 固件 v2.6「ZERO SWEEP 启动动画 + NIGHT DIAL 待机画面」（2026-12-26，真机已安装并验证 `2.6.0`）**：
  - **ZERO SWEEP / 归零扫针**（`av_boot.c/.h`）：首帧 `render()` 为 p=0 基帧（仅顶栏），30 tick/1000 ms 内轨道描出（p0–9，ease-out cubic）、刻度沿 wipe 擦亮（p2–12，与 MAIN `draw_ticks()` 同规则）、中心铭牌 `TOKEN DIAL`（48→40/36 自适应）+ `QUOTA COMPASS` + hairline（p5–12）、主题色探针 420°→120° 归零（p8–26，ease-in-out，18°/6° 尾迹 + 单层 halo 固定 alpha）、探针与铭牌淡出（p27–30）；p=30 交接真实 MAIN + 4 tick α100 ease-out 黑纱；`reduce_motion` 为 12 tick/400 ms 静态铭牌硬切；任意触摸/AI 键 1 tick 内跳过并吞掉按下/释放（`pointer_swallowed` / `av_voice_set_button_wake_only` 按下沿单次 TAP + 抑制长按/释放），面朝下/录音/重置取消；boot 无数据/状态/时间/版本，无音频/触觉/0x51 亮度/NVS 写；NVS 保留快照在 tick1 加载，交接无 DEMO 闪帧。真机日志：`av_boot: start tick=0 mode=normal`（1366 ms）→ `handoff tick=30 elapsed=30 ...`（2369 ms），start→handoff 窗口 0 行；reduce_motion `start ... mode=reduce_motion`（1316 ms）→ `handoff tick=12 elapsed=12`（1738 ms）。
  - **NIGHT DIAL / 夜航罗盘**（`av_power_view.c/.h` + `av_standby_model.h` + runtime）：480×480 纯黑、圆心 (240,236) R96 的 300° 开环（FULL 6px / LITE 5px）；FULL 环内 64px `HH:MM` + 32px 余量、环下 `WK 41% · 30D 52%` 与 `RESET 22:40`；LITE 省略次窗/RESET；SLEEP 纯黑。时钟仅由 AVL1 `observed_second_of_day + age_seconds` 外推（23:59→00:00 回绕、`sod=-1` 不画），STALE：15 s 起 ASH 4px 珠链 + `~NN%` + `~` 次窗 + 灰时钟（≤120 s），>120 s 隐藏时钟改 48px 居中 `~NN%`，>30 min 自动回退 SLEEP；DEMO/UNPAIRED 仅手动预览显示 `DEMO` 斜纹/SAMPLE 或 SYNC 虚线环 + NO DATA；DND glyph + 夜间仅 `dnd && 有效时钟 ∈ [22,8)`；10 分钟四相位 2px 整组移位（未知时钟用 tick fallback）。自动 idle：60 s→FULL（数据不可用直接 SLEEP），+240 s→LITE（仅 `aod_enabled=true`）否则 SLEEP，面朝下 0.8 s→SLEEP 优先并锁存；手动预览不自动切换。进入待机立即 `av_audio_stop + av_hw_haptic_stop`、无 fade/voice overlay/page-cache；触摸（自动待机）与 AI 键只唤醒并消费（长按不录音、不进 AGENTS，释放后再按生效）；帧门控立即键/数值键（60 s 内数值延后）+ SLEEP 1 黑帧后 0 提交；稳态 ≤1 帧/分钟。
  - **真实 `0x51` 亮度策略**：ACTIVE 用户亮度；FULL min(user,30)/夜 20；LITE 20/夜 15；SLEEP 0；全部 `port_flush(250ms)` 成功后记录 applied 再写、失败 30 tick 重试；NVS 不写，唤醒恢复用户亮度。真机：LITE 日 `brightness=20 applied`、夜 `brightness=15 applied` + DND glyph；FULL 夜 20 + glyph、日 30 无 glyph；SLEEP `brightness=0 applied` + `frame mode=sleep` 恰 1 帧（新数据后仍 1 帧），全黑；AI TAP 唤醒 `wake` + `brightness=100 applied` 回到 SYSTEM（非 AGENTS，无 haptic/audio）；STALE 18 s 截图 `~97%` 珠链灰时钟；自动 idle 60 s `enter mode=full auto=1 tick=6272` + `brightness=30 applied`，触摸唤醒 `wake tick=6936` + `brightness=100 applied` 回 MAIN。
  - **版本/界面/文档**：`2.6.0`（workspace + snapshot `version.txt`/`CMakeLists`/`sdkconfig.defaults`/`av_about_view.c`），WebUI `CONSOLE_VERSION=2.6`（health 2.6 + Test 更新），`qa_v21.py` 门禁 `webui_health_2_6`/`device_app_2_6_online`；`/design` 状态更新为 `FW v2.6 IMPLEMENTED`（仍为离线设计模拟），`docs/design-visualization.md`、`docs/local-console.md`、`docs/polish-v2.6.md`、`evidence/firmware/v2.6/`（含 `verify_boot_standby_device.py`、截图、`final/`、`README.md`）与 `evidence/release/v2.6-boot-standby.json`；`design/polish-v2.6/` Host/真机联系表。
  - **验证**：真机 boot/standby 专项 **24/24 PASS**（含 2 次官方 restart、FULL/LITE/SLEEP 日夜、STALE、AI 唤醒、自动 idle 60 s、偏好与原值 readback 一致、crash 0）；`verify_firmware.py` **9/9**（**460 checks**、gesture 回放 `tap=e77a29e78d20 / swipe_right=2f95b89dd6cb / swipe_left=1eebcb608198`）；`verify_boot_standby.py` **20/20**（23 次官方 host sim）；`verify_standby_frames.py` **15/15**（14 个注入快照 runtime harness 场景）；`verify_v06_contracts --strict --skip-ui-assets` **22/22**；`verify_ui_assets` **PASS_WITH_WARNINGS 0 errors / 5 warnings**；Bridge **316 tests OK**；`qa_v20.py` **20/20**、`qa_v21.py` **8/8**、`verify_hw_feedback.py` **21/21**、`test_dnd_sound.py` **10/10**、`stress_brightness.py` **120/120**（恢复原偏好/亮度 100）。
  - **构建/安装**：官方 `game build --target iris` exit 0（2.54 MiB，最终增量 warnings=1）；bundle **1,572,158 B** SHA-256 `0D8AFA25…62C7`，目标应用 **2,663,136 B** SHA-256 `4DCFD817…C0AA`，ELF SHA-256 `C6DA36AC…587A`；官方 `iris system-update` succeeded/healthy，boot `12892907472418291575 → 6619294014440398376`，app 2.6.0/crash 0；`host_supervisor` 子进程重启后 WebUI 2.6 / push service 恢复 `sent=ok`。最终 boot 见 `final/device-status-final.json`。
  - **边界**：CO5300 面板级 AOD（`0x39`）/局部刷新/`0x28+0x10` 熄屏/MCU sleep 未验证未接入；`0x51=0%` 不等同已证明熄屏/功耗；自动 300 s LITE/SLEEP、STALE 30 min、面朝下、物理 AI 长按由模型 + Host harness 覆盖（真机覆盖至 60 s auto DIM），8h 烧屏/功率计/真实 ASR/物理按键/电池仍未做；未改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、`submodule/esp-mosaico-utils/`、NVS/协议。
- **Token Dial 固件 v2.5「动效打磨 + 设置界面中文化 + 启动/待机设计调研」（2026-12-25，真机已安装并验证 `2.5.0`）**：
  - **v2.4 用户确认**：用户已确认触觉 LIGHT/STANDARD 强弱、面板亮度视觉变化、提示音听感三项全部成功；v2.4 的日志证明 + 体感确认闭环完成。
  - **统一运动 token**：新增 `av_motion.h`（整数 Q8 smoothstep 2 s 呼吸、三次缓出、淡出剩余曲线）；统一 LIVE 圆点（200–255）、HUB 选中卡 stroke/bar/halo（224–255 / 196–255 / 26–52）、PULSE 左点半径（2.4–3.3 px）、语音点（140–255）、主屏端帽（±12）为同一 2 s 节律；`reduce_motion` 冻结峰值。转场黑纱改三次缓出衰减（150→86→42→19→6→1→0，仍 6 tick/200 ms）；主弧扫恢复 8 tick 30 Hz 并叠加 0→24 的 LED flare，空闲仍 10 Hz + PSRAM 页缓存；真机 idle 5 s 窗口 `frames=49–51 avg_us≈11.9–16.9 ms max_us≈52–68 ms`。
  - **WebUI 2.5 设置界面中文化**：设备端设置界面本已中文（截图 `lang_hub_zh.png` / `lang_system_zh.png`）；根因是 WebUI `Custom settings` 面板自身英文硬编码。新增 42 个 `data-i18n`/`data-i18n-aria` 钩子、`PANEL_ZH` 字典、`applyPanelLanguage()`（仅改 `textContent`/`aria-label`/`html lang`，无 `innerHTML`/`eval`/外部资源）；草稿选“中文”即切中文（标题/字段/提示/按钮/预设/状态/摘要/aria），切 EN 即恢复，Reload 同步设备语言；中文用本地 CJK 字体栈；Bridge **316 tests OK**；浏览器实测记录 `webui_language_check.json`。
  - **两个调研子智能体**：`docs/research-boot-animation.md` 推荐 **ZERO SWEEP / 归零扫针**（不伪装 loading screen，首帧后 30 tick 唤醒、复用 MAIN 几何/字标/主题色探针，任意触摸/AI 键可跳过，`reduce_motion` 400 ms 静态铭牌）；`docs/research-standby-screen.md` 推荐 **NIGHT DIAL / 夜航罗盘**（480×480 纯黑、300° 开口环内 64px 时钟 + 剩余百分比、FULL/LITE/SLEEP 三档、约 1 帧/分钟 + 2px 像素移位、诚实 STALE/DEMO 回退、硬件 AOD 能力门控与缺口清单）。均为研究，未改生产代码。
  - **设计可视化页（侧边栏展示）**：WebUI 新增 `/design`（`design.html` / `design.css` / `design.js`，CSP `self`、无外部资源/无 inline 脚本/无 innerHTML/eval），导航最右增加 `Design lab` 链接。01 BOOT 逐 tick 模拟 ZERO SWEEP：轨道描出 / 刻度擦亮 / 铭牌淡入 / 探针 60°→120° 归零扫针 / 收束 / MAIN 黑纱交接，可暂停、重播、跳过、循环、Reduce motion（STATIC PLATE 12 tick 硬切）、时间轴 scrub、主题 5 档与 LIVE/STALE/DEMO 交接；02 STANDBY 模拟 NIGHT DIAL：FULL/LITE/SLEEP、LIVE/STALE(45s/12m/35m)/DEMO/UNPAIRED、时间滑条与夜间 DND glyph/亮度档、30D 显隐、2px 像素移位、主题端帽。浏览器侧边栏实测无 console error，截图 8 张在 `design/design-study/`；新增静态路由/CSP 测试后 Bridge **316 tests OK**。本页为研究概念模拟，不改固件、不代表已实装。
  - **真机验证**：`verify_hw_feedback.py` **21/21 PASS**（起始临时 brightness 70/dnd false，结束恢复用户原快照 brightness 100/dnd true 并 readback 一致；22:20 首次运行因真实 DND 夜间时段正确静默触觉/声音而失败，改为测试期间 dnd=false 后通过）；`test_dnd_sound.py` **10/10 PASS**；亮度压力 **120/120 ACK / 5.17 s / 恢复 100**；`qa_v20.py` **20/20 PASS**（MAIN 5H 96%、语音/叠层通过）；`qa_v21.py` **8/8 PASS**（boot `14918481281025922248 → 10157568914982245620`，NVS STALE 88→LIVE 96）；`verify_firmware.py` **9/9**（gesture 回放 `tap=4270293c874e / swipe_right=c9199f333693 / swipe_left=4e0b09647a2e`）、契约 **22/22**、UI assets 0 errors/5 warnings、`qa` 自检 24/24 + 10/10。
  - **构建/产物**：bundle `evidence/firmware/v2.5/build/token_dial-system-update.irisfw` **1,564,833 B** SHA-256 `83043047…7B7C`；目标应用 **2,652,000 B** SHA-256 `B9CE6A3F…200C`；ELF SHA-256 `73960327…1A1F`；安装 op `93e0857f-8a40-4809-abd8-374fcfc598af`，boot `7828518493355811634 → 15451536547026892814`；最终 boot `10157568914982245620`，crash 0。
  - **证据/边界**：`docs/polish-v2.5.md`、`evidence/firmware/v2.5/README.md`、`evidence/release/v2.5-motion-settings-research.json`、`design/polish-v2.5/`；未改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、NVS/协议；启动/待机仅调研未实装；设备当前处于 DND 夜间时段，触觉/声音静默为预期；v2.4 之前的硬件/系统边界仍适用。
- **Token Dial 固件 v2.4「卡死修复 + 声音 / DND / 触觉强度实装 + WebUI 设置联动」（2026-12-25，真机已安装并验证 `2.4.0`）**：
  - **卡死根因与修复**：`update()` 中直接调用 `av_hw_brightness_set()`（CO5300 `0x51`）会与异步 display worker 排队的 SPI 颜色传输并发死锁，主循环冻在 `BOARD_DEVICE: Device handle display_lcd found`；新增 `raylib_lite_raylib_port_flush(250u)` 排空显示/呈现队列后再下发亮度，忙时延迟 30 tick 重试。真机 120 次急速亮度切换压测 120/120 ACK，无冻屏，94 次亮度/面板命令生效且日志/心跳持续（`evidence/firmware/v2.4/device/brightness_stress_console.log`、`brightness_stress_logs.txt`；修复前复现见 `evidence/firmware/v2.3/device/hang_*`）。
  - **触觉强度全局缩放**：LIGHT 按 65%（下限 15）缩放所有触觉脉冲，STANDARD 为 100%；HAPTICS 预览变为 LIGHT 52%×80 ms、STANDARD 80%×80 ms（原先 50/80）；真机日志 `haptic pulse strength=52/80 ms=80 ticks=3`，关闭/强度调整静默。`verify_hw_feedback.py` **21/21 PASS**。
  - **DND 静音时段门控**：按 AVL1 的 `observed_second_of_day` 本地时间在 `[22:00, 08:00)` 静音触觉与声音，DND 关闭或白天恢复；无本地时间（-1）不静音；非 ACTIVE 电源预览状态同样静音反馈。`test_dnd_sound.py` **10/10 PASS**（23:00 静默、DND off 放行、16:00 放行软提示音 55% + LIGHT/STANDARD 脉冲）。
  - **ES8311 真实合成提示音**：新增 `av_audio.c/.h`，按需启动 `platform_esp_audio_service`（`examples_audio` 拉取 worker）输出 24 kHz mono S16；RELAY 96 ms / SOFT 112 ms + 120 ms 尾音，音量 20–100 缩放；本地 SOUND 页与远程/WebUI 修改声音设置都会触发；`av_voice` 打开录音前先 `av_audio_stop()`，录音/待发送片段期间不播音。真机日志 `mosaico_audio: ES8311 playback started: 24 kHz, mono, S16`、`Non-silent PCM submitted to ES8311`、`av_audio: tone=soft/relay vol=.. frames=..`、`tone=stopped`；本地 SOUND 页 toggle ON→soft35、切 RELAY、音量 +→relay40、OFF 后静默均通过。
  - **WebUI 2.4**：`Custom settings` 改动即时预览（亮度 CSS 明暗、Large type 字号、中文/EN 状态与重置标签、accent、30D 开关、reduce motion），滑条/步进/分段/开关都会调用 `syncFormDerived`；Apply 发送 AVC1 后 350 ms 自动刷新设备截图；`AOD`/`Adaptive chime` 标签与说明明确标注为仅保存偏好，电源/电池仍为 UI 演示。浏览器实测：未应用时改 100% 亮度/Large type/CYAN/30D off 预览立即变化并提示 unsaved，Reload 恢复；真机设置 Apply 后截图同步更新。Bridge **314 tests OK**；`verify_ui_assets` 0 errors / 5 warnings。
  - **构建/安装/QA**：bundle `evidence/firmware/v2.4/build/token_dial-system-update.irisfw` **1,564,441 B** SHA-256 `DD6A08CB…6A23`；安装 operation `f7f86137-5c4e-4dae-b0b1-f6aea486f3fe`，healthy=true，安装后 boot `4053877956201711313`（此前 `3230715032445559437`）；QA `qa_v20.py` **20/20 PASS**、`qa_v21.py` **8/8 PASS**（boot `16368296913134934044 → 7828518493355811634`，NVS STALE 88% → LIVE）、`verify_firmware.py` **9/9**、`verify_v06_contracts --strict --skip-ui-assets` **22/22**、`verify_ui_assets` exit 0 errors 0 warnings 5。
  - **证据/边界**：`docs/polish-v2.4.md`、`evidence/firmware/v2.4/README.md`、`evidence/release/v2.4-runtime-sound-dnd.json`、`design/polish-v2.4/`。需用户确认体感振动强弱、面板视觉明暗与提示音实际可听度；AOD/adaptive chime 声学分析/电源硬件/真实电池与配对/物理 AI 键/ASR/Windows 登录边界保持不变。
- **Token Dial 固件 v2.3「Instrument Polish + Timing + Real Brightness/Haptics」（2026-12-25，真机已安装 `2.3.0`）**：
  - **视觉精修（保持 v1.0 仪表基线）**：共享材质 token 集中 `av_theme.h`；MAIN 环轨道/微刻度/LED 端帽、状态胶囊与 AI 胶囊材质、DETAIL 仪表条/sparkline、AGENT 卡/空态准星/STOP、HUB 键帽/开关/滑条、ABOUT 细节统一；`verify_ui_assets` errors 0 warnings 5；最终屏与局部放大见 `design/polish-v2.3/`（18 + 11 张）。
  - **性能与计时**：设备 `av_perf` 拖动/5 s normal 计时日志；normal 帧语义 key + 同秒快照命中时贴缓存，每秒或数据/动画变化重绘；仅缓存空闲帧预热；`input()` 不再因每 IMU/control 标脏；移除 `av_main_screen_animating()` 全速预算；span fill 将 normal primitive runs 61,698→23,443；最终 boot 日志 `swipe_cache=ready bytes=1382400`、拖动 `cached=4 fallback=0 avg_us=7815–8490`、normal 5 s `avg_us≈11.4–18.1 ms`；Host 相对测量拖动 0.015–0.017 ms / primitive=0、normal cold 0.4989 ms。
  - **WebUI 2.3**：响应式侧栏优先布局 + 节导航（PREVIEW/WINDOWS/AGENTS/REMOTE/SERVICE/SETTINGS/ACTIVITY）、紧凑截图卡、横向 scroll-snap 窗口卡、`DIAL VOICE TARGET` 卡与行 `VOICE Sx` 标签；侧栏已实刷 v2.3 + 真实设备截图（`design/polish-v2.3/webui_local_console.png`）；push_service CLI `timeout` 加入原始 RPC 重试回退。
  - **硬件反馈修复（用户反馈）**：① 亮度此前只保存/显示未下面板命令——新增 `av_hw_brightness_set()` 经 Board Manager `display_lcd` 调 CO5300 `0x51`，启动应用 NVS（当前 80%）并在本地/远程改动时实时应用；真机日志 `brightness=80/90 applied` + `co5300_spi: set brightness to 80/90%`。② 触觉此前真机完全无输出——根因为 board 适配器 `mosaico_hardware_haptic_set()` 的 `ledc_set_duty_and_update()` 需要未安装的 LEDC fade service（日志 `Fade service not installed` → init `ESP_FAIL`）；`av_hw.c` 回退到同一 `vibration_motor` LEDC 用 `ledc_set_duty()+ledc_update_duty()`，启动 `haptic=ready (ledc ch=1)`；HAPTICS 强度切换现在预览 LIGHT 50%×80 ms / STANDARD 80%×80 ms，关闭即无脉冲；真机硬件反馈 14/14 PASS。
  - **设置真实状态**：亮度/触觉（本轮修复）、面朝下 DND、语言、强调色、30D 开关、默认窗口、减弱动效已生效；大字模式仅 MAIN；SOUND 4 项（无音频输出）、DND 时段、AOD 开关、电源模式（DIM/AOD/SLEEP 为 UI 预览）、PAIR DEVICE（静态演示）尚未接硬件/行为（v2.3 当时状态；v2.4 已接入声音/DND 与触觉强度缩放），详见 `docs/polish-v2.3.md` §2。
  - **验证/产物**：bundle `evidence/firmware/v2.3/build/token_dial-system-update.irisfw` 1,559,221 B SHA-256 `DD44F86F…AC98`；`ota_0.bin` 2,643,600 B SHA-256 `FBC4A135…0465`；ELF 16,858,400 B SHA-256 `88ACE514…8E0D`；`system-update` op `33e430a4-c21b-423b-b40d-3ffb2ee90c44`；boot `233524221112801572 → 3470670065237014461`。`qa_v20.py` **20/20 PASS**、`qa_v21.py` **8/8 PASS**、`hw_feedback` **14/14 PASS**、`verify_firmware.py` **9/9 PASS**、Bridge **313 tests OK**、`verify_v06_contracts --strict --skip-ui-assets` **22/22 PASS**、`verify_ui_assets` exit 0 errors 0 warnings 5。
  - **证据/边界**：`docs/polish-v2.3.md`、`evidence/firmware/v2.3/README.md`、`evidence/release/v2.3-instrument-hwfix.json`；物理振动强弱/面板视觉明暗需用户体感确认；Host ms 不等同设备 FPS；物理 AI 键、真实声学 ASR、Windows 注销/自启、BURN/ETA 同前版。
- **Token Dial 固件 v2.2「Swipe Page Cache」（2026-12-25，真机已安装 `2.2.0`）**：
  - **问题**：v2.1 虽已加 5-tick 缓动、scissor 与去重复清屏，但拖动/过渡每一帧仍重绘两层完整矢量页面（环/刻度/字形逐像素 AA），在设备上依旧卡顿。
  - **方案**：`app_game_runtime.c` 在 PSRAM 分配 3 张 480×480 RGB565 整页快照（`3 × 480 × 480 × 2 = 1,382,400 B`）；正常帧刷新当前页缓存并在空闲帧预热相邻页（绘制→快照→恢复当前帧缓冲）；按下未过 10 px 阈值直接贴缓存；拖动与松手缓动由 `raylib_lite_raylib_get_framebuffer()` 取得帧缓冲，按位移把两页缓存逐行 `memcpy` 合成（语音叠层/转场 fade 仍叠加在上层），热路径 0 矢量绘制、0 清屏。分配失败自动回退 v2.1 矢量路径。
  - **一致性**：每页保存确定性渲染 key；空闲帧按完整 key（含倒计时秒）刷新；拖动时用语义 key（忽略逐秒倒计时/age）避免每秒重建，数据/状态变化立即重建；`screen + slot` 校验防跨页复用。
  - **设备实测**：官方 `iris logs --snapshot --grep av_perf` 确认 `swipe_cache=ready bytes=1382400` 与 `swipe_cache=blit stride=480`；Host 同渲染器拖动帧 0.015–0.021 ms、`primitive_pixels=0/clear_pixels=0`（v2.1 1.27–1.82 ms / 63,531 次 primitive 写）；按下帧 0.015 ms；松手缓存段 0.015–0.018 ms；落位后矢量帧 0.44–0.48 ms。
  - **真机验证**：`qa_v20.py` **20/20 PASS**（MAIN LIVE 99%、左右滑、PULSE/AGENTS、STALE 保留/恢复、语音 +24 dB 采集 peak 6386/clipped 0、叠层自动隐藏）；`qa_v21.py` **8/8 PASS**（restart `4866340030771286367 → 9657428496868599492`，NVS STALE→LIVE）；`verify_firmware.py` 9/9；Bridge **311 tests OK**；`verify_ui_assets` exit 0 errors 0；`verify_v06_contracts --strict --skip-ui-assets` PASS 22/22。
  - **构建/安装**：bundle `evidence/firmware/v2.2/build/token_dial-system-update.irisfw` **1,553,231 B** SHA-256 `CC8FFBD168FB99ECDFC1EF0C4BD292343166E06422EBC52BA1E7EC627FB9941A`；`system-update` op `4e334c1d-0c6b-4b05-a9ba-df3aefb5b6fe`；`ota_0.bin` 2,634,224 B SHA-256 `d93525a2…4c3246`；ELF SHA-256 `5D3499CE…3AC6F5`；WebUI 2.2。
  - **文档/证据**：`docs/polish-v2.2.md`、`evidence/firmware/v2.2/`（README、QA、cache_logs、measure、verify）、`evidence/release/v2.2-swipe-cache.json`。
- **Token Dial 固件 v2.1「Swipe Settle + Voice Target + v1.0 Aesthetic」（2026-12-24，真机已安装 `2.1.0`）**：
  - **滑动流畅度**：松手后 5 tick（~167 ms）确定性缓动落位/回弹，settle 期间保持 30 Hz；新触摸/重置/远程切屏取消动画；`reduce_motion` 直接切换；拖动/过渡用可见区 scissor 并跳过不可见图层；去除普通帧重复清屏；提交时清 fade 避免双动画。
  - **美学回调**：按用户提供的 v1.0 参考恢复 MAIN `TOKEN DIAL // 01`、`OUT —`、大号百分比环、`CRITICAL/CRUISE` 状态胶囊、紧凑 `AI` 胶囊与底栏比例；DETAIL/AGENT/HUB/ABOUT 仅在原语言内做边缘/柔光/材质精修；修复两处未烘焙字号。
  - **AI 目标可见性**：语音叠层显示 `TO S1` + 选中会话标题位图，`SENT` 带转写时为三行（状态/转写/目标标题），8 s 自动隐藏；AGENT DECK 卡片标 `S1..S4`、底部 `HOLD AI -> S1`；主机 `agent_worker_state.json` + `GET /api/voice`，WebUI 新增 `DIAL VOICE TARGET` 行。
  - **持久 STALE**：设备 NVS `token_dial/live` 保存最近 AVL1（首次立即、随后 5 分钟节流、失败静默），主机离线时重启直接显示保留读数 STALE，恢复后继续 LIVE。
  - **语音增益**：ES8311 输入增益调为 +24 dB；真机 `qa_v20` 实测 `bytes=40576, peak=30776 (-0.5 dBFS), rms=390.89, clipped=0, gain_db=24`。
  - **Host 稳定性**：`opencode_live` 优先读取本机 OpenCode server `/api/experimental/usage/limits`（loopback + Basic auth，受控超时预算），失败回退官方远端；`push_service --raw-rpc` 与 AgentWorker 共享常驻 `GatewayRawRpc`；发现失败 1 s 冷却；传输失败先重试缓存目标，再在同一次调用内重发现 Gateway 新端口。
  - **真机验证**：`qa_v20.py` **20/20 PASS**（含 ACTION 归位、LIVE/滑动/PULSE/AGENTS/STALE/恢复/语音/叠层自动隐藏）；`qa_v21.py` **8/8 PASS**（官方 restart 后 boot `10230634212444570600 → 14024096356139893708`，离线显示 NVS STALE 94%，恢复 LIVE 95.7）；`verify_firmware.py` 9/9；Bridge **311 tests OK**；`verify_ui_assets` exit 0 errors 0；`verify_v06_contracts --strict --skip-ui-assets` exit 0。
  - **构建/安装**：bundle `evidence/firmware/v2.1/build/token_dial-system-update.irisfw` **1,550,488 B** SHA-256 `EB27BE9F…A1F4E`；`system-update` op `293d35ea-3160-4b1f-b288-7b4154027403`；`ota_0.bin` 2,630,784 B SHA-256 `235b1e05…b05c`；ELF `e86086d7…a036`。
  - **设计/证据**：`docs/polish-v2.1.md`、`design/polish-v2.1/`（MAIN / AGENTS 目标 / 语音 SENDING 与 SENT 三行叠层 / STALE / 滑动中帧总览）、`evidence/firmware/v2.1/`、`evidence/release/v2.1-voice-target-swipe.json`。
- **Token Dial 固件 v1.0「Prototype Parity + Agent Deck + Local Voice Link」（2026-12-22，真机已安装 `0.9.0`）**：
  - **设置页重构**：开关胶囊（ON=accent 填充）、数值刻度条+`−`/`+`、枚举行值胶囊+左右 chevron、只读弱化；动态行高支持 DISPLAY 6 行（48px/gap6）、SYSTEM 5 行（54px/gap8）、4/3/2 行；`av_subpage_hit_adjust` 与绘制控件一致（toggle 任意点切换；数值/枚举 x≥300 加、250..299 减、x<250 仅选行）；SYSTEM row3 Default window、row4 About。
  - **主题/偏好/NVS v2**：新增 `accent_theme`（SIGNAL/CYAN/AMBER/VIOLET/CORAL）、`show_30d`、`default_lens`；`av_theme.h: av_accent_color()` 用于 MAIN 环帽/指示点、DETAIL tab/卡片/进度条、HUB 选中、ABOUT 竖条（LIVE/DEMO 语义点与 WARN/CRIT/OVER 色固定）；`show_30d=false` 隐藏 30D lens/点数并 disabled 30D 卡；`default_lens` 开机/重置应用；NVS prefs v2 32B（16B fields + reserved4 + CRC32）兼容旧 28B v1、不擦 NVS。
  - **显示内容**：DETAIL PULSE provider 行右侧新增 `LIVE · Ns`（`view->age_seconds` clamp）/`DEMO SAMPLE` 新鲜度；LEDGER/LOG `NOT LIVE` 保持；ABOUT `TOKEN DIAL v0.9.0` 与指南更新；CJK 字表加入 `主题/配色/默认窗口` 所需字并重烘（0 缺字）。
  - **远程配置 RPC**：`0x2001/2 SET_PREFS`（AVC1 24B 校验→1B 0x00/0x01，原子暂存/保存）、`0x2001/3 GET_PREFS`（24B 快照）、`0x2001/4 ACTION`（4B `[action,arg,0,0]` 切 lens / MAIN / DETAIL tab / HUB / ABOUT）；非法拒绝且不改状态。
  - **本机 Web 控制台**：`bridge/av_bridge/webui.py` + 离线 `bridge/webui/` + `docs/local-console.md`（默认 `127.0.0.1:8765`，非回环需 `--allow-remote`）；实时 SVG 预览、真实设备截图、三窗口数据、远程控制、完整 16 项偏好表单+预设、启停自己的 push_service、活动日志；无外链/无凭证泄露；bridge 220 tests OK（新增 72 项）。
  - **真机验证**：`qa_v09 --device --tag final` → **61/61 checks, ok=True, real=True, sample=False**（30 截图/20 手势/26 RPC）：DISPLAY/SYSTEM 新布局逐行探针、Large type 翻转、Accent CYAN 实拍、AMBER+30D off 双点与横滑仅 5H/WK、非法 SET/ACTION `0x01`、ACTION lens1/2 环 42.7/72.7、LEDGER tab accent-aware、真实 OpenCode 5H 65/WK 33/30D 55、t0→t1 17.03s 连续 LIVE（seq 1→3）、停服回 DEMO 64%、cleanup clean。`qa_v09 --self-test` 64/64；`verify_firmware` 9/9；`verify_ui_assets` 0 ERROR；`verify_v06_contracts --strict` 0；Host sim 120 帧 PASS（0.5798ms、state_hash 069b0478）。
  - **WebUI 真机链路/持久化**：真实 API 读 0.9.0/默认 prefs/截图；POST CYAN+30D off 后设备实拍 `webui_cyan_no30d.png`（CYAN 帽/2 点/WK 41%）；远程 LOG 实拍 `webui_detail_log.png`；启动自有 service 后快照 LIVE，Chrome 1440 真浏览器表单 Apply AMBER 成功（device 0x00）并截整页 `design/polish-v0.9/webui_local_console.png`；Reset Defaults 恢复；`iris restart --device-id` 后 `boot_id 498187941501973576→724652995907585398`、crash 0、GET prefs 返回默认 AVC1 证明 NVS v2 跨重启持久化；常驻 `push_service` 已重启（pid 36444，`device/live_now.png` LIVE）。
  - **构建/证据**：`game build --target iris` PASS；`evidence/firmware/v0.9/build/token_dial-system-update.irisfw` **1,470,533 B**，SHA-256 `fd9d8da82899211e70c825146b8ebdeaf80a97b0f24fda234feb3b83c88ff121`；`system-update` op `9d5ee8ac-ed1f-4428-8d2b-21d067c7175d`（app 2,506,560 B SHA-256 `c5676ebc6c2ac77abc12df1218c30ea7de5180a16227fa04451e3d783e2e03f6`）；设计实拍 `design/polish-v0.9/`，证据 `evidence/firmware/v0.9/`，文档 `docs/polish-v0.9.md`、`docs/local-console.md`，发布 JSON `evidence/release/v0.9-refined-console.json`。
- **Token Dial 固件 v0.8「Direct Touch + Full-Screen Lens」（2026-12-22，历史，已归档）**：
  - **针对反馈**：v0.7 LIVE 下 MAIN 点击/横滑被 host view 覆盖而无效；HUB/子页/详情都要先滑动选中或只能循环，不能直接点；30D 月度官方数据完全没上屏；PULSE/ HUB 屏幕利用率与层次不足；非 MAIN 屏缺少可见返回键。
  - **直接触控**：统一返回箭头（DETAIL/HUB/SUBPAGE/ABOUT 顶栏 `(42,45)→(34,53)→(42,61)`，热区 `[24,84]×[26,68]`）；MAIN 点表盘进 DETAIL，横滑左依次 `5H→WK→30D`，下滑 HUB，长按/上滑 DETAIL；DETAIL 点 tab 段或三窗口卡片（点卡片回 MAIN 并选该窗口）；HUB 点 2×3 磁贴直达子页；SUBPAGE 点任意行即选中并调整；SYSTEM row3 进 ABOUT；DEMO 顶栏左区点按切 phase、provider 行点按切 provider（隐藏 QA 调试手势）。
  - **真实三窗口**：AVL1 仍 64B/version1，复用 `reserved[6]`（`[0]=extra_left_pct/0xFF`, `[1]=0x80`, `[2..3]=extra_reset_hours LE`, `[4..5]=week_reset_hours LE`；旧包兼容为无 extra）；Host `push_device` 从 weekly/extra 窗口打包；固件 `av_live` 解析/校验并填入 `week_reset_seconds / extra_left_pct / extra_reset_seconds`；`ui.lens`（0/1/2 瞬态）。主屏按 lens 切 provider 后缀、剩余%、弧长、RESET（WK/30D 紧凑 `3d03h`/`26d03h`）、`OUT —` 与 3 点指示器；DETAIL PULSE 改为 5H/WK/30D 三张横排窗口卡并填满下半屏；LEDGER/LOG 在 LIVE 下明确 `NOT LIVE` 样例标识。
  - **屏幕利用/美学**：HUB 改 2×3 大磁贴（序号 01–06、6 个矢量图标、标题/摘要、选中呼吸描边+竖条+柔光）；SUBPAGE 4 行页行高加大到 70px、3 行 84/2 行 98（同一布局函数供 hit-test）；ABOUT 手势指南与新交互一致并升到 `TOKEN DIAL v0.8.0`；保留 v0.7 样图对齐主屏。
  - **构建/安装**：`game build --target iris` PASS；`evidence/firmware/v0.8/build/token_dial-system-update.irisfw` **1,451,953 B**，SHA-256 `faf10c3751443c2c94dd042aced8c47cd665dc84b01ef4e0b48f151943713917`；`system-update` op `234599b0-7e95-45b1-912d-771dc989e142`；app 2,480,272 B SHA-256 `976fdc6067ba239d4d172eeb7c1800f818c121a979703dc47f21febf1b8bfd5d`。
  - **真机验收**：`qa_v08.py --device --tag final` → **status=completed / ok=True / checks 37/37**（30 截图、31 手势；`real=True sample=False blocked=False`）：DEMO 三镜（5H 64%/65.7、WK 41%/42.7、30D 71%/72.7）、PULSE 三卡、LOG tab 直点、WK 卡片回 MAIN、HUB 磁贴直点 SYSTEM、SYSTEM 点 About、返回箭头 3 次回 MAIN、隐藏 phase/provider 切换全部通过；真实 OpenCode 三窗口 `hero 72 / week 35 / extra 57` 对应主屏 5H/WK/30D 实拍（环扫 73.7/36.7/58.3）；t0→t1 **17.55s** 连续 `● LIVE`（3 轮心跳、snapshot observed 11:56:57Z→11:57:12Z、seq 1→3）；停服 16.5s 回 `● DEMO` 64%；安全区 0 违规。`qa_v08 --self-test` 15/15；bridge **148 tests OK**；`verify_firmware` 9/9；`verify_ui_assets` 0 ERROR；Host 仿真 120 帧 PASS（约 0.60ms）。
  - **设计/实拍**：`docs/polish-v0.8.md`、`design/polish-v0.8/`（`v08_screens_sheet.png`、`compare_v07_vs_v08.png` 与 14 张 480 实拍）；证据 `evidence/firmware/v0.8/final/`。限制：30D 重置仅小时精度；WK/30D lens 始终 `OUT —`；WARN/CRIT/OVER 等 DEMO phase 在 WK/30D 下仍保留 phase 状态色；AI 胶囊仍仅视觉；硬件 Wave 0 项未变。
- **Token Dial 固件 v0.7「真实 OpenCode 额度 + 样图对齐」（历史，已归档）**：
  - **为什么之前是 DEMO**：`● DEMO` 是 15s 无合法新包时的安全回退；v0.6 只有单次 `push_device --once`，15s 后必回 DEMO。v0.7 新增 `bridge/av_bridge/opencode_live.py`（只读本机 OpenCode Go 凭证，调用官方 `https://opencode.ai/inference/go/v1/usage`，`percent`→`used_pct`，`rolling/weekly/monthly`→5H/WK/30D；凭证/原始响应绝不落盘或进包）与常驻 `bridge/av_bridge/push_service.py`（每 4s 采集→AVL1 64B→官方 `mosaico.py iris rpc 0x2001 1 --payload-hex`；跨进程单调 `sequence` 状态 `bridge/out/.push_sequence.json`；修复真实 CLI 返回 `response.payload_base64` 状态字节解析）。真实探测 HTTP 200（rolling/weekly/monthly 均存在，脱敏摘要 `evidence/polish-v0.7/opencode-live/real-probe.json`）。
  - **真实数据展示修正**：`opencode_live` 默认把主环窗口固定为 5H primary（`preferred_master_window_id="five_hour"`，除非某窗口超限/被限流才抢占），避免“周剩余被当成 5H”的旧歧义；主屏 `OPENCODE · 5H` 显示 5H 剩余%，`WK` 行显示 weekly 剩余% + `XdYYh` 倒计时；无可靠 ETA 时如实显示 `OUT —`。`push_device` 将 `week_reset_clock` 字段用于紧凑周倒计时（如 `3d03h`）；bridge 测试 **147 OK**。
  - **主屏样图对齐**：按用户样图修订：顶栏 `TOKEN DIAL // 01` + 白字 `● LIVE`（signal 绿呼吸圆点）/`● DEMO`（sync 青圆点）；环中心下移到 `(240,230)`、`R=150`、`W=20`、更大外刻度与绿色帽点；大号 `%` 改米白；`LEFT · 剩余`、`CRUISE · 巡航` 双语（新增 `巡航` 字形并重烘 CJK 字库）；白描边胶囊；`OUT ≈ 23m` 混排（MONO 前缀 + Bold 数值）；`RESET` 26px；`41% · 3d03h`；左下 `AI` 胶囊；**移除底部 `TAP: STATE · SWIPE: SOURCE` 提示行**；DETAIL/HUB/ABOUT 顶栏同步白字+彩点。实拍见 `evidence/firmware/v0.7/final/live_opencode_t0.png`、`after_stop_demo.png`、`device/live_now.png`、`fixtures/live_codex_mock.png`；对比图见 `design/polish-v0.7/sample-parity/`。
  - **构建/安装**：`game build --target iris` PASS（2.36 MiB，warnings 1 为既有 `av_detail_screen.c`）；`evidence/firmware/v0.7/build/token_dial-system-update.irisfw` **1,448,946 B**，SHA-256 `e37fd934cd222739d10123484cf83e43ce5f2cb9b5af17b1a8d13971198f2b4e`；`system-update` op `60089dd9-afda-4fb2-ac8c-0a8d27a3d984`（app 2,474,912 B，SHA-256 `fd5dd9ecafb43fed6618b45a18ddfd2f399b4c0c9ba77ed1757efe39d8674b81`）；安装后 `app_version=0.7.0`、boot_id `7509161318742250515`、`crash_count=0`。
  - **真机验收（真实数据）**：`qa_v07.py --device --tag final` → **ok=true / device=completed / real=True / sample=False**（201.06s，6 张截图 / 27 次手势 / 51 次探针 / 2 次长按；0 失败 0 安全区越界）：`live_opencode_t0.png` 与 `t1` 间隔 **18.093s** 均 `topbar=live`、`OPENCODE · 5H`、与真实 snapshot 的 hero/周条一致（85% / 40% / `5d13h`）；停服后 `after_stop_demo.png` 回退 `● DEMO` + `CLAUDE CODE 64%`；ABOUT EN 通过；最终 `final_main_en.png` DEMO/EN/NORMAL/ACTIVE/USB/large=false/hub_row=0；`qa_v07 --self-test` **44/44**；证据 `evidence/firmware/v0.7/final/`。手工独立验证同样跨 29s 保持 LIVE（`evidence/firmware/v0.7/device/README.md`）。
  - **当前常驻运行**：`bridge/out/start_push_service.ps1` 已拉起 `push_service --source opencode --interval 4`（pid 记录在 `bridge/out/push_service.pid`，日志 `bridge/out/push_service.log`），设备当前保持 `● LIVE`；停止服务约 15s 后回 DEMO 属正常；重新运行该脚本即可恢复 LIVE。
  - **限制**：LIVE 需要主机常驻服务 + 有效 OpenCode 凭证 + USB/Gateway 在线；官方当前数据 hero=84~85%、week=40%（随机额度变化）；官方未提供可靠 ETA 时 `OUT —`；`AI` 胶囊仅为样图对齐的视觉元素，GPIO7 AI 键尚未接入；触觉/IMU 仍只做过代码路径验证；BQ27220/CO5300 亮度/AI 键/ES8311 仍未接硬件（Wave 0）；`design/polish-v0.7/` 中旧版服务状态/数据流/对比板保留为历史设计研究，主屏 EN 目标与实拍以 `sample-parity/` 为准。
- **Token Dial 固件 v0.6「真机 LIVE 数据 + 硬件反馈」（历史，已归档）**：
  - **构建/安装**：`game build --target iris` PASS（2.35 MiB，`0.6.0`）；`evidence/firmware/v0.6/build/token_dial-system-update.irisfw` **1,441,006 B**，SHA-256 `d6dd2fdb64150e542bdd1638ad7043cdf58b577a5e848a5237fa4d9600920154`；`system-update` op `f290c644-de69-4ea3-b624-bc621070da9a`（应用 2,463,776 B，boot_id `6718848519544632136`，healthy）。
  - **真实数据链路**：`bridge/av_bridge/push_device.py` 把 v2 快照打包为 64B `AVL1` 包，经官方 `mosaico.py iris rpc 0x2001 1 --payload-hex` 通过 USB ESP-Iris 推送到设备；固件 `av_live.c` 校验/临界区提交并在 450 tick（15s）内以 LIVE 视图渲染（自带倒计时），过期自动回退 DEMO 视图。实测推送 mock `codex_pace` 后设备显示 `● LIVE`（signal 绿）`CODEX · 5H 52% EASE OFF OUT ≈ 40m RESET 03:11:59 → 23:38 WK 67%`；>15s 无包后回退 `● DEMO`（sync 青）`CLAUDE CODE 64% CRUISE`。
  - **硬件反馈**：`av_hw.c` 通过 board haptic 能力（examples_common）实现非阻塞触觉脉冲（点击/设置/阶段/来源切换，遵循 `haptics_on` 与强度设置）；runtime 处理 BMI270 `RAYLIB_LITE_GAME_INPUT_IMU`（`value_z <= -0.70g` 持续 0.8s → SLEEP，`>= +0.30g` 0.3s 或点击 → 唤醒，遵守 `face_dnd`）；v0.5 的 ABOUT/转场/NVS/中文全部保留。
  - **顶栏统一**：MAIN/DETAIL/HUB/ABOUT 均按 `ui->live` 显示 `● LIVE`（signal 绿）或 `● DEMO`（sync 青）。
  - **验证**：Host 仿真 120 帧 `host_render_ms=0.4274`；Bridge **96 测试 OK**（含 push_device 32）；`qa_v06.py --device --quick --tag quick` → **ok=True**（255s，7 图/35 手势/4 长按/78 探针；ABOUT EN/ZH、LIVE/心跳/过期 DEMO、final DEMO EN NORMAL 全部通过）；`verify_v06_contracts.py --self-test` 40/40、`verify_ui_assets` 0 ERROR；预检报告 `evidence/polish-v0.6/hw/report.md`。
  - **限制**：触觉脉冲与 BMI270 翻面阈值尚未物理手感/翻面验证；BQ27220 电量、CO5300 AOD/亮度、AI 按键、ES8311 声音仍未接硬件（Wave 0）；固件仍保留 DEMO 回退数据；未运行非 quick 完整 `qa_v06 --device` 矩阵；`push_device --once` 默认序列来自 snapshot，重复单次调用需递增 sequence 或使用心跳循环。
- **Token Dial 固件 v0.5「打磨 + 真实功能」（历史，已归档）**：
  - **构建/安装**：`game build --target iris` PASS（2.35 MiB）；`evidence/firmware/v0.5/build/token_dial-system-update.irisfw` **1,438,334 B**，SHA-256 `a00af3cd64157975e3753c683bfb5403f5264b28cedf5c187cee7757d9d8b909`；系统更新 operation `3dc7c6b2-3096-4d89-baab-3d64288781aa`（应用 2,459,840 B，`app_version=0.5.0`）。
  - **功能/美学**：ABOUT 屏（版本、隐私句、四页手势速查，EN/ZH，支持 tap/长按/上下滑返回、横滑忽略）；6 tick 转场淡出（`reduce_motion` 关闭）；**NVS 设置持久化**（`token_dial` 命名空间，28B CRC blob，仅 13 项偏好；已实测语言跨重启保留）；DETAIL 胶囊 tab/大标题/隐私锁面板；HUB 2px 选中描边+呼吸；主屏目标对齐（`预计 ≈ 23分` 混排、矢量箭头、`周一 00:00`、低电 pill、信号帽柔光、渐变章）；AOD 极简环+帽柔光；全部屏 hint 移至安全区 y≈442。
  - **性能**：`av_font.c`/`av_draw.c` 优化，24 帧 RGB565 逐字节等价；Host 仿真 QA 记录 `render_ms=0.5114`（v0.4 为 0.6578），最重 LEDGER 0.693ms。
  - **Host Bridge live**：`bridge/av_bridge/live.py` 支持 Claude statusline / Codex rollout JSONL / OpenCode Go usage 真实读取、sample 回退、`opencode stats` 仅本地估算；bridge 64 测试 OK；`tools/qa_v05.py` 自检 56/56；`tools/verify_ui_assets.py` 自检 9/9、CJK 白名单 0 违规、3504/3504 字形、对比度 0 ERROR。
  - **真机验收说明**：`qa_v05.py --device --host --tag final` 完成了主屏 5 阶段/中文/大字/低电、HUB、6 子页、DETAIL 三标签、AOD/SLEEP、NVS 会话内测试与安全区审计（Host 0.5114ms、6/6 回放）；仅 `about_en/about_zh` 两步因脚本误停在 PAIR 子页而未执行到 ABOUT，故设备结果 `incomplete`。已手工精准验证 ABOUT EN/返回/横滑忽略、中文主屏、**官方 restart 后中文偏好保留（NVS 持久化）**，并恢复 EN/NORMAL/MAIN（证据 `evidence/firmware/v0.5/device/README.md`、`about_en.png`、`after_restart_zh_persisted.png`、`final_main_en.png`）；最终设备 `APP 0.5.0` 健康。
  - **限制**：固件仍为 DEMO 样例数据；Host Bridge live 采集尚未把数据推入固件；NVS 仅偏好（非 Runway Log）；声音/触觉/亮度/电源/AOD 均为 UI 演示/预览，无真实硬件驱动。
- **Token Dial 固件 v0.4「完整演示界面」（历史，已归档）**：
  - **构建/安装**：`game build --target iris` PASS（2.33 MiB）；`evidence/firmware/v0.4/build/token_dial-system-update.irisfw` **1,425,599 B**，SHA-256 `238efcaa009e821364faaf3225ac91966bdc589c1e8b58b58cce2828969a69ca`；系统更新 operation `b2136f50-493a-47b7-aee3-5a92875ba0d0`（应用 2,440,800 B，`app_version=0.4.0`）。
  - **界面/功能**：`av_ui_state` + 6 设置子页（DISPLAY/SOUND/HAPTICS/FOCUS/SYSTEM/PAIR）；MAIN 支持 EN/ZH 双语（Noto Sans SC Medium 子集：292 字形 × 12 字号、0 缺字）、大字模式、演示电量（USB/82/12/4%、低电 glyph + 低电条）、signal 柔光 + 渐变状态章；DETAIL 三标签（PULSE / LEDGER / LOG 7 天柱图）；COMMAND DECK Hub；DIM / AOD / SLEEP 预览；长按/上下滑/左右滑完整导航。
  - **QA**：`qa_v04.py --device --host --tag final` 采集 30 张 480×480 真机截图、93 次手势、13 次 raw-pointer 长按，Host 仿真 120 帧 `host_render_ms≈0.66`、6/6 回放 PASS；`ok=true`。自动脚本在最后语言恢复步骤出现状态跟踪漂移（`final_main_en.png` 仍是中文 WARN80、部分 `subpage_*_en` 实为中文）；已用官方 `iris restart --device-id` 复位并用 `evidence/firmware/v0.4/verified/main_default_en.png`、`device-status-final.json` 复核默认 `CLAUDE CODE / NORMAL / 64% CRUISE`、EN、boot_id `2760518056946819676`，设备健康 `crash_count=0`。所有关键屏（中文主屏 `main_zh.png`、大字 `main_large.png`、低电 `main_lowbattery_4.png`、LEDGER/LOG、Hub、SYSTEM 中文 `subpage_system_zh.png`、AOD/SLEEP 与唤醒）已逐图目检正常。
  - **限制**：仍为 `demo=true` 样例数据；LEDGER/LOG 为演示数值；AOD/DIM/SLEEP 为 UI 预览（非 CO5300/BQ27220 硬件实测）；音量/触觉/亮度设置只改变演示状态，尚未驱动真实音频/马达/背光；无 NVS/NAND 持久化与实时 Host Bridge 数据。
- **Token Dial 固件 v0.3「Crisp Instrument」（历史，已归档）**：
  - **构建**：`game build --target iris` PASS，0 warnings（1.47 MiB）；`evidence/firmware/v0.3/build/token_dial-system-update.irisfw` **846,370 B**，SHA-256 `2465470b19360b5b2d86da7b9e99f5a080fb65fc465854db63942703ad03f15b`；系统更新 operation `b408c530-7803-47b7-aee3-5a92875ba0d0`。
  - **视觉升级**：OFL 字体 1:1 抗锯齿字形（Rajdhani SemiBold/Bold + JetBrains Mono Medium，32 组字号、103 字形、`→ ≈ ● · —` 原生支持，数据 656 KB）；解析 SDF/AA 圆环/刻度/信号帽/胶囊/斜纹/虚线；260ms 弧长过渡 + 秒级倒计时。实机截图由旧 9 色/0% 混合像素提升到每帧 240–398 色、7–9% 平滑边缘；Host 仿真 120 帧 `host_render_ms=0.6379`。
  - **功能扩展**：新增 **PULSE 详情屏**（5H/WK 卡片、进度条、OUT≈、状态章）与 **COMMAND DECK 6 行 Hub**（TAP 选中、长按返回）；**长按 ≥600ms** 打开 PULSE、**上滑** 打开 PULSE、**下滑** 打开 Hub；tap/横滑语义保持；倒计时按秒递减。
  - **最终 QA**：`qa_v03.py --device --host --features v03 --replay all --tag final` → **ok=true**（143.1s）：设备 21 张 3 provider × 7 phase 矩阵 + HUB + PULSE + 2.2s 倒计时双帧，全部 480×480；raw pointer 真机长按成功（operation `d0e5af76…` + `a37bf18a…`）；Host 6/6 回放 PASS；Gateway 清理干净，设备最终停在 CLAUDE/NORMAL MAIN。证据：`evidence/firmware/v0.3/final/`（`summary.md`、`device_matrix.json`、`analysis.json`、`device_hub.png`、`device_pulse.png` 等）。
  - **说明**：当前仍是 `demo=true` 样例数据；中文点阵/双语、LEDGER/LOG/设置子页、AOD/电源/声音/触觉/持久化与实时 Bridge 属 v0.4 及后续 Wave 0。
- **构建环境**：官方工作区 `D:\Mosaico\agent_vane_ws`（独立 git，不影响外层仓库），Host 编译器包装器 `.tools/host-cc/bin/cc.cmd`（Zig），ESP-IDF 7b9cc1ac；`.irisfw` 校验和见上。
- **真机安装与验证（2026-12-21，最终成功）**：
  - 刷前备份：NOR 16 MiB（`backup/agent-vane-preflash/nor-16mb-preflash.bin`，SHA-256 `c35ca83e…82a8`）与 NAND 80 文件（含 `router_rules/router_rules.json`、`desk/**`，1 个音乐文件 404）；`backup/20261221-freeze` 未动。
  - `mosaico.py recover` 前三次带 `--hardware-mac` 时均在 `mosaico-recover-flash` 写入前失败（`write_completed=false`：独立 `esptool read-mac` 探测关闭时会复位 S31 出下载态）；**省略 `--hardware-mac`** 的第四次成功：Vibe Mode `0.5.1`，operation `952fd935-ba91-4bf4-b9b9-34081678762d`，boot_id `12983791668097764639`。
  - `mosaico.py iris system-update --bundle …` 成功（`--bundle` 不能与 `--project` 同用）：Token Dial `0.1.0`，operation `082fb2d8-94d8-4dea-abf6-9d54857ffe5b`，应用 839,120 B，bundle SHA 与 `.irisfw` 一致；新 boot_id `7486431823420515508`；`iris device-status` 确认同一 Device ID、`firmware_mode=normal`、`crash_count=0`。
  - 真机交互（ESP-Iris pointer RPC 注入 + `iris screenshot` 抓帧）：初始 `CLAUDE CODE · 5H 64% CRUISE` → tap 后 `52% EASE OFF RESET 03:10:08 -> 23:36` → 右滑 `CODEX · 5H 59% EASE OFF RESET 03:40:08 -> 00:06 WK 67%` → 再右滑 `OPENCODE · 5H 45% EASE OFF RESET 02:40:08 -> 23:06 WK 70%`。
  - `mosaico.py iris restart` 成功（新 boot_id `12210142247374010710`，`reconnected=true`），重启后截图与初始基线字节级一致（SHA-256 `19f5d17e…4689`），确认默认状态恢复；设备现运行 Token Dial。
  - 证据与完整记录：`evidence/firmware/device/`（`device-report.md`、`device-main.png`、`device-after-tap.png`、`device-after-swipe-right*.png`、`device-after-restart.png`、`device-status*.json`、`system-update-attempt2.log`、`restart.json`、`logs/`）。

---

## 6. 未验证 / 仍属 Wave 0（不得当作既成事实）

1. **AOD 条件能力**：CO5300 AOD 模块序列 `FE 00→51 0x33→39` 可逆性、唤醒恢复亮度、平均 ≤15 mA、8h 无可见烧屏/残影；失败则 AOD 永久默认 OFF 并回退 DIM/SLEEP。
2. **电源计**：BQ27220 5s 采样、充电三拍 15s 锁存、无 VBUS API；BSP 默认 80mAh CEDV profile 与 65mAh 电芯偏差；低 SOC/温度精度；满电浮充方向；误差下只显示“—”并按 USB 处理。
3. **输入与触感**：触摸实际同时触点数/角区手势；AI 键 30ms 去抖、280ms 双击窗、1.2s 长按、开机按键屏蔽；BMI270 法向轴/0.8s 翻面/唤醒；马达脉宽误差。
4. **声学**：ES8311 环境噪底分档/采样时延/回声；3W 喇叭最大不削波音量/PA pop；自适应提示音量 v1.1 默认关，原型只用 WebAudio 模拟，不请求麦克风。
5. **存储/安全**：NAND LittleFS `fsync`/rename 掉电原子语义、P/E 与写放大、日志损坏重建；Host Bridge 的 USB Iris RPC / Wi-Fi TCP 时延与重连、配对时钟同步；v1.1 多来源/BLE 仍未实现。
6. **渲染/物理规格**：GSP 场景 + Canvas 主表盘真机 30fps/局部重绘；中文 TTF 子集与 Reserved Font Name；QSPI 40MHz 下整帧约 24.3ms 与 AOD/亮度的真机实测；面板 AOD 电流历史值 10mA 仅为待复核线索。
7. **平台边界**：Vibe 偏好读取（`brightness/lang/timeout/haptics` 只读）与 Vibe Mode 的 DFS/light sleep/AOD 不自动继承；正常应用自行持有 display；平台锁屏/充电 AOD 抢占 display 时让出并等待。
8. **设备状态 / 回滚**：设备已安装 **Vibe Mode `0.5.1` + Token Dial `0.9.0`**（boot `724652995907585398`；当前主机有常驻 `opencode` `push_service` 时保持 `● LIVE`，否则 15s 后回 `● DEMO`；本机可运行 `python -m av_bridge.webui` 控制台）（原 Homing 固件/分区布局已被替换，/nand 文件未由本流程主动写入）。刷前 16 MiB NOR 备份位于 `D:\Mosaico\backup\agent-vane-preflash\nor-16mb-preflash.bin`（SHA-256 `c35ca83e…82a8`），既有 `backup\20261221-freeze` 保持不动；如需回滚到 Homing 须另行明确批准并按 `evidence/firmware/platform-report.md` §5.7 执行（不要 `erase-flash` 或格式化 NAND）。真机 `recover` 在此环境应**省略 `--hardware-mac`**（额外的 `esptool read-mac` 探测会复位 S31 出下载态，导致写入前失败）；设备命令带 `--device-id` 更稳定（`iris restart --project` 偶发选不到设备，`--device-id` 可成功）。详见 `evidence/firmware/device/device-report.md`。

**原型已知限制**：电池/模式/翻面/声音/触觉为前端模拟；设置与 Runway Log 不持久化（刷新回样本）；AOD 仅静态 2px 位移演示；Test Tone 需一次用户手势才能发声；未实现自动演示循环与 FIELD SLIP 主题。**固件 v0.4 限制**：仍为演示样例数据（`demo=true`）；LEDGER/LOG 为静态 DEMO 样本；设置仅内存状态，未接 NVS/NAND 持久化、真实声音/触觉/背光或 Host Bridge 实时数据；AOD/DIM/SLEEP 与低电为 UI 预览，未做 CO5300 AOD 电流/烧屏或 BQ27220 电量实测；EN/ZH 仅覆盖当前精选字符串；真机触摸验证经 ESP-Iris pointer RPC 注入（含 raw hold 长按），物理手指触感、功耗、面板温度/烧屏尚未实测（Wave 0）。

---

## 7. 来源与许可

- 官方依据：`esp-mosaico/esp-mosaico-vibe`（README、docs/game-development.md、vibe-settings.md、mosaico-cli.md、device-modes.md、mosaico-power skills）、`espressif2022/raylib-lite-engine`、ESP-GSP、ESP-Mosaico BSP/ESP-Iris 文档；IDEA 社区项目与参考游戏/字体资料见 `docs/research-and-copy.md` 与 `docs/bridge-protocol-v2.md` 来源段。
- 字体：Rajdhani、JetBrains Mono、Noto Sans SC，均为 SIL OFL 1.1，许可文本随 `assets/fonts/*OFL.txt`；发布前需按 Wave 0 做子集化与 Reserved Font Name 核对。
- 视觉参考只取设计原则（Marathon / ARC Raiders / Cyberpunk 2077），所有 Logo/图形/文案/图标为原创；不得在发布物中出现参考游戏名称作为背书或复刻素材。
- OpenCode 数据源依据（2026-12-21 公开页面）：OpenCode Go 控制台文档 <https://opencode.ai/docs/console/go>（usage endpoint 返回 `rolling`/`weekly`/`monthly` 的 `status/percent/resetsAt`）与本地 `opencode stats --json` 会话统计；官方额度与本地估算的边界见 `DECISIONS.md` D12，接入细节需 Wave 0 验证（401/403/429、Console 登录与字段漂移）。
