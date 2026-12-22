# Token Dial v1.0 · Prototype Parity + Agent Deck + Local Voice Link

2026-12-22 · 基线 v0.9.0（真实 OpenCode LIVE、5H/WK/30D、控件设置页、本机 Web 控制台）· 真机已安装 **1.0.0**

## 1. 背景与问题

用户对 v0.9 实机提出三点明确问题：

1. **画面不像 `prototype/index.html`**：用户看到的原型 PULSE 详情页（`PULSE // CLAUDE CODE`、堆叠 5H/WK 大卡、BURN/ETA、`OFFICIAL · 官方 · Ns` + `OBS`、左下返回按钮）在固件里被 v0.8/v0.9 改成了三张横排小窗口卡，BURN、观测时间、返回胶囊等均未实现；后续 QA 只对照每版新契约、没有拿原型做逐屏对照，设计漂移被验收漏过。
2. **滑动方向错误**：`app_game_runtime.c` 的 MAIN 横滑调用了 `cycle_main_lens(state, -dir)`，而 DETAIL/HUB/SUBPAGE 直接用 `dir`。`dx = end_x - press_x`，手指左滑 `dx<0` → MAIN 却进入 `5H→WK` 下一档（右侧画面），其它页面左滑是上一项。全机方向不一致，MAIN 是错的。
3. **功能弱、硬件闲置**：没有展示正在运行的 OpenCode 会话/子任务，设备不能选择/打断/向会话发指令；Mosaico 板载 AI 键（GPIO7）与麦克风（LMA2718B331 → ES8311）从未初始化；OpenCode 对话只能从电脑操作。

## 2. 交互修复与原型回归

### 2.1 滑动方向统一
- MAIN 改为 `cycle_main_lens(state, dir)`：**手指向右（dx>0）= 下一档/下一项；手指向左（dx<0）= 上一档**，与 DETAIL tabs / HUB / SUBPAGE 一致。DEMO 下右滑环/镜头序列 `5H→WK→30D→5H`，左滑反向；30D 关闭时只在 5H/WK 间循环。

### 2.2 PULSE 原型布局（`av_detail_screen.c`）
480×480，安全区 `[24,456]×[20,460]`；顶栏统一返回 chevron `(42,45)→(34,53)→(42,61)` 与固定语义色 `● LIVE`/`● DEMO`，品牌按 tab 变化（`PULSE // {provider}` / `LEDGER // {provider}` / `RUNWAY LOG // 30D`）。

- **tabs**：`x=28..452,y=72..106`，`av_detail_hit_tab` 几何不变。
- **5H 大卡** `x=28..452,y=114..214`：`5H` + `MASTER` 胶囊；右侧大 `{hero_left_pct}%` + `LEFT`；剩余比例进度条（bone + accent cap）；底行 `RESET {倒计时/clock}`（沿用 view 的倒计时）与 `ETA ≈ Xm`（优先官方 `eta_minutes`，否则设备推导的 `eta_estimate_minutes`，不可用显示 `ETA —`）。
- **WK 大卡** `x=28..452,y=222..322`：`WK` + `WEEKLY`；大 `{week_left_pct}% LEFT`；进度条；`RESET {紧凑 3d03h 等} → {week_reset_clock}`；右侧 `ETA —`（无可靠官方周 ETA 不伪造）。
- **BURN/ETA 卡** `x=28..452,y=330..410`：双语 `BURN · 燃烧率`（EN `BURN RATE`）/ `ETA · 用尽`；设备端按连续 LIVE 快照计算用量变化率（tenths pp/h，最近 8 样本均值 + 历史火花线，≥2 有效样本才 `burn_reliable`）；`eta_estimate_minutes = ceil(hero_left*600/burn_x10)` cap 7 天；数据不足显示 `—`。DEMO 使用样例 `14.2%/h`、`≈23m` 与火花线（与原型基线 20:25:52 对齐）。
- **来源/观测行** `y=411..429`：左胶囊 `● OFFICIAL · 官方 · {age}s`（LIVE，age 为设备接收快照年龄 clamp 0..9999）/ `● DEMO · 演示`（DEMO，sync 点，不冒充官方）；30D 芯片 `x=220..356`（仅 `show_30d && extra_left_pct>=0`，显示 `30D xx% · 紧凑重置`）；右侧 `OBS HH:MM:SS`（host `observed_at` 本机时区秒数编码进 AVL1 meta，缺失 `--:--:--`）。
- **底部**：左下返回胶囊 `x=28..116,y=430..458`（`← 返回` / `← BACK`，热区 `x∈[24,116],y∈[430,460)` 实现为 `av_detail_hit_back_pill`）；右下矢量箭头 `下滑 · DECK` / `SWIPE · DECK`。
- **30D 命中**：`av_detail_hit_window` 保留 0=5H（y 110..218）、1=WK（y 218..326）大卡区域；新增 30D 芯片 `x∈[216,360],y∈[407,433)` → 2，仅供 PULSE tab 门控使用。LEDGER/LOG 内容与 `NOT LIVE` 标识保持。
- 主题 accent 用于选中卡描边/左竖条、30D chip、tag/% /bar cap /spark 点等；WARN/CRIT/OVER/PACE 状态色与 LIVE/DEMO 语义点保持固定。CJK 字表新增 `燃烧率 观测 任务 按住说话 识别 发送 打断 停止 失败 完成` 等并重烘（0 missing）。

### 2.3 AVL1 64B 元数据扩展（向后兼容 version 1）
- `flags` bit0 = LIVE（不变）；bit1 = `0x0002` LOCAL_SECOND marker；**bits2..10（9 bits）= `(sec>>8)&0x1FF`**；`reserved0 = sec&0xFF`；`sec` 0..86399；flags bits11..15 必须 0。旧包（bit1=0）不携带时间，解码 `observed_second_of_day=-1`。
- Host `push_device.pack_snapshot` 默认从 `observed_at` 按本机时区取当日秒数写入；可选 `local_second_of_day` 参数供测试；`unpack_packet` 返回 `observed_second_of_day`；非法 sec 拒绝。
- `av_game_view_t` 新增 `observed_second_of_day / burn_pp_per_h_x10 / burn_reliable / eta_estimate_minutes / burn_history_x10[8] / burn_history_count`；`av_live.c` 解析 meta、按新包推导 burn/ETA/历史（provider 切换、时间回退时重置历史）；`app_game.c` DEMO 样例 `observed=73552(20:25:52), burn=142, eta=23, history={76,92,104,112,120,128,136,142}`。

### 2.4 ABOUT
- 版本显示更新为 `TOKEN DIAL v1.0.0` / SYSTEM 设置值 `TOKEN DIAL v1.0`；根工程版本 `1.0.0`。

## 3. Agent Deck（OpenCode 会话/任务）

### 3.1 入口与界面（`av_agent.c/h`, `av_agent_screen.c/h`, runtime）
- MAIN 左下 **AI 胶囊可点击**（热区 `x∈[26,76],y∈[430,468)`）进入 `AGENTS` 屏（新 `AV_UI_AGENTS=5`、瞬态 `ui.agent_selected`）；**AI 键短按**在任意屏进入/切换 AGENTS，AGENTS 内短按循环选择；AGENTS 返回 chevron/长按回 MAIN。
- AGENTS 屏：顶栏 `AGENT DECK // OPENCODE` + `● LIVE/DEMO`（固定语义色）；副标题 `N ACTIVE · M SESSIONS`；4 张卡 `x=28..452,y=88/170/252/334,h=76`：状态点（running=accent/idle=ASH/attention=CAUTION/error=OVER）、host 1bpp 标题位图（实际 320×20，1bpp，BONE，支持任意中文/英文/emoji 渲染文本）、右侧 `RUNNING/IDLE/ATTENTION/ERROR`、第二行 `AGENT OPENCODE · N SUB · UPD HH:MM`；选中卡 2px accent 描边+4px 左竖条；底部 hint `TAP: SELECT · HOLD AI: TALK` + STOP 按钮 `x=356..452,y=424..454`（仅 count>0；命中 `x∈[353,455),y∈[421,457)`，点击产生 interrupt 动作）。空态 `NO AGENT DATA`。
- 命中：`av_agent_hit_row` x∈[26,454)，行 y 区间 `[86,166)/[168,248)/[250,330)/[332,412)`（±2 容差，行间 2px 死区），row≥count 返回 -1。

### 3.2 ESP-Iris RPC（service `0x2001`，与 live/settings/action 共存）
- **5 AGENT_SYNC**：`AGS1`（16B header: magic/ver/count≤4/flags/reserved/sync_seq>0 严格递增/updated_unix + count×16B entries {status,eflags,children_running,children_total,updated_unix,title_w≤320,title_h≤20,reserved} + 1bpp MSB-left title bitmaps；完整 AGS1 总长≤4000（设备 AV_AGENT_MAX_SYNC_SIZE，精确校验）；官方 Gateway raw RPC 请求上限 1024 B，host 将 >1024 B 的 AGS1 拆成有序 AGC1 分块（12 B 头 + ≤1012 B 数据）逐块发送，设备重组后仅在末块完成时原子校验/提交；≤1024 B 可直接 AGS1。设备双缓冲交换 active 快照，selection clamp；非法包 `0x01` 且不改状态。
- **6 AGENT_POLL**：空请求 → 固定 32B `AGP1`（voice flags recording/clip_ready、selected_index/count、last_sync_seq、action_seq/code/index、voice_len、voice_seq）。
- **7 VOICE_CHUNK**：host 取设备录音 PCM（见 §4）。
- **8 VOICE_STATUS**：host 推送转写/发送状态与可选 320×20 transcript strip（`AVS1`），状态 0/1 清 clip。
- **9 VOICE_CMD**：启动/停止/取消录音与注入短按 TAP（供 WebUI/QA/调试；物理 AI 键走同一状态机）。
- 所有 handler host 可测，非法长度/字段/保留位原子拒绝；`shutdown` 遇 busy 保留注册标志重试。

### 3.3 Host AgentWorker（`bridge/av_bridge/agent_worker.py` 等）
- `OpenCodeSessions`：读取本机 OpenCode v2 本地服务（`~/.local/state/opencode/service.json`，Basic auth `opencode:<password>`，凭据不出主机/不进日志）；`GET /api/session` + `/api/session/active` 规范化 top-level/child 会话（id/title/status/agent/model/updated/children 计数）；`POST /api/session/{id}/interrupt`；`POST /api/session/{id}/prompt` body `{id:uuid,text,delivery:"steer"}` 幂等；`messages` 可选。
- `agent_worker.AgentWorker` 后台线程：每 ~2s 刷新 OpenCode 会话；变化时选最多 4 个 top-level（running 优先、更新时间降序），用 Pillow 将标题渲染为 320×20 1bpp 位图（没有 Pillow/字体则省略标题退回 `SESSION n`，不崩溃），组 `AGS1` 经 method 5 推送；每 0.2s 用 method 6 轮询 `AGP1`：
  - `action_seq` 增长且 code=1 → 对上次推送列表中 action_index 对应 session 调 `/interrupt`；
  - `voice_seq` 增长且 `voice_len>0` → 分块 method 7 收 PCM（拼接 16k mono S16LE → WAV）→ method 8 state=1 清 clip → 本地转写 → method 8 state=2 → 向 poll.selected_index 对应 session 发 prompt → 成功 state=3 + transcript strip，失败 state=4；
  - 会话列表变化时选中索引映射到最新列表并 clamp；RPC/OpenCode 失败只记录安全状态并退避，不使 `push_service` 主心跳退出。
- `GatewayRawRpc`：通过官方项目 Gateway 的本地 HTTP `/v2/devices/{id}/rpc/raw` keep-alive 调用（URL 由 `iris status` 或 env `TOKEN_DIAL_GATEWAY_URL` 发现），比每次启动 CLI 快（实测直连首包约 90ms vs CLI 2.5s），用于 Agent/语音高频轮询；不绕过官方 Gateway 拥有权。
- 集成 `push_service.py`：默认为 `--source opencode` 启动 AgentWorker（可用 `--no-agent-deck`/`TOKEN_DIAL_AGENT_DECK=0` 关闭）；退出时停止线程；OpenCode 不可用不影响 LIVE 推送主循环。
- **截图并发门控**：ESP-Iris 在 RPC executor 忙时拒绝 SCREEN 帧（`0x103`）；`device_gate.py` 提供跨进程静默锁，`GatewayRawRpc.call`/`push_device.send_rpc` 发包前等待，WebUI `/api/screenshot` 与 QA 持锁截图并对瞬态 `0x103` 锁内重试，避免 AgentWorker 高频轮询打断 480×480 截图。

### 3.4 本机 Web 控制台 Agents 面板
- `GET /api/agents`（会话列表裁剪/脱敏、503 `opencode_unavailable` 不泄露异常）；`POST /api/agents` `{action:"interrupt"|"prompt", session_id, text≤2000}`；离线面板显示 `OPENCODE OFFLINE`，不阻断其它面板。页面新增 `OPENCODE AGENTS` 面板：状态点、标题、agent/子任务数/UPD 时间、行选中、INTERRUPT（仅 running）、底部 Prompt 输入 + SEND PROMPT、活动日志；无 CDN/外链/`innerHTML`/`eval`，全 `textContent`。

## 4. AI 键 + 麦克风 + 本地语音链路

### 4.1 固件硬件（`av_voice.c/h`）
- **AI 键 GPIO7**：输入上拉，低有效，30Hz 轮询 + 3 tick 去抖；按下 <350ms 释放 → `TAP`；按住 ≥350ms → 开始录音（返回 `RECORD_START`）；录音中释放或达到 5s → 冻结 clip、`voice_seq++`（`RECORD_STOP`）；长按释放不额外触发 TAP；`clip_ready` 期间忽略新按键直到 host 清除（method 8 state 0/1）。
- **麦克风**：ES8311 ADC（I2C 0x19/8-bit 0x32）经共享 `i2c_master` + I2S0 STD master 16kHz/16bit/stereo（MCLK54/BCLK37/WS49/DOUT52/DIN40），每 30Hz tick 非阻塞读取 RX，取左声道写 16k mono S16LE；5s=160000B，PSRAM heap 延迟到首次录音分配；兼容 Board Manager `esp_codec_dev 2.0.0-rc2` 新 ES8311 配置与旧 1.6.x 结构。硬件失败只 `ESP_LOGW` 进入 error，不崩溃、不阻塞其它功能。
- **RPC**：7 分块 `AUD1`（≤3500B/块，offset u32）；8 `AVS1` 状态 + transcript strip；9 `VOICE_CMD` 1 start /2 stop /3 cancel /4 inject TAP（WebUI/QA 可用，与物理键共用状态机）。
- **Overlay**：`av_voice_draw_ui` 在每屏最后绘制安全区底部条 `x=28..451,y=416..457`：`● LISTENING...`（accent/电平条）、`CLIP READY / UPLOADING...`、`TRANSCRIBING...`、`SENDING...`、`SENT`/转写 strip、`ERROR`；host state 0 隐藏。

### 4.2 本机零费用转写
- 默认链路 **纯本机、零云端调用/零 API 费用**：
  1. **Hex + Qwen3-ASR 0.6B**（用户电脑已有模型 `C:\Users\16super\AppData\Local\hex\models\Qwen3-ASR-0.6B-Q8_0.gguf`，Hex selected model `qwen3_asr06_b`）：调用本机 `hex.exe transcribe <temp.wav> --language zh --json`（自动发现 env `TOKEN_DIAL_HEX_BIN` → PATH → `%APPDATA%/hex/versions/*` 最高版本 → `%LOCALAPPDATA%/Programs/Hex/hex.exe`；临时 WAV 在 temp 并删除；参数列表无 shell；30s 超时；解析 `text`）。实测 0.36s 返回测试语音 `你好，测试语音输入。`。
  2. 失败回退 **Windows 离线 SAPI zh-CN**（System.Speech 8.0，已安装）。
  3. 云端 OpenCode `/api/experimental/generate/transcription` **仅在用户显式设置 `TOKEN_DIAL_ASR_MODEL` 时生效**；代码默认不调用任何付费模型。
- 转写结果展示在设备 overlay（1bpp strip）并通过 OpenCode prompt API 发送到设备当前选中的会话（默认最新活跃顶层会话；可在 AGENTS 屏点选/短按切换）；OpenCode 的模型/会话本身保持用户当前选择（不擅自切模型）。

## 5. 验证（真机 1.0.0）

> 证据目录：`evidence/firmware/v1.0/final/`、`evidence/firmware/v1.0/device/`、`evidence/firmware/v1.0/build/verify/`、`design/polish-v1.0/`。

- **构建**：`mosaico.py game build --project projects/token_dial --target iris` 成功；系统更新包 `evidence/firmware/v1.0/build/token_dial-system-update.irisfw` = **1,546,079 B**，SHA-256 `b827a33c4451e0d3dce19d3ba3f9ad12a0bf2f6749922cb5b409f2b0dc811b0b`（`CONFIG_ESP_IRIS_MAX_RPC_HANDLERS=16`、`CONFIG_ESP_IRIS_RPC_BODY_BYTES=2048`、`CONFIG_APP_PROJECT_VER="1.0.0"`）。
- **官方安装**：`mosaico.py iris system-update --bundle evidence/firmware/v1.0/build/token_dial-system-update.irisfw --json` 成功（op `6739feef-f50a-4ea1-9a5d-091c0beeaa31`）；`ota_0.bin` = 2,623,744 B，SHA-256 `bdffe314e073d915fadaad12c3eb7b8af6c3a8d1cbd597c5b2955e72dbb7518c`；ELF SHA-256 `f054d1ab852adaed497e48578b314cd477ace36cc643e316bcd3e80faccb14a3`；安装后 boot_id `15957335065013823957`（前一 boot `6330260270676316613`），设备状态 `app_version=1.0.0`、`firmware_mode=normal`、`crash_count=0`。日志：`evidence/firmware/v1.0/device/system-update-v1.0-retry3.log`。
- **v1.0 真机 QA**：`python tools/qa_v10.py --device --tag final --require-voice` → **`status=completed, ok=True, checks=39/39`**，23 张 480×480 截图、66 次官方 CLI RPC、warnings=0。运行 00:10:49–00:15:15（+08，2026-12-23），设备 boot 未变、`no_reboot_and_no_crash`、安全区 23/23、cleanup clean；无 `0x103` 重试日志（静默锁生效）。
  - **PULSE 原型**：`detail_pulse_v10.png` 探针全部通过（chevron 30px、5H/WK 大卡 ink 6882/3330、BURN/ETA ink 2593、source/OBS ink 1092、返回胶囊 ink 135、PULSE tab 选中 0 且三 tab 几何清晰）；5H/WK 卡点击返回 MAIN lens 0/1、返回胶囊回 MAIN 并通过左滑恢复 lens0；23 张截图全部 480×480 安全区。目视对照见 `design/polish-v1.0/compare_prototype_pulse_vs_device.png`。
  - **横滑方向**：右滑 3 次 `5H(65.7)→WK(42.7)→30D(72.7)→5H(65.7)`，左滑 3 次 `5H→30D→WK→5H`，每步 ring/lens dots active index/accent 一致。
  - **AGENTS / Agent Deck**：`agents_live_v10.png` 真实 OpenCode LIVE 状态显示 **4 行**真实 top-level 会话（running 优先、更新时间降序）、STOP 可见（ink 611）；点击第二行后 AGP1 `selected_index=1, count=4`（DEMO 点选时 last_sync_seq=114，response hex `...0472...`），截图像素选中猜测=1，恢复行 0 后返回 LIVE MAIN。`agents_v10.png` 在 DEMO 也显示 4 行现存真实会话（count=4），DEMO 行 1 点选 `selected_index=1` 亦通过（本轮 0 warnings）。宿主 `push_service` 默认 AgentWorker 通过 **`AGC1` 1 KB 分块**成功推送 4×320×20 标题位图（3280 B AGS1）。
  - **真实 OpenCode LIVE**：`snapshot_opencode_t0/t1` provenance 合法（`source=official/opencode_go.usage`）；快照序列 1→3，`observed_at` `2026-12-22T16:14:18Z→16:14:32Z`，3 个成功 tick，`gap_seconds=17.02s`（>16.2s）；真机环 `hero_left=95% / week_left=25% / extra_left=52%`，LIVE 5H/WK/30D 环、lens 点、accent 全部匹配；停服 16.5s 后回退 DEMO CLAUDE 64%，`final_main_demo_v10.png` 通过。
  - **真实麦克风采集 / 语音 RPC**：`voice_capture_probe` 通过：`bytes=107264, nonzero_bytes=78486 (73.17%), peak=62, rms=14.05, chunks=53, reported_len=107264, voice_flags=clip_ready`；`VOICE_STATUS state=1` 清 clip、`state=0` idle 并确认；`voice_cancel_probe`（start→cancel→poll）通过；`--require-voice` 下为硬通过。数据：`final/device_matrix.json` → `voice_capture`。
- **真机 Agent Deck / 语音 / OpenCode 闭环**（`evidence/firmware/v1.0/device/`）：
  - `agents_live_real.png`：驻留 `push_service` + AgentWorker 推送真实 OpenCode 会话，AGENTS 4 行（`rows_inked=4, stop_ink=611, chevron=30, LIVE`）。
  - `agents_voice_temp_selected.png`：专用临时会话 `Token Dial Voice E2E 2348` 创建后作为第 2 行（AGP1 `sync_seq` 3→…→48），点选后 `selected_index=1`、像素选中=1；测试结束已通过 OpenCode API `DELETE /api/session/{id}` 删除（204，会话表恢复 5 个，主会话 `ses_d68057519ffdslOcSiIDsi6Qel` 未被修改）。
  - `voice_pipeline_host_test.json`：完整 `AgentWorker`（真实代码）+ 本机 Hex **Qwen3-ASR 0.6B**（`qwen3_asr06_b`，1.62s）+ 真实 OpenCode `POST /api/session/{id}/prompt`（临时会话），注入 16 kHz 单声道 TTS WAV 作为设备 clip；43 个 `AUD1` 音频块、AVS1 状态 `[1,2,3]`、`state=3` 带 161×20 transcript strip（432 B），事件 `event=sync seq=1` / `event=voice_sent chars=8 strip=yes`；临时会话实际收到消息并生成回复“你好！我这边能正常收到你的消息，语音转文字的测试看起来是成功的！有什么需要我帮忙的吗？”。结果 `ok=true`。
  - `stop_interrupt_test.json`：向同一临时会话发送长任务 prompt（`running`、更新时间最新→第 0 行），等待 AgentWorker 同步 `sync_seq 47→48`；设备点选第 0 行（AGP1 `selected_index=0`）后点 STOP：`action_seq 0→1, action_code=1, action_index=0`；AgentWorker 调用 OpenCode interrupt 后临时会话离开 active（状态 idle），**主会话 `ses_d680…` 仍为 running 未被触碰**；结果 `ok=true`。
  - **Overlay**：`voice_overlay_avs1_sent.png` 为设备真实渲染的 AVS1 `state=3` + transcript strip（“你好，语音测试”，141×20→ strip 绘制）`SENT` 叠加层；随后 state=0 隐藏。
- **WebUI 本地控制台（真实设备）**：`python -m av_bridge.webui --port 8791 ...`（8765 被外部占用）；`/api/health` 200 version=1.0；`/api/agents` 200 `connected=true, sessions=5`（真实 OpenCode 会话）；`/api/device` 200 `app_version=1.0.0, boot_id=15957335065013823957, crash_count=0, online=true`；`/api/service` 检测驻留外部服务 running pid=22084；真实 `/api/screenshot` 200 `image/png` 20,405 B（4.37s，静默锁内完成）；页面截图 `design/polish-v1.0/webui_local_console.png`（1440×1700，含 OPENCODE AGENTS 面板）。
- **Host 回归**：
  - `bridge` 全量：`python -m unittest discover -s tests` → **286 tests OK**（新增 AGC1 分块、设备序列号接管、首轮事件基线、device_gate 4 测试、WebUI 0x103 重试测试）。
  - `tools/qa_v10.py --self-test` → **76/76 passed**（离线）。
  - `tools/verify_firmware.py`（带 `CC` 宿主编译器）→ **9/9 PASS**：`model_test` 338 checks；`host_sim` 120 frames PASS，`state_hash=069b0478`，`host_render_ms=0.4961`；3 个 gesture replay 帧各异（tap `262194a832b2` / swipe_right `5f38f37c80bf` / swipe_left `2dc4a128f568`）。
  - `tools/verify_ui_assets.py` → exit 0，errors=0、warnings=5（既有对比度/硬编码/hint 告警）、whitelist violations=0、font missing=0、contrast errors=0、settings_ok=True。
  - `tools/verify_v06_contracts.py --strict --skip-ui-assets` → exit 0（无 FAIL）。
  - `agent-chunk-host-test.c`（AGC1 分块/乱序/越界/损坏 AGS1/直连 AGS1 边界）：**110 checks, 0 failures**；日志 `evidence/firmware/v1.0/build/agent-chunk-host-test.log`。
- **WebUI 与驻留服务**：WebUI `127.0.0.1:8791`（pid 36440）与驻留 `push_service`（pid 22084）当前保持运行；设备处于 LIVE MAIN（最新 OpenCode 快照序列 3，`hero 95%/week 25%`），临时测试会话已清理。

## 6. 边界与说明

- **声学回放限制**：本机 SAPI 默认音频输出报 “找不到音频设备/0x2”，WinMM 设备 0 虽可播放但设备麦克风录制 3.3–3.5 s 后 Qwen3-ASR 返回 `no-speech`（手动采集 `voice_mic_manual_capture.log`）；因此“说话→设备麦克风”的声学闭环未能在此环境产生可识别语音。设备麦克风/采集/RPC 由 `qa_v10`（107,264 B、73.17% 非零、peak 62 / rms 14.05）与手动 105,344/112,000 B 采集独立证实；转写→prompt→打断闭环由真实 AgentWorker + 真实本机 Hex Qwen3-ASR + 真实 OpenCode 临时会话的注入 16k clip 测试证实（`voice_pipeline_host_test.json`、`stop_interrupt_test.json`），物理 AI 键长按/说话仍需人工复核。
- 物理 AI 键（GPIO7）与麦克风的硬件通路由固件初始化并可由 RPC 触发同一状态机验证；物理长按动作需用户手指按压，自动化脚本无法代替（验收记录注明；VOICE_CMD 覆盖同一软件路径）。
- 本地 Qwen3-ASR 通过本机 Hex 模型运行，零 API 费用；不将任何音频或凭据写入日志/证据；OpenCode 云端转写必须显式 opt-in。
- `ETA —` 在无可靠数据时保持；BURN/ETA 为设备端由连续快照推导的估算值，不是官方 ETA；WK ETA 恒为 `—`。
- OpenCode prompt API 为本地 v2 实验/内部接口；版本升级若接口变化，客户端回退 CLI 并报错但不影响 LIVE 配额推送。
- 旧 `qa_v09.py` 面向 v0.9 布局，不适用于 v1.0 PULSE/AGENTS 验收；v1.0 以 `qa_v10.py` 为准。
