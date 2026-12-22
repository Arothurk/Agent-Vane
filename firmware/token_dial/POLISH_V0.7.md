# Token Dial · v0.7「真实 OpenCode 额度上线」契约

> 2026-12-22 · 主代理制定 · 5 路并行
> 基线：v0.6.0 已安装（LIVE RPC 0x2001/1 验证通过；单次推送 15s 后按设计回退 DEMO）。
> 目标：本机 OpenCode 真实官方额度 → `bridge/opencode_live.py` → `push_service` 常驻心跳 → 设备持续 `● LIVE`；不再靠人工临时推送。

## 现状/问题根因
- 设备默认 DEMO 是安全回退；v0.6 实测单次 `push_device --once` 只给 15s freshness，没有常驻心跳，所以用户看到 DEMO。
- `push_device --once` 默认从 snapshot sequence 起（如 102），重复独立调用会被设备严格递增 sequence 拒绝（0x01）；需要服务/工具使用跨进程单调递增 sequence。
- 真实 OpenCode 数据：D12 规定官方额度走 OpenCode Go `/api/experimental/usage/limits` 或 Go usage endpoint（`rolling`→5H、`weekly`→WK、`monthly`→extra 30D）；`opencode stats --json` 只是本地估算，绝不能进官方窗口/主环/告警。凭证只留主机，不打印/不入库/不进 packet。

## 分工与所有权（不 git commit/push；不刷机/restart/直接串口；不运行共享 build/sim；临时测试放 C:\Windows\Temp\opencode）
- **OC1 真实 OpenCode 采集**：`bridge/av_bridge/opencode_live.py`（新）、`bridge/tests/test_opencode_live.py`（新）；可小改 `bridge/av_bridge/live.py`/`__init__.py`/`bridge/README.md`（保持既有 96 测试通过）。
  - 调研本机 OpenCode 实际环境（不要打印任何 token/cookie/key 原文；只报告路径/字段名/脱敏长度）：OpenCode 配置/认证文件（如 `%USERPROFILE%\.local\share\opencode\auth.json`、`opencode` CLI、环境变量等；可用 `opencode --version`/`auth list` 等只读命令，注意不要触发登录），确认官方用量 API 端点与认证方式（参考 `D:\Mosaico\token_dial\docs\DECISIONS.md` D12 / 网页文档可联网只读查 OpenCode Go usage endpoint，勿泄露凭证）。
  - 实现 `collect_opencode_official()`：安全读取本机凭证（文件/环境变量/可选参数 `--auth-file`/`--cookie-env` 等），调用官方 usage endpoint（stdlib urllib，处理 HTTP 401/403/420/429/网络错误与超时，绝不记录/打印凭据/原始 header/cookie）；返回/写入合法 v2 snapshot（provider=opencode, source=official, raw_source=`opencode_go.usage` 或对应 source，state 由 adapters/snapshot 派生；`rolling`→5H、`weekly`→WK、`monthly`→extra 30D；percent 语义=used；缺失/异常不造 0；`opencode stats` 仅调用 `opencode_local_estimate` 且绝不进官方窗口）。若本机有可用真实凭证：实际请求一次成功结果，保存脱敏摘要到 `evidence/polish-v0.7/opencode-live/real-probe.json`（只保留状态码/是否有 rolling/weekly/monthly/used_pct 数值、不保存 cookie/token/header/原始响应原文；数值可保留，注意如果数值敏感可只存是否成功及匿名化? 用户就是要真实数据，保留额度数值 OK，但无凭据）。
  - CLI：`python -m av_bridge.opencode_live --out <dir>`（写 `snapshot_opencode.json`，缺凭证/失败退出非0且明确错误码，不写伪官方快照；`--sample` 可选回退 mock 标 demo）；暴露 Python 函数 `collect_to_out_dir(out_dir) -> (ok, snapshot_or_error)` 供 OC2 使用；支持本地 mock HTTP 端点的测试（`--endpoint`/`--base-url` 或环境变量，禁止硬编码凭据）。
  - 安全：只读凭证；绝不打印/写日志/写输出 snapshot 中包含任何 token/cookie/key/邮箱/原始响应；错误消息只含固定码/状态码。测试用临时 mock HTTP server 覆盖：官方响应结构（`usage.rolling/weekly/monthly` 及 `go.rolling...` 两种）、percent→used、resetsAt ISO/epoch_ms、401/403/429/timeout/缺字段不造数、stats 隔离；运行 `cd bridge; python -m unittest discover -s tests` 全部通过（96+新增）。
- **OC2 常驻心跳推送服务**：`bridge/av_bridge/push_service.py`（新）、`bridge/tests/test_push_service.py`（新）；可小改 `push_device.py`（新增 `--monotonic-sequence`/默认修复但不能破坏现有 32 测试？如有测试调整须保持全部通过；`__init__.py` 惰性导出）与 `bridge/README.md`。
  - 服务行为：`python -m av_bridge.push_service --source opencode --interval 4 --project projects/token_dial --workspace D:\Mosaico\agent_vane_ws --device-id ... [--once] [--max-ticks N] [--json]`：
    * 每轮先获取最新 snapshot：`opencode` 源调用 OC1 的 `opencode_live.collect_to_out_dir(tmpdir/out)`（模块/CLI 契约见 OC1；若模块尚未落盘，编写兼容：优先 import `av_bridge.opencode_live`，失败则子进程 `python -m av_bridge.opencode_live --out <dir>`；若两者都不可用且未指定 `--allow-sample` → 记录错误并**不推送假数据**；成功则读取 `snapshot_opencode.json`）；
    * 也支持 `--source claude|codex` 通过现有 `live.collect_live_snapshot` / `--file` 静态快照（可选）与 `--source opencode` 实际自动采集；
    * 打包用 `push_device.pack_snapshot`，每次发送 sequence 严格递增（跨服务重启也要递增：state 文件放 `bridge/out/.push_sequence.json` 或用户目录，原子写；同时用时间基兜底；首包取 max(文件值+1, snapshot.sequence, 当前 epoch 秒?) 注意设备要求严格大于上次；提供默认单调机制，不能因重复启动被拒）；
    * 发送用官方 `python mosaico.py iris rpc 0x2001 1 --payload-hex <hex> --project ... [--device-id] --json`（复用 push_device.send_rpc 或 subprocess；单次调用约 2-4s，间隔 interval 默认 4s（<15s freshness）；失败重试/退避但不崩溃；连续失败记录状态，不退出除非 `--once`）；
    * 控制台最小日志：时间、source、seq、provider/state/hero/week、rpc ok/error；绝不打印凭据/完整原始响应；`--json` 结构化输出；`Ctrl-C` 干净退出；`--max-ticks N` 跑 N 轮后退出（便于测试/QA）；退出码 0 成功/非0 连续失败?（`--once` 失败非0；循环服务运行到中断，错误容忍，Ctrl-C 0）。
    * 每次推送后保证 15s 内有下一包；若采集耗时较长（HTTP 超时）请设合理超时（如 6s）且保持心跳（可先重发上一有效快照？注意真实数据过期/不伪造；若采集失败可重发上一有效快照仅当它是最近有效官方快照且未超过新鲜度? 谨慎：不要伪造；简单做法：采集失败时不推送，记录错误并尽快下轮重试；默认 interval 4s、HTTP timeout 4s，通常能保持 LIVE）。
  - 测试 mock `send_rpc`/collector/time.sleep：sequence 跨重启单调、每轮推送、失败不崩、`--once`/`--max-ticks`、错误不泄露、无 sample 不推送假数据；运行 bridge 全部测试通过。
  - README 增加常驻运行说明（打开终端/后台运行；`--source opencode --interval 4`；停止后 15s 设备回 DEMO 的正常行为）；可给出 PowerShell 后台启动示例（不强制安装计划任务）。
- **OC3 固件 LIVE 顶栏/交互精修**：只改 `av_main_screen.c`、`av_detail_screen.c`、`av_hub_screen.c`、`av_about_view.c`（+ `av_live`? 不改协议/runtime/其他）。在 v0.6 顶栏 `● LIVE` 基础上加入极轻呼吸（圆点/文字 alpha 周期约 60 ticks=2s，`ui->reduce_motion` 时静态满 alpha；`DEMO` 保持静止）；如需要给各自 topbar helper 传 `tick`/ui；保持位置/字体/颜色语义/安全区/对比度/中文字符集；不得破坏 `qa_v06` 对 live green/cyan 顶栏的像素探针（确保 LIVE 仍主色 signal 足够像素；呼吸最低 alpha 建议 ≥0.78 或只让圆点呼吸、文字保持满 alpha 更稳妥）；编译检查 host/riscv；可用临时 stub 验证 live=true/false 像素与 reduce_motion 静止；不运行共享 build/设备/git commit。
- **OC4 QA v0.7 真机实时验收**：新建 `tools/qa_v07.py` + `evidence/firmware/v0.7/README.md`（可复用 `qa_v06.py`/`qa_v05.py` helper；不改旧脚本）。
  - 功能：`--self-test`；`--device`（默认）在 v0.7 设备上运行：
    1) 启动 `python -m av_bridge.push_service --source opencode --interval 4 --once?` 作为子进程/或直接 `--max-ticks 1 --json` 获取真实官方 snapshot（若本机无真实 OpenCode 凭证/失败：记录明确 FAIL/blocked 原因，不伪造 PASS；可选择 `--allow-sample` 用于流程自测并标明 sample，不允许冒充真实）；
    2) 持续运行 push_service 在后台循环（至少 20-25s，跨多次心跳 >15s），截图 `live_opencode_t0.png`、`live_opencode_t1.png`（间隔 >16s，验证持续 LIVE 不闪回 DEMO；顶栏 `topbar=live`、provider OPENCODE、数据来自官方 snapshot 与 mock 不同）；
    3) 停止服务后等待 >15s 截 `after_stop_demo.png` 确认回退 `● DEMO`；
    4) 复用/快速验证 ABOUT/最终 DEMO EN NORMAL；清理自己启动的 service/gateway（只杀自己 PID 树；不 restart/刷机）。
  - 输出 `evidence/firmware/v0.7/final/`：`device_matrix.json`、截图、`analysis.json`、`summary.md`、`run.log` 等；`--self-test` 覆盖真实/缺失凭证分支、服务心跳、LIVE 持续与过期判断、清理逻辑；**现在只写脚本+自检，不运行设备/共享 build**（等主代理整合刷机后 follow-up 运行）。
- **OC5 设计/文档/运维指引**：只写 `design/polish-v0.7/**`、`docs/polish-v0.7.md`、`evidence/firmware/v0.7/README.md`（如与 OC4 文件冲突，OC4 写 `evidence/firmware/v0.7/README.md`? 避免冲突：OC5 写 `docs/real-opencode-live.md` + `design/polish-v0.7/**`；evidence README 归 OC4，OC5 不动 evidence）。内容：
  - 画真实数据流图/时序（v0.7：本机 OpenCode 凭证（主机）→ opencode_live 官方 usage → v2 snapshot → push_service 每 4s 心跳 → push_device AVL1 → mosaico.py iris rpc 0x2001/1 → ESP-Iris USB → av_live → runtime LIVE；15s 无包回 DEMO）；目标图（MAIN LIVE OPENCODE 真实数据示意、常驻服务运行状态/健康指示、DEMO 回退对照、安全边界图）；审计 layout（安全区/对比度/中文白名单）；
  - `docs/real-opencode-live.md` 操作手册：本机凭证发现/设置（不写真实值，只写路径/环境变量名/获取方式）、运行 `opencode_live` 和 `push_service` 的后台命令、系统启动自启建议（Windows 任务计划/启动文件夹，可选说明不强制）、停止服务后设备 15s 回 DEMO 属正常、故障排查（401/429/无网络/设备未连/sequence 0x01）、隐私声明（凭证不出主机，snapshot 无 prompt/email/token/path）。

## 主代理整合后
- 版本升至 0.7.0（主代理改 CMake/sdkconfig/about 字符串），host sim、Iris 构建、安装、启动常驻 `push_service --source opencode`（真实凭证成功时）→ 等 >20s 抓两张实机图确认持续 LIVE、停止服务 >15s 确认 DEMO；若本机真实 OpenCode 凭证不可得，则主代理将明确报告 blocker 并保留 sample/demo 路径，不冒充真实。
