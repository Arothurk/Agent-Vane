# Token Dial v2.1 · 滑动性能 / 语音目标 / 美学回调 / 主机稳定性（2026-12-24）

设备：`4553502d49524953010030eda0f4609e` · app `2.1.0` · boot `14024096356139893708` · `crash_count=0` · `firmware_mode=normal`
WebUI：`http://127.0.0.1:8791/` · version `2.1`（离线、stdlib-only）

## 1. 本轮用户问题与处理

| 现象 | 根因 | v2.1 处理 |
| --- | --- | --- |
| 滑动切换不流畅 | 松手瞬间直接跳页/回弹，没有过渡；拖动时两页整屏重绘、清屏两次 | 松手 5 tick（~167 ms）缓动落位/回弹；拖动与 settle 阶段使用可见区域裁剪（scissor），跳过完全不可见的图层；去掉普通帧多余 `ClearBackground`（230,400 px/帧） |
| 松开后过渡与 DETAIL 淡入重叠 | 提交后 `fade_ticks` 与新页滑入同时动画 | 提交时 `transition_sync()` 并清除 fade，只保留滑动；reduce_motion 下直接切换 |
| 语音不知道发给哪个会话 | 语音叠层只显示 `LISTENING/TRANSCRIBING/SENDING/SENT`；AGENTS 屏只有高亮框 | 叠层显示 `TO S{n}` + 选中会话 1bpp 标题；`SENT` 带转写时三行（状态/转写/目标标题）；AGENTS 卡片标 `S1..S4`、底部 `HOLD AI -> S1`；主机记录 `voice_target` 并新增 `/api/voice`，WebUI 显示 `DIAL VOICE TARGET` |
| 美学偏离 v1.0 参考 | v2.0 把顶栏改成 provider、用 `USED n%` 替换 `OUT —`、AI 胶囊加计数，改变原版仪表气质 | 恢复 `TOKEN DIAL // 01`、`OUT —`、大号百分比环、紧凑 `AI` 胶囊；保留原布局/热区/探针，仅精修边缘、柔光、材质与层次 |
| 主机心跳偶发 `network_error`、每 tick 拉起子进程 | 远程 usage 经代理不稳定；明文 CLI 每 4 s 调用；重复 Gateway 发现 | `opencode_live` 优先读取本机 OpenCode server `/api/experimental/usage/limits`（loopback + Basic auth，超时预算受控），失败才回退官方远程；`push_service --raw-rpc` 用常驻 `GatewayRawRpc` 并回退 CLI；共享单一 Gateway 客户端给心跳与 AgentWorker |
| Gateway 重启后客户端卡住 | 缓存旧端口；只重试旧连接不重新发现 | `GatewayRawRpc` 先重试旧连接一次，再清除缓存并在**同一次调用**内重新发现新端口；Gateway 不可用发现加 1 s 冷却避免 5 Hz 状态 CLI |
| 重启设备后首屏丢读数 | live 包只在 RAM | 设备 NVS `token_dial/live` 持久化最近有效 AVL1（首次立即，随后 5 分钟节流；失败静默、绝不擦除） |
| 语音偶尔削波 | ES8311 输入 +30 dB 增益过高 | 调到 **+24 dB**（真机实测 peak 30776 / -0.5 dBFS，clipped 0 / 40576 B） |
| 重复运行 QA 偶发失败 | 设备停留在上次 lens/滑动残留；重启后旧 boot_id 被误用 | `qa_v20.py` 开始用官方 ACTION 归位 MAIN/5H 并截图验证；`qa_v21.py` 重启后强制校验新 boot_id；均带离线 `--self-test` |

## 2. 三方智能体协同

- **性能智能体**：Host Bridge 性能/可靠性（共享 `GatewayRawRpc`、发现冷却、usage 超时预算、停止超时、窗口隐藏扫描节流）；随后独占 `app_game_runtime.c` 实现滑动 settle / 可见区裁剪 / 清屏优化。
- **美学智能体**：按用户贴出的 v1.0 参考回调 MAIN/DETAIL/AGENT/HUB/ABOUT 五屏，仅做克制精修。
- **QA 智能体**：`qa_v20.py` ACTION 归位、live 恢复轮询、削波统计、hold 清理与 24 项自检；`qa_v21.py` NVS 重启持久 STALE 验证、boot_id 等待、版本门禁与 10 项自检。
- **主代理**：真实语音目标设计（固件叠层 + AGENTS 槽位 + 主机状态文件 + `/api/voice` + WebUI）、整合、Gateway 同调用重发现修复、真机构建/安装/QA/证据/发布。

## 3. 固件改动

- `app_game_runtime.c`：`SWIPE_SETTLE_TICKS=5` 确定性缓动；`swipe_settling/from/to/commit/prev_ui`；`draw_layer_visible()` 按可见 x 范围设置 scissor，不可见图层直接跳过；删除普通帧重复清屏；setttle 期间保持 30 Hz 重绘，触摸/重置/远程切屏取消 settle。
- `av_live.c/h`：NVS 保存/恢复 AVL1（恢复包强制按 STALE 起始、`has_sequence=false` 允许下一包继续 live）；`av_live_service()` 负责节流写。
- `av_voice.c/h`：输入增益 `VOICE_IN_GAIN_DB=24.0f`；语音叠层读取 `av_agent_snapshot()/av_agent_selected()`，录制/转写/发送显示 `TO S{n}` + 标题位图（无标题回退 `SESSION n`，无目标 `TO --`）；`SENT` 带 strip 时扩展为三行（`SENT -> S1`、转写 strip、目标标题）。
- `av_agent_screen.c`：卡片第二行 `S{n} · OPENCODE · N SUB · UPD HH:MM`；底部提示 `TAP: SELECT · HOLD AI -> S{n}`（目标部分 BONE）；空态 `NO SESSION TARGET`。
- `av_main_screen.c` / `av_detail_screen.c` / `av_hub_screen.c` / `av_about_view.c`：恢复 v1.0 美学并精修（`TOKEN DIAL // 01`、`OUT —`、AI 胶囊 `AI`、环/卡片/顶栏圆点柔光等）；修正两处未烘焙字号（DISPLAY_BOLD 28/48）。
- `version.txt` / `CMakeLists.txt` / `sdkconfig.defaults` / `av_about_view.c`：`2.1.0`。

## 4. Host / WebUI 改动

- `opencode_live.py`：`TOKEN_DIAL_LOCAL_USAGE=1` 时读取本机 OpenCode server `/api/experimental/usage/limits`（仅接受 loopback HTTP；Basic auth 不落日志），超时预算 `min(2s, timeout)`，失败回退官方远端且受剩余预算限制。
- `push_service.py`：`--raw-rpc` 常驻发送；与 AgentWorker 共享 `GatewayRawRpc`；失败 `reset()` 保留共享对象；CLI 回退仅用于引导/恢复。
- `gateway_raw_rpc.py`：发现失败 1 s 冷却 + `reset()` 清除；传输失败先同目标新连接重试，再同调用重发现 Gateway 新端口。
- `agent_worker.py`：记录 `voice_target`（槽位、session_id、标题、state、error），写入 `bridge/out/agent_worker_state.json`（无转写/PCM/凭据）；`voice_sent target=sN` / `voice_error target=sN` 日志；`stop()` 有界等待。
- `host_supervisor.py`：`TOKEN_DIAL_LOCAL_USAGE=1` 默认注入；Gateway 控制台窗口枚举节流到 1 s；继续以 `CREATE_NO_WINDOW` 隐藏子进程。
- `webui.py` + `bridge/webui/`：版本 `2.1`；新增 `GET /api/voice`（白名单脱敏）；Agents 面板增加 `DIAL VOICE TARGET` 行与说明；保留离线 CSP。
- `tools/qa_v20.py` / `tools/qa_v21.py`：见上；`qa_v20` 元数据增益更新为 24 dB。

## 5. 真机与主机验证

- **构建**：`mosaico.py game build --project projects/token_dial --target iris` → exit 0，warnings 1，firmware 2.51 MiB；bundle `evidence/firmware/v2.1/build/token_dial-system-update.irisfw` **1,550,488 B** SHA-256 `EB27BE9FBFA8DC3D819877516C23CC4B4AA50FF87EDE1D3D42158A26349A1F4E`。
- **安装**：官方 `iris system-update --bundle ... --device-id 4553502d49524953010030eda0f4609e --json` ok；op `293d35ea-3160-4b1f-b288-7b4154027403`；ota_0 `2,630,784 B` SHA-256 `235b1e055d927ec4c5ed5579eca145502c01661ade2f8d216780d112c50db05c`；ELF SHA-256 `e86086d7c79e981630e008fb8108f2a3561257ee1623f62f60de2ef428d2a036`；安装后 boot `10230634212444570600`。
- **`qa_v20.py` 真机**：**20/20 PASS**（13:42:13→13:44:40 +08；证据 `evidence/firmware/v2.1/final/`）：
  - MAIN LIVE 94%，环 95.7；左滑 WK 22.7 → 30D 51.0；右滑 WK 23.0 → 5H 95.7；PULSE 全区域 OK；AGENTS count=4 / rows=4 / selected=0；返回 MAIN LIVE。
  - STALE：停服 >18s 保留 94% 读数（caution 点，无 fake DEMO）；恢复后 LIVE 95.7。
  - 语音采集：`bytes=40576, chunks=20, nonzero=0.8293, peak=30776 (-0.5 dBFS), rms=390.89, clipped=0, gain_db=24`；SENT 叠层差异 19805 px → 9.5s 后 0 px。
- **`qa_v21.py` 真机重启**：**8/8 PASS**；官方 `iris restart` 后 boot `10230634212444570600 → 14024096356139893708`；重启后未恢复主机时从 NVS 显示 STALE 94%，恢复后 LIVE 95.7。
- **语音目标实拍**（`design/polish-v2.1/`）：`v21_02_agents_target.png` 显示 `S1..S4` 与 `HOLD AI -> S1`；`v21_03_voice_sending_target.png` 显示 `SENDING... / TO S1 / Mosaico ASCII小游戏创意方案`；`v21_04_voice_sent_target_strip.png` 显示 `SENT -> S1` + 转写 strip + 目标会话标题。
- **Host**：Bridge **311 tests OK**；`verify_firmware.py` **9/9 PASS**（host_sim 120 帧 exit 0，3 组回放帧各异）；`verify_ui_assets.py` exit 0（errors 0 / warnings 6 既有）；`verify_v06_contracts.py --strict --skip-ui-assets` exit 0；`qa_v20 --self-test` 24/24、`qa_v21 --self-test` 10/10。
- **Host 模拟滑动**：6 帧 headless `state_hash=00548d06`、`host_render_ms≈0.71`；拖动复放 `primitive_pixels=63531` 不变，settle 中帧见 `design/polish-v2.1/v21_swipe_settle_preview.png`。设备 FPS 仍以真机截图/交互为准。
- **WebUI**：`/api/health` version 2.1；`/api/voice` 正常返回；侧栏已打开 `http://127.0.0.1:8791/` 并抓取设备实拍。

## 6. 已知边界

- 物理 AI 键 GPIO7 的按压/长按/松手仍需人工确认；语音链路真机采集与注入 clip 路径已验证，真实声学回放→ASR 仍需人工环境。
- 语音叠层目标证据通过官方 AVS1 状态注入 + 真机 AgentWorker 同步的会话标题呈现（未向用户主会话发送 prompt）；`/api/voice` 的 `voice_target` 由单元测试覆盖。
- Windows 注销/重新登录自启动未强制实测（Startup VBS 已手动执行验证）。
- 拖动/过渡每帧仍绘制两层矢量页面（约 63.5k primitive writes；DETAIL 两 tab 约 158k）；进一步需在绘图/字体层引入 clip-aware 边界或图层纹理缓存，超出本轮范围。
- BURN/ETA 仍为连续 LIVE 推导估算；DEMO 仅在从未收到 LIVE 时显示。
