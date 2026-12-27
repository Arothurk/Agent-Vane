# Token Dial · Host Bridge（本地只读 daemon）

> 范围：本地 Host Bridge daemon（`av_bridge`）与归一化快照读取/服务；协议字段与算法见 `../docs/bridge-protocol-v2.md`，冲突裁定见 `../docs/DECISIONS.md`（D10/D11/D12）。
>
> **v2.0 Live Console（2026-12-23）**：新增 `av_bridge.host_supervisor` 常驻管理 WebUI（默认 8791）与 `push_service`（子进程退出指数退避重启；`bridge/out/supervisor.hold` 可暂停 push_service）；`scripts/register_startup.ps1` 在当前用户 Startup 目录生成隐藏 `TokenDialHost.vbs` 实现登录自启。Supervisor 强制子进程用隐藏控制台 `python.exe` + `CREATE_NO_WINDOW` 并自动隐藏 ESP-Iris Gateway 的 `esp-mosaico\runtimes\esp-iris` 控制台窗口，避免桌面反复弹终端。`AgentWorker` 启动先读取设备 `last_sync_seq` 再做 AGS1 同步（不再 seq=1 撞设备旧 seq），首轮 poll 对设备保留的 pending clip 立即处理（旧 interrupt 仍基线跳过）。WebUI `/api/health` 版本 `2.0`；`CONSOLE_VERSION` 同步。测试 `tests/test_host_supervisor.py` + `tests/test_opencode_agents.py`（pending clip 启动）。
>
> **2026-12-27 弹终端修复**：Gateway 启动由 `DETACHED_PROCESS` 改为 `CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW`（`esp-mosaico-utils/mosaico-tools/tools/mosaico_cli/session_runtime.py`），OpenCode prompt CLI 回退同样改用 `CREATE_NO_WINDOW`，Windows 11 默认终端下不再为后台 Gateway 弹出 Windows Terminal 窗口。`push_service` 在 `http_409`/`rpc_failed` 时检查 `iris status`，若本设备存在 `owner_alive=false` 的陈旧声明（上次关机/崩溃遗留）则自动调用官方 `mosaico.py iris reconcile`（`push_device.reconcile_device`，`CREATE_NO_WINDOW`，冷却 30 s）并在下一轮恢复推送；活 owner 不抢设备。实现见 `GatewayRawRpc.has_orphaned_claim`、`PushService._reconcile_stale_ownership`。测试 `test_push_service.py`、`test_push_device.py`、`test_opencode_agents.py` 与 `mosaico-tools/tests/test_project_sessions.py`。

## 1. 架构

```text
Claude Code / Codex / OpenCode 本机数据（statusline / rollout / 本机 OpenCode 服务）
        │  S4 adapters（本项目其他子代理实现，`av_bridge.adapters` / `snapshot.py`）
        ▼
bridge/out/snapshot_claude.json
bridge/out/snapshot_codex.json
bridge/out/snapshot_opencode.json     ← 归一化只读快照（schema_version 2 / protocol 2.0）
        │  本地文件读取（每次请求重新读取，不缓存、不下发原始上游数据）
        ▼
av_bridge.daemon（Python 3.12 标准库，http.server.ThreadingHTTPServer）
        │  仅绑定回环地址，默认 127.0.0.1:8765，只读 GET
        ▼
本地浏览器 / 本机工具 / 后续 USB Iris RPC 或 Wi-Fi 桥接进程
```

- **凭证分离**：daemon 不读取、不保存、不转发 Claude Code / Codex / OpenCode 凭证（API key、cookie、Bearer token、session、prompt、项目路径等）。全部凭证只在 Host 侧既有工具/适配器手中；快照只包含协议白名单字段。daemon 日志静默，不打印 payload。
- **Live 采集**：`av_bridge.live`（新）只读本机 payload 文件或 stdin，复用 `adapters.py` / `snapshot.py` 生成合法 v2 快照写入 `bridge/out/`；不联网、不读凭证、没有输入时失败而非伪造 live，详见 §3。
- **不伪造官方数据**：`bridge/out` 下缺失或损坏快照时返回 503；daemon 不会自动把 `../mock/` 复制为 live 数据。若读取到 `demo:true` / `source:"demo"` 的样例，摘要标 `fixture: true`，响应头标 `X-Token-Dial-Fixture: true`（payload 本身仍是 `demo:true/source:"demo"`，不修改原文）。测试可使用 mock 夹具，但不进入默认输出目录。
- **与设备的关系（当前阶段）**：本 daemon 目前**只服务本地 HTTP 查询**，不直接连接设备、不操作 USB/TCP、不执行设备指令，也不实现配对/ack/heartbeat 透传。设备实时推送由独立桥接工具 `av_bridge.push_device` 通过官方 `mosaico.py iris rpc 0x2001 1 --payload-hex ...` 完成（见 §3.5）；daemon 本身仍不触碰设备、`homing/`、`desk_clock/` 或固件。
- **OpenCode 分层边界（D12）**：
  - **官方额度（official）**：OpenCode Go / Console 用量来自 `GET /api/experimental/usage/limits`（本机服务）或 `GET https://opencode.ai/inference/go/v1/usage`（API key 只留 Host）；归一化为 `rolling → 5H (300m)`、`weekly → WK (10080m)`、`monthly → 30D/extra_monthly (43200m)`，`raw_source="opencode_go.usage"`。未订阅/未登录/401/403/429/字段缺失时**不产生官方窗口，不伪造成 0%**，由 adapters 决定缺窗或不可用，daemon 不补数据。
  - **本地统计（仅估算）**：`opencode stats --json` / 本地会话数据只表示本机会话 tokens/费用，只能以 `source="local_estimate"` / `raw_source="opencode_stats.local_estimate"` 出现在 LEDGER/估算视图，不进入主环、ETA、告警、主窗口选择或 Runway Log 剩余%结论。daemon 只透传已归一化快照，不把估算换算为剩余额度。

## 2. 归一化快照与 S4 集成

约定由 S4 适配器 CLI 生成归一化快照（文件名固定）：

```text
bridge/out/snapshot_claude.json
bridge/out/snapshot_codex.json
bridge/out/snapshot_opencode.json
```

样例命令：

```bash
# 在 token_dial 根目录（需让 bridge 可被 Python 导入，例如 PYTHONPATH=bridge）
python -m av_bridge.adapters --source all --out bridge/out

# 等价：在 bridge/ 目录
python -m av_bridge.adapters --source all --out out
```

兼容策略（S4 尚未就绪或上游失败时）：

- daemon 启动（或 `--once`）时，如果 `--refresh` 被指定，或三个快照文件有缺失，会**尽力**尝试：
  1. 子进程执行 `python -m av_bridge.adapters --source all --out <out绝对路径>`（`shell=False`，输出丢弃，超时 20s，不打印上游内容）；
  2. 若 CLI 不可用/失败，尝试调用 `av_bridge.adapters.collect_snapshot`（仅在签名可安全匹配时；结果需为包含 `schema_version` 与 `windows` 的 dict 才写入，原子替换文件）。
- 任何失败都不会清理或覆盖已有快照、不会写入假数据；已存在文件照常提供服务。缺文件请求返回 `503 {"error":"snapshot_unavailable","source":"<source>"}`，无效 JSON 返回 `503 {"error":"snapshot_invalid","source":"<source>"}`。
- 默认输出目录是包旁边的 `bridge/out`（绝对路径由代码解析，与 cwd 无关）；也可用 `--out` 覆盖。每次 HTTP 请求重新读取文件，因此 S4 更新快照后无需重启 daemon。

## 3. Live 真实数据采集（`av_bridge.live`）

`av_bridge.live` 只读采集本机文件或标准输入，输出与 daemon 相同的 `snapshot_<source>.json`（复用 `av_bridge.adapters` / `snapshot.py` 的白名单与 v2 schema）。**不联网、不读取/打印/存储任何凭证、不访问设备**；无输入时 live 失败退出，绝不回退到样例或伪造窗口。

### 3.1 输入文件名约定（`--input-dir DIR`）

| source | 约定文件名 | 内容 | 失败/边界 |
| --- | --- | --- | --- |
| `claude` | `claude_statusline.json` | Claude Code statusline JSON：`rate_limits.five_hour` / `rate_limits.seven_day` | 缺失/坏 JSON/缺字段/error 包络 → 非零退出且不写文件；无 `rate_limits` → `no_official_data` |
| `codex` | `codex_rollout.jsonl` | Codex rollout JSONL：逐行解析，取最新有效 `token_count` / `rate_limits` 记录 | 忽略坏行/非 rate_limit 事件；空/无效/缺字段 → 无输出或报错，不造数 |
| `opencode` | `opencode_go_usage.json` | OpenCode Go 官方 usage JSON：`usage.{rolling,weekly,monthly}` 或 `go.{rolling,weekly,monthly}` | 401/403/429/error/缺字段 → 报错不写文件；`opencode stats` 结构 → `local_estimate_only` 拒绝，绝不产出官方 snapshot |
| `opencode`（仅估算） | `opencode_stats.json` | `opencode stats --json` 输出 | 仅由 `collect_opencode_local_estimate()` 读取，返回 `source:"local_estimate"` / `raw_source:"opencode_stats.local_estimate"` 的 LEDGER 估算，无窗口/剩余%/主窗口；不作为官方输入 |

- `--input FILE` 可显式指定单源文件；`--stdin` 从标准输入读 JSON（或 Codex JSONL），与 `--input-dir`/`--input` 互斥；`--source all --stdin` 会从单个 payload 推断来源。
- `observed_at` 优先取 payload 自身时间戳（如 Codex rollout `timestamp`、payload `observed_at`）；文件输入无时间戳时回退文件 mtime，stdin 无时间戳时回退当前时间（沿用 adapters 行为）；不会在重发时刷新。
- `snapshot_id` 由内容与 `observed_at` 稳定生成；CLI 写入已有 `out/snapshot_<source>.json` 时自动取 `现有 sequence + 1`（首次 live 为 1；sample 保留夹具序号或现有+1），避免设备丢弃低序号帧。
- 预构建的 v2 快照/夹具（`schema_version:2` + `windows`）会被 live 模式拒绝（`prebuilt_snapshot`），避免把 mock 样例冒充 live 输入。

### 3.2 模式：live / sample / allow-sample

- **live（默认）**：只读真实输入。缺失文件、坏 JSON、缺字段、401/429 等均以固定错误码写入 stderr 并返回非零；不写伪造文件，失败时保留 `out/` 中已有有效快照。`--source all` 部分成功时写入有效来源，但只要任一失败仍返回非零。
- **sample（`--sample` 或 `mode="sample"`）**：显式读取 `mock/snapshot_*` 夹具并重建为**合法 schema v2 的 demo 夹具**（`demo:true`、`source:"demo"`、`state:"demo"`、`raw_source:"host_demo_fixture"`、`isolated_cache_key`、`alerts:{enabled:false,reason:"demo"}`、每个窗口 `source:"demo"`）。daemon 的 `_is_fixture` 会识别并返回 `fixture: true` / 响应头 `X-Token-Dial-Fixture: true`，不冒充 live。
- **`--allow-sample`**：仅在该显式开关下，live 失败的来源逐个回退到上述 demo 标注样例（stderr 打印固定错误码与 `fallback` 说明）；live 成功的来源仍为 official。未给该开关时永不回退样例。

### 3.3 示例命令与 Python API（在 `bridge/` 目录或 `PYTHONPATH=bridge`）

```bash
# 输入目录放置 claude_statusline.json / codex_rollout.jsonl / opencode_go_usage.json
python -m av_bridge.live --source all --input-dir /path/to/inputs --out bridge/out

# 单源 stdin（JSON / JSONL）
python -m av_bridge.live --source claude --stdin --out bridge/out < claude_statusline.json
python -m av_bridge.live --source codex --stdin --out bridge/out < codex_rollout.jsonl

# 显式样例（demo 标注，不冒充 live）
python -m av_bridge.live --source all --sample --out bridge/out

# 显式允许失败来源回退样例（仅失败来源标 fixture/demo）
python -m av_bridge.live --source all --allow-sample --input-dir /path/to/inputs --out bridge/out
```

```python
from av_bridge.live import collect_live_snapshot, collect_opencode_local_estimate

snap = collect_live_snapshot("claude", input_dir="inputs")      # mode="live"
sample = collect_live_snapshot("codex", mode="sample")          # demo 标注夹具
estimate = collect_opencode_local_estimate(input_dir="inputs")  # 仅 LEDGER 估算
```

### 3.4 信任边界与 daemon 集成

- 凭证只留在主机既有工具中；live 采集器只读取用户显式复制的 payload 文件/stdin，**不读取环境变量/凭证文件，不联网**，只转发 adapters 白名单字段；错误信息只含固定错误码（不含原始 payload、路径、token、邮箱、prompt）。
- OpenCode 分层保持 D12：只有官方 Go usage 才产生 `provider="opencode"` 官方窗口；`opencode stats --json` 只进 `opencode_local_estimate`，绝不产生官方 snapshot/剩余%。
- live 输出直接写 daemon 的 `bridge/out/snapshot_<source>.json`；daemon 每次 HTTP 请求重新读取文件，**无需重启**。注意 daemon 自带的 `--refresh`/缺文件启动刷新仍走 `av_bridge.adapters`（原有行为，本次未改）；真实数据采集请在启动/刷新前运行 `av_bridge.live` 写入同一输出目录。live 的 sample 输出带 `demo:true` / `source:"demo"`，与 daemon 的 fixture 检测一致。

### 3.5 Host → 设备实时推送（`av_bridge.push_device`，Token Dial v0.6）

链路：`av_bridge.live` 写入 `bridge/out/snapshot_<source>.json`（或 daemon 读取同一目录）→ `av_bridge.push_device` 打包 64 字节 little-endian `AVL1` 包 → 官方 workspace CLI `python mosaico.py iris rpc 0x2001 1 --payload-hex <128 hex> --project projects/token_dial [--device-id ID] --json` → 设备 ESP-Iris service `0x2001` method `1` → `av_live` 校验/接收 → runtime 顶栏显示 `● LIVE`。超过 15 s（`AV_LIVE_STALE_TICKS=450 @30Hz`）无新包时设备自动退回内置 `● DEMO`；心跳建议每 ~2 s 一包（默认 `--interval 2`）。

- **包布局**严格对应 `components/app_game_runtime/av_live.h` 的 `av_live_packet_t`（64 B，`_Static_assert`）：
  - magic `AVL1`、version=1、provider（`claude_code→0` / `codex→1` / `opencode→2`；`local_jsonl`/未知报错）、phase（`normal→0, pace→1, warn80→2, crit95→3, over→4, stale→5, offline→6, demo→8`；`unpaired=7` 不来自 host snapshot）、flags：bit0=1（LIVE）；bit1=`0x0002` 表示携带本机日内秒 `LOCAL_SECOND`；bits2..10（9 bits）=`(sec>>8)&0x1FF`；bits11..15 必须为 0；`reserved0`=低 8 位 `sec&0xFF`（`sec` 0..86399，17 bit）。编码 `flags = 0x0003 | (((sec>>8)&0x1FF)<<2)`（即 bit0|bit1|高 9 位左移 2），解码 `sec = (((flags>>2)&0x1FF)<<8)|reserved0`。`pack_snapshot(..., local_second_of_day=None)` 默认把 snapshot `observed_at` 转换到**本机时区**取 `hour*3600+min*60+sec` 写入；显式参数 `<0` / `>86399` / 非 int 抛 `PacketValueError`。合法样例 `sec=73852(0x1207C)` → `flags=0x0483`（含 bit0 LIVE；若不含 LIVE 为 0x0482，固件 `live_validate` 要求 bit0=1 故实际包必须 0x0483）、`reserved0=0x7C`。`unpack_packet` 返回 `observed_second_of_day`（旧包 bit1=0 时 `-1`）；marker 置位但 `sec>86399` 或 bits11..15 非 0 抛 `PacketValueError("invalid_local_second")`。
  - `hero_left_pct` = 主窗口（`master_window_id`）剩余 `round(100-used_pct)`（窗口带 `left_pct` 时优先），clamp 0..100；无窗口/无主窗口→`-1`。`week_left_pct` = `role=weekly`（或 `seven_day`）窗口剩余，缺→`0`。`eta_minutes` = `pace.eta_minutes`，缺/负→`-1`。`overage_pct` = 顶层字段 clamp 0..100。`age_minutes=0`（设备按接收 tick 自行计算 age）。
  - `reset_seconds` = 主窗口 `resets_at - observed_at`（>=0，缺失/已过期→0）；`battery_soc` 默认 `82`（snapshot 无该字段时）；`reset_clock` = 主窗口 `resets_at` 按 `utc_offset_minutes` 格式化的本地 `HH:MM`（缺 `--:--`）；`week_reset_clock` = weekly 窗口紧凑倒计时 `3d03h` / `MON 00:00`（缺 `--:--`，v0.7 起紧凑格式）；两字符串 ASCII、NUL 补齐（8/16 字节）。
  - `sequence`（uint32 小端）、`observed_unix`（uint32 小端；`pack_snapshot` 未指定时取 snapshot `observed_at` 的 Unix 秒；CLI 每包刷新为当前 Host 时间）。
  - `reserved[6]`（偏移 58..63，**v0.8 扩展；包仍为 64 B / version=1 / 字段偏移不变**；旧 v0.6 包 reserved 全 0 按旧格式兼容）：
    - `reserved[0]` = `extra_left_pct`：30D/extra 剩余 `round(100-used_pct)`（带 `left_pct` 时优先）clamp 0..100；`0xFF` = 无 extra。
    - `reserved[1]` = `0x80` 扩展标记；**所有新包都写 `0x80`**（即使无 extra）。旧包为 `0x00`/其它值 → 无 extra、week_reset=0。
    - `reserved[2..3]` = `extra_reset_hours`（uint16 小端）：extra 窗口 `resets_at - observed_at` 秒数取 floor hours（`>=0`，clamp 65535）；无 extra → `0`。
    - `reserved[4..5]` = `week_reset_hours`（uint16 小端）：weekly 窗口 `resets_at - observed_at` 秒数取 floor hours（`>=0`，clamp 65535）；无 weekly/无 `resets_at` → `0`。
    - extra 窗口识别：`role=="extra"` 或 `id=="extra_monthly"`（OpenCode mock 有，Claude/Codex mock 无）。`unpack_packet` 保留 `reserved_hex`，并返回 `has_extra`、`extra_left_pct`（无=-1）、`extra_reset_hours`、`week_reset_hours`；旧包解码为 `has_extra=false, extra_left_pct=-1, extra_reset_hours=0, week_reset_hours=0`。固件 `av_live.c` 对 `marker==0x80` 且 `extra_left_pct != 0xFF` 但 `>100` 的包以拒绝状态 `0x01` 拒绝且不提交。
- **快照读取**：默认读取 `bridge/out/snapshot_<source>.json`；`--input-dir DIR` 覆盖目录；`--file PATH` 读取任意合法 v2 snapshot 且不回退。默认路径缺失时回退 `mock/snapshot_*`（claude→`snapshot_claude_normal.json`、codex→`snapshot_codex_pace.json`、opencode→`snapshot_opencode_normal.json`）并在结果标记 `sample: true` / `origin: "mock"`；`--no-sample` 禁止回退。加载时校验基本 schema v2（`schema_version=2`、`protocol_version="2.0"`、provider/state/windows/master_window_id/pace 等），缺失/非法 JSON/schema 抛 `ValueError`（CLI 非零退出）。
- **CLI 示例**（在 `bridge/` 目录或设置 `PYTHONPATH=bridge`）：

```bash
# 1) 采集真实 live 快照到 bridge/out（或运行 daemon 提供只读 HTTP）
python -m av_bridge.live --source claude --input-dir <dir> --out out

# 2) 干跑：只打印 128 hex（64 B），不调用设备
python -m av_bridge.push_device --source claude --dry-run --hex

# 3) 实推一次（默认 --once；workspace 默认 ../agent_vane_ws，可用 --workspace 覆盖）
python -m av_bridge.push_device --source claude --project projects/token_dial --device-id <id>

# 4) 心跳保持 LIVE：--repeat 0 持续发送直到 Ctrl-C（默认 --interval 2s < 15s 超时）
python -m av_bridge.push_device --source claude --repeat 0 --interval 2 --device-id <id>

# 5) 重复 N 次 / JSON（每包一行）/ 指定文件
python -m av_bridge.push_device --source codex --file ../mock/snapshot_codex_pace.json --repeat 3 --interval 2 --json
```

- **行为细节**：重复发送时每包 `sequence` 从 snapshot `sequence` 起逐包 +1、`observed_unix` 刷新；`--dry-run` 绝不启动 `mosaico.py`；实际发送使用 `sys.executable` 运行 `<workspace>/mosaico.py`（子进程超时/非零退出/非法响应均非零退出且不崩溃、不打印凭据）；`--hex` 每包仅输出一行小写 128 hex，`--json` 每包输出一行 JSON（`ok/dry_run/sent/source/sample/origin/snapshot_path/hex/fields/send`），二者互斥；`Ctrl-C` 干净退出（0）。Python API：`pack_snapshot(snapshot, *, sequence, observed_unix=None)`、`unpack_packet(packet)`、`load_live_snapshot(source, path=None, input_dir=None, sample=True) -> LoadedSnapshot`、`build_rpc_command(...)`、`send_rpc(...)`（也可从 `av_bridge` 惰性导入）。
- **说明**：设备侧需 v0.6 固件（注册 ESP-Iris `0x2001/1` handler 与 `av_live`）；v0.5 及更早固件不识别该 RPC。Host 侧无需 daemon 即可推送；daemon 只提供本地 HTTP 只读查询。同一 `--file` 重新运行时起始 `sequence` 同值，设备会拒绝非递增序号；实时使用请用 `av_bridge.live` 递增输出或 `--repeat` 心跳。

### 3.6 OpenCode 官方额度采集（`av_bridge.opencode_live`，v0.7）

`av_bridge.opencode_live` 是 OC1 实现的本机真实 OpenCode Go 官方额度采集器：读取 Host 凭证 → `GET https://opencode.ai/inference/go/v1/usage`（官方文档 `/console/go` 的 usage endpoint，Bearer API key）→ 归一化 v2 快照写入 `snapshot_opencode.json`。响应支持 D12 `{"usage": {"rolling", "weekly", "monthly"}}`（`status`、`percent`=used、`resetsAt` ISO）与本地 OpenAPI `{"go": {"rolling": {"percent", "limited", "resetsAt": epoch_ms}, ...}}`；`rolling → five_hour/5H/primary/300`、`weekly → seven_day/WK/weekly/10080`、`monthly → extra_monthly/30D/extra/43200`，`rate-limited`/`limited` → `blocked=true` 且保留原 `used_pct`，`state` 由 `snapshot.py` 派生（`provider="opencode"`、`source="official"`、`raw_source="opencode_go.usage"`）。三个 meter 任一缺失、错误包络、401/403/420/429、超时、坏 JSON、stats 结构或预构建快照均报固定错误码且不写文件；失败保留已有快照不覆盖，绝不伪造 0% 或把 `opencode stats --json` 当官方额度。

- **凭证（仅 Host 只读，不打印/不写日志/不进快照）**：默认读取 `~/.local/share/opencode/auth.json` 的 `opencode-go` 条目字段 `key`（若文件不存在则回退 `OPENCODE_API_KEY` 环境变量）；可用 `--auth-file FILE`、`--token-env NAME`、`--cookie-env NAME`、`--cookie-file FILE`（Cookie 头值或 `{"cookie": "..."}`）显式覆盖；任一显式覆盖存在时不读取默认凭证文件。显式凭据仅放进请求头；重定向拒绝、超时上限 120s（默认 6s）、仅允许回环地址使用明文 HTTP、HTTPS 证书校验保持默认。
- **CLI**（`bridge/` 目录或 `PYTHONPATH=bridge`）：

```bash
# 真实采集（默认读取本机 auth.json）
python -m av_bridge.opencode_live --out out --json

# 只读探测/测试 mock 端点（覆盖 base URL 或完整 endpoint；可指定临时 auth/cookie）
python -m av_bridge.opencode_live --out out --base-url http://127.0.0.1:PORT --auth-file /tmp/auth.json --json
python -m av_bridge.opencode_live --out out --endpoint http://127.0.0.1:PORT/api/experimental/usage/limits --cookie-env MY_COOKIE --json
python -m av_bridge.opencode_live --out out --token-env MY_TOKEN --timeout 4

# 显式样例（读 mock 夹具，标 demo/fixture；不联网、不读凭证、永不冒充 official）
python -m av_bridge.opencode_live --out out --sample
```

- 成功写 `DIR/snapshot_opencode.json`（`--out` 默认 `bridge/out`），已有文件时自动 `sequence+1`；失败 exit 非 0，stdout/stderr 仅含固定错误码/HTTP 状态（如 `missing_credentials/invalid_auth_file/unauthorized/forbidden/rate_limited/http_500/timeout/network_error/invalid_json/missing_fields/no_official_data/local_estimate_only/prebuilt_snapshot/insecure_endpoint/write_failed`），`--json` 输出单行固定字段 JSON（成功 `ok/provider/state/sequence/sample/file`，失败 `{"ok":false,"error":"<code>"}`）。`--sample` 输出 `demo:true`、`source:"demo"`、`raw_source:"host_demo_fixture"`、`state:"demo"`。
- **Python API（供 OC2 心跳服务调用）**：

```python
from av_bridge.opencode_live import (
    collect_opencode_official,  # 真实官方快照 dict；失败抛 OpenCodeLiveError(code)
    collect_to_out_dir,          # (out_dir, **kwargs) -> (True, snapshot) | (False, code_str)
    collect_local_estimate,      # 复用 live.collect_opencode_local_estimate；仅 LEDGER 估算
    collect_opencode_sample,     # 显式 demo 夹具
)

ok, result = collect_to_out_dir(out_dir)                 # 真实；失败不写文件、不抛敏感异常
ok, snap = collect_to_out_dir(out_dir, sample=True)      # 显式 demo 样例
estimate = collect_local_estimate(input_dir=inputs)      # 永远不进官方快照/窗口/master
```

- **stats 隔离**：`opencode stats --json` 只能经 `collect_local_estimate()`（返回 `source="local_estimate"`、`raw_source="opencode_stats.local_estimate"`，无 `windows`/`master_window_id`/remaining%），不得进入官方快照、L1 主环、ETA、告警或 Runway Log。

### 3.7 常驻心跳推送服务（`av_bridge.push_service`，Token Dial v0.7）

`push_service` 把“采集真实快照 → 64 B `AVL1` 打包 → `mosaico.py iris rpc 0x2001 1` 发送”做成常驻心跳（默认每 4 s 一包，小于设备 15 s freshness），让设备持续显示 `● LIVE`。停止服务后约 15 s 无新包，设备自动退回内置 `● DEMO`，这是正常安全回退，不是故障。

**常驻运行（前台，`bridge/` 目录或 `PYTHONPATH=bridge`）**：

```powershell
cd D:\Mosaico\token_dial\bridge
python -m av_bridge.push_service --source opencode --interval 4 --project projects/token_dial --workspace D:\Mosaico\agent_vane_ws --device-id <id>
```

- 默认 `--source opencode`：每轮优先调用 `av_bridge.opencode_live.collect_to_out_dir(<out>)`（兼容不同签名/返回值，读取 `out/snapshot_opencode.json` 并校验 v2 schema）；模块不可用或抛异常时回退子进程 `python -m av_bridge.opencode_live --out <out>`（默认 `--collect-timeout` 6 s）。采集失败只记录固定错误码/简短错误并跳过本轮，**不推送假官方数据、不读旧快照冒充本轮结果**；仅在显式 `--allow-sample` 时回退到 demo 标注样例并写 `sample=true`（默认关闭）。`--source claude|codex` 用 `--file PATH` 读合法 v2 快照（供测试/手动），或经 `--input-dir DIR`（默认 `--out` 目录）按 `av_bridge.live` 约定文件名 `claude_statusline.json` / `codex_rollout.jsonl` 调 `live.collect_live_snapshot(...)`；坏文件/缺失同样失败不造数。
- 其他参数：`--once` 只跑一轮；`--max-ticks N` 跑满 N 轮（任一轮失败最终退出码非 0）；都不给则常驻循环，单轮失败不退出、继续下一轮，`Ctrl-C` 干净退出（退出码 0）。`--out DIR` 采集输出目录（默认 `bridge/out`）、`--state-file PATH` 序号状态文件、`--json` 每轮输出一行机器可读 JSON（NDJSON，末轮带 `"final": true`）、`--timeout S` RPC 子进程超时（默认 12 s）、`--collect-timeout S` 采集超时（默认 6 s）。`--interval` 必须 `>=0` 且 `<15`（设备 freshness 上限）。
- 发送复用 `push_device.send_rpc`（`python <workspace>/mosaico.py iris rpc 0x2001 1 --payload-hex <128hex> --project ... [--device-id] --json`）。解析 `mosaico.py iris rpc --json` 的状态字节（`response.payload_base64` 解码首字节，兼容 `response.bytes[0]`）：`0x00` 接受，`0x01`（序号不递增/校验失败）或其它非 0/超时/异常记为失败；单次失败不崩循环，`--once` 失败返回非 0。控制台日志最小字段：时间、`source`、`seq`、`provider`、`state`、`hero`、`week`、`sent=ok|error`（`sample=true` 与固定错误码按需附加）；**不打印凭据、原始响应、payload hex 或采集器原始输出**。

**序号状态（跨进程/重启严格递增）**：

- 默认状态文件 `bridge/out/.push_sequence.json`（`--state-file` 可覆盖），内容 `{"sequence": N}`；写入用同目录临时文件 + `os.replace` 原子替换。每轮取 `seq = max(state 中上次值 + 1, 本进程上次值 + 1, snapshot.sequence, 当前 Unix epoch 秒)`；发送尝试后即把已取号写回 state（即使本轮失败也消耗该号，下一轮继续取更大值），设备只接受严格大于上次的序号。uint32 达到 `0xFFFFFFFF` 时记录 `sequence_exhausted` 并停止发送，**不回绕**。
- **不要随意删除 state 文件**：删除后首包序号回落到 `max(snapshot.sequence, 当前 epoch 秒)`。由于当前 epoch 秒（约 17 亿）远大于正常服务此前按 epoch 递增的序号以及快照里的小序号（约 100），通常删除后仍高于设备上次接受的序号，设备会接受；但若设备此前接受过更大的序号（例如手工推过超大 `snapshot.sequence`，或系统时钟曾到更大值），删除 state 后首包可能被设备以 `0x01` 拒绝，直到序号超过设备上次值。此时请停止服务，把 state 文件写成大于设备上次接受值的序号（或等待 epoch 超过它；设备最后序号只在 RAM 中，重启设备后也会重新接受任意合法序号），再启动服务。请保持系统时钟不回退，并确保同一 `--state-file`/同一设备只运行一个 `push_service` 实例。

**PowerShell 后台启动 / 停止示例**：

```powershell
$outDir = "D:\Mosaico\token_dial\bridge\out"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$p = Start-Process -FilePath "python" `
  -ArgumentList @(
    "-m", "av_bridge.push_service",
    "--source", "opencode",
    "--interval", "4",
    "--project", "projects/token_dial",
    "--workspace", "D:\Mosaico\agent_vane_ws",
    "--device-id", "<id>",
    "--out", $outDir
  ) `
  -WorkingDirectory "D:\Mosaico\token_dial\bridge" `
  -RedirectStandardOutput "$outDir\push_service.log" `
  -RedirectStandardError "$outDir\push_service.err.log" `
  -WindowStyle Hidden -PassThru
$p.Id | Set-Content "$outDir\push_service.pid"
# 查看日志：Get-Content "$outDir\push_service.log" -Tail 20
# 停止服务：Stop-Process -Id (Get-Content "$outDir\push_service.pid")
```

- 可选自启动：Windows「任务计划程序」新建“登录时”任务，程序填实际 `python.exe`，参数填 `-m av_bridge.push_service --source opencode --interval 4 --project projects/token_dial --workspace D:\Mosaico\agent_vane_ws --device-id <id>`，起始于 `D:\Mosaico\token_dial\bridge`（不强制安装）。停止后台服务后等 >15 s 设备回 `● DEMO`；`Get-Process`/`Stop-Process` 仅操作自己记录的 PID。
- 真实 OpenCode 采集凭证仍只留 Host（默认 `~/.local/share/opencode/auth.json` 或 `OPENCODE_API_KEY`，见 §3.6）；`opencode_live` 失败（如 `missing_credentials`/`unauthorized`/`rate_limited`/`timeout`）时服务只记录固定错误码、不泄露凭证/原始响应、不推送假数据。合入真实凭证后以 `--source opencode` 常驻即可持续 `● LIVE`；无凭证时可用 `--once --allow-sample` 自测链路（日志明确 `sample=true`，不冒充真实）。
- **陈旧归属自愈（2026-12-27）**：`--raw-rpc` 发送失败且错误码为 `http_409` / `rpc_failed` 时，`push_service` 调用 `GatewayRawRpc.has_orphaned_claim()`（读 `iris status --json`）；仅当本设备存在 `state=owned` 且 `owner_alive=false` 的声明（异常关机/被杀 Gateway 遗留）时，才经 `push_device.reconcile_device()` 执行官方 `mosaico.py iris reconcile --device-id ... --project ... --json`（Windows `CREATE_NO_WINDOW`，30 s 超时，30 s 冷却），成功后清空缓存的 Gateway URL，下一轮自动恢复；有活 owner 时不调用。`reconcile` 会启动/复用 Gateway，因此 Gateway 启动必须无窗口（见顶部修复说明）。

### 3.8 本机 Web 控制台（`av_bridge.webui`，Token Dial v0.9）

`av_bridge.webui` 是**只在本机运行**的离线 Web 控制台：查看实时快照/设备截图、远程切换设备窗口与页面、读写设备 v0.9 偏好（AVC1 24 B：accent 主题 / 30D 开关 / 默认窗口等 16 项）、启停 WebUI 自己管理的 `push_service` 子进程。完整说明、API 表、AVC1/动作协议、安全边界与故障排查见 [`../docs/local-console.md`](../docs/local-console.md)。

```powershell
cd D:\Mosaico\token_dial\bridge
python -m av_bridge.webui --project projects/token_dial --workspace D:\Mosaico\agent_vane_ws
# 可选：--port 8765 --host 127.0.0.1 --device-id <id> --out bridge/out --allow-remote --no-open
```

- **默认安全**：仅绑定 `127.0.0.1:8765`（非回环必须 `--allow-remote` 并打印无认证警告）；`--no-open` 不自动开浏览器；Ctrl-C 干净退出并只停止自己启动的子进程。页面资源全部离线（`bridge/webui/index.html` / `style.css` / `app.js`，无 CDN/外链/外部字体/`innerHTML`）；官方 `mosaico.py` 调用一律参数列表、无 shell；静态白名单防路径遍历；JSON body ≤16 KiB；所有响应 `Cache-Control: no-store`，不返回请求 header/CLI 原始输出/凭据，错误 `detail` 与服务日志尾经敏感环境变量值脱敏；请求日志静默。
- **页面功能**：深色仪器风单页（黑/碳/骨白/信号色 + accent 主题变量）。顶栏状态 pills（Device / Data LIVE·fresh·stale / Service running·external·stopped）；480 比例 SVG 令牌盘实时预览（5H/WK/30D 预览切换、环帽/指示点/进度 accent、RESET/WK/OUT/状态、`show_30d` 关闭时 30D 禁用）；设备截图按钮（真实 480 PNG 或错误态）；5H/WK/30D 窗口卡 + provider/state/source/observed/sequence/age/device 元数据；远程控制（lens 5H/WK/30D、Main/Detail PULSE·LEDGER·LOG/Hub/About）；推送服务面板（状态/PID/interval/source/owner/Start/Stop/日志尾/停服 15 s 回 DEMO 说明）；16 项自定义表单（开关/滑块步进/分段/预设 Focus·Showcase·Night/Apply·Reload·Reset defaults/当前设备值/状态错误）；活动日志。每 4 s 轮询 snapshot/service（页面隐藏降频至 15 s），表单不被轮询覆盖。
- **API 摘要**（错误统一 `{ok:false,error,message}`）：`GET /api/health`；`GET /api/snapshot`（读 `<out>/snapshot_opencode.json`，优先 out 再 `bridge/out`，裁剪字段+`age_seconds`，缺失/损坏 503 `snapshot_missing`）；`GET /api/device`（`iris device-status` 15 s 超时，裁剪 `app_version/boot_id/crash_count/firmware_mode/device_id/online`，不可用 503 `device_unavailable`）；`GET /api/prefs`（RPC `0x2001/3` 空 payload → 24 B AVC1，含 `accent_name`）；`POST /api/prefs`（全量/部分字段，当前缓存或 GET/默认合并 → 严格校验 → AVC1 → RPC `0x2001/2`；非法 400，`0x01` 拒绝 409 `rpc_rejected`）；`POST /api/remote`（`lens` 或 `screen`/`detail tab` → 4 B `[action,arg,0,0]` → RPC `0x2001/4`）；`GET /api/service` / `POST /api/service`（start interval 2–12/source opencode / stop；自己子进程 pid `webui_push_service.pid`、log `webui_push_service.log`、state `.push_sequence.json`；外部 `<out>/push_service.pid` 存活时 409 `external_service_running` 不重复启动也不停止外部进程）；`GET /api/screenshot`（`iris screenshot <out>/webui_device_screenshot.png` 30 s 超时，成功 `image/png`，失败 503 `screenshot_failed`）；未知路径/遍历 404，错误方法 405，大 body 413。
  - **v1.0 截图并发保护**：`GET /api/screenshot` 持 `device_quiet.lock`（`device_gate.py`）并对设备瞬态 `0x103` 在锁内重试最多 3 次；`GatewayRawRpc.call` / `push_device.send_rpc` 发包前等待同一把锁，避免 AgentWorker 轮询与 480×480 截图（~118 次 SCREEN READ）冲突。
- **与设备 RPC 协议**：service `0x2001`，method 2 `SET_PREFS`（24 B AVC1 请求 → 1 B `0x00/0x01`）、method 3 `GET_PREFS`（空请求 → 24 B AVC1）、method 4 `ACTION`（4 B `[action,arg,0,0]` → 1 B `0x00/0x01`）：action `1=set lens(arg 0..2)`、`2=main`、`3=detail(arg 0/1/2=PULSE/LEDGER/LOG)`、`4=hub`、`5=about`。AVC1 偏移：`0..3 "AVC1"`、`4 version=1`、`5 reserved=0`、`6 lang`、`7 large_type`、`8 reduce_motion`、`9 aod_enabled`、`10 brightness(20..100)`、`11 sound_on`、`12 sound_volume(20..100)`、`13 sound_tone(0/1)`、`14 adaptive_chime`、`15 haptics_on`、`16 haptics_strength(0/1)`、`17 dnd`、`18 face_dnd`、`19 accent_theme(0..4)`、`20 show_30d`、`21 default_lens(0..2)`、`22..23 reserved=0`。
- **运行期文件**（均位于 `<out>`，不提交）：`webui_device_screenshot.png`、`webui_push_service.pid`、`webui_push_service.log`、`.push_sequence.json`、`snapshot_opencode.json`；外部常驻服务文件为 `push_service.pid` / `push_service.log`。WebUI 不读取/不保存任何凭证；真实 OpenCode 凭证仍只留 Host（见 §3.6/§3.7）。
- **代码/文件树/测试**：后端 `av_bridge/webui.py`（可注入 `runner/rpc_sender/snapshot_loader/device_loader/popen/pid_alive/terminate_tree`，惰性导出 `ConsoleContext/create_console_server/serve_console`）；离线前端 `webui/{index.html,style.css,app.js}`；测试 `tests/test_webui.py`（72 项，临时回环端口 + 全 mock，无设备/网络/凭证）：

```powershell
cd D:\Mosaico\token_dial\bridge
python -m unittest discover -s tests        # 220 tests（v0.8 基线 148 + webui 72）
python -m unittest tests.test_webui -v
python -m av_bridge.webui --help
```

### 3.9 Agent Deck 与语音链路（v1.0 Host：`opencode_agents.py` / `agent_protocol.py` / `gateway_raw_rpc.py` / `agent_worker.py`）

- **AVL1 local-second 元数据**见 §3.5：bit1 marker、bits2..10 高 9 位、`reserved0` 低 8 位；`unpack_packet()["observed_second_of_day"]` 旧包为 `-1`。固件 `av_live.c` 已同步按同一公式校验/解码。
- **`av_bridge.opencode_agents.OpenCodeSessions`**（本机 OpenCode v2 API，Basic user=`opencode`，state 文件 `TOKEN_DIAL_OPENCODE_STATE` 或 `~/.local/state/opencode/service.json` 的 `url`/`password`，只进请求头，绝不打印/落日志/进异常，异常只有固定错误码）：
  - `list_sessions(limit=20)`：`GET /api/session` + `GET /api/session/active`，仅返回顶层会话（按 `updated_ms` 降序），规范化 `id,title,parent_id,status(running|idle),agent,model,updated_ms,directory,children_running,children_total`；`active_ids()` 返回 running 集合。
  - `interrupt(session_id)`：`POST /api/session/{id}/interrupt`；`prompt(session_id, text)`：优先 `POST /api/session/{id}/prompt`，请求体 `{"id":"msg_<uuid>","text":...}`（`id` 幂等），HTTP 失败可回退异步本机 CLI runner（可注入）；`messages(session_id, limit=3)`：`GET /api/session/{id}/message?limit=N` 仅提取文本/工具名。
  - `transcribe(wav_bytes, language='zh')`：**默认零云端调用**。优先级：1) 本机离线 Hex Qwen3-ASR CLI（发现顺序 `TOKEN_DIAL_HEX_BIN` → `PATH` 的 `hex` → `%APPDATA%\hex\versions\<版本>\hex.exe` 取最高版本 → `%LOCALAPPDATA%\Programs\Hex\hex.exe`；参数 `[hex, "transcribe", <temp.wav>, "--language", zh, "--json"]`，30 s 超时、无 shell、JSON `text` 非空、临时 WAV 在 finally 删除）；2) 本机离线 Windows SAPI zh-CN（PowerShell `System.Speech` `SpeechRecognitionEngine` + `DictationGrammar` + `SetInputToWaveFile`，UTF-8 结果文件，临时文件清理）；3) 仅当显式设置 `TOKEN_DIAL_ASR_MODEL=providerID/modelID` 才允许 `POST /api/experimental/generate/transcription`（`model:{id,providerID}`、`audio:{data:base64,mime:"audio/wav",name:"clip.wav"}`、`language`、`prompt`，取 `data.text` 非空）。全部失败抛 `TranscriptionError("transcription_failed")`。
  - `render_title_strip(title, max_w=320, h=20)` / `render_text_strip(text, max_w=320, h=20)`：懒加载 Pillow；字体优先 `msyh.ttc/simhei.ttf/...`；20px 左对齐、截断省略号、1bpp MSB-left（阈值二值化），返回 `(w,h,bytes)` 或 `None`（无 Pillow/字体/异常绝不崩）。`render_text_strip` 先折叠空白/换行，空返回 `None`。
- **协议编解码（`av_bridge.agent_protocol`，`opencode_agents` 重导出）**：`pack_agent_sync(sessions, sync_seq, updated_unix, renderer=None)` 生成 `AGS1`（≤4 个顶层会话，running 优先 + `updated_ms` 降序，状态 idle/running/attention/error → 0/1/2/3；每 entry 16 B；title bitmap 1bpp MSB-left；`sync_seq>0`；flags bit0 host_live；总长 ≤4000，超长从后向前省略 title bitmap；空会话 16 B，`sync_seq=1,updated=0x01020304` golden hex `41475331010001000100000004030201`）；`parse_poll`/`build_poll`（32 B `AGP1` 严格校验 magic/ver/reserved/count/selected）；`build_voice_status(state, strip=None)`（`AVS1` 12 B 头+可选 strip，state 0..4，flags bit0=has_strip）；`parse_voice_chunk(payload)`（`AUD1` 8 B 头 + ≤3500 B，返回 `(pcm_bytes, error_code|None)`）。
- **`av_bridge.gateway_raw_rpc.GatewayRawRpc`**：Gateway URL 优先环境变量 `TOKEN_DIAL_GATEWAY_URL`，否则 `status_runner`（默认 workspace python 执行 `mosaico.py iris status --project projects/token_dial --json`，解析 alive session `session.url` 与 `device_ids`；`device_id` 可用 `--device-id`/构造参数显式指定）。`http.client.HTTPConnection` keep-alive `POST /v2/devices/{device_id}/rpc/raw`，JSON `{service_id:0x2001, method_id, deadline_ms, payload_base64}`，header `Content-Type: application/json`、`X-Operation-ID: <uuid>`；解析 `response.payload_base64`（兼容 `payload_hex` / `bytes` / 顶层）；HTTP 非 2xx/断连关闭连接、清理缓存 URL 并重试一次；失败抛固定码 `RawRpcError`（如 `http_500`/`network_error`/`timeout`），不含 payload/响应体/凭据。
- **`av_bridge.agent_worker.AgentWorker`**：可注入 `rpc(service_id, method_id, payload, deadline_ms)->bytes`、`sessions_client`/`session_client`、`transcriber`、`prompt_sender`、`renderer`、`strip_renderer`、`now`、`logger`；`start()/stop(timeout=2)` 后台线程（异常退避不退出）+ `tick_once()` 同步测试。每 2 s 刷新会话，首次启动即使空列表也推一次 `AGS1` method 5（`sync_seq` 仅成功后递增，失败保留序号重试；仅列表/标题/状态变化推送）；每 0.2 s 轮询 method 6：`action_seq` 增长且 `action_code==1` 调 `interrupt(pushed[action_index].id)`；`voice_seq` 增长且 `voice_len>0` 时按 offset 4B LE 循环 method 7 取块（校验长度/重叠/≤3500）、拼 16k mono S16LE WAV → method 8 `state=1`（清 clip）→ transcribe → `state=2` → `prompt(pushed[poll.selected_index].id, text)` → 成功 `state=3` + `render_text_strip(text)`（无 strip 失败不影响），任何失败 `state=4`；`count=0`/映射非法直接 `state=4`；`status_snapshot()` 返回 `running,last_sync,selected,sessions,sync_seq,last_event,error,...`；日志只含事件/计数，不含文本/音频/凭据。
- **`push_service` 集成**：新增 `--agent-deck` / `--no-agent-deck`（默认 `None`）；`--source opencode` 且 `TOKEN_DIAL_AGENT_DECK` 不为 `0/false/off/no` 时启用（`--no-agent-deck` 或环境变量 `0` 关闭；其它 source 默认关闭，可显式 `--agent-deck` 开启）。`run()` 启动时尝试创建/启动 `AgentWorker`（默认注入 `GatewayRawRpc(workspace, project, python, device_id)` + `OpenCodeSessions()`）；OpenCode state 缺失或初始化异常时仅向 stderr 打印一次 `warning: agent_deck: <固定码>`（如 `state_unavailable`），推送主循环照常运行；`finally` 调 `stop(timeout=2)`（含 `--once`、`--max-ticks`、`Ctrl-C`、异常路径）。测试可注入 `agent_worker_factory` 或 patch `push_service.AgentWorker`，默认不触发真实 OpenCode/Gateway 调用。
- **测试**：`tests/test_opencode_agents.py`（会话规范化/active/children、认证不泄露、HTTP 错误码、interrupt/prompt/messages 形状、prompt/transcribe fallback、默认 Hex/SAPI 本地转写零 HTTP、opt-in 云端 body、Pillow strip 形状、AGS1/AGP1/AVS1/AUD1 golden 与边界、本地 mock HTTP server 的 Gateway keep-alive/重连/错误重试、AgentWorker 全流程与线程生命周期、push_service 开关/启动停止/失败不致命）。

---

## 4. 启动与 CLI

在 `bridge/` 目录运行（Python 3.12，标准库即可）：

```bash
python -m av_bridge --serve --port 8765
python -m av_bridge.daemon --port 8765

# 打印可用快照摘要 JSON 后退出（CI/自检）
python -m av_bridge --once
python -m av_bridge.daemon --once --out out

# 其他参数
# --host 127.0.0.1  （只接受回环地址；localhost / 127.0.0.1 / ::1）
# --port 8765       （0 表示由系统选择空闲端口）
# --out PATH        （快照目录，默认 bridge/out）
# --refresh         （启动/--once 前强制尝试调用 adapters 刷新）
```

`--serve` 可省略（未给 `--once` 时默认进入服务模式）。`python -m av_bridge` 与 `python -m av_bridge.daemon` 行为一致。

## 5. HTTP 端点（只读 GET）

所有响应带 `Cache-Control: no-store`、`Pragma: no-cache`、`X-Content-Type-Options: nosniff`。JSON 响应 `Content-Type: application/json; charset=utf-8`；不设置 CORS 头（仅本机使用）。

| 端点 | 成功响应 | 说明 |
| --- | --- | --- |
| `GET /health` | `200 {"ok":true,"service":"agent-vane-bridge","snapshots":["claude",...]}` | 服务存活；`snapshots` 为当前可读取的 source 列表 |
| `GET /snapshots` | `200 {"ok":true,"service":"agent-vane-bridge","sources":[...],"snapshots":[{source,available,snapshot_id,source_id,provider,agent_label,state,observed_at,expires_at,freshness,age_s,fixture},...]}` | 白名单摘要，不含 token/窗口/账本明细/原始 payload |
| `GET /snapshot/<source>` | `200` 归一化快照原文 | `source ∈ claude\|codex\|opencode`；`freshness` 按 `observed_at` 年龄 ≤1800s 为 `fresh`，否则 `stale`（缺失/不可解析为 `unknown`） |
| `GET /` | `200 text/html; charset=utf-8` | 简短状态页 |

错误行为：

- 未知 source / 路径遍历（`../`、`%2e%2e`、`\`、编码斜杠、多余路径段）→ `404 {"error":"unknown_source"}`；不存在路由 → `404 {"error":"not_found"}`。只按固定白名单映射文件名，不拼接用户路径。
- 合法 source 但快照不存在 → `503 {"error":"snapshot_unavailable","source":"<source>"}`；JSON 损坏 → `503 {"error":"snapshot_invalid","source":"<source>"}`。
- `POST`/`PUT`/`PATCH`/`DELETE`/`OPTIONS` 等非 GET 方法 → `405 {"error":"method_not_allowed"}` + `Allow: GET`；不支持上传/写入/凭证操作/远程指令。
- 非回环 `--host`（如 `0.0.0.0`、LAN IP）在创建服务时被拒绝（`ValueError`，CLI 返回 2）。

## 6. 测试

```bash
cd bridge
python -m unittest discover -s tests -v
```

- `tests/test_daemon.py` 使用 `unittest`、临时空目录 + 复制 `../mock/snapshot_{claude_normal,codex_pace,opencode_normal}.json`、临时回环端口 `0`，不调用真实 adapters、不触碰设备/凭证。
- 覆盖：`create_server`/`serve` 导出、`/health`、`/snapshots` 摘要白名单、三源快照 Content-Type/no-store 与原文一致性、未知源 404、缺文件 503、坏 JSON 503、路径遍历拒绝、写方法 405、demo 夹具标记、缺失输出目录不伪造数据、刷新失败不覆盖已有快照、`--once`/`python -m av_bridge`/`python -m av_bridge.daemon` 入口。
- `tests/test_live.py` 覆盖三源 live 文件/stdin 正常路径、坏 JSON/缺字段/缺失文件不造数、Codex JSONL 取最新有效记录、OpenCode `stats` 被拒且仅可进 `opencode_local_estimate`、预构建快照被拒、sample 输出 `demo:true` 且与 daemon `_is_fixture` 一致、CLI 输出文件/schema 校验/sequence 递增/失败不覆盖已有文件/凭据不泄露。
- `tests/test_push_device.py` 覆盖 64 B `AVL1` 包长度/偏移/小端字段、三份 mock 快照实际字段映射、provider/phase 映射、主窗口剩余/overage/eta/时钟（UTC+8）/sequence/observed_unix、v0.8 `reserved[6]` 扩展（extra_left_pct/0x80 marker/extra_reset_hours/week_reset_hours、无 extra=0xFF、旧包解码）、缺失与非法快照报错、`--dry-run --hex` CLI 输出可解析、mock 回退 sample 标记、monkeypatch 发送 argv（`0x2001/1` + `--payload-hex`）、重复心跳递增与 Ctrl-C、发送失败/超时非零退出，以及与 `av_live.h` `_Static_assert` 的 64 B 一致性校验。
- `tests/test_push_service.py` 覆盖跨实例/跨进程（临时假 `mosaico.py`）sequence 递增、state 原子写/损坏回落/uint32 耗尽不环绕、opencode 模块与 CLI 回退采集、`snapshot_opencode.json` 打包字段与 3 轮心跳、采集失败不推送不造数、`--allow-sample` 显式标记、claude/codex `--file`/`live` 约定输入与坏文件失败、`0x00/0x01/异常` 状态解析、失败继续/`--once`/`--max-ticks`/`--json`/`Ctrl-C`/参数校验，以及日志和 JSON 不含凭据或原始响应。
- `tests/test_webui.py` 覆盖本机 Web 控制台（见 §3.8）：AVC1 24 B 打包/解包/偏移/非法值、remote 4 B payload、CLI argv/RPC 响应提取、静态白名单与路径遍历、413/405/400、snapshot/device/prefs/remote/service/screenshot 全 API（临时端口 + 注入 fakes）、外部服务 409 保护、日志尾脱敏、敏感环境变量不泄露、CLI `--allow-remote`/`--no-open`/Ctrl-C 清理/import 不启动。
- 全部测试使用临时目录，不触碰设备、真实凭证、`bridge/out` 或网络；`jsonschema` 可用时执行完整 schema 校验。

## 7. 文件

```text
bridge/
├─ README.md                  ← 本文件
├─ av_bridge/
│  ├─ __init__.py             导出 create_server / serve / live API
│  ├─ __main__.py             python -m av_bridge 入口
│  ├─ daemon.py               本地只读 HTTP daemon 与 CLI
│  ├─ adapters.py             字段白名单适配器与 v2 快照 CLI
│  ├─ snapshot.py             v2 快照构建/校验助手
│  ├─ live.py                 本机文件/stdin 只读 live 采集 + demo 标注 sample 模式
│  ├─ opencode_live.py        OpenCode 官方 usage 实时采集（凭证安全读取/HTTP/错误码/CLI）
│  ├─ push_device.py          Host→设备 64 B AVL1 打包与 mosaico.py iris rpc 0x2001/1 推送
│  ├─ push_service.py         v0.7 常驻心跳服务（采集/单调 sequence 状态/发送/日志/--json；v1.0 集成 Agent Deck worker）
│  ├─ agent_protocol.py       v1.0 AGS1/AGP1/AVS1/AUD1 协议编解码
│  ├─ opencode_agents.py      v1.0 OpenCode 会话 API / 本地 Hex+SAPI 转写 / strip 渲染 / 协议重导出
│  ├─ gateway_raw_rpc.py      v1.0 Gateway raw RPC keep-alive HTTP 客户端
│  ├─ agent_worker.py         v1.0 Agent Deck 后台 worker（会话同步/打断/语音转写/状态）
│  └─ webui.py                v0.9 本机 Web 控制台后端（HTTP API / AVC1 / RPC / 服务管理 / CLI）
├─ webui/                     v0.9 离线前端（无外链/无 CDN/无外部字体）
│  ├─ index.html
│  ├─ style.css
│  └─ app.js
├─ out/                       运行期快照输出（默认；由 adapters/live/opencode_live 生成；.push_sequence.json 为服务序号状态，不提交）
└─ tests/
   ├─ test_daemon.py          daemon 单元测试
   ├─ test_adapters.py        adapters/snapshot 单元测试
   ├─ test_live.py            live 采集与 CLI 单元测试
   ├─ test_opencode_live.py   opencode_live 官方采集/凭证/错误码/CLI 单元测试（本地 mock HTTP）
   ├─ test_push_device.py     push_device 打包/加载/CLI/发送单元测试
   ├─ test_push_service.py    push_service 常驻心跳/sequence/采集回退/发送与日志/Agent Deck 集成单元测试
   ├─ test_opencode_agents.py v1.0 opencode_agents/agent_protocol/gateway_raw_rpc/agent_worker 单元测试
   └─ test_webui.py           v0.9 webui 后端/API/前端静态/安全/服务管理单元测试（全 mock）
```
