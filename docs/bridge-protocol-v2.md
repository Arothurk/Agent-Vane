# Token Dial · Host Bridge 数据协议 v2

> 状态：v0.2 增补协议 + Mock 规范（2026-12-21）｜协议版本 `2.0`，快照 `schema_version: 2`
> 配套：`docs/DESIGN_BRIEF.md`、`docs/DECISIONS.md`、`docs/technical-spec.md`、`mock/schema.json`、`mock/snapshot_*.json`
> 范围：只定义 Host Bridge ↔ 设备的只读数据协议、本地状态与 Mock 规范；不含固件实现、不含云端、不触碰 `prototype/`、`design/` 与其他文档。
> 基准时间（UTC+8）：本地 `2026-12-24 20:25:52` = UTC `2026-12-24T12:25:52Z`；5H 重置本地 `22:40` = `2026-12-24T14:40:00Z`；周窗重置下周一 `00:00` = `2026-12-27T16:00:00Z`（距 3d03h34m08s，显示 `3d04h`）；95% 样例 5H 重置本地 `20:44` = `2026-12-24T12:44:00Z`。

## 1. 与 v1 的差异

| 维度 | v1 | v2 |
| --- | --- | --- |
| 来源模型 | 单 `provider` 快照 | 多来源：最多 4 个已配置来源，每包仅当前来源（`source_id` + `agent_label` 枚举），**不跨来源合并**，设备不存 token |
| 窗口 | 固定 `five_hour` / `seven_day` | 每来源 1–3 个通用窗口：`id` + `role`（`primary`/`weekly`/`extra`）+ 原始 `minutes` + `used_pct` + `resets_at` + `source`（`official`/`local_estimate`/`cached`）+ `blocked` |
| 超额 | `used_pct` 可 >100 | 保留原始 `used_pct`，新增独立 `overage_pct = max(0, used−100)`；`blocked=true` 按已触顶处理但保留原值 |
| 新鲜度/连接 | `observed_at` + `link` | `observed_at` + `expires_at`（+1800s）+ `clock_trust`；`link` → `bridge`；顶层 `sequence` + `snapshot_id` 幂等 |
| 节奏/ETA | `reliable` 口径较松 | 样本门槛写死（5H ≥3 点跨 10m；WK/长窗 ≥3 点跨 2h）；`used>=100`/`blocked` 时 `eta_minutes=null`；显示取整 <60m→1m，≥60m→5m |
| Demo | `source=demo` | `demo:true` + `source=demo` + 每窗口 `source=demo` + `isolated_cache_key` + `alerts.enabled=false`，不写日志/ACK；非 Demo 禁止 `demo` 来源 |
| 设备本地状态 | 未在 Mock 表达 | 新增本地样例：电源、偏好设置、Runway Log 30 天日聚合、告警 ACK 周期键（均非 Host 载荷） |
| 重命名/移除 | `agent`、`primary_window_id`、`link` | `agent_label`、`master_window_id`、`bridge`；`unpaired` 为设备本地态，不在快照 `state` 中发送 |

## 2. 架构与信任边界

```text
 Claude Code statusline              Codex rollout                   本地 JSONL（可选）
 rate_limits.five_hour/seven_day     token_count.rate_limits         estimate-only，独立页面
        │                                  │                                  │
        └────────────────┬─────────────────┴──────────────────────────────────┘
                         ▼
        Host Bridge（PC，持有全部 token/凭证，绝不下发）
        白名单抽取 · ≤4 来源隔离 · snapshot_id/sequence 去重 · 过期/新鲜度
        official 样本拟合 pace/ETA · Demo 注入（隔离缓存）· 配对校验
                         │  只读 snapshot / heartbeat / pair / ack（无凭证、无 prompt、无路径）
        ┌────────────────┴────────────────┐
        │ USB ESP-Iris RPC（主）           │ Wi-Fi TCP 19772/19773（备，HMAC 认证、无 TLS）
        └────────────────┬────────────────┘
                         ▼
        Device 480×480：GSP Scene + Canvas 表盘（Raylib Lite 仅作独立回退变体）
        状态机复算 · clock_trust · master 窗口/ETA/告警 · 无远程审批/shell
        本地状态（非 Host 载荷）：电源(USB/BQ27220) · 偏好(app NVS + 只读 Vibe 镜像)
        Runway Log(/nand/token_dial) · 告警 ACK 周期键
```

## 3. 连接、配对、消息与过期

### 3.1 配对、重连、解绑、恢复出厂与时钟

- **6 位配对码**：`NNN NNN`，TTL **120 s**、单次使用、仅本次会话内存保存，不写 NAND/日志。设备未配对（`UNPAIRED`）时生成并显示；Host 输入并经 USB Iris RPC 校验。也可走**两端口令确认**：Host 生成同规格 6 位码经 USB 已认证通道下发，设备端人工确认后回 `pair_confirm`。错误 ≥5 次或过期即作废；点数字/按钮可重生成。配对页不显示数值与刻度、全程静音。
- **重连**：USB 拔插或 Wi-Fi 切换后按 1/2/4/8/16/30 s 退避重连；新连接先握手（`bridge_id` + 新会话 `sequence` 从 1 起），Host 立即重发**完整快照**，不做增量合并。设备保留最后有效缓存并显示 `OFFLINE`/`STALE` 直至新快照到达。
- **解绑**：L3 Pair/About 长按 AI 键 ≥3 s，10 s 内第二次长按 ≥3 s 确认；仅清应用层 Host 绑定并通知 Host 丢弃引用，生成新码回 `UNPAIRED`。设备端不打印/复制 ESP-Iris 配对密钥；撤销 TCP 凭证由 Host 走既有 `forget-pairing` 流程。
- **恢复出厂/清除日志**：恢复出厂清 `token_dial` 应用 NVS（偏好、ACK 键、配对引用、Runway Log、Demo 缓存）；**永不清除 `sysmeta`/Vibe 偏好与 `shared/wifi_*`，不格式化 NAND**。单独“清除 Runway Log”只清 `/nand/token_dial/runway_log*`，保留偏好/配对/ACK/Vibe 设置。
- **时钟同步**：连接/配对后经 ESP-Iris `TIME_SYNC`（4 时间戳 + 单调时钟）或 NTP 校准；`clock_trust.trusted=false` 时设备显示等待时钟（`WAIT CLOCK` / `--:--`），不显示本地重置时刻、倒计时与 ETA，也不触发告警。倒计时以可信快照到达时的单调时钟锚定；墙钟跳变不改变排序、过期与告警；时区/DST 由 Host 随下一快照更新 `utc_offset_minutes`。

### 3.2 消息类型、序列与幂等

| 类型 | 方向 | 触发/节奏 | 载荷要点 | 幂等 / 重试 |
| --- | --- | --- | --- | --- |
| `pair` / `pair_confirm` | 双向 | 未配对/解绑/两端口令确认 | 6 位码、一次性 grant/result（不落盘） | 单次码；失败计数 ≥5 作废；过期拒绝 |
| `heartbeat` | Host→Device | 每 **5 s** | `bridge_id`、`sequence`、`sent_at`、`online`；可带 `clock_trust` | 不重放业务状态；连续丢失计数 |
| `snapshot` | Host→Device | 值变化/重连/新观测 | 完整 v2 快照（`mock/schema.json`） | `snapshot_id` + `sequence` 去重；同值不重发（仅心跳保活） |
| `ack` | Device→Host | 收到 snapshot/pair | `{snapshot_id, sequence, accepted, error_code?}` | 重复 `snapshot_id` 静默忽略；拒绝不改缓存 |
| `history`（可选） | Device→Host | 仅用户显式触发导出 | 30 天日聚合摘要，字段同 Runway Log；默认关闭 | 只读、无 token/明细；不自动上传云端 |

- 所有 Host 消息带会话内单调递增 `sequence`；设备丢弃 `sequence ≤ last_accepted` 的旧帧/重复帧（重连握手后重置基线）；乱序帧丢弃。Host 只在重连或新观测时重发完整快照，不做紧循环重试。
- `heartbeat` 丢失计数在收到任意合法 Host 帧时清零；`missed_heartbeats` 封顶 3。

**来源适配归一化**：Claude Code statusline `rate_limits.five_hour/seven_day`（字段可缺失/过期）→ 5H `role:primary,id:five_hour,minutes:300`、WK `role:weekly,id:seven_day,minutes:10080`；Codex rollout `token_count.rate_limits.primary/secondary` → `window_minutes`→`minutes`、`used_percent`→`used_pct`（可 >100）、epoch `resets_at`→ISO8601 UTC，未知上游字段忽略；本地 JSONL 估算 → 独立 `source=local_estimate` 来源/字段，只用于估算页/L2，不混入官方窗口；缺失窗口不发或标不可用，绝不补 0。

### 3.3 离线与过期定义

| 条件 | 状态 | 设备行为 |
| --- | --- | --- |
| 连续 3 次心跳丢失（5 s×3，含调度余量约 15–20 s） | `OFFLINE` | 保留最后值并加 `~`、虚线环；不显示实时 ETA；不告警；继续重连 |
| 快照年龄 > 30 min（`now > observed_at + 1800s`，即 `expires_at` 已过） | `STALE`（`snapshot_age`） | 保留最后值加 `~` 与观测时间；不显示 ETA；不告警 |
| `resets_at <= now` | 硬过期（`reset_passed`） | **立即丢弃该窗口旧值**，不画负倒计时/旧百分比；显示“窗口已重置 · 等新读数”，新快照到达恢复 |
| `clock_trust.trusted=false` | WAIT CLOCK | 显示时钟未同步；不出示假本地时刻、假倒计时与 ETA；同步后恢复 |

优先级：硬过期 > OFFLINE > STALE > 正常；从离线/过期恢复只做一次性 160 ms sync 括线，不放声音/触感。`EXPIRED`、`MISSING`、`UNPAIRED` 为设备本地推导态，不在快照 `state` 中发送。

## 4. v2 Snapshot 字段表

隐私级：**P0** 可显示/可落设备缓存（数值、枚举、时间）；**P1** 仅桥接诊断，不展示、不写 NAND；**P2** 禁止进入载荷。

| 字段 | 类型/约束 | 必填 | 枚举/说明 | 隐私 |
| --- | --- | --- | --- | --- |
| `schema_version` | const `2` | 是 | 非 2 拒收整包 | P0 |
| `protocol_version` | const `"2.0"` | 是 | 主版本 ≠2 拒收 | P0 |
| `snapshot_id` | string 1–64 | 是 | 幂等键（内容 revision 标识） | P0 |
| `sequence` | int ≥1 | 是 | 会话内单调递增，防乱序/重放 | P1 |
| `state` | enum | 是 | `normal,pace,warn80,crit95,over,stale,offline,demo`；设备仍按字段复算 | P0 |
| `provider` | enum | 是 | `claude_code,codex,opencode,local_jsonl`（OpenCode 官方额度来自 Go `/api/experimental/usage/limits` 或 Go usage endpoint；`opencode stats` 仅本地估算） | P0 |
| `agent_label` | enum | 是 | 仅 `CLAUDE CODE,CODEX,OPENCODE,AGENT 2,AGENT 3,AGENT 4`；禁止任意名称 | P0 |
| `source_id` | string 1–32 | 是 | 当前来源标识（最多 4 个来源之一） | P1 |
| `source` | enum | 是 | 真实：`official,local_estimate,cached`；仅 `demo:true` 时为 `demo` | P0 |
| `raw_source` | enum | 是 | `claude_statusline.rate_limits,codex_rollout.token_count.rate_limits,opencode_go.usage,opencode_stats.local_estimate,local_jsonl_estimate,host_demo_fixture`；仅诊断 | P1 |
| `observed_at` | ISO8601 datetime | 是 | 源观测时刻；重发不得刷新 | P0 |
| `expires_at` | ISO8601 datetime | 是 | `observed_at + 1800s`；设备用可信校准时间复算 | P0 |
| `evaluated_at` | ISO8601 datetime | 否 | 仅 Mock 夹具的评估时钟；实时快照省略 | P0 |
| `utc_offset_minutes` | int −720..840 | 是 | 仅用于格式化本地 `HH:MM`；不带时区名 | P0 |
| `clock_trust` | object | 是 | `{trusted:bool, source: iris_time_sync\|ntp\|host_bridge\|demo\|none, synced_at?, max_error_ms?}` | P0 |
| `master_window_id` | string | 是 | 当前最紧窗口（须指向 `windows[]`） | P0 |
| `overage_pct` | number 0–100 | 是 | 独立超额字段：`max(0, master.used_pct−100)`，104→`4`（+4%） | P0 |
| `windows[]` | array 1–3 | 是 | 每窗口见下；缺数据省略或标不可用，**绝不写 0 冒充** | P0 |
| `windows[].id` | string | 是 | `five_hour`/`seven_day`/`extra_<slug>` | P0 |
| `windows[].role` | enum | 是 | `primary`（5H）、`weekly`（WK）、`extra`（可选第三窗口，如模型周期） | P0 |
| `windows[].label` | string 1–8 | 是 | 大写 ASCII 短标签 `5H/WK/OPUS…`，≤8 字符 | P0 |
| `windows[].minutes` | int 1–44640 | 是 | 原始窗口分钟数（300/10080/…） | P0 |
| `windows[].used_pct` | number 0–200 | 是 | 可 >100（如 104）；非负；无数据不写 0 | P0 |
| `windows[].resets_at` | ISO8601 datetime | 是 | UTC（显式偏移也可接受）；到点硬过期；缺失不得填 1970/当前时间 | P0 |
| `windows[].source` | enum | 是 | `official,local_estimate,cached`（仅 Demo 为 `demo`）；official 优先 | P0 |
| `windows[].blocked` | boolean | 否 | 默认 false；true 按已触顶处理并保留 `used_pct` 原值 | P0 |
| `pace.status` | enum | 是 | `cruise,ease_off,hold,unknown` | P0 |
| `pace.burn_pp_per_h` | number 0–1000 | 是 | 仅 official 样本拟合；未计算为 0 | P0 |
| `pace.eta_minutes` | int\|null | 是 | 未取整原始 ETA；`used>=100`/`blocked`/不可靠时为 `null` | P0 |
| `pace.reliable` | boolean | 是 | 样本门槛满足且 `ETA < C−5min` 才 true | P0 |
| `pace.gap_pp` | number\|null | 是 | `G = U − 100×(1−C/L)`；缺时钟/长度时 null | P0 |
| `pace.sample_count` / `sample_span_min` | int / number | 是 | official 样本点数与跨度（门槛检查） | P0 |
| `ledger` | object | 是 | `tokens, cost_usd_est, estimated:true, period`；仅聚合，`EST. 非账单` | P0 |
| `bridge` | object | 是 | `bridge_id, transport(usb\|tcp\|demo), heartbeat_interval_s:5, last_heartbeat_at, missed_heartbeats(0–3), online` | P0/P1 |
| `stale` | object | 否 | `{reason: snapshot_age\|missed_heartbeats\|reset_passed, age_s, snapshot_ttl_s:1800, missed_heartbeats?}` | P0 |
| `demo` | boolean | 否 | 仅 Demo 夹具为 `true`（见条件约束） | P0 |
| `isolated_cache_key` | string | 仅 Demo | Demo 独立缓存键；非 Demo 禁止出现 | P0 |
| `alerts` | object | 否 | `{enabled:bool, reason}`；stale/offline/demo 时 `enabled=false` | P0 |
| `derived` | object | 否 | **仅 Mock 夹具**展示字符串（与设计稿对齐）；设备运行时自行计算 | P0 |

**本地估算约束**：`source=local_estimate` 只可出现在独立来源/字段或 L2 估算区，显示时标 `EST.`；**永不换算成剩余%**，不参与 `master_window_id`、ETA 与告警；官方缺失时显示 `—`，不回退为估算百分比。**blocked 语义**：`blocked=true` 即使 `used_pct<100` 也按 `over/HOLD` 显示可用 `0%`，`used_pct` 原值保留供 L2 说明。

## 5. 算法规范

### 5.1 节奏差 G、样本门槛与 ETA 取整

- `G = U − 100 × (1 − C/L)`，`C` 距重置分钟数（由可信时钟/单调锚点得出），`L` 为窗口 `minutes`。进入 `EASE OFF`：`G > +5pp`；退出：`G ≤ +2pp`。阈值优先级：`over/blocked > crit95(≥95) > warn80(≥80) > pace > normal`。
- 仅用 **official** 点拟合 `burn_pp_per_h`；5H（或 `minutes≤360`）需 **≥3 点且跨度 ≥10 min**；WK/长窗（`minutes>360`，含 WK/extra）需 **≥3 点且跨度 ≥120 min**；样本不足或 burn=0 → `reliable=false, eta_minutes=null`。
- `eta_minutes = remaining / burn_pp_per_h × 60`；仅当门槛满足、`used_pct < 100`、`blocked=false` 且 `ETA < C − 5 min` 时 `reliable=true`；`used_pct ≥ 100` 或 `blocked=true` 时 `eta_minutes=null`，行位按 `overage_pct` 显示 `+x%` 或 `—`。
- **显示取整**：`<60m` 取整到 1 分钟（至少 1m），`≥60m` 取整到 5 分钟（`≈2h05m` / `≈2h`）；原始 `eta_minutes` 不取整。基准：normal 23m、pace 40m、warn80 28m、crit95 7m、over `null` +4%。

### 5.2 最紧窗口 / master 选择

1. 仅 `source=official`、未硬过期且时钟可信的窗口可参与；`cached` 只用于离线/过期展示；`local_estimate` 永不参与。
2. 优先级：**触顶/超额/blocked**（`used_pct≥100` 或 `blocked=true`）> **最早可靠 ETA** > **最低剩余**；仍并列按 `primary > weekly > extra` 稳定排序。
3. **60 s 滞回**：当前 master 至少保持 60 s（用单调时钟计时，不跨重启持久化）；仅当出现新的触顶窗口或当前窗口硬过期时立即切换。切换来源（Agent/账号）只由用户手势/AI 键触发，不自动跨来源切换。

### 5.3 告警去重键与 ACK

- 周期键：`ack:{source_id}:{window_id}:{resets_at_epoch_s}:{level}`，`level ∈ {pace, warn80, crit95, over}`；仅在线、时钟可信、official 且由低到高跨阈值边沿时触发一次。
- 同帧多事件只取最高优先级（`over > crit95 > warn80 > pace > pair_ok`）；同级最小间隔 60 s；`pace` 冷却 10 min；新 `resets_at` 周期或回差 +2pp 才重新武装。ACK 键只存应用 NVS（最多 12 个，按当前周期裁剪），不写 Vibe。
- 静默条件：`stale/offline/unpaired/demo/clock_untrusted`、免打扰 `quiet_hours`、`haptics=0`、面朝下、用户关声音/触感；**Demo 永不写 ACK/Runway Log、不告警、不升级**。

### 5.4 时钟不可信与单调倒计时

设备在快照到达时记录 `anchor_mono_ms` 与 `resets_at − observed_at`；倒计时 = `remaining_ms − (now_mono − anchor)`，每次可信快照/`TIME_SYNC` 重锚定。`clock_trust.trusted=false` 时不展示本地重置时刻/倒计时/ETA（显示等待时钟）。Host 唤醒后若 `wall_delta` 与 `monotonic_delta` 差值超阈值，丢弃旧 ETA 样本、重读官方源并重发完整快照，不补造中间点。

## 6. 设备本地状态（非 Host 载荷）

| 本地状态 | 样例文件 | 字段/规则 | 边界 |
| --- | --- | --- | --- |
| 电源 | `mock/device_power_example.json` | `source: usb\|battery`、`soc_pct`、`charging`、`charging_state: charging\|discharging\|full\|not_charging`、可选 `voltage_mv` | 由设备 PMIC/BQ27220 本地读取；Host 不发送；示例值 `demo:true` |
| 偏好 | `mock/settings_example.json` | 语言 `zh-CN/en`、`brightness_pct:60`、`large_text:false`、`aod_enabled:false`、`reduced_motion:false`、`sound_enabled:false`、`volume_pct:40`、`tone`、`adaptive_chime:true`、`haptics_enabled:true`、`quiet_hours 22:00–08:00`、`face_down_dnd:true`、`runway_log_enabled:true` | 存应用 NVS；Vibe `brightness/lang/timeout/haptics` 仅只读镜像，绝不回写 |
| Runway Log | `mock/history_runway_log_example.json` | 30 天日聚合：`date`、`peak_5h_used_pct`、`peak_wk_used_pct`、`resets_5h`、`alerts_count` | 仅 `/nand/token_dial/`；Demo 不写；无 token/prompt/项目名/邮箱/代码/会话标题 |
| 告警 ACK | `mock/alert_ack_example.json` | 周期键、`acked_at_utc`、可选 `cooldown_until_utc`；最多 12 个 | 应用 NVS；新周期裁剪；Demo/不可信态不写 |

## 7. Runway Log 与 NAND 存储

- **日聚合 schema**：`date`（本地 `YYYY-MM-DD`，可信时钟）、`peak_5h_used_pct`（0–200，日峰值已用 5H %）、`peak_wk_used_pct`（0–200）、`resets_5h`（观测到 5H 重置次数）、`alerts_count`（可选，成功触发的告警级次数）。**禁止**保存 token、prompt、项目名、邮箱、代码、完整会话标题、原始窗口样本或账号标识；无数据日省略或空数组，不写假 0 值。
- **写入时机**：仅在 RAM 累积 official 可信快照峰值（Demo/`clock_untrusted` 不参与）；触发落盘：① 本地跨日；② 观测到窗口重置/新周期；③ 状态向上升级跃迁（warn80/crit95/over，同周期去重）；④ 其余脏数据**每 ≤1 次/小时**合并写入。禁止按每帧/每 5 s 快照写 NAND；计数/ETA/倒计时不触发写入。
- **原子写入**：序列化到 `/nand/token_dial/runway_log.tmp` → 回读校验（JSON 可解析、`schema_version=2`、日期 ≤30、字段白名单、大小上限）→ 当前文件改名/备份为 `.prev` → 临时文件 rename 为 `runway_log.json` → 关闭句柄。启动时主文件损坏则回退 `.prev`，两者皆坏则重建空日志；不原地截断写。
- **保留/清除/容量**：保留最近 30 天环形聚合；每日记录约 60–100 B JSON，30 天约 **2–4 KiB**；单文件上限 8 KiB，`main + prev + tmp` 最多约 24 KiB，建议 `/nand/token_dial/` 预留 ≤32 KiB（不夸大）。清除日志只删 `runway_log*`，保留偏好/配对/ACK 与 Vibe 全局设置；恢复出厂仅清应用数据，**不影响 `sysmeta`/Vibe**。
- **NAND 写放大**：LittleFS 按块擦除，低频合并写（常态 ≤24 次/小时级上限，实际约每日 1 次 + 少量事件）总量远小于 1 MiB/日；保留 `.prev` 防掉电损坏；避免把快照流、演示数据或高频遥测写入同一文件，减少擦写与掉电窗口。

## 8. 安全与隐私

- **载荷白名单**：`schema.json` `additionalProperties:false`；Host 适配器只抽取表 4 字段，上游未知字段直接忽略，不转发、不渲染；`agent_label` 仅枚举；P2 禁止项（token/cookie/Bearer/secret、prompt、项目名、文件路径、邮箱、代码、完整会话标题、原始响应/JSONL 行）绝不进入快照、日志或设备存储。
- **凭证位置**：全部凭证只存在 Host Bridge（POSIX 私有目录 0700/文件 0600）；设备不存 token、不存云凭证；设备端仅保留应用私有配对引用与 ESP-Iris 既有 NVS 配对密钥，屏幕不可见、不打印、不落日志。6 位码内存生成、120 s、单次使用、错误 ≥5 次作废。
- **USB 主 / Wi-Fi 备信任边界**：USB ESP-Iris RPC（CDC0 控制 + CDC1 数据，单帧 payload ≤4000 B）为主；Wi-Fi TCP 19772 控制 / 19773 数据为备，按 ESP-Iris 挑战-HMAC 认证，**不加密**，仅限受信本地 LAN；协议不定义云、不做 BLE。应用只读 `shared/wifi_*` 自建连接，不打印凭据。
- **无远程操作**：设备是只读显示器；Host 仅响应固定控制消息（配对、强制刷新、清除绑定），不执行远程审批、额度消费、Agent 控制、shell、文件传输或任意命令；错误文案不回显上游 body/URL。
- **日志与证据脱敏**：Host 日志只记 `provider/state/observed_at/age/error_code`，不记原始 JSONL、token、路径、邮箱；发布前对设备日志、USB/TCP 抓包、NVS/`/nand` 转储、`mock/`、`evidence/` 做关键词/正则扫描（token/secret/cookie/Bearer/sk-/prompt/邮箱/项目名）要求 **0 命中**；并跑 schema 负例（额外字段、错枚举、`demo` 混官方来源等必须拒收）。

## 9. 迁移、兼容与测试向量

### 9.1 v1 → v2 映射

| v1 字段/值 | v2 映射 |
| --- | --- |
| `schema_version:1` | `schema_version:2`，补 `protocol_version:"2.0"`、`sequence`（夹具可用 101…）、`clock_trust`（可信夹具 `trusted:true, source:iris_time_sync`） |
| `agent:"Claude Code"/"Codex"` | `agent_label:"CLAUDE CODE"/"CODEX"`；补 `source_id`（如 `claude-code-main`/`codex-main`）；OpenCode 为 `OPENCODE` / `opencode-main` |
| `source:"official"/"estimated"/"demo"` | `official` 保留；`estimated`→`local_estimate`；`demo`→`demo:true` + 顶层与每窗口 `source:"demo"` + `isolated_cache_key` + `alerts.enabled:false` |
| `primary_window_id` | `master_window_id`；`overage_pct` 保留并成为必填（非超额为 0） |
| `windows[].id=five_hour/seven_day` | 补 `role:primary/weekly`（或第三窗口 `role:extra, id:extra_*`）、原 `label/minutes/used_pct/resets_at` 保留、`source` 按上映射、补 `blocked:false` |
| `observed_at` / `evaluated_at` | `observed_at` 保留；新增 `expires_at = observed_at+1800s`；`evaluated_at` 仍仅 Mock |
| `link.{transport,heartbeat_interval_s,last_heartbeat_at,missed_heartbeats,online}` | 移入 `bridge` 并补 `bridge_id`；`transport: demo` 保留给 Demo |
| `pace.*` | 字段不变；按 v0.2 基准更新：normal 23m、pace 40m、warn80 28m、crit95 7m、over `null`+4%；`used≥100/blocked` 强制 `eta=null, reliable=false` |
| `stale.*` | 保留 `reason/age_s/snapshot_ttl_s`，补可选 `missed_heartbeats`；硬过期用 `reason:reset_passed` |
| `state:"unpaired"` | v2 快照不发送 `unpaired`（设备本地未配对态） |
| `derived` | 仍仅夹具；时间基准更新为 2026-12-24 本地 20:25:52，`crit95` 倒计时按 `12:44:00Z` 为 `00:18:08` |

### 9.2 版本与未知字段策略

- **Host 上游**：对 statusline/rollout 的未知字段忽略，只映射白名单；不把原始对象转发给设备。
- **设备接收**：`schema_version ≠ 2` 或 `protocol_version` 主版本 ≠ `2` → 整包拒收，记录 `error_code=unsupported_version`，保留最后有效快照/本地 STALE；未知字段、类型错、缺必填、枚举越界 → 整包拒收（`additionalProperties:false`），绝不部分应用。若未来 2.x 新增可选字段，须先升级设备白名单并递增 minor，旧设备在新白名单启用前按不兼容拒收，不静默忽略业务字段。

### 9.3 测试向量与验证点

- **时间/数值**：`2026-12-24T12:25:52Z ↔ 本地 20:25:52`；5H `14:40:00Z ↔ 22:40` 倒计时 `02:14:08`；WK `2026-12-27T16:00:00Z` 显示 `3d04h`；95% 重置 `12:44:00Z ↔ 20:44` 倒计时 `00:18:08`；normal/paces/warn80/crit95/over 的 `used/left/ETA/overage` 与 `mock/` 一致；`blocked=true, used=87` → over/HOLD、`overage_pct=0`、保留 `used_pct=87`、`eta=null`。
- **规则**：ETA 样本门槛（不足 3 点/跨度不足 → `reliable=false`）；`used>=100` → `eta=null`；`eta>=60m` 取整到 5m；硬过期 `resets_at<=now` 丢弃旧值；`age=1808s>1800s` STALE；`missed=3` OFFLINE；`clock_trust.trusted=false` 无倒计时；Demo 不写 ACK/Log；来源不合并；`local_estimate` 不出现在剩余%/master/ETA；超过 4 来源或 3 窗口拒绝。

## 10. `mock/` 文件清单与验证方式

| 文件 | 内容 / 关键值 |
| --- | --- |
| `mock/schema.json` | Draft 2020-12 完整 v2 快照 Schema（白名单、枚举、条件：Demo 隔离、非 Demo 禁止 demo 来源/隔离键、datetime 支持 Z/显式偏移） |
| `mock/snapshot_claude_normal.json` | normal / CLAUDE CODE：5H used 36 left 64 ETA≈23m；WK used 59 left 41；reset `02:14:08 → 22:40`；obs `12:25:52Z` |
| `mock/snapshot_codex_pace.json` | pace / CODEX：5H used 48 left 52 ETA≈40m，G=+12.04pp，burn 78.0；WK used 33 left 67；reset `03:12:08 → 23:38` |
| `mock/snapshot_opencode_normal.json` | normal / OPENCODE：OpenCode Go 官方三段窗口——5H used 38 left 62、WK used 30 left 70、第三窗口 `extra_monthly`（label `30D`, 30 天, used 24）；`master_window_id=five_hour`；reset `03:05:08 → 23:31`；obs `12:25:52Z` |
| `mock/snapshot_warn80.json` | warn80 / CLAUDE CODE：5H used 80 left 20 ETA≈28m，G=+24.71pp；WK 59/41；reset `22:40` |
| `mock/snapshot_crit95.json` | crit95 / CLAUDE CODE：5H used 95 left 5 ETA≈7m；reset `00:18:08 → 20:44`（`12:44:00Z`）；WK 59/41 |
| `mock/snapshot_over.json` | over / CLAUDE CODE：5H used 104 left 0，`overage_pct=4`；`eta_minutes=null`；reset `22:40` |
| `mock/snapshot_stale.json` | stale / CLAUDE CODE：obs 本地 `19:57:52`（`11:57:52Z`）；evaluated `12:28:00Z`；`age_s=1808 > 1800`；保留 `~64`，无 ETA/告警 |
| `mock/snapshot_offline.json` | offline / CLAUDE CODE：末次同步本地 `20:22`（`12:22:00Z`）；`missed_heartbeats=3, online=false`；保留 `~64`，无告警 |
| `mock/snapshot_demo.json` | demo / CLAUDE CODE：与 normal 同值但 `demo:true`、`source=demo`（顶层+窗口）、`isolated_cache_key`、`alerts.enabled=false` |
| `mock/sources_example.json` | 4 个来源配置/摘要（CLAUDE CODE、CODEX、OPENCODE [5H + WK + 30D 三窗口]、AGENT 3 本地估算）；`current_source_id` 指向 `claude-code-main`；无 token |
| `mock/device_power_example.json` | 设备本地电源样例（`demo:true`）：USB、battery 82%、battery 12% 未充电、charging 4%；非 Host 载荷 |
| `mock/history_runway_log_example.json` | Runway Log 30 天保留的前 7 天日聚合样例（2026-12-18…24），仅日峰值/重置次数/告警计数 |
| `mock/settings_example.json` | 设备本地偏好默认值（中文/EN、亮度 60、large_text、AOD、reduced_motion、声音/音量/tone/adaptive_chime、触感、quiet_hours、face_down_dnd、runway_log_enabled）与清除边界 |
| `mock/alert_ack_example.json` | 设备本地告警 ACK 周期键样例（`ack:{source}:{window}:{reset_epoch}:{level}`、pace 冷却、≤12 键、不写 Vibe） |

**自检方式**（本地 Python 3.12 + jsonschema 4.26 已验证）：

```python
import json, glob
from jsonschema import Draft202012Validator, FormatChecker
schema = json.load(open("mock/schema.json", encoding="utf-8"))
Draft202012Validator.check_schema(schema)
v = Draft202012Validator(schema, format_checker=FormatChecker())
for f in sorted(glob.glob("mock/snapshot_*.json")):
    json.load(open(f, encoding="utf-8"))  # 所有 mock/*.json 均须 json.load 可读
    v.validate(json.load(open(f, encoding="utf-8")))
```

另需运行负例：额外字段、`agent_label` 传邮箱、Demo 混 `official` 窗口、非 Demo 带 `isolated_cache_key`、窗口数 4、缺失 `expires_at`、非法日期格式均拒收；对 examples 校验来源数 ≤4、窗口 1–3、无凭证字段、无 PII/提示词关键字。

## 11. 遗留问题（待确认）

1. **stale 28m 与 30min 门槛冲突（已裁定）**：STALE 门槛固定为 `>30min (1800s)`；Mock 使用 `evaluated_at=20:28:00`（本地）使 `age_s=1808` 自洽；视觉/原型示例采用 32m，旧“28m STALE”示例作废（见 `DECISIONS.md` D11）。
2. `TIME_SYNC` RPC 具体方法/不确定度字段、Host 生码两端口令确认的界面与超时细节需 Wave 0 真机/接口核对。
3. 第三窗口（`extra`）标签/i18n 与模型周期显示上限需产品确认；ACK 键 12 个上限与 pace 10min 冷却需真机验证。
4. Wi-Fi TCP 仅 HMAC 认证不加密的威胁模型仍限定“受信本地 LAN”；TLS/BLE 不在 v2 范围。
5. 本地 JSONL 估算 `local_estimate` 在 L2 的具体展示字段/文案需与原型/设计稿对齐后再冻结。
