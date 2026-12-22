# Token Dial v0.7 · 真实 OpenCode 额度常驻上线操作手册

> 适用：Token Dial v0.7（固件 0.7.0+，ESP-Mosaico ESP32-S31 / ESP-Iris USB），主机为 Windows（PowerShell 示例；Python 命令跨平台）。
> 目标：本机 OpenCode 官方 Go 额度 → `bridge/av_bridge/opencode_live.py` → `bridge/out/snapshot_opencode.json`（schema v2）→ `bridge/av_bridge/push_service.py` 常驻心跳（默认 4 s）→ 设备持续显示 `● LIVE`。
> 相关文档：设计/审计见 `docs/polish-v0.7.md`；协议字段见 `docs/polish-v0.6.md` §3 与 `docs/bridge-protocol-v2.md`；D12 决策见 `docs/DECISIONS.md`。

下文约定（可按你的实际路径替换）：

```powershell
$repo   = "D:\Mosaico\token_dial"          # 本仓库（含 bridge/、tools/、docs/）
$bridge = Join-Path $repo "bridge"
$ws     = "D:\Mosaico\agent_vane_ws"       # 含 mosaico.py 的 workspace
$dev    = "4553502d49524953010030eda0f4609e" # 目标设备 id（可选；单设备可省略 --device-id）
```

---

## 1. 为什么设备曾显示 `● DEMO`

这是 v0.6 的**安全默认**，不是故障：

1. 设备端 live 数据只有 **15 秒新鲜度**：`av_live_get_view()` 判定 `(tick - rx_tick) <= 450`（450 ticks ÷ 30 Hz = 15 s）；超过 15 s 没有新的合法包，立即回退内置 DEMO 样例并显示 `● DEMO`（青色）。
2. v0.6 只有单次推送 `push_device --once`（或 QA 临时 `--repeat`）：推一包只续 15 s，之后没有进程续包，所以 15 s 后必然回到 `● DEMO`（`evidence/firmware/v0.6/device/live_expired_demo.png` 记录了这一行为）。
3. 重复手动 `--once` 也不可靠：设备要求 `sequence` **严格递增**（`>`），每次独立 `push_device --once` 都从 snapshot 里的同一个 `sequence` 起算，第二次会被设备拒绝（状态字节 `0x01`）。
4. v0.6 没有真实 OpenCode 官方额度采集：`bridge/out/snapshot_opencode.json` 只是 mock 样例副本；`av_bridge.live` 只读本机 payload 文件/stdin，不联网、不读凭证。

v0.7 的解决方式：**常驻心跳服务** `push_service --source opencode --interval 4`，每 4 秒（≪15 s）采集一次真实官方 usage、打包 64 B `AVL1` 包并推送；`sequence` 跨进程/重启单调递增（状态文件 `bridge/out/.push_sequence.json`）；采集失败不推假数据。只要服务在跑且设备 USB 在线，设备就持续 `● LIVE`。

---

## 2. 前置条件：本机 OpenCode 登录与官方 Go 额度凭证

> **安全红线**：本手册不包含、也不要写入任何真实 token / cookie / API key / 邮箱。不要把 `auth.json`、环境变量值、`Cookie` 头、完整请求/响应贴到终端记录、截图、issue 或 git。

### 2.1 确认本机 OpenCode 已登录并具备 Go 额度

- 通过 OpenCode CLI 登录/检查（只读，不要打印凭证内容）：
  ```powershell
  opencode --version
  opencode auth list        # 若本机版本支持：查看已登录 provider（如 opencode-go），不要导出/打印 key
  # 若未登录或需要重新登录：
  opencode auth login
  ```
- 凭证**可能**的位置（只读；实际以本机安装为准）：
  - 默认 auth 文件：`%USERPROFILE%\.local\share\opencode\auth.json`（即 `C:\Users\<用户名>\.local\share\opencode\auth.json`）。`opencode_live.py` 读取其中 `opencode-go`（或 `opencode`）条目下的 `key`（也兼容 `api_key`/`token`/`access_token`/`access` 字段）。
  - 环境变量回退：`OPENCODE_API_KEY`（仅当默认 auth 文件不存在时使用）。
  - 本地 OpenCode 服务（可选）：`GET http://127.0.0.1:<port>/api/experimental/usage/limits`，用 Cookie 认证；`opencode_live.py` 支持 `--cookie-file FILE` / `--cookie-env NAME` 提供 Cookie（明文 http 只允许 `127.0.0.1`/`localhost`/`::1`）。
- 只检查文件是否存在/字段名（**不要 `Get-Content` 整个文件**）：
  ```powershell
  $auth = Join-Path $env:USERPROFILE ".local\share\opencode\auth.json"
  Test-Path $auth
  if (Test-Path $auth) {
    python -c "import json,os; d=json.load(open(os.path.expanduser('~/.local/share/opencode/auth.json'),encoding='utf-8')); print('providers:', [k for k in d.keys() if k in ('opencode-go','opencode')])"
  }
  ```
  只输出 provider 名称列表，不输出任何值。
- 官方 Go 额度来源：`GET https://opencode.ai/inference/go/v1/usage`，请求头 `Authorization: Bearer <key>`（key 只留主机）。返回 `usage.rolling/weekly/monthly`（`percent` 是**已用 %**、`status`、`resetsAt`）或本地 OpenAPI 的 `go.{rolling,weekly,monthly}` 形态；`opencode_live.py` 要求 **rolling / weekly / monthly 三个窗口齐全**，缺任一即报 `missing_fields`，不会伪造 0%。

### 2.2 先验证真实采集是否成功（不碰设备）

在 `bridge/` 目录执行：

```powershell
cd $bridge
python -m av_bridge.opencode_live --out out --json
```

- **成功**：退出码 `0`，stdout 类似：
  ```json
  {"ok": true, "file": "snapshot_opencode.json", "provider": "opencode", "state": "normal", "sequence": 104, "sample": false}
  ```
  并原子写入 `bridge/out/snapshot_opencode.json`（`source="official"`、`raw_source="opencode_go.usage"`、`provider="opencode"`、`agent_label="OPENCODE"`、三个窗口 `five_hour`/`seven_day`/`extra_monthly`）。可用只读方式抽查关键字段（不打印任何凭证）：
  ```powershell
  python -c "import json,pathlib; d=json.loads(pathlib.Path('out/snapshot_opencode.json').read_text(encoding='utf-8')); print(d['provider'], d['source'], d['raw_source'], d['state'], d['master_window_id'], [(w['id'], w['used_pct'], w['source'], w['blocked']) for w in d['windows']])"
  ```
  期望看到 `opencode official opencode_go.usage ...` 与三个 `official` 窗口（`percent`/`used_pct` 为已用百分比；剩余 = `100 - used`）。
- **失败**：退出码 `1`，stdout `{"ok": false, "error": "<固定码>"}`，stderr `error: opencode: <固定码>`；**不写新快照、保留旧文件、不打印凭证/响应体**。常见码见 §5 故障排查表。
- 显式覆盖凭证/端点（仅用于验证或本机服务；默认不需要）：
  ```powershell
  # 指定 auth 文件（同样格式；不会回退默认文件/默认 env）
  python -m av_bridge.opencode_live --out out --auth-file "C:\path\to\auth.json" --json
  # 用环境变量里的 Bearer token / Cookie（变量名由你定；不要写出值）
  python -m av_bridge.opencode_live --out out --token-env MY_OPENCODE_TOKEN --json
  python -m av_bridge.opencode_live --out out --endpoint "http://127.0.0.1:4096/api/experimental/usage/limits" --cookie-env MY_OPENCODE_COOKIE --json
  # 调试超时（默认 6 s）与测试用 mock 端点（明文 http 仅允许 loopback）
  python -m av_bridge.opencode_live --out out --timeout 10 --base-url "http://127.0.0.1:PORT" --auth-file "C:\temp\auth.json" --json
  ```
  > 注意：`push_service` 调 `opencode_live.collect_to_out_dir()` 时不转发 `--auth-file`/`--token-env`/`--cookie-*` 参数。常驻服务使用**默认凭证解析**：`%USERPROFILE%\.local\share\opencode\auth.json`，或环境变量 `OPENCODE_API_KEY`（在启动服务的同一会话/任务环境中设置）。若你的凭证在别处，请让默认 auth 文件就位，或在启动 `push_service` 前设置 `OPENCODE_API_KEY`。

### 2.3 `opencode stats --json` 只是本地估算（绝不当官方额度）

- `opencode stats --json` 表示本机会话 tokens/费用估算，**不是** Go 订阅剩余额度；它只通过 `opencode_live.collect_local_estimate()` 进入 LEDGER/费用视图（`source="local_estimate"`、`raw_source="opencode_stats.local_estimate"`，无窗口/无剩余%/无主窗口）。
- 把 stats 输出当官方输入传给 `live.py`/`opencode_live.py` 会被拒绝（`local_estimate_only`）；它**绝不进主环、ETA、告警、主窗口或官方快照**，没有官方窗口时主屏不显示数据（不会把估算换算成剩余%）。
- 不要用 `opencode stats` 的结果手写 `snapshot_opencode.json`。

### 2.4 可选：无设备干跑打包（验证 snapshot → 64 B 包）

```powershell
cd $bridge
python -m av_bridge.push_device --source opencode --input-dir out --dry-run --json
```

只打包/打印字段，不调用设备；期望 `"dry_run": true`、`"sample": false`、`"provider_name": "opencode"`、`fields.provider == 2`、`fields.hero_left_pct` / `week_left_pct` / `eta_minutes` / `reset_clock` 合理（`hero_left_pct = 100 - master.used_pct`）。若出现 `sample: true` 或 `origin: mock`，说明没有读到 `out/snapshot_opencode.json` 而回落了 mock——先解决 §2.2。

---

## 3. 运行步骤（常驻心跳）

### 3.1 单轮实推验证（可选，确认设备在线）

```powershell
cd $bridge
python -m av_bridge.push_service --source opencode --interval 4 `
  --project projects/token_dial --workspace $ws --device-id $dev --once --json
```

- 期望：一行 JSON 含 `"ok": true`、`"sent": true`、`"status": 0`、`"sample": false`、`"sequence": <n>`、`"provider": "opencode"`、`"state": "normal|pace|..."`、`"hero_left_pct"`、`"week_left_pct"`；退出码 `0`。设备在 1–2 s 内变为 `● LIVE`。
- 失败：退出码 `1`，`"error": "<固定码>"`（如 `missing_credentials`、`unauthorized`、`rpc_failed`、`status_0x01`、`timeout`）；见 §5。**失败不会推送假数据**。

### 3.2 前台常驻（最简单，先这样验证）

```powershell
cd $bridge
python -m av_bridge.push_service --source opencode --interval 4 `
  --project projects/token_dial --workspace $ws --device-id $dev --json
```

（去掉 `--json` 即单行文本日志：`<ISO ts> source=opencode seq=... provider=opencode state=... hero=... week=... sent=ok|error [error=...]`。）

- 每 4 s 一轮：采集 → 校验/写 `out/snapshot_opencode.json` → 选严格递增 sequence → 打包 64 B `AVL1` → `mosaico.py iris rpc 0x2001 1 --payload-hex ...` → 检查响应 `0x00`。
- 每轮输出一行；`sent=ok` 表示设备接受（`0x00`）；`sent=error error=<码>` 表示本轮未接受（采集失败不推包 / RPC 失败），服务继续下一轮重试。
- `Ctrl-C` 干净退出（退出码 0）。**停止后 15 秒设备回 `● DEMO` 是正常行为**（不是崩溃）；重新启动服务后新包到达即恢复 `● LIVE`。
- 同时只运行**一个** `push_service` 实例（避免两个进程争用同一状态文件/设备）。

### 3.3 PowerShell 后台常驻（重定向日志 + PID）

```powershell
$bridge = "D:\Mosaico\token_dial\bridge"
$ws     = "D:\Mosaico\agent_vane_ws"
$dev    = "4553502d49524953010030eda0f4609e"
New-Item -ItemType Directory -Force -Path (Join-Path $bridge "out") | Out-Null

$outLog = Join-Path $bridge "out\push_service.log"
$errLog = Join-Path $bridge "out\push_service.err.log"

$p = Start-Process -FilePath "python" -ArgumentList @(
    "-m", "av_bridge.push_service",
    "--source", "opencode",
    "--interval", "4",
    "--project", "projects/token_dial",
    "--workspace", $ws,
    "--device-id", $dev
  ) -WorkingDirectory $bridge -WindowStyle Hidden `
    -RedirectStandardOutput $outLog -RedirectStandardError $errLog -PassThru

$p.Id | Set-Content (Join-Path $bridge "out\push_service.pid")
"started pid=$($p.Id)  log=$outLog"
```

查看日志 / 状态：

```powershell
Get-Content (Join-Path $bridge "out\push_service.log") -Tail 20
Get-Content (Join-Path $bridge "out\push_service.log") -Wait   # 实时跟随（Ctrl-C 退出查看，不影响服务）
Get-Content (Join-Path $bridge "out\.push_sequence.json")      # {"sequence": N} 持续递增
```

停止（只停你自己启动的 PID；不要杀 Gateway 或其他 Python 进程）：

```powershell
$pidFile = Join-Path $bridge "out\push_service.pid"
$svcPid = [int](Get-Content $pidFile)
Stop-Process -Id $svcPid
Remove-Item $pidFile
```

> 若 PID 文件丢失，可用 `Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*av_bridge.push_service*" }` 找到自己启动的进程再 `Stop-Process -Id <pid>`。**不要**停止其他客户端/工具拥有的 Gateway；设备 RPC 由官方 `mosaico.py iris rpc` 管理。

### 3.4 开机自启建议（可选，不强制）

方式 A：任务计划程序（登录时启动，需用户会话；设备 USB 在线且 Gateway 可用）：

```powershell
# 1) 把 3.3 的启动块保存为 out\start_push_service.ps1（运行期脚本，放在 bridge\out 即可）
# 2) 注册登录时任务（仅当前用户）：
$script = Join-Path $bridge "out\start_push_service.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
  -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""
$trigger  = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName "TokenDial-OpenCode-Live" -Action $action -Trigger $trigger -Settings $settings `
  -Description "Token Dial v0.7 OpenCode official usage heartbeat (push_service)"
# 手动跑一次 / 查看 / 删除：
Start-ScheduledTask -TaskName "TokenDial-OpenCode-Live"
Get-ScheduledTaskInfo -TaskName "TokenDial-OpenCode-Live"
Unregister-ScheduledTask -TaskName "TokenDial-OpenCode-Live" -Confirm:$false
```

方式 B：启动文件夹放快捷方式/脚本（`shell:startup`），内容同 `start_push_service.ps1`。

注意：
- 计划任务/启动项只在**用户登录后**运行；必须保证设备已连接 USB、官方 `mosaico.py`/Gateway 可用、且 `python` 在 PATH 中（或写绝对路径）。
- 凭证环境变量（`OPENCODE_API_KEY`）需在**任务运行的用户环境**中可见；用默认 `auth.json` 最省事。
- 启动前确认没有旧的 `push_service` 在跑（`Get-Content out\push_service.pid` / 进程检查），避免双实例。
- 设备长时间不在线时服务会持续记录 `rpc` 错误但不崩溃；设备重新上线后下一轮自动恢复 `● LIVE`（只要 ≤15 s 内持续推送）。

### 3.5 停止后 15 秒回 `● DEMO` 属正常

- 停止服务（`Ctrl-C` 或 `Stop-Process`）后不再有新包；设备在最后有效包后 **≤15 s（450 ticks @30 Hz）** 自动回退内置 DEMO 样例：顶栏 `● DEMO`（sync 青）、`CLAUDE CODE · 5H` / `64%` / `NORMAL` / `CRUISE`。
- 这是安全默认，证明“无新鲜包不显示假 LIVE”。重新启动服务后，下一包（sequence 递增）被接受，设备自动恢复 `● LIVE`，无需重启设备。
- 若停止服务后设备超过 ~16 s 仍显示 `● LIVE`，说明还有另一个推送进程/服务在续包（检查是否有重复实例或计划任务）。

### 3.6 设备上 `● LIVE` 的含义

| 显示 | 含义 | 数据来源 |
| --- | --- | --- |
| `● LIVE`（白色 `LIVE` 文字 + signal `#C7FF3A` 圆点，圆点极轻呼吸 2 s，`reduce_motion` 时静止） | 设备在 **≤15 s 内**收到并接受了一个合法 `AVL1` 包（`sequence` 严格递增、64 B 校验通过），当前主视图来自该包 | 官方 OpenCode Go usage（`source=official`、`raw_source=opencode_go.usage`）经 `opencode_live` → `push_service` 推送；真实数值取决于你的账号，非目标图固定数字 |
| `● DEMO`（白色 `DEMO` 文字 + sync `#4DE8FF` 圆点，静止） | 无新鲜包（开机未收到 / 停止服务 / 采集持续失败未推包 / USB 断开 / Gateway 忙 / 包被拒超时） | 固件内置 DEMO 样例表，不联网、不读凭证 |

补充：
- v0.8 起主屏横滑左依次切换 5H → WK → 30D 三个真实窗口（provider 后缀/剩余%/弧长/RESET 紧凑倒计时/指示点同步变化）；DETAIL PULSE 三张窗口卡可直接点击返回主屏并选中对应窗口；LEDGER/LOG 在 LIVE 下标注 NOT LIVE 样例，不冒充实时账本。
- 主屏 provider 行显示 `OPENCODE · 5H`；`opencode_live` 默认以 `preferred_master_window_id="five_hour"` 固定主环窗口（除非某窗口已超限/被限流会被优先抢占），hero 数字为 5H 已用百分比的补数（`100 - used_pct`），周行始终展示 weekly 窗口剩余；真实官方快照的 5H / 周 / 月三个窗口均保留在 snapshot 中。目标图 `62% / WK 70%` 是 mock 样例示意。
- 顶栏 `● LIVE` 只代表“有新鲜包”，**不代表**一定来自真实账号：日常运行不要用 `--allow-sample`；验证真实数据请看日志 `sample=false` 且 `snapshot_opencode.json` 的 `source=official` / `raw_source=opencode_go.usage`（详见 §5 与 `docs/polish-v0.7.md` §7.9）。

---

## 4. 验证命令（设备验收 / 证据）

1. **无设备自检**（不碰设备/凭证；验证脚本与契约）：
   ```powershell
   cd $repo
   python tools/qa_v07.py --self-test
   ```
2. **真实采集自检**（不碰设备）：
   ```powershell
   cd $bridge
   python -m av_bridge.opencode_live --out out --json
   # 检查 $LASTEXITCODE == 0、sample == false、snapshot source == official
   ```
3. **设备 QA（整合刷机后由 OC4/主代理执行）**：
   ```powershell
   cd $repo
   python tools/qa_v07.py --device --quick --tag final
   # 或完整流程：python tools/qa_v07.py --device --tag final
   # 参数以 python tools/qa_v07.py --help 为准
   ```
   `qa_v07.py --device` 会自动：用真实凭证采集官方快照（无凭证/失败时明确 FAIL/blocked，不伪造 PASS）→ 后台启动 `push_service` 循环 ≥20–25 s（跨 >16 s 抓 `live_opencode_t0.png` / `live_opencode_t1.png`，验证持续 `● LIVE`、`provider=OPENCODE`、数据与 mock 不同）→ 停止服务等 >15 s 抓 `after_stop_demo.png` 确认回退 `● DEMO` → 清理自己启动的 service/Gateway。证据落在 `evidence/firmware/v0.7/<tag>/`（`device_matrix.json`、`summary.md`、截图等）。
   - `--allow-sample` 仅用于**流程自测**（无真实凭证时验证链路），输出会标明 sample；不得当作真实 LIVE 验收 PASS。
4. **运行期人工核对**：
   ```powershell
   Get-Content (Join-Path $bridge "out\push_service.log") -Tail 20   # sent=ok，无 sample=true，无 error
   Get-Content (Join-Path $bridge "out\.push_sequence.json")          # sequence 递增
   ```
   设备画面：顶栏 `● LIVE` + `OPENCODE · 5H` + 数值与 `snapshot_opencode.json`/日志 `hero/week` 一致；停服 15–16 s 后变 `● DEMO`。
5. **Host 侧离线打包/自检**（可选）：
   ```powershell
   cd $bridge
   python -m av_bridge.push_device --source opencode --input-dir out --dry-run --json
   ```

---

## 5. 故障排查表

| 现象 / 错误码（`error=` 或 `opencode_live --json` 的 `error`） | 可能原因 | 检查 | 处理 |
| --- | --- | --- | --- |
| `unauthorized`（HTTP 401） | OpenCode 凭证失效/过期/复制错误；不是 Go 订阅所用账号 | `opencode auth list` 是否含 `opencode-go`；默认 auth 文件是否存在（不要打印值） | 重新 `opencode auth login` 或更新 `auth.json` / `OPENCODE_API_KEY`；再跑 §2.2 验证；服务下一轮自动重试 |
| `forbidden`（HTTP 403） | 账号无 Go 订阅/权限不足/接口拒绝 | OpenCode Console 的 Go 订阅状态；同一凭证访问 `/inference/go/v1/usage` | 开通/切换有权限的凭证；无官方窗口时设备保持 `● DEMO`，不伪造 0% |
| `rate_limited`（HTTP 420/429） | 请求过频或账号被限流 | 日志出现 `error=rate_limited`；设备 15 s 后回 DEMO | 等待限流重置（看 `resetsAt`）；不要紧循环重试（服务每 4 s 一次已很轻，必要时先停服务）；恢复后重启/等下一轮成功 |
| `network_error` / `timeout` | 无网络、DNS/代理错误、上游慢、代理拦截 | 本机能否访问 `https://opencode.ai/inference/go/v1/usage`；检查 `HTTPS_PROXY`/`HTTP_PROXY`/`ALL_PROXY`/`NO_PROXY` 环境变量 | `opencode_live` 无 `--noproxy` 参数，走 urllib 标准代理环境变量：若代理误拦，给该进程设 `NO_PROXY` 或临时清空代理变量；本地端点（`127.0.0.1`）请设 `NO_PROXY=127.0.0.1,localhost`；慢网络可 `--timeout 10`（`push_service --collect-timeout` 默认 6 s，保持 <15 s freshness，别设太大） |
| `missing_credentials` / `invalid_auth_file` | 本机没有 `~/.local/share/opencode/auth.json`、文件无 `opencode-go`/`opencode` 条目、格式坏；或设了显式覆盖参数但对应 env/文件缺失 | `Test-Path "$env:USERPROFILE\.local\share\opencode\auth.json"`；`opencode auth list` | 登录 OpenCode / 修复 auth 文件；或为启动服务的会话设置 `OPENCODE_API_KEY`（不要写进仓库/日志）；显式 `--auth-file`/`--token-env` 仅用于手动验证 |
| `missing_fields` / `no_official_data` / `invalid_json` / `invalid_payload` | 上游返回缺 rolling/weekly/monthly 任一、空数据、非 JSON 或错误包络 | §2.2 的 `--json` 错误码；上游状态 | 不写假快照；确认账号三窗口都有数据；持续失败时设备回 `● DEMO` 属正常；必要时反馈/等待上游恢复 |
| `local_estimate_only` | 把 `opencode stats --json` 或 stats 结构当成官方输入 | 输入是否来自 stats/本地估算 | 官方额度只能走 `opencode_live` 的 usage endpoint；stats 仅 `collect_local_estimate()` 用于 LEDGER，不参与主环 |
| `insecure_endpoint` / `invalid_endpoint` | `--endpoint`/`--base-url` 用了非 loopback 的明文 `http://`、带用户名密码的 URL、格式非法 | 端点 URL | 官方端点用 https；本地测试仅 `http://127.0.0.1:<port>` / `localhost`；`--endpoint` 与 `--base-url` 互斥 |
| `status_0x01`（设备拒绝） | 设备要求 `sequence` **严格大于**上次已接受值；重复/旧包被拒 | `out/.push_sequence.json` 是否递增；是否同时跑了两个 `push_service`；是否手工 `push_device --once` 用了更低/相同 seq | 只保留一个服务实例；`push_service` 每轮取 `max(state+1, in_memory+1, snapshot.seq, epoch 秒)`，失败也会推进状态；若设备此前接受过更大的手工序号（或状态文件异常），可重启设备（内存序列清零，首包任意）或提高序号；不要删状态文件后指望变小 |
| `rpc_failed` / `timeout` / `spawn_failed` / `missing_status` / `status_0x..` | 设备未连/线材问题/未上电、workspace 路径错、`mosaico.py` 不可用、Gateway 被占用或忙、device-id 不对 | `$ws\mosaico.py` 是否存在；`--device-id` 是否正确；USB 线/设备状态；官方 CLI 能否列出设备 | 重插 USB/确认设备在线；确认 `--workspace` 与 `--project projects/token_dial` 正确；**不要停止其他客户端拥有的 Gateway**，用官方 `mosaico.py` 管理/等待其释放；服务下一轮自动重试；持续失败 15 s 后设备回 DEMO |
| 设备显示 `● LIVE` 但数值像样例 / 日志有 `sample=true` | 启动时加了 `--allow-sample`，真实采集失败后回退 demo-marked 样例（设备 fresh 仍会亮 `● LIVE`） | 日志是否 `sample=true`；`snapshot_opencode.json` 是否 `source=demo` | 去掉 `--allow-sample` 重启服务；修复真实采集（§2.2）；**不要把 sample 当真实 LIVE 证据** |
| 停服后设备一直 `● LIVE`（>16 s） | 仍有另一个服务/脚本在推送 | 进程/计划任务/旧 PID；`out\push_service.log` 是否仍在增长 | 只保留一个实例；停掉多余进程（只杀自己的 PID）；不要停 Gateway |
| 服务启动即退出 / 参数报错 | `--interval >= 15` 被拒绝；`--once` 与 `--max-ticks` 同用；`--source opencode` 与 `--file` 同用；有界运行任一失败退出码 1 | 完整 stderr/错误码 | `--interval` 取 `0 <= x < 15`（默认 4）；`--once`/`--max-ticks` 二选一；`--file` 只配 `--source claude|codex` |
| `sequence_exhausted` / `state_saved=false` | 状态文件写失败（权限/磁盘）或序号耗尽（理论极少） | `bridge/out` 可写；磁盘空间；`--state-file` 路径 | 修复 `out` 目录权限/磁盘；确保 `--state-file` 可写；序号耗尽需换状态/设备重启（几乎不会发生） |
| `sequence` 状态文件丢失 | 删除/损坏 `out/.push_sequence.json` | 文件是否存在 | 服务会回退 `max(snapshot.seq, epoch 秒)`，通常远大于旧序号；若设备已接受更大序号而报 `0x01`，重启设备或等/推到更大序号 |

> 通用原则：**采集失败不推包、缺字段不造 0%、重复/旧包拒绝、15 s 无包回 DEMO、`--allow-sample` 只用于流程自测**。任何“假 LIVE/假 0%”都不是预期行为。

---

## 6. 隐私与安全边界

- **凭证只留主机**：`auth.json`（`opencode-go` key）、`OPENCODE_API_KEY`、Cookie/`--cookie-file`/`--cookie-env`/`--token-env` 仅由 `opencode_live.py` 只读读取并放进请求头；**绝不打印、不写日志、不写 snapshot、不进 64 B 包、不进 git**。错误输出只有固定码/HTTP 状态码（无响应体/头/路径/凭证）；HTTP 拒绝重定向；明文 http 仅 loopback。
- **Snapshot 白名单（schema v2）**：`provider/agent_label/source_id/source/raw_source/state/observed_at/expires_at/windows(used_pct,resets_at,label,minutes,role,source,blocked)/pace/ledger/bridge` 等；**无 token、cookie、key、邮箱、prompt、项目路径、账号 ID、原始响应**。
- **Packet 白名单（AVL1 64 B）**：仅配额数值（hero/week/eta/overage/age/reset_seconds/battery_soc）、枚举（provider/phase/flags）、ASCII 清洗文本（主重置 `HH:MM`、周倒计时 `3d03h`、回退 `--:--`）、`sequence`、`observed_unix`；无任何凭证/提示词/路径/邮箱/自由文本。
- **日志**：默认只输出 `ts/source/seq/provider/state/hero/week/sent/error`（+ `sample=true`）；`--json` 只输出固定字段 NDJSON；不记录原始采集输出/原始 RPC 响应/payload hex/路径/凭证。分享日志/截图前仍建议检查是否含账号相关数值（额度数值本身可保留，但请勿附带 `auth.json` 内容或环境变量）。
- **设备边界**：只读显示；不回写额度、不执行 Agent 操作、无 shell、无远程审批、无网络访问；仅 USB ESP-Iris RPC `0x2001/1`；`ui.live`/序列/包均为内存态，不写 NVS/`/nand`；设备不保存任何 OpenCode 凭证。
- **运行期文件**：`bridge/out/snapshot_opencode.json`、`out/.push_sequence.json`、`out/push_service*.log`、`out/push_service.pid`、`out/start_push_service.ps1` 均为本机运行期文件，不要提交到仓库/不要随证据公开未脱敏版本。
- **`opencode stats --json`**：本地估算仅 LEDGER/费用，不是官方额度；不进主环/ETA/告警/主窗口/官方快照；无官方窗口时主屏不显示数据，绝不把估算换算成剩余%。
- **不伪造**：采集失败不推包；缺字段不造 0%；`--allow-sample` 只用于流程自测且必须标明 sample；`qa_v07` 在无真实凭证/采集失败时记录 FAIL/blocked，不冒充 PASS。

---

## 7. 一页速查

```powershell
$repo = "D:\Mosaico\token_dial"; $bridge = "$repo\bridge"; $ws = "D:\Mosaico\agent_vane_ws"; $dev = "4553502d49524953010030eda0f4609e"

# 1) 验证真实官方采集（成功: ok=true, sample=false；失败: exit 1 + 固定 error）
cd $bridge; python -m av_bridge.opencode_live --out out --json

# 2) 干跑打包（不碰设备）
python -m av_bridge.push_device --source opencode --input-dir out --dry-run --json

# 3) 单轮实推（ok=true, sent=true, status=0 → 设备 LIVE）
python -m av_bridge.push_service --source opencode --interval 4 --project projects/token_dial --workspace $ws --device-id $dev --once --json

# 4) 常驻心跳（前台；Ctrl-C 干净退出；停止后 15 s 设备回 DEMO 属正常）
python -m av_bridge.push_service --source opencode --interval 4 --project projects/token_dial --workspace $ws --device-id $dev --json

# 5) 设备 QA（整合刷机后；--self-test 不碰设备）
cd $repo; python tools/qa_v07.py --self-test
python tools/qa_v07.py --device --quick --tag final
```
