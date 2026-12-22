# Token Dial v1.0 真机 QA 说明（V10-QA）

> 适用范围：`tools/qa_v10.py`（离线自检 + 真机 harness）与 `evidence/firmware/v1.0/` 证据目录。
> 约定来源：`D:\Mosaico\agent_vane_ws\projects\token_dial\V1.0_PLAN.md` §A–§G。
> 本轮 V10-QA 只离线自检/模拟 harness，**未运行 `--device`、未刷机、未操作真实设备/网络/OpenCode、未 commit**。
> 真机结果与人工验证项由主代理按 §9 清单回填。

---

## 1. 离线检查命令

在 `D:\Mosaico\token_dial` 下执行（临时文件与 `__pycache__` 指向 `C:\Windows\Temp\opencode\v10_qa\`）：

```powershell
python -X pycache_prefix=C:\Windows\Temp\opencode\v10_qa\pycache -m py_compile tools/qa_v10.py
python -X pycache_prefix=C:\Windows\Temp\opencode\v10_qa\pycache tools/qa_v10.py --self-test
python -X pycache_prefix=C:\Windows\Temp\opencode\v10_qa\pycache tools\qa_v10.py --help
```

`--self-test` 完全离线（不启动真实 Gateway / push_service / OpenCode / 设备 / 构建；不 import 自身触发真实 subprocess），
覆盖 76 项断言（≥40 要求）：

- 协议编解码：`AGP1` 32B（偏移/保留位/字段范围/一致性）、`AUD1`（8B 头 + PCM ≤3500B）、`AVS1`（12B 头 + 可选 1bpp strip）、`AVC1` 24B 复用 `qa_v09` 校验；
- 几何/方向表：右滑 `0→1→2→0`、左滑 `0→2→1→0`、DEMO 环 65.7/42.7/72.7、AI 胶囊热区、AGENTS 行卡/STOP/返回热区、PULSE 卡点击/返回胶囊/区域不相交且在安全区内；
- 合成帧探针（`C:\Windows\Temp\opencode\v10_qa\selftest_*` 内临时 PNG）：MAIN 环/点/安全区/chevron、LIVE 顶栏与 provider、PULSE（capsule 与 prototype 两种 tab 风格、缺返回胶囊、错选 tab、prototype 返回按钮）、AGENTS（多行/选中/空态/STOP/安全区）；
- 假 RPC 客户端：`0x2001/6,7,8,9` 的 CLI 参数、`response.payload_base64` 解析、非法 payload 拒绝（不伪造 PASS）；
- 快照/live 复用 helper；optional check 语义；`--require-voice`；版本门；`final_status`；cleanup 假对象；
- 完整 mock 流程（fake driver/RPC/voice/gateway/runner）：成功、LIVE start_fail→`blocked`、voice `0x01` 拒绝→可选 warning、`--require-voice`→`failed`、版本 0.9.0→`expected-unsupported`。

---

## 2. 真机运行命令与参数

主代理实机运行（先停掉常驻服务/其它 Gateway；设备已刷 1.0.0 固件；OpenCode 可用）：

```powershell
# 标准：输出 evidence/firmware/v1.0/final/
python tools/qa_v10.py --device --tag final

# 语音硬门（麦克风失败计 failed，不 silently warn）
python tools/qa_v10.py --device --tag final --require-voice

# 缩短录音以加快分块下载（默认 1.5s；区间 0..4s，上限 4s 防止 5s 自动冻结导致 stop 被拒）
python tools/qa_v10.py --device --tag final --voice-wait 0.8

# 显式输出目录
python tools/qa_v10.py --device --out C:\Windows\Temp\opencode\v10_qa\run1 --tag dev
```

默认输出：`evidence/firmware/v1.0/<tag>/`（`--tag final` → `evidence/firmware/v1.0/final/`），除非 `--out`。

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `--self-test` | off | 离线逻辑自检并退出 |
| `--device` | 默认模式 | 运行真机 QA（无 `--self-test` 时即设备流程） |
| `--tag` | `final` | 输出子目录名（`evidence/firmware/v1.0/<tag>/`） |
| `--out` | None | 显式输出目录，覆盖 `--tag` |
| `--workspace` | `D:\Mosaico\agent_vane_ws` | Stone workspace |
| `--project` | `projects/token_dial` | 项目相对路径 |
| `--device-id` | qa_v03 默认设备 ID | 目标设备 ID |
| `--iris-python` / `--iris-script` | 自动定位 | ESP-Iris runtime 覆盖 |
| `--gateway-timeout` | 45.0 | `mosaico.py iris run` 就绪超时 |
| `--device-timeout` | 30.0 | 设备获取超时（busy 时 `skipped-busy`） |
| `--cleanup-wait` | 42.0 | Gateway 空闲关闭等待 |
| `--rpc-timeout` | 15.0 | 单次 `mosaico.py iris rpc` 超时 |
| `--action-wait` | 0.6 | 触摸/切换后的稳定等待 |
| `--voice-wait` | 1.5 | `VOICE_CMD 01` start 与 `02` stop 之间的录音秒数（0..4） |
| `--require-voice` | off | `voice_capture_probe` / `voice_cancel_probe` 失败升级为硬失败 |
| `--interval` | 4.0 | 自有 `push_service` 推送间隔（>0 且 <15） |
| `--max-ticks` | 14 | 自有 `push_service` 最大 tick（14×4s≈56s 生命周期） |
| `--live-gap-min` | 16.2 | LIVE 连续心跳最小间隔（>15s 新鲜度边界） |
| `--expiry-wait` | 16.5 | 停服后等待 DEMO 回退的秒数 |
| `--service-timeout` | 30.0 | 等待首个成功 push tick 的超时 |
| `--force` | off | 忽略版本门 < 1.0（证据里记录 `forced: true`，不建议） |

运行前保护：
- 预检调用官方 `mosaico.py iris status --project ... --json`；若已有项目 Gateway 在跑 → 直接 `skipped-busy` 退出（不抢占、不杀外部进程）；若有孤立 ownership 记录 → 官方 `iris reconcile`。
- 清理只释放自己获取的设备、只杀自己的 `iris run` 客户端树，并停掉自己启动的 `push_service`（`taskkill /PID <our-pid> /T /F`）；绝不触碰其它 Gateway/服务。
- 全程只用官方 `mosaico.py`（`iris run/status/release/reconcile/rpc`）与官方 `esp_iris.py ctl`（screenshot/input/status）以及坐标归一化手势（复用 qa_v08/qa_v09 helper）。

预计耗时：UI/PULSE/横滑 ~40–60s；语音探测 ~40–70s（每个 RPC 经官方 CLI 约 2.5–3s，1.5s 录音约 48KB → 约 14 个 3500B 分块）；LIVE ~50–60s + 停服回退 16.5s；总计约 3–4 分钟。

---

## 3. 覆盖流程

| # | 阶段 | 主要动作 | 关键 checks |
| --- | --- | --- | --- |
| 1 | 预检 + 版本门 | Gateway 预检/启动/获取设备；读设备元数据 | `version_gate_1_0`（app_version ≥ 1.0，`--force` 例外） |
| 2 | 初始 DEMO MAIN | normalize 回 MAIN；截图 `main_demo_v10_initial.png` | `initial_main_demo_lens0_5h_65_7`（环 65.7±、无 chevron、demo 顶栏、周条 4..6、provider ≥115）、`initial_main_demo_lens_dots_3_active0`（3 点 active0 + 强调色一致）、`initial_main_ai_capsule_ink`（AI 胶囊有 ink） |
| 3 | AGENTS DEMO + RPC 6 | `0x2001/6` AGENT_POLL 空 payload → 32B AGP1 解析；点 AI 胶囊 `(50,448)` → `agents_v10.png`；如需选行则点行并回读 `selected_index`；点 `(40,53)` 回 MAIN 截图 `main_demo_after_agents.png` | `rpc_agent_poll_agp1`、`agents_demo_screen_open`、`agents_demo_content_matches_poll`（count>0 查行卡 ink+STOP，count=0 查空态 ink 且 STOP 隐藏）、`agents_row_tap_selects_session`（仅 count≥2；否则 warning）、`agents_demo_back_to_main` |
| 4 | 横滑方向修复 | 手指向右 `(100,240)→(380,240)` ×3；手指向左 `(380,240)→(100,240)` ×3；每步截图 `main_swipe_right_1..3_*.png` / `main_swipe_left_1..3_*.png` | `swipe_right_1_lens1_wk`、`swipe_right_2_lens2_30d`、`swipe_right_3_lens0_5h`、`swipe_left_1_lens2_30d`、`swipe_left_2_lens1_wk`、`swipe_left_3_lens0_5h`（环探针 + 3 点 active index + 强调色一致） |
| 5 | DETAIL PULSE 原型 | 点表盘 `(240,240)` → `detail_pulse_v10.png`；点 5H 卡 `(240,164)` → `main_after_pulse_5h.png`；再进 PULSE 点 WK 卡 `(240,272)` → `main_after_pulse_wk.png`；再进 PULSE 点返回胶囊 `(70,444)` → `main_after_pulse_backpill.png`；左滑回 lens0 → `main_pulse_restored_lens0.png` | `detail_pulse_v10_open_tab0`（安全区、返回 affordance、选中 PULSE，兼容 capsule accent 与 prototype bone tab）、`detail_pulse_v10_cards_ink`（5H/WK 大卡）、`detail_pulse_v10_burn_src_backpill_ink`（BURN/ETA、source/OBS、返回胶囊）、`detail_pulse_tap_5h_returns_main_lens0`、`detail_pulse_tap_wk_returns_main_lens1`、`detail_pulse_back_pill_returns_main`（保持 lens1）、`swipe_left_after_backpill_lens1_to_lens0` |
| 6 | 语音 RPC 探测 | `VOICE_CMD 0100` start → sleep `--voice-wait` → `0200` stop → AGENT_POLL 等 `clip_ready`+`voice_len>0` → 循环 `VOICE_CHUNK`（offset u32 LE）拼 PCM → `VOICE_STATUS state=1` 清 clip → poll 确认 → `state=0` 隐藏 overlay → 取消探测（`0100` start → `0300` cancel → poll 确认无 clip/recording） | `voice_capture_probe`（optional；ok 条件：下载字节==`voice_len`>1000、偶数长度 S16LE、非全零；否则显式非 PASS + warning；`--require-voice` 转硬失败）、`voice_cancel_probe`（optional） |
| 7 | 真实 OpenCode LIVE | 启动自有 `push_service --source opencode --interval 4 --max-ticks 14`；首个成功 tick 否则 blocked；读 `service_out/snapshot_opencode.json` 校验 provenance/windows；截图 `live_main_v10.png`；右滑 WK `live_main_wk_v10.png`、如有 extra 右滑 30D `live_main_30d_v10.png`、再右滑回 5H `live_main_lens0_back_v10.png`；等待 > `--live-gap-min`；`live_main_t1_v10.png` 校验刷新快照；LIVE 中点 AI 胶囊 → `agents_live_v10.png` + AGENT_POLL 内容校验（count≥2 且尚未验证过则点行选择并恢复 row0）→ 点 `(40,53)` → `main_live_after_agents.png`；停服 → 等 `--expiry-wait` → `after_stop_demo.png`、`final_main_demo_v10.png` | `live_snapshot_provenance`、`live_main_v10_open_code_5h`、`live_lens_wk_v10_matches_weekly`、`live_lens_30d_v10_matches_extra`（或者无 extra 记 `extra_unavailable`）、`live_lens_cycle_back_5h`、`live_agents_screen_open`、`live_agents_content_matches_poll`、`live_agents_back_to_main_live`、`live_continuous_gt_16s`、`live_t1_open_code_hero`、`stop_fallback_demo`、`final_main_demo_v10`（含 AI 胶囊 ink） |
| 8 | 收尾 | 再读设备元数据；finally 清理；聚合安全区检查；写 `device_matrix.json` / `summary.md` / `run.log` / `environment.json` / snapshots | `no_reboot_and_no_crash`、`all_screenshots_480x480_safe_zone`、`cleanup_clean_gateway_and_service` |

补充说明：
- **语音阶段放在 LIVE 之前**：避免自有 `push_service` 的 V10-HOST AgentWorker 轮询 AGENT_POLL 时把 QA 录制 clip 当成真实语音抓走、调用转写并向 OpenCode 会话发送真实 prompt。
- 语音阶段结束会发送 `VOICE_STATUS state=0`（idle）隐藏可能的 `TRANSCRIBING...` overlay，使后续 LIVE 截图干净。
- **30D 芯片未点击**：v1.0 契约只新增 MAIN AI 胶囊热区与横滑方向修复，MAIN lens 指示点（y=133）没有点击热区/契约；`(300,427)` 附近属于底部安全区/提示区域且无命中定义，脚本**跳过** 30D 芯片点击（README 标注），30D 由横滑序列（右滑 WK→30D→5H；左滑 5H→30D）与 lens dots active index 2、环 72.7 验证。

---

## 4. 坐标表（480×480）

| 元素 | 点击/中心 | 热区 / 探针区域（半开区间除注明外） | 说明 |
| --- | --- | --- | --- |
| MAIN AI 胶囊 | `(50, 448)` | 热区 `x∈[26,76], y∈[430,468)`；ink 探针同区域 | 注意不是 `(50,548)`；点击 → AGENTS |
| 顶栏返回 chevron | `(40, 53)` | AGENTS 热区 `[24,84]×[26,68]`（含端点）；其它屏同 v0.9 | AGENTS → MAIN；normalize 也用它 |
| 表盘中心 | `(240, 240)` | MAIN 点击表盘 → DETAIL PULSE | 进 PULSE |
| PULSE 5H 大卡 | `(240, 164)` | 区域 `x∈[30,450), y∈[112,222)` | 点击 → MAIN lens 0（5H 65.7）；ink ≥60 |
| PULSE WK 大卡 | `(240, 272)` | 区域 `x∈[30,450), y∈[224,330)` | 点击 → MAIN lens 1（WK 42.7）；ink ≥60 |
| PULSE BURN/ETA 卡 | — | 区域 `x∈[30,450), y∈[330,400)` | ink ≥40 |
| PULSE source/OBS 行 | — | 区域 `x∈[30,450), y∈[400,430)` | ink ≥20 |
| PULSE 返回胶囊 | `(70, 444)` | 热区/ink 区域 `x∈[24,116], y∈[430,460)` | 点击 → MAIN（保持当前 lens）；ink ≥15 |
| PULSE tabs | — | capsule：三段 `x=28..169/169..311/311..452, y=72..106`；prototype：三个 92px tab `x=48..140/140..232/232..324, y=76..114` | 自动识别两种风格；选中 PULSE = index 0；也兼容 v0.9 accent 探针/green 探针 |
| PULSE 顶栏返回 | 同 `(40,53)` | v0.9 chevron 条 `x=32..38,y=44..62` 或 prototype 28px 返回按钮 `x=46..80,y=36..68` | 两种布局兼容 |
| AGENTS 行卡（4 行） | `(240,126) / (240,208) / (240,290) / (240,372)` | 画 rect `x=28..452, y=88/170/252/334, h=76, gap=6`；hit 扩展 2px：`x=26..454`，`y=top-2..top+75+2`（行间剩 2px 死区） | 点行设置 `ui.agent_selected`；探针以每行左侧 `x=32..130` 的 ink 作为行卡锚点（避免空态居中文字误判为行） |
| AGENTS STOP | `(404, 439)` | 画 rect `x=356..452, y=424..454`；hit +3px：`x=353..455, y=421..457`；仅 `count>0` 显示/可命中 | **脚本只检查像素存在/隐藏，绝不点击 STOP**（避免真实会话被 interrupt） |
| AGENTS 顶栏返回 | `(40, 53)` | `[24,84]×[26,68]` | 返回 MAIN |
| AGENTS 空态 | — | 中区 `x∈[110,371), y∈[120,381)` 有 ink 且 `rows_inked=0`、STOP hidden | `count==0` 通过并记录 `detail.state=empty` |
| 手指向右滑（下一档） | y=240 | 起点 `(100,240)` → 终点 `(380,240)`（`dx>0`） | lens `0→1→2→0`（5H 65.7→WK 42.7→30D 72.7→5H 65.7） |
| 手指向左滑（上一档） | y=240 | 起点 `(380,240)` → 终点 `(100,240)`（`dx<0`） | lens `0→2→1→0` |
| 30D 芯片 | —（跳过） | 无 MAIN 芯片命中契约 | 用横滑序列验证 30D，见 §3 说明 |

---

## 5. RPC 方法表（service `0x2001`）

官方调用形态：`mosaico.py iris rpc 0x2001 <method> --payload-hex <hex> --project projects/token_dial --device-id <id> --json`，
解析 `response.payload_base64`（兼容 `response.bytes` / `payload_hex`，复用 `qa_v09.parse_rpc_payload`）。

| method | 名称 | host→device 请求 | device→host 响应 | qa_v10 用法 |
| ---: | --- | --- | --- | --- |
| 2 | `SET_PREFS` | `AVC1` 24B | 1B `0x00` 接受 / `0x01` 拒绝 | 不调用（qa_v09 覆盖；本脚本只读 current 状态） |
| 3 | `GET_PREFS` | 空 | `AVC1` 24B | 不调用（helper 仍可复用） |
| 4 | `ACTION` | 4B `[action,arg,0,0]` | 1B `0x00/0x01` | 不调用 |
| 5 | `AGENT_SYNC` | `AGS1`（会话快照） | 1B `0x00/0x01` | 由自有 `push_service` 的 V10-HOST AgentWorker 推送；qa_v10 不直接推 AGS1 |
| 6 | `AGENT_POLL` | 空（`--payload-hex ""`） | 固定 32B `AGP1` | 初始/语音前/stop 后/clear 后/cancel 后/选行后/LIVE AGENTS 中调用并严格解析 |
| 7 | `VOICE_CHUNK` | 4B `offset` u32 LE（空=0） | `AUD1` 8B 头 + PCM（≤3500B，总长 ≤3508） | 循环按 offset 取块拼 16k mono S16LE PCM |
| 8 | `VOICE_STATUS` | `AVS1`（12B 头 + 可选 strip bitmap） | 1B `0x00/0x01` | `state=1` 清 clip（`415653310101000000000000`），poll 确认清除，再 `state=0`（`415653310100000000000000`）隐藏 overlay |
| 9 | `VOICE_CMD` | 2B `[cmd,0]`：`01` start、`02` stop、`03` cancel、`04` inject short tap | 1B `0x00/0x01` | 自动流程用 `0100`/`0200`/`0300`；`04` 未用（见 §10 物理 AI 键缺口） |

### AGP1（32B，`AGENT_POLL`）
| offset | 字段 | 校验 |
| ---: | --- | --- |
| 0..3 | `"AGP1"` | magic |
| 4 | `version=1` | 必须 1 |
| 5 | `voice_flags` | bit0 recording、bit1 clip_ready、bit2 fetching；高位必须 0；一致性：clip_ready 时 `voice_len>0`，fetching 时需 clip_ready |
| 6 | `selected_index` | `0..3` 或 `0xFF`（无选择）；count=0 时仅 `0`/`0xFF`；`selected < count`（非 0xFF 且 count>0） |
| 7 | `count` | `0..4` |
| 8..11 | `last_sync_seq` u32 LE | — |
| 12..15 | `action_seq` u32 LE | — |
| 16 | `action_code` | `0` none / `1` interrupt |
| 17 | `action_index` | `0..3` |
| 18..19 | reserved | 必须 0 |
| 20..23 | `voice_len` u32 LE | 记录/与 clip_ready 交叉校验 |
| 24..27 | `voice_seq` u32 LE | — |
| 28..31 | reserved | 必须 0 |

### AUD1 / AVS1
- **AUD1**（method 7 响应）：`0..3 "AUD1"`、`4 ver=1`、`5 status(0 ok / 1 unavailable/offset invalid / 2 error)`、`6..7 len u16 LE`、`8.. len 字节 PCM`；`len ≤ 3500`，长度必须精确等于 `8+len`；status≠0 时 len 必须 0。
- **AVS1**（method 8 请求）：`0..3 "AVS1"`、`4 ver=1`、`5 state(0 idle / 1 transcribing / 2 sending / 3 sent / 4 error)`、`6 flags(bit0 has_strip)`、`7 reserved=0`、`8..9 strip_w u16`、`10..11 strip_h u16`、`12.. bitmap ceil(w/8)*h`（1bpp MSB-left）；总长 ≤4000，`w≤320,h≤20`，长度精确；无 strip 时 `w=h=0,len=12`。注：任务描述写作 “`0b...`（AVS1 header）”，实际 header 十六进制为 `4156533101 01 000000000000`（state=1 完整 12B：`415653310101000000000000`）。

---

## 6. 输出文件

默认 `evidence/firmware/v1.0/final/`：
- `device_matrix.json`：`status/ok/checks/screenshots/gestures/rpc_calls/rpc/swipes/pulse/voice_capture/agent_poll/agents/live/cleanup/warnings/failures/failed_checks/preflight/device_info/device_info_final` 等。
- `summary.md`：状态、PASS/WARN/FAIL 检查表、AGP1、横滑序列、PULSE 探针、voice_capture、Agents、Live、RPC 调用表、截图指标表、Warnings/Failures/Cleanup。
- `run.log`：q3.Logger 完整运行日志（含每条 RPC、手势、截图摘要、检查结果）。
- `environment.json`：工具版本、Python/平台、mosaico/iris 路径、workspace/project、`require_voice`、`voice_wait`、env 摘要。
- `snapshots/snapshot_opencode_t0.json`、`snapshots/snapshot_opencode_t1.json`：真实 LIVE 快照副本。
- `logs/gateway.log`、`logs/push_service.log`、`logs/cleanup.json`、`service_out/`（push_service 输出与 `snapshot_opencode.json`）、`service_state.json`。
- 截图（均 480×480，全部做安全区 `[24,456]×[20,460]` 检测并汇总为 `all_screenshots_480x480_safe_zone`）：
  `main_demo_v10_initial.png`、`agents_v10.png`、`main_demo_after_agents.png`、
  `main_swipe_right_1_wk.png`、`main_swipe_right_2_30d.png`、`main_swipe_right_3_5h.png`、
  `main_swipe_left_1_30d.png`、`main_swipe_left_2_wk.png`、`main_swipe_left_3_5h.png`、
  `detail_pulse_v10.png`、`main_after_pulse_5h.png`、`main_after_pulse_wk.png`、`main_after_pulse_backpill.png`、`main_pulse_restored_lens0.png`、
  `live_main_v10.png`、`live_main_wk_v10.png`、`live_main_30d_v10.png`（如有 extra）、`live_main_lens0_back_v10.png`、`live_main_t1_v10.png`、
  `agents_live_v10.png`、`main_live_after_agents.png`、`after_stop_demo.png`、`final_main_demo_v10.png`。

每个截图条目包含：`file,width,height,sha256,nonblack_ratio,topbar_mode,ring_sweep_pct,provider_bw,week_segments,chevron_px,safety_within,cap_accent,lens_dots,selected_tab_accent,pulse_probe,pulse_tabs,agents_probe,ai_pill_ink,detail_back_probe`。

---

## 7. 失败 / blocked / optional 语义（不伪造 PASS）

| 场景 | `status` | 关键记录 |
| --- | --- | --- |
| 全部 checks 通过（允许 optional 失败带 warning） | `completed`，`ok=true` | `failed_checks=[]` |
| 任一必需 check 失败 / 设备流程异常 | `failed`，`ok=false` | `failed_checks`、`failures` |
| push_service 启动失败 / `--service-timeout` 内无成功 tick / 成功 tick 后快照缺失 | `blocked`，`ok=false`（`live.blocked=true`） | 若同时存在其它 failed check 则 `failed`；绝不把 blocked 当通过 |
| 预检发现项目 Gateway 已在运行 / 设备被占用 | `skipped-busy`，`ok=false` | 不抢占、不杀外部进程 |
| 版本 < 1.0 且未 `--force` | `expected-unsupported`，`ok=false` | `version_gate_1_0.ok=false`；`--force` 时 `forced=true` 并继续 |
| 语音 start/stop 返回 `0x01` / 无 clip / `voice_len=0` / 分块错误 / 长度不一致 / 过短(≤1000) / 奇数长度 / 全零 | `voice_capture_probe.ok=false`，`voice_capture.state` 明确（`rejected_start`/`rejected_stop`/`no_clip`/`chunk_error`/`length_mismatch`/`too_short`/`invalid_pcm`/`all_zero`/`transport_error`）+ `warnings` | 默认 `--require-voice` off 时**不计入 `failed_checks`**，整体可能仍 `completed` 但该 probe 明确为 false 且带 WARN；`--require-voice` 时计入 `failed_checks` → `failed` |
| 语音 cancel 探测失败 | `voice_cancel_probe.ok=false` + warning | 同上 optional 规则 |
| LIVE AGENTS 屏为空（AGP1 `count=0`） | 结构检查通过但 `live_agents_content_matches_poll.detail.expected_count=0` + warning `live_agents_empty_state` | 只证明空态渲染正确，不声称真实会话已出现；主代理需对照 `/api/agents`/截图 |
| 退出码 | `0` 仅当 `status=="completed" and ok==true`；否则 `1`；参数校验错误 `2` | |

`final_status` 规则：保留 `skipped-busy` / `expected-unsupported`；`live.blocked` 且无 failed check → `blocked`；有任何 failure 或 failed check → `failed`；否则 `completed`。
Cleanup 在 `finally` 必定执行（即使设备流程异常/blocked），`cleanup_clean_gateway_and_service` 检查 Gateway clean 且自有 runner 已停止。

---

## 8. 依赖与已知风险 / 主代理运行注意点

- 依赖：`tools/qa_v03.py`、`qa_v05.py`、`qa_v06.py`、`qa_v07.py`、`qa_v08.py`、`qa_v09.py`（仅 import，未修改）；official `mosaico.py`/`esp_iris.py` 路径自动定位，可用 `--iris-python/--iris-script` 覆盖。
- **语音录制期间不要有另一个 push_service/AgentWorker 在跑**：预检 busy 会直接跳过；如果主代理手工绕过 busy 同时运行，AgentWorker 可能消费 QA clip 并发送 prompt。qa_v10 自带 push_service 在语音阶段之后才启动。
- `VOICE_CMD start` 要求设备 idle 且无 clip；若上一次异常留下未清 clip，脚本先发 `VOICE_STATUS state=1` + `state=0` 清理并记 warning `stale_clip_present_before_voice_probe_cleared`；若仍有问题请先排查固件状态。
- `--voice-wait` 上限校验为 4s：固件 5s 自动冻结后再发 stop 会因“非 recording”被拒（`rejected_stop`）。
- 官方 CLI RPC 单次约 2.5–3s，语音分块下载耗时随录音时长线性增长；需要更快可 `--voice-wait 0.8`。
- LIVE 期间自有 push_service 生命周期 = `interval × max_ticks`（默认 4×14≈56s，加启动开销）；脚本在 t1（>16s）后立即访问 AGENTS（约 30–45s 处）。若 OpenCode 采集较慢或截图较慢导致 service 提前退出，会记 `push_service_exited_before_live_agents_visit` warning 并可能使 LIVE AGENTS 检查失败；可提高 `--max-ticks`（如 18）或增大 `--service-timeout`。
- Agent deck 自动推送依赖 V10-HOST 在 `push_service --source opencode` 中默认启用 AgentWorker；若环境变量 `TOKEN_DIAL_AGENT_DECK` 为禁用值（`0/false/off/no`，大小写不敏感），脚本记录 warning `TOKEN_DIAL_AGENT_DECK=<val> ... disabled`（此时 AGENTS 为空态，不伪造会话；脚本未显式传 `--no-agent-deck`）。
- 初始 MAIN 期望 3 lens 点（`show_30d` 默认开）与默认 accent 一致；若设备 NVS 残留 `show_30d=0` 或非默认 accent，初始 3 点检查会失败/记录 warning（accent 动态一致性检查避免硬编码 signal；点数量仍要求 3）。必要时先用 v0.9/官方 RPC `0x2001/3,2` 恢复默认 prefs。
- PULSE/AGENTS 探索阈值（ink 阈值 80、各区域最小 ink、STOP 25 px 等）基于合成帧与契约几何校准，留有较大余量；若 V10-DETAIL/V10-AGENTUI 实际布局与契约定稿有偏移，`checks` 与 `summary.md` 中会给出各区域 `ink/peak/rect` 原始值便于定位。
- PULSE tab 探针兼容 v0.9 capsule（accent 填充）与 prototype 三 tab（bone 填充）两种布局；DETAIL 顶栏返回兼容 v0.9 chevron 与 prototype 28px 返回按钮。
- `decode_frame_v10` 采用单次 PNG 解码 + 64 项内容哈希缓存（合成帧自检重复帧加速；真机截图唯一不命中），不改变探针语义。
- 脚本不执行任何重启/刷机/串口操作，不改 prefs，不点击 STOP，不发送真实 OpenCode prompt。
- 运行前请确认没有编辑器/其它脚本同时写 `evidence/firmware/v1.0/final/`。

---

## 9. 真机结果清单

2026-12-23 真机运行核对结果（详细证据与限制见 §12；原始记录 `final/device_matrix.json`）：

- [x] 运行时间 / 命令 / 输出目录：2026-12-23 00:10:49–00:15:15 (+08)，`python tools/qa_v10.py --device --tag final --require-voice`，`evidence/firmware/v1.0/final/`
- [x] `status=completed` / `ok=True` / `checks=39/39` / `failed_checks=[]` / `warnings=0`
- [x] 设备信息：`app_version=1.0.0`、`boot_id=15957335065013823957`、`firmware_sha256=f054d1ab...14a3`、`crash_count=0`、无重启（`no_reboot_and_no_crash` 通过）
- [x] 截图人工复核：
  - [x] `main_demo_v10_initial.png`（DEMO MAIN 5H 环 65.7±，3 lens 点 active0，AI 胶囊在左下 x=50,y=448）
  - [x] `agents_v10.png`（DEMO AGENTS：顶栏/chevron/安全区；空态或行卡+STOP；empty/rows 实际状态）
  - [x] `main_demo_after_agents.png`（返回 MAIN）
  - [x] `main_swipe_right_1_wk.png` / `main_swipe_right_2_30d.png` / `main_swipe_right_3_5h.png`（右滑 0→1→2→0）
  - [x] `main_swipe_left_1_30d.png` / `main_swipe_left_2_wk.png` / `main_swipe_left_3_5h.png`（左滑 0→2→1→0）
  - [x] `detail_pulse_v10.png`（PULSE 原型：tabs 选中 PULSE、5H/WK 大卡、BURN/ETA、source/OBS、返回胶囊；与 `prototype/index.html` 目视对照）
  - [x] `main_after_pulse_5h.png`（lens0 65.7）、`main_after_pulse_wk.png`（lens1 42.7，3 点 active1）、`main_after_pulse_backpill.png`（返回 MAIN，lens 保持）、`main_pulse_restored_lens0.png`
  - [x] `live_main_v10.png` / `live_main_wk_v10.png` / `live_main_30d_v10.png`（如有 extra）/ `live_main_t1_v10.png`（LIVE 环与快照匹配，>16s 仍 LIVE）
  - [x] `agents_live_v10.png`（LIVE AGENTS；有无真实会话行、STOP 是否显示；如为空态记录 warning 并人工对照 WebUI `/api/agents` 与 OpenCode session titles）
  - [x] `main_live_after_agents.png`、`after_stop_demo.png`、`final_main_demo_v10.png`
- [x] RPC AGP1 记录：`agent_poll.initial.fields` 与 `agent_poll.live.fields` 的 `selected_index/count/last_sync_seq/action_seq/action_code/action_index/voice_flags/voice_len/voice_seq` 合法且与截图一致（行选择后 `selected_index=1` 再恢复 0）
- [x] `voice_capture`：`state/ok/bytes/nonzero_bytes/nonzero_ratio/peak/rms/chunks/reported_len/voice_flags/clip_ready/clip_cleared_after_status/status_clear_sent/status_idle_sent`；若麦克风不可用/全零，如实记录状态、warnings 以及是否使用 `--require-voice`；不要从本探测推断语音识别成功（本探测只验证录制/分块/清除协议与非零 PCM）
- [x] `voice_cancel_probe`：start→cancel 后 AGP1 无 clip/recording
- [x] LIVE 快照：`snapshots/snapshot_opencode_t0.json` 与 `t1.json` 的 `windows`（hero/week/extra left）、`observed_at`、`sequence`、`live.gap_seconds`、`live.rounds_ok`
- [x] `stop_fallback_demo` 与 `final_main_demo_v10` 通过（停服后回到 DEMO CLAUDE 64%）
- [x] WebUI `/api/agents` GET（及对**临时测试会话**的 POST interrupt/prompt）真实调用证据由主代理另行补充（qa_v10 不调用 WebUI）
- [x] 真实语音链路（专用测试 OpenCode 会话）：设备录音/注入 → AgentWorker 取 clip → transcribe → prompt → `VOICE_STATUS state=2/3(+strip)/4`；qa_v10 不发送真实 prompt，缺口由主代理以专用测试会话验证并补证据
- [ ] 物理 AI 键（GPIO7）短按/长按/5s 上限人工验证（见 §10；本机不能自动产生物理按压，仍需人工复核；同状态机已由 host 单测与 VOICE_CMD RPC 覆盖）
- [x] 记录最终结论（completed / blocked / failed）与证据目录链接

| 项目 | 结果/观测 | 证据路径 | 备注 |
| --- | --- | --- | --- |
| 真机 `status/ok` | completed / ok=True / 39/39 checks / 0 failures / 0 warnings | `evidence/firmware/v1.0/final/summary.md` | 23 截图、66 RPC；boot 未变、无 crash、cleanup clean |
| AGENTS DEMO/LIVE 状态 | 均为 rows，count=4、rows_inked=4、stop_ink=611；LIVE 为真实 OpenCode 会话 | `agents_v10.png` / `agents_live_v10.png` | 演示与实时均非空；行选中 `selected_index=1` 后恢复 0 |
| PULSE 原型 | 全部探针通过（chevron 30、5H/WK 大卡、BURN/ETA、source/OBS、返回胶囊、PULSE tab 选中） | `detail_pulse_v10.png`、`design/polish-v1.0/compare_prototype_pulse_vs_device.png` | 点击 5H/WK 返回 lens0/1，返回胶囊回 MAIN 并左滑恢复 lens0 |
| 横滑序列 | 右滑 0→1→2→0（65.7/42.7/72.7→65.7）、左滑 0→2→1→0 | `run.log` + 6 张 `main_swipe_*` 截图 | 每步 ring/lens dots/accent 一致 |
| 语音采集 | 107,264 B / 非零 78,486（73.17%）/ peak 62 / rms 14.05 / 53 chunks；state1 清 clip、state0 idle；cancel 探针通过 | `final/device_matrix.json` → `voice_capture` | `--require-voice` 硬通过；仅证明采集/分块/清除，不等同于识别 |
| 真实会话/语音链路 | 真实 4 行 AGENTS、临时会话点选/STOP interrupt、本机 Hex Qwen3-ASR 0.6B + OpenCode prompt 闭环 ok=true；临时会话已删除 | `device/agents_live_real.png`、`stop_interrupt_test.json`、`voice_pipeline_host_test.json`、`voice_overlay_avs1_sent.png` | 主会话 `ses_d680...` 未 prompt/未打断；声学回放受本机音频输出限制（见 §12） |
| 物理 AI 键 | 未自动验证；GPIO7 物理按压/长按/5s 冻结需人工复核 | 见 §10 / §12 | 同状态机由 host 单测与 `VOICE_CMD` RPC/QA 覆盖 |

---

## 10. 物理 AI 键（GPIO7）未自动覆盖说明

`qa_v10.py` 无法通过 `ctl`/RPC 产生真实 GPIO7 电平，因此**不覆盖物理 AI 键按压**，也不调用 `VOICE_CMD cmd 4`（inject short tap 属固件 host 测试/手动验证用途）。该缺口需主代理或用户手动确认：

1. MAIN 短按（<350ms 释放）：应打开 AGENTS 屏（`AV_UI_AGENTS`）。
2. AGENTS 短按：`av_agent_next()` 循环选中会话（AGENT_POLL `selected_index` 变化）。
3. 长按 ≥350ms：开始录音（AGENT_POLL `voice_flags` bit0=1，overlay `● LISTENING...`）；松手冻结 clip（bit1=1、`voice_len>0`，`CLIP READY`）或 5s 自动冻结。
4. clip_ready 未被 host 取走/清除前再次按下应被忽略；清 clip 后可再次录音。
5. 短按释放不应额外触发录音/长按事件。

手动验证时请配合**专用测试会话**，避免向当前主会话发送真实 prompt；可将现象、AGP1 flags、音频统计（bytes/nonzero/peak）与截图补入 §9。host 单元测试（FW-VOICE）应覆盖状态机与 RPC 7/8/9 校验，与本脚本的真机 RPC 探测互补。

---

## 11. 首轮 V10-QA 离线验证结果

- `python -X pycache_prefix=C:\Windows\Temp\opencode\v10_qa\pycache -m py_compile tools\qa_v10.py`：通过（无输出/exit 0）。
- `python -X pycache_prefix=C:\Windows\Temp\opencode\v10_qa\pycache tools\qa_v10.py --self-test`：`self-test: 76/76 passed`（离线，`C:\Windows\Temp\opencode\v10_qa\` 临时目录已清理）。
- `python tools/qa_v10.py --help`：正常输出用法与全部参数。
- 该离线构建阶段尚未运行 `--device`、未刷机；随后由主代理执行的真机运行与结果见 §12（本文件 §9 表格已回填）。

---

## 12. 主代理最终真机结果（2026-12-23，§9 已回填）

- **固件/安装**：bundle 1,546,079 B SHA-256 `b827a33c4451e0d3dce19d3ba3f9ad12a0bf2f6749922cb5b409f2b0dc811b0b`；官方 `iris system-update` op `6739feef-f50a-4ea1-9a5d-091c0beeaa31`；`ota_0.bin` 2,623,744 B SHA-256 `bdffe314e073d915fadaad12c3eb7b8af6c3a8d1cbd597c5b2955e72dbb7518c`；ELF `f054d1ab852adaed497e48578b314cd477ace36cc643e316bcd3e80faccb14a3`；boot `15957335065013823957`（前 `6330260270676316613`），`app_version=1.0.0`，`firmware_mode=normal`，`crash_count=0`。日志 `device/system-update-v1.0-retry3.log`、`build/iris-build-v1.0-retry3.log`。
- **QA 结果**：`python tools/qa_v10.py --device --tag final --require-voice` → **status=completed, ok=True, checks=39/39**（23 screenshots，66 RPC，warnings=0）；2026-12-23 00:10:49–00:15:15 (+08)；boot 前后一致、无 crash、cleanup clean；无 `0x103` 重试日志（device_gate 静默锁生效）。
  - PULSE：`detail_pulse_v10.png` 全探针 + 点击 5H/WK/返回胶囊/左滑恢复 lens0 通过；`design/polish-v1.0/compare_prototype_pulse_vs_device.png`。
  - 横滑：右 0→1→2→0、左 0→2→1→0 全通过。
  - LIVE：快照 1→3、`observed_at` 16:14:18Z→16:14:32Z、3 ticks、gap 17.02s；设备 `hero 95% / week 25% / extra 52%` 与环/点/accent 匹配；停服 16.5s 后 DEMO 64%。
  - AGENTS LIVE：4 行真实 OpenCode 会话、STOP ink 611；点第二行 → AGP1 `selected_index=1,count=4,last_sync_seq=114`、像素 guess=1；返回 MAIN 仍 LIVE。
  - 语音：`voice_capture_probe` 107,264 B、非零 78,486 B（73.17%）、peak 62、rms 14.05、53 chunks、state1 清 clip 确认、state0 idle；`voice_cancel_probe` 通过；`--require-voice` 硬通过。
- **真实服务 / WebUI / 真实会话**：
  - 驻留 `push_service`（pid 22084）与 `start_push_service.ps1` 正常；修复 AgentWorker 启动时继承设备 `last_sync_seq/action_seq/voice_seq` 的基线（设备/宿主重启用）。WebUI `http://127.0.0.1:8791/`：`/api/agents` 200 connected=true 5 个真实会话；`/api/device` 200 1.0.0 online crash 0；`/api/service` 200 running external pid 22084；`/api/screenshot` 200 image/png（静默锁下）。
  - 真实设备 AGENTS 4 行截图 `device/agents_live_real.png`（sync_seq 3，AGC1 分块推送）；专用临时会话创建后为第 2 行，点选 `selected_index=1` 截图 `device/agents_voice_temp_selected.png`；测试后 `DELETE /api/session/{id}` 返回 204，临时会话已删除，主会话未修改（OpenCode 恢复到 5 个会话）。
  - 真实 STOP 打断：专用临时会话 running 第 0 行（sync_seq 47→48），设备选中行 0 后点 STOP → `action_seq 0→1/action_code=1/action_index=0`；OpenCode 临时会话被 interrupt 离开 active（idle），主会话 `ses_d68057519ffdslOcSiIDsi6Qel` 仍 running；`device/stop_interrupt_test.json`。
  - 本地 Hex Qwen3-ASR + OpenCode prompt 闭环：`device/voice_pipeline_host_test.json`（真实 AgentWorker + 真实本地 Hex Qwen3-ASR + 真实临时 OpenCode 会话；43 AUD1 chunks，AVS1 states `[1,2,3]`，state3 strip 161×20 432B，`event=voice_sent chars=8 strip=yes`；临时会话实际收到消息并回复，ok=true）。
  - 设备 overlay：`device/voice_overlay_avs1_sent.png`（AVS1 state=3 + strip 真机渲染）。
- **未闭环硬件/环境缺口**：
  - 主机无可被设备麦克风识别的扬声器输出（SAPI 0x2；WinMM 设备 0 播放时设备录到环境噪声，Hex 返回 no-speech，见 `device/voice_mic_manual_capture.log`）；真实声学“开口说话→设备识别”需人工在有可用扬声器/近距离环境复核。设备麦克风采集（QA/手动 112,000 B）与转写→OpenCode prompt→STOP 打断（注入 16k TTS clip 经真实 AgentWorker/Hex/OpenCode）已分别验证。
  - 物理 AI 键 GPIO7 按压/长按/5s 冻结仍需人工按键确认；同状态机由 `VOICE_CMD` RPC/QA 与 host 测试覆盖。
- **Host 回归**：bridge 286 tests OK；`qa_v10 --self-test 76/76`；`verify_firmware.py` 9/9（model_test 338 checks，host_sim 120 frames `state_hash=069b0478`, `host_render_ms=0.4961`，3 gesture replay 帧各异，证据 `build/verify/`）；`verify_ui_assets` exit0 errors0 warnings5；`verify_v06_contracts --strict --skip-ui-assets` exit0；AGC1 分块 C harness 110/110（`build/agent-chunk-host-test.log`）。
- **设计/证据索引**：`design/polish-v1.0/`（`v10_screens_sheet.png`、`compare_prototype_pulse_vs_device.png`、`webui_local_console.png`、15 张 v10_* 设备/截图）；`evidence/firmware/v1.0/final/`（39/39 QA 全部 artifact）；`evidence/firmware/v1.0/device/`；`docs/polish-v1.0.md` §5。
