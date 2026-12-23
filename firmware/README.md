# Token Dial 固件 v2.0「Live Console」（Agent Vane）

> 本目录是 `D:\Mosaico\agent_vane_ws\projects\token_dial` 的源码快照（独立官方 Vibe 工作区，含 `version.txt` = `2.0.0`）。
> 设备已安装 **Token Dial `2.0.0`**（Vibe Mode `0.5.1`，boot `17919241495653182688`，crash 0）。断联保留最后真实读数并显示 **STALE**（不再回退 DEMO）；跟手滑动预览（左滑下一档/右滑上一档）；`TOKEN DIAL // OPENCODE` 顶栏 + `USED n%` + AI 胶囊真实计数；ES8311 麦克风 +30 dB 增益 + 录音时长 + SENT/ERROR 自动隐藏；主机重启可接续待上传 clip；空闲 10 Hz / 交互 30 Hz 帧预算；登录自启 supervisor + 网关控制台窗口自动隐藏。

## v2.0 更新（2026-12-23，实机 2.0.0）

- **真实断联状态**：`av_live_get_last_view()` 保留最后一份有效 AVL1 数据；超过 15s 后 phase 置 `AV_PHASE_STALE`，主屏显示 `TOKEN DIAL // OPENCODE` + `STALE` 警示点 + 虚线环 + `STALE · Ns` + 原真实百分比（不再用 DEMO 64% 覆盖）。只有从未收到过 LIVE 包时才显示 DEMO。
- **跟手滑动**：MAIN lens / DETAIL tabs 拖动时当前页跟手平移、相邻页从自然方向滑入（`BeginMode2D` + layer draw），松手按 44/48 px 阈值切换；**左滑=下一档、右滑=上一档**；触控目标按下立即 30 Hz 重绘；斜向滑动判定收紧为 `5:6` 主方向比。
- **内容可读性**：MAIN 顶栏 `TOKEN DIAL // {provider}`；无 ETA 时显示真实 `USED {100-left}%`（中文 `已用`）；AI 胶囊显示真实会话数与运行点（`AI 4` + accent）；DETAIL source pill 支持 `STALE · 数据过期 · Ns`；HUB/ABOUT/AGENTS 顶栏支持 STALE。
- **语音可靠性**：ES8311 `set_in_gain(+30 dB)`（之前 0 dB → 真机 peak 48 / -56.7 dBFS；现在真机采集 **peak 8316 / -11.9 dBFS、rms 507.79、非零 90.13%**）；叠加层显示 `LISTENING x.xs` / `CLIP READY x.xs`，`SENT` 8s、`ERROR` 5s 后自动隐藏；`AgentWorker` 启动先读设备 seq（首包同步不再被旧 seq 拒绝），并对设备保留的 pending clip 在同一次 poll 内处理（仅跳过旧 interrupt）。
- **性能**：`render()` 帧预算：触摸/拖动、转场淡入、环形动画、录音/上传时 30 Hz；空闲只每 3 tick（10 Hz）重绘（输入/状态机仍 30 Hz）；voice 叠加层指示器改进。
- **主机运行**：新增 `bridge/av_bridge/host_supervisor.py` + `bridge/scripts/register_startup.ps1`（当前用户 Startup 隐藏启动，自动重启 WebUI/push_service，`supervisor.hold` 暂停 push_service，自动隐藏 ESP-Iris Gateway 控制台窗口，解决桌面反复弹终端问题）。WebUI 版本 2.0。
- **验证**：`qa_v20.py` 真机 **19/19 PASS**（LIVE/滑动/PULSE/AGENTS/STALE/恢复/语音增益/overlay 自动隐藏）；`verify_firmware` 7 host checks + 2 static = 9/9 PASS；`live-stale-host-test` 29/29；bridge 全量 **294 tests OK**；`verify_ui_assets` exit 0（0 errors）；`verify_v06_contracts --strict --skip-ui-assets` exit 0。证据 `evidence/firmware/v2.0/`、`evidence/release/v2.0-live-console.json`、`design/polish-v2.0/`、`docs/polish-v2.0.md`。
- **边界**：物理 AI 键 GPIO7 仍不能自动按压；本机仍无声学回放路径（设备麦克风采集与 Hex ASR→OpenCode 注入链路分开验证）；BURN/ETA 仍是连续 LIVE 推导估算值。

---

## v1.0 更新（2026-12-23，实机 1.0.0，历史）

- **PULSE 原型恢复**：DETAIL PULSE 回归 `prototype/index.html` 布局（PULSE // provider、5H/WK 大卡、BURN/ETA + 火花线、source/OBS、30D 芯片、左下返回胶囊）；`av_detail_hit_back_pill` 热区 `x∈[24,116), y∈[430,460)`；5H/WK 卡点击返回 MAIN lens 0/1。
- **MAIN 横滑方向修复**：`cycle_main_lens(state, dir)`（原 `-dir`）；右滑 5H→WK→30D→5H，左滑反向；与 DETAIL/HUB/SUBPAGE 一致。
- **真实 Agent Deck（OpenCode）**：ESP-Iris RPC `0x2001` 新增 method 5 `AGENT_SYNC`（`AGS1`，4 条会话，320×20 1bpp 标题；>1024 B Gateway 限制由 host 拆为有序 `AGC1` 分块，设备重组后原子校验/提交）、6 `AGENT_POLL`（`AGP1` 32 B）、7 `VOICE_CHUNK`（`AUD1`）、8 `VOICE_STATUS`（`AVS1`）、9 `VOICE_CMD`；`CONFIG_ESP_IRIS_MAX_RPC_HANDLERS=16`、`CONFIG_ESP_IRIS_RPC_BODY_BYTES=2048`。AGENTS 屏（MAIN AI 胶囊/AI 键进入）4 行真实会话、状态色/选中描边、STOP 按钮触发 `/api/session/{id}/interrupt`。Host `OpenCodeSessions` + `AgentWorker`（2s refresh，0.2s poll，重启用设备 seq 基线）集成进 `push_service`。
- **AI 键/麦克风/本机语音链路**：GPIO7 AI 键、ES8311 ADC + I2S0 16 kHz mono 录音（≤5 s/160 KB PSRAM）；Voice overlay `LISTENING/CLIP READY/TRANSCRIBING/SENDING/SENT+strip/ERROR`；默认本地 **Hex Qwen3-ASR 0.6B**（`qwen3_asr06_b`，离线零费用）→ SAPI 回退 → OpenCode prompt（云端转写仅 `TOKEN_DIAL_ASR_MODEL` opt-in）；`qa_v10` 真机麦克风采集 107,264 B（73.17% 非零、53 个 AUD1 块、peak 62 / rms 14.05）。
- **截图并发修复**：ESP-Iris executor 忙时拒绝 SCREEN 帧 (`0x103`)；`device_gate.py` 跨进程静默锁（`bridge/out/device_quiet.lock`）让 GatewayRawRpc/push_device 等锁，WebUI/QA 持锁截图并对瞬态 `0x103` 锁内重试。
- **WebUI**：`http://127.0.0.1:8791/` 新 `OPENCODE AGENTS` 面板（真实会话、INTERRUPT、Prompt），设备截图（静默锁）、偏好/远程控制/服务管理保留；离线无 CDN。
- **验证**：`qa_v10 --device --tag final --require-voice` **39/39 checks, ok=True, status=completed**（23 截图、66 RPC、1 demo-empty warning）；实际 OpenCode LIVE 17.02 s 连续、hero 95%/week25%/extra52%、停服回 DEMO；AGENTS 4 真实行/行选中通过；真实 STOP 临时会话打断通过（主会话未触碰）；本地 Hex ASR + OpenCode prompt 闭环 `voice_pipeline_host_test.json ok=true`；bridge **286 tests OK**；`verify_firmware` 9/9、host sim `state_hash=069b0478, host_render_ms=0.4961`、`verify_ui_assets` 0 errors、`verify_v06_contracts --strict` exit0、AGC1 C harness 110/110。证据 `evidence/firmware/v1.0/`、`evidence/release/v1.0-agent-deck-voice.json`、`design/polish-v1.0/`、`docs/polish-v1.0.md`。
- **边界**：本机无可被设备麦克风识别的扬声器输出（SAPI 0x2/Hex no-speech），真实声学开口→设备识别需人工复核；物理 AI 键 GPIO7 按压/长按需人工动作；BURN/ETA 为连续 LIVE 快照推导的估算值（非官方 ETA）；ETA 无可靠数据仍 `—`。


## v0.9 更新（在 v0.8 基础上）

- **设置页可见控件**：toggle 胶囊（ON=accent 填充）、数值行刻度条+`−`/`+`、枚举行值胶囊+左右 chevron、只读行弱化；动态行高支持 DISPLAY 6 行（48px/行）、SYSTEM 5 行（54px/行）及 4/3/2 行；`av_subpage_hit_adjust` 与控件坐标一致（toggle 任意点切换，数值/枚举 x≥300 加、250..299 减、选中区仅选行）；SYSTEM row3 Default window、row4 About。
- **主题与偏好**：新增 `accent_theme`（SIGNAL/CYAN/AMBER/VIOLET/CORAL）、`show_30d`、`default_lens`；`av_theme.h: av_accent_color()` 应用于 MAIN 环帽/indicators、DETAIL tab/卡片/进度、HUB 选中、ABOUT 竖条；LIVE/DEMO 顶栏点与 WARN/CRIT/OVER 状态色保持语义固定。`show_30d=false` 时主屏只 5H/WK、2 点、30D 卡 disabled；`default_lens` 开机/重置应用；NVS prefs 升 **v2（32B，16B fields + reserved + CRC32）** 并兼容旧 28B v1；不擦除 NVS。
- **显示内容**：DETAIL PULSE provider 行新增 `LIVE · Ns`（`view->age_seconds`）/`DEMO SAMPLE` 数据新鲜度；ABOUT v0.9.0 与手势指南更新；CJK 字表新增 主题/配色/默认窗口 并重烘（0 缺字）。
- **远程配置/控制 RPC**：service `0x2001` 新增 method 2 SET_PREFS / 3 GET_PREFS（AVC1 24B 严格校验/原子暂存/发布快照）与 method 4 ACTION（4B `[action,arg,0,0]` 切镜头/页面）；非法返回 `0x01` 且不改状态；配置变化持久化。
- **本机 Web 控制台**：`python -m av_bridge.webui`（`bridge/av_bridge/webui.py` + 离线 `bridge/webui/`），默认 `127.0.0.1:8765`、非回环需 `--allow-remote`；实时 SVG 预览、真实 480 截图、三窗口数据、远程控制、完整 16 项偏好表单+预设、启停自己的 push_service、活动日志；无 CDN/外链、无凭证泄露；详见 `docs/local-console.md`、`bridge/README.md` §3.8。
- **验证**：`qa_v09 --device --tag final` **61/61 checks, ok=True, real=True, sample=False**（30 截图/20 手势/26 RPC；设置控件/hit_adjust、cyan/amber accent、30D 开关、RPC 往返与拒绝、真实 OpenCode 5H 65/WK 33/30D 55、17.03s 连续 LIVE、停服回 DEMO；cleanup clean）；`qa_v09 --self-test` 64/64；bridge 220 tests OK（webui 72）；`verify_firmware` 9/9；`verify_ui_assets` 0 ERROR；`verify_v06_contracts --strict` 0；Host sim 120 帧 PASS（0.5798ms，state_hash 069b0478）。真机 WebUI 真实链路 + 浏览器截图 + 重启后 NVS v2 持久化验证通过（`evidence/firmware/v0.9/device/`）。证据 `evidence/firmware/v0.9/`，实拍 `design/polish-v0.9/`，规格 `docs/polish-v0.9.md`。
- **限制**：30D 重置仅小时精度；WK/30D lens 始终 `OUT —`；WebUI 无认证（默认仅回环，服务只管理自己子进程）；AI 胶囊仅视觉（GPIO7 未接）；触觉/IMU 未物理验收；BQ27220/CO5300 亮度/ES8311 仍属 Wave 0。

## v0.8 更新（仍保留）

- **直接触控**：统一返回箭头（DETAIL/HUB/SUBPAGE/ABOUT 顶栏 chevron + 品牌 x=56；返回热区 `[24,84]×[26,68]`）；MAIN 点表盘 → DETAIL、横滑左切 `5H→WK→30D`、下滑 HUB；DETAIL 点 tab 或三窗口卡（点卡片回 MAIN 并选窗口）；HUB 点 2×3 磁贴直达子页；SUBPAGE 点任意行直接选中并调整；DEMO 顶栏左区切 phase、provider 行切 provider（隐藏 QA 手势）。
- **真实 5H/WK/30D 上屏**：AVL1 64B/version1 不变，`reserved[6]` 扩展（`[0] extra_left_pct/0xFF, [1] 0x80, [2..3] extra_reset_hours, [4..5] week_reset_hours`，旧包兼容无 extra）；`app_game_view_t` 新增 `week_reset_seconds/extra_left_pct/extra_reset_seconds`；`av_ui_state_t.lens`（0/1/2 瞬态）。主屏按 lens 切 provider 后缀/剩余%/弧长/RESET 紧凑倒计时/`OUT —`/3 点指示器；DETAIL PULSE 改三张横排窗口卡（5H/WK/30D）填满下半屏并支持点击选窗；LEDGER/LOG 在 LIVE 下明确 `NOT LIVE`。
- **美学/屏幕利用**：HUB 改 2×3 磁贴（序号 01–06、6 个矢量图标、标题/摘要、选中描边+呼吸竖条+柔光）；SUBPAGE 4 行页行高 70、3 行 84、2 行 98，hit-test 与绘制同一布局；ABOUT 指南更新并升版 `v0.8.0`；保留 v0.7 样图对齐主屏。
- **验证**：`qa_v08 --device --tag final` **37/37 checks, ok=True, real=True, sample=False**（30 截图/31 手势；真实 OpenCode 三窗口 5H/WK/30D 实拍匹配；17.55s 连续 LIVE；停服回退 DEMO；安全区 0 违规）；`qa_v08 --self-test` 15/15；bridge 148 tests OK；verify_firmware 9/9；verify_ui_assets 0 ERROR；Host 仿真约 0.60ms。证据 `evidence/firmware/v0.8/`，实拍 `design/polish-v0.8/`，规格 `docs/polish-v0.8.md`。
- **限制**：30D 重置仅小时精度；WK/30D lens 始终 `OUT —`；DEMO WARN/CRIT/OVER phase 在 WK/30D lens 仍沿用 phase 状态色；AI 胶囊仅视觉（GPIO7 未接）；触觉/IMU 未物理验收；BQ27220/CO5300 亮度/ES8311 仍属 Wave 0。

## v0.7 更新（仍保留）

- **真实 OpenCode LIVE**：新增 Host `bridge/av_bridge/opencode_live.py`（读取本机 `opencode-go` 凭证 → 官方 `https://opencode.ai/inference/go/v1/usage`，rolling/weekly/monthly → 5H/WK/30D，凭证/原始响应不落盘）与 `bridge/av_bridge/push_service.py`（每 4s 采集→64B AVL1→官方 `mosaico.py iris rpc 0x2001 1 --payload-hex`；跨进程单调 sequence；修复 `response.payload_base64` 状态字节解析）。主环固定 5H primary（`preferred_master_window_id="five_hour"`），周行显示 weekly 剩余与 `3d03h` 倒计时；无可靠 ETA 显示 `OUT —`。实机常驻心跳跨 18.093s 保持 `● LIVE`（85% / 40% / `5d13h`），停服回退 `● DEMO`；`qa_v07 --device --tag final` **ok=true / real=True / sample=False**；bridge 测试 147 OK。
- **样图对齐主屏**：顶栏 `TOKEN DIAL // 01` + 白字 `● LIVE`（signal 绿呼吸点）/`● DEMO`（sync 青点）；环 `(240,230)` `R=150` `W=20`，外刻度加长、绿色帽点 `r=10.5`；`%` 改米白；EN 显示 `LEFT · 剩余`、`CRUISE · 巡航`（新增 `巡航` CJK 字形并重烘字库）；`OUT ≈ 23m` 混排（MONO 前缀 + DISPLAY Bold 数值）；白描边胶囊；`RESET` 26px；周行 `41% · 3d03h`；左下 `AI` 胶囊；**删除底部 `TAP: STATE · SWIPE: SOURCE` 提示行**；DETAIL/HUB/ABOUT 顶栏同步白字+彩点；ABOUT 版本 `TOKEN DIAL v0.7.0`。
- **验证/证据**：Host 仿真 120 帧 PASS（见 `evidence/firmware/v0.7/build/`）；`evidence/firmware/v0.7/final/`（`live_opencode_t0/t1.png`、`after_stop_demo.png`、`about.png`、`final_main_en.png`、`summary.md`、`device_matrix.json`）；`evidence/firmware/v0.7/fixtures/` 为 QA 自检用的设备截图（mock 62%/70% OpenCode 与 CODEX PACE）；`design/polish-v0.7/sample-parity/` 为新旧对比与实拍。
- **限制**：LIVE 需主机 `push_service` + 有效凭证 + USB/Gateway 在线；AI 胶囊仅为视觉元素（GPIO7 AI 键未接）；触觉/IMU 未物理验收；BQ27220/CO5300 亮度/AI 键/ES8311 仍属 Wave 0；`design/polish-v0.7/` 旧服务状态/数据流/对比板为历史设计研究，主屏以 `sample-parity/` 实拍为准。

## v0.6 更新（仍保留）

- **Host → 设备实时数据**：新增 `av_live.[ch]`（ESP-Iris RPC `0x2001/1`，64B `AVL1` 包校验/sequence/线程安全/15s fresh）；runtime 优先用 fresh LIVE 视图并将 `ui.live=true`，过期回退 DEMO。`bridge/av_bridge/push_device.py` 打包 v2 snapshot 并经 `mosaico.py iris rpc 0x2001 1 --payload-hex` 推送，支持 `--dry-run/--hex/--once/--repeat/--interval`。真机实测：推送 codex_pace 后显示 `● LIVE` / CODEX 52% EASE OFF；>15s 无包回弹 `● DEMO` / CLAUDE 64%。
- **统一顶栏**：MAIN/DETAIL/HUB/ABOUT 顶栏按 `ui->live` 显示 `● LIVE`（signal `#C7FF3A`）或 `● DEMO`（sync `#4DE8FF`），位置/字号同 v0.5。
- **硬件触觉**：新增 `av_hw.[ch]`（`av_hw_init/shutdown/tick/haptic_pulse/haptic_stop/haptic_available`）；设备端调用 `raylib_lite_example_board_haptic_init/set`（GPIO8 LEDC 马达），runtime 在点击/设置调整/phase/provider 切换时发非阻塞脉冲（遵循 `haptics_on` 与 LIGHT/STANDARD 强度）；host no-op。
- **IMU 翻面**：runtime 处理 `RAYLIB_LITE_GAME_INPUT_IMU`（board 50Hz，`value_x/y/z` 单位 g）；`value_z <= -0.70g` 持续 0.8s 且 `face_dnd && power==ACTIVE` → SLEEP；`value_z >= +0.30g` 持续 0.3s 或指针按下 → 唤醒并吞手势（不穿透）；手动 AOD/DIM/SLEEP 预览不受影响。物理翻面轴/误触发未真机标定。
- **验证工具**：`tools/qa_v06.py` 修复 v0.5 ABOUT 导航（几何分类 + 实际选行探测）并新增 LIVE/心跳/过期回退验证；`qa_v06.py --device --quick --tag quick` → **ok=True**（ABOUT EN/ZH、LIVE、心跳、过期 DEMO、final DEMO/EN/NORMAL 均过）；`tools/verify_v06_contracts.py` 40/40 自检；`bridge` 测试 96 项 OK（含 push_device 32）；Host 仿真 `host_render_ms=0.4274`。
- **设计/预检**：`design/polish-v0.6/`、`docs/polish-v0.6.md`；`evidence/polish-v0.6/hw/report.md` 记录已链接组件（`esp_iris`、`examples_common`、`board_manager`）、RPC 已用 4/8 handlers、触觉/IMU 事实以及仍未接的 BQ27220/CO5300 亮度/AI 键/ES8311。
- **限制**：触觉马达脉冲与翻面阈值未做物理/仪器验证；未运行完整（非 quick）`qa_v06 --device`；`push_device --once` 默认从 snapshot sequence 取序号，重复单次调用可能被设备严格递增拒绝，请用 `--repeat` 心跳或递增 snapshot sequence。

## v0.5 更新（仍保留）

- **ABOUT / 手势指南**：SYSTEM 关于行进入 ABOUT 屏（版本 `TOKEN DIAL v0.5.0`、隐私句、MAIN/DETAIL/HUB/SUBPAGE 手势速查卡、EN/ZH）；tap/长按/上下滑返回 SYSTEM row3，横滑忽略。
- **转场淡出**：屏幕/tab/subpage/power 变化时 6 tick（约 200ms）黑色淡出（alpha 150→0）；`reduce_motion` 跳过；不改静态最终帧。
- **NVS 偏好持久化**：`av_prefs.c` 使用 IDF NVS 命名空间 `token_dial`（key `prefs`，28B blob：magic "TDL1" + version + 13 字节偏好 + reserved + CRC32）；load 启动时合并偏好、不覆盖瞬态状态；调整设置时按字段比较变化才保存；坏 blob/缺命名空间/init 失败安全拒绝；绝不擦除 NVS。Host 模拟无 no-op。已实测语言跨重启保留。
- **视觉精修**：DETAIL 胶囊 tab（signal 渐变+黑字）/大标题/卡片边距与 LOG 隐私锁面板；HUB 6 行 h=50 + 2px signal 选中描边+呼吸（reduce_motion 静止）；SUBPAGE 标签/值提升；MAIN 目标对齐（ETA `预计 ≈ 23分` 混排、矢量箭头、`周一 00:00`、低电 pill、信号帽柔光 halo 26、渐变章，hint y=442）；AOD 去刻度 + 极轻帽柔光；DETAIL/HUB/SUBPAGE hint 统一 y_top=442（安全区）。
- **对比度**：`AV_COL_WEEK_DIM` 调整到 `(126,132,142)`，`verify_ui_assets.py` 0 ERROR（CJK 白名单 0 违规、3504/3504 字形、所有正文/状态对比度 ≥4.5）。
- **性能**：`av_font.c`/`av_draw.c` 热点优化，24 帧 RGB565 与优化前逐字节一致；Host 仿真 QA `render_ms=0.5114`（最重 LEDGER 0.693ms）；`av_main_screen.c` 等亦受益。
- **Host Bridge**：新增 `bridge/av_bridge/live.py` 真实只读采集 Claude statusline / Codex rollout JSONL / OpenCode Go usage，sample 模式明确 DEMO；`opencode stats` 仅 local estimate；bridge 测试 64 OK。
- **验证工具**：`tools/qa_v05.py`（像素探针驱动）、`tools/verify_ui_assets.py`（CJK/字库/对比度/安全区）。注意：`qa_v05.py` 的 `about_en/about_zh` 因脚本导航误入 PAIR 子页导致这两步失败，设备最终结果 `incomplete`；ABOUT 与 NVS 跨重启已手工验证（`evidence/firmware/v0.5/device/README.md`）。

## v0.4 能力（仍保留）

- **480×480 / 30 Hz Raylib Lite**；默认 `CLAUDE CODE / NORMAL / 64% / CRUISE`，`TOKEN DIAL // 01` + `● DEMO`。
- **双语与字体**：Rajdhani SemiBold/Bold + JetBrains Mono Medium + **Noto Sans SC Medium**（`AV_FACE_CJK`：292 字形 × 12 字号，含 ASCII/符号/190 个精选中文；0 缺字）。主屏、DETAIL、Hub、子页、提示均支持 EN / 中文切换（状态章/品牌标签保留英文）。
- **视觉**：解析 SDF 抗锯齿圆环/刻度/信号帽/胶囊/斜纹/虚线/圆角；新增 `av_draw_round_rect_gradient_v`（渐变卡片）与 `av_draw_circle_glow`（信号帽/选中行柔光）；状态色+形状+文字三通道；260ms 弧过渡 + 秒级倒计时（`reduce_motion` 时静止直达）。
- **MAIN**：9 状态 / 3 来源；EN/ZH；大字模式（大 ETA/RESET/周条/章，隐藏副文与 hint）；演示电量（USB/82/12/4% → 顶栏电池 glyph、低电 caution/over 色、≤5% 底部低电条）。
- **DETAIL（三标签）**：`PULSE`（5H/WK 渐变卡、进度条、OUT/AGE/OVER、状态章）、`LEDGER`（窗口已用条 + DEMO 估算令牌/费用/来源）、`LOG`（7 天柱图，95% caution 斜纹、摘要与隐私句）。
- **COMMAND DECK**：6 行 Hub + 6 个设置子页（DISPLAY 4 / SOUND 4 / HAPTICS 2 / FOCUS 3 / SYSTEM 4 / PAIR 2）；设置可调整（亮度、音量、提示音、强度、开关、语言、演示电量、电源模式等），值即时反映在 Hub/主屏。
- **电源预览**：`DIM`（主屏 35% 亮度遮罩）、`AOD`（纯黑 + 中心 R84 8px 300° 环 + `5H` + `64%`）、`SLEEP`（纯黑）；任意指针唤醒并吞掉该次手势，不穿透导航。SYSTEM→电源模式行处于预览时，横向滑动可在 AOD→DIM→SLEEP→ACTIVE 间循环，tap 唤醒。
- **导航**：MAIN: tap 切 phase / 左右滑切来源 / 上滑或长按进 DETAIL / 下滑进 HUB；DETAIL: tap 或横滑切 tab / 下滑或长按返回；HUB: 横滑选行 / tap 打开子页 / 上下滑或长按返回；SUBPAGE: 上下滑选行 / tap 或横滑调整 / 长按返回 HUB。倒计时逻辑不变。

## 目录

```text
firmware/token_dial/
├─ POLISH_V0.3.md / POLISH_V0.4.md      版本契约、导航与分工
├─ components/app_game/                 纯 C 状态模型 + tests/test_app_game.c
├─ components/app_game_runtime/
│  ├─ app_game_runtime.c                ABI、手势、导航/唤醒、倒计时、屏幕路由
│  ├─ av_ui_state.[ch]                  UI 状态机/设置/EN-ZH 文案（无渲染）
│  ├─ av_font.[ch] + av_font_data_*.c   OFL 字体：display/bold/mono/CJK
│  ├─ av_draw.[ch]                      AA 矢量图元 + 渐变/柔光
│  ├─ av_theme.h                        颜色/几何 token
│  ├─ av_main_screen.c                  主盘（双语/大字/电池/动效）
│  ├─ av_detail_screen.c                PULSE/LEDGER/LOG
│  ├─ av_hub_screen.c                   COMMAND DECK Hub + 6 子页
│  ├─ av_power_view.c                   DIM/AOD/SLEEP 预览
│  └─ av_secondary.c                    v0.3 旧 PULSE/HUB（保留编译，不再调用）
├─ main/、CMakeLists.txt、game.sim.json、partitions.csv、sdkconfig*  官方工程配置
└─ tools/quality/
```

## 复现与验证

```powershell
$env:IDF_PATH='D:\Mosaico\esp-idf'; $env:IDF_TOOLS_PATH='D:\Mosaico\esp-idf-tools'
$env:PATH='D:\Mosaico\agent_vane_ws\.tools\host-cc\bin;D:\Mosaico\esp-idf-tools\python_env\idf6.2_py3.12_env\Scripts;' + $env:PATH
$env:CC='D:\Mosaico\agent_vane_ws\.tools\host-cc\bin\cc.cmd'
python -X utf8 mosaico.py game sim --project projects/token_dial --headless --frames 120
python -X utf8 mosaico.py game build --project projects/token_dial --target iris
python D:\Mosaico\token_dial\tools\build_firmware_fonts.py --only all   # 可选：重生成全部字形
python D:\Mosaico\token_dial\tools\qa_v04.py --device --host --tag final
python D:\Mosaico\token_dial\tools\verify_firmware.py
```

> 设备 `iris restart` 建议带 `--device-id`；`iris system-update --bundle` 不要组合 `--project`。

## v0.4 已验证证据（2026-12-22）

- 构建：`evidence/firmware/v0.4/build/token_dial-system-update.irisfw` **1,425,599 B**，SHA-256 `238efcaa009e821364faaf3225ac91966bdc589c1e8b58b58cce2828969a69ca`；固件 2.33 MiB。
- 安装：operation `b2136f50-493a-47b7-aee3-5a92875ba0d0`，应用 2,440,800 B，`app_version=0.4.0`，初始 boot_id `14791980527522356007`，healthy。
- 复核：官方 restart（`--device-id`）后 boot_id `2760518056946819676`、`crash_count=0`；`evidence/firmware/v0.4/verified/main_default_en.png` 确认默认 EN `CLAUDE CODE / NORMAL / 64% CRUISE`。
- QA final：`evidence/firmware/v0.4/final/`，30 张 480×480 真机图、93 手势、13 次 raw-pointer 长按；AOD/SLEEP 预览与唤醒、中文、低电、排版、LEDGER/LOG、Hub/6 子页均出图；Host sim 120 帧 `render_ms≈0.66`、6/6 replay PASS、`state_hash=069b0478`。**注意**：自动脚本最后语言恢复/phase 归位存在 tracker 漂移（`final_main_en.png` 与部分 `subpage_*_en.png` 实为中文状态），已在 `verified/` 用 restart 复核纠正；图像证据以逐图目检与 `verified/` 为准。
- 目标图与规格：`evidence/../design/polish-v0.4/`（11 张 480×480 目标图 + layout audit）、`docs/polish-v0.4.md`。

## 未验证 / 后续

- 真实 Host Bridge 数据接入（当前全为 DEMO 样例）、NVS/NAND 持久化、真实声音/触觉/背光驱动未实现；AOD/DIM/SLEEP、低电为预览，未做 CO5300 AOD 电流/烧屏与 BQ27220 实测；中文仅覆盖当前精选字符串表；物理手指触摸/功耗/温度仍属 Wave 0。
