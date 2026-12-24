# Token Dial v2.1 — 持久 STALE、稳定心跳与三方协同改进（2026-12-24）

## 背景

用户在设备上观察到：
- 主机重启或短暂断联后设备曾显示 DEMO，而主机恢复/设备重启后的首屏仍体验不连贯；
- 画面仍偏“原型/演示”，需要美学与内容层次升级；
- 语音链路偶尔出现增益过高削波、QA 复跑时镜头状态残留导致误判；
- 主机日志中 `push_service` 偶发 `network_error`/`rpc_failed`，原因是远程 `https://opencode.ai/inference/go/v1/usage` 经本机 HTTP 代理间歇性失败，且每 4 s 启动一次 `mosaico.py iris rpc` 子进程会引发 Gateway 抖动与终端窗口风险。

## 目标 / 非目标

- **持久 STALE**：设备把最近有效 AVL1 包写入 NVS（首次收到立即保存，之后每 5 分钟节流保存）；重启后在主机未恢复时立即显示 NVS 恢复的 STALE 最后读数，不显示 DEMO。NVS 仅写 `token_dial/live` 64B blob；不使用 `nvs_flash_erase`/不格式化。
- **稳定心跳**：推送服务优先读取本机 OpenCode server 的 `/api/experimental/usage/limits`（loopback HTTP + Basic auth，不经过代理/外网），失败回退官方远程 endpoint；AVL1 推送使用常驻 `GatewayRawRpc` HTTP 连接（`--raw-rpc`），Gateway 未启动时才回退一次官方 CLI 引导启动。避免每 tick 子进程与 Gateway churn。
- **语音电平**：ES8311 输入增益从 +30 dB 调到 +24 dB（+30 dB 实测偶发 0 dBFS 削波；+24 dB 保留约 4x 原 v1 电平且远离削波）；QA 记录削波计数/比例。
- **美学升级**：在保留 480×480 可读性、热区与 QA 探针几何的前提下，对 MAIN / DETAIL / AGENTS / HUB / ABOUT 做一轮视觉层次、材质、排版与状态表达升级。
- **QA 健壮性**：`qa_v20.py` 启动时通过官方 ACTION RPC 归一化到 MAIN/5H，支持 v2.x，增加离线 `--self-test`；`qa_v21.py` 验证设备重启后从 NVS 显示 STALE 再恢复 LIVE。
- **协同开发**：同时调用 3 个智能体并行负责（1）Host 性能与可靠性、（2）固件美学升级、（3）QA 健壮性与回归；主代理负责整合、真机构建/安装、证据与发布。

## AI 语音目标可见性设计（2026-12-24 追加）

问题：长按 AI 键录音时，设备只显示 LISTENING/TRANSCRIBING/SENDING/SENT 状态，用户不知道语音会被发到哪个 OpenCode 会话；在 MAIN/DETAIL 等非 AGENTS 界面更无法确认。

设计：
- **设备语音叠层（`av_voice_draw_ui`）**：叠层读取 `av_agent_snapshot()` 与 `av_agent_selected()`，明确显示目标槽位（`TO S1` / 右上 `S1/4`）和选中会话的 1bpp 标题位图（无标题时回退 `SESSION n`）。录音/转写/发送阶段单行目标；`SENT` 且带转写 strip 时扩展为三行：`SENT -> S1`、转写内容 strip、目标会话标题，8 秒后自动隐藏。无会话目标时显示 `TO --`。
- **AGENT DECK 屏**：卡片增加 `S1..S4` 槽位标识、选中卡片继续使用既有高亮 + 左侧 accent 条，底部提示直接写明当前目标（如 `HOLD AI: TALK -> S2`）。
- **主机端**：`AgentWorker` 记录 `voice_target`（槽位、会话 id、标题、状态 transcribing/sending/sent/error）并写入 `bridge/out/agent_worker_state.json`（不含转写文本/音频/凭据）；`voice_sent` 日志带 `target=sN`；`GET /api/voice` 白名单读取并脱敏，WebUI 的 OpenCode Agents 面板新增 `DIAL VOICE TARGET` 行，区分“设备语音目标（跟随 AGENT DECK）”与“网页输入目标”。
- **协议**：不修改 AVS1/AGP1 线格式；设备直接从既有 AGS1 会话快照渲染目标，向后兼容 v2.0 v2.1 固件与主机。

## 边界

- 不改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、utils 子模块；不向用户主 OpenCode 会话 prompt/interrupt；物理 AI 键与真实声学回放仍需人工复核。
- 设备 NVS 中已有 preferences/Vibe 数据不可擦除；写入失败只静默放弃，保持原数据。
