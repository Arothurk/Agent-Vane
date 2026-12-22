# Token Dial v1.0 · Prototype Parity + Agent Deck + Local Voice

2026-12-23 · 设备 `1.0.0`（boot `15957335065013823957`）实机截图与设计对照
原始证据：`evidence/firmware/v1.0/final/`（qa_v10 39/39）、`evidence/firmware/v1.0/device/`（驻留 Agent Deck/语音/打断/WebUI）、`evidence/prototype/10_pulse_normal_zh.png`（原型）。

## 文件

| 文件 | 说明 |
| --- | --- |
| `v10_screens_sheet.png` | 9 格设备实机证据：DEMO MAIN 5H、DETAIL PULSE 原型对齐、真实 OpenCode AGENTS 4 行、LIVE 5H/WK/30D、AVS1 SENT overlay、临时语音会话行选中、停服回退 DEMO |
| `compare_prototype_pulse_vs_device.png` | 原型 `prototype/index.html?state=normal&screen=pulse&lang=zh` 与设备 `detail_pulse_v10.png` 并排对照 |
| `webui_local_console.png` | 本机 WebUI `http://127.0.0.1:8791/` 真实页面截图（1440×1700；含 OPENCODE AGENTS 面板） |
| `v10_agents_live_real_480.png` / `v10_agents_voice_e2e_selected_480.png` | 驻留 `push_service` AgentWorker 推送真实 OpenCode 会话（4 行、STOP 可见）；专用临时语音会话第 2 行选中态（测试后已删除） |
| `v10_voice_overlay_sent_480.png` | 设备真实渲染 AVS1 `state=3` + transcript strip（`SENT` overlay） |
| `v10_live_main_*_480.png` / `v10_main_swipe_wk_480.png` | 真实 OpenCode LIVE 5H/WK/30D/连续 t1 与右滑后 WK；环/点/accents 与快照匹配 |
| `v10_detail_pulse_480.png` / `v10_main_lens_restored_480.png` | DETAIL PULSE 原型布局；返回胶囊后左滑恢复 MAIN lens0 |
| `v10_after_stop_demo_480.png` / `v10_final_main_demo_480.png` | 停 push_service 后 16.5s 回退 DEMO CLAUDE 64% 与最终主屏 |
| 其余 `v10_*_480.png` | 480×480 原始设备截图（来自 `qa_v10.py --device --tag final` 与 `device/`） |

## 关键变化

1. **PULSE 原型恢复**：`PULSE // {provider}` 顶栏、5H/WK 大卡、BURN/ETA + 火花线、source/OBS 行、返回胶囊与 30D 芯片；`qa_v10` 全部 PULSE 探针通过，并可点击 5H/WK 卡返回对应 lens。
2. **滑动方向统一**：MAIN 改用 `cycle_main_lens(state, dir)`，右滑下一档 0→1→2→0，左滑上一档 0→2→1→0；与 DETAIL/HUB/SUBPAGE 一致。
3. **真实 Agent Deck**：设备 AGENTS 显示 4 条真实 OpenCode top-level 会话（标题 320×20 1bpp 由 AgentWorker 推送；AGS1 3280 B 经 Gateway 1024 B 限制拆为 4 个 `AGC1` 块，设备重组后原子提交）；行选中在 AGP1 与像素上一致；STOP 在专用临时 running 会话上验证真实 interrupt，主会话未触碰。
4. **语音与转写**：真机麦克风采集 107,264 B（73.17% 非零、peak 62 / rms 14.05、53 个 AUD1 块）、clip 清理与 cancel 探针通过；本机 Hex Qwen3-ASR 0.6B + 真实 OpenCode prompt 闭环通过（注入 16 kHz TTS clip，临时会话收到 8 字转写并回复）；设备 overlay `SENT` + transcript strip 真机渲染。
5. **截图并发修复**：ESP-Iris 在 RPC executor 忙时拒绝 SCREEN 帧（`0x103`）；跨进程 `device_quiet.lock` + 锁内瞬态重试后，QAAgentWorker 5Hz 轮询下 23 张截图零重试失败（`qa_v10 39/39`），WebUI 实时截图 200。
6. **验证**：`qa_v10 --device --tag final --require-voice` **39/39 ok=True**；bridge 286 tests；qa self-test 76/76；verify_firmware 9/9；verify_ui_assets 0 errors；verify_v06_contracts strict exit 0；host sim 120 frames `host_render_ms=0.4961`。
7. **已记录缺口**：本机无可用声学回放（SAPI 0x2/设备录到 no-speech），物理 AI 键 GPIO7 需人工按压确认；详见 `docs/voice-input.md` 与 `evidence/firmware/v1.0/README.md`。
