# Token Dial · 技术落地方案（Wave 0）

> **v0.2 增量入口**：硬件能力/功耗/传感器边界见 `docs/hardware-fusion.md`；数据协议、多窗口、本地日志 schema 以 `docs/bridge-protocol-v2.md` + `mock/schema.json`（`schema_version: 2`）为准；功能/设置与大字模式见 `docs/feature-settings-v2.md`；跨文档冲突以 `docs/DECISIONS.md`（尤其 D8–D12）为最终裁定。数据源除 Claude Code statusline 与 Codex rollout 外，新增第三个预置来源 **OpenCode**：`provider=opencode`，官方额度取 OpenCode Go usage（`/api/experimental/usage/limits` 或 Go usage endpoint，含 5H/WK/30D 三窗口），`opencode stats --json` 仅作本地估算（见 D12）；OpenCode 凭证只留 Host Bridge。

> 基线：`docs/DESIGN_BRIEF.md`、`design/tokens.json`、`mock/schema.json`。日期：2026-12-21。
> 本轮范围：技术方案 + Mock 数据 + 品牌资产，**不含固件代码、不刷任何设备**。
> 事实分级：**【已证实】** 指官方 Vibe/utils/ESP-Iris/GSP/Raylib Lite 文档或本仓库实测记录；
> **【需真机实测】** 指架构/设计已定但必须在目标硬件上量测或确认；**【未覆盖】** 指官方当前未提供或本轮不承诺。

## 1. 背景与目标

Token Dial（配额罗盘）是 480×480 方形 AMOLED 桌面仪表：一眼读出 Claude Code / Codex 的**剩余配额**、**重置时间**与**节奏（是否该收油）**。主机端 Host Bridge 读取本地 Agent 数据并持有全部凭证；设备只接收归一化、只读、字段白名单内的快照，不接触云 token、cookie、提示词、项目名或邮箱。稳态以静态画面为主，USB 桌面供电为主要形态，65 mAh 电池只作短时兜底。

目标：① 官方数据优先、估算数据不冒充官方；② “剩余/重置/节奏”三通道同时可读（颜色 + 形状/纹理 + 文字）；③ 设备端绝不显示伪造的 0% 或假精度；④ 形成可验证的 Wave 0 Spike 与发布包路径，不触碰现有 `homing/`、`desk_clock/` 设备。

## 2. 已核实基线（实现约束）

| 领域 | 已核实事实 | 分级 |
| --- | --- | --- |
| 硬件 V1.2 | ESP32-S31 双核 320 MHz、16 MB PSRAM、16 MB NOR + 128 MB NAND(`/nand` LittleFS)；480×480 QSPI AMOLED(CO5300) + CST9220 触摸；Wi-Fi 6 + BT 5.4 + 802.15.4；ES8311 + NS4150B 3 W；BMI270(0x69)；马达 GPIO8；AI 键 GPIO7 低有效；POWER/BOOT 物理键；3.7 V 65 mAh、TP4057、BQ27220(0x55)、SAM8108；USB-C 5 V。 | 【已证实】官方 V1.2 手册 / `docs/mosaico-tech` |
| 软件产品基线 | Vibe 0.2：product contract `esp-mosaico/v2`、Recovery ABI 2、layout 5（`mosaico-retained-test-2m-v2`）；`sysmeta` 分区 49,152 起 81,920 B；正常应用在 `main_app`/`ota_0`(0x210000)，Vibe 在 `vibe_mode`(0x20000)；`minimum_recovery_version=0.3.0`（当前 `product_contract.json`）。 | 【已证实】utils `6dd9695` / main |
| 显示实测 | 480×480 RGB565 = **460,800 B/帧**；QSPI 4 线 40 MHz 实测整帧约 24.3 ms（≈19.1 MB/s）；80 MHz 实测 11.25–12.22 ms 但为 CO5300 规格上限 50 MHz 的 160%；**TE_SYNC 下每次 present 推整帧**，无部分刷新；关 TE 走 gram_dma 可脏区直推但可能撕裂；面板 60 Hz 需 27.6 MB/s。 | 【已证实】本仓库笔记/实测；50 MHz 为面板规格 |
| GSP 1.6.0 | GSP 场景 + 控件 + **Canvas**（`esp_gsp_canvas_push/push_dirty`、draw callback、dirty 矩形）；字体 `font` + `font_charset`/`font_charset_file`（静态文本自动收字，运行时绑定文本只含声明字符）；运行时 TTF/OTF 需 `gsp_enable_freetype()`、整文件读入 RAM（优先 PSRAM）、有 `max_bytes` 上限；静态 GFB ≤32,768 字形；`esp_display_present ^1.1.1` 管 presenter/damage。 | 【已证实】GSP 1.6.0 `gsp160.zip` 文档 |
| Raylib Lite | 480×480 RGB565 软件渲染；Board 适配器 QSPI **40 MHz**、3 个 PSRAM 帧、34 行条带、DMA2D、异步 present；默认字体 **224 字形**（无中文）；PCM 后端固定 **24 kHz、单声道、S16**；打包器 ≥1 s 音效走 IMA-ADPCM(≈12 KB/s)、<1 s 默认 PCM16(48 KB/s，SNR≥20 dB 才 ADPCM)；Action Mapper 容量 **2 触点**（实现容量，不是设备上限）；马达接口只收 0–100 强度，脉冲由软件定时器关断。Host runner 目前不链接 Scene/UI/save/audio 模块。 | 【已证实】Raylib Lite pinned `040b84e` 文档/头文件/代码 |
| ESP-Iris 0.2 | wire version 2；USB HS 暴露 CDC0 控制台(control) + CDC1 数据(data)；TCP 默认 **19772 控制 / 19773 数据**；控制帧 ≤5476 B、二进制 envelope payload ≤4000 B；mDNS `_esp-iris._tcp.local.`；TCP 配对为 64 位小写十六进制 token 的挑战-HMAC（`PAIRING_REQUEST` 仅 USB 已认证 data link），**TCP 仅认证不加密**；TIME_SYNC 用 4 时间戳 + 设备单调时钟，设备墙钟不是排序权威。 | 【已证实】ESP-Iris `protocol/spec.md` |
| Vibe 偏好 | `sysmeta` 分区 `vibe_prefs`：`brightness` u32 20–100（回退 80，面板百分比非 RGB 增益）、`lang` u32 1=English/2=简体中文、`timeout` u32 秒 0–600（0=不自动休眠，回退 0）、`rotate`/`haptics` u32 布尔（默认关/开）；`shared/wifi_ssid`、`shared/wifi_password`；应用须 `NVS_READONLY` 读取、校验类型/范围、不得擦除/格式化 `sysmeta`、不得写回 Vibe 命名空间。 | 【已证实】官方 `vibe-settings.md`；私有多源实现升级时需核对 |
| Ideas/发布 | `.irisfw` schema `esp-iris-system-update/0.2`，chip_id=32、flash_size 为 4096 倍数且 ≤32 MiB；普通 Idea 固件 2–8 组件（仅一个 partition_table@0x8000/4096 B 且 digest=layout hash、恰一个 application@0x210000、其余 data，flags=0）；`project package/validate` 离线，`upload` 只创建/替换未提交草稿；图标固定 64×64、8-bit RGBA PNG(color type 6, interlace 0, 非 APNG)、1–65,536 B；中英双语必须齐全，每语言 display+字体+图标 ≤1 MiB（双语 ≤2 MiB）、display.json ≤32 KiB；ZIP 原始/解压均 ≤100 MiB。 | 【已证实】utils Ideas README / schema / publishing |

## 3. 系统架构

```text
┌──────────────────────── Host Bridge（PC，持全部凭证）────────────────────────┐
│  数据源（只读、本地）                         归一化管线                        │
│  A. Claude Code statusline                   ┌─ schema 白名单校验               │
│     rate_limits.five_hour / seven_day   ──▶ │  去重（snapshot_id/内容哈希/     │
│     （字段可缺失/过期）                       │      (window,resets_at) 序列）   │
│  B. Codex rollout token_count.rate_limits ─▶ │  来源优先级 official > estimate  │
│     primary/secondary, window_minutes,       │  过期策略：>30min 标 stale；     │
│     used_percent(可>100), resets_at          │  resets_at 过即丢弃（硬过期）    │
│  C. 可选本地 JSONL 估算（仅 ledger/burn）  ─▶ │  ETA 拟合 + 告警事件预算         │
│  D. Host 注入 Demo 样本（隔离缓存）        ─▶ └──────────────┬──────────────────┘
│  凭证/账号/路径留在本机，绝不进入快照                          │ 只读 snapshot JSON
└──────────────────────────────────────────────────────────────┼──────────────────┘
                                                               ▼
             ┌────────────────── 传输层（二选一，不并行切流）──────────────────┐
             │ 主：USB ESP-Iris RPC（CDC0 控制 / CDC1 数据，HS USB 默认给 Iris） │
             │ 备：Wi-Fi TCP 19772 控制 + 19773 数据（应用自建 Wi-Fi；挑战 HMAC）│
             │ 心跳 5 s；连续 3 次丢失判 OFFLINE；无 TLS/仅本机可信 LAN         │
             └──────────────────────────────┬───────────────────────────────────┘
                                            ▼
             ┌──────────────── 设备端（只选一个 presenter，构建期定）───────────┐
             │ 推荐：GSP 场景（静态底图/文字/刻度/芯片）                        │
             │       + Canvas 拨环（300° 开环、进度弧、信号帽、斜线纹理）        │
             │ 回退：Raylib Lite 项目（RGB565，预烘中文字模，整帧/低频重绘）     │
             │ 输入/反馈：CST9220 触摸(≤2 触点)、AI 键、IMU 翻面、马达、蜂鸣   │
             │ 只读镜像 Vibe 偏好；应用私有 NVS + /nand/token_dial 缓存          │
             └──────────────────────────────────────────────────────────────────┘
```

**不混用 presenter**【已证实·架构约束】：GSP 与 Raylib Lite 各自拥有 Board/显示提交路径；同一应用只编译/启用一种 presenter。Wave 0 默认 GSP Scene+Canvas；当 Canvas/TTF 或发布链失败时切到独立 Raylib Lite 变体，不同时链接两套显示栈。Host Bridge 与设备的职责边界：Bridge 只发归一化只读快照/心跳；设备不回写配额、不执行 Agent 操作、不远程审批、不提供 shell。

| 组件 | 负责 | 不负责 / 禁止 |
| --- | --- | --- |
| 数据源适配（Claude statusline / Codex rollout / 可选 JSONL） | 只读解析 `rate_limits` / `token_count`、记录 `observed_at` 与来源 | 不在设备运行、不把原始 JSONL/提示词/路径传出 Host。 |
| Host Bridge 归一化管线 | 校验、去重、来源分层、历史样本拟合、ETA/告警预算、只读快照与心跳 | 不把估算值写成 official；不向设备发凭证或原始日志；不自动重试写操作。 |
| ESP-Iris 传输 | USB CDC0/CDC1 RPC 主通道；TCP 19772/19773 备通道；身份校验/配对/所有权 | 不修改业务数据；TCP 只认证不加密；一个设备只保留一个活动控制会话。 |
| 设备应用（GSP+Canvas 或 Raylib） | 状态机复算、渲染、输入/反馈、只读 Vibe 偏好、应用私有存储 | 不写 Vibe/sysmeta、不存凭证、不混用 presenter、不做远程审批/shell。 |
| 构建/发布链 | 生成 `.irisfw` 与 Ideas ZIP、离线校验、草稿上传 | 不跳过离线校验；不把草稿上传当作发布；不对现役 homing/Desk 设备直接 recover。

## 4. 数据模型（`schema_version: 1`）

完整 JSON Schema 见 `mock/schema.json`；示例见 `mock/snapshot_*.json`。所有时间为 **ISO 8601 UTC**（`YYYY-MM-DDTHH:MM:SSZ`），本地时间仅由 `utc_offset_minutes` 推导。

| 字段 | 类型/约束 | 说明 |
| --- | --- | --- |
| `schema_version` | const `1` | 破坏性变更递增；设备拒收未知大版本。 |
| `snapshot_id` / `state` / `provider` / `agent` | string / enum / enum / string | 幂等键；状态 `normal,pace,warn80,crit95,over,stale,offline,unpaired,demo`；`claude_code` 或 `codex`；展示名仅 `Claude Code`/`Codex`。 |
| `observed_at` / `evaluated_at` | UTC datetime；后者仅 Mock/状态夹具 | Host 观测时刻；Mock 用 `evaluated_at` 固定评估 stale/offline 的“now”。 |
| `utc_offset_minutes` | int −720..840 | 显示 `→ 22:40` 用；不携带时区名/地区。 |
| `source` / `raw_source` | enum / enum | 顶层 `official`/`estimated`/`demo`；`raw_source` 仅内部诊断，不显示路径或日志行。 |
| `primary_window_id` / `overage_pct` | enum / number ≥0 | 设备选中的主窗口；超额时 `overage_pct = max(0, used_pct − 100)`。 |
| `windows[]` | `id,label,minutes,used_pct,resets_at,source` | `five_hour`=300 min、`seven_day`=10080 min；`used_pct` 0–200（可 >100；缺失绝不填 0）；`resets_at` UTC；每窗口来源分层。 |
| `pace` | `status,burn_pp_per_h,eta_minutes,reliable,gap_pp,sample_count,sample_span_min` | 由 Host 用 **official** 样本计算；`eta_minutes` 可为 `null`；`reliable=false` 时 UI 显示 `—`。 |
| `ledger` | `tokens,cost_usd_est,estimated,period` | 仅聚合值，L2 显示；`estimated` 恒为 `true`，必须带 `EST. 非账单 / estimate, not a bill`。 |
| `link` | `transport,heartbeat_interval_s=5,last_heartbeat_at,missed_heartbeats,online` | 心跳健康；`missed_heartbeats` 封顶 3。 |
| `stale` / `demo` / `isolated_cache_key` / `alerts` | 可选 | 过期原因与年龄；Demo 隔离缓存键；静音原因。 |
| `derived` | 仅 Mock 夹具的展示字符串 | 与 `DESIGN_BRIEF.md` 对齐（left %、ETA 文案、chip、reset 行、周条）。**非规范数据**，固件运行时自行计算。 |

**来源分层**：`official` 快照独占 L1 的剩余百分比、主环、ETA 与告警资格；`estimated`（本地 JSONL）只能进入 L2 `LEDGER`/burn 参考并显著标 `EST.`，**永不算成剩余百分比、不参与主窗口选择、不触发告警**。同一窗口同时有 official 与 estimated 时 official 覆盖展示；官方缺失时显示缺失/过期，不回落成估算百分比。L2 `SOURCE OFFICIAL · OBS hh:mm:ss` 标明来源与观测时刻。

最小快照形态（字段含义见 schema；Mock 另带 `derived` 夹具）：

```json
{
  "schema_version": 1,
  "snapshot_id": "claude-normal-01",
  "state": "normal",
  "provider": "claude_code",
  "agent": "Claude Code",
  "observed_at": "2026-12-21T12:25:52Z",
  "utc_offset_minutes": 480,
  "source": "official",
  "primary_window_id": "five_hour",
  "windows": [
    {"id": "five_hour", "label": "5H", "minutes": 300, "used_pct": 36,
     "resets_at": "2026-12-21T14:40:00Z", "source": "official"},
    {"id": "seven_day", "label": "WK", "minutes": 10080, "used_pct": 59,
     "resets_at": "2026-12-24T16:25:52Z", "source": "official"}
  ],
  "pace": {"status": "cruise", "burn_pp_per_h": 167.0, "eta_minutes": 23,
           "reliable": true, "gap_pp": -19.29, "sample_count": 4, "sample_span_min": 12},
  "ledger": {"tokens": 612000, "cost_usd_est": 1.86, "estimated": true, "period": "five_hour"}
}
```

Mock 夹具（`mock/snapshot_*.json`，全部通过 `mock/schema.json` 校验）：

| 文件 | state / provider | 关键值（与设计稿对齐） |
| --- | --- | --- |
| `snapshot_claude_normal.json` | normal / claude_code | 5H used 36 → left 64；ETA 23m；`RESET 02:14:08 → 22:40`；WK left 41 · 3d04h；ledger 612,000 / $1.86。 |
| `snapshot_codex_pace.json` | pace / codex | 5H used 48 → left 52；G=+12.0pp；burn 78.0pp/h；ETA 40m；`EASE OFF · 收油`；WK left 67 · 4d06h。 |
| `snapshot_warn80.json` | warn80 / claude_code | 5H used 80 → left 20；G=+24.71pp；burn 60pp/h；ETA 20m；`EASE OFF · 收油` + 80% 斜线环；reset 22:40。 |
| `snapshot_crit95.json` | crit95 / claude_code | 5H used 95 → left 5；reset 18m（本地 20:43）；ETA 10m；`WRAP UP · 收尾`。 |
| `snapshot_over.json` | over / claude_code | 5H used 104 → left 0、+4% overage；ETA —；`HOLD · 停火`；reset 22:40。 |
| `snapshot_stale.json` | stale / claude_code | 观测本地 14:02:11，评估 14:37:11（age 2100s > 1800s）；保留 `~64`、ETA —；`STALE · 快照过期 14:02`。 |
| `snapshot_offline.json`（补充夹具） | offline / claude_code | 心跳 14:05 后连续 3 次丢失（评估 14:20）；`OFFLINE · 桥接离线 14:05`；无告警。 |
| `snapshot_demo.json` | demo / claude_code | 与 normal 同值但 `source=demo`、隔离缓存键、永不升级/告警；chip `DEMO · 64% · sample data · 轻点退出`。 |

时间锚定说明：normal/warn80/crit95/over 共用 `observed_at=2026-12-21T12:25:52Z`（UTC+8 本地 20:25:52），使 `02:14:08 → 22:40` 严格成立；stale/offline 独立使用本地 14:02/14:05 夹具时钟以对齐设计稿过期文案。codex pace 使用 `13:10:00Z` 独立夹具时钟。

## 5. 算法与状态机

### 5.1 剩余、重置与硬过期
- 剩余 `R = max(0, 100 − U)`；`U` 可 >100，但 `R` 不为负。`U≥100` 时主环不画正剩余，而是满环 + 斜线/全纹理 + 中央 `0%`；`U>100` 时 ETA 行位置显示 `+overage%`（若 overage 已知）。
- 倒计时 `C = max(0, resets_at − now)`（分钟）。`C` 文案：<1 h 为 `Xm`，≥1 h 为 `XhYYm`，≥1 d 为 `XdHHh`；L1 reset 行用 `HH:MM:SS → 本地 HH:MM` 计时器。
- **硬过期**：`resets_at <= now` 立即丢弃该窗口快照，不保留旧值显示；界面显示“窗口已重置 · 等新读数”（stale 仅用于“尚未到 reset 但快照旧/离线”）。

### 5.2 节奏差 G（收油/回差）
- `G = U − 100 × (1 − C/L)`（`C` 剩余分钟、`L` 窗口总分钟；G>0 表示用得比线性预算快）。
- **滞回**：进入 `EASE OFF · 收油` 当 `G > +5 pp`；退出仅在 `G ≤ +2 pp` 且无 80/95/over 阈值命中时回 `CRUISE · 巡航`。80%（`U≥80`）、95%（`U≥95`）、over（`U≥100`）按各自阈值直接升级。
- 阈值优先级：`over > crit95 > warn80 > pace(G 滞回) > normal`。`EASE OFF` 与 `WRAP UP` 是两个文案层：`U≥95` 时 chip 用 `▲▲ WRAP UP · 收尾`，不再显示 `EASE OFF`。

### 5.3 烧速、ETA 与样本门槛
- Host 只取 **official** 快照点（`observed_at, used_pct`）做滑动最小二乘/端点斜率，`burn_pp_per_h = max(0, slope × 60)`；样本不足或 burn=0 时 `reliable=false, eta_minutes=null`。
- **样本门槛**：5H 窗口至少 **3 点且时间跨度 ≥10 分钟**；WK 窗口至少 **3 点且跨度 ≥2 小时**。
- `eta_minutes = R / burn_pp_per_h × 60`。仅当样本门槛满足 **且** `ETA < C − 5 min` 时 `reliable=true`；否则显示 `—`。
- 显示取整（已裁定，见 `docs/DECISIONS.md` D3）：`<60m` 取整到 **1 分钟**（`≈23m` 合法；至少 1m）；`≥60m` 取整到 **5 分钟**（`≈Xh05m` / `≈Xh`）。公式原始值不取整。Mock 的 `OUT ≈ 23m` 与固件显示规则一致。
- 当窗口触顶/已 over 时 ETA 无意义：`reliable=false`，行位显示 `+x%` overage 或 `—`。

### 5.4 主窗口选择（60 s 滞回）
1. 触顶/超额窗口（`U≥100`）优先；2. 否则可靠 `ETA` 最早耗尽者；3. 否则剩余最低者；4. 仍相同则保持当前或按 `5H > WK` 稳定排序。当前主窗口至少保持 **60 s**，除非出现新的触顶窗口或当前窗口硬过期；跨 Agent（Claude Code/Codex）不自动切换，由用户左右滑/AI 双击手动切换（当前 provider 可在 Host 侧配置默认）。

### 5.5 过期、离线、去重与告警预算
- **心跳 5 s**；连续 3 次心跳丢失（≈15 s，加一个 heartbeat 窗口的调度余量）判 `OFFLINE`；快照 `observed_at` 超过 **30 min** 判 `STALE`；硬过期优先于 stale/offline 保留旧值。离线/stale 时数字 55% 透明度并加 `~`，虚线灰环，保留最后值但**不显示实时 ETA、不触发告警**；`unpaired` 不显示数值与刻度。
- **去重**：Host 以 `snapshot_id` + 内容哈希幂等；设备按 `(provider, window_id, resets_at)` 分组，丢弃 `observed_at` 倒退或重复项；同一 reset 周期内的重复状态不重复提醒。Host 数据源轮询/尾随文件时相同值不重发（仅心跳保活）。
- **告警预算**：仅在状态向上跃迁边沿触发一次；L1 默认静音（声音开关 opt-in）。每次跃迁最多 1 组马达 + 可选 1 组提示音；同级提醒最小间隔 60 s；每 15 min ≤6 次马达、每小时 ≤12 次；`quiet hours 22:00–08:00`、`haptics=0`、翻面、`stale/offline/unpaired/demo` 全部静音。80% 1×60 ms、95% 2×60 ms、over 260 ms（以 `tokens.json` 为准；DESIGN_BRIEF 动作表 280 ms 为冲突，待确认）、节奏/80% 可选单次轻提示音。

### 5.6 边界情况

| 场景 | 规则 |
| --- | --- |
| `used_pct > 100` | 保留原始 U（≤200，超出由 Host 截断并标记），`R=0`，状态 `over`，`overage=U−100`；环满 + 全斜线 + `✕ HOLD · 停火`；不显示负剩余。 |
| 缺字段/类型错 | 单窗口缺 `used_pct`/`resets_at` 时该窗口标不可用（显示 `—`，不显示 0%）；主窗口回退到另一官方窗口；两窗口都缺 → 不显示数值态（`STALE/等新读数`），schema 校验失败整包拒收。 |
| `resets_at` 已过 | 丢弃该窗口，显示“窗口已重置 · 等新读数”；不得用旧值继续倒计时；新快照到达即恢复。 |
| 429 / `Retry-After` | Host 访问远端/本地 HTTP 辅助源遇 429 时遵守 `Retry-After`（秒或 HTTP-date），无该头用指数退避（起始 ≥60 s、封顶 15 min）；不把 429 内容/URL 下发；超过 30 min 无新快照自然进入 `STALE`，不刷告警。 |
| 主机睡眠/唤醒 | 唤醒后 Host 检查 `wall_delta` 与 `monotonic_delta` 差值；若有睡眠间隙：丢弃旧 ETA 样本、重读官方源、重发完整快照或让设备超时掉线；不补造中间点。设备侧心跳丢失 3 次即 `OFFLINE`，恢复后 cyan brackets 一次性提示。 |
| 时区/DST | Host 在快照里只发 `utc_offset_minutes` 与 UTC 时间；设备用固定偏移格式化为 `HH:MM`（不做时区数据库）；Host 在时区/DST 变化后随下一快照更新偏移。 |
| NTP/墙钟未同步 | 绝对本地时间显示 `--:--`，只显示单调时钟推导的倒计时；设备墙钟只用于展示，不参与排序、过期或告警判定；Lua 旧运行时的 Unix 秒为 float32（ulp≈128 s），新应用用 C/`esp_timer_get_time()`；若走 Lua 必须用 `system.millis()` 锚定。 |
| 单调时钟倒数校准 | 快照到达时记录 `anchor_mono_ms` 与 `remaining_ms = resets_at − observed_at`；倒计时 = `remaining_ms − (now_mono − anchor_mono_ms)`；每次新快照/ESP-Iris `TIME_SYNC`（4 时间戳含不确定度）重新锚定，不让墙钟跳变改变倒数。设备重启后无锚点则等待新快照。 |

## 6. 设备侧渲染

**主方案：GSP 场景 + Canvas 拨环（推荐）**【已证实组件能力；性能需实测】。GSP 场景承载静态骨架（黑底、刻度、文字、状态 chip、底栏周条）；Canvas 承担 300° 开环进度弧、信号帽（8 px）、斜线纹理与一次性 glitch/自检动画。静态文本用 GSPC 编译为 GFB；绑定动态文本必须在 `font_charset`/`font_charset_file` 声明所需字符（含中文与 `≈ — · ~ %` 等），超出声明会缺字。运行时 TTF 可经 `gsp_enable_freetype()` + `esp_gsp_font_file` 加载，但整文件驻留 RAM（优先 PSRAM）、需 `max_bytes`、启动/内存成本高，仅作为已验证回退，不首开。动态标题（如 Agent/窗口名）只允许 ASCII 白名单，除非中文 TTF 路径在 Wave 0 闭环通过。中文字体使用 Noto Sans SC（OFL），按用字子集裁剪并保留 OFL 文本；数字/英文用 Rajdhani Bold/SemiBold 与 JetBrains Mono Medium。

**回退方案：Raylib Lite**【已证实能力与限制】。480×480 RGB565 软件渲染；默认字体仅 224 字形，**不支持中文** → 必须预烘中文字模/位图图集（或按需打包 INDEX8/RGB565 字形图）并与 Rajdhani/JetBrains 字模一起进资产分区。Board 适配器 QSPI 40 MHz、3 PSRAM 帧、34 行条带异步 present；off-screen 合成后按变更整帧提交。Host 不链接 Scene/UI/save/audio，**界面/存档/音频/触觉/功耗全部必须真机验证**。

**帧率与脏区目标**【需真机实测】：
- 上限 **30 fps**，仅用于转场/状态自检/一次性 glitch（弧 300–500 ms、数字滚 160 ms、自检 900 ms 只一次、glitch ≤100 ms 只一次、页面 180–220 ms、恢复括号 160 ms）；无弹簧/回弹。
- 稳态 **1 Hz 或零重绘**：仅 live dot 0.5 Hz ±15% 或 AOD ≤1 fps；数据未变化时零帧提交。L1 的倒计时/绝对时间只在分钟边界变化时重绘对应文本脏区。
- 脏区目标：数据刷新只失效 2 个矩形以内（弧扇环 + 文本/状态块）；转场 dirty 面积 ≤60% 且帧耗时 p95 ≤33.3 ms；稳态平均 present ≤1 Hz。GSP 用 Canvas dirty 矩形/场景 dirty 契约；注意 **TE_SYNC presenter 仍会整帧 460,800 B 推送**（40 MHz 约 24.3 ms；80 MHz 超面板 50 MHz 规格，不在产品默认内），只有非 TE/gram_dma 脏区路径才省总线但需评估撕裂。Raylib 回退以整帧提交，靠“只在变化时重绘”省 CPU/总线，不能声称局部刷新。

**QSPI 带宽事实**：整帧 480×480×2 B = **460,800 B**；30 fps 原始需 13.824 MB/s，60 Hz 需 27.6 MB/s。40 MHz QSPI 理论 20 MB/s、实测约 19.1 MB/s（24.3 ms/帧）只够 30 fps 转场且余量有限；50 MHz 为 CO5300 4 线 SCLK 规格上限；80 MHz 虽实测更快但属超规格 160%，仅作实验室对照，不作发布默认。禁止以 60 fps 设计动画。

**AMOLED / 烧屏 / 亮度 / AOD**：默认纯黑 `#000000`（像素熄灭），亮像素限于弧、文字与状态点，避免大面积高亮常驻；亮度默认 50–60%，触摸后 10 s boost，空闲 60 s 降至约 30%，随后按 Vibe `timeout` 进入熄屏/睡眠；AOD 限 ≤1 fps、内容少量像素、**每 10 min 平移 2 px**，目标平均电流 ≤15 mA。需 8 h 静态/混合烧屏与残影拍照对比（见 Spike S6）。

**Vibe 偏好只读**：从 `sysmeta` 分区 `vibe_prefs` 以 `NVS_READONLY` 读取 `brightness`(20–100，回退 80)、`lang`(1=EN/2=zh-CN)、`timeout`(0–600 s，0=不休眠)、`rotate`、`haptics`；校验类型/范围/返回码，关闭句柄。**绝不写回 Vibe 命名空间、绝不擦除/格式化 `sysmeta`**；临时 dim/AOD/boost 只改面板亮度不落盘，退出/恢复时还原用户值。偏好变更（Vibe 设置后重新进入应用/恢复）需真机验证；`shared` Wi-Fi 凭据仅由应用网络适配层只读按需使用。注意官方说明这些是 Vibe 既有存储约定而非稳定公共 API，升级 Vibe 时须对照对应固件源码核对。

**应用私有存储**：Token Dial 自有 NVS 命名空间（如 `token_dial`）只存声音开关、安静时段、已读提示版本等小配置；`/nand/token_dial/` 存最近的只读快照缓存/自检日志（轮转、上限数百 KB），不写 `/router_rules`、`desk_clock`、`/nand/apps/*` 或 Vibe 目录；不存任何凭证。LittleFS 上避免高频写（状态变化/每 5 min 节流）。

**电源**：65 mAh(≈0.24 Wh) + TP4057 65 mA 充电决定亮屏只能短时；桌面 USB 5 V 是主形态，15 mA AOD 下理论也仅约 4 h，不能宣传“电池常亮”。参考值（项目输入，官方出处未在本仓库归档，**需用手册/真机核对**）：60% 亮度全黑约 78 mA、全白约 160 mA。用 BQ27220 电量计读电流 + USB 功率计实测，不以估算代替。

## 7. 输入与反馈

- **触摸**：CST9220（I²C 0x5A）。Raylib Action Mapper 当前容量 **2 触点**，这是实现容量而非硬件上限；BSP/驱动实际触点数需真机确认。交互用单指 tap/拖动/滑动与 64 px+ 触控目标（L3 行高 72 px），双指不承载必要条件。L1：点环→L2 PULSE，左右滑切 Agent/窗口，下滑→L3；L2/L3 按设计稿交互表。拖动手势需区分点击与滑动（阈值 + 时间），防误触。
- **AI 键**：GPIO7 低有效；单击打开 PULSE/下一 tab、双击切 Agent/主窗口、长按 1.2 s 打开/退出 Command Deck；双击窗口与长按阈值需真机调校。**BOOT 键（GPIO61）只用于 ROM 下载模式，绝不作为运行时输入**；POWER 键归电源管理，不纳入应用交互。AI 键用于开机进 Vibe Mode 的引导路径也需避免与应用长按冲突。
- **IMU 翻面**：BMI270(0x69)，持续 0.8 s 判定面朝下（法向/角度阈值 + 去抖）→ 熄屏 + 静音 + 暂停提醒；触摸或 AI 键唤醒，唤醒后重新武装去抖。翻面误判/唤醒延迟/抬手恢复均【需真机实测】；旧 Lua 架构无 IMU binding，本应用以 C/Vibe 组件实现。
- **马达**：GPIO8 经 LEDC；硬件接口只接受**强度 0–100**（>100 拒绝），**没有硬件定时**；脉冲时长由软件单次定时器结束（`esp_timer`，参考 Raylib `native_feedback.c`），按真实经过时间兜底关断；离开/翻面/静音/超时都要 `stop`。节奏提示 60 ms 等时长遵守 §5.5 预算；不因数据刷新常驻振动。
- **提示音**：ES8311 + NS4150B。Engine PCM 契约固定 **24 kHz 单声道 S16**；音效打包 ≥1 s 走 IMA-ADPCM（≈12 KB/s），<1 s 默认 PCM16(48 KB/s)，仅重建 SNR≥20 dB 才选 ADPCM；Token Dial 提示音限制 **≤1 s、低增益、默认关闭**，由 Command Deck 声音开关显式启用；静音规则同告警预算。即使有 IMA-ADPCM，也优先短 PCM16 单音/双音以降低解码与削波风险。
- **Host 边界**：Raylib Host runner 不链接 Scene/UI/save/audio，Host 模拟不能证明音频/触觉/存档/场景表现；上述输入与反馈全部以真机证据（录屏/日志/实测）验收，Host 不覆盖设备音频、Scene、UI、save。

## 8. 安全与隐私

- **设备不存**：云 token、cookie、提示词、项目名、文件路径、邮箱、原始对话/日志、Agent 响应内容。快照 schema `additionalProperties: false` 且仅上述白名单字段；Host 端先丢弃任何非白名单字段再序列化。设备 NVS/NAND 只保存应用偏好与缓存快照（数值/枚举），不落凭证。
- **凭证位置**：Claude Code / Codex 凭证与本地数据只在 PC Host Bridge；Host 不通过快照/日志/错误消息外泄。Host 日志只记 `provider/state/observed_at/age/error_code`，不记原始 JSONL 行、路径、key 或邮箱。
- **6 位配对码**：设备显示 6 位码（例 `482 197`），由 Host Bridge 生成/校验，**120 s 有效、单次使用、可点环/按钮重生成**；过期/错误次数超限（如 5 次）作废重生成；仅用于“Host Bridge ↔ 设备”本地绑定，不用于云认证。需区分：官方 Ideas 6 位应用码是永久应用编号；ESP-Iris TCP 配对是 USB 读取的 64-hex token 挑战 HMAC。
- **TCP 配对与密钥**：按官方 ESP-Iris：设备首次通过 USB data 链路发送 `PAIRING_REQUEST`（需 `CAP_USB_PAIRING`），Host 以 Device ID 保存私有凭据（POSIX 目录 0700/文件 0600）；设备端**仅保留 ESP-Iris 既有 `esp_iris` NVS 配对密钥**，应用层不复制、不打印、不存第二份。TCP 仅 HMAC 认证、不加密；快照本身无敏感字段，仍建议仅在受信本地 Wi-Fi 使用，不跨越不可信网络；TLS/加密通道与 BLE 列为后续【未覆盖】。
- **不远程审批/不远程 shell**：Token Dial 不提供远程审批、额度消费、Agent 控制、shell/命令执行、文件传输到宿主等能力；设备只是只读显示器。Host Bridge 不执行来自设备的任何指令，除本地配对/刷新/清除配对等固定控制消息。
- **隐私扫描验收**：对设备日志、USB/TCP 抓包 payload、NVS 转储、`/nand` 文件与 mock 文件做模式扫描（token/secret/cookie/Bearer/sk-、prompt、项目名、邮箱等）→ **0 命中**；schema 负例测试确保额外字段被拒；错误文案不回显上游 body/URL。

## 9. 配网与配对流程

1. **安装前提**：Vibe 兼容固件 + ESP-Iris 服务；应用以 Vibe 0.2 标准工程构建，通过 `iris system-update` 写 `.irisfw`（见 §10），不使用旧 `esp-mosaico-claw` 刷机脚本。当前 homing/Desk 真机不得直接 `recover`。
2. **主路径 USB Iris RPC**：正常应用默认把 HS USB 交给 ESP-Iris（CDC0 控制/控制台 + CDC1 数据）；Host Bridge/官方 Gateway 发现设备后以 `HELLO`/Device ID 校验，经 RPC 下发快照（建议新 RPC service/method 在应用内注册；载荷受 `CONFIG_ESP_IRIS_RPC_BODY_BYTES` 限制，快照 <2 KB 远低于帧上限）。USB 无需应用层 6 位码即可通信，但 UI 配对流程仍可用 6 位码完成 Host Bridge 绑定与反误连。
3. **Wi-Fi 备路径**：Vibe 文档明确“保存的偏好/凭据不会自动应用到其他应用”——Token Dial 应用必须自建网络服务：只读 `shared/wifi_ssid`/`wifi_password` 并校验（开放网络空密码；错误/超长≠开放网络；不打印凭据），按需连接 Wi-Fi，然后监听/连接 TCP **19772 控制 + 19773 数据**（或经应用网络配置固定设备端口）；mDNS 可选发布 `_esp-iris._tcp.local.`。凭据只读证明“已配置”不等于“已连接”，在线状态以应用网络服务为准；Wi-Fi 失败时回退 USB，不阻塞本地显示。BLE 与设备 HTTP（如调试 API）列为后续/未覆盖，不进生产安全边界。
4. **Host 发现设备**：先 USB（`iris list`/Gateway 发现；ESP-Iris 自动要求 HELLO 与 Device ID 匹配），USB 不可用再看已配对 mDNS/TCP；不自动抢占其他项目/会话拥有的设备（与 Gateway 所有权协调，`iris status --all`/takeover 规则遵守官方工具链）。多设备必须显式选择。
5. **6 位码配对**：设备未配对时显示 6 位码与 120 s 倒计时、隐藏数值/刻度；用户在 Token Dial Bridge 输入后，Host 经 USB Iris RPC 校验并把设备加入配对列表；成功即进入正常快照流；超时/错误过多→作废；点环/按钮重新生成。`unpaired` 全程静音。
6. **偏好镜像**：配对后 Host 可只读拉取设备有效偏好快照（Vibe 只读值 brightness/lang/timeout/haptics + Token Dial 自有声音/安静时段）用于 Bridge 展示与诊断；变更只在设备/Vibe 侧发生，Host 不写 Vibe NVS/sysmeta；语言 `lang=2` 时界面中文优先，`lang=1` 时英文优先（保留双语资源）。
7. **重置配对（二次长按）**：在 L3 Pair/About 长按 AI 键（建议 ≥3 s）进入确认页，再在 10 s 内第二次长按 ≥3 s 才确认清除应用层 Host 绑定并通知 Host 丢弃凭据；超时/单击取消。设备端不擦除 ESP-Iris 配对密钥（如需撤销 TCP 凭证，由 Host 调 `iris forget-pairing` 及产品授权流程轮换设备 token）；完成后生成新 6 位码回到 `unpaired`。时长与防误触【需真机实测】。
8. **模拟器先行**：按 Vibe 工作流先在 Host 的 GSP 模拟器与 `mock/snapshot_*.json` 验证布局/状态/配对页，再上真机；模拟器不替代 USB/TCP/音频/触觉/功耗实测。

## 10. 发布与兼容

- **`.irisfw`**：使用 `esp-iris-system-update/0.2`（旧 `/v1`、`/v2` 被拒）；`target.chip_id=32`、`target.flash_size` 为实际容量且 4096 倍数 ≤32 MiB；普通 Idea 组件 **2–8 个**（见下差异说明），首个且唯一 `partition_table`（offset 0x8000、size 4096、digest=`target_layout_sha256`），恰一个 `application`（offset 0x210000），其余仅 `data`、flags 缺省或 0；不得含 bootloader/Vibe/sysmeta/identity/credentials/受保护 NVS 组件，使用未签名 ordinary-Idea 子集（拒绝 `signature`/`manifest.sig`）；清单 ≤2048 B（设备默认；host 参考上限 3072 B），组件默认 4 个以内。**项目预算自限 `.irisfw` ≤32 MiB 且内部 ≤6 个成员/文件**；注意官方 schema `components.maxItems=8`、Ideas README 表写“irisfw ≤32 MiB 解压总量、≤16 成员”，协议说明设备默认 4 组件——这是文档/配置漂移，发布前按实际 Vibe 构建与设备校验器核对，取最严值。
- **Ideas 发布 ZIP**：一份不可变 ZIP（根 `manifest.json`，无外层目录），原始 ≤100 MiB、外层解压总量 ≤100 MiB（含 root）；项目自限 **≤64 个文件**（官方表：≤164 个常规文件含 root、≤512 个 ZIP 条目，完整设备集 ≤32 MiB/≤32 文件；64 是更严自限）；路径 1–192 ASCII、≤4 段、段 1–64 字节、禁止绝对/`..`/反斜杠/大小写冲突/符号链接；STORED/DEFLATED，无加密/ZIP64。网站封面 0–9、≤10 MiB/≤4096 px；README 必须声明且仅声明一次等按官方校验。
- **图标与双语**：图标固定 **64×64、8-bit RGBA PNG（IHDR bit_depth=8、color_type=6、interlace=0）、非 APNG、≤64 KiB（1–65,536 B）**；`design/brand/icon-64.png` 已按此生成并检查（2,465 B，详见 `evidence/brand/checks.json`）。`device/zh-CN/` 与 `device/en/` 两套表示必须齐全：`display.json` ≤32 KiB（`mosaico-ideas/display/1`），name ≤128 UTF-8 字节、desc ≤512 字节，1–2 个 MIFF/1 字体 + 可选图标，每语言资源 ≤1 MiB（双语 ≤2 MiB）；`profile=esp-mosaico/v2`、ABI 2、layout 5。先 `python mosaico.py project package --project <p> --output dist/release.zip`，再离线 `project validate dist/release.zip --json`；`project upload` 只创建/替换未提交草稿（需 `account login` 与 `category_id`，不自动重试，发布是独立人工步骤）。
- **最低 Recovery 版本漂移**：`product_contract.json` 的 `minimum_recovery_version` 当前为 **0.3.0**，而官方 Ideas 示例与旧文档仍写 `recovery_version=0.2.0`；兼容比较按数字 major/minor/patch（`factory_recovery_version_satisfies`），0.2.0 不满足 0.3.0。冻结 `.irisfw` 前必须读取目标设备实际运行的 Vibe/Recovery 版本与 `ota` 能力，按实际值决定清单是否省略或填写 `minimum_recovery_version`；不得照抄示例版本号或修改清单绕过校验。
- **现役 homing/Desk 设备**：其固件为旧 `esp-mosaico-claw` v0.3.0 路线，不含新 Vibe 0.2/Recovery ABI 2；**不要对它运行 `mosaico.py recover`、不要直接刷写或覆盖 `/router_rules`、Desk 脚本、`sysmeta`/NVS**。顺序：先完成 Host Bridge + 离线包（`project package/validate`）+ 模拟器/主机验证 → 另备测试设备且获用户明确批准 → 备份（`tools/backup_device.py`、`router_rules.json`、Desk 脚本/构建产物、记录 Device ID/Boot ID）→ 再按官方 `iris system-update` 安装；如失败按备份恢复。

### 10.1 品牌资产（`design/brand/`，由 `tools/make_brand_assets.py` 生成）

- **标志“余量开环”**：512×512 viewBox；300° 开环（中心 256,256，R=150，描边 44，从屏幕角 120° 顺时针到 420°/60°，底部 60° 缺口）；缺口中心（90°）放 signal `#C7FF3A` 圆点 r=16；外加 W/N/E 三枚极简刻度（顶 bone，左右 ash）。无竖脚、无字母/字母组合，刻意区别于 Marathon 圆环双竖脚与 ARC/CP 标志；黑白主色 + 单点 signal 点缀。
- **文件**：`mark.svg`（透明底标志）、`icon.svg`（512 viewBox，黑色圆角方底 rx=112，标志缩放 0.8648）、`icon-64.png`（**64×64、8-bit RGBA、PNG color_type=6、interlace=0、2,465 B ≤64 KiB**）、`icon-512.png`（512×512 RGBA 预览，27,361 B）、`mark-512.png` / `wordmark.png`（Pillow 超采样预览）。
- **字标与组合**：`wordmark.svg`（`TOKEN DIAL` + `// 配额罗盘`）、`lockup-horizontal.svg`、`lockup-vertical.svg`、`lockup.svg`（横向＋纵向合辑）。字体为 Rajdhani Bold / JetBrains Mono Medium / Noto Sans SC SemiBold（OFL，随仓库 `assets/fonts`）。
- **可移植性说明**：Pillow 不把字体转 path，故 SVG 字标使用 `<text>` + `font-family` 回退链（`Rajdhani, 'Arial Narrow', …`、`'JetBrains Mono', Consolas, …`、`'Noto Sans SC', 'Microsoft YaHei', …`）；不同系统若缺字体可能回退变形，**SVG 字标用于展示/编辑参考，跨平台视觉基准以捆绑字体渲染的 `wordmark.png` / `evidence/brand/preview-sheet.png` 为准**。正式印刷/发行若要求零字体依赖，需另用字体转轮廓工具生成 path（本轮未做）。
- **检查证据**：`evidence/brand/checks.json` 记录标志几何、色板、全部 PNG 的尺寸/IHDR/字节数/SHA-256、`icon_64.pass=true` 与原创性说明；`evidence/brand/preview-sheet.png` 为黑底品牌总览（含 24/32/48/64 px 小尺寸）。

## 11. Wave 0 技术 Spike 与通过标准

**S1 · Canvas 30 fps / QSPI 实测**
- 方法：GSP 测试场景 = 静态骨架 + Canvas 拨环，跑 300 帧转场与 10 min 稳态；记录 render/present/脏区计数；对比 TE_SYNC 与非 TE(gram_dma) 路径；默认 40 MHz，另测 50 MHz，不把 80 MHz 作发布配置。
- 通过指标：转场 ≥95% 帧 ≤33.3 ms、p95 ≤40 ms、无花屏/撕裂；复现全帧 460,800 B@40 MHz ≈24.3 ms 基线；稳态 present ≤1 次/s（AOD ≤1 Hz）；内存稳定。
- 失败回退：先关 TE 试脏区路径；仍不达标则转场降为 15 fps/只保留 1 个转场或直接换帧；GSP→Raylib Lite 回退。

**S2 · 中文闭环（GSP TTF/charset 子集）**
- 方法：用 GSP 编译全部中英状态文案（含 `≈ — · ~ % + 分钟`、6 位码与配对页），静态 GFB + `font_charset`；再试 `esp_gsp_font_file` 运行时 TTF（PSRAM）；Raylib 变体预烘 Noto Sans SC 字模图集并渲染同文案。
- 通过指标：两语言 100% 字形覆盖、无 tofu/裁切/溢出；内存峰值与包体有记录；模拟器与真机截图一致。
- 失败回退：放弃运行时 TTF，改静态烘焙字模 + 动态中文走预生成图集；动态标题限 ASCII；GSP 字体链超预算 → Raylib 预烘方案。

**S3 · USB/TCP 桥接时延与重连**
- 方法：Host Bridge 用 mock 快照走 USB CDC0/CDC1 Iris RPC 与 TCP 19772/19773；打点 Host 发送→设备 present；拔插/重启/切 Wi-Fi 100 次循环；注入连续 3 次心跳丢失与 30 min 旧快照。
- 通过指标：USB 端到端 p95 ≤500 ms；TCP p95 ≤1 s；离线判定 15–20 s；恢复重连 ≤10 s；100 次循环 0 卡死/句柄泄漏/重复告警；旧快照正确进 STALE。
- 失败回退：放宽快照推送节流/重连退避；仅保留 USB 主通道，TCP 降级为“手动重连”；显示层回退 GSP→Raylib 定位 presenter 卡死。

**S4 · 输入与反馈成功率**
- 方法：每项 100 次：触摸 tap/滑动/双指（记录实际触点数）、AI 单/双/长按 1.2 s、翻面 0.8 s 去抖、马达三档、≤1 s 提示音；用录屏/麦克风/电流探头计时。
- 通过指标：触摸/按键识别 ≥99%、翻面误触发 0/100；马达时长误差 ≤20 ms 且能强制关断；提示音 ≤1 s、无破音/爆音、静音规则 100% 生效。
- 失败回退：加严去抖/长按阈值、只保留单指手势、降低提示音增益/仅震动或仅视觉反馈。

**S5 · 发布与偏好**
- 方法：独立测试工程跑 `project package` + `validate --json`，核查 `.irisfw`/ZIP/图标 IHDR/双语；获准后在测试设备（非现役 homing/Desk）执行 `iris system-update`；遍历偏好矩阵 brightness 20/50/100/非法值、lang 1/2、timeout 0/60/600、haptics 0/1；前后比对 `sysmeta` 哈希。
- 通过指标：validate exit 0、upload 仅返回 draft；图标/大小/文件数/版本兼容全过；偏好生效与回退符合文档；`sysmeta` 前后一致（0 写回）；6 位码配对与二次长按流程通过。
- 失败回退：修包结构/校验器；偏好读取失败用文档回退并提示；版本不兼容则保留 Host + 离线包，不 recover、不强刷。

**S6 · 8 h 静态烧屏/功耗**
- 方法：L1 静态 60% 亮度 + AOD(≤1 fps、2 px/10 min 平移) 连续 8 h；BQ27220 + USB 功率计 1 min 采样；前/中/后固定灰卡照片与像素统计；同时观测堆、看门狗、温度。
- 通过指标：无可辨烧屏/残影（照片与亮度差在阈值内）；AOD 平均 ≤15 mA；L1 USB 供电稳定；8 h 无崩溃/看门狗/堆单调下降。
- 失败回退：降低 AOD 占空/亮度、平移加频/幅度、缩短 timeout 或 AOD 仅在充电时启用；GSP→Raylib 或取消 AOD（熄屏待机）。

## 12. 测试计划与验收

- **单元测试（Host C/Python 同一公式）**：`R=max(0,100−U)`、`G=U−100×(1−C/L)` 与 +5/+2 滞回、ETA 样本门槛/5 min 取整/`C−5` 抑制、主窗口选择与 60 s 滞回、硬过期、3 心跳离线、30 min stale、去重/告警预算、单调倒数校准与墙钟跳变。黄金向量覆盖 `used=0/36/80/95/99.9/100/104/200`、缺字段、`resets_at` 已过、负 gap。
- **回放测试**：用可注入单调时钟 + 回放脚本驱动状态机，覆盖全部 `mock/snapshot_*.json`（含 stale/offline 的 `evaluated_at`）与边界序列；同一输入在 Host 模型与固件 C 代码给出相同状态/文案。
- **Mock 数据驱动**：`mock/schema.json` 校验所有快照（JSON Schema 2020-12，`additionalProperties:false`）；`derived` 与设计稿逐项对照；原型/模拟器按 `state` 切换截图。
- **真机采样**：执行 §11 S1–S6；每次记录构建 SHA、Device ID/Boot ID、原始日志、截图、仪器读数；Host 计时不算设备 FPS。
- **隐私扫描**：脚本扫描设备日志、USB/TCP 抓包、NVS/NAND 备份、发布 ZIP、mock 与 `evidence/`，关键词/正则命中数必须为 0；同时跑“注入额外字段被 schema 拒绝”负例。
- **包校验**：`project validate`（离线）→ 人工抽检 `.irisfw`（schema、组件数、offset、大小、layout hash）、图标 IHDR、双语资源大小与文件名；`project upload` 只校验草稿状态，发布另行人工确认。
- **证据归档**：所有结论写 `evidence/<spike>/verification.json` + 原始日志/截图/抓包元数据；品牌检查见 `evidence/brand/checks.json`。任何“完成/通过”声明必须有设备截图/日志/headless PASS，不以 Host 模拟代替。
- **待确认项**：
  1. ~~Normal ETA 23m 与取整 5 分钟冲突~~ — 已裁定为 `<60m` 按 1 分钟取整、`≥60m` 按 5 分钟取整（`DECISIONS.md` D3），保留 `≈23m`。
  2. ~~顶栏 `LIVE 14:02` 与 `RESET 02:14:08 → 22:40` 不一致~~ — 已裁定：主屏顶栏不再显示时钟，仅保留 `● LIVE`；示意基准本地时间 20:25:52，`OBS 20:25:52`（`DECISIONS.md` D1/D2）。
  3. ~~触觉 over 260ms vs 280ms~~ — 已统一为 260 ms（`DECISIONS.md` D5）。
  4. `.irisfw` 成员/组件上限 6（项目自限）vs schema 8 vs Ideas README 16 vs 设备默认 4；Ideas 文件数 64（项目自限）vs 官方表 164/512。
  5. 最低 Recovery 版本 0.3.0（`product_contract.json`）vs 示例/文档 0.2.0；需按实际 Vibe 固件核对。
  6. 屏幕功耗参考 60% 亮度全黑 78 mA/全白 160 mA 的官方出处未在本仓库归档，需实测/查规格。
  7. GSP 运行时 TTF 的 PSRAM 峰值/首帧时间；TCP 仅认证不加密的威胁模型是否接受仅限本机可信 LAN；BLE/设备 HTTP 的后续范围。
  8. 现役 homing/Desk 设备不具备新 Vibe 0.2 基线；是否另备测试设备、何时允许真机安装由用户决定。

## 13. 依据来源

- 官方 Vibe 文档：`esp-mosaico/esp-mosaico-vibe` → `docs/vibe-settings.md`、`docs/mosaico-cli.md`、`docs/game-development.md`、`docs/device-modes.md`、`docs/project-gateway.md`、`docs/workspace-migration.md`。
- 官方 utils（pinned `6dd9695` / main）：`mosaico-tools/product_contract.json`、`docs/ideas-file-release/README.md`、`publishing.md`、`docs/application-integration.md`、`docs/recovery.md`、`docs/device-operations.md`；`ESP-Iris/components/esp_iris/protocol/spec.md`、`system_update_manifest.schema.json`、`docs/gateway-connections.md`、`examples/tcp_pairing/README.md`。
- Raylib Lite Engine（pinned `040b84e`）：`API.md`、`docs/reference-designs.EN.md`、`docs/audio-design.EN.md`、`docs/game-development.EN.md`、`include/raylib_lite/raylib_lite_audio.h`、`raylib_lite_action.h`、`src/renderer/raylib_lite_default_font.h`、`examples/boards/esp-mosaico/README.md`、`mosaico_hardware.c`、`examples/common_components/examples_common/native_feedback.c`。
- ESP-GSP 1.6.0（本仓库 `gsp/gsp160.zip`）：`README.md`、`docs/zh-cn/guide/display.md`、`media-and-data.md`、`external-assets.md`、`reference/api-functions.md`、`examples/usage/custom_draw/README.md`。
- 本仓库：`docs/mosaico-tech/hardware/v1.2-user-guide.md`、`design/hardware-and-runtime-facts.md`、`docs/notes/2026-10-21-display-levers.md`、`docs/notes/2026-10-22-device-capability-map.md`、`docs/mosaico-tech/software/native-app-and-flash.md`。
