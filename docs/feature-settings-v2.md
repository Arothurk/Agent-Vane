# Token Dial · 功能与设置体系 v0.2（feature-settings-v2）

> **一致性补丁（优先于下文旧值）**：见 `docs/DECISIONS.md` D8–D12。要点：AOD 为**默认 OFF 的条件能力/原型预览**（v1.1 需 Wave 0 通过；失败回退 DIM/SLEEP），视觉为居中 (240,240)、R84、8px、300° 小环 + 36px `64%`（不是主表盘大环）；Hub 采用**单屏 6 行 × 52–56px + 8px 间距（整行有效命中 ≥60px）**，不再要求 88px 滚动行；大字模式仍为 hero 112/40 且保留 provider/LEFT/3d04h，仅隐藏短副文；v0.2 预置**三个来源**（CLAUDE CODE / CODEX / OPENCODE，OpenCode 见 D12 官方 Go 用量 vs `opencode stats` 本地估算分层），>3 来源管理/SOURCES 页留 v1.1；STALE 门槛 `>30min`（示例 ≥30m，不是 28m）；低电 glyph 规则以 D8 为准（放电/低电才显示，USB/确认充电隐藏）。文末 §12 文案已同步合并到 `docs/copy-matrix.json` 的 `v2` 对象。

> 版本 0.2.0-design · 2026-12-21 · 状态：设计规格（不含固件实现/真机签收）· 只新增本文，不回写其他文件。
> 上游：`DESIGN_BRIEF.md`、`DECISIONS.md`、`design-spec.md`、`technical-spec.md`、`research-and-copy.md`、`copy-matrix.json`、`design/tokens.json`。冲突时 DECISIONS > design-spec > 本文。
> 硬前提：**L1 主屏 3 秒读余量不退化**——表盘圆心 `(240,212)`、`R=146`、线宽 16、300° 开环（120°→60°）、主数字 104px、状态章与三通道编码全部不变；新增信息只进顶栏微图标/设置页/新标签页。
> 标记约定：**【已证实】**=已有技术规范/官方手册；**【Wave 0】**=需真机实测，失败走本文降级；**【不承诺】**=不得写入 UI/文案的推测。

## 0. 口径、恒定值与边界
| 项 | 规范 |
| --- | --- |
| 百分比 | L1 一律**剩余%**（`remaining = clamp(100 − used_pct, 0, 100)`）；仅 Runway Log 与设置说明显式写 `PEAK USED % / 峰值已用 %`。缺失 `—`，不写 0%。 |
| 顶栏（按 DECISIONS D1） | 左 `TOKEN DIAL // 01`（Mono 16 ash，baseline y=57，右缘 ≤ x=210）；右仅连接状态 `● LIVE` / `◌ OFFLINE` / `◌ UNPAIRED` / `● DEMO`，右对齐 x=424，**不显示时钟**。 |
| 新增微图标位 | 电池 glyph `x=286..306, y=48..60`（仅电池供电显示）；静音 glyph `x=310..326, y=46..62`（仅有效静音显示）；均落在顶栏清空区（270° 顶刻度 x=239..241、环外缘 y≥58），**不进入环内、不改环任何几何**。状态热区仍 `x=328..424, y=44..108`，新 glyph 不接收点击。 |
| 演示模式 | 顶栏为 DEMO 样条（沿用 design-spec §4.4），**隐藏电池/静音 glyph**；不告警、不写 Runway Log、不写真实缓存/ACK 账本；低电省电的亮度/动效限制仍物理生效。 |
| 状态优先级 | 展示：`DEMO > UNPAIRED > OFFLINE > EXPIRED > STALE > MISSING > OVER > CRIT95 > WARN80 > PACE > CRUISE`；`WAITING CLOCK`、`LOW POWER`、`MUTE` 是**叠加层**（不替换余量状态章）。 |
| 设备端禁区 | 不存云 token/cookie/提示词/项目名/邮箱/原始日志/录音；不做设备端登录、远程审批、Agent 控制；无云端同步；无广告/排行/抽卡/连续打卡。 |

## 1. 电源感知与低电策略（PWR）
**数据来源【Wave 0】**：BQ27220（I²C 0x55）读取 SoC%、充电标志、USB 在位；每 **30s** 轮询 + 上电/插拔即读，连续 **2 次**采样一致才切换档位（去抖）。读失败/超时/非法值 → `battery_unknown`：**隐藏电池 glyph、按 USB 主电源处理、关闭低电策略**，SYSTEM 电源行显示 `电量 — / BATTERY —`，绝不伪造 0% 或续航。供电判定优先级：`USB 在位 > 充电中 > 电池放电`。

| 档位（仅 `discharging` 时） | 触发 / 退出 | 主屏（L1） | 系统行为 |
| --- | --- | --- | --- |
| 正常 | 电池 >15% | 顶栏电池 glyph（x=286..306，外框 18×10+2×4 极柱，1.5→2px 整数描边），`bone`，按 SoC 填内条 | 无变化 |
| 省电 `LOW POWER` | 进入 ≤15%；退出 ≥20%（回差 +5pp）或 USB/充电 | glyph 变 `caution`；不弹窗、不闪烁 | 有效亮度上限 **30%**（`min(当前目标, 30)`）；强制停动效（等同临时减少动态，不改用户开关）；AOD 强制关；PACE/WARN80 的声音/触感抑制（CRIT95/OVER 仍可在 >5% 且其余门控通过时单次触发） |
| 极低 `CRIT ≤5%` | 进入 ≤5%；退出 ≥10% 或 USB/充电 | glyph 变 `over`；**左侧标题槽临时替换为 `插电 · 5% / PLUG IN · 5%`**（zh CJK 18 / EN Mono 16 over，持久不闪）；DEMO 中不替换标题 | 省电全部生效 + **全部声音/触感抑制**；仅保留视觉告警与 `插电` 提示；不估算“还能用 X 分钟”【不承诺】 |
| USB / 充电 | USB 在位或充电中 | **不显示电池 glyph**；标题保持 `TOKEN DIAL // 01` | 立即解除省电/极低；恢复用户亮度、动效设置与 AOD 开关（不自动改用户设置值） |

- 文案不承诺续航分钟、不写“电量不足请立即…”，无感叹号；充电/USB 恢复后 glyph 在下一帧直接消失，不播放动画。
- 电池图标为形状+填充比例+颜色三通道（低电时填充比例本身变小），非仅靠颜色；≤5% 另有文字 `插电/PLUG IN`。

## 2. 五态电源/交互模型（MODE）
显示/电源四态为 **ACTIVE → DIM → AOD → SLEEP+DND**；**MUTE 与显示状态正交**（屏幕仍可见，只静音声音+触感）。所有计时用 `system.millis()` 单调时钟，输入/唤醒重置对应计时。

| 模式 | 触发（进入） | 画面 / 亮度 | 动效 | 声音/触感 | 退出 / 恢复 |
| --- | --- | --- | --- | --- | --- |
| **ACTIVE** | 触摸/AI 键；从 DIM/AOD/SLEEP 唤醒；启动完成 | 正常 L1/L2/L3；亮度 `min(disp.brightness, Vibe brightness 上限)`（默认 60%，被 Vibe 只读值封顶）；待机 60s 无输入 | 允许 ≤30fps 转场稳态静止 | 按 §7 门控 | `T_idle ≥ 60s` → DIM |
| **DIM** | ACTIVE 连续 **60,000ms** 无触摸/AI；且未到睡眠阈值 | 同一画面，亮度 `min(base, 30%)`；状态不变、不丢内容 | **停动效**：live 点/脉冲/转场全部静止，按减少动态规则渲染 | 仍可按 §7 告警（DIM 不强制点亮、不播放转场；默认静音） | 从 DIM 被触摸/AI 唤醒 → ACTIVE 并给 **10s 提亮窗口**（`wake+10s` 内无新输入则回 DIM）；持续交互每次输入重置 60s 空闲计时 |
| **AOD**（可选） | `disp.aod=ON` 且能力探测通过 + 空闲达 `T_sleep` + 非面朝下 + 电量 >15%/USB + 非 DEMO | **20% 亮度、≤1fps**：纯黑底；4px 细开环（同圆心 240,212、R146、300°）；窗口小标 `5H/WK/EXTRA` Mono 16 ash + 形状符号 `▲/▲▲/✕/◌`；中心 `64%` Rajdhani SemiBold 36；无可信值用虚线细环+`~`/`—`；无刻度/ETA/reset/底条/live 点 | 仅数据变化或分钟翻转重绘，≤1 次/秒；**每 10 分钟整组确定性跳移 2px**（→ ↓ ← ↑ 四步循环，单帧不补间，夹在安全区内） | 不发声不振动（等同静音） | 触摸/AI → ACTIVE（10s 提亮窗口）；面朝下 0.8s → SLEEP+DND；≤15% 电量 → SLEEP；`T_sleep` 后平台接管/能力失效 → SLEEP；AOD 中不补播告警 |
| **SLEEP+DND** | ① 面朝下 ≥ **0.8s**（`focus.face_down=ON`）；② `FOCUS → 立即睡眠`；③ 空闲达 `T_sleep` 且 AOD 不可用/关闭/被省电禁用 | **全黑**（AMOLED 像素熄灭），不绘任何图标 | 无 | 全静默：抑制声音/触感/所有告警，不排队不补播 | 面朝下触发：翻回正面 ≥0.8s，或（正面时）触摸/AI；手动睡眠：触摸/AI。唤醒 → ACTIVE（10s 提亮），按当前状态静默重绘，**不重放告警** |
| **MUTE**（正交） | ① `focus.mute_now=ON`（会话内存，重启清 OFF）；② 免打扰时段生效（默认 22:00–08:00，`focus.quiet_hours=ON`）；③ 时钟不可信 fail-safe 静默（不显示 glyph，显示 WAITING CLOCK） | 屏幕**照常**处于 ACTIVE/DIM/AOD；ACTIVE/DIM 时顶栏显示静音 glyph（x=310..326，扬声器+斜线矢量，非仅颜色）；AOD 不显示该 glyph | 不变 | **全部声音+触感抑制**（含 UI ACK、试听、试振、告警、配对确认音） | 手动 MUTE 关或时段结束（08:00:00 本地，左闭右开 `[22:00, 08:00)`）自动恢复；`sound OFF & haptics ON` 等静默配置**不显示** MUTE glyph |

**与 Vibe `timeout` 的关系（只读，不写回）**：`T_sleep = max(vibe.timeout 秒, 120s)`（`vibe.timeout ∈ [1,600]`）；`vibe.timeout = 0` 或读取失败/非法 → `T_sleep = ∞`（不自动休眠，DIM 保持；仅面朝下/手动睡眠）。进入睡眠阈值点：AOD 可用且开启 → AOD；否则 → SLEEP。Vibe timeout 无法在本应用修改，DISPLAY 页只读展示；AOD 默认 OFF（Wave 0 前 opt-in，能力探测通过才可选），失败一律回退 SLEEP。
**覆盖关系**：面朝下/手动睡眠 > AOD/DIM/ACTIVE；省电 ≤15% 压过 AOD（强制 SLEEP/不进入 AOD）且压过 CRIT95/OVER 之外的声音触感；静默时段/MUTE 仅压输出不压屏幕；平台 Hub 收回 display（充电锁屏/AOD）时应用**让出并等待**，恢复后按当前计时与开关重算【Wave 0】。**不补播**：任何从 SLEEP/AOD/DIM/MUTE/离线恢复都不补声音/触感/告警。

## 3. 大字模式 / 简化模式（BIG）
`disp.large_text`（默认 OFF，NVS）。目的：视力/距离受限时仍 3 秒可读；**不改环几何、不增滚动、不删语义通道**。

| 区域 | 普通模式 | 大字模式（480×480，全部在安全区 `[56,424]×[44,424]` 内） |
| --- | --- | --- |
| L1 隐藏项 | — | 隐藏：provider 行（`CLAUDE CODE`）、`LEFT · 剩余` 标签、80%/95% 环内副文案、底条剩余时长 `3d04h`、DEMO 条 `sample data` 字样；保留 `PIN` 小标 |
| L1 环内（圆心不动） | 窗口标 18 / 主数字 104+36 / ETA 30 / 章高 36 字 20 / CJK 最小 18 | 窗口标 Mono **22** baseline y=104（顶≈88）；主数字 Rajdhani Bold **112**（调 108–116）+ 后缀 **40**，baseline y=196；ETA Rajdhani SemiBold **34** baseline y=234；状态章高 **44** top=248..292（角点 r≈134.6 < 环内缘 R138，不相交）、字 **22**、最大宽 **216**（x=132..348，内距 12）；CJK 最小 **22px** |
| L1 环下 | 重置行 24 y=360..384；底条 18（label+段条+`41% · 3d04h`） | 重置行 JetBrains Mono **26** baseline y=376（`RESET 02:14:08 → 22:40` 22 字符 ×15.6=343px ≤368）；底条 `WK` 20 + 10 段条（高 12，x=100..300）+ `41%` 20，右对齐 424，**去掉 `3d04h`** |
| 顶栏/DEMO | 标题/状态 Mono 16；DEMO 退出 CJK 18 | 标题/状态仍 Mono 16（允许）；DEMO 条缩为 `DEMO · 64% · 轻点退出`（CJK 20） |
| L2 LEDGER / LOG | 卡片内距 16；CJK ≥18；Mono ≥16 | 卡片内距 +8（卡片高度 8 的倍数，必要时整页纵向滚动）；标签 CJK **22**、Mono **18**；聚合数字不变（已 ≥44）；LOG 日标 CJK 20 / EN Mono 18，汇总数字 32→36，柱宽不变 |
| L3 Hub | 行卡 88 高 + 8 间距（pitch 96）；行主标 24/Rajdhani 或 CJK 22，副标 Mono 16 | 行卡 **96** 高 + 8 间距（pitch 104）；行主标 CJK **24** / Rajdhani **26**；副标 Mono **18**；内容高 6×104−8=616，最大滚动 300px |
| L3 子页 | 行卡 72 高 + 8（pitch 80）；主标 CJK 22 / EN 24，说明 CJK 18 / Mono 16；滑杆行 88 高 | 行卡 **88** 高 + 8（pitch 96）；主标 CJK **24** / EN 26，说明 CJK **20** / Mono **18**；值 Mono 20；按钮高 72；滑杆行 96 高、方钮 28×28（命中仍整行） |
| AOD | 36px 数字 + Mono 16 标签 | **完全不变**（AOD 是极简豁免区，不放大） |
| 无障碍/命中 | 行命中 356×72 等 | 所有命中区只增不减（高度 ≥64）；滚动位置回顶；不依赖颜色；切换即时生效并 160ms 淡入（减少动态时瞬切） |

## 4. Runway Log · 本地 30 天历史（LOG）
**定位**：只回答“最近哪几天吃紧、重置过几次、记录覆盖多少天”，不做排行榜/连续打卡/彩带/“你比上周更省”式评判。LEDGER 变为三标签 `[PULSE] [LEDGER] [LOG]`（每个宽 120、视觉 y=76..112、命中 120×64，x=56..416）。

| 项 | 规范 |
| --- | --- |
| 指标 | 每日 **峰值已用%**（`peak_used_pct`，0–300）：该本地日内所有可信官方窗口 `used_pct` 的最大值（v0.2 单来源；v1.1 多来源按当前来源分别存，不合并）。仅 `online + trusted + official` 的窗口计入；STALE/OFFLINE/EXPIRED/MISSING/DEMO/UNPAIRED/`LOCAL EST.` 一律不计。 |
| 7 天图 | 连续 7 个本地日（含今天），柱状图 `x=72..408, y=168..304`，7 柱各宽 32、缝 18（总 332，起 x=74）；纵轴 0–100%（136px，刻度仅 0/100 两条发丝线 + 50 虚线可选）；柱色按峰值档：`<80 bone`、`80–94 caution`、`95–99 critical`、`≥100 over` 并封顶 100%（帽端 hatch 标 over，不画超出）；无数据日画 2px `track` 虚线空柱 + 日标下 `—`，**不画 0 高实柱**；今日标 `signal` 2px 底点。 |
| 汇总 | 三格汇总卡 `y=312..364`：`RESETS 重置次数`（已确认的新周期首帧次数，硬过期本身不计）、`WORST 最差峰值`（`103%` 或 `—`）、`COVERAGE 覆盖天数`（`12/30 天`）；下一行 Mono 16/CJK 18：`提醒 4 · 已确认 3`（只数实际发声或振动的告警与 ACK）；底部固定隐私句 `仅每日汇总 · 不存提示词、项目名或明细 / Daily totals only`。 |
| 存储 | `/nand/token_dial/runway_log.bin`：**30 槽定长环形**（每槽 32B：day_key、peak_used_pct、resets_seen、alerts_fired、acked_count、peak_at_min、flags、crc16；头 32B；总 **992B**）；仅存聚合与事件计数，**不存**提示词/项目名/路径/token 明细/费用/录音/会话 ID。按当前来源各一份的扩展留给 v1.1。 |
| 写入时机 | ① 本地日翻转（可信时钟 00:00，封存前一日、开新槽）；② 确认新周期重置；③ 进入 WARN80/CRIT95/OVER（更新峰值/计数）；④ 每小时至多一次脏刷写（若 dirty）；⑤ 进入睡眠/AOD 前若 dirty 可并入 ④。典型 ≤32 次/天、硬顶 48 次/天，每次整槽重写；掉电安全（先写影子槽再切头，CRC 校验）【Wave 0】。 |
| 时钟/环形 | 只用可信本地时间（主机快照 `utc_offset_minutes` + TIME_SYNC）；时钟不可信 → **暂停写入不建新日**；本地日倒退（时区/DST/主机回拨）→ 不新建更早槽，累计到当前最新日；向前跳 N 天 → 空槽按无数据（`—`）不补 0。满 30 天自动覆盖最旧槽，无需确认。 |
| 损坏/不可写 | 单槽 CRC 错 → 该日按无数据（`—`），不计入 COVERAGE；头/超块损坏 → 自动重建空日志一次，LOG 页标 `重建于 12/21` 并在下次进 LOG 提示一次 toast；空间满/不可写 → 暂停日志，保留旧可读槽，LOG 页与 SYSTEM 行显示 `日志暂停 · 存储不可用`，**不影响 L1/告警**。 |
| 清除 | 仅 SYSTEM → `Runway Log 与存储` → `清除日志` → 确认页**按住 2 秒**（进度条 2s，提前松手取消并 toast `已取消`）→ 清空 30 槽与计数；L1/设置/配对不受影响。 |
| 禁止 | streak/连续天数、排名、分数、彩带/成就、百分比涨跌箭头、自动轮播页；不保存 token 明细与费用（L2 LEDGER 的聚合与费用仍只来自实时快照，不写入本文件）。 |

## 5. COMMAND DECK 2.0 · 设置中心（HUB）
### 5.1 Hub 最终 6 行与取舍
**最终顺序（6 行）**：`DISPLAY 显示` → `SOUND 声音` → `HAPTICS 触感` → `FOCUS 专注` → `SYSTEM 系统` → `PAIR DEVICE 配对设备`。
**取舍**：v0.2 仅 1 个活动来源，SOURCES 只读页无操作价值且挤占首屏，**不进 Hub**；当前来源/Agent 已常驻环内顶部与 PULSE 标题，v1.1 多来源落地时再作为第 7 行加入（Hub 本就可滚动）。不合并 SOUND 与 HAPTICS：静音 glyph/隐私（麦克风采样）/Vibe 锁定 `haptics=0` 语义不同，分开更易解释与禁用；不合并 FOCUS 与 SYSTEM：一个是高频场景开关（静音/免打扰），一个是低频危险操作（解绑/清日志/恢复出厂）。
**Hub 几何**：header `y=44..108`（368×64 拖拽/关闭区；标题 `COMMAND DECK // 设置` x=56 baseline 57，右 `下滑返回`）；视口 `y=108..424`（316px）；行卡 `x=56..412`，高 **88** + 间距 8（pitch 96），6 行内容高 568 → 最大滚动 252px；行内：主标 x=72（CJK 22 Noto Sans SC / EN 24 Rajdhani SemiBold，基线 ≈ 行顶 +34）+ 副标 Mono 16 ash（+56）；右侧值 Mono 18 ash/bone 右对齐 x=388 + 矢量 `>` 箭头至 x=400；命中整行 356×88。

### 5.2 子页通用控件几何（480×480 无键盘）
- 子页 header：`y=44..108`；返回按钮命中 `x=56..136, y=44..108`（80×64，`<` 图标 + 不写长文）；标题 `x=144` baseline 57（如 `DISPLAY // 显示`）；右侧 `下滑返回` Mono 16 ash。返回路径：返回按钮 / 下滑（header 或内容到顶后）/ AI 长按 1.2s。
- 视口 `y=108..424`；卡片 `x=56..412`（内距 12，内容 `x=72..396`）；pitch 80（行卡 72，间距 8）；滑杆行卡 88；垂直拖动滚动优先，滚动条 `x=418..420`。
- **开关行（72）**：整行点击切换；开关 56×28（R2，ON=`bone` 轨+`void` 滑块，OFF=`track` 轨+1px `ash` 边+`ash` 滑块），右侧必带 `ON/OFF` 或 `开/关` 文字；说明在标题下（CJK 18 / EN 16；受控控件右缘 x≥340 时文本最大宽 256px）。
- **分段行（72）**：右侧 2 选项各 78×64 命中（可见底 70×44、R2、选中 `bone` 边/字、未选 `ash`），标签列最大宽 150px；用于 2 选 1（语言/音色/强度）。
- **滑杆行（88）**：标题+当前值在首行（值右对齐 x=396，Mono 20）；轨 `x=72..360`、4px `track`、已填 `bone`、方钮 24×24（R2）；整行 356×88 可拖，轴锁 12px；点轨跳步进；单位 `%`；键盘不可用场景下也可点轨跳档。
- **按钮/动作行（72）**：整行或右侧 120×64 按钮；破坏性动作统一进入**确认页**：说明句 + `按住 2 秒` 按钮（160×64，进度条 2px `caution`→完成），松手/返回/AI 长按取消；确认期间不重复触发。
- **只读信息行（72）**：无焦点括线交互，值只读，说明句式灰；`UNAVAILABLE/VIBE OFF` 等禁用原因必写文字。
- **焦点与反馈**：AI 键短按=确认/切换当前焦点行（无焦点先聚焦第 1 行），双击无操作（防误触），长按 1.2s=返回上一级；焦点括线 2px `signal` 四角 12px 臂；切换/确认触感 ACK 20ms/30%（受门控）；不震动滚动。

### 5.3 设置项总表（ID · 控件/默认/范围 · 存储 · 重置 · 帮助/隐私 · 无障碍）
> 存储约定：`NVS:td.*` = 应用私有 NVS；`Vibe RO` = 只读 Vibe `sysmeta/vibe_prefs`，**永不写回**；`Host 镜像` = 配对后 Host 只读拉取有效值用于 Bridge 诊断，Host 不写、无云端同步；所有项**云同步=否**。恢复出厂（`sys.factory_reset`）清空全部 `NVS:td.*` 与本机日志/配对并回到下表默认值，**保留 Vibe 全局偏好与 ESP-Iris 平台配对密钥**；下列“重置行为”指恢复出厂后的结果。

| ID | 标签（zh / EN） | 控件 · 默认 · 范围/选项 | 存储 · 镜像 | 重置行为 · 帮助/隐私短句 | 无障碍要求 |
| --- | --- | --- | --- | --- | --- |
| `disp.brightness` | 亮度 / Brightness | 滑杆 20–100%，步 10，默认 **60**；实际 `min(值, Vibe brightness)` | `NVS:td.brightness_pct` · Host 镜像 | →60。`Vibe 上限内生效` / `Capped by Vibe brightness` | 整行可拖/点轨；值文本 `%d%%`；滑杆有焦点括线 |
| `disp.large_text` | 大字模式 / Large text | 开关，默认 **OFF** | `NVS:td.large_text` · Host 镜像 | →OFF。`隐藏次要文字，放大主数字与标签` / `Hides secondary text; enlarges digits and labels` | 切换即时生效；不缩小命中区；L1 不出现滚动 |
| `disp.aod` | 息屏显示 / Always-on display | 开关，默认 **OFF**；能力探测失败时禁用并显示 `不可用 / UNAVAILABLE` | `NVS:td.aod` · Host 镜像 | →OFF。`1 fps · 20% 亮度 · 每 10 分钟偏移 2px；不可用则回退休眠` / `1 fps · 20% brightness · shifts 2px every 10 min; falls back to sleep` | 禁用时文字说明原因；极简内容仍保形状编码 |
| `disp.reduce_motion` | 减少动态 / Reduce motion | 开关，默认 **OFF**（若平台只读暴露该偏好，首次可作初值） | `NVS:td.reduce_motion` · Host 镜像 | →OFF。`关闭切片、自检、点脉冲与转场位移；保留 AOD 2px 防烧屏跳移` / `Turns off glitch, self-check, pulses, transitions; keeps the 2px AOD burn-in shift` | 减少动态时全部信息静态可读，切页 ≤120ms 淡入/瞬切 |
| `disp.timeout_info` | 自动休眠 / Sleep timeout | 只读：`跟随 Vibe：{N}s / 永不` | `Vibe RO timeout`（不写） · 不镜像 | 不重置（非本应用设置）。`在 Vibe 设置中修改` / `Change in Vibe settings` | 只读行无焦点操作；值缺失显示 `—` |
| `snd.enabled` | 提示音 / Alert sound | 开关，默认 **OFF** | `NVS:td.sound_on` · Host 镜像 | →OFF。`默认关闭；仅告警与配对确认发声` / `Off by default; alerts and pair confirmation only` | 关闭时音量/音色/自适应/试听置灰禁用并写原因；所有声音信息有视觉+触感等价 |
| `snd.volume` | 音量 / Volume | 滑杆 10–100%，步 5，默认 **35**；`snd.enabled=OFF` 时禁用 | `NVS:td.snd_volume` · Host 镜像 | →35。`目标峰值 ≤ −18 dBFS（Wave 0 声学标定）` / `Target peak ≤ −18 dBFS (Wave 0 acoustic calibration)` | 整行可拖；禁用态文字 `提示音已关 / SOUND OFF` |
| `snd.tone` | 音色 / Tone | 分段 `RELAY` / `SOFT`，默认 **RELAY**；选中即试听一次（门控允许时） | `NVS:td.snd_tone` · Host 镜像 | →RELAY。`只改音色，不改次数与时长（各事件 ≤1s）` / `Changes timbre only, not counts or durations (≤1s each)` | 选项文字 18/16px；选中态用边框+字重+字色三通道 |
| `snd.adaptive` | 自适应音量 / Adaptive volume | 开关，默认 **OFF**；能力未通过时禁用 `不可用 / UNAVAILABLE` | `NVS:td.adaptive` · Host 镜像 | →OFF。`仅提醒触发时采样 150ms 环境噪底，不录音、不上传、不落盘；静音/免打扰/睡眠/演示不采样` / `Samples 150ms of ambient noise only when an alert fires; no recording, upload, or storage; skipped while muted, in quiet hours, asleep, or in demo` | 说明句常驻行下；关闭时不做任何麦克风访问；采样规则见 §7 |
| `snd.preview` | 试听 / Preview | 按钮行（120×64 按钮），播放当前音色 1 次（≤120ms） | 无（不存） | —。`仅当前音色+音量，单次播放` / `Current tone and volume, one shot` | 被静音/静默时段/提示音 OFF 禁用；点击显示 toast `静音中，未播放 / Muted, not played`（文字说明，不靠变灰） |
| `hap.enabled` | 触感 / Haptics | 开关，默认**跟随 Vibe**（可读且 `haptics=1` → ON；`haptics=0` → **强制 OFF 且整行禁用**，值显示 `VIBE OFF`） | `NVS:td.haptics_on`（保留用户值） · Host 镜像 · `Vibe RO haptics` 上限 | →跟随 Vibe。`遵循 Vibe 设置与静音时段；Vibe 关闭时锁定 OFF` / `Follows Vibe setting and quiet hours; locked OFF when Vibe disables haptics` | 禁用原因写 `VIBE OFF` 文字；任何触感信息都有视觉呈现 |
| `hap.intensity` | 脉冲强度 / Pulse intensity | 分段 `轻 / LIGHT`、`标准 / STANDARD`，默认 **标准**；强度倍率 0.65 / 1.0（时长不变） | `NVS:td.hap_intensity` · Host 镜像 | →STANDARD。`只调马达强度，不改脉冲时长与次数` / `Changes motor strength only, not pulse timing or count` | 选中态三通道；禁用跟随 `hap.enabled` |
| `hap.test` | 试振 / Test pulse | 按钮行：1×60ms 当前强度（标准 60% / 轻 39%） | 无（不存） | —。`单次 60ms；静音时段、睡眠或 VIBE OFF 时不振` / `One 60ms pulse; skipped when muted, asleep, or VIBE OFF` | 被禁用时 toast 说明原因（`静音中，未振动` / `VIBE OFF`） |
| `focus.quiet_hours` | 免打扰时段 / Quiet hours | 开关，默认 **ON**；固定 `[22:00, 08:00)` 本地，本期不可改起止 | `NVS:td.quiet_hours` · Host 镜像 | →ON。`时段内不发声、不振动、不补播；时钟不可信时静默` / `No sound or haptics in this window; nothing replayed; silent when clock is untrusted` | 时段用文字常驻显示；时段内顶栏显示静音 glyph |
| `focus.face_down` | 面朝下免打扰 / Face-down DND | 开关，默认 **ON**；ON=面朝下 0.8s 进入 SLEEP+DND；OFF=忽略翻面传感器 | `NVS:td.face_down` · Host 镜像 | →ON。`扣下 0.8 秒熄屏、静音、暂停告警；翻回或触摸/AI 唤醒` / `Face down for 0.8s blanks, mutes, and pauses alerts; flip up or touch/AI to wake` | OFF 时说明 `不使用翻面传感器` / `Orientation sensor ignored` |
| `focus.auto_ack` | 首次轻触确认 / Auto-confirm on first touch | 开关，默认 **ON**；ON=提醒待确认时，L1 首次触摸或 AI 键自动确认（不改变原动作）；OFF=仅显式确认（点状态章或 AI 短按） | `NVS:td.auto_ack` · Host 镜像 | →ON。`提醒后首次轻触/AI 键确认当前周期，不改变余量显示` / `First tap or AI press acknowledges the current alert cycle without changing the reading` | 显式 ACK 命中区 240×64；toast+触感回执双通道 |
| `focus.mute_now` | 立即静音 / Mute now | 开关，默认 **OFF**；仅本次开机有效，不落盘 | 会话内存（不镜像） | 重启/恢复出厂 →OFF。`仅静音声音与触感，屏幕保持可用；重启自动解除` / `Mutes sound and haptics; screen stays usable; clears on reboot` | 开启后顶栏静音 glyph + 行值 `ON/开` 双呈现 |
| `focus.dedup_info` | 提醒规则 / Alert rules | 只读信息：`每周期每档 1 次 · 回差 +2pp · 本周期已提醒 {n} 次` | 会话/快照派生（不存） | —。`同帧只取最高档；静默期不排队、不补播` / `Highest level wins per frame; no queueing or replay during mute` | 只读文本，无颜色独义 |
| `focus.sleep_now` | 立即睡眠 / Sleep now | 动作按钮行（120×64）→ 立刻 SLEEP+DND（全黑全静） | 无 | —。`立即可被触摸或 AI 键唤醒` / `Wake with touch or the AI key` | 命中 120×64；不要求二次确认（可逆且无损） |
| `sys.lang` | 语言 / Language | 分段 `中文` / `EN`，默认优先只读 Vibe `lang`（2→中文，1→EN），不可读→中文 | `NVS:td.lang` · Host 镜像 | →按 Vibe/中文回退。`仅切换静态文案；动态主机名限 ASCII 白名单` / `Switches static copy only; dynamic host names stay ASCII-whitelisted` | 切换即时生效 ≤160ms 淡入/瞬切；中文字号 ≥18（大字 ≥22） |
| `sys.power_info` | 电源 / Power | 只读：`USB 供电 / 充电中 {p}% / 电池供电 {p}% / 电量 —` + 省电标记 | 运行态（不存） · 30s 刷新 | —。`仅显示当前供电状态，不估算续航` / `Current power state only; no runtime estimates` | 状态文字完整，不靠图标颜色 |
| `sys.log_info` | Runway Log 与存储 / Runway Log & storage | 只读摘要 `{covered}/30 天 · {kb} KB`（损坏/暂停标注） + 进入清除确认 | `/nand/token_dial/runway_log.bin` · 不镜像 | 恢复出厂清空。`仅每日聚合与事件计数，不存明细、提示词或录音` / `Daily totals and event counts only; no detail, prompts, or audio` | 损坏/暂停为文字+图标，非仅颜色 |
| `sys.log_clear` | 清除日志 / Clear log | 动作 → 确认页按住 **2s**；完成 toast `日志已清除 / Log cleared` | 同上 | 清空 30 槽。`清除后不可恢复，不影响余量与设置` / `Cannot be undone; readings and settings are unaffected` | 进度条+文字 `按住 2 秒`；提前松手 toast `已取消` |
| `sys.repair` | 重新配对 / Re-pair | 动作 → 确认页按住 **2s**（已配对时）→ 生成新 6 位码（旧绑定作废）；未配对直接进配对页 | 配对态/绑定：app 私有 NVS + Host 侧配对记录（设备不存云凭证） | 清除旧主机绑定。`重新配对会替换当前主机` / `Re-pairing replaces the current host` | 确认页回退/长按取消 |
| `sys.unpair` | 解除配对 / Unpair | 动作 → 确认页按住 **2s** → 回 UNPAIRED 并生成新码；通知 Host 丢弃本设备绑定 | 清除 app 私有配对绑定；不动 ESP-Iris 平台密钥 | 清配对绑定（Host 侧由其流程撤销）。`解除后不显示余量；凭证始终不在设备上` / `Unpairing hides readings; credentials were never on the device` | 危险动作进度条+取消 |
| `sys.factory_reset` | 恢复出厂 / Factory reset | 动作 → 确认页按住 **2s** → 清 `NVS:td.*`、配对绑定、缓存、Runway Log；保留 Vibe 偏好与平台密钥 | — | 回到 §5.3 全部默认；回复 UNPAIRED。`清除本机设置、配对与日志；不改 Vibe 全局偏好` / `Clears app settings, pairing, and log; leaves Vibe preferences unchanged` | 说明句列出清/不清两项；完成 toast `已恢复出厂 / Factory reset complete` |
| `sys.about` | 关于与隐私 / About & privacy | 只读页：名称/版本 `0.2.0`、数据通路、OFL 许可、隐私三条、存储键列表 | 无 | —。固定隐私句 `配额在这里，凭证留在主机。/ Quota here. Credentials stay home.`；`本机设置与日志仅存设备，不上传云端` / `Settings and log stay on this device; nothing syncs to a cloud` | 全静态文本，可纵向滚动，返回 80×64 |

### 5.4 PAIR DEVICE 页（沿用 design-spec §4.4 几何 + 新状态）
- 布局：header `y=44..64`（左返回热区 `x=56..136,y=44..108`，标题 `PAIR DEVICE // 配对设备` x=144 baseline 57，右 `◌ PAIR` sync）；提示 1 `y=84..112`（CJK 22 `在主机打开 Token Dial Bridge`），提示 2 `y=114..132`（Mono 16 ash 步骤）；码卡 `x=80..400,y=144..252`（`panel` 底、2px `sync` 边；码 `482 197` Rajdhani Bold 72 baseline 224）；TTL `y=264..286`（`VALID 01:58 / 120s`，Mono 20）+ TTL 条 `x=120..360,y=292..298`；错误/帮助行 `y=306..354`；按钮 `y=360..424`：左 `重新生成 / REGENERATE`（x=56..236），右 `返回 / BACK`（x=244..424），均 180×64。
- **TTL**：进入即生成 6 位码（3+3 分组），`TTL=120s` 用单调时钟倒数；重生成立刻作废旧码并复位 120s；码只存会话内存，不落日志/NVS。
- **状态**：① `WAITING`：正常倒计时，帮助行 `等待主机连接 / Waiting for host`（进入 >3s 后出现）；② `FAILED`：主机拒绝（错码/超时）→ 错误行 caution 20px `配对失败，请检查配对码后重试。/ Pairing failed. Check the code and try again.`，码保留至 TTL 或失败上限；③ **连续 5 次失败** → `VOID`：码卡区覆盖 `配对码已作废 / CODE VOID`（26px over），码与 TTL 条隐藏，仅 `重新生成` 可点并自动聚焦，`返回` 保留；④ `EXPIRED`：TTL 到 0 → 码卡区 `已过期 / EXPIRED`（26px caution），倒计时 `00:00`，焦点自动到 `重新生成`；⑤ `SUCCESS`：可选 100ms 确认音（声音开且非静音）+ 20ms/30% ACK 触感；写本地配对态，回 L1；首帧前显示 `— / 等待首次快照`（不写 0%）并静音，首帧到达按状态机渲染且**不补放告警**。
- 错误不整包回显上游内容；不显示 token/密钥/URL；配对成功后 `PAIR DEVICE` 页下次进入仍可生成新码（需先在 SYSTEM `重新配对` 走 2s 确认）。

## 6. 多来源与多窗口边界（SRC）
| 维度 | v0.2（本次设计/原型覆盖） | v1.1（后置） |
| --- | --- | --- |
| 来源数 | **1 个活动来源**（一次绑定 1 个 Host Bridge 来源）；Hub 无 SOURCES 行 | 已配对来源上限 **4**（`MAX_SOURCES=4`）；Hub 第 7 行 `SOURCES`（只读列表：来源显示名 `CLAUDE CODE 1`/`CODEX 1`/`AGENT 1` 枚举+序号、当前标记、ONLINE/STALE/OFFLINE；移除来源需 2s 长按；移除最后一个→UNPAIRED） |
| 来源显示名 | 仅白名单：`CLAUDE CODE` / `CODEX` / `AGENT`（环内顶部+`·`+主窗口；`AGENT` 为未知枚举回退） | 同左 + 序号（`CLAUDE CODE 2`）；禁止项目名/邮箱/模型名/自由文本 |
| 切换 | 单来源：L1 左右滑/AI 双击切 5H↔WK（现有 PIN 规则）；L2 左右滑/C 标签 | L1 左右滑/AI 双击在**来源间**切换（每来源保留各自主窗口与 PIN 记忆）；L2 左右滑切来源，标签改点击/AI 短按切 `PULSE→LEDGER→LOG`；L2 标题右侧显示 `来源 2/4 / SOURCE 2/4` |
| 窗口数 | 宿主最多提供 **3 个官方窗口**：5H（300m）、WK（10080m）、其余（任意 `window_minutes`）标 **`EXTRA`**（L2 卡片显示 `EXTRA · {N}H` 或 `EXTRA · {N}M`，由 `window_minutes` 换算，如 1440→`EXTRA · 24H`）；未知/缺字段窗口不可用（`—`） | 同左；每来源独立 3 窗口 |
| 主窗口选择 | 全部官方可信窗口参与：`blocked/used≥100` > 最早可靠 ETA 耗尽 > 最低剩余；同级次序 `5H > WK > EXTRA`；60s 滞回（挑战窗进 OVER 立即抢占）；主环只显示当选窗口，顶部标签 `{PROVIDER} · {5H / WK / EXTRA}` | 同左（按当前来源分别计算并记忆） |
| 底部副条 / L2 | 底部副条只显示次优窗口（`WK` 或 `EXTRA`），不轮播；L2 PULSE 纵向列出最多 3 个窗口卡（视口 316px 滚动）；`EXTRA` 卡同上带 `EXTRA` 标签 | 同左；每个来源分别显示 |
| 数据隔离 | **不合并**不同来源/窗口的余量、token 或费用；不复用百分比；LEDGER 仅当前来源；`LOCAL EST.` 永不参与 L1/LOG | 多来源同样不合并；Runway Log、ACK 账本、告警去重键均含 `source_id`（`(source_id, window_id, resets_at)`）；PULSE/LEDGER 仅显示当前来源 |
| 设备登录 | 无账号、无登录、无 token；凭证只在 Host Bridge | 同左；BLE 仅作 v1.1 备选研究，不改变凭证边界 |

- 宿主快照 schema 建议：`source_id`（ASCII ≤16）、`windows[]` 1–3 项（`id` 枚举 `five_hour|seven_day|extra`，其他 `window_minutes` 自动显示 `EXTRA`）、`source_ordinal`；设备拒收 >3 窗口或未知来源名，不让额外字段进入 UI。
- `EXTRA` 窗口同样适用于 80/95/OVER 状态与告警（独立周期去重）；同帧多窗口事件只取最高优先级一次。

## 7. 提醒、ACK 与优先级（ALERT）
### 7.1 档位、回差与预算
| 档位 | 进入（used% 口径，官方可信在线） | 退出回差 | 告警预算（每 `(source, window, resets_at)` 周期） | 标准声音（默认关） | 标准触感（默认随 Vibe） |
| --- | --- | --- | --- | --- | --- |
| PACE | `G > +5pp` 或可靠 ETA 早于重置（仅 used<80） | `G ≤ +3pp` 且非早耗尽 | 冷却 **10 分钟**，冷却后可再触发 | 90ms 柔和轻咔（RELAY）/ 90ms 柔音（SOFT） | 1×60ms @55%（轻：36%） |
| WARN80 | used ≥ 80 | used < 78（+2pp） | 每周期 **1 次** | 2×120ms，间隔 80ms | 1×60ms @60%（轻：39%） |
| CRIT95 | used ≥ 95 | used < 93（+2pp） | 每周期 **1 次** | 3×90ms+间隔 60ms+1×220ms（总 670ms ≤1s） | 2×60ms，间隔 120ms，@65%（轻：42%） |
| OVER | used ≥ 100 或 `blocked` | used < 98 且 `!blocked`（+2pp） | 每周期 **1 次** | 1×350ms 低频闷响 | 1×260ms @90%（轻：59%） |
| PAIR_OK | 配对成功 | — | 每次配对 1 次 | 100ms 轻确认音 | 1×20ms @30%（轻：20%） |
| ACK | 确认当前提醒 | — | 每次待确认 1 次 | 无声 | 1×20ms @30%（轻：20%） |

- 强度数值为 Wave 0 标定起点（马达只收 0–100 强度，时长由软件定时器按真实经过时间强制关断）；轻档 = 标准 ×0.65 四舍五入、最低 15%；**时长/次数/序列不因轻档或音色包改变**。
- **去重**：WARN80/CRIT95/OVER 同周期同档最多 1 次（退出再进入也不重响，仅视觉回差）；PACE 10 分钟冷却；新 `resets_at` 周期重新武装；ACK **不会**重新武装也不阻断更高档升级；同帧多事件只取最高优先级：`OVER > CRIT95 > WARN80 > PACE > PAIR_OK`，其余丢弃不排队。
- **绝不发声/振动**：正常刷新、DEMO、UNPAIRED、STALE、OFFLINE、EXPIRED、MISSING、`WAITING CLOCK`、恢复在线（仅 160ms 括线）、从任何静默/睡眠恢复、保存设置以外无回执的点击、滚动。

### 7.2 输出门控与优先级（从高到低）
| 顺序 | 条件 | 抑制范围 |
| --- | --- | --- |
| 1 | `DEMO`、`UNPAIRED`、`STALE/OFFLINE/EXPIRED/MISSING`、未达样本门槛 | 全部声音/触感（不产生 pending ACK） |
| 2 | `SLEEP+DND`（面朝下/手动睡眠/平台休眠）或屏幕被 Hub 接管 | 全部 + 不排队不补播 |
| 3 | `WAITING CLOCK`（时钟不可信/重启未对时） | 全部声音/触感 + 免打扰 fail-safe 静默 + 暂停日志写日 |
| 4 | 静默时段生效（`focus.quiet_hours=ON` 且本地时间 ∈ `[22:00, 08:00)`）或 `focus.mute_now=ON` 或 DEMO/系统静音 | 全部声音/触感（含试听/试振/ACK 触感） |
| 5 | 低电：≤15% 省电（仅电池） | 抑制 PACE/WARN80；CRIT95/OVER 允许至 >5%；**≤5% 抑制全部** |
| 6 | `Vibe haptics=0` / `hap.enabled` 有效 OFF | 仅触感（声音仍按 1–5 与开关） |
| 7 | `snd.enabled=OFF`（或麦克风/自适应不可用回退） | 仅声音（静默回退不报错，不延迟告警） |
| 8 | 自定义 | 时间线：`sound_on` + 音量 35% 映射峰值目标 ≤−18 dBFS；自适应开启时见下 |

**自适应提示音量（`snd.adaptive=ON`，默认 OFF）**：仅当本次告警已通过 1–7 且将实际发声时才采样：在发声前取 **150ms** 环境噪底（24kHz 单声道 S16，只在 RAM 计算 RMS，**不落盘、不写入日志、不上传、不保存波形**，用完即弃）；采样频率 ≤1 次/60s。噪底 `< −55 dBFS` → −3 dB；`−55..−40 dBFS` → 0 dB；`> −40 dBFS` → +4 dB（`> −30 dBFS` 最高 +6 dB）；输出峰值硬限 ≤−9 dBFS，主音量仍生效。采样失败/超时 → 0 dB 且不阻塞发声（总延迟 ≤150ms）。静音、静默时段、睡眠、DEMO、省电 ≤5%、提示音关闭时**完全不采样**。以上门限为设计目标，真机声学实测列 v1.1；ℹ 仅事件触发、无常开麦克风。

### 7.3 ACK（确认当前提醒周期）
- **何时存在 pending ACK**：某档告警**实际发出了声音或触感**（任一；被门控静默则无 pending，不需要 ACK）。存储 `{source_id, window_id, resets_at, level, fired_at}`；同周期升档时替换为更高档 pending；周期重置/离线/演示清空。
- **ACK 动作**：标记该 pending 已确认、立即软停正在播放的声音/触感、停止 CRIT95 的 30s 点脉冲；`acked_count++` 计入 Runway Log 下次刷写；给 1×20ms/30% ACK 触感（若触感允许且未静音）；不改变环、数字、颜色、状态章、ETA/reset 或去重账本；toast（1600ms，底部组件）`已确认当前提醒 / Alert acknowledged`。
- **入口与 `focus.auto_ack`**：ON（默认）——L1 待确认期间，任意首次触摸或 AI 键在**执行原动作的同时**静默完成 ACK（不额外 toast；触感按门控）；OFF——只接受**显式 ACK**：点状态章命中区 `x=120..360, y=256..320`（240×64，**优先于表盘点按**），或 L1 待确认时短按 AI 键（该次输入只做 ACK，不打开 PULSE，toast 提示；下一次 AI 键恢复打开 PULSE）。点环打开 PULSE 不改变（ON 时顺带 ACK）。
- 视觉状态在任何 ACK 下**不变**；仅一次性残余动效（点脉冲）可被提前停止。

### 7.4 二次确认动作
需按住 **2,000ms** 的破坏/替换动作：`解除配对`、`重新配对`、`清除日志`、`恢复出厂`（统一：点行 → 确认页 → 按住 2s，2px 进度条；提前松手/返回/AI 长按 → 取消 + toast `已取消`；完成后 toast 对应回执，同屏最多 1 条）。普通开关（静音、免打扰、AOD、声音、触感、自动确认、大字、减少动态）**即时生效不弹确认**。

## 8. 首启与异常流（FLOW）
| 场景 | 行为（全部静音、无假数、不补播） |
| --- | --- |
| 首次启动（无配对且未选过语言） | ① `LANGUAGE // 语言` 屏：提示 `选择语言 / Choose language`（可选预高亮 Vibe 只读语言）；两枚 280×64 按钮 `中文` / `English`（y=196/276）→ 写 `sys.lang` 直接进 ②；`稍后 / Later`（x=160..320,y=360..424）跳过到 UNPAIRED L1。② `PAIR DEVICE` 自动生成 6 位码并开始 120s 倒计时。③ 配对成功 → 首帧前 L1 虚线空环 + `—` + `已配对 · 等待首次快照`（不显示 0%）；首帧到达静默转正常（即使首帧是 85% 也不补放 WARN80）。 |
| 未配对 | L1 UNPAIRED（沿用 design-spec）：虚线开启弧、隐藏数值/刻度/端帽、码+TTL、不进入告警/日志；点数字重生成、点环或右上状态进入 PAIR DEVICE；可下滑进 Hub（Demo 可启动但不出告警不写日志）。 |
| 配对码过期/失败/重生成 | 见 §5.4：120s 到 0 → `已过期 / EXPIRED` 焦点跳 `重新生成`；5 次连续失败 → `已作废 / CODE VOID`；重生成/成功/失败/过期均不显示密钥；成功回 L1 不补告警。 |
| 主机断开/重连 | 心跳 5s，连续丢 3 次（≈15s，加调度余量）→ OFFLINE：保留最后值 `~` 55%、虚线灰环、`OUT —`、无告警、不写日志；重连且有新快照 → 按状态白名单重算、160ms sync 括线一次、不补播；仅重连无新快照 → STALE/EXPIRED 规则。 |
| 快照过期/硬过期 | 在线但年龄 >30min → STALE（`~`+年龄+`◌ STALE`）；`resets_at ≤ now` 且无新周期 → EXPIRED（`—`、`窗口已重置 · 等新读数`）；首帧缺关键字段 → MISSING（`—`，等待新读数）。 |
| 系统时间不可信 | 设备重启后未收到 `TIME_SYNC`/可信时间，或快照 `clock_trusted=false`：无快照 → 空虚线环 + `—` + 章 `◌ WAITING CLOCK · 等待对时`，reset 行 `等待主机对时`；有新鲜快照但时钟不可信 → 保留环/%/ETA，reset 行替换为 `WAITING CLOCK · 等待对时`，**不显示假倒计时/绝对时刻（`--:--`）**；同时触发免打扰 fail-safe 静默、暂停 Runway Log 日翻转、不参与告警。TIME_SYNC+有效快照到达 → 静默恢复倒数与静默时段判断，不补播。配对页 TTL 继续用单调时钟不受影响。 |
| 低电/极低 | 见 §1：≤15% 省电（屏上仅 glyph 变色）；≤5% 标题槽 `插电 / PLUG IN` + 全部告警静默；插 USB/充电立即恢复；电量计读失败按 USB 处理（glyph 隐藏、SYSTEM 显示 `电量 —`）。 |
| 日志损坏/空间满 | 见 §4：坏槽跳过 `—`；坏头重建一次并标注；不可写 → 暂停并在 LOG/SYSTEM 显示文字；L1/告警照常。 |
| 演示进入/退出 | 仅 Host 注入或原型控件/入口触发；进入后顶栏 DEMO 条、隐藏电池/静音 glyph、不告警、不写日志/缓存/ACK 账本、不参与去重；轻点 DEMO 条退出 → 按当前真实配对/快照重算（未配对回 UNPAIRED，无快照按 MISSING/STALE/WAITING CLOCK），静默、无括号补播。 |
| 恢复出厂/解除配对后 | 2s 长按完成 → 清对应数据 → 回 UNPAIRED 并自动生成新 6 位码；不再显示旧值/旧日志；Vibe 全局偏好不变。 |
| 平台锁屏/充电 AOD 抢占 | Hub 持有 display 时应用让出并静默等待，不抢屏不闪回；恢复后再按计时与开关重算；AOD 自定义是否可行以 Wave 0 为准，失败则回退 SLEEP。 |

## 9. 功能分层（v0.2 / v1.1 / P2 / 明确拒绝）
| 层级 | 范围 |
| --- | --- |
| **v0.2（本次设计与原型必须覆盖）** | 电源感知 glyph + 省电/极低策略（电量计不可用降级）；五态模型（ACTIVE/DIM/AOD 可选+回退 SLEEP/SLEEP+DND/MUTE）；大字模式（L1/LEDGER/LOG/Hub/子页）；Runway Log 30 天（LOG 第三标签、7 天柱、汇总、清 2s、损坏/满降级）；COMMAND DECK 2.0 六行 Hub + DISPLAY/SOUND/HAPTICS/FOCUS/SYSTEM/PAIR DEVICE 全部设置项与 2s 确认；单来源 + 最多 3 窗口（`EXTRA`）；ACK 语义、告警去重/优先级/静默矩阵；首启语言→配对与全部异常流；中英双语文案增量。 |
| **v1.1（可后置）** | 多来源管理（≤4、SOURCES 第 7 行、L2 切来源、按来源独立日志/去重/主窗口记忆）；自适应提示音量的真机声学标定与实测门限；Runway Log 更长历史（>30 天）与 Host 只读导出/备份（仍不存明细）；BLE 备选传输（可行性/隐私复核后）；自定义免打扰起止/多时段；更多音色包。 |
| **P2 研究（默认否，需单独隐私/硬件评审与用户明确同意）** | 磁吸充电底座（配件形态未验证）；双机团队视图（默认不做跨来源合并，只可研究“并排独立设备”）；语音查询（按住说话、本地短指令，**非**常开麦克风）；摄像头在场/会话检测（默认否：与 USB 刷机互斥、隐私风险高）。均不进入 v0.2/v1.1 承诺。 |
| **明确拒绝（永不做）** | 常开/持续麦克风或录音；设备端账号登录、存云 token/cookie/凭证；云端助手/聊天机器人；向主机发送控制指令/远程审批/Agent 操作；排行榜、连续打卡 streak、抽卡/卡牌、彩带/成就、社交比较；广告/赞助卡/亮屏广告/信息流；医疗或数字健康疗效宣称；续航分钟保证、账单精确/实际扣费宣称。 |

## 10. 屏幕/导航地图与关键屏 ASCII 线框
**导航地图**
```text
[首次启动] LANGUAGE ──选择──▶ PAIR DEVICE ──成功──▶ L1(等待首帧→正常)
                                 ▲  ▲                    │
L1 MAIN ◀──下滑/AI长按── L3 HUB ▶ DISPLAY / SOUND / HAPTICS / FOCUS / SYSTEM ─▶ 子页(确认/About)
  │  ▲                     │ 6 行滚动                                │
  │  └─下滑/返回/AI长按─────┘                                      └─ SYSTEM ▶ PAIR DEVICE / LOG 清除确认
  ├─点环/短按AI─▶ L2 [PULSE][LEDGER][LOG]  (点标签/AI短按切；下滑/AI长按回 L1)
  ├─左右滑/AI双击 ─▶ 切主窗口(单来源；v1.1 切来源)
  ├─点状态章(待ACK)/短按AI(auto_ack=OFF) ─▶ ACK(不改视觉状态)
  ├─点右上状态/同步区 ─▶ 刷新
  ├─下滑 / AI长按1.2s ─▶ L3 HUB；L3 内 AI长按/下滑 ─▶ 上一级
  ├─面朝下 0.8s ─▶ SLEEP+DND；翻回/触摸/AI ─▶ ACTIVE
  └─空闲 60s ─▶ DIM ──(Vibe timeout, AOD 可用且开)─▶ AOD ─▶ 触摸/AI 回 ACTIVE / 面朝下 SLEEP
```

```text
L1 主屏（更新后；示意为电池供电 12% + 手动静音）
 x=56                        x=286 310       x=328             x=424
 +------------------------------------------------------------------+ y=44
 | TOKEN DIAL // 01          [batt] (x)       ● LIVE               | 44-64   (x=240 顶刻度在标题/状态间)
 |              . . ticks R156-164（255/285 省略） . .              | 48-56
 |                (          CLAUDE CODE · 5H         )             | 89-121  ← 环内顶部标签，位置不变
 |                (              64 %                 )  R146/w16   | base 194
 |                (           LEFT · 剩余             )             | 200-226
 |                (           OUT ≈ 23m               )             | 232-264
 |                (        ● CRUISE · 巡航            )  h36        | 270-306
 |  RESET 02:14:08 → 22:40                                          | 360-384
 |  WK [## ## ## ## #- -- -- -- -- --]         41% · 3d04h         | 394-424
 +------------------------------------------------------------------+ y=424
 注：电池 glyph 仅“电池放电”出现（>15% bone / ≤15% caution / ≤5% over 且标题槽 → `插电 · 5% / PLUG IN · 5%`）；静音 glyph 仅 `mute_now` 或免打扰生效；DEMO 两者隐藏；环/主数字/章 0 改动。
```

```text
L2 LEDGER-LOG（三标签之 LOG）                    L3 COMMAND DECK 2.0 · HUB
 +------------------------------------------+    +------------------------------------------+ y=44
 | LEDGER // CLAUDE CODE          ● LIVE    |    | COMMAND DECK // 设置          下滑返回   | 44-64
 | [PULSE] [LEDGER] [LOG]                   |    | +--------------------------------------+ | 108
 | RUNWAY LOG · 近 7 天        30 天环形     |    | | 显示 DISPLAY                      >  | | h88
 | +--------------------------------------+ |    | | 60% · 大字 关 · AOD 关                | |
 | | PEAK USED %  (7 柱：一 二 三 四 五 六 日) | |    | +--------------------------------------+ |
 | | 100% |                 ▓           ▓  | |    | | 声音 SOUND                        >  | | 204
 | |      |   ▓    ▓     ▓     ▓   ▓  ▓   | |    | | 关 · 默认静音                         | |
 | |   0% +--一----二----三----四--五--六--日| |    | +--------------------------------------+ |
 | +--------------------------------------+ |    | | 触感 HAPTICS（跟随 Vibe · 标准）        | | 300
 | | RESETS 2 | WORST 103% | COVERAGE 12/30| |    | | 专注 FOCUS（22:00–08:00 · 首次轻触确认） | |
 | | 提醒 4 · 已确认 3 · 今日 ▓ 92%        | |    | | 系统 SYSTEM / 配对设备 PAIR DEVICE    | | 396+
 | +--------------------------------------+ |    | | … 共 6 行，内容高 568，最大滚动 252    | |
 +------------------------------------------+    +------------------------------------------+ 424
 仅每日汇总 · 不存提示词、项目名或明细（LOG 页脚 x=72,y=400..424）
 标签 x=56..176/176..296/296..416 各 120×64；柱区 x=72..408,y=168..304；汇总 y=312..364。
 Hub：视口 y=108..424；行卡 x=56..412 高 88+间距 8；顺序=显示/声音/触感/专注/系统/配对设备；滚动条 x=418..420。
```

```text
L3.1 DISPLAY // 显示                            L3.2 SOUND // 声音
 +------------------------------------------+    +------------------------------------------+
 | <   DISPLAY // 显示              下滑返回 |    | <   SOUND // 声音                下滑返回 |
 | | 亮度 BRIGHTNESS              60%      | |    | | 提示音 ALERT SOUND     [OFF] 关     | |
 | | [====O-------------------]            | |    | | 默认关闭                          | |
 | | 大字模式 LARGE TEXT          [OFF] 关  | |    | | 音量 VOLUME           35%  (禁用)   | |
 | | 隐藏次要文字，放大主数字与标签          | |    | | [=O-------------------------]      | |
 | | 息屏显示 ALWAYS-ON           [OFF] 关  | |    | | 音色 TONE       [RELAY][ SOFT ]    | |
 | | 1 fps · 20% · 每 10 分钟偏移 2px       | |    | | 自适应音量 ADAPTIVE   [OFF] 关     | |
 | | 减少动态 REDUCE MOTION       [OFF] 关  | |    | | 仅提醒时测噪底，不录音不上传        | |
 | | 关闭切片、自检、脉冲与转场位移          | |    | | 试听 PREVIEW             [ 试听 ]   | |
 | | 自动休眠 SLEEP TIMEOUT   跟随 Vibe 180s| |    | | 仅当前音色+音量，单次播放           | |
 | | 在 Vibe 设置中修改（只读）              | |    | | （底部固定：不录音、不上传、不保存） | |
 +------------------------------------------+    +------------------------------------------+
 行卡 72 高+8 间距；滑杆行 88；值右对齐 x=396；无键盘：整行点按/拖动，AI 短按切换焦点行。

L3.3 HAPTICS // 触感                           L3.4 FOCUS // 专注
 +------------------------------------------+    +------------------------------------------+
 | <   HAPTICS // 触感              下滑返回 |    | <   FOCUS // 专注                下滑返回 |
 | | 触感 HAPTICS          [OFF] VIBE OFF  | |    | | 免打扰时段 QUIET HOURS  [ON] 开    | |
 | | 在 Vibe 中开启触感后可调（整行禁用）    | |    | | 22:00–08:00 · 不发声不振动         | |
 | | 脉冲强度 PULSE INTENSITY  [轻][标准]   | |    | | 面朝下免打扰 FACE-DOWN  [ON] 开    | |
 | | 只调强度，不改时长与次数                | |    | | 扣下 0.8 秒熄屏、静音、暂停告警     | |
 | | 试振 TEST PULSE          [ 试振 ]      | |    | | 首次轻触确认 AUTO-ACK   [ON] 开    | |
 | | 单次 60ms · 静音或 VIBE OFF 时不振      | |    | | 提醒后首次轻触/AI 键确认当前周期    | |
 | | （触感 LOG 与告警预算见 §7）            | |    | | 立即静音 MUTE NOW       [OFF] 关   | |
 | +------------------------------------------+    | | 仅静音，屏幕可用；重启自动解除       | |
 +------------------------------------------+    | | 提醒规则 DEDUP  每周期每档 1 次 +2pp| |
                                                 | | 立即睡眠 SLEEP NOW      [ 睡眠 ]   | |
 禁用行整行灰但保留 `VIBE OFF` 文字原因。          +------------------------------------------+
```

```text
L3.5 SYSTEM // 系统（滚动）                     L3.6 PAIR DEVICE // 配对设备（沿用配对页）
 +------------------------------------------+    +------------------------------------------+
 | <   SYSTEM // 系统               下滑返回 |    | <   PAIR DEVICE // 配对设备     ◌ PAIR  |
 | | 语言 LANGUAGE        [ 中文 ][ EN ]    | |    |   在主机打开 Token Dial Bridge          |
 | | 电源 POWER    USB 供电 / 充电中 82%    | |    |   1 打开 Bridge  2 输入下方 6 位码      |
 | | 电池供电 12% · 省电中 · 不估算续航      | |    |   +--------------------------------+   |
 | | Runway Log 与存储   12/30 天 · 0.7 KB  | |    |   |           482 197              |   |
 | | 仅每日聚合，不存明细 → 进入清除(2s)     | |    |   +--------------------------------+   |
 | | 重新配对 RE-PAIR            >          | |    |        VALID 01:58 / 120s              |
 | | 解除配对 UNPAIR             >          | |    |        [########----------------]      |
 | | 恢复出厂 FACTORY RESET      >          | |    |   配对失败，请检查配对码后重试。         |
 | | 保留 Vibe 全局偏好 · 清除本机设置/日志  | |    |   [ 重新生成 REGENERATE ][ 返回 BACK ] |
 | | 关于与隐私 ABOUT & PRIVACY  >          | |    +------------------------------------------+
 | +------------------------------------------+    过期：`已过期 / EXPIRED`（00:00，焦点→重新生成）；5 次失败：`配对码已作废 / CODE VOID`（仅重新生成+返回）。
 破坏性行（重新配对/解除配对/清除日志/恢复出厂）点入确认页：按住 2 秒（进度条），松手/返回取消。
```

```text
AOD（可选；20%，≤1fps）                        SLEEP+DND
 +------------------------------------------+    +------------------------------------------+
 |                                          |    |                                          |
 |                 ( 5H · ▲ )               |    |                                          |
 |               (   64 %    )  4px 细环     |    |               （全黑 AMOLED 熄像素）       |
 |                 R146 / 300°              |    |        面朝下或手动睡眠 · 无声无振          |
 |                                          |    |        翻回 ≥0.8s / 触摸 / AI 键唤醒       |
 |                                          |    |        唤醒后静默重绘，不补播告警            |
 +------------------------------------------+    +------------------------------------------+
 AOD：无刻度/ETA/重置/底条/live 点/电池 glyph；STALE 用虚线细环+ `~`；缺失 `—`；每 10 分钟整组跳移 2px
 （→↓←↑，无补间，安全区内）；触摸/AI 唤醒；≤15% 电池或平台不支持直接休眠。
```

## 11. 验收场景与 3 秒主屏不回退检查
| # | 场景（前置 → 操作 → 期望；证据） | 覆盖 |
| --- | --- | --- |
| A1 | 3 秒主屏不回退：USB 正常快照 → 3 秒内说出剩余%、状态档、主窗口；环心 `(240,212)` R146 线宽 16、300° 弧、主数字 104、章高 36 与基线像素差=0；顶栏无电池/静音 glyph（截图+几何断言）。 | 3s/主屏 |
| A2 | 电池 15% 省电：仅电池 15% → 顶栏电池 glyph caution（x=286..306）、亮度目标 ≤30、动效停、AOD 不进入；降至 14%–19% 仍省电，20% 或插 USB 退出；环几何与文案 0 变化（截图+日志）。 | §1 |
| A3 | 极低电 ≤5%：电池 5% → 标题槽 `插电 · 5% / PLUG IN · 5%`、glyph over、全部声音/触感抑制；插 USB → 标题/亮度/AOD 开关恢复、glyph 消失；无续航分钟文案（录屏+日志）。 | §1 |
| A4 | 电量计失效：模拟 I²C 读失败 → 无 glyph、不触发省电、SYSTEM 电源行 `电量 — / BATTERY —`、告警与 L1 正常（日志+UI dump）。 | §1/§8 |
| A5 | 状态时间线：Vibe timeout=180 → 60s DIM（30% 静止）→ 180s AOD（20%，≤1fps，1 次/秒上限）；触摸回 ACTIVE，10s 无输入回 DIM；面朝下 0.8s → SLEEP+DND（全黑、静默、无排队），翻回 0.8s → ACTIVE 无补播（录屏+帧计数+功耗）。 | §2 |
| A6 | AOD 降级：能力探测失败/`disp.aod=OFF` → 行禁用写 `不可用 / UNAVAILABLE`；到睡眠阈值直接 SLEEP，无报错弹窗（截图+日志）。 | §2/§5.3 |
| A7 | 静音正交：默认 `sound OFF` 不显示 MUTE glyph；开启 `focus.mute_now` → glyph 出现（x=310..326）、屏幕/环/告警视觉照常、试听/试振/ACK 触感全静默；进 22:00 时段自动同效、08:00 退出；重启后手动 MUTE 清 OFF、时段仍生效（录屏+日志）。 | §2/§7 |
| A8 | 大字模式 L1/L2/L3：开启后隐藏 provider、`LEFT · 剩余`、副文案、`3d04h`；实测主数字 112/后缀 40、窗口 22、ETA 34、章 44(字 22)、reset 26、底条 20；全部在安全区且无裁切；Hub/子页行卡 96/88 高、CJK≥22、滑动到底；AOD 画面不变（截图+文本 bounds+对比度脚本）。 | §3 |
| A9 | Runway Log 数据正确：注入跨 2 本地日含 1 次新周期重置、WARN80、103% OVER、STALE 与 DEMO 样本 → LOG 7 柱正确、`RESETS 1`、`WORST 103%`、`COVERAGE 2/30`、提醒/确认计数正确；STALE/DEMO 不计入；`runway_log.bin` 扫描 0 提示词/项目名/token/录音字段（dump+截图）。 | §4 |
| A10 | 日志环形/清除 2s：写入 31 天 → 覆盖最旧，COVERAGE ≤30；点清除 → 确认页按住 1.5s 松手 → `已取消` 数据不变；按住 2.0s → 清空、LOG 显示空态、L1 不变（录屏+文件对比）。 | §4/§7.4 |
| A11 | 日志损坏/满：坏槽 CRC → 该日 `—` 非 0、COVERAGE 不含该日；坏头 → 自动重建一次并标 `重建于`；只读/不可写 → `日志暂停 · 存储不可用` 且 L1/告警正常（注入故障+截图）。 | §4/§8 |
| A12 | Hub 结构与滚动：L1 下滑 → Hub 6 行顺序 `显示/声音/触感/专注/系统/配对设备`；滚动到最后一行可达（最大 252px）；逐行进入子页，返回按钮/下滑/AI 长按 1.2s 均回 Hub；无 SOURCES 行（截图+坐标记录）。 | §5.1 |
| A13 | 设置默认与锁定：恢复出厂后逐项核对默认值（亮度 60、声音 OFF/35/RELAY/自适应 OFF、触感随 Vibe/标准、免打扰 ON 22–08、面朝下 ON、auto_ack ON、大字 OFF、AOD OFF、减少动态 OFF）；Vibe `haptics=0` 时 HAPTICS 行禁用且显示 `VIBE OFF`，试振/告警 0 振动；Vibe 文件哈希前后不变（NVS dump+哈希）。 | §5.3 |
| A14 | 声音/隐私：开启声音、音量 35、切换 RELAY/SOFT 试听 ≤120ms；静默时段点试听 → toast `静音中，未播放`；自适应开启后在静默/睡眠/DEMO 下触发告警 → 0 次采样；允许场景下仅告警时采样 ≤150ms、1 次/60s、无音频文件/日志新增（抓包+文件扫描+日志）。 | §5.3/§7.2 |
| A15 | ACK/去重/优先级：同周期 used 80 → 触发 1 次 WARN80（声/触按设置）并生成 pending；used 79 再回 81 → 不重响；AI 短按/点状态章（OFF 模式）→ ACK 消耗输入+toast、环/数字/章像素不变、CRIT95 点脉冲停止；升 95 仍触发 1 次；新 `resets_at` 重新武装；同帧注入 OVER+WARN80 仅 OVER 输出一次（回放日志+录屏）。 | §7 |
| A16 | 静默矩阵：23:00 / 面朝下 / ≤5% 电池 / DEMO / STALE 各注入 WARN80→CRIT95→OVER → 0 声音 0 触感 0 排队；08:00 或恢复后无补播；恢复在线仅 160ms 括线（麦克风/马达日志+录屏）。 | §7.2 |
| A17 | 多窗口 EXTRA：Host 发送 3 个官方窗口（300/10080/1440）→ 环内主标签正确（5H/WK/EXTRA）、底部副条只显示次优、PULSE 3 卡含 `EXTRA · 24H`、EXTRA 进 OVER 时立即抢占主环、LEDGER/LOG 只按当前来源且不合并（快照回放+截图）。 | §6 |
| A18 | 首启/配对异常：清空 NVS+配对 → 语言屏（中文/English/稍后）→ 选中文 → 自动进 PAIR DEVICE 生成 6 位码 120s；TTL 到 0 → `已过期 / EXPIRED` 焦点在重新生成；连续 5 次失败 → `配对码已作废 / CODE VOID`；成功 → `等待首次快照` 空环+`—`（无 0%）→ 首帧 85% 静默进入 WARN80，不补放告警（录屏+日志）。 | §5.4/§8 |
| A19 | 时钟不可信/离线/演示：已配对重启未对时 → `◌ WAITING CLOCK · 等待对时`、空环 `—`、无倒计时、告警静默、LOG 不建新日；TIME_SYNC+快照 → 静默恢复。心跳停 15s → OFFLINE（`~` 55%、无告警）；重连新快照 → 括线一次无补播。DEMO 注入 103% → 无告警、无日志/缓存写入，轻点退出 → 按真实状态静默重算（录屏+心跳抓包+NAND 哈希）。 | §2/§8/§6 |

**3 秒主屏不回退检查（每次改动/合入必跑）**
- [ ] N-01 几何零漂移：环心 `(240,212)`、R146、线宽 16、300°（120°→60°）、主数字 104px 固定槽、状态章高 36、reset 行 24——与基线叠图像素差仅限顶栏 glyph 区域。
- [ ] N-02 顶栏避让：标题右缘 ≤x=210（基线 ≤224）；新 glyph 仅在 `x=286..326, y=46..62`；与 270° 顶刻度（x=239..241）、环外缘（y≥58 弧线）无交叠；状态热区 `x=328..424,y=44..108` 不变。
- [ ] N-03 静默稳态：桌面 USB 正常状态不显示电池/静音 glyph、无新增动画/闪烁/新文字；与 v0.1 基线截图逐像素一致（DEMO、UNPAIRED、PACE、WARN80、CRIT95、OVER、STALE 环内全部不变）。
- [ ] N-04 新增信息不抢焦点：电池/静音 glyph ≤26×16px、无描边发光、非交互；L1 不出现设置入口/新文案（≤5% 标题槽例外）；告警/ACK 不改变环与数字。
- [ ] N-05 三通道/3 秒：任一新叠加层（低电、省电、静音、大字）下 10 人×8 状态盲测仍 ≥9/10 在 3 秒内说对剩余%、档位、主窗口；全色盲/灰度下靠填充比例/文字/纹理可辨。
- [ ] N-06 命中不回退：表盘 R172、状态热区 96×64、标签页 120×64、Hub 行 356×88（大字 356×96）、子页行 356×72（大字 356×88）、返回 80×64、确认 160×64、ACK 章 240×64。

## 12. 双语文案增量表（可合并 `copy-matrix.json` → 新增 `v2` 命名空间）
> 规则沿用：中文优先、克制、无感叹号、无拟人指责、无“OK”；EN 微标签大写 Mono；中文全角标点；`{x}` 为模板变量；空格与 ` · ` 分隔统一。合并键前缀：`copy-matrix.json#v2.*`（下列 `key` 列省略 `v2.` 前缀）。

| key | 中文（zh） | English（en） | 用途 |
| --- | --- | --- | --- |
| `topbar.plug_in` | 插电 · 5% | PLUG IN · 5% | L1 极低电标题槽（≤5%，{pct} 变量） |
| `topbar.mute` | 静音 | MUTE | 静音 glyph 无障碍名/设置说明 |
| `power.usb` | USB 供电 | USB power | SYSTEM 电源行 |
| `power.charging` | 充电中 {pct}% | Charging {pct}% | SYSTEM 电源行 |
| `power.battery` | 电池供电 {pct}% | On battery {pct}% | SYSTEM 电源行 |
| `power.unknown` | 电量 — | Battery — | 电量计不可用/读取失败 |
| `power.saver` | 低电省电 | Low-power saver | SYSTEM 电源行/状态 |
| `power.critical` | 电量 ≤5% · 请插电 | 5% or less · plug in | 省电说明（FOCUS/SYSTEM 帮助） |
| `power.no_runtime` | 仅显示供电状态，不估算续航 | Power state only; no runtime estimates | SYSTEM 电源行说明 |
| `mode.active` / `mode.dim` / `mode.aod` / `mode.sleep_dnd` / `mode.mute` | 使用中 / 节能调暗 / 息屏显示 / 睡眠免打扰 / 静音 | ACTIVE / DIM / AOD / SLEEP + DND / MUTE | 状态说明（顺序一一对应） |
| `mode.mute_manual` / `mode.mute_quiet` | 手动静音 / 免打扰时段 | Manual mute / Quiet hours | MUTE 原因 |
| `aod.unavailable` | 此平台不可用 · 回退休眠 | Unavailable here · falls back to sleep | DISPLAY AOD 禁用说明 |
| `aod.help` | 1 fps · 20% 亮度 · 每 10 分钟偏移 2px | 1 fps · 20% brightness · shifts 2px every 10 min | DISPLAY AOD 说明 |
| `clock.waiting` | 等待对时 | WAITING CLOCK | L1 对时叠加 |
| `clock.chip` | ◌ WAITING CLOCK · 等待对时 | ◌ WAITING CLOCK | 无快照+对时不可信状态章 |
| `clock.reset_line` | 等待主机对时 · 不计倒计时 | Waiting for host time · no countdown | reset 行替换 |
| `clock.help` | 时间未同步时暂缓提醒，同步后自动恢复 | Alerts pause until time sync, then resume | 帮助 |
| `big.help` | 隐藏次要文字，放大主数字与标签 | Hides secondary text; enlarges digits and labels | DISPLAY 大字说明 |
| `hub.header` | COMMAND DECK // 设置 | COMMAND DECK // SETTINGS | Hub 标题 |
| `hub.display` / `hub.sound` / `hub.haptics` / `hub.focus` / `hub.system` / `hub.pair` | 显示 / 声音 / 触感 / 专注 / 系统 / 配对设备 | DISPLAY / SOUND / HAPTICS / FOCUS / SYSTEM / PAIR DEVICE | Hub 行 1–6；行标签按当前语言取中/英列 |
| `nav.back` / `nav.swipe_back` | 返回 / 下滑返回 | Back / Swipe down to go back | 子页返回按钮与头提示 |
| `disp.title` | DISPLAY // 显示 | DISPLAY // 显示 | 子页头 |
| `disp.brightness` | 亮度 | Brightness | 标签 |
| `disp.brightness.help` | 在 Vibe 亮度上限内生效 | Capped by Vibe brightness | 说明 |
| `disp.large_text` | 大字模式 | Large text | 标签 |
| `disp.aod` | 息屏显示 | Always-on display | 标签 |
| `disp.reduce_motion` | 减少动态 | Reduce motion | 标签 |
| `disp.reduce_motion.help` | 关闭切片、自检、点脉冲与转场位移；保留 AOD 防烧屏跳移 | Turns off glitch, self-check, pulses, and transitions; keeps the AOD burn-in shift | 说明 |
| `disp.timeout` | 自动休眠 | Sleep timeout | 标签 |
| `disp.timeout.from_vibe` / `disp.timeout.never` | 跟随 Vibe：{value} / 永不 | From Vibe: {value} / Never | 只读值（timeout=0 用“永不”） |
| `disp.timeout.help` | 在 Vibe 设置中修改 | Change in Vibe settings | 说明 |
| `snd.title` | SOUND // 声音 | SOUND // 声音 | 子页头 |
| `snd.enabled` | 提示音 | Alert sound | 标签 |
| `snd.enabled.help` | 默认关闭；仅告警与配对确认发声 | Off by default; alerts and pair confirmation only | 说明 |
| `snd.volume` | 音量 | Volume | 标签 |
| `snd.tone` | 音色 | Tone | 标签 |
| `snd.tone.relay` / `snd.tone.soft` | RELAY · 继电器轻咔 / SOFT · 柔和单音 | RELAY / SOFT | 音色选项（顺序对应） |
| `snd.tone.help` | 只改音色，不改次数与时长（各事件 ≤1s） | Changes timbre only, not counts or durations (≤1s each) | 说明 |
| `snd.adaptive` | 自适应音量 | Adaptive volume | 标签 |
| `snd.adaptive.help` | 仅提醒触发时采样 150ms 环境噪底，不录音、不上传、不落盘；静音/免打扰/睡眠/演示不采样 | Samples 150ms of ambient noise only when an alert fires; no recording, upload, or storage; skipped while muted, in quiet hours, asleep, or in demo | 说明/隐私 |
| `snd.adaptive.unavailable` | 麦克风不可用 | Mic unavailable | 能力降级 |
| `snd.preview` | 试听 | Preview | 按钮 |
| `snd.preview.help` | 仅当前音色与音量，单次播放 | Current tone and volume, one shot | 说明 |
| `snd.muted_toast` | 静音中，未播放 | Muted, not played | 试听被抑制回执 |
| `snd.privacy_footer` | 不录音、不上传、不保存音频 | No recordings, no uploads, no audio saved | SOUND 页脚 |
| `hap.title` | HAPTICS // 触感 | HAPTICS // 触感 | 子页头 |
| `hap.enabled` | 触感 | Haptics | 标签 |
| `hap.help` | 遵循 Vibe 设置与静音时段；Vibe 关闭时锁定 OFF | Follows Vibe setting and quiet hours; locked OFF when Vibe disables haptics | 说明 |
| `hap.vibe_off` | VIBE OFF · 已在 Vibe 关闭 | VIBE OFF · disabled in Vibe | 禁用值/原因 |
| `hap.intensity` | 脉冲强度 | Pulse intensity | 标签 |
| `hap.light` / `hap.standard` | 轻 / 标准 | LIGHT / STANDARD | 脉冲强度选项 |
| `hap.intensity.help` | 只调马达强度，不改脉冲时长与次数 | Changes motor strength only, not pulse timing or count | 说明 |
| `hap.test` | 试振 | Test pulse | 按钮 |
| `hap.test.help` | 单次 60ms；静音时段、睡眠或 VIBE OFF 时不振 | One 60ms pulse; skipped when muted, asleep, or VIBE OFF | 说明/回执 |
| `focus.title` | FOCUS // 专注 | FOCUS // 专注 | 子页头 |
| `focus.quiet_hours` | 免打扰时段 | Quiet hours | 标签 |
| `focus.quiet_hours.help` | 22:00–08:00 · 不发声、不振动、不补播 | 22:00–08:00 · no sound, no haptics, no replay | 说明 |
| `focus.face_down` | 面朝下免打扰 | Face-down DND | 标签 |
| `focus.face_down.help` | 扣下 0.8 秒熄屏、静音、暂停告警；翻回或触摸/AI 唤醒 | Face down for 0.8s blanks, mutes, and pauses alerts; flip up or touch/AI to wake | 说明 |
| `focus.auto_ack` | 首次轻触确认 | Auto-confirm on first touch | 标签 |
| `focus.auto_ack.help` | 提醒后首次轻触或 AI 键确认当前周期，不改变余量显示 | First tap or AI press acknowledges the current alert cycle without changing the reading | 说明 |
| `focus.mute_now` | 立即静音 | Mute now | 标签 |
| `focus.mute_now.help` | 仅静音声音与触感，屏幕保持可用；重启自动解除 | Mutes sound and haptics; screen stays usable; clears on reboot | 说明 |
| `focus.dedup.title` | 提醒规则 | Alert rules | 只读行 |
| `focus.dedup.value` | 每周期每档 1 次 · 回差 +2pp · 本周期已提醒 {n} 次 | Once per level per cycle · +2pp hysteresis · {n} alert(s) this cycle | 只读值 |
| `focus.dedup.help` | 同帧只取最高档；静默期不排队、不补播 | Highest level wins per frame; no queueing or replay while muted | 说明 |
| `focus.sleep_now` | 立即睡眠 | Sleep now | 按钮 |
| `focus.sleep_now.help` | 立即可被触摸或 AI 键唤醒 | Wake with touch or the AI key | 说明 |
| `sys.title` | SYSTEM // 系统 | SYSTEM // 系统 | 子页头 |
| `sys.lang` | 语言 | Language | 标签 |
| `sys.lang.help` | 仅切换静态文案；动态主机名限 ASCII 白名单 | Switches static copy only; dynamic host names stay ASCII-whitelisted | 说明 |
| `sys.power` | 电源 | Power | 标签 |
| `sys.log` | Runway Log 与存储 | Runway Log & storage | 标签 |
| `sys.log.value` | {covered}/30 天 · {kb} KB | {covered}/30 days · {kb} KB | 只读值 |
| `sys.log.help` | 仅每日聚合与事件计数，不存明细、提示词或录音 | Daily totals and event counts only; no detail, prompts, or audio | 说明 |
| `sys.log_clear` | 清除日志 | Clear log | 动作行 |
| `sys.log_clear.help` | 清除后不可恢复，不影响余量与设置 | Cannot be undone; readings and settings are unaffected | 说明 |
| `sys.log_cleared` | 日志已清除 | Log cleared | 完成 toast |
| `sys.log_corrupt_rebuilt` | 日志损坏，已重建 | Log was corrupted and has been rebuilt | 损坏提示 |
| `sys.log_paused` | 日志暂停 · 存储不可用 | Logging paused · storage unavailable | 不可写提示 |
| `sys.log_slot_bad` | 部分记录损坏，已忽略 | Some entries were damaged and ignored | 单槽坏 |
| `sys.log_empty` | 暂无记录 | No entries yet | 空态 |
| `sys.log_rebuilt_at` | 重建于 {date} | Rebuilt {date} | LOG 页脚注 |
| `sys.repair` | 重新配对 | Re-pair | 动作行 |
| `sys.repair.confirm` | 重新配对会替换当前主机 · 按住 2 秒 | Re-pairing replaces the current host · hold 2s | 确认页 |
| `sys.unpair` | 解除配对 | Unpair | 动作行 |
| `sys.unpair.help` | 返回未配对并生成新配对码；凭证始终不在设备上 | Returns to unpaired with a new code; credentials were never on the device | 说明 |
| `sys.unpair.confirm` | 解除配对 · 按住 2 秒 | Unpair · hold 2s | 确认页 |
| `sys.unpair.done` | 已解除配对 | Unpaired | toast |
| `sys.factory_reset` | 恢复出厂 | Factory reset | 动作行 |
| `sys.factory_reset.help` | 清除本机设置、配对与日志；不改 Vibe 全局偏好 | Clears app settings, pairing, and log; leaves Vibe preferences unchanged | 说明 |
| `sys.factory_reset.confirm` | 恢复出厂 · 按住 2 秒 · 保留 Vibe 全局偏好 | Factory reset · hold 2s · keeps Vibe preferences | 确认页 |
| `sys.factory_reset.done` | 已恢复出厂 | Factory reset complete | toast |
| `sys.about` | 关于与隐私 | About & privacy | 动作行 |
| `sys.about.version` | 版本 0.2.0 | Version 0.2.0 | About |
| `sys.about.storage` | 本机设置与日志仅存设备，不上传云端 | Settings and log stay on this device; nothing syncs to a cloud | About/隐私 |
| `sys.about.log` | Runway Log 仅保存 30 天每日聚合与事件计数，不保存提示词、项目名、Token 明细或录音。 | Runway Log keeps 30 days of daily totals and event counts only. No prompts, project names, token detail, or audio. | About/隐私 |
| `sys.about.mic` | 仅在开启自适应音量且提醒触发时采样环境噪底，不录音、不上传。 | With adaptive volume on, ambient noise is sampled only when an alert fires. Nothing is recorded or uploaded. | About/隐私 |
| `sys.about.cloud` | 无云端同步，无设备端账号。 | No cloud sync and no account on the device. | About/隐私 |
| `confirm.hold_2s` / `confirm.holding` / `confirm.cancelled` | 按住 2 秒 / 保持按住 / 已取消 | Hold for 2s / Keep holding / Cancelled | 确认控件、进度中、取消 toast |
| `log.title` | RUNWAY LOG | RUNWAY LOG | 页标题 |
| `log.range` | 近 7 天 | 7 DAYS | 范围 |
| `log.axis` | 峰值已用 % | PEAK USED % | 纵轴 |
| `log.resets` / `log.worst` / `log.coverage` | 重置次数 / 最差峰值 / 覆盖天数 | RESETS / WORST / COVERAGE | 汇总三格（顺序对应） |
| `log.coverage.value` | {covered}/30 天 | {covered}/30 days | 值 |
| `log.events` | 提醒 {n} · 已确认 {m} | {n} alerts · {m} acknowledged | 事件计数 |
| `log.over_cap` | +{over}% | +{over}% | 超 100% 帽标 |
| `log.empty` | 尚无记录 · 配对后开始 | No history yet · starts after pairing | 空态 |
| `log.caption` | 仅每日汇总 · 不存提示词、项目名或明细 | Daily totals only · no prompts, project names, or raw detail | 页脚隐私 |
| `log.nodata` | — | — | 无数据日 |
| `src.extra` | EXTRA · {window} | EXTRA · {window} | 第三窗口标签（如 `EXTRA · 24H`） |
| `src.count` | 来源 {i}/{n} | SOURCE {i}/{n} | v1.1 L2 多来源 |
| `src.not_merged` | 不同来源分别显示，不合并 | Sources are shown separately; never merged | v1.1 说明 |
| `ack.toast` | 已确认当前提醒 | Alert acknowledged | ACK toast |
| `pair.title` | PAIR DEVICE // 配对设备 | PAIR DEVICE // 配对设备 | 配对页头 |
| `pair.step_1` | 在主机打开 Token Dial Bridge | Open Token Dial Bridge on the host | 提示 |
| `pair.step_2` | 输入下方 6 位配对码 · 120 秒内有效 | Enter the 6-digit code below · valid for 120s | 提示 |
| `pair.waiting_host` | 等待主机连接 | Waiting for host | 帮助行 |
| `pair.failed` | 配对失败，请检查配对码后重试。 | Pairing failed. Check the code and try again. | 失败行 |
| `pair.void` | 配对码已作废 | Code void | 失败 5 次 |
| `pair.void.help` | 连续 5 次失败 · 请重新生成 | 5 failed attempts · regenerate a code | 说明 |
| `pair.expired` | 已过期 | EXPIRED | 码卡区 |
| `pair.regenerated` | 已生成新配对码 | New code generated | toast |
| `pair.waiting_snapshot` | 已配对 · 等待首次快照 | Paired · waiting for first snapshot | 首帧前 L1 |
| `first.lang.title` / `first.lang.help` | 选择语言 / 之后可在 SYSTEM 中修改 | Choose language / Change later in SYSTEM | 首启标题与说明 |
| `first.lang.zh` / `first.lang.en` / `first.later` | 中文 / English / 稍后 | 中文 / English / Later | 首启按钮 |
| `wake_clock.no_time` | --:-- | --:-- | 绝对时间占位（不显示假时间） |

**合并说明**：以上为 `docs/copy-matrix.json` 新增顶层 `v2` 的建议全量（约 150 键；单行内用 `/` 并列的键需拆成独立条目，值按列顺序一一对应）。主代理合并时保留现有 `meta/templates/states/screens/settings/pairing/about/errors/forbidden_phrases` 不变，只在 `v2` 下按前缀分组（`topbar/power/mode/aod/clock/big/hub/nav/disp/snd/hap/focus/sys/confirm/log/src/ack/pair/first/wake_clock`）；`pair.step_*`、`pair.failed` 若与现有 `pairing.*`、`errors.invalid_code` 重复可复用旧键；并把 `forbidden_phrases` 增补 `"还能用 X 分钟"`、`"续航 X 小时"`、`"额度快没了！"`、`"You're almost out!!"`；`errors` 的 `clock_unsynced` 与本文 `clock.*` 不冲突（前者为旧主机提示，后者为设备端状态）。

## 13. Wave 0 待验证与降级（不得写成既成事实）
| 假设 | 验证项 | 失败降级 |
| --- | --- | --- |
| BQ27220 电量/充电/USB 在位可读 | 轮询 30s、I²C 0x55 返回码、插拔/充放电读数跳变、连续 2 次去抖 | `battery_unknown`：隐藏 glyph、按 USB、关闭省电；SYSTEM 显示 `电量 —` |
| AOD 所有权与功耗 | Hub 锁屏/充电锁屏交接、20% 亮度、≤1fps、每 10min 2px 移、目标 ≤15mA【不承诺】 | 能力探测失败：行禁用 `不可用 / UNAVAILABLE`，到时直接 SLEEP；不抢 Hub display |
| 麦克风/环境噪底采样 | 150ms 采样权限、RMS 换算 dBFS、静音时段零调用、无文件/网络写出 | `snd.adaptive` 行禁用 `不可用`，其余声音设置照常；告警不阻塞 |
| 静默时段时钟与 WAITING CLOCK | TIME_SYNC 前 fail-safe 静默、重启后无锚点不倒数、信任后静默恢复 | 时间不可信期间一律静默并显示 WAITING CLOCK，不推算免打扰时段 |
| Vibe 偏好读取 | `brightness/lang/timeout/haptics` 只读 NVS、非法值回退、全程 0 写回哈希 | 读取失败用回退（亮度 60/语言中文/timeout 0=不自动休眠/haptics 跟随平台默认关）；示例见技术规范 |
| 日志持久化 | LittleFS `/nand/token_dial/runway_log.bin` 原子写/CRC、30 槽环、1 次/小时上限、掉电恢复 | 任一失败 → 日志暂停显示文字，不阻塞 L1/告警 |
| 触感/声音物理值 | 轻档 ×0.65 体感、各强度/时长计时关断 ≤20ms 误差、峰值 ≤−18 dBFS（Wave 0 声学标定） | 调低增益/改用柔和音；触感只保留标准档并删除轻档选项可选（仍 ≥64 命中） |
| 多窗口/EXTRA 主机字段 | Host 快照 `windows[]` 1–3 项与 `source_id`、EXTRA 映射与滞回 | 仅接收 5H/WK 两窗口，第三窗口丢弃并提示协议不支持（不显示假 EXTRA） |
| 大字模式几何与字体 | 112/40、34、44 章高、26 reset、22 窗口在真机字体度量下不碰环不裁切 | 优先降到 108/38、32、42、25，保持 CJK ≥22 与隐藏次要项；触发 3 秒复测 |
| 触摸手势/滚动/长按 2s | 2 触点容量、轴锁 12px、滚动优先、2s 进度确认松手取消 | 降低滚动手势阈值/仅按钮返回；确认保持 2s 不放宽 |
