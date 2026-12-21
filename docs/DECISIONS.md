# Token Dial · 设计裁定记录（v0.1）

> 用于消除多路并行产出中的不一致。若其他文档或稿件与本文冲突，以本文为准；后续会回写相关章节。
> 日期：2026-12-21

## D1 主屏顶栏与环内标签（去重 / 去时钟歧义）

- 顶栏左侧固定 `TOKEN DIAL // 01`；右侧只放连接状态：正常/预警/80/95/over 为 `● LIVE`（**不在顶栏显示时钟**），离线为 `◌ OFFLINE`，未配对为 `◌ UNPAIRED`，演示为 `● DEMO`。
- 删除顶栏第二行左侧的 `CLAUDE CODE ·` 和右侧的 `5H WINDOW`，避免与环内标签重复、避开外刻度。
- 环内顶部一行显示 `CLAUDE CODE · 5H`（Provider + 当前主窗口；切到 Codex 时 `CODEX · 5H`；周窗口为主时 `CLAUDE CODE · WK`）。`5H WINDOW / WK WINDOW` 作为详情页卡片标签保留。
- 外圈刻度：每 15°，主刻度在 0/90/180/270°；底部 60° 缺口不放刻度；为顶栏/环内标签避让，对称省略 255°/285° 两枚次刻度。

## D2 时间与倒计时口径（示意样例）

- 统一示意基准本地时间：**20:25:52（UTC+8，周四）**。
- 5H 重置：倒计时 `02:14:08` → 绝对时刻 `22:40`。
- 周额度重置：`3d04h` → `MON 00:00`（按小时四舍五入；下周一 00:00）。
- 95% 样例：倒计时 `00:18:00` → 本地 `20:44`。
- 离线/过期样例最后同步：`20:22`；`OBS`（观测时间）正常详情页为 `20:25:52`。
- 所有 L1 主屏不再出现 `14:02 / 14:05`；旧文案中的 14:02/14:05 仅视为历史示例，新产出统一为上述时间。

## D3 ETA 取整规则

- ETA 仅来自官方快照的可信燃烧率且早于重置时显示，并始终带 `≈`。
- **显示取整**：`< 60m` 取整到 1 分钟并带 `≈`（`ETA 23m` → 显示 `OUT ≈ 23m`）；`≥ 60m` 取整到 5 分钟（`≈2h05m` / `≈2h`）；不可靠显示 `OUT —`。
- 公式中的原始 ETA 不取整；5 分钟样本门槛保持不变（5h 至少 3 点跨 10 分钟、周至少跨 2 小时）。
- 因此 `≈ 23m` 与“大数取 5 分钟”不冲突；`≈ 7m` 为合法分钟取整。

## D4 警告档主数字颜色

- 正常 / PACE / 80%：主数字保持 `bone`（骨白），最易读；状态由环色、斜纹、状态章、副文案和 `%` 后缀承担。
- 95%：主数字 `bone`，`%` 后缀 `critical` 橙；环 `critical`；副文案 critical。
- OVER：主数字 `over` 红，`%` 后缀 `over`；环红色斜纹。
- STALE/OFFLINE：主数字 `bone` 55% 不透明度 + `~` 前缀；不显示 0% 冒充剩余。
- DEMO：主数字保持正常配色，靠 `● DEMO` 状态与环外上沿细斜纹区分，不参与告警升级。

## D5 触感与告警预算

- 触感：ACK 20ms/30%；轻提示 60ms；95% 为 2×60ms（间隔 ≥60ms）；**OVER 为 1×260ms**（统一取 260ms，废弃 280ms 说法）。马达仅有强度 0–100，脉冲时长由软件计时结束。
- 同一周期/同一级只提示一次；回差 +2pp 或新周期才重新武装。默认无声，提示音 opt-in。面朝下、免打扰（默认 22:00–08:00）、`haptics=0` 时全部静默。
- 80% 副文案：短版 `收个尾，留点余量 / Wrap it up.`；95% 副文案：L1 环内短版 `留把劲，等重置 / Hold the big push.`，状态说明/详情/文案表完整版 `只做收尾，重活等重置 / Save the big push for reset.`（短版仅用于 L1 环内空间受限处；不得改变语义，不得恐吓）。

## D6 伙伴/数据文案

- 凭据与隐私句：`额度在这里，凭证留在主机。/ Quota here. Credentials stay home.`
- 费用：`EST. 非账单 / estimate, not a bill`。
- 缺失值显示 `—`，不用 0；`blocked=true` 且 `used<100` 时主屏显示 `0%` 可用并在状态章显示 `HOLD`，详情页显示 `BLOCKED · 已封锁`，不编造额外余量。
- Demo 仅由主机注入或原型控件触发，与真实缓存隔离，永不升级/告警。

## D7 原型与视觉稿范围

- 视觉方向：`RUNWAY // 余量开环`。`FIELD SLIP` 纸面主题、VISOR//5H 全酸绿、OPTIC TACH 仅作为文档里的备选方向，不进入本次默认界面。
- 渲染建议：GSP 场景 + Canvas 主表盘（主选），Raylib Lite 自绘 + 预热字形图集（备选）；不在同一屏混用两套 presenter。实际性能/中文字体/输入/桥接/烧屏需 Wave 0 真机验证。
- 当前设备（homing/Desk/Biscuit 固件）不被触碰；本阶段只产出设计文件、原型、Mock 数据和验证证据。

## D8 硬件融合（v0.2 / v1.1 条件项）

依据：`docs/hardware-fusion.md`、`docs/hardware-capability-matrix.json`。普通 Token Dial 应用自行持有 display 与低功耗策略；Vibe 的 DFS/light-sleep/AOD 行为不是可继承 API；`sysmeta/vibe_prefs` 只读，应用偏好只写私有 `token_dial` NVS。

- **显示/电源模式**：`ACTIVE → DIM → (AOD 条件) → SLEEP+DND`；`MUTE` 与显示状态正交。
  - `DIM`：ACTIVE 60s 无触摸/AI 后，亮度约 30%、停装饰动效、保留读数与告警；触摸/AI 回 ACTIVE 并给 10s 提亮窗口。
  - `AOD`：**v0.2 提供设计稿/原型预览，默认 OFF；作为 v1.1 条件能力，只有 Wave 0 通过（CO5300 AOD 序列可逆、唤醒恢复亮度、均值 ≤15 mA、8h 无可见烧屏/残影、timeout=0 场景）才允许启用**；失败/关闭回退 DIM 或 SLEEP。视觉以视觉稿 `16_aod_dim_zh.png` 为准：纯黑，居中 `(240,240)`、`R=84`、`8px`、300° 开环，`5H` 小标 + 36px `64%`，无主屏刻度/ETA/重置/底条/LIVE；20% 亮度、≤1fps、每 10 分钟整组像素跳移 2px。
  - `SLEEP+DND`：面朝下连续 0.8s 或手动睡眠/超时；**全屏熄黑（不显示 AOD 数字）**，静默全部声光振，不补播告警；翻回正面或触摸/AI 唤醒，首次输入只唤醒不执行动作。
  - `MUTE`：仅抑制声音+触感，屏幕照常可见；默认静音工作模式不算 MUTE；只有手动静音/免打扰时段/时钟不可信等主动静默态才在顶栏显示斜线喇叭 glyph（AOD 不显示）。
- **电量/供电**：
  - 设备为 USB 桌面常电仪器，不显示“还能用 X 分钟/小时”，不主动关机（关机/恢复归平台）。
  - 正常 USB 供电或已确认充电时**不显示电池 glyph**；确认电池放电时在顶栏最右显示极小电池 glyph（18×10 图标，独立槽位，不改变环心/主数字/状态章）。
  - 电池 ≤15% 进入低电强调：glyph 转 `caution` 并可在其旁显示整数 `12%` 与 `LOW` 小标（不抢配额主读数）；>20% 滞回退出；≤5% 转 `over`，顶栏显示 `4%` 并在主屏底部（WK 条下、AI 键上方/右侧）显示克制的低电条 `LOW POWER · 4% · 请插电`（非模态、不遮挡环/数字/AI 键，替代旧稿“左侧标题槽替换”），并全部告警静默；不主动关机。电量计不可用显示 `—` 并隐藏 glyph，按 USB 处理。
  - 低电省电（未充电且 ≤15%）：有效亮度上限 30%、停装饰动效、关闭 AOD、关闭可选提示音/麦克风采样；保留 CRIT95/OVER 的视觉，但不再额外声音/触感（Haptic/声音门控见 D5）。插电/充电恢复后回正常策略。
  - 真实充电检测：BQ27220 5s 采样、充电 3 拍约 15s 锁存；无专用 VBUS API；USB 插拔不唤醒/不导航/不切页。原型/Mock 为即时模拟，不代表真机去抖时序。
- **输入边界**：仅单指触摸、AI 键、IMU 翻面。AI 键：单击/双击（280ms 窗口）/长按 1.2s；双击有 250ms 判定延迟；上电按住 AI 进入 Vibe Mode 属于平台，应用忽略启动时按住。无多指组合手势；BOOT 不作为运行时输入。
- **声学/触感**：提示音默认 OFF、≤1s、低增益；麦克风“自适应提示音量”为 v1.1 可选、默认 OFF，仅事件提示前约 150ms 采样环境噪底，只留标量、不录音不上传不开常麦。触感按 D5（OVER 260ms）。
- **不融合清单**：摄像头、双磁力计磁吸底座/翻盖、BLE 传输、拿起/敲击唤醒、扩展灯板均不做 v0.2 核心功能（列 P2 研究）；不使用磁吸底座或摄像头作为依赖。

## D9 设置中心与大字模式几何（覆盖旧规范冲突）

- **Hub 单屏 6 行**：`DISPLAY / SOUND / HAPTICS / FOCUS / SYSTEM / PAIR DEVICE`；视觉行高 **52–56px** + 间距 8px，整行命中区域含间距 ≥60px，默认一屏放下无需滚动（替代 feature-settings-v2 §5.1 的 88px 滚动版；视觉稿 52px、原型 56px 均合格）。行主标 Rajdhani/CJK 22，右侧摘要 Mono 14–16 灰白（过宽时截断，不换行）。
- **大字模式**（以原型与 `14_main_large_type_zh.png` 为准）：主屏 hero 112px + 40px `%`、ETA 34、状态章高 44/字 22、重置行 26、周条字号 20/22；保留 provider 行、`LEFT · 剩余`、`3d04h`（实测在安全区内），仅隐藏 80%/95% 环内短副文与 DEMO 小字；子页字号/行距放大，命中区只增不减，内容可纵向滚动。
- **子页**：`DISPLAY`（亮度、LARGE TYPE、AOD 开关[能力可用时]、REDUCE MOTION、60s DIM 只读）、`SOUND`（SOUND 默认 OFF、音量默认 35%、TONE RELAY/SOFT、ADAPTIVE CHIME 默认 OFF + “仅事件时采样 · 不录音”、TEST）、`HAPTICS`（跟随 Vibe `haptics=0` 时 VIBE OFF 并禁用、标准/轻档、TEST）、`FOCUS`（免打扰 22:00–08:00、面朝下 DND、告警预算摘要、ACK 当前提醒）、`SYSTEM`（中文/EN、供电状态、RUNWAY LOG 30D + 清除长按 2s、解除配对/恢复出厂长按 2s、关于/隐私句）、`PAIR DEVICE`（沿用 6 位码/120s）。
- 危险操作统一在确认页/按钮**按住 2 秒**；恢复出厂只清 `token_dial` 私有 NVS/日志/配对并保留 Vibe 全局偏好；ACK 仅对已实际发出声音或触感的提醒产生，不改变环/数字/状态章/去重账本；自动确认默认随首次触摸/AI 附带；告警去重键含来源/窗口/`resets_at`/级别，每级每周期最多一次，回差 +2pp。

## D10 多来源 / 多窗口范围（v0.2 实测口径）

- v0.2 原型/UI 提供 **Claude Code / Codex / OpenCode 三个预制来源**（`SINGLE/DUAL` 仅原型演示开关；真实应用一次只显示一个活动来源），每次切换独立重算主窗口/告警/日志键，**不合并**不同来源的数据。OpenCode 为第三方一等来源，见 D12。
- v0.2 宿主机/设备协议最多可收 **1–3 个窗口**：`5H`(300m)、`WK`(10080m)、`EXTRA`（任意 `window_minutes`，标签 `EXTRA`）；v2 schema 可承载最多 4 个来源，但 >2 来源管理、`SOURCES` 页、4 来源切换属于 **v1.1**。
- 主窗口选择：`blocked/used≥100` > 最早可靠 ETA 耗尽 > 最低剩余；同级 `5H > WK > EXTRA`；60s 滞回（窗口触顶立即抢占）；底条只显示次优窗口；PULSE 列出最多 3 窗。
- `local_estimate` 永远独立标注，不进入主环/LOG 主结论；Demo 仅样本、永不告警/写日志/参与 ACK 与去重。

## D11 Runway Log / Stale 边界

- **STALE 定义**：设备时钟可信时，快照年龄 `> 30 min (1800s)` 进入 STALE；`resets_at` 已过则直接丢弃旧值显示 `— / 窗口已重置 · 等新读数`，不把旧值留成当前。UI 的 STALE 示例应为 ≥30min（原型采用 32m；Mock 用 1808s 合法）；旧稿中的“28m STALE”作废。**时钟不可信**时显示 `WAITING CLOCK · 等待对时`，不显示假倒计时并静默。
- **Runway Log**：设备 NAND 保留 30 天每日聚合（`date, peak_5h_used_pct, peak_wk_used_pct, resets_5h, alerts_count`），不存 raw token/prompts/费用明细；建议定长 30 槽环（约 1KB 量级，H5 样例保留区 8KiB 上限），跨日/重置/状态跃迁/至多每 15 分钟每窗落一次；坏槽/坏头/不可写只影响 LOG 与 SYSTEM 提示，不阻塞 L1/告警；清除/恢复出厂统一 2s 长按确认。
- **新增/变更文案**：低电 `插电 · 5% / PLUG IN · 5%`、`LOW POWER · 插电`、`PWR · 电池 12% · 未充电`、`AOD`、`WAITING CLOCK · 等待对时`、`仅每日聚合 · 不存提示词 / Daily aggregates only · no prompts`、`大字模式 / LARGE TYPE`；禁用文案见 `copy-matrix.json forbidden_phrases`（含“还能用 X 分钟/续航 X 小时/额度快没了！”等）。
- **文档层级**：`docs/hardware-fusion.md` 负责硬件事实与 Wave 0 清单；`docs/feature-settings-v2.md` 负责功能/设置细节（AOD/口径以 D8–D11 补丁覆盖）；`docs/bridge-protocol-v2.md` 负责协议字段/算法；`docs/copy-matrix.json` 含旧键与 v2 共 346 个双语词条；`docs/DECISIONS.md` 为冲突最终裁定。

## D12 OpenCode 纳入（与 Claude Code / Codex 并列的第三预置来源）

- **身份**：`provider="opencode"`、`agent_label="OPENCODE"`、`source_id="opencode-main"`（枚举已加入 schema；预置来源顺序 `CLAUDE CODE → CODEX → OPENCODE`，原型/预览 UI 用 `DUAL · 3 AGENTS`，单次只显示一个活动来源）。
- **数据来源必须分层**：
  - **官方额度（official）**：OpenCode Go / Console 订阅的用量窗口来自 `GET /api/experimental/usage/limits`（本机 OpenCode 服务，无需在设备取 token）或 `GET https://opencode.ai/inference/go/v1/usage`（Host 持 API key，Bearer 留在 Host）；映射 `rolling` → 5H（300m）、`weekly` → WK（10080m）、`monthly` → 第三窗口 `extra_monthly`（label `30D`, role `extra`, minutes 43200, 上限 3 窗口）；字段 `percent` 为 used%、`status`（`ok`/`rate-limited`）用于 blocked/触顶判断，`resetsAt` 归一化为 `resets_at`。`raw_source="opencode_go.usage"`。未登录 Console、无 Go 订阅、401/403/429 或字段缺失 → **没有官方窗口，不得伪造 0% 或沿用其他来源**。
  - **本地统计（仅估算）**：`opencode stats --json` 或本地会话数据只表示本机会话 tokens/费用，不是订阅剩余额度；只能以 `source="local_estimate"`、`raw_source="opencode_stats.local_estimate"` 出现在 LEDGER，仅用于详情/花费，不进入 L1 主环、ETA、告警、主窗口选择或 Runway Log 的剩余%结论。没有 Go 官方窗口时 L1 显示 `— / 本地估算见 LEDGER`，不得把估算换算成剩余百分比。
  - **Demo / Mock**：`snapshot_opencode_normal.json` 为三窗口官方样例（5H left 62 / WK left 70 / 30D left 76，5H 最紧，reset `03:05:08 → 23:31`）；`sources_example.json` 保留 4 个来源（CLAUDE CODE、CODEX、OPENCODE、LOCAL ESTIMATE），无凭证字段。
- **UI/交互**：主屏环内显示 `OPENCODE · 5H`（或主窗口为 `WK`/`EXTRA` 时对应标签）；Inspector/Swipe 在 3 个预置来源间循环（双击/方向键切下一来源；`SINGLE` 时仍只切 5H↔WK）；PULSE/LEDGER/LOG 文案与来源徽标按当前来源独立；`OPENCODE` 的第三个窗口在 PULSE 最多显示 3 张卡，底条只放次优窗口。
- **禁止**：不在设备保存 OpenCode/Console API key、cookie、会话内容；不使用“OpenCode 必须 Go 订阅”之类误导；不把 `opencode stats` 本地统计当作官方配额；不出现“OpenCode 官方合作”暗示（本项目仅接入数据适配器）。
- **数据源核实**：OpenCode Go 文档的 usage endpoint 返回 `rolling/weekly/monthly`，`percent` 已用、`status` 与 `resetsAt`；`opencode stats --json` 为本地会话统计——此分层为设计约束，Wave 0 需用真实账号/本地服务验证字段映射与错误码（401/403/429）。
