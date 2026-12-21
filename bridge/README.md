# Token Dial · Host Bridge（本地只读 daemon）

> 范围：本地 Host Bridge daemon（`av_bridge`）与归一化快照读取/服务；协议字段与算法见 `../docs/bridge-protocol-v2.md`，冲突裁定见 `../docs/DECISIONS.md`（D10/D11/D12）。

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
- **不伪造官方数据**：`bridge/out` 下缺失或损坏快照时返回 503；daemon 不会自动把 `../mock/` 复制为 live 数据。若读取到 `demo:true` / `source:"demo"` 的样例，摘要标 `fixture: true`，响应头标 `X-Token-Dial-Fixture: true`（payload 本身仍是 `demo:true/source:"demo"`，不修改原文）。测试可使用 mock 夹具，但不进入默认输出目录。
- **与设备的关系（当前阶段）**：本 daemon 目前**只服务本地 HTTP 查询**，不直接连接设备、不操作 USB/TCP、不执行设备指令，也不实现配对/ack/heartbeat 透传。后续由独立桥接层读取 `GET /snapshot/<source>` 或直接读取 `bridge/out`，通过 USB ESP-Iris RPC（主）/ Wi-Fi TCP 19772/19773（备）下发只读快照；当前阶段不触碰设备、`homing/`、`desk_clock/` 或固件。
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

## 3. 启动与 CLI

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

## 4. HTTP 端点（只读 GET）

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

## 5. 测试

```bash
cd bridge
python -m unittest discover -s tests -v
```

- `tests/test_daemon.py` 使用 `unittest`、临时空目录 + 复制 `../mock/snapshot_{claude_normal,codex_pace,opencode_normal}.json`、临时回环端口 `0`，不调用真实 adapters、不触碰设备/凭证。
- 覆盖：`create_server`/`serve` 导出、`/health`、`/snapshots` 摘要白名单、三源快照 Content-Type/no-store 与原文一致性、未知源 404、缺文件 503、坏 JSON 503、路径遍历拒绝、写方法 405、demo 夹具标记、缺失输出目录不伪造数据、刷新失败不覆盖已有快照、`--once`/`python -m av_bridge`/`python -m av_bridge.daemon` 入口。
- S4 adapters 的测试独立运行；本测试不依赖 S4 文件是否存在。

## 6. 文件

```text
bridge/
├─ README.md                  ← 本文件
├─ av_bridge/
│  ├─ __init__.py             导出 create_server / serve
│  ├─ __main__.py             python -m av_bridge 入口
│  ├─ daemon.py               本地只读 HTTP daemon 与 CLI
│  ├─ adapters.py             （S4 负责；不在本文件范围）
│  └─ snapshot.py             （S4 负责；不在本文件范围）
├─ out/                       运行期快照输出（默认；由 adapters 生成，不提交 mock）
└─ tests/
   └─ test_daemon.py          daemon 单元测试
```
