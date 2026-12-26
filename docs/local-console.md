# Token Dial · 本机 Web 控制台（Local Console）

> 版本：v2.0 · 模块：`bridge/av_bridge/webui.py` + `bridge/webui/`（离线 `index.html` / `style.css` / `app.js`）
> 定位：**只在本机运行**的 Token Dial 操作台，用于查看实时快照/设备截图、远程切换设备窗口与页面、读写设备偏好（accent 主题 / 30D 开关 / 默认窗口等 16 项）、管理 WebUI 自己启动的常驻推送服务，以及查看/打断/向本机 OpenCode 会话发送 Prompt（Agents 面板）。不是云端服务，不需要外网，页面不加载任何 CDN、外部字体、外部脚本或外部请求。

## 0. v2.0 常驻运行（推荐）

- `python -m av_bridge.host_supervisor`（在 `bridge` 目录）同时管理 Web 控制台 `127.0.0.1:8791` 与常驻 `push_service`，子进程退出后自动重启；状态写入 `bridge/out/host_supervisor_state.json`、`host_supervisor.pid`、`host_supervisor.log`。
- 登录自启：`powershell -ExecutionPolicy Bypass -File bridge\scripts\register_startup.ps1` 在当前用户 Startup 目录生成 `TokenDialHost.vbs`（隐藏运行）；`-Unregister` 移除。`bridge/out/supervisor.hold` 存在时暂停重启 push_service（维护/QA 用，删除后自动恢复）。
- 以前桌面反复弹出终端窗口，是因为官方 `mosaico.py` 以 `DETACHED_PROCESS` 启动 ESP-Iris Gateway 的控制台 `python.exe`。v2.0 supervisor 强制子进程使用隐藏控制台 `python.exe` + `CREATE_NO_WINDOW`，并每 0.25 s 隐藏标题包含 `esp-mosaico\runtimes\esp-iris` 的 Gateway 终端窗口；不会隐藏用户自己的终端。
- `/api/health` 版本 `2.0`；Web 控制台截图在静默锁内完成并对瞬态 `0x103` 重试。

---

## 1. 快速开始

### 1.1 先决条件

- Python **3.12**（仅标准库，无需 `pip install`）。
- ESP-Mosaico workspace（默认 `D:\Mosaico\agent_vane_ws`，含 `mosaico.py`）与 ESP-Iris Gateway / 已连接 USB 设备（仅在调用设备相关功能时需要；页面在设备离线时也能打开并优雅提示）。
- 设备端为 **v0.9+ 固件**（`av_remote.c` 注册了 service `0x2001` 的 method 2/3/4）。旧固件仍可看快照/截图/服务，但 `/api/prefs` 与 `/api/remote` 会返回 RPC 错误。
- 真实 OpenCode 凭证只留在本机 Host（`~/.local/share/opencode/auth.json` 或启动服务的进程环境变量 `OPENCODE_API_KEY`），控制台自身**不读取、不展示、不记录**任何凭证。
- **Agents 面板**（v1.0）依赖本机 OpenCode 服务（`av_bridge.opencode_agents.OpenCodeSessions`）；服务未运行/不可达时 `/api/agents` 返回 503 `opencode_unavailable`，页面显示 `OPENCODE OFFLINE`，不影响快照/截图/控制/偏好面板。OpenCode 服务凭证由 Host 侧客户端处理，WebUI 不读取也不输出。

### 1.2 启动

在 `token_dial\bridge` 目录（或设置 `PYTHONPATH=bridge`）：

```powershell
cd D:\Mosaico\token_dial\bridge
python -m av_bridge.webui --project projects/token_dial --workspace D:\Mosaico\agent_vane_ws
```

默认绑定 `127.0.0.1:8765` 并自动打开默认浏览器；启动后打印：

```text
Token Dial local console: http://127.0.0.1:8765
```

全部参数：

```text
python -m av_bridge.webui [--port 8765] [--host 127.0.0.1]
    [--workspace D:\Mosaico\agent_vane_ws] [--project projects/token_dial]
    [--device-id ID] [--out bridge/out] [--allow-remote] [--no-open]
```

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `--port` | `8765` | 监听端口；`0` 由系统选空闲端口。端口占用时打印错误并退出 1。 |
| `--host` | `127.0.0.1` | 仅默认回环。非回环地址必须同时给 `--allow-remote`，否则打印错误并退出 2。 |
| `--workspace` | `D:\Mosaico\agent_vane_ws` | 含 `mosaico.py` 的 ESP-Mosaico workspace。 |
| `--project` | `projects/token_dial` | 透传给 `mosaico.py --project`。 |
| `--device-id` | 自动选择 | 可选，透传给 `mosaico.py --device-id`。 |
| `--out` | `bridge/out` | 快照、服务日志/pid/state、截图输出目录。 |
| `--allow-remote` | 关闭 | 允许绑定非回环地址（**无认证**，会打印警告；仅可信局域网临时使用）。 |
| `--no-open` | 关闭 | 不自动打开浏览器。 |

`Ctrl-C` 干净退出，并**只停止本次控制台自己启动的 push_service 子进程**（不会杀外部常驻服务，也不会杀 Gateway）。

> 模块导入本身不启动服务器：`import av_bridge` 不会预加载 `av_bridge.webui`；通过 `from av_bridge import create_console_server, ConsoleContext, serve_console` 惰性导出。

---

## 2. 页面功能

页面为深色仪器风单页控制台（与设备一致的黑/碳/骨白/信号色；accent 随当前设备偏好或表单本地选择变化），全部静态资源离线提供（`/`、`/style.css`、`/app.js`）。

- **顶栏状态 pills**：
  - `DEVICE`：`ONLINE / OFFLINE / CHECKING`（点击可手动刷新 `/api/device`；显示 app 版本/设备 id 摘要）。
  - `DATA`：`LIVE · Ns`（快照年龄 ≤15 s）/ `STALE · Ns` / `DEMO` / `NO DATA`。
  - `SERVICE`：`RUNNING`（WebUI 自己管理）/ `EXTERNAL`（外部常驻服务）/ `STOPPED`。
  - 顶栏 LIVE/DEMO 语义色固定（signal 绿 / sync 青），不随 accent 改变。
- **实时设备预览**：480 比例 SVG 令牌盘（刻度、270° 环、骨白进度弧、accent 环帽、provider 后缀 `OPENCODE · 5H/WK/30D`、大号剩余%、`LEFT · 剩余`、`OUT`、状态胶囊、`RESET` 倒计时、WK 分段条）；按当前 snapshot 动态渲染，可切换预览 `5H / WK / 30D`（`show_30d=false` 时 30D 禁用并回退显示）。数据缺失/陈旧时显示 `DEMO` 与占位，不伪造数值。
- **设备截图**：`Capture screenshot` 调 `/api/screenshot`（官方 `mosaico.py iris screenshot <out>/webui_device_screenshot.png --project ... [--device-id] --json`，30 s 超时），成功显示真实 480 PNG 图片，失败在状态行显示 `screenshot_failed` 等错误；按钮防重复点击，旧图不会在失败时误显示。
- **截图并发保护（v1.0）**：截图期间持有跨进程静默锁 `bridge/out/device_quiet.lock`（`bridge/av_bridge/device_gate.py`，12 s stale），`GatewayRawRpc` 与 `push_device.send_rpc` 在发包前等待，避免 `push_service` 的高频 AgentWorker 轮询让 ESP-Iris 以 `0x103` 拒绝 SCREEN 帧；若仍命中瞬态 `0x103`，在锁内最多重试 3 次（其它错误不重试、不伪装成功）。
- **窗口数据**：5H / WK / 30D 三卡（剩余 `left_pct`、已用 `used_pct`、RESET 倒计时与本地时钟、进度条）；元数据 `provider / state / source / observed / sequence / age / device`；`Refresh snapshot` 手动刷新。`show_30d=false` 或窗口缺失时 30D 卡置灰并显示说明。
- **AGENTS 面板（本机 OpenCode 会话，v1.0）**：位于 `WINDOW DATA` 下方、`REMOTE CONTROL` 上方（窄屏单列时自然位于自定义设置面板上方）。
  - 头部状态 pill：`CONNECTED · N SESSIONS`（跟随 accent 色）或 `OFFLINE`（ash/珊瑚色）；`REFRESH` 手动刷新 `/api/agents`。
  - 列表最多显示 8 条会话：状态点（`running` accent/signal、`idle` ash）+ 标题（全部 `textContent` 防注入）+ `AGENT · N SUB · UPD HH:MM` 元数据 + 目录缩写；点击行选中（高亮/`aria-pressed`）。仅 `running` 行显示 `INTERRUPT` 按钮（提交期间 disabled/`INTERRUPTING…`）；点击提交 `POST /api/agents {action:"interrupt", session_id}`，成功/失败写入活动日志并更新状态区，不展示内部异常。
  - 面板底部固定 Prompt 输入区（不属于每次重绘的列表）：显示选中会话名、`Prompt (2000 chars max)` 输入框与 `SEND PROMPT` 按钮（未选中或离线时禁用）；点击/回车提交 `POST /api/agents {action:"prompt", session_id, text}`；成功后清空输入并记录 `Prompt sent`，失败保留输入、状态区与活动日志显示错误（不记录/回显 prompt 原文或内部响应）。
  - 页面加载和每 4 s 轮询刷新列表；列表重绘不覆盖用户正在输入的 prompt；OpenCode 离线时显示 `OPENCODE OFFLINE` 空态并禁用输入，其它面板继续工作。
- **远程控制**（RPC `0x2001/4`）：窗口镜头 `5H / WK / 30D`；页面 `Main / Hub / About` 与 `Detail · PULSE / LEDGER / LOG`；结果显示 `accepted (0x00)` 或具体错误（`rpc_rejected` 等），并写入活动日志。
- **推送服务**：
  - 显示状态、PID、interval、source、owner（`webui`/`external`）与最近 ≤40 行清洗后的日志尾。
  - `interval` 2–12 s、`source=opencode`；`Start service` / `Stop service`。
  - 启动写 `<out>/webui_push_service.pid`、日志 `<out>/webui_push_service.log`、序号状态 `<out>/.push_sequence.json`；停止只终止自己管理的进程树。
  - 检测到外部常驻服务 `<out>/push_service.pid` 存活时显示 `EXTERNAL`，Start/Stop 返回 409 `external_service_running`，既不重复启动也不停止外部进程。
  - 说明文案提示：停服后约 15 s 无心跳，设备自动回退 `● DEMO`（正常行为）。
- **自定义面板（全部 16 项 prefs，AVC1 24 B）**：
  - 开关：Large type、Reduce motion、AOD、30D window、Sound、Adaptive chime、Haptics、DND、Face-down DND；Language 为 `EN / 中文` 分段。
  - 滑块 + `−/+` 步进：Brightness 20–100 step 10、Volume 20–100 step 5。
  - 分段：Tone `RELAY / SOFT`、Haptics strength `LIGHT / STANDARD`、Accent `SIGNAL / CYAN / AMBER / VIOLET / CORAL`、Default window `5H / WK / 30D`。
  - 预设 `Focus / Showcase / Night` 与 `Reset defaults` 只填入表单（不自动下发，需按 `Apply`）；`Apply` 发送全量字段到 `POST /api/prefs`，`Reload` 重新读取设备当前值。
  - 表单**不会**被 4 s 轮询覆盖；只有初始加载、`Reload`、`Apply` 成功/预设/重置时更新。显示最近一次成功/失败与错误码，以及当前设备值摘要（accent / 30D / 默认窗口 / 亮度 / 音量 / 语言）。
  - 语言字段选 `中文` 时（草稿阶段即生效，Apply 后保持），设置面板自身的标题/分组/字段提示/按钮/预设/状态行/摘要/aria-label 全部立即切换为中文，`<html lang>` 变为 `zh-CN` 并使用本地 CJK 字体栈；切回 `EN` 立即恢复英文；`Reload` 恢复设备当前语言。设备端设置界面同样由 `lang` 驱动中文。
  - accent 选择会立即更新本地预览的主题 CSS 变量；Apply 成功后以设备接受值为准。
- **活动日志**：记录初始化、刷新、截图、远程控制、Agents 刷新/打断/Prompt 发送、服务启停、偏好 Apply/Reload 的成功/失败（仅固定消息/错误码与截断后的会话标题，不含凭证、prompt 原文；使用 `textContent` 渲染，无 `innerHTML`/`eval`）。
- **轮询**：每 4 s 拉取 `/api/agents`、`/api/snapshot` 与 `/api/service`；页面隐藏时降频到 15 s，重新可见立即刷新 agents/snapshot/service；每秒仅本地刷新倒计时/年龄显示，不发请求。Agents 列表重绘不影响 Prompt 输入框的值/焦点；设备状态 `/api/device` 只在初始与手动点击时读取（避免频繁启动 CLI）。

---

## 3. API 表

所有响应带 `Cache-Control: no-store`、`Pragma: no-cache`、`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、`X-Frame-Options: DENY`；静态资源另带离线 CSP（`default-src 'self'` 等）。不设置 CORS 头。JSON 错误统一为 `{ok:false,error,message}`（可带 `detail/status/field`）。请求 JSON body 上限 16 KiB（超出 413，连接关闭）。

| 方法 | 路径 | 说明 | 成功 / 失败 |
| --- | --- | --- | --- |
| GET | `/` `/style.css` `/app.js` `/design` `/design.css` `/design.js` | 静态白名单文件；`/design` 为设计可视化页（启动动画 / 待机画面设计模拟；两项已在固件 v2.6 实装，仍为离线概念模拟，见 `docs/design-visualization.md`）；`/favicon.ico` 204。路径遍历/未知路径 404。 | 200（204/404/405） |
| GET | `/api/health` | `{ok, version:"0.9", device_id, workspace, project, now}` | 200 |
| GET | `/api/snapshot` | 读取 `<out>/snapshot_opencode.json`（其次 `bridge/out`），只返回白名单裁剪字段：`snapshot:{provider,agent_label,state,source,raw_source,master_window_id,observed_at,sequence,windows:[{id,role,label,used_pct,left_pct,resets_at}],pace,ledger?}` 与 `age_seconds` | 200；缺失/损坏 503 `snapshot_missing` |
| GET | `/api/device` | 调 `mosaico.py iris device-status --project ... [--device-id] --json`（15 s 超时），返回 `{ok:true, app_version,boot_id,crash_count,firmware_mode,device_id,online}` | 200；不可用 503 `device_unavailable` + `detail` |
| GET | `/api/agents` | 调注入/懒创建的本机 OpenCode 会话客户端 `list_sessions()`，返回 `{ok:true,connected:true,sessions:[{id,title,parent_id,status,agent,model,updated_ms,directory,children_running,children_total}]}`；白名单裁剪、字符串长度上限与敏感环境值脱敏、最多 20 条，`status` 仅 `running`/`idle` | 200（空列表也是 200）；不可用/异常/非法结果 503 `{ok:false,error:"opencode_unavailable",message:"OpenCode is not reachable"}`（不返回异常原文/凭据） |
| POST | `/api/agents` | `{action:"interrupt",session_id}` 或 `{action:"prompt",session_id,text}`；校验 `action` 枚举、`session_id` 匹配 `^[A-Za-z0-9_-]{3,80}$`、`text` 去首尾空白后非空 ≤2000 字符，调 `interrupt(session_id)` / `prompt(session_id,text)` | 200 `{ok:true}`（不返回 prompt 原文/内部响应）；非法 400 `{ok:false,error:"invalid_request",message,field?}`（`field` 为 `action`/`session_id`/`text`）；OpenCode 失败或返回 `false` 503 `opencode_unavailable` |
| GET | `/api/prefs` | RPC `0x2001/3` 空 payload → 校验 24 B `AVC1` → `{ok:true,prefs:{16 字段 + accent_name}}` | 200；RPC 错误 502 `rpc_timeout/rpc_spawn_failed/rpc_failed/rpc_invalid_response/rpc_invalid_payload` + `detail` |
| POST | `/api/prefs` | body 可为全量或部分 16 字段；先在缓存当前值（无缓存尝试 GET，失败用默认）上严格校验并合并，pack 24 B AVC1 → RPC `0x2001/2`；首字节 0x00 接受 | 200 `{ok:true,prefs}`；非法 400 `invalid_prefs`/`invalid_json`；设备拒绝 409 `rpc_rejected`；RPC 错误 502 `rpc_*` |
| POST | `/api/remote` | `{action:"lens",lens:0..2}` 或 `{action:"screen",screen:"main"\|"detail"\|"hub"\|"about",tab?:0..2}` → 4 B `[action,arg,0,0]` → RPC `0x2001/4` | 200 `{ok:true,accepted:true}`；非法 400 `invalid_action`；设备拒绝 409 `rpc_rejected`；RPC 错误 502 |
| GET | `/api/service` | `{ok, running, pid, interval, source, managed_by_webui, log_tail:[≤40 行清洗]}`；外部 `<out>/push_service.pid` 存活时 `managed_by_webui:false` | 200 |
| POST | `/api/service` | `{action:"start", interval?:2..12, source?:"opencode"}` 或 `{action:"stop"}`；只管理自己的子进程（pid `webui_push_service.pid`、日志 `webui_push_service.log`、state `.push_sequence.json`、out `<out>`） | 200 状态（stop 带 `stopped`）；外部服务存活 409 `external_service_running`；自己已在跑 409 `service_already_running`；参数非法 400 `invalid_interval/invalid_source/invalid_action`；启动失败 503 `service_start_failed` |
| GET | `/api/screenshot` | 调 `mosaico.py iris screenshot <out>/webui_device_screenshot.png --project ... [--device-id] --json`（30 s 超时），校验文件为非空 PNG 与 `capture.bytes` | 200 `image/png`；失败 503 JSON `screenshot_failed` + `detail` |

其它方法（PUT/PATCH/DELETE/OPTIONS/HEAD）返回 405 + `Allow`；已知路径用错方法同样 405。

### 3.1 远程动作 payload（RPC `0x2001` method 4，4 字节）

| 请求 | payload `[0..3]` |
| --- | --- |
| `{action:"lens", lens:0}` / `1` / `2` | `01 00 00 00` / `01 01 00 00` / `01 02 00 00` |
| `{action:"screen", screen:"main"}` | `02 00 00 00` |
| `{action:"screen", screen:"detail", tab:0\|1\|2}`（tab 缺省 0） | `03 00 00 00` / `03 01 00 00` / `03 02 00 00` |
| `{action:"screen", screen:"hub"}` | `04 00 00 00` |
| `{action:"screen", screen:"about"}` | `05 00 00 00` |

响应首字节：`0x00` 接受；`0x01`（或其它非 0）拒绝 → HTTP 409 `rpc_rejected`，`detail:"status_0x01"`。

### 3.2 AVC1 配置块（24 字节，小端；method 2 请求/响应、method 3 响应）

| 偏移 | 字段 | 范围/值 |
| --- | --- | --- |
| 0..3 | magic | `"AVC1"` |
| 4 | version | `1` |
| 5 | reserved | `0` |
| 6 | lang | `0=EN, 1=中文` |
| 7 | large_type | `0/1` |
| 8 | reduce_motion | `0/1` |
| 9 | aod_enabled | `0/1` |
| 10 | brightness | `20..100`（step 10） |
| 11 | sound_on | `0/1` |
| 12 | sound_volume | `20..100`（step 5） |
| 13 | sound_tone | `0=RELAY, 1=SOFT` |
| 14 | adaptive_chime | `0/1` |
| 15 | haptics_on | `0/1` |
| 16 | haptics_strength | `0=LIGHT, 1=STANDARD` |
| 17 | dnd | `0/1` |
| 18 | face_dnd | `0/1` |
| 19 | accent_theme | `0=SIGNAL, 1=CYAN, 2=AMBER, 3=VIOLET, 4=CORAL` |
| 20 | show_30d | `0/1` |
| 21 | default_lens | `0=5H, 1=WK, 2=30D` |
| 22..23 | reserved | `0` |

默认值：`lang=0, large_type=false, reduce_motion=false, aod_enabled=false, brightness=60, sound_on=false, sound_volume=35, sound_tone=0, adaptive_chime=false, haptics_on=true, haptics_strength=1, dnd=true, face_dnd=true, accent_theme=0, show_30d=true, default_lens=0`。

校验：长度精确 24、magic/version/reserved 正确、布尔 ≤1、范围正确；非法 `AVC1` 响应 → 502 `rpc_invalid_payload`；POST 字段非法 → 400 `invalid_prefs`（不发起 RPC）。method 2 响应 1 字节：`0x00` 接受 / `0x01` 拒绝。

### 3.3 官方 CLI 调用（全部参数列表、无 shell）

```text
python <workspace>/mosaico.py iris rpc 0x2001 3 --payload-hex "" --project projects/token_dial [--device-id ID] --json
python <workspace>/mosaico.py iris rpc 0x2001 2 --payload-hex <48 hex> --project projects/token_dial [--device-id ID] --json
python <workspace>/mosaico.py iris rpc 0x2001 4 --payload-hex <8 hex> --project projects/token_dial [--device-id ID] --json
python <workspace>/mosaico.py iris device-status --project projects/token_dial [--device-id ID] --json
python <workspace>/mosaico.py iris screenshot <out>/webui_device_screenshot.png --project projects/token_dial [--device-id ID] --json
```

RPC `--json` 响应从最终 JSON 的 `response.payload_base64`（兼容 `response.bytes`、嵌套 `response`、`payload_hex`/`response_hex`）提取字节；无响应字节 → 502 `rpc_invalid_response`。

---

## 4. 服务管理语义

- **只管理自己的子进程**：`POST /api/service {action:"start"}` 以参数列表启动
  `python -m av_bridge.push_service --source opencode --interval N --project ... --workspace ... [--device-id ...] --out <out> --state-file <out>/.push_sequence.json`
  （`cwd=bridge/`，把 `bridge/` 前置到 `PYTHONPATH`，stdout/stderr 追加到 `<out>/webui_push_service.log`，Windows 使用 `CREATE_NO_WINDOW`），PID 写 `<out>/webui_push_service.pid`。
- **停止**：`POST /api/service {action:"stop"}` 仅停止 WebUI 管理的进程（Windows `taskkill /PID <pid> /T /F` 终止进程树；POSIX 进程组 SIGTERM），移除自己的 pid 文件；重复 stop 幂等返回 `stopped:false`。`Ctrl-C` 退出时只清理本次进程启动的子进程。
- **外部常驻服务**：若 `<out>/push_service.pid` 存在且进程存活（Windows `OpenProcess`/`GetExitCodeProcess`，POSIX `kill(pid, 0)`），GET 标 `managed_by_webui:false`、`pid` 为外部 PID；start/stop 均返回 409 `external_service_running`，不重复启动、不停止外部进程。死的 pid 文件不视为运行中；WebUI 自己的过期 pid 文件会被清理。
- **日志尾**：读取最后 ≤40 行（最多读末尾 64 KiB），每行去除控制字符、截断到 240 字符，并对敏感环境变量值做 `[redacted]` 脱敏。优先显示自己管理的日志；外部服务运行时显示 `<out>/push_service.log`。
- **运行期文件**（均在 `<out>`，不提交 git）：`snapshot_opencode.json`、`webui_device_screenshot.png`、`webui_push_service.pid`、`webui_push_service.log`、`.push_sequence.json`；外部服务文件 `push_service.pid` / `push_service.log`。

---

## 5. 安全边界

- **默认仅本机**：默认只绑定 `127.0.0.1`；`--host` 非回环（如 `0.0.0.0`/LAN IP）必须显式 `--allow-remote`，并打印无认证警告。控制台没有登录/鉴权，不要把 `--allow-remote` 暴露到不可信网络。
- **不暴露凭证**：不读取 `auth.json`/`OPENCODE_API_KEY` 等凭证值；子进程 `push_service` 仅在必要时继承 Host 环境。响应不包含原始请求 header、CLI 原始 stdout/stderr 或环境变量；错误 `detail` 经长度限制 + 单行化 + 敏感环境变量值脱敏；服务日志尾同样脱敏。请求日志完全静默（不打印 path/header/body/异常栈）。
- **无 shell**：所有 `mosaico.py` 与 `taskkill` 调用都是参数列表；不拼接命令字符串。`project`/`device-id` 做字符校验。
- **路径与输入**：静态资源固定白名单（`/`、`/index.html`、`/style.css`、`/app.js`、`/favicon.ico`），URL 中出现 `..`、反斜杠、编码 `%2e`/`%5c`/`%00`、`//` 直接 404；JSON body ≤16 KiB（413）；偏好字段严格白名单/类型/范围校验。
- **快照裁剪**：`/api/snapshot` 只返回白名单字段（不含 `bridge`、未知字段或任何额外敏感键）；`demo`/`missing` 不伪造 live 数据。
- **Agents 边界**：`/api/agents` 仅调用注入的 fake client 或懒创建的 `av_bridge.opencode_agents.OpenCodeSessions`（`ConsoleContext.sessions_client` / `sessions_factory` 可注入，便于离线测试）；会话字段严格白名单+长度上限+脱敏（不返回 API key/password/原始 prompt/异常原文）；POST 成功只回 `{ok:true}`，错误为固定 `invalid_request`/`opencode_unavailable`（`message` 不含内部异常），OpenCode 失败只影响 Agents 面板。
- **离线页面**：`bridge/webui/` 无任何外链、CDN、外部字体、`@import`、`fetch` 外部地址、`eval`、`innerHTML`；动态内容一律 `textContent`；CSP 限制 `default-src 'self'`。前端 JS 渲染数据全部来自同源 API。
- **设备边界**：只通过官方 `mosaico.py iris rpc/device-status/screenshot` 与 ESP-Iris 通信；不直接打开 USB/串口、不干扰 Gateway、不 flash/重启设备；WebUI 自身不读取 NVS/文件系统设备内容。

---

## 6. 故障排查

| 现象 / 错误码 | 可能原因 | 处理 |
| --- | --- | --- |
| `device_unavailable`（`detail: timeout/nonzero/spawn_failed`） | 设备未连/USB 断开、Gateway 忙、`mosaico.py`/`--workspace` 错、device-id 不对 | 确认 `python mosaico.py iris list` 可见设备；检查 `--workspace`/`--device-id`；不要停止其他客户端的 Gateway；页面仍可用，点击 DEVICE pill 重试。 |
| `rpc_timeout` / `rpc_spawn_failed` / `rpc_failed` / `rpc_invalid_response` | RPC 子进程超时/启动失败/非零退出/输出无 JSON/响应缺字节 | 先跑 `python -m av_bridge.push_service --once --json` 验证采集与 RPC；检查 Gateway/设备在线与 workspace 路径。 |
| `rpc_invalid_payload`（`expected 24-byte AVC1, got N bytes` 或 magic/layout 错误） | 固件不是 v0.9（未注册 0x2001/3 handler），或响应不是 24 B AVC1 | 升级设备固件到 v0.9+；确认 service `0x2001` method 3 已注册。 |
| `rpc_rejected`（`detail: status_0x01`） | 设备拒绝偏好（AVC1 校验失败）或动作（action/arg 非法、30D 不可用、固件拒绝） | 查看设备状态；用 `Reload` 读回当前 prefs；确认 `show_30d` 与 lens 合法；检查固件版本/契约。偏好被拒不会修改设备状态。 |
| `invalid_prefs` / `400` | 字段名未知或值类型/范围非法（如 `brightness:5`、`accent_theme:9`、`show_30d:2`） | 只允许 16 个字段、布尔为 true/false（或 0/1）、整数在范围内；`accent_name` 是响应字段不要回传。 |
| `invalid_request`（400，`field`） | Agents POST 的 `action` 非 `interrupt`/`prompt`、`session_id` 不满足 `[A-Za-z0-9_-]{3,80}`、`text` 为空或去空白后 >2000 字符 | 按 `field`（`action`/`session_id`/`text`）修正请求；非法请求不会调用 OpenCode 客户端。 |
| `opencode_unavailable`（GET/POST `/api/agents` 503） | 本机 OpenCode 服务未运行、state 不可读、认证/接口失败/超时，或客户端返回 `false` | 启动本机 OpenCode 服务并确认 `~/.local/state/opencode/service.json`（或 `TOKEN_DIAL_OPENCODE_STATE`）可读；WebUI 不展示内部异常；页面 Agents 面板显示 `OPENCODE OFFLINE`，其它面板不受影响。 |
| `external_service_running`（409） | `<out>/push_service.pid` 对应外部常驻 `push_service` 存活 | 这是防止双实例的保护：WebUI 不会重复启动也不会停止外部服务。需要 WebUI 管理时，先用原方式停止外部服务（只停自己的 PID）再点 Start。 |
| `service_already_running`（409） | WebUI 自己的 `webui_push_service.pid` 进程仍在运行 | 先点 Stop（或确认 pid）；不要重复点 Start。 |
| `service_start_failed` | 无法创建 out 目录/打开日志/写 pid/无有效 PID | 检查 `<out>` 目录权限与磁盘；确认 `python -m av_bridge.push_service` 可运行。 |
| `snapshot_missing`（503） | 快照文件缺失/损坏/JSON 非法/缺 windows | 启动推送服务（或 `python -m av_bridge.opencode_live --out <out> --json`）生成快照；检查 `<out>` 与 `bridge/out`。 |
| `screenshot_failed`（503，`detail: timeout/invalid_png/screenshot_incomplete/...`） | 设备离线、Gateway 忙、截图超时（30 s）、CLI 失败或输出文件无效 | 确认设备在线且未处于下载/刷机模式；重试；查看 `mosaico.py iris screenshot` 直接运行输出。 |
| 端口占用 / 启动失败（退出 1） | `8765` 已被本地 daemon 或其它进程占用 | 换 `--port 8766`，或用 `--port 0` 由系统分配；`GET /api/health` 可确认服务。 |
| `non_loopback_host_requires_allow_remote` / 退出 2 | `--host` 为非回环但未给 `--allow-remote` | 保持默认 `127.0.0.1`；确实需要局域网访问时显式加 `--allow-remote` 并注意无认证风险。 |
| `payload_too_large`（413） | POST JSON body > 16 KiB | 减小请求；控制台正常表单请求远小于该上限。 |
| 页面显示 `NO DATA` / `STALE` | 推送服务未运行、采集失败（如 `missing_credentials`/`unauthorized`/`rate_limited`）或快照 age >15 s | 看 SERVICE 面板日志尾与 `snapshot_opencode.json`；真实凭证只留 Host；停服约 15 s 后设备回 `● DEMO` 属正常。 |
| 设备显示 `● DEMO` 但 SERVICE 是 RUNNING | 采集失败（日志 `sent=error error=...`）、RPC 被拒（`status_0x01` 序号不递增）或 USB 断开 | 查看服务日志尾；只运行一个 push_service 实例；必要时重启设备清除 RAM 内最后序号，或修复采集/连接。 |

---

## 7. 测试

```powershell
cd D:\Mosaico\token_dial\bridge
python -m unittest discover -s tests -v
python -m unittest tests.test_webui -v
python -m py_compile av_bridge\webui.py
python -m av_bridge.webui --help
```

`tests/test_webui.py` 使用 `unittest` + 临时目录 + 临时回环端口（`port=0`）与注入 fakes（fake RPC/runner/device/snapshot/popen/pid_alive/terminate_tree），不调用真实设备、Gateway、网络或凭证。覆盖：

- AVC1 24 B 布局/字段偏移/默认值/全字段打包/往返、非法长度/magic/version/reserved/布尔/范围拒绝、partial patch 校验、默认/当前合并、`accent_name`；
- 动作 4 B payload 映射（lens/screen/tab）与非法请求；
- 官方 CLI argv 构造/参数校验、RPC `payload_base64`/`bytes` 等响应提取、错误映射与脱敏；
- HTTP 静态白名单/无外链/核心控件 id、路径遍历 404、错误方法 405、16 KiB 413、非法 JSON 400、安全响应头；
- `/api/health`、`/api/snapshot`（正常裁剪/优先级/缺失/损坏/注入）、`/api/device`（成功裁剪/离线/超时/注入/脱敏）、`/api/prefs` GET/POST（成功/partial 合并/缓存/GET 回退/拒绝 409/非法 400/RPC 错误）、`/api/remote`、`/api/screenshot`（PNG 成功/失败 503）；
- `/api/agents` GET/POST：成功裁剪/白名单字段/长字符串截断/列表上限/空列表 200/不可用 503 脱敏/懒创建 factory 只创建一次/注入优先/factory 失败/非法 `action`、`session_id`、`prompt`/2000 字符边界/方法 405/大 body 413/非法 JSON/离线不影响其它面板；不返回 prompt 原文或异常原文；
- 页面静态检查 Agents 控件 ID（`agents-panel`/`agents-list`/`agents-status`/`agents-prompt-input`/`agents-prompt-send`/`agents-refresh` 等）、`OPENCODE OFFLINE` 空态、无外链/CDN/`innerHTML`/`eval`、JS 含 `fetchAgents`/`sendAgentAction`/`interruptSession` 与 4 s/15 s 轮询，CSS 含 Agents 样式；
- `/api/service` GET/start/stop（外部存活 409 不重复启动/不误杀、自己子进程 argv/pid/日志/进程树停止、日志尾清洗脱敏、过期 pid 清理、参数校验）；
- 敏感环境变量不出现在任何响应/日志；CLI 解析/非回环需 `--allow-remote` 且警告/`--no-open` 不开浏览器/Ctrl-C 清理自己子进程/import 不启动服务/`--help` 可运行。
