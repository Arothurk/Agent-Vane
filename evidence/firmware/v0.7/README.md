# v0.7 真机验证（真实 OpenCode 官方额度 → 常驻心跳 → 持续 LIVE）

> 维护：OC4（QA v0.7）· 工具：`D:\Mosaico\token_dial\tools\qa_v07.py`
> 基线：v0.6.0 已安装（`evidence/firmware/v0.6/`；LIVE RPC 0x2001/1 单次推送 15s 回退 DEMO）。
> 目标：验证 v0.7 设备（v0.6 + 呼吸顶栏）通过常驻 `push_service` 每 4s 心跳跨过 15s freshness 边界持续 `● LIVE`，停止服务后 >15s 回退 `● DEMO`，并回归 ABOUT/final。
> **状态：已实机完成（0.7.0，2026-12-22）。** `qa_v07.py --self-test` **44/44**（新 v0.7 探针 + 设备实拍 fixtures）；`qa_v07.py --device --tag final` → **ok=true / device=completed / real=True / sample=False**（201.06s，6 截图/27 手势/51 探针，t0→t1 18.093s 连续 LIVE，停服回退 DEMO，ABOUT/final 通过）；真实 OpenCode 官方 usage 采集成功（HTTP 200，凭证不进包/不进证据）。构建/安装/实拍证据见 `build/`、`final/`、`device/`、`fixtures/`，详细结果见本文件 §9–§11。

## 1. 用法

```powershell
# 1) 静态自检（不碰设备 / Gateway / build / 网络；含 mock 全流程与失败阻断）
python D:\Mosaico\token_dial\tools\qa_v07.py --self-test
python -m py_compile D:\Mosaico\token_dial\tools\qa_v07.py

# 2) 最终真机验收（默认输出 evidence/firmware/v0.7/final/）
python D:\Mosaico\token_dial\tools\qa_v07.py --device --tag final

# 3) 快速（跳过可选 ABOUT ZH；核心 LIVE 持续验证仍执行）
python D:\Mosaico\token_dial\tools\qa_v07.py --device --quick --tag quick

# 4) 仅流程自测（显式允许 sample；输出 sample=true / real=false，绝不冒充真实）
python D:\Mosaico\token_dial\tools\qa_v07.py --device --allow-sample --tag sample-flow

# 5) 可选参数
#    --live-seconds 22 --interval 4       目标心跳覆盖秒数 / push_service 间隔（interval 必须 >0 且 <15）
#    --skip-expiry                        跳过专门等待 after_stop_demo.png（final 仍会等待并确认 DEMO）
#    --force-v07 / --force                绕过 app_version >= 0.7 版本门（仅调试）
#    --about-zh                           额外跑中文 ABOUT（默认只跑 ABOUT EN）
#    --device-id / --workspace / --project / --iris-python / --iris-script
#    --snapshot-json PATH                 显式指定 snapshot_opencode.json 做像素/数据对比
#    --live-gap-target 16.5 --live-gap-min 16.0 --live-expiry-wait 16.5 --service-start-timeout 15
#    --out DIR                            等价于 --tag（互斥）
```

默认设备流程（`--device` 也是默认模式）：

1. Gateway preflight（`iris status`）：已有其他运行中的 Gateway → `skipped-busy`（不抢占/不杀）；孤儿 ownership → 仅按官方 `iris reconcile` 处理；启动自己的 Gateway 并等待设备（不 restart/刷机/串口）。
2. 版本门：`app_version >= 0.7`，否则 `expected-unsupported` 跳过（`--force-v07` 覆盖）。
3. 像素探针归位 `MAIN / EN / NORMAL / DEMO`，截 `main_normal_en.png` 作为 DEMO 基线。
4. **真实 OpenCode LIVE 持续验证**：
   - 在 `bridge/` 启动自己的子进程 `python -m av_bridge.push_service --source opencode --interval 4 --max-ticks N --json ...`（N 自动按 `live_seconds` 计算，默认 22s/4s → 7 轮；支持时附加 `--out <out>/service_out`，否则用默认 `bridge/out`）。
   - 等待首轮成功（解析 `--json` NDJSON tick 事件；无 JSON 时回退轮询设备 LIVE 探针；默认最多 15s）。若真实采集失败（无凭证/HTTP 401/429/超时/无官方数据等）且未 `--allow-sample` → 记录 **blocked** 与错误码（如 `opencode_live_failed:missing_credentials`），不伪造 PASS；遇到永久凭证错误会立即阻断。
   - 截 `live_opencode_t0.png`；保持服务心跳直到 `t1 - t0 > 16s`（默认目标 16.5s，跨过 15s freshness 边界）截 `live_opencode_t1.png`；确认两帧均 `topbar=live`、provider `OPENCODE`、phase 与 snapshot `state` 一致、表盘扫弧与 snapshot hero（`100 - used_pct`）一致、周条段数与 weekly 窗口一致、与 DEMO 基线明显不同；并校验服务在 t1 仍存活且期间有新增成功心跳（或 snapshot observed_at/sequence 刷新）。
   - 读取每轮 snapshot（优先 `--out` 目录 / 事件路径 / `bridge/out` 最新 `snapshot_opencode.json`，其次 tick 字段），把 t0/t1 的 snapshot 副本保存到 `snapshots/snapshot_opencode_t{0,1}.json`，与设备像素交叉比对（不只信 tracker）。
   - 结束时停止自己的 `push_service` PID 树（Windows `taskkill /PID <own-pid> /T /F`），记录 `service_stop`。
5. 停止回退：从服务停止时刻等待 >15s（默认 16.5s + 最多 8s 轮询），截 `after_stop_demo.png`，验证顶栏回 DEMO cyan、主屏 DEMO `CLAUDE CODE · 5H` / NORMAL 64% / 与 DEMO 基线一致（`--skip-expiry` 跳过该专门截图，final 仍等待 DEMO）。
6. 复用 `qa_v06` 的 ABOUT EN（横滑忽略、tap/长按返回、SYSTEM 4 行校验）；`--about-zh` 可选；恢复 EN。
7. final：`final_main_en.png` = DEMO / EN / NORMAL / ACTIVE / USB / large=false / hub_row=0，安全区检查。
8. 清理：`push_service` 仅杀自己的 PID 树；Gateway 清理复用 `qa_v03.GatewaySession.cleanup`（release owned device → 杀自己的 `mosaico.py iris run` PID 树 → 被动 `iris status` 等空闲关闭 → 仅在必要时 `iris reconcile`）。

## 2. 覆盖与判定要点

| 项 | 判定 |
| --- | --- |
| 版本门 | `app_version >= 0.7`（`parse_version_tuple`），否则 `expected-unsupported` |
| 顶栏 LIVE/DEMO | 复用 `qa_v06.extract_features_v06` / `topbar_probe`：LIVE signal green ≥60 且主导；DEMO cyan ≥60 且主导；`--self-test` 额外验证 OC3 呼吸最低 alpha 0.78 的 LIVE 帧仍判 live |
| 呼吸动画兼容 | 顶栏探针不依赖固定像素值；阈值沿用 v0.6（`TOPBAR_ACCENT_MIN=60`） |
| provider OPENCODE | `provider_label_probe` 宽度 125..150（v0.3 真机 OPENCODE≈139；CODEX≈105；CLAUDE CODE≈156），ink≥200 |
| snapshot 数据一致 | `state` ↔ `classify_phase`（stale/offline → neutral）；hero `100-used_pct` ↔ 环扫弧（`sweep ≈ left + 1.3`，容差 ±3）；weekly `100-used_pct` ↔ 10 段周条亮段数（容差 ±1 段） |
| snapshot 来源 | `provider=opencode`；`raw_source` 不得含 local/stats/estimate（`opencode_local_estimate` 永远拒绝）；真实模式要求 `source=official` 且非 demo/sample；`--allow-sample` 模式要求显式 `sample=true` |
| 持续心跳 | t1-t0 > 16s（`--live-gap-min`），t0/t1 均通过；t1 时服务仍存活；期间有新增成功 tick 或 snapshot observed_at/sequence 刷新 |
| 停止回退 | 复用 `qa_v06.evaluate_live_expiry`：DEMO cyan（green≤30）、NORMAL 绿内容≥800、64% 扫弧、CLAUDE CODE 宽≥145、与 LIVE 差异明显且与 DEMO 基线内容差异≤5% |
| ABOUT/final | 复用 `qa_v06.step_about_en_v06` / `step_about_zh_v06` / `step_final_main_v06` 与安全区检查 |
| 凭据安全 | 只记录白名单 tick 字段；错误/日志经 `redact_text` 脱敏（Authorization/Bearer/cookie/token/long-token）；不打印 snapshot 原文到日志，证据副本仅来自官方 snapshot JSON（按契约无凭证） |

## 3. 预期证据（`evidence/firmware/v0.7/<tag>/`）

- 截图：`main_normal_en.png`、`live_opencode_t0.png`、`live_opencode_t1.png`、`after_stop_demo.png`（`--skip-expiry` 时无）、`about.png`（可选 `about_zh.png`）、`final_main_en.png`。
- `device_matrix.json`：完整流程、steps、probes、capture_checks、`live`（service_start/service_stop、每轮 `rounds`、t0/t1 探针与 eval、snapshot_t0/t1 及 `snapshots/` 副本、continuity、stop fallback、`sample`/`real`/`blocked`/`blocked_reason`/`errors`）、`about`、`final_checks`、`service_cleanup`、`cleanup`。
- `snapshots/snapshot_opencode_t0.json`、`snapshots/snapshot_opencode_t1.json`（若可解析到 snapshot 文件）、`service_out/snapshot_opencode.json`（OC2 支持 `--out` 时）。
- `analysis.json`（schema `token-dial-image-analysis/v0.7`，每图附加 v0.7 `topbar`/`ring_sweep`/`provider_label`/`week_fill` 与 `v07_live` 摘要）、`summary.md`（明确 REAL / SAMPLE / blocked 性质）、`run.json`（`ok`、`sample`、`real_opencode`、`acceptance`、`fatal_failures`、`rerun`）、`environment.json`、`run.log`、`logs/`（`gateway.log`、`cleanup.json`、`preflight_status.json`、`push_service.log`、每次 probe 截图）。

真实通过时应看到：`device_matrix.json` 中 `status=completed`、`live.real=true`、`live.sample=false`、`live.blocked=false`、`live.continuity.ok=true`、`live.t0/t1.eval.ok=true`、`live.stop.eval.ok=true`、`cleanup.clean=true`、`service_cleanup.clean=true`；`run.json` 中 `ok=true`、`acceptance="real-opencode"`。

## 4. 失败 / blocked 语义（诚实失败，不假 PASS）

| 情况 | `device_matrix.json` | `run.json` / 退出码 |
| --- | --- | --- |
| 设备 `app_version < 0.7` 且未 `--force-v07` | `status=expected-unsupported`、`skipped=true` | `ok=false`、exit 1（`device-status`） |
| 其他 Gateway 正在运行 | `status=skipped-busy`、`skipped=true`（不抢占） | `ok=false`、exit 1 |
| OC1/OC2 缺失、无真实凭证、HTTP 401/403/429/超时、无官方数据、服务不支持所需 CLI | `status=blocked`、`live.blocked=true`、`live.blocked_reason` 含错误码（如 `push_service_missing`、`opencode_live_failed:missing_credentials`、`rate_limited`、`timeout`）；不生成 t0/t1/after_stop 伪证据；其余 DEMO 回归（ABOUT/final）仍执行 | `ok=false`、`acceptance="not-accepted"`、exit 1；`summary.md` 显示 blocked 原因 |
| 服务成功推送但设备未 LIVE / 像素不一致 / t1 过期 / 服务提前退出 / 无心跳证据 | `status=incomplete`、`live.errors` 列出具体失败检查项（`topbar_live`、`provider_opencode`、`ring_sweep_matches_hero`、`week_bar_matches_snapshot`、`gap_exceeds_min`、`service_alive_at_t1` 等） | `ok=false`、exit 1 |
| 服务/日志出现 `sample=true` 但未传 `--allow-sample` | `live.blocked=true`、`blocked_reason="sample_snapshot_without_allow_sample"` | `ok=false`、exit 1 |
| `--allow-sample` 且流程通过 | `status=completed`、`live.sample=true`、`live.real=false` | `ok=true`、`sample=true`、`real_opencode=false`、`acceptance="sample-only-not-real"`、exit 0（**仅流程自测，不是真实额度验收**） |
| 清理不干净（service 或 gateway） | `cleanup.clean=false` / `service_cleanup.clean=false` | `ok=false`、exit 1（`gateway-cleanup` / `service-cleanup`） |

## 5. 依赖模块（OC1/OC2/OC3）

- **OC1**：`bridge/av_bridge/opencode_live.py`（已落盘）——`collect_to_out_dir(out_dir) -> (ok, snapshot_or_error)`；真实模式读本机 OpenCode 凭证调用官方 usage endpoint，写 `snapshot_opencode.json`（`provider=opencode`、`source=official`、`raw_source=opencode_go.usage`；失败不写 snapshot 并返回固定错误码）；`--sample` 才写 demo-marked fixture。QA 通过 `push_service` 间接使用，并在必要时读取其 snapshot 文件。
- **OC2**：`bridge/av_bridge/push_service.py`（已落盘）——CLI 选项由 `--help` 动态发现：`--source opencode --interval S --max-ticks N --json --workspace --project --device-id [--out] [--allow-sample]`；每轮输出 NDJSON tick（`tick/ts/ok/sent/source/sequence/provider/state/hero_left_pct/week_left_pct/sample/origin/status/error/observed_unix/final`）；sequence 跨进程单调递增；`--out` 目录写 `snapshot_opencode.json`（默认 `bridge/out`）；`--allow-sample` 仅真实采集失败时回退 sample 并标 `sample=true`。
- **OC3**：v0.7 固件（`app_version >= 0.7`，顶栏 LIVE 呼吸；`reduce_motion` 静态满 alpha；DEMO 静止）；像素探针对呼吸最低 alpha 0.78 已做自检覆盖。
- **OC5**：`docs/real-opencode-live.md`、`design/polish-v0.7/**`（操作手册/设计；本目录 README 归 OC4）。
- 复用：`qa_v03.py`（GatewaySession/DeviceDriver/PNG/Logger）、`qa_v04.py`（run_step）、`qa_v05.py`（V05DeviceFlow/像素/合成帧）、`qa_v06.py`（v0.6 探针/ABOUT/final/分析 helper）。不修改任何旧工具/固件。

## 6. 运行前检查命令（只读/无设备，主代理刷机后按需）

```powershell
# 依赖模块与 CLI 自检（不触碰设备）
python D:\Mosaico\token_dial\tools\qa_v07.py --self-test
python -m py_compile D:\Mosaico\token_dial\tools\qa_v07.py
cd D:\Mosaico\token_dial\bridge
python -m av_bridge.opencode_live --help
python -m av_bridge.push_service --help

# 仅当显式做 sample 流程自测时（真实凭证缺失也可用；标记 sample=true）
python D:\Mosaico\token_dial\tools\qa_v07.py --device --allow-sample --tag sample-flow

# 确认设备当前版本/Gateway 状态（官方 mosaico.py；不 restart/不刷机）
cd D:\Mosaico\agent_vane_ws
python -X utf8 mosaico.py iris status --project projects/token_dial --json
python -X utf8 mosaico.py iris device-status --project projects/token_dial --json
```

真实验收要求：设备 `app_version >= 0.7.0`、本机 OpenCode 官方凭证可用、无其他 Gateway 占用；如真实采集失败，工具会以 `blocked` 退出并保留错误码，请如实报告 blocker（不要用 `--allow-sample` 结果冒充真实）。

## 7. 清理说明

- `qa_v07.py` 只终止**自己启动**的 `push_service` 子进程 PID 树（Windows `taskkill /PID <pid> /T /F`，非 Windows `proc.kill`）与自己的 Gateway client PID 树；绝不杀其他 Gateway/进程。
- 清理顺序：先停 `push_service`（步骤 `finally` + 运行 `finally` 幂等）→ Gateway `release` owned device → 杀自己的 `mosaico.py iris run` PID 树 → 被动 `iris status` 等空闲关闭 → 仅在 release 失败或存在孤儿 ownership 时 `iris reconcile`。
- 不 restart、不刷机、不直接串口；不修改 Desk/`homing`；不写入仓库外证据（输出仅在 `--out`/`evidence/firmware/v0.7/<tag>/`；OC2 运行时状态 `bridge/out/.push_sequence.json` 由 OC2 管理，QA 不删除）。
- 运行结束设备应停在 DEMO / EN / NORMAL / MAIN（`final_main_en.png` 验证）；若中途失败/blocked，仍会执行 ABOUT/final 与清理，但不会伪造 t0/t1 截图。
- 本地自检临时目录位于 `C:\Windows\Temp\opencode`（`--self-test` 自动清理；mock 全流程临时验证也放此处，不入仓库）。

## 8. 待实机验证风险

- **真实像素阈值**：`provider_opencode` 宽度 125..150 来自 v0.3 真机 OPENCODE 截图（139px）；若 v0.7 字体/文案（如 `OPENCODE · 5H` 改变）导致宽度变化需微调常量。环扫弧/周条几何沿用 v0.5/v0.6 布局（中心 (239.5,212)、半径 136..156、周条 y=396..403、x=65 起 10 段）。
- **呼吸顶栏**：自检覆盖 alpha 0.78 的合成帧；若 OC3 实际呼吸最低 alpha 更低或同时改变文字/点位置导致 topbar green <60，需放宽 `TOPBAR_ACCENT_MIN` 或仅对文字保持满 alpha（按 OC3 契约应 ≥0.78）。
- **真实官方数据变化**：hero/week 数值、state 可能不是 NORMAL（如 PACE）；判定按 snapshot 动态比对（phase/环扫/周条），不依赖固定 62%/70%。若官方返回多窗口/缺 weekly，周条检查在无 weekly 时跳过并在 metrics 记录。
- **OC2 首轮耗时**：OC1 HTTP timeout 6s + RPC 2-4s + 启动，默认 `--service-start-timeout 15` 可能偏紧；必要时加 `--service-start-timeout 20`。若 OC2 在真实失败时持续重试而不退出，QA 默认等满 15s 后阻断（永久凭证错误会立即阻断）。
- **`--out` 行为**：当前 OC2 支持 `--out`，QA 会把 snapshot 写到自己证据目录 `service_out/`；若未来 OC2 移除 `--out`，自动回退读取 `bridge/out/snapshot_opencode.json`（仅接受服务启动后更新的新鲜文件，避免读到旧值）。
- **序列状态**：OC2 使用 `bridge/out/.push_sequence.json` 跨进程单调递增；QA 不改该文件。若设备端因旧状态拒绝（status byte 1 → OC2 error），QA 会按失败记录而非重试伪成功。
- **安全区**：mock 自检的 LIVE 帧基于 v0.3 截图（清除了 v0.3 越界 hint 行）；真实 v0.7 设备截图仍需按 `safety_zone` 检查（y∈[20,460]）。
- **硬件项**：触觉/IMU/电量/声音不在本工具自动范围（见 v0.6 证据说明）。

## 9. 实机验收结果（0.7.0，2026-12-22）

- 构建：`mosaico.py game build --project projects/token_dial --target iris` → `build_exit=0`，2.36 MiB，`CONFIG_APP_PROJECT_VER="0.7.0"`（warnings 1 为既有 `av_detail_screen.c`）。产物 `build/token_dial-system-update.irisfw` **1,448,946 B**，SHA-256 `e37fd934cd222739d10123484cf83e43ce5f2cb9b5af17b1a8d13971198f2b4e`。
- 安装：`mosaico.py iris system-update --bundle build/token_dial-system-update.irisfw --json` → ok=true；operation `60089dd9-afda-4fb2-ac8c-0a8d27a3d984`；app `ota_0.bin` 2,474,912 B / SHA-256 `fd5dd9ecafb43fed6618b45a18ddfd2f399b4c0c9ba77ed1757efe39d8674b81`；安装后 `app_version=0.7.0`、boot_id `7509161318742250515`、`crash_count=0`。
- 真实 OpenCode 采集：`python -m av_bridge.opencode_live --out ... --json` → HTTP 200，`provider=opencode, source=official, raw_source=opencode_go.usage, sample=false`；`opencode_live` 默认固定主环窗口 `preferred_master_window_id="five_hour"`，真实快照状态 `normal`，hero 5H 剩余 84~86%、weekly 41~40%，weekly 倒计时 `5d13h`。
- `qa_v07.py --device --tag final`：**ok=true / device=completed / real=True / sample=False**（201.06s）。9 步全过：`start_align_main`、`align_language_en`、`align_phase_normal`、`main_baseline`、`live_opencode`、`live_stop_fallback`、`about_en`、`restore_language_en_final`、`final_main_capture`。0 失败、0 安全区越界；6 截图/27 手势/2 长按/51 探针；Gateway 与 push_service 清理 clean。
  - t0/t1：`live_opencode_t0.png`（hero 85、week 40、ring 86.3）与 `live_opencode_t1.png`（hero 85 → 实际 85/40、ring 86.7、provider 139px、周条 4/10）间隔 **18.093s**，均 `topbar=live`、`errors=[]`；continuity `ok=True`（`new_success_ticks=2`，snapshot_refreshed=True）。
  - 停服回退：`after_stop_demo.png` `topbar=demo`、`phase_normal_demo`、`ring_sweep_64pct`、`provider_claude_code`、与 DEMO 基线匹配，全部 True。
  - final：`final_main_en.png` DEMO/EN/NORMAL/ACTIVE/USB/large=false/hub_row=0，`safety_zone=True`。
  - 证据：`final/device_matrix.json`、`final/analysis.json`、`final/summary.md`、`final/run.json`、`final/live_opencode_t0.png`、`final/live_opencode_t1.png`、`final/after_stop_demo.png`、`final/main_normal_en.png`、`final/about.png`、`final/final_main_en.png`、`final/service_out/`、`final/logs/`。
- 手工真实验证：`device/README.md`（29s 连续 LIVE + 停服 17s 回 DEMO + 常驻状态 `device/live_now.png`）。
- Host 仿真：`mosaico.py game sim --project projects/token_dial --headless --frames 120` PASS，`state_hash=069b0478`，`host_render_ms≈0.49–0.55`（环境相关；120 帧日志 `build/host-sim-v0.7.log`）；`verify_firmware.py` 9/9 PASS、`verify_ui_assets.py` 0 ERROR（5 条既有 warning）、`verify_v06_contracts.py --strict` exit 0、bridge 147 tests OK、`qa_v07 --self-test` 44/44。

## 10. 样图对齐视觉修订（v0.7.0 实现）

按用户提供的 480 样图修订主屏，主要改动与验证：

- 顶栏：`TOKEN DIAL // 01` 左侧内缩至 x=40；右侧 `LIVE`/`DEMO` 文字改 **bone 白**，仅圆点保留 signal 绿（LIVE 呼吸）/sync 青（DEMO）；圆点半径 5.5、x=right 12px；DETAIL/HUB/ABOUT 同步；四屏 y=44。
- 主环：`av_theme.h` `AV_CY=230`、`AV_RING_R=150`、`AV_RING_W=20`（原 212/146/16）；外刻度随外径 +3..+13；帽点 r=10.5、glow 28；主屏 `MS_HERO_CAP_TOP=146`、`MS_PROVIDER_Y=108`、`MS_CHIP_Y=286`、`MS_RESET_CAP_CY=382`、`MS_WEEK_CY_NORMAL=424`、`MS_LOW_BATT_Y=434`。
- 排版：`%` 字号 64（原 40）且 NORMAL 改 bone 白；`LEFT · 剩余`（CJK 16，EN 双语；新增 `巡航` 到 `av_ui_cjk_strings.txt` 并重烘 `av_font_data_cjk.c`，294 字形/0 缺失）；`OUT ≈ 23m` 混排（MONO 16 前缀 + DISPLAY_BOLD 36 数值；`eta<0` 时为 `OUT —`）；白描边胶囊 `CRUISE · 巡航`（DISPLAY_BOLD 20 + CJK 18，坑：`·` 为 2 字节 UTF-8，CJK 分割按 3 字节前导处理）；`RESET` 26px；周行 `WK ▮▮▮▮▮▯▯▯▯▯ 41% · 3d03h`（`week_reset_clock` 字段改为紧凑周倒计时；demo 表 `3d03h`，host `push_device` 按 weekly `resets_at-observed_at` 生成 `3dHHh`/`HhMMm`）；**删除主屏底部 `TAP: STATE · SWIPE: SOURCE` hint 绘制**；新增左下 `AI` 胶囊（34×20，纯视觉；AI 键未接）。
- 状态样式：NORMAL 的 `%`、胶囊描边/文字、周倒计时改 bone，仅帽点/顶栏圆点用 signal；PACE/WARN/CRIT/OVER 保留 caution/critical/over 语义色（实拍 `fixtures/live_codex_mock.png`）。
- QA 适配：`qa_v07.py` 新增 v0.7 探针（环心 230/半径 142..158、provider bbox、动态周条、双语 LEFT 语言探测、低电/大字/电量检查、final v0.7 步骤），并将自检 fixtures 指向设备实拍；`qa_v07 --self-test` **44/44**。历史 `qa_v06` 的旧几何常量不适用于 v0.7 新样式（保留为 v0.6 证据工具）。
- 样图对比图与实拍：`design/polish-v0.7/sample-parity/compare_v06_vs_v07.png`、`design/polish-v0.7/sample-parity/README.md`。

## 11. 当前运行状态 / 常驻服务

- 已通过 `bridge/out/start_push_service.ps1` 启动常驻 `push_service`（`--source opencode --interval 4 --workspace D:\Mosaico\agent_vane_ws --project projects/token_dial --device-id 4553502d49524953010030eda0f4609e --out bridge/out`）：pid 记录 `bridge/out/push_service.pid`（本次 38952，重启后以文件为准），日志 `bridge/out/push_service.log`；当前日志示例：`source=opencode ... provider=opencode state=normal hero=84~85 week=40 sent=ok`，设备 `device/live_now.png` 为 `● LIVE`。
- 停止服务 >15s 设备自动回 `● DEMO`（正常）；重新运行 `bridge/out/start_push_service.ps1` 或前台 `python -m av_bridge.push_service --source opencode --interval 4 ...` 即可恢复 LIVE。
- 真实数据下 `OUT —`：官方 usage 无可靠 ETA/pacing 字段（`eta_minutes=null`），诚实显示破折号，不造 ETA/不把 `opencode stats` 本地估算放上主环。
- 注意：`push_service` 会把 `bridge/out/snapshot_opencode.json` 更新为真实快照（运行时文件，已在 `.gitignore`）；不要提交 `bridge/out/`。

